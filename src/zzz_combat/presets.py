"""內建戰鬥預設檔與自訂 YAML／JSON 預設檔載入器。

隊伍原型設計參考 ``docs/reference-research.md`` §4.3（OneDragon 自動戰鬥策略）。
"""

from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path
from typing import Any

import yaml

from zzz_combat.models import CombatPreset

BUILTIN_PRESETS: dict[str, CombatPreset] = {
    "universal": CombatPreset(
        name="universal",
        description="全配隊通用（合軸速切）：均衡普攻／強化特殊技／終結技，黃光招架、紅光閃 A",
        chain_preference="right",
        yellow_action="parry",
        red_action="dodge_left",
        switch_key="space",
        parry_followup_hits=4,
        dodge_counter_hits=3,
        basic_combo_hits=1,
        ex_special_interval_sec=2.0,
        ultimate_interval_sec=12.0,
        switch_interval_sec=7.0,
        lock_on_interval_sec=5.0,
        parry_lockout_sec=0.6,
        dodge_lockout_sec=0.45,
        chain_lockout_sec=1.0,
        ultimate_lockout_sec=2.5,
        ex_lockout_sec=0.3,
        flash_cooldown_sec=0.25,
        end_debounce_frames=3,
    ),
    "attack-onfield": CombatPreset(
        name="attack-onfield",
        description="強攻站場－擊破支援速切：延長站場輸出週期，黃光招架反擊，連攜優先切左（支援／強攻）",
        chain_preference="left",
        yellow_action="parry",
        red_action="dodge_left",
        switch_key="space",
        parry_followup_hits=4,
        dodge_counter_hits=3,
        basic_combo_hits=2,
        ex_special_interval_sec=2.2,
        ultimate_interval_sec=10.0,
        switch_interval_sec=10.0,
        lock_on_interval_sec=5.0,
        parry_lockout_sec=0.6,
        dodge_lockout_sec=0.45,
        chain_lockout_sec=1.0,
        ultimate_lockout_sec=2.8,
        ex_lockout_sec=0.35,
        flash_cooldown_sec=0.25,
        end_debounce_frames=3,
    ),
    "anomaly-onfield": CombatPreset(
        name="anomaly-onfield",
        description="異常站場－強攻速切：高頻率施放強化特殊技疊加異常積蓄，連攜優先切右",
        chain_preference="right",
        yellow_action="parry",
        red_action="dodge_left",
        switch_key="space",
        parry_followup_hits=3,
        dodge_counter_hits=3,
        basic_combo_hits=1,
        ex_special_interval_sec=1.4,
        ultimate_interval_sec=11.0,
        switch_interval_sec=6.5,
        lock_on_interval_sec=5.0,
        parry_lockout_sec=0.55,
        dodge_lockout_sec=0.45,
        chain_lockout_sec=1.0,
        ultimate_lockout_sec=2.5,
        ex_lockout_sec=0.25,
        flash_cooldown_sec=0.25,
        end_debounce_frames=3,
    ),
    "stun-onfield": CombatPreset(
        name="stun-onfield",
        description="擊破站場－強攻速切：強化招架與支援突擊連打累積失衡值，失衡期切隊友爆發",
        chain_preference="left",
        yellow_action="parry",
        red_action="dodge_left",
        switch_key="space",
        parry_followup_hits=6,
        dodge_counter_hits=4,
        basic_combo_hits=1,
        ex_special_interval_sec=1.8,
        ultimate_interval_sec=12.0,
        switch_interval_sec=8.5,
        lock_on_interval_sec=4.0,
        parry_lockout_sec=0.65,
        dodge_lockout_sec=0.45,
        chain_lockout_sec=1.0,
        ultimate_lockout_sec=2.5,
        ex_lockout_sec=0.3,
        flash_cooldown_sec=0.25,
        end_debounce_frames=3,
    ),
    "remielle-m6": CombatPreset(
        name="remielle-m6",
        description="雙六命速切（1號位蕾米埃爾雙重擊→長按E進特殊狀態→立刻切2號位葉瞬光長按左鍵變白髮爆發）",
        chain_preference="right",
        yellow_action="parry",
        red_action="dodge_left",
        switch_key="space",
        parry_followup_hits=3,
        dodge_counter_hits=2,
        basic_combo_hits=1,
        ex_special_interval_sec=2.0,
        ultimate_interval_sec=10.0,
        switch_interval_sec=6.0,
        lock_on_interval_sec=5.0,
        parry_lockout_sec=0.5,
        dodge_lockout_sec=0.4,
        chain_lockout_sec=1.0,
        ultimate_lockout_sec=2.5,
        ex_lockout_sec=0.35,
        flash_cooldown_sec=0.65,
        end_debounce_frames=3,
        opening_hold_attacks=2,
        hold_attack_sec=1.0,
        hold_attack_every_n_attacks=3,
        hold_attack_lockout_sec=0.45,
        hold_attack_on_switch=True,
        ex_hold_sec=0.85,
        switch_after_ex=True,
    ),
}

