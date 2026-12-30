"""戰鬥自動操作狀態機（CombatEngine）。

優先順序（由高至低，對照 ``docs/reference-research.md`` §4.3）：
1. 游標角落 Failsafe（``x <= failsafe_px and y <= failsafe_px``）→ 立即中止並放開所有按鍵。
2. 戰鬥結束偵測（需連續 ``end_debounce_frames`` 幀確認以防誤判）。
3. 閃光反應（可搶佔一般動作；黃光招架 ``Space``＋追擊，紅光閃避 ``A+Shift``／``Shift``＋反擊）。
4. 動作鎖定視窗（保護無敵幀，避免中斷終結技／招架／連攜動畫）。
5. 連攜技 QTE（依預設檔偏好 ``Q``／``E``／中鍵跳過）。
6. 終結技 ``Q``。
7. 強化特殊技 ``E``。
8. 鎖定敵人（滑鼠中鍵）與切人（**切人前必先呼叫 ``release_all()``**）。
9. 普攻連段（滑鼠左鍵）。
"""

from __future__ import annotations

import time
from typing import Callable

from zzz_combat.controller import CaptureBackend, InputBackend
from zzz_combat.models import CombatPreset, CombatResult, CombatSignal
from zzz_combat.vision import (
    BattleEndCallback,
    ChainAttackConfig,
    FlashConfig,
    detect_battle_end,
    detect_chain_attack,
    detect_flash,
)


