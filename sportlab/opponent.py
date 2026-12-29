"""Contra quién jugó: fuerza de calendario y suerte en partidos cerrados.

Dos preguntas que ningún promedio de temporada responde y que cambian el número:

1. **¿Contra quién?** Anotar 115 contra las peores defensas no es anotar 115
   contra las mejores. Un promedio crudo mide al equipo Y a su calendario
   juntos, sin separarlos. Los Dolphins de 2023 son el caso de manual: 10-1
   contra equipos que no llegaron a playoffs y 1-7 contra los que sí.

2. **¿Cuánto de ese récord es suerte?** Los partidos decididos por un solo
   marcador se parecen mucho a una moneda. El equipo que gana todos los
   apretados tiene un récord que su diferencia de puntos no respalda, y esa
   brecha se cierra sola. La expectativa pitagórica la mide.

Ninguna de las dos estaba en el motor. Los modelos de NHL y NBA usaban tasas
crudas, es decir, tasas contaminadas por el calendario.
"""
from __future__ import annotations

from dataclasses import dataclass

# Exponente pitagórico por deporte. No son invención: cada uno sale de ajustar
# la curva récord-contra-diferencia en su propio deporte, y difieren porque
# difiere cuánto marcador hay por partido. Más marcador, exponente más alto.
PYTHAGOREAN_EXPONENT = {
    "mlb": 1.83,   # Bill James, con carreras
    "nfl": 2.37,   # con puntos
    "nhl": 2.00,   # con goles
    "nba": 14.00,  # Morey, con puntos: el marcador alto lo empuja muy arriba
}


@dataclass(frozen=True)
class OpponentFaced:
    """Un rival enfrentado y lo que ese rival concede, para pesar el calendario."""
    name: str
    concedes_per_game: float

    def __post_init__(self) -> None:
        if self.concedes_per_game < 0:
            raise ValueError("concedes_per_game cannot be negative")


def schedule_factor(opponents: list[OpponentFaced], league_average: float) -> float:
    """Qué tan flojo o duro fue el calendario, como factor multiplicativo.

    Mayor que 1 significa que los rivales enfrentados concedían más que la
    liga: calendario flojo, y la producción del equipo está inflada.
    """
    if not opponents:
        raise ValueError("opponents is empty")
    if league_average <= 0:
        raise ValueError("league_average must be positive")
    faced = sum(o.concedes_per_game for o in opponents) / len(opponents)
    return faced / league_average


def adjust_for_schedule(raw_rate: float, opponents: list[OpponentFaced],
                        league_average: float) -> float:
    """Quita del promedio la parte que explica el calendario, no el equipo.

    Es la fórmula del libro aplicada hacia atrás: si la producción esperada es
    propia x factor del rival, entonces la producción propia real es la
    observada dividida por el factor del calendario que ya enfrentó.
    """
    factor = schedule_factor(opponents, league_average)
    if factor <= 0:
        raise ValueError("schedule factor collapsed to zero")
    return raw_rate / factor


@dataclass(frozen=True)
class LuckProfile:
    """Cuánto del récord sostiene la diferencia de puntos, y cuánto no."""
    actual_win_pct: float
    expected_win_pct: float
    sport: str

    @property
    def luck(self) -> float:
        """Positivo: gana más de lo que su diferencia explica. Tiende a bajar."""
        return self.actual_win_pct - self.expected_win_pct

    @property
    def overperforming(self) -> bool:
        return self.luck > 0.05

    @property
    def underperforming(self) -> bool:
        return self.luck < -0.05

    def line(self) -> str:
        estado = ("por encima de lo que sostiene" if self.overperforming else
                  "por debajo de lo que sostiene" if self.underperforming else
                  "en linea con")
        return (f"{self.actual_win_pct:.3f} real vs {self.expected_win_pct:.3f} esperado "
                f"({self.luck:+.3f}) — {estado} su diferencia")


def pythagorean_win_pct(points_for: float, points_against: float, sport: str) -> float:
    """Porcentaje de victorias que la diferencia de marcador sostiene."""
    key = sport.lower()
    if key not in PYTHAGOREAN_EXPONENT:
        raise ValueError(f"sport must be one of {sorted(PYTHAGOREAN_EXPONENT)}")
    if points_for < 0 or points_against < 0:
        raise ValueError("points cannot be negative")
    if points_for == 0 and points_against == 0:
        raise ValueError("no scoring recorded")
    k = PYTHAGOREAN_EXPONENT[key]
    pf, pa = points_for**k, points_against**k
    return pf / (pf + pa)


def luck_profile(wins: float, losses: float, points_for: float,
                 points_against: float, sport: str) -> LuckProfile:
    """Compara el récord real contra el que la diferencia de marcador sostiene."""
    games = wins + losses
    if games <= 0:
        raise ValueError("no games played")
    return LuckProfile(
        actual_win_pct=wins / games,
        expected_win_pct=pythagorean_win_pct(points_for, points_against, sport),
        sport=sport.lower(),
    )


@dataclass(frozen=True)
class Absence:
    """Una baja, con cuántos partidos lleva fuera.

    `games_missed` decide si hay que ajustar o no, y es la distinción que el
    motor no hacía: una baja de hace quince partidos YA está dentro de los
    promedios del equipo. Restarle sus puntos otra vez la cuenta dos veces.
    """
    player: str
    per_game_contribution: float
    games_missed: int

    def __post_init__(self) -> None:
        if self.games_missed < 0:
            raise ValueError("games_missed cannot be negative")
        if self.per_game_contribution < 0:
            raise ValueError("contribution cannot be negative")


# Partidos tras los cuales la ausencia ya está absorbida por los promedios del
# equipo. Por encima de esto, el equipo ya reorganizó minutos y roles, y los
# números recientes lo reflejan. NO está calibrado: 10 es el umbral que usa la
# práctica común, y calibrarlo exige medir cuándo deja de caer el rendimiento
# tras una baja.
ABSORBED_AFTER_GAMES = 10


def new_absences(absences: list[Absence],
                 absorbed_after: int = ABSORBED_AFTER_GAMES) -> list[Absence]:
    """Solo las bajas que los promedios todavía no absorbieron."""
    return [a for a in absences if a.games_missed < absorbed_after]


def contribution_to_subtract(absences: list[Absence],
                             absorbed_after: int = ABSORBED_AFTER_GAMES) -> float:
    """Cuánta producción hay que descontar, sin contar dos veces lo ya absorbido."""
    return sum(a.per_game_contribution for a in new_absences(absences, absorbed_after))
