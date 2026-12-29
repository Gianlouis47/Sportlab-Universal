"""Modelo Poisson del libro MODELO_POISSON_25-26.xlsx, portado sin cambiar su lógica.

Entradas del libro (y únicas que usa este módulo), por equipo y por condición
(local / visitante): partidos jugados, goles a favor y goles en contra.

Fórmulas del libro:
    x̄ local      = GF local / PJ local            (CALCULADORA!C4)
    x̄ visitante  = GF visita / PJ visita          (CALCULADORA!E4)
    FD local      = (GC local / PJ local)   / promedio liga GC local    (C5)
    FD visitante  = (GC visita / PJ visita) / promedio liga GC visita   (E5)
    λ local       = x̄ local * FD visitante                              (C6)
    λ visitante   = x̄ visitante * FD local                              (E6)

La matriz de marcadores es el producto de dos Poisson independientes. El libro
la corta en 6 goles por equipo; `max_goals=6` reproduce esa versión exacta y
`max_goals=MAX_GOALS_EXACT` evita el sesgo de truncamiento.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple
from math import exp, factorial
from typing import Mapping

WORKBOOK_MAX_GOALS = 6
MAX_GOALS_EXACT = 20


@dataclass(frozen=True)
class VenueRecord:
    games: float
    goals_for: float
    goals_against: float

    def __post_init__(self) -> None:
        if self.games <= 0:
            raise ValueError("games must be positive")
        if self.goals_for < 0 or self.goals_against < 0:
            raise ValueError("goals cannot be negative")

    @property
    def attack(self) -> float:
        return self.goals_for / self.games

    @property
    def conceded(self) -> float:
        return self.goals_against / self.games


@dataclass(frozen=True)
class TeamSplit:
    home: VenueRecord
    away: VenueRecord

    @classmethod
    def season_only(cls, games: float, goals_for: float, goals_against: float) -> "TeamSplit":
        """Equipo sin desglose local/visita: se usa el mismo registro en ambas condiciones."""
        record = VenueRecord(games, goals_for, goals_against)
        return cls(home=record, away=record)


@dataclass(frozen=True)
class LeagueAverages:
    home_goals_for: float
    home_goals_against: float
    away_goals_for: float
    away_goals_against: float


@dataclass(frozen=True)
class ExpectedGoals:
    home_attack: float
    away_attack: float
    home_defense_factor: float
    away_defense_factor: float
    home: float
    away: float


@dataclass(frozen=True)
class ScoreMatrix:
    cells: tuple[tuple[float, ...], ...]  # cells[home_goals][away_goals]

    @property
    def size(self) -> int:
        return len(self.cells)

    @property
    def total_mass(self) -> float:
        return sum(sum(row) for row in self.cells)

    def probability(self, predicate) -> float:
        return sum(
            p
            for h, row in enumerate(self.cells)
            for a, p in enumerate(row)
            if predicate(h, a)
        )


@dataclass(frozen=True)
class MatchMarkets:
    home_win: float
    draw: float
    away_win: float
    btts_yes: float
    btts_no: float
    over: Mapping[float, float]
    under: Mapping[float, float]

    @property
    def double_chance_1x(self) -> float:
        return self.home_win + self.draw

    @property
    def double_chance_12(self) -> float:
        return self.home_win + self.away_win

    @property
    def double_chance_x2(self) -> float:
        return self.draw + self.away_win


def league_averages(teams: Mapping[str, TeamSplit]) -> LeagueAverages:
    if not teams:
        raise ValueError("teams is empty")
    home_games = sum(t.home.games for t in teams.values())
    away_games = sum(t.away.games for t in teams.values())
    return LeagueAverages(
        home_goals_for=sum(t.home.goals_for for t in teams.values()) / home_games,
        home_goals_against=sum(t.home.goals_against for t in teams.values()) / home_games,
        away_goals_for=sum(t.away.goals_for for t in teams.values()) / away_games,
        away_goals_against=sum(t.away.goals_against for t in teams.values()) / away_games,
    )


def expected_goals(home: TeamSplit, away: TeamSplit, league: LeagueAverages) -> ExpectedGoals:
    home_attack = home.home.attack
    away_attack = away.away.attack
    home_defense_factor = home.home.conceded / league.home_goals_against
    away_defense_factor = away.away.conceded / league.away_goals_against
    return ExpectedGoals(
        home_attack=home_attack,
        away_attack=away_attack,
        home_defense_factor=home_defense_factor,
        away_defense_factor=away_defense_factor,
        home=home_attack * away_defense_factor,
        away=away_attack * home_defense_factor,
    )


def poisson_pmf(k: int, lam: float) -> float:
    return exp(-lam) * lam**k / factorial(k)


def score_matrix(lambda_home: float, lambda_away: float, max_goals: int = MAX_GOALS_EXACT) -> ScoreMatrix:
    if lambda_home <= 0 or lambda_away <= 0:
        raise ValueError("expected goals must be positive")
    home = [poisson_pmf(k, lambda_home) for k in range(max_goals + 1)]
    away = [poisson_pmf(k, lambda_away) for k in range(max_goals + 1)]
    return ScoreMatrix(tuple(tuple(h * a for a in away) for h in home))


def markets(
    matrix: ScoreMatrix,
    over_lines: tuple[float, ...] = (0.5, 1.5, 2.5, 3.5, 4.5),
) -> MatchMarkets:
    """Mercados del libro. Over = masa de la matriz menos P(total <= línea), como en POISSON!I18:I22."""
    mass = matrix.total_mass
    over = {
        line: mass - matrix.probability(lambda h, a, line=line: h + a <= line)
        for line in over_lines
    }
    btts_yes = matrix.probability(lambda h, a: h >= 1 and a >= 1)
    return MatchMarkets(
        home_win=matrix.probability(lambda h, a: h > a),
        draw=matrix.probability(lambda h, a: h == a),
        away_win=matrix.probability(lambda h, a: h < a),
        btts_yes=btts_yes,
        btts_no=1 - btts_yes,
        over=over,
        under={line: 1 - p for line, p in over.items()},
    )


def real_odds(probability: float) -> float:
    return 1 / probability


def value(probability: float, platform_odds: float) -> float:
    """Columna VALUE del libro: (prob * cuota) - 1."""
    return probability * platform_odds - 1


# --- Lecturas derivadas de la misma matriz (no agregan entradas nuevas) -----------------


class MarginCover(NamedTuple):
    """Resultado de un hándicap. Los nombres impiden invertir los lados."""
    home_covers: float
    away_covers: float


def margin_cover(matrix: ScoreMatrix, goals: int) -> MarginCover:
    """P(local gana por >= goals) y P(visitante evita perder por >= goals) en tiempo reglamentario.

    Con goals=2 es la línea -1.5 / +1.5. Un empate que se define en prórroga o
    shootout se gana por 1 gol, por lo que nunca cubre -1.5: el cálculo es exacto.
    """
    home_covers = matrix.probability(lambda h, a: h - a >= goals)
    return MarginCover(home_covers, 1 - home_covers)


REGULATION_TIE_RATE = 0.2238
"""Fraccion de partidos que pasan del tiempo reglamentario: 1778 de 7945, y la
tasa es estable temporada a temporada (20.6% a 25.0% por temporada).

