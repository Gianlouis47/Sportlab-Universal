"""Modelo aprendido de NHL: el ganador ajustado con la alineacion, jugador por jugador.

La forma del equipo no sabe quien se viste hoy. Aqui cada patinador vale por su
produccion, su mas/menos y sus tiros por hora, encogidos hacia la media de su
posicion, y el equipo es el promedio pesado por sus minutos habituales. Una
regresion aprende con las temporadas cerradas cuanto corrige eso al pronostico
por goles con el portero que abre y las bajas.

Hoy la alineacion es la del ultimo partido sin los lesionados: la oficial sale
unos minutos antes de empezar. Medido asi el 1-ene-2027 en 3,914 partidos de
2023-24 a 2026-27, cada temporada con lo aprendido en las anteriores: la sorpresa
baja de 0.6722 a 0.6670 (99.6 % de los remuestreos) y mejora en las cuatro.

Solo cambia el ganador; el total se queda como venia.
Datos: API publica de la NHL (api-web.nhle.com). Las temporadas cerradas se
guardan en `NHL_CACHE`.
"""
from __future__ import annotations

import gzip
import json
import os
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import exp, log
from pathlib import Path

import numpy as np

from sportlab.projection import CALIBRATION, Projection, TeamForm, nhl_skater_absence, nhl_starter, project

API = "https://api-web.nhle.com/v1/"
SEASONS = 4                         # temporadas cerradas con las que aprende
MIN_GAMES = 10
REGULAR_SECONDS, RECENT_GAMES = 12 * 60, 30   # quien cuenta como baja: 12 minutos por partido y visto hace poco
# Por hora de juego: (produccion = goles + asistencias/2, tiros) de un jugador medio, y minutos de quien no tiene historial.
TYPICAL = {"F": (1.35, 7.5, 13.0), "D": (0.62, 4.0, 16.0)}
PRIOR_HOURS = (15.0, 40.0, 10.0)    # cuanto pesa la media en produccion, mas/menos y tiros


@dataclass(frozen=True)
class Box:
    """Una caja: patinadores (id, posicion, segundos, goles, asistencias, tiros, mas/menos) y porteros (id, tiros, goles, abrio)."""
    season: int
    day: date
    home: str
    away: str
    home_score: int
    away_score: int
    skaters: dict[str, list[tuple]]
    goalies: dict[str, list[tuple]]


def fetch(path: str, tries: int = 4) -> dict:
    for attempt in range(tries):
        try:
            request = urllib.request.Request(API + path, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=30) as answer:
                return json.load(answer)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("inalcanzable")


def seconds(clock: str | None) -> int:
    minutes, rest = (clock or "0:0").split(":")
    return int(minutes) * 60 + int(rest)


def compact(game: dict) -> list:
    """Lo que se guarda de la caja oficial: solo los que pisaron el hielo."""
    sides = []
    for side in ("homeTeam", "awayTeam"):
        players = game["playerByGameStats"][side]
        skaters = [[p["playerId"], pos, seconds(p.get("toi")), p.get("goals", 0), p.get("assists", 0), p.get("sog", 0),
                    p.get("plusMinus", 0)]
                   for pos, group in (("F", "forwards"), ("D", "defense")) for p in players[group] if seconds(p.get("toi"))]
        goalies = [[p["playerId"], p.get("shotsAgainst", 0), p.get("goalsAgainst", 0), bool(p.get("starter"))]
                   for p in players["goalies"] if seconds(p.get("toi"))]
        sides.append([game[side]["abbrev"], game[side]["score"], skaters, goalies])
    return [game["id"], game["gameDate"], *sides]


def expand(season: int, row: list) -> Box:
    _, day, (home, hs, hsk, hg), (away, as_, ask, ag) = row
    return Box(season, date.fromisoformat(day), home, away, hs, as_,
               {home: [tuple(p) for p in hsk], away: [tuple(p) for p in ask]},
               {home: [tuple(p) for p in hg], away: [tuple(p) for p in ag]})


def finished(season: int, until: date) -> list[int]:
    day, ids = date(season, 9, 15), set()      # 2026-27 empezo el 29 de septiembre
    while day <= until:
        for d in fetch(f"schedule/{day}")["gameWeek"]:
            ids |= {g["id"] for g in d["games"] if g["gameType"] == 2 and g["id"] // 1_000_000 == season
                    and g["gameState"] in ("OFF", "FINAL")}
        day += timedelta(days=7)
    return sorted(ids)


