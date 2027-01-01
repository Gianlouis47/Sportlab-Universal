"""Modelo aprendido de NBA: el margen armado jugador por jugador.

Cada equipo suma lo que aporta cada jugador disponible: minutos esperados (que
siempre completan 240) por su produccion por minuto. Un dudoso entra con la
parte de los minutos que corresponde a su probabilidad de jugar. A eso se une la
fuerza del equipo, y una regresion mas arboles aprenden cuanto pesa cada cosa.

Solo proyecta el margen: en totales el modelo de puntos por partido es mejor.

A PRUEBA desde el 30-dic-2026: se guarda y se califica, pero no cambia el pronostico.
Sabiendo quien jugo (3,562 partidos de 2023-24 a 2026-27) mejora al modelo con bajas
con 98.9 % de confianza en el ganador y 73 % en el margen: no llega al 99 %. Con el
reporte real de las 5:30 p. m. (335 partidos de 2026-27) la mejora no esta demostrada.
Datos publicos de sportsdataverse (cajas de ESPN).
"""
from __future__ import annotations

import os
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from sportlab.projection import CALIBRATION, TeamForm, project

URL = ("https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
       "espn_nba_player_boxscores/player_box_{y}.csv")
SEASONS = 5                     # temporadas anteriores con las que aprende
MIN_GAMES = 10
STALE_DAYS = 4                  # con cajas mas viejas que esto no se proyecta
COLUMNS = ["game_id", "season", "season_type", "game_date", "athlete_id", "athlete_display_name", "team_id",
           "team_abbreviation", "home_away", "team_score", "opponent_team_score", "minutes", "points", "plus_minus",
           "field_goals_made", "field_goals_attempted", "free_throws_made", "free_throws_attempted", "offensive_rebounds",
           "defensive_rebounds", "rebounds", "three_point_field_goals_made", "assists", "steals", "blocks", "turnovers", "fouls", "reason",
           "opponent_team_abbreviation", "athlete_position_abbreviation"]
FEATURES = ["form", "points", "impact", "plus_minus", "elo", "rest_h", "rest_a", "absent"]
TEAM_MINUTES, TOP_MINUTES = 240.0, 40.0


@dataclass(frozen=True)
class Game:
    id: int
    day: date
    home: str
    away: str


def impact(b: pd.DataFrame) -> pd.Series:
    """Game Score de Hollinger: resume la caja de un jugador en un numero."""
    return (b.points + .4 * b.field_goals_made - .7 * b.field_goals_attempted - .4 * (b.free_throws_attempted - b.free_throws_made)
            + .7 * b.offensive_rebounds + .3 * b.defensive_rebounds + b.steals + .7 * b.assists + .7 * b.blocks
            - .4 * b.fouls - b.turnovers).fillna(0)


def share_minutes(expected: np.ndarray) -> np.ndarray:
    """Reparte los 240 minutos sin que nadie pase de 40: lo que sobra va a los que no llegaron al tope."""
    m = np.maximum(expected, 0.01)
    for _ in range(len(m)):
        full = m >= TOP_MINUTES
        m[full] = TOP_MINUTES
        left = TEAM_MINUTES - TOP_MINUTES * full.sum()
        if full.all() or abs(m[~full].sum() - left) < 1e-6:
            break
        m[~full] *= left / m[~full].sum()
    return m


