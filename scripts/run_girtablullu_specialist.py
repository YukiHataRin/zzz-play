"""Sighted Boss & Squad Specialist Policy v5: Deadly Assault Room 3 (Girtablullu) — M6 Remielle + Jane + Verina.

Upgraded from run_v4.mp4 (39,145 = 35,645 Damage + 3,500 Op!) to smash 44,000+:
1. Guaranteed Remielle Double-Heavy -> Flight BEFORE 1st Stun (beats t=8.6s 1st flash!):
   - Opener sprints 1.85s + lock-on -> ZERO Basic pokes! Heavy #1 starts at t~1.95s (slams boss at 3.55s),
     M4 Heavy #2 finishes at t~5.55s, `_enter_remielle_flight()` finishes at t~7.25s (1.35s before 1st flash!).
   - `_enter_remielle_flight()` IGNORES `RED_FLASH` (built-in i-frames!), also accepts cyan/gold QA pop
     (`not swap_ready and 0.035 <= qa_text_ratio <= 0.26`) after 0.75s, and presses `Space` WHILE holding `E`.
   - `remielle_must_fly` priority flag ensures Remielle immediately returns (1.1s) to fly if a Yellow Parry
     interrupts her before flight!
   - Split left-half/right-third `浮暉` drain sensor accurately distinguishes actively flying vs full 120.
2. Restore 5,000/5,000 Operation Score (+1,500 pts!):
   - Suppresses `Q` Ultimate for 3.5s after any Yellow Parry AND during the first 10.5s of `boss_barrier_active`
     so Jane's Ult NEVER cuts off Girtablullu's 3rd-hit `YELLOW_X_FLASH` (`連攜招架`)!
3. Kill 28s Verina Ping-Pong Freeze (`verina_skipped_parry_vortex: 64 -> 0`, +4,000 Damage!):
   - Gates voluntary swaps on `hud.swap_ready` (finishes Defensive Assist LMBs while swap locked).
   - Blocked-Swap Fallback: if `_switch_to("remielle")` doesn't switch (flying Remielle locked off-field),
     sets `remielle_switch_blocked_until = now + 4.0` and on Verina immediately switches to Jane!
   - Disables 15s heartbeat while Remielle is actively flying (`remielle_flying_verified` or <14s post-flight).
4. Manual Chain `middle`-click Cancel + Late Chain QTE (`bar_red >= 0.08`):
   - If Chain QTE pops while Remielle is 1P with orbs or `remielle_must_fly`, `middle`-clicks to cancel QTE
     so Remielle finishes `驚鴻 -> 相變時流` straight inside Stun!
"""

from __future__ import annotations

import argparse
import json
import time

from zzz_combat.controller import WindowsBackend
from zzz_combat.hud_sensors import AgentId, HudReading, read_remielle_squad_hud
from zzz_combat.models import CombatSignal
from zzz_combat.vision import (
    detect_battle_end,
    detect_chain_attack,
    detect_girtablullu_chain,
    detect_girtablullu_flash,
    pick_chain_attack_key,
)


def _switch_to(backend: WindowsBackend, hud: HudReading, target: AgentId) -> bool:
    """Switch directly to `target` using dynamic 2P=Space / 3P=C slot mapping."""
    if hud.active_agent == target:
        return False
    backend.release_all()
    if hud.slot2_agent == target:
        backend.press_key("space", 0.028)
        return True
    if hud.slot3_agent == target:
        backend.press_key("c", 0.028)
        return True
    backend.press_key("space", 0.028)
    return True


def _switch_to_remielle_checked(
    backend: WindowsBackend, hud: HudReading
) -> tuple[bool, bool]:
    """Attempt `_switch_to(remielle)` and verify 0.12s later whether ZZZ allowed it (blocked while flying!).

    Returns `(pressed, succeeded)`.
    """
    if not _switch_to(backend, hud, "remielle"):
        return False, False
    time.sleep(0.12)
    after = read_remielle_squad_hud(backend.capture_half().data)
    succeeded = after.in_cutscene or (after.active_agent == "remielle")
    return True, succeeded


