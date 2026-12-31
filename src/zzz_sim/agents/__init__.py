"""Pluggable agent specifications for ``zzz_sim``."""

from zzz_sim.agents.jane import JaneDoeSpec
from zzz_sim.agents.remielle import RemielleM6Spec
from zzz_sim.agents.verina import VerinaSpec
from zzz_sim.schema import AgentId, AgentSpec


def create_default_squad() -> dict[AgentId, AgentSpec]:
    """Instantiate the default M6 Remielle + Jane Doe + Verina squad."""
    return {
        "remielle": RemielleM6Spec(),
        "jane": JaneDoeSpec(),
        "verina": VerinaSpec(),
    }


__all__ = [
    "JaneDoeSpec",
    "RemielleM6Spec",
    "VerinaSpec",
    "create_default_squad",
]