def read(season: int, current: int, today: date) -> list[Box]:
    """Cajas de la temporada que empieza en `season`."""
    folder = os.environ.get("NHL_CACHE")
    saved = Path(folder) / f"cajas_{season}.json.gz" if folder and season < current else None
    if saved and saved.exists():
        rows = json.loads(gzip.decompress(saved.read_bytes()))
    else:
        ids = finished(season, min(today, date(season + 1, 4, 30)))
        with ThreadPoolExecutor(8) as pool:
            rows = list(pool.map(lambda i: compact(fetch(f"gamecenter/{i}/boxscore")), ids))
        if saved:
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(gzip.compress(json.dumps(rows, separators=(",", ":")).encode()))
    return [expand(season, r) for r in sorted(rows, key=lambda r: (r[1], r[0]))]


def logit(p: float) -> float:
    return log(p / (1 - p))


class Ratings:
    """Lo que se sabe de cada equipo, jugador y portero ANTES de cada partido."""

    def __init__(self) -> None:
        self.season: int | None = None
        self.players: dict[int, np.ndarray] = {}
        self.goalies: dict[int, tuple[float, float]] = {}
        self._clear()

    def _clear(self) -> None:
        self.old_players, self.old_goalies = self.players, self.goalies
        self.players, self.goalies = {}, {}
        self.form = defaultdict(lambda: [0, 0.0, 0.0])
        self.last: dict[str, date] = {}
        self.lineup: dict[str, list[tuple[int, str]]] = {}
        # equipo -> jugador -> (partidos, segundos, goles, asistencias, ultimo partido del equipo que jugo)
        self.tally = defaultdict(lambda: defaultdict(lambda: (0, 0, 0, 0, 0)))
        self.faced = defaultdict(lambda: (0, 0))                            # equipo -> (tiros, goles)

    def start(self, season: int) -> None:
        if season != self.season:
            self._clear()
            self.season = season

    def value(self, who: int, position: str) -> np.ndarray:
        """Produccion, mas/menos y tiros por hora. La temporada anterior cuenta la mitad."""
        none = np.zeros(4)
        time_, made, plus, shots = self.players.get(who, none) + self.old_players.get(who, none) / 2
        typical, hours = TYPICAL[position], time_ / 3600
        return np.array([(made + PRIOR_HOURS[0] * typical[0]) / (hours + PRIOR_HOURS[0]), plus / (hours + PRIOR_HOURS[1]),
                         (shots + PRIOR_HOURS[2] * typical[1]) / (hours + PRIOR_HOURS[2])])

    def strength(self, team: str, lineup: list[tuple[int, str]], chances: dict[int, float] | None = None) -> np.ndarray:
        """Lo que valen los cinco en el hielo. `chances`: probabilidad de jugar; el hueco lo llena un suplente sin historial."""
        total, weight = np.zeros(3), 0.0
        for who, position in lineup:
            games, time_, *_ = self.tally[team].get(who, (0, 0))
            usual = time_ / games if games else TYPICAL[position][2] * 60
            plays = (chances or {}).get(who, 1.0)
            total += plays * usual * self.value(who, position)
            weight += plays * usual
            if plays < 1:
                spare = (1 - plays) * TYPICAL[position][2] * 60
                total += spare * np.array([TYPICAL[position][0] * 0.8, 0.0, TYPICAL[position][1] * 0.8])
                weight += spare
        return total / weight * 5

    def starter(self, team: str, goalie: int):
        now, before = self.goalies.get(goalie, (0, 0)), self.old_goalies.get(goalie, (0, 0))
        return nhl_starter(str(goalie), (now[0] + before[0] / 2, now[1] + before[1] / 2), self.faced[team])

    def missing(self, team: str, dressed: set[int]) -> list:
        """Los habituales que no se vistieron, descontados igual que en el pronostico diario."""
        played = self.form[team][0]
        return [nhl_skater_absence(str(who), games, goals, assists, played)
                for who, (games, time_, goals, assists, last) in self.tally[team].items()
                if who not in dressed and time_ / games >= REGULAR_SECONDS and played - last <= RECENT_GAMES]

    def ready(self, *teams: str) -> bool:
        return all(self.form[t][0] >= MIN_GAMES for t in teams)

    def base(self, g: Box) -> Projection:
        """El pronostico por goles con los porteros que abrieron y las bajas."""
        yesterday = g.day - timedelta(days=1)
        forms = [TeamForm(t, *self.form[t], self.last[t] == yesterday) for t in (g.home, g.away)]
        opened = {t: next((p[0] for p in g.goalies[t] if p[3]), g.goalies[t][0][0]) for t in (g.home, g.away)}
        games, goals = (sum(f[k] for f in self.form.values()) for k in (0, 1))
        return project("nhl", *forms, goals / games, calibration=CALIBRATION["nhl"],
                       absences={t: [self.starter(t, opened[t]), *self.missing(t, {p[0] for p in g.skaters[t]})]
                                 for t in (g.home, g.away)})

    def update(self, g: Box) -> None:
        for team, own, rival in ((g.home, g.home_score, g.away_score), (g.away, g.away_score, g.home_score)):
            f = self.form[team]
            self.form[team] = [f[0] + 1, f[1] + own, f[2] + rival]
            self.last[team] = g.day
            self.lineup[team] = [(p[0], p[1]) for p in g.skaters[team]]
            for who, _, time_, goals, assists, shots, plus in g.skaters[team]:
                self.players[who] = self.players.get(who, np.zeros(4)) + np.array([time_, goals + assists / 2, plus, shots])
                played, before, g_, a_, _ = self.tally[team][who]
                self.tally[team][who] = (played + 1, before + time_, g_ + goals, a_ + assists, f[0] + 1)
            for who, shots, goals, _ in g.goalies[team]:
                for table, k in ((self.goalies, who), (self.faced, team)):
                    s, a = table.get(k, (0, 0))
                    table[k] = (s + shots, a + goals)