class Ratings:
    """Lo que se sabe de cada equipo y jugador ANTES de cada partido."""

    def __init__(self) -> None:
        self.sums = defaultdict(lambda: np.zeros(4))        # minutos, puntos, impacto, mas/menos
        self.minutes = defaultdict(lambda: deque(maxlen=12))
        self.elo = defaultdict(lambda: 1500.0)
        self.last: dict[str, date] = {}
        self.pool = defaultdict(lambda: deque(maxlen=3))    # quienes estuvieron en las ultimas 3 cajas
        self.point_rate, self.impact_rate, self.score = 0.48, 0.36, 113.0
        self.season: int | None = None
        self._clear()

    def _clear(self) -> None:
        self.form = defaultdict(lambda: [0, 0.0, 0.0])
        self.league = [0, 0.0]
        self.season_sums = defaultdict(lambda: defaultdict(lambda: (0, 0.0, 0.0, 0)))   # partidos, minutos, impacto, ultimo

    def start(self, season: int) -> None:
        if season == self.season:
            return
        if self.season is not None:
            for who in self.sums:
                self.sums[who] = self.sums[who] * 0.5
            for team in self.elo:
                self.elo[team] = 1500 + 0.7 * (self.elo[team] - 1500)
        self._clear()
        self.season = season

    def recent(self, team: str) -> set[int]:
        return set().union(*self.pool[team]) if self.pool[team] else set()

    def usual(self, who: int) -> float:
        """Minutos de sus ultimos 12 partidos: cada uno pesa 85 % del siguiente."""
        games = self.minutes[who]
        w = [0.85 ** k for k in range(len(games))]
        return (sum(x * m for x, m in zip(w, reversed(games))) + 0.6 * 10) / (sum(w) + 0.6)

    def lineup(self, players: dict[int, float]) -> tuple[float, float, float]:
        who = list(players)
        m = share_minutes(np.array([self.usual(i) * players[i] for i in who]))
        s = np.array([self.sums[i] for i in who])
        points = m * (s[:, 1] + 300 * self.point_rate) / (s[:, 0] + 300)
        value = m * (s[:, 2] + 300 * 0.85 * self.impact_rate) / (s[:, 0] + 300)
        return points.sum(), value.sum(), (m * s[:, 3] / (s[:, 0] + 800)).sum()

    def absent(self, team: str, players: dict[int, float]) -> float:
        """Lo que daban por partido los de la rotacion que hoy faltan. La forma del equipo aun los cuenta."""
        games, floor, lost = self.form[team][0], 0.75 * self.impact_rate, 0.0
        for who, (played, minutes, value, last) in self.season_sums[team].items():
            if games - last <= 40 and minutes / played >= 12:
                rate = (value + 150 * floor) / (minutes + 150) - floor
                lost += (1 - players.get(who, 0.0)) * minutes / games * rate
        return lost

    def ready(self, *teams: str) -> bool:
        return all(self.form[t][0] >= MIN_GAMES for t in teams)

    def features(self, g: Game, home: dict[int, float], away: dict[int, float]) -> dict[str, float]:
        yesterday = g.day - timedelta(days=1)
        form = [TeamForm(t, *self.form[t], self.last.get(t) == yesterday) for t in (g.home, g.away)]
        base = project("nba", *form, self.league[1] / self.league[0], absences={g.home: [], g.away: []})
        allowed = lambda t: (self.form[t][2] + 10 * self.score) / (self.form[t][0] + 10) / self.score
        rest = lambda t: min((g.day - self.last.get(t, g.day - timedelta(days=5))).days, 5)
        h, a = self.lineup(home), self.lineup(away)
        return {"form": base.margin, "points": h[0] * allowed(g.away) - a[0] * allowed(g.home), "impact": h[1] - a[1],
                "plus_minus": h[2] - a[2], "elo": self.elo[g.home] - self.elo[g.away], "rest_h": rest(g.home),
                "rest_a": rest(g.away), "absent": self.absent(g.home, home) - self.absent(g.away, away)}

    def update(self, g: Game, box: dict[str, np.ndarray], home_score: float, away_score: float) -> None:
        """`box[equipo]`: filas (jugador, minutos, puntos, impacto, mas/menos); 0 minutos si no lo pusieron."""
        for team, own, rival in ((g.home, home_score, away_score), (g.away, away_score, home_score)):
            rows = box[team]
            for who, minutes, *made in rows:
                self.minutes[int(who)].append(minutes)
                if minutes > 0:
                    self.sums[int(who)] = self.sums[int(who)] * 0.985 + np.array([minutes, *made])
            self.pool[team].append({int(x) for x in rows[:, 0]})
            played = rows[:, 1].sum()
            self.point_rate += 0.001 * (rows[:, 2].sum() / played - self.point_rate)
            self.impact_rate += 0.001 * (rows[:, 3].sum() / played - self.impact_rate)
            self.score += 0.002 * (own - self.score)
            f = self.form[team]
            self.form[team] = [f[0] + 1, f[1] + own, f[2] + rival]
            self.last[team] = g.day
            for who, minutes, _, value, _ in rows[rows[:, 1] > 0]:
                played, m, v, _ = self.season_sums[team][int(who)]
                self.season_sums[team][int(who)] = (played + 1, m + minutes, v + value, f[0] + 1)
        self.league = [self.league[0] + 2, self.league[1] + home_score + away_score]
        margin, gap = home_score - away_score, self.elo[g.home] - self.elo[g.away] + 60
        step = 16 * np.log(abs(margin) + 1) * ((margin > 0) - 1 / (1 + 10 ** (-gap / 400)))
        self.elo[g.home] += step
        self.elo[g.away] -= step


