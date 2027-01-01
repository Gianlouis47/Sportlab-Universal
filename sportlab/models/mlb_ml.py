"""Modelo aprendido de MLB: ganador y carreras totales desde las cajas oficiales.

Junta la alineacion bateador por bateador, el abridor y su largo habitual, el
bullpen segun quien esta descansado, el estadio, la temperatura, el umpire, las
carreras del equipo y un Elo. Una regresion aprende con las temporadas anteriores
cuanto pesa cada cosa.

Medido el 1-ene-2027 en 9,097 partidos de 2023 a 2026, cada temporada con lo
aprendido en las anteriores. Sorpresa: 0.6816 con carreras y Elo, 0.6785 con todo
y 0.6772 la casa al cierre. Carreras totales, error medio: 3.555, 3.507 y 3.478.
No le gana a la casa, y contra la linea de apertura no hay ventaja demostrada.

    python -m sportlab.models.mlb_ml --dia 2027-03-25

Datos: API publica de MLB (statsapi.mlb.com). Las temporadas cerradas se guardan
en `MLB_CACHE`.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
from calendar import monthrange
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from math import log1p, nan
from pathlib import Path

import numpy as np

from sportlab.ingest.web import get_json

API = "https://statsapi.mlb.com/api/v1/"
SEASONS = 5                         # temporadas cerradas con las que aprende
MIN_GAMES = 10
STALE_DAYS = 5                      # en temporada, con cajas mas viejas que esto no se proyecta
DAILY = 0.9985                      # lo que conserva cada dia el historial de un jugador
SLOTS = np.array([4.65, 4.55, 4.43, 4.33, 4.24, 4.13, 4.01, 3.89, 3.77])    # turnos por puesto en el orden
# Valor de cada turno (wOBA) y medias de la liga con el peso, en turnos, que tienen frente a lo propio.
WALK, HIT_BY_PITCH, SINGLE, DOUBLE, TRIPLE, HOMER = 0.69, 0.72, 0.88, 1.25, 1.58, 2.03
BATTER = ((0.318, 220), (0.223, 80))                                        # wOBA, ponches
PITCHER = ((0.223, 120), (0.095, 200), (0.030, 600), (0.215, 1200), (0.118, 500))   # ponches, bases, jonrones, hits, carreras
WIN = ["bats", "strikeouts", "starter", "starter_runs", "starter_k", "starter_outs", "pen", "pen_runs", "pen_tired", "runs", "elo"]
RUNS = ["bats", "strikeouts", "starter", "starter_runs", "starter_k", "starter_outs", "pen", "pen_runs", "pen_tired",
        "scored", "allowed", "park", "umpire", "temperature", "night", "league"]


@dataclass(frozen=True)
class Box:
    """Una caja. Bateadores: (id, orden, turnos, valor, ponches). Lanzadores en orden de entrada:
    (id, outs, bateadores, ponches, bases, jonrones, otros hits, carreras, lanzamientos)."""
    day: date
    start: str
    venue: int
    night: bool
    temperature: float
    umpire: int
    home: str
    away: str
    runs: dict[str, int]
    batters: dict[str, list[tuple]]
    pitchers: dict[str, list[tuple]]


@dataclass(frozen=True)
class Game:
    """Un partido por jugar. Sin alineacion publicada se usa la del partido anterior."""
    day: date
    start: str
    venue: int
    night: bool
    temperature: float
    umpire: int
    home: str
    away: str
    starters: dict[str, int]
    lineups: dict[str, list[int]]


@dataclass(frozen=True)
class Forecast:
    home: str
    away: str
    home_win: float
    total: float
    lineups: bool                   # las dos alineaciones ya estaban publicadas


def plate(b: dict) -> tuple[int, float, int]:
    singles = b["hits"] - b["doubles"] - b["triples"] - b["homeRuns"]
    value = (WALK * b["baseOnBalls"] + HIT_BY_PITCH * b["hitByPitch"] + SINGLE * singles + DOUBLE * b["doubles"]
             + TRIPLE * b["triples"] + HOMER * b["homeRuns"])
    return b["plateAppearances"], round(value, 2), b["strikeOuts"]


def compact(box: dict) -> list:
    """Lo que se guarda de los dos equipos: [sigla, carreras, bateadores, lanzadores], local primero."""
    sides = []
    for side in ("home", "away"):
        team = box["teams"][side]
        stats = {i: team["players"][f"ID{i}"] for i in {*team["batters"], *team["pitchers"]}}
        batters = [[i, int(stats[i]["battingOrder"]), *plate(defaultdict(int, stats[i]["stats"]["batting"]))]
                   for i in team["batters"] if stats[i].get("battingOrder") and stats[i]["stats"].get("batting")]
        pitchers = []
        for i in team["pitchers"]:
            p = defaultdict(int, stats[i]["stats"].get("pitching", {}))
            pitchers.append([i, p["outs"], p["battersFaced"], p["strikeOuts"], p["baseOnBalls"] + p["hitByPitch"], p["homeRuns"],
                             p["hits"] - p["homeRuns"], p["runs"], p["numberOfPitches"]])
        sides.append([team["team"]["abbreviation"], team["teamStats"]["batting"].get("runs", 0), batters, pitchers])
    return sides


def setting(g: dict) -> list:
    """Fecha, hora, estadio, noche, temperatura y umpire del plato."""
    temperature = str((g.get("weather") or {}).get("temp") or "")
    umpire = next((o["official"]["id"] for o in g.get("officials") or [] if o["officialType"] == "Home Plate"), 0)
    return [g["officialDate"], g["gameDate"], g["venue"]["id"], g.get("dayNight") == "night",
            float(temperature) if temperature.isdigit() and int(temperature) else None, umpire]


def expand(row: list) -> Box:
    (day, start, venue, night, temperature, umpire), home, away = row
    both = (home, away)
    return Box(date.fromisoformat(day), start, venue, night, nan if temperature is None else temperature, umpire, home[0], away[0],
               {t[0]: t[1] for t in both}, {t[0]: [tuple(x) for x in t[2]] for t in both},
               {t[0]: [tuple(x) for x in t[3]] for t in both})


def schedule(first: date, last: date, extra: str = "") -> list[dict]:
    found = get_json(f"{API}schedule?sportId=1&gameType=R&startDate={first}&endDate={last}"
                     f"&hydrate=weather,officials,team{extra}")
    return [g for d in found["dates"] for g in d["games"]]


def read(season: int, before: date) -> list[Box]:
    """Cajas terminadas de la temporada, hasta el dia anterior a `before`."""
    folder = os.environ.get("MLB_CACHE")
    saved = Path(folder) / f"cajas_{season}.json.gz" if folder and season < before.year else None
    if saved and saved.exists():
        rows = json.loads(gzip.decompress(saved.read_bytes()))
    else:
        games = {}
        for month in range(3, 12):
            first, last = date(season, month, 1), min(date(season, month, monthrange(season, month)[1]), before - timedelta(days=1))
            if first <= last:
                games |= {g["gamePk"]: setting(g) for g in schedule(first, last) if g["status"]["codedGameState"] == "F"}
        with ThreadPoolExecutor(8) as pool:
            boxes = list(pool.map(lambda pk: compact(get_json(f"{API}game/{pk}/boxscore")), games))
        rows = [[where, *sides] for where, sides in zip(games.values(), boxes)]
        if saved:
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(gzip.compress(json.dumps(rows, separators=(",", ":")).encode()))
    return sorted((expand(r) for r in rows), key=lambda b: (b.start, b.home))


def upcoming(day: date) -> list[Game]:
    games = []
    for g in schedule(day, day, ",probablePitcher,lineups"):
        side = {s: g["teams"][s] for s in ("home", "away")}
        name = {s: side[s]["team"]["abbreviation"] for s in side}
        when, start, venue, night, temperature, umpire = setting(g)
        games.append(Game(date.fromisoformat(when), start, venue, night, nan if temperature is None else temperature, umpire,
                          name["home"], name["away"],
                          {name[s]: side[s]["probablePitcher"]["id"] for s in side if side[s].get("probablePitcher")},
                          {name[s]: [p["id"] for p in (g.get("lineups") or {}).get(f"{s}Players", [])][:9] for s in side}))
    return games


class Career:
    """Totales de cada jugador que pierden peso con los dias."""

    def __init__(self, size: int) -> None:
        self.sums = defaultdict(lambda: np.zeros(size))
        self.seen: dict[int, date] = {}

    def on(self, who: int, day: date) -> np.ndarray:
        if who not in self.seen:
            return self.sums[who]
        return self.sums[who] * DAILY ** (day - self.seen[who]).days

    def add(self, who: int, day: date, line) -> None:
        self.sums[who], self.seen[who] = self.on(who, day) + np.array(line, float), day


def shrink(amount: float, chances: float, typical: tuple[float, float]) -> float:
    mean, weight = typical
    return (amount + mean * weight) / (chances + weight)


class Ratings:
    """Lo que se sabe de cada equipo y jugador ANTES de cada partido."""

    def __init__(self) -> None:
        self.batters, self.pitchers = Career(3), Career(6)
        self.length = defaultdict(lambda: deque(maxlen=8))      # outs de sus ultimas salidas como abridor
        self.relief: dict[str, dict[int, tuple[date, float, float]]] = defaultdict(dict)    # ultimo dia, lanzamientos, uso
        self.park, self.umpires = defaultdict(lambda: np.zeros(2)), defaultdict(lambda: np.zeros(2))
        self.elo = defaultdict(lambda: 1500.0)
        self.league = 8.9
        self.lineup: dict[str, list[int]] = {}
        self.runs = defaultdict(lambda: np.zeros(3))            # partidos, anotadas, permitidas
        self.season: int | None = None

    def start(self, season: int) -> None:
        if season != self.season:
            self.season = season
            self.runs.clear()
            for team in self.elo:
                self.elo[team] = 1500 + 0.6 * (self.elo[team] - 1500)

    def ready(self, *teams: str) -> bool:
        return all(self.runs[t][0] >= MIN_GAMES and len(self.lineup.get(t, [])) == 9 for t in teams)

    def batter(self, who: int, day: date) -> tuple[float, float]:
        turns, value, strikeouts = self.batters.on(who, day)
        return shrink(value, turns, BATTER[0]), shrink(strikeouts, turns, BATTER[1])

    def pitcher(self, who: int, day: date) -> tuple[float, float, float]:
        """Lo que le batean, carreras por bateador y ponches."""
        faced, *made = self.pitchers.on(who, day)
        strikeouts, walks, homers, hits, runs = (shrink(x, faced, t) for x, t in zip(made, PITCHER))
        return 0.70 * walks + 1.02 * hits + HOMER * homers, runs, strikeouts

    def bullpen(self, team: str, day: date) -> tuple[float, float, float]:
        """Promedio de los relevistas por su uso, descontando a los cansados, y lanzamientos recientes."""
        arms, weights, tired = [], [], 0.0
        for who, (last, pitches, use) in self.relief[team].items():
            gap = (day - last).days
            if gap > 25:
                continue
            fresh = max(0.0, 1 - pitches / 40) if gap <= 1 else max(0.0, 1 - pitches / 90) if gap == 2 else 1.0
            arms.append(self.pitcher(who, day)[:2])
            weights.append(use * fresh + 0.01)
            tired += pitches * (gap <= 3)
        if not arms:
            return 0.342, PITCHER[4][0], 0.0
        allowed, runs = np.average(arms, axis=0, weights=weights)
        return allowed, runs, tired

    def side(self, team: str, starter: int, lineup: list[int], day: date) -> dict[str, float]:
        bats, strikeouts = np.average([self.batter(i, day) for i in lineup], axis=0, weights=SLOTS)
        allowed, runs, k = self.pitcher(starter, day)
        outs = self.length[starter]
        pen, pen_runs, tired = self.bullpen(team, day)
        games, scored, conceded = self.runs[team]
        half = 20 * self.league / 2
        return {"bats": bats, "strikeouts": strikeouts, "starter": allowed, "starter_runs": runs, "starter_k": k,
                "starter_outs": (sum(outs) + 45) / (len(outs) + 3), "pen": pen, "pen_runs": pen_runs, "pen_tired": tired,
                "scored": (scored + half) / (games + 20), "allowed": (conceded + half) / (games + 20)}

    def features(self, g: Game) -> tuple[list[float], list[float]]:
        """Entradas del ganador (local menos visita) y del total (suma)."""
        h, a = (self.side(t, g.starters[t], g.lineups.get(t) if len(g.lineups.get(t) or []) == 9 else self.lineup[t], g.day)
                for t in (g.home, g.away))
        gap = {k: h[k] - a[k] for k in h} | {"elo": self.elo[g.home] - self.elo[g.away]}
        gap["runs"] = gap["scored"] - gap["allowed"]
        weight, ratio = self.park[g.venue]
        games, extra = self.umpires[g.umpire] if g.umpire else (0, 0)
        both = {k: h[k] + a[k] for k in h} | {
            "park": (ratio + 80) / (weight + 80), "umpire": extra / (games + 60), "temperature": g.temperature,
            "night": float(g.night), "league": self.league}
        return [gap[k] for k in WIN], [both[k] for k in RUNS]

    def update(self, b: Box) -> None:
        total = sum(b.runs.values())
        rows = self.runs[b.home] + self.runs[b.away]
        usual = (rows[1] + rows[2] + 40 * self.league) / (rows[0] + 40)
        self.park[b.venue] = self.park[b.venue] * 0.998 + np.array([1, total / self.league])
        if b.umpire:
            self.umpires[b.umpire] = self.umpires[b.umpire] + np.array([1, total - usual])
        self.league += 0.002 * (total - self.league)
        for team, rival in ((b.home, b.away), (b.away, b.home)):
            self.runs[team] = self.runs[team] + np.array([1, b.runs[team], b.runs[rival]])
            first = [x[0] for x in sorted(b.batters[team], key=lambda x: x[1]) if x[1] % 100 == 0]
            if len(first) == 9:
                self.lineup[team] = first
            for who, _, *line in b.batters[team]:
                self.batters.add(who, b.day, line)
            for turn, (who, outs, *line, pitches) in enumerate(b.pitchers[team]):
                self.pitchers.add(who, b.day, line)
                if turn == 0:
                    self.length[who].append(outs)
                    continue
                last, before, use = self.relief[team].get(who, (b.day, 0, 0))
                carried = before / 2 if 0 < (b.day - last).days <= 1 else 0
                self.relief[team][who] = (b.day, pitches + carried, use * 0.97 + outs / 3)
        margin, gap = b.runs[b.home] - b.runs[b.away], self.elo[b.home] - self.elo[b.away] + 24
        step = 2.8 * (1 + log1p(abs(margin))) * ((margin > 0) - 1 / (1 + 10 ** (-gap / 400)))
        self.elo[b.home] += step
        self.elo[b.away] -= step


def history(boxes: list[Box]) -> tuple[list[dict], Ratings]:
    """Una fila por partido con lo que se sabia antes, con el abridor y la alineacion que salieron."""
    ratings, rows = Ratings(), []
    for b in boxes:
        ratings.start(b.day.year)
        if b.pitchers[b.home] and b.pitchers[b.away]:
            if ratings.ready(b.home, b.away):
                g = Game(b.day, b.start, b.venue, b.night, b.temperature, b.umpire, b.home, b.away,
                         {t: b.pitchers[t][0][0] for t in (b.home, b.away)},
                         {t: [x[0] for x in sorted(b.batters[t], key=lambda x: x[1]) if x[1] % 100 == 0] for t in (b.home, b.away)})
                win, runs = ratings.features(g)
                rows.append({"season": b.day.year, "start": b.start, "home": b.home, "away": b.away, "win": win, "runs": runs,
                             "won": b.runs[b.home] > b.runs[b.away], "total": sum(b.runs.values())})
            ratings.update(b)
    return rows, ratings


def learn(rows: list[dict]):
    """(modelo del ganador, modelo del total)."""
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    build = lambda last: make_pipeline(SimpleImputer(keep_empty_features=True), StandardScaler(), last)
    return (build(LogisticRegression(C=0.01)).fit([r["win"] for r in rows], [r["won"] for r in rows]),
            build(Ridge(alpha=100)).fit([r["runs"] for r in rows], [r["total"] for r in rows]))


def forecast(day: date) -> list[Forecast]:
    """Partidos de `day` con lo que se sabia el dia anterior, los abridores anunciados y las alineaciones publicadas."""
    boxes = [b for y in range(day.year - SEASONS, day.year + 1) for b in read(y, day)]
    rows, ratings = history(boxes)
    now = [b.day for b in boxes if b.day.year == day.year]
    if not now or (day - max(now)).days > STALE_DAYS:
        return []
    win, runs = learn([r for r in rows if r["season"] < day.year])
    out = []
    for g in upcoming(day):
        if len(g.starters) == 2 and ratings.ready(g.home, g.away):
            x, y = ratings.features(g)
            out.append(Forecast(g.home, g.away, float(win.predict_proba([x])[0, 1]), float(runs.predict([y])[0]),
                                all(len(g.lineups.get(t, [])) == 9 for t in (g.home, g.away))))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Pronosticos de MLB de un dia")
    parser.add_argument("--dia", type=date.fromisoformat, default=date.today())
    for f in forecast(parser.parse_args().dia):
        print(f"{f.away}@{f.home}  local {f.home_win:.1%}  total {f.total:.1f}  {'alineaciones' if f.lineups else 'sin alineaciones'}")


if __name__ == "__main__":
    main()
