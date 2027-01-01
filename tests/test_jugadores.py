from urllib.error import HTTPError

import numpy as np
import pytest

from sportlab.daily import key, without_absent
from sportlab.ingest.injuries import InjuryReport, describe
from sportlab.jugadores import Players, load, parse_props, parse_roster, project
from sportlab.models import jugadores_ml as m


def fila(mercado, jugador, linea, precio):
    return {"type": {"name": mercado}, "athlete": {"$ref": f"http://x/athletes/{jugador}?lang=en"},
            "current": {"target": {"value": linea}} if linea is not None else {},
            **({"odds": {"american": {"value": precio}}} if precio else {})}


def historial(partidos=12, puntos=20.0, minutos=30.0):
    """El jugador 1 (ORL) siempre hace lo mismo; DET permite el doble que los demas."""
    f = m.Form(m.SPORTS["nba"])
    for i in range(partidos):
        for quien, equipo, rival, doble in (("1", "ORL", "MIA", 1), ("9", "MIA", "ORL", 1), ("8", "BOS", "DET", 2)):
            f.update(m.Row(2027, f"2026-12-{i + 1:02d}", quien, "G", equipo, rival, minutos,
                           np.array([puntos * doble, 5, 5, 2, 1, 1.0])))
    f.since = "2026-12-01"
    return f


def test_primera_fila_es_el_mas():
    items = [fila("Total Points", 1, 9.5, "-115"), fila("Total Points", 1, 9.5, "-105"),
             fila("Total Points", 2, 21.5, "+100"), fila("Total Points", 2, 21.5, "-130")]
    assert parse_props(items, "nba") == {"1": {"Puntos": [9.5, -115, -105]}, "2": {"Puntos": [21.5, 100, -130]}}


def test_la_escalera_corrige_el_orden():
    items = [fila("Total Assists", 1, 3.5, "-160"), fila("Total Assists", 1, 3.5, "+122"),
             fila("Assists Milestones", 1, 4.0, "+122")]
    assert parse_props(items, "nba") == {"1": {"Asistencias": [3.5, 122, -160]}}


def test_lineas_distintas_o_precios_que_no_cuadran_se_descartan():
    assert parse_props([fila("Total Points", 1, 9.5, "-115"), fila("Total Points", 1, 8.5, "-105")], "nba") == {}
    assert parse_props([fila("Total Points", 1, 9.5, "+200"), fila("Total Points", 1, 9.5, "+200")], "nba") == {}


def test_nfl_sin_precio_y_gol_solo_si():
    nfl = [fila("Total Passing Yards (incl. overtime)", 1, 231.5, None)] * 2
    assert parse_props(nfl, "nfl") == {"1": {"Yardas por pase": [231.5, None, None]}}
    assert parse_props([fila("Anytime Goalscorer", 2, None, "+265")], "nhl") == {"2": {"Anota gol": [None, 265, None]}}


def test_plantilla_en_lista_o_por_grupos():
    uno = {"id": 1, "displayName": "Uno", "position": {"abbreviation": "G"}}
    assert parse_roster({"athletes": [uno]}) == parse_roster({"athletes": [{"position": "C", "items": [uno]}]}) == {"1": ("Uno", "G")}


def test_404_queda_el_modelo_solo_y_otro_error_es_fallo():
    def read(url):
        for juego, codigo in (("3", 404), ("4", 500)):
            if f"/events/{juego}/" in url:
                raise HTTPError(url, codigo, "no", None, None)
        if "roster" in url:
            return {"athletes": [{"id": "1", "displayName": "Uno"}, {"id": "7", "displayName": "Nuevo"}]} if "/ORL/" in url else {}
        pagina = int(url.rsplit("=", 1)[1])
        return {"pageCount": 2, "items": [fila("Total Points", 7, 9.5, ("-115", "-105")[pagina - 1])]}
    juegos = [{"id": f"nba-{i}", "away": "ORL", "home": "DET"} for i in (1, 3, 4)]
    salida, fallos = load("nba", juegos, read, "2027-01-01T12:00-04:00", Players("nba", historial(), {}, key))
    con, sin = salida["nba-1"], salida["nba-3"]
    assert [c["jugador"] for c in con["lista"]] == ["Uno", "Nuevo"] and con["casa"] and len(fallos) == 1
    assert con["lista"][1]["mercados"]["Puntos"]["casa"] == [9.5, -115, -105] and "ult" not in con["lista"][1]["mercados"]["Puntos"]
    assert [c["jugador"] for c in sin["lista"]] == ["Uno"] and not sin["casa"]
    assert sin["lista"][0]["mercados"]["Puntos"]["ult"] == [20] * 10


def test_el_rival_que_permite_mas_sube_la_proyeccion():
    f = historial()
    assert f.rival("DET")[0] > 1 > f.rival("MIA")[0]
    assert f.expect("1", f.rival("DET"))[0] > f.expect("1", f.rival("MIA"))[0]


def test_sin_forma_reciente_o_pocos_juegos_no_se_proyecta():
    f = historial()
    assert f.ready("1") and not f.ready("otro") and not historial(5).ready("1")
    f.since = "2026-12-20"
    assert not f.ready("1")


