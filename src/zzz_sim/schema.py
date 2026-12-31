"""Core schemas, Sim-to-Real observation view, and pluggable Agent/Boss protocols."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import TYPE_CHECKING, Any, Literal, Mapping, Protocol, runtime_checkable

import numpy as np

if TYPE_CHECKING:
    from zzz_combat.hud_sensors import HudReading

AgentId = Literal["remielle", "verina", "jane"]

AGENT_ORDER: tuple[AgentId, ...] = ("remielle", "jane", "verina")
OBS_DIM: int = 28
NUM_ACTIONS: int = 10


class Action(IntEnum):
    """High-level discrete combat actions (10 total)."""

    BASIC = 0
    EX = 1
    HEAVY = 2
    REMIELLE_FLY = 3
    ULT = 4
    SWITCH_REMIELLE = 5
    SWITCH_JANE = 6
    SWITCH_VERINA = 7
    CHAIN_ACCEPT = 8
    CHAIN_CANCEL = 9


SWITCH_ACTION_TO_AGENT: dict[Action, AgentId] = {
    Action.SWITCH_REMIELLE: "remielle",
    Action.SWITCH_JANE: "jane",
    Action.SWITCH_VERINA: "verina",
}

AGENT_TO_SWITCH_ACTION: dict[AgentId, Action] = {
    agent: act for act, agent in SWITCH_ACTION_TO_AGENT.items()
}


@dataclass(frozen=True)
class SimStateView:
    """Observation-only state view with exact Sim-to-Real parity to ``HudReading`` + local timers.

    Contains NO privileged/oracle simulator fields (no hidden HP, ICD, RNG, or enemy intent timers).
    """

    active_agent: AgentId
    ex_ready: bool
    q_ready: bool
    swap_ready: bool
    quick_assist_ready: bool
    remielle_orbs: int
    remielle_fuhui_full: bool
    remielle_fuhui_ratio: float
    remielle_flying_verified: bool
    verina_wind_ready: bool
    jane_salchow_ready: bool
    jane_passion_active: bool
    remielle_ult_ready: bool
    jane_ult_ready: bool
    verina_ult_ready: bool
    boss_barrier_active: bool
    boss_daze_ratio: float
    boss_stunned: bool
    chain_qte_active: bool
    # Local script timers (available both in sim and in real controller scripts)
    time_remaining: float
    time_on_agent: float
    vortex_age: float
    time_since_flight: float
    time_since_yellow_parry: float
    barrier_elapsed: float
    remielle_blocked_cd: float

    def to_obs(self) -> np.ndarray:
        """Encode view into a 28-element float32 vector normalized to ``[0.0, 1.0]``."""
        obs = np.zeros(OBS_DIM, dtype=np.float32)
        obs[0] = 1.0 if self.active_agent == "remielle" else 0.0
        obs[1] = 1.0 if self.active_agent == "jane" else 0.0
        obs[2] = 1.0 if self.active_agent == "verina" else 0.0
        obs[3] = 1.0 if self.ex_ready else 0.0
        obs[4] = 1.0 if self.q_ready else 0.0
        obs[5] = 1.0 if self.swap_ready else 0.0
        obs[6] = 1.0 if self.quick_assist_ready else 0.0
        obs[7] = float(np.clip(self.remielle_orbs / 3.0, 0.0, 1.0))
        obs[8] = 1.0 if self.remielle_fuhui_full else 0.0
        obs[9] = float(np.clip(self.remielle_fuhui_ratio, 0.0, 1.0))
        obs[10] = 1.0 if self.remielle_flying_verified else 0.0
        obs[11] = 1.0 if self.verina_wind_ready else 0.0
        obs[12] = 1.0 if self.jane_salchow_ready else 0.0
        obs[13] = 1.0 if self.jane_passion_active else 0.0
        obs[14] = 1.0 if self.remielle_ult_ready else 0.0
        obs[15] = 1.0 if self.jane_ult_ready else 0.0
        obs[16] = 1.0 if self.verina_ult_ready else 0.0
        obs[17] = 1.0 if self.boss_barrier_active else 0.0
        obs[18] = float(np.clip(self.boss_daze_ratio, 0.0, 1.0))
        obs[19] = 1.0 if self.boss_stunned else 0.0
        obs[20] = 1.0 if self.chain_qte_active else 0.0
        obs[21] = float(np.clip(self.time_remaining / 180.0, 0.0, 1.0))
        obs[22] = float(np.clip(self.time_on_agent / 30.0, 0.0, 1.0))
        obs[23] = float(np.clip(self.vortex_age / 30.0, 0.0, 1.0))
        obs[24] = float(np.clip(self.time_since_flight / 30.0, 0.0, 1.0))
        obs[25] = float(np.clip(self.time_since_yellow_parry / 15.0, 0.0, 1.0))
        obs[26] = float(np.clip(self.barrier_elapsed / 30.0, 0.0, 1.0))
        obs[27] = float(np.clip(self.remielle_blocked_cd / 10.0, 0.0, 1.0))
        return obs

    @classmethod
    def from_hud_reading(
        cls,
        hud: HudReading,
        timers: Mapping[str, Any] | None = None,
        *,
        assume_swap_ready: bool = False,
    ) -> SimStateView:
        """Build a ``SimStateView`` directly from real ``HudReading`` and local script timers.

        Real ``hud_sensors.py`` reports ``remielle_fuhui_ratio`` as raw magenta pixel density
        (~0.41 when full, ~0.19 mid-flight), whereas ``ZZZCombatEnv`` uses normalized 0.0..1.0 fill.
        """
        t = timers or {}
        norm_fuhui = (
            1.0
            if hud.remielle_fuhui_full
            else float(np.clip(hud.remielle_fuhui_ratio / 0.42, 0.0, 0.96))
        )
        return cls(
            active_agent=hud.active_agent,
            ex_ready=bool(hud.ex_ready),
            q_ready=bool(hud.q_ready),
            swap_ready=True if assume_swap_ready else bool(hud.swap_ready),
            quick_assist_ready=bool(hud.quick_assist_ready),
            remielle_orbs=int(max(0, min(3, hud.remielle_orbs))),
            remielle_fuhui_full=bool(hud.remielle_fuhui_full),
            remielle_fuhui_ratio=norm_fuhui,
            remielle_flying_verified=bool(hud.remielle_flying_verified),
            verina_wind_ready=bool(hud.verina_wind_ready),
            jane_salchow_ready=bool(hud.jane_salchow_ready),
            jane_passion_active=bool(hud.jane_passion_active),
            remielle_ult_ready=bool(hud.remielle_ult_ready),
            jane_ult_ready=bool(hud.jane_ult_ready),
            verina_ult_ready=bool(hud.verina_ult_ready),
            boss_barrier_active=bool(hud.boss_barrier_active),
            boss_daze_ratio=float(np.clip(hud.boss_daze_ratio, 0.0, 1.0)),
            boss_stunned=bool(t.get("boss_stunned", False)),
            chain_qte_active=bool(t.get("chain_qte_active", False)),
            time_remaining=float(t.get("time_remaining", 180.0)),
            time_on_agent=float(t.get("time_on_agent", 0.0)),
            vortex_age=float(t.get("vortex_age", 99.0)),
            time_since_flight=float(t.get("time_since_flight", 99.0)),
            time_since_yellow_parry=float(t.get("time_since_yellow_parry", 99.0)),
            barrier_elapsed=float(t.get("barrier_elapsed", 0.0)),
            remielle_blocked_cd=float(t.get("remielle_blocked_cd", 0.0)),
        )


def compute_action_mask(view: SimStateView) -> np.ndarray:
    """Compute a valid action mask strictly from ``SimStateView`` (Sim-to-Real parity)."""
    mask = np.zeros(NUM_ACTIONS, dtype=bool)
    if view.chain_qte_active:
        mask[Action.CHAIN_ACCEPT] = True
        mask[Action.CHAIN_CANCEL] = True
        return mask

    mask[Action.BASIC] = True
    if not view.swap_ready:
        return mask

    mask[Action.EX] = bool(view.ex_ready) or (
        view.active_agent == "verina" and bool(view.verina_wind_ready)
    )
    if view.active_agent == "remielle":
        mask[Action.HEAVY] = view.remielle_orbs >= 1
        mask[Action.REMIELLE_FLY] = bool(view.remielle_fuhui_full)
    elif view.active_agent == "jane":
        mask[Action.HEAVY] = bool(view.jane_salchow_ready)
    mask[Action.ULT] = bool(view.q_ready)

    for act, target in SWITCH_ACTION_TO_AGENT.items():
        if target != view.active_agent:
            mask[act] = True

    return mask


@dataclass
class AgentState:
    """Mutable per-agent simulator state."""

    agent_id: AgentId
    energy: float = 60.0
    max_energy: float = 120.0
    decibel: float = 0.0
    max_decibel: float = 3000.0
    # Remielle fields
    orbs: int = 0
    fuhui: float = 0.0
    max_fuhui: float = 120.0
    m4_refund_armed: bool = False
    flight_rem: float = 0.0
    flight_block_rem: float = 0.0
    heavy_in_cycle: int = 0
    # Jane fields
    passion_rem: float = 0.0
    salchow_ready: bool = False
    physical_anomaly: float = 0.0
    niyong_buff_rem: float = 0.0
    orb_grant_icd_rem: float = 0.0
    # Verina fields
    wind_hua: float = 0.0
    max_wind_hua: float = 120.0
    vortex_rem: float = 0.0


@dataclass
class SquadContext:
    """Shared squad-level buffs and anomaly/trigger state visible to agent specs."""

    active_agent: AgentId
    agents: dict[AgentId, AgentState]
    boss_stunned: bool = False
    boss_barrier_active: bool = False
    vortex_active: bool = False
    remielle_flight_active: bool = False
    jane_niyong_active: bool = False
    quick_assist_ready: bool = False
    # Domain randomization multipliers
    dr_anim: float = 1.0
    dr_gain: float = 1.0
    dr_dmg: float = 1.0
    time_on_agent: float = 0.0


@dataclass
class ActionOutcome:
    """Result emitted by an agent spec when initiating or finishing an action."""

    damage_score: float = 0.0
    daze: float = 0.0
    barrier_shred: float = 0.0
    decibel_self: float = 0.0
    decibel_allies: float = 0.0
    energy_allies: float = 0.0
    lock_sec: float = 0.0
    cutscene_sec: float = 0.0
    iframes_vs_red: bool = False
    triggers_quick_assist: bool = False
    auto_switch_to_ally: bool = False
    assault_procced: bool = False
    disorder_procced: bool = False
    grants_remielle_orb: bool = False
    # Optional mechanics v2 metadata (None / default for legacy specs)
    skill_name: str | None = None
    extra_mv_mult: float = 1.0
    extra_dmg_bonus: float = 0.0
    extra_daze_mult: float = 1.0
    extra_anom_mult: float = 1.0
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class TickOutcome:
    """Continuous passive damage/daze/resource tick produced by an agent each dt."""

    damage_score: float = 0.0
    daze: float = 0.0
    barrier_shred: float = 0.0
    decibel_self: float = 0.0
    decibel_allies: float = 0.0
    assault_procced: bool = False
    disorder_procced: bool = False
    grants_remielle_orb: bool = False
    skill_name: str | None = None
    extra_mv_mult: float = 1.0
    extra_dmg_bonus: float = 0.0
    extra_daze_mult: float = 1.0
    extra_anom_mult: float = 1.0


@dataclass
class BossState:
    """Mutable boss encounter state."""

    time_remaining: float = 180.0
    fight_elapsed: float = 0.0
    damage_score: float = 0.0
    op_score: float = 0.0
    daze: float = 0.0
    stunned: bool = False
    stun_rem: float = 0.0
    barrier_active: bool = False
    barrier_hp: float = 0.0
    barrier_max_hp: float = 1000.0
    barrier_elapsed: float = 0.0
    barriers_triggered: int = 0
    spawn_invuln_rem: float = 0.0
    next_barrier_at: float = 34.0
    second_barrier_at: float = 112.0
    barrier_burst_stage: int = 0  # 0=none/done, 1=wait Y1, 2=wait Y2, 3=wait YX
    barrier_burst_timer: float = 0.0
    chain_qte_active: bool = False
    chain_qtes_remaining: int = 0
    chain_qte_cooldown: float = 0.0
    next_flash_timer: float = 7.5
    last_flash_kind: str = "none"
    # Universal mechanics v2 telemetry fields
    raw_damage: float = 0.0
    impairments: int = 0
    aura_stacks: int = 0
    is_invuln: bool = False


@dataclass
class BossTickResult:
    """Events generated by the boss over one dt step."""

    flash_signal: Literal["none", "red", "yellow", "yellow_x"] = "none"
    barrier_broken: bool = False
    stun_started: bool = False
    stun_ended: bool = False
    chain_qte_popped: bool = False
    op_score_gained: float = 0.0
    daze_gained: float = 0.0
    assist_cost: int = 1
    from_parry_string: bool = False
    impairment_triggered: bool = False


@runtime_checkable
class AgentSpec(Protocol):
    """Protocol for pluggable character combat modules."""

    agent_id: AgentId
    display_name: str

    def initial_state(self, rng: np.random.Generator, dr_gain: float = 1.0) -> AgentState:
        """Create initial combat resource state for this agent."""
        ...

    def can_ex(self, state: AgentState) -> bool:
        """Return True if EX action is currently usable."""
        ...

    def can_heavy(self, state: AgentState) -> bool:
        """Return True if Heavy action is currently usable."""
        ...

    def can_fly(self, state: AgentState, swap_ready: bool) -> bool:
        """Return True if special flight entry action is usable."""
        ...

    def can_ult(self, state: AgentState) -> bool:
        """Return True if Ultimate (3000 decibels) is usable."""
        ...

    def execute_action(
        self,
        action: Action,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> ActionOutcome:
        """Execute a valid on-field action and mutate ``state``."""
        ...

    def tick(
        self,
        dt: float,
        is_active: bool,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> TickOutcome:
        """Advance passive regeneration, buffs, and off-field effects by ``dt``."""
        ...


@runtime_checkable
class BossSpec(Protocol):
    """Protocol for pluggable Deadly Assault boss modules."""

    boss_id: str
    display_name: str
    fight_duration: float
    op_score_cap: float

    def initial_state(
        self,
        rng: np.random.Generator,
        domain_randomization: bool = True,
    ) -> BossState:
        """Create initial boss encounter state."""
        ...

    def damage_multiplier(self, state: BossState, ctx: SquadContext) -> float:
        """Return combined active damage multiplier from boss state & squad buffs."""
        ...

    def apply_damage(
        self,
        state: BossState,
        base_damage_score: float,
        daze: float,
        barrier_shred: float,
        ctx: SquadContext,
    ) -> tuple[float, float, bool]:
        """Apply damage, daze, and barrier shred; returns (dmg_gained, op_gained, barrier_broken)."""
        ...

    def handle_parry(
        self,
        state: BossState,
        flash_kind: Literal["red", "yellow", "yellow_x"],
        in_barrier_burst: bool,
        ctx: SquadContext,
    ) -> tuple[float, float, float, float, bool]:
        """Handle reflex parry/dodge; returns (dmg_gained, op_gained, daze_gained, decibel_gain, barrier_broken)."""
        ...

    def step(
        self,
        dt: float,
        state: BossState,
        in_cutscene: bool,
        rng: np.random.Generator,
        dr_timing: float = 1.0,
    ) -> BossTickResult:
        """Advance boss clocks, barrier schedule, stun timers, and flash triggers."""
        ...
