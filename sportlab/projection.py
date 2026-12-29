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

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from math import erf, exp, sqrt
from pathlib import Path

from sportlab.markets.recording import compare_to_market
from sportlab.provenance import Provenance


@dataclass(frozen=True)
class SportCalibration:
    """Parametros medidos. Los cambia `sportlab.evolve` solo si pasan la prueba."""
    shrink_games: float
    home_advantage: float
    back_to_back: float
    margin_sd: float = 0.0        # NBA y NFL
    total_sd: float = 0.0
    carry: float = 0.0            # cuanto pesa como fue el equipo la temporada anterior
    # Solo NHL: el final del partido que el Poisson no conoce.
    late_tie: float = 0.0         # derrotas por 1 que terminan empatadas
    empty_net_one: float = 0.0    # ventajas de 1 que terminan en 2
    empty_net_two: float = 0.0    # ventajas de 2 que terminan en 3
    late_goals: float = 0.0       # goles por equipo que ya aportan esos finales y la prorroga


def load_calibration(path: str | Path | None = None) -> dict[str, SportCalibration]:
    """`SPORTLAB_CALIBRATION` apunta a la version mas nueva; si no, la del paquete."""
    path = path or os.environ.get("SPORTLAB_CALIBRATION") or Path(__file__).with_name("calibration.json")
    return {sport: SportCalibration(**values)
            for sport, values in json.loads(Path(path).read_text(encoding="utf-8"))["deportes"].items()}


CALIBRATION = load_calibration()


@dataclass(frozen=True)
class TeamForm:
    name: str
    games: int
    scored: float
    allowed: float
    back_to_back: bool = False
    # Temporada anterior como razon contra la liga: 1.05 = 5 % por encima.
    prior_scored: float = 1.0
    prior_allowed: float = 1.0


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


NHL_MAX_GOALS = 15


@lru_cache(maxsize=512)
def nhl_final_scores(home: float, away: float, c: SportCalibration,
                     regulation: bool = False) -> dict[tuple[int, int], float]:
    """Probabilidad de cada marcador final, con red vacia, empate tardio y prorroga.

    Medido en 1,595 partidos: con Poisson puro el +2.5 decia 84.7 % y ocurria 80.6 %.
    """
    def goals(rate: float) -> list[float]:
        rate = max(rate - c.late_goals, 0.5)
        p = [exp(-rate)]
        for k in range(1, NHL_MAX_GOALS):
            p.append(p[-1] * rate / k)
        return p

    final: dict[tuple[int, int], float] = {}

    def add(h: int, a: int, p: float) -> None:
        final[h, a] = final.get((h, a), 0.0) + p

    def tie(goals_each: int, p: float) -> None:     # la prorroga vale un gol, mitad y mitad
        if regulation:
            return add(goals_each, goals_each, p)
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
                tie(max(h, a), p * c.late_tie)
                add(h + up[0], a + up[1], p * c.empty_net_one)
                add(h, a, p * (1 - c.late_tie - c.empty_net_one))
            elif lead == 2:
                add(h + up[0], a + up[1], p * c.empty_net_two)
                add(h, a, p * (1 - c.empty_net_two))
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
    calibration: SportCalibration

    @property
    def margin(self) -> float:
        return self.home_score - self.away_score

    @property
    def total(self) -> float:
        return self.home_score + self.away_score

    def _hockey(self, predicate) -> float:
        return sum(p for (h, a), p in nhl_final_scores(
            self.home_score, self.away_score, self.calibration).items()
                   if predicate(h, a))

    def _regulation(self, predicate) -> float:
        if self.sport != "nhl":
            raise ValueError("el total sin prorroga solo se modela en NHL")
        return sum(p for (h, a), p in nhl_final_scores(
            self.home_score, self.away_score, self.calibration, True).items() if predicate(h + a))

    def regulation_over(self, line: float) -> float:
        """P(mas) en los 60 minutos: la escalera "Total" de appuesta.do no cuenta la prorroga."""
        return self._regulation(lambda t: t > line)

    def regulation_under(self, line: float) -> float:
        return self._regulation(lambda t: t < line)

    def covers(self, team: str, handicap: float) -> float:
        """P(el equipo cubre su propio handicap). Con 0 es ganar el partido."""
        if team not in (self.home, self.away):
            raise ValueError(f"{team} no juega este partido")
        sign = 1 if team == self.home else -1
        if self.sport == "nhl":
            return self._hockey(lambda h, a: sign * (h - a) + handicap > 0)
        return _cdf((sign * self.margin + handicap) / self.calibration.margin_sd)

    def over(self, line: float) -> float:
        if self.sport == "nhl":
            return self._hockey(lambda h, a: h + a > line)
        return 1 - _cdf((line - self.total) / self.calibration.total_sd)

    def under(self, line: float) -> float:
        if self.sport == "nhl":
            return self._hockey(lambda h, a: h + a < line)
        return 1 - self.over(line)


def project(sport: str, home: TeamForm, away: TeamForm, league_average: float, *,
            absences: dict[str, list[AbsenceImpact]],
            market_handicap: float | None = None, prices_observed: bool = False,
            calibration: SportCalibration | None = None) -> Projection:
    """Proyecta un partido. Falla si falta revisar las bajas de algun equipo."""
    missing = [t.name for t in (home, away) if t.name not in absences]
    if missing:
        raise ValueError(f"faltan las bajas de: {', '.join(missing)}")
    c = calibration or CALIBRATION[sport]

    def rate(points: float, games: int, prior: float) -> float:
        start = league_average * (1 + c.carry * (prior - 1))
        return (points + c.shrink_games * start) / (games + c.shrink_games)

    def side(t: TeamForm) -> tuple[float, float]:
        return (rate(t.scored, t.games, t.prior_scored) + sum(x.scored for x in absences[t.name]),
                rate(t.allowed, t.games, t.prior_allowed) + sum(x.allowed for x in absences[t.name]))

    (ha, hd), (aa, ad) = side(home), side(away)
    shift = (c.home_advantage + c.back_to_back * (away.back_to_back - home.back_to_back)) / 2
    h, a = ha * ad / league_average + shift, aa * hd / league_average - shift
    agrees = None
    if market_handicap is not None:
        agrees = not compare_to_market(h - a, market_handicap).suspicious
    return Projection(sport, home.name, away.name, h, a, Provenance(
        injuries_checked=True, prices_observed=prices_observed,
        model_agrees_with_market=agrees, measured_error=True), c)
