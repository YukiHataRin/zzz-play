"""Deadly Assault Boss #2: Typhoon Destroyer (High-DEF Mechanical / Electric-Weak)."""

from __future__ import annotations

from zzz_sim.bosses.modules import (
    BossConfig,
    ImpairmentCheckModule,
    ModularBossSpec,
    MultiParryStringModule,
    SpawnInvulnModule,
    StackAuraModule,
)


class TyphoonDestroyerSpec(ModularBossSpec):
    """High-DEF mechanical Deadly Assault Boss with periodic parry strings, Impairment, and Stack Aura."""

    def __init__(self, total_60k_hp: float = 96_000_000.0) -> None:
        config = BossConfig(
            boss_id="typhoon_destroyer",
            display_name="Typhoon Destroyer (Deadly Assault)",
            base_def=1100.0,
            daze_max=20000.0,
            stun_duration_s=13.0,
            stun_mult=1.70,
            elem_res={
                "physical": 0.0,
                "ether": 0.0,
                "fire": 0.20,
                "electric": -0.20,
                "ice": 0.0,
            },
            anom_thresh_mult=1.05,
            total_60k_hp=total_60k_hp,
            fight_duration_s=180.0,
            op_score_cap=5000.0,
            first_flash_s=7.5,
            flash_ifi_mean=6.0,
            red_flash_prob=0.50,
        )
        modules = [
            SpawnInvulnModule(duration_s=2.0, jitter_s=0.3),
            MultiParryStringModule(
                mode="periodic",
                delay_or_interval_s=28.0,
                parry_count=3,
                has_x_finisher=False,
                gap_s=1.4,
                assist_cost=1,
                op_per_parry=500.0,
                x_op=0.0,
                x_shred=0.0,
                completion_daze_frac=0.25,
                op_first_only=False,
            ),
            ImpairmentCheckModule(
                trigger_times=(32.0, 92.0, 140.0),
                threshold_dmg=2_700_000.0,
                window_s=14.0,
                impair_vuln_bonus=0.25,
                impair_op=1000.0,
                impair_daze_frac=0.22,
            ),
            StackAuraModule(
                tick_s=7.0,
                max_stacks=5,
                reset_on="anomaly",
                dmg_taken_per_stack=-0.04,
                anomaly_mult_per_stack=0.06,
                op_on_reset=300.0,
            ),
        ]
        super().__init__(config=config, modules=modules)


__all__ = ["TyphoonDestroyerSpec"]
