"""Jugadores de cada partido: linea de la casa, proyeccion y lineas alternativas.

La linea es la de DraftKings que publica ESPN, de referencia: appuesta.do no se
puede leer desde GitHub. La proyeccion junta la casa y el modelo propio
(`models/jugadores_ml.py`); sin linea queda el modelo solo, y sin historial
reciente, la casa sola.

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
from sportlab.mercado import american, fair
from sportlab.models import jugadores_ml as modelo
from sportlab.props import HOUSE_WEIGHT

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


# Desde que media vale la pena mostrar un mercado sin linea de la casa.
FLOOR = {"Puntos": 4, "Rebotes": 2, "Asistencias": 1, "Triples": 0.6, "Robos": 0.6, "Tapones": 0.5, "Pts + Reb + Ast": 8,
         "Pts + Reb": 6, "Pts + Ast": 6, "Reb + Ast": 3, "nhl Puntos": 0.25, "nhl Asistencias": 0.15, "Tiros a puerta": 1,
         "Anota gol": 0.1, "Tiros bloqueados": 0.8, "Atajadas": 15, "Yardas por pase": 120, "Yardas por carrera": 12,
         "Yardas por recepción": 12, "Recepciones": 1.5, "Pases de touchdown": 0.6, "Pases completos": 12,
         "Pases intentados": 18, "Acarreos": 4, "Carrera + recepción": 15, "Puntos del pateador": 3}
REGULAR = {"nba": 14, "nhl": 12, "nfl": 0}      # minutos esperados de quien se muestra sin linea


def parse_roster(payload: dict) -> dict[str, tuple[str, str]]:
    """(nombre, posicion) por numero de ESPN. NBA lo da en una lista; NHL y NFL, por grupos de posicion."""
    out = {}
    for entry in payload.get("athletes") or []:
        for player in entry.get("items", [entry]):
            out[str(player["id"])] = (player["displayName"], (player.get("position") or {}).get("abbreviation", ""))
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


def parse_props(items: list[dict], sport: str) -> dict[str, dict[str, list]]:
    """{jugador de ESPN: {mercado: [linea, mas, menos]}}. Sin linea cuando solo se ofrece que lo haga."""
    found: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for item in items:
        player = re.search(r"/athletes/(\d+)", (item.get("athlete") or {}).get("$ref", ""))
        if player:
            market = item["type"]["name"].removesuffix(" (incl. overtime)")
            line = ((item.get("current") or {}).get("target") or {}).get("value")
            price = american(((item.get("odds") or {}).get("american") or {}).get("value"))
            found[player[1]][market].append((line, price))
    out = {}
    for player, markets in found.items():
        lines = {}
        for market, label in MARKETS[sport].items():
            offers = markets.get(market)
            if not offers:
                continue
            if market in YES_ONLY:
                line = [None, offers[0][1], None] if offers[0][1] is not None else None
            else:
                line = _pair(offers, dict(markets.get(LADDERS.get(market), [])))
            if line:
                lines[label] = line
        if lines:
            out[player] = lines
    return out


def project(sport: str, market: str, mean: float | None, line: list | None, recent: list[float]) -> dict:
    """Lo que se muestra de un mercado: casa, proyeccion, alternativas y los ultimos partidos."""
    spread = modelo.variance(sport, market)
    house = None
    if line and line[0] is not None:
        # Sin precio (NFL) la linea se toma como el punto medio de la casa.
        house = modelo.house_mean(line[0], fair(line[1], line[2]) or 0.5, spread)
    if house is not None:
        mean = house if mean is None else HOUSE_WEIGHT * house + (1 - HOUSE_WEIGHT) * mean
    if mean is None:
        return {}
    steps = [(0.5, modelo.prob_over(mean, 0.5, spread))] if market == "Anota gol" else modelo.ladder(
        mean, spread, line[0] if line else None)
    return {"proy": round(mean, 1 if mean >= 3 else 2), "alt": [[x, round(100 * p)] for x, p in steps],
            **({"casa": line} if line else {}), **({"ult": [int(x) for x in recent]} if recent else {})}


def short(name: str) -> str:
    """Nombre como lo escribe la NHL: inicial y apellido."""
    first, _, rest = name.partition(" ")
    return f"{first[:1]}{rest}"


class Players:
    """Historial de un deporte, buscado por el jugador de ESPN."""

    def __init__(self, sport: str, form, names: dict, key, club: dict[str, str] | None = None) -> None:
        self.sport, self.form, self.key, self.club = sport, form, key, club or {}
        self.names = {(t, key(n), g): i for (t, n, g), i in names.items()}

    def find(self, team: str, espn: str, name: str, position: str) -> str | None:
        if self.sport == "nba":
            return espn if espn in self.form.players else None
        if self.sport == "nhl":
            group = position if position in ("D", "G") else "F"
            return self.names.get((self.club.get(team, team), self.key(short(name)), group))
        return self.names.get((team, self.key(name), "K" if position == "PK" else position))

    def _expected(self, player, name: str, position: str, starter: str | None, house_open: bool) -> bool:
        """Si se espera que pese en el partido alguien a quien la casa no le puso linea."""
        if self.sport == "nhl" and position == "G":
            return starter is not None and self.key(starter) == self.key(name)
        if self.sport == "nfl" and position == "QB":
            return not house_open       # con la casa abierta, el que no tiene linea es el suplente
        return player.time / player.weight >= REGULAR[self.sport]

    def card(self, team: str, rival: str, espn: str, name: str, position: str, lines: dict, starter: str | None,
             house_open: bool) -> dict | None:
        """Un jugador con sus mercados, o None si no se espera que pese en el partido."""
        who = self.find(team, espn, name, position) if self.form else None
        player = self.form.players[who] if who and self.form.ready(who) else None
        if player and not lines and not self._expected(player, name, position, starter, house_open):
            player = None
        values = self.form.expect(who, self.form.rival(self.club.get(rival, rival))) if player else None
        markets = {}
        for market in MARKETS[self.sport].values():
            line = lines.get(market)
            mean = self.form.market(values, market) if player else None
            floor_ = FLOOR.get(f"{self.sport} {market}") or FLOOR[market]
            if line or (mean is not None and mean >= floor_):
                recent = [self.form.market(v, market) for v in player.recent[::-1]] if player else []
                if shown := project(self.sport, market, mean, line, recent):
                    markets[market] = shown
        return {"equipo": team, "jugador": name, "pos": position, "mercados": markets} if markets else None


# Mercado que ordena la lista, de mas a menos importante para cada tipo de jugador.
ORDER = {"Atajadas": 100, "Yardas por pase": 100, "Carrera + recepción": 10, "Yardas por recepción": 10, "Pts + Reb + Ast": 10,
         "Puntos": 5, "Tiros a puerta": 1}


def _weight(card: dict) -> float:
    return next((card["mercados"][m]["proy"] * w for m, w in ORDER.items() if m in card["mercados"]), 0.0)


def load(sport: str, games: list[dict], read, now: str, players: Players) -> tuple[dict[str, dict], list[str]]:
    """Jugadores por partido y los partidos que fallaron. `read(url)` devuelve el JSON ya abierto.

    Un 404 es que la casa todavia no abrio jugadores para ese partido: queda el modelo solo.
    """
    path, rosters, out, failed = SPORT_PATHS[sport], {}, {}, []
    parent, league = path.split("/")
    for g in games:
        try:
            items, page, pages = [], 1, 1
            try:
                while page <= pages:
                    data = read(PROPS.format(sport=parent, league=league, id=g["id"].split("-")[1], page=page))
                    items, page, pages = items + (data.get("items") or []), page + 1, data.get("pageCount") or 1
            except HTTPError as e:
                if e.code != 404:
                    raise
            lines, cards = parse_props(items, sport), []
            for side, other, k in (("away", "home", 1), ("home", "away", 0)):
                team = g[side]
                if team not in rosters:
                    rosters[team] = parse_roster(read(ROSTER.format(path=path, team=team)))
                starter = (g.get("goalies") or (None, None))[k]
                found = [players.card(team, g[other], i, name, pos, lines.get(i, {}), starter, bool(lines))
                         for i, (name, pos) in rosters[team].items()]
                cards += sorted(filter(None, found), key=lambda c: -_weight(c))
            if cards:
                out[g["id"]] = {"leido": now, "casa": any("casa" in m for c in cards for m in c["mercados"].values()), "lista": cards}
        except Exception as e:      # un partido con datos raros no deja sin jugadores a los demas
            failed.append(f"{g['away']}@{g['home']} {type(e).__name__}")
    return out, failed
