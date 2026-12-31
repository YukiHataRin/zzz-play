"""Exact Lv.60 ZZZ 2.x combat math, 5-element Anomaly/Disorder, and 29-bar DA scoring.

100% pure NumPy / Python stdlib (zero PyTorch or Gymnasium imports).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal, Mapping

import numpy as np

Element = Literal["physical", "ether", "fire", "electric", "ice"]
ELEMENTS: tuple[Element, ...] = ("physical", "ether", "fire", "electric", "ice")

ShredKind = Literal[
    "basic",
    "ex",
    "heavy",
    "parry",
    "assist_followup",
    "dodge_counter",
    "chain",
    "ult",
]

# Lv.60 ZZZ 2.x constants
LEVEL_FACTOR_60: float = 794.0
LEVEL_MULT_60: float = 1.98

# Universal resource constants (v1.4+ / 2.x)
MAX_ASSIST_POINTS: int = 6
ASSIST_REFILL_CHAIN: int = 1
ASSIST_REFILL_ULT: int = 3

MAX_DODGE_CHARGES: int = 2
DODGE_RECHARGE_SEC: float = 1.0

DECIBEL_PARRY: float = 215.0
DECIBEL_ANOMALY_BOSS: float = 170.0
DECIBEL_DISORDER_BOSS: float = 85.0
DECIBEL_DODGE_COUNTER: float = 20.0
DECIBEL_QUICK_ASSIST: float = 25.0
DECIBEL_STUN: float = 20.0
DECIBEL_CHAIN: float = 10.0
DECIBEL_OFFFIELD_SHARE: float = 0.50

ANOMALY_ICD_SEC: float = 3.0
ANOMALY_DURATION_SEC: float = 10.0
DISORDER_BASE_MV: float = 4.50
DISORDER_BURST_TICK_BONUS: float = 0.075
DISORDER_DAZE_BASE: float = 300.0

BASE_ANOMALY_THRESHOLDS: dict[Element, float] = {
    "physical": 3600.0,
    "ether": 3000.0,
    "fire": 3000.0,
    "electric": 3000.0,
    "ice": 3000.0,
}


@dataclass(frozen=True)
class AnomalyElementSpec:
    """Per-element Anomaly burst and DoT parameters at Lv.60."""

    burst_mv: float
    tick_mv: float
    tick_interval: float
    total_ticks: int


ANOMALY_SPECS: dict[Element, AnomalyElementSpec] = {
    "physical": AnomalyElementSpec(burst_mv=7.13, tick_mv=0.0, tick_interval=0.0, total_ticks=0),
    "ether": AnomalyElementSpec(burst_mv=0.0, tick_mv=0.625, tick_interval=0.5, total_ticks=20),
    "fire": AnomalyElementSpec(burst_mv=0.0, tick_mv=0.50, tick_interval=0.5, total_ticks=20),
    "electric": AnomalyElementSpec(burst_mv=0.0, tick_mv=1.25, tick_interval=1.0, total_ticks=10),
    "ice": AnomalyElementSpec(burst_mv=5.00, tick_mv=0.0, tick_interval=0.0, total_ticks=0),
}


@dataclass
class AgentStats:
    """Lv.60 combat statistics for an Agent."""

    atk: float
    crit_rate: float
    crit_dmg: float
    dmg_bonus: float
    pen_ratio: float = 0.0
    flat_pen: float = 0.0
    def_shred: float = 0.0
    res_pen: float = 0.0
    anomaly_mastery: float = 100.0
    anomaly_proficiency: float = 100.0
    impact: float = 100.0
    energy_regen: float = 1.2
    energy_gen_rate: float = 1.0
    element: Element = "physical"
    anomaly_can_crit: bool = False
    anomaly_crit_rate: float = 0.0
    anomaly_crit_dmg: float = 0.5


@dataclass(frozen=True)
class SkillProfile:
    """Declarative combat profile for an Agent skill/attack."""

    name: str
    mv: float
    daze_mv: float
    anomaly_buildup: float
    element: Element
    energy_cost: float = 0.0
    energy_gen: float = 0.0
    decibel_gen: float = 0.0
    duration_s: float = 0.4
    cutscene_s: float = 0.0
    is_heavy: bool = False
    iframes: bool = False
    shred_kind: ShredKind = "basic"
    triggers_quick_assist: bool = False


def compute_def_mult(
    target_def: float,
    *,
    def_bonus: float = 0.0,
    def_shred: float = 0.0,
    pen_ratio: float = 0.0,
    flat_pen: float = 0.0,
) -> float:
    """Compute exact Lv.60 DEF multiplier."""
    eff_def = max(
        0.0,
        target_def * max(0.0, 1.0 + def_bonus - def_shred) * (1.0 - pen_ratio) - flat_pen,
    )
    return LEVEL_FACTOR_60 / (LEVEL_FACTOR_60 + eff_def)


def compute_res_mult(
    base_res: float = 0.0,
    *,
    res_bonus: float = 0.0,
    res_pen: float = 0.0,
) -> float:
    """Compute exact elemental RES multiplier (clamped >= 0.1)."""
    return max(0.1, 1.0 - (base_res + res_bonus - res_pen))


def compute_direct_damage(
    stats: AgentStats,
    mv: float,
    *,
    target_def: float = 953.0,
    def_bonus: float = 0.0,
    extra_def_shred: float = 0.0,
    base_res: float = 0.0,
    res_bonus: float = 0.0,
    extra_res_pen: float = 0.0,
    extra_dmg_bonus: float = 0.0,
    extra_crit_dmg: float = 0.0,
    dmg_taken_mult: float = 1.0,
    stun_mult: float = 1.0,
) -> float:
    """Compute exact Lv.60 expected direct skill damage."""
    def_mult = compute_def_mult(
        target_def,
        def_bonus=def_bonus,
        def_shred=stats.def_shred + extra_def_shred,
        pen_ratio=stats.pen_ratio,
        flat_pen=stats.flat_pen,
    )
    res_mult = compute_res_mult(
        base_res=base_res,
        res_bonus=res_bonus,
        res_pen=stats.res_pen + extra_res_pen,
    )
    crit_rate = min(1.0, max(0.0, stats.crit_rate))
    crit_mult = 1.0 + crit_rate * (stats.crit_dmg + extra_crit_dmg)
    return (
        stats.atk
        * mv
        * (1.0 + stats.dmg_bonus + extra_dmg_bonus)
        * crit_mult
        * def_mult
        * res_mult
        * dmg_taken_mult
        * stun_mult
    )


@dataclass
class AnomalySnapshot:
    """Weighted contributor stat snapshot for Anomaly & Disorder calculation."""

    atk: float
    ap: float
    dmg_bonus: float
    crit_mult: float
    def_shred: float = 0.0
    pen_ratio: float = 0.0
    flat_pen: float = 0.0
    res_pen: float = 0.0


@dataclass
class _ContribAccum:
    total_w: float = 0.0
    w_atk: float = 0.0
    w_ap: float = 0.0
    w_dmg_bonus: float = 0.0
    w_crit_mult: float = 0.0
    w_def_shred: float = 0.0
    w_pen_ratio: float = 0.0
    w_flat_pen: float = 0.0
    w_res_pen: float = 0.0

    def add(
        self,
        weight: float,
        stats: AgentStats,
        *,
        extra_dmg_bonus: float = 0.0,
        extra_def_shred: float = 0.0,
        extra_res_pen: float = 0.0,
    ) -> None:
        if weight <= 0.0:
            return
        anom_cr = min(1.0, max(0.0, stats.anomaly_crit_rate))
        anom_crit_mult = (
            1.0 + anom_cr * stats.anomaly_crit_dmg if stats.anomaly_can_crit else 1.0
        )
        self.total_w += weight
        self.w_atk += weight * stats.atk
        self.w_ap += weight * stats.anomaly_proficiency
        self.w_dmg_bonus += weight * (stats.dmg_bonus + extra_dmg_bonus)
        self.w_crit_mult += weight * anom_crit_mult
        self.w_def_shred += weight * (stats.def_shred + extra_def_shred)
        self.w_pen_ratio += weight * stats.pen_ratio
        self.w_flat_pen += weight * stats.flat_pen
        self.w_res_pen += weight * (stats.res_pen + extra_res_pen)

    def to_snapshot(self) -> AnomalySnapshot:
        w = max(1e-9, self.total_w)
        return AnomalySnapshot(
            atk=self.w_atk / w,
            ap=self.w_ap / w,
            dmg_bonus=self.w_dmg_bonus / w,
            crit_mult=self.w_crit_mult / w,
            def_shred=self.w_def_shred / w,
            pen_ratio=self.w_pen_ratio / w,
            flat_pen=self.w_flat_pen / w,
            res_pen=self.w_res_pen / w,
        )

    def reset(self) -> None:
        self.total_w = 0.0
        self.w_atk = 0.0
        self.w_ap = 0.0
        self.w_dmg_bonus = 0.0
        self.w_crit_mult = 0.0
        self.w_def_shred = 0.0
        self.w_pen_ratio = 0.0
        self.w_flat_pen = 0.0
        self.w_res_pen = 0.0


@dataclass
class ActiveAnomaly:
    """Currently active 10s Anomaly status on the target."""

    element: Element
    rem_sec: float
    tick_timer: float
    tick_interval: float
    tick_mv: float
    remaining_ticks: int
    snapshot: AnomalySnapshot


@dataclass
class AnomalyProcResult:
    """Result emitted when Anomaly buildup triggers Anomaly and/or Disorder."""

    anomaly_procced: bool = False
    anomaly_element: Element | None = None
    anomaly_damage: float = 0.0
    disorder_procced: bool = False
    disorder_damage: float = 0.0
    disorder_daze: float = 0.0
    decibel_gain: float = 0.0


def compute_anomaly_instance_damage(
    snapshot: AnomalySnapshot,
    mv: float,
    *,
    base_res: float = 0.0,
    target_def: float = 953.0,
    def_bonus: float = 0.0,
    res_bonus: float = 0.0,
    dmg_taken_mult: float = 1.0,
    stun_mult: float = 1.0,
) -> float:
    """Compute Lv.60 Anomaly/Disorder/DoT damage from a weighted stat snapshot."""
    if mv <= 0.0:
        return 0.0
    def_mult = compute_def_mult(
        target_def,
        def_bonus=def_bonus,
        def_shred=snapshot.def_shred,
        pen_ratio=snapshot.pen_ratio,
        flat_pen=snapshot.flat_pen,
    )
    res_mult = compute_res_mult(
        base_res=base_res,
        res_bonus=res_bonus,
        res_pen=snapshot.res_pen,
    )
    return (
        snapshot.atk
        * mv
        * LEVEL_MULT_60
        * (snapshot.ap / 100.0)
        * (1.0 + snapshot.dmg_bonus)
        * snapshot.crit_mult
        * def_mult
        * res_mult
        * dmg_taken_mult
        * stun_mult
    )


class AnomalyTracker:
    """Universal 5-element Anomaly & Disorder tracker for Lv.60 ZZZ 2.x combat."""

    def __init__(self, anom_thresh_mult: float = 1.0) -> None:
        self.anom_thresh_mult = float(anom_thresh_mult)
        self.buildup: dict[Element, float] = {e: 0.0 for e in ELEMENTS}
        self.icd_rem: dict[Element, float] = {e: 0.0 for e in ELEMENTS}
        self.proc_counts: dict[Element, int] = {e: 0 for e in ELEMENTS}
        self._contrib: dict[Element, _ContribAccum] = {e: _ContribAccum() for e in ELEMENTS}
        self.active_anomaly: ActiveAnomaly | None = None
        self.flinch_rem: float = 0.0
        self.frostbite_rem: float = 0.0

    def reset(self, anom_thresh_mult: float | None = None) -> None:
        if anom_thresh_mult is not None:
            self.anom_thresh_mult = float(anom_thresh_mult)
        for e in ELEMENTS:
            self.buildup[e] = 0.0
            self.icd_rem[e] = 0.0
            self.proc_counts[e] = 0
            self._contrib[e].reset()
        self.active_anomaly = None
        self.flinch_rem = 0.0
        self.frostbite_rem = 0.0

    def threshold_for(self, element: Element) -> float:
        """Return current Anomaly buildup threshold for ``element`` (scaled by +20%/proc)."""
        base = BASE_ANOMALY_THRESHOLDS[element]
        repeat_scale = min(2.2, 1.0 + 0.2 * self.proc_counts[element])
        return base * self.anom_thresh_mult * repeat_scale

    @property
    def daze_taken_mult(self) -> float:
        """Physical Assault Flinch grants +10% Daze taken."""
        return 1.10 if self.flinch_rem > 0.0 else 1.0

    @property
    def bonus_crit_dmg(self) -> float:
        """Ice Shatter Frostbite grants +10% CRIT DMG taken."""
        return 0.10 if self.frostbite_rem > 0.0 else 0.0

    def add_buildup(
        self,
        element: Element,
        raw_buildup: float,
        stats: AgentStats,
        *,
        elem_res: Mapping[Element, float] | None = None,
        target_def: float = 953.0,
        def_bonus: float = 0.0,
        res_bonus: float = 0.0,
        dmg_taken_mult: float = 1.0,
        stun_mult: float = 1.0,
        buildup_mult: float = 1.0,
        extra_dmg_bonus: float = 0.0,
        extra_def_shred: float = 0.0,
        extra_res_pen: float = 0.0,
    ) -> AnomalyProcResult:
        """Accumulate elemental buildup and resolve Anomaly / Disorder procs."""
        if raw_buildup <= 0.0 or self.icd_rem[element] > 0.0:
            return AnomalyProcResult()

        added = raw_buildup * (stats.anomaly_mastery / 100.0) * buildup_mult
        if added <= 0.0:
            return AnomalyProcResult()

        self.buildup[element] += added
        self._contrib[element].add(
            added,
            stats,
            extra_dmg_bonus=extra_dmg_bonus,
            extra_def_shred=extra_def_shred,
            extra_res_pen=extra_res_pen,
        )

        thresh = self.threshold_for(element)
        if self.buildup[element] < thresh:
            return AnomalyProcResult()

        # Trigger Anomaly proc
        snap = self._contrib[element].to_snapshot()
        self.buildup[element] = 0.0
        self._contrib[element].reset()
        self.icd_rem[element] = ANOMALY_ICD_SEC
        self.proc_counts[element] += 1

        res_map = elem_res or {}
        result = AnomalyProcResult(
            anomaly_procced=True,
            anomaly_element=element,
            decibel_gain=DECIBEL_ANOMALY_BOSS,
        )

        # Check Disorder against existing different-element Anomaly
        prev = self.active_anomaly
        if prev is not None and prev.element != element:
            if prev.element in ("physical", "ice"):
                disorder_mv = DISORDER_BASE_MV + math.floor(prev.rem_sec) * DISORDER_BURST_TICK_BONUS
            else:
                disorder_mv = DISORDER_BASE_MV + prev.remaining_ticks * prev.tick_mv

            prev_res = float(res_map.get(prev.element, 0.0))
            result.disorder_procced = True
            result.disorder_damage = compute_anomaly_instance_damage(
                prev.snapshot,
                disorder_mv,
                base_res=prev_res,
                target_def=target_def,
                def_bonus=def_bonus,
                res_bonus=res_bonus,
                dmg_taken_mult=dmg_taken_mult,
                stun_mult=stun_mult,
            )
            result.disorder_daze = DISORDER_DAZE_BASE * self.daze_taken_mult
            result.decibel_gain += DECIBEL_DISORDER_BOSS
            if prev.element == "physical":
                self.flinch_rem = 0.0
            elif prev.element == "ice":
                self.frostbite_rem = 0.0

        # Apply new Anomaly burst & state
        spec = ANOMALY_SPECS[element]
        if spec.burst_mv > 0.0:
            elem_base_res = float(res_map.get(element, 0.0))
            result.anomaly_damage = compute_anomaly_instance_damage(
                snap,
                spec.burst_mv,
                base_res=elem_base_res,
                target_def=target_def,
                def_bonus=def_bonus,
                res_bonus=res_bonus,
                dmg_taken_mult=dmg_taken_mult,
                stun_mult=stun_mult,
            )

        if element == "physical":
            self.flinch_rem = ANOMALY_DURATION_SEC
        elif element == "ice":
            self.frostbite_rem = ANOMALY_DURATION_SEC

        self.active_anomaly = ActiveAnomaly(
            element=element,
            rem_sec=ANOMALY_DURATION_SEC,
            tick_timer=0.0,
            tick_interval=spec.tick_interval,
            tick_mv=spec.tick_mv,
            remaining_ticks=spec.total_ticks,
            snapshot=snap,
        )
        return result

    def tick(
        self,
        dt: float,
        *,
        elem_res: Mapping[Element, float] | None = None,
        target_def: float = 953.0,
        def_bonus: float = 0.0,
        res_bonus: float = 0.0,
        dmg_taken_mult: float = 1.0,
        stun_mult: float = 1.0,
    ) -> float:
        """Advance ICDs, Flinch/Frostbite, and active DoT ticks; returns DoT damage dealt."""
        if dt <= 0.0:
            return 0.0

        for e in ELEMENTS:
            if self.icd_rem[e] > 0.0:
                self.icd_rem[e] = max(0.0, self.icd_rem[e] - dt)

        if self.flinch_rem > 0.0:
            self.flinch_rem = max(0.0, self.flinch_rem - dt)
        if self.frostbite_rem > 0.0:
            self.frostbite_rem = max(0.0, self.frostbite_rem - dt)

        aa = self.active_anomaly
        if aa is None:
            return 0.0

        dot_dmg = 0.0
        res_map = elem_res or {}
        if aa.tick_interval > 0.0 and aa.remaining_ticks > 0:
            aa.tick_timer += dt
            while aa.tick_timer >= aa.tick_interval - 1e-9 and aa.remaining_ticks > 0:
                aa.tick_timer -= aa.tick_interval
                aa.remaining_ticks -= 1
                dot_dmg += compute_anomaly_instance_damage(
                    aa.snapshot,
                    aa.tick_mv,
                    base_res=float(res_map.get(aa.element, 0.0)),
                    target_def=target_def,
                    def_bonus=def_bonus,
                    res_bonus=res_bonus,
                    dmg_taken_mult=dmg_taken_mult,
                    stun_mult=stun_mult,
                )

        aa.rem_sec = max(0.0, aa.rem_sec - dt)
        if aa.rem_sec <= 1e-9 and aa.remaining_ticks <= 0:
            self.active_anomaly = None

        return dot_dmg


class DeadlyAssaultScorer:
    """29-bar non-linear Deadly Assault Damage Score converter (0..60,000)."""

    NUM_BARS: int = 29
    MAX_DAMAGE_SCORE: float = 60_000.0

    def __init__(self, total_60k_hp: float) -> None:
        if total_60k_hp <= 0.0:
            raise ValueError(f"total_60k_hp must be > 0, got {total_60k_hp}")
        self.total_60k_hp = float(total_60k_hp)
        weights = np.linspace(0.12, 0.50, self.NUM_BARS, dtype=np.float64)
        self.bar_hps: np.ndarray = (weights / np.sum(weights)) * self.total_60k_hp
        self.cum_hps: np.ndarray = np.cumsum(self.bar_hps)
        self.score_per_bar: float = self.MAX_DAMAGE_SCORE / float(self.NUM_BARS)

    def score(self, cumulative_raw_damage: float) -> float:
        """Map cumulative raw damage in ``[0, total_60k_hp]`` to ``0.0..60,000.0``."""
        if cumulative_raw_damage <= 0.0:
            return 0.0
        if cumulative_raw_damage >= self.cum_hps[-1]:
            return self.MAX_DAMAGE_SCORE

        idx = int(np.searchsorted(self.cum_hps, cumulative_raw_damage, side="right"))
        idx = min(idx, self.NUM_BARS - 1)
        prev_hp = float(self.cum_hps[idx - 1]) if idx > 0 else 0.0
        bar_hp = float(self.bar_hps[idx])
        frac = (cumulative_raw_damage - prev_hp) / max(1e-9, bar_hp)
        return float((idx + frac) * self.score_per_bar)

    def bars_cleared(self, cumulative_raw_damage: float) -> float:
        """Return fractional HP bars cleared (0.0..29.0)."""
        return (self.score(cumulative_raw_damage) / self.MAX_DAMAGE_SCORE) * float(self.NUM_BARS)


__all__ = [
    "ANOMALY_DURATION_SEC",
    "ANOMALY_ICD_SEC",
    "ANOMALY_SPECS",
    "ASSIST_REFILL_CHAIN",
    "ASSIST_REFILL_ULT",
    "ActiveAnomaly",
    "AgentStats",
    "AnomalyElementSpec",
    "AnomalyProcResult",
    "AnomalySnapshot",
    "AnomalyTracker",
    "BASE_ANOMALY_THRESHOLDS",
    "DECIBEL_ANOMALY_BOSS",
    "DECIBEL_CHAIN",
    "DECIBEL_DISORDER_BOSS",
    "DECIBEL_DODGE_COUNTER",
    "DECIBEL_OFFFIELD_SHARE",
    "DECIBEL_PARRY",
    "DECIBEL_QUICK_ASSIST",
    "DECIBEL_STUN",
    "DISORDER_BASE_MV",
    "DISORDER_BURST_TICK_BONUS",
    "DISORDER_DAZE_BASE",
    "DODGE_RECHARGE_SEC",
    "DeadlyAssaultScorer",
    "ELEMENTS",
    "Element",
    "LEVEL_FACTOR_60",
    "LEVEL_MULT_60",
    "MAX_ASSIST_POINTS",
    "MAX_DODGE_CHARGES",
    "ShredKind",
    "SkillProfile",
    "compute_anomaly_instance_damage",
    "compute_def_mult",
    "compute_direct_damage",
    "compute_res_mult",
]
