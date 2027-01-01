"""Proyeccion de cada jugador: lo que se espera que juegue x su produccion x lo que permite el rival.

Sirve para NBA, NHL y NFL con la misma cuenta. Cada estadistica se proyecta por
separado y las combinadas se suman. Lo reciente pesa mas; quien tiene poco
historial se acerca al promedio de su posicion; el rival entra por lo que
permite en esa estadistica, encogido mientras tiene pocos partidos.

La probabilidad de cada linea sale de una binomial negativa cuya varianza se
midio con partidos pasados (`VARIANCE`). Supone que el jugador juega: en la casa,
si no juega, la apuesta se devuelve.
"""
from __future__ import annotations

import gzip
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from scipy.special import betainc

MIN_GAMES = 8
LEVEL_ROWS = 4000       # jugadores por partido que pesa el nivel del año anterior frente al de este


@dataclass(frozen=True)
class Sport:
    stats: tuple[str, ...]
    markets: dict[str, tuple[str, ...]]     # nombre en el tablero -> estadisticas que suma
    time_half_life: float                   # partidos; cuanto jugo
    rate_half_life: float                   # partidos; cuanto produjo por minuto
    prior_time: float                       # minutos (NFL: partidos) del promedio de la posicion
    rival_games: float                      # partidos de un rival promedio que se mezclan con los suyos
    carry: float = 0.5                      # cuanto pesa la temporada anterior


@dataclass(frozen=True)
class Row:
    """Un jugador en un partido ya jugado. `time`: minutos en NBA y NHL; 1 en NFL y porteros."""
    season: int
    day: str
    player: str
    group: str
    team: str
    rival: str
    time: float
    values: np.ndarray


SPORTS = {
    "nba": Sport(("points", "rebounds", "assists", "threes", "steals", "blocks"),
                 {"Puntos": ("points",), "Rebotes": ("rebounds",), "Asistencias": ("assists",), "Triples": ("threes",),
                  "Pts + Reb + Ast": ("points", "rebounds", "assists"), "Pts + Reb": ("points", "rebounds"),
                  "Pts + Ast": ("points", "assists"), "Reb + Ast": ("rebounds", "assists"),
                  "Robos": ("steals",), "Tapones": ("blocks",)}, 6, 25, 60, 20),
    "nhl": Sport(("shots", "goals", "assists", "blocks", "saves"),
                 {"Tiros a puerta": ("shots",), "Anota gol": ("goals",), "Puntos": ("goals", "assists"),
                  "Asistencias": ("assists",), "Atajadas": ("saves",), "Tiros bloqueados": ("blocks",)}, 4, 70, 200, 20),
    "nfl": Sport(("passing_yards", "rushing_yards", "receiving_yards", "receptions", "passing_tds", "completions",
                  "attempts", "carries", "kicking"),
                 {"Yardas por pase": ("passing_yards",), "Yardas por carrera": ("rushing_yards",),
                  "Yardas por recepción": ("receiving_yards",), "Recepciones": ("receptions",),
                  "Pases de touchdown": ("passing_tds",), "Pases completos": ("completions",),
                  "Pases intentados": ("attempts",), "Acarreos": ("carries",),
                  "Carrera + recepción": ("rushing_yards", "receiving_yards"), "Puntos del pateador": ("kicking",)}, 4, 4, 2, 40),
    "mlb": Sport(("hits", "bases", "homers", "batted_in", "runs", "walks", "strikeouts", "steals",
                  "p_strikeouts", "p_outs", "p_hits", "p_walks", "p_earned"),
                 {"Hits": ("hits",), "Bases totales": ("bases",), "Jonrón": ("homers",), "Carreras impulsadas": ("batted_in",),
                  "Carreras anotadas": ("runs",), "Hits + carreras + impulsadas": ("hits", "runs", "batted_in"),
                  "Ponches del bateador": ("strikeouts",), "Boletos del bateador": ("walks",), "Bases robadas": ("steals",),
                  "Ponches del lanzador": ("p_strikeouts",), "Outs del lanzador": ("p_outs",),
                  "Hits permitidos": ("p_hits",), "Boletos del lanzador": ("p_walks",), "Carreras limpias": ("p_earned",)}, 10, 300, 200, 80, 0.6),
}


