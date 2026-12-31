"""Pluggable boss encounter specifications and factory for ``zzz_sim``."""

from __future__ import annotations

from zzz_sim.bosses.girtablullu import GirtablulluSpec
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
from zzz_sim.bosses.typhoon_destroyer import TyphoonDestroyerSpec
from zzz_sim.schema import BossSpec

BOSS_REGISTRY: dict[str, type[ModularBossSpec]] = {
    "girtablullu": GirtablulluSpec,
    "typhoon_destroyer": TyphoonDestroyerSpec,
}


def create_boss(boss_id: str) -> ModularBossSpec:
    """Instantiate a registered Deadly Assault boss by ``boss_id``."""
    key = boss_id.strip().lower()
    if key not in BOSS_REGISTRY:
        valid = ", ".join(sorted(BOSS_REGISTRY))
        raise ValueError(f"Unknown boss_id {boss_id!r}. Valid options: {valid}")
    return BOSS_REGISTRY[key]()


__all__ = [
    "BOSS_REGISTRY",
    "BossConfig",
    "BossModule",
    "BossSpec",
    "GirtablulluSpec",
    "ImpairmentCheckModule",
    "InvulnTransitionModule",
    "MiasmaShieldModule",
    "ModularBossSpec",
    "MultiParryStringModule",
    "SpawnInvulnModule",
    "StackAuraModule",
    "TyphoonDestroyerSpec",
    "create_boss",
]
