"""Ajuste de proyección por bajas: redistribuye los minutos liberados entre los jugadores disponibles.

Motivo: el modelo Poisson/Normal del libro usa PPG de temporada completa, que incluye a jugadores
que hoy no juegan. Con bajas grandes ese promedio sobreestima al equipo. Este módulo no descarta
el partido: lo recalcula con el detalle disponible.

Método declarado:
  1. Ritmo por minuto de cada jugador: ppm = PTS/MIN (igual para REB y AST).
  2. Los minutos de los ausentes se reparten entre los disponibles en proporción a sus minutos
     actuales, con tope por jugador (MAX_MIN) y total del equipo fijo en TEAM_MINUTES.
  3. La producción no escala lineal con los minutos: al subir el uso baja la eficiencia.
     Se aplica (min_nuevo/min_viejo) ** USAGE_EXPONENT con USAGE_EXPONENT < 1.
  4. El total del equipo es la suma de los jugadores disponibles.

Limitación declarada: ajusta el ATAQUE. La defensa (OPP PPG) se deja en su promedio de temporada,
así que un equipo que pierde defensores queda algo mejor valorado de lo que debería.
"""
from dataclasses import dataclass
from typing import NamedTuple

TEAM_MINUTES = 240.0     # 5 jugadores x 48 minutos
MAX_MIN = 38.0           # tope realista de minutos por jugador en un partido regular
USAGE_EXPONENT = 0.90    # rendimientos decrecientes al subir el uso


@dataclass(frozen=True)
class PlayerLine:
    name: str
    games: int
    minutes: float
    points: float
    rebounds: float
    assists: float

    @property
    def pts_per_min(self) -> float:
        return self.points / self.minutes if self.minutes else 0.0

    @property
    def reb_per_min(self) -> float:
        return self.rebounds / self.minutes if self.minutes else 0.0

    @property
    def ast_per_min(self) -> float:
        return self.assists / self.minutes if self.minutes else 0.0


@dataclass(frozen=True)
class ProjectedPlayer:
    name: str
    minutes_before: float
    minutes_after: float
    points: float
    rebounds: float
    assists: float

    @property
    def pra(self) -> float:
        return self.points + self.rebounds + self.assists


def redistribute_minutes(available: list[PlayerLine], team_minutes: float = TEAM_MINUTES,
                         max_min: float = MAX_MIN) -> dict[str, float]:
    """Reparte `team_minutes` entre los disponibles, proporcional a sus minutos, respetando el tope."""
    if not available:
        return {}
    minutes = {p.name: p.minutes for p in available}
    capped: set[str] = set()
    for _ in range(50):
        free = team_minutes - sum(minutes[n] for n in capped)
        base = sum(minutes[n] for n in minutes if n not in capped)
        if base <= 0 or free <= 0:
            break
        scale = free / base
        changed = False
        for n in list(minutes):
            if n in capped:
                continue
            new = minutes[n] * scale
            if new > max_min:
                minutes[n] = max_min
                capped.add(n)
                changed = True
            else:
                minutes[n] = new
        if not changed:
            break
    return minutes


class TeamProjection(NamedTuple):
    """Jugadores proyectados y el total del equipo, con nombre."""
    players: list["ProjectedPlayer"]
    total: float


def project_team(roster: list[PlayerLine], out_names: set[str],
                 usage_exponent: float = USAGE_EXPONENT) -> "TeamProjection":
    """Devuelve la proyección por jugador y el total de puntos del equipo."""
    available = [p for p in roster if p.name not in out_names and p.minutes > 0]
    new_minutes = redistribute_minutes(available)
    projected = []
    for p in available:
        mn = new_minutes[p.name]
        eff = (mn / p.minutes) ** usage_exponent if p.minutes else 0.0
        projected.append(ProjectedPlayer(
            name=p.name,
            minutes_before=p.minutes,
            minutes_after=mn,
            points=p.pts_per_min * p.minutes * eff,
            rebounds=p.reb_per_min * p.minutes * eff,
            assists=p.ast_per_min * p.minutes * eff,
        ))
    return TeamProjection(projected, sum(x.points for x in projected))


def calibration_error(roster: list[PlayerLine], actual_team_ppg: float) -> float:
    """Con el roster completo la proyección debe reproducir el PPG real del equipo.

    Devuelve la diferencia en puntos; sirve para auditar el método antes de usarlo con bajas.
    """
    _, total = project_team(roster, out_names=set())
    return total - actual_team_ppg
