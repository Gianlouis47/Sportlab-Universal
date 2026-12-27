"""Enfrentamiento por facetas: qué unidad le gana a cuál, no promedio contra promedio.

Implementa el fundamento primordial de AGENTS.md — jugadores disponibles →
participación y unidades → equipo → enfrentamiento específico → proyección —
que el repositorio declaraba sin implementar.

La idea central es que la fórmula del libro Poisson ya es agnóstica del deporte:

    producción esperada = producción propia x (lo que concede el rival / promedio liga)

NHL y NBA la usan idéntica, solo que a nivel de equipo. Aplicada por FACETA
—pase, carrera, terceras oportunidades, zona roja, juego de poder, bullpen—
responde la pregunta que de verdad decide un partido: quién gana cada duelo.

Tres reglas que el módulo impone y que la intuición suele saltarse:

1. Una ventaja dentro del ruido no es una ventaja. Cada faceta se mide en
   errores estándar, no en diferencia bruta. Siete partidos de local en NFL o
   veinte de split en NHL producen diferencias que parecen grandes y no lo son.

2. Si juega el suplente, solo cuentan sus partidos. `UnitRate` lleva los
   partidos que respaldan la tasa, así que una unidad con poca muestra pesa
   poco por construcción.

3. Si falta un dato crítico o hay un hueco grave, no hay pronóstico. El modelo
   devuelve SIN_PRONOSTICO en vez de rellenar con un supuesto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import sqrt

# Una ventaja por debajo de este umbral, medida en errores estándar, no se
# distingue del azar. 2.0 es la convención habitual; 1.5 deja pasar señales
# débiles y 2.5 solo admite las muy claras.
DECISIVE_SIGMAS = 2.0

# Partidos mínimos para que una unidad entre al análisis. Por debajo de esto la
# tasa es anécdota: un suplente con dos aperturas no tiene promedio, tiene dos
# partidos.
MIN_GAMES = 4


class Verdict(str, Enum):
    ATACANTE = "ataque gana la faceta"
    DEFENSOR = "defensa gana la faceta"
    PAREJO = "parejo, dentro del ruido"
    SIN_DATOS = "muestra insuficiente"


@dataclass(frozen=True)
class UnitRate:
    """Lo que una unidad produce o concede por partido, y cuántos partidos lo respaldan.

    `dispersion` es la desviación estándar del estadístico por partido. Si no se
    pasa, se asume conteo tipo Poisson (goles, carreras, puntos, touchdowns),
    donde la varianza iguala a la media. Para estadísticos que no son conteos
    —yardas por pase, porcentaje de conversión— hay que pasarla, porque la
    aproximación de Poisson no aplica.
    """
    games: int
    per_game: float
    dispersion: float | None = None

    def __post_init__(self) -> None:
        if self.games < 0:
            raise ValueError("games cannot be negative")
        if self.per_game < 0:
            raise ValueError("per_game cannot be negative")
        if self.dispersion is not None and self.dispersion < 0:
            raise ValueError("dispersion cannot be negative")

    @property
    def standard_error(self) -> float:
        """Error estándar de la tasa. Cae con la raíz de los partidos."""
        if self.games == 0:
            return float("inf")
        sd = self.dispersion if self.dispersion is not None else sqrt(self.per_game)
        return sd / sqrt(self.games)

    @property
    def reliable(self) -> bool:
        return self.games >= MIN_GAMES


@dataclass(frozen=True)
class Facet:
    """Un duelo: lo que produce el atacante contra lo que concede el defensor."""
    name: str
    attacker: UnitRate
    defender: UnitRate
    league_average: float
    weight: float = 1.0

    def __post_init__(self) -> None:
        if self.league_average <= 0:
            raise ValueError("league_average must be positive")
        if self.weight < 0:
            raise ValueError("weight cannot be negative")


@dataclass(frozen=True)
class FacetResult:
    """Cómo queda un duelo, con su incertidumbre explícita."""
    name: str
    expected: float
    baseline: float
    edge: float
    sigmas: float
    verdict: Verdict
    weight: float

    @property
    def decisive(self) -> bool:
        return self.verdict in (Verdict.ATACANTE, Verdict.DEFENSOR)

    def line(self) -> str:
        if self.verdict is Verdict.SIN_DATOS:
            return f"  {self.name:<22} sin datos suficientes"
        return (f"  {self.name:<22} {self.expected:>7.2f}  vs def. media {self.baseline:>7.2f}  "
                f"{self.edge:+7.2f}  {self.sigmas:>4.1f}s  {self.verdict.value}")


def resolve_facet(facet: Facet, decisive_sigmas: float = DECISIVE_SIGMAS) -> FacetResult:
    """Resuelve un duelo: cuánto produce el atacante y si la ventaja es real.

    La producción esperada usa la fórmula del libro. La ventaja se mide contra
    lo que produciría el atacante contra una defensa promedio, y se expresa en
    errores estándar para no confundir señal con ruido.
    """
    if not (facet.attacker.reliable and facet.defender.reliable):
        return FacetResult(facet.name, 0.0, facet.league_average, 0.0, 0.0,
                           Verdict.SIN_DATOS, facet.weight)

    defense_factor = facet.defender.per_game / facet.league_average
    expected = facet.attacker.per_game * defense_factor
    baseline = facet.attacker.per_game  # contra defensa promedio, el factor es 1
    edge = expected - baseline

    # El error del producto propaga los dos errores, en términos relativos.
    rel_attack = facet.attacker.standard_error / facet.attacker.per_game if facet.attacker.per_game else float("inf")
    rel_defense = facet.defender.standard_error / facet.defender.per_game if facet.defender.per_game else float("inf")
    error = expected * sqrt(rel_attack**2 + rel_defense**2)
    sigmas = abs(edge) / error if error > 0 else 0.0

    if sigmas < decisive_sigmas:
        verdict = Verdict.PAREJO
    elif edge > 0:
        verdict = Verdict.ATACANTE
    else:
        verdict = Verdict.DEFENSOR

    return FacetResult(facet.name, expected, baseline, edge, sigmas, verdict, facet.weight)


@dataclass(frozen=True)
class Risk:
    """Un hueco que invalida el pronóstico, no que lo matiza."""
    facet: str
    reason: str


@dataclass(frozen=True)
class MatchupReport:
    attacker_name: str
    defender_name: str
    facets: list[FacetResult] = field(default_factory=list)
    risks: list[Risk] = field(default_factory=list)

    @property
    def forecastable(self) -> bool:
        """Sin riesgos abiertos y con al menos una faceta decidida."""
        return not self.risks and any(f.decisive for f in self.facets)

    @property
    def won_facets(self) -> list[FacetResult]:
        return [f for f in self.facets if f.verdict is Verdict.ATACANTE]

    @property
    def lost_facets(self) -> list[FacetResult]:
        return [f for f in self.facets if f.verdict is Verdict.DEFENSOR]

    @property
    def net_advantage(self) -> float:
        """Ventaja neta ponderada, solo con las facetas que superan el ruido."""
        return sum(f.edge * f.weight for f in self.facets if f.decisive)

    def script(self) -> str:
        """El guión del partido, deducido de las facetas, no escrito antes que ellas."""
        if self.risks:
            return "SIN PRONOSTICO"
        won = [f.name for f in self.won_facets]
        lost = [f.name for f in self.lost_facets]
        if not won and not lost:
            return "Ninguna faceta se decide por encima del ruido"
        parts = []
        if won:
            parts.append(f"{self.attacker_name} impone: {', '.join(won)}")
        if lost:
            parts.append(f"{self.defender_name} frena: {', '.join(lost)}")
        return " | ".join(parts)

    def summary(self) -> str:
        head = f"{self.attacker_name} atacando a {self.defender_name}"
        lines = [head, "-" * len(head)]
        lines += [f.line() for f in self.facets]
        if self.risks:
            lines.append("  RIESGOS:")
            lines += [f"      {r.facet}: {r.reason}" for r in self.risks]
        lines.append(f"  Guion: {self.script()}")
        if self.forecastable:
            lines.append(f"  Ventaja neta: {self.net_advantage:+.2f}")
        elif self.risks:
            lines.append("  Ventaja neta: no se calcula, hay riesgo abierto")
        else:
            lines.append("  Ventaja neta: no se calcula, ninguna faceta decide")
        return "\n".join(lines)


def analyze_matchup(
    attacker_name: str,
    defender_name: str,
    facets: list[Facet],
    risks: list[Risk] | None = None,
    decisive_sigmas: float = DECISIVE_SIGMAS,
) -> MatchupReport:
    """Resuelve todas las facetas de un enfrentamiento y arma el guión.

    Una faceta sin datos suficientes se convierte en riesgo por sí sola: si no
    se puede evaluar un duelo, no se puede afirmar quién gana el partido.
    """
    results = [resolve_facet(f, decisive_sigmas) for f in facets]
    found = list(risks) if risks else []
    found += [Risk(r.name, "muestra insuficiente para evaluar el duelo")
              for r in results if r.verdict is Verdict.SIN_DATOS]
    return MatchupReport(attacker_name, defender_name, results, found)