_PRESET_FIELD_NAMES = {f.name for f in fields(CombatPreset)}


def list_presets() -> list[CombatPreset]:
    """回傳所有內建預設檔清單。"""
    return list(BUILTIN_PRESETS.values())


def get_preset(name: str) -> CombatPreset:
    """依名稱取得內建預設檔。"""
    if name not in BUILTIN_PRESETS:
        available = ", ".join(BUILTIN_PRESETS.keys())
        raise KeyError(f"找不到內建預設檔「{name}」，可用選項：{available}")
    return BUILTIN_PRESETS[name]


def _validate_and_build(data: dict[str, Any], fallback_name: str) -> CombatPreset:
    unknown = set(data.keys()) - _PRESET_FIELD_NAMES
    if unknown:
        raise ValueError(f"預設檔包含未知欄位：{', '.join(sorted(unknown))}")

    merged: dict[str, Any] = {
        "name": data.get("name", fallback_name),
        "description": data.get("description", "自訂戰鬥預設檔"),
    }
    for key, val in data.items():
        if key not in ("name", "description"):
            if key == "slot_rotations":
                if not isinstance(val, (list, tuple)):
                    raise ValueError("slot_rotations 必須為二維步驟清單（list[list[str]]）")
                parsed_slots: list[tuple[str, ...]] = []
                for slot_steps in val:
                    if not isinstance(slot_steps, (list, tuple)) or not slot_steps:
                        raise ValueError("slot_rotations 內每個角色的步驟清單不可為空")
                    parsed_slots.append(tuple(str(step).strip().lower() for step in slot_steps))
                merged[key] = tuple(parsed_slots)
            else:
                merged[key] = val

    preset = CombatPreset(**merged)
    if preset.chain_preference not in ("left", "right", "skip"):
        raise ValueError(f"chain_preference 必須為 left / right / skip，實際為 {preset.chain_preference!r}")
    if preset.yellow_action not in ("parry", "dodge"):
        raise ValueError(f"yellow_action 必須為 parry / dodge，實際為 {preset.yellow_action!r}")
    if preset.red_action not in ("dodge_left", "dodge"):
        raise ValueError(f"red_action 必須為 dodge_left / dodge，實際為 {preset.red_action!r}")
    if preset.switch_key not in ("space", "c"):
        raise ValueError(f"switch_key 必須為 space / c，實際為 {preset.switch_key!r}")
    if preset.end_debounce_frames < 1:
        raise ValueError("end_debounce_frames 必須 >= 1")
    return preset


def load_preset(name_or_path: str | Path) -> CombatPreset:
    """依內建名稱或外部 YAML／JSON 檔案路徑載入戰鬥預設檔。"""
    key = str(name_or_path)
    if key in BUILTIN_PRESETS:
        return BUILTIN_PRESETS[key]

    path = Path(name_or_path)
    if not path.is_file():
        available = ", ".join(BUILTIN_PRESETS.keys())
        raise FileNotFoundError(
            f"找不到預設檔「{key}」（非內建名稱，亦非有效檔案路徑）。內建選項：{available}"
        )

    raw_text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix == ".json":
        parsed = json.loads(raw_text)
    elif suffix in (".yml", ".yaml"):
        parsed = yaml.safe_load(raw_text)
    else:
        raise ValueError(f"不支援的預設檔副檔名：{suffix}（僅支援 .yml / .yaml / .json）")

    if not isinstance(parsed, dict):
        raise ValueError(f"預設檔內容必須為鍵值對物件（dict），實際為 {type(parsed).__name__}")

    return _validate_and_build(parsed, fallback_name=path.stem)
