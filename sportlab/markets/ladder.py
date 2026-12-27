"""Escalera de líneas: qué dice el modelo en cada peldaño, y cuál conviene.

El modelo produce la escalera completa sin consultar a ninguna casa: la
probabilidad de que un equipo cubra +7.5, +5.5 o -1.5 sale de la distribución,
no del mercado. Eso ya es útil por sí solo para saber dónde está parado un
partido.

Lo que la casa aporta es el precio, y el precio decide si ese peldaño se juega.
La misma probabilidad del 41.7% paga +29% de valor a +210 y pierde 4% a +130.
Por eso la escalera se construye en dos pasos: primero el modelo solo, después
la comparación contra las cuotas que haya.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from sportlab.markets.pricing import edge_points, expected_value, fair_odds, kelly_fraction


@dataclass(frozen=True)
class Rung:
    """Un peldaño de la escalera."""
    line: float
    probability: float
    push: float = 0.0
    odds: int | None = None

    @property
    def fair(self) -> int:
        return fair_odds(self.probability)

    @property
    def edge(self) -> float | None:
        return None if self.odds is None else edge_points(self.probability, self.odds, self.push)

    @property
    def value(self) -> float | None:
        return None if self.odds is None else expected_value(self.probability, self.odds, self.push)

    @property
    def stake(self) -> float | None:
        return None if self.odds is None else kelly_fraction(self.probability, self.odds)


def build_ladder(
    probability_of: Callable[[float], float],
    lines: Iterable[float],
    push_of: Callable[[float], float] | None = None,
    quotes: dict[float, int] | None = None,
) -> list[Rung]:
    """Construye la escalera. `quotes` es opcional: sin él, solo el modelo.

    `probability_of(line)` devuelve la probabilidad de cubrir ese peldaño.
    `push_of(line)` la de empatar exactamente en él (solo en líneas enteras).
    """
    quotes = quotes or {}
    rungs = []
    for line in lines:
        rungs.append(Rung(
            line=float(line),
            probability=probability_of(line),
            push=push_of(line) if push_of else 0.0,
            odds=quotes.get(line),
        ))
    return rungs


def best_rung(ladder: list[Rung], min_edge: float = 3.0) -> Rung | None:
    """El peldaño con más margen de error, entre los que tienen precio.

    Se ordena por margen en puntos de probabilidad y no por valor esperado: un
    valor alto sobre una probabilidad frágil se cae con un error pequeño del
    modelo, y el modelo siempre tiene error.
    """
    priced = [r for r in ladder if r.odds is not None and r.edge is not None]
    if not priced:
        return None
    best = max(priced, key=lambda r: r.edge)
    return best if best.edge >= min_edge else None


def safest_rung(ladder: list[Rung], min_edge: float = 3.0,
                min_probability: float = 0.70) -> Rung | None:
    """El peldaño más probable que todavía conserva margen.

    Es la lógica de la línea de protección: pagar menos a cambio de que pase
    más veces, sin cruzar a precios donde ya no queda ventaja.
    """
    ok = [r for r in ladder
          if r.odds is not None and r.edge is not None
          and r.edge >= min_edge and r.probability >= min_probability]
    return max(ok, key=lambda r: r.probability) if ok else None


def format_ladder(ladder: list[Rung], label: str = "línea") -> str:
    """Tabla legible. Las columnas de mercado quedan vacías si no hay cuota."""
    head = f"{label:>8} {'P modelo':>9} {'justa':>7} {'casa':>7} {'margen':>8} {'valor':>8}"
    rows = [head, "-" * len(head)]
    for r in ladder:
        casa = f"{r.odds:+d}" if r.odds is not None else "—"
        margen = f"{r.edge:+.1f}p" if r.edge is not None else "—"
        valor = f"{r.value:+.1%}" if r.value is not None else "—"
        rows.append(f"{r.line:>8.1f} {r.probability:>8.1%} {r.fair:>+7d} {casa:>7} {margen:>8} {valor:>8}")
    return "\n".join(rows)
