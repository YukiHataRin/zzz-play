"""Unit tests for Girtablullu v3 fast flash detector (`+` / `X`), Chain QTE detector, full-squad HUD sensors, and Chain key picker."""

from __future__ import annotations

import numpy as np

from zzz_combat.hud_sensors import read_remielle_squad_hud
from zzz_combat.models import CombatSignal, Frame
from zzz_combat.vision import (
    detect_girtablullu_chain,
    detect_girtablullu_flash,
    pick_chain_attack_key,
)


def _blank(w: int = 1280, h: int = 720, fill: tuple[int, int, int] = (25, 25, 30)) -> np.ndarray:
    arr = np.empty((h, w, 3), dtype=np.uint8)
    arr[...] = fill
    return arr


def _draw_plus_cross(
    arr: np.ndarray,
    cx: int,
    cy: int,
    color: tuple[int, int, int],
    half_w: int,
    half_h: int,
    thickness: int = 4,
) -> np.ndarray:
    out = arr.copy()
    h, w = out.shape[:2]
    t = max(1, thickness // 2)
    out[max(0, cy - t) : min(h, cy + t + 1), max(0, cx - half_w) : min(w, cx + half_w)] = color
    out[max(0, cy - half_h) : min(h, cy + half_h), max(0, cx - t) : min(w, cx + t + 1)] = color
    out[max(0, cy - 3) : min(h, cy + 4), max(0, cx - 3) : min(w, cx + 4)] = (255, 255, 255)
    return out


def _draw_x_cross(
    arr: np.ndarray,
    cx: int,
    cy: int,
    color: tuple[int, int, int],
    slope: float = 0.70,
    half_dx: int = 380,
) -> np.ndarray:
    out = arr.copy()
    h, w = out.shape[:2]
    for dx in range(-half_dx, half_dx + 1):
        x = cx + dx
        if not (0 <= x < w):
            continue
        for sign in (-1.0, 1.0):
            y = int(round(cy + sign * slope * dx))
            for dy in (-2, -1, 0, 1, 2):
                yy = y + dy
                if 0 <= yy < h:
                    out[yy, x] = color
    out[max(0, cy - 4) : min(h, cy + 5), max(0, cx - 4) : min(w, cx + 5)] = (255, 255, 255)
    return out


def test_girtablullu_flash_detects_yellow_plus_red_plus_and_golden_x() -> None:
    base = _blank(1280, 720)
    y_frame = Frame(_draw_plus_cross(base, 640, 340, (255, 235, 50), half_w=420, half_h=240))
    y_det = detect_girtablullu_flash(y_frame)
    assert y_det.signal == CombatSignal.YELLOW_FLASH
    assert y_det.confidence >= 0.8

    r_frame = Frame(_draw_plus_cross(base, 640, 340, (255, 65, 65), half_w=420, half_h=240))
    r_det = detect_girtablullu_flash(r_frame)
    assert r_det.signal == CombatSignal.RED_FLASH
    assert r_det.confidence >= 0.8

    x_frame = Frame(_draw_x_cross(base, 620, 350, (255, 230, 60), slope=0.70, half_dx=380))
    x_det = detect_girtablullu_flash(x_frame)
    assert x_det.signal == CombatSignal.YELLOW_X_FLASH
    assert x_det.confidence >= 0.8


def test_girtablullu_flash_rejects_boss_daze_bar_and_explosion_blobs() -> None:
    arr = _blank(1280, 720)
    arr[44:54, 750:1120] = (255, 210, 30)
    assert detect_girtablullu_flash(Frame(arr)).signal == CombatSignal.NONE

    boom = _blank(1280, 720)
    boom[220:540, 300:960] = (255, 225, 60)
    assert detect_girtablullu_flash(Frame(boom)).signal == CombatSignal.NONE

    h_only = _blank(1280, 720)
    h_only[340:346, 200:950] = (255, 230, 50)
    assert detect_girtablullu_flash(Frame(h_only)).signal == CombatSignal.NONE


def test_hud_cutscene_guard_slots_q_ready_strict_qa_and_chroma_orbs() -> None:
    # Cutscene / Ult black frame -> in_cutscene=True, no false Q/QA/orbs
    black = _blank(1280, 720, fill=(4, 4, 4))
    hud_cut = read_remielle_squad_hud(black)
    assert hud_cut.in_cutscene is True
    assert hud_cut.q_ready is False
    assert hud_cut.quick_assist_ready is False
    assert hud_cut.remielle_orbs == 0

    arr = _blank(1280, 720, fill=(35, 35, 40))
    h, w = arr.shape[:2]
    # Top-left green HP bar (marks active combat, not cutscene)
    arr[int(0.042 * h) : int(0.056 * h), int(0.135 * w) : int(0.275 * w)] = (90, 230, 70)
    # P1 Remielle pink portrait, P2 Jane dark, P3 Verina pale
    arr[int(0.042 * h) : int(0.092 * h), int(0.068 * w) : int(0.128 * w)] = (230, 120, 175)
    arr[int(0.045 * h) : int(0.078 * h), int(0.295 * w) : int(0.335 * w)] = (70, 65, 80)
    arr[int(0.045 * h) : int(0.078 * h), int(0.390 * w) : int(0.430 * w)] = (195, 200, 215)
    # Remielle 3 dyed magenta orbs at 1P + magenta Fuhui pill
    for nx in (0.0834, 0.0918, 0.1001):
        cx, cy = int(round(nx * w)), int(round(0.1236 * h))
        arr[cy - 3 : cy + 4, cx - 3 : cx + 4] = (235, 130, 215)
    arr[int(0.104 * h) : int(0.115 * h), int(0.074 * w) : int(0.108 * w)] = (225, 105, 195)
    # Bright Q button WITHOUT top-left 3000PTS gold banner -> q_ready MUST BE False!
    arr[int(0.735 * h) : int(0.795 * h), int(0.910 * w) : int(0.942 * w)] = (240, 240, 245)
    # Normal yellow Space swap arrows (MUST NOT trigger quick_assist_ready!)
    arr[int(0.870 * h) : int(0.925 * h), int(0.908 * w) : int(0.942 * w)] = (245, 210, 30)
    # Boss purple barrier + 50% yellow Daze
    arr[int(0.046 * h) : int(0.056 * h), int(0.600 * w) : int(0.800 * w)] = (155, 70, 240)
    arr[int(0.065 * h) : int(0.074 * h), int(0.600 * w) : int(0.733 * w)] = (250, 200, 30)

    hud = read_remielle_squad_hud(arr)
    assert hud.in_cutscene is False
    assert hud.active_agent == "remielle"
    assert hud.slot2_agent == "jane"
    assert hud.slot3_agent == "verina"
    assert hud.remielle_orbs == 3
    assert hud.remielle_fuhui_full is True
    assert hud.q_ready is False  # no 3000PTS gold banner!
    assert hud.swap_ready is True
    assert hud.quick_assist_ready is False
    assert hud.boss_barrier_active is True
    assert 0.40 <= hud.boss_daze_ratio <= 0.60

    # Add top-left 3000PTS gold kanji banner -> q_ready becomes True!
    q_arr = arr.copy()
    q_arr[int(0.150 * h) : int(0.200 * h), int(0.045 * w) : int(0.140 * w)] = (255, 195, 20)
    assert read_remielle_squad_hud(q_arr).q_ready is True

    # White VFX behind ASSIST text WITHOUT red Space ring -> quick_assist_ready MUST BE False!
    vfx_arr = arr.copy()
    vfx_arr[int(0.855 * h) : int(0.935 * h), int(0.900 * w) : int(0.950 * w)] = (40, 40, 45)
    vfx_arr[int(0.885 * h) : int(0.908 * h), int(0.955 * w) : int(0.992 * w)] = (245, 245, 245)
    assert read_remielle_squad_hud(vfx_arr).quick_assist_ready is False

    # Add red QA ring around Space + bounded white ASSIST text -> quick_assist_ready=True!
    qa_arr = vfx_arr.copy()
    qa_arr[int(0.860 * h) : int(0.875 * h), int(0.905 * w) : int(0.945 * w)] = (235, 55, 70)
    qa_arr[int(0.885 * h) : int(0.908 * h), int(0.955 * w) : int(0.992 * w)] = (35, 35, 40)
    qa_arr[int(0.892 * h) : int(0.900 * h), int(0.958 * w) : int(0.985 * w)] = (245, 245, 245)
    hud_qa = read_remielle_squad_hud(qa_arr)
    assert hud_qa.swap_ready is False
    assert hud_qa.quick_assist_ready is True


def test_girtablullu_chain_detector_and_remielle_portrait_picker() -> None:
    h, w = 720, 1280
    blank = _blank(w, h)
    assert detect_girtablullu_chain(Frame(blank)).detected is False

    # Draw sliced red bar inside dark backdrop + white countdown timer below
    ch_arr = blank.copy()
    ch_arr[int(0.810 * h) : int(0.838 * h), int(0.320 * w) : int(0.680 * w)] = (20, 20, 25)
    # Sliced red segments (simulating white 'CHAIN ATTACK' text cutting across the red bar)
    for x_start in range(int(0.34 * w), int(0.64 * w), 45):
        ch_arr[int(0.816 * h) : int(0.832 * h), x_start : x_start + 24] = (245, 35, 35)
    # White countdown timer below
    ch_arr[int(0.855 * h) : int(0.888 * h), int(0.455 * w) : int(0.545 * w)] = (245, 245, 245)
    det = detect_girtablullu_chain(Frame(ch_arr))
    assert det.detected is True
    assert det.confidence > 0.5

    # Remielle on left -> 'q', on right -> 'e'
    left_arr = _blank(w, h)
    left_arr[int(0.77 * h) : int(0.88 * h), int(0.25 * w) : int(0.31 * w)] = (230, 120, 175)
    assert pick_chain_attack_key(Frame(left_arr)) == "q"

    right_arr = _blank(w, h)
    right_arr[int(0.77 * h) : int(0.88 * h), int(0.69 * w) : int(0.75 * w)] = (230, 120, 175)
    assert pick_chain_attack_key(Frame(right_arr)) == "e"
