"""Anotar una línea de la casa sin poder equivocarse de lado.

Por qué existe
-------------
El 28-dic-2026, leyendo la pantalla de appuesta.do, anoté "LA +1.5 a +105"
cuando la casa publicaba "LA −1.5 a +105". Los Ángeles era favorito a −250:
nunca iba a estar RECIBIENDO goles a dinero positivo. El resultado fue una
ventaja calculada de +28.2 puntos, que no existe.

Se detectó porque +28 puntos es absurdo. Esa suerte no es un método, y es la
tercera vez en el día que un número imposible delata un error de lados.

Los dos anteriores se arreglaron en el código haciendo que la función
devolviera la respuesta con nombre. Este no se puede arreglar así, porque
ocurre ANTES del código: al copiar de una pantalla. Lo que sí se puede es
comprobar que lo copiado sea coherente consigo mismo.

La comprobación, y por qué siempre vale
---------------------------------------
Una línea de dos vías publica cuatro precios: el ganador de cada lado y el
hándicap de cada lado. No son independientes, y las relaciones entre ellos se
cumplen SIEMPRE, en cualquier deporte y en cualquier casa:

1. Los dos hándicaps son opuestos: si uno da 1.5, el otro recibe 1.5.
2. El que DA goles es el favorito en el ganador. Una casa no pide que el
   perdedor esperado gane por dos.
3. Dar goles es más difícil que ganar: su precio implica MENOS probabilidad
   que su propio ganador.
4. Recibir goles es más fácil que ganar: su precio implica MÁS probabilidad
   que su propio ganador.

La tercera y la cuarta son las que cazan el error que cometí: anotar "LA +1.5
a +105" junto a "LA −250" dice que recibir goles (48.8%) es menos probable que
ganar el partido (71.4%), y eso no puede ser.

Esto NO valida que los números sean los de hoy, ni que sean del partido
correcto. Valida que sean internamente posibles, que es exactamente el error
que se comete al copiar de una pantalla.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from sportlab.markets.pricing import implied_probability

MIN_FAVOURITE_GAP = 0.0
"""Cuánta ventaja de probabilidad define al favorito. Cero: basta con estar
por encima. Un partido parejo de verdad no dispara el aviso porque los dos
hándicaps serían simétricos y la regla 2 no se activa."""


@dataclass(frozen=True)
class RecordedSide:
    """Un lado tal como lo publica la casa, copiado de la pantalla."""
    team: str
    moneyline: int
    handicap: float
    handicap_odds: int

    @property
    def gives_goals(self) -> bool:
        """Da ventaja: hándicap negativo."""
        return self.handicap < 0

    @property
    def moneyline_probability(self) -> float:
        return implied_probability(self.moneyline)

    @property
    def handicap_probability(self) -> float:
        return implied_probability(self.handicap_odds)


class Inconsistency(NamedTuple):
    """Una contradicción concreta, con las dos cifras que no encajan."""
    rule: str
    detail: str


def check(home: RecordedSide, away: RecordedSide) -> list[Inconsistency]:
    """Devuelve las contradicciones de lo anotado. Lista vacía: es copiable.

    No lanza excepción a propósito: durante una lectura de pantalla conviene
    ver TODAS las contradicciones de una vez, no la primera.
    """
    fallos: list[Inconsistency] = []

    if home.handicap != -away.handicap:
        fallos.append(Inconsistency(
            "handicaps opuestos",
            f"{home.team} {home.handicap:+.1f} y {away.team} {away.handicap:+.1f} "
            f"no son opuestos: uno de los dos esta mal copiado",
        ))

    if home.handicap != 0:
        da = home if home.gives_goals else away
        recibe = away if home.gives_goals else home
        if da.moneyline_probability <= recibe.moneyline_probability + MIN_FAVOURITE_GAP:
            fallos.append(Inconsistency(
                "el que da goles es el favorito",
                f"{da.team} da {abs(da.handicap):.1f} pero su ganador ({da.moneyline:+d}, "
                f"{100 * da.moneyline_probability:.1f}%) no es mejor que el de {recibe.team} "
                f"({recibe.moneyline:+d}, {100 * recibe.moneyline_probability:.1f}%)",
            ))
        if da.handicap_probability >= da.moneyline_probability:
            fallos.append(Inconsistency(
                "dar goles es mas dificil que ganar",
                f"{da.team} {da.handicap:+.1f} ({da.handicap_odds:+d}) implica "
                f"{100 * da.handicap_probability:.1f}%, que no es menos que su ganador "
                f"({da.moneyline:+d}, {100 * da.moneyline_probability:.1f}%)",
            ))
        if recibe.handicap_probability <= recibe.moneyline_probability:
            fallos.append(Inconsistency(
                "recibir goles es mas facil que ganar",
                f"{recibe.team} {recibe.handicap:+.1f} ({recibe.handicap_odds:+d}) implica "
                f"{100 * recibe.handicap_probability:.1f}%, que no es mas que su ganador "
                f"({recibe.moneyline:+d}, {100 * recibe.moneyline_probability:.1f}%)",
            ))
    return fallos


def record(home: RecordedSide, away: RecordedSide) -> tuple[RecordedSide, RecordedSide]:
    """Anota la línea, o se niega diciendo exactamente qué no encaja.

    Esta es la puerta por la que debe entrar cualquier línea copiada de una
    pantalla antes de llegar al motor.
    """
    fallos = check(home, away)
    if fallos:
        detalle = "; ".join(f"{f.rule}: {f.detail}" for f in fallos)
        raise ValueError(f"linea mal copiada — {detalle}")
    return home, away


# --- El modelo contra el mercado -------------------------------------------

MARGIN_DISAGREEMENT_LIMIT = 6.0
"""Cuanta diferencia entre el margen del modelo y el handicap de la casa basta
para desconfiar del modelo, en puntos (NBA/NFL) o goles (NHL/MLB).