def _check_flash_allowed(
    sig: CombatSignal,
    now: float,
    last_flash_ts: float,
    last_x_flash_ts: float,
    flash_cd: float,
    x_flash_cd: float,
    x_min_gap: float = 0.18,
    ignore_red: bool = False,
) -> str | None:
    if sig == CombatSignal.YELLOW_X_FLASH:
        if (now - last_x_flash_ts >= x_flash_cd) and (now - last_flash_ts >= x_min_gap):
            return "yellow_x"
        return None
    if sig == CombatSignal.YELLOW_FLASH:
        if now - last_flash_ts >= flash_cd:
            return "yellow"
        return None
    if sig == CombatSignal.RED_FLASH and not ignore_red:
        if now - last_flash_ts >= flash_cd:
            return "red"
        return None
    return None


def _wait_remielle_landing(
    backend: WindowsBackend,
    last_flash_ts: float,
    last_x_flash_ts: float,
    flash_cd: float,
    x_flash_cd: float,
    failsafe_px: int,
    min_wait: float = 0.72,
    max_wait: float = 3.50,
    settle_sec: float = 0.12,
) -> tuple[str | None, float]:
    """Wait visually for Remielle's `垂虹` (~1.6s) or `驚鴻` (~3.4s) to land (`hud.swap_ready == True`)."""
    t0 = time.monotonic()
    while True:
        now = time.monotonic()
        elapsed = now - t0
        if elapsed >= max_wait:
            return None, last_flash_ts

        cx, cy = backend.get_cursor_pos()
        if cx <= failsafe_px and cy <= failsafe_px:
            backend.release_all()
            return "aborted", last_flash_ts

        frame = backend.capture_half()
        fdet = detect_girtablullu_flash(frame)
        now = time.monotonic()
        sig = _check_flash_allowed(
            fdet.signal, now, last_flash_ts, last_x_flash_ts, flash_cd, x_flash_cd
        )
        if sig is not None:
            return sig, now

        if detect_girtablullu_chain(frame).detected:
            return "chain", now

        if elapsed >= min_wait:
            hud = read_remielle_squad_hud(frame.data)
            if not hud.in_cutscene:
                if hud.active_agent != "remielle":
                    return None, last_flash_ts
                if hud.swap_ready:
                    settle_end = time.monotonic() + settle_sec
                    while time.monotonic() < settle_end:
                        f2 = backend.capture_half()
                        fd2 = detect_girtablullu_flash(f2)
                        n2 = time.monotonic()
                        s2 = _check_flash_allowed(
                            fd2.signal, n2, last_flash_ts, last_x_flash_ts, flash_cd, x_flash_cd
                        )
                        if s2 is not None:
                            return s2, n2
                        time.sleep(0.015)
                    return None, last_flash_ts

        time.sleep(0.016)


def _hold_input_interruptible(
    backend: WindowsBackend,
    kind: str,
    target: str,
    duration_sec: float,
    last_flash_ts: float,
    last_x_flash_ts: float,
    flash_cd: float,
    x_flash_cd: float,
    failsafe_px: int,
) -> tuple[str | None, float]:
    """Hold LMB or a key while polling fast flash detection so we never drop parries."""
    deadline = time.monotonic() + duration_sec
    if kind == "mouse":
        backend.mouse_down(target)
    else:
        backend.key_down(target)
    released = False
    try:
        while True:
            now = time.monotonic()
            if now >= deadline:
                return None, last_flash_ts
            cx, cy = backend.get_cursor_pos()
            if cx <= failsafe_px and cy <= failsafe_px:
                backend.release_all()
                released = True
                return "aborted", last_flash_ts
            frame = backend.capture_half()
            fdet = detect_girtablullu_flash(frame)
            now = time.monotonic()
            sig = _check_flash_allowed(
                fdet.signal, now, last_flash_ts, last_x_flash_ts, flash_cd, x_flash_cd
            )
            if sig is not None:
                backend.release_all()
                released = True
                return sig, now
            if detect_girtablullu_chain(frame).detected:
                backend.release_all()
                released = True
                return "chain", now
            rem = deadline - now
            if rem <= 0.0:
                return None, last_flash_ts
            time.sleep(min(0.016, rem))
    finally:
        if not released:
            if kind == "mouse":
                backend.mouse_up(target)
            else:
                backend.key_up(target)


