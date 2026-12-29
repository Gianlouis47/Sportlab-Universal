"""Lineas de appuesta.do, la casa principal, leidas desde el PC del usuario.

El servidor de cuotas rechaza las conexiones de centros de datos, asi que GitHub
no puede leerlas: se capturan en un navegador normal y llegan como JSON a la rama
`lineas`. Solo lectura; nunca se selecciona una cuota ni se toca la cuenta.

    {"casa": "appuesta.do", "leido": "2026-12-29T15:55-04:00", "juegos": [
      {"sport": "nhl", "date": "2026-12-29", "away": "SJ", "home": "CGY",
       "ganador": {"SJ": 110, "CGY": -130},
       "totales": [[6.5, 100, -120]],              # linea, mas, menos (incluye prorroga)
       "totales_reglamento": [[5.5, -150, 120]],   # solo NHL: sin prorroga
       "handicaps": [["SJ", 1.5, -230], ["CGY", 2.5, -600]]}]}

Una cuota que no se vio va como null: no se inventa ni se rellena con cero. Los
equipos usan la abreviatura de ESPN.
"""
from __future__ import annotations

from sportlab.projection import Projection

LIMITS = {"nhl": (1.5, 12.5, 5.5), "nba": (150, 300, 40), "nfl": (15, 90, 40)}  # total min, max; handicap max


def needed(odds: int) -> float:
    """Con que frecuencia hay que acertar para no perder a ese precio."""
    return -odds / (100 - odds) if odds < 0 else 100 / (100 + odds)


def _price(x) -> bool:
    return x is None or (isinstance(x, int) and not isinstance(x, bool) and 100 <= abs(x) <= 50000)


def _ordered(prices: list, rising: bool) -> bool:
    """En una escalera la probabilidad implicita avanza en un solo sentido."""
    p = [needed(x) for x in prices if x is not None]
    return all((b >= a - 0.005) if rising else (b <= a + 0.005) for a, b in zip(p, p[1:]))


def problems(game: dict) -> list[str]:
    """Errores de copia: un numero mal leido de la pantalla no puede llegar al modelo."""
    out, sport = [], game.get("sport")
    if sport not in LIMITS:
        return [f"deporte desconocido: {sport}"]
    low, high, cap = LIMITS[sport]
    teams = {game.get("home"), game.get("away")}
    if set(game.get("ganador") or {}) - teams:
        out.append("ganador con un equipo que no juega")
    if not all(_price(x) for x in (game.get("ganador") or {}).values()):
        out.append("precio imposible en ganador")
    for name in ("totales", "totales_reglamento"):
        rows = sorted(game.get(name) or [])
        if any(not low <= r[0] <= high for r in rows):
            out.append(f"linea fuera de rango en {name}")
        if any(not _price(x) for r in rows for x in r[1:]):
            out.append(f"precio imposible en {name}")
        elif not _ordered([r[1] for r in rows], False) or not _ordered([r[2] for r in rows], True):
            out.append(f"escalera desordenada en {name}")
        for _, over, under in rows:
            if _price(over) and _price(under) and over and under and not 0.98 <= needed(over) + needed(under) <= 1.35:
                out.append(f"mas y menos no cuadran en {name}")
                break
    by_team: dict[str, list] = {}
    for team, line, odds in game.get("handicaps") or []:
        if team not in teams or abs(line) > cap or not _price(odds):
            out.append("handicap imposible")
        else:
            by_team.setdefault(team, []).append((line, odds))
    if any(not _ordered([o for _, o in sorted(rows)], True) for rows in by_team.values()):
        out.append("escalera desordenada en handicaps")
    return out


def index(data: dict | None, day: str) -> tuple[dict[tuple, dict], list[str]]:
    """Juegos validos por (deporte, fecha, visita, local) y avisos de lo descartado."""
    if not data:
        return {}, []
    if data["leido"][:10] != day:
        return {}, [f"las lineas de appuesta.do son del {data['leido'][:10]}: no se usan"]
    good, notes = {}, []
    for g in data["juegos"]:
        bad = problems(g)
        if bad:
            notes.append(f"appuesta.do {g.get('away')}@{g.get('home')}: {'; '.join(bad)}")
        else:
            good[g["sport"], g["date"], g["away"], g["home"]] = g
    return good, notes


def main_total(game: dict) -> float | None:
    """La linea mas pareja es la principal."""
    rows = [r for r in game.get("totales") or [] if r[1] and r[2]]
    return min(rows, key=lambda r: abs(needed(r[1]) - needed(r[2])))[0] if rows else None


def main_handicap(game: dict) -> float | None:
    """Handicap principal visto desde el local."""
    rows = [(line, odds) for team, line, odds in game.get("handicaps") or [] if team == game["home"] and odds]
    return min(rows, key=lambda r: abs(needed(r[1]) - 0.52))[0] if rows else None


def evaluate(p: Projection, game: dict) -> list[dict]:
    """Cada linea ofrecida: que dice el modelo y cuanto pide el precio."""
    out = []

    def add(market: str, pick: str, prob: float, odds: int | None) -> None:
        if odds:
            out.append({"mercado": market, "jugada": pick, "precio": odds, "prob": round(prob, 4),
                        "pide": round(needed(odds), 4), "ventaja": round(prob - needed(odds), 4)})

    for team, odds in (game.get("ganador") or {}).items():
        add("ganador", team, p.covers(team, 0), odds)
    for line, over, under in sorted(game.get("totales") or []):
        # En lineas enteras el empate devuelve el dinero: se mide sobre lo que si se decide.
        a, b = p.over(line), p.under(line)
        add("total", f"más {line:g}", a / (a + b), over)
        add("total", f"menos {line:g}", b / (a + b), under)
    for line, over, under in sorted(game.get("totales_reglamento") or []):
        a, b = p.regulation_over(line), p.regulation_under(line)
        add("total sin prórroga", f"más {line:g}", a / (a + b), over)
        add("total sin prórroga", f"menos {line:g}", b / (a + b), under)
    for team, line, odds in sorted(game.get("handicaps") or [], key=lambda r: (r[0], r[1])):
        win = p.covers(team, line)
        lose = p.covers(p.away if team == p.home else p.home, -line)
        add("hándicap", f"{team} {line:+g}", win / (win + lose), odds)
    return out
