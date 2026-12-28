"""Partes de lesiones, normalizados para los cinco deportes del sistema.

Una sola API sirve a cuatro de los cinco. Solo cambia la ruta:

    hockey/nhl · basketball/nba · football/nfl · baseball/mlb

El fútbol no tiene página unificada: va por liga y queda pendiente.

Separación deliberada entre traer y entender
--------------------------------------------
`fetch_payload` necesita red; `parse_payload` no necesita nada. Están
separadas porque el entorno donde se escribe este código no alcanza la API, y
un parser que solo se puede probar donde hay red no se prueba nunca. Así el
parser se verifica entero contra un ejemplo guardado, y lo único que depende
de la red es bajar el JSON.

Por qué el estado no es binario
-------------------------------
El motor trataba toda baja igual: o juega o no juega. Pero "dudoso" no es
"descartado", y confundirlos infla el ajuste. Cada estado lleva aquí una
probabilidad declarada de jugar, y la contribución a descontar se pondera por
ella: un dudoso que anota 30 puntos descuenta 22, no 30.

Esas probabilidades NO están calibradas. Calibrarlas exige registrar, por cada
jugador marcado dudoso, si terminó jugando. El libro de picks puede acumular
eso, y hasta entonces son un supuesto declarado.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

ESPN_INJURIES = "https://site.api.espn.com/apis/site/v2/sports/{path}/injuries"

SPORT_PATHS = {
    "nhl": "hockey/nhl",
    "nba": "basketball/nba",
    "nfl": "football/nfl",
    "mlb": "baseball/mlb",
}

# Probabilidad de que el jugador termine jugando, por estado del parte.
# SIN CALIBRAR: son los valores de uso común. Para calibrarlos hay que anotar,
# jugador por jugador y día por día, si el marcado dudoso jugó.
PLAY_PROBABILITY = {
    "out": 0.0,
    "injured reserve": 0.0,
    "suspension": 0.0,
    "doubtful": 0.25,
    "questionable": 0.50,
    "day-to-day": 0.65,
    "probable": 0.85,
    "active": 1.0,
}

# Estados que no aparecen arriba. Se tratan como fuera, que es el lado
# conservador: contar de más una baja encoge la proyección, contar de menos la
# infla, y una proyección inflada es la que hace perder.
UNKNOWN_PLAY_PROBABILITY = 0.0


@dataclass(frozen=True)
class InjuryReport:
    """Una línea del parte, ya normalizada."""
    player: str
    team: str
    position: str
    status: str
    since: date | None = None
    return_date: date | None = None
    comment: str = ""

    @property
    def play_probability(self) -> float:
        return PLAY_PROBABILITY.get(self.status.strip().lower(), UNKNOWN_PLAY_PROBABILITY)

    @property
    def out(self) -> bool:
        return self.play_probability == 0.0

    @property
    def uncertain(self) -> bool:
        return 0.0 < self.play_probability < 1.0

    def days_out(self, today: date | None = None) -> int | None:
        """Días desde que empezó la baja. Sirve para estimar partidos perdidos."""
        if self.since is None:
            return None
        return ((today or datetime.now(timezone.utc).date()) - self.since).days


def _parse_date(raw) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw[:len(fmt) + 2], fmt).date()
        except ValueError:
            continue
    return None


def parse_payload(payload: dict) -> list[InjuryReport]:
    """Convierte el JSON de ESPN en partes normalizados.

    Tolerante por diseño: una entrada sin nombre de jugador se descarta en vez
    de romper la corrida entera. Un parte con un equipo ilegible sigue
    sirviendo para los otros veintinueve.
    """
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")

    out: list[InjuryReport] = []
    for team_block in payload.get("injuries") or []:
        if not isinstance(team_block, dict):
            continue
        team = team_block.get("displayName") or team_block.get("id") or ""
        for entry in team_block.get("injuries") or []:
            if not isinstance(entry, dict):
                continue
            athlete = entry.get("athlete") or {}
            name = athlete.get("displayName") or athlete.get("shortName")
            if not name:
                continue
            position = ((athlete.get("position") or {}).get("abbreviation")
                        or (athlete.get("position") or {}).get("name") or "")
            abbr = (athlete.get("team") or {}).get("abbreviation")
            details = entry.get("details") or {}
            out.append(InjuryReport(
                player=name,
                team=abbr or team,
                position=position,
                status=entry.get("status") or "",
                since=_parse_date(entry.get("date")),
                return_date=_parse_date(details.get("returnDate")),
                comment=(entry.get("shortComment") or "")[:300],
            ))
    return out


def by_team(reports: list[InjuryReport]) -> dict[str, list[InjuryReport]]:
    """Agrupa por equipo, que es como el motor los consume."""
    grouped: dict[str, list[InjuryReport]] = {}
    for r in reports:
        grouped.setdefault(r.team, []).append(r)
    return grouped


def expected_loss(report: InjuryReport, contribution: float) -> float:
    """Cuánta producción se pierde de verdad con esta baja.

    Pondera por la probabilidad de que juegue: un dudoso no se descuenta
    entero. `contribution` es lo que el jugador aporta por partido —puntos,
    goles, yardas— en las unidades del modelo que vaya a usarlo.
    """
    if contribution < 0:
        raise ValueError("contribution cannot be negative")
    return contribution * (1.0 - report.play_probability)


def team_expected_loss(reports: list[InjuryReport],
                       contributions: dict[str, float]) -> float:
    """Producción esperada que pierde un equipo, sumando sus bajas.

    Un jugador sin contribución conocida aporta cero: el modelo no inventa
    cuánto anota alguien que no tiene números cargados.
    """
    return sum(expected_loss(r, contributions.get(r.player, 0.0)) for r in reports)


def fetch_payload(sport: str, timeout: float = 20.0) -> dict:
    """Baja el parte de ESPN. Lo único que necesita red.

    No corre en el entorno donde se escribió este módulo, que no alcanza
    site.api.espn.com. Está pensado para la máquina del usuario o para Render.
    """
    key = sport.strip().lower()
    if key not in SPORT_PATHS:
        raise ValueError(f"sport must be one of {sorted(SPORT_PATHS)}")
    import json
    import urllib.request

    url = ESPN_INJURIES.format(path=SPORT_PATHS[key])
    req = urllib.request.Request(url, headers={"User-Agent": "sportlab/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch(sport: str, timeout: float = 20.0) -> list[InjuryReport]:
    """Atajo: baja y normaliza en un paso."""
    return parse_payload(fetch_payload(sport, timeout))
