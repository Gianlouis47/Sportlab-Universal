"""Punto de entrada unico del motor: fuerza calibrada + bajas + descanso -> probabilidades.

No se puede proyectar sin pasar las bajas de los dos equipos: `absences` es
obligatorio y una lista vacia significa "se reviso y no hay".

Parametros medidos el 28-dic-2026 prediciendo cada partido solo con los
anteriores (tools/calibrar_temporada.js):

    NBA  478 partidos, 192 de prueba. Error del margen 15.2 -> 14.4 puntos.
    NHL  618 partidos, 248 de prueba. log-loss 0.702 -> 0.686 (moneda: 0.693).
    NFL  783 partidos 2024-26, 158 de prueba. Error del margen 12.6 -> 12.3.

`shrink_games` son los partidos de "equipo promedio" que se mezclan con los
reales. Sin el, el motor daba 92% a cosas que pasaban el 80% de las veces.
Por eso aqui NO se aplica ademas `calibration.for_betting`: corregiria dos veces.

Las bajas usan valor sobre reemplazo, multiplicado por la parte de la temporada
que el jugador SI jugo: si no ha jugado, el promedio del equipo ya lo refleja.
Ese ajuste no esta validado por frecuencia; el resto si.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import erf, exp, sqrt

from sportlab.markets.recording import compare_to_market
from sportlab.provenance import Provenance


@dataclass(frozen=True)
class SportCalibration:
    shrink_games: float
    home_advantage: float
    back_to_back: float
    margin_sd: float
    total_sd: float
    test_games: int


CALIBRATION = {
    "nba": SportCalibration(15, 1.92, 2.0, 14.4, 18.5, 192),
    "nfl": SportCalibration(4, 2.0, 0.0, 12.6, 13.9, 158),
    "nhl": SportCalibration(40, 0.0, 0.42, 0.0, 0.0, 248),  # NHL usa Poisson, no normal
}


@dataclass(frozen=True)
class TeamForm:
    name: str
    games: int
    scored: float
    allowed: float
    back_to_back: bool = False


@dataclass(frozen=True)
class AbsenceImpact:
    """Lo que cambia por partido si el jugador falta (probabilidad ya aplicada)."""
    player: str
    scored: float   # negativo: el equipo anota menos
    allowed: float  # positivo: el equipo recibe mas


def nba_absence(player: str, games: int, minutes: float, obpm: float, dbpm: float,
                team_games: int, miss_probability: float = 1.0) -> AbsenceImpact:
    """BPM sobre el nivel de reemplazo (-2.0 = -1.7 ataque, -0.3 defensa)."""
    weight = miss_probability * minutes / team_games / 48.0
    return AbsenceImpact(player, -(obpm + 1.7) * weight, (dbpm + 0.3) * weight)


NHL_GOAL_SHARE = 0.541          # goles / (goles + asistencias/2), liga 2026-27
NHL_REPLACEMENT = 0.049         # (G + A/2) por partido del 20% menos productivo


def nhl_skater_absence(player: str, games: int, goals: int, assists: int,
                       team_games: int, miss_probability: float = 1.0) -> AbsenceImpact:
    created = NHL_GOAL_SHARE * ((goals + assists / 2) / games - NHL_REPLACEMENT)
    return AbsenceImpact(player, -max(0.0, created) * miss_probability * games / team_games, 0.0)


def nhl_goalie_absence(player: str, team: list[tuple[str, int, int]], league_save: float = 0.8958,
                       shots_per_game: float = 27.0, prior_shots: float = 1500.0) -> AbsenceImpact:
    """Goles de mas por jugar con los porteros que quedan. `team`: (nombre, tiros, goles)."""
    def save(rows):
        shots = sum(r[1] for r in rows)
        return (shots - sum(r[2] for r in rows) + prior_shots * league_save) / (shots + prior_shots)
    rest = [r for r in team if r[0] != player]
    return AbsenceImpact(player, 0.0, (save(team) - save(rest)) * shots_per_game)


def nhl_starter(player: str, starter: tuple[float, float], team: tuple[float, float],
                league_save: float = 0.8958, shots_per_game: float = 27.0) -> AbsenceImpact:
    """Goles de mas (o de menos) que recibe el equipo por el portero que ABRE hoy.

    `starter` y `team` son (tiros, goles). Los tiros de la temporada anterior del
    portero entran a la mitad. Medido en 1,595 partidos de 2025-26 y 2026-27: baja el
    error en las dos temporadas (remuestreo: mejora 99.7 % de las veces). Sustituye a
    `nhl_goalie_absence` cuando se sabe quien abre; usar los dos cuenta doble.
    """
    def goals_per_shot(line: tuple[float, float], prior: float) -> float:
        return (line[1] + prior * (1 - league_save)) / (line[0] + prior)
    return AbsenceImpact(player, 0.0,
                         (goals_per_shot(starter, 2500.0) - goals_per_shot(team, 1500.0)) * shots_per_game)


# El Poisson solo no sabe que el final del partido es distinto. Fracciones medidas en
# 1,595 partidos; ajustadas con 2025-26 y probadas en 2026-27, el +2.5 paso de decir
# 84.7 % a 80.4 % cuando la realidad fue 80.6 %.
NHL_LATE_TIE = 0.235        # de los que se pierden por 1, cuantos se empatan al final
NHL_EMPTY_NET_ONE = 0.138   # ventaja de 1 que termina en 2 con la red vacia
NHL_EMPTY_NET_TWO = 0.393   # ventaja de 2 que termina en 3 con la red vacia
NHL_LATE_GOALS = 0.19       # goles por equipo que ya aportan esos finales y la prorroga
NHL_MAX_GOALS = 15


@lru_cache(maxsize=256)
def nhl_final_scores(home: float, away: float) -> dict[tuple[int, int], float]:
    """Probabilidad de cada marcador final, con red vacia, empate tardio y prorroga."""
    def goals(rate: float) -> list[float]:
        rate = max(rate - NHL_LATE_GOALS, 0.5)
        p = [exp(-rate)]
        for k in range(1, NHL_MAX_GOALS):
            p.append(p[-1] * rate / k)
        return p

    final: dict[tuple[int, int], float] = {}

    def add(h: int, a: int, p: float) -> None:
        final[h, a] = final.get((h, a), 0.0) + p

    def tie(goals_each: int, p: float) -> None:     # la prorroga vale un gol, mitad y mitad
        add(goals_each + 1, goals_each, p / 2)
        add(goals_each, goals_each + 1, p / 2)

    away_goals = goals(away)
    for h, ph in enumerate(goals(home)):
        for a, pa in enumerate(away_goals):
            p, lead = ph * pa, abs(h - a)
            up = (1, 0) if h > a else (0, 1)
            if lead == 0:
                tie(h, p)
            elif lead == 1:
                tie(max(h, a), p * NHL_LATE_TIE)
                add(h + up[0], a + up[1], p * NHL_EMPTY_NET_ONE)
                add(h, a, p * (1 - NHL_LATE_TIE - NHL_EMPTY_NET_ONE))
            elif lead == 2:
                add(h + up[0], a + up[1], p * NHL_EMPTY_NET_TWO)
                add(h, a, p * (1 - NHL_EMPTY_NET_TWO))
            else:
                add(h, a, p)
    total = sum(final.values())
    return {score: p / total for score, p in final.items()}


def _cdf(z: float) -> float:
    return 0.5 * (1 + erf(z / sqrt(2)))


@dataclass(frozen=True)
class Projection:
    sport: str
    home: str
    away: str
    home_score: float
    away_score: float
    provenance: Provenance

    @property
    def margin(self) -> float:
        return self.home_score - self.away_score

    @property
    def total(self) -> float:
        return self.home_score + self.away_score

    def _hockey(self, predicate) -> float:
        return sum(p for (h, a), p in nhl_final_scores(self.home_score, self.away_score).items()
                   if predicate(h, a))

    def covers(self, team: str, handicap: float) -> float:
        """P(el equipo cubre su propio handicap). Con 0 es ganar el partido."""
        if team not in (self.home, self.away):
            raise ValueError(f"{team} no juega este partido")
        sign = 1 if team == self.home else -1
        if self.sport == "nhl":
            return self._hockey(lambda h, a: sign * (h - a) + handicap > 0)
        return _cdf((sign * self.margin + handicap) / CALIBRATION[self.sport].margin_sd)

    def over(self, line: float) -> float:
        if self.sport == "nhl":
            return self._hockey(lambda h, a: h + a > line)
        return 1 - _cdf((line - self.total) / CALIBRATION[self.sport].total_sd)

    def under(self, line: float) -> float:
        if self.sport == "nhl":
            return self._hockey(lambda h, a: h + a < line)
        return 1 - self.over(line)


def project(sport: str, home: TeamForm, away: TeamForm, league_average: float, *,
            absences: dict[str, list[AbsenceImpact]],
            market_handicap: float | None = None, prices_observed: bool = False) -> Projection:
    """Proyecta un partido. Falla si falta revisar las bajas de algun equipo."""
    missing = [t.name for t in (home, away) if t.name not in absences]
    if missing:
        raise ValueError(f"faltan las bajas de: {', '.join(missing)}")
    c = CALIBRATION[sport]

    def rate(points: float, games: int) -> float:
        return (points + c.shrink_games * league_average) / (games + c.shrink_games)

    def side(t: TeamForm) -> tuple[float, float]:
        return (rate(t.scored, t.games) + sum(x.scored for x in absences[t.name]),
                rate(t.allowed, t.games) + sum(x.allowed for x in absences[t.name]))

    (ha, hd), (aa, ad) = side(home), side(away)
    shift = (c.home_advantage + c.back_to_back * (away.back_to_back - home.back_to_back)) / 2
    h, a = ha * ad / league_average + shift, aa * hd / league_average - shift
    agrees = None
    if market_handicap is not None:
        agrees = not compare_to_market(h - a, market_handicap).suspicious
    return Projection(sport, home.name, away.name, h, a, Provenance(
        injuries_checked=True, prices_observed=prices_observed,
        model_agrees_with_market=agrees, measured_error=True))
