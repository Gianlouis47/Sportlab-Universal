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

`tools/leer_appuesta.js` hace la lectura y este modulo la convierte y la valida:

    python -m sportlab.lineas lectura.txt --dia 2026-12-29 --hora 15:55 --out lineas.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from sportlab.projection import Projection

LIMITS = {"nhl": (1.5, 12.5, 5.5), "nba": (150, 300, 40), "nfl": (15, 90, 40)}  # total min, max; handicap max


# Solo los nombres de appuesta.do cuya primera palabra no es la abreviatura de ESPN.
TEAMS = {"CLB": "CBJ", "CAL": "CGY", "VGS": "VGK", "WAS": "WSH", "WIN": "WPG", "NY Rangers": "NYR",
         "NY Islanders": "NYI", "Utah Mammoth": "UTA", "LA Clippers": "LAC", "LA Lakers": "LAL", "UTA Jazz": "UTAH"}


def team(name: str) -> str:
    first = name.split()[0]
    return TEAMS.get(name) or TEAMS.get(first, first)


def parse_capture(text: str) -> dict:
    """Saca los partidos del volcado del navegador, venga suelto o envuelto por la herramienta."""
    try:
        wrapped = json.loads(text)
        text = wrapped[0]["text"] if isinstance(wrapped, list) else wrapped
    except ValueError:
        pass
    body = text[text.index("@@INI@@") + 7:text.index("@@FIN@@")]
    try:
        return json.loads(body)
    except ValueError:      # el resultado llego como texto entre comillas: comillas escapadas
        return json.loads(body.replace('\\"', '"').replace("\\\\", "\\"))


def convert(captured: dict, day: str) -> list[dict]:
    """Una lectura del navegador al formato de `problems` y `evaluate`."""
    games = []
    for g in captured.values():
        head = g["head"].split("|")
        first = next(i for i, x in enumerate(head) if "•" in x and "/" not in x) + 1
        first += head[first] == "EN VIVO"
        away, home, win = team(head[first]), team(head[first + 1]), g["gan"].split("|")
        totals, handicaps = [], []
        for step in (x for ladder in g["lad"] for x in ladder):
            market, a, *rest = [x for x in step.split("|") if x != "BB"]
            if market.startswith("Totales"):
                over, under, low = rest[0], rest[2], rest[1]
                if a.split()[-1] != low.split()[-1]:
                    raise ValueError(f"mas y menos de lineas distintas: {step}")
                totals.append([float(a.split()[-1]), int(over), int(under)])
            elif market.startswith("Hándicap"):
                line_a, odds_a, b, line_b, odds_b = rest[:5]
                if float(line_a) != -float(line_b):
                    raise ValueError(f"handicaps que no son opuestos: {step}")
                handicaps += [[team(a), float(line_a), int(odds_a)], [team(b), float(line_b), int(odds_b)]]
        game = {"sport": g["liga"], "date": day, "away": away, "home": home,
                "ganador": {team(win[0]): int(win[1]), team(win[2]): int(win[3])},
                "totales": sorted(totals), "handicaps": sorted(handicaps)}
        if g.get("reg"):
            ladder: dict[float, list] = {}
            for side, line, odds in re.findall(r"(Más|Menos) de ([\d.]+)\|([+-]\d+)", g["reg"].split("Totales (")[0]):
                ladder.setdefault(float(line), [None, None])[side == "Menos"] = int(odds)
            game["totales_reglamento"] = sorted([line, *odds] for line, odds in ladder.items())
        games.append(game)
    return games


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


OPENING = 0.02                  # cuanto paga de mas para anotarla
OPENING_RANGE = (0.35, 0.70)    # en las colas la diferencia es error de la curva, no del precio


def opening(offers: list[dict]) -> dict | None:
    """La mejor abertura del partido: un precio que paga mas de lo que vale. Una por partido.

    Las lineas de un mismo partido ganan o pierden juntas: contarlas todas inflaria
    la muestra. Se anotan para medirlas; no son una recomendacion.
    """
    low, high = OPENING_RANGE
    good = [x for x in offers if x["ventaja"] >= OPENING and low <= x["prob"] <= high
            and x["mercado"] in ("ganador", "total", "hándicap")
            and not (x["mercado"] == "hándicap" and "+" in x["jugada"])]
    return max(good, key=lambda x: x["ventaja"], default=None)


def won(offer: dict, home: str, home_score: int, away_score: int) -> bool | None:
    """Si la jugada gano con el marcador final. None si se devuelve el dinero."""
    if offer["mercado"] == "ganador":
        gap = home_score - away_score if offer["jugada"] == home else away_score - home_score
    elif offer["mercado"] == "total":
        side, line = offer["jugada"].split()
        gap = (home_score + away_score - float(line)) * (1 if side == "más" else -1)
    else:
        team, line = offer["jugada"].rsplit(" ", 1)
        gap = (home_score - away_score if team == home else away_score - home_score) + float(line)
    return None if gap == 0 else gap > 0


def openings(rows: list[dict]) -> list[dict]:
    """Aberturas de los partidos con lineas guardadas, con su resultado si ya terminaron."""
    out = []
    for r in rows:
        best = opening(r.get("casa") or [])
        if best:
            result = won(best, r["home"], r["hs"], r["as"]) if r["done"] else None
            out.append({"id": r["id"], "date": r["date"], "sport": r["sport"], "away": r["away"], "home": r["home"],
                        "terminado": r["done"], "gano": result, **best})
    return sorted(out, key=lambda x: (x["date"], -x["ventaja"]))


def main() -> None:
    ap = argparse.ArgumentParser(description="Convierte y valida una lectura de appuesta.do")
    ap.add_argument("lectura", type=Path)
    ap.add_argument("--dia", required=True, help="AAAA-MM-DD")
    ap.add_argument("--hora", required=True, help="HH:MM dominicana de la lectura")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    games = convert(parse_capture(args.lectura.read_text(encoding="utf-8")), args.dia)
    good = []
    for g in games:
        bad = problems(g)
        print(f"{g['sport']} {g['away']}@{g['home']}: {'; '.join(bad) or 'ok'}")
        good += [] if bad else [g]
    args.out.write_text(json.dumps({"casa": "appuesta.do", "leido": f"{args.dia}T{args.hora}-04:00", "juegos": good},
                                   ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