def test_la_probabilidad_baja_con_la_linea_y_la_media_de_la_casa_reproduce_su_precio():
    v = m.variance("nba", "Puntos")
    p = [m.prob_over(20, x, v) for x in (9.5, 15.5, 20.5, 30.5)]
    assert p == sorted(p, reverse=True) and 0 < p[-1] < p[0] < 1
    assert m.prob_over(m.house_mean(20.5, 0.55, v), 20.5, v) == pytest.approx(0.55, abs=1e-4)
    assert m.prob_over(20, 20, v) == pytest.approx(m.prob_over(20, 20.5, v) / (m.prob_over(20, 20.5, v) + 1 - m.prob_over(20, 19.5, v)))


def test_mezcla_ochenta_casa_y_la_linea_de_la_casa_siempre_sale():
    solo, casa = (project("nba", "Puntos", x, [20.5, -110, -110], [])["proy"] for x in (None, 30.0))
    assert casa == pytest.approx(0.8 * solo + 0.2 * 30, abs=0.1)
    assert 20.5 in [x for x, _ in project("nba", "Puntos", 30.0, [20.5, -110, -110], [])["alt"]]


def test_sin_linea_salen_los_habituales_y_solo_el_que_abre():
    f = historial()
    base = lambda sport, pos, abre=None, abierta=False: Players(sport, f, {("ORL", "Uno", pos): "1"}, lambda n: n.lower())._expected(
        f.players["1"], "Uno", pos, abre, abierta)
    assert base("nba", "G") and not Players("nba", historial(minutos=8.0), {}, key)._expected(historial(minutos=8.0).players["1"], "Uno", "G", None, False)
    assert base("nhl", "G", "uno") and not base("nhl", "G", "Otro") and not base("nhl", "G")
    assert base("nfl", "QB") and not base("nfl", "QB", abierta=True) and base("nfl", "WR", abierta=True)


def test_nhl_y_nfl_se_buscan_por_nombre_y_posicion():
    f = historial()
    nhl = Players("nhl", f, {("TBL", "N. Kucherov", "F"): "a", ("TBL", "E. Pettersson", "D"): "b"}, key, {"TB": "TBL"})
    assert nhl.find("TB", "0", "Nikita Kucherov", "RW") == "a" and nhl.find("TB", "0", "Elias Pettersson", "C") is None
    assert Players("nfl", f, {("KC", "Patrick Mahomes", "QB"): "q"}, key).find("KC", "0", "Patrick Mahomes II", "QB") == "q"


def test_el_que_esta_fuera_no_sale():
    lista = [{"equipo": "ORL", "jugador": n, "mercados": {}} for n in ("Uno Jr.", "Dos")]
    bajas = {"ORL": [{"jugador": "Uno", "falta": 1.0}, {"jugador": "Dos", "falta": 0.4}]}
    assert [c["jugador"] for c in without_absent({"lista": lista}, bajas)["lista"]] == ["Dos"]


def test_lesion_en_español():
    assert describe(InjuryReport("X", "A", "C", "Out", injury="Knee")) == "rodilla"
    assert describe(InjuryReport("X", "a", "", "Out", comment="Injury/Illness-LeftAnkle;Sprain", measured=0.0)) == "tobillo"
    assert describe(InjuryReport("X", "A", "C", "Out", injury="Spleen")) == "Spleen"
    assert describe(InjuryReport("X", "A", "C", "Out")) == ""


def test_mlb_separa_bateador_y_abridor_y_guarda_lo_bajado(monkeypatch, tmp_path):
    from datetime import date

    from sportlab.models import mlb_ml
    bate = dict(plateAppearances=4, hits=2, doubles=1, triples=0, homeRuns=1, rbi=3, runs=1, baseOnBalls=0, strikeOuts=1, stolenBases=0)
    lanza = dict(battersFaced=24, strikeOuts=7, outs=18, hits=5, baseOnBalls=2, earnedRuns=2)
    persona = lambda n, **s: {"person": {"fullName": n}, "stats": s, "battingOrder": "100" if "batting" in s else None}
    lado = lambda sigla: {"team": {"abbreviation": sigla}, "batters": [1, 2], "pitchers": [2, 3],
                          "players": {"ID1": persona("Uno", batting=bate), "ID2": persona("Dos", pitching=lanza), "ID3": persona("Tres", pitching=lanza)}}
    bajadas = []
    monkeypatch.setattr(mlb_ml, "get_json", lambda url: bajadas.append(url) or {"teams": {"home": lado("NYM"), "away": lado("ATL")}})
    monkeypatch.setattr(mlb_ml, "schedule", lambda a, b: [{"gamePk": a.year, "officialDate": f"{a.year}-04-01", "status": {"codedGameState": "F"}}]
                        if a.month == 4 else [])
    monkeypatch.setenv("MLB_CACHE", str(tmp_path))
    filas, nombres = m.rows_mlb(date(2026, 4, 10))
    assert len(bajadas) == 3 and nombres["NYM", "Uno", "B"] == "1B" and ("NYM", "Tres", "P") not in nombres
    forma = m.Form(m.SPORTS["mlb"])
    bateador, abridor = next(f for f in filas if f.group == "B"), next(f for f in filas if f.group == "P")
    assert forma.market(bateador.values, "Bases totales") == 6 and forma.market(bateador.values, "Hits + carreras + impulsadas") == 6
    assert forma.market(abridor.values, "Ponches del lanzador") == 7 and abridor.time == 24
    assert len(m.rows_mlb(date(2026, 4, 11))[0]) == len(filas) and len(bajadas) == 3