def history(boxes: list[Box]) -> tuple[list[dict], Ratings]:
    """Una fila por partido con lo que se sabia antes y quienes se vistieron."""
    ratings, rows = Ratings(), []
    for g in boxes:
        ratings.start(g.season)
        if ratings.ready(g.home, g.away) and g.goalies[g.home] and g.goalies[g.away]:
            home, away = (ratings.strength(t, [p[:2] for p in g.skaters[t]]) for t in (g.home, g.away))
            rows.append({"season": g.season, "won": g.home_score > g.away_score,
                         "x": [logit(ratings.base(g).covers(g.home, 0)), *(home - away)]})
        ratings.update(g)
    return rows, ratings


def learn(rows: list[dict]):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.01)).fit([r["x"] for r in rows], [r["won"] for r in rows])


def with_win(p: Projection, win: float) -> Projection:
    """El mismo total con la diferencia de goles que da `win` al local."""
    low, high = -3.0, 3.0
    for _ in range(18):
        mid = (low + high) / 2
        moved = replace(p, home_score=(p.total + mid) / 2, away_score=(p.total - mid) / 2)
        low, high = (mid, high) if moved.covers(p.home, 0) < win else (low, mid)
    return replace(p, home_score=(p.total + high) / 2, away_score=(p.total - high) / 2)


class Lineups:
    """El modelo listo para hoy. Los equipos van con la sigla de la NHL."""

    def __init__(self, boxes: list[Box], current: int) -> None:
        rows, self.ratings = history(boxes)
        self.model = learn([r for r in rows if r["season"] < current])

    def adjust(self, p: Projection, teams: tuple[str, str], games: tuple[int, int],
               chances: tuple[dict[int, float], dict[int, float]]) -> Projection | None:
        """`p` con el ganador corregido. None si a un equipo le faltan cajas: no se usa una alineacion vieja."""
        r = self.ratings
        if not r.ready(*teams) or any(r.form[t][0] != n for t, n in zip(teams, games)):
            return None
        home, away = (r.strength(t, r.lineup[t], c) for t, c in zip(teams, chances))
        z = self.model.decision_function([[logit(p.covers(p.home, 0)), *(home - away)]])[0]
        return with_win(p, 1 / (1 + exp(-z)))


def load(today: date) -> Lineups:
    current = today.year if today.month >= 9 else today.year - 1
    return Lineups([b for y in range(current - SEASONS, current + 1) for b in read(y, current, today)], current)
