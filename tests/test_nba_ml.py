from datetime import date

import numpy as np
import pandas as pd
import pytest

from sportlab.daily import build, key
from sportlab.models import nba_ml as m


def cajas(n=12, lesionado=None):
    filas = []
    for d in range(1, n + 1):
        for equipo, lado, base in (("H", "home", 100), ("A", "away", 200)):
            for j in range(9):
                fuera = lesionado == (d, base + j)
                filas.append(dict(
                    game_id=d, season=2027, season_type=2, game_date=f"2026-11-{d:02d}", athlete_id=base + j,
                    athlete_display_name=f"{equipo} {'abcdefghi'[j]}", team_id=base, team_abbreviation=equipo, home_away=lado,
                    team_score=110 if equipo == "H" else 100, opponent_team_score=100 if equipo == "H" else 110,
                    minutes=np.nan if fuera or j == 8 else 30.0, points=20 if j == 0 else 11, plus_minus="+5" if equipo == "H" else "-5",
                    field_goals_made=8 if j == 0 else 4, field_goals_attempted=15 if j == 0 else 9, free_throws_made=2,
                    free_throws_attempted=2, offensive_rebounds=1, defensive_rebounds=4, assists=3, steals=1, blocks=0,
                    turnovers=1, fouls=2, reason="KNEE" if fuera else "COACH'S DECISION"))
    return pd.DataFrame(filas)


def test_los_minutos_suman_240_y_nadie_pasa_de_40():
    x = m.share_minutes(np.array([38, 36, 34, 30, 20, 10, 5, 0.0]))
    assert x.sum() == pytest.approx(240, abs=0.5) and x.max() <= 40


def test_el_lesionado_que_espn_lista_no_estaba_disponible():
    juegos = list(m.games_of(cajas(1, lesionado=(1, 100))))
    assert 100 not in juegos[0][2]["H"][:, 0] and 108 in juegos[0][2]["H"][:, 0]


def test_cada_fila_usa_solo_lo_anterior():
    b = cajas()
    otra = b.copy()
    otra.loc[otra.game_id == 12, ["team_score", "opponent_team_score", "points"]] = 1
    x, y = m.history(b)[0], m.history(otra)[0]
    assert len(x) == 2 and x[m.FEATURES].equals(y[m.FEATURES]) and x.margin.iloc[1] != y.margin.iloc[1]


def test_perder_a_la_figura_baja_al_equipo_y_el_dudoso_queda_en_medio():
    _, r = m.history(cajas())
    ids = {key(n): i for n, i in zip(cajas().athlete_display_name, cajas().athlete_id)}
    g, rival = m.Game(13, date(2026, 11, 14), "H", "A"), m.available(r, "A", ids, None)
    f = {p: r.features(g, m.available(r, "H", ids, {key("H a"): p}), rival) for p in (1.0, 0.58, 0.0)}
    assert f[1.0]["points"] > f[0.58]["points"] > f[0.0]["points"] and f[0.0]["absent"] > f[0.58]["absent"] > f[1.0]["absent"]
    assert m.available(r, "H", ids, {"nadie": 0.5}) == m.available(r, "H", ids, None)


def test_cajas_viejas_no_proyectan(monkeypatch):
    monkeypatch.setattr(m, "read", lambda y, c: cajas() if y == c else cajas(0))
    with pytest.raises(LookupError):
        m.forecast(date(2026, 12, 30), [], {}, key)


def test_a_prueba_se_guarda_sin_tocar_el_pronostico():
    base = dict(sport="nba", type=2, time="20:00", home="H", away="A", home_name="H", away_name="A", mkt_handicap=None, mkt_total=None)
    juegos = [dict(base, id=f"nba-{d}", date=f"2026-11-{d:02d}", state="post", done=True, hs=110, **{"as": 100}) for d in range(1, 13)]
    juegos.append(dict(base, id="nba-99", date="2026-11-20", state="pre", done=False, hs=0, **{"as": 0}))
    con = build("nba", juegos, [], {}, date(2026, 11, 20), {}, trial={"nba-99": -6.0})[0]
    sin = build("nba", juegos, [], {}, date(2026, 11, 20), {})[0]
    assert con["proy"] == sin["proy"] and "a_prueba" not in sin
    assert con["a_prueba"]["margen"] == -6.0 and con["a_prueba"]["gana_local"] < 0.5 < con["proy"]["gana_local"]