Medido el 28-dic-2026 sobre los cuatro partidos de NBA del dia:

    GSW@PHX   8.7  <- Golden State sin Curry, Green, Horford, Melton, Moody
    MIN@DEN   8.4  <- Minnesota sin Anthony Edwards hasta el 18 de enero
    CLE@BOS   3.5      ambos sanos
    NOP@TOR   3.1      (Toronto con bajas, pero menores en el margen)

Los dos partidos donde faltaba una estrella que el modelo no conocia quedaron
por encima de 8; los dos sin ese problema, por debajo de 4. El limite se pone
en 6, entre los dos grupos. Son CUATRO observaciones: es una señal, no un
umbral calibrado, y esta puesto para hacer mirar, no para decidir.
"""


class ModelVsMarket(NamedTuple):
    """Cuanto se aparta el modelo del precio, y si eso pide revisar."""
    model_margin: float
    market_handicap: float
    disagreement: float
    suspicious: bool
    note: str


def compare_to_market(model_margin: float, market_handicap: float,
                      limit: float = MARGIN_DISAGREEMENT_LIMIT) -> ModelVsMarket:
    """Compara el margen del modelo con el handicap que publica la casa.

    No dice quien tiene razon. Dice cuanto se separan, y que por encima del
    limite lo mas probable es que al modelo le falte un dato — casi siempre
    una baja — y no que haya encontrado valor.

    `model_margin` positivo favorece al local. `market_handicap` es el del
    local, como en el resto del motor: -9.5 significa que el local da 9.5.
    """
    diferencia = abs(model_margin + market_handicap)
    sospechoso = diferencia > limit
    if sospechoso:
        nota = (f"el modelo da {model_margin:+.1f} al local y la casa {market_handicap:+.1f}: "
                f"{diferencia:.1f} de diferencia. Revisar bajas antes de jugar este partido")
    else:
        nota = f"modelo y mercado dentro de {diferencia:.1f}"
    return ModelVsMarket(model_margin, market_handicap, diferencia, sospechoso, nota)
