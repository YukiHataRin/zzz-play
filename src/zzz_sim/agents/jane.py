"""Jane Doe (Physical Anomaly / Assault / Disorder driver) combat specification."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from zzz_sim.mechanics import AgentStats, SkillProfile
from zzz_sim.schema import (
    Action,
    ActionOutcome,
    AgentId,
    AgentState,
    SquadContext,
    TickOutcome,
)


class JaneDoeSpec:
    """Jane Doe: Passion Stream + Salchow Jump -> Assault & Disorder + Remielle orb battery."""

    agent_id: AgentId = "jane"
    display_name: str = "Jane Doe"

    EX_COST: float = 40.0
    PASSION_DURATION: float = 12.0
    NIYONG_DURATION: float = 10.0
    ANOMALY_THRESHOLD: float = 100.0
    ORB_GRANT_ICD: float = 15.0

    def __init__(self) -> None:
        self.stats = AgentStats(
            atk=2850.0,
            crit_rate=0.18,
            crit_dmg=0.65,
            dmg_bonus=0.62,
            pen_ratio=0.0,
            flat_pen=0.0,
            def_shred=0.10,
            res_pen=0.0,
            anomaly_mastery=205.0,
            anomaly_proficiency=500.0,
            impact=104.0,
            energy_regen=1.2,
            energy_gen_rate=1.0,
            element="physical",
            anomaly_can_crit=True,
            anomaly_crit_rate=0.80,
            anomaly_crit_dmg=0.50,
        )
        self.skills: dict[str, SkillProfile] = {
            "basic": SkillProfile(
                name="jane_basic",
                mv=0.95,
                daze_mv=0.50,
                anomaly_buildup=125.0,
                element="physical",
                energy_gen=0.65,
                decibel_gen=22.0,
                duration_s=0.38,
                shred_kind="basic",
            ),
            "ex": SkillProfile(
                name="jane_ex",
                mv=2.40,
                daze_mv=2.40,
                anomaly_buildup=320.0,
                element="physical",
                energy_cost=self.EX_COST,
                decibel_gen=85.0,
                duration_s=0.55,
                shred_kind="ex",
            ),
            "heavy": SkillProfile(
                name="jane_salchow",
                mv=4.00,
                daze_mv=3.10,
                anomaly_buildup=440.0,
                element="physical",
                decibel_gen=90.0,
                duration_s=1.10,
                is_heavy=True,
                shred_kind="heavy",
            ),
            "ult": SkillProfile(
                name="jane_ult",
                mv=14.0,
                daze_mv=6.00,
                anomaly_buildup=750.0,
                element="physical",
                decibel_gen=0.0,
                duration_s=2.60,
                cutscene_s=2.60,
                is_heavy=True,
                iframes=True,
                shred_kind="ult",
            ),
            "chain_attack": SkillProfile(
                name="jane_chain",
                mv=3.50,
                daze_mv=2.00,
                anomaly_buildup=180.0,
                element="physical",
                decibel_gen=95.0,
                duration_s=2.60,
                cutscene_s=0.30,
                is_heavy=True,
                shred_kind="chain",
            ),
            "assist_followup": SkillProfile(
                name="jane_assist_followup",
                mv=9.20,
                daze_mv=4.60,
                anomaly_buildup=460.0,
                element="physical",
                decibel_gen=45.0,
                duration_s=0.55,
                is_heavy=True,
                iframes=True,
                shred_kind="assist_followup",
            ),
            "dodge_counter": SkillProfile(
                name="jane_dodge_counter",
                mv=6.40,
                daze_mv=2.40,
                anomaly_buildup=330.0,
                element="physical",
                decibel_gen=20.0,
                duration_s=0.35,
                is_heavy=True,
                iframes=True,
                shred_kind="dodge_counter",
            ),
            "quick_assist": SkillProfile(
                name="jane_quick_assist",
                mv=4.50,
                daze_mv=1.40,
                anomaly_buildup=220.0,
                element="physical",
                decibel_gen=25.0,
                duration_s=0.25,
                shred_kind="basic",
            ),
        }

    def effective_stats(self, state: AgentState, ctx: SquadContext) -> AgentStats:
        in_passion = state.passion_rem > 0.0
        extra_dmg = 0.65 if in_passion else 0.0
        extra_am = 75.0 if in_passion else 0.0
        extra_ap = 160.0 if in_passion else 0.0
        return replace(
            self.stats,
            dmg_bonus=self.stats.dmg_bonus + extra_dmg,
            anomaly_mastery=self.stats.anomaly_mastery + extra_am,
            anomaly_proficiency=self.stats.anomaly_proficiency + extra_ap,
            anomaly_can_crit=in_passion,
        )

    def initial_state(self, rng: np.random.Generator, dr_gain: float = 1.0) -> AgentState:
        return AgentState(
            agent_id=self.agent_id,
            energy=60.0,
            max_energy=120.0,
            decibel=0.0,
            max_decibel=3000.0,
            passion_rem=0.0,
            salchow_ready=False,
            physical_anomaly=0.0,
            niyong_buff_rem=0.0,
            orb_grant_icd_rem=0.0,
        )

    def can_ex(self, state: AgentState) -> bool:
        return state.energy >= self.EX_COST

    def can_heavy(self, state: AgentState) -> bool:
        return state.salchow_ready

    def can_fly(self, state: AgentState, swap_ready: bool) -> bool:
        return False

    def can_ult(self, state: AgentState) -> bool:
        return state.decibel >= state.max_decibel

    def _buildup_bonus_mult(self, state: AgentState, ctx: SquadContext) -> float:
        mult = 1.25 if state.passion_rem > 0.0 else 1.0
        if ctx.remielle_flight_active:
            mult *= 1.28
        if ctx.vortex_active:
            mult *= 1.12
        return mult

    def execute_action(
        self,
        action: Action,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> ActionOutcome:
        if action == Action.BASIC:
            sk = self.skills["basic"]
            state.energy = min(state.max_energy, state.energy + sk.energy_gen * ctx.dr_gain)
            if state.passion_rem > 0.0:
                state.passion_rem = min(self.PASSION_DURATION, state.passion_rem + 0.20)
            combo_ramp = 1.45 if ctx.time_on_agent >= 0.4 else 0.04
            base_dmg = (12.0 if state.passion_rem > 0.0 else 8.5) * ctx.dr_dmg
            return ActionOutcome(
                damage_score=base_dmg,
                daze=0.0018 * ctx.dr_gain,
                barrier_shred=12.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=9.2 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name="basic",
                extra_mv_mult=combo_ramp,
                extra_anom_mult=self._buildup_bonus_mult(state, ctx) * combo_ramp,
            )

        if action == Action.EX:
            sk = self.skills["ex"]
            state.energy = max(0.0, state.energy - self.EX_COST)
            state.passion_rem = self.PASSION_DURATION
            state.salchow_ready = True
            return ActionOutcome(
                damage_score=50.0 * ctx.dr_dmg,
                daze=0.015 * ctx.dr_gain,
                barrier_shred=60.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=35.0 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name="ex",
                extra_anom_mult=self._buildup_bonus_mult(state, ctx),
            )

        if action == Action.HEAVY:
            sk = self.skills["heavy"]
            state.salchow_ready = False
            if state.passion_rem <= 0.0:
                state.passion_rem = 6.0
            return ActionOutcome(
                damage_score=78.0 * ctx.dr_dmg,
                daze=0.020 * ctx.dr_gain,
                barrier_shred=75.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=38.0 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name="heavy",
                extra_anom_mult=self._buildup_bonus_mult(state, ctx),
            )

        if action == Action.ULT:
            sk = self.skills["ult"]
            state.decibel = 0.0
            state.passion_rem = self.PASSION_DURATION
            state.salchow_ready = True
            return ActionOutcome(
                damage_score=220.0 * ctx.dr_dmg,
                daze=0.042 * ctx.dr_gain,
                barrier_shred=180.0,
                decibel_self=0.0,
                decibel_allies=40.0 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                cutscene_sec=sk.cutscene_s * ctx.dr_anim,
                skill_name="ult",
                extra_anom_mult=self._buildup_bonus_mult(state, ctx),
            )

        raise ValueError(f"Unsupported action for JaneDoeSpec: {action}")

    def tick(
        self,
        dt: float,
        is_active: bool,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> TickOutcome:
        regen_e = (self.stats.energy_regen if is_active else 0.75) * self.stats.energy_gen_rate * ctx.dr_gain * dt
        state.energy = min(state.max_energy, state.energy + regen_e)
        if state.passion_rem > 0.0:
            state.passion_rem = max(0.0, state.passion_rem - dt)
        if state.niyong_buff_rem > 0.0:
            state.niyong_buff_rem = max(0.0, state.niyong_buff_rem - dt)
        if state.orb_grant_icd_rem > 0.0:
            state.orb_grant_icd_rem = max(0.0, state.orb_grant_icd_rem - dt)
        return TickOutcome()


__all__ = ["JaneDoeSpec"]
