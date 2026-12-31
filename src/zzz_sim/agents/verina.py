"""Verina (Electric Support / `廣域氣旋` Wide Vortex + Disorder enabler) combat specification."""

from __future__ import annotations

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


class VerinaSpec:
    """Verina: deploys 14s Wide Vortex (`+30%` Squad DMG amp) and enables Electric/Disorder."""

    agent_id: AgentId = "verina"
    display_name: str = "Verina"

    EX_ENERGY_COST: float = 40.0
    EX_WIND_COST: float = 90.0
    VORTEX_DURATION: float = 14.0

    def __init__(self) -> None:
        self.stats = AgentStats(
            atk=2250.0,
            crit_rate=0.45,
            crit_dmg=1.00,
            dmg_bonus=0.42,
            pen_ratio=0.0,
            flat_pen=0.0,
            def_shred=0.0,
            res_pen=0.0,
            anomaly_mastery=130.0,
            anomaly_proficiency=230.0,
            impact=142.0,
            energy_regen=1.6,
            energy_gen_rate=1.0,
            element="electric",
        )
        self.skills: dict[str, SkillProfile] = {
            "basic": SkillProfile(
                name="verina_basic",
                mv=0.12,
                daze_mv=0.80,
                anomaly_buildup=18.0,
                element="electric",
                energy_gen=2.2,
                decibel_gen=14.0,
                duration_s=0.40,
                shred_kind="basic",
            ),
            "ex": SkillProfile(
                name="verina_ex_vortex",
                mv=0.80,
                daze_mv=3.80,
                anomaly_buildup=140.0,
                element="electric",
                energy_cost=self.EX_ENERGY_COST,
                decibel_gen=55.0,
                duration_s=1.10,
                triggers_quick_assist=True,
                shred_kind="ex",
            ),
            "vortex_tick": SkillProfile(
                name="verina_vortex_tick",
                mv=0.14,
                daze_mv=0.35,
                anomaly_buildup=20.0,
                element="electric",
                decibel_gen=4.5,
                duration_s=0.0,
                shred_kind="basic",
            ),
            "ult": SkillProfile(
                name="verina_ult",
                mv=3.0,
                daze_mv=8.20,
                anomaly_buildup=260.0,
                element="electric",
                decibel_gen=0.0,
                duration_s=2.80,
                cutscene_s=2.80,
                is_heavy=True,
                iframes=True,
                shred_kind="ult",
            ),
            "chain_attack": SkillProfile(
                name="verina_chain",
                mv=2.00,
                daze_mv=3.00,
                anomaly_buildup=120.0,
                element="electric",
                decibel_gen=85.0,
                duration_s=2.80,
                cutscene_s=0.30,
                is_heavy=True,
                shred_kind="chain",
            ),
            "assist_followup": SkillProfile(
                name="verina_assist_followup",
                mv=7.20,
                daze_mv=5.80,
                anomaly_buildup=280.0,
                element="electric",
                decibel_gen=40.0,
                duration_s=0.55,
                is_heavy=True,
                iframes=True,
                shred_kind="assist_followup",
            ),
            "dodge_counter": SkillProfile(
                name="verina_dodge_counter",
                mv=4.30,
                daze_mv=2.80,
                anomaly_buildup=170.0,
                element="electric",
                decibel_gen=20.0,
                duration_s=0.35,
                is_heavy=True,
                iframes=True,
                shred_kind="dodge_counter",
            ),
            "quick_assist": SkillProfile(
                name="verina_quick_assist",
                mv=3.00,
                daze_mv=1.80,
                anomaly_buildup=110.0,
                element="electric",
                decibel_gen=25.0,
                duration_s=0.25,
                shred_kind="basic",
            ),
        }

    def effective_stats(self, state: AgentState, ctx: SquadContext) -> AgentStats:
        return self.stats

    def initial_state(self, rng: np.random.Generator, dr_gain: float = 1.0) -> AgentState:
        return AgentState(
            agent_id=self.agent_id,
            energy=65.0,
            max_energy=120.0,
            decibel=0.0,
            max_decibel=3000.0,
            wind_hua=100.0,
            max_wind_hua=120.0,
            vortex_rem=0.0,
        )

    def can_ex(self, state: AgentState) -> bool:
        return state.energy >= self.EX_ENERGY_COST or state.wind_hua >= self.EX_WIND_COST

    def can_heavy(self, state: AgentState) -> bool:
        return False

    def can_fly(self, state: AgentState, swap_ready: bool) -> bool:
        return False

    def can_ult(self, state: AgentState) -> bool:
        return state.decibel >= state.max_decibel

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
            state.wind_hua = min(state.max_wind_hua, state.wind_hua + 15.0 * ctx.dr_gain)
            return ActionOutcome(
                damage_score=6.0 * ctx.dr_dmg,
                daze=0.0030 * ctx.dr_gain,
                barrier_shred=10.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=6.5 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name="basic",
            )

        if action == Action.EX:
            sk = self.skills["ex"]
            if state.energy >= self.EX_ENERGY_COST:
                state.energy = max(0.0, state.energy - self.EX_ENERGY_COST)
            else:
                state.wind_hua = max(0.0, state.wind_hua - self.EX_WIND_COST)
            marginal = 0.25 if state.vortex_rem > 5.0 else 1.0
            state.vortex_rem = self.VORTEX_DURATION
            return ActionOutcome(
                damage_score=(38.0 * marginal + 10.0) * ctx.dr_dmg,
                daze=0.022 * ctx.dr_gain,
                barrier_shred=60.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=26.0 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                triggers_quick_assist=sk.triggers_quick_assist,
                skill_name="ex",
                extra_mv_mult=marginal,
            )

        if action == Action.ULT:
            sk = self.skills["ult"]
            state.decibel = 0.0
            state.vortex_rem = self.VORTEX_DURATION
            return ActionOutcome(
                damage_score=185.0 * ctx.dr_dmg,
                daze=0.055 * ctx.dr_gain,
                barrier_shred=180.0,
                decibel_self=0.0,
                decibel_allies=35.0 * ctx.dr_gain,
                energy_allies=15.0,
                lock_sec=sk.duration_s * ctx.dr_anim,
                cutscene_sec=sk.cutscene_s * ctx.dr_anim,
                skill_name="ult",
            )

        raise ValueError(f"Unsupported action for VerinaSpec: {action}")

    def tick(
        self,
        dt: float,
        is_active: bool,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> TickOutcome:
        regen_e = (self.stats.energy_regen if is_active else 1.2) * self.stats.energy_gen_rate * ctx.dr_gain * dt
        state.energy = min(state.max_energy, state.energy + regen_e)
        state.wind_hua = min(state.max_wind_hua, state.wind_hua + (3.5 if is_active else 2.5) * ctx.dr_gain * dt)

        if state.vortex_rem > 0.0:
            state.vortex_rem = max(0.0, state.vortex_rem - dt)
            sk = self.skills["vortex_tick"]
            return TickOutcome(
                damage_score=6.0 * ctx.dr_dmg * dt,
                daze=0.0012 * ctx.dr_gain * dt,
                barrier_shred=6.0 * dt,
                decibel_self=sk.decibel_gen * ctx.dr_gain * dt,
                decibel_allies=2.2 * ctx.dr_gain * dt,
                skill_name="vortex_tick",
                extra_mv_mult=dt,
                extra_daze_mult=dt,
                extra_anom_mult=dt,
            )
        return TickOutcome()


__all__ = ["VerinaSpec"]