def games_of(boxes: pd.DataFrame):
    """Partidos en orden con sus dos cajas. Deja fuera a los lesionados que ESPN lista sin jugar."""
    b = boxes[boxes["season_type"] == 2].copy()
    b["minutes"] = b["minutes"].fillna(0)
    b = b[(b["minutes"] > 0) | (b["reason"] == "COACH'S DECISION")]
    b["impact"] = impact(b)
    b["plus_minus"] = pd.to_numeric(b["plus_minus"], errors="coerce").fillna(0)
    for (day, gid), rows in b.sort_values(["game_date", "game_id"], kind="stable").groupby(["game_date", "game_id"], sort=True):
        home, away = rows[rows["home_away"] == "home"], rows[rows["home_away"] == "away"]
        if min((home["minutes"] > 0).sum(), (away["minutes"] > 0).sum()) < 5:
            continue
        first, cols = home.iloc[0], ["athlete_id", "minutes", "points", "impact", "plus_minus"]
        g = Game(int(gid), date.fromisoformat(day), first["team_abbreviation"], away.iloc[0]["team_abbreviation"])
        box = {g.home: home[cols].fillna(0).to_numpy(float), g.away: away[cols].fillna(0).to_numpy(float)}
        yield int(first["season"]), g, box, float(first["team_score"]), float(first["opponent_team_score"])


def history(boxes: pd.DataFrame, before=None) -> tuple[pd.DataFrame, Ratings]:
    """Una fila por partido con lo que se sabia antes. `before(ratings, g)` cambia quien estaba disponible."""
    ratings, rows = Ratings(), []
    for season, g, box, home_score, away_score in games_of(boxes):
        ratings.start(season)
        if ratings.ready(g.home, g.away):
            there = {t: {int(i): 1.0 for i in box[t][:, 0]} for t in (g.home, g.away)}
            there = (before(ratings, g) if before else None) or there
            rows.append({"id": g.id, "season": season, "margin": home_score - away_score,
                         **ratings.features(g, there[g.home], there[g.away])})
        ratings.update(g, box, home_score, away_score)
    return pd.DataFrame(rows), ratings


def fit_predict(train: pd.DataFrame, new: pd.DataFrame) -> np.ndarray:
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    linear = make_pipeline(StandardScaler(), Ridge(alpha=50))
    trees = HistGradientBoostingRegressor(max_iter=100, max_leaf_nodes=7, min_samples_leaf=65, learning_rate=0.035,
                                          l2_regularization=15, early_stopping=False, random_state=1)
    return sum(m.fit(train[FEATURES], train["margin"]).predict(new[FEATURES]) for m in (linear, trees)) / 2


def available(ratings: Ratings, team: str, ids: dict[str, int], chances: dict[str, float] | None) -> dict[int, float]:
    """Plantilla de hoy: los de las ultimas 3 cajas, corregida con el reporte. `chances`: nombre -> prob. de jugar."""
    players = {i: 1.0 for i in ratings.recent(team)}
    for name, chance in (chances or {}).items():
        if name in ids:
            players[ids[name]] = chance
    return {i: p for i, p in players.items() if p > 0}


def read(year: int, current: int) -> pd.DataFrame:
    folder = os.environ.get("NBA_CACHE")
    saved = Path(folder) / f"box_{year}.csv" if folder and year < current else None
    if saved and saved.exists():
        return pd.read_csv(saved, low_memory=False)
    frame = pd.read_csv(URL.format(y=year), usecols=COLUMNS, low_memory=False)
    if saved:
        saved.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(saved, index=False)
    return frame


def forecast(today: date, games: list[Game], chances: dict[tuple[int, str], dict[str, float]], key) -> dict[int, float]:
    """Margen del local por partido. `chances[(id, equipo)]`: probabilidad de jugar por nombre normalizado con `key`."""
    current = today.year + 1 if today.month >= 9 else today.year
    boxes = pd.concat([read(y, current) for y in range(current - SEASONS, current + 1)])
    newest = date.fromisoformat(boxes["game_date"].max())
    if (today - newest).days > STALE_DAYS:
        raise LookupError(f"las cajas llegan hasta {newest}")
    data, ratings = history(boxes)
    now = boxes[boxes["season"] == current].drop_duplicates("athlete_id", keep="last")
    ids = {key(n): int(i) for n, i in zip(now["athlete_display_name"], now["athlete_id"])}
    rows = []
    for g in games:
        lineups = [available(ratings, t, ids, chances.get((g.id, t))) for t in (g.home, g.away)]
        if ratings.ready(g.home, g.away) and min(map(len, lineups)) >= 7:
            rows.append({"id": g.id, **ratings.features(g, *lineups)})
    if not rows:
        return {}
    new = pd.DataFrame(rows)
    margins = fit_predict(data[data["season"] < current], new)
    return {int(i): float(m) for i, m in zip(new["id"], margins)}
