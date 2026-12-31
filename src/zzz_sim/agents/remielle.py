"""M6 Remielle (Ether / Voidflare Orb Carry) combat specification."""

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


class RemielleM6Spec:
    """M6 Remielle: Voidflare orb double-heavy burst + `相變時流` off-field flight."""

    agent_id: AgentId = "remielle"
    display_name: str = "Remielle (M6)"

    EX_COST: float = 40.0
    FLY_FUHUI_REQ: float = 115.0
    FLIGHT_DURATION: float = 19.0
    FLIGHT_BLOCK_DURATION: float = 15.0
    FUHUI_OFFFIELD_REGEN: float = 5.6
    FUHUI_ASSAULT_BONUS: float = 9.0

    def __init__(self) -> None:
        self.stats = AgentStats(
            atk=3150.0,
            crit_rate=0.72,
            crit_dmg=1.60,
            dmg_bonus=0.68,
            pen_ratio=0.16,
            flat_pen=0.0,
            def_shred=0.15,
            res_pen=0.12,
            anomaly_mastery=115.0,
            anomaly_proficiency=190.0,
            impact=112.0,
            energy_regen=1.4,
            energy_gen_rate=1.0,
            element="ether",
        )
        self.skills: dict[str, SkillProfile] = {
            "basic": SkillProfile(
                name="remielle_basic",
                mv=0.15,
                daze_mv=0.65,
                anomaly_buildup=15.0,
                element="ether",
                energy_gen=1.4,
                decibel_gen=22.0,
                duration_s=0.40,
                shred_kind="basic",
            ),
            "ex": SkillProfile(
                name="remielle_ex",
                mv=2.00,
                daze_mv=2.60,
                anomaly_buildup=100.0,
                element="ether",
                energy_cost=self.EX_COST,
                decibel_gen=75.0,
                duration_s=0.60,
                shred_kind="ex",
            ),
            "heavy_1": SkillProfile(
                name="remielle_heavy_1",
                mv=5.0,
                daze_mv=2.40,
                anomaly_buildup=140.0,
                element="ether",
                decibel_gen=72.0,
                duration_s=1.50,
                is_heavy=True,
                shred_kind="heavy",
            ),
            "heavy_2": SkillProfile(
                name="remielle_jinghong",
                mv=195.0,
                daze_mv=4.60,
                anomaly_buildup=340.0,
                element="ether",
                decibel_gen=105.0,
                duration_s=2.80,
                is_heavy=True,
                shred_kind="heavy",
            ),
            "fly_windup": SkillProfile(
                name="remielle_fly_windup",
                mv=1.20,
                daze_mv=1.60,
                anomaly_buildup=55.0,
                element="ether",
                energy_cost=20.0,
                decibel_gen=52.0,
                duration_s=1.60,
                iframes=True,
                shred_kind="ex",
            ),
            "flight_tick": SkillProfile(
                name="remielle_flight_tick",
                mv=1.00,
                daze_mv=0.30,
                anomaly_buildup=32.0,
                element="ether",
                decibel_gen=10.0,
                duration_s=0.0,
                shred_kind="basic",
            ),
            "ult": SkillProfile(
                name="remielle_ult",
                mv=45.0,
                daze_mv=6.80,
                anomaly_buildup=380.0,
                element="ether",
                decibel_gen=0.0,
                duration_s=2.80,
                cutscene_s=2.80,
                is_heavy=True,
                iframes=True,
                shred_kind="ult",
            ),
            "chain_attack": SkillProfile(
                name="remielle_chain",
                mv=88.0,
                daze_mv=3.20,
                anomaly_buildup=320.0,
                element="ether",
                decibel_gen=160.0,
                duration_s=1.90,
                cutscene_s=0.90,
                is_heavy=True,
                shred_kind="chain",
            ),
            "assist_followup": SkillProfile(
                name="remielle_assist_followup",
                mv=9.20,
                daze_mv=4.40,
                anomaly_buildup=185.0,
                element="ether",
                decibel_gen=40.0,
                duration_s=0.55,
                is_heavy=True,
                iframes=True,
                shred_kind="assist_followup",
            ),
            "dodge_counter": SkillProfile(
                name="remielle_dodge_counter",
                mv=5.60,
                daze_mv=2.20,
                anomaly_buildup=125.0,
                element="ether",
                decibel_gen=20.0,
                duration_s=0.35,
                is_heavy=True,
                iframes=True,
                shred_kind="dodge_counter",
            ),
            "quick_assist": SkillProfile(
                name="remielle_quick_assist",
                mv=4.20,
                daze_mv=1.50,
                anomaly_buildup=90.0,
                element="ether",
                decibel_gen=25.0,
                duration_s=0.25,
                shred_kind="basic",
            ),
        }

    def effective_stats(self, state: AgentState, ctx: SquadContext) -> AgentStats:
        if state.flight_rem > 0.0:
            return replace(self.stats, dmg_bonus=self.stats.dmg_bonus + 0.15)
        return self.stats

    def initial_state(self, rng: np.random.Generator, dr_gain: float = 1.0) -> AgentState:
        return AgentState(
            agent_id=self.agent_id,
            energy=70.0,
            max_energy=120.0,
            decibel=0.0,
            max_decibel=3000.0,
            orbs=3,
            fuhui=120.0,
            max_fuhui=120.0,
            m4_refund_armed=True,
            flight_rem=0.0,
            flight_block_rem=0.0,
            heavy_in_cycle=0,
        )

    def can_ex(self, state: AgentState) -> bool:
        return state.energy >= self.EX_COST

    def can_heavy(self, state: AgentState) -> bool:
        return state.orbs >= 1

    def can_fly(self, state: AgentState, swap_ready: bool) -> bool:
        return swap_ready and state.fuhui >= self.FLY_FUHUI_REQ

    def can_ult(self, state: AgentState) -> bool:
        return state.decibel >= state.max_decibel

    def start_flight(self, state: AgentState, ctx: SquadContext) -> ActionOutcome:
        """Initiate `曙色頌·轉輝` 1.6s flight windup (clears any unspent orbs, grants red i-frames)."""
        state.orbs = 0
        state.energy = max(0.0, state.energy - (20.0 if state.energy >= 40.0 else 0.0))
        sk = self.skills["fly_windup"]
        return ActionOutcome(
            damage_score=22.0 * ctx.dr_dmg,
            daze=0.010 * ctx.dr_gain,
            barrier_shred=45.0,
            decibel_self=sk.decibel_gen * ctx.dr_gain,
            decibel_allies=22.0 * ctx.dr_gain,
            lock_sec=sk.duration_s * ctx.dr_anim,
            iframes_vs_red=sk.iframes,
            skill_name="fly_windup",
            extra={"starts_flight_windup": True},
        )

    def complete_flight(self, state: AgentState) -> None:
        """Transition into off-field `相變時流` flight on windup completion."""
        state.flight_rem = self.FLIGHT_DURATION
        state.flight_block_rem = self.FLIGHT_BLOCK_DURATION
        state.m4_refund_armed = True
        state.heavy_in_cycle = 0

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
            state.fuhui = min(state.max_fuhui, state.fuhui + 0.6 * ctx.dr_gain)
            return ActionOutcome(
                damage_score=6.8 * ctx.dr_dmg,
                daze=0.0022 * ctx.dr_gain,
                barrier_shred=15.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=8.2 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name="basic",
            )

        if action == Action.EX:
            sk = self.skills["ex"]
            state.energy = max(0.0, state.energy - self.EX_COST)
            state.fuhui = min(state.max_fuhui, state.fuhui + 22.0 * ctx.dr_gain)
            return ActionOutcome(
                damage_score=36.0 * ctx.dr_dmg,
                daze=0.018 * ctx.dr_gain,
                barrier_shred=80.0,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=32.0 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name="ex",
            )

        if action == Action.HEAVY:
            spent = max(1, min(3, state.orbs))
            state.orbs = 0
            orb_scale = {1: 0.40, 2: 0.72, 3: 1.00}[spent]
            is_jinghong = state.heavy_in_cycle >= 1
            skill_key = "heavy_2" if is_jinghong else "heavy_1"
            sk = self.skills[skill_key]
            base_dmg = (285.0 if is_jinghong else 110.0) * orb_scale
            daze_gain = (0.028 if is_jinghong else 0.016) * orb_scale * ctx.dr_gain
            shred = (150.0 if is_jinghong else 90.0) * orb_scale

            state.heavy_in_cycle += 1
            if state.m4_refund_armed:
                state.orbs = 3
                state.m4_refund_armed = False

            return ActionOutcome(
                damage_score=base_dmg * ctx.dr_dmg,
                daze=daze_gain,
                barrier_shred=shred,
                decibel_self=sk.decibel_gen * ctx.dr_gain,
                decibel_allies=sk.decibel_gen * 0.58 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                skill_name=skill_key,
                extra_mv_mult=orb_scale,
                extra_daze_mult=orb_scale,
                extra_anom_mult=orb_scale,
            )

        if action == Action.REMIELLE_FLY:
            return self.start_flight(state, ctx)

        if action == Action.ULT:
            sk = self.skills["ult"]
            state.decibel = 0.0
            state.orbs = 3
            state.fuhui = min(state.max_fuhui, state.fuhui + 45.0)
            return ActionOutcome(
                damage_score=285.0 * ctx.dr_dmg,
                daze=0.045 * ctx.dr_gain,
                barrier_shred=240.0,
                decibel_self=0.0,
                decibel_allies=40.0 * ctx.dr_gain,
                lock_sec=sk.duration_s * ctx.dr_anim,
                cutscene_sec=sk.cutscene_s * ctx.dr_anim,
                skill_name="ult",
            )

        raise ValueError(f"Unsupported action for RemielleM6Spec: {action}")

    def tick(
        self,
        dt: float,
        is_active: bool,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> TickOutcome:
        regen_e = (self.stats.energy_regen if is_active else 1.0) * self.stats.energy_gen_rate * ctx.dr_gain * dt
        state.energy = min(state.max_energy, state.energy + regen_e)

        if state.flight_block_rem > 0.0:
            state.flight_block_rem = max(0.0, state.flight_block_rem - dt)

        if state.flight_rem > 0.0:
            state.flight_rem = max(0.0, state.flight_rem - dt)
            drain_rate = state.max_fuhui / self.FLIGHT_DURATION
            state.fuhui = max(0.0, state.fuhui - drain_rate * dt)
            if not is_active:
                sk = self.skills["flight_tick"]
                return TickOutcome(
                    damage_score=18.0 * ctx.dr_dmg * dt,
                    daze=0.0014 * ctx.dr_gain * dt,
                    barrier_shred=12.0 * dt,
                    decibel_self=sk.decibel_gen * ctx.dr_gain * dt,
                    decibel_allies=4.0 * ctx.dr_gain * dt,
                    skill_name="flight_tick",
                    extra_mv_mult=dt,
                    extra_daze_mult=dt,
                    extra_anom_mult=dt,
                )
            return TickOutcome()

        if not is_active and state.fuhui < state.max_fuhui:
            state.fuhui = min(state.max_fuhui, state.fuhui + self.FUHUI_OFFFIELD_REGEN * ctx.dr_gain * dt)
        return TickOutcome()


__all__ = ["RemielleM6Spec"]