@dataclass
class _Player:
    team: str
    group: str
    last: str
    weight: float = 0.0
    time: float = 0.0
    made: np.ndarray | None = None
    made_time: float = 0.0
    games: int = 0
    recent: list = field(default_factory=list)      # ultimos 10: valores por estadistica


class Form:
    """Lo que se sabe de cada jugador y rival despues de los partidos vistos, en orden."""

    def __init__(self, sport: Sport) -> None:
        self.sport, self.season = sport, None
        self.players: dict[str, _Player] = {}
        self.since = ""                 # desde cuando cuenta como activo
        self.league: dict[str, tuple[np.ndarray, float]] = {}
        self.allowed: dict[str, np.ndarray] = {}
        self.played: dict[str, set] = {}
        self._time = 0.5 ** (1 / sport.time_half_life)
        self._rate = 0.5 ** (1 / sport.rate_half_life)

    def start(self, season: int) -> None:
        c = self.sport.carry
        for p in self.players.values():
            p.weight, p.time, p.made, p.made_time = p.weight * c, p.time * c, p.made * c, p.made_time * c
        self.league = {g: (v * c, t * c) for g, (v, t) in self.league.items()}
        self.allowed, self.played, self.season = {}, {}, season
        zero = np.zeros(len(self.sport.stats))
        self.level, self._made, self._expected, self._rows = zero + 1, zero, zero, 0

    def rival(self, team: str) -> np.ndarray:
        """Lo que permite frente al promedio de la liga, por estadistica (1 = promedio)."""
        games = sum(map(len, self.played.values()))
        if not games or team not in self.allowed:
            return np.ones(len(self.sport.stats))
        mean = np.maximum(sum(self.allowed.values()) / games, 1e-9)
        own, k = len(self.played[team]), self.sport.rival_games
        return (self.allowed[team] / mean + k) / (own + k)

    def expect(self, player: str, factor: np.ndarray) -> np.ndarray:
        """Media de cada estadistica contra un rival con ese `factor`."""
        p, k = self.players[player], self.sport.prior_time
        made, time_ = self.league[p.group]
        rate = (p.made + k * made / time_) / (p.made_time + k)
        return p.time / p.weight * rate * factor * self.level

    def ready(self, player: str | None) -> bool:
        p = self.players.get(player)
        return p is not None and p.games >= MIN_GAMES and p.last >= self.since

    def update(self, r: Row) -> None:
        if r.season != self.season:
            self.start(r.season)
        p = self.players.get(r.player)
        if p and p.games >= MIN_GAMES:
            self._learn_level(self.expect(r.player, 1.0) / self.level, r.values)
        if p is None:
            p = self.players[r.player] = _Player(r.team, r.group, r.day, made=np.zeros(len(r.values)))
        p.team, p.group, p.last, p.games = r.team, r.group, r.day, p.games + 1
        p.weight, p.time = p.weight * self._time + 1, p.time * self._time + r.time
        p.made, p.made_time = p.made * self._rate + r.values, p.made_time * self._rate + r.time
        p.recent = [*p.recent[-9:], r.values]
        made, time_ = self.league.get(r.group, (0.0, 0.0))
        self.league[r.group] = (made + r.values, time_ + r.time)
        self.allowed[r.rival] = self.allowed.get(r.rival, 0.0) + r.values
        self.played.setdefault(r.rival, set()).add(r.day)

    def _learn_level(self, expected: np.ndarray, values: np.ndarray) -> None:
        """Si este año la liga produce mas o menos de lo que dice el historial, se corrige poco a poco."""
        self._made, self._expected, self._rows = self._made + values, self._expected + expected, self._rows + 1
        seen = self._made / np.maximum(self._expected, 1e-9)
        self.level = np.where(self._expected > 0, (seen * self._rows + LEVEL_ROWS) / (self._rows + LEVEL_ROWS), 1.0)

    def market(self, values: np.ndarray, name: str) -> float:
        return float(sum(values[self.sport.stats.index(s)] for s in self.sport.markets[name]))


