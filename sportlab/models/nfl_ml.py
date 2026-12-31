"""Modelo aprendido de NFL: margen y total desde 141 datos por partido.

Reconstruido de lo que mostro athena_huo en sus videos y medido aqui, prediciendo
cada temporada solo con las anteriores (2,284 partidos de 2015 a 2026). Error del
margen: 10.02 puntos contra 10.24 del modelo de puntos y 9.74 de la casa. Del total:
10.69, 10.94 y 10.37. Promedia una regresion lineal, que es estable, con arboles,
que captan combinaciones.

Datos publicos de nflverse: resultados con el quarterback que abre, estadisticas
semanales y parte de lesiones. Las temporadas cerradas se guardan en `NFL_CACHE`.
"""
from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from math import log
from pathlib import Path

import numpy as np
import pandas as pd

GAMES = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
RELEASES = "https://github.com/nflverse/nflverse-data/releases/download/"
FILES = {"team": "stats_team/stats_team_week_{y}.csv", "player": "stats_player/stats_player_week_{y}.csv",
         "injuries": "injuries/injuries_{y}.csv"}
FIRST = 2009                    # la primera solo da contexto: se entrena desde la siguiente
MOVED = {"OAK": "LV", "SD": "LAC", "STL": "LA", "LAR": "LA", "JAC": "JAX", "WSH": "WAS"}
ESPN = {"LA": "LAR", "WAS": "WSH"}

STATS = 14
SLOW, FAST = 0.86, 0.70         # cuanto pesa el historial frente al ultimo juego
TYPICAL = np.array([22, 0, -.05, 7, 4.3, .63, .065, .025, 63, .34, .23, .6, 0, 50])
GROUPS = {"QB": "QB", "T": "OL", "G": "OL", "C": "OL", "OT": "OL", "OG": "OL", "OL": "OL", "RB": "SK", "WR": "SK",
          "TE": "SK", "FB": "SK", "DE": "DL", "DT": "DL", "NT": "DL", "DL": "DL", "LB": "LB", "ILB": "LB",
          "OLB": "LB", "MLB": "LB", "CB": "DB", "S": "DB", "SS": "DB", "FS": "DB", "DB": "DB"}
MISSING = {"Out": 1.0, "Doubtful": 0.9, "Questionable": 0.3}
QB_PRIOR = 150                  # pases de quarterback promedio que se mezclan con los suyos


@dataclass(frozen=True)
class Forecast:
    margin: float
    total: float
    injuries: bool              # el parte de esa semana ya estaba publicado


def game_stats(r: dict, points: float) -> np.ndarray:
    """Por jugada y no por partido: un equipo que corre mas jugadas no es mejor por eso."""
    throws, runs = max(r["attempts"], 1), max(r["carries"], 1)
    drops = max(throws + r["sacks_suffered"], 1)
    return np.nan_to_num(np.array([
        points, r["passing_epa"] / drops, r["rushing_epa"] / runs, r["passing_yards"] / throws, r["rushing_yards"] / runs,
        r["completions"] / throws, r["sacks_suffered"] / drops, r["passing_interceptions"] / throws, drops + runs,
        r["passing_first_downs"] / throws, r["rushing_first_downs"] / runs, r["fumbles_lost_total"], r["passing_cpoe"],
        r["penalty_yards"]], float))