def _enter_remielle_flight(
    backend: WindowsBackend,
    last_flash_ts: float,
    last_x_flash_ts: float,
    flash_cd: float,
    x_flash_cd: float,
    failsafe_px: int,
) -> tuple[str | None, float, bool, bool]:
    """Execute exact `曙色頌·轉輝` off-field flight (`相變時流`) entry once grounded!

    - IGNORES `RED_FLASH` (Hold-E `曙色頌·轉輝` has built-in i-frames!); only interrupts on Yellow `+`/`X`!
    - Recognizes BOTH strict red-ring `quick_assist_ready` (after 0.60s) AND cyan/gold QA ASSIST prompt
      (`not swap_ready and 0.035 <= qa_text_ratio <= 0.26`) after 0.75s, fallback at `1.80s`.
    - Presses `Space` WHILE STILL HOLDING `E`, waits `0.05s`, then releases `E`!
    Returns `(interrupt_sig, flash_ts, qa_triggered, swapped_out)`.
    """
    backend.press_key("e", 0.05)
    time.sleep(0.05)

    hold_start = time.monotonic()
    min_qa_hold = 0.60
    min_alt_qa_hold = 0.75
    fallback_swap_hold = 1.80
    max_hold = 1.95
    qa_triggered = False

    backend.key_down("e")
    released = False
    try:
        while True:
            now = time.monotonic()
            held = now - hold_start
            cx, cy = backend.get_cursor_pos()
            if cx <= failsafe_px and cy <= failsafe_px:
                backend.release_all()
                released = True
                return "aborted", last_flash_ts, False, False

            frame = backend.capture_half()
            fdet = detect_girtablullu_flash(frame)
            now = time.monotonic()
            # Ignore RED_FLASH during Hold-E i-frames so red attacks never abort flight!
            sig = _check_flash_allowed(
                fdet.signal,
                now,
                last_flash_ts,
                last_x_flash_ts,
                flash_cd,
                x_flash_cd,
                ignore_red=True,
            )
            if sig is not None:
                backend.release_all()
                released = True
                return sig, now, False, False

            hud = read_remielle_squad_hud(frame.data)
            alt_qa = (
                (held >= min_alt_qa_hold)
                and (not hud.in_cutscene)
                and (not hud.swap_ready)
                and (0.035 <= hud.qa_text_ratio <= 0.26)
            )
            qa_now = (held >= min_qa_hold and hud.quick_assist_ready) or alt_qa
            if qa_now or (held >= fallback_swap_hold):
                qa_triggered = qa_now
                backend.press_key("space", 0.032)
                time.sleep(0.05)
                backend.key_up("e")
                released = True
                break

            if held >= max_hold:
                backend.press_key("space", 0.032)
                time.sleep(0.05)
                backend.key_up("e")
                released = True
                break

            time.sleep(0.016)
    finally:
        if not released:
            backend.key_up("e")

    time.sleep(0.10)
    verify_hud = read_remielle_squad_hud(backend.capture_half().data)
    swapped_out = verify_hud.in_cutscene or (verify_hud.active_agent != "remielle")
    return None, last_flash_ts, qa_triggered, swapped_out


def _do_yellow_x_parry(backend: WindowsBackend) -> int:
    """Double-tap Space for Girtablullu's special X-flash (`連攜招架`, +1000 Op!) + spaced LMB fist follow-up."""
    backend.release_all()
    backend.press_key("space", 0.025)
    time.sleep(0.12)
    backend.press_key("space", 0.025)
    for _ in range(5):
        time.sleep(0.08)
        backend.click_mouse("left", 0.022)
    return 5


def _do_yellow_parry(backend: WindowsBackend) -> int:
    backend.release_all()
    backend.press_key("space", 0.025)
    for _ in range(2):
        backend.click_mouse("left", 0.022)
    return 2


def _do_red_dodge(backend: WindowsBackend) -> int:
    backend.release_all()
    backend.key_down("a")
    try:
        backend.press_key("shift", 0.028)
    finally:
        backend.key_up("a")
    backend.key_down("w")
    try:
        backend.press_key("shift", 0.025)
        time.sleep(0.14)
    finally:
        backend.key_up("w")
    for _ in range(2):
        backend.click_mouse("left", 0.022)
    return 2