def prob_over(mean: float, line: float, variance: tuple[float, float]) -> float:
    """Probabilidad de pasar la linea, sin contar el empate exacto en lineas enteras."""
    mu = max(mean, 0.02)
    var = max(variance[0] * mu + variance[1] * mu * mu, mu * 1.001)
    r = mu * mu / (var - mu)
    p, floor_ = r / (r + mu), int(line)
    up_to = float(betainc(r, floor_ + 1, p))
    below = (float(betainc(r, floor_, p)) if floor_ else 0.0) if line == floor_ else up_to
    return (1 - up_to) / (1 - up_to + below)


def house_mean(line: float, target: float, variance: tuple[float, float]) -> float:
    """Media que reproduce la probabilidad que da la casa, ya sin su margen."""
    low, high = 0.02, line * 2.5 + 4
    for _ in range(30):
        mid = (low + high) / 2
        low, high = (mid, high) if prob_over(mid, line, variance) < target else (low, mid)
    return (low + high) / 2


# Varianza = lineal * media + cuadratica * media^2. Ajustada con las temporadas anteriores y comprobada el
# 1-ene-2027 en la actual, que no vio: lo que decia 75 % salio entre 71 % y 82 % segun el mercado.
VARIANCE = {
    "Puntos": (3.5, 0.0), "Rebotes": (1.47, 0.0), "Asistencias": (1.3, 0.007), "Triples": (1.25, 0.0),
    "Pts + Reb + Ast": (3.74, 0.0), "Pts + Reb": (3.65, 0.0), "Pts + Ast": (3.48, 0.0), "Reb + Ast": (1.77, 0.0),
    "Robos": (1.1, 0.0), "Tapones": (1.04, 0.07),
    "nhl Puntos": (0.98, 0.04), "nhl Asistencias": (1.0, 0.0), "Tiros a puerta": (0.96, 0.086), "Anota gol": (1.0, 0.0),
    "Atajadas": (0.0, 0.084), "Tiros bloqueados": (1.07, 0.012),
    "Yardas por pase": (35.9, 0.0), "Yardas por carrera": (18.7, 0.094), "Yardas por recepción": (17.7, 0.159),
    "Recepciones": (1.13, 0.072), "Pases de touchdown": (1.0, 0.0), "Pases completos": (2.82, 0.0),
    "Pases intentados": (4.09, 0.0), "Acarreos": (2.8, 0.0), "Carrera + recepción": (20.9, 0.068), "Puntos del pateador": (2.0, 0.0),
    "Hits": (0.89, 0.0), "Bases totales": (2.02, 0.094), "Jonrón": (1.0, 0.19), "Carreras impulsadas": (1.56, 0.0),
    "Carreras anotadas": (0.99, 0.0), "Hits + carreras + impulsadas": (2.09, 0.0), "Ponches del bateador": (0.85, 0.0),
    "Boletos del bateador": (0.87, 0.27), "Bases robadas": (0.93, 1.77), "Ponches del lanzador": (1.03, 0.0),
    "Outs del lanzador": (0.82, 0.0), "Hits permitidos": (0.92, 0.0), "Boletos del lanzador": (0.9, 0.0),
    "Carreras limpias": (1.59, 0.0)}


def variance(sport: str, market: str) -> tuple[float, float]:
    return VARIANCE.get(f"{sport} {market}") or VARIANCE[market]


TARGETS = (0.9, 0.8, 0.7, 0.6, 0.4, 0.25)


def ladder(mean: float, variance: tuple[float, float], house: float | None = None) -> list[tuple[float, float]]:
    """(linea, probabilidad del mas) de la mas facil a la mas dificil. Incluye siempre la de la casa."""
    step = 10 if mean >= 120 else 5 if mean >= 35 else 1
    lines = [k * step - 0.5 for k in range(1, int(mean * 2.5 / step) + 4)]
    chances = {x: prob_over(mean, x, variance) for x in lines}
    usable = [x for x in lines if 0.08 <= chances[x] <= 0.96]
    chosen = {min(usable, key=lambda x: abs(chances[x] - t)) for t in TARGETS} if usable else {0.5}
    if house is not None:
        chosen.add(house)
    return [(x, chances.get(x) or prob_over(mean, x, variance)) for x in sorted(chosen)]


