"""El modelo se examina solo y cambia unicamente cuando un cambio demuestra que mejora.

    python -m sportlab.evolve --out calibration.json --reporte mejora.json

Cada corrida prueba, un parametro a la vez, valores vecinos a los actuales sobre
varias temporadas completas, siempre proyectando cada partido con lo anterior a
el. Un cambio entra solo si pasa las tres puertas:

  1. mejora en al menos el 99 % de los remuestreos (son muchos candidatos: con
     95 % alguno pasaria por suerte);
  2. mejora en la mayoria de las temporadas;
  3. no empeora la temporada en curso.

Se acepta como maximo un cambio por deporte y por corrida. Lo rechazado tambien
queda escrito: saber que no sirve evita volver a intentarlo a ciegas.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

from sportlab.daily import LOCAL, MIN_GAMES, season_games, season_ratios
from sportlab.projection import SportCalibration, TeamForm, load_calibration, nhl_final_scores, project

SEASONS = 3
RESAMPLES = 2000
CONFIDENCE = 0.99
MIN_CASES = 200
STEPS = {  # parametro: (paso, minimo, maximo); el paso de los "x" es relativo
    "nba": {"shrink_games": ("x", 1.25, 3, 60), "carry": ("+", 0.1, 0, 0.8), "home_advantage": ("+", 0.25, 0, 5),
            "back_to_back": ("+", 0.5, 0, 5), "margin_sd": ("x", 1.03, 9, 20), "total_sd": ("x", 1.03, 12, 28)},
    "nfl": {"shrink_games": ("x", 1.25, 2, 30), "carry": ("+", 0.1, 0, 0.8), "home_advantage": ("+", 0.25, 0, 5),
            "margin_sd": ("x", 1.03, 8, 18), "total_sd": ("x", 1.03, 9, 20)},
    "nhl": {"shrink_games": ("x", 1.25, 10, 150), "carry": ("+", 0.1, 0, 0.8), "home_advantage": ("+", 0.1, -0.2, 0.6),
            "back_to_back": ("+", 0.1, 0, 1), "late_tie": ("+", 0.03, 0, 0.4), "empty_net_one": ("+", 0.03, 0, 0.4),
            "empty_net_two": ("+", 0.05, 0, 0.7), "late_goals": ("+", 0.03, 0, 0.5)},
}


@dataclass(frozen=True)
class Case:
    season: int
    home: TeamForm
    away: TeamForm
    league: float
    home_score: int
    away_score: int


def cases(sport: str, seasons: dict[int, list[dict]]) -> list[Case]:
    """Cada partido con lo que se sabia ANTES de jugarlo. La temporada mas vieja solo da contexto."""
    out: list[Case] = []
    prior: dict[str, tuple[float, float]] = {}
    for n, season in enumerate(sorted(seasons)):
        acc: dict[str, list] = defaultdict(lambda: [0, 0, 0, ""])
        games = [g for g in seasons[season] if g["type"] == 2 and g["done"]]
        for day in sorted({g["date"] for g in games}):
            today = [g for g in games if g["date"] == day]
            yesterday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
            played = sum(r[0] for r in acc.values())
            league = sum(r[1] for r in acc.values()) / played if played else 0.0
            for g in today if n else ():
                h, a = acc[g["home"]], acc[g["away"]]
                if min(h[0], a[0]) >= MIN_GAMES[sport]:
                    form = [TeamForm(t, r[0], r[1], r[2], r[3] == yesterday, *prior.get(t, (1.0, 1.0)))
                            for t, r in ((g["home"], h), (g["away"], a))]
                    out.append(Case(season, *form, league, g["hs"], g["as"]))
            for g in today:
                for t, f, c in ((g["home"], g["hs"], g["as"]), (g["away"], g["as"], g["hs"])):
                    r = acc[t]
                    acc[t] = [r[0] + 1, r[1] + f, r[2] + c, day]
        prior = season_ratios(acc)
    return out


def losses(sport: str, data: list[Case], c: SportCalibration) -> list[float]:
    """Sorpresa ante el marcador real (menos es mejor). Castiga fallar y tambien exagerar."""
    out = []
    for x in data:
        p = project(sport, x.home, x.away, x.league, absences={x.home.name: [], x.away.name: []}, calibration=c)
        if sport == "nhl":
            out.append(-math.log(max(nhl_final_scores.__wrapped__(p.home_score, p.away_score, c)
                                     .get((x.home_score, x.away_score), 0.0), 1e-6)))
        else:
            m = (x.home_score - x.away_score - p.margin) / c.margin_sd
            t = (x.home_score + x.away_score - p.total) / c.total_sd
            out.append((m * m + t * t) / 2 + math.log(c.margin_sd * c.total_sd))
    return out


def neighbours(sport: str, c: SportCalibration):
    for name, (kind, step, low, high) in STEPS[sport].items():
        now = getattr(c, name)
        for new in ((now * step, now / step) if kind == "x" else (now + step, now - step)):
            new = round(min(high, max(low, new)), 4)
            if new != now:
                yield name, now, new, replace(c, **{name: new})


def judge(data: list[Case], before: list[float], after: list[float], seed: int = 7) -> dict:
    diff = [b - a for a, b in zip(before, after)]
    rng = random.Random(seed)
    wins = sum(sum(rng.choices(diff, k=len(diff))) < 0 for _ in range(RESAMPLES)) / RESAMPLES
    by_season = {s: mean(d for d, x in zip(diff, data) if x.season == s) for s in sorted({x.season for x in data})}
    current = max(by_season)
    good = sum(v < 0 for v in by_season.values())
    return {"confianza": wins, "cambio": mean(diff), "temporadas": {str(s): round(v, 5) for s, v in by_season.items()},
            "pasa": wins >= CONFIDENCE and good * 2 > len(by_season) and by_season[current] <= 0}


def improve(sport: str, data: list[Case], c: SportCalibration) -> tuple[SportCalibration, list[dict]]:
    before, trials = losses(sport, data, c), []
    for name, now, new, candidate in neighbours(sport, c):
        after = losses(sport, data, candidate)
        verdict = (judge(data, before, after) if mean(after) < mean(before)
                   else {"confianza": 0.0, "cambio": mean(after) - mean(before), "temporadas": {}, "pasa": False})
        trials.append({"deporte": sport, "parametro": name, "de": now, "a": new, **verdict, "_c": candidate})
    best = min((t for t in trials if t["pasa"]), key=lambda t: t["cambio"], default=None)
    for t in trials:
        candidate = t.pop("_c")
        t["cambio"] = round(t["cambio"], 5)
        t["entra"] = t is best
        if t is best:
            c = candidate
    return c, trials


def watch(graded: list[dict]) -> list[dict]:
    """Vigila los pronosticos ya publicados: ¿aciertan lo que dijeron?"""
    out = []
    for sport in ("nhl", "nba", "nfl"):
        rows = [r["nota"] for r in graded if r["sport"] == sport and r.get("nota") and r["nota"]["acerto"] is not None]
        if not rows:
            continue
        expected, hits = sum(r["prob"] for r in rows), sum(r["acerto"] for r in rows)
        sd = math.sqrt(sum(r["prob"] * (1 - r["prob"]) for r in rows))
        z = (hits - expected) / sd if sd else 0.0
        out.append({"deporte": sport, "partidos": len(rows), "esperados": round(expected, 1), "aciertos": hits,
                    "error_total": round(mean(r["error_total"] for r in rows), 2),
                    "alerta": len(rows) >= 40 and abs(z) > 2.5})
    return out


def run(current: Path | None, seasons_for, graded: list[dict], today: date) -> tuple[dict, dict]:
    old = json.loads((current or Path(__file__).with_name("calibration.json")).read_text(encoding="utf-8"))
    calibration, trials, notes = load_calibration(current), [], []
    for sport, c in list(calibration.items()):
        try:
            data = cases(sport, seasons_for(sport))
            if len(data) < MIN_CASES:
                raise ValueError(f"solo {len(data)} partidos")
        except Exception as e:  # una fuente caida no cambia nada: se conserva lo que hay
            notes.append(f"{sport}: no se probo ({type(e).__name__} {e})"[:160])
            continue
        calibration[sport], done = improve(sport, data, c)
        trials += [t | {"partidos": len(data)} for t in done]
    accepted = [t | {"fecha": today.isoformat()} for t in trials if t["entra"]]
    new = {"version": old["version"] + bool(accepted), "actualizado": today.isoformat() if accepted else old["actualizado"],
           "revisado": today.isoformat(),
           "deportes": {s: {k: v for k, v in asdict(c).items() if v or k in old["deportes"][s]}
                        for s, c in calibration.items()},
           "historial": (old["historial"] + accepted)[-200:]}
    return new, {"fecha": today.isoformat(), "version": new["version"], "pruebas": trials, "avisos": notes,
                 "vigilancia": watch(graded)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--actual", type=Path, help="calibracion vigente; sin ella se usa la del paquete")
    ap.add_argument("--panel", type=Path, help="panel.json con los pronosticos calificados")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--reporte", type=Path, required=True)
    a = ap.parse_args()
    today = datetime.now(LOCAL).date()
    graded = json.loads(a.panel.read_text())["historial"] if a.panel and a.panel.exists() else []
    first = today.year if today.month >= 9 else today.year - 1

    def seasons_for(sport: str) -> dict[int, list[dict]]:
        # Las temporadas pasadas se piden como si hoy fuera su 30 de abril.
        return {y: season_games(sport, today if y == first else date(y + 1, 4, 30))
                for y in range(first - SEASONS, first + 1)}

    new, report = run(a.actual if a.actual and a.actual.exists() else None, seasons_for, graded, today)
    a.out.write_text(json.dumps(new, ensure_ascii=False, indent=1))
    a.reporte.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    for t in report["pruebas"]:
        if t["entra"] or t["confianza"] >= 0.8:
            print("ENTRA " if t["entra"] else "fuera ", t["deporte"], t["parametro"], t["de"], "->", t["a"],
                  f"confianza {t['confianza']:.1%}", t["temporadas"])
    print(len(report["pruebas"]), "pruebas;", sum(t["entra"] for t in report["pruebas"]), "cambios; version", new["version"])
    print(*report["avisos"], *report["vigilancia"], sep="\n")


if __name__ == "__main__":
    main()
