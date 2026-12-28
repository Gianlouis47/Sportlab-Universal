"""Descanso, viaje y altitud: lo que el calendario le hace a un equipo.

Por que existe este modulo
--------------------------
El motor no tenia NINGUN termino de descanso, y se vio: el 28-dic-2026 Edmonton
jugo en Columbus el 27 y en Washington el 28 — espalda con espalda, de
visitante, cambiando de ciudad — y el modelo le dio +15.5 puntos de ventaja en
el total. Esa ventaja era el hueco, no una oportunidad.

Lo mismo con Denver, dos veces en dos dias: el 27 el modelo daba IND 50% contra
DEN 79% del mercado (gano DEN por 23), y el 28 daba MIN 57% contra 34% del
mercado. El modelo no sabe que Denver juega a 1.609 metros.

La estructura que importa: es un DIFERENCIAL, no un castigo
------------------------------------------------------------
El hallazgo que cambia el diseño es que el efecto esta conservado. En la NBA,
un equipo cansado contra uno descansado gana 41.9% (margen -2.8); el descansado
gana 58.1% (margen +2.8); y con LOS DOS cansados vuelve a 50/50 con margen 0.
En la NHL igual: 43.6% en la segunda noche en general, pero 40.8% cuando el
rival descanso, con su espejo en 59.2%.

Asi que no se castiga a cada equipo por separado y se restan los castigos: se
mide la diferencia de descanso entre los dos. Dos equipos igual de cansados
juegan un partido normal.

Parametros, y de donde sale cada uno
------------------------------------
NBA, puntos de margen. Aqui las fuentes se contradicen y hay que elegir:
  - Una (thedatajocks, 401 partidos de 2022-23) separa casa (-1.0) de carretera
    (-2.5), con el viaje doblando el efecto.
  - Otra (2023-24 completo) dice que con LOS DOS equipos cansados el partido
    vuelve a 50/50 con margen 0.0 exacto, lo que exige que el castigo sea
    simetrico: si el de carretera fuera 2.5 veces el de casa, dos equipos
    cansados no empatarian.
  Las dos no pueden ser ciertas a la vez. En lo que SI coinciden, y con otras
  fuentes, es en el caso desigual: 1.9 a 2.8 puntos, y 1.5 a 3 entre los que
  ponen las lineas. Asi que se usa un castigo SIMETRICO de 2.0 puntos, centro
  del rango en que todas concuerdan, y se descarta la division casa/carretera
  por no ser separable de forma fiable con lo que hay. Separar viaje de fatiga
  necesita datos de distancia y husos, que no tengo.

NHL, goles (cinco temporadas, 1.400 partidos del caso desigual):
  - Anota 0.15 a 0.25 goles menos en la segunda noche. Se toma 0.20, el centro.
  - Porteria: el suplente arranca el 70-75% de las segundas noches, y los
    porteros con menos de 25 arranques paran 88.75% contra 89.75% de los
    titulares. Sobre ~30 tiros, ese punto porcentual son ~0.30 goles. Por el
    75% de probabilidad de que arranque, el valor esperado es ~0.22 goles
    concedidos de mas.
  Los dos componentes van separados a proposito: la fatiga baja lo que anota, y
  la porteria sube lo que concede. No son el mismo efecto ni se aplican al
  mismo lado de la ecuacion.

Altitud (solo NBA por ahora):
  - Denver juega a 1.609 m y su rating neto es 8.6 puntos mejor en casa que
    fuera, contra 6.0 del equipo promedio. Pero esa diferencia casa-fuera vale
    aproximadamente el DOBLE de la ventaja de local, asi que el premio por
    altitud sale ~1.3 puntos de margen, no 2.6.
  - El estudio que controla por fuerza de equipo y descanso da "31% mas fuerte
    de lo normal". Sobre la ventaja de local del motor (1.92) son +0.60.
  - Se toma la estimacion controlada, la conservadora, no la cruda: la
    diferencia casa-fuera de Denver tambien arrastra plantilla y epoca.
  - El mercado precia a Denver en 3.5-4 puntos contra ~2.5-3 del resto, lo que
    encaja con un premio de ~1 punto.
  - La NBA misma dice que el efecto "no se puede cuantificar facilmente".
    Queda anotado: este es el parametro menos firme del modulo.

Lo que este modulo NO hace, declarado
-------------------------------------
- No modela distancia de viaje ni husos horarios. La evidencia dice que
  importan y que agravan la espalda con espalda, pero no tengo una medicion con
  la que calibrarlos, y ya aprendi lo que pasa cuando invento un parametro.
- No modela tres partidos en cuatro noches, que es el otro caso duro del
  calendario moderno.
- El mercado YA precia casi todo esto: un equipo en espalda con espalda rinde
  solo ~0.75 puntos por debajo de lo que espera la linea de cierre. Este modulo
  sirve para que el modelo no invente ventajas donde solo hay un hueco suyo, no
  para encontrar valor contra el mercado.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

# --- NBA, en puntos de margen ----------------------------------------------
B2B_MARGIN_PENALTY = 2.0
"""Simetrico a proposito: es la unica forma compatible con que dos equipos
igual de cansados jueguen un partido normal. Centro del rango 1.9-2.8."""

# --- NHL, en goles ----------------------------------------------------------
B2B_GOALS_SCORED_PENALTY = 0.20
"""Centro del rango 0.15-0.25 de goles menos anotados en la segunda noche."""

BACKUP_START_PROBABILITY = 0.75
"""El suplente arranca el 70-75% de las segundas noches; se toma el extremo
alto porque la fuente dice que la tasa viene subiendo."""

BACKUP_GOALS_AGAINST = 0.30
"""Un punto porcentual de parada (89.75% titular contra 88.75% suplente) sobre
unos 30 tiros."""

# --- Altitud ----------------------------------------------------------------
ALTITUDE_HOME_PREMIUM = 0.31
"""Ventaja de local 31% mas fuerte en sedes de altura, ya controlado por fuerza
de equipo y descanso. Se aplica sobre la ventaja de local del motor."""

ALTITUDE_VENUES = {"DEN": 1609.0, "UTA": 1289.0}
"""Metros sobre el nivel del mar. Solo las dos sedes con evidencia propia."""


@dataclass(frozen=True)
class TeamSchedule:
    """Como llega un equipo al partido."""
    back_to_back: bool = False
    is_home: bool = False
    rested_days: int | None = None
    """Dias de descanso, si se saben. No se usa todavia: ni tres en cuatro
    noches ni el descanso largo estan calibrados."""


class RestEdge(NamedTuple):
    """Ajuste de margen por diferencia de descanso, en puntos.

    Los nombres evitan el error de invertir los lados, que en un ajuste de
    descanso daria un numero perfectamente verosimil en la direccion contraria.
    """
    home_points: float
    away_points: float

    @property
    def margin_shift(self) -> float:
        """Lo que se le suma al margen del local. Positivo favorece al local."""
        return self.home_points - self.away_points


def _b2b_penalty(team: TeamSchedule) -> float:
    return B2B_MARGIN_PENALTY if team.back_to_back else 0.0


def rest_edge(home: TeamSchedule, away: TeamSchedule) -> RestEdge:
    """Diferencia de descanso en puntos de margen (NBA).

    Es un diferencial: con los dos equipos en espalda con espalda el ajuste es
    cero, porque los datos dicen que ese partido vuelve a 50/50.
    """
    return RestEdge(home_points=-_b2b_penalty(home), away_points=-_b2b_penalty(away))


class GoalEdge(NamedTuple):
    """Ajuste de goles esperados por descanso (NHL), por lado.

    Positivo SUMA goles a ese equipo. La fatiga baja lo que anota el cansado; la
    porteria suplente sube lo que anota su rival.
    """
    home_goals: float
    away_goals: float


def goal_edge(home: TeamSchedule, away: TeamSchedule,
              backup_probability: float = BACKUP_START_PROBABILITY) -> GoalEdge:
    """Dos efectos separados, porque son dos cosas distintas.

    1. Fatiga: el equipo en segunda noche anota menos.
    2. Porteria: si arranca el suplente, su RIVAL anota mas. Se pondera por la
       probabilidad de que el suplente arranque, no se asume.
    """
    if not 0.0 <= backup_probability <= 1.0:
        raise ValueError("la probabilidad del suplente va entre 0 y 1")
    fatiga_local = -B2B_GOALS_SCORED_PENALTY if home.back_to_back else 0.0
    fatiga_visita = -B2B_GOALS_SCORED_PENALTY if away.back_to_back else 0.0
    # El suplente del local regala goles al visitante, y viceversa.
    regalo_al_visitante = (BACKUP_GOALS_AGAINST * backup_probability
                           if home.back_to_back else 0.0)
    regalo_al_local = (BACKUP_GOALS_AGAINST * backup_probability
                       if away.back_to_back else 0.0)
    return GoalEdge(home_goals=fatiga_local + regalo_al_local,
                    away_goals=fatiga_visita + regalo_al_visitante)


def altitude_bonus(venue: str, base_home_advantage: float,
                   premium: float = ALTITUDE_HOME_PREMIUM) -> float:
    """Puntos EXTRA de ventaja de local por jugar en altura.

    Devuelve el añadido sobre `base_home_advantage`, no la ventaja total, para
    que sumarlo dos veces sea imposible por construccion.
    """
    if venue.upper() not in ALTITUDE_VENUES:
        return 0.0
    return base_home_advantage * premium


class ScheduleReport(NamedTuple):
    """Todo el ajuste de calendario de un partido, con su explicacion."""
    margin_shift: float
    """Puntos que se suman al margen del local."""
    notes: list[str]
    """Por que. Si va vacio, el calendario no dijo nada de este partido."""


def analyze(home: TeamSchedule, away: TeamSchedule, venue: str = "",
            base_home_advantage: float = 0.0) -> ScheduleReport:
    """Reune descanso y altitud en un solo ajuste de margen, explicado."""
    descanso = rest_edge(home, away)
    altura = altitude_bonus(venue, base_home_advantage) if venue else 0.0
    notas: list[str] = []
    if home.back_to_back and away.back_to_back:
        notas.append("los dos en espalda con espalda: el descanso no inclina nada")
    elif home.back_to_back:
        notas.append(f"local en segunda noche: {B2B_MARGIN_PENALTY:.1f} puntos en contra")
    elif away.back_to_back:
        notas.append(f"visitante en segunda noche: {B2B_MARGIN_PENALTY:.1f} puntos en contra")
    if altura:
        notas.append(f"altura de {venue.upper()} ({ALTITUDE_VENUES[venue.upper()]:.0f} m): "
                     f"+{altura:.2f} puntos de local, estimacion menos firme del modulo")
    return ScheduleReport(margin_shift=descanso.margin_shift + altura, notes=notas)
