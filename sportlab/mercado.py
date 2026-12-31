"""Mezcla del modelo con la linea de la casa de referencia (la que publica ESPN).

Medido el 29-dic-2026 con el precio de cierre de 2,982 partidos de 2025-26 y
2026-27, proyectando cada uno solo con lo anterior a el:

    NBA  1,393 partidos. Error del margen: modelo 14.6, casa 14.0. Del total: 19.0 y 18.3.
         Cuando el modelo discrepa 3 puntos o mas acierta 50.9 % (margen) y 48.7 % (total).
    NHL  1,589 partidos. La casa sola falla menos que el modelo solo en las dos temporadas.

El modelo solo no le gana a la casa. En NHL un 20 % de modelo fue lo mejor de
2025-26 y no lo mejor de 2026-27; en NBA mezclar un 10 % no cambia el error
(0.1 %). El modelo de la medicion no descontaba bajas ni porteros: por eso
conserva algo de peso, y por eso el peso se debe volver a medir.

    NFL  2,284 partidos de 2015 a 2026 (medido el 30-dic-2026 con las lineas de cierre de
         nflverse). Error del margen: modelo 10.24, casa 9.74, mezcla 9.75. Del total: 10.94,
         10.37 y 10.39. La mezcla le gana al modelo solo en las 12 temporadas.
"""
from __future__ import annotations

from dataclasses import replace

from sportlab.markets.pricing import implied_probability
from sportlab.projection import Projection, SportCalibration, nhl_final_scores

HOUSE_WEIGHT = {"nhl": 0.8, "nba": 0.9, "nfl": 0.9}


def american(value) -> int | None:
    """'+124', '-148' o 'EVEN' como entero; None si la casa no da precio."""
    if str(value).strip().upper() in ("EVEN", "EV"):
        return 100
    try:
        odds = int(float(value))
    except (TypeError, ValueError):
        return None
    return odds if abs(odds) >= 100 else None


def fair(a: int | None, b: int | None) -> float | None:
    """Probabilidad del lado `a` sin el margen de la casa."""
    if a is None or b is None:
        return None
    pa, pb = implied_probability(a), implied_probability(b)
    return pa / (pa + pb)


def nhl_house_scores(home_win: float, line: float, over: float, c: SportCalibration) -> tuple[float, float]:
    """Goles de cada equipo que reproducen el ganador y el total de la casa."""
    def chance(total: float, diff: float, predicate) -> float:
        final = nhl_final_scores(round((total + diff) / 2, 3), round((total - diff) / 2, 3), c)
        return sum(p for (h, a), p in final.items() if predicate(h, a))

    def bisect(low: float, high: float, too_low) -> float:
        for _ in range(16):
            mid = (low + high) / 2
            low, high = (mid, high) if too_low(mid) else (low, mid)
        return (low + high) / 2

    def over_share(total: float, diff: float) -> float:
        up = chance(total, diff, lambda h, a: h + a > line)
        return up / (up + chance(total, diff, lambda h, a: h + a < line))

    total, diff = line, 0.0
    for _ in range(4):
        total = bisect(3.0, 10.0, lambda t, d=diff: over_share(t, d) < over)
        diff = bisect(-2.5, 2.5, lambda d, t=total: chance(t, d, lambda h, a: h > a) < home_win)
    return (total + diff) / 2, (total - diff) / 2


def house_scores(p: Projection, odds: dict) -> tuple[float, float] | None:
    """Marcador que implican los precios de la casa. None si faltan datos."""
    total = odds.get("total")
    if total is None:
        return None
    if p.sport == "nhl":
        win = fair(odds.get("gana_local"), odds.get("gana_visita"))
        if win is None:
            return None
        over = fair(odds.get("mas"), odds.get("menos"))
        return nhl_house_scores(win, total, 0.5 if over is None else over, p.calibration)
    if odds.get("handicap") is None:
        return None
    return (total - odds["handicap"]) / 2, (total + odds["handicap"]) / 2


def blend(p: Projection, odds: dict | None) -> Projection:
    """La proyeccion final. Sin linea de la casa, o sin peso medido, queda el modelo."""
    w = HOUSE_WEIGHT.get(p.sport, 0.0)
    house = house_scores(p, odds or {}) if w else None
    if house is None:
        return p
    return replace(p, home_score=w * house[0] + (1 - w) * p.home_score,
                   away_score=w * house[1] + (1 - w) * p.away_score)
