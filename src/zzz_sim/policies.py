"""Policies for ``zzz_sim``: RandomMasked, GreedyBasic, V5Specialist, and pure-NumPy MLP."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np

from zzz_sim.schema import Action, AgentId, OBS_DIM, SimStateView


class Policy(Protocol):
    """Unified policy interface over ``SimStateView`` + ``action_mask``."""

    def reset(self) -> None:
        ...

    def select_action(self, state: SimStateView, mask: np.ndarray) -> int:
        ...


class RandomMaskedPolicy:
    """Uniformly samples valid actions from ``action_mask()``."""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = np.random.default_rng(seed)

    def reset(self) -> None:
        pass

    def select_action(self, state: SimStateView, mask: np.ndarray) -> int:
        valid = np.flatnonzero(mask)
        if valid.size == 0:
            return int(Action.BASIC)
        return int(self._rng.choice(valid))


class GreedyBasicPolicy:
    """Blind greedy baseline: spams ULT/HEAVY/EX/BASIC on whoever is active, rare switches."""

    def __init__(self, seed: int | None = None, switch_prob: float = 0.015) -> None:
        self._rng = np.random.default_rng(seed)
        self._switch_prob = switch_prob

    def reset(self) -> None:
        pass

    def select_action(self, state: SimStateView, mask: np.ndarray) -> int:
        if state.chain_qte_active:
            return int(Action.CHAIN_ACCEPT if mask[Action.CHAIN_ACCEPT] else Action.CHAIN_CANCEL)
        if mask[Action.ULT]:
            return int(Action.ULT)
        if mask[Action.HEAVY]:
            return int(Action.HEAVY)
        if mask[Action.EX]:
            return int(Action.EX)
        if state.swap_ready and float(self._rng.random()) < self._switch_prob:
            switch_opts = [
                a for a in (Action.SWITCH_JANE, Action.SWITCH_VERINA, Action.SWITCH_REMIELLE) if mask[a]
            ]
            if switch_opts:
                return int(self._rng.choice(switch_opts))
        return int(Action.BASIC)


class V5SpecialistPolicy:
    """Faithful Sim-to-Real port of ``scripts/run_girtablullu_specialist.py`` v5.

    Uses ONLY ``SimStateView`` and ``action_mask()`` (zero privileged simulator info).
    """

    def __init__(self) -> None:
        self.remielle_must_fly: bool = True
        self.remielle_heavies_this_visit: int = 0
        self.remielle_did_flight_this_visit: bool = False
        self._last_agent: AgentId | None = None
        self._prev_time_on_agent: float = 0.0
        self._time_since_remielle_visit: float = 0.0

    def reset(self) -> None:
        self.remielle_must_fly = True
        self.remielle_heavies_this_visit = 0
        self.remielle_did_flight_this_visit = False
        self._last_agent = None
        self._prev_time_on_agent = 0.0
        self._time_since_remielle_visit = 0.0

    def select_action(self, state: SimStateView, mask: np.ndarray) -> int:
        if state.remielle_flying_verified:
            self.remielle_must_fly = False

        if state.active_agent != self._last_agent or state.time_on_agent < self._prev_time_on_agent - 0.05:
            self.remielle_heavies_this_visit = 0
            self.remielle_did_flight_this_visit = False
        self._last_agent = state.active_agent
        self._prev_time_on_agent = state.time_on_agent

        if state.active_agent == "remielle":
            self._time_since_remielle_visit = 0.0
        else:
            self._time_since_remielle_visit += 0.1

        # 1. Manual Chain QTE (middle-click cancel if Remielle 1P has orbs or must fly)
        if state.chain_qte_active:
            if (
                state.active_agent == "remielle"
                and (state.remielle_orbs >= 1 or self.remielle_must_fly)
                and mask[Action.CHAIN_CANCEL]
            ):
                return int(Action.CHAIN_CANCEL)
            if mask[Action.CHAIN_ACCEPT]:
                return int(Action.CHAIN_ACCEPT)
            return int(Action.CHAIN_CANCEL)

        # 2. Q-ready Ult (suppressed during parry strings & Barrier X-flash burst window!)
        if state.q_ready and mask[Action.ULT]:
            in_parry_window = state.time_since_yellow_parry < 3.5
            in_barrier_x_window = state.boss_barrier_active and (state.barrier_elapsed < 10.5)
            if not (in_parry_window or in_barrier_x_window):
                return int(Action.ULT)

        # 3. Quick Assist switch
        if state.quick_assist_ready:
            rem_busy = state.active_agent == "remielle" and (
                state.remielle_orbs >= 1 or self.remielle_must_fly
            )
            if not rem_busy:
                if state.active_agent == "verina":
                    rem_want = (state.remielle_orbs >= 3 or self.remielle_must_fly) and (
                        state.remielle_blocked_cd <= 0.0
                    )
                    if rem_want and mask[Action.SWITCH_REMIELLE]:
                        return int(Action.SWITCH_REMIELLE)
                    if mask[Action.SWITCH_JANE]:
                        return int(Action.SWITCH_JANE)
                elif state.active_agent == "remielle" and mask[Action.SWITCH_JANE]:
                    return int(Action.SWITCH_JANE)

        near_stun = (not state.boss_stunned) and (state.boss_daze_ratio >= 0.85)
        agent = state.active_agent

        if agent == "remielle":
            # (A) Cash out Voidflare orbs via Double Heavy BEFORE Hold-E flight
            if (
                mask[Action.HEAVY]
                and self.remielle_heavies_this_visit < 2
                and not near_stun
            ):
                self.remielle_heavies_this_visit += 1
                return int(Action.HEAVY)

            # (B) Enter 相變時流 off-field flight
            should_fly = (
                not self.remielle_did_flight_this_visit
                and not near_stun
                and (
                    self.remielle_must_fly
                    or state.remielle_fuhui_full
                    or self.remielle_heavies_this_visit >= 1
                )
            )
            if should_fly and mask[Action.REMIELLE_FLY]:
                self.remielle_did_flight_this_visit = True
                self.remielle_must_fly = False
                return int(Action.REMIELLE_FLY)

            # (C) Near stun: crisp taps pop Chain QTE
            if near_stun:
                return int(Action.EX if mask[Action.EX] else Action.BASIC)

            # (D) Don't linger grounded on Remielle
            if state.time_on_agent >= 2.2 and state.swap_ready:
                if state.vortex_age >= 13.0 and mask[Action.SWITCH_VERINA]:
                    return int(Action.SWITCH_VERINA)
                if mask[Action.SWITCH_JANE]:
                    return int(Action.SWITCH_JANE)

            return int(Action.BASIC)

        if agent == "verina":
            # (0) Urgent pre-stun remielle_must_fly
            if (
                self.remielle_must_fly
                and state.time_on_agent >= 0.6
                and state.remielle_blocked_cd <= 0.0
                and mask[Action.SWITCH_REMIELLE]
            ):
                return int(Action.SWITCH_REMIELLE)

            # (A) Verina Vortex Cooldown Guard
            need_vortex = (state.vortex_age >= 9.5) or (state.ex_ready and state.vortex_age >= 7.0)
            if need_vortex and mask[Action.EX] and state.time_on_agent < 1.5:
                return int(Action.EX)

            # (B) Clean exit when swap_ready
            if ((not need_vortex and state.time_on_agent >= 0.25) or state.time_on_agent >= 1.5) and state.swap_ready:
                rem_want = (state.remielle_orbs >= 3 or self.remielle_must_fly) and (
                    state.remielle_blocked_cd <= 0.0
                )
                if rem_want and mask[Action.SWITCH_REMIELLE]:
                    return int(Action.SWITCH_REMIELLE)
                if mask[Action.SWITCH_JANE]:
                    return int(Action.SWITCH_JANE)

            return int(Action.BASIC)

        # agent == "jane"
        # (0) Urgent pre-stun remielle_must_fly
        if (
            self.remielle_must_fly
            and state.time_on_agent >= 1.1
            and state.remielle_blocked_cd <= 0.0
            and not near_stun
            and mask[Action.SWITCH_REMIELLE]
        ):
            return int(Action.SWITCH_REMIELLE)

        # (A) Off-field Remielle nuke + safe heartbeat
        rem_actively_flying = state.remielle_flying_verified or (state.time_since_flight < 14.0)
        remielle_nuke_ready = (
            (state.remielle_orbs >= 3 and state.time_on_agent >= 1.8)
            or (
                state.remielle_orbs >= 2
                and not state.remielle_fuhui_full
                and state.time_on_agent >= 2.8
            )
            or (
                not rem_actively_flying
                and self._time_since_remielle_visit >= 15.0
                and state.time_on_agent >= 2.8
                and not near_stun
            )
        )
        if (
            remielle_nuke_ready
            and state.remielle_blocked_cd <= 0.0
            and state.time_since_flight >= 3.5
            and mask[Action.SWITCH_REMIELLE]
        ):
            return int(Action.SWITCH_REMIELLE)

        # (B) Refresh Verina Wide Vortex every 13.0s
        if (
            state.vortex_age >= 13.0
            and state.time_on_agent >= 2.8
            and not near_stun
            and mask[Action.SWITCH_VERINA]
        ):
            return int(Action.SWITCH_VERINA)

        # (C) Near stun: crisp taps pop Chain QTE
        if near_stun:
            return int(Action.EX if mask[Action.EX] else Action.BASIC)

        # (D) Jane EX
        if mask[Action.EX]:
            return int(Action.EX)

        # (E) Jane Salchow Jump
        if mask[Action.HEAVY]:
            return int(Action.HEAVY)

        return int(Action.BASIC)


class NumpyMLPPolicy:
    """Pure-NumPy 2-hidden-layer MLP policy for ultra-fast masked inference (<0.05 ms)."""

    def __init__(
        self,
        W0: np.ndarray,
        b0: np.ndarray,
        W1: np.ndarray,
        b1: np.ndarray,
        W_pi: np.ndarray,
        b_pi: np.ndarray,
        obs_mean: np.ndarray | None = None,
        obs_std: np.ndarray | None = None,
        activation: str = "tanh",
        deterministic: bool = True,
        seed: int | None = None,
    ) -> None:
        self.W0 = np.asarray(W0, dtype=np.float32)
        self.b0 = np.asarray(b0, dtype=np.float32)
        self.W1 = np.asarray(W1, dtype=np.float32)
        self.b1 = np.asarray(b1, dtype=np.float32)
        self.W_pi = np.asarray(W_pi, dtype=np.float32)
        self.b_pi = np.asarray(b_pi, dtype=np.float32)
        self.obs_mean = (
            np.asarray(obs_mean, dtype=np.float32)
            if obs_mean is not None
            else np.zeros(OBS_DIM, dtype=np.float32)
        )
        self.obs_std = (
            np.asarray(obs_std, dtype=np.float32)
            if obs_std is not None
            else np.ones(OBS_DIM, dtype=np.float32)
        )
        self.obs_std = np.where(self.obs_std > 1e-6, self.obs_std, 1.0).astype(np.float32)
        self.activation = activation
        self.deterministic = deterministic
        self._rng = np.random.default_rng(seed)

    @classmethod
    def from_npz(
        cls,
        path: str | Path,
        deterministic: bool = True,
        seed: int | None = None,
    ) -> NumpyMLPPolicy:
        """Load MLP weights from a ``.npz`` archive."""
        with np.load(path, allow_pickle=False) as data:
            act = str(data["activation"].item()) if "activation" in data else "tanh"
            return cls(
                W0=data["W0"],
                b0=data["b0"],
                W1=data["W1"],
                b1=data["b1"],
                W_pi=data["W_pi"],
                b_pi=data["b_pi"],
                obs_mean=data["obs_mean"] if "obs_mean" in data else None,
                obs_std=data["obs_std"] if "obs_std" in data else None,
                activation=act,
                deterministic=deterministic,
                seed=seed,
            )

    def reset(self) -> None:
        pass

    def forward_logits(self, obs: np.ndarray) -> np.ndarray:
        """Run forward pass on normalized 28-D observation -> 10 action logits."""
        x = (np.asarray(obs, dtype=np.float32) - self.obs_mean) / self.obs_std
        z0 = x @ self.W0 + self.b0
        h0 = np.tanh(z0) if self.activation == "tanh" else np.maximum(0.0, z0)
        z1 = h0 @ self.W1 + self.b1
        h1 = np.tanh(z1) if self.activation == "tanh" else np.maximum(0.0, z1)
        return h1 @ self.W_pi + self.b_pi

    def select_action_from_obs(self, obs: np.ndarray, mask: np.ndarray) -> int:
        """Select a valid action directly from a 28-D observation vector and boolean mask."""
        logits = self.forward_logits(obs)
        masked_logits = np.where(mask, logits, -1e9)
        if self.deterministic:
            return int(np.argmax(masked_logits))
        shifted = masked_logits - np.max(masked_logits)
        probs = np.exp(shifted) * mask.astype(np.float32)
        total = float(np.sum(probs))
        if total <= 0.0:
            valid = np.flatnonzero(mask)
            return int(self._rng.choice(valid)) if valid.size else int(Action.BASIC)
        probs /= total
        return int(self._rng.choice(len(probs), p=probs))

    def select_action(self, state: SimStateView, mask: np.ndarray) -> int:
        """Select a valid action from ``SimStateView`` and boolean mask."""
        return self.select_action_from_obs(state.to_obs(), mask)
