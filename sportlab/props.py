"""Proyeccion de jugadores NBA: minutos x produccion x lo que permite el rival.

El rival entra por cada estadistica por separado: puntos, rebotes, asistencias y
triples permitidos. Un equipo puede cerrar el aro y regalar asistencias; un solo
numero de "defensa" lo esconde.

Medido el 28-dic-2026 caminando hacia adelante sobre 884 juegos de 31 jugadores:
el ajuste por rival baja el error en los ocho mercados y el exponente optimo es 1
(la razon completa). Limite conocido: los promedios permitidos eran de la
temporada hasta esa fecha, con una fuga aproximada de 1/31 por juego evaluado.

NO incluye el historial del jugador contra ese rival ni la posicion. Si el
historial contradice la jugada hay que decirlo antes de recomendarla.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, lgamma, log
from statistics import mean

from sportlab.mercado import fair

HOUSE_WEIGHT = 0.8   # 220 lineas del 28-dic-2026: lo mejor fue entre 80 % y 90 % de casa
RATE_HALF_LIFE = 99  # juegos; la produccion por minuto casi no cambia en la temporada


@dataclass(frozen=True)
class Market:
    stats: tuple[str, ...]
    minutes_half_life: int
    var_linear: float      # varianza = lineal * media + cuadratica * media^2
    var_quadratic: float


MARKETS = {
    "points": Market(("points",), 6, 2.8, 0.0),
    "rebounds": Market(("rebounds",), 12, 1.0, 0.05),
    "assists": Market(("assists",), 6, 1.3, 0.0),
    "pts_reb": Market(("points", "rebounds"), 6, 2.8, 0.0),
    "pts_ast": Market(("points", "assists"), 6, 2.7, 0.0),
    "reb_ast": Market(("rebounds", "assists"), 6, 1.5, 0.0),
    "pts_reb_ast": Market(("points", "rebounds", "assists"), 6, 2.8, 0.0),
    "threes": Market(("threes",), 3, 1.1, 0.0),
}


@dataclass(frozen=True)
class PlayerGame:
    opponent: str
    minutes: float
    points: float
    rebounds: float
    assists: float
    threes: float

    def value(self, market: str) -> float:
        return sum(getattr(self, s) for s in MARKETS[market].stats)


@dataclass(frozen=True)
class Allowed:
    """Lo que un equipo permite por juego."""
    points: float
    rebounds: float
    assists: float
    threes: float


def _own(games: list[PlayerGame], market: str) -> float:
    n, hl = len(games), MARKETS[market].minutes_half_life
    recent = [0.5 ** ((n - 1 - i) / hl) for i in range(n)]
    season = [0.5 ** ((n - 1 - i) / RATE_HALF_LIFE) for i in range(n)]
    minutes = sum(w * g.minutes for w, g in zip(recent, games)) / sum(recent)
    return (minutes * sum(w * g.value(market) for w, g in zip(season, games))
            / sum(w * g.minutes for w, g in zip(season, games)))


def project_player(games: list[PlayerGame], market: str, opponent: str,
                   allowed: dict[str, Allowed]) -> float:
    """Media esperada. `games` va del mas viejo al mas reciente, solo juegos jugados.

    Falla si falta el rival: proyectar sin mirarlo fue el error que motivo este modulo.
    """
    if not games or any(g.minutes <= 0 for g in games):
        raise ValueError("se necesitan juegos con minutos jugados")
    missing = {g.opponent for g in games} | {opponent}
    missing -= allowed.keys()
    if missing:
        raise ValueError(f"falta lo que permiten: {', '.join(sorted(missing))}")
    stats = MARKETS[market].stats
    league = {s: mean(getattr(a, s) for a in allowed.values()) for s in stats}
    share = {s: _own(games, s) for s in stats}
    total = sum(share.values())
    if total == 0:
        return 0.0

    def factor(team: str) -> float:
        return sum(share[s] * getattr(allowed[team], s) / league[s] for s in stats) / total

    # El promedio propio ya trae a los rivales que enfrento: se compara contra ellos.
    return _own(games, market) * factor(opponent) / mean(factor(g.opponent) for g in games)


def prob_over(projection: float, market: str, line: float) -> float:
    """Probabilidad del mas, sin contar el empate exacto en lineas enteras."""
    m, mu = MARKETS[market], max(projection, 0.05)
    var = max(mu, m.var_linear * mu + m.var_quadratic * mu * mu)
    if var <= mu * 1.02:
        pmf = [exp(-mu + j * log(mu) - lgamma(j + 1)) for j in range(120)]
    else:
        r = mu * mu / (var - mu)
        p = r / (r + mu)
        pmf = [exp(lgamma(j + r) - lgamma(r) - lgamma(j + 1) + r * log(p) + j * log(1 - p))
               for j in range(120)]
    over = sum(x for j, x in enumerate(pmf) if j > line)
    under = sum(x for j, x in enumerate(pmf) if j < line)
    return over / (over + under)


def house_mean(market: str, line: float, over_odds: int, under_odds: int) -> float:
    """Media que reproduce el precio de la casa sin su margen."""
    target = fair(over_odds, under_odds)
    low, high = 0.05, line * 2.5 + 4
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if prob_over(mid, market, line) < target else (low, mid)
    return (low + high) / 2


def blended_mean(model: float | None, house: float) -> float:
    """Mezcla con la casa. Sin modelo confiable (sin juegos o recien vuelto) queda la casa sola."""
    return house if model is None else HOUSE_WEIGHT * house + (1 - HOUSE_WEIGHT) * model
