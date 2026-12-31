"""Deadly Assault Room 3 Boss: Girtablullu (`侵蝕壁壘` / 3-Hit Parry Burst / 2-Stun Cycles)."""

from __future__ import annotations

from zzz_sim.bosses.modules import (
    BossConfig,
    MiasmaShieldModule,
    ModularBossSpec,
    MultiParryStringModule,
    SpawnInvulnModule,
)
from zzz_sim.mechanics import ELEMENTS


class GirtablulluSpec(ModularBossSpec):
    """Modular Deadly Assault Girtablullu encounter specification."""

    def __init__(self, total_60k_hp: float = 92_000_000.0) -> None:
        config = BossConfig(
            boss_id="girtablullu",
            display_name="Girtablullu (Deadly Assault Room 3)",
            base_def=953.0,
            daze_max=25000.0,
            stun_duration_s=14.0,
            stun_mult=1.80,
            elem_res={e: 0.0 for e in ELEMENTS},
            anom_thresh_mult=1.0,
            total_60k_hp=total_60k_hp,
            fight_duration_s=180.0,
            op_score_cap=5000.0,
            first_flash_s=8.8,
            flash_ifi_mean=6.5,
            red_flash_prob=0.66,
        )
        modules = [
            SpawnInvulnModule(duration_s=3.5, jitter_s=0.5),
            MiasmaShieldModule(
                trigger_times=(34.0, 112.0),
                shield_hp=2200.0,
                timeout_s=22.0,
                def_bonus=1.50,
                res_bonus=0.30,
                action_shred={
                    "basic": 9.0,
                    "ex": 65.0,
                    "heavy": 95.0,
                    "parry": 55.0,
                    "assist_followup": 80.0,
                    "dodge_counter": 20.0,
                    "chain": 120.0,
                    "ult": 220.0,
                },
                break_op_points=1500.0,
                break_daze_frac=0.18,
                op_first_only=True,
            ),
            MultiParryStringModule(
                mode="on_shield",
                delay_or_interval_s=4.5,
                parry_count=3,
                has_x_finisher=True,
                gap_s=1.6,
                assist_cost=1,
                op_per_parry=1000.0,
                x_op=1500.0,
                x_shred=1500.0,
                completion_daze_frac=0.11,
                op_first_only=True,
            ),
        ]
        super().__init__(config=config, modules=modules)


__all__ = ["GirtablulluSpec"]
