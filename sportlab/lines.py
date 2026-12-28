"""Dos modos de línea: la fija que imprime la banca física y la alterna que conviene pedir.

La distinción no es cosmética, es la que decide si una proyección sirve o no:

- **Línea fija** (banca física): el colchón contra la línea es el que la casa
  imprimió. Si el error del modelo es mayor que ese colchón, acertar la
  proyección no alcanza. No es jugada aunque el modelo tenga razón.

- **Línea alterna** (banca online): el colchón se compra. Se elige la línea que
  deja el error adentro, y se paga menos por ella.

Por eso el módulo no responde "¿más o menos?". Responde cuánto margen hay
contra una línea dada, y cuál es la línea mínima que haría tolerable el error
que el modelo realmente tiene.

Sobre la incertidumbre de la medición
-------------------------------------
El error del modelo se mide comparando proyección contra resultado, así que la
medición misma tiene error. Un error medio de 0.9 goles sobre 3 partidos y uno
sobre 50 no merecen la misma confianza, y tratarlos igual sería el defecto
grave de este módulo.

La solución no es negarse a opinar por debajo de un umbral, que sería un salto
arbitrario, ni ignorar el problema. Es usar la **cota superior** del error en
vez de su promedio: el error estimado se infla por un factor que cae con la
raíz de las observaciones, de modo que con poca muestra se exige más colchón y
con mucha la exigencia converge al error real. La degradación es continua y
siempre conservadora: la cota nunca queda por debajo del error medido.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import ceil, floor, sqrt

# Cuántas veces la cota superior del error debe caber en el colchón para
# considerar la línea jugable. 1.0 significa que un error del tamaño de la cota
# todavía cobra.
#
# NO está calibrado contra resultados: es el criterio mínimo defendible, no una
# medición. Con suficientes picks en el libro se podrá ajustar.
MIN_CUSHION_RATIO = 1.0

# Cuantil normal de una cola al 95%. Define qué tan conservadora es la cota
# superior del error: con este valor, el error real queda por debajo de la cota
# en 19 de cada 20 mediciones.
CONFIDENCE_Z = 1.645


class Side(str, Enum):
    MENOS = "menos de"
    MAS = "mas de"


class Playable(str, Enum):
    SI = "jugable"
    JUSTO = "al limite"
    NO = "no es jugada"
    SIN_DATOS = "sin ninguna medicion"


@dataclass(frozen=True)
class MeasuredError:
    """El error del modelo en este mercado, sacado de resultados reales.

    `observations` no es un dato decorativo: entra en el cálculo. Cuantas menos
    observaciones respalden el promedio, más alta queda su cota superior, y más
    colchón se exige para dar la línea por jugable.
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
    def inflation(self) -> float:
        """Cuánto se infla el error por la incertidumbre de haberlo medido.

        Cae con la raíz de las observaciones: 1.95x con 3 partidos, 1.37x con
        20, 1.23x con 50. Nunca baja de 1.0, así que la cota nunca queda por
        debajo del error medido.
        """
        if self.observations == 0:
            return float("inf")
        return 1.0 + CONFIDENCE_Z / sqrt(self.observations)

    @property
    def upper_bound(self) -> float:
        """El error que hay que tolerar, no el que se midió."""
        return self.mean_absolute * self.inflation

    @property
    def measured(self) -> bool:
        return self.observations > 0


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
        """Cuántas veces cabe en el colchón la cota superior del error."""
        bound = self.error.upper_bound
        if bound == 0:
            return float("inf")
        if bound == float("inf"):
            return 0.0
        return self.cushion / bound

    @property
    def playable(self) -> Playable:
        if not self.error.measured:
            return Playable.SIN_DATOS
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
            f"  Proyeccion          {self.projection:.1f}",
            f"  Linea               {self.line_text()}",
            f"  Margen de error     {self.cushion:+.1f}",
        ]
        if self.error.measured:
            lines += [
                f"  Error medido        {self.error.mean_absolute:.1f} "
                f"({self.error.observations} partidos)",
                f"  Error a tolerar     {self.error.upper_bound:.1f} "
                f"(x{self.error.inflation:.2f} por muestra corta)",
                f"  Cabe                {self.cushion_ratio:.1f} veces",
            ]
        else:
            lines.append("  Error medido        ninguno todavia")
        lines.append(f"  Veredicto           {self.playable.value}")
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
    """Colchón mínimo para que el error tolerable no tumbe la jugada.

    Usa la cota superior, no el promedio: con muestra corta pide más.
    """
    if ratio <= 0:
        raise ValueError("ratio must be positive")
    if not error.measured:
        raise ValueError("no measurements: cannot size a cushion")
    return error.upper_bound * ratio


def recommend_alternative(
    projection: float,
    error: MeasuredError,
    side: Side = Side.MENOS,
    step: float = 1.0,
    ratio: float = MIN_CUSHION_RATIO,
) -> LineAssessment:
    """La línea alterna mínima que deja adentro el error tolerable.

    `step` es el salto de la escalera de la casa: 1.0 para goles de NHL,
    normalmente 1.0 o 0.5 para puntos de NBA. La línea se redondea al salto
    siguiente en la dirección que da colchón, nunca al que lo quita.

    Devuelve la línea MÍNIMA que cumple, no la más segura posible: una línea
    más lejana siempre cobra más seguido pero paga cada vez menos, y el módulo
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
    alternative: LineAssessment | None

    def summary(self) -> str:
        out = [f"{self.game}  —  proyeccion {self.projection:.1f}", ""]
        if self.fixed is not None:
            out += ["  BANCA FISICA (linea fija)"]
            out += ["  " + l for l in self.fixed.summary().splitlines()]
        else:
            out += ["  BANCA FISICA: sin linea aportada"]
        out += [""]
        if self.alternative is not None:
            out += ["  BANCA ONLINE (linea alterna sugerida)"]
            out += ["  " + l for l in self.alternative.summary().splitlines()]
        else:
            out += ["  BANCA ONLINE: no se puede sugerir sin ninguna medicion previa"]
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
    puede no estar disponible todavía. La alterna se calcula siempre que exista
    al menos una medición, porque no depende de ninguna casa: sale de la
    proyección y del error tolerable.
    """
    fixed = assess_line(projection, fixed_line, error) if fixed_line is not None else None
    alternative = (recommend_alternative(projection, error, side, step, ratio)
                   if error.measured else None)
    return TwoModeReport(game, projection, fixed, alternative)
