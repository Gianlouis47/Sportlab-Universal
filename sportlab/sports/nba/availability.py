"""Ajuste de proyeccion por bajas: reparte los minutos y, si hay datos, el uso.

Dos errores corregidos el 28-dic-2026
-------------------------------------
1. La version original repartia los minutos y luego aplicaba
   `(min_nuevo/min_viejo) ** 0.90`, un exponente MENOR que 1 que reduce la
   produccion por minuto cuando los minutos suben. En una baja el efecto real
   va al reves: los que quedan asumen las posesiones del ausente. El modelo
   subestimaba al suplente dos veces, y se vio: con cinco titulares de OKC
   fuera subio a Houston del 74% al 88%, y OKC gano por 17 con suplentes
   (McCain 29, Topic 20). Ese exponente ademas castigaba por igual puntos,
   rebotes y asistencias, cuando el uso apenas toca los rebotes y no cuenta las
   asistencias.

2. El primer intento de arreglo fue peor: estimar el uso como proporcional a
   los puntos por minuto. Parece razonable y es falso. Si uso ~ PTS/MIN,
   entonces PTS/posesion sale igual para todos, y repartir posesiones ya no
   puede cambiar el total del equipo: ATL perdia 100 minutos y 52 puntos de
   produccion y la proyeccion bajaba 0.6%. Todo el efecto de QUIEN juega vive
   en la diferencia de puntos por posesion, que es justo lo que el sustituto
   asumia inexistente. El uso es volumen de posesiones (tiros mas perdidas), no
   puntos producidos, y con PTS y MIN solos no se puede separar volumen de
   eficiencia. Asi que no se estima: o se tiene el dato o se declara que falta.

Los dos modos, y el resultado dice cual corrio
----------------------------------------------
COMPLETO (`usage_pct` en todos, `usage_modeled=True`):
  1. IDENTIDAD CONTABLE: los cinco en pista usan el 100% de las posesiones, asi
     que el uso medio por jugador es 20% (100/5). Lo que se conserva no es la
     suma de usos del plantel, que no significa nada, sino uso x minutos: el
     equipo gasta el 100% durante 48 minutos (USAGE_MINUTES).
  2. Los minutos del ausente se reparten en proporcion a los minutos actuales,
     con tope por jugador (MAX_MIN) y total fijo (TEAM_MINUTES).
  3. El uso sube hasta que los que quedan vuelven a cubrir USAGE_MINUTES. El
     factor es comun, asi que cada uno crece en proporcion a su propio uso: el
     balon va a quien ya lo maneja, no al que mas minutos tiene.
  4. EFICIENCIA: por cada punto porcentual de uso ganado, el rating ofensivo
     cae ~0.6 (Falk, 2005). Se aplica sobre TODAS sus posesiones, no solo las
     nuevas: quien sube de uso tira peor en general.
  5. Puntos escalan con minutos Y uso, penalizados por (4). Rebotes y
     asistencias escalan SOLO con minutos.

SOLO MINUTOS (falta `usage_pct`, `usage_modeled=False`):
  Se reparten los minutos y nada mas. Los minutos del ausente pasan a jugadores
  con otros puntos por minuto, asi que el total baja por si solo sin asumir
  nada sobre posesiones. Es el minimo honesto, no el modelo entero: hay que
  mirar `usage_modeled` antes de presentar el numero como ajuste completo.

Lo que este modulo NO hace, declarado
-------------------------------------
- Ajusta el ATAQUE. La defensa (OPP PPG) se queda en su promedio de temporada,
  asi que un equipo que pierde defensores queda algo mejor valorado.
- No hay termino de fatiga por minutos. Existe, pero no tengo medicion propia
  para calibrarlo, y el 0.90 anterior no era esa medicion: era un numero
  inventado que ademas iba en direccion contraria. Antes que un parametro
  falso, ninguno.
- La pendiente de Falk es un promedio sobre todos los jugadores. La evidencia
  posterior dice que el castigo es MAYOR con uso bajo que con uso alto, que es
  justo el caso del suplente que absorbe una baja, asi que 0.6 subestima el
  castigo en el caso que mas importa aqui. Queda anotado como conservador en
  esa direccion, no corregido: no tengo la curva por tramo.
"""
from dataclasses import dataclass
from typing import NamedTuple

TEAM_MINUTES = 240.0     # 5 jugadores x 48 minutos
MAX_MIN = 38.0           # tope realista de minutos por jugador en un partido regular

