"""Valor contra la línea de cierre: medir el modelo sin esperar los resultados.

La pieza que faltaba para que el sistema se pueda mejorar en semanas en vez de
en temporadas.

El razonamiento es éste. La línea justo antes del partido es la estimación más
precisa que existe, porque incorpora todo el dinero y toda la información que
llegó hasta ese minuto. Entonces, si un pick se tomó a un precio mejor que el
de cierre, el modelo vio algo antes que el mercado — y eso vale aunque ese
partido se pierda.

Por qué importa tanto: el porcentaje de aciertos necesita cientos de picks para
separarse del azar, mientras que ganarle a la línea de cierre se nota en
decenas. Con 19 picks no se puede decir nada del acierto. Con 19 picks ya se
puede ver si el modelo le gana al cierre.

Y al revés: un modelo que acierta mucho pero siempre toma peor precio que el
cierre está teniendo suerte, no viendo algo. Esa distinción no la da ninguna
otra medición.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import mean

from sportlab.markets.pricing import american_to_decimal, no_vig_probabilities


@dataclass(frozen=True)
class ClosingComparison:
    """Un pick comparado con el precio al que cerró su mercado."""
    selection: str
    taken_odds: int
    closing_odds: int
    closing_opposite_odds: int | None = None

    @property
    def taken_decimal(self) -> float:
        return american_to_decimal(self.taken_odds)

    @property
    def closing_decimal(self) -> float:
        return american_to_decimal(self.closing_odds)

    @property
    def beat_closing(self) -> bool:
        """Se tomó mejor precio que el de cierre."""
        return self.taken_decimal > self.closing_decimal

    @property
    def clv_pct(self) -> float:
        """Cuánto mejor fue el precio tomado, en porcentaje del pago."""
        return (self.taken_decimal / self.closing_decimal - 1.0) * 100.0

    @property
    def closing_probability(self) -> float | None:
        """Probabilidad real de cierre, con el margen de la casa ya quitado.

        Necesita las dos caras del mercado. Con una sola cara no se puede:
        el precio incluye el margen y daría una probabilidad inflada.
        """
        if self.closing_opposite_odds is None:
            return None
        fair, _ = no_vig_probabilities(self.closing_odds, self.closing_opposite_odds)
        return fair

    def edge_vs_closing(self, model_prob: float) -> float | None:
        """Puntos de probabilidad que el modelo vio por encima del cierre justo.

        Es la medida más dura que existe del modelo: compara su estimación
        contra la mejor estimación disponible, no contra un resultado.
        """
        closing = self.closing_probability
        if closing is None:
            return None
        return (model_prob - closing) * 100.0

    def line(self) -> str:
        marca = "GANA al cierre" if self.beat_closing else "pierde contra el cierre"
        return f"  {self.selection:<28} {self.clv_pct:+6.2f}%  {marca}"


@dataclass(frozen=True)
class ClosingReport:
    """Cómo le fue al modelo contra el cierre, sobre un conjunto de picks."""
    comparisons: list[ClosingComparison]

    @property
    def count(self) -> int:
        return len(self.comparisons)

    @property
    def beat_rate(self) -> float:
        """Proporción de picks tomados a mejor precio que el cierre."""
        if not self.comparisons:
            raise ValueError("no comparisons")
        return sum(1 for c in self.comparisons if c.beat_closing) / self.count

    @property
    def average_clv(self) -> float:
        if not self.comparisons:
            raise ValueError("no comparisons")
        return mean(c.clv_pct for c in self.comparisons)

    @property
    def verdict(self) -> str:
        """Lectura honesta, con el tamaño de muestra delante.

        Por debajo de 20 picks no se afirma nada: ni siquiera el CLV, que
        converge rápido, dice algo con un puñado de observaciones.
        """
        if self.count < 20:
            return f"muestra insuficiente ({self.count} picks, hacen falta 20)"
        if self.average_clv > 1.0:
            return "le gana al cierre: el modelo ve antes que el mercado"
        if self.average_clv < -1.0:
            return "pierde contra el cierre: los aciertos son suerte, no ventaja"
        return "empata con el cierre: sin ventaja demostrable"

    def summary(self) -> str:
        lines = ["Valor contra la linea de cierre", "-" * 31]
        lines += [c.line() for c in self.comparisons]
        if self.comparisons:
            lines.append(f"  {'':<28} ------")
            lines.append(f"  Promedio                     {self.average_clv:+6.2f}%")
            lines.append(f"  Le gana al cierre            {self.beat_rate:.0%} de {self.count}")
            lines.append(f"  Veredicto: {self.verdict}")
        return "\n".join(lines)


# Columnas que el libro de picks necesita para medir esto. Van aquí y no en
# ledger.py porque la migración es aditiva: un pick ya sellado no cambia, solo
# se le puede escribir el cierre cuando el partido arranca.
ADD_CLOSING_COLUMNS_SQL = """
ALTER TABLE ledger.picks
    ADD COLUMN IF NOT EXISTS closing_odds integer,
    ADD COLUMN IF NOT EXISTS closing_opposite_odds integer,
    ADD COLUMN IF NOT EXISTS closing_captured_at timestamptz;
"""

RECORD_CLOSING_SQL = """
UPDATE ledger.picks
   SET closing_odds = %(closing_odds)s,
       closing_opposite_odds = %(closing_opposite_odds)s,
       closing_captured_at = now()
 WHERE id = %(pick_id)s
   AND closing_odds IS NULL
RETURNING id;
"""


def record_closing(conn, pick_id: int, closing_odds: int,
                   closing_opposite_odds: int | None = None) -> bool:
    """Escribe el precio de cierre de un pick. No sobreescribe uno ya escrito.

    El `closing_odds IS NULL` del WHERE es deliberado: el cierre se captura una
    vez y no se corrige después, porque un cierre reescrito deja de medir nada.
    """
    with conn.cursor() as cur:
        cur.execute(RECORD_CLOSING_SQL, {
            "pick_id": pick_id,
            "closing_odds": closing_odds,
            "closing_opposite_odds": closing_opposite_odds,
        })
        return cur.fetchone() is not None
