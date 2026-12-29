"""純 NumPy／Pillow 戰鬥視覺偵測模組單元測試。"""

from __future__ import annotations

import numpy as np

from zzz_combat.models import CombatSignal, Frame
from zzz_combat.vision import (
    FAIL_EXIT_ROI,
    RESULT_DONE_ROI,
    RESULT_RETREAT_ROI,
    RESULT_RETRY_ROI,
    analyze_frame,
    detect_battle_end,
    detect_chain_attack,
    detect_flash,
    rgb_to_hsv_ocv,
)


def _blank_frame(width: int = 1280, height: int = 720, fill: tuple[int, int, int] = (20, 20, 25)) -> Frame:
    arr = np.empty((height, width, 3), dtype=np.uint8)
    arr[...] = fill
    return Frame(data=arr, timestamp=1.25)


def _draw_cross(
    frame: Frame,
    cx: int,
    cy: int,
    color: tuple[int, int, int],
    half_w: int,
    half_h: int,
    thickness: int = 6,
) -> Frame:
    arr = frame.data.copy()
    t = max(1, thickness // 2)
    arr[max(0, cy - t) : min(frame.height, cy + t), max(0, cx - half_w) : min(frame.width, cx + half_w)] = color
    arr[max(0, cy - half_h) : min(frame.height, cy + half_h), max(0, cx - t) : min(frame.width, cx + t)] = color
    return Frame(data=arr, timestamp=frame.timestamp)


def _draw_chain_bar(
    frame: Frame,
    run_px: int,
    *,
    bar_rgb: tuple[int, int, int] = (255, 25, 20),
    below_rgb: tuple[int, int, int] = (20, 20, 20),
) -> Frame:
    arr = frame.data.copy()
    w, h = frame.width, frame.height
    x1 = int(round(770 / 1920 * w))
    y_bar = int(round(895 / 1080 * h))
    x_end = min(int(round(1152 / 1920 * w)), x1 + run_px)
    arr[y_bar : y_bar + max(1, int(round(h / 1080))), x1:x_end] = bar_rgb

    offset_px = max(1, int(round(4 / 1080 * h)))
    rows = max(1, int(round(3 / 1080 * h)))
    by1 = min(h - 1, y_bar + offset_px)
    by2 = min(h, by1 + rows)
    arr[by1:by2, x1:x_end] = below_rgb
    return Frame(data=arr, timestamp=frame.timestamp)


def test_rgb_to_hsv_ocv_primary_colors() -> None:
    rgb = np.array(
        [[[255, 0, 0], [255, 230, 30], [0, 255, 0], [0, 0, 0]]],
        dtype=np.uint8,
    )
    hsv = rgb_to_hsv_ocv(rgb)
    # 紅色：H≈0, S=255, V=255
    assert hsv[0, 0, 0] in (0, 180)
    assert hsv[0, 0, 1] == 255
    assert hsv[0, 0, 2] == 255
    # 黃色：H∈[15, 35], S≥200, V=255
    assert 15 <= hsv[0, 1, 0] <= 35
    assert hsv[0, 1, 1] >= 200
    assert hsv[0, 1, 2] == 255
    # 綠色：H≈60
    assert hsv[0, 2, 0] == 60
    # 黑色：0, 0, 0
    assert tuple(hsv[0, 3]) == (0, 0, 0)


def test_detect_yellow_cross_flash_720p_and_1080p() -> None:
    for w, h in ((1280, 720), (1920, 1080)):
        frame = _draw_cross(
            _blank_frame(w, h),
            cx=w // 2,
            cy=h // 2,
            color=(255, 230, 40),
            half_w=int(w * 0.2),
            half_h=int(h * 0.2),
            thickness=max(4, int(h * 0.008)),
        )
        det = detect_flash(frame)
        assert det.signal == CombatSignal.YELLOW_FLASH
        assert det.yellow_cross_score > 0.5
        assert det.yellow_max_h_run >= int(w * 0.25)


def test_detect_red_cross_flash() -> None:
    # 紅光要求 S ∈ [70, 200], V ∈ [230, 255]：採用 (255, 110, 110)（S≈145, V=255）
    frame = _draw_cross(
        _blank_frame(1280, 720),
        cx=640,
        cy=360,
        color=(255, 110, 110),
        half_w=240,
        half_h=140,
        thickness=6,
    )
    det = detect_flash(frame)
    assert det.signal == CombatSignal.RED_FLASH
    assert det.red_cross_score > 0.5
    assert det.confidence > 0.5


def test_reject_ordinary_yellow_and_red_blobs() -> None:
    # 大塊黃色粒子方塊（寬厚比接近 1:1，不可誤判為黃光招架）
    y_frame = _blank_frame(1280, 720)
    y_arr = y_frame.data.copy()
    y_arr[260:460, 540:740] = (255, 230, 40)
    assert detect_flash(Frame(y_arr)).signal == CombatSignal.NONE

    # 寬厚但非細長之紅色技能特效
    r_frame = _blank_frame(1280, 720)
    r_arr = r_frame.data.copy()
    r_arr[250:430, 400:760] = (255, 110, 110)
    assert detect_flash(Frame(r_arr)).signal == CombatSignal.NONE


def test_flash_hud_mask_ignores_boss_bar_and_corners() -> None:
    frame = _blank_frame(1280, 720)
    arr = frame.data.copy()
    # 頂部中央 Boss 血條位置畫一條細長黃線，應被 HUD 遮罩排除
    arr[15:21, 470:830] = (255, 230, 40)
    det = detect_flash(Frame(arr))
    assert det.signal == CombatSignal.NONE
    assert det.yellow_pixels == 0


def test_detect_chain_attack_with_black_bar() -> None:
    frame = _draw_chain_bar(_blank_frame(1920, 1080), run_px=260, below_rgb=(20, 20, 20))
    det = detect_chain_attack(frame)
    assert det.detected is True
    assert det.longest_run_px >= 200
    assert det.required_run_px == 200
    assert det.blocked_by_all_red is False
    assert det.confidence == 1.0


def test_reject_all_red_ultimate_without_black_bar() -> None:
    # 必殺技全紅畫面：紅條下方 4px 仍為高亮紅色（V=250 > 150）
    frame = _draw_chain_bar(_blank_frame(1920, 1080), run_px=300, below_rgb=(250, 40, 40))
    det = detect_chain_attack(frame)
    assert det.detected is False
    assert det.blocked_by_all_red is True
    assert det.black_bar_max_v >= 230.0


def test_reject_short_chain_bar() -> None:
    frame = _draw_chain_bar(_blank_frame(1920, 1080), run_px=120, below_rgb=(10, 10, 10))
    det = detect_chain_attack(frame)
    assert det.detected is False
    assert det.longest_run_px == 120
    assert det.blocked_by_all_red is False


def test_detect_chain_attack_scaled_720p() -> None:
    frame = _draw_chain_bar(_blank_frame(1280, 720), run_px=180, below_rgb=(15, 15, 15))
    det = detect_chain_attack(frame)
    assert det.detected is True
    assert det.required_run_px == int(round(1280 * 200 / 1920))


def test_detect_battle_end_victory_defeat_and_callback() -> None:
    # 空白暗畫面不應誤判
    blank = _blank_frame(1280, 720, fill=(30, 30, 35))
    assert detect_battle_end(blank).signal == CombatSignal.NONE

    # 勝利結算：右下「完成」與「再來一次」同時亮白高對比
    win_arr = blank.data.copy()
    for roi in (RESULT_DONE_ROI, RESULT_RETRY_ROI):
        x1, y1, x2, y2 = roi.to_pixel_box(1280, 720)
        win_arr[y1:y2, x1:x2] = (235, 235, 235)
    win_det = detect_battle_end(Frame(win_arr))
    assert win_det.signal == CombatSignal.VICTORY
    assert win_det.source == "heuristic"

    # 失敗結算：中央偏暗，左下「撤退」與右下「退出」同時亮起
    fail_arr = _blank_frame(1280, 720, fill=(15, 15, 20)).data.copy()
    for roi in (RESULT_RETREAT_ROI, FAIL_EXIT_ROI):
        x1, y1, x2, y2 = roi.to_pixel_box(1280, 720)
        fail_arr[y1:y2, x1:x2] = (230, 230, 230)
    fail_det = detect_battle_end(Frame(fail_arr))
    assert fail_det.signal == CombatSignal.DEFEAT
    assert fail_det.source == "heuristic"

    # 可插拔 callback 優先覆蓋
    cb_det = detect_battle_end(blank, callback=lambda _f: CombatSignal.VICTORY)
    assert cb_det.signal == CombatSignal.VICTORY
    assert cb_det.source == "callback"
    assert cb_det.confidence == 1.0


def test_analyze_frame_structured_output() -> None:
    frame = _draw_cross(
        _blank_frame(1280, 720),
        cx=640,
        cy=360,
        color=(255, 230, 40),
        half_w=240,
        half_h=140,
        thickness=6,
    )
    analysis = analyze_frame(frame)
    assert analysis["frame_size"] == {"width": 1280, "height": 720}
    assert analysis["primary_signal"] == "yellow_flash"
    assert analysis["flash"]["signal"] == "yellow_flash"
    assert analysis["chain_attack"]["detected"] is False
    assert analysis["battle_end"]["signal"] == "none"