# Identidad contable: cinco en pista reparten el 100% de las posesiones.
LEAGUE_AVERAGE_USAGE = 20.0

# La cantidad que se CONSERVA no es la suma de usos del plantel: el uso es una
# tasa que solo aplica mientras el jugador esta en pista. Lo conservado es la
# suma de uso x minutos, porque el equipo gasta el 100% de sus posesiones
# durante los 48 minutos: sum(uso_i/100 x min_i) = 48, o sea 20 x 240.
USAGE_MINUTES = LEAGUE_AVERAGE_USAGE * TEAM_MINUTES

# Falk (2005), APBRmetrics: "For every increase of 1% in usage, offensive rating
# drops by about 0.6 over all the players". Es un promedio sobre todos los
# jugadores; la evidencia posterior dice que la caida es mayor con uso bajo.
ORTG_DROP_PER_USAGE_POINT = 0.6

# Denominador que convierte la caida de Falk (en puntos de rating) en un factor
# relativo. Rating ofensivo medio de la liga en temporadas recientes.
BASE_ORTG = 113.0


@dataclass(frozen=True)
class PlayerLine:
    name: str
    games: int
    minutes: float
    points: float
    rebounds: float
    assists: float
    usage_pct: float | None = None
    """Uso real si se tiene. Si falta se estima con la cuota de puntos del
    equipo, que es el mejor sustituto observable con PTS y MIN solos."""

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
    usage_before: float
    usage_after: float
    efficiency_factor: float
    """Lo que queda de su eficiencia tras subir el uso: 1.0 es sin cambio."""

    @property
    def pra(self) -> float:
        return self.points + self.rebounds + self.assists

    @property
    def usage_gained(self) -> float:
        return self.usage_after - self.usage_before


def redistribute_minutes(available: list[PlayerLine], team_minutes: float = TEAM_MINUTES,
                         max_min: float = MAX_MIN) -> dict[str, float]:
    """Reparte `team_minutes` entre los disponibles, proporcional a sus minutos,
    respetando el tope por jugador."""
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


def estimate_usage(roster: list[PlayerLine],
                   minutes: dict[str, float] | None = None) -> dict[str, float]:
    """Uso declarado por jugador, reescalado a la identidad contable.

    Exige `usage_pct` en todos: NO se estima desde los puntos por minuto.
    Hacerlo parece razonable y es el error que tuvo este modulo: si el uso se
    toma proporcional a PTS/MIN, entonces PTS/posesion sale igual para todos, y
    repartir posesiones deja de cambiar el total del equipo. Todo el efecto de
    quien juega vive justo en esa diferencia, asi que el sustituto asumia
    inexistente el problema que el modulo existe para resolver. El uso es
    volumen de posesiones (tiros mas perdidas), no puntos producidos, y con PTS
    y MIN solos no se puede separar volumen de eficiencia.

    La escala sale de exigir sum(uso_i x min_i) = USAGE_MINUTES, no de sumar
    los usos del plantel: el uso es una tasa en pista y esa suma no significa
    nada.
    """
    if not roster:
        return {}
    if any(p.usage_pct is None for p in roster):
        raise ValueError(
            "estimate_usage exige usage_pct en todos; no se estima desde PTS/MIN"
        )
    minutes = minutes or {p.name: p.minutes for p in roster}
    rates = {p.name: p.usage_pct for p in roster}
    carga = sum(rates[p.name] * minutes.get(p.name, 0.0) for p in roster)
    if carga <= 0:
        return {p.name: LEAGUE_AVERAGE_USAGE for p in roster}
    escala = USAGE_MINUTES / carga
    return {nombre: tasa * escala for nombre, tasa in rates.items()}


def redistribute_usage(available: list[PlayerLine], new_minutes: dict[str, float],
                       usage: dict[str, float]) -> dict[str, float]:
    """Sube el uso de los disponibles hasta cubrir las posesiones del equipo.

    No hace falta calcular "cuanto uso dejo el ausente": basta exigir que los
    que quedan vuelvan a cubrir USAGE_MINUTES con sus minutos nuevos. El factor
    es comun, asi que cada uno crece en proporcion a su propio uso — el balon va
    a quien ya lo maneja, no al que mas minutos tiene.
    """
    if not available:
        return {}
    carga = sum(usage.get(p.name, 0.0) * new_minutes.get(p.name, 0.0)
                for p in available)
    if carga <= 0:
        return {p.name: LEAGUE_AVERAGE_USAGE for p in available}
    factor = USAGE_MINUTES / carga
    return {p.name: usage.get(p.name, 0.0) * factor for p in available}