def _handle_flash_sig(
    backend: WindowsBackend,
    sig: str,
) -> tuple[int, float, str]:
    if sig == "yellow_x":
        return _do_yellow_x_parry(backend), 0.22, "x_parry"
    if sig == "yellow":
        return _do_yellow_parry(backend), 0.20, "parry"
    return _do_red_dodge(backend), 0.20, "dodge"


def _sprint_gap_close(backend: WindowsBackend, duration_sec: float = 1.85) -> None:
    """Sprint straight forward (W + Shift) to close the arena spawn distance right as boss lands."""
    backend.key_down("w")
    try:
        backend.press_key("shift", 0.03)
        time.sleep(max(0.05, duration_sec - 0.03))
    finally:
        backend.key_up("w")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sighted Girtablullu Specialist v5 (M6 Remielle + Jane + Verina)"
    )
    parser.add_argument("--max-seconds", type=float, default=225.0)
    parser.add_argument("--failsafe-px", type=int, default=10)
    args = parser.parse_args()

    backend = WindowsBackend()
    backend.focus_window()
    time.sleep(0.08)

    start = time.monotonic()
    # v5 Opener: sprint 1.85s + lock-on -> ZERO Basic pokes! Heavy #1 slams right as boss lands (~3.55s)
    # -> Heavy #2 finishes ~5.55s -> Flight finishes ~7.25s (1.35s BEFORE the t=8.6s 1st Yellow Flash!)
    _sprint_gap_close(backend, 1.85)
    backend.click_mouse("middle", 0.025)

    flash_cd = 0.32
    x_flash_cd = 0.45
    last_flash_ts = start - 1.0
    last_x_flash_ts = start - 1.0
    last_yellow_parry_ts = start - 10.0
    lockout_until = start
    last_verina_vortex_ts = start - 8.0
    last_remielle_flight_ts = start - 10.0
    last_remielle_visit_ts = start
    remielle_switch_blocked_until = start - 1.0
    last_gap_close_ts = start
    last_q_ts: dict[AgentId, float] = {
        "remielle": start - 5.0,
        "verina": start - 5.0,
        "jane": start - 5.0,
    }

    # Barrier timing for Q-suppression (protects 3-parry X-flash string -> 5,000/5,000 Op!)
    barrier_active_prev = False
    barrier_started_at = start - 30.0

    # Per-visit state synced directly to visual active_agent
    current_agent: AgentId | None = None
    last_non_cutscene_agent: AgentId = "remielle"
    last_remielle_orbs = 3
    agent_entered_at = start
    remielle_heavies_this_visit = 0
    remielle_did_flight_this_visit = False
    remielle_must_fly = True  # User #33 rule: MUST fly up after opening double heavy before 1st Stun!
    opener_done = False

    # Telemetry
    ticks = 0
    cutscene_ticks = 0
    parries = 0
    x_parries = 0
    dodges = 0
    chains = 0
    chain_cancels = 0
    ults_cast = {"remielle": 0, "verina": 0, "jane": 0}
    ults_deferred_barrier = 0
    ex_casts = {"remielle": 0, "verina": 0, "jane": 0}
    heavy_casts = {"remielle": 0, "jane": 0}
    remielle_flights = 0
    remielle_flight_qa_pops = 0
    remielle_flight_verified_ticks = 0
    remielle_blocked_swaps = 0
    verina_skipped_parry_vortex = 0
    basic_hits = 0
    switches = 0
    quick_assists = 0
    agent_ticks = {"remielle": 0, "verina": 0, "jane": 0}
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

            # 3. Frame-1 Chain Attack QTE (with User #33 middle-click cancel if Remielle is 1P mid-nuke/flight!)
            chain_det = detect_girtablullu_chain(frame)
            if not chain_det.detected:
                chain_det = detect_chain_attack(frame)
            if chain_det.detected:
                backend.release_all()
                if last_non_cutscene_agent == "remielle" and (
                    last_remielle_orbs >= 1 or remielle_must_fly
                ):
                    backend.click_mouse("middle", 0.03)
                    chain_cancels += 1
                    lockout_until = time.monotonic() + 0.35
                else:
                    chain_key = pick_chain_attack_key(frame)
                    backend.press_key(chain_key, 0.03)
                    chains += 1
                    remielle_heavies_this_visit = 0
                    remielle_did_flight_this_visit = False
                    lockout_until = time.monotonic() + 0.65
                continue

            # 4. Full-squad & Boss HUD sensors (<1.2 ms on 720p)
            hud = read_remielle_squad_hud(frame.data)
            if hud.in_cutscene:
                cutscene_ticks += 1
                time.sleep(0.024)
                continue

            # Track Barrier onset timestamp for Q-suppression during 3-parry X-flash window!
            if hud.boss_barrier_active and not barrier_active_prev:
                barrier_started_at = now
            barrier_active_prev = hud.boss_barrier_active

            if hud.remielle_flying_verified:
                remielle_flight_verified_ticks += 1
                remielle_must_fly = False

            agent = hud.active_agent
            last_non_cutscene_agent = agent
            last_remielle_orbs = hud.remielle_orbs
            agent_ticks[agent] += 1

            if agent != current_agent:
                current_agent = agent
                agent_entered_at = now
                remielle_heavies_this_visit = 0
                remielle_did_flight_this_visit = False
            if agent == "remielle":
                last_remielle_visit_ts = now

            time_on_agent = now - agent_entered_at
            near_stun = hud.boss_daze_ratio >= 0.85

            # 5. 4,000x-SNR Q-ready Ult fire — SUPPRESSED during active parry strings / Barrier X-flash window!
            if hud.q_ready and (now - last_q_ts[agent] >= 3.0):
                in_parry_window = (now - last_yellow_parry_ts) < 3.5
                in_barrier_x_window = hud.boss_barrier_active and ((now - barrier_started_at) < 10.5)
                if in_parry_window or in_barrier_x_window:
                    ults_deferred_barrier += 1
                else:
                    backend.release_all()
                    backend.press_key("q", 0.035)
                    ults_cast[agent] += 1
                    last_q_ts[agent] = now
                    if agent == "verina":
                        last_verina_vortex_ts = now
                    lockout_until = time.monotonic() + 0.22
                    continue

            # 6. Strict Quick Assist (red ring + bounded ASSIST label)
            if hud.quick_assist_ready:
                remielle_busy = agent == "remielle" and (hud.remielle_orbs >= 1 or remielle_must_fly)
                if not remielle_busy:
                    backend.release_all()
                    backend.press_key("space", 0.028)
                    quick_assists += 1
                    switches += 1
                    lockout_until = time.monotonic() + 0.18
                    continue

            # 7. High-DPS Agent-Specific Sighted State Machine
            if agent == "remielle":
                # (A) Cash out Voidflare orbs via M6 Hold-LMB 驚鴻/垂虹 BEFORE Hold-E flight!
                # Zero Basic pokes in opener -> starts Heavy #1 immediately at t~1.95s!
                want_heavy = (
                    (not opener_done or hud.remielle_orbs >= 1)
                    and remielle_heavies_this_visit < 2
                    and not near_stun
                )
                if want_heavy:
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
                    remielle_heavies_this_visit += 1
                    opener_done = True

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

                # (B) Enter 相變時流 (off-field flight) ONCE GROUNDED (`曙色頌·轉輝`, i-frames ignore RED_FLASH!)
                should_fly = (
                    not remielle_did_flight_this_visit
                    and not near_stun
                    and (
                        remielle_must_fly
                        or hud.remielle_fuhui_full
                        or remielle_heavies_this_visit >= 1
                    )
                )
                if should_fly:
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
                    if hud.ex_ready:
                        ex_casts["remielle"] += 1
                    if swapped_out:
                        remielle_did_flight_this_visit = True
                        remielle_must_fly = False
                        last_remielle_flight_ts = time.monotonic()
                        switches += 1
                    lockout_until = time.monotonic() + 0.20
                    continue

                # (C) Near stun (Manual Chain Attack ON): crisp taps pop Chain QTE!
                if near_stun:
                    if hud.ex_ready:
                        backend.press_key("e", 0.04)
                        ex_casts["remielle"] += 1
                        lockout_until = time.monotonic() + 0.16
                    else:
                        backend.click_mouse("left", 0.022)
                        basic_hits += 1
                        time.sleep(0.025)
                    continue

                # (D) Don't linger grounded on Remielle -> swap to teammates when swap_ready!
                if time_on_agent >= 2.2 and hud.swap_ready:
                    next_target: AgentId = (
                        "verina" if (now - last_verina_vortex_ts >= 13.0) else "jane"
                    )
                    if _switch_to(backend, hud, next_target):
                        switches += 1
                    lockout_until = time.monotonic() + 0.18
                    continue

                backend.click_mouse("left", 0.022)
                basic_hits += 1
                time.sleep(0.022)

            elif agent == "verina":
                # (0) Urgent pre-stun `remielle_must_fly`: immediately hand back to Remielle!
                if (
                    remielle_must_fly
                    and time_on_agent >= 0.6
                    and hud.swap_ready
                    and now >= remielle_switch_blocked_until
                ):
                    pressed, ok = _switch_to_remielle_checked(backend, hud)
                    if pressed:
                        switches += 1
                        if not ok:
                            remielle_blocked_swaps += 1
                            remielle_switch_blocked_until = time.monotonic() + 4.0
                        else:
                            lockout_until = time.monotonic() + 0.18
                            continue

                # (A) Verina Vortex Cooldown Guard
                vortex_age = now - last_verina_vortex_ts
                need_vortex = (vortex_age >= 9.5) or (hud.ex_ready and vortex_age >= 7.0)
                if need_vortex and (hud.ex_ready or hud.verina_wind_ready) and time_on_agent < 1.5:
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

                    # Only switch to Remielle if orbs>=3 (or must_fly) AND not blocked; else Jane!
                    rem_want = (hud.remielle_orbs >= 3 or remielle_must_fly) and (
                        now >= remielle_switch_blocked_until
                    )
                    if rem_want:
                        pressed, ok = _switch_to_remielle_checked(backend, hud)
                        if pressed:
                            switches += 1
                        if not ok:
                            remielle_blocked_swaps += 1
                            remielle_switch_blocked_until = time.monotonic() + 4.0
                            if _switch_to(backend, hud, "jane"):
                                switches += 1
                    else:
                        if _switch_to(backend, hud, "jane"):
                            switches += 1
                    lockout_until = time.monotonic() + 0.18
                    continue

                # (B) Fresh vortex (e.g. Yellow Parry landed on Verina): exit cleanly ONLY when `hud.swap_ready`!
                if not need_vortex and time_on_agent >= 0.25 and hud.swap_ready:
                    verina_skipped_parry_vortex += 1
                    rem_want = (hud.remielle_orbs >= 3 or remielle_must_fly) and (
                        now >= remielle_switch_blocked_until
                    )
                    if rem_want:
                        pressed, ok = _switch_to_remielle_checked(backend, hud)
                        if pressed:
                            switches += 1
                        if not ok:
                            remielle_blocked_swaps += 1
                            remielle_switch_blocked_until = time.monotonic() + 4.0
                            if _switch_to(backend, hud, "jane"):
                                switches += 1
                    else:
                        if _switch_to(backend, hud, "jane"):
                            switches += 1
                    lockout_until = time.monotonic() + 0.18
                    continue

                if time_on_agent >= 1.5 and hud.swap_ready:
                    last_verina_vortex_ts = max(last_verina_vortex_ts, now - 6.0)
                    if _switch_to(backend, hud, "jane"):
                        switches += 1
                    lockout_until = time.monotonic() + 0.18
                    continue

                # While not swap_ready (e.g. Defensive Assist follow-up), click LMB cleanly!
                backend.click_mouse("left", 0.022)
                basic_hits += 1
                time.sleep(0.022)

            else:
                # agent == "jane" (Primary Physical Anomaly / Disorder / Turbulence driver!)
                # (0) Urgent pre-stun `remielle_must_fly` re-entry (1.1s) so Remielle ALWAYS flies before 1st Stun!
                if (
                    remielle_must_fly
                    and time_on_agent >= 1.1
                    and hud.swap_ready
                    and now >= remielle_switch_blocked_until
                    and not near_stun
                ):
                    pressed, ok = _switch_to_remielle_checked(backend, hud)
                    if pressed:
                        switches += 1
                    if not ok:
                        remielle_blocked_swaps += 1
                        remielle_switch_blocked_until = time.monotonic() + 4.0
                    else:
                        lockout_until = time.monotonic() + 0.18
                        continue

                # (A) OFF-FIELD REMIELLE NUKE + Safe Heartbeat (NEVER yanks actively flying Remielle!)
                rem_actively_flying = hud.remielle_flying_verified or (
                    (now - last_remielle_flight_ts) < 14.0
                )
                remielle_nuke_ready = (
                    (hud.remielle_orbs >= 3 and time_on_agent >= 1.8)
                    or (
                        hud.remielle_orbs >= 2
                        and not hud.remielle_fuhui_full
                        and time_on_agent >= 2.8
                    )
                    or (
                        not rem_actively_flying
                        and (now - last_remielle_visit_ts >= 15.0)
                        and time_on_agent >= 2.8
                        and not near_stun
                    )
                )
                if (
                    remielle_nuke_ready
                    and hud.swap_ready
                    and now >= remielle_switch_blocked_until
                    and (now - last_remielle_flight_ts >= 3.5)
                ):
                    pressed, ok = _switch_to_remielle_checked(backend, hud)
                    if pressed:
                        switches += 1
                    if not ok:
                        remielle_blocked_swaps += 1
                        remielle_switch_blocked_until = time.monotonic() + 4.0
                    else:
                        lockout_until = time.monotonic() + 0.18
                        continue

                # (B) Refresh Verina's off-field Wide Vortex every 13.0s
                if (
                    (now - last_verina_vortex_ts >= 13.0)
                    and (time_on_agent >= 2.8)
                    and hud.swap_ready
                    and not near_stun
                ):
                    if _switch_to(backend, hud, "verina"):
                        switches += 1
                    lockout_until = time.monotonic() + 0.20
                    continue

                # (C) Manual Chain Attack trigger: at Boss Daze >= 85%, crisp taps pop Chain QTE!
                if near_stun:
                    if hud.ex_ready:
                        backend.press_key("e", 0.04)
                        ex_casts["jane"] += 1
                        lockout_until = time.monotonic() + 0.20
                    else:
                        backend.click_mouse("left", 0.022)
                        basic_hits += 1
                        time.sleep(0.025)
                    continue

                # (D) Jane EX Special when glowing magenta
                if hud.ex_ready:
                    backend.press_key("e", 0.06)
                    ex_casts["jane"] += 1
                    lockout_until = time.monotonic() + 0.22
                    continue

                # (E) Jane Salchow Jump (Hold-LMB 0.72s) when 720p-calibrated Salchow dot is lit!
                if hud.jane_salchow_ready:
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

                # (F) Periodic micro forward step every 4.5s on Jane
                if now - last_gap_close_ts >= 4.5:
                    backend.key_down("w")
                    try:
                        backend.press_key("shift", 0.025)
                        time.sleep(0.09)
                    finally:
                        backend.key_up("w")
                    last_gap_close_ts = time.monotonic()

                # (G) High-tempo LMB slashes
                backend.click_mouse("left", 0.022)
                basic_hits += 1
                time.sleep(0.018)

    except KeyboardInterrupt:
        status = "aborted"
    finally:
        backend.release_all()

    elapsed = time.monotonic() - start
    summary = {
        "version": "v5",
        "status": status,
        "elapsed_sec": round(elapsed, 2),
        "ticks": ticks,
        "cutscene_ticks": cutscene_ticks,
        "hz": round(ticks / max(1e-6, elapsed), 2),
        "parries": parries,
        "x_parries": x_parries,
        "dodges": dodges,
        "chains": chains,
        "chain_cancels": chain_cancels,
        "ults_cast": ults_cast,
        "ults_deferred_barrier": ults_deferred_barrier,
        "remielle_flights": remielle_flights,
        "remielle_flight_qa_pops": remielle_flight_qa_pops,
        "remielle_flight_verified_ticks": remielle_flight_verified_ticks,
        "remielle_blocked_swaps": remielle_blocked_swaps,
        "verina_skipped_parry_vortex": verina_skipped_parry_vortex,
        "quick_assists": quick_assists,
        "switches": switches,
        "basic_hits": basic_hits,
        "ex_casts": ex_casts,
        "heavy_casts": heavy_casts,
        "agent_ticks": agent_ticks,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