class Ratings:
    """Lo que se sabe de cada equipo y quarterback ANTES de cada partido."""

    def __init__(self) -> None:
        zeros = lambda: np.zeros(STATS)
        self.attack, self.defense, self.recent = defaultdict(zeros), defaultdict(zeros), defaultdict(zeros)
        self.weight, self.recent_weight = defaultdict(float), defaultdict(float)
        self.passer = defaultdict(lambda: np.zeros(4))
        self.elo = defaultdict(lambda: 1500.0)
        self.league = TYPICAL.copy()

    def new_season(self) -> None:
        for book in (self.attack, self.defense, self.recent, self.weight, self.recent_weight):
            for team in book:
                book[team] = book[team] * 0.5
        for team in self.elo:
            self.elo[team] = 1500 + 0.67 * (self.elo[team] - 1500)

    def elo_gap(self, g) -> float:
        return self.elo[g.home_team] - self.elo[g.away_team] + (45 if g.location == "Home" else 0)

    def quarterback(self, who: str) -> tuple[float, float, float, float]:
        epa, yards, cpoe, drops = self.passer[who]
        n = drops + QB_PRIOR
        return (epa - 0.08 * QB_PRIOR) / n, (yards + 6.4 * QB_PRIOR) / n, (cpoe - 2.0 * QB_PRIOR) / n, drops

    def features(self, g, injuries: dict) -> dict[str, float]:
        h, a, f = g.home_team, g.away_team, {}
        side = lambda t: ((self.attack[t] + 3 * self.league) / (self.weight[t] + 3),
                          (self.defense[t] + 3 * self.league) / (self.weight[t] + 3),
                          (self.recent[t] + 2 * self.league) / (self.recent_weight[t] + 2))
        (ha, hd, hr), (aa, ad, ar) = side(h), side(a)
        for i in range(STATS):
            f |= {f"attack_h{i}": ha[i], f"attack_a{i}": aa[i], f"defense_h{i}": hd[i], f"defense_a{i}": ad[i],
                  f"cross_h{i}": ha[i] - ad[i], f"cross_a{i}": aa[i] - hd[i],
                  f"net{i}": (ha[i] - hd[i]) - (aa[i] - ad[i]), f"recent{i}": hr[i] - ar[i]}
        sick_h, sick_a = (injuries.get((g.season, g.week, t)) for t in (h, a))
        for group in sorted(set(GROUPS.values())):
            f[f"out_{group}"] = (np.nan if sick_h is None and sick_a is None
                                 else (sick_h or {}).get(group, 0) - (sick_a or {}).get(group, 0))
        qh, qa = self.quarterback(g.home_qb_id), self.quarterback(g.away_qb_id)
        for name, x, y in zip(("epa", "yards", "cpoe", "drops"), qh, qa):
            f |= {f"qb_h_{name}": x, f"qb_a_{name}": y, f"qb_{name}": x - y}
        return f | {"rookie_h": float(qh[3] < 100), "rookie_a": float(qa[3] < 100), "rest_h": g.home_rest,
                    "rest_a": g.away_rest, "rest": g.home_rest - g.away_rest, "neutral": float(g.location != "Home"),
                    "division": g.div_game, "elo": self.elo_gap(g), "elo_h": self.elo[h], "elo_a": self.elo[a], "week": g.week}

    def update(self, g, teams: dict, passers: dict) -> None:
        h, a, gap = g.home_team, g.away_team, self.elo_gap(g)
        rh, ra = teams.get((g.season, g.week, h)), teams.get((g.season, g.week, a))
        if rh and ra:
            sh, sa = game_stats(rh, g.home_score), game_stats(ra, g.away_score)
            for t, own, rival in ((h, sh, sa), (a, sa, sh)):
                self.attack[t] = self.attack[t] * SLOW + own
                self.defense[t] = self.defense[t] * SLOW + rival
                self.weight[t] = self.weight[t] * SLOW + 1
                self.recent[t] = self.recent[t] * FAST + own
                self.recent_weight[t] = self.recent_weight[t] * FAST + 1
            self.league = self.league * 0.998 + 0.001 * (sh + sa)
        for who in (g.home_qb_id, g.away_qb_id):
            if line := passers.get((g.season, g.week, who)):
                epa, cpoe = np.nan_to_num([line["passing_epa"], line["passing_cpoe"]])
                self.passer[who] = self.passer[who] * 0.97 + np.array(
                    [epa, line["passing_yards"], cpoe * line["attempts"], line["attempts"] + line["sacks_suffered"]])
        margin, expected = g.home_score - g.away_score, 1 / (1 + 10 ** (-gap / 400))
        if margin:
            step = 20 * log(abs(margin) + 1) * 2.2 / (2.2 + 0.001 * (gap if margin > 0 else -gap))
            step *= (margin > 0) - expected
            self.elo[h] += step
            self.elo[a] -= step


