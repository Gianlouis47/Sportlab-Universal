"""Trayectorias de partido: no el resultado final, sino el camino hasta él.

La matriz de Poisson responde "¿cómo termina?" de forma exacta y sin simular.
Pero no responde "¿cómo va a los 20 minutos?", "¿cuándo se rompe el partido?"
ni "¿qué tan seguido cubre la línea a esta altura?". Para eso hace falta el
camino, y el camino solo sale simulando posesión por posesión.

Esa es la frontera entre los dos motores:

    final exacto          -> sports/nhl/poisson.py, sports/nba/scoring.py
    camino hasta el final -> este módulo

Lo que este módulo NO hace, a propósito
---------------------------------------
No devuelve UNA trayectoria para mostrarla como si fuera la predicción. Una
sola corrida que cae cerca del resultado real es azar, no acierto: entre miles
de caminos siempre hay uno que acierta, y enseñar ese es elegir el ganador
después de la carrera.

Devuelve la banda: la mediana de los caminos y los percentiles alrededor. Eso
sí es una predicción, porque se puede fallar. Y de paso da algo que una sola
trayectoria no puede dar: la probabilidad de cubrir la línea en cada minuto.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from statistics import median

# Puntos por posesión de una ofensiva promedio de NBA. Sirve para traducir un
# total proyectado a un ritmo de posesiones cuando no se pasa uno explícito.
LEAGUE_PPP = 1.12

# Reparto típico de las posesiones que anotan, entre canastas de 2 y de 3.
# Define la varianza del camino: más triples, camino más dentado.
THREE_SHARE = 0.38


@dataclass(frozen=True)
class Event:
    """Algo que pasó en el partido, con el reloj y el marcador después."""
    clock: float          # minutos jugados
    team: str
    points: int
    home_score: int
    away_score: int

    @property
    def margin(self) -> int:
        return self.home_score - self.away_score


@dataclass(frozen=True)
class Trajectory:
    """Un partido simulado completo, con todos sus eventos en orden."""
    home: str
    away: str
    events: list[Event]
    regulation: float

    @property
    def final_home(self) -> int:
        return self.events[-1].home_score if self.events else 0

    @property
    def final_away(self) -> int:
        return self.events[-1].away_score if self.events else 0

    @property
    def final_margin(self) -> int:
        return self.final_home - self.final_away

    @property
    def final_total(self) -> int:
        return self.final_home + self.final_away

    def margin_at(self, clock: float) -> int:
        """Margen del local en un minuto dado."""
        m = 0
        for e in self.events:
            if e.clock > clock:
                break
            m = e.margin
        return m

    def total_at(self, clock: float) -> int:
        t = 0
        for e in self.events:
            if e.clock > clock:
                break
            t = e.home_score + e.away_score
        return t


def _possession_points(ppp: float, three_share: float, rng: random.Random) -> int:
    """Puntos de una posesión: 0, 2 o 3, con media igual a `ppp`.

    Se resuelve la probabilidad de anotar para que el valor esperado dé `ppp`
    con el reparto de 2 y 3 que se le pase. Mantener la media exacta importa:
    si el camino no termina donde el modelo analítico dice, los dos motores se
    contradicen.
    """
    value = 2.0 * (1 - three_share) + 3.0 * three_share
    p_score = ppp / value
    if rng.random() >= p_score:
        return 0
    return 3 if rng.random() < three_share else 2


def simulate_basketball(
    home: str,
    away: str,
    expected_home: float,
    expected_away: float,
    possessions: int = 100,
    regulation: float = 48.0,
    three_share: float = THREE_SHARE,
    rng: random.Random | None = None,
) -> Trajectory:
    """Un partido de baloncesto, posesión por posesión.

    `possessions` son las posesiones de cada equipo. Alternan, que es como
    funciona el juego: cada canasta devuelve el balón.
    """
    if possessions <= 0:
        raise ValueError("possessions must be positive")
    if regulation <= 0:
        raise ValueError("regulation must be positive")
    rng = rng or random.Random()

    ppp_home = expected_home / possessions
    ppp_away = expected_away / possessions
    step = regulation / (possessions * 2)

    events: list[Event] = []
    h = a = 0
    for i in range(possessions * 2):
        local = i % 2 == 0
        pts = _possession_points(ppp_home if local else ppp_away, three_share, rng)
        if pts:
            if local:
                h += pts
            else:
                a += pts
            events.append(Event(clock=(i + 1) * step, team=home if local else away,
                                points=pts, home_score=h, away_score=a))
    return Trajectory(home, away, events, regulation)


def simulate_hockey(
    home: str,
    away: str,
    expected_home: float,
    expected_away: float,
    regulation: float = 60.0,
    rng: random.Random | None = None,
) -> Trajectory:
    """Un partido de hockey, gol por gol.

    Los goles llegan como un proceso de Poisson: los tiempos entre goles son
    exponenciales con media 60/lambda. Eso reproduce exactamente la misma
    distribución de goles totales que la matriz, pero además da el minuto de
    cada uno.
    """
    if regulation <= 0:
        raise ValueError("regulation must be positive")
    rng = rng or random.Random()

    goals: list[tuple[float, str, bool]] = []
    for team, lam, local in ((home, expected_home, True), (away, expected_away, False)):
        if lam <= 0:
            continue
        t = 0.0
        while True:
            t += rng.expovariate(lam / regulation)
            if t >= regulation:
                break
            goals.append((t, team, local))
    goals.sort()

    events: list[Event] = []
    h = a = 0
    for clock, team, local in goals:
        if local:
            h += 1
        else:
            a += 1
        events.append(Event(clock=clock, team=team, points=1, home_score=h, away_score=a))
    return Trajectory(home, away, events, regulation)


@dataclass(frozen=True)
class Band:
    """La banda de caminos: lo que una sola trayectoria no puede mostrar."""
    clocks: list[float]
    median_margin: list[float]
    low_margin: list[float]       # percentil 10
    high_margin: list[float]      # percentil 90
    median_total: list[float]
    cover_probability: list[float]
    line: float
    runs: int

    def __post_init__(self) -> None:
        """Las seis series van en paralelo: si una no mide igual, todo lo que
        se lea de aquí es silenciosamente falso.

        Un zip de listas de distinto largo no falla: recorta por la corta y
        devuelve un numero verosimil. Por eso el invariante se comprueba al
        construir, que es donde estaria el defecto de verdad, y no en cada
        lectura.
        """
        series = {
            "clocks": self.clocks,
            "median_margin": self.median_margin,
            "low_margin": self.low_margin,
            "high_margin": self.high_margin,
            "median_total": self.median_total,
            "cover_probability": self.cover_probability,
        }
        largos = {nombre: len(valores) for nombre, valores in series.items()}
        if len(set(largos.values())) > 1:
            raise ValueError(f"las series de la banda no miden igual: {largos}")
        if self.runs <= 0:
            raise ValueError("una banda sin corridas no describe nada")

    def cover_at(self, clock: float) -> float:
        """Probabilidad de cubrir la línea, vista desde ese minuto."""
        for c, p in zip(self.clocks, self.cover_probability, strict=True):
            if c >= clock:
                return p
        return self.cover_probability[-1] if self.cover_probability else 0.0


def _percentile(values: list[float], q: float) -> float:
    if not values:
        raise ValueError("no values")
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def build_band(
    trajectories: list[Trajectory],
    line: float,
    points: int = 48,
) -> Band:
    """Resume muchos caminos en una banda, con la probabilidad de cubrir.

    `line` es el hándicap del local: -4.5 significa que el local tiene que
    ganar por 5 o más. La probabilidad de cubrir se calcula en cada minuto
    sobre el MARGEN FINAL de los caminos, no sobre el de ese minuto: lo que
    importa es dónde termina, no dónde va.
    """
    if not trajectories:
        raise ValueError("no trajectories")
    if points <= 0:
        raise ValueError("points must be positive")

    regulation = trajectories[0].regulation
    clocks = [regulation * (i + 1) / points for i in range(points)]

    med_m, low_m, high_m, med_t, cover = [], [], [], [], []
    finals = [t.final_margin for t in trajectories]
    cubren = sum(1 for m in finals if m + line > 0) / len(finals)

    for c in clocks:
        margins = [t.margin_at(c) for t in trajectories]
        totals = [t.total_at(c) for t in trajectories]
        med_m.append(_percentile(margins, 0.50))
        low_m.append(_percentile(margins, 0.10))
        high_m.append(_percentile(margins, 0.90))
        med_t.append(_percentile(totals, 0.50))
        cover.append(cubren)

    return Band(clocks, med_m, low_m, high_m, med_t, cover, line, len(trajectories))


def run_many(
    simulate,
    runs: int = 2000,
    seed: int | None = None,
    **kwargs,
) -> list[Trajectory]:
    """Corre la misma simulación muchas veces, con semilla reproducible.

    `runs` por defecto 2000: con eso la mediana y los percentiles ya son
    estables. Subir a decenas de miles afina decimales de la banda mientras el
    error del modelo sigue siendo de puntos enteros, así que no compensa.
    """
    if runs <= 0:
        raise ValueError("runs must be positive")
    rng = random.Random(seed)
    return [simulate(rng=random.Random(rng.random()), **kwargs) for _ in range(runs)]
