"""Pure-NumPy 10 Hz ZZZ Deadly Assault Combat Simulator Environment."""

from __future__ import annotations

from typing import Any

import numpy as np

from zzz_sim.agents import create_default_squad
from zzz_sim.agents.jane import JaneDoeSpec
from zzz_sim.agents.remielle import RemielleM6Spec
from zzz_sim.bosses import GirtablulluSpec, ModularBossSpec, create_boss
from zzz_sim.mechanics import (
    ASSIST_REFILL_CHAIN,
    ASSIST_REFILL_ULT,
    DECIBEL_CHAIN,
    DECIBEL_DODGE_COUNTER,
    DECIBEL_OFFFIELD_SHARE,
    DECIBEL_QUICK_ASSIST,
    DODGE_RECHARGE_SEC,
    ELEMENTS,
    MAX_ASSIST_POINTS,
    MAX_DODGE_CHARGES,
)
from zzz_sim.schema import (
    NUM_ACTIONS,
    SWITCH_ACTION_TO_AGENT,
    Action,
    AgentId,
    AgentSpec,
    AgentState,
    BossSpec,
    BossState,
    BossTickResult,
    SimStateView,
    SquadContext,
)


class ZZZCombatEnv:
    """10 Hz Gymnasium-compatible Deadly Assault simulator with Sim-to-Real parity.

    Zero external ML dependencies (pure NumPy + Python stdlib).
    """

    DT: float = 0.1

    def __init__(
        self,
        agents: dict[AgentId, AgentSpec] | None = None,
        boss: BossSpec | str | None = None,
        domain_randomization: bool = True,
    ) -> None:
        self.agents: dict[AgentId, AgentSpec] = agents or create_default_squad()
        if boss is None:
            self.boss: BossSpec = GirtablulluSpec()
        elif isinstance(boss, str):
            self.boss = create_boss(boss)
        else:
            self.boss = boss
        self.domain_randomization = domain_randomization

        self._rng = np.random.default_rng(0)
        self._dr_anim = 1.0
        self._dr_gain = 1.0
        self._dr_dmg = 1.0
        self._dr_timing = 1.0

        self._agent_order: list[AgentId] = list(self.agents.keys())
        self._agent_states: dict[AgentId, AgentState] = {}
        self._dummy_state = AgentState(agent_id="remielle")
        self._boss_state: BossState = self.boss.initial_state(self._rng, domain_randomization=False)
        self._active_agent: AgentId = self._agent_order[0]
        self._slot2_agent: AgentId = self._agent_order[1] if len(self._agent_order) > 1 else self._active_agent
        self._slot3_agent: AgentId = self._agent_order[2] if len(self._agent_order) > 2 else self._slot2_agent

        # Universal v1.4+ / 2.x Assist & Dodge resources
        self._assist_points: int = MAX_ASSIST_POINTS
        self._dodge_charges: int = MAX_DODGE_CHARGES
        self._dodge_recharge_timer: float = 0.0

        # Action / animation / cutscene / local script timers
        self._action_lock_rem: float = 0.0
        self._cutscene_rem: float = 0.0
        self._pending_flight_rem: float = 0.0
        self._flight_iframes_vs_red: bool = False
        self._quick_assist_rem: float = 0.0

        self._time_on_agent: float = 0.0
        self._vortex_age: float = 8.0
        self._time_since_flight: float = 10.0
        self._time_since_yellow_parry: float = 10.0
        self._remielle_blocked_cd: float = 0.0
        self._chains_used_in_stun: dict[AgentId, int] = {aid: 0 for aid in self.agents}
        self._was_stunned_prev: bool = False
        self._pending_chain_followup: bool = False
        self._last_obs_state: SimStateView | None = None

        self._stats: dict[str, Any] = {}
        self.reset(seed=0)

    def _init_stats(self) -> dict[str, Any]:
        return {
            "ticks": 0,
            "cutscene_ticks": 0,
            "parries": 0,
            "x_parries": 0,
            "dodges": 0,
            "assist_followups": 0,
            "dodge_counters": 0,
            "degraded_parries": 0,
            "assist_points_end": MAX_ASSIST_POINTS,
            "chains": 0,
            "chain_cancels": 0,
            "ults_cast": {aid: 0 for aid in self.agents},
            "ults_deferred_barrier": 0,
            "remielle_flights": 0,
            "remielle_blocked_swaps": 0,
            "switches": 0,
            "quick_assists": 0,
            "heavy_casts": {"remielle": 0, "jane": 0},
            "ex_casts": {aid: 0 for aid in self.agents},
            "basic_hits": 0,
            "assaults": 0,
            "disorders": 0,
            "barrier_breaks": 0,
            "impairments": 0,
            "raw_damage_total": 0.0,
            "anomaly_procs_by_element": {e: 0 for e in ELEMENTS},
            "missed_parries_in_cutscene": 0,
            "agent_ticks": {aid: 0 for aid in self.agents},
        }

    def reset(self, seed: int | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        """Reset episode state and return ``(obs, info)``."""
        self._rng = np.random.default_rng(seed)
        if self.domain_randomization:
            self._dr_anim = float(self._rng.uniform(0.88, 1.12))
            self._dr_gain = float(self._rng.uniform(0.90, 1.10))
            self._dr_dmg = float(self._rng.uniform(0.92, 1.08))
            self._dr_timing = float(self._rng.uniform(0.90, 1.10))
        else:
            self._dr_anim = 1.0
            self._dr_gain = 1.0
            self._dr_dmg = 1.0
            self._dr_timing = 1.0

        self._agent_states = {
            aid: spec.initial_state(self._rng, dr_gain=self._dr_gain)
            for aid, spec in self.agents.items()
        }
        self._boss_state = self.boss.initial_state(
            self._rng, domain_randomization=self.domain_randomization
        )
        self._active_agent = "remielle" if "remielle" in self.agents else self._agent_order[0]
        others = [aid for aid in self._agent_order if aid != self._active_agent]
        self._slot2_agent = "jane" if "jane" in others else (others[0] if others else self._active_agent)
        rem_others = [aid for aid in others if aid != self._slot2_agent]
        self._slot3_agent = "verina" if "verina" in rem_others else (rem_others[0] if rem_others else self._slot2_agent)

        self._assist_points = MAX_ASSIST_POINTS
        self._dodge_charges = MAX_DODGE_CHARGES
        self._dodge_recharge_timer = 0.0

        self._action_lock_rem = 0.0
        self._cutscene_rem = 0.0
        self._pending_flight_rem = 0.0
        self._flight_iframes_vs_red = False
        self._quick_assist_rem = 0.0

        self._time_on_agent = 0.0
        self._vortex_age = 8.0
        self._time_since_flight = 10.0
        self._time_since_yellow_parry = 10.0
        self._remielle_blocked_cd = 0.0
        self._chains_used_in_stun = {aid: 0 for aid in self.agents}
        self._was_stunned_prev = False
        self._pending_chain_followup = False

        self._stats = self._init_stats()
        view = self.get_state_view()
        self._last_obs_state = view
        return view.to_obs(), self._build_info()

    def _agent_state_or_dummy(self, aid: str) -> AgentState:
        return self._agent_states.get(aid, self._dummy_state)  # type: ignore[arg-type]

    def _switch_target_for_action(self, action: Action) -> AgentId | None:
        target = SWITCH_ACTION_TO_AGENT.get(action)
        if target is None:
            return None
        if target in self.agents:
            return target
        slot_idx = {
            Action.SWITCH_REMIELLE: 0,
            Action.SWITCH_JANE: 1,
            Action.SWITCH_VERINA: 2,
        }.get(action)
        if slot_idx is not None and slot_idx < len(self._agent_order):
            return self._agent_order[slot_idx]
        return None

    def _squad_context(self) -> SquadContext:
        rem = self._agent_state_or_dummy("remielle")
        jane = self._agent_state_or_dummy("jane")
        ver = self._agent_state_or_dummy("verina")
        return SquadContext(
            active_agent=self._active_agent,
            agents=self._agent_states,
            boss_stunned=self._boss_state.stunned,
            boss_barrier_active=self._boss_state.barrier_active,
            vortex_active=ver.vortex_rem > 0.0,
            remielle_flight_active=rem.flight_rem > 0.0,
            jane_niyong_active=jane.niyong_buff_rem > 0.0,
            quick_assist_ready=self._quick_assist_rem > 0.0,
            dr_anim=self._dr_anim,
            dr_gain=self._dr_gain,
            dr_dmg=self._dr_dmg,
            time_on_agent=self._time_on_agent,
        )

    @property
    def in_cutscene(self) -> bool:
        return self._cutscene_rem > 0.0

    @property
    def swap_ready(self) -> bool:
        return (
            (not self.in_cutscene)
            and (self._action_lock_rem <= 0.0)
            and (not self._boss_state.chain_qte_active)
        )

    def get_state_view(self) -> SimStateView:
        """Build observation-only ``SimStateView`` matching real ``HudReading``."""
        in_cs = self.in_cutscene
        rem = self._agent_state_or_dummy("remielle")
        jane = self._agent_state_or_dummy("jane")
        ver = self._agent_state_or_dummy("verina")
        active_state = self._agent_states[self._active_agent]
        active_spec = self.agents[self._active_agent]

        rem_flying_verified = (
            (not in_cs)
            and (self._active_agent != "remielle")
            and (rem.flight_rem > 0.0)
            and (0.04 <= (rem.fuhui / rem.max_fuhui) <= 0.96)
        )
        rem_fuhui_ratio = float(np.clip(rem.fuhui / rem.max_fuhui, 0.0, 1.0)) if not in_cs else 0.0
        rem_fuhui_full = (not in_cs) and (rem.fuhui >= 115.0)

        return SimStateView(
            active_agent=self._active_agent,
            ex_ready=(not in_cs) and active_spec.can_ex(active_state),
            q_ready=(not in_cs) and active_spec.can_ult(active_state),
            swap_ready=self.swap_ready,
            quick_assist_ready=(not in_cs) and (self._quick_assist_rem > 0.0),
            remielle_orbs=0 if in_cs else int(rem.orbs),
            remielle_fuhui_full=rem_fuhui_full,
            remielle_fuhui_ratio=rem_fuhui_ratio,
            remielle_flying_verified=rem_flying_verified,
            verina_wind_ready=(not in_cs) and (ver.wind_hua >= 90.0),
            jane_salchow_ready=(not in_cs) and (self._active_agent == "jane") and jane.salchow_ready,
            jane_passion_active=(not in_cs) and (self._active_agent == "jane") and (jane.passion_rem > 0.0),
            remielle_ult_ready=(not in_cs) and (rem.decibel >= rem.max_decibel),
            jane_ult_ready=(not in_cs) and (jane.decibel >= jane.max_decibel),
            verina_ult_ready=(not in_cs) and (ver.decibel >= ver.max_decibel),
            boss_barrier_active=(not in_cs) and self._boss_state.barrier_active,
            boss_daze_ratio=0.0 if in_cs else float(np.clip(self._boss_state.daze, 0.0, 1.0)),
            boss_stunned=self._boss_state.stunned,
            chain_qte_active=self._boss_state.chain_qte_active,
            time_remaining=float(self._boss_state.time_remaining),
            time_on_agent=float(self._time_on_agent),
            vortex_age=float(self._vortex_age),
            time_since_flight=float(self._time_since_flight),
            time_since_yellow_parry=float(self._time_since_yellow_parry),
            barrier_elapsed=float(self._boss_state.barrier_elapsed) if self._boss_state.barrier_active else 0.0,
            remielle_blocked_cd=float(self._remielle_blocked_cd),
        )

    def action_mask(self) -> np.ndarray:
        """Return boolean mask of shape ``(10,)`` over valid discrete actions."""
        mask = np.zeros(NUM_ACTIONS, dtype=bool)
        if self._boss_state.chain_qte_active:
            mask[Action.CHAIN_ACCEPT] = True
            mask[Action.CHAIN_CANCEL] = True
            return mask

        mask[Action.BASIC] = True
        if self.in_cutscene or self._action_lock_rem > 0.0:
            return mask

        active_state = self._agent_states[self._active_agent]
        active_spec = self.agents[self._active_agent]
        swap_ok = self.swap_ready

        mask[Action.EX] = active_spec.can_ex(active_state)
        mask[Action.HEAVY] = active_spec.can_heavy(active_state)
        mask[Action.REMIELLE_FLY] = active_spec.can_fly(active_state, swap_ok)
        mask[Action.ULT] = active_spec.can_ult(active_state)

        if swap_ok:
            for act in SWITCH_ACTION_TO_AGENT:
                target = self._switch_target_for_action(act)
                if target is not None and target != self._active_agent:
                    mask[act] = True

        return mask

    def _switch_active(self, target: AgentId) -> None:
        if target == self._active_agent:
            return
        old = self._active_agent
        if self._slot2_agent == target:
            self._slot2_agent = old
        elif self._slot3_agent == target:
            self._slot3_agent = old
        self._active_agent = target
        self._time_on_agent = 0.0
        if target == "remielle" and "remielle" in self._agent_states:
            self._agent_states["remielle"].heavy_in_cycle = 0

    def _add_decibels(self, source_agent: AgentId, self_gain: float, ally_gain: float) -> None:
        for aid, st in self._agent_states.items():
            gain = self_gain if aid == source_agent else ally_gain
            if gain > 0.0:
                st.decibel = min(st.max_decibel, st.decibel + gain)

    def _apply_energy_allies(self, gain: float) -> None:
        if gain <= 0.0:
            return
        for st in self._agent_states.values():
            st.energy = min(st.max_energy, st.energy + gain)

    def _resolve_agent_skill(
        self,
        agent_id: AgentId,
        skill_name: str,
        ctx: SquadContext,
        *,
        extra_mv_mult: float = 1.0,
        extra_dmg_bonus: float = 0.0,
        extra_daze_mult: float = 1.0,
        extra_anom_mult: float = 1.0,
    ) -> bool:
        """Route a skill hit through Lv.60 mechanics & ModularBossSpec; returns True if resolved."""
        if not isinstance(self.boss, ModularBossSpec):
            return False
        spec = self.agents[agent_id]
        skills = getattr(spec, "skills", None)
        if not skills or skill_name not in skills:
            return False

        skill = skills[skill_name]
        state = self._agent_states[agent_id]
        stats = (
            spec.effective_stats(state, ctx)
            if hasattr(spec, "effective_stats")
            else getattr(spec, "stats")
        )
        hit = self.boss.apply_skill_hit(
            self._boss_state,
            stats,
            skill,
            ctx,
            extra_mv_mult=extra_mv_mult,
            extra_dmg_bonus=extra_dmg_bonus,
            extra_daze_mult=extra_daze_mult,
            extra_anom_mult=extra_anom_mult,
        )

        if hit.barrier_broken:
            self._stats["barrier_breaks"] += 1

        ar = hit.anomaly_result
        if ar.anomaly_procced:
            elem = ar.anomaly_element or skill.element
            self._stats["anomaly_procs_by_element"][elem] += 1
            if elem == "physical":
                self._stats["assaults"] += 1
                if agent_id != "remielle" and "remielle" in self._agent_states:
                    rem = self._agent_states["remielle"]
                    if rem.flight_rem <= 0.0:
                        rem.fuhui = min(
                            rem.max_fuhui,
                            rem.fuhui + RemielleM6Spec.FUHUI_ASSAULT_BONUS * self._dr_gain,
                        )
            if ar.disorder_procced:
                self._stats["disorders"] += 1
                if "jane" in self._agent_states:
                    jane = self._agent_states["jane"]
                    jane.niyong_buff_rem = JaneDoeSpec.NIYONG_DURATION
                    if jane.orb_grant_icd_rem <= 0.0:
                        jane.orb_grant_icd_rem = JaneDoeSpec.ORB_GRANT_ICD
                        if "remielle" in self._agent_states:
                            rem = self._agent_states["remielle"]
                            rem.orbs = min(3, rem.orbs + 1)

        if hit.decibel_bonus > 0.0:
            self._add_decibels(
                agent_id,
                hit.decibel_bonus,
                hit.decibel_bonus * DECIBEL_OFFFIELD_SHARE,
            )
        return True

    def _pick_parry_target(self) -> AgentId:
        rem = self._agent_state_or_dummy("remielle")
        if self._slot2_agent != "remielle" or rem.flight_block_rem <= 0.0:
            return self._slot2_agent
        return self._slot3_agent

    def _pick_chain_target(self) -> AgentId:
        rem = self._agent_state_or_dummy("remielle")
        for aid in self._agent_order:
            if aid == self._active_agent:
                continue
            if aid == "remielle" and rem.flight_block_rem > 0.0:
                continue
            if self._chains_used_in_stun.get(aid, 0) < 2:
                return aid
        return self._slot2_agent

    def _handle_reflex_flash(self, tick_res: BossTickResult, in_barrier_burst: bool) -> None:
        sig = tick_res.flash_signal
        if sig == "none":
            return
        if self.in_cutscene:
            self._stats["missed_parries_in_cutscene"] += 1
            return

        if sig in ("yellow", "yellow_x"):
            assist_cost = max(0, int(tick_res.assist_cost))
            if self._assist_points < assist_cost:
                # Degrade Yellow / Yellow-X Flash to Red Flash when Assist Points are depleted
                self._stats["degraded_parries"] += 1
                sig = "red"
            else:
                self._assist_points -= assist_cost
                self._pending_flight_rem = 0.0
                self._flight_iframes_vs_red = False
                self._action_lock_rem = 0.0
                self._time_since_yellow_parry = 0.0

                target = self._pick_parry_target()
                self._switch_active(target)
                self._stats["parries"] += 1
                if sig == "yellow_x":
                    self._stats["x_parries"] += 1
                    self._stats["basic_hits"] += 5
                else:
                    self._stats["basic_hits"] += 2

                ctx = self._squad_context()
                _, _, _, decib, broken = self.boss.handle_parry(
                    self._boss_state, sig, in_barrier_burst, ctx
                )
                if broken:
                    self._stats["barrier_breaks"] += 1
                if decib > 0.0:
                    self._add_decibels(
                        target,
                        decib * self._dr_gain,
                        decib * DECIBEL_OFFFIELD_SHARE * self._dr_gain,
                    )

                # Execute incoming agent's Heavy Assist Followup (`支援突擊`)
                self._stats["assist_followups"] += 1
                self._resolve_agent_skill(target, "assist_followup", self._squad_context())
                self._action_lock_rem = 0.24 * self._dr_anim
                return

        # Red Flash (or degraded Yellow Flash) -> Perfect Dodge + Dodge Counter
        if self._pending_flight_rem > 0.0 and self._flight_iframes_vs_red:
            return
        if self._dodge_charges <= 0:
            return

        self._dodge_charges -= 1
        self._stats["dodges"] += 1
        self._stats["dodge_counters"] += 1
        self._stats["basic_hits"] += 2
        ctx = self._squad_context()
        _, _, _, decib, broken = self.boss.handle_parry(self._boss_state, "red", False, ctx)
        if broken:
            self._stats["barrier_breaks"] += 1
        if not self._resolve_agent_skill(self._active_agent, "dodge_counter", ctx) and decib > 0.0:
            self._add_decibels(self._active_agent, decib, decib * DECIBEL_OFFFIELD_SHARE)
        self._add_decibels(
            self._active_agent,
            DECIBEL_DODGE_COUNTER * self._dr_gain,
            DECIBEL_DODGE_COUNTER * DECIBEL_OFFFIELD_SHARE * self._dr_gain,
        )
        self._action_lock_rem = max(self._action_lock_rem, 0.22 * self._dr_anim)

    def _execute_chain_action(self, action: Action) -> None:
        if action == Action.CHAIN_ACCEPT:
            self._stats["chains"] += 1
            self._assist_points = min(MAX_ASSIST_POINTS, self._assist_points + ASSIST_REFILL_CHAIN)
            self._boss_state.chain_qte_active = False
            self._boss_state.chain_qtes_remaining = max(0, self._boss_state.chain_qtes_remaining - 1)
            self._boss_state.chain_qte_cooldown = 0.0
            self._pending_chain_followup = self._boss_state.chain_qtes_remaining > 0

            target = self._pick_chain_target()
            self._chains_used_in_stun[target] += 1
            self._switch_active(target)
            ctx = self._squad_context()

            if target == "remielle":
                rem_st = self._agent_states["remielle"]
                rem_st.orbs = min(3, rem_st.orbs + 1)
                chain_dmg = 225.0
                decib_self = 140.0
                self._boss_state.stun_rem = min(
                    self.boss.STUN_DURATION + 1.0, self._boss_state.stun_rem + 1.0
                )
                self._cutscene_rem = 0.9 * self._dr_anim
                self._action_lock_rem = 1.9 * self._dr_anim
            elif target == "jane":
                chain_dmg = 115.0
                decib_self = 95.0
                self._cutscene_rem = 0.3 * self._dr_anim
                self._action_lock_rem = 2.6 * self._dr_anim
            else:
                chain_dmg = 70.0
                decib_self = 85.0
                self._cutscene_rem = 0.3 * self._dr_anim
                self._action_lock_rem = 2.8 * self._dr_anim

            if not self._resolve_agent_skill(target, "chain_attack", ctx):
                _, _, broken = self.boss.apply_damage(
                    self._boss_state, chain_dmg * self._dr_dmg, 0.0, 120.0, ctx
                )
                if broken:
                    self._stats["barrier_breaks"] += 1
            self._add_decibels(
                target,
                (decib_self + DECIBEL_CHAIN) * self._dr_gain,
                (55.0 + DECIBEL_CHAIN * DECIBEL_OFFFIELD_SHARE) * self._dr_gain,
            )
        else:
            self._stats["chain_cancels"] += 1
            self._boss_state.chain_qte_active = False
            self._boss_state.chain_qtes_remaining = max(0, self._boss_state.chain_qtes_remaining - 1)
            self._boss_state.chain_qte_cooldown = 1.8
            self._pending_chain_followup = False
            self._action_lock_rem = 0.25 * self._dr_anim

    def _execute_combat_action(self, action: Action) -> None:
        if action in SWITCH_ACTION_TO_AGENT:
            target = self._switch_target_for_action(action)
            if target is not None and target != self._active_agent and self.swap_ready:
                rem = self._agent_state_or_dummy("remielle")
                self._stats["switches"] += 1
                if target == "remielle" and rem.flight_block_rem > 0.0:
                    self._stats["remielle_blocked_swaps"] += 1
                    self._remielle_blocked_cd = 4.0
                    self._action_lock_rem = 0.12
                    return
                self._switch_active(target)
                if self._quick_assist_rem > 0.0:
                    self._stats["quick_assists"] += 1
                    self._quick_assist_rem = 0.0
                    ctx = self._squad_context()
                    if not self._resolve_agent_skill(target, "quick_assist", ctx):
                        _, _, broken = self.boss.apply_damage(
                            self._boss_state, 26.0 * self._dr_dmg, 0.008, 25.0, ctx
                        )
                        if broken:
                            self._stats["barrier_breaks"] += 1
                    self._add_decibels(
                        target,
                        DECIBEL_QUICK_ASSIST * self._dr_gain,
                        DECIBEL_QUICK_ASSIST * DECIBEL_OFFFIELD_SHARE * self._dr_gain,
                    )
                self._action_lock_rem = 0.18
            return

        spec = self.agents[self._active_agent]
        state = self._agent_states[self._active_agent]

        if action == Action.EX and not spec.can_ex(state):
            action = Action.BASIC
        elif action == Action.HEAVY and not spec.can_heavy(state):
            action = Action.BASIC
        elif action == Action.REMIELLE_FLY and not spec.can_fly(state, self.swap_ready):
            action = Action.BASIC
        elif action == Action.ULT and not spec.can_ult(state):
            action = Action.BASIC

        ctx = self._squad_context()
        out = spec.execute_action(action, state, ctx, self._rng)

        if action == Action.BASIC:
            self._stats["basic_hits"] += 1
        elif action == Action.EX:
            self._stats["ex_casts"][self._active_agent] += 1
            if self._active_agent == "verina":
                self._vortex_age = 0.0
        elif action == Action.HEAVY:
            if self._active_agent not in self._stats["heavy_casts"]:
                self._stats["heavy_casts"][self._active_agent] = 0
            self._stats["heavy_casts"][self._active_agent] += 1
        elif action == Action.REMIELLE_FLY:
            self._stats["remielle_flights"] += 1
            self._pending_flight_rem = out.lock_sec
            self._flight_iframes_vs_red = out.iframes_vs_red
        elif action == Action.ULT:
            self._stats["ults_cast"][self._active_agent] += 1
            self._assist_points = min(MAX_ASSIST_POINTS, self._assist_points + ASSIST_REFILL_ULT)
            if self._active_agent == "verina":
                self._vortex_age = 0.0

        resolved = False
        if out.skill_name:
            resolved = self._resolve_agent_skill(
                self._active_agent,
                out.skill_name,
                ctx,
                extra_mv_mult=out.extra_mv_mult,
                extra_dmg_bonus=out.extra_dmg_bonus,
                extra_daze_mult=out.extra_daze_mult,
                extra_anom_mult=out.extra_anom_mult,
            )

        if not resolved:
            _, _, broken = self.boss.apply_damage(
                self._boss_state, out.damage_score, out.daze, out.barrier_shred, ctx
            )
            if broken:
                self._stats["barrier_breaks"] += 1
            if out.assault_procced:
                self._stats["assaults"] += 1
                if self._active_agent != "remielle" and "remielle" in self._agent_states:
                    rem = self._agent_states["remielle"]
                    if rem.flight_rem <= 0.0:
                        rem.fuhui = min(
                            rem.max_fuhui,
                            rem.fuhui + RemielleM6Spec.FUHUI_ASSAULT_BONUS * self._dr_gain,
                        )
            if out.disorder_procced:
                self._stats["disorders"] += 1
            if out.grants_remielle_orb and "remielle" in self._agent_states:
                rem = self._agent_states["remielle"]
                rem.orbs = min(3, rem.orbs + 1)

        self._add_decibels(self._active_agent, out.decibel_self, out.decibel_allies)
        self._apply_energy_allies(out.energy_allies)

        self._action_lock_rem = max(self._action_lock_rem, out.lock_sec)
        if out.cutscene_sec > 0.0:
            self._cutscene_rem = max(self._cutscene_rem, out.cutscene_sec)
        if out.triggers_quick_assist:
            self._quick_assist_rem = 3.5

        if hasattr(self.boss, "maybe_trigger_second_chain"):
            self.boss.maybe_trigger_second_chain(self._boss_state)

    def step(self, action: int) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        """Advance simulation by one 10 Hz tick (`dt = 0.1s`)."""
        act = Action(int(action))
        self._stats["ticks"] += 1
        self._stats["agent_ticks"][self._active_agent] += 1

        prev_total_score = self._boss_state.damage_score + self._boss_state.op_score

        cur_state = self._agent_states[self._active_agent]
        if (
            (not self.in_cutscene)
            and (self._action_lock_rem <= 0.0)
            and (not self._boss_state.chain_qte_active)
            and self.agents[self._active_agent].can_ult(cur_state)
            and act != Action.ULT
            and (
                self._time_since_yellow_parry < 3.5
                or (self._boss_state.barrier_active and self._boss_state.barrier_elapsed < 10.5)
            )
        ):
            self._stats["ults_deferred_barrier"] += 1

        # 1. Process agent action
        if self._boss_state.chain_qte_active:
            if act not in (Action.CHAIN_ACCEPT, Action.CHAIN_CANCEL):
                act = Action.CHAIN_CANCEL
            self._execute_chain_action(act)
        elif not self.in_cutscene and self._action_lock_rem <= 0.0:
            self._execute_combat_action(act)

        # 2. Advance timers and passive agent ticks
        in_cs = self.in_cutscene
        if in_cs:
            self._stats["cutscene_ticks"] += 1
        else:
            self._time_on_agent += self.DT
            self._vortex_age += self.DT
            self._time_since_flight += self.DT
            self._time_since_yellow_parry += self.DT

            # Dodge charge recharge
            if self._dodge_charges < MAX_DODGE_CHARGES:
                self._dodge_recharge_timer += self.DT
                if self._dodge_recharge_timer >= DODGE_RECHARGE_SEC:
                    self._dodge_recharge_timer -= DODGE_RECHARGE_SEC
                    self._dodge_charges = min(MAX_DODGE_CHARGES, self._dodge_charges + 1)
            else:
                self._dodge_recharge_timer = 0.0

        if self._remielle_blocked_cd > 0.0:
            self._remielle_blocked_cd = max(0.0, self._remielle_blocked_cd - self.DT)
        if self._quick_assist_rem > 0.0 and not in_cs:
            self._quick_assist_rem = max(0.0, self._quick_assist_rem - self.DT)

        if self._cutscene_rem > 0.0:
            self._cutscene_rem = max(0.0, self._cutscene_rem - self.DT)
        if self._action_lock_rem > 0.0:
            self._action_lock_rem = max(0.0, self._action_lock_rem - self.DT)
            if self._action_lock_rem <= 0.0 and self._pending_chain_followup:
                self._pending_chain_followup = False
                if hasattr(self.boss, "maybe_trigger_second_chain"):
                    self.boss.maybe_trigger_second_chain(self._boss_state)

        # Complete Remielle `曙色頌·轉輝` flight windup if it wasn't interrupted
        if self._pending_flight_rem > 0.0:
            self._pending_flight_rem = max(0.0, self._pending_flight_rem - self.DT)
            if self._pending_flight_rem <= 0.0:
                self._flight_iframes_vs_red = False
                rem_spec = self.agents["remielle"]
                rem_state = self._agent_states["remielle"]
                if isinstance(rem_spec, RemielleM6Spec):
                    rem_spec.complete_flight(rem_state)
                self._time_since_flight = 0.0
                next_ally = self._slot2_agent if self._slot2_agent != "remielle" else self._slot3_agent
                self._switch_active(next_ally)
                self._stats["switches"] += 1
                self._stats["quick_assists"] += 1
                self._resolve_agent_skill(next_ally, "quick_assist", self._squad_context())
                self._action_lock_rem = max(self._action_lock_rem, 0.18)

        # Passive ticks for all agents & Anomaly DoTs (paused during Ult/Chain cutscenes)
        if not in_cs:
            ctx = self._squad_context()
            if isinstance(self.boss, ModularBossSpec):
                self.boss.tick_anomaly(self.DT, self._boss_state, in_cs, ctx)

            for aid, spec in self.agents.items():
                tick_out = spec.tick(
                    self.DT,
                    is_active=(aid == self._active_agent),
                    state=self._agent_states[aid],
                    ctx=ctx,
                    rng=self._rng,
                )
                resolved_tick = False
                if tick_out.skill_name:
                    resolved_tick = self._resolve_agent_skill(
                        aid,
                        tick_out.skill_name,
                        ctx,
                        extra_mv_mult=tick_out.extra_mv_mult,
                        extra_dmg_bonus=tick_out.extra_dmg_bonus,
                        extra_daze_mult=tick_out.extra_daze_mult,
                        extra_anom_mult=tick_out.extra_anom_mult,
                    )
                if not resolved_tick and (
                    tick_out.damage_score > 0.0 or tick_out.daze > 0.0 or tick_out.barrier_shred > 0.0
                ):
                    _, _, broken = self.boss.apply_damage(
                        self._boss_state,
                        tick_out.damage_score,
                        tick_out.daze,
                        tick_out.barrier_shred,
                        ctx,
                    )
                    if broken:
                        self._stats["barrier_breaks"] += 1
                    if tick_out.assault_procced:
                        self._stats["assaults"] += 1
                    if tick_out.disorder_procced:
                        self._stats["disorders"] += 1
                    if tick_out.grants_remielle_orb and "remielle" in self._agent_states:
                        rem = self._agent_states["remielle"]
                        rem.orbs = min(3, rem.orbs + 1)

                if tick_out.decibel_self > 0.0 or tick_out.decibel_allies > 0.0:
                    self._add_decibels(aid, tick_out.decibel_self, tick_out.decibel_allies)

        # 3. Advance Boss & shared Reflex Layer
        was_burst = self._boss_state.barrier_active and (self._boss_state.barrier_burst_stage > 0)
        boss_tick = self.boss.step(
            self.DT,
            self._boss_state,
            in_cutscene=in_cs,
            rng=self._rng,
            dr_timing=self._dr_timing,
        )
        self._handle_reflex_flash(boss_tick, in_barrier_burst=was_burst)

        if self._boss_state.stunned and not self._was_stunned_prev:
            self._chains_used_in_stun = {aid: 0 for aid in self.agents}
        self._was_stunned_prev = self._boss_state.stunned

        # 4. Compute reward and outputs
        new_total_score = self._boss_state.damage_score + self._boss_state.op_score
        reward = float((new_total_score - prev_total_score) / 1000.0)
        terminated = self._boss_state.time_remaining <= 0.0
        truncated = (not terminated) and (self._stats["ticks"] >= 2600)

        view = self.get_state_view()
        self._last_obs_state = view
        return view.to_obs(), reward, terminated, truncated, self._build_info()

    def _build_info(self) -> dict[str, Any]:
        dmg = float(self._boss_state.damage_score)
        op = float(self._boss_state.op_score)
        self._stats["assist_points_end"] = int(self._assist_points)
        self._stats["raw_damage_total"] = round(float(self._boss_state.raw_damage), 1)
        self._stats["impairments"] = int(self._boss_state.impairments)
        info: dict[str, Any] = {
            "total_score": round(dmg + op, 2),
            "damage_score": round(dmg, 2),
            "op_score": round(op, 2),
            "time_remaining": round(float(self._boss_state.time_remaining), 2),
        }
        info.update(self._stats)
        return info
