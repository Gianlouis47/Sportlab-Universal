"""Lineas de jugadores de cada partido, con los precios de DraftKings que publica ESPN.

Son de referencia: appuesta.do no se puede leer desde GitHub. Aqui no se proyecta
nada; se muestra la linea que hay en el mercado.

ESPN da dos filas por jugador y mercado sin decir cual es el mas. Comprobado el
1-ene-2027: la primera es el mas. Coincidio en 20 de 20 lineas comparables de
appuesta.do del 30-dic y con la escalera de "N o mas" (`Milestones`), que se usa
para corregir el orden si algun dia cambia. En NFL ESPN publica la linea sin precio.
"""
from __future__ import annotations

import re
from collections import defaultdict
from math import floor
from urllib.error import HTTPError

from sportlab.ingest.injuries import SPORT_PATHS
from sportlab.lineas import needed
from sportlab.mercado import american

PROPS = ("https://sports.core.api.espn.com/v2/sports/{sport}/leagues/{league}/events/{id}/competitions/{id}"
         "/odds/100/propBets?limit=1000&page={page}")
ROSTER = "https://site.api.espn.com/apis/site/v2/sports/{path}/teams/{team}/roster"
MARGIN = (0.98, 1.35)   # lo que pueden sumar el mas y el menos; fuera de ahi el precio esta mal

# Nombre en ESPN -> nombre en el tablero, en el orden en que se muestran.
MARKETS = {
    "nba": {"Total Points": "Puntos", "Total Rebounds": "Rebotes", "Total Assists": "Asistencias",
            "Total 3-Point Field Goals": "Triples", "Total Points, Rebounds, and Assists": "Pts + Reb + Ast",
            "Total Points and Rebounds": "Pts + Reb", "Total Points and Assists": "Pts + Ast",
            "Total Assists and Rebounds": "Reb + Ast", "Total Steals": "Robos", "Total Blocks": "Tapones"},
    "nhl": {"Total Shots on Goal": "Tiros a puerta", "Anytime Goalscorer": "Anota gol", "Total Points": "Puntos",
            "Total Assists": "Asistencias", "Total Saves": "Atajadas", "Total Blocked Shots": "Tiros bloqueados"},
    "nfl": {"Total Passing Yards": "Yardas por pase", "Total Rushing Yards": "Yardas por carrera",
            "Total Receiving Yards": "Yardas por recepción", "Total Receptions": "Recepciones",
            "Total Passing Touchdowns": "Pases de touchdown", "Total Pass Completions": "Pases completos",
            "Total Passing Attempts": "Pases intentados", "Total Carries": "Acarreos",
            "Total Rushing Plus Receiving Yards": "Carrera + recepción", "Total Kicking Points": "Puntos del pateador"},
}
LADDERS = {"Total Points": "Points Milestones", "Total Rebounds": "Rebounds Milestones",
           "Total Assists": "Assists Milestones", "Total 3-Point Field Goals": "3-Point Field Goals Milestones",
           "Total Shots on Goal": "Shots on Goal Milestones", "Total Blocked Shots": "Blocked Shots Milestones"}
YES_ONLY = {"Anytime Goalscorer"}


def parse_roster(payload: dict) -> dict[str, str]:
    """Nombre por numero de ESPN. NBA lo da en una lista; NHL y NFL, por grupos de posicion."""
    out = {}
    for entry in payload.get("athletes") or []:
        for player in entry.get("items", [entry]):
            out[str(player["id"])] = player["displayName"]
    return out


def _pair(rows: list[tuple], ladder: dict[float, int]) -> list | None:
    """[linea, mas, menos] si las dos filas son de la misma linea y los precios cuadran."""
    if len(rows) != 2 or rows[0][0] is None or rows[0][0] != rows[1][0]:
        return None
    line, over, under = rows[0][0], rows[0][1], rows[1][1]
    if over is None or under is None:
        return [line, None, None]
    step = ladder.get(floor(line) + 1)
    if step is not None and step == under != over:
        over, under = under, over
    return [line, over, under] if MARGIN[0] <= needed(over) + needed(under) <= MARGIN[1] else None


def parse_props(items: list[dict], sport: str, rosters: dict[str, dict[str, str]]) -> list[dict]:
    """Mercados con sus filas [equipo, jugador, linea, mas, menos], de la linea mas alta a la mas baja.

    Quien no esta en la plantilla de ninguno de los dos equipos no juega este partido: se omite.
    """
    who = {i: (team, name) for team, names in rosters.items() for i, name in names.items()}
    found: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for item in items:
        player = re.search(r"/athletes/(\d+)", (item.get("athlete") or {}).get("$ref", ""))
        if player and player[1] in who:
            market = item["type"]["name"].removesuffix(" (incl. overtime)")
            line = ((item.get("current") or {}).get("target") or {}).get("value")
            price = american(((item.get("odds") or {}).get("american") or {}).get("value"))
            found[market][player[1]].append((line, price))
    out = []
    for market, label in MARKETS[sport].items():
        rows = []
        for player, offers in found.get(market, {}).items():
            if market in YES_ONLY:
                line = [None, offers[0][1], None] if offers[0][1] is not None else None
            else:
                line = _pair(offers, dict(found.get(LADDERS.get(market), {}).get(player, [])))
            if line:
                rows.append([*who[player], *line])
        if rows:
            rows.sort(key=lambda r: (-(r[2] or 0), -needed(r[3]) if r[3] else 0, r[1]))
            out.append({"mercado": label, "filas": rows})
    return out


def load(sport: str, games: list[dict], read, now: str) -> tuple[dict[str, dict], list[str]]:
    """Lineas por partido y los partidos que fallaron. `read(url)` devuelve el JSON ya abierto.

    Un 404 es que la casa todavia no abrio jugadores para ese partido: no es un fallo.
    """
    path, rosters, out, failed = SPORT_PATHS[sport], {}, {}, []
    parent, league = path.split("/")
    for g in games:
        try:
            try:
                items, page, pages = [], 1, 1
                while page <= pages:
                    data = read(PROPS.format(sport=parent, league=league, id=g["id"].split("-")[1], page=page))
                    items, page, pages = items + (data.get("items") or []), page + 1, data.get("pageCount") or 1
            except HTTPError as e:
                if e.code == 404:
                    continue
                raise
            for team in (g["away"], g["home"]):
                if team not in rosters:
                    rosters[team] = parse_roster(read(ROSTER.format(path=path, team=team)))
            markets = parse_props(items, sport, {t: rosters[t] for t in (g["away"], g["home"])})
            if markets:
                out[g["id"]] = {"leido": now, "mercados": markets}
        except Exception as e:      # un partido con datos raros no deja sin lineas a los demas
            failed.append(f"{g['away']}@{g['home']} {type(e).__name__}")
    return out, failed