YEARS = 2               # temporadas anteriores que dan historial
NFL_POSITIONS = ("QB", "RB", "FB", "WR", "TE", "K")


def rows_nba(today: date) -> tuple[list[Row], dict]:
    import pandas as pd
    from sportlab.models import nba_ml
    current = today.year + 1 if today.month >= 9 else today.year
    d = pd.concat([nba_ml.read(y, current) for y in range(current - YEARS, current + 1)])
    d = d[(d["season_type"] == 2) & (pd.to_numeric(d["minutes"], errors="coerce") > 0)].sort_values("game_date", kind="stable")
    values = d[["points", "rebounds", "assists", "three_point_field_goals_made", "steals", "blocks"]].fillna(0).to_numpy(float)
    group = d["athlete_position_abbreviation"].fillna("F").str[-1]
    return [Row(int(y), day, str(int(i)), g, t, o, float(m), v) for y, day, i, g, t, o, m, v in
            zip(d["season"], d["game_date"], d["athlete_id"], group, d["team_abbreviation"], d["opponent_team_abbreviation"],
                d["minutes"], values)], {}


def rows_nhl(today: date) -> tuple[list[Row], dict]:
    """Ademas, el numero de la NHL por (equipo, nombre corto, posicion): ESPN usa otros numeros."""
    from sportlab.models import nhl_ml
    current = today.year if today.month >= 9 else today.year - 1
    rows, names = [], {}
    for season in range(current - YEARS, current + 1):
        for b in nhl_ml.read(season, current, today):
            for team, rival in ((b.home, b.away), (b.away, b.home)):
                for who, group, time_, goals, assists, shots, _, blocks, name in b.skaters[team]:
                    rows.append(Row(season, b.day.isoformat(), str(who), group, team, rival, time_ / 60,
                                    np.array([shots, goals, assists, blocks, 0.0])))
                    names[team, name, group] = str(who)
                for who, shots, goals, started, name in b.goalies[team]:
                    if started:
                        rows.append(Row(season, b.day.isoformat(), str(who), "G", team, rival, 1.0,
                                        np.array([0.0, 0.0, 0.0, 0.0, shots - goals])))
                        names[team, name, "G"] = str(who)
    return rows, names


def _mlb_game(game: int, day: str) -> list[list]:
    """[dia, jugador, nombre, B o P, equipo, rival, turnos, estadisticas] de los bateadores y de los dos abridores."""
    from sportlab.models import mlb_ml
    teams, out = mlb_ml.get_json(f"{mlb_ml.API}game/{game}/boxscore")["teams"], []
    for side, other in (("home", "away"), ("away", "home")):
        team, rival = (teams[x]["team"]["abbreviation"] for x in (side, other))
        people = teams[side]["players"]
        for who in teams[side]["batters"]:
            p = people[f"ID{who}"]
            b = p["stats"].get("batting") or {}
            if p.get("battingOrder") and b.get("plateAppearances"):
                bases = b["hits"] + b["doubles"] + 2 * b["triples"] + 3 * b["homeRuns"]
                out.append([day, who, p["person"]["fullName"], "B", team, rival, b["plateAppearances"],
                            [b["hits"], bases, b["homeRuns"], b["rbi"], b["runs"], b["baseOnBalls"], b["strikeOuts"],
                             b["stolenBases"], 0, 0, 0, 0, 0]])
        for who in teams[side]["pitchers"][:1]:
            p = people[f"ID{who}"]["stats"].get("pitching") or {}
            if p.get("battersFaced"):
                out.append([day, who, people[f"ID{who}"]["person"]["fullName"], "P", team, rival, p["battersFaced"],
                            [0] * 8 + [p["strikeOuts"], p["outs"], p["hits"], p["baseOnBalls"], p["earnedRuns"]]])
    return out


