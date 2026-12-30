"""Libreta: la lectura a mano de un partido, sin modelo.

Para cada equipo, sus ultimos 10 marcadores, cuantos gano, y su promedio a favor
y en contra; y lo que hizo cada uno contra los rivales que comparten. Sirve para
contradecir la proyeccion, no para reemplazarla.

Medido el 30-dic-2026 contra la cuota de la casa (2025-26 y 2026-27), solo cuando
las cuatro señales apuntan al mismo equipo:
- NBA: 297 partidos, acerto 78.5 % y la casa decia 73.6 %. Intervalo de la ventaja:
  0.4 a 9.1 puntos. Prometedor, en vigilancia.
- NHL: 339 partidos, acerto 55.2 % y la casa decia 57.2 %. No le gana a la casa.
"""
from __future__ import annotations

WINDOW = 10
MIN_WIN_GAP = 2


def last_games(games: list[dict], team: str, day: str) -> list[dict]:
    """Ultimos partidos de temporada regular jugados ANTES de `day`, el mas reciente primero."""
    played = []
    for g in games:
        if g["type"] != 2 or not g["done"] or g["date"] >= day or team not in (g["home"], g["away"]):
            continue
        at_home = g["home"] == team
        played.append({"fecha": g["date"], "rival": g["away"] if at_home else g["home"],
                       "favor": g["hs"] if at_home else g["as"], "contra": g["as"] if at_home else g["hs"]})
    return sorted(played, key=lambda x: x["fecha"], reverse=True)[:WINDOW]


def _summary(played: list[dict]) -> dict:
    n = len(played)
    return {"partidos": played, "ganados": sum(x["favor"] > x["contra"] for x in played),
            "favor": round(sum(x["favor"] for x in played) / n, 2),
            "contra": round(sum(x["contra"] for x in played) / n, 2)}


def _latest_by_rival(played: list[dict]) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for x in played:
        latest.setdefault(x["rival"], x)
    return latest


def sheet(games: list[dict], home: str, away: str, day: str) -> dict | None:
    """Hoja del partido, o None si a alguno le faltan partidos."""
    h, a = last_games(games, home, day), last_games(games, away, day)
    if min(len(h), len(a)) < WINDOW:
        return None
    sh, sa = _summary(h), _summary(a)
    lh, la = _latest_by_rival(h), _latest_by_rival(a)
    common = [{"rival": r, home: [lh[r]["favor"], lh[r]["contra"]], away: [la[r]["favor"], la[r]["contra"]]}
              for r in lh if r in la]
    balance = sum((c[home][0] > c[home][1]) - (c[away][0] > c[away][1]) for c in common)
    gap = sh["ganados"] - sa["ganados"]
    signals = (gap if abs(gap) >= MIN_WIN_GAP else 0, sh["favor"] - sa["favor"], sa["contra"] - sh["contra"], balance)
    side = home if all(s > 0 for s in signals) else away if all(s < 0 for s in signals) else None
    return {home: sh, away: sa, "comunes": common, "señal": side}
