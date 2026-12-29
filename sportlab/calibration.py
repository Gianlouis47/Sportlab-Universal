"""Encogimiento de probabilidades: corregir la sobreconfianza del modelo.

Por qué existe este módulo
--------------------------
Medido sobre 15 picks del 27-dic-2026, el motor acertó 7 cuando sus propias
probabilidades esperaban 10,4. Y falló hacia el mismo lado en los tres tramos:

    dijo 60%  ->  acertó 25%
    dijo 69%  ->  acertó 57%
    dijo 80%  ->  acertó 50%

Quince observaciones no alcanzan para estimar una curva de calibración, pero
que el sesgo apunte siempre igual sí dice algo: las probabilidades salen
demasiado extremas.

La causa, y por qué bajar la dispersión habría empeorado todo
--------------------------------------------------------------
La tentación es bajar la desviación estándar hasta que coincida con el error
observado. Es exactamente al revés.

La desviación que va dentro de la normal no es la del resultado alrededor del
mercado, sino la del error del PROPIO modelo, que es mayor:

    sigma_modelo^2 = sigma_mercado^2 + Var(modelo - mercado)

El mercado de cierre de NBA ya yerra el total con una desviación cercana a 18
puntos y el margen con 13,2. Un modelo casero no puede errar menos que el
mercado; si parece que sí, es muestra chica. Usar la desviación del mercado
para un modelo peor que el mercado produce justamente las probabilidades
extremas que se observaron.

El arreglo con pocas observaciones
-----------------------------------
Con menos de 50 picks no se puede ajustar una curva: la regresión isotónica
sobreajusta y el Platt de dos parámetros también. Lo único defendible es un
encogimiento de un solo parámetro, en escala logit, con la ordenada fija:

    p' = sigmoide(a * logit(p)),  con a < 1

`a` menor encoge más hacia el 50%. Con a=1 no hay corrección. El valor por
defecto, 0.6, sale de que un modelo que dice 70% y acierta 64% corresponde a
a ≈ 0.68, y de que los modelos caseros evaluados contra el cierre reciben
pesos de 0 a 0.05 en regresión: la evidencia empuja a encoger fuerte.

NO ESTÁ CALIBRADO con datos propios: 0.6 es un punto de partida informado, no
una medición. Reestimarlo exige varios cientos de partidos, y hay que hacerlo
sobre TODOS los partidos pronosticados, no solo sobre los picks: calibrar solo
con los picks sesga el resultado, porque los picks son justamente los casos
donde el modelo más se aparta del mercado.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, log

# Encogimiento en escala logit. Menor encoge más hacia el 50%.
# SIN CALIBRAR contra datos propios.
DEFAULT_SHRINK = 0.6

# Peso del modelo al mezclarlo con el mercado. La evidencia medida sobre
# modelos caseros contra la línea de cierre da pesos de 0 a 0.05 en regresión;
# 0.25 es generoso con el modelo y sigue siendo defendible.
DEFAULT_MARKET_WEIGHT = 0.25

# Nunca se devuelven 0 ni 1: una probabilidad de certeza rompe cualquier
# cálculo de valor y ningún modelo la merece.
EPS = 1e-6


def _clip(p: float) -> float:
    return min(max(p, EPS), 1.0 - EPS)


def logit(p: float) -> float:
    q = _clip(p)
    return log(q / (1.0 - q))


def sigmoid(x: float) -> float:
    if x >= 0:
        z = exp(-x)
        return 1.0 / (1.0 + z)
    z = exp(x)
    return z / (1.0 + z)


def shrink(probability: float, a: float = DEFAULT_SHRINK) -> float:
    """Acerca la probabilidad al 50% en escala logit.

    Conserva el lado: lo que estaba por encima del 50% sigue por encima. Solo
    deja de ser tan extremo.
    """
    if not 0.0 <= probability <= 1.0:
        raise ValueError("probability must be between 0 and 1")
    if a <= 0:
        raise ValueError("a must be positive")
    return sigmoid(a * logit(probability))


def for_betting(probability: float, a: float = DEFAULT_SHRINK) -> float:
    """La probabilidad que se puede usar para decidir una apuesta.

    `shrink` es simetrico: acerca al 50% por los dos lados. Eso corrige la
    sobreconfianza medida cuando la probabilidad esta por ENCIMA del 50%, pero
    por debajo la SUBE — un 5% crudo sale 14.6% calibrado — y eso fabrica valor
    donde no lo hay.

    El defecto se vio el 28-dic-2026 leyendo la escalera de EDM@WSH en la casa:
    "mas de 8.5" a +450 necesita 18.2% y el modelo calibrado decia 34.5%, una
    ventaja de +16 puntos sobre una linea de nueve goles. No era ventaja: era
    mi propia correccion inflando la cola.

    La causa es que el factor se midio sobre picks ELEGIDOS, todos por encima
    del 50%. Que yo sea sobreconfiado en mis favoritos no implica que sea
    subconfiado en los longshots: eso nunca se midio, y aplicarlo ahi es
    extrapolar en la direccion que mas conviene, que es justo la que hay que
    desconfiar.

    Asi que para decidir se toma el minimo entre la cruda y la encogida. La
    correccion solo puede empeorar una apuesta, nunca mejorarla.
    """
    return min(probability, shrink(probability, a))


def blend_with_market(model_probability: float, market_probability: float,
                      weight: float = DEFAULT_MARKET_WEIGHT) -> float:
    """Mezcla el modelo con la probabilidad del mercado ya sin margen.

    Alternativa al encogimiento cuando hay precio observado. `weight` es cuánto
    pesa el MODELO: 0.25 significa un cuarto modelo, tres cuartos mercado.

    La probabilidad del mercado tiene que venir sin el margen de la casa. Si se
    mezcla con la probabilidad implícita cruda, se arrastra el margen adentro.
    """
    if not 0.0 <= model_probability <= 1.0:
        raise ValueError("model_probability must be between 0 and 1")
    if not 0.0 <= market_probability <= 1.0:
        raise ValueError("market_probability must be between 0 and 1")
    if not 0.0 <= weight <= 1.0:
        raise ValueError("weight must be between 0 and 1")
    return weight * model_probability + (1.0 - weight) * market_probability


@dataclass(frozen=True)
class CalibrationCheck:
    """Qué tan lejos quedó el modelo de la realidad, sobre un lote de pronósticos."""
    predictions: list[tuple[float, bool]]

    def __post_init__(self) -> None:
        if not self.predictions:
            raise ValueError("no predictions")
        for p, _ in self.predictions:
            if not 0.0 <= p <= 1.0:
                raise ValueError("probability must be between 0 and 1")

    @property
    def count(self) -> int:
        return len(self.predictions)

    @property
    def expected_hits(self) -> float:
        return sum(p for p, _ in self.predictions)

    @property
    def actual_hits(self) -> int:
        return sum(1 for _, w in self.predictions if w)

    @property
    def brier(self) -> float:
        """Error cuadrático medio de la probabilidad. Menor es mejor.

        Usa TODAS las predicciones, no tramos, así que dice algo con muchas
        menos observaciones que una tabla por intervalos.
        """
        return sum((p - (1.0 if w else 0.0)) ** 2 for p, w in self.predictions) / self.count

    @property
    def log_loss(self) -> float:
        return -sum(log(_clip(p if w else 1.0 - p)) for p, w in self.predictions) / self.count

    @property
    def overconfidence(self) -> float:
        """Aciertos esperados menos reales. Positivo = el modelo se cree demasiado."""
        return (self.expected_hits - self.actual_hits) / self.count

    def best_shrink(self, lo: float = 0.05, hi: float = 1.5, steps: int = 290) -> float:
        """El `a` que minimiza el Brier sobre estos datos.

        Con pocas observaciones el resultado es inestable y no debe tomarse
        como el valor definitivo: sirve para ver hacia dónde apunta, no para
        fijar el parámetro.
        """
        mejor, mejor_b = lo, float("inf")
        for i in range(steps + 1):
            a = lo + (hi - lo) * i / steps
            b = CalibrationCheck([(shrink(p, a), w) for p, w in self.predictions]).brier
            if b < mejor_b:
                mejor, mejor_b = a, b
        return mejor

    def summary(self) -> str:
        return "\n".join([
            f"  Pronosticos          {self.count}",
            f"  Aciertos esperados   {self.expected_hits:.2f}",
            f"  Aciertos reales      {self.actual_hits}",
            f"  Sobreconfianza       {self.overconfidence:+.1%} por pronostico",
            f"  Brier                {self.brier:.4f}  (0.25 = moneda al aire)",
            f"  Log-loss             {self.log_loss:.4f}",
        ])
