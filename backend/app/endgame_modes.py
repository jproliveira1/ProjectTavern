"""Regras de cada modo de endgame: como a pontuação funciona e de quanto em quanto tempo ele volta.

Este é o único lugar para ajustar limites. O front-end recebe estes dados pela API
(GET /endgames/modes e o campo "scoring" de cada endgame), então não precisa repeti-los.
"""
from dataclasses import asdict, dataclass

# Cada modo volta com uma rotação nova a cada 6 semanas
ROTATION_DAYS = 42
MAX_STARS = 3


@dataclass(frozen=True)
class ModeRules:
    unit: str  # "cycles" ou "points"
    label: str  # nome da unidade mostrado no site
    better: str  # "lower" (menos ciclos é melhor) ou "higher" (mais pontos é melhor)
    node_min: int  # valor mínimo por node (equipe)
    node_max: int  # valor máximo por node (equipe)

    def as_dict(self) -> dict:
        return asdict(self)


# Limites folgados de propósito: barram erros de digitação sem recusar clears reais.
MODES: dict[str, ModeRules] = {
    "Memory of Chaos": ModeRules(unit="cycles", label="Ciclos", better="lower", node_min=0, node_max=30),
    "Pure Fiction": ModeRules(unit="points", label="Pontos", better="higher", node_min=0, node_max=100_000),
    "Apocalyptic Shadow": ModeRules(unit="points", label="Pontos", better="higher", node_min=0, node_max=10_000),
}

# Segundo os anúncios da versão 4.3, o Starward Mode existe nestes três modos
STARWARD_MODES = {name.lower() for name in MODES}


def rules_for(mode: str) -> ModeRules | None:
    """Regras do modo, sem diferenciar maiúsculas de minúsculas. None se o modo não é conhecido."""
    for name, rules in MODES.items():
        if name.lower() == mode.lower():
            return rules
    return None