def rows_mlb(today: date) -> tuple[list[Row], dict]:
    """Cajas oficiales. Se guardan en `MLB_CACHE`; de la temporada en curso solo se bajan las nuevas."""
    from sportlab.models import mlb_ml
    folder, rows, names = os.environ.get("MLB_CACHE"), [], {}
    for season in range(today.year - YEARS, today.year + 1):
        saved = Path(folder) / f"jugadores_{season}.json.gz" if folder else None
        games = json.loads(gzip.decompress(saved.read_bytes())) if saved and saved.exists() else {}
        if not games or season == today.year:
            until = min(date(season, 11, 30), today - timedelta(days=1))
            found = [g for m in range(3, 12) if date(season, m, 1) <= until
                     for g in mlb_ml.schedule(date(season, m, 1), min(until, date(season, m + 1, 1) - timedelta(days=1)))]
            new = {str(g["gamePk"]): g["officialDate"] for g in found
                   if g["status"]["codedGameState"] == "F" and str(g["gamePk"]) not in games}
            with ThreadPoolExecutor(8) as pool:
                games |= zip(new, pool.map(_mlb_game, new, new.values()))
            if saved:
                saved.parent.mkdir(parents=True, exist_ok=True)
                saved.write_bytes(gzip.compress(json.dumps(games, separators=(",", ":")).encode()))
        for day, who, name, group, team, rival, turns, values in sorted((x for g in games.values() for x in g), key=lambda x: x[0]):
            rows.append(Row(season, day, f"{who}{group}", group, team, rival, turns, np.array(values, float)))
            names[team, name, group] = f"{who}{group}"
    return rows, names


def rows_nfl(today: date) -> tuple[list[Row], dict]:
    import pandas as pd
    from sportlab.models import nfl_ml
    current = today.year if today.month >= 3 else today.year - 1
    columns = ["player_id", "player_display_name", "position", "season", "week", "team", "opponent_team", "passing_yards",
               "rushing_yards", "receiving_yards", "receptions", "passing_tds", "completions", "attempts", "carries", "fg_made", "pat_made"]
    frames, folder = [], os.environ.get("NFL_CACHE")
    for year in range(current - YEARS, current + 1):
        saved = Path(folder) / f"jugadores_{year}.csv" if folder and year < current else None
        if saved and saved.exists():
            frames.append(pd.read_csv(saved))
            continue
        frame = pd.read_csv(nfl_ml.RELEASES + nfl_ml.FILES["player"].format(y=year), usecols=columns, low_memory=False)
        frame = frame[frame["position"].isin(NFL_POSITIONS)]
        if saved:
            saved.parent.mkdir(parents=True, exist_ok=True)
            frame.to_csv(saved, index=False)
        frames.append(frame)
    d = pd.concat(frames).sort_values(["season", "week"], kind="stable")
    d["kicking"] = 3 * d["fg_made"].fillna(0) + d["pat_made"].fillna(0)
    teams = {c: d[c].map(lambda t: nfl_ml.ESPN.get(t, t)) for c in ("team", "opponent_team")}
    values = d[list(SPORTS["nfl"].stats)].fillna(0).to_numpy(float)
    rows = [Row(int(y), f"{y}{w:02d}", i, g, t, o, 1.0, v) for y, w, i, g, t, o, v in
            zip(d["season"], d["week"], d["player_id"], d["position"], teams["team"], teams["opponent_team"], values)]
    return rows, {(t, n, g): i for t, n, g, i in zip(teams["team"], d["player_display_name"], d["position"], d["player_id"])}


def learn(sport: str, today: date) -> tuple[Form, dict]:
    rows, names = {"nba": rows_nba, "nhl": rows_nhl, "nfl": rows_nfl, "mlb": rows_mlb}[sport](today)
    form = Form(SPORTS[sport])
    for r in rows:
        form.update(r)
    days = sorted({r.day for r in rows})
    # Quien no juega hace dos semanas (en NFL, tres jornadas) no tiene forma reciente que proyectar.
    form.since = days[-3] if sport == "nfl" else (today - timedelta(days=14)).isoformat()
    return form, names
