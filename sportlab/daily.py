"""Analisis diario automatico: partidos de hoy y de mañana, sin intervencion.

    python -m sportlab.daily --out panel.json

Baja calendario, resultados, bajas y valor de jugadores; proyecta con
`sportlab.projection`; congela cada pronostico cuando empieza el partido y lo
califica cuando termina. Se ejecuta en GitHub Actions, que si alcanza las fuentes.

Si una fuente falla se anota en `fuentes` y se ve en el panel: una baja sin
valor conocido aparece como "sin descontar", nunca se omite en silencio.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import unicodedata
import urllib.request
from collections import defaultdict
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sportlab import jugadores, libreta, lineas, mercado
from sportlab.ingest import reporte_nba
from sportlab.models import jugadores_ml
from sportlab.ingest.injuries import SPORT_PATHS, InjuryReport, by_team, describe, fetch
from sportlab.projection import (CALIBRATION, AbsenceImpact, Projection, TeamForm, nba_absence,
                                 nhl_goalie_absence, nhl_skater_absence, nhl_starter, project)

LOCAL = timezone(timedelta(hours=-4))       # hora dominicana, sin horario de verano
MIN_GAMES = {"nba": 10, "nhl": 10, "nfl": 5}  # los mismos minimos de la calibracion
SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=1000&dates={month}"
NHL_CLUB = "https://api-web.nhle.com/v1/club-stats/{team}/{s}/2"
BREF = "https://www.basketball-reference.com/leagues/NBA_{y}_advanced.html"
BREF_TEAM = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "PHX": "PHO", "BKN": "BRK",
             "CHA": "CHO", "WSH": "WAS", "UTAH": "UTA"}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (sportlab)"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8")


def key(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", plain))


def home_handicap(odds: dict) -> float | None:
    """Handicap del local: negativo si es favorito. El signo sale de quien es favorito."""
    if odds.get("spread") is None:
        return None
    fav = (odds.get("homeTeamOdds") or {}).get("favorite")
    return odds["spread"] if fav is None else (-1 if fav else 1) * abs(odds["spread"])


def house_odds(odds: dict) -> dict:
    """Precio vigente de la casa de referencia. Lo que falte va como None."""
    def price(market: str, side: str) -> int | None:
        quote = ((odds.get(market) or {}).get(side) or {}).get("close") or {}
        return mercado.american(quote.get("odds"))
    return {"handicap": home_handicap(odds), "total": odds.get("overUnder"),
            "gana_local": price("moneyline", "home"), "gana_visita": price("moneyline", "away"),
            "mas": price("total", "over"), "menos": price("total", "under")}


def probable_goalie(competitor: dict) -> str | None:
    """Portero que abre segun ESPN. Se usa aunque no este confirmado."""
    for p in competitor.get("probables") or []:
        if p.get("name") == "probableStartingGoalie":
            return (p.get("athlete") or {}).get("displayName")
    return None


def parse_events(payload: dict, sport: str) -> list[dict]:
    games = []
    for e in payload.get("events") or []:
        c = e["competitions"][0]
        side = {t["homeAway"]: t for t in c["competitors"]}
        if set(side) != {"home", "away"} or not all(t["team"].get("abbreviation") for t in side.values()):
            continue    # Juego de Estrellas y cruces por definir: no hay equipo que proyectar
        odds = next((o for o in c.get("odds") or [] if o), {})
        start = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(LOCAL)
        games.append({
            "id": f"{sport}-{e['id']}", "sport": sport, "type": (e.get("season") or {}).get("type"),
            "date": start.date().isoformat(), "time": start.strftime("%H:%M"),
            "state": e["status"]["type"]["state"], "done": bool(e["status"]["type"].get("completed")),
            "home": side["home"]["team"]["abbreviation"], "away": side["away"]["team"]["abbreviation"],
            "home_name": side["home"]["team"].get("displayName", ""),
            "away_name": side["away"]["team"].get("displayName", ""),
            "hs": int(float(side["home"].get("score") or 0)), "as": int(float(side["away"].get("score") or 0)),
            "mkt_handicap": home_handicap(odds) if sport != "nhl" else None,
            "mkt_total": odds.get("overUnder"), "odds": house_odds(odds),
            "goalies": [probable_goalie(side["home"]), probable_goalie(side["away"])]})
    return games


def season_games(sport: str, today: date) -> list[dict]:
    """Temporada completa, mes a mes: ESPN rechaza los rangos de fechas."""
    y, m = (today.year if today.month >= 9 else today.year - 1), 9
    last, out = today + timedelta(days=1), {}
    while (y, m) <= (last.year, last.month):
        url = SCOREBOARD.format(path=SPORT_PATHS[sport], month=f"{y}{m:02d}")
        for g in parse_events(json.loads(get(url)), sport):
            out[g["id"]] = g
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return sorted(out.values(), key=lambda g: (g["date"], g["time"]))


def season_ratios(acc: dict[str, list]) -> dict[str, tuple[float, float]]:
    """Ataque y defensa de cada equipo contra la liga. `acc`: (juegos, a favor, en contra, ...)."""
    games = sum(r[0] for r in acc.values())
    if not games:
        return {}
    league = sum(r[1] for r in acc.values()) / games
    return {t: (r[1] / r[0] / league, r[2] / r[0] / league) for t, r in acc.items() if r[0]}


def previous_season(sport: str, today: date) -> dict[str, tuple[float, float]]:
    """Como termino cada equipo la temporada pasada."""
    first = today.year if today.month >= 9 else today.year - 1
    acc: dict[str, list] = defaultdict(lambda: [0, 0, 0])
    for g in season_games(sport, date(first, 4, 30)):
        if g["type"] == 2 and g["done"]:
            for t, f, c in ((g["home"], g["hs"], g["as"]), (g["away"], g["as"], g["hs"])):
                r = acc[t]
                r[0] += 1; r[1] += f; r[2] += c
    return season_ratios(acc)


def forms(games: list[dict], day: str,
          prior: dict[str, tuple[float, float]] | None = None) -> tuple[dict[str, TeamForm], float]:
    """Forma de cada equipo con lo jugado ANTES de `day`."""
    acc = defaultdict(lambda: [0, 0, 0, ""])
    for g in games:
        if g["type"] != 2 or not g["done"] or g["date"] >= day:
            continue
        for t, f, c in ((g["home"], g["hs"], g["as"]), (g["away"], g["as"], g["hs"])):
            r = acc[t]
            r[0] += 1; r[1] += f; r[2] += c; r[3] = g["date"]
    n = sum(r[0] for r in acc.values())
    ayer = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    # Para mañana cuenta tambien quien juega hoy aunque no haya terminado.
    played = {t for g in games if g["date"] == ayer for t in (g["home"], g["away"])}
    return ({t: TeamForm(t, r[0], r[1], r[2], t in played, *(prior or {}).get(t, (1.0, 1.0))) for t, r in acc.items()},
            sum(r[1] for r in acc.values()) / n if n else 0.0)


def miss_probability(r: InjuryReport, day: str) -> float:
    if r.play_probability > 0:
        return 1 - r.play_probability
    # Fuera, pero con regreso previsto para ese dia o antes: mitad y mitad.
    return 0.5 if r.return_date and r.return_date.isoformat() <= day else 1.0


def nba_values(season: int) -> dict[tuple[str, str], tuple]:
    html = get(BREF.format(y=season)).replace("<!--", "").replace("-->", "")
    out = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cell = {k: re.sub(r"<[^>]+>", "", v).strip()
                for k, v in re.findall(r'data-stat="(\w+)"[^>]*>(.*?)</t[dh]>', row, re.S)}
        try:
            out.setdefault((key(cell["name_display"]), cell["team_name_abbr"]), (
                int(cell["games"]), float(cell["mp"]), float(cell["obpm"]), float(cell["dbpm"])))
        except (KeyError, ValueError):
            continue
    return out


NHL_TEAM = {"LA": "LAK", "NJ": "NJD", "SJ": "SJS", "TB": "TBL", "UTAH": "UTA"}


NHL_TEAMS = ("ANA BOS BUF CGY CAR CHI COL CBJ DAL DET EDM FLA LAK MIN MTL NSH NJD NYI NYR OTT PHI PIT "
             "SJS SEA STL TBL TOR UTA VAN VGK WSH WPG").split()


def nhl_previous_goalies(season: int) -> dict[str, tuple[int, int]]:
    """(tiros, goles) de la temporada anterior, sumando equipos: el portero pudo cambiar."""
    out: dict[str, tuple[int, int]] = {}
    for t in NHL_TEAMS:
        for p in json.loads(get(NHL_CLUB.format(team=t, s=f"{season - 2}{season - 1}")))["goalies"]:
            k = key(f"{p['firstName']['default']} {p['lastName']['default']}")
            shots, goals = out.get(k, (0, 0))
            out[k] = (shots + p["shotsAgainst"], goals + p["goalsAgainst"])
    return out


def starter_impact(goalie: str, team: list[tuple[str, int, int]],
                   previous: dict[str, tuple[int, int]]) -> AbsenceImpact:
    now = next(((s, g) for n, s, g in team if n == key(goalie)), (0, 0))
    before = previous.get(key(goalie), (0, 0))
    return nhl_starter(goalie, (now[0] + before[0] / 2, now[1] + before[1] / 2),
                       (sum(x[1] for x in team), sum(x[2] for x in team)))


def nhl_values(season: int, teams: set[str]) -> tuple[dict, dict, dict, dict]:
    """Produccion de cada jugador CON su equipo actual, que es lo que el equipo pierde."""
    sk, go, ids = {}, {}, {}
    for t in sorted(teams):
        d = json.loads(get(NHL_CLUB.format(team=NHL_TEAM.get(t, t), s=f"{season - 1}{season}")))
        name = lambda p: key(f"{p['firstName']['default']} {p['lastName']['default']}")
        for p in d["skaters"]:
            # La posicion separa homonimos: Vancouver tiene dos Elias Pettersson.
            who = (name(p), t, p["positionCode"] == "D")
            sk[who], ids[who] = (p["gamesPlayed"], p["goals"], p["assists"]), p["playerId"]
        go[t] = [(name(p), p["shotsAgainst"], p["goalsAgainst"]) for p in d["goalies"]]
    return sk, go, nhl_previous_goalies(season), ids


def impacts(sport: str, form: TeamForm, reports: list[InjuryReport], values, day: str,
            goalie: str | None = None):
    """Efecto de las bajas y la lista visible, con lo que no se pudo descontar."""
    total, shown = [], []
    starter = sport == "nhl" and values and goalie and values[1].get(form.name)
    if starter:
        total.append(starter_impact(goalie, values[1][form.name], values[2]))
    for r in reports:
        p, imp, known = miss_probability(r, day), None, False
        if sport == "nba" and values:
            v = values.get((key(r.player), BREF_TEAM.get(form.name, form.name)))
            known = True
            if v:
                imp = nba_absence(r.player, *v, form.games, p)
        elif sport == "nhl" and values:
            sk, go, *_ = values
            team = go.get(form.name, [])
            known = True
            if r.position == "G":
                # Si se sabe quien abre, su efecto ya incluye que el otro no este.
                if not starter and any(x[0] == key(r.player) for x in team) and len(team) > 1:
                    full = nhl_goalie_absence(key(r.player), team)
                    imp = AbsenceImpact(r.player, 0.0, full.allowed * p)
            elif (who := (key(r.player), form.name, r.position == "D")) in sk:
                g, go_, a = sk[who]
                if g:
                    imp = nhl_skater_absence(r.player, min(g, form.games), go_, a, form.games, p)
        if imp:
            total.append(imp)
        shown.append({"jugador": r.player, "pos": r.position, "estado": r.status, "falta": round(p, 2),
                      "lesion": describe(r), "regreso": r.return_date.isoformat() if r.return_date else None,
                      "ataque": round(imp.scored, 2) if imp else 0, "defensa": round(imp.allowed, 2) if imp else 0,
                      "descontada": known})
    return total, shown


ALTERNATIVE = {"nba": (7.5, 7.5), "nfl": (12.0, 7.0)}  # distancia (total, handicap) a la linea principal


def export(p: Projection, mkt_handicap: float | None, mkt_total: float | None) -> dict:
    """Numeros listos para mostrar. La pagina no recalcula nada."""
    c = CALIBRATION[p.sport]
    if p.sport == "nhl":
        totals, main = [3.5, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5], mkt_total or 6.5
        hcps = [(t, h) for t in (p.home, p.away) for h in (-1.5, 1.5, 2.5)]
    else:
        dt, dh = ALTERNATIVE[p.sport]
        main = mkt_total or int(p.total) + 0.5
        line = mkt_handicap if mkt_handicap is not None else -round(p.margin * 2) / 2
        totals = [main - dt, main, main + dt]
        hcps = [(p.home, line), (p.home, line + dh), (p.away, -line), (p.away, -line + dh)]
    return {"local": round(p.home_score, 2), "visita": round(p.away_score, 2), "total": round(p.total, 2),
            "gana_local": round(p.covers(p.home, 0), 4), "sd_margen": c.margin_sd, "sd_total": c.total_sd,
            "principal": main, "totales": [[t, round(p.over(t), 4), round(p.under(t), 4)] for t in totals],
            "handicaps": [[t, h, round(p.covers(t, h), 4)] for t, h in hcps]}


def render(data: dict, template: str) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    if template.count("__DATOS__") != 1:
        raise ValueError("la plantilla debe tener un solo __DATOS__")
    return template.replace("__DATOS__", payload)


def grade(row: dict) -> None:
    """Califica un pronostico congelado contra el marcador final."""
    m, t, p = row["hs"] - row["as"], row["hs"] + row["as"], row["proy"]
    fav = p["gana_local"] >= 0.5
    row["nota"] = {"prob": max(p["gana_local"], 1 - p["gana_local"]), "acerto": (m > 0) == fav if m else None,
                   "error_total": round(t - p["total"], 1)}


def build(sport: str, games: list[dict], reports, values, today: date, old: dict,
          prior: dict[str, tuple[float, float]] | None = None, version: int = 0,
          book: dict[tuple, dict] | None = None,
          official: reporte_nba.OfficialReport | None = None, learned: dict | None = None,
          trial: dict[str, float] | None = None, players: dict[str, dict] | None = None) -> list[dict]:
    rows, days = [], [today.isoformat(), (today + timedelta(days=1)).isoformat()]
    teams = by_team(reports) if reports is not None else {}
    for day in days:
        form, league = forms(games, day, prior)
        for g in (x for x in games if x["date"] == day and x["type"] in (2, 3)):
            row = {k: g[k] for k in ("id", "sport", "date", "time", "state", "done", "home", "away",
                                     "home_name", "away_name", "hs", "as", "mkt_handicap", "mkt_total")}
            prev = old.get(g["id"])
            offer = (book or {}).get((sport, day, g["away"], g["home"]))
            if offer:
                row["mkt_total"] = g["mkt_total"] = lineas.main_total(offer) or g["mkt_total"]
                if sport != "nhl":
                    row["mkt_handicap"] = g["mkt_handicap"] = lineas.main_handicap(offer) or g["mkt_handicap"]
            if g["state"] != "pre":
                # Ya empezo: se conserva lo dicho antes. Nunca se pronostica a posteriori.
                for k in ("proy", "bajas", "b2b", "porteros", "version", "casa", "modelo_solo", "mkt_handicap", "mkt_total", "avisos", "libreta",
                          "reporte_oficial", "aprendido", "a_prueba", "jugadores"):
                    if prev and k in prev:
                        row[k] = prev[k]
                rows.append(row)
                continue
            if props := (players or {}).get(g["id"]) or (prev or {}).get("jugadores"):
                row["jugadores"] = props
            if notes := libreta.sheet(games, g["home"], g["away"], day):
                row["libreta"] = notes
            h, a = form.get(g["home"]), form.get(g["away"])
            if not h or not a or min(h.games, a.games) < MIN_GAMES[sport]:
                row["avisos"] = ["muestra insuficiente para proyectar"]
            elif reports is None:
                row["avisos"] = ["no se pudieron leer las bajas: no se proyecta"]
            else:
                out_h, out_a = (teams.get(g[t]) or teams.get(g[f"{t}_name"]) or [] for t in ("home", "away"))
                if official:
                    et = reporte_nba.game_day(day, g["time"], LOCAL)
                    out_h, ok_h = reporte_nba.merge(out_h, official, et, g["home_name"])
                    out_a, ok_a = reporte_nba.merge(out_a, official, et, g["away_name"])
                    row["reporte_oficial"] = official.published if ok_h and ok_a else None
                ih, sh = impacts(sport, h, out_h, values, day, g.get("goalies", (None, None))[0])
                ia, sa = impacts(sport, a, out_a, values, day, g.get("goalies", (None, None))[1])
                p = project(sport, h, a, league, absences={h.name: ih, a.name: ia},
                            market_handicap=g["mkt_handicap"], prices_observed=g["mkt_total"] is not None)
                if sport == "nhl":
                    p = nhl_total(p, project(sport, h, a, league, absences={t.name: [x for x in imp if not x.scored]
                                                                            for t, imp in ((h, ih), (a, ia))}))
                    better = learned and learned.adjust(
                        p, tuple(NHL_TEAM.get(t.name, t.name) for t in (h, a)), (h.games, a.games),
                        tuple(nhl_chances(t.name, out, values, day) for t, out in ((h, out_h), (a, out_a))))
                    if better:
                        p, row["aprendido"] = better, True
                elif ml := (learned or {}).get((reporte_nba.game_day(day, g["time"], LOCAL), g["away"], g["home"])):
                    p = replace(p, home_score=(ml.total + ml.margin) / 2, away_score=(ml.total - ml.margin) / 2)
                    row["aprendido"] = True
                    for x in sh + sa:       # el modelo ya vio el parte semanal de los dos equipos
                        x["descontada"] = ml.injuries
                if trial and g["id"] in trial:
                    alt = replace(p, home_score=(p.total + trial[g["id"]]) / 2, away_score=(p.total - trial[g["id"]]) / 2)
                    row["a_prueba"] = {"margen": round(alt.margin, 2), "gana_local": round(alt.covers(alt.home, 0), 4)}
                own, p = p, mercado.blend(p, g.get("odds"))
                row["modelo_solo"] = {"local": round(own.home_score, 2), "visita": round(own.away_score, 2),
                                      "gana_local": round(own.covers(own.home, 0), 4)}
                if p is own and sport in mercado.HOUSE_WEIGHT:
                    row["sin_casa"] = True
                if offer:
                    row["casa"] = lineas.evaluate(p, offer)
                avisos = ["sin línea de la casa: es el modelo solo"] if row.pop("sin_casa", False) else []
                if p.provenance.model_agrees_with_market is False:
                    avisos.append("se aparta mucho de la casa: revisar antes de usar")
                if any(not x["descontada"] for x in sh + sa):
                    avisos.append("hay bajas sin descontar")
                if sport == "nhl":
                    row["porteros"] = list(g.get("goalies", (None, None)))
                    if None in row["porteros"]:
                        avisos.append("portero abridor sin definir")
                row |= {"proy": export(p, g["mkt_handicap"], g["mkt_total"]), "bajas": {h.name: sh, a.name: sa}, "avisos": avisos,
                        "b2b": [t.name for t in (h, a) if t.back_to_back], "version": version}
                if "jugadores" in row:
                    row["jugadores"] = without_absent(row["jugadores"], row["bajas"])
            rows.append(row)
    return rows


def without_absent(players: dict, absences: dict[str, list[dict]]) -> dict:
    """Quita a los que ya se sabe que no juegan: sus lineas se anulan."""
    out = {(team, key(x["jugador"])) for team, rows in absences.items() for x in rows if x["falta"] >= 0.9}
    return players | {"lista": [c for c in players.get("lista", []) if (c["equipo"], key(c["jugador"])) not in out]}


def nhl_total(p, complete):
    """La diferencia de `p` con el total de `complete`, que no resta a los patinadores que faltan.

    Medido el 1-ene-2027 en 3,914 partidos: restarlos deja el total 0.54 goles corto; sin restarlos
    el sesgo es -0.01 y el error baja en las cuatro temporadas (99.8 %). La forma del equipo ya trae
    las bajas de todo el año y el que entra tambien anota.
    """
    return replace(p, home_score=(complete.total + p.margin) / 2, away_score=(complete.total - p.margin) / 2)


def nhl_chances(team: str, reports: list[InjuryReport], values, day: str) -> dict[int, float]:
    """Probabilidad de jugar de cada patinador del parte, por su numero de la NHL."""
    ids = values[3] if values else {}
    return {ids[who]: 1 - miss_probability(r, day) for r in reports
            if (who := (key(r.player), team, r.position == "D")) in ids}


def trial_nba(games: list[dict], reports: list[InjuryReport], official, today: date) -> dict[str, float]:
    """Margen por jugadores de los partidos pendientes de hoy y mañana, con lo que diga el reporte."""
    from sportlab.models import nba_ml
    teams, pending, chances = by_team(reports), [], {}
    for g in games:
        if g["state"] != "pre" or g["type"] != 2 or not today.isoformat() <= g["date"] <= (today + timedelta(days=1)).isoformat():
            continue
        gid, et = int(g["id"].split("-")[1]), reporte_nba.game_day(g["date"], g["time"], LOCAL)
        pending.append(nba_ml.Game(gid, et, g["home"], g["away"]))
        for side in ("home", "away"):
            known = teams.get(g[side]) or teams.get(g[f"{side}_name"]) or []
            out, _ = reporte_nba.merge(known, official, et, g[f"{side}_name"])
            chances[gid, g[side]] = {key(r.player): 1 - miss_probability(r, g["date"]) for r in out}
    return {f"nba-{i}": m for i, m in nba_ml.forecast(today, pending, chances, key).items()} if pending else {}


def learned_nfl(today: date) -> dict:
    """Se importa aqui porque pandas y scikit-learn tardan y solo hacen falta en NFL."""
    from sportlab.models import nfl_ml
    return nfl_ml.forecast(today)


def learned_nhl(today: date):
    from sportlab.models import nhl_ml
    return nhl_ml.load(today)


def model_state(calibration: Path | None, report: Path | None) -> dict:
    """Version del modelo y su ultimo examen, para mostrarlos en el tablero."""
    c = json.loads((calibration or Path(__file__).with_name("calibration.json")).read_text(encoding="utf-8"))
    r = json.loads(report.read_text(encoding="utf-8")) if report and report.exists() else {}
    return {"version": c["version"], "revisado": c.get("revisado", c["actualizado"]), "cambios": c["historial"][-12:],
            "pruebas": len(r.get("pruebas", [])), "vigilancia": r.get("vigilancia", []), "avisos": r.get("avisos", [])}


def run(out: Path, today: date | None = None, model: dict | None = None, book: dict | None = None) -> dict:
    today = today or datetime.now(LOCAL).date()
    model = model or model_state(None, None)
    old = json.loads(out.read_text()) if out.exists() else {}
    prev = {r["id"]: r for r in old.get("partidos", []) + old.get("historial", [])}
    fuentes, partidos, finales = {}, [], {}
    offers, notes = lineas.index(book, today.isoformat())
    fuentes["appuesta.do"] = "; ".join(notes) or ("ok" if offers else "sin lectura de hoy: líneas de ESPN")
    season = today.year + 1 if today.month >= 9 else today.year

    def tryit(name, fn):
        try:
            v = fn()
            fuentes[name] = "ok"
            return v
        except Exception as e:  # una fuente caida no tumba las demas; queda a la vista
            fuentes[name] = f"fallo: {type(e).__name__} {e}"[:160]
            return None

    for sport in ("nhl", "nba", "nfl"):
        games = tryit(f"{sport} calendario", lambda: season_games(sport, today))
        if not games:
            continue
        finales |= {g["id"]: g for g in games if g["done"]}
        reports = tryit(f"{sport} bajas", lambda: fetch(sport))
        values = None
        if sport == "nba":
            values = tryit("nba valor de jugadores", lambda: nba_values(season))
        elif sport == "nhl":
            pending = {t for g in games if g["state"] == "pre" and
                       today.isoformat() <= g["date"] <= (today + timedelta(days=1)).isoformat()
                       for t in (g["home"], g["away"])}
            values = tryit("nhl valor de jugadores", lambda: nhl_values(season, pending))
        official = (tryit("nba reporte oficial", lambda: reporte_nba.fetch(datetime.now(timezone.utc)))
                    if sport == "nba" else None)
        learned = (tryit("nfl modelo aprendido", lambda: learned_nfl(today)) if sport == "nfl" else
                   tryit("nhl alineaciones", lambda: learned_nhl(today)) if sport == "nhl" else None)
        trial = (tryit("nba por jugadores (a prueba)", lambda: trial_nba(games, reports or [], official, today))
                 if sport == "nba" else None)
        prior = tryit(f"{sport} temporada anterior", lambda: previous_season(sport, today))
        upcoming = [g for g in games if g["state"] == "pre" and g["type"] in (2, 3) and
                    today.isoformat() <= g["date"] <= (today + timedelta(days=1)).isoformat()]
        form, names = (tryit(f"{sport} historial de jugadores", lambda: jugadores_ml.learn(sport, today)) if upcoming else None) or (None, {})
        players, failed = jugadores.load(sport, upcoming, lambda url: json.loads(get(url)),
                                         datetime.now(LOCAL).isoformat(timespec="minutes"),
                                         jugadores.Players(sport, form, names, key, NHL_TEAM if sport == "nhl" else None))
        fuentes[f"{sport} líneas de jugadores"] = f"fallo: {'; '.join(failed)}"[:160] if failed else "ok"
        partidos += build(sport, games, reports, values, today, prev, prior, model["version"], offers, official, learned, trial, players)

    historial = []
    for r in prev.values():
        if r.get("proy") and r["id"] in finales and r["date"] < today.isoformat():
            r |= {k: finales[r["id"]][k] for k in ("hs", "as", "state", "done")}
            grade(r)
        # Los de hoy ya van en `partidos`: aqui solo los de dias anteriores, para no contarlos dos veces.
        if r.get("nota") and r["date"] < today.isoformat():
            r.pop("jugadores", None)        # solo sirven para el dia: guardarlas haria pesada la pagina
            historial.append(r)
    for r in partidos:
        if r.get("proy") and r["done"]:
            grade(r)
    data = {"generado": datetime.now(LOCAL).isoformat(timespec="minutes"), "hoy": today.isoformat(),
            "modelo": model, "lineas": {"juegos": len(offers), "leido": book["leido"] if offers else None}, "fuentes": fuentes, "partidos": sorted(partidos, key=lambda r: (r["date"], r["time"])),
            "aberturas": lineas.openings(historial + partidos),
            "historial": sorted(historial, key=lambda r: r["date"])[-2000:]}
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--html", type=Path, help="pagina lista para abrir")
    ap.add_argument("--mejora", type=Path, help="reporte del ultimo examen del modelo")
    ap.add_argument("--lineas", type=Path, help="lineas de appuesta.do")
    args = ap.parse_args()
    book = json.loads(args.lineas.read_text(encoding="utf-8")) if args.lineas and args.lineas.exists() else None
    calibration = os.environ.get("SPORTLAB_CALIBRATION")
    d = run(args.out, model=model_state(Path(calibration) if calibration else None, args.mejora), book=book)
    if args.html:
        template = (Path(__file__).parent / "panel.html").read_text(encoding="utf-8")
        args.html.write_text(render(d, template), encoding="utf-8")
    for k, v in d["fuentes"].items():
        print(f"{k:28s} {v}")
    for r in d["partidos"]:
        p = r.get("proy")
        print(r["date"], r["time"], r["sport"], f"{r['away']}@{r['home']}", r["state"],
              f"{p['visita']}-{p['local']} total {p['total']} local {p['gana_local']:.0%} casa {r['mkt_handicap']}/{r['mkt_total']}"
              if p else "sin proyeccion", "; ".join(r.get("avisos", [])))
    print(len(d["historial"]), "calificados")
    if not any(r.get("proy") for r in d["partidos"]) and any(v != "ok" for v in d["fuentes"].values()):
        raise SystemExit("ninguna proyeccion y hay fuentes caidas")


if __name__ == "__main__":
    main()
