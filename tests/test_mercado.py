from datetime import date

import pytest

from sportlab import mercado
from sportlab.daily import build, house_odds
from sportlab.projection import CALIBRATION, TeamForm, nhl_final_scores, project


def p(sport, home=(30, 100, 80), away=(30, 80, 100), league=3.0):
    h, a = TeamForm("H", *home), TeamForm("A", *away)
    return project(sport, h, a, league, absences={"H": [], "A": []})


NBA = {"handicap": -6.5, "total": 230.5}
NHL = {"total": 6.5, "gana_local": -150, "gana_visita": 130, "mas": -110, "menos": -110}


@pytest.mark.parametrize("texto,valor", [("+124", 124), ("-148", -148), ("EVEN", 100), (None, None), ("OFF", None), ("0", None)])
def test_lee_el_precio_o_lo_deja_vacio(texto, valor):
    assert mercado.american(texto) == valor


def test_nba_toma_el_marcador_del_handicap_y_el_total():
    q = p("nba", (30, 3300, 3300), (30, 3300, 3300), 110.0)
    assert mercado.house_scores(q, NBA) == (118.5, 112.0)
    b = mercado.blend(q, NBA)
    assert b.margin == pytest.approx(0.9 * 6.5 + 0.1 * q.margin) and b.total == pytest.approx(0.9 * 230.5 + 0.1 * q.total)


def test_nfl_tambien_se_mezcla_con_la_casa():
    q = p("nfl", (10, 200, 200), (10, 200, 200), 20.0)
    b = mercado.blend(q, {"handicap": -10.5, "total": 47.5})
    assert b.margin == pytest.approx(0.9 * 10.5 + 0.1 * q.margin) and b.total == pytest.approx(0.9 * 47.5 + 0.1 * q.total)


def test_nhl_reproduce_los_precios_de_la_casa():
    c = CALIBRATION["nhl"]
    h, a = mercado.nhl_house_scores(mercado.fair(-150, 130), 6.5, 0.5, c)
    final = nhl_final_scores(h, a, c)
    assert sum(x for (i, j), x in final.items() if i > j) == pytest.approx(mercado.fair(-150, 130), abs=0.004)
    assert sum(x for (i, j), x in final.items() if i + j > 6.5) == pytest.approx(0.5, abs=0.004)


def test_nhl_con_linea_entera_no_cuenta_el_empate():
    c = CALIBRATION["nhl"]
    h, a = mercado.nhl_house_scores(0.5, 6.0, 0.5, c)
    final = nhl_final_scores(h, a, c)
    mas, menos = (sum(x for (i, j), x in final.items() if s * (i + j - 6) > 0) for s in (1, -1))
    assert mas == pytest.approx(menos, abs=0.006)


@pytest.mark.parametrize("sport,odds", [("nhl", None), ("nhl", {"total": 6.5}), ("nhl", NHL | {"gana_local": None}),
                                        ("nba", {"total": 230.5, "handicap": None}), ("nfl", {"total": 47.5})])
def test_sin_linea_completa_queda_el_modelo(sport, odds):
    q = p(sport)
    assert mercado.blend(q, odds) is q


def test_lee_los_precios_de_espn():
    o = {"overUnder": 5.5, "spread": -1.5, "homeTeamOdds": {"favorite": True},
         "moneyline": {"home": {"close": {"odds": "-148"}}, "away": {"close": {"odds": "+124"}}},
         "total": {"over": {"close": {"line": "o5.5", "odds": "-125"}}, "under": {"close": {"odds": "+105"}}}}
    assert house_odds(o) == {"handicap": -1.5, "total": 5.5, "gana_local": -148, "gana_visita": 124, "mas": -125, "menos": 105}
    assert set(house_odds({}).values()) == {None}


def juego(i, d, done, **k):
    return {"id": i, "sport": "nhl", "type": 2, "date": d, "time": "20:00", "state": "post" if done else "pre", "done": done,
            "home": "A", "away": "B", "home_name": "A", "away_name": "B", "hs": 3 * done, "as": 2 * done,
            "mkt_handicap": None, "mkt_total": 6.5} | k


def test_el_tablero_guarda_la_mezcla_y_el_modelo_solo():
    pasado = [juego(f"p{i}", f"2026-12-{i:02d}", True) for i in range(1, 13)]
    con, sin = (build("nhl", [*pasado, juego("x", "2026-12-28", False, **k)], [], None, date(2026, 12, 28), {})[0]
                for k in ({"odds": NHL}, {}))
    assert con["proy"]["total"] > con["modelo_solo"]["local"] + con["modelo_solo"]["visita"]
    assert not any("casa" in x for x in con["avisos"])
    assert "sin línea de la casa: es el modelo solo" in sin["avisos"]
    assert sin["proy"]["local"] == sin["modelo_solo"]["local"]
