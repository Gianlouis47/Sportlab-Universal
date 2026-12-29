"""Precio, margen de la casa y valor.

Toda cuota publicada lleva incorporado el margen de la casa (el vig). La
probabilidad implícita de un solo lado está inflada por ese margen, así que
comparar el modelo contra ella exagera la ventaja. Para contrastar modelo y
mercado hay que repartir el margen entre los dos lados primero.

Convención: las cuotas se expresan en formato americano (int), que es el que
usan Appuesta y las bancas dominicanas.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple


def american_to_decimal(odds: int) -> float:
    """+150 -> 2.50 ; -150 -> 1.667"""
    if odds == 0:
        raise ValueError("una cuota americana no puede ser 0")
    return 1.0 + (odds / 100.0 if odds > 0 else 100.0 / -odds)


def decimal_to_american(decimal: float) -> int:
    if decimal <= 1.0:
        raise ValueError("la cuota decimal debe ser mayor que 1")
    return round(100 * (decimal - 1)) if decimal >= 2.0 else round(-100 / (decimal - 1))


def implied_probability(odds: int) -> float:
    """Probabilidad que exige la cuota, CON el margen de la casa dentro."""
    return 1.0 / american_to_decimal(odds)


def fair_odds(probability: float) -> int:
    """La cuota que haría la apuesta neutra a esa probabilidad."""
    if not 0.0 < probability < 1.0:
        raise ValueError("la probabilidad debe estar entre 0 y 1")
    return decimal_to_american(1.0 / probability)


def vig(side_a: int, side_b: int) -> float:
    """Margen de la casa en un mercado de dos lados.

    Dos lados a -110 suman 104.8% de probabilidad implícita: ese 4.8% es el vig.
    """
    return implied_probability(side_a) + implied_probability(side_b) - 1.0


class NoVigProbabilities(NamedTuple):
    """Las dos caras sin margen, en el mismo orden en que entraron."""
    side_a: float
    side_b: float


def no_vig_probabilities(side_a: int, side_b: int) -> NoVigProbabilities:
    """Probabilidades del mercado con el margen repartido proporcionalmente.

    Es la opinión del mercado, que es contra lo que hay que medir el modelo.
    """
    pa, pb = implied_probability(side_a), implied_probability(side_b)
    total = pa + pb
    return NoVigProbabilities(pa / total, pb / total)


def breakeven(odds: int, push: float = 0.0) -> float:
    """Probabilidad mínima para no perder dinero.

    Con `push` (línea entera que puede empatar) la apuesta se devuelve, así que
    el umbral baja: hace falta ganar menos veces para quedar en cero.
    """
    if not 0.0 <= push < 1.0:
        raise ValueError("push debe estar entre 0 y 1")
    return (1.0 - push) / american_to_decimal(odds)


def expected_value(probability: float, odds: int, push: float = 0.0) -> float:
    """Ganancia esperada por unidad apostada. 0.08 = +8%."""
    return probability * american_to_decimal(odds) + push - 1.0


def edge_points(probability: float, odds: int, push: float = 0.0) -> float:
    """Margen en PUNTOS de probabilidad sobre el punto de equilibrio.

    Es la medida honesta de cuánto puede equivocarse el modelo antes de que la
    apuesta deje de tener valor. Un valor esperado alto con margen estrecho es
    frágil; preferir siempre esta medida para decidir.
    """
    return (probability - breakeven(odds, push)) * 100.0


def kelly_fraction(probability: float, odds: int, fraction: float = 0.25) -> float:
    """Porción del banco a arriesgar, según Kelly, escalada por `fraction`.

    Kelly completo (fraction=1.0) maximiza el crecimiento a largo plazo pero
    supone que la probabilidad es exacta. Como la del modelo no lo es, el uso
    práctico es un cuarto de Kelly. Devuelve 0 cuando no hay ventaja.
    """
    if not 0.0 < fraction <= 1.0:
        raise ValueError("fraction debe estar en (0, 1]")
    b = american_to_decimal(odds) - 1.0
    full = (probability * b - (1.0 - probability)) / b
    return max(0.0, full * fraction)


@dataclass(frozen=True)
class Market:
    """Un mercado de dos lados con el precio de cada uno.

    `push` es la probabilidad de empate a la línea, que solo existe en líneas
    enteras (total de 6 goles, hándicap de -2) y nunca en las de medio punto.
    """
    name: str
    side_a: str
    odds_a: int
    side_b: str
    odds_b: int
    push: float = 0.0

    @property
    def vig(self) -> float:
        return vig(self.odds_a, self.odds_b)

    @property
    def market_probabilities(self) -> NoVigProbabilities:
        return no_vig_probabilities(self.odds_a, self.odds_b)

    def evaluate(self, probability_a: float) -> dict[str, dict[str, float]]:
        """Compara el modelo contra el precio de los dos lados."""
        pa, pb = probability_a, 1.0 - probability_a
        mkt_a, mkt_b = self.market_probabilities
        return {
            self.side_a: {
                "modelo": pa,
                "mercado": mkt_a,
                "desacuerdo": pa - mkt_a,
                "cuota_justa": float(fair_odds(pa)),
                "valor": expected_value(pa, self.odds_a, self.push),
                "margen_pts": edge_points(pa, self.odds_a, self.push),
                "kelly_1_4": kelly_fraction(pa, self.odds_a),
            },
            self.side_b: {
                "modelo": pb,
                "mercado": mkt_b,
                "desacuerdo": pb - mkt_b,
                "cuota_justa": float(fair_odds(pb)),
                "valor": expected_value(pb, self.odds_b, self.push),
                "margen_pts": edge_points(pb, self.odds_b, self.push),
                "kelly_1_4": kelly_fraction(pb, self.odds_b),
            },
        }
