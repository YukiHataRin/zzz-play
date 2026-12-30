"""CombatEngine 狀態機、預設檔載入與控制器單元測試。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from zzz_combat.controller import SCAN_CODES, MockBackend, WindowsBackend
from zzz_combat.engine import CombatEngine
from zzz_combat.models import CombatPreset, CombatSignal, Frame
from zzz_combat.presets import get_preset, list_presets, load_preset
from zzz_combat.vision import RESULT_DONE_ROI, RESULT_RETRY_ROI


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, dt: float) -> None:
        self.t += dt


def _blank(w: int = 1280, h: int = 720) -> Frame:
    return Frame(np.full((h, w, 3), 20, dtype=np.uint8), timestamp=0.0)


def _yellow_flash(w: int = 1280, h: int = 720) -> Frame:
    arr = np.full((h, w, 3), 20, dtype=np.uint8)
    arr[h // 2 - 3 : h // 2 + 3, w // 2 - 240 : w // 2 + 240] = (255, 230, 40)
    arr[h // 2 - 140 : h // 2 + 140, w // 2 - 3 : w // 2 + 3] = (255, 230, 40)
    return Frame(arr, timestamp=0.0)


def _red_flash(w: int = 1280, h: int = 720) -> Frame:
    arr = np.full((h, w, 3), 20, dtype=np.uint8)
    arr[h // 2 - 3 : h // 2 + 3, w // 2 - 240 : w // 2 + 240] = (255, 110, 110)
    arr[h // 2 - 140 : h // 2 + 140, w // 2 - 3 : w // 2 + 3] = (255, 110, 110)
    return Frame(arr, timestamp=0.0)


def _chain_bar(w: int = 1920, h: int = 1080) -> Frame:
    arr = np.full((h, w, 3), 20, dtype=np.uint8)
    x1 = 770
    arr[895:896, x1 : x1 + 260] = (255, 25, 20)
    arr[899:902, x1 : x1 + 260] = (10, 10, 10)
    return Frame(arr, timestamp=0.0)


def _victory(w: int = 1280, h: int = 720) -> Frame:
    arr = np.full((h, w, 3), 20, dtype=np.uint8)
    for roi in (RESULT_DONE_ROI, RESULT_RETRY_ROI):
        x1, y1, x2, y2 = roi.to_pixel_box(w, h)
        arr[y1:y2, x1:x2] = (235, 235, 235)
    return Frame(arr, timestamp=0.0)


def test_engine_yellow_flash_parry_preempts_rotation() -> None:
    clock = FakeClock()
    backend = MockBackend(frames=[_blank(), _yellow_flash(), _blank()], time_fn=clock.now)
    preset = CombatPreset(
        name="test",
        description="test",
        parry_followup_hits=3,
        ex_special_interval_sec=10.0,
        ultimate_interval_sec=20.0,
        switch_interval_sec=20.0,
    )
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=0.16,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.status == "timeout"
    assert result.parries == 1
    assert any(a.kind == "press_key" and a.target == "space" for a in backend.actions)
    # 確認招架前有先呼叫 release_all()
    space_idx = next(i for i, a in enumerate(backend.actions) if a.kind == "press_key" and a.target == "space")
    assert backend.actions[space_idx - 1].kind == "release_all"


def test_engine_red_flash_dodge_left_and_counter() -> None:
    clock = FakeClock()
    backend = MockBackend(frames=[_red_flash(), _blank()], time_fn=clock.now)
    preset = CombatPreset(
        name="test",
        description="test",
        red_action="dodge_left",
        dodge_counter_hits=2,
        ex_special_interval_sec=10.0,
        ultimate_interval_sec=20.0,
        switch_interval_sec=20.0,
    )
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=0.11,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.dodges == 1
    assert result.attacks == 2
    seq = [(a.kind, a.target) for a in backend.actions]
    a_down = seq.index(("key_down", "a"))
    shift_press = seq.index(("press_key", "shift"))
    a_up = seq.index(("key_up", "a"))
    assert a_down < shift_press < a_up


def test_engine_chain_qte_respects_preset_preference() -> None:
    for pref, expected_kind, expected_target in (
        ("left", "press_key", "q"),
        ("right", "press_key", "e"),
        ("skip", "click_mouse", "middle"),
    ):
        clock = FakeClock()
        backend = MockBackend(frames=[_chain_bar()], time_fn=clock.now)
        preset = CombatPreset(
            name="chain-test",
            description="chain-test",
            chain_preference=pref,  # type: ignore[arg-type]
            ex_special_interval_sec=50.0,
            ultimate_interval_sec=50.0,
            switch_interval_sec=50.0,
            lock_on_interval_sec=50.0,
        )
        engine = CombatEngine(
            backend,
            backend,
            preset,
            tick_hz=20.0,
            max_seconds=0.06,
            clock=clock.now,
            sleep=clock.sleep,
        )
        result = engine.run()
        assert result.chains == 1
        assert any(a.kind == expected_kind and a.target == expected_target for a in backend.actions)


def test_engine_battle_end_debounce() -> None:
    # 連續僅 2 幀勝利後中斷，不應結束；直到連續 3 幀才判定 victory
    clock = FakeClock()
    frames = [_victory(), _victory(), _blank(), _victory(), _victory(), _victory()]
    backend = MockBackend(frames=frames, time_fn=clock.now)
    preset = CombatPreset(name="deb", description="deb", end_debounce_frames=3)
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=2.0,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.status == "victory"
    assert result.ticks == 6


def test_engine_failsafe_abort() -> None:
    clock = FakeClock()
    backend = MockBackend(cursor_pos=(5, 8), time_fn=clock.now)
    engine = CombatEngine(
        backend,
        backend,
        get_preset("universal"),
        failsafe_px=10,
        max_seconds=5.0,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.status == "aborted"
    assert result.ticks == 0
    assert any("failsafe" in n for n in result.notes)
    assert backend.actions[-1].kind == "release_all"


def test_engine_releases_keys_before_switch() -> None:
    clock = FakeClock()
    backend = MockBackend(time_fn=clock.now)
    preset = CombatPreset(
        name="sw",
        description="sw",
        switch_key="c",
        switch_interval_sec=0.1,
        ex_special_interval_sec=99.0,
        ultimate_interval_sec=99.0,
        lock_on_interval_sec=99.0,
    )
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=0.16,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.switches >= 1
    c_idx = next(i for i, a in enumerate(backend.actions) if a.kind == "press_key" and a.target == "c")
    assert backend.actions[c_idx - 1].kind == "release_all"


def test_engine_ultimate_lockout_and_keyboard_interrupt() -> None:
    clock = FakeClock()
    backend = MockBackend(time_fn=clock.now)
    preset = CombatPreset(
        name="ult",
        description="ult",
        ultimate_interval_sec=0.05,
        ultimate_lockout_sec=1.0,
        ex_special_interval_sec=0.05,
        switch_interval_sec=99.0,
        lock_on_interval_sec=99.0,
    )
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=0.5,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.ultimates == 1
    # 施放終結技後 1.0s 內為鎖定視窗，不應再插進普攻
    q_idx = next(i for i, a in enumerate(backend.actions) if a.kind == "press_key" and a.target == "q")
    after_q = [a for a in backend.actions[q_idx + 1 :] if a.kind == "click_mouse" and a.target == "left"]
    assert after_q == []

    # 測試 KeyboardInterrupt 收尾
    def raise_interrupt(_idx: int) -> Frame:
        raise KeyboardInterrupt()

    kb_backend = MockBackend(frames=raise_interrupt, time_fn=clock.now)
    kb_engine = CombatEngine(
        kb_backend,
        kb_backend,
        get_preset("universal"),
        max_seconds=2.0,
        clock=clock.now,
        sleep=clock.sleep,
    )
    kb_res = kb_engine.run()
    assert kb_res.status == "aborted"
    assert kb_backend.actions[-1].kind == "release_all"


def test_presets_builtin_yaml_json_and_validation(tmp_path: Path) -> None:
    names = {p.name for p in list_presets()}
    assert names == {"universal", "attack-onfield", "anomaly-onfield", "stun-onfield", "remielle-m6"}

    yaml_file = tmp_path / "custom.yml"
    yaml_file.write_text(
        yaml.safe_dump(
            {
                "name": "my-team",
                "description": "自訂測試隊",
                "chain_preference": "left",
                "ex_special_interval_sec": 1.5,
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    p_yaml = load_preset(yaml_file)
    assert p_yaml.name == "my-team"
    assert p_yaml.chain_preference == "left"
    assert p_yaml.ex_special_interval_sec == 1.5

    json_file = tmp_path / "custom.json"
    json_file.write_text(
        json.dumps({"chain_preference": "skip", "switch_key": "c"}),
        encoding="utf-8",
    )
    p_json = load_preset(json_file)
    assert p_json.name == "custom"
    assert p_json.chain_preference == "skip"
    assert p_json.switch_key == "c"

    bad_file = tmp_path / "bad.yml"
    bad_file.write_text("unknown_field: 123\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未知欄位"):
        load_preset(bad_file)


def test_scan_codes_and_windows_backend_mac_guard() -> None:
    assert SCAN_CODES["space"] == 0x39
    assert SCAN_CODES["c"] == 0x2E
    assert SCAN_CODES["e"] == 0x12
    assert SCAN_CODES["q"] == 0x10
    assert SCAN_CODES["shift"] == 0x2A
    assert SCAN_CODES["f"] == 0x21
    assert SCAN_CODES["r"] == 0x13

    if sys.platform != "win32":
        with pytest.raises(RuntimeError, match="Windows"):
            WindowsBackend()


def test_engine_hold_attack_interrupted_by_red_flash() -> None:
    clock = FakeClock()
    # 第 0 幀空白（開始長按左鍵），第 1 幀紅光（在長按期間應立即中斷並閃避！）
    backend = MockBackend(frames=[_blank(), _red_flash(), _blank(), _blank()], time_fn=clock.now)
    preset = CombatPreset(
        name="interrupt-test",
        description="interrupt",
        opening_hold_attacks=1,
        hold_attack_sec=1.0,
        ex_special_interval_sec=99.0,
        ultimate_interval_sec=99.0,
        switch_interval_sec=99.0,
        lock_on_interval_sec=99.0,
    )
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=0.3,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.dodges >= 1
    assert any(a.kind == "mouse_down" and a.target == "left" for a in backend.actions)
    assert any(a.kind == "press_key" and a.target == "shift" for a in backend.actions)
    assert backend.held_mouse_buttons == set()


def test_engine_slot_rotations_cycles_per_character(tmp_path: Path) -> None:
    clock = FakeClock()
    backend = MockBackend(time_fn=clock.now)
    yaml_file = tmp_path / "slots.yaml"
    yaml_file.write_text(
        yaml.safe_dump(
            {
                "name": "slots-test",
                "description": "per-slot test",
                "ex_lockout_sec": 0.0,
                "hold_attack_lockout_sec": 0.0,
                "ultimate_interval_sec": 99.0,
                "lock_on_interval_sec": 99.0,
                "slot_rotations": [
                    ["ex:0.05", "switch"],
                    ["basic:2", "switch"],
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    preset = load_preset(yaml_file)
    assert len(preset.slot_rotations) == 2
    engine = CombatEngine(
        backend,
        backend,
        preset,
        tick_hz=20.0,
        max_seconds=0.8,
        clock=clock.now,
        sleep=clock.sleep,
    )
    result = engine.run()
    assert result.ex_specials >= 1
    assert result.switches >= 2
    assert result.attacks >= 2
