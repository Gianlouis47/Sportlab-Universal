"""Qué sabía una proyección cuando se hizo.

Por qué existe
--------------
AGENTS.md dice, como primera regla de la disciplina de datos: *un dato que no
se verificó no es un dato*. Escribir la regla no la impone. El 28-dic-2026 se
produjeron y entregaron proyecciones tres veces en un mismo día sin que ninguna
supiera de las bajas, y la ceguera no se vio hasta que alguien fue a mirar a
mano. Dos de tres recomendaciones se cayeron, y una apuntaba al lado contrario.

El motor ya usa este patrón donde duele: `TeamProjection.usage_modeled` dice si
el reparto de uso se aplicó o si solo se repartieron minutos. Esto es lo mismo
una capa más arriba: una proyección declara qué comprobó, y una que no comprobó
las bajas no se puede presentar como recomendación.

No reemplaza al criterio. Hace imposible presentar como completo lo que no lo
está, que es distinto y es lo que fallaba.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple


class Gap(NamedTuple):
    """Un dato que falta, y qué implica que falte."""
    field: str
    consequence: str


@dataclass(frozen=True)
class Provenance:
    """Lo que una proyección verificó antes de existir.

    Todo en False por defecto a propósito: hay que declarar lo que se
    comprobó, no lo que se omitió. Un campo olvidado deja la proyección
    marcada como incompleta, que es el lado seguro.
    """
    injuries_checked: bool = False
    """Se leyó el parte de bajas de los DOS equipos para la fecha del partido."""

    prices_observed: bool = False
    """Los precios salen de la casa, no de un supuesto."""

    model_agrees_with_market: bool | None = None
    """None: no se comparó. False: el modelo se aparta del handicap mas allá
    del límite, que casi siempre significa que le falta un dato."""

    measured_error: bool = False
    """Hay error medido contra resultados reales en este mercado, no solo la
    desviación del propio modelo."""

    @property
    def gaps(self) -> list[Gap]:
        """Lo que falta, en orden de cuánto duele."""
        faltan: list[Gap] = []
        if not self.injuries_checked:
            faltan.append(Gap(
                "injuries_checked",
                "la proyeccion usa promedios de temporada que pueden incluir a "
                "jugadores que hoy no juegan: puede apuntar al lado contrario",
            ))
        if self.model_agrees_with_market is False:
            faltan.append(Gap(
                "model_agrees_with_market",
                "el modelo se aparta del handicap de la casa mas alla del limite: "
                "lo probable es que le falte un dato, no que haya encontrado valor",
            ))
        elif self.model_agrees_with_market is None:
            faltan.append(Gap(
                "model_agrees_with_market",
                "no se comparo contra el handicap de la casa, que es la "
                "comprobacion mas barata de que al modelo no le falte un dato",
            ))
        if not self.prices_observed:
            faltan.append(Gap(
                "prices_observed",
                "sin precio no hay ventaja que calcular, solo una probabilidad",
            ))
        if not self.measured_error:
            faltan.append(Gap(
                "measured_error",
                "la incertidumbre sale del propio modelo, no de resultados: el "
                "margen es mas fragil de lo que aparenta",
            ))
        return faltan

    @property
    def recommendable(self) -> bool:
        """Si esto es False, el número se puede mostrar pero no recomendar.

        Las bajas y el precio son condiciones de existencia: sin ellos no hay
        recomendacion posible, solo un numero. La discrepancia con el mercado
        bloquea porque ya se midio que señala falta de datos. La falta de error
        medido NO bloquea: debilita, y eso se dice, pero casi ningun mercado
        tiene todavia error propio y exigirlo dejaria el sistema mudo.
        """
        return (self.injuries_checked
                and self.prices_observed
                and self.model_agrees_with_market is not False)

    def warnings(self) -> list[str]:
        """Lo que hay que decirle a quien lee, en su idioma."""
        return [f"{g.field}: {g.consequence}" for g in self.gaps]


COMPLETE = Provenance(injuries_checked=True, prices_observed=True,
                      model_agrees_with_market=True, measured_error=True)
"""Todo verificado. Existe para que los tests no tengan que repetirlo, no para
usarlo como valor por defecto en produccion."""
