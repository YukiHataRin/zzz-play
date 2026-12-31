"""Train and benchmark Action-Masked PPO vs V5SpecialistPolicy on ZZZCombatEnv."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

import numpy as np

from zzz_sim import (
    NUM_ACTIONS,
    OBS_DIM,
    GreedyBasicPolicy,
    NumpyMLPPolicy,
    Policy,
    RandomMaskedPolicy,
    V5SpecialistPolicy,
    ZZZCombatEnv,
    load_env_from_yaml,
    load_train_config,
)

DEFAULT_MODEL_PATH = Path(r"C:\Users\user\zzz-play\models\girtablullu_ppo_best.npz")
DEFAULT_RESULTS_JSON = Path(
    r"C:\Users\user\.gemini\antigravity\brain\6e6ba87f-c6db-4bd3-89ee-b2d5f31ca866\scratch\ppo_training_results.json"
)
TEST_SEEDS = tuple(range(1000, 1050))


def _make_env(
    *,
    domain_randomization: bool = True,
    boss: str = "girtablullu",
    boss_yaml: str | Path | None = None,
    squad_yamls: Sequence[str | Path] | None = None,
) -> ZZZCombatEnv:
    if boss_yaml is not None:
        return load_env_from_yaml(
            boss_yaml,
            squad_yamls=squad_yamls,
            domain_randomization=domain_randomization,
        )
    return ZZZCombatEnv(boss=boss, domain_randomization=domain_randomization)


def evaluate_policy(
    policy_factory: Callable[[int], Policy],
    seeds: Iterable[int],
    domain_randomization: bool = True,
    boss: str = "girtablullu",
    boss_yaml: str | Path | None = None,
    squad_yamls: Sequence[str | Path] | None = None,
) -> dict[str, Any]:
    """Run deterministic/seeded evaluation on raw unwrapped ZZZCombatEnv."""
    env = _make_env(
        domain_randomization=domain_randomization,
        boss=boss,
        boss_yaml=boss_yaml,
        squad_yamls=squad_yamls,
    )
    episodes: list[dict[str, Any]] = []
    for s in seeds:
        env.reset(seed=int(s))
        pol = policy_factory(int(s))
        pol.reset()
        done = False
        info: dict[str, Any] = {}
        while not done:
            act = pol.select_action(env.get_state_view(), env.action_mask())
            _, _, term, trunc, info = env.step(act)
            done = term or trunc
        ep = dict(info)
        ep["seed"] = int(s)
        episodes.append(ep)

    totals = np.array([e["total_score"] for e in episodes], dtype=np.float64)
    dmgs = np.array([e["damage_score"] for e in episodes], dtype=np.float64)
    ops = np.array([e["op_score"] for e in episodes], dtype=np.float64)

    def _mean(fn: Callable[[dict[str, Any]], float]) -> float:
        return float(np.mean([fn(e) for e in episodes]))

    telemetry = {
        "flights": _mean(lambda e: e["remielle_flights"]),
        "parries": _mean(lambda e: e["parries"]),
        "x_parries": _mean(lambda e: e["x_parries"]),
        "dodges": _mean(lambda e: e["dodges"]),
        "ults_total": _mean(lambda e: sum(e["ults_cast"].values())),
        "ults_remielle": _mean(lambda e: e["ults_cast"]["remielle"]),
        "ults_jane": _mean(lambda e: e["ults_cast"]["jane"]),
        "ults_verina": _mean(lambda e: e["ults_cast"]["verina"]),
        "rem_heavies": _mean(lambda e: e["heavy_casts"]["remielle"]),
        "jane_heavies": _mean(lambda e: e["heavy_casts"]["jane"]),
        "ex_remielle": _mean(lambda e: e["ex_casts"]["remielle"]),
        "ex_jane": _mean(lambda e: e["ex_casts"]["jane"]),
        "ex_verina": _mean(lambda e: e["ex_casts"]["verina"]),
        "chains": _mean(lambda e: e["chains"]),
        "chain_cancels": _mean(lambda e: e["chain_cancels"]),
        "switches": _mean(lambda e: e["switches"]),
        "quick_assists": _mean(lambda e: e["quick_assists"]),
        "blocked_swaps": _mean(lambda e: e["remielle_blocked_swaps"]),
        "ults_deferred_barrier": _mean(lambda e: e["ults_deferred_barrier"]),
        "missed_parries_in_cutscene": _mean(lambda e: e["missed_parries_in_cutscene"]),
        "assaults": _mean(lambda e: e["assaults"]),
        "disorders": _mean(lambda e: e["disorders"]),
        "barrier_breaks": _mean(lambda e: e["barrier_breaks"]),
        "remielle_tick_share": _mean(lambda e: e["agent_ticks"]["remielle"] / max(1, e["ticks"])),
        "jane_tick_share": _mean(lambda e: e["agent_ticks"]["jane"] / max(1, e["ticks"])),
        "verina_tick_share": _mean(lambda e: e["agent_ticks"]["verina"] / max(1, e["ticks"])),
    }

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
        "telemetry": {k: round(v, 3) for k, v in telemetry.items()},
        "per_seed_totals": [float(x) for x in totals],
        "per_seed_damages": [float(x) for x in dmgs],
        "per_seed_ops": [float(x) for x in ops],
    }


def benchmark_numpy_inference(model_path: Path, n_calls: int = 10_000) -> float:
    """Measure pure-NumPy NumpyMLPPolicy inference latency in ms/step."""
    pol = NumpyMLPPolicy.from_npz(model_path, deterministic=True)
    rng = np.random.default_rng(123)
    obs = rng.uniform(0.0, 1.0, size=OBS_DIM).astype(np.float32)
    mask = np.ones(NUM_ACTIONS, dtype=bool)
    mask[8:] = False

    for _ in range(200):
        pol.select_action_from_obs(obs, mask)

    t0 = time.perf_counter()
    for _ in range(n_calls):
        pol.select_action_from_obs(obs, mask)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return elapsed_ms / n_calls


def print_benchmark_summary(
    test_results: dict[str, dict[str, Any]],
    nominal_results: dict[str, dict[str, Any]],
    inference_ms: float,
) -> dict[str, Any]:
    """Print apples-to-apples tables and compute PPO vs V5 head-to-head metrics."""
    print("\n=== 50-Seed Unseen Test Benchmark (seeds 1000..1049, domain_randomization=True) ===")
    header = (
        f"{'Policy':<20} | {'Total Mean +/- Std':>21} | {'Median':>8} | "
        f"{'Min..Max':>17} | {'Damage':>9} | {'Op':>7}"
    )
    print(header)
    print("-" * len(header))
    for name, res in test_results.items():
        tot_str = f"{res['total_mean']:8.1f} +/- {res['total_std']:6.1f}"
        rng_str = f"{res['total_min']:7.0f}..{res['total_max']:7.0f}"
        print(
            f"{name:<20} | {tot_str:>21} | {res['total_median']:8.1f} | "
            f"{rng_str:>17} | {res['damage_mean']:9.1f} | {res['op_mean']:7.1f}"
        )

    ppo_scores = np.array(test_results["PPO_MLP"]["per_seed_totals"])
    v5_scores = np.array(test_results["V5Specialist"]["per_seed_totals"])
    deltas = ppo_scores - v5_scores
    wins = int(np.sum(ppo_scores > v5_scores))
    ties = int(np.sum(ppo_scores == v5_scores))
    win_rate = wins / len(ppo_scores) * 100.0
    mean_delta = float(np.mean(deltas))

    print("\n=== Head-to-Head: PPO_MLP vs V5Specialist (50 Unseen Seeds) ===")
    print(
        f"Win Rate: {wins}/{len(ppo_scores)} ({win_rate:.1f}%, ties={ties}) | "
        f"Mean Delta: {mean_delta:+.1f} pts | Median Delta: {float(np.median(deltas)):+.1f} pts | "
        f"Delta Min..Max: {float(np.min(deltas)):+.1f} .. {float(np.max(deltas)):+.1f}"
    )

    print("\n=== Nominal Deterministic Benchmark (domain_randomization=False) ===")
    for name, res in nominal_results.items():
        print(
            f"{name:<20}: Total={res['total_mean']:8.1f} "
            f"(Dmg={res['damage_mean']:8.1f}, Op={res['op_mean']:6.1f})"
        )

    print("\n=== Behavioral Telemetry Comparison (50-Seed Mean) ===")
    t_keys = [
        "flights",
        "parries",
        "x_parries",
        "ults_total",
        "ults_remielle",
        "ults_jane",
        "ults_verina",
        "rem_heavies",
        "jane_heavies",
        "chains",
        "chain_cancels",
        "switches",
        "blocked_swaps",
        "ults_deferred_barrier",
        "missed_parries_in_cutscene",
        "assaults",
        "disorders",
        "remielle_tick_share",
        "jane_tick_share",
        "verina_tick_share",
    ]
    print(f"{'Metric':<28} | {'V5Specialist':>12} | {'PPO_MLP':>12} | {'Delta':>10}")
    print("-" * 71)
    v5_tel = test_results["V5Specialist"]["telemetry"]
    ppo_tel = test_results["PPO_MLP"]["telemetry"]
    for k in t_keys:
        v5_v = v5_tel[k]
        ppo_v = ppo_tel[k]
        if "share" in k:
            print(
                f"{k:<28} | {v5_v*100:11.2f}% | {ppo_v*100:11.2f}% | {(ppo_v-v5_v)*100:+9.2f}%"
            )
        else:
            print(f"{k:<28} | {v5_v:12.2f} | {ppo_v:12.2f} | {ppo_v-v5_v:+10.2f}")

    print(f"\nPure-NumPy Inference Speed (10,000 calls): {inference_ms:.4f} ms/step")

    return {
        "wins": wins,
        "ties": ties,
        "total_seeds": int(len(ppo_scores)),
        "win_rate_pct": round(win_rate, 2),
        "mean_delta": round(mean_delta, 2),
        "median_delta": round(float(np.median(deltas)), 2),
        "min_delta": round(float(np.min(deltas)), 2),
        "max_delta": round(float(np.max(deltas)), 2),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train & benchmark Masked PPO on ZZZCombatEnv")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to YAML training & evaluation config (e.g. configs/sim/train_ppo.yaml)",
    )
    parser.add_argument("--steps", type=int, default=None, help="Total decision steps to train")
    parser.add_argument("--seed", type=int, default=None, help="Random seed")
    parser.add_argument("--device", type=str, default=None, choices=("cpu", "cuda"))
    parser.add_argument(
        "--boss",
        type=str,
        default=None,
        choices=("girtablullu", "typhoon_destroyer"),
        help="Deadly Assault Boss ID to train/evaluate on",
    )
    parser.add_argument(
        "--boss-yaml",
        type=Path,
        default=None,
        help="Path to ModularBossSpec YAML config (overrides --boss)",
    )
    parser.add_argument(
        "--out-model",
        type=Path,
        default=None,
        help="Path to save best pure-NumPy .npz policy",
    )
    parser.add_argument(
        "--results-json",
        type=Path,
        default=None,
        help="Path to save full training & evaluation JSON",
    )
    parser.add_argument(
        "--eval-only",
        action="store_true",
        help="Skip training and evaluate existing --out-model .npz checkpoint",
    )
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    yaml_cfg: dict[str, Any] = load_train_config(args.config) if args.config else {}
    ppo_yaml = dict(yaml_cfg.get("ppo") or {})
    eval_yaml = dict(yaml_cfg.get("eval") or {})

    boss = args.boss or "girtablullu"
    boss_yaml: str | Path | None = args.boss_yaml
    if boss_yaml is None and args.boss is None and yaml_cfg.get("boss_yaml"):
        boss_yaml = yaml_cfg["boss_yaml"]
    squad_yamls: list[str] | None = yaml_cfg.get("squad_yamls")
    domain_rand = bool(yaml_cfg.get("domain_randomization", True))

    out_model = args.out_model or (
        Path(yaml_cfg["out_model_path"]) if yaml_cfg.get("out_model_path") else DEFAULT_MODEL_PATH
    )
    results_json = args.results_json or (
        Path(yaml_cfg["results_json"]) if yaml_cfg.get("results_json") else DEFAULT_RESULTS_JSON
    )

    test_seeds_start = int(eval_yaml.get("test_seeds_start", TEST_SEEDS[0]))
    test_seeds_count = int(eval_yaml.get("test_seeds_count", len(TEST_SEEDS)))
    test_seeds = tuple(range(test_seeds_start, test_seeds_start + test_seeds_count))
    benchmark_calls = int(eval_yaml.get("benchmark_calls", 10_000))

    training_summary: dict[str, Any] | None = None

    if not args.eval_only:
        from zzz_sim.rl.ppo import PPOConfig, train_masked_ppo

        ppo_kwargs: dict[str, Any] = dict(ppo_yaml)
        if "val_seeds" in ppo_kwargs:
            ppo_kwargs["val_seeds"] = tuple(int(s) for s in ppo_kwargs["val_seeds"])
        if args.steps is not None:
            ppo_kwargs["total_decision_steps"] = args.steps
        if args.seed is not None:
            ppo_kwargs["seed"] = args.seed
        if args.device is not None:
            ppo_kwargs["device"] = args.device
        ppo_kwargs["boss"] = boss
        ppo_kwargs["boss_yaml"] = str(boss_yaml) if boss_yaml is not None else None
        ppo_kwargs["squad_yamls"] = tuple(squad_yamls) if squad_yamls is not None else None
        ppo_kwargs["domain_randomization"] = domain_rand

        cfg = PPOConfig(**ppo_kwargs)
        print(
            f"Training Action-Masked PPO for {cfg.total_decision_steps:,} decision steps "
            f"(device={cfg.device}, seed={cfg.seed}, boss={boss_yaml or boss}) -> {out_model}",
            flush=True,
        )
        training_summary = train_masked_ppo(out_model, config=cfg, verbose=True)

    if not out_model.exists():
        raise FileNotFoundError(f"Model checkpoint not found: {out_model}")

    policies: dict[str, Callable[[int], Policy]] = {
        "RandomMasked": lambda s: RandomMaskedPolicy(seed=s),
        "GreedyBasic": lambda s: GreedyBasicPolicy(seed=s),
        "V5Specialist": lambda _s: V5SpecialistPolicy(),
        "PPO_MLP": lambda _s: NumpyMLPPolicy.from_npz(out_model, deterministic=True),
    }

    test_results = {
        name: evaluate_policy(
            fn,
            test_seeds,
            domain_randomization=domain_rand,
            boss=boss,
            boss_yaml=boss_yaml,
            squad_yamls=squad_yamls,
        )
        for name, fn in policies.items()
    }
    nominal_results = {
        name: evaluate_policy(
            fn,
            (0,),
            domain_randomization=False,
            boss=boss,
            boss_yaml=boss_yaml,
            squad_yamls=squad_yamls,
        )
        for name, fn in policies.items()
    }
    inference_ms = benchmark_numpy_inference(out_model, n_calls=benchmark_calls)
    h2h = print_benchmark_summary(test_results, nominal_results, inference_ms)

    out_payload = {
        "model_path": str(out_model),
        "boss": boss,
        "boss_yaml": str(boss_yaml) if boss_yaml is not None else None,
        "training": training_summary,
        "test_seeds_1000_1049": test_results,
        "nominal_dr_false": nominal_results,
        "head_to_head_vs_v5": h2h,
        "numpy_inference_ms_per_step": round(inference_ms, 5),
    }
    results_json.parent.mkdir(parents=True, exist_ok=True)
    results_json.write_text(json.dumps(out_payload, indent=2), encoding="utf-8")
    print(f"\nSaved full results JSON to: {results_json}")


if __name__ == "__main__":
    main()
