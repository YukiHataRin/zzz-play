"""絕區零（Zenless Zone Zero）輕量級純視覺自動戰鬥套件。"""

from zzz_combat.engine import CombatEngine
from zzz_combat.models import (
    ActionType,
    BattleEndDetection,
    ChainDetection,
    CombatPreset,
    CombatResult,
    CombatSignal,
    FlashDetection,
    Frame,
    RegionOfInterest,
)
from zzz_combat.presets import get_preset, list_presets, load_preset
from zzz_combat.vision import (
    ChainAttackConfig,
    FlashConfig,
    analyze_frame,
    detect_battle_end,
    detect_chain_attack,
    detect_flash,
)

__all__ = [
    "ActionType",
    "BattleEndDetection",
    "ChainAttackConfig",
    "ChainDetection",
    "CombatEngine",
    "CombatPreset",
    "CombatResult",
    "CombatSignal",
    "FlashConfig",
    "FlashDetection",
    "Frame",
    "RegionOfInterest",
    "analyze_frame",
    "detect_battle_end",
    "detect_chain_attack",
    "detect_flash",
    "get_preset",
    "list_presets",
    "load_preset",
]

__version__ = "0.1.0"