class CombatEngine:
    """輕量級即時戰鬥狀態機（預設 20 Hz 迴圈）。"""

    def __init__(
        self,
        input_backend: InputBackend,
        capture_backend: CaptureBackend,
        preset: CombatPreset,
        *,
        tick_hz: float = 20.0,
        max_seconds: float = 60.0,
        failsafe_px: int = 10,
        battle_end_callback: BattleEndCallback | None = None,
        flash_config: FlashConfig | None = None,
        chain_config: ChainAttackConfig | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        dry_run: bool = False,
    ) -> None:
        if tick_hz <= 0:
            raise ValueError("tick_hz 必須大於 0")
        if max_seconds <= 0:
            raise ValueError("max_seconds 必須大於 0")
        if failsafe_px < 0:
            raise ValueError("failsafe_px 不可為負數")

        self.input_backend = input_backend
        self.capture_backend = capture_backend
        self.preset = preset
        self.tick_hz = float(tick_hz)
        self.tick_interval = 1.0 / self.tick_hz
        self.max_seconds = float(max_seconds)
        self.failsafe_px = int(failsafe_px)
        self.battle_end_callback = battle_end_callback
        self.flash_config = flash_config
        self.chain_config = chain_config
        self.clock = clock
        self.sleep = sleep
        self.dry_run = dry_run

    def _is_failsafe_triggered(self) -> bool:
        x, y = self.input_backend.get_cursor_pos()
        return x <= self.failsafe_px and y <= self.failsafe_px

    def _execute_yellow_reaction(self) -> tuple[bool, int]:
        """處理黃光：預設招架（``Space``）並補上支援突擊左鍵追擊。"""
        self.input_backend.release_all()
        hits = 0
        if self.preset.yellow_action == "parry":
            self.input_backend.press_key("space")
            for _ in range(max(0, self.preset.parry_followup_hits)):
                self.input_backend.click_mouse("left")
                hits += 1
            return True, hits

        self.input_backend.press_key("shift")
        for _ in range(max(0, self.preset.dodge_counter_hits)):
            self.input_backend.click_mouse("left")
            hits += 1
        return False, hits

    def _execute_red_reaction(self) -> int:
        """處理紅光：閃避（``A+Shift`` 或 ``Shift``）並補上閃避反擊左鍵。"""
        self.input_backend.release_all()
        if self.preset.red_action == "dodge_left":
            self.input_backend.key_down("a")
            try:
                self.input_backend.press_key("shift")
            finally:
                self.input_backend.key_up("a")
        else:
            self.input_backend.press_key("shift")

        hits = 0
        for _ in range(max(0, self.preset.dodge_counter_hits)):
            self.input_backend.click_mouse("left")
            hits += 1
        return hits

    def _execute_chain(self) -> None:
        """處理連攜技 QTE，切人前先釋放長按鍵。"""
        self.input_backend.release_all()
        pref = self.preset.chain_preference
        if pref == "left":
            self.input_backend.press_key("q")
        elif pref == "right":
            self.input_backend.press_key("e")
        else:
            self.input_backend.click_mouse("middle")

    def _hold_interruptible(
        self,
        *,
        kind: str,
        target: str,
        duration_sec: float,
        last_flash_time: float,
    ) -> tuple[str | None, float]:
        """長按鍵鼠期間持續偵測紅／黃光與 failsafe，必要時立刻中斷並交給閃避／招架。"""
        if duration_sec <= 0.12:
            if kind == "mouse":
                self.input_backend.click_mouse(target, duration_sec=duration_sec)
            else:
                self.input_backend.press_key(target, duration_sec=duration_sec)
            return None, last_flash_time

        deadline = self.clock() + duration_sec
        if kind == "mouse":
            self.input_backend.mouse_down(target)
        else:
            self.input_backend.key_down(target)
        released = False

        try:
            while True:
                now = self.clock()
                if now >= deadline:
                    return None, last_flash_time

                if self._is_failsafe_triggered():
                    self.input_backend.release_all()
                    released = True
                    return "aborted", last_flash_time

                frame = self.capture_backend.capture()
                flash_det = detect_flash(frame, config=self.flash_config)
                now = self.clock()
                if flash_det.signal in (CombatSignal.YELLOW_FLASH, CombatSignal.RED_FLASH):
                    if now - last_flash_time >= self.preset.flash_cooldown_sec:
                        self.input_backend.release_all()
                        released = True
                        sig = "yellow" if flash_det.signal == CombatSignal.YELLOW_FLASH else "red"
                        return sig, now

                remaining = deadline - now
                if remaining <= 0.0:
                    return None, last_flash_time
                self.sleep(min(0.03, remaining))
        finally:
            if not released:
                if kind == "mouse":
                    self.input_backend.mouse_up(target)
                else:
                    self.input_backend.key_up(target)

    def run(self) -> CombatResult:
        """執行戰鬥主迴圈並回傳 :class:`CombatResult`。"""
        start = self.clock()
        ticks = 0
        dodges = 0
        parries = 0
        chains = 0
        ultimates = 0
        ex_specials = 0
        attacks = 0
        switches = 0
        notes: list[str] = []

        if self.dry_run:
            notes.append("dry-run 模擬模式（未操作實際遊戲視窗）")

        status: str = "timeout"
        lockout_until = start
        last_flash_time = start - self.preset.flash_cooldown_sec
        last_ex_time = start
        last_ult_time = start
        last_switch_time = start
        last_lock_on_time = start - self.preset.lock_on_interval_sec

        end_candidate: CombatSignal = CombatSignal.NONE
        end_streak = 0
        pending_hold_attacks = max(0, self.preset.opening_hold_attacks)
        basic_since_hold = 0

        # 分角色連招序列（將 basic:N 展開為原子步驟，確保每一擊之間都能即時響應紅黃光）
        expanded_slots: list[list[str]] = []
        for slot_steps in self.preset.slot_rotations:
            atoms: list[str] = []
            for raw_step in slot_steps:
                token = raw_step.strip().lower()
                if token.startswith("basic:"):
                    count = max(1, int(token.split(":", 1)[1]))
                    atoms.extend(["basic"] * count)
                else:
                    atoms.append(token)
            if atoms:
                expanded_slots.append(atoms)
        current_slot = 0
        slot_step_idx = 0

        self.input_backend.focus_window()

        try:
            while True:
                now = self.clock()
                elapsed = now - start
                if elapsed >= self.max_seconds:
                    status = "timeout"
                    notes.append(f"已達最長執行時間 {self.max_seconds:.1f} 秒")
                    break

                # 優先級 1：Failsafe 游標角落緊急中止
                if self._is_failsafe_triggered():
                    x, y = self.input_backend.get_cursor_pos()
                    self.input_backend.release_all()
                    status = "aborted"
                    notes.append(f"觸發游標角落 failsafe（座標 {x}, {y} <= {self.failsafe_px}px）")
                    break

                ticks += 1
                frame = self.capture_backend.capture()

                # 優先級 2：戰鬥結束偵測（連續 N 幀防彈跳確認）
                end_det = detect_battle_end(frame, callback=self.battle_end_callback)
                if end_det.signal in (CombatSignal.VICTORY, CombatSignal.DEFEAT):
                    if end_det.signal == end_candidate:
                        end_streak += 1
                    else:
                        end_candidate = end_det.signal
                        end_streak = 1

                    if end_streak >= self.preset.end_debounce_frames:
                        self.input_backend.release_all()
                        status = "victory" if end_det.signal == CombatSignal.VICTORY else "defeat"
                        notes.append(
                            f"偵測到戰鬥結束（{end_det.source}，連續 {end_streak} 幀確認）"
                        )
                        break
                else:
                    end_candidate = CombatSignal.NONE
                    end_streak = 0

                # 優先級 3：閃光反應（黃光招架／紅光閃避），可搶佔低優先級輸出與鎖定
                flash_det = detect_flash(frame, config=self.flash_config)
                if flash_det.signal in (CombatSignal.YELLOW_FLASH, CombatSignal.RED_FLASH):
                    if now - last_flash_time >= self.preset.flash_cooldown_sec:
                        last_flash_time = now
                        if flash_det.signal == CombatSignal.YELLOW_FLASH:
                            did_parry, followup_hits = self._execute_yellow_reaction()
                            if did_parry:
                                parries += 1
                                lockout_until = now + self.preset.parry_lockout_sec
                                if expanded_slots:
                                    current_slot = (current_slot + 1) % len(expanded_slots)
                                    slot_step_idx = 0
                            else:
                                dodges += 1
                                lockout_until = now + self.preset.dodge_lockout_sec
                            attacks += followup_hits
                        else:
                            counter_hits = self._execute_red_reaction()
                            dodges += 1
                            attacks += counter_hits
                            lockout_until = now + self.preset.dodge_lockout_sec
                        self._pace_sleep(now)
                        continue

                # 優先級 4：尊重無敵幀／動作鎖定視窗，不打斷高優先級動畫
                if now < lockout_until:
                    self._pace_sleep(now)
                    continue

                # 優先級 5：連攜技 QTE 偵測
                chain_det = detect_chain_attack(frame, config=self.chain_config)
                if chain_det.detected:
                    self._execute_chain()
                    chains += 1
                    lockout_until = now + self.preset.chain_lockout_sec
                    self._pace_sleep(now)
                    continue

                # 優先級 5.2：若設定了分角色連招序列（slot_rotations），依目前場上角色執行專屬步驟
                if expanded_slots:
                    if now - last_lock_on_time >= self.preset.lock_on_interval_sec:
                        self.input_backend.click_mouse("middle")
                        last_lock_on_time = now

                    routine = expanded_slots[current_slot]
                    step = routine[slot_step_idx]
                    slot_step_idx = (slot_step_idx + 1) % len(routine)

                    if step == "switch":
                        self.input_backend.release_all()
                        self.input_backend.press_key(self.preset.switch_key)
                        switches += 1
                        current_slot = (current_slot + 1) % len(expanded_slots)
                        slot_step_idx = 0
                        last_switch_time = self.clock()
                        lockout_until = last_switch_time + 0.25
                    elif step == "ult":
                        if now - last_ult_time >= self.preset.ultimate_interval_sec:
                            self.input_backend.press_key("q")
                            ultimates += 1
                            last_ult_time = self.clock()
                            lockout_until = last_ult_time + self.preset.ultimate_lockout_sec
                    elif step == "ex" or step.startswith("ex:"):
                        dur = float(step.split(":", 1)[1]) if ":" in step else self.preset.ex_hold_sec
                        self.input_backend.press_key("e", duration_sec=dur)
                        ex_specials += 1
                        last_ex_time = self.clock()
                        lockout_until = last_ex_time + self.preset.ex_lockout_sec
                    elif step == "hold_a" or step.startswith("hold_a:"):
                        dur = float(step.split(":", 1)[1]) if ":" in step else self.preset.hold_attack_sec
                        self.input_backend.release_all()
                        interrupt, flash_ts = self._hold_interruptible(
                            kind="mouse",
                            target="left",
                            duration_sec=dur,
                            last_flash_time=last_flash_time,
                        )
                        if interrupt == "aborted":
                            x, y = self.input_backend.get_cursor_pos()
                            status = "aborted"
                            notes.append(f"分角色長按重擊期間觸發游標角落 failsafe（座標 {x}, {y} <= {self.failsafe_px}px）")
                            break
                        if interrupt in ("yellow", "red"):
                            last_flash_time = flash_ts
                            if interrupt == "yellow":
                                did_parry, followup_hits = self._execute_yellow_reaction()
                                if did_parry:
                                    parries += 1
                                    lockout_until = self.clock() + self.preset.parry_lockout_sec
                                    current_slot = (current_slot + 1) % len(expanded_slots)
                                    slot_step_idx = 0
                                else:
                                    dodges += 1
                                    lockout_until = self.clock() + self.preset.dodge_lockout_sec
                                attacks += followup_hits
                            else:
                                counter_hits = self._execute_red_reaction()
                                dodges += 1
                                attacks += counter_hits
                                lockout_until = self.clock() + self.preset.dodge_lockout_sec
                        else:
                            attacks += 1
                            lockout_until = self.clock() + self.preset.hold_attack_lockout_sec
                    elif step.startswith("wait:"):
                        wait_sec = max(0.0, float(step.split(":", 1)[1]))
                        lockout_until = self.clock() + wait_sec
                    else:
                        # basic
                        self.input_backend.click_mouse("left")
                        attacks += 1

                    self._pace_sleep(now)
                    continue

                # 優先級 5.5：終結技（Q，無敵幀＋時停最高優先，不被長按重擊卡死）
                if now - last_ult_time >= self.preset.ultimate_interval_sec:
                    self.input_backend.press_key("q")
                    ultimates += 1
                    last_ult_time = now
                    lockout_until = now + self.preset.ultimate_lockout_sec
                    self._pace_sleep(now)
                    continue

                # 優先級 6：排隊中的長按重擊（開場雙重擊／切人進場必先長按重擊或變身，期間可被紅黃光中斷且絕不重複卡死）
                if pending_hold_attacks > 0:
                    self.input_backend.release_all()
                    interrupt, flash_ts = self._hold_interruptible(
                        kind="mouse",
                        target="left",
                        duration_sec=self.preset.hold_attack_sec,
                        last_flash_time=last_flash_time,
                    )
                    if interrupt == "aborted":
                        x, y = self.input_backend.get_cursor_pos()
                        status = "aborted"
                        notes.append(f"長按重擊期間觸發游標角落 failsafe（座標 {x}, {y} <= {self.failsafe_px}px）")
                        break
                    if interrupt in ("yellow", "red"):
                        pending_hold_attacks = max(0, pending_hold_attacks - 1)
                        last_flash_time = flash_ts
                        if interrupt == "yellow":
                            did_parry, followup_hits = self._execute_yellow_reaction()
                            if did_parry:
                                parries += 1
                                lockout_until = self.clock() + self.preset.parry_lockout_sec
                            else:
                                dodges += 1
                                lockout_until = self.clock() + self.preset.dodge_lockout_sec
                            attacks += followup_hits
                        else:
                            counter_hits = self._execute_red_reaction()
                            dodges += 1
                            attacks += counter_hits
                            lockout_until = self.clock() + self.preset.dodge_lockout_sec
                        self._pace_sleep(now)
                        continue
                    pending_hold_attacks -= 1
                    basic_since_hold = 0
                    attacks += 1
                    lockout_until = self.clock() + self.preset.hold_attack_lockout_sec
                    self._pace_sleep(now)
                    continue

                # 優先級 7：強化特殊技（E，自帶無敵幀故不因畫面特效中斷長按，支援長按進特殊狀態後立即合軸切人）
                if now - last_ex_time >= self.preset.ex_special_interval_sec:
                    self.input_backend.press_key("e", duration_sec=self.preset.ex_hold_sec)
                    ex_specials += 1
                    ex_done_at = self.clock()
                    last_ex_time = ex_done_at
                    if self.preset.switch_after_ex:
                        self.input_backend.release_all()
                        self.input_backend.press_key(self.preset.switch_key)
                        switches += 1
                        basic_since_hold = 0
                        if self.preset.hold_attack_on_switch:
                            pending_hold_attacks = max(pending_hold_attacks, 1)
                        last_switch_time = self.clock()
                        lockout_until = last_switch_time + max(0.25, self.preset.ex_lockout_sec)
                    else:
                        lockout_until = ex_done_at + self.preset.ex_lockout_sec
                    self._pace_sleep(now)
                    continue

                # 優先級 8：敵人鎖定（滑鼠中鍵）與定期切人（先 release_all）
                if now - last_lock_on_time >= self.preset.lock_on_interval_sec:
                    self.input_backend.click_mouse("middle")
                    last_lock_on_time = now

                if now - last_switch_time >= self.preset.switch_interval_sec:
                    self.input_backend.release_all()
                    self.input_backend.press_key(self.preset.switch_key)
                    switches += 1
                    basic_since_hold = 0
                    if self.preset.hold_attack_on_switch:
                        pending_hold_attacks = max(pending_hold_attacks, 1)
                    last_switch_time = self.clock()
                    lockout_until = last_switch_time + 0.25
                    self._pace_sleep(now)
                    continue

                # 優先級 9：普攻連段與週期長按重擊（滑鼠左鍵，長按期間可被紅黃光中斷）
                if (
                    self.preset.hold_attack_every_n_attacks > 0
                    and basic_since_hold >= self.preset.hold_attack_every_n_attacks
                ):
                    interrupt, flash_ts = self._hold_interruptible(
                        kind="mouse",
                        target="left",
                        duration_sec=self.preset.hold_attack_sec,
                        last_flash_time=last_flash_time,
                    )
                    if interrupt == "aborted":
                        x, y = self.input_backend.get_cursor_pos()
                        status = "aborted"
                        notes.append(f"週期長按重擊期間觸發游標角落 failsafe（座標 {x}, {y} <= {self.failsafe_px}px）")
                        break
                    if interrupt in ("yellow", "red"):
                        last_flash_time = flash_ts
                        if interrupt == "yellow":
                            did_parry, followup_hits = self._execute_yellow_reaction()
                            if did_parry:
                                parries += 1
                                lockout_until = self.clock() + self.preset.parry_lockout_sec
                            else:
                                dodges += 1
                                lockout_until = self.clock() + self.preset.dodge_lockout_sec
                            attacks += followup_hits
                        else:
                            counter_hits = self._execute_red_reaction()
                            dodges += 1
                            attacks += counter_hits
                            lockout_until = self.clock() + self.preset.dodge_lockout_sec
                        self._pace_sleep(now)
                        continue
                    basic_since_hold = 0
                    attacks += 1
                    lockout_until = self.clock() + self.preset.hold_attack_lockout_sec
                else:
                    for _ in range(max(1, self.preset.basic_combo_hits)):
                        self.input_backend.click_mouse("left")
                        attacks += 1
                        basic_since_hold += 1

                self._pace_sleep(now)
        except KeyboardInterrupt:
            status = "aborted"
            notes.append("使用者中斷（KeyboardInterrupt）")
        finally:
            self.input_backend.release_all()

        elapsed_total = max(0.0, self.clock() - start)
        return CombatResult(
            status=status,  # type: ignore[arg-type]
            elapsed_sec=elapsed_total,
            ticks=ticks,
            dodges=dodges,
            parries=parries,
            chains=chains,
            ultimates=ultimates,
            ex_specials=ex_specials,
            attacks=attacks,
            switches=switches,
            preset=self.preset.name,
            notes=notes,
        )

    def _pace_sleep(self, tick_start: float) -> None:
        remaining = self.tick_interval - (self.clock() - tick_start)
        if remaining > 0.0:
            self.sleep(remaining)
