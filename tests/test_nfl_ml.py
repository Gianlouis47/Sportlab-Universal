from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from sportlab.daily import build
from sportlab.models import nfl_ml as m

JUEGO = dict(attempts=30, carries=25, sacks_suffered=2, passing_epa=3.2, rushing_epa=-1, passing_yards=240, rushing_yards=100,
             completions=20, passing_interceptions=1, passing_first_downs=11, rushing_first_downs=6, fumbles_lost_total=0,
             passing_cpoe=float("nan"), penalty_yards=40)


def calendario(n=6, por_jugar=1):
    filas = []
    for w in range(1, n + 1):
        fin = w <= n - por_jugar
        filas.append(dict(game_id=f"2026_{w:02d}_B_A", season=2026, week=w, gameday=f"2026-10-{w:02d}", gametime="13:00",
                          home_team="A", away_team="B", home_score=30 if fin else np.nan, away_score=10 if fin else np.nan,
                          location="Home", home_qb_id="q1", away_qb_id="q2", home_rest=7, away_rest=7, div_game=0))
    return pd.DataFrame(filas)


def test_las_tasas_son_por_jugada():
    s = m.game_stats(JUEGO, 24)
    assert s[0] == 24 and s[1] == pytest.approx(0.1) and s[6] == pytest.approx(2 / 32) and s[12] == 0
    doble = {k: 2 * v for k, v in JUEGO.items()}
    assert m.game_stats(doble, 24)[1:8] == pytest.approx(s[1:8])


def test_cada_fila_usa_solo_lo_anterior():
    stats = {(2026, w, t): JUEGO for w in range(1, 7) for t in "AB"}
    completa = m.table(calendario(), stats, {}, {})
    cambiada = calendario()
    cambiada.loc[4, ["home_score", "away_score"]] = 0, 60
    otra = m.table(cambiada, stats, {}, {})
    x = [c for c in completa if c.startswith("x_")]
    assert completa.loc[:4, x].equals(otra.loc[:4, x]) and completa.loc[5, "x_elo"] > otra.loc[5, "x_elo"]
    assert completa.loc[0, "x_elo"] == 45 and np.isnan(completa.loc[5, "margin"])


def test_el_parte_pesa_por_posicion_y_se_sabe_si_falta():
    parte = m.injury_weights(pd.DataFrame([("A", "T", "Out"), ("A", "G", "Questionable"), ("B", "QB", None)],
                                          columns=["team", "position", "report_status"]).assign(season=2026, week=6))
    fila = m.table(calendario(), {}, {}, parte).iloc[5]
    assert fila["x_out_OL"] == pytest.approx(1.3) and fila["x_out_QB"] == 0 and fila["injuries"]
    assert np.isnan(m.table(calendario(), {}, {}, {}).iloc[5]["x_out_OL"])


def test_el_tablero_usa_el_modelo_aprendido_y_si_falta_el_de_puntos():
    base = dict(sport="nfl", type=2, time="20:15", home="H", away="A", home_name="H", away_name="A", mkt_handicap=None, mkt_total=None)
    juegos = [dict(base, id=f"nfl-{d}", date=f"2026-12-{d:02d}", state="post", done=True, hs=24, **{"as": 20}) for d in range(1, 8)]
    juegos.append(dict(base, id="nfl-hoy", date="2026-12-31", state="pre", done=False, hs=0, **{"as": 0}))
    clave = (date(2026, 12, 31), "A", "H")
    fila = build("nfl", juegos, [], None, date(2026, 12, 31), {}, learned={clave: m.Forecast(7.0, 41.0, True)})[0]
    assert (fila["proy"]["local"], fila["proy"]["visita"], fila["aprendido"]) == (24.0, 17.0, True)
    assert "aprendido" not in build("nfl", juegos, [], None, date(2026, 12, 31), {})[0]