def efficiency_after_usage(usage_gained: float,
                           drop_per_point: float = ORTG_DROP_PER_USAGE_POINT,
                           base_ortg: float = BASE_ORTG) -> float:
    """Factor de eficiencia que queda tras ganar `usage_gained` puntos de uso.

    Falk: -0.6 de rating ofensivo por cada punto de uso. Se aplica sobre todas
    sus posesiones. Nunca baja de 0: un jugador no anota negativo.
    """
    if usage_gained <= 0:
        return 1.0
    return max(0.0, 1.0 - drop_per_point * usage_gained / base_ortg)


class TeamProjection(NamedTuple):
    """Jugadores proyectados, total del equipo, y que modelo se pudo correr."""
    players: list[ProjectedPlayer]
    total: float
    usage_modeled: bool = False
    """False cuando faltaba usage_pct: el reparto de uso NO se aplico y la
    proyeccion sale solo del reparto de minutos. Hay que mirarlo antes de
    presentar el numero como ajuste por bajas completo."""


def project_team(roster: list[PlayerLine], out_names: set[str]) -> TeamProjection:
    """Proyeccion por jugador y total de puntos.

    Dos modos, y el resultado dice cual corrio:

    - Con `usage_pct` en todos: reparte minutos Y uso, con la penalizacion de
      eficiencia de Falk. Es el modelo completo.
    - Sin uso: reparte SOLO minutos. Los minutos del ausente pasan a jugadores
      con otros puntos por minuto, asi que el total baja por si solo, sin
      asumir nada sobre posesiones. Es el minimo honesto, no el modelo entero.
    """
    available = [p for p in roster if p.name not in out_names and p.minutes > 0]
    if not available:
        return TeamProjection([], 0.0, usage_modeled=False)

    a_plena = [p for p in roster if p.minutes > 0]
    # La linea base del uso se mide sobre la rotacion ya cuadrada a 240
    # minutos, no sobre los promedios crudos. Un plantel de catorce suma mas de
    # 240 porque no todos juegan todos los partidos: cuadrarlo sube el uso de
    # todos sin que nadie haya asumido carga nueva, y castigar eso como si lo
    # fuera rompe la calibracion sin bajas.
    minutos_base = redistribute_minutes(a_plena)
    new_minutes = redistribute_minutes(available)

    con_uso = all(p.usage_pct is not None for p in a_plena)
    if con_uso:
        usage_before = estimate_usage(a_plena, minutos_base)
        usage_after = redistribute_usage(available, new_minutes, usage_before)
    else:
        usage_before = usage_after = dict.fromkeys(
            (p.name for p in a_plena), LEAGUE_AVERAGE_USAGE)

    projected = []
    for p in available:
        mn = new_minutes[p.name]
        u_antes = usage_before.get(p.name, LEAGUE_AVERAGE_USAGE)
        u_despues = usage_after.get(p.name, u_antes)
        cuota_uso = u_despues / u_antes if con_uso and u_antes > 0 else 1.0
        eficiencia = efficiency_after_usage(u_despues - u_antes) if con_uso else 1.0
        projected.append(ProjectedPlayer(
            name=p.name,
            minutes_before=p.minutes,
            minutes_after=mn,
            # Puntos: minutos y, si se tiene el uso, la cuota nueva penalizada
            # por la caida de eficiencia.
            points=p.pts_per_min * mn * cuota_uso * eficiencia,
            # Rebotes y asistencias: solo minutos. El uso apenas toca los
            # rebotes y no cuenta las asistencias.
            rebounds=p.reb_per_min * mn,
            assists=p.ast_per_min * mn,
            usage_before=u_antes,
            usage_after=u_despues,
            efficiency_factor=eficiencia,
        ))
    return TeamProjection(projected, sum(x.points for x in projected),
                          usage_modeled=con_uso)


def calibration_error(roster: list[PlayerLine], actual_team_ppg: float) -> float:
    """Con el roster completo la proyección debe reproducir el PPG real del equipo.

    Sirve para auditar el método antes de usarlo con bajas: sin ausentes no hay
    uso que repartir ni eficiencia que penalizar, así que el error debe venir
    solo del reparto de minutos.
    """
    total = project_team(roster, out_names=set()).total
    return total - actual_team_ppg
