"""Action-Masked PPO implementation for ZZZCombatEnv with pure-NumPy .npz export."""

from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

import numpy as np
import torch
import torch.nn as nn
from torch.distributions import Categorical

from zzz_sim.config_loader import load_env_from_yaml
from zzz_sim.env import ZZZCombatEnv
from zzz_sim.policies import NumpyMLPPolicy, Policy
from zzz_sim.schema import NUM_ACTIONS, OBS_DIM, SimStateView


class DecisionStepWrapper:
    """Wraps ``ZZZCombatEnv`` to advance forced single-action ticks automatically.

    Any tick where ``action_mask().sum() == 1`` (cutscenes or action locks) offers no
    actual choice. Stepping through those ticks internally preserves exact physics and
    episode return while reducing PPO decision horizon by ~4.5x.
    """

    def __init__(self, env: ZZZCombatEnv) -> None:
        self.env = env
        self.raw_ticks_last_step: int = 0
        self.total_raw_ticks: int = 0
        self.total_decision_steps: int = 0

    def _fast_forward_forced(
        self,
        obs: np.ndarray,
        terminated: bool,
        truncated: bool,
        info: dict[str, Any],
    ) -> tuple[np.ndarray, float, bool, bool, dict[str, Any], int]:
        extra_reward = 0.0
        extra_ticks = 0
        while not (terminated or truncated):
            mask = self.env.action_mask()
            if int(mask.sum()) > 1:
                break
            only_action = int(np.flatnonzero(mask)[0])
            obs, rew, terminated, truncated, info = self.env.step(only_action)
            extra_reward += rew
            extra_ticks += 1
        return obs, extra_reward, terminated, truncated, info, extra_ticks

    def reset(self, seed: int | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        """Reset underlying environment and advance until the first multi-choice state."""
        obs, info = self.env.reset(seed=seed)
        self.total_raw_ticks = 0
        self.total_decision_steps = 0
        obs, _, _, _, info, ticks = self._fast_forward_forced(obs, False, False, info)
        self.raw_ticks_last_step = ticks
        self.total_raw_ticks += ticks
        return obs, info

    def step(self, action: int) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        """Execute one agent decision and advance all subsequent single-action ticks."""
        self.total_decision_steps += 1
        obs, rew, terminated, truncated, info = self.env.step(int(action))
        obs, extra_rew, terminated, truncated, info, extra_ticks = self._fast_forward_forced(
            obs, terminated, truncated, info
        )
        self.raw_ticks_last_step = 1 + extra_ticks
        self.total_raw_ticks += self.raw_ticks_last_step
        return obs, float(rew + extra_rew), terminated, truncated, info

    def action_mask(self) -> np.ndarray:
        """Return valid action boolean mask from the wrapped environment."""
        return self.env.action_mask()

    def get_state_view(self) -> SimStateView:
        """Return observation-only state view from the wrapped environment."""
        return self.env.get_state_view()


class RunningMeanStd:
    """Tracks running observation mean & std with ``[-5, 5]`` clipping.

    Uses ``min_std=0.2`` so that all ``[0, 1]`` observations from ``SimStateView``
    stay strictly within ``[-5, 5]`` after normalization, guaranteeing exact parity
    between clipped PyTorch tensors and unclipped ``NumpyMLPPolicy.forward_logits``.
    """

    def __init__(
        self,
        shape: tuple[int, ...] = (OBS_DIM,),
        epsilon: float = 1e-4,
        min_std: float = 0.2,
        clip_range: float = 5.0,
    ) -> None:
        self.mean = np.zeros(shape, dtype=np.float64)
        self.var = np.ones(shape, dtype=np.float64)
        self.count = float(epsilon)
        self.min_std = float(min_std)
        self.clip_range = float(clip_range)

    def update(self, x: np.ndarray) -> None:
        """Update running mean and variance from a batch of observations."""
        arr = np.asarray(x, dtype=np.float64)
        if arr.ndim == 1:
            arr = arr[None, :]
        batch_mean = np.mean(arr, axis=0)
        batch_var = np.var(arr, axis=0)
        batch_count = float(arr.shape[0])

        delta = batch_mean - self.mean
        tot_count = self.count + batch_count
        new_mean = self.mean + delta * (batch_count / tot_count)
        m_a = self.var * self.count
        m_b = batch_var * batch_count
        m2 = m_a + m_b + np.square(delta) * (self.count * batch_count / tot_count)

        self.mean = new_mean
        self.var = m2 / tot_count
        self.count = tot_count

    @property
    def obs_mean(self) -> np.ndarray:
        return self.mean.astype(np.float32)

    @property
    def obs_std(self) -> np.ndarray:
        return np.maximum(np.sqrt(np.maximum(self.var, 0.0)), self.min_std).astype(np.float32)

    def normalize(self, obs: np.ndarray) -> np.ndarray:
        """Normalize observations and clip to ``[-clip_range, clip_range]``."""
        normed = (np.asarray(obs, dtype=np.float32) - self.obs_mean) / self.obs_std
        return np.clip(normed, -self.clip_range, self.clip_range).astype(np.float32)


def _ortho_init(layer: nn.Linear, std: float) -> nn.Linear:
    nn.init.orthogonal_(layer.weight, gain=std)
    nn.init.constant_(layer.bias, 0.0)
    return layer


class MaskedActorCritic(nn.Module):
    """Action-masked MLP Actor-Critic (28 -> 128 -> 128 -> 10 / 1, Tanh)."""

    def __init__(
        self,
        obs_dim: int = OBS_DIM,
        num_actions: int = NUM_ACTIONS,
        hidden_dim: int = 128,
    ) -> None:
        super().__init__()
        sqrt2 = math.sqrt(2.0)
        self.actor_fc0 = _ortho_init(nn.Linear(obs_dim, hidden_dim), sqrt2)
        self.actor_fc1 = _ortho_init(nn.Linear(hidden_dim, hidden_dim), sqrt2)
        self.actor_head = _ortho_init(nn.Linear(hidden_dim, num_actions), 0.01)

        self.critic = nn.Sequential(
            _ortho_init(nn.Linear(obs_dim, hidden_dim), sqrt2),
            nn.Tanh(),
            _ortho_init(nn.Linear(hidden_dim, hidden_dim), sqrt2),
            nn.Tanh(),
            _ortho_init(nn.Linear(hidden_dim, 1), 1.0),
        )

    def forward_actor(self, obs_t: torch.Tensor) -> torch.Tensor:
        """Return unmasked actor logits of shape ``(..., num_actions)``."""
        h0 = torch.tanh(self.actor_fc0(obs_t))
        h1 = torch.tanh(self.actor_fc1(h0))
        return self.actor_head(h1)

    def get_value(self, obs_t: torch.Tensor) -> torch.Tensor:
        """Return state value estimate of shape ``(...,)``."""
        return self.critic(obs_t).squeeze(-1)

    def get_action_and_value(
        self,
        obs_t: torch.Tensor,
        mask_t: torch.Tensor,
        action: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        """Compute masked action, log-prob, entropy, and state value."""
        logits = self.forward_actor(obs_t)
        masked_logits = torch.where(mask_t, logits, torch.full_like(logits, -1e9))
        dist = Categorical(logits=masked_logits)
        if action is None:
            action = dist.sample()
        return action, dist.log_prob(action), dist.entropy(), self.get_value(obs_t)

    def export_npz(
        self,
        path: str | Path,
        obs_mean: np.ndarray,
        obs_std: np.ndarray,
    ) -> Path:
        """Export actor weights and obs normalization stats to a ``.npz`` archive."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            out_path,
            W0=self.actor_fc0.weight.detach().cpu().numpy().T.astype(np.float32),
            b0=self.actor_fc0.bias.detach().cpu().numpy().astype(np.float32),
            W1=self.actor_fc1.weight.detach().cpu().numpy().T.astype(np.float32),
            b1=self.actor_fc1.bias.detach().cpu().numpy().astype(np.float32),
            W_pi=self.actor_head.weight.detach().cpu().numpy().T.astype(np.float32),
            b_pi=self.actor_head.bias.detach().cpu().numpy().astype(np.float32),
            obs_mean=np.asarray(obs_mean, dtype=np.float32),
            obs_std=np.asarray(obs_std, dtype=np.float32),
            activation=np.array("tanh"),
        )
        return out_path


def verify_npz_parity(
    model: MaskedActorCritic,
    npz_path: str | Path,
    obs_mean: np.ndarray,
    obs_std: np.ndarray,
    obs_batch: np.ndarray,
    clip_range: float = 5.0,
    atol: float = 1e-4,
) -> float:
    """Assert that ``NumpyMLPPolicy.from_npz(npz_path)`` matches PyTorch actor logits."""
    np_policy = NumpyMLPPolicy.from_npz(npz_path, deterministic=True)
    obs_arr = np.asarray(obs_batch, dtype=np.float32)
    if obs_arr.ndim == 1:
        obs_arr = obs_arr[None, :]

    mean_f = np.asarray(obs_mean, dtype=np.float32)
    std_f = np.asarray(obs_std, dtype=np.float32)
    normed = np.clip((obs_arr - mean_f) / std_f, -clip_range, clip_range).astype(np.float32)

    device = next(model.parameters()).device
    with torch.no_grad():
        torch_logits = model.forward_actor(torch.from_numpy(normed).to(device)).cpu().numpy()

    numpy_logits = np.stack([np_policy.forward_logits(o) for o in obs_arr], axis=0)
    max_diff = float(np.max(np.abs(torch_logits - numpy_logits)))
    if max_diff > atol:
        raise AssertionError(
            f"NumpyMLPPolicy logits diverged from PyTorch actor: max_diff={max_diff:.6g} > {atol}"
        )
    return max_diff


@dataclass
class PPOConfig:
    """Hyperparameters for Action-Masked PPO training on ``ZZZCombatEnv``."""

    total_decision_steps: int = 650_000
    num_envs: int = 8
    steps_per_env: int = 512
    minibatch_size: int = 256
    update_epochs: int = 6
    gamma: float = 0.995
    gae_lambda: float = 0.95
    lr_start: float = 3e-4
    lr_end: float = 3e-5
    ent_start: float = 0.018
    ent_end: float = 0.002
    clip_coef: float = 0.2
    vf_coef: float = 0.5
    max_grad_norm: float = 0.5
    eval_interval_steps: int = 65_000
    val_seeds: tuple[int, ...] = tuple(range(500, 520))
    seed: int = 42
    device: str = "cpu"
    hidden_dim: int = 128
    boss: str = "girtablullu"
    boss_yaml: str | None = None
    squad_yamls: tuple[str, ...] | None = None
    domain_randomization: bool = True


def _build_env(
    *,
    boss: str = "girtablullu",
    boss_yaml: str | Path | None = None,
    squad_yamls: Sequence[str | Path] | None = None,
    domain_randomization: bool = True,
) -> ZZZCombatEnv:
    if boss_yaml is not None:
        return load_env_from_yaml(
            boss_yaml,
            squad_yamls=squad_yamls,
            domain_randomization=domain_randomization,
        )
    return ZZZCombatEnv(boss=boss, domain_randomization=domain_randomization)


def evaluate_policy_on_env(
    policy_factory: Callable[[int], Policy],
    seeds: Iterable[int],
    domain_randomization: bool = True,
    boss: str = "girtablullu",
    boss_yaml: str | Path | None = None,
    squad_yamls: Sequence[str | Path] | None = None,
) -> dict[str, Any]:
    """Evaluate any ``Policy`` on the raw, unwrapped ``ZZZCombatEnv``."""
    env = _build_env(
        boss=boss,
        boss_yaml=boss_yaml,
        squad_yamls=squad_yamls,
        domain_randomization=domain_randomization,
    )
    episodes: list[dict[str, Any]] = []
    for s in seeds:
        env.reset(seed=int(s))
        policy = policy_factory(int(s))
        policy.reset()
        done = False
        info: dict[str, Any] = {}
        while not done:
            view = env.get_state_view()
            mask = env.action_mask()
            act = policy.select_action(view, mask)
            _, _, term, trunc, info = env.step(act)
            done = term or trunc
        ep = dict(info)
        ep["seed"] = int(s)
        episodes.append(ep)

    totals = np.array([e["total_score"] for e in episodes], dtype=np.float64)
    dmgs = np.array([e["damage_score"] for e in episodes], dtype=np.float64)
    ops = np.array([e["op_score"] for e in episodes], dtype=np.float64)

    return {
        "n_episodes": len(episodes),
        "domain_randomization": domain_randomization,
        "total_mean": float(np.mean(totals)),
        "total_std": float(np.std(totals)),
        "total_median": float(np.median(totals)),
        "total_min": float(np.min(totals)),
        "total_max": float(np.max(totals)),
        "damage_mean": float(np.mean(dmgs)),
        "damage_std": float(np.std(dmgs)),
        "op_mean": float(np.mean(ops)),
        "op_std": float(np.std(ops)),
        "episodes": episodes,
    }


def train_masked_ppo(
    out_model_path: str | Path,
    config: PPOConfig | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    """Train Action-Masked PPO and export the best ``NumpyMLPPolicy`` ``.npz`` checkpoint."""
    cfg = config or PPOConfig()
    out_path = Path(out_model_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_eval_path = out_path.with_name(f".{out_path.stem}_eval_tmp.npz")

    np.random.seed(cfg.seed)
    torch.manual_seed(cfg.seed)
    device = torch.device(cfg.device)

    envs = [
        DecisionStepWrapper(
            _build_env(
                boss=cfg.boss,
                boss_yaml=cfg.boss_yaml,
                squad_yamls=cfg.squad_yamls,
                domain_randomization=cfg.domain_randomization,
            )
        )
        for _ in range(cfg.num_envs)
    ]
    seed_rng = np.random.default_rng(cfg.seed)

    def _next_seed() -> int:
        return int(seed_rng.integers(10_000, 10_000_000))

    raw_obs = np.zeros((cfg.num_envs, OBS_DIM), dtype=np.float32)
    masks = np.zeros((cfg.num_envs, NUM_ACTIONS), dtype=bool)
    for i, env in enumerate(envs):
        o, _ = env.reset(seed=_next_seed())
        raw_obs[i] = o
        masks[i] = env.action_mask()

    rms = RunningMeanStd(shape=(OBS_DIM,), min_std=0.2, clip_range=5.0)
    rms.update(raw_obs)

    model = MaskedActorCritic(OBS_DIM, NUM_ACTIONS, hidden_dim=cfg.hidden_dim).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr_start, eps=1e-5)

    batch_size = cfg.num_envs * cfg.steps_per_env
    num_updates = max(1, math.ceil(cfg.total_decision_steps / batch_size))

    # Rollout buffers
    buf_obs = torch.zeros((cfg.steps_per_env, cfg.num_envs, OBS_DIM), dtype=torch.float32, device=device)
    buf_masks = torch.zeros((cfg.steps_per_env, cfg.num_envs, NUM_ACTIONS), dtype=torch.bool, device=device)
    buf_actions = torch.zeros((cfg.steps_per_env, cfg.num_envs), dtype=torch.long, device=device)
    buf_logprobs = torch.zeros((cfg.steps_per_env, cfg.num_envs), dtype=torch.float32, device=device)
    buf_rewards = torch.zeros((cfg.steps_per_env, cfg.num_envs), dtype=torch.float32, device=device)
    buf_dones = torch.zeros((cfg.steps_per_env, cfg.num_envs), dtype=torch.float32, device=device)
    buf_values = torch.zeros((cfg.steps_per_env, cfg.num_envs), dtype=torch.float32, device=device)

    next_done = np.zeros(cfg.num_envs, dtype=np.float32)
    global_steps = 0
    next_eval_step = cfg.eval_interval_steps
    best_val_score = -float("inf")
    best_val_metrics: dict[str, Any] = {}
    eval_history: list[dict[str, Any]] = []
    recent_ep_totals: list[float] = []
    t_start = time.perf_counter()

    for update in range(1, num_updates + 1):
        frac = (update - 1) / max(1, num_updates - 1)
        # Cosine LR annealing
        lr_now = cfg.lr_end + 0.5 * (cfg.lr_start - cfg.lr_end) * (1.0 + math.cos(math.pi * frac))
        for pg in optimizer.param_groups:
            pg["lr"] = lr_now
        # Linear entropy annealing
        ent_coef = cfg.ent_start + (cfg.ent_end - cfg.ent_start) * frac

        # --- Collect rollout ---
        model.eval()
        for step in range(cfg.steps_per_env):
            global_steps += cfg.num_envs
            rms.update(raw_obs)
            norm_obs = rms.normalize(raw_obs)

            obs_t = torch.from_numpy(norm_obs).to(device)
            mask_t = torch.from_numpy(masks).to(device)

            buf_obs[step] = obs_t
            buf_masks[step] = mask_t
            buf_dones[step] = torch.from_numpy(next_done).to(device)

            with torch.no_grad():
                action_t, logprob_t, _, value_t = model.get_action_and_value(obs_t, mask_t)

            buf_actions[step] = action_t
            buf_logprobs[step] = logprob_t
            buf_values[step] = value_t

            actions_np = action_t.cpu().numpy()
            next_done_step = np.zeros(cfg.num_envs, dtype=np.float32)

            for i, env in enumerate(envs):
                obs_i, rew_i, term_i, trunc_i, info_i = env.step(int(actions_np[i]))
                if term_i or trunc_i:
                    if trunc_i and not term_i:
                        with torch.no_grad():
                            term_norm = torch.from_numpy(rms.normalize(obs_i)).to(device).unsqueeze(0)
                            rew_i += cfg.gamma * float(model.get_value(term_norm).item())
                    recent_ep_totals.append(float(info_i["total_score"]))
                    if len(recent_ep_totals) > 50:
                        recent_ep_totals.pop(0)
                    obs_i, _ = env.reset(seed=_next_seed())
                    next_done_step[i] = 1.0
                buf_rewards[step, i] = rew_i
                raw_obs[i] = obs_i
                masks[i] = env.action_mask()

            next_done = next_done_step

        # --- Compute GAE ---
        with torch.no_grad():
            next_norm = torch.from_numpy(rms.normalize(raw_obs)).to(device)
            next_value = model.get_value(next_norm)
            advantages = torch.zeros_like(buf_rewards)
            lastgaelam = torch.zeros(cfg.num_envs, dtype=torch.float32, device=device)
            next_done_t = torch.from_numpy(next_done).to(device)
            for t in reversed(range(cfg.steps_per_env)):
                if t == cfg.steps_per_env - 1:
                    nextnonterminal = 1.0 - next_done_t
                    nextvalues = next_value
                else:
                    nextnonterminal = 1.0 - buf_dones[t + 1]
                    nextvalues = buf_values[t + 1]
                delta = buf_rewards[t] + cfg.gamma * nextvalues * nextnonterminal - buf_values[t]
                lastgaelam = delta + cfg.gamma * cfg.gae_lambda * nextnonterminal * lastgaelam
                advantages[t] = lastgaelam
            returns = advantages + buf_values

        # --- PPO Update ---
        model.train()
        b_obs = buf_obs.reshape(-1, OBS_DIM)
        b_masks = buf_masks.reshape(-1, NUM_ACTIONS)
        b_actions = buf_actions.reshape(-1)
        b_logprobs = buf_logprobs.reshape(-1)
        b_advantages = advantages.reshape(-1)
        b_returns = returns.reshape(-1)

        inds = np.arange(batch_size)
        last_pg_loss = 0.0
        last_v_loss = 0.0
        last_ent = 0.0
        last_kl = 0.0

        for _ in range(cfg.update_epochs):
            np.random.shuffle(inds)
            for start in range(0, batch_size, cfg.minibatch_size):
                mb_inds = inds[start : start + cfg.minibatch_size]
                _, newlogprob, entropy, newvalue = model.get_action_and_value(
                    b_obs[mb_inds], b_masks[mb_inds], b_actions[mb_inds]
                )
                logratio = newlogprob - b_logprobs[mb_inds]
                ratio = logratio.exp()

                with torch.no_grad():
                    approx_kl = ((ratio - 1.0) - logratio).mean()

                mb_adv = b_advantages[mb_inds]
                mb_adv = (mb_adv - mb_adv.mean()) / (mb_adv.std() + 1e-8)

                pg_loss1 = -mb_adv * ratio
                pg_loss2 = -mb_adv * torch.clamp(ratio, 1.0 - cfg.clip_coef, 1.0 + cfg.clip_coef)
                pg_loss = torch.max(pg_loss1, pg_loss2).mean()

                v_loss = 0.5 * ((newvalue - b_returns[mb_inds]) ** 2).mean()
                entropy_loss = entropy.mean()
                loss = pg_loss - ent_coef * entropy_loss + cfg.vf_coef * v_loss

                optimizer.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
                optimizer.step()

                last_pg_loss = float(pg_loss.item())
                last_v_loss = float(v_loss.item())
                last_ent = float(entropy_loss.item())
                last_kl = float(approx_kl.item())

        # --- Held-out Evaluation on RAW ZZZCombatEnv via exported NumpyMLPPolicy ---
        is_final = update == num_updates
        if global_steps >= next_eval_step or is_final:
            while next_eval_step <= global_steps:
                next_eval_step += cfg.eval_interval_steps

            obs_mean_snap = rms.obs_mean
            obs_std_snap = rms.obs_std
            model.export_npz(tmp_eval_path, obs_mean_snap, obs_std_snap)
            verify_npz_parity(model, tmp_eval_path, obs_mean_snap, obs_std_snap, raw_obs)

            val_res = evaluate_policy_on_env(
                lambda _s, p=tmp_eval_path: NumpyMLPPolicy.from_npz(p, deterministic=True),
                cfg.val_seeds,
                domain_randomization=cfg.domain_randomization,
                boss=cfg.boss,
                boss_yaml=cfg.boss_yaml,
                squad_yamls=cfg.squad_yamls,
            )
            elapsed = time.perf_counter() - t_start
            is_best = val_res["total_mean"] > best_val_score
            if is_best:
                best_val_score = val_res["total_mean"]
                model.export_npz(out_path, obs_mean_snap, obs_std_snap)
                best_val_metrics = {
                    "step": global_steps,
                    "total_mean": val_res["total_mean"],
                    "total_std": val_res["total_std"],
                    "damage_mean": val_res["damage_mean"],
                    "op_mean": val_res["op_mean"],
                }

            rec = {
                "update": update,
                "decision_steps": global_steps,
                "elapsed_sec": round(elapsed, 2),
                "steps_per_sec": round(global_steps / max(elapsed, 1e-6), 1),
                "lr": round(lr_now, 7),
                "ent_coef": round(ent_coef, 5),
                "rollout_ep_mean": round(float(np.mean(recent_ep_totals)), 2) if recent_ep_totals else 0.0,
                "val_total_mean": round(val_res["total_mean"], 2),
                "val_total_std": round(val_res["total_std"], 2),
                "val_damage_mean": round(val_res["damage_mean"], 2),
                "val_op_mean": round(val_res["op_mean"], 2),
                "pg_loss": round(last_pg_loss, 5),
                "v_loss": round(last_v_loss, 4),
                "entropy": round(last_ent, 4),
                "approx_kl": round(last_kl, 5),
                "is_best": is_best,
            }
            eval_history.append(rec)
            if verbose:
                star = " *BEST*" if is_best else ""
                print(
                    f"[PPO upd {update:3d}/{num_updates} | {global_steps:7d} steps | {elapsed:5.1f}s] "
                    f"Val Total: {val_res['total_mean']:8.1f} +/- {val_res['total_std']:6.1f} "
                    f"(Dmg: {val_res['damage_mean']:8.1f}, Op: {val_res['op_mean']:6.1f}) "
                    f"| ent={last_ent:.3f} kl={last_kl:.4f}{star}",
                    flush=True,
                )

    if tmp_eval_path.exists():
        tmp_eval_path.unlink()

    total_elapsed = time.perf_counter() - t_start
    return {
        "config": asdict(cfg),
        "out_model_path": str(out_path),
        "total_decision_steps": global_steps,
        "elapsed_sec": round(total_elapsed, 2),
        "best_val": best_val_metrics,
        "eval_history": eval_history,
    }
