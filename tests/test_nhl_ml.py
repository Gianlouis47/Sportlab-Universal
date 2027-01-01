from datetime import date, timedelta

import pytest

from sportlab.daily import build, nhl_chances, nhl_total
from sportlab.ingest.injuries import InjuryReport
from sportlab.models import nhl_ml as m
from sportlab.projection import TeamForm, nhl_skater_absence, project

INICIO = date(2026, 10, 1)


def caja(n, season=2026, marcador=(4, 2), sin=()):
    """H gana siempre; su jugador 1 hace los goles."""
    patin = lambda base, goles: [(base + j, "F" if j < 12 else "D", 1200 if j == 0 else 900, goles if j == 0 else 0, 0,
                                  5 if j == 0 else 1, 1 if goles else -1) for j in range(18) if base + j not in sin]
    return m.Box(season, INICIO + timedelta(days=2 * n), "H", "A", *marcador, {"H": patin(1, 2), "A": patin(101, 0)},
                 {"H": [(50, 28, marcador[1], True)], "A": [(150, 30, marcador[0], True)]})


def temporada(n=14, **k):
    return [caja(i, **k) for i in range(n)]


def test_cada_fila_usa_solo_lo_anterior():
    a = temporada(12)
    b = a[:-1] + [caja(11, marcador=(0, 9))]
    x, y = m.history(a)[0], m.history(b)[0]
    assert len(x) == 2 and x[-1]["x"] == pytest.approx(y[-1]["x"]) and x[-1]["won"] != y[-1]["won"]


def test_sin_la_figura_el_equipo_vale_menos_y_el_dudoso_queda_en_medio():
    _, r = m.history(temporada())
    completo, duda, fuera = (r.strength("H", r.lineup["H"], {1: p})[0] for p in (1.0, 0.5, 0.0))
    assert completo > duda > fuera


def test_solo_cuenta_como_baja_el_habitual_reciente():
    _, r = m.history(temporada())
    vestidos = {p[0] for p in r.lineup["H"]}
    assert r.missing("H", vestidos) == [] and [x.player for x in r.missing("H", vestidos - {1})] == ["1"]
    r.form["H"][0] += m.RECENT_GAMES + 1
    assert r.missing("H", vestidos - {1}) == []


def pronostico():
    h, a = (TeamForm(t, 14, 45, 40, False) for t in "HA")
    return project("nhl", h, a, 3.0, absences={"H": [nhl_skater_absence("x", 14, 12, 10, 14)], "A": []})


def test_cambiar_el_ganador_no_toca_el_total():
    p = pronostico()
    q = m.with_win(p, 0.62)
    assert q.covers("H", 0) == pytest.approx(0.62, abs=0.002) and q.total == pytest.approx(p.total)


def test_la_baja_mueve_al_ganador_pero_no_baja_el_total():
    h, a = (TeamForm(t, 14, 45, 40, False) for t in "HA")
    completo = project("nhl", h, a, 3.0, absences={"H": [], "A": []})
    p = pronostico()
    q = nhl_total(p, completo)
    assert q.total == pytest.approx(completo.total) and p.total < completo.total
    assert q.margin == pytest.approx(p.margin) and p.margin < completo.margin


def test_no_se_usa_una_alineacion_vieja():
    boxes = temporada(season=2025) + [caja(i, marcador=(1, 3), season=2025) for i in range(14, 20)]
    nuevo = m.Lineups(boxes + [caja(200 + i) for i in range(12)], 2026)
    p, sanos = pronostico(), ({}, {})
    assert nuevo.adjust(p, ("H", "A"), (12, 12), sanos) is not None
    assert nuevo.adjust(p, ("H", "A"), (13, 12), sanos) is None


def test_el_parte_se_cruza_por_nombre_equipo_y_posicion():
    ids = {("eliaspettersson", "VAN", False): 7, ("eliaspettersson", "VAN", True): 8}
    parte = [InjuryReport("Elias Pettersson", "VAN", "D", "Out")]
    assert nhl_chances("VAN", parte, ({}, {}, {}, ids), "2026-12-28") == {8: 0}
    assert nhl_chances("VAN", parte, None, "2026-12-28") == {}


def test_entra_al_pronostico_y_queda_marcado():
    base = dict(sport="nhl", type=2, time="20:00", home="H", away="A", home_name="H", away_name="A", mkt_handicap=None, mkt_total=None)
    juegos = [dict(base, id=f"nhl-{d}", date=f"2026-11-{d:02d}", state="post", done=True, hs=3, **{"as": 2}) for d in range(1, 13)]
    juegos.append(dict(base, id="nhl-99", date="2026-11-20", state="pre", done=False, hs=0, **{"as": 0}))

    class Fijo:
        def adjust(self, p, teams, games, chances):
            assert teams == ("H", "A") and games == (12, 12)
            return m.with_win(p, 0.3)
    con = build("nhl", juegos, [], ({}, {}, {}, {}), date(2026, 11, 20), {}, learned=Fijo())[0]
    sin = build("nhl", juegos, [], ({}, {}, {}, {}), date(2026, 11, 20), {})[0]
    assert con["aprendido"] and "aprendido" not in sin and con["proy"]["gana_local"] == pytest.approx(0.3, abs=0.01)
    assert con["proy"]["total"] == sin["proy"]["total"]


def test_la_caja_oficial_se_guarda_sin_los_que_no_jugaron():
    j = lambda i, toi: {"playerId": i, "toi": toi, "goals": 1, "assists": 0, "sog": 2, "plusMinus": 1, "blockedShots": 3, "name": {"default": "J. Uno"}}
    lado = {"forwards": [j(1, "17:20"), j(2, "00:00")], "defense": [j(3, "20:00")],
            "goalies": [{"playerId": 9, "toi": "60:00", "shotsAgainst": 30, "goalsAgainst": 2, "starter": True, "name": {"default": "P. Dos"}},
                        {"playerId": 8, "toi": "00:00"}]}
    b = m.expand(2026, m.compact({"id": 1, "gameDate": "2026-12-31", "homeTeam": {"abbrev": "OTT", "score": 6},
                                  "awayTeam": {"abbrev": "PIT", "score": 3}, "playerByGameStats": {"homeTeam": lado, "awayTeam": lado}}))
    assert [p[0] for p in b.skaters["OTT"]] == [1, 3] and b.skaters["OTT"][0][2] == 1040 and b.goalies["PIT"] == [(9, 30, 2, True, "P. Dos")]
    assert b.skaters["OTT"][0][7:] == (3, "J. Uno")


def test_cuenta_los_juegos_de_septiembre_y_no_la_pretemporada(monkeypatch):
    juegos = [dict(id=2026010001, gameType=1, gameState="OFF"), dict(id=2026020001, gameType=2, gameState="OFF"),
              dict(id=2026020002, gameType=2, gameState="FUT")]
    semana = lambda ruta: {"gameWeek": [{"games": juegos if ruta == "schedule/2026-09-29" else []}]}
    monkeypatch.setattr(m, "fetch", semana)
    assert m.finished(2026, date(2026, 10, 5)) == [2026020001]
