"""純 NumPy + Pillow 輕量級戰鬥視覺偵測模組。

設計原則（對照 ``docs/reference-research.md`` §2.7、§4.1、§4.2）：
- 不依賴 OpenCV、ONNX、PyTorch 等重型套件，於 macOS 與 Windows 皆可快速執行。
- 所有 ROI 皆以標準化座標（0.0～1.0）定義，等比縮放適配任意 16:9 解析度。
- HSV 轉換對齊 OpenCV 慣例：``H ∈ [0, 180]``、``S ∈ [0, 255]``、``V ∈ [0, 255]``。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

from zzz_combat.models import (
    BattleEndDetection,
    ChainDetection,
    CombatSignal,
    FlashDetection,
    Frame,
    RegionOfInterest,
)

# 預設 HUD 干擾遮罩（來自 sMythicalBird 1280×720 規格與 docs §4.1 修正後之 Boss 血條）
DEFAULT_FLASH_MASKS: tuple[RegionOfInterest, ...] = (
    # 左上角能量條區域：[60, 120, 280, 160] @ 1280×720
    RegionOfInterest(60 / 1280, 120 / 720, 280 / 1280, 160 / 720),
    # 右下角技能按鈕區：[1160, 520, 1210, 680] @ 1280×720 與 1080p 右下按鍵群
    RegionOfInterest(1160 / 1280, 520 / 720, 1210 / 1280, 680 / 720),
    RegionOfInterest(1400 / 1920, 775 / 1080, 1835 / 1920, 1025 / 1080),
    # 頂部中央 Boss 血條（修正 docs §4.1 所載原碼變數誤用筆誤）
    RegionOfInterest(460 / 1280, 2 / 720, 840 / 1280, 34 / 720),
)

# 戰鬥結算／失敗按鈕 ROI（來自 OneDragon battle.yml / battle_result_fail.yml，1920×1080）
RESULT_DONE_ROI = RegionOfInterest(1566 / 1920, 1004 / 1080, 1832 / 1920, 1056 / 1080)
RESULT_RETRY_ROI = RegionOfInterest(1232 / 1920, 1006 / 1080, 1508 / 1920, 1052 / 1080)
RESULT_RETREAT_ROI = RegionOfInterest(526 / 1920, 848 / 1080, 746 / 1920, 912 / 1080)
FAIL_EXIT_ROI = RegionOfInterest(1570 / 1920, 1004 / 1080, 1828 / 1920, 1052 / 1080)
NORMAL_ATTACK_BTN_ROI = RegionOfInterest(1403 / 1920, 916 / 1080, 1505 / 1920, 1017 / 1080)
CENTER_STAGE_ROI = RegionOfInterest(0.25, 0.2, 0.75, 0.75)

BattleEndCallback = Callable[[Frame], CombatSignal | None]


@dataclass(frozen=True)
class FlashConfig:
    """黃光／紅光閃光 HSV 閾值與細長星芒形態學參數。"""

    # 黃光 HSV（對齊 docs §4.1：H 15..35, S 80..255, V 160..255）
    yellow_h_min: int = 15
    yellow_h_max: int = 35
    yellow_s_min: int = 80
    yellow_s_max: int = 255
    yellow_v_min: int = 160
    yellow_v_max: int = 255

    # 紅光 HSV（雙區段跨 0/180，預設 V 230..255 可調）
    red_h_high_min: int = 170
    red_h_high_max: int = 180
    red_h_low_min: int = 0
    red_h_low_max: int = 10
    red_s_min: int = 70
    red_s_max: int = 200
    red_v_min: int = 230
    red_v_max: int = 255

    # 形態學閉運算與細長星芒比例參數（等比縮放至實際影格尺寸）
    morph_kernel_ratio_x: float = 60.0 / 1280.0
    morph_kernel_ratio_y: float = 60.0 / 720.0
    min_streak_width_ratio: float = 260.0 / 1280.0
    min_streak_height_ratio: float = 160.0 / 720.0
    max_thickness_ratio: float = 50.0 / 720.0
    min_aspect_ratio: float = 8.0
    mask_rois: tuple[RegionOfInterest, ...] = field(default=DEFAULT_FLASH_MASKS)
    prefer_yellow_over_red: bool = True


@dataclass(frozen=True)
class ChainAttackConfig:
    """連攜技 1px 紅條與下方黑條偵測參數（對齊 OneDragon §4.2）。"""

    # OneDragon battle.yml 连携条：[770, 895, 1152, 896] @ 1920×1080
    bar_roi: RegionOfInterest = field(
        default_factory=lambda: RegionOfInterest(770 / 1920, 895 / 1080, 1152 / 1920, 896 / 1080)
    )
    black_offset_ratio: float = 4.0 / 1080.0
    black_sample_rows_ratio: float = 3.0 / 1080.0
    min_run_ratio: float = 200.0 / 1920.0
    red_h_low_max: int = 9
    red_h_high_min: int = 178
    red_s_min: int = 189
    red_v_min: int = 235
    black_v_max: float = 150.0


def load_frame_from_image(path: str | Path, timestamp: float = 0.0) -> Frame:
    """從 PNG／JPG 等圖檔讀取並轉為 RGB ``uint8`` :class:`Frame`。"""
    img_path = Path(path)
    if not img_path.is_file():
        raise FileNotFoundError(f"找不到影像檔案：{img_path}")
    with Image.open(img_path) as img:
        rgb = np.asarray(img.convert("RGB"), dtype=np.uint8)
    return Frame(data=rgb, timestamp=timestamp)


def rgb_to_hsv_ocv(rgb: np.ndarray) -> np.ndarray:
    """將 RGB ``uint8`` 影像轉換為 OpenCV 慣例之 HSV ``uint8`` 陣列。

    回傳值通道範圍：``H ∈ [0, 180]``、``S ∈ [0, 255]``、``V ∈ [0, 255]``。
    """
    arr = rgb.astype(np.float32)
    r = arr[..., 0]
    g = arr[..., 1]
    b = arr[..., 2]

    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nz = delta > 0.0

    r_max = nz & (cmax == r)
    g_max = nz & (cmax == g) & ~r_max
    b_max = nz & ~r_max & ~g_max

    h[r_max] = (60.0 * ((g[r_max] - b[r_max]) / delta[r_max])) % 360.0
    h[g_max] = 60.0 * ((b[g_max] - r[g_max]) / delta[g_max]) + 120.0
    h[b_max] = 60.0 * ((r[b_max] - g[b_max]) / delta[b_max]) + 240.0

    # OpenCV 使用 H / 2，範圍 0..180
    h_ocv = np.clip(np.round(h * 0.5), 0.0, 180.0).astype(np.uint8)

    s = np.zeros_like(cmax)
    nonzero_v = cmax > 0.0
    s[nonzero_v] = (delta[nonzero_v] / cmax[nonzero_v]) * 255.0
    s_u8 = np.clip(np.round(s), 0.0, 255.0).astype(np.uint8)
    v_u8 = np.clip(np.round(cmax), 0.0, 255.0).astype(np.uint8)

    return np.stack((h_ocv, s_u8, v_u8), axis=-1)


def _morph_dilate_1d(mask: np.ndarray, window: int, axis: int) -> np.ndarray:
    """使用前綴和（O(H*W)）實作高速純 NumPy 1D 膨脹運算。"""
    if window <= 1:
        return mask
    pad_left = window // 2
    pad_right = window - 1 - pad_left
    pad_width = ((0, 0), (pad_left, pad_right)) if axis == 1 else ((pad_left, pad_right), (0, 0))
    padded = np.pad(mask.astype(np.int32), pad_width, mode="constant", constant_values=0)
    if axis == 1:
        csum = np.pad(np.cumsum(padded, axis=1), ((0, 0), (1, 0)), mode="constant", constant_values=0)
        counts = csum[:, window:] - csum[:, :-window]
    else:
        csum = np.pad(np.cumsum(padded, axis=0), ((1, 0), (0, 0)), mode="constant", constant_values=0)
        counts = csum[window:, :] - csum[:-window, :]
    return counts > 0


def _morph_erode_1d(mask: np.ndarray, window: int, axis: int) -> np.ndarray:
    """使用前綴和（O(H*W)）實作高速純 NumPy 1D 侵蝕運算。"""
    if window <= 1:
        return mask
    pad_left = window // 2
    pad_right = window - 1 - pad_left
    pad_width = ((0, 0), (pad_left, pad_right)) if axis == 1 else ((pad_left, pad_right), (0, 0))
    padded = np.pad(mask.astype(np.int32), pad_width, mode="constant", constant_values=1)
    if axis == 1:
        csum = np.pad(np.cumsum(padded, axis=1), ((0, 0), (1, 0)), mode="constant", constant_values=0)
        counts = csum[:, window:] - csum[:, :-window]
    else:
        csum = np.pad(np.cumsum(padded, axis=0), ((1, 0), (0, 0)), mode="constant", constant_values=0)
        counts = csum[window:, :] - csum[:-window, :]
    return counts == window


def morph_close_1d(mask: np.ndarray, window: int, axis: int) -> np.ndarray:
    """純 NumPy 1D 形態學閉運算（膨脹後侵蝕，補齊閃光星芒細小斷裂）。"""
    if window <= 1:
        return mask
    return _morph_erode_1d(_morph_dilate_1d(mask, window, axis), window, axis)


def _longest_true_run_1d(row: np.ndarray) -> tuple[int, int, int]:
    """回傳 1D 布林陣列中最長連續 True 區段之 ``(length, start, end_exclusive)``。"""
    if not np.any(row):
        return 0, 0, 0
    padded = np.concatenate(([False], row, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1)
    lengths = ends - starts
    idx = int(np.argmax(lengths))
    return int(lengths[idx]), int(starts[idx]), int(ends[idx])


def _evaluate_streak_axis(
    closed_mask: np.ndarray,
    raw_mask: np.ndarray,
    min_len: int,
    max_thickness: int,
    min_aspect: float,
    horizontal: bool,
) -> tuple[int, float]:
    """評估單一方向是否存在細長閃光條紋，回傳 ``(最佳有效長度, 分數 0..1+)``。

    一般粒子／方塊因垂直或水平厚度過粗且長寬比不足，會被過濾掉。
    """
    arr = closed_mask if horizontal else closed_mask.T
    raw_arr = raw_mask if horizontal else raw_mask.T
    n_lines = arr.shape[0]

    # 快速篩選候選列／欄（像素總數須達到 min_len）
    line_sums = np.sum(arr, axis=1)
    candidates = np.flatnonzero(line_sums >= min_len)
    if candidates.size == 0:
        return 0, 0.0

    best_len = 0
    best_score = 0.0
    max_raw_len = 0

    for line_idx in candidates:
        run_len, start, end = _longest_true_run_1d(arr[line_idx])
        if run_len < min_len:
            continue
        if run_len > max_raw_len:
            max_raw_len = run_len

        # 於該區段檢查垂直方向有效厚度（中位數，容許十字交叉點局部變粗）
        strip = raw_arr[:, start:end]
        # 對每一欄找出與目前 line_idx 相連的連續厚度
        col_heights: list[int] = []
        # 抽樣最多 64 欄加速大尺寸畫面
        step = max(1, strip.shape[1] // 64)
        for col in range(0, strip.shape[1], step):
            if not strip[line_idx, col]:
                continue
            top = int(line_idx)
            while top > 0 and strip[top - 1, col]:
                top -= 1
            bottom = int(line_idx)
            while bottom + 1 < n_lines and strip[bottom + 1, col]:
                bottom += 1
            col_heights.append(bottom - top + 1)

        if not col_heights:
            continue
        thickness = float(np.median(col_heights))
        aspect = run_len / max(thickness, 1.0)
        if thickness <= max_thickness and aspect >= min_aspect:
            score = min(1.0, (run_len / max(min_len, 1)) * 0.6 + min(aspect / (min_aspect * 2.0), 0.4))
            if run_len > best_len or score > best_score:
                best_len = run_len
                best_score = score

    return best_len, best_score


def _score_flash_color(mask: np.ndarray, config: FlashConfig) -> tuple[int, int, int, float]:
    """對單色二值遮罩執行水平／垂直閉運算與十字細長星芒評分。"""
    pixel_count = int(np.count_nonzero(mask))
    if pixel_count == 0:
        return 0, 0, 0, 0.0

    height, width = mask.shape
    h_win = max(5, int(round(width * config.morph_kernel_ratio_x)))
    v_win = max(5, int(round(height * config.morph_kernel_ratio_y)))
    min_h_len = max(20, int(round(width * config.min_streak_width_ratio)))
    min_v_len = max(20, int(round(height * config.min_streak_height_ratio)))
    max_h_thick = max(3, int(round(height * config.max_thickness_ratio)))
    max_v_thick = max(3, int(round(width * (config.max_thickness_ratio * height / width))))

    # 快速略過像素數量明顯不足的影格
    if pixel_count < min(min_h_len, min_v_len):
        return pixel_count, 0, 0, 0.0

    h_closed = morph_close_1d(mask, h_win, axis=1)
    v_closed = morph_close_1d(mask, v_win, axis=0)

    h_len, h_score = _evaluate_streak_axis(
        h_closed, mask, min_h_len, max_h_thick, config.min_aspect_ratio, horizontal=True
    )
    v_len, v_score = _evaluate_streak_axis(
        v_closed, mask, min_v_len, max_v_thick, config.min_aspect_ratio, horizontal=False
    )

    # 若同時出現細長水平與垂直星芒（十字閃光），給予額外信心加成
    if h_score > 0.0 and v_score > 0.0:
        cross_score = min(1.0, max(h_score, v_score) + 0.2 * min(h_score, v_score))
    else:
        cross_score = max(h_score, v_score)

    return pixel_count, h_len, v_len, cross_score


def detect_flash(frame: Frame, config: FlashConfig | None = None) -> FlashDetection:
    """偵測畫面中的黃光（招架）或紅光（閃避）十字閃光。"""
    cfg = config or FlashConfig()
    # 高解析度（如 1440p／4K）先等比降採樣以維持 15–20 Hz 即時偵測效能
    stride = max(1, frame.width // 640) if frame.width > 960 else 1
    sampled = frame.data[::stride, ::stride] if stride > 1 else frame.data
    sh, sw = sampled.shape[:2]
    hsv = rgb_to_hsv_ocv(sampled).copy()

    # 遮蔽 HUD 角落與 Boss 血條，避免介面亮色干擾
    for roi in cfg.mask_rois:
        x1, y1, x2, y2 = roi.to_pixel_box(sw, sh)
        hsv[y1:y2, x1:x2] = 0

    h = hsv[..., 0]
    s = hsv[..., 1]
    v = hsv[..., 2]

    yellow_mask = (
        (h >= cfg.yellow_h_min)
        & (h <= cfg.yellow_h_max)
        & (s >= cfg.yellow_s_min)
        & (s <= cfg.yellow_s_max)
        & (v >= cfg.yellow_v_min)
        & (v <= cfg.yellow_v_max)
    )
    red_hue_mask = ((h >= cfg.red_h_high_min) & (h <= cfg.red_h_high_max)) | (
        (h >= cfg.red_h_low_min) & (h <= cfg.red_h_low_max)
    )
    red_mask = (
        red_hue_mask
        & (s >= cfg.red_s_min)
        & (s <= cfg.red_s_max)
        & (v >= cfg.red_v_min)
        & (v <= cfg.red_v_max)
    )

    y_px, y_h_run, y_v_run, y_score = _score_flash_color(yellow_mask, cfg)
    r_px, r_h_run, r_v_run, r_score = _score_flash_color(red_mask, cfg)

    yellow_hit = y_score > 0.0
    red_hit = r_score > 0.0

    if yellow_hit and red_hit:
        if cfg.prefer_yellow_over_red or y_score >= r_score:
            signal, conf = CombatSignal.YELLOW_FLASH, y_score
        else:
            signal, conf = CombatSignal.RED_FLASH, r_score
    elif yellow_hit:
        signal, conf = CombatSignal.YELLOW_FLASH, y_score
    elif red_hit:
        signal, conf = CombatSignal.RED_FLASH, r_score
    else:
        signal, conf = CombatSignal.NONE, 0.0

    return FlashDetection(
        signal=signal,
        yellow_pixels=y_px * stride * stride,
        red_pixels=r_px * stride * stride,
        yellow_max_h_run=y_h_run * stride,
        yellow_max_v_run=y_v_run * stride,
        red_max_h_run=r_h_run * stride,
        red_max_v_run=r_v_run * stride,
        yellow_cross_score=y_score,
        red_cross_score=r_score,
        confidence=conf,
    )


def detect_chain_attack(
    frame: Frame, config: ChainAttackConfig | None = None
) -> ChainDetection:
    """偵測連攜技 1px 紅條，並以偏移 4px（等比縮放）黑條 V <= 150 排除必殺技全紅誤判。"""
    cfg = config or ChainAttackConfig()
    width, height = frame.width, frame.height
    x1, y1, x2, y2 = cfg.bar_roi.to_pixel_box(width, height)
    required_run = max(1, int(round(width * cfg.min_run_ratio)))

    bar_rgb = frame.data[y1:y2, x1:x2]
    bar_hsv = rgb_to_hsv_ocv(bar_rgb)
    bh, bs, bv = bar_hsv[..., 0], bar_hsv[..., 1], bar_hsv[..., 2]

    red_pixels_2d = (
        ((bh <= cfg.red_h_low_max) | (bh >= cfg.red_h_high_min))
        & (bs >= cfg.red_s_min)
        & (bv >= cfg.red_v_min)
    )
    red_cols = np.any(red_pixels_2d, axis=0)
    red_count = int(np.count_nonzero(red_cols))

    # 計算下方黑條取樣列（1080p 下 offset=4, rows=3 -> y=899..901）
    offset_px = max(1, int(round(height * cfg.black_offset_ratio)))
    sample_rows = max(1, int(round(height * cfg.black_sample_rows_ratio)))
    black_y1 = min(height - 1, y1 + offset_px)
    black_y2 = min(height, black_y1 + sample_rows)

    black_rgb = frame.data[black_y1:black_y2, x1:x2]
    black_v = np.max(black_rgb, axis=-1).astype(np.float32)  # V 與 RGB 最大值完全等價
    col_max_v = np.max(black_v, axis=0)
    black_cols = col_max_v <= cfg.black_v_max

    both_cols = red_cols & black_cols
    longest_valid, _, _ = _longest_true_run_1d(both_cols)
    longest_red_only, _, _ = _longest_true_run_1d(red_cols)

    black_bar_ratio = float(np.mean(black_cols)) if black_cols.size else 0.0
    black_bar_max_v = float(np.max(col_max_v)) if col_max_v.size else 255.0

    detected = longest_valid >= required_run
    blocked_by_all_red = (not detected) and (longest_red_only >= required_run)
    confidence = min(1.0, longest_valid / required_run) if detected else 0.0

    return ChainDetection(
        detected=detected,
        longest_run_px=longest_valid,
        required_run_px=required_run,
        red_pixels=red_count,
        black_bar_ratio=black_bar_ratio,
        black_bar_max_v=black_bar_max_v,
        blocked_by_all_red=blocked_by_all_red,
        confidence=confidence,
    )


def _button_pill_metrics(frame: Frame, roi: RegionOfInterest) -> dict[str, float]:
    """量測按鈕區域之亮度與對比特徵（啟發式，供無 OCR／模板環境參考）。"""
    x1, y1, x2, y2 = roi.to_pixel_box(frame.width, frame.height)
    crop = frame.data[y1:y2, x1:x2]
    hsv = rgb_to_hsv_ocv(crop)
    v = hsv[..., 2].astype(np.float32)
    s = hsv[..., 1].astype(np.float32)

    mean_v = float(np.mean(v))
    bright_ratio = float(np.mean(v >= 195.0))
    light_neutral_ratio = float(np.mean((v >= 195.0) & (s <= 110.0)))
    std_v = float(np.std(v))

    # 與外圍一圈背景亮度比較（真正的 UI 結算按鈕通常明顯亮於暗色底板）
    pad_x = max(2, (x2 - x1) // 8)
    pad_y = max(2, (y2 - y1) // 3)
    ox1 = max(0, x1 - pad_x)
    oy1 = max(0, y1 - pad_y)
    ox2 = min(frame.width, x2 + pad_x)
    oy2 = min(frame.height, y2 + pad_y)
    outer_v = np.max(frame.data[oy1:oy2, ox1:ox2], axis=-1).astype(np.float32)
    border_mask = np.ones(outer_v.shape, dtype=bool)
    border_mask[(y1 - oy1) : (y2 - oy1), (x1 - ox1) : (x2 - ox1)] = False
    border_mean_v = float(np.mean(outer_v[border_mask])) if np.any(border_mask) else mean_v

    return {
        "mean_v": round(mean_v, 2),
        "bright_ratio": round(bright_ratio, 4),
        "light_neutral_ratio": round(light_neutral_ratio, 4),
        "std_v": round(std_v, 2),
        "border_mean_v": round(border_mean_v, 2),
        "contrast_delta": round(mean_v - border_mean_v, 2),
    }


def detect_battle_end(
    frame: Frame,
    callback: BattleEndCallback | None = None,
) -> BattleEndDetection:
    """偵測戰鬥結算（勝利／失敗）畫面。

    注意：
    - 若提供 ``callback``（可接上 Windows 端 OCR 或模板比對函式），將優先採用其結果，
      ``source`` 為 ``"callback"``。
    - 未提供時改採輕量級色彩／亮度對比啟發式檢查（``source`` 為 ``"heuristic"``），
      檢查 ``battle.yml`` 之「完成」、「再來一次」、「撤退」與 ``battle_result_fail.yml``
      之「退出」按鈕 ROI。實機部署建議搭配 OCR 或按鈕模板 callback 以達最高準確率。
    """
    if callback is not None:
        cb_signal = callback(frame)
        if cb_signal in (CombatSignal.VICTORY, CombatSignal.DEFEAT):
            return BattleEndDetection(
                signal=cb_signal,
                source="callback",
                confidence=1.0,
                details={"mode": "pluggable_callback"},
            )

    done_m = _button_pill_metrics(frame, RESULT_DONE_ROI)
    retry_m = _button_pill_metrics(frame, RESULT_RETRY_ROI)
    retreat_m = _button_pill_metrics(frame, RESULT_RETREAT_ROI)
    fail_exit_m = _button_pill_metrics(frame, FAIL_EXIT_ROI)

    cx1, cy1, cx2, cy2 = CENTER_STAGE_ROI.to_pixel_box(frame.width, frame.height)
    center_mean_v = float(np.mean(np.max(frame.data[cy1:cy2, cx1:cx2], axis=-1)))

    def _looks_like_lit_button(m: dict[str, float]) -> bool:
        return (
            m["bright_ratio"] >= 0.45
            and m["mean_v"] >= 165.0
            and m["contrast_delta"] >= 50.0
        )

    def _looks_like_dark_text_pill(m: dict[str, float]) -> bool:
        return (
            m["border_mean_v"] <= 35.0
            and 0.03 <= m["light_neutral_ratio"] <= 0.30
            and m["bright_ratio"] <= 0.35
            and m["std_v"] >= 35.0
            and m["contrast_delta"] >= 8.0
            and (m["light_neutral_ratio"] / max(m["bright_ratio"], 1e-6)) >= 0.75
        )

    top_h = max(1, int(round(frame.height * 0.06)))
    top_x1 = int(round(frame.width * 0.1))
    top_x2 = int(round(frame.width * 0.9))
    top_bar_mean_v = float(np.mean(np.max(frame.data[:top_h, top_x1:top_x2], axis=-1)))

    # 失敗畫面：中央背景偏暗，且左下「撤退」按鈕與右下「退出」按鈕同時呈現高對比亮塊
    defeat_hit = (
        center_mean_v <= 120.0
        and _looks_like_lit_button(retreat_m)
        and _looks_like_lit_button(fail_exit_m)
    )
    if defeat_hit:
        conf = min(
            0.9,
            0.5 + 0.2 * retreat_m["bright_ratio"] + 0.2 * fail_exit_m["bright_ratio"],
        )
        return BattleEndDetection(
            signal=CombatSignal.DEFEAT,
            source="heuristic",
            confidence=conf,
            details={
                "center_mean_v": round(center_mean_v, 2),
                "retreat": retreat_m,
                "fail_exit": fail_exit_m,
                "note": "啟發式按鈕亮度判定；Windows 實機建議接入 OCR／模板 callback",
            },
        )

    # 勝利畫面：右下「完成」與「再來一次」同時呈現高對比按鈕（亮色按鈕或實機深底白字膠囊鈕）
    victory_dual = _looks_like_lit_button(done_m) and _looks_like_lit_button(retry_m)
    victory_dark_pills = (
        top_bar_mean_v <= 20.0
        and _looks_like_dark_text_pill(done_m)
        and _looks_like_dark_text_pill(retry_m)
    )
    victory_single = (
        _looks_like_lit_button(done_m)
        and done_m["light_neutral_ratio"] >= 0.55
        and done_m["contrast_delta"] >= 80.0
        and not _looks_like_lit_button(retreat_m)
    )
    if victory_dual or victory_dark_pills or victory_single:
        base = 0.8 if victory_dark_pills else (0.7 if victory_dual else 0.55)
        conf = min(0.95, base + 0.2 * done_m["bright_ratio"])
        return BattleEndDetection(
            signal=CombatSignal.VICTORY,
            source="heuristic",
            confidence=conf,
            details={
                "top_bar_mean_v": round(top_bar_mean_v, 2),
                "done": done_m,
                "retry": retry_m,
                "dual_button_match": victory_dual or victory_dark_pills,
                "dark_pill_match": victory_dark_pills,
                "note": "啟發式按鈕亮度判定；Windows 實機建議接入 OCR／模板 callback",
            },
        )

    return BattleEndDetection(
        signal=CombatSignal.NONE,
        source="none",
        confidence=0.0,
        details={
            "center_mean_v": round(center_mean_v, 2),
            "done": done_m,
            "retry": retry_m,
            "retreat": retreat_m,
        },
    )


def analyze_frame(
    frame: Frame,
    flash_config: FlashConfig | None = None,
    chain_config: ChainAttackConfig | None = None,
    battle_end_callback: BattleEndCallback | None = None,
) -> dict[str, Any]:
    """對單張影格執行完整戰鬥視覺分析，回傳可供 CLI ``--json`` 輸出之字典。"""
    flash = detect_flash(frame, config=flash_config)
    chain = detect_chain_attack(frame, config=chain_config)
    end = detect_battle_end(frame, callback=battle_end_callback)

    if end.signal in (CombatSignal.VICTORY, CombatSignal.DEFEAT):
        primary = end.signal.value
        confidence = end.confidence
    elif flash.signal != CombatSignal.NONE:
        primary = flash.signal.value
        confidence = flash.confidence
    elif chain.detected:
        primary = CombatSignal.CHAIN_ATTACK.value
        confidence = chain.confidence
    else:
        primary = CombatSignal.NONE.value
        confidence = 0.0

    return {
        "frame_size": {"width": frame.width, "height": frame.height},
        "timestamp": round(frame.timestamp, 4),
        "primary_signal": primary,
        "confidence": round(confidence, 4),
        "flash": flash.to_dict(),
        "chain_attack": chain.to_dict(),
        "battle_end": end.to_dict(),
    }


# ---------------------------------------------------------------------------
# Girtablullu / Deadly Assault Specialist Fast-Path Vision (<2 ms on 1440p)
# ---------------------------------------------------------------------------

GIRTABLULLU_FLASH_MASKS: tuple[RegionOfInterest, ...] = (
    # Top squad bars + Boss HP / Yellow Daze bar
    RegionOfInterest(0.0, 0.0, 1.0, 0.135),
    # Top-left Decibels ("極 3000PTS") banner
    RegionOfInterest(0.0, 0.135, 0.25, 0.235),
    # Top-right timer + Deadly Assault score panel
    RegionOfInterest(0.69, 0.135, 1.0, 0.260),
    # Center-top yellow tutorial / mechanic banner
    RegionOfInterest(0.30, 0.190, 0.72, 0.230),
    # Bottom-right Q / E / Space / Attack / Dodge buttons
    RegionOfInterest(0.72, 0.710, 1.0, 1.0),
)


def _check_plus_cross_fast(
    mask: np.ndarray,
    v_plane: np.ndarray,
    min_h_ratio: float = 0.26,
    min_v_ratio: float = 0.23,
    max_band_density: float = 0.36,
    core_v_min: int = 242,
) -> tuple[int, int, float]:
    """Verify a true 2D '+' cross (both horizontal and vertical streaks intersecting at a bright core)."""
    sh, sw = mask.shape
    if sh < 10 or sw < 10:
        return 0, 0, 0.0

    # 3-row / 3-col sliding OR captures 1-2px thin beams and slight subpixel shift cleanly
    row_band = mask[:-2, :] | mask[1:-1, :] | mask[2:, :]
    col_band = mask[:, :-2] | mask[:, 1:-1] | mask[:, 2:]
    row_counts = np.sum(row_band, axis=1)
    col_counts = np.sum(col_band, axis=0)

    best_r_idx = int(np.argmax(row_counts))
    best_c_idx = int(np.argmax(col_counts))
    h_run = int(row_counts[best_r_idx])
    v_run = int(col_counts[best_c_idx])

    cy = best_r_idx + 1
    cx = best_c_idx + 1

    min_h = max(12, int(round(sw * min_h_ratio)))
    min_v = max(10, int(round(sh * min_v_ratio)))
    if h_run < min_h or v_run < min_v:
        return 0, 0, 0.0

    # Reject bottom-edge floor VFX rings (real boss flashes intersect above bottom 20%)
    if cy < int(0.13 * sh) or cy > int(0.82 * sh):
        return 0, 0, 0.0

    # Bright white-hot core near intersection (cy±5, cx±5)
    y1, y2 = max(0, cy - 5), min(sh, cy + 6)
    x1, x2 = max(0, cx - 5), min(sw, cx + 6)
    if int(np.max(v_plane[y1:y2, x1:x2])) < core_v_min:
        return 0, 0, 0.0

    # Thinness check around the winning row and column to reject blobs/reactors
    hy1, hy2 = max(0, cy - 14), min(sh, cy + 15)
    vx1, vx2 = max(0, cx - 10), min(sw, cx + 11)
    h_density = float(mask[hy1:hy2, :].mean())
    v_density = float(mask[:, vx1:vx2].mean())
    if h_density > max_band_density or v_density > max_band_density:
        return 0, 0, 0.0

    score = min(1.0, 0.5 * (h_run / max(1, min_h)) + 0.5 * (v_run / max(1, min_v)))
    return h_run, v_run, score


def _check_x_cross_fast(
    mask: np.ndarray,
    v_plane: np.ndarray,
    slopes: tuple[float, ...] = (0.68, 0.74),
    min_arm_ratio: float = 0.28,
    min_span_ratio: float = 0.35,
    max_center_density: float = 0.26,
    core_v_min: int = 242,
) -> tuple[int, float]:
    """Detect Girtablullu's diagonal 'X' golden flash (measured ±35° / k≈0.68..0.74 on 16:9)."""
    sh, sw = mask.shape
    ys, xs = np.nonzero(mask)
    min_arm = max(16, int(round(sw * min_arm_ratio)))
    if xs.size < min_arm * 2:
        return 0, 0.0

    ys_f = ys.astype(np.float32)
    xs_f = xs.astype(np.float32)
    best_arm = 0
    best_score = 0.0

    for k in slopes:
        d1 = np.rint(ys_f - k * xs_f).astype(np.int32)
        d2 = np.rint(ys_f + k * xs_f).astype(np.int32)
        off1 = int(d1.min())
        off2 = int(d2.min())
        c1 = np.bincount(d1 - off1)
        c2 = np.bincount(d2 - off2)
        if c1.size < 3 or c2.size < 3:
            continue

        # Smooth 3 adjacent bins to capture 2-3px wide diagonal arms
        s1 = c1[:-2] + c1[1:-1] + c1[2:]
        s2 = c2[:-2] + c2[1:-1] + c2[2:]
        idx1 = int(np.argmax(s1))
        idx2 = int(np.argmax(s2))
        peak1 = int(s1[idx1])
        peak2 = int(s2[idx2])
        if peak1 < min_arm or peak2 < min_arm:
            continue

        val1 = float(idx1 + 1 + off1)
        val2 = float(idx2 + 1 + off2)

        # Verify both diagonal arms actually span wide horizontal distance (rejects compact VFX clusters)
        arm1_xs = xs[np.abs(d1 - int(val1)) <= 1]
        arm2_xs = xs[np.abs(d2 - int(val2)) <= 1]
        if arm1_xs.size < 10 or arm2_xs.size < 10:
            continue
        span1 = float(arm1_xs.max() - arm1_xs.min()) / max(1, sw)
        span2 = float(arm2_xs.max() - arm2_xs.min()) / max(1, sw)
        if span1 < min_span_ratio or span2 < min_span_ratio:
            continue

        # Solve intersection of y - k*x = val1 and y + k*x = val2
        cy = int(round(0.5 * (val1 + val2)))
        cx = int(round((val2 - val1) / (2.0 * k)))
        if not (int(0.12 * sh) <= cy <= int(0.84 * sh) and int(0.08 * sw) <= cx <= int(0.92 * sw)):
            continue

        # Verify bright core at intersection (cy±6, cx±6)
        y1, y2 = max(0, cy - 6), min(sh, cy + 7)
        x1, x2 = max(0, cx - 6), min(sw, cx + 7)
        if int(np.max(v_plane[y1:y2, x1:x2])) < core_v_min:
            continue

        # Verify thin X (reject bright golden fireballs/explosions)
        by1, by2 = max(0, cy - 22), min(sh, cy + 23)
        bx1, bx2 = max(0, cx - 35), min(sw, cx + 36)
        if float(mask[by1:by2, bx1:bx2].mean()) > max_center_density:
            continue

        arm = min(peak1, peak2)
        score = min(1.0, arm / max(1, min_arm))
        if score > best_score or arm > best_arm:
            best_arm = arm
            best_score = score

    return best_arm, best_score


