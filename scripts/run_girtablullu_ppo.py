"""Sim-to-Real Live Runner: Pure-NumPy Masked PPO on Deadly Assault Room 3 (Girtablullu).

Deploys the 88 KB pure-NumPy PPO policy (`models/girtablullu_ppo_best.npz`) directly onto
Zenless Zone Zero Deadly Assault Room 3 (基塔布魯, M6 Remielle + Jane + Verina) using the
exact same pure-pixel perception, reflex flash shield, and macro execution primitives as
`run_girtablullu_specialist.py` (v5), with ZERO PyTorch dependency.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from run_girtablullu_specialist import (  # noqa: E402
    _check_flash_allowed,
    _do_red_dodge,
    _do_yellow_parry,
    _do_yellow_x_parry,
    _enter_remielle_flight,
    _handle_flash_sig,
    _hold_input_interruptible,
    _sprint_gap_close,
    _switch_to,
    _switch_to_remielle_checked,
    _wait_remielle_landing,
)
from zzz_combat.controller import WindowsBackend  # noqa: E402
from zzz_combat.hud_sensors import AgentId, HudReading, read_remielle_squad_hud  # noqa: E402
from zzz_combat.models import CombatSignal  # noqa: E402
from zzz_combat.vision import (  # noqa: E402
    detect_battle_end,
    detect_chain_attack,
    detect_girtablullu_chain,
    detect_girtablullu_flash,
    pick_chain_attack_key,
)
from zzz_sim.policies import NumpyMLPPolicy  # noqa: E402
from zzz_sim.schema import Action, SimStateView, compute_action_mask  # noqa: E402

DEFAULT_MODEL_PATH = r"C:\Users\user\zzz-play\models\girtablullu_ppo_best.npz"

# Keep imports visibly exercised by callers/linters matching v5 primitive set
_V5_PRIMITIVES = (
    _do_red_dodge,
    _do_yellow_parry,
    _do_yellow_x_parry,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for live PPO deployment."""
    parser = argparse.ArgumentParser(
        description="Sim-to-Real Pure-NumPy PPO Runner for Girtablullu (M6 Remielle + Jane + Verina)"
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL_PATH,
        help=f"Path to pure-NumPy PPO .npz weights (default: {DEFAULT_MODEL_PATH}).",
    )
    parser.add_argument("--max-seconds", type=float, default=230.0)
    parser.add_argument("--failsafe-px", type=int, default=10)
    parser.add_argument(
        "--deterministic",
        dest="deterministic",
        action="store_true",
        default=True,
        help="Select argmax masked action (default).",
    )
    parser.add_argument(
        "--stochastic",
        dest="deterministic",
        action="store_false",
        help="Sample masked actions stochastically from policy probabilities.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run live masked-PPO combat loop against ZZZ Deadly Assault Room 3."""
    args = parse_args(argv)
    policy = NumpyMLPPolicy.from_npz(args.model, deterministic=args.deterministic)
    policy.reset()

    backend = WindowsBackend()
    backend.focus_window()
    time.sleep(0.08)

    # Wait out the opening black-letterbox spawn camera so t=0.0s aligns with HUD appearance!
    intro_deadline = time.monotonic() + 4.0
    while time.monotonic() < intro_deadline:
        intro_hud = read_remielle_squad_hud(backend.capture_half().data)
        if not intro_hud.in_cutscene:
            break
        time.sleep(0.04)

    start = time.monotonic()
    # Boss Girtablullu takes ~3.5s after HUD appears to fly in and become hittable (`t_video=2.0..5.5s`).
    # Spend the first ~2.1s productively: center-ring sprint -> Verina Wide Vortex (+30% DMG) -> back to Remielle,
    # so BOTH opening M6 Remielle Heavies land cleanly AFTER Boss touches down WITH +30% Vortex buff!
    _sprint_gap_close(backend, 0.55)
    pre_hud = read_remielle_squad_hud(backend.capture_half().data)
    if (not pre_hud.in_cutscene) and _switch_to(backend, pre_hud, "verina"):
        time.sleep(0.18)
        backend.key_down("e")
        time.sleep(1.05)
        backend.key_up("e")
        time.sleep(0.12)
        post_ver = read_remielle_squad_hud(backend.capture_half().data)
        if not post_ver.in_cutscene:
            _switch_to(backend, post_ver, "remielle")
            time.sleep(0.16)
    now_init = time.monotonic()
    in_game_elapsed = now_init - start
    boss_locked_on = False
    flash_cd = 0.32
    x_flash_cd = 0.45
    last_flash_ts = now_init - 1.0
    last_x_flash_ts = now_init - 1.0
    last_yellow_parry_ts = now_init - 10.0
    lockout_until = now_init
    last_verina_vortex_ts = now_init - 0.3
    last_remielle_flight_ts = now_init - 10.0
    remielle_switch_blocked_until = now_init - 1.0
    last_gap_close_ts = now_init
    last_q_ts: dict[AgentId, float] = {
        "remielle": now_init - 5.0,
        "verina": now_init - 5.0,
        "jane": now_init - 5.0,
    }

    # Sim-to-Real clock & boss/squad state tracking
    prev_tick_ts = now_init

    barrier_active_prev = False
    barrier_started_at = now_init - 30.0

    boss_stunned = False
    boss_stunned_until = now_init - 1.0
    stun_started_at = now_init - 30.0
    prev_daze_ratio = 0.0

    current_agent: AgentId | None = None
    agent_entered_at = now_init
    last_live_hud: HudReading | None = None

    # Telemetry
    ticks = 0
    cutscene_ticks = 0
    parries = 0
    x_parries = 0
    dodges = 0
    chains = 0
    chain_cancels = 0
    ults_cast: dict[AgentId, int] = {"remielle": 0, "verina": 0, "jane": 0}
    ex_casts: dict[AgentId, int] = {"remielle": 0, "verina": 0, "jane": 0}
    heavy_casts: dict[str, int] = {"remielle": 0, "jane": 0}
    remielle_flights = 0
    remielle_flight_qa_pops = 0
    remielle_flight_verified_ticks = 0
    remielle_blocked_swaps = 0
    basic_hits = 0
    switches = 0
    agent_ticks: dict[AgentId, int] = {"remielle": 0, "verina": 0, "jane": 0}
    ppo_action_counts: dict[str, int] = {act.name: 0 for act in Action}
    policy_time_total_ms = 0.0
    policy_calls = 0
    end_streak = 0
    status = "timeout"

    def _record_flash(sig: str, ts: float) -> None:
        nonlocal last_flash_ts, last_x_flash_ts, last_yellow_parry_ts
        nonlocal basic_hits, parries, x_parries, dodges, lockout_until
        last_flash_ts = ts
        if sig == "yellow_x":
            last_x_flash_ts = ts
            last_yellow_parry_ts = ts
        elif sig == "yellow":
            last_yellow_parry_ts = ts
        hits, lock_s, kind = _handle_flash_sig(backend, sig)
        basic_hits += hits
        if kind == "x_parry":
            x_parries += 1
            parries += 1
        elif kind == "parry":
            parries += 1
        else:
            dodges += 1
        lockout_until = time.monotonic() + lock_s

    try:
        while True:
            now = time.monotonic()
            if now - start >= args.max_seconds:
                status = "timeout"
                break

            cx, cy = backend.get_cursor_pos()
            if cx <= args.failsafe_px and cy <= args.failsafe_px:
                status = "aborted"
                break

            ticks += 1
            frame = backend.capture_half()

            # 1. Battle end check (throttled every 12 ticks)
            if ticks % 12 == 1:
                end_det = detect_battle_end(frame)
                if end_det.signal in (CombatSignal.VICTORY, CombatSignal.DEFEAT):
                    end_streak += 1
                    if end_streak >= 3:
                        status = end_det.signal.value
                        break
                else:
                    end_streak = 0

            # 2. Fast 2D '+' Cross & 'X' Flash reactions (<2 ms; overrides lockout!)
            flash_det = detect_girtablullu_flash(frame)
            sig_now = _check_flash_allowed(
                flash_det.signal, now, last_flash_ts, last_x_flash_ts, flash_cd, x_flash_cd
            )
            if sig_now is not None:
                _record_flash(sig_now, now)
                continue

            if now < lockout_until:
                time.sleep(0.006)
                continue

            # 3. Chain Attack QTE detection + HUD sensors
            chain_det = detect_girtablullu_chain(frame)
            if not chain_det.detected:
                chain_det = detect_chain_attack(frame)
            chain_qte_active = bool(chain_det.detected)

            hud = read_remielle_squad_hud(frame.data)
            # Allow up to 4.5s per tick so blocking macros (Hold-LMB / flight windup) don't drop fight clock
            dt_tick = min(4.5, max(0.0, now - prev_tick_ts))
            prev_tick_ts = now

            if chain_qte_active:
                if not boss_stunned:
                    stun_started_at = now
                    boss_stunned = True
                boss_stunned_until = now + 14.0
                hud_for_view = (
                    last_live_hud if (hud.in_cutscene and last_live_hud is not None) else hud
                )
            else:
                if hud.in_cutscene:
                    cutscene_ticks += 1
                    time.sleep(0.024)
                    continue
                in_game_elapsed += dt_tick
                if (not boss_locked_on) and (in_game_elapsed >= 3.2):
                    backend.click_mouse("middle", 0.025)
                    boss_locked_on = True
                last_live_hud = hud
                hud_for_view = hud

                # Barrier onset tracking
                if hud.boss_barrier_active and not barrier_active_prev:
                    barrier_started_at = now
                barrier_active_prev = hud.boss_barrier_active

                if hud.remielle_flying_verified:
                    remielle_flight_verified_ticks += 1

                # Stun transition & early-clear tracking
                if prev_daze_ratio < 0.92 and hud.boss_daze_ratio >= 0.92:
                    if not boss_stunned:
                        stun_started_at = now
                        boss_stunned = True
                    boss_stunned_until = now + 14.0
                prev_daze_ratio = hud.boss_daze_ratio

                if boss_stunned and (
                    now >= boss_stunned_until
                    or ((now > stun_started_at + 3.0) and (hud.boss_daze_ratio <= 0.05))
                ):
                    boss_stunned = False

                agent_now = hud.active_agent
                agent_ticks[agent_now] += 1
                if agent_now != current_agent:
                    current_agent = agent_now
                    agent_entered_at = now

            # 4. Build SimStateView + exact action mask (with 2.5s Q double-press guard)
            agent = hud_for_view.active_agent
            timers = {
                "boss_stunned": boss_stunned,
                "chain_qte_active": chain_qte_active,
                "time_remaining": max(0.0, 180.0 - in_game_elapsed),
                "time_on_agent": max(0.0, now - agent_entered_at),
                "vortex_age": max(0.0, now - last_verina_vortex_ts),
                "time_since_flight": max(0.0, now - last_remielle_flight_ts),
                "time_since_yellow_parry": max(0.0, now - last_yellow_parry_ts),
                "barrier_elapsed": (
                    max(0.0, now - barrier_started_at)
                    if hud_for_view.boss_barrier_active
                    else 0.0
                ),
                "remielle_blocked_cd": max(0.0, remielle_switch_blocked_until - now),
            }
            # Sim-to-Real alignment: live loop already waits out cutscenes & macro locks,
            # whereas real HUD `swap_ready` flickers False on ~78% of mid-combo frames even when
            # Q/E/Heavy/Switch are immediately executable. Pass `assume_swap_ready=True` so PPO
            # receives in-distribution decision states (`obs[5]=1.0`) and isn't starved into BASIC!
            view = SimStateView.from_hud_reading(
                hud_for_view,
                timers,
                assume_swap_ready=(not chain_qte_active),
            )
            mask = compute_action_mask(view)
            if not view.chain_qte_active:
                if (now - last_q_ts[agent]) < 2.5:
                    mask[Action.ULT] = False
                if now < remielle_switch_blocked_until:
                    mask[Action.SWITCH_REMIELLE] = False

            t_pol0 = time.perf_counter()
            act = Action(policy.select_action(view, mask))
            policy_time_total_ms += (time.perf_counter() - t_pol0) * 1000.0
            policy_calls += 1
            ppo_action_counts[act.name] += 1

            # 5. Execute chosen action with exact v5 macros
            if act == Action.CHAIN_ACCEPT:
                backend.release_all()
                backend.press_key(pick_chain_attack_key(frame), 0.03)
                chains += 1
                lockout_until = time.monotonic() + 0.65
                continue

            if act == Action.CHAIN_CANCEL:
                backend.release_all()
                backend.click_mouse("middle", 0.03)
                chain_cancels += 1
                lockout_until = time.monotonic() + 0.35
                continue

            if act == Action.ULT:
                backend.release_all()
                backend.press_key("q", 0.035)
                ults_cast[agent] += 1
                last_q_ts[agent] = now
                if agent == "verina":
                    last_verina_vortex_ts = now
                lockout_until = time.monotonic() + 0.25
                continue

            if act == Action.HEAVY:
                if agent == "remielle":
                    sig, flash_ts = _hold_input_interruptible(
                        backend,
                        "mouse",
                        "left",
                        0.88,
                        last_flash_ts,
                        last_x_flash_ts,
                        flash_cd,
                        x_flash_cd,
                        args.failsafe_px,
                    )
                    if sig == "aborted":
                        status = "aborted"
                        break
                    if sig == "chain":
                        continue
                    if sig is not None:
                        _record_flash(sig, flash_ts)
                        continue
                    heavy_casts["remielle"] += 1
                    wsig, wts = _wait_remielle_landing(
                        backend,
                        last_flash_ts,
                        last_x_flash_ts,
                        flash_cd,
                        x_flash_cd,
                        args.failsafe_px,
                        min_wait=0.72,
                        max_wait=3.50,
                        settle_sec=0.12,
                    )
                    if wsig == "aborted":
                        status = "aborted"
                        break
                    if wsig == "chain":
                        continue
                    if wsig is not None:
                        _record_flash(wsig, wts)
                        continue
                    continue

                if agent == "jane":
                    sig, flash_ts = _hold_input_interruptible(
                        backend,
                        "mouse",
                        "left",
                        0.72,
                        last_flash_ts,
                        last_x_flash_ts,
                        flash_cd,
                        x_flash_cd,
                        args.failsafe_px,
                    )
                    if sig == "aborted":
                        status = "aborted"
                        break
                    if sig == "chain":
                        continue
                    if sig is not None:
                        _record_flash(sig, flash_ts)
                        continue
                    heavy_casts["jane"] += 1
                    lockout_until = time.monotonic() + 0.16
                    continue

            if act == Action.REMIELLE_FLY:
                sig, flash_ts, qa_pop, swapped_out = _enter_remielle_flight(
                    backend,
                    last_flash_ts,
                    last_x_flash_ts,
                    flash_cd,
                    x_flash_cd,
                    args.failsafe_px,
                )
                if sig == "aborted":
                    status = "aborted"
                    break
                if sig is not None:
                    _record_flash(sig, flash_ts)
                    continue
                remielle_flights += 1
                if qa_pop:
                    remielle_flight_qa_pops += 1
                if hud_for_view.ex_ready:
                    ex_casts["remielle"] += 1
                if swapped_out:
                    last_remielle_flight_ts = time.monotonic()
                    switches += 1
                lockout_until = time.monotonic() + 0.20
                continue

            if act == Action.EX:
                if agent == "verina":
                    last_verina_vortex_ts = now
                    sig, flash_ts = _hold_input_interruptible(
                        backend,
                        "key",
                        "e",
                        1.05,
                        last_flash_ts,
                        last_x_flash_ts,
                        flash_cd,
                        x_flash_cd,
                        args.failsafe_px,
                    )
                    if sig == "aborted":
                        status = "aborted"
                        break
                    if sig == "chain":
                        continue
                    if sig is not None:
                        _record_flash(sig, flash_ts)
                        continue
                    ex_casts["verina"] += 1
                    last_verina_vortex_ts = time.monotonic()
                    lockout_until = time.monotonic() + 0.18
                    continue
                backend.press_key("e", 0.06)
                ex_casts[agent] += 1
                lockout_until = time.monotonic() + 0.20
                continue

            if act == Action.SWITCH_REMIELLE:
                pressed, ok = _switch_to_remielle_checked(backend, hud_for_view)
                if pressed:
                    switches += 1
                if not ok:
                    remielle_blocked_swaps += 1
                    remielle_switch_blocked_until = time.monotonic() + 4.0
                else:
                    lockout_until = time.monotonic() + 0.18
                continue

            if act in (Action.SWITCH_JANE, Action.SWITCH_VERINA):
                target: AgentId = "jane" if act == Action.SWITCH_JANE else "verina"
                if _switch_to(backend, hud_for_view, target):
                    switches += 1
                lockout_until = time.monotonic() + 0.18
                continue

            # Action.BASIC (default fallback)
            if agent == "jane" and (now - last_gap_close_ts >= 4.5):
                backend.key_down("w")
                try:
                    backend.press_key("shift", 0.025)
                    time.sleep(0.09)
                finally:
                    backend.key_up("w")
                last_gap_close_ts = time.monotonic()

            backend.click_mouse("left", 0.022)
            basic_hits += 1
            time.sleep(0.018)

    except KeyboardInterrupt:
        status = "aborted"
    finally:
        backend.release_all()

    elapsed = time.monotonic() - start
    summary = {
        "version": "ppo_v3",
        "status": status,
        "model": str(args.model),
        "deterministic": bool(args.deterministic),
        "elapsed_sec": round(elapsed, 2),
        "in_game_elapsed_sec": round(in_game_elapsed, 2),
        "ticks": ticks,
        "cutscene_ticks": cutscene_ticks,
        "hz": round(ticks / max(1e-6, elapsed), 2),
        "parries": parries,
        "x_parries": x_parries,
        "dodges": dodges,
        "chains": chains,
        "chain_cancels": chain_cancels,
        "ults_cast": ults_cast,
        "remielle_flights": remielle_flights,
        "remielle_flight_qa_pops": remielle_flight_qa_pops,
        "remielle_flight_verified_ticks": remielle_flight_verified_ticks,
        "remielle_blocked_swaps": remielle_blocked_swaps,
        "switches": switches,
        "basic_hits": basic_hits,
        "ex_casts": ex_casts,
        "heavy_casts": heavy_casts,
        "agent_ticks": agent_ticks,
        "ppo_action_counts": ppo_action_counts,
        "mean_policy_ms": round(policy_time_total_ms / max(1, policy_calls), 4),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
