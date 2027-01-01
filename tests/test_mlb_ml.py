from datetime import date, timedelta

import numpy as np
import pytest

from sportlab.models import mlb_ml as m

INICIO = date(2026, 4, 1)


def caja(n, carreras=(6, 3), relevo=20):
    """H batea mejor que A; 1 y 101 son los primeros del orden; 50 y 150 abren; 60 y 160 relevan."""
    dia = INICIO + timedelta(days=n)
    batea = lambda base, valor: [(base + j, 100 * (j + 1), 4, valor, 1) for j in range(9)] + [(base + 20, 901, 1, 0.0, 1)]
    lanza = lambda base: [(base, 18, 24, 6, 2, 1, 5, 3, 95), (base + 10, 9, 12, 3, 1, 0, 2, 0, relevo)]
    return m.Box(dia, f"{dia}T23:05:00Z", 7, True, 75.0, 9, "H", "A", dict(zip("HA", carreras)),
                 {"H": batea(1, 2.0), "A": batea(101, 0.8)}, {"H": lanza(50), "A": lanza(150)})


def juego(r, dia=None, **cambios):
    base = dict(day=dia or INICIO + timedelta(days=14), start="", venue=7, night=True, temperature=75.0, umpire=9, home="H", away="A",
                starters={"H": 50, "A": 150}, lineups={})
    return m.Game(**base | cambios)


def test_cada_fila_usa_solo_lo_anterior():
    a = [caja(i) for i in range(12)]
    x, y = m.history(a)[0], m.history(a[:-1] + [caja(11, (0, 15))])[0]
    assert len(x) == 2 and x[-1]["win"] == y[-1]["win"] and x[-1]["runs"] == y[-1]["runs"] and x[-1]["won"] != y[-1]["won"]


def test_los_suplentes_no_entran_en_la_alineacion():
    _, r = m.history([caja(i) for i in range(12)])
    assert r.lineup["H"] == list(range(1, 10))


def test_sin_alineacion_publicada_usa_la_anterior_y_con_ella_la_real():
    _, r = m.history([caja(i) for i in range(12)])
    anterior = r.features(juego(r))[0]
    assert r.features(juego(r, lineups={"H": [1, 2]}))[0] == anterior
    flojos = r.features(juego(r, lineups={"H": list(range(101, 110))}))[0]
    assert flojos[m.WIN.index("bats")] < anterior[m.WIN.index("bats")]


def test_el_bullpen_cansado_se_nota_y_descansa_con_los_dias():
    _, r = m.history([caja(i, relevo=45) for i in range(12)])
    ultimo = INICIO + timedelta(days=11)
    assert r.bullpen("H", ultimo + timedelta(days=1))[2] > 0 == r.bullpen("H", ultimo + timedelta(days=5))[2]


def test_un_jugador_sin_historial_vale_la_media():
    r = m.Ratings()
    assert r.batter(999, INICIO) == pytest.approx((0.318, 0.223)) and r.pitcher(999, INICIO)[1] == pytest.approx(0.118)


def test_valor_del_turno():
    assert m.plate(dict(plateAppearances=5, hits=3, doubles=1, triples=0, homeRuns=1, baseOnBalls=1, hitByPitch=0, strikeOuts=1)) == (5, 4.85, 1)


def test_lee_la_caja_y_el_entorno():
    jugador = lambda orden, **s: {"battingOrder": orden, "stats": {"batting": dict.fromkeys(
        ("plateAppearances", "hits", "doubles", "triples", "homeRuns", "baseOnBalls", "hitByPitch", "strikeOuts"), 0) | s, "pitching": {}}}
    lanzador = {"stats": {"batting": {}, "pitching": dict(outs=18, battersFaced=24, strikeOuts=6, baseOnBalls=2, hitByPitch=1, homeRuns=1,
                                                         hits=5, runs=3, numberOfPitches=95)}}
    lado = lambda t, c: {"team": {"abbreviation": t}, "teamStats": {"batting": {"runs": c}}, "batters": [1, 2], "pitchers": [2],
                         "players": {"ID1": jugador("100", plateAppearances=4, hits=1), "ID2": lanzador}}
    donde = m.setting({"officialDate": "2026-09-10", "gameDate": "2026-09-10T23:05:00Z", "venue": {"id": 7}, "dayNight": "night",
                       "weather": {"temp": "83"}, "officials": [{"officialType": "Home Plate", "official": {"id": 4}}]})
    b = m.expand([donde, *m.compact({"teams": {"home": lado("ATL", 5), "away": lado("TB", 2)}})])
    assert b.runs == {"ATL": 5, "TB": 2} and b.batters["ATL"] == [(1, 100, 4, 0.88, 0)] and b.temperature == 83 and b.umpire == 4
    assert b.pitchers["TB"] == [(2, 18, 24, 6, 3, 1, 4, 3, 95)]


def test_fuera_de_temporada_no_proyecta(monkeypatch):
    monkeypatch.setattr(m, "read", lambda season, before: [caja(i) for i in range(12)] if season == 2026 else [])
    assert m.forecast(date(2026, 12, 1)) == [] and m.forecast(date(2027, 1, 5)) == []


def test_el_favorito_y_el_total_salen_de_lo_aprendido(monkeypatch):
    from dataclasses import replace
    rng = np.random.default_rng(1)
    viejas = [replace(caja(i, (6, 3) if rng.random() < .8 else (2, 4)), day=date(2025, 4, 1) + timedelta(days=i)) for i in range(40)]
    monkeypatch.setattr(m, "read", lambda season, before: {2025: viejas, 2026: [caja(i) for i in range(13)]}.get(season, []))
    monkeypatch.setattr(m, "upcoming", lambda day: [juego(None), juego(None, starters={"H": 50})])
    f, = m.forecast(INICIO + timedelta(days=14))
    assert f.home_win > 0.6 and 6 < f.total < 10 and not f.lineups