def table(games: pd.DataFrame, teams: dict, passers: dict, injuries: dict) -> pd.DataFrame:
    """Una fila por partido con lo que se sabia antes. Los que faltan por jugar tambien."""
    ratings, season, rows = Ratings(), None, []
    for g in games.sort_values(["gameday", "gametime", "game_id"]).itertuples():
        if g.season != season:
            if season is not None:
                ratings.new_season()
            season = g.season
        rows.append({"game_id": g.game_id, "season": g.season, "day": g.gameday, "home": g.home_team, "away": g.away_team,
                     "margin": g.home_score - g.away_score, "total": g.home_score + g.away_score,
                     "injuries": all((g.season, g.week, t) in injuries for t in (g.home_team, g.away_team)),
                     **{f"x_{k}": v for k, v in ratings.features(g, injuries).items()}})
        if pd.notna(g.home_score):
            ratings.update(g, teams, passers)
    return pd.DataFrame(rows)


def fit_predict(train: pd.DataFrame, target: str, new: pd.DataFrame) -> np.ndarray:
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    columns = [c for c in train if c.startswith("x_")]
    linear = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), Ridge(alpha=600))
    trees = HistGradientBoostingRegressor(max_iter=120, max_leaf_nodes=7, min_samples_leaf=65, learning_rate=0.035,
                                          l2_regularization=15, early_stopping=False, random_state=2609)
    return sum(m.fit(train[columns], train[target]).predict(new[columns]) for m in (linear, trees)) / 2


def read(kind: str, year: int, current: int) -> pd.DataFrame:
    """Baja una temporada; las cerradas no cambian y se guardan."""
    folder = os.environ.get("NFL_CACHE")
    saved = Path(folder) / f"{kind}_{year}.csv" if folder and year < current else None
    if saved and saved.exists():
        return pd.read_csv(saved, low_memory=False)
    frame = pd.read_csv(RELEASES + FILES[kind].format(y=year), low_memory=False)
    if kind == "player":
        frame = frame.loc[frame["attempts"] > 0, ["season", "week", "player_id", "attempts", "sacks_suffered",
                                                  "passing_yards", "passing_epa", "passing_cpoe"]]
    if saved:
        saved.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(saved, index=False)
    return frame


def injury_weights(frame: pd.DataFrame) -> dict:
    out: dict = {}
    for r in frame.itertuples():
        team = out.setdefault((r.season, r.week, MOVED.get(r.team, r.team)), {})
        if group := GROUPS.get(r.position):
            team[group] = team.get(group, 0) + MISSING.get(r.report_status, 0)
    return out


def load(current: int) -> pd.DataFrame:
    years = range(FIRST, current + 1)
    games = pd.read_csv(GAMES, low_memory=False)
    games = games[games["season"].between(FIRST, current)].replace({"home_team": MOVED, "away_team": MOVED})
    teams = pd.concat([read("team", y, current) for y in years]).replace({"team": MOVED})
    passers = pd.concat([read("player", y, current) for y in years])
    injuries = pd.concat([read("injuries", y, current) for y in years])
    return table(games, teams.set_index(["season", "week", "team"]).to_dict("index"),
                 passers.set_index(["season", "week", "player_id"]).to_dict("index"), injury_weights(injuries))


def forecast(today: date, days: int = 2) -> dict[tuple[date, str, str], Forecast]:
    """Partidos por jugar, por (fecha de Nueva York, visita, local) con abreviaturas de ESPN."""
    season = today.year if today.month >= 3 else today.year - 1
    data = load(season)
    last = (today + timedelta(days=days)).isoformat()
    new = data[data["margin"].isna() & data["day"].between((today - timedelta(days=1)).isoformat(), last)]
    if new.empty:
        return {}
    train = data[(data["season"] > FIRST) & (data["season"] < season) & data["margin"].notna()]
    margins, totals = (fit_predict(train, target, new) for target in ("margin", "total"))
    return {(date.fromisoformat(r.day), ESPN.get(r.away, r.away), ESPN.get(r.home, r.home)): Forecast(float(m), float(t), bool(r.injuries))
            for r, m, t in zip(new.itertuples(), margins, totals)}
