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
