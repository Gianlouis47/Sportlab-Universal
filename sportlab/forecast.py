"""Pronóstico: qué va a ocurrir en un partido. Sin cuotas, sin mercado.

Esta capa no sabe que existen las casas de apuestas, y es a propósito. Mirar el
precio mientras se modela ancla la estimación al mercado: uno termina
explicando la línea en vez de pronosticar el partido.

El precio entra después, en `sportlab.markets`, como filtro automático sobre un
pronóstico ya hecho. Así el esfuerzo va a predecir bien, que es lo único que se
puede mejorar con trabajo.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import erf, sqrt

from sportlab.sports.nba.scoring import (
    MARGIN_SD, TOTAL_SD, ExpectedPoints, TeamScoring, expected_points, league_scoring_average,
)
from sportlab.sports.nhl.poisson import (
    ScoreMatrix, margin_cover, markets, score_matrix, total_goals_probabilities, two_way_moneyline,
)


@dataclass(frozen=True)
class GameForecast:
    """Lo que el modelo espera del partido."""
    home: str
    away: str
    expected_home: float
    expected_away: float
    likeliest_score: tuple[int, int]
    home_win_regulation: float
    draw_regulation: float
    away_win_regulation: float
    home_win_including_ot: float
    expected_total: float
    total_range_68: tuple[int, int]
    both_score: float
    cover: dict[float, float] = field(default_factory=dict)
    totals: dict[float, float] = field(default_factory=dict)

    def summary(self) -> str:
        h, a = self.home, self.away
        lh, la = self.likeliest_score
        lo, hi = self.total_range_68
        lines = [
            f"{self.away} @ {self.home}",
            f"  Goles esperados      {h} {self.expected_home:.2f} - {self.expected_away:.2f} {a}",
            f"  Marcador más probable  {h} {lh} - {la} {a}",
            f"  Gana {h:<4}            {self.home_win_including_ot:.1%}   (en 60': {self.home_win_regulation:.1%})",
            f"  Gana {a:<4}            {1 - self.home_win_including_ot:.1%}   (en 60': {self.away_win_regulation:.1%})",
            f"  Empate en 60'        {self.draw_regulation:.1%}",
            f"  Total esperado       {self.expected_total:.2f} goles",
            f"  Lo normal            entre {lo} y {hi} goles (2 de cada 3 veces)",
            f"  Ambos anotan         {self.both_score:.1%}",
        ]
        if self.cover:
            lines.append("  Cubre el hándicap:")
            for ln in sorted(self.cover):
                lines.append(f"      {h} {ln:+.1f}        {self.cover[ln]:.1%}")
        if self.totals:
            lines.append("  Pasa de:")
            for ln in sorted(self.totals):
                lines.append(f"      {ln:>5.1f} goles     {self.totals[ln]:.1%}")
        return "\n".join(lines)


def _likeliest(matrix: ScoreMatrix) -> tuple[int, int]:
    best, score = -1.0, (0, 0)
    for h, row in enumerate(matrix.cells):
        for a, p in enumerate(row):
            if p > best:
                best, score = p, (h, a)
    return score


def _central_range(matrix: ScoreMatrix, mass: float = 0.68) -> tuple[int, int]:
    """El intervalo más corto de totales que acumula `mass` de probabilidad."""
    dist: dict[int, float] = {}
    for h, row in enumerate(matrix.cells):
        for a, p in enumerate(row):
            dist[h + a] = dist.get(h + a, 0.0) + p
    totals = sorted(dist)
    best = (totals[0], totals[-1])
    width = len(totals)
    for i, lo in enumerate(totals):
        acc = 0.0
        for j in range(i, len(totals)):
            acc += dist[totals[j]]
            if acc >= mass:
                if totals[j] - lo < width:
                    width, best = totals[j] - lo, (lo, totals[j])
                break
    return best


def forecast_hockey(
    home: str,
    away: str,
    expected_home: float,
    expected_away: float,
    handicaps: tuple[float, ...] = (-2.5, -1.5, 1.5, 2.5),
    totals: tuple[float, ...] = (4.5, 5.5, 6.5, 7.5),
    home_share_of_draw: float = 0.5,
) -> GameForecast:
    """Pronóstico de un partido de hockey a partir de los goles esperados.

    `home_share_of_draw` reparte el empate reglamentario entre los dos equipos
    para el ganador con prórroga. Es el único supuesto que el modelo no deduce,
    y por eso va explícito.
    """
    matrix = score_matrix(expected_home, expected_away, 16)
    mk = markets(matrix)
    p_home_ot, _ = two_way_moneyline(mk.home_win, mk.draw, home_share_of_draw)
    reversed_matrix = score_matrix(expected_away, expected_home, 16)

    cover: dict[float, float] = {}
    for line in handicaps:
        goals = int(abs(line) + 0.5)
        if line < 0:
            cover[line] = margin_cover(matrix, goals)[0]
        else:
            cover[line] = 1.0 - margin_cover(reversed_matrix, goals)[0]

    return GameForecast(
        home=home, away=away,
        expected_home=expected_home, expected_away=expected_away,
        likeliest_score=_likeliest(matrix),
        home_win_regulation=mk.home_win,
        draw_regulation=mk.draw,
        away_win_regulation=mk.away_win,
        home_win_including_ot=p_home_ot,
        expected_total=expected_home + expected_away,
        total_range_68=_central_range(matrix),
        both_score=mk.btts_yes,
        cover=cover,
        totals={ln: total_goals_probabilities(matrix, ln)[0] for ln in totals},
    )


# --------------------------------------------------------------------------
# Baloncesto
# --------------------------------------------------------------------------

def _normal_cdf(x: float, mean: float, sd: float) -> float:
    if sd <= 0:
        raise ValueError("sd must be positive")
    return 0.5 * (1.0 + erf((x - mean) / (sd * sqrt(2.0))))


@dataclass(frozen=True)
class BasketballForecast:
    """Lo que el modelo espera de un partido de baloncesto.

    No hay empate: la NBA juega prórroga hasta desempatar, así que la
    probabilidad de ganar del local y la del visitante suman 1.
    """
    home: str
    away: str
    expected_home: float
    expected_away: float
    home_advantage: float
    home_win: float
    expected_margin: float
    expected_total: float
    margin_range_68: tuple[float, float]
    total_range_68: tuple[float, float]
    cover: dict[float, float] = field(default_factory=dict)
    totals: dict[float, float] = field(default_factory=dict)

    @property
    def away_win(self) -> float:
        return 1.0 - self.home_win

    @property
    def likeliest_winner(self) -> str:
        return self.home if self.home_win >= 0.5 else self.away

    def summary(self) -> str:
        h, a = self.home, self.away
        mlo, mhi = self.margin_range_68
        tlo, thi = self.total_range_68
        lines = [
            f"{a} @ {h}",
            f"  Puntos esperados     {h} {self.expected_home:.1f} - {self.expected_away:.1f} {a}",
            f"  Ventaja de local     {self.home_advantage:+.2f} al margen",
            f"  Gana {h:<4}            {self.home_win:.1%}",
            f"  Gana {a:<4}            {self.away_win:.1%}",
            f"  Margen esperado      {h} {self.expected_margin:+.1f}",
            f"  Lo normal            entre {mlo:+.0f} y {mhi:+.0f} (2 de cada 3 veces)",
            f"  Total esperado       {self.expected_total:.1f} puntos",
            f"  Lo normal            entre {tlo:.0f} y {thi:.0f} puntos",
        ]
        if self.cover:
            lines.append("  Cubre el hándicap:")
            for ln in sorted(self.cover):
                lines.append(f"      {h} {ln:+.1f}       {self.cover[ln]:.1%}")
        if self.totals:
            lines.append("  Pasa de:")
            for ln in sorted(self.totals):
                lines.append(f"      {ln:>6.1f} puntos   {self.totals[ln]:.1%}")
        return "\n".join(lines)


def forecast_basketball(
    home: str,
    away: str,
    expected: ExpectedPoints,
    handicaps: tuple[float, ...] = (),
    totals: tuple[float, ...] = (),
    margin_sd: float = MARGIN_SD,
    total_sd: float = TOTAL_SD,
) -> BasketballForecast:
    """Pronóstico de un partido de baloncesto a partir de los puntos esperados.

    El margen y el total se modelan como normales independientes. Son
    aproximaciones: el margen real tiene colas algo más pesadas y el total
    correlaciona con el ritmo. Las desviaciones van como parámetro para que se
    puedan calibrar cuando el libro de picks acumule marcadores finales.

    Un hándicap negativo es el que da el local (gana por más de esa cantidad);
    uno positivo es el que recibe. Las líneas de la NBA son casi siempre
    medias, así que no hay empuje; si llega una entera, se trata como cubrir
    estrictamente.
    """
    margin = expected.margin
    total = expected.total

    # P(ganar) = P(margen > 0). Con línea en .5 no hay empate posible.
    home_win = 1.0 - _normal_cdf(0.5, margin, margin_sd)

    cover = {
        line: 1.0 - _normal_cdf(-line, margin, margin_sd)
        for line in handicaps
    }
    over = {
        line: 1.0 - _normal_cdf(line, total, total_sd)
        for line in totals
    }

    return BasketballForecast(
        home=home, away=away,
        expected_home=expected.home, expected_away=expected.away,
        home_advantage=expected.home_advantage,
        home_win=home_win,
        expected_margin=margin,
        expected_total=total,
        margin_range_68=(margin - margin_sd, margin + margin_sd),
        total_range_68=(total - total_sd, total + total_sd),
        cover=cover,
        totals=over,
    )


def forecast_basketball_from_teams(
    home_name: str,
    away_name: str,
    teams: dict[str, TeamScoring],
    handicaps: tuple[float, ...] = (),
    totals: tuple[float, ...] = (),
    **kwargs,
) -> BasketballForecast:
    """Atajo: calcula el promedio de la liga y pronostica en un solo paso."""
    league = league_scoring_average(teams)
    expected = expected_points(teams[home_name], teams[away_name], league,
                               **{k: kwargs.pop(k) for k in ("home_advantage",) if k in kwargs})
    return forecast_basketball(home_name, away_name, expected, handicaps, totals, **kwargs)
