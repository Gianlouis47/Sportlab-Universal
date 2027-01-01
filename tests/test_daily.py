from datetime import date
from sportlab.daily import build, forms, grade, key, miss_probability
from sportlab.ingest.injuries import InjuryReport


def g(i, d, h, a, hs=3, as_=2, done=True, **k):
    return {"id": i, "sport": "nhl", "type": 2, "date": d, "time": "20:00", "state": "post" if done else "pre",
            "done": done, "home": h, "away": a, "home_name": h, "away_name": a, "hs": hs, "as": as_,
            "mkt_handicap": None, "mkt_total": None} | k


PASADO = [g(f"p{i}", f"2026-12-{i:02d}", "A", "B") for i in range(1, 13)]
HOY = g("x", "2026-12-28", "A", "B", 0, 0, False)


def test_la_forma_no_mira_el_futuro():
    f, _ = forms(PASADO + [g("z", "2026-12-28", "A", "B", 99, 0)], "2026-12-28")
    assert f["A"].games == 12 and f["A"].scored == 36


def test_sin_bajas_leidas_no_se_proyecta():
    r = build("nhl", PASADO + [HOY], None, None, date(2026, 12, 28), {})[0]
    assert "proy" not in r and "no se pudieron leer las bajas" in r["avisos"][0]


def test_partido_empezado_conserva_el_pronostico_y_no_inventa_uno():
    vivo = HOY | {"state": "in", "hs": 5}
    assert "proy" not in build("nhl", PASADO + [vivo], [], None, date(2026, 12, 28), {})[0]
    viejo = {"x": {"proy": {"total": 6.1}}}
    assert build("nhl", PASADO + [vivo], [], None, date(2026, 12, 28), viejo)[0]["proy"] == {"total": 6.1}


def test_mañana_sabe_quien_juega_hoy():
    m = g("y", "2026-12-29", "C", "A", done=False)
    f, _ = forms(PASADO + [HOY, m], "2026-12-29")
    assert f["A"].back_to_back


def test_baja_sin_valor_queda_a_la_vista():
    r = build("nhl", PASADO + [HOY], [InjuryReport("Uno", "A", "C", "Out")], None, date(2026, 12, 28), {})[0]
    assert r["bajas"]["A"][0]["descontada"] is False and "hay bajas sin descontar" in r["avisos"]


def test_regreso_previsto_y_nombres():
    r = InjuryReport("X", "A", "C", "Out", return_date=date(2026, 12, 28))
    assert miss_probability(r, "2026-12-28") == 0.5 and miss_probability(r, "2026-12-27") == 1.0
    assert key("Jimmy Butler III") == key("Jimmy Butler") and key("Dončić") == "doncic"


def test_calificar():
    r = {"hs": 2, "as": 4, "proy": {"gana_local": 0.4, "total": 5.5}}
    grade(r)
    assert r["nota"] == {"prob": 0.6, "acerto": True, "error_total": 0.5}


def test_homonimos_se_separan_por_posicion():
    from sportlab.daily import impacts
    from sportlab.projection import TeamForm
    sk = {("eliaspettersson", "VAN", False): (27, 7, 18), ("eliaspettersson", "VAN", True): (30, 1, 4)}
    f = TeamForm("VAN", 38, 103, 167)
    centro = impacts("nhl", f, [InjuryReport("Elias Pettersson", "VAN", "C", "Out")], (sk, {}, {}), "2026-12-28")[0]
    defensa = impacts("nhl", f, [InjuryReport("Elias Pettersson", "VAN", "D", "Out")], (sk, {}, {}), "2026-12-28")[0]
    assert centro[0].scored < defensa[0].scored < 0


def test_signo_del_handicap_sale_del_favorito():
    from sportlab.daily import home_handicap
    assert home_handicap({"spread": -9.5, "homeTeamOdds": {"favorite": True}}) == -9.5
    assert home_handicap({"spread": -9.5, "homeTeamOdds": {"favorite": False}}) == 9.5
    assert home_handicap({}) is None


def test_lineas_y_pagina():
    from sportlab.daily import render
    r = build("nhl", PASADO + [HOY], [], ({}, {}, {}), date(2026, 12, 28), {})[0]
    for _, mas, menos in r["proy"]["totales"]:
        assert abs(mas + menos - 1) < 1e-3
    assert "\\u003c/script" in render({"x": "</script>"}, "a __DATOS__ b")


def test_portero_abridor_mueve_al_rival_y_no_se_cuenta_doble():
    go = {"A": [("bueno", 900, 70), ("malo", 900, 120)], "B": [("x", 900, 94)]}
    def rival(portero, bajas=()):
        juego = HOY | {"goalies": [portero, "X"]}
        return build("nhl", PASADO + [juego], list(bajas), ({}, go, {}), date(2026, 12, 28), {})[0]
    assert rival("Bueno")["proy"]["visita"] < rival("Malo")["proy"]["visita"]
    baja = InjuryReport("Malo", "A", "G", "Out")
    assert rival("Bueno", [baja])["proy"]["visita"] == rival("Bueno")["proy"]["visita"]
    assert "portero abridor sin definir" in rival(None)["avisos"]


def test_juego_de_estrellas_sin_equipo_se_salta():
    from sportlab.daily import parse_events
    lado = lambda s, t: {"homeAway": s, "team": t, "score": "1"}
    e = lambda h: {"id": "1", "date": "2026-02-15T22:00Z", "season": {"type": 2}, "status": {"type": {"state": "post"}},
                   "competitions": [{"competitors": [lado("home", h), lado("away", {"abbreviation": "BOS"})]}]}
    assert parse_events({"events": [e({"id": "9"})]}, "nba") == []
    assert len(parse_events({"events": [e({"abbreviation": "NY"})]}, "nba")) == 1


def test_un_partido_de_hoy_no_se_cuenta_dos_veces(tmp_path, monkeypatch):
    import json
    import sportlab.daily as d
    fin = HOY | {"state": "post", "done": True, "hs": 4, "as": 3}
    monkeypatch.setattr(d, "season_games", lambda sport, today: PASADO + [fin] if sport == "nhl" else [])
    monkeypatch.setattr(d, "fetch", lambda sport: [])
    monkeypatch.setattr(d, "nhl_values", lambda season, teams: ({}, {}, {}, {}))
    monkeypatch.setattr(d, "learned_nhl", lambda today: None)
    out = tmp_path / "panel.json"
    row = {"id": "x", "sport": "nhl", "date": "2026-12-28", "proy": {"gana_local": 0.6, "total": 6.0}}
    out.write_text(json.dumps({"partidos": [row]}))
    for _ in range(2):
        r = d.run(out, date(2026, 12, 28))
        assert r["historial"] == [] and r["partidos"][0]["nota"]["acerto"] is True
    assert [x["id"] for x in d.run(out, date(2026, 12, 29))["historial"]] == ["x"]


def test_las_lineas_de_jugadores_se_conservan_al_empezar():
    lineas = {"x": {"leido": "2026-12-28T12:00-04:00", "mercados": []}}
    antes = build("nhl", PASADO + [HOY], [], None, date(2026, 12, 28), {}, players=lineas)[0]
    assert antes["jugadores"] == lineas["x"]
    vivo = HOY | {"state": "in"}
    assert build("nhl", PASADO + [vivo], [], None, date(2026, 12, 28), {"x": antes})[0]["jugadores"] == lineas["x"]