Importa porque en los DOS desenlaces se suma exactamente un gol al total: el
gol de la prorroga es real, y una victoria en penales acredita un gol al
ganador. Por eso GF/GA de las tablas, que incluyen penales, van 0.22 goles por
encima del total de tiempo reglamentario.
"""


def final_total_probabilities(matrix: ScoreMatrix, line: float) -> TotalProbabilities:
    """Total INCLUYENDO prorroga y penales, a partir de una matriz de reglamentario.

    La casa publica los dos mercados por separado y no son el mismo: la
    escalera alterna de NHL es de tiempo reglamentario, mientras que el mercado
    "incl. prorroga" es otro. Comparar una proyeccion que incluye prorroga
    contra la escalera de reglamentario infla todos los "mas", que es lo que
    pasaba el 28-dic-2026.

    El gol extra no es un desplazamiento fijo de la media: solo ocurre cuando
    el partido llega empatado, y eso la matriz ya lo sabe. Un empate en
    reglamentario siempre se resuelve, asi que suma exactamente un gol.
    """
    empate = matrix.probability(lambda h, a: h == a)
    # Sin empate el total final es el de reglamentario; con empate, uno mas.
    over = (matrix.probability(lambda h, a: h != a and h + a > line)
            + matrix.probability(lambda h, a: h == a and h + a + 1 > line))
    under = (matrix.probability(lambda h, a: h != a and h + a < line)
             + matrix.probability(lambda h, a: h == a and h + a + 1 < line))
    push = (matrix.probability(lambda h, a: h != a and h + a == line)
            + matrix.probability(lambda h, a: h == a and h + a + 1 == line))
    del empate
    return TotalProbabilities(over, under, push)


def regulation_rates(lambda_home: float, lambda_away: float,
                     tolerance: float = 1e-10) -> ExpectedGoals:
    """Baja unos goles esperados que INCLUYEN prorroga a tiempo reglamentario.

    GF/GA de las tablas incluyen los goles acreditados en penales, asi que un
    lambda calculado con ellos describe el total final, no el de reglamentario.
    Esta funcion busca el factor de escala s tal que, con lambdas s*lambda, el
    total esperado de reglamentario MAS la probabilidad de empate vuelva a dar
    el total original. Es una busqueda binaria sobre s, no una resta fija: la
    probabilidad de empate depende de los propios lambdas.
    """
    if lambda_home <= 0 or lambda_away <= 0:
        raise ValueError("expected goals must be positive")
    objetivo = lambda_home + lambda_away
    bajo, alto = 0.5, 1.0
    for _ in range(200):
        s = (bajo + alto) / 2
        m = score_matrix(lambda_home * s, lambda_away * s)
        final = objetivo * s + m.probability(lambda h, a: h == a)
        if abs(final - objetivo) < tolerance:
            break
        if final > objetivo:
            alto = s
        else:
            bajo = s
    return ExpectedGoals(home_attack=lambda_home, away_attack=lambda_away,
                         home_defense_factor=s, away_defense_factor=s,
                         home=lambda_home * s, away=lambda_away * s)


class HandicapCover(NamedTuple):
    """Quien cubre un handicap, por lado y con nombre.

    Existe porque `margin_cover` solo contesta "gana el local por N o mas", y
    para saber si el FAVORITO cubre +1.5 el que llama tiene que rederivarlo e
    invertir lados a mano. Se hizo mal el 28-dic-2026 al generar los picks:
    salio "EDM +1.5 -> 24.5%", que es P(gana Washington por 2+), no lo que se
    pedia. Se detecto solo porque 24.5% es absurdo para un +1.5.

    Aqui el handicap se da SIEMPRE desde el local, y se devuelven los dos lados
    ya resueltos. Invertirlos deja de ser posible.
    """
    home: float
    away: float
    push: float


def handicap_cover(matrix: ScoreMatrix, home_line: float) -> HandicapCover:
    """Probabilidad de que cada lado cubra, con `home_line` del LOCAL.

    home_line = -1.5 significa que el local da goles; +1.5 que los recibe. El
    empuje solo existe en lineas enteras, igual que en los totales.
    """
    home = matrix.probability(lambda h, a: h - a + home_line > 0)
    away = matrix.probability(lambda h, a: h - a + home_line < 0)
    push = matrix.probability(lambda h, a: h - a + home_line == 0)
    return HandicapCover(home, away, push)


class TotalProbabilities(NamedTuple):
    """Los tres resultados de una línea de total.

    Van con nombre porque desempacar esta tupla al revés da números
    perfectamente verosímiles y el error no se nota: leer `under` donde
    corresponde `push` produce un umbral de rentabilidad equivocado sin que
    nada falle.
    """
    over: float
    under: float
    push: float


def total_goals_probabilities(matrix: ScoreMatrix, line: float) -> TotalProbabilities:
    """Más de, menos de y empuje para una línea; el empuje solo existe en líneas enteras."""
    over = matrix.probability(lambda h, a: h + a > line)
    under = matrix.probability(lambda h, a: h + a < line)
    push = matrix.probability(lambda h, a: h + a == line)
    return TotalProbabilities(over, under, push)


class TwoWayMoneyline(NamedTuple):
    """Moneyline sin empate. Local primero, como en todo el motor."""
    home: float
    away: float


def two_way_moneyline(home_win: float, draw: float, home_share_of_draw: float = 0.5) -> TwoWayMoneyline:
    """Moneyline sin empate (hockey, béisbol): el empate reglamentario se reparte según `home_share_of_draw`.

    Es el único supuesto que el libro no contiene; se declara explícito para poder auditarlo.
    """
    home = home_win + draw * home_share_of_draw
    return TwoWayMoneyline(home, 1 - home)


# --------------------------------------------------------------------------
# Encogimiento de los splits local/visita hacia la temporada completa
# --------------------------------------------------------------------------

# Partidos por condición a los que el split y la temporada pesan igual.
#
# Separar local de visita parte la muestra en dos, y a mitad de temporada deja
# unos 18-20 partidos por condición. Con tasas de ~3 goles, el error estándar
# de cada tasa ronda 0.40, así que diferencias local/visita de 0.7-0.9 goles
# están a 1.3-1.4 errores estándar: no se distinguen del azar. Usar el split
# crudo le cree al ruido; ignorarlo tira información real. El encogimiento
# reparte según cuántos partidos respaldan cada tasa.
#
# El valor sale de una medición publicada, no de una suposición. Jones (2008,
# JQAS) midió una fiabilidad de 0,284 para la ventaja de local específica de
# cada equipo a lo largo de CUATRO temporadas de NBA. Convertido a una sola
# temporada por Spearman-Brown inverso: 0,284 / (4 - 3*0,284) = 0,09.
#
# O sea que de la diferencia local/visita que se observa en una temporada,
# apenas el 9-10% es señal y el resto es ruido. Un cálculo independiente lo
# confirma: con ~41 partidos por condición y una desviación de margen de 13,
# el ruido del diferencial es 13*raiz(2/41) = 2,9 puntos.
#
# Para que el peso del split quede en ~0,10 con unos 19 partidos por
# condición, hace falta k = 19*(1-0,10)/0,10 = 171.
#
# El valor anterior, 20, daba peso 0,49: le creía cinco veces de más al split.
# Swartz y Arce (2014) además no encuentran diferencias significativas de
# ventaja de local entre equipos de NHL, lo que refuerza encoger fuerte.
SHRINKAGE_GAMES = 171.0


def _shrink_rate(split_rate: float, season_rate: float, games: float, k: float) -> float:
    if k < 0:
        raise ValueError("k cannot be negative")
    if k == 0:
        return split_rate
    weight = games / (games + k)
    return weight * split_rate + (1.0 - weight) * season_rate


def shrink_to_season(split: TeamSplit, k: float = SHRINKAGE_GAMES) -> TeamSplit:
    """Acerca las tasas local/visita a la tasa de temporada del propio equipo.

    `k` son los partidos por condición a los que el split y la temporada pesan
    igual. `k=0` deja el split intacto; `k` muy grande equivale a no separar
    por cancha. El reparto conserva los partidos jugados: solo mueve los goles.
    """
    total_games = split.home.games + split.away.games
    season_for = (split.home.goals_for + split.away.goals_for) / total_games
    season_against = (split.home.goals_against + split.away.goals_against) / total_games

    def venue(record: VenueRecord) -> VenueRecord:
        gf = _shrink_rate(record.attack, season_for, record.games, k)
        ga = _shrink_rate(record.conceded, season_against, record.games, k)
        return VenueRecord(record.games, gf * record.games, ga * record.games)

    return TeamSplit(home=venue(split.home), away=venue(split.away))
