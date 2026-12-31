"""YAML configuration loaders and declarative ``DataDrivenAgentSpec`` for ``zzz_sim``."""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Mapping, Sequence

import numpy as np
import yaml

from zzz_sim.agents.jane import JaneDoeSpec
from zzz_sim.agents.remielle import RemielleM6Spec
from zzz_sim.agents.verina import VerinaSpec
from zzz_sim.bosses.modules import (
    BossConfig,
    BossModule,
    ImpairmentCheckModule,
    InvulnTransitionModule,
    MiasmaShieldModule,
    ModularBossSpec,
    MultiParryStringModule,
    SpawnInvulnModule,
    StackAuraModule,
)
from zzz_sim.mechanics import ELEMENTS, AgentStats, Element, ShredKind, SkillProfile
from zzz_sim.schema import (
    Action,
    ActionOutcome,
    AgentId,
    AgentSpec,
    AgentState,
    SquadContext,
    TickOutcome,
)

if TYPE_CHECKING:
    from zzz_sim.env import ZZZCombatEnv

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_input_path(raw_path: str | Path, base_dir: Path | None = None) -> Path:
    """Resolve an input YAML path against absolute, CWD, ``base_dir``, or repo root."""
    p = Path(raw_path)
    if p.is_absolute() or p.exists():
        return p
    if base_dir is not None and (base_dir / p).exists():
        return base_dir / p
    repo_candidate = _REPO_ROOT / p
    if repo_candidate.exists():
        return repo_candidate
    return p


def _resolve_output_path(raw_path: str | Path) -> Path:
    """Resolve an output path against absolute or repo root."""
    p = Path(raw_path)
    if p.is_absolute():
        return p
    return _REPO_ROOT / p


def _load_yaml_dict(path: str | Path) -> tuple[dict[str, Any], Path]:
    resolved = _resolve_input_path(path)
    if not resolved.exists():
        raise FileNotFoundError(f"YAML configuration not found: {resolved}")
    with resolved.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping at top level of {resolved}")
    return data, resolved


def _parse_agent_stats(raw: Mapping[str, Any], defaults: AgentStats | None = None) -> AgentStats:
    base = asdict(defaults) if defaults is not None else {}
    merged = {**base, **dict(raw)}
    if "element" in merged:
        merged["element"] = str(merged["element"])
    float_fields = (
        "atk",
        "crit_rate",
        "crit_dmg",
        "dmg_bonus",
        "pen_ratio",
        "flat_pen",
        "def_shred",
        "res_pen",
        "anomaly_mastery",
        "anomaly_proficiency",
        "impact",
        "energy_regen",
        "energy_gen_rate",
        "anomaly_crit_rate",
        "anomaly_crit_dmg",
    )
    for k in float_fields:
        if k in merged and merged[k] is not None:
            merged[k] = float(merged[k])
    if "anomaly_can_crit" in merged:
        merged["anomaly_can_crit"] = bool(merged["anomaly_can_crit"])
    return AgentStats(**merged)


def _parse_skill_profile(
    skill_key: str,
    raw: Mapping[str, Any],
    default_element: Element,
    defaults: SkillProfile | None = None,
) -> SkillProfile:
    base: dict[str, Any] = (
        asdict(defaults)
        if defaults is not None
        else {
            "name": skill_key,
            "mv": 0.0,
            "daze_mv": 0.0,
            "anomaly_buildup": 0.0,
            "element": default_element,
            "energy_cost": 0.0,
            "energy_gen": 0.0,
            "decibel_gen": 0.0,
            "duration_s": 0.4,
            "cutscene_s": 0.0,
            "is_heavy": False,
            "iframes": False,
            "shred_kind": "basic",
            "triggers_quick_assist": False,
        }
    )
    merged = {**base, **dict(raw)}
    for k in ("mv", "daze_mv", "anomaly_buildup", "energy_cost", "energy_gen", "decibel_gen", "duration_s", "cutscene_s"):
        merged[k] = float(merged[k])
    for k in ("is_heavy", "iframes", "triggers_quick_assist"):
        merged[k] = bool(merged[k])
    merged["name"] = str(merged["name"])
    merged["element"] = str(merged["element"])
    merged["shred_kind"] = str(merged["shred_kind"])
    return SkillProfile(**merged)


