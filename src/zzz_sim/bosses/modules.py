"""Composable Deadly Assault Boss Module Architecture (pure NumPy).

Assembles any ZZZ Deadly Assault Boss from a declarative ``BossConfig`` and
a list of composable ``BossModule`` behaviors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Sequence

import numpy as np

from zzz_sim.mechanics import (
    AgentStats,
    AnomalyProcResult,
    AnomalyTracker,
    DECIBEL_PARRY,
    DECIBEL_STUN,
    DeadlyAssaultScorer,
    ELEMENTS,
    Element,
    ShredKind,
    SkillProfile,
    compute_direct_damage,
)
from zzz_sim.schema import BossState, BossTickResult, SquadContext


@dataclass
class BossConfig:
    """Declarative Lv.60 boss stats, resistances, daze, and 29-bar DA HP."""

    boss_id: str
    display_name: str
    base_def: float = 953.0
    daze_max: float = 3500.0
    stun_duration_s: float = 14.0
    stun_mult: float = 1.65
    elem_res: dict[Element, float] = field(default_factory=lambda: {e: 0.0 for e in ELEMENTS})
    anom_thresh_mult: float = 1.0
    total_60k_hp: float = 65_000_000.0
    fight_duration_s: float = 180.0
    op_score_cap: float = 5000.0
    first_flash_s: float = 8.2
    flash_ifi_mean: float = 6.2
    red_flash_prob: float = 0.55


@dataclass
class ModuleEventEffect:
    """Effects emitted by a BossModule hook on combat events."""

    op_score: float = 0.0
    daze_frac: float = 0.0
    barrier_shred: float = 0.0
    barrier_broken: bool = False
    impairment_triggered: bool = False


@dataclass
class ModuleTickEffect:
    """Effects emitted by a BossModule during ``on_tick``."""

    flash_signal: Literal["none", "red", "yellow", "yellow_x"] = "none"
    assist_cost: int = 1
    from_parry_string: bool = False
    op_score: float = 0.0
    daze_frac: float = 0.0


class BossModule:
    """Base class for composable Deadly Assault boss mechanics."""

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        """Reset module state at episode start."""

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        """Advance module timers by ``dt``."""
        return ModuleTickEffect()

    def on_hit(
        self,
        boss_state: BossState,
        shred_kind: ShredKind,
        raw_dmg: float,
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        """React to an incoming direct or anomaly hit."""
        return ModuleEventEffect()

    def on_parry(
        self,
        boss_state: BossState,
        flash_kind: Literal["yellow", "yellow_x"],
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        """React to a successful Defensive Assist parry."""
        return ModuleEventEffect()

    def on_dodge_counter(
        self,
        boss_state: BossState,
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        """React to a successful Perfect Dodge / Dodge Counter."""
        return ModuleEventEffect()

    def on_anomaly(
        self,
        boss_state: BossState,
        element: Element,
        is_disorder: bool,
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        """React to an Anomaly or Disorder proc."""
        return ModuleEventEffect()

    def on_stun_start(self, boss_state: BossState, ctx: SquadContext) -> ModuleEventEffect:
        """React when the boss enters Stun."""
        return ModuleEventEffect()

    def on_stun_end(self, boss_state: BossState, ctx: SquadContext) -> ModuleEventEffect:
        """React when the boss recovers from Stun."""
        return ModuleEventEffect()

    def get_def_bonus(self, boss_state: BossState) -> float:
        return 0.0

    def get_res_bonus(self, boss_state: BossState, element: Element) -> float:
        return 0.0

    def get_dmg_taken_mult(self, boss_state: BossState) -> float:
        return 1.0

    def get_anomaly_buildup_mult(self, boss_state: BossState) -> float:
        return 1.0

    def get_is_invuln(self, boss_state: BossState) -> bool:
        return False


class SpawnInvulnModule(BossModule):
    """Opening boss spawn / fly-in invulnerability window."""

    def __init__(self, duration_s: float = 3.5, jitter_s: float = 0.5) -> None:
        self.duration_s = float(duration_s)
        self.jitter_s = float(jitter_s)

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        jitter = float(rng.uniform(-self.jitter_s, self.jitter_s)) if (dr and self.jitter_s > 0.0) else 0.0
        boss_state.spawn_invuln_rem = max(0.0, self.duration_s + jitter)

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        if not in_cutscene and boss_state.spawn_invuln_rem > 0.0:
            boss_state.spawn_invuln_rem = max(0.0, boss_state.spawn_invuln_rem - dt)
        return ModuleTickEffect()

    def get_is_invuln(self, boss_state: BossState) -> bool:
        return boss_state.spawn_invuln_rem > 0.0


class MiasmaShieldModule(BossModule):
    """Periodic Miasma Shield / Barrier with DEF/RES aura and action-typed shred."""

    def __init__(
        self,
        trigger_times: Sequence[float] = (34.0, 112.0),
        shield_hp: float = 1000.0,
        timeout_s: float = 22.0,
        def_bonus: float = 0.80,
        res_bonus: float = 0.25,
        action_shred: dict[ShredKind, float] | None = None,
        break_op_points: float = 1500.0,
        break_daze_frac: float = 0.18,
        op_first_only: bool = True,
    ) -> None:
        self.trigger_times = tuple(float(t) for t in trigger_times)
        self.shield_hp = float(shield_hp)
        self.timeout_s = float(timeout_s)
        self.def_bonus = float(def_bonus)
        self.res_bonus = float(res_bonus)
        self.action_shred: dict[ShredKind, float] = dict(
            action_shred
            or {
                "basic": 15.0,
                "ex": 80.0,
                "heavy": 120.0,
                "parry": 70.0,
                "assist_followup": 95.0,
                "dodge_counter": 25.0,
                "chain": 120.0,
                "ult": 240.0,
            }
        )
        self.break_op_points = float(break_op_points)
        self.break_daze_frac = float(break_daze_frac)
        self.op_first_only = bool(op_first_only)
        self._scheduled_times: list[float] = []
        self._next_idx: int = 0

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        self._scheduled_times = []
        for idx, t in enumerate(self.trigger_times):
            if dr:
                jit = 2.5 if idx == 0 else min(8.0, max(2.5, t * 0.068))
                self._scheduled_times.append(max(2.0, t + float(rng.uniform(-jit, jit))))
            else:
                self._scheduled_times.append(t)
        self._next_idx = 0
        boss_state.barrier_active = False
        boss_state.barrier_hp = 0.0
        boss_state.barrier_max_hp = self.shield_hp
        boss_state.barrier_elapsed = 0.0
        boss_state.barriers_triggered = 0
        if len(self._scheduled_times) >= 1:
            boss_state.next_barrier_at = self._scheduled_times[0]
        if len(self._scheduled_times) >= 2:
            boss_state.second_barrier_at = self._scheduled_times[1]

    def apply_shred(self, boss_state: BossState, shred_amount: float) -> ModuleEventEffect:
        if not boss_state.barrier_active or shred_amount <= 0.0:
            return ModuleEventEffect()
        boss_state.barrier_hp = max(0.0, boss_state.barrier_hp - shred_amount)
        if boss_state.barrier_hp <= 0.0:
            boss_state.barrier_active = False
            boss_state.barrier_burst_stage = 0
            op_ok = (not self.op_first_only) or (boss_state.barriers_triggered == 1)
            return ModuleEventEffect(
                op_score=self.break_op_points if op_ok else 0.0,
                daze_frac=self.break_daze_frac,
                barrier_broken=True,
            )
        return ModuleEventEffect()

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        self._expecting_string_parry = False
        if boss_state.stunned:
            boss_state.barrier_active = False
            return ModuleTickEffect()

        if (
            not boss_state.barrier_active
            and not in_cutscene
            and self._next_idx < len(self._scheduled_times)
            and boss_state.fight_elapsed >= self._scheduled_times[self._next_idx]
        ):
            boss_state.barrier_active = True
            boss_state.barrier_hp = self.shield_hp
            boss_state.barrier_max_hp = self.shield_hp
            boss_state.barrier_elapsed = 0.0
            boss_state.barriers_triggered += 1
            self._next_idx += 1

        if boss_state.barrier_active:
            boss_state.barrier_elapsed += dt
            if boss_state.barrier_elapsed >= self.timeout_s:
                boss_state.barrier_active = False
                boss_state.barrier_hp = 0.0
        return ModuleTickEffect()

    def on_hit(
        self,
        boss_state: BossState,
        shred_kind: ShredKind,
        raw_dmg: float,
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        if not boss_state.barrier_active:
            return ModuleEventEffect()
        shred = float(self.action_shred.get(shred_kind, 0.0))
        return self.apply_shred(boss_state, shred)

    def get_def_bonus(self, boss_state: BossState) -> float:
        return self.def_bonus if boss_state.barrier_active else 0.0

    def get_res_bonus(self, boss_state: BossState, element: Element) -> float:
        return self.res_bonus if boss_state.barrier_active else 0.0


class MultiParryStringModule(BossModule):
    """Multi-hit Yellow / Yellow-X Parry string triggered on shield or periodically."""

    def __init__(
        self,
        mode: Literal["on_shield", "periodic"] = "on_shield",
        delay_or_interval_s: float = 4.5,
        parry_count: int = 3,
        has_x_finisher: bool = True,
        gap_s: float = 1.6,
        assist_cost: int = 1,
        op_per_parry: float = 1000.0,
        x_op: float = 1500.0,
        x_shred: float = 650.0,
        completion_daze_frac: float = 0.11,
        op_first_only: bool = True,
    ) -> None:
        self.mode = mode
        self.delay_or_interval_s = float(delay_or_interval_s)
        self.parry_count = max(1, int(parry_count))
        self.has_x_finisher = bool(has_x_finisher)
        self.gap_s = float(gap_s)
        self.assist_cost = max(0, int(assist_cost))
        self.op_per_parry = float(op_per_parry)
        self.x_op = float(x_op)
        self.x_shred = float(x_shred)
        self.completion_daze_frac = float(completion_daze_frac)
        self.op_first_only = bool(op_first_only)

        self._was_barrier_active: bool = False
        self._periodic_timer: float = 0.0
        self._string_stage: int = 0  # 0=idle, 1..parry_count=pending hit index
        self._string_timer: float = 0.0
        self._string_trigger_count: int = 0
        self._string_parries_landed: int = 0
        self._string_completed: bool = False
        self._expecting_string_parry: bool = False

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        self._was_barrier_active = False
        self._periodic_timer = self.delay_or_interval_s
        self._string_trigger_count = 0
        self._string_parries_landed = 0
        self._string_completed = False
        self._expecting_string_parry = False
        boss_state.barrier_burst_stage = 0
        boss_state.barrier_burst_timer = 0.0

    def _start_string(self, boss_state: BossState, delay_s: float) -> None:
        self._string_trigger_count += 1
        self._string_parries_landed = 0
        self._string_completed = False
        self._expecting_string_parry = False
        boss_state.barrier_burst_stage = 1
        boss_state.barrier_burst_timer = delay_s

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        self._expecting_string_parry = False
        if boss_state.stunned:
            boss_state.barrier_burst_stage = 0
            boss_state.barrier_burst_timer = 0.0
            self._was_barrier_active = False
            return ModuleTickEffect()

        if self.mode == "on_shield":
            if (
                boss_state.barrier_active
                and not self._was_barrier_active
                and boss_state.barrier_burst_stage == 0
            ):
                self._start_string(boss_state, self.delay_or_interval_s * dr_timing)
            self._was_barrier_active = boss_state.barrier_active
            if not boss_state.barrier_active:
                boss_state.barrier_burst_stage = 0
                return ModuleTickEffect()
        else:
            if (
                boss_state.barrier_burst_stage == 0
                and not in_cutscene
                and boss_state.spawn_invuln_rem <= 0.0
            ):
                self._periodic_timer -= dt
                if self._periodic_timer <= 0.0:
                    self._start_string(boss_state, 0.0)
                    self._periodic_timer = self.delay_or_interval_s * dr_timing

        if boss_state.barrier_burst_stage > 0:
            boss_state.barrier_burst_timer -= dt
            if boss_state.barrier_burst_timer <= 0.0:
                is_last = boss_state.barrier_burst_stage >= self.parry_count
                sig: Literal["yellow", "yellow_x"] = (
                    "yellow_x" if (is_last and self.has_x_finisher) else "yellow"
                )
                self._expecting_string_parry = True
                if is_last:
                    boss_state.barrier_burst_stage = 0
                    boss_state.barrier_burst_timer = 0.0
                else:
                    boss_state.barrier_burst_stage += 1
                    boss_state.barrier_burst_timer = self.gap_s * dr_timing
                return ModuleTickEffect(
                    flash_signal=sig,
                    assist_cost=self.assist_cost,
                    from_parry_string=True,
                )

        return ModuleTickEffect()

    def on_parry(
        self,
        boss_state: BossState,
        flash_kind: Literal["yellow", "yellow_x"],
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        if not self._expecting_string_parry:
            return ModuleEventEffect()

        self._expecting_string_parry = False
        self._string_parries_landed += 1
        op_ok = (not self.op_first_only) or (self._string_trigger_count == 1)

        if flash_kind == "yellow_x":
            op = self.x_op if op_ok else 0.0
            shred = self.x_shred
        else:
            op = self.op_per_parry if op_ok else 0.0
            shred = 0.0

        daze = 0.0
        if not self._string_completed and self._string_parries_landed >= self.parry_count:
            self._string_completed = True
            daze = self.completion_daze_frac

        return ModuleEventEffect(op_score=op, daze_frac=daze, barrier_shred=shred)


class ImpairmentCheckModule(BossModule):
    """Timed DPS check that triggers Impairment (bonus vulnerability + Daze + Op)."""

    def __init__(
        self,
        trigger_times: Sequence[float] = (45.0, 115.0),
        threshold_dmg: float = 1_500_000.0,
        window_s: float = 12.0,
        impair_vuln_bonus: float = 0.25,
        impair_op: float = 1250.0,
        impair_daze_frac: float = 0.22,
    ) -> None:
        self.trigger_times = tuple(float(t) for t in trigger_times)
        self.threshold_dmg = float(threshold_dmg)
        self.window_s = float(window_s)
        self.impair_vuln_bonus = float(impair_vuln_bonus)
        self.impair_op = float(impair_op)
        self.impair_daze_frac = float(impair_daze_frac)
        self._next_idx: int = 0
        self._window_rem: float = 0.0
        self._accum_dmg: float = 0.0
        self._vuln_rem: float = 0.0

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        self._next_idx = 0
        self._window_rem = 0.0
        self._accum_dmg = 0.0
        self._vuln_rem = 0.0
        boss_state.impairments = 0

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        if in_cutscene:
            return ModuleTickEffect()
        if self._vuln_rem > 0.0:
            self._vuln_rem = max(0.0, self._vuln_rem - dt)
        if self._window_rem > 0.0:
            self._window_rem = max(0.0, self._window_rem - dt)
            if self._window_rem <= 0.0:
                self._accum_dmg = 0.0
        if (
            not boss_state.stunned
            and self._window_rem <= 0.0
            and self._next_idx < len(self.trigger_times)
            and boss_state.fight_elapsed >= self.trigger_times[self._next_idx]
        ):
            self._window_rem = self.window_s
            self._accum_dmg = 0.0
            self._next_idx += 1
        return ModuleTickEffect()

    def on_hit(
        self,
        boss_state: BossState,
        shred_kind: ShredKind,
        raw_dmg: float,
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        if self._window_rem <= 0.0 or raw_dmg <= 0.0:
            return ModuleEventEffect()
        self._accum_dmg += raw_dmg
        if self._accum_dmg >= self.threshold_dmg:
            self._window_rem = 0.0
            self._accum_dmg = 0.0
            self._vuln_rem = 20.0
            boss_state.impairments += 1
            return ModuleEventEffect(
                op_score=self.impair_op,
                daze_frac=self.impair_daze_frac,
                impairment_triggered=True,
            )
        return ModuleEventEffect()

    def get_dmg_taken_mult(self, boss_state: BossState) -> float:
        return 1.0 + self.impair_vuln_bonus if self._vuln_rem > 0.0 else 1.0


class InvulnTransitionModule(BossModule):
    """Scheduled invulnerability transition emitting dodgeable hazard flashes."""

    def __init__(
        self,
        trigger_times: Sequence[float] = (),
        duration_s: float = 4.0,
        hazard_interval_s: float = 1.4,
        op_per_dodge: float = 500.0,
    ) -> None:
        self.trigger_times = tuple(float(t) for t in trigger_times)
        self.duration_s = float(duration_s)
        self.hazard_interval_s = float(hazard_interval_s)
        self.op_per_dodge = float(op_per_dodge)
        self._next_idx: int = 0
        self._invuln_rem: float = 0.0
        self._hazard_timer: float = 0.0

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        self._next_idx = 0
        self._invuln_rem = 0.0
        self._hazard_timer = 0.0

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        if in_cutscene or boss_state.stunned:
            return ModuleTickEffect()
        if (
            self._invuln_rem <= 0.0
            and self._next_idx < len(self.trigger_times)
            and boss_state.fight_elapsed >= self.trigger_times[self._next_idx]
        ):
            self._invuln_rem = self.duration_s
            self._hazard_timer = self.hazard_interval_s * 0.5 * dr_timing
            self._next_idx += 1

        if self._invuln_rem > 0.0:
            self._invuln_rem = max(0.0, self._invuln_rem - dt)
            self._hazard_timer -= dt
            if self._hazard_timer <= 0.0:
                self._hazard_timer = self.hazard_interval_s * dr_timing
                return ModuleTickEffect(flash_signal="red")
        return ModuleTickEffect()

    def on_dodge_counter(self, boss_state: BossState, ctx: SquadContext) -> ModuleEventEffect:
        if self._invuln_rem > 0.0:
            return ModuleEventEffect(op_score=self.op_per_dodge)
        return ModuleEventEffect()

    def get_is_invuln(self, boss_state: BossState) -> bool:
        return self._invuln_rem > 0.0


class StackAuraModule(BossModule):
    """Escalating stack aura resettable by Anomaly or Stun recovery."""

    def __init__(
        self,
        tick_s: float = 6.0,
        max_stacks: int = 5,
        reset_on: Literal["stun_recover", "anomaly"] = "anomaly",
        dmg_taken_per_stack: float = -0.04,
        anomaly_mult_per_stack: float = 0.06,
        op_on_reset: float = 350.0,
    ) -> None:
        self.tick_s = float(tick_s)
        self.max_stacks = int(max_stacks)
        self.reset_on = reset_on
        self.dmg_taken_per_stack = float(dmg_taken_per_stack)
        self.anomaly_mult_per_stack = float(anomaly_mult_per_stack)
        self.op_on_reset = float(op_on_reset)
        self._stacks: int = 0
        self._timer: float = 0.0

    def on_reset(self, boss_state: BossState, rng: np.random.Generator, dr: bool) -> None:
        self._stacks = 0
        self._timer = 0.0
        boss_state.aura_stacks = 0

    def on_tick(
        self,
        dt: float,
        boss_state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float,
    ) -> ModuleTickEffect:
        if in_cutscene or boss_state.stunned or boss_state.spawn_invuln_rem > 0.0:
            return ModuleTickEffect()
        self._timer += dt
        while self._timer >= self.tick_s:
            self._timer -= self.tick_s
            self._stacks = min(self.max_stacks, self._stacks + 1)
        boss_state.aura_stacks = self._stacks
        return ModuleTickEffect()

    def _clear_stacks(self, boss_state: BossState) -> ModuleEventEffect:
        if self._stacks <= 0:
            return ModuleEventEffect()
        self._stacks = 0
        self._timer = 0.0
        boss_state.aura_stacks = 0
        return ModuleEventEffect(op_score=self.op_on_reset)

    def on_anomaly(
        self,
        boss_state: BossState,
        element: Element,
        is_disorder: bool,
        ctx: SquadContext,
    ) -> ModuleEventEffect:
        if self.reset_on == "anomaly":
            return self._clear_stacks(boss_state)
        return ModuleEventEffect()

    def on_stun_end(self, boss_state: BossState, ctx: SquadContext) -> ModuleEventEffect:
        if self.reset_on == "stun_recover":
            return self._clear_stacks(boss_state)
        return ModuleEventEffect()

    def get_dmg_taken_mult(self, boss_state: BossState) -> float:
        return max(0.25, 1.0 + self._stacks * self.dmg_taken_per_stack)

    def get_anomaly_buildup_mult(self, boss_state: BossState) -> float:
        return max(0.25, 1.0 + self._stacks * self.anomaly_mult_per_stack)


@dataclass
class HitResolution:
    """Rich Lv.60 hit resolution emitted by ``ModularBossSpec.apply_skill_hit``."""

    raw_damage: float = 0.0
    damage_score_gained: float = 0.0
    op_gained: float = 0.0
    daze_gained: float = 0.0
    decibel_bonus: float = 0.0
    barrier_broken: bool = False
    stun_started: bool = False
    impairment_triggered: bool = False
    anomaly_result: AnomalyProcResult = field(default_factory=AnomalyProcResult)


class ModularBossSpec:
    """Generic ``BossSpec`` assembled from ``BossConfig`` and ``list[BossModule]``."""

    def __init__(self, config: BossConfig, modules: Sequence[BossModule] | None = None) -> None:
        self.config = config
        self.modules: list[BossModule] = list(modules or [])
        self.boss_id: str = config.boss_id
        self.display_name: str = config.display_name
        self.fight_duration: float = config.fight_duration_s
        self.op_score_cap: float = config.op_score_cap
        self.STUN_DURATION: float = config.stun_duration_s
        self.STUN_MULT: float = config.stun_mult

        self.anomaly_tracker = AnomalyTracker(anom_thresh_mult=config.anom_thresh_mult)
        self.scorer = DeadlyAssaultScorer(total_60k_hp=config.total_60k_hp)
        self._last_parry_from_string: bool = False

    def initial_state(
        self,
        rng: np.random.Generator,
        domain_randomization: bool = True,
    ) -> BossState:
        self.anomaly_tracker.reset(self.config.anom_thresh_mult)
        self._last_parry_from_string = False
        first_flash = self.config.first_flash_s + (
            float(rng.uniform(-1.2, 1.5)) if domain_randomization else 0.0
        )
        state = BossState(
            time_remaining=self.fight_duration,
            fight_elapsed=0.0,
            damage_score=0.0,
            op_score=0.0,
            daze=0.0,
            stunned=False,
            stun_rem=0.0,
            barrier_active=False,
            barrier_hp=0.0,
            barrier_max_hp=1000.0,
            barrier_elapsed=0.0,
            barriers_triggered=0,
            spawn_invuln_rem=0.0,
            barrier_burst_stage=0,
            barrier_burst_timer=0.0,
            chain_qte_active=False,
            chain_qtes_remaining=0,
            chain_qte_cooldown=0.0,
            next_flash_timer=max(3.5, first_flash),
            last_flash_kind="none",
            raw_damage=0.0,
            impairments=0,
            aura_stacks=0,
            is_invuln=False,
        )
        for mod in self.modules:
            mod.on_reset(state, rng, domain_randomization)
        state.is_invuln = self._compute_invuln(state)
        return state

    def _compute_invuln(self, state: BossState) -> bool:
        return state.spawn_invuln_rem > 0.0 or any(m.get_is_invuln(state) for m in self.modules)

    def _module_def_bonus(self, state: BossState) -> float:
        return sum(m.get_def_bonus(state) for m in self.modules)

    def _module_res_bonus(self, state: BossState, element: Element) -> float:
        return sum(m.get_res_bonus(state, element) for m in self.modules)

    def _module_dmg_taken_mult(self, state: BossState) -> float:
        mult = 1.0
        for m in self.modules:
            mult *= m.get_dmg_taken_mult(state)
        return mult

    def _module_anom_mult(self, state: BossState) -> float:
        mult = 1.0
        for m in self.modules:
            mult *= m.get_anomaly_buildup_mult(state)
        return mult

    def _squad_dmg_taken_mult(self, ctx: SquadContext) -> float:
        mult = 1.0
        if ctx.vortex_active:
            mult *= 1.38
        if ctx.remielle_flight_active:
            mult *= 1.42
        if ctx.jane_niyong_active:
            mult *= 1.50
        return mult

    def damage_multiplier(self, state: BossState, ctx: SquadContext) -> float:
        """Combined active damage multiplier (Stun, module aura, squad buffs)."""
        mult = self._squad_dmg_taken_mult(ctx) * self._module_dmg_taken_mult(state)
        if state.stunned:
            mult *= self.config.stun_mult
        elif state.barrier_active:
            mult *= 0.72
        return mult

    def _add_op(self, state: BossState, amount: float) -> float:
        if amount <= 0.0:
            return 0.0
        before = state.op_score
        state.op_score = min(self.op_score_cap, state.op_score + amount)
        return state.op_score - before

    def _add_raw_damage(self, state: BossState, raw_dmg: float) -> float:
        if raw_dmg <= 0.0:
            return 0.0
        state.raw_damage += raw_dmg
        before = state.damage_score
        state.damage_score = self.scorer.score(state.raw_damage)
        return state.damage_score - before

    def _add_daze_frac(
        self,
        state: BossState,
        daze_frac: float,
        ctx: SquadContext | None = None,
    ) -> tuple[float, bool]:
        if state.stunned or daze_frac <= 0.0:
            return 0.0, False
        before = state.daze
        state.daze = min(1.0, state.daze + daze_frac)
        gained = state.daze - before
        stun_started = False
        if state.daze >= 1.0:
            state.stunned = True
            state.stun_rem = self.config.stun_duration_s + 1.0
            state.barrier_active = False
            state.barrier_burst_stage = 0
            state.chain_qtes_remaining = 3
            state.chain_qte_active = True
            state.chain_qte_cooldown = 0.0
            stun_started = True
            if ctx is not None:
                for m in self.modules:
                    eff = m.on_stun_start(state, ctx)
                    self._add_op(state, eff.op_score)
        return gained, stun_started

    def _apply_shred_to_shields(self, state: BossState, shred_amt: float) -> tuple[float, bool]:
        if shred_amt <= 0.0:
            return 0.0, False
        op_g = 0.0
        broken = False
        for m in self.modules:
            if isinstance(m, MiasmaShieldModule):
                eff = m.apply_shred(state, shred_amt)
                op_g += self._add_op(state, eff.op_score)
                if eff.daze_frac > 0.0:
                    self._add_daze_frac(state, eff.daze_frac)
                broken = broken or eff.barrier_broken
        return op_g, broken

    def apply_skill_hit(
        self,
        state: BossState,
        stats: AgentStats,
        skill: SkillProfile,
        ctx: SquadContext,
        *,
        extra_mv_mult: float = 1.0,
        extra_dmg_bonus: float = 0.0,
        extra_daze_mult: float = 1.0,
        extra_anom_mult: float = 1.0,
        extra_def_shred: float = 0.0,
        extra_res_pen: float = 0.0,
    ) -> HitResolution:
        """Resolve an exact Lv.60 direct + Anomaly/Disorder + module skill hit."""
        if self._compute_invuln(state):
            return HitResolution()

        stun_mult = self.config.stun_mult if state.stunned else 1.0
        def_bonus = self._module_def_bonus(state)
        res_bonus = self._module_res_bonus(state, skill.element)
        base_res = float(self.config.elem_res.get(skill.element, 0.0))
        dmg_taken_mult = self._squad_dmg_taken_mult(ctx) * self._module_dmg_taken_mult(state) * ctx.dr_dmg

        direct_dmg = compute_direct_damage(
            stats,
            skill.mv * extra_mv_mult,
            target_def=self.config.base_def,
            def_bonus=def_bonus,
            extra_def_shred=extra_def_shred,
            base_res=base_res,
            res_bonus=res_bonus,
            extra_res_pen=extra_res_pen,
            extra_dmg_bonus=extra_dmg_bonus,
            extra_crit_dmg=self.anomaly_tracker.bonus_crit_dmg,
            dmg_taken_mult=dmg_taken_mult,
            stun_mult=stun_mult,
        )

        # Direct daze
        daze_raw = (
            skill.daze_mv
            * stats.impact
            * extra_daze_mult
            * self.anomaly_tracker.daze_taken_mult
            * ctx.dr_gain
        )
        daze_frac = daze_raw / max(1.0, self.config.daze_max)

        # Anomaly buildup & procs
        anom_mult = self._module_anom_mult(state) * extra_anom_mult * ctx.dr_gain
        anom_res = self.anomaly_tracker.add_buildup(
            skill.element,
            skill.anomaly_buildup,
            stats,
            elem_res=self.config.elem_res,
            target_def=self.config.base_def,
            def_bonus=def_bonus,
            res_bonus=res_bonus,
            dmg_taken_mult=dmg_taken_mult,
            stun_mult=stun_mult,
            buildup_mult=anom_mult,
            extra_dmg_bonus=extra_dmg_bonus,
            extra_def_shred=extra_def_shred,
            extra_res_pen=extra_res_pen,
        )

        total_raw_dmg = direct_dmg + anom_res.anomaly_damage + anom_res.disorder_damage
        dmg_score_gained = self._add_raw_damage(state, total_raw_dmg)

        op_gained = 0.0
        barrier_broken = False
        impairment_triggered = False

        # Module on_hit hooks (shield shred, impairment damage tracking)
        for m in self.modules:
            eff = m.on_hit(state, skill.shred_kind, total_raw_dmg, ctx)
            op_gained += self._add_op(state, eff.op_score)
            daze_frac += eff.daze_frac
            barrier_broken = barrier_broken or eff.barrier_broken
            impairment_triggered = impairment_triggered or eff.impairment_triggered

        # Anomaly/Disorder daze + module on_anomaly hooks
        if anom_res.anomaly_procced:
            if anom_res.disorder_procced and anom_res.disorder_daze > 0.0:
                daze_frac += anom_res.disorder_daze / max(1.0, self.config.daze_max)
            for m in self.modules:
                eff = m.on_anomaly(
                    state,
                    anom_res.anomaly_element or skill.element,
                    anom_res.disorder_procced,
                    ctx,
                )
                op_gained += self._add_op(state, eff.op_score)
                daze_frac += eff.daze_frac

        daze_gained, stun_started = self._add_daze_frac(state, daze_frac, ctx)
        decibel_bonus = anom_res.decibel_gain * ctx.dr_gain
        if stun_started:
            decibel_bonus += DECIBEL_STUN * ctx.dr_gain

        return HitResolution(
            raw_damage=total_raw_dmg,
            damage_score_gained=dmg_score_gained,
            op_gained=op_gained,
            daze_gained=daze_gained,
            decibel_bonus=decibel_bonus,
            barrier_broken=barrier_broken,
            stun_started=stun_started,
            impairment_triggered=impairment_triggered,
            anomaly_result=anom_res,
        )

    def tick_anomaly(
        self,
        dt: float,
        state: BossState,
        in_cutscene: bool,
        ctx: SquadContext,
    ) -> float:
        """Advance Anomaly ICDs/timers and apply DoT ticks; returns DoT raw damage."""
        if in_cutscene or dt <= 0.0:
            return 0.0
        stun_mult = self.config.stun_mult if state.stunned else 1.0
        dmg_taken_mult = self._squad_dmg_taken_mult(ctx) * self._module_dmg_taken_mult(state) * ctx.dr_dmg
        dot_dmg = self.anomaly_tracker.tick(
            dt,
            elem_res=self.config.elem_res,
            target_def=self.config.base_def,
            def_bonus=self._module_def_bonus(state),
            res_bonus=self._module_res_bonus(state, "ether"),
            dmg_taken_mult=dmg_taken_mult,
            stun_mult=stun_mult,
        )
        if dot_dmg > 0.0 and not self._compute_invuln(state):
            self._add_raw_damage(state, dot_dmg)
        return dot_dmg

    def apply_damage(
        self,
        state: BossState,
        base_damage_score: float,
        daze: float,
        barrier_shred: float,
        ctx: SquadContext,
    ) -> tuple[float, float, bool]:
        """Legacy BossSpec compatibility adapter mapped onto 29-bar DA scoring."""
        if self._compute_invuln(state):
            return 0.0, 0.0, False
        mult = self.damage_multiplier(state, ctx)
        raw_equiv = base_damage_score * mult * (self.config.total_60k_hp / 60_000.0)
        dmg_gained = self._add_raw_damage(state, raw_equiv)
        op_gained, broken = self._apply_shred_to_shields(state, barrier_shred)
        self._add_daze_frac(state, daze, ctx)
        return dmg_gained, op_gained, broken

    def handle_parry(
        self,
        state: BossState,
        flash_kind: Literal["red", "yellow", "yellow_x"],
        in_barrier_burst: bool,
        ctx: SquadContext,
    ) -> tuple[float, float, float, float, bool]:
        """Resolve module hooks for Parry or Dodge Counter (skills handled by env)."""
        op_g = 0.0
        daze_frac = 0.0
        broken = False
        shred_total = 0.0

        if flash_kind == "red":
            for m in self.modules:
                eff = m.on_dodge_counter(state, ctx)
                op_g += self._add_op(state, eff.op_score)
                daze_frac += eff.daze_frac
                shred_total += eff.barrier_shred
            shred_op, shred_broken = self._apply_shred_to_shields(state, shred_total)
            op_g += shred_op
            broken = broken or shred_broken
            daze_g, _ = self._add_daze_frac(state, daze_frac, ctx)
            return 0.0, op_g, daze_g, 0.0, broken

        for m in self.modules:
            eff = m.on_parry(state, flash_kind, ctx)
            op_g += self._add_op(state, eff.op_score)
            daze_frac += eff.daze_frac
            shred_total += eff.barrier_shred
        shred_op, shred_broken = self._apply_shred_to_shields(state, shred_total)
        op_g += shred_op
        broken = broken or shred_broken
        daze_g, _ = self._add_daze_frac(state, daze_frac, ctx)
        return 0.0, op_g, daze_g, DECIBEL_PARRY, broken

    def maybe_trigger_second_chain(self, state: BossState) -> bool:
        """Pop the next manual Chain QTE in Stun once cooldown elapses."""
        if (
            state.stunned
            and not state.chain_qte_active
            and state.chain_qtes_remaining > 0
            and state.chain_qte_cooldown <= 0.0
        ):
            state.chain_qte_active = True
            return True
        return False

    def _sample_next_ifi(self, rng: np.random.Generator, dr_timing: float) -> float:
        scale = self.config.flash_ifi_mean / 2.0
        ifi = float(rng.gamma(shape=2.0, scale=scale)) * dr_timing
        return float(np.clip(ifi, 1.2, 16.0))

    def step(
        self,
        dt: float,
        state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float = 1.0,
    ) -> BossTickResult:
        res = BossTickResult()

        if not in_cutscene:
            state.time_remaining = max(0.0, state.time_remaining - dt)
            state.fight_elapsed = self.fight_duration - state.time_remaining

        if state.stunned:
            if not in_cutscene:
                state.stun_rem = max(0.0, state.stun_rem - dt)
                state.daze = max(0.0, state.stun_rem / max(1e-6, self.config.stun_duration_s))
                if state.chain_qte_cooldown > 0.0:
                    state.chain_qte_cooldown = max(0.0, state.chain_qte_cooldown - dt)
                if state.stun_rem <= 0.0:
                    state.stunned = False
                    state.daze = 0.0
                    state.chain_qte_active = False
                    state.chain_qtes_remaining = 0
                    res.stun_ended = True
                    dummy_ctx = SquadContext(active_agent="remielle", agents={})
                    for m in self.modules:
                        eff = m.on_stun_end(state, dummy_ctx)
                        res.op_score_gained += self._add_op(state, eff.op_score)
            state.is_invuln = self._compute_invuln(state)
            return res

        # Advance all BossModules
        for m in self.modules:
            m_eff = m.on_tick(dt, state, in_cutscene, rng, dr_timing)
            if m_eff.op_score > 0.0:
                res.op_score_gained += self._add_op(state, m_eff.op_score)
            if m_eff.daze_frac > 0.0:
                dg, stun_started = self._add_daze_frac(state, m_eff.daze_frac)
                res.daze_gained += dg
                res.stun_started = res.stun_started or stun_started
            if m_eff.flash_signal != "none" and res.flash_signal == "none":
                res.flash_signal = m_eff.flash_signal
                res.assist_cost = m_eff.assist_cost
                res.from_parry_string = m_eff.from_parry_string
                state.last_flash_kind = res.flash_signal

        state.is_invuln = self._compute_invuln(state)
        if res.flash_signal != "none":
            self._last_parry_from_string = res.from_parry_string
            return res

        # Normal stochastic flashes when not in parry string, not invuln, and not in cutscene
        if state.barrier_burst_stage == 0 and not in_cutscene and not state.is_invuln:
            state.next_flash_timer -= dt
            if state.next_flash_timer <= 0.0:
                res.flash_signal = (
                    "red" if float(rng.random()) < self.config.red_flash_prob else "yellow"
                )
                res.assist_cost = 1
                res.from_parry_string = False
                state.last_flash_kind = res.flash_signal
                state.next_flash_timer = self._sample_next_ifi(rng, dr_timing)
                self._last_parry_from_string = False

        return res


__all__ = [
    "BossConfig",
    "BossModule",
    "HitResolution",
    "ImpairmentCheckModule",
    "InvulnTransitionModule",
    "MiasmaShieldModule",
    "ModularBossSpec",
    "ModuleEventEffect",
    "ModuleTickEffect",
    "MultiParryStringModule",
    "SpawnInvulnModule",
    "StackAuraModule",
]