def detect_girtablullu_flash(
    frame: Frame,
    mask_rois: tuple[RegionOfInterest, ...] = GIRTABLULLU_FLASH_MASKS,
    max_fill_ratio: float = 0.042,
) -> FlashDetection:
    """Ultra-fast (<2 ms @ 1440p) 2D '+' Cross & 'X' Flash detector for Deadly Assault / Girtablullu.

    Eliminates Boss Yellow Daze bar, Remielle golden explosions, red background reactors,
    and single-axis slash VFX while catching Yellow '+', Golden 'X' (double-parry), and Red '+' flashes.
    """
    stride = max(1, frame.width // 512)
    sampled = frame.data[::stride, ::stride] if stride > 1 else frame.data
    sh, sw = sampled.shape[:2]
    total_px = float(sh * sw)

    valid = np.ones((sh, sw), dtype=bool)
    for roi in mask_rois:
        x1, y1, x2, y2 = roi.to_pixel_box(sw, sh)
        valid[y1:y2, x1:x2] = False

    r = sampled[..., 0]
    g = sampled[..., 1]
    b = sampled[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    # Pre-filter candidate bright chromatic pixels before computing Hue
    cand = valid & (cmax >= 185) & (delta >= 45)
    yellow_mask = np.zeros((sh, sw), dtype=bool)
    red_mask = np.zeros((sh, sw), dtype=bool)

    cy_idx, cx_idx = np.nonzero(cand)
    if cy_idx.size > 0:
        rf = r[cy_idx, cx_idx].astype(np.float32)
        gf = g[cy_idx, cx_idx].astype(np.float32)
        bf = b[cy_idx, cx_idx].astype(np.float32)
        mx = cmax[cy_idx, cx_idx].astype(np.float32)
        df = delta[cy_idx, cx_idx].astype(np.float32)

        h = np.empty_like(mx)
        r_m = mx == rf
        g_m = (~r_m) & (mx == gf)
        b_m = (~r_m) & (~g_m)
        h[r_m] = (30.0 * ((gf[r_m] - bf[r_m]) / df[r_m])) % 180.0
        h[g_m] = 30.0 * ((bf[g_m] - rf[g_m]) / df[g_m]) + 60.0
        h[b_m] = 30.0 * ((rf[b_m] - gf[b_m]) / df[b_m]) + 120.0
        s = (df / np.maximum(mx, 1.0)) * 255.0

        # Yellow halo: H in [15, 36], S >= 60, V >= 185
        ym_sub = (h >= 15.0) & (h <= 36.0) & (s >= 60.0) & (mx >= 185.0)
        # Red halo: H <= 10 or H >= 168, S >= 75, V >= 195
        rm_sub = ((h <= 10.0) | (h >= 168.0)) & (s >= 75.0) & (mx >= 195.0)

        if np.any(ym_sub):
            yellow_mask[cy_idx[ym_sub], cx_idx[ym_sub]] = True
        if np.any(rm_sub):
            red_mask[cy_idx[rm_sub], cx_idx[rm_sub]] = True

    y_px = int(np.count_nonzero(yellow_mask))
    r_px = int(np.count_nonzero(red_mask))
    y_fill = y_px / max(1.0, total_px)
    r_fill = r_px / max(1.0, total_px)

    y_h, y_v, y_score = (0, 0, 0.0)
    x_arm, x_score = (0, 0.0)
    if 0 < y_px and y_fill <= max_fill_ratio:
        y_h, y_v, y_score = _check_plus_cross_fast(yellow_mask, cmax)
        if y_score <= 0.0:
            x_arm, x_score = _check_x_cross_fast(yellow_mask, cmax)

    r_h, r_v, r_score = (0, 0, 0.0)
    if 0 < r_px and r_fill <= max_fill_ratio:
        r_h, r_v, r_score = _check_plus_cross_fast(red_mask, cmax)

    if x_score > 0.0 and x_score >= y_score and x_score >= r_score:
        signal, conf = CombatSignal.YELLOW_X_FLASH, x_score
        y_h = max(y_h, x_arm)
        y_v = max(y_v, x_arm)
        y_score = x_score
    elif y_score > 0.0 and (r_score <= 0.0 or y_score >= r_score):
        signal, conf = CombatSignal.YELLOW_FLASH, y_score
    elif r_score > 0.0:
        signal, conf = CombatSignal.RED_FLASH, r_score
    else:
        signal, conf = CombatSignal.NONE, 0.0

    return FlashDetection(
        signal=signal,
        yellow_pixels=y_px * stride * stride,
        red_pixels=r_px * stride * stride,
        yellow_max_h_run=y_h * stride,
        yellow_max_v_run=y_v * stride,
        red_max_h_run=r_h * stride,
        red_max_v_run=r_v * stride,
        yellow_cross_score=y_score,
        red_cross_score=r_score,
        confidence=conf,
    )


def pick_chain_attack_key(frame: Frame) -> str:
    """Pick Chain Attack key ('q' left / 'e' right) targeting Remielle's pink portrait."""
    h, w = frame.height, frame.width
    left = frame.data[int(0.77 * h) : int(0.88 * h), int(0.25 * w) : int(0.31 * w)].astype(np.float32)
    right = frame.data[int(0.77 * h) : int(0.88 * h), int(0.69 * w) : int(0.75 * w)].astype(np.float32)
    left_pink = float(left[..., 0].mean() - left[..., 1].mean()) if left.size else 0.0
    right_pink = float(right[..., 0].mean() - right[..., 1].mean()) if right.size else 0.0
    if left_pink >= 18.0 and left_pink > right_pink:
        return "q"
    if right_pink >= 18.0 and right_pink >= left_pink:
        return "e"
    return "e"


def detect_girtablullu_chain(frame: Frame) -> ChainDetection:
    """Frame-1 Chain Attack QTE detector immune to white 'CHAIN ATTACK' text slicing the red bar.

    Calibrated on run_v2.mp4 (#840, #1980, #2040):
    - Bar ROI (0.320, 0.810, 0.680, 0.838): dark backdrop (V <= 85) >= 0.20 AND red fill >= 0.14
    - Timer ROI (0.440, 0.845, 0.560, 0.900): crisp white countdown text (min(R,G,B) >= 180) >= 0.22
    """
    h, w = frame.height, frame.width
    bar = frame.data[int(0.810 * h) : int(0.838 * h), int(0.320 * w) : int(0.680 * w)]
    timer = frame.data[int(0.845 * h) : int(0.900 * h), int(0.440 * w) : int(0.560 * w)]
    if bar.size == 0 or timer.size == 0:
        return ChainDetection(
            detected=False,
            longest_run_px=0,
            required_run_px=1,
            red_pixels=0,
            black_bar_ratio=0.0,
            black_bar_max_v=255.0,
            blocked_by_all_red=False,
            confidence=0.0,
        )

    bar_hsv = rgb_to_hsv_ocv(bar)
    bh, bs, bv = bar_hsv[..., 0], bar_hsv[..., 1], bar_hsv[..., 2]
    bar_dark_ratio = float((bv <= 85).mean())
    bar_red_mask = ((bh <= 10) | (bh >= 170)) & (bs >= 140) & (bv >= 180)
    bar_red_ratio = float(bar_red_mask.mean())
    timer_white_ratio = float((np.min(timer, axis=-1) >= 180).mean())

    detected = (bar_dark_ratio >= 0.20) and (
        ((bar_red_ratio >= 0.08) and (bar_dark_ratio >= 0.22) and (timer_white_ratio >= 0.22))
        or (bar_red_ratio >= 0.24)
    )
    red_px = int(np.count_nonzero(bar_red_mask))
    conf = (
        min(1.0, (bar_red_ratio / 0.25) * 0.65 + (timer_white_ratio / 0.30) * 0.35)
        if detected
        else 0.0
    )
    return ChainDetection(
        detected=detected,
        longest_run_px=int(round(bar_red_ratio * bar.shape[1])),
        required_run_px=max(1, int(round(0.14 * bar.shape[1]))),
        red_pixels=red_px,
        black_bar_ratio=bar_dark_ratio,
        black_bar_max_v=float(bv.min()) if bv.size else 255.0,
        blocked_by_all_red=(bar_red_ratio >= 0.14 and bar_dark_ratio < 0.20),
        confidence=conf,
    )

