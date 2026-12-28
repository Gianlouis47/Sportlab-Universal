"""Puntos esperados de un partido de baloncesto.

Dos diferencias con el hockey, y las dos obligan a un modelo distinto:

1. El marcador es alto (más de 100 por equipo), así que la distribución de
   puntos es aproximadamente normal, no de Poisson. Usar Poisson aquí
   subestimaría la dispersión: Poisson impone sigma = raiz(media), unos 10.6
   puntos para una media de 112, cuando la dispersión real ronda los 12-13.

2. La ventaja de local es grande y medible, al contrario que en hockey. No
   incluirla sesga todos los partidos parejos hacia el visitante.

La fuerza de cada equipo se calcula igual que en el modelo de hockey: ataque
propio por factor defensivo del rival, normalizado por el promedio de la liga.
"""
from __future__ import annotations

from dataclasses import dataclass

# Medido en la temporada 2026-27 sobre 952 partidos: los locales promedian
# 115.19 puntos y los visitantes 113.27. La diferencia, 1.92 puntos, es la
# ventaja de local en el MARGEN. Repartida sobre la media neutral son 0.96
# puntos a favor del local y 0.96 en contra del visitante.
#
# Es notablemente menor que los 3-4 puntos que se repiten como regla general:
# la ventaja viene cayendo y lleva ocho temporadas por debajo del 60% de
# victorias locales. Por eso el valor va aquí como constante con fuente y
# fecha, y no enterrado en el código.
HOME_ADVANTAGE_MARGIN = 1.92

# Dispersión del error del modelo. Son PISOS, no estimaciones optimistas.
#
# El mercado de cierre de NBA yerra el margen con una desviación de 13,2 (RMSE
# medido sobre ~3.600 partidos recientes) y el total con ~18,0 (RMSE 17,9-18,2
# en 2021-23; error absoluto medio de 14,4 puntos sobre 9.508 partidos
# 2018-2026). Un modelo propio no puede errar menos que el mercado.
#
# La desviación correcta para un modelo propio es mayor que la del mercado:
#
#     sigma_modelo^2 = sigma_mercado^2 + Var(modelo - mercado)
#
# Con una diferencia típica de 5 puntos contra el cierre en totales y 3 en
# margen, eso da 18,7 y 13,5. Esos son los valores de abajo.
#
# ADVERTENCIA CONTRA UN ERROR TENTADOR: si el error medido sobre pocos picks
# sale menor que estos números, NO hay que bajarlos. El 27-dic el error medio
# fue 12,8 puntos sobre 12 partidos, que implicaría una desviación de 16 y
# sería mejor que el mercado: con esa muestra está a menos de un error
# estándar del mercado y es compatible con azar. Bajar la desviación hace las
# probabilidades más extremas, que es justo el defecto que ya tiene el motor.
MARGIN_SD = 13.5
TOTAL_SD = 18.5


@dataclass(frozen=True)
class TeamScoring:
    """Producción ofensiva y defensiva de un equipo en la temporada."""
    games: int
    points_for: float
    points_against: float

    def __post_init__(self) -> None:
        if self.games <= 0:
            raise ValueError("games must be positive")
        if self.points_for < 0 or self.points_against < 0:
            raise ValueError("points cannot be negative")

    @classmethod
    def from_per_game(cls, games: int, points_for_pg: float, points_against_pg: float) -> "TeamScoring":
        """Construye desde promedios por partido, que es como los publican."""
        return cls(games=games,
                   points_for=points_for_pg * games,
                   points_against=points_against_pg * games)

    @property
    def attack(self) -> float:
        return self.points_for / self.games

    @property
    def conceded(self) -> float:
        return self.points_against / self.games


@dataclass(frozen=True)
class ExpectedPoints:
    home_attack: float
    away_attack: float
    home_defense_factor: float
    away_defense_factor: float
    home: float
    away: float
    home_advantage: float

    @property
    def neutral_margin(self) -> float:
        """El margen que habría en cancha neutral."""
        return self.margin - self.home_advantage

    @property
    def margin(self) -> float:
        return self.home - self.away

    @property
    def total(self) -> float:
        return self.home + self.away


def league_scoring_average(teams: dict[str, TeamScoring]) -> float:
    """Puntos concedidos por partido en el promedio de la liga.

    Pondera por partidos jugados, no por equipo: los equipos no han jugado la
    misma cantidad de partidos y un promedio simple de promedios sesgaría el
    resultado hacia los que menos han jugado.
    """
    if not teams:
        raise ValueError("teams is empty")
    games = sum(t.games for t in teams.values())
    return sum(t.points_against for t in teams.values()) / games


def expected_points(
    home: TeamScoring,
    away: TeamScoring,
    league_average: float,
    home_advantage: float = HOME_ADVANTAGE_MARGIN,
) -> ExpectedPoints:
    """Puntos esperados de cada equipo, con la ventaja de local repartida.

    `home_advantage` es la ventaja en el MARGEN. Se reparte en mitades sobre la
    media neutral, igual que la miden los datos de los que sale: la mitad se
    suma al local y la mitad se resta al visitante. Pasar 0.0 da el partido en
    cancha neutral.
    """
    if league_average <= 0:
        raise ValueError("league_average must be positive")

    home_attack = home.attack
    away_attack = away.attack
    home_defense_factor = home.conceded / league_average
    away_defense_factor = away.conceded / league_average

    half = home_advantage / 2.0
    return ExpectedPoints(
        home_attack=home_attack,
        away_attack=away_attack,
        home_defense_factor=home_defense_factor,
        away_defense_factor=away_defense_factor,
        home=home_attack * away_defense_factor + half,
        away=away_attack * home_defense_factor - half,
        home_advantage=home_advantage,
    )
