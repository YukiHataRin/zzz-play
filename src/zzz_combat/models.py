"""資料模型定義：ROI、影格、戰鬥訊號、動作類型、預設檔與戰鬥結果。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Literal

import numpy as np


@dataclass(frozen=True)
class RegionOfInterest:
    """標準化矩形區域（座標範圍皆為 0.0～1.0，相對於視窗客戶區寬高）。"""

    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        if not (0.0 <= self.x1 <= self.x2 <= 1.0):
            raise ValueError(
                f"ROI 的 x 座標無效：x1={self.x1}, x2={self.x2}（需滿足 0 <= x1 <= x2 <= 1）"
            )
        if not (0.0 <= self.y1 <= self.y2 <= 1.0):
            raise ValueError(
                f"ROI 的 y 座標無效：y1={self.y1}, y2={self.y2}（需滿足 0 <= y1 <= y2 <= 1）"
            )

    def to_pixel_box(self, width: int, height: int) -> tuple[int, int, int, int]:
        """換算為指定解析度下的整數像素框 ``(left, top, right, bottom)``。"""
        if width <= 0 or height <= 0:
            raise ValueError(f"影像尺寸必須為正整數：width={width}, height={height}")
        px1 = max(0, min(width - 1, int(round(self.x1 * width))))
        py1 = max(0, min(height - 1, int(round(self.y1 * height))))
        px2 = max(px1 + 1, min(width, int(round(self.x2 * width))))
        py2 = max(py1 + 1, min(height, int(round(self.y2 * height))))
        return px1, py1, px2, py2

    def to_dict(self) -> dict[str, float]:
        return {
            "x1": round(self.x1, 4),
            "y1": round(self.y1, 4),
            "x2": round(self.x2, 4),
            "y2": round(self.y2, 4),
        }


@dataclass(frozen=True)
class Frame:
    """單張 RGB ``uint8`` 影像影格與時間戳記（秒）。"""

    data: np.ndarray
    timestamp: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.data, np.ndarray):
            raise TypeError("Frame.data 必須為 numpy.ndarray")
        if self.data.ndim != 3 or self.data.shape[2] != 3:
            raise ValueError(f"Frame.data 形狀必須為 (H, W, 3)，實際為 {self.data.shape}")
        if self.data.dtype != np.uint8:
            raise ValueError(f"Frame.data 型別必須為 uint8，實際為 {self.data.dtype}")

    @property
    def height(self) -> int:
        return int(self.data.shape[0])

    @property
    def width(self) -> int:
        return int(self.data.shape[1])


class CombatSignal(str, Enum):
    """戰鬥視覺偵測訊號列舉。"""

    NONE = "none"
    RED_FLASH = "red_flash"
    YELLOW_FLASH = "yellow_flash"
    YELLOW_X_FLASH = "yellow_x_flash"
    CHAIN_ATTACK = "chain_attack"
    VICTORY = "victory"
    DEFEAT = "defeat"


class ActionType(str, Enum):
    """戰鬥控制器可執行的動作類型。"""

    BASIC_ATTACK = "basic_attack"
    HOLD_ATTACK = "hold_attack"
    EX_SPECIAL = "ex_special"
    ULTIMATE = "ultimate"
    DODGE = "dodge"
    DODGE_COUNTER = "dodge_counter"
    PARRY = "parry"
    ASSIST_FOLLOWUP = "assist_followup"
    CHAIN_LEFT = "chain_left"
    CHAIN_RIGHT = "chain_right"
    CHAIN_SKIP = "chain_skip"
    SWITCH_NEXT = "switch_next"
    SWITCH_PREV = "switch_prev"
    SWITCH_BACKUP = "switch_backup"
    LOCK_ON = "lock_on"
    RELEASE_KEYS = "release_keys"


@dataclass(frozen=True)
class FlashDetection:
    """黃光／紅光閃光偵測結果與除錯指標。"""

    signal: CombatSignal
    yellow_pixels: int
    red_pixels: int
    yellow_max_h_run: int
    yellow_max_v_run: int
    red_max_h_run: int
    red_max_v_run: int
    yellow_cross_score: float
    red_cross_score: float
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal": self.signal.value,
            "yellow_pixels": self.yellow_pixels,
            "red_pixels": self.red_pixels,
            "yellow_max_h_run": self.yellow_max_h_run,
            "yellow_max_v_run": self.yellow_max_v_run,
            "red_max_h_run": self.red_max_h_run,
            "red_max_v_run": self.red_max_v_run,
            "yellow_cross_score": round(self.yellow_cross_score, 4),
            "red_cross_score": round(self.red_cross_score, 4),
            "confidence": round(self.confidence, 4),
        }


@dataclass(frozen=True)
class ChainDetection:
    """連攜技（Chain Attack）1px 紅條與下方黑條偵測結果。"""

    detected: bool
    longest_run_px: int
    required_run_px: int
    red_pixels: int
    black_bar_ratio: float
    black_bar_max_v: float
    blocked_by_all_red: bool
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected": self.detected,
            "longest_run_px": self.longest_run_px,
            "required_run_px": self.required_run_px,
            "red_pixels": self.red_pixels,
            "black_bar_ratio": round(self.black_bar_ratio, 4),
            "black_bar_max_v": round(self.black_bar_max_v, 2),
            "blocked_by_all_red": self.blocked_by_all_red,
            "confidence": round(self.confidence, 4),
        }


@dataclass(frozen=True)
class BattleEndDetection:
    """戰鬥結束（勝利／失敗）偵測結果。"""

    signal: CombatSignal
    source: Literal["none", "heuristic", "callback"]
    confidence: float
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal": self.signal.value,
            "source": self.source,
            "confidence": round(self.confidence, 4),
            "details": self.details,
        }


@dataclass(frozen=True)
class CombatPreset:
    """戰鬥輪轉與反應參數預設檔（參考 OneDragon §4.3 隊伍原型）。"""

    name: str
    description: str
    chain_preference: Literal["left", "right", "skip"] = "right"
    yellow_action: Literal["parry", "dodge"] = "parry"
    red_action: Literal["dodge_left", "dodge"] = "dodge_left"
    switch_key: Literal["space", "c"] = "space"
    parry_followup_hits: int = 4
    dodge_counter_hits: int = 3
    basic_combo_hits: int = 1
    ex_special_interval_sec: float = 2.0
    ultimate_interval_sec: float = 12.0
    switch_interval_sec: float = 8.0
    lock_on_interval_sec: float = 5.0
    parry_lockout_sec: float = 0.6
    dodge_lockout_sec: float = 0.45
    chain_lockout_sec: float = 1.0
    ultimate_lockout_sec: float = 2.5
    ex_lockout_sec: float = 0.3
    flash_cooldown_sec: float = 0.25
    end_debounce_frames: int = 3
    opening_hold_attacks: int = 0
    hold_attack_sec: float = 0.85
    hold_attack_every_n_attacks: int = 0
    hold_attack_lockout_sec: float = 0.35
    hold_attack_on_switch: bool = False
    ex_hold_sec: float = 0.025
    switch_after_ex: bool = False
    slot_rotations: tuple[tuple[str, ...], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CombatResult:
    """單次戰鬥執行結束後回傳的統計結果。"""

    status: Literal["victory", "defeat", "timeout", "aborted"]
    elapsed_sec: float
    ticks: int
    dodges: int
    parries: int
    chains: int
    ultimates: int
    ex_specials: int
    attacks: int
    switches: int
    preset: str
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "elapsed_sec": round(self.elapsed_sec, 3),
            "ticks": self.ticks,
            "dodges": self.dodges,
            "parries": self.parries,
            "chains": self.chains,
            "ultimates": self.ultimates,
            "ex_specials": self.ex_specials,
            "attacks": self.attacks,
            "switches": self.switches,
            "preset": self.preset,
            "notes": list(self.notes),
        }
