"""Dos modos de línea: la fija que imprime la banca física y la alterna que conviene pedir.

La distinción no es cosmética, es la que decide si una proyección sirve o no:

- **Línea fija** (banca física, Star Sport): el colchón contra la línea es el que
  la casa imprimió. Si el error del modelo es mayor que ese colchón, acertar la
  proyección no alcanza: hace falta que el resultado se vaya lejos. No es jugada
  aunque el modelo tenga razón.

- **Línea alterna** (banca online, Appuesta): el colchón se compra. Se elige la
  línea que deja el error medido adentro, y se paga menos por ella.

Por eso el módulo no responde "¿más o menos?". Responde dos cosas distintas:
cuánto margen hay contra una línea dada, y cuál es la línea mínima que haría
tolerable el error que el modelo realmente tiene.

El error medido no es un supuesto: sale del libro de picks, comparando
proyección contra resultado. Hasta que haya suficientes observaciones, el
módulo exige que se le pase explícitamente y dice cuántas lo respaldan.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import ceil, floor

# Cuántas veces el error medido debe caber en el colchón para considerar la
# línea jugable. 1.0 significa que un error del tamaño típico todavía cobra;
# por debajo de eso, un error corriente ya tumba la jugada.
#
# NO está calibrado contra resultados: es el criterio mínimo defendible, no una
# medición. Con suficientes picks en el libro se podrá ajustar.
MIN_CUSHION_RATIO = 1.0

# Observaciones mínimas para tratar el error medido como un número y no como
# una anécdota. Por debajo de esto el módulo lo dice en el veredicto.
MIN_OBSERVATIONS = 10


class Side(str, Enum):
    MENOS = "menos de"
    MAS = "mas de"


class Playable(str, Enum):
    SI = "jugable"
    JUSTO = "al limite"
    NO = "no es jugada"
    SIN_MEDICION = "sin error medido suficiente"


@dataclass(frozen=True)
class MeasuredError:
    """El error del modelo en este mercado, sacado de resultados reales.

    `observations` es cuántos partidos lo respaldan. Va junto al número a
    propósito: un error medido sobre tres partidos y uno sobre cincuenta no
    merecen la misma confianza, y el módulo no deja olvidarlo.
    """
    mean_absolute: float
    observations: int
    market: str

    def __post_init__(self) -> None:
        if self.mean_absolute < 0:
            raise ValueError("mean_absolute cannot be negative")
        if self.observations < 0:
            raise ValueError("observations cannot be negative")

    @property
    def trustworthy(self) -> bool:
        return self.observations >= MIN_OBSERVATIONS


@dataclass(frozen=True)
class LineAssessment:
    """Una línea concreta frente a la proyección."""
    projection: float
    line: float
    side: Side
    cushion: float
    error: MeasuredError

    @property
    def cushion_ratio(self) -> float:
        """Cuántas veces cabe el error medido en el colchón."""
        if self.error.mean_absolute == 0:
            return float("inf")
        return self.cushion / self.error.mean_absolute

    @property
    def playable(self) -> Playable:
        if not self.error.trustworthy:
            return Playable.SIN_MEDICION
        if self.cushion <= 0:
            return Playable.NO
        if self.cushion_ratio >= MIN_CUSHION_RATIO * 1.5:
            return Playable.SI
        if self.cushion_ratio >= MIN_CUSHION_RATIO:
            return Playable.JUSTO
        return Playable.NO

    def line_text(self) -> str:
        return f"{self.side.value} {self.line}"

    def summary(self) -> str:
        lines = [
            f"  Proyeccion        {self.projection:.1f}",
            f"  Linea             {self.line_text()}",
            f"  Margen de error   {self.cushion:+.1f}",
            f"  Error medido      {self.error.mean_absolute:.1f} "
            f"({self.error.observations} partidos)",
        ]
        if self.error.trustworthy:
            lines.append(f"  El error cabe     {self.cushion_ratio:.1f} veces")
        lines.append(f"  Veredicto         {self.playable.value}")
        return "\n".join(lines)


def assess_line(projection: float, line: float, error: MeasuredError) -> LineAssessment:
    """Evalúa una línea ya existente: la que imprimió la banca física.

    El lado lo decide la proyección, no el usuario: si la proyección está por
    debajo de la línea, el lado es "menos de", y el colchón es la distancia
    entre las dos. Una línea igual a la proyección da colchón cero.
    """
    if projection < line:
        side, cushion = Side.MENOS, line - projection
    elif projection > line:
        side, cushion = Side.MAS, projection - line
    else:
        side, cushion = Side.MENOS, 0.0
    return LineAssessment(projection, line, side, cushion, error)


def required_cushion(error: MeasuredError, ratio: float = MIN_CUSHION_RATIO) -> float:
    """Colchón mínimo para que el error medido no tumbe la jugada."""
    if ratio <= 0:
        raise ValueError("ratio must be positive")
    return error.mean_absolute * ratio


def recommend_alternative(
    projection: float,
    error: MeasuredError,
    side: Side = Side.MENOS,
    step: float = 1.0,
    ratio: float = MIN_CUSHION_RATIO,
) -> LineAssessment:
    """La línea alterna mínima que deja el error medido adentro.

    `step` es el salto de la escalera de la casa: 1.0 para goles de NHL,
    normalmente 1.0 o 0.5 para puntos de NBA. La línea se redondea al salto
    siguiente en la dirección que da colchón, nunca al que lo quita.

    Devuelve la línea MÍNIMA que cumple, no la más segura posible: una línea
    más lejana siempre cobra más seguido, pero paga cada vez menos, y el módulo
    no decide ese canje.
    """
    if step <= 0:
        raise ValueError("step must be positive")
    needed = required_cushion(error, ratio)
    if side is Side.MENOS:
        objetivo = projection + needed
        line = ceil(objetivo / step) * step + (step / 2 if step >= 1 else 0.0)
    else:
        objetivo = projection - needed
        line = floor(objetivo / step) * step - (step / 2 if step >= 1 else 0.0)
    return assess_line(projection, line, error)


@dataclass(frozen=True)
class TwoModeReport:
    """Lo que hay que entregar por partido: la fija que existe y la alterna que conviene."""
    game: str
    projection: float
    fixed: LineAssessment | None
    alternative: LineAssessment

    def summary(self) -> str:
        out = [f"{self.game}  —  proyeccion {self.projection:.1f}", ""]
        if self.fixed is not None:
            out += ["  BANCA FISICA (linea fija)"]
            out += ["  " + l for l in self.fixed.summary().splitlines()]
        else:
            out += ["  BANCA FISICA: sin linea aportada"]
        out += ["", "  BANCA ONLINE (linea alterna sugerida)"]
        out += ["  " + l for l in self.alternative.summary().splitlines()]
        return "\n".join(out)


def two_modes(
    game: str,
    projection: float,
    error: MeasuredError,
    fixed_line: float | None = None,
    side: Side = Side.MENOS,
    step: float = 1.0,
    ratio: float = MIN_CUSHION_RATIO,
) -> TwoModeReport:
    """Los dos modos de una vez: evalúa la línea física si la hay, y sugiere la alterna.

    `fixed_line` es opcional porque la línea de la banca física llega por foto y
    puede no estar disponible todavía. La alterna se calcula siempre, porque no
    depende de ninguna casa: sale de la proyección y del error medido.
    """
    fixed = assess_line(projection, fixed_line, error) if fixed_line is not None else None
    alternative = recommend_alternative(projection, error, side, step, ratio)
    return TwoModeReport(game, projection, fixed, alternative)