class DataDrivenAgentSpec:
    """Generic declarative ``AgentSpec`` constructed purely from YAML stats and skills.

    Enables adding a brand-new playable character to ``ZZZCombatEnv`` with zero Python code.
    """

    def __init__(
        self,
        agent_id: str,
        display_name: str,
        stats: AgentStats,
        skills: Mapping[str, SkillProfile],
        *,
        initial_energy: float = 60.0,
        max_energy: float = 120.0,
        initial_decibel: float = 0.0,
        max_decibel: float = 3000.0,
        offfield_energy_regen: float = 1.0,
        ex_cost: float | None = None,
        heavy_energy_cost: float = 0.0,
        heavy_enabled: bool | None = None,
        ult_enabled: bool | None = None,
    ) -> None:
        self.agent_id: AgentId = agent_id  # type: ignore[assignment]
        self.display_name = str(display_name)
        self.stats = stats
        self.skills: dict[str, SkillProfile] = dict(skills)
        if "basic" not in self.skills:
            raise ValueError(f"DataDrivenAgentSpec {agent_id!r} requires at least a 'basic' skill")

        self.initial_energy = float(initial_energy)
        self.max_energy = float(max_energy)
        self.initial_decibel = float(initial_decibel)
        self.max_decibel = float(max_decibel)
        self.offfield_energy_regen = float(offfield_energy_regen)
        default_ex_cost = self.skills["ex"].energy_cost if "ex" in self.skills else 40.0
        self.ex_cost = float(default_ex_cost if ex_cost is None else ex_cost)
        self.heavy_energy_cost = float(heavy_energy_cost)
        self.heavy_enabled = ("heavy" in self.skills) if heavy_enabled is None else bool(heavy_enabled)
        self.ult_enabled = ("ult" in self.skills) if ult_enabled is None else bool(ult_enabled)

    def effective_stats(self, state: AgentState, ctx: SquadContext) -> AgentStats:
        """Return combat stats for Lv.60 damage & anomaly resolution."""
        return self.stats

    def initial_state(self, rng: np.random.Generator, dr_gain: float = 1.0) -> AgentState:
        """Create initial combat resource state."""
        return AgentState(
            agent_id=self.agent_id,
            energy=self.initial_energy,
            max_energy=self.max_energy,
            decibel=self.initial_decibel,
            max_decibel=self.max_decibel,
        )

    def can_ex(self, state: AgentState) -> bool:
        return ("ex" in self.skills) and (state.energy >= self.ex_cost)

    def can_heavy(self, state: AgentState) -> bool:
        return self.heavy_enabled and ("heavy" in self.skills) and (state.energy >= self.heavy_energy_cost)

    def can_fly(self, state: AgentState, swap_ready: bool) -> bool:
        return False

    def can_ult(self, state: AgentState) -> bool:
        return self.ult_enabled and ("ult" in self.skills) and (state.decibel >= state.max_decibel)

    def execute_action(
        self,
        action: Action,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> ActionOutcome:
        """Execute BASIC, EX, HEAVY, or ULT using declarative ``SkillProfile`` entries."""
        action_map = {
            Action.BASIC: "basic",
            Action.EX: "ex",
            Action.HEAVY: "heavy",
            Action.ULT: "ult",
        }
        skill_key = action_map.get(action)
        if skill_key is None or skill_key not in self.skills:
            raise ValueError(f"Unsupported action for DataDrivenAgentSpec({self.agent_id}): {action}")

        sk = self.skills[skill_key]
        if action == Action.EX:
            state.energy = max(0.0, state.energy - self.ex_cost)
        elif action == Action.HEAVY and self.heavy_energy_cost > 0.0:
            state.energy = max(0.0, state.energy - self.heavy_energy_cost)
        elif action == Action.ULT:
            state.decibel = 0.0

        if sk.energy_gen > 0.0:
            state.energy = min(state.max_energy, state.energy + sk.energy_gen * ctx.dr_gain)

        shred_fallback: dict[ShredKind, float] = {
            "basic": 15.0,
            "ex": 80.0,
            "heavy": 120.0,
            "parry": 70.0,
            "assist_followup": 95.0,
            "dodge_counter": 25.0,
            "chain": 120.0,
            "ult": 240.0,
        }
        return ActionOutcome(
            damage_score=sk.mv * 12.0 * ctx.dr_dmg,
            daze=0.004 * sk.daze_mv * ctx.dr_gain,
            barrier_shred=shred_fallback.get(sk.shred_kind, 15.0),
            decibel_self=sk.decibel_gen * ctx.dr_gain,
            decibel_allies=sk.decibel_gen * 0.40 * ctx.dr_gain,
            lock_sec=sk.duration_s * ctx.dr_anim,
            cutscene_sec=sk.cutscene_s * ctx.dr_anim,
            iframes_vs_red=sk.iframes,
            triggers_quick_assist=sk.triggers_quick_assist,
            skill_name=skill_key,
        )

    def tick(
        self,
        dt: float,
        is_active: bool,
        state: AgentState,
        ctx: SquadContext,
        rng: np.random.Generator,
    ) -> TickOutcome:
        """Advance passive energy regeneration."""
        rate = self.stats.energy_regen if is_active else self.offfield_energy_regen
        regen = rate * self.stats.energy_gen_rate * ctx.dr_gain * dt
        state.energy = min(state.max_energy, state.energy + regen)
        return TickOutcome()


_BUILTIN_ARCHETYPES: dict[str, Callable[[], RemielleM6Spec | JaneDoeSpec | VerinaSpec]] = {
    "remielle_m6": RemielleM6Spec,
    "remielle": RemielleM6Spec,
    "jane_doe": JaneDoeSpec,
    "jane": JaneDoeSpec,
    "verina": VerinaSpec,
}


def load_agent_from_yaml(path: str | Path) -> AgentSpec:
    """Load an ``AgentSpec`` from YAML (built-in archetype with overrides or ``DataDrivenAgentSpec``)."""
    data, _ = _load_yaml_dict(path)
    archetype = str(data.get("archetype", "custom")).strip().lower()

    if archetype in _BUILTIN_ARCHETYPES:
        spec = _BUILTIN_ARCHETYPES[archetype]()
        if "agent_id" in data:
            spec.agent_id = str(data["agent_id"])  # type: ignore[assignment]
        if "display_name" in data:
            spec.display_name = str(data["display_name"])
        if "stats" in data and isinstance(data["stats"], Mapping):
            spec.stats = _parse_agent_stats(data["stats"], defaults=spec.stats)
        if "skills" in data and isinstance(data["skills"], Mapping):
            for sk_key, sk_raw in data["skills"].items():
                if not isinstance(sk_raw, Mapping):
                    raise ValueError(f"Skill {sk_key!r} must be a mapping")
                spec.skills[str(sk_key)] = _parse_skill_profile(
                    str(sk_key),
                    sk_raw,
                    default_element=spec.stats.element,
                    defaults=spec.skills.get(str(sk_key)),
                )
        if "params" in data and isinstance(data["params"], Mapping):
            for pk, pv in data["params"].items():
                attr = str(pk).upper()
                if hasattr(spec, attr):
                    setattr(spec, attr, float(pv))
        if "initial_state" in data and isinstance(data["initial_state"], Mapping):
            init_overrides = dict(data["initial_state"])
            orig_initial_state = spec.initial_state

            def _wrapped_initial_state(
                rng: np.random.Generator,
                dr_gain: float = 1.0,
                _orig: Callable[[np.random.Generator, float], AgentState] = orig_initial_state,
                _ovr: dict[str, Any] = init_overrides,
            ) -> AgentState:
                st = _orig(rng, dr_gain=dr_gain)
                for field_name, val in _ovr.items():
                    if hasattr(st, field_name):
                        cur = getattr(st, field_name)
                        if isinstance(cur, bool):
                            setattr(st, field_name, bool(val))
                        elif isinstance(cur, int):
                            setattr(st, field_name, int(val))
                        else:
                            setattr(st, field_name, float(val))
                return st

            spec.initial_state = _wrapped_initial_state  # type: ignore[method-assign]
        return spec

    # Custom data-driven agent (zero Python code required)
    agent_id = str(data.get("agent_id", "")).strip()
    if not agent_id:
        raise ValueError(f"Custom agent YAML {path} must specify 'agent_id'")
    display_name = str(data.get("display_name", agent_id))
    stats_raw = data.get("stats")
    if not isinstance(stats_raw, Mapping):
        raise ValueError(f"Custom agent YAML {path} must specify a 'stats' mapping")
    stats = _parse_agent_stats(stats_raw)

    skills_raw = data.get("skills")
    if not isinstance(skills_raw, Mapping) or not skills_raw:
        raise ValueError(f"Custom agent YAML {path} must specify a non-empty 'skills' mapping")
    skills = {
        str(k): _parse_skill_profile(str(k), v, default_element=stats.element)
        for k, v in skills_raw.items()
    }

    init_raw = data.get("initial_state") or {}
    params_raw = data.get("params") or {}
    return DataDrivenAgentSpec(
        agent_id=agent_id,
        display_name=display_name,
        stats=stats,
        skills=skills,
        initial_energy=float(init_raw.get("energy", 60.0)),
        max_energy=float(init_raw.get("max_energy", 120.0)),
        initial_decibel=float(init_raw.get("decibel", 0.0)),
        max_decibel=float(init_raw.get("max_decibel", 3000.0)),
        offfield_energy_regen=float(params_raw.get("offfield_energy_regen", 1.0)),
        ex_cost=params_raw.get("ex_cost"),
        heavy_energy_cost=float(params_raw.get("heavy_energy_cost", 0.0)),
        heavy_enabled=params_raw.get("heavy_enabled"),
        ult_enabled=params_raw.get("ult_enabled"),
    )


def _build_spawn_invuln(raw: Mapping[str, Any]) -> SpawnInvulnModule:
    return SpawnInvulnModule(
        duration_s=float(raw.get("duration_s", 3.5)),
        jitter_s=float(raw.get("jitter_s", 0.5)),
    )


def _build_miasma_shield(raw: Mapping[str, Any]) -> MiasmaShieldModule:
    shred_raw = raw.get("action_shred")
    action_shred = (
        {str(k): float(v) for k, v in shred_raw.items()}
        if isinstance(shred_raw, Mapping)
        else None
    )
    return MiasmaShieldModule(
        trigger_times=tuple(float(t) for t in raw.get("trigger_times", (34.0, 112.0))),
        shield_hp=float(raw.get("shield_hp", 1000.0)),
        timeout_s=float(raw.get("timeout_s", 22.0)),
        def_bonus=float(raw.get("def_bonus", 0.80)),
        res_bonus=float(raw.get("res_bonus", 0.25)),
        action_shred=action_shred,  # type: ignore[arg-type]
        break_op_points=float(raw.get("break_op_points", 1500.0)),
        break_daze_frac=float(raw.get("break_daze_frac", 0.18)),
        op_first_only=bool(raw.get("op_first_only", True)),
    )


def _build_multi_parry_string(raw: Mapping[str, Any]) -> MultiParryStringModule:
    return MultiParryStringModule(
        mode=str(raw.get("mode", "on_shield")),  # type: ignore[arg-type]
        delay_or_interval_s=float(raw.get("delay_or_interval_s", 4.5)),
        parry_count=int(raw.get("parry_count", 3)),
        has_x_finisher=bool(raw.get("has_x_finisher", True)),
        gap_s=float(raw.get("gap_s", 1.6)),
        assist_cost=int(raw.get("assist_cost", 1)),
        op_per_parry=float(raw.get("op_per_parry", 1000.0)),
        x_op=float(raw.get("x_op", 1500.0)),
        x_shred=float(raw.get("x_shred", 650.0)),
        completion_daze_frac=float(raw.get("completion_daze_frac", 0.11)),
        op_first_only=bool(raw.get("op_first_only", True)),
    )


def _build_impairment_check(raw: Mapping[str, Any]) -> ImpairmentCheckModule:
    return ImpairmentCheckModule(
        trigger_times=tuple(float(t) for t in raw.get("trigger_times", (45.0, 115.0))),
        threshold_dmg=float(raw.get("threshold_dmg", 1_500_000.0)),
        window_s=float(raw.get("window_s", 12.0)),
        impair_vuln_bonus=float(raw.get("impair_vuln_bonus", 0.25)),
        impair_op=float(raw.get("impair_op", 1250.0)),
        impair_daze_frac=float(raw.get("impair_daze_frac", 0.22)),
    )


def _build_invuln_transition(raw: Mapping[str, Any]) -> InvulnTransitionModule:
    return InvulnTransitionModule(
        trigger_times=tuple(float(t) for t in raw.get("trigger_times", ())),
        duration_s=float(raw.get("duration_s", 4.0)),
        hazard_interval_s=float(raw.get("hazard_interval_s", 1.4)),
        op_per_dodge=float(raw.get("op_per_dodge", 500.0)),
    )


def _build_stack_aura(raw: Mapping[str, Any]) -> StackAuraModule:
    return StackAuraModule(
        tick_s=float(raw.get("tick_s", 6.0)),
        max_stacks=int(raw.get("max_stacks", 5)),
        reset_on=str(raw.get("reset_on", "anomaly")),  # type: ignore[arg-type]
        dmg_taken_per_stack=float(raw.get("dmg_taken_per_stack", -0.04)),
        anomaly_mult_per_stack=float(raw.get("anomaly_mult_per_stack", 0.06)),
        op_on_reset=float(raw.get("op_on_reset", 350.0)),
    )


_MODULE_BUILDERS: dict[str, Callable[[Mapping[str, Any]], BossModule]] = {
    "spawn_invuln": _build_spawn_invuln,
    "miasma_shield": _build_miasma_shield,
    "multi_parry_string": _build_multi_parry_string,
    "impairment_check": _build_impairment_check,
    "invuln_transition": _build_invuln_transition,
    "stack_aura": _build_stack_aura,
}


def load_boss_from_yaml(path: str | Path) -> ModularBossSpec:
    """Load a ``ModularBossSpec`` (``BossConfig`` + composable ``BossModule`` list) from YAML."""
    data, _ = _load_yaml_dict(path)
    cfg_raw = data.get("config")
    if not isinstance(cfg_raw, Mapping):
        raise ValueError(f"Boss YAML {path} must define a 'config' mapping")

    elem_res = {e: 0.0 for e in ELEMENTS}
    if isinstance(cfg_raw.get("elem_res"), Mapping):
        for k, v in cfg_raw["elem_res"].items():
            elem_res[str(k)] = float(v)  # type: ignore[index]

    boss_cfg = BossConfig(
        boss_id=str(cfg_raw["boss_id"]),
        display_name=str(cfg_raw.get("display_name", cfg_raw["boss_id"])),
        base_def=float(cfg_raw.get("base_def", 953.0)),
        daze_max=float(cfg_raw.get("daze_max", 3500.0)),
        stun_duration_s=float(cfg_raw.get("stun_duration_s", 14.0)),
        stun_mult=float(cfg_raw.get("stun_mult", 1.65)),
        elem_res=elem_res,  # type: ignore[arg-type]
        anom_thresh_mult=float(cfg_raw.get("anom_thresh_mult", 1.0)),
        total_60k_hp=float(cfg_raw.get("total_60k_hp", 65_000_000.0)),
        fight_duration_s=float(cfg_raw.get("fight_duration_s", 180.0)),
        op_score_cap=float(cfg_raw.get("op_score_cap", 5000.0)),
        first_flash_s=float(cfg_raw.get("first_flash_s", 8.2)),
        flash_ifi_mean=float(cfg_raw.get("flash_ifi_mean", 6.2)),
        red_flash_prob=float(cfg_raw.get("red_flash_prob", 0.55)),
    )

    modules: list[BossModule] = []
    for mod_raw in data.get("modules") or []:
        if not isinstance(mod_raw, Mapping) or "type" not in mod_raw:
            raise ValueError(f"Each boss module entry in {path} must be a mapping with 'type'")
        mod_type = str(mod_raw["type"]).strip().lower()
        builder = _MODULE_BUILDERS.get(mod_type)
        if builder is None:
            valid = ", ".join(sorted(_MODULE_BUILDERS))
            raise ValueError(f"Unknown boss module type {mod_type!r}. Valid options: {valid}")
        modules.append(builder(mod_raw))

    return ModularBossSpec(config=boss_cfg, modules=modules)


def load_env_from_yaml(
    boss_yaml: str | Path,
    squad_yamls: Sequence[str | Path] | None = None,
    domain_randomization: bool = True,
) -> ZZZCombatEnv:
    """Instantiate a ``ZZZCombatEnv`` directly from boss and optional squad YAML configs."""
    from zzz_sim.env import ZZZCombatEnv

    boss = load_boss_from_yaml(boss_yaml)
    agents: dict[AgentId, AgentSpec] | None = None
    if squad_yamls is not None:
        agents = {}
        for agent_path in squad_yamls:
            spec = load_agent_from_yaml(agent_path)
            agents[spec.agent_id] = spec
    return ZZZCombatEnv(agents=agents, boss=boss, domain_randomization=domain_randomization)


def load_train_config(path: str | Path) -> dict[str, Any]:
    """Load PPO training & evaluation configuration from YAML."""
    data, resolved = _load_yaml_dict(path)
    base_dir = resolved.parent
    cfg = dict(data)

    if "boss_yaml" in cfg and cfg["boss_yaml"]:
        cfg["boss_yaml"] = str(_resolve_input_path(cfg["boss_yaml"], base_dir=base_dir))
    if "squad_yamls" in cfg and cfg["squad_yamls"] is not None:
        cfg["squad_yamls"] = [
            str(_resolve_input_path(p, base_dir=base_dir)) for p in cfg["squad_yamls"]
        ]
    if "out_model_path" in cfg and cfg["out_model_path"]:
        cfg["out_model_path"] = str(_resolve_output_path(cfg["out_model_path"]))
    if "results_json" in cfg and cfg["results_json"]:
        cfg["results_json"] = str(_resolve_output_path(cfg["results_json"]))

    ppo_raw = dict(cfg.get("ppo") or {})
    if "val_seeds" not in ppo_raw and "val_seeds_start" in ppo_raw:
        start = int(ppo_raw.pop("val_seeds_start"))
        count = int(ppo_raw.pop("val_seeds_count", 20))
        ppo_raw["val_seeds"] = list(range(start, start + count))
    cfg["ppo"] = ppo_raw

    eval_raw = dict(cfg.get("eval") or {})
    cfg["eval"] = eval_raw
    return cfg


__all__ = [
    "DataDrivenAgentSpec",
    "load_agent_from_yaml",
    "load_boss_from_yaml",
    "load_env_from_yaml",
    "load_train_config",
]
