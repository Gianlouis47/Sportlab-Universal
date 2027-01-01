from urllib.error import HTTPError

from sportlab.ingest.injuries import InjuryReport, describe
from sportlab.jugadores import load, parse_props, parse_roster

PLANTILLAS = {"ORL": {"1": "Uno"}, "DET": {"2": "Dos"}}


def fila(mercado, jugador, linea, precio):
    return {"type": {"name": mercado}, "athlete": {"$ref": f"http://x/athletes/{jugador}?lang=en"},
            "current": {"target": {"value": linea}} if linea is not None else {},
            **({"odds": {"american": {"value": precio}}} if precio else {})}


def test_primera_fila_es_el_mas_y_ordena_por_linea():
    items = [fila("Total Points", 1, 9.5, "-115"), fila("Total Points", 1, 9.5, "-105"),
             fila("Total Points", 2, 21.5, "+100"), fila("Total Points", 2, 21.5, "-130"),
             fila("Total Points", 99, 5.5, "-110"), fila("Total Points", 99, 5.5, "-110")]
    assert parse_props(items, "nba", PLANTILLAS) == [
        {"mercado": "Puntos", "filas": [["DET", "Dos", 21.5, 100, -130], ["ORL", "Uno", 9.5, -115, -105]]}]


def test_la_escalera_corrige_el_orden():
    items = [fila("Total Assists", 1, 3.5, "-160"), fila("Total Assists", 1, 3.5, "+122"),
             fila("Assists Milestones", 1, 4.0, "+122")]
    assert parse_props(items, "nba", PLANTILLAS)[0]["filas"] == [["ORL", "Uno", 3.5, 122, -160]]


def test_lineas_distintas_o_precios_que_no_cuadran_se_descartan():
    assert parse_props([fila("Total Points", 1, 9.5, "-115"), fila("Total Points", 1, 8.5, "-105")], "nba", PLANTILLAS) == []
    assert parse_props([fila("Total Points", 1, 9.5, "+200"), fila("Total Points", 1, 9.5, "+200")], "nba", PLANTILLAS) == []


def test_nfl_sin_precio_y_gol_solo_si():
    nfl = [fila("Total Passing Yards (incl. overtime)", 1, 231.5, None)] * 2
    assert parse_props(nfl, "nfl", PLANTILLAS) == [{"mercado": "Yardas por pase", "filas": [["ORL", "Uno", 231.5, None, None]]}]
    gol = parse_props([fila("Anytime Goalscorer", 2, None, "+265"), fila("Anytime Goalscorer", 1, None, "+150")], "nhl", PLANTILLAS)
    assert gol == [{"mercado": "Anota gol", "filas": [["ORL", "Uno", None, 150, None], ["DET", "Dos", None, 265, None]]}]


def test_plantilla_en_lista_o_por_grupos():
    uno = {"id": 1, "displayName": "Uno"}
    assert parse_roster({"athletes": [uno]}) == parse_roster({"athletes": [{"position": "C", "items": [uno]}]}) == {"1": "Uno"}


def test_404_es_sin_abrir_y_otro_error_es_fallo():
    def read(url):
        if "/events/3/" in url:
            raise HTTPError(url, 404, "no", None, None)
        if "/events/4/" in url:
            raise HTTPError(url, 500, "no", None, None)
        if "roster" in url:
            return {"athletes": [{"id": "1", "displayName": "Uno"}]} if "/ORL/" in url else {}
        pagina = int(url.rsplit("=", 1)[1])
        return {"pageCount": 2, "items": [fila("Total Points", 1, 9.5, ("-115", "-105")[pagina - 1])]}
    juegos = [{"id": f"nba-{i}", "away": "ORL", "home": "DET"} for i in (1, 3, 4)]
    lineas, fallos = load("nba", juegos, read, "2027-01-01T12:00-04:00")
    assert list(lineas) == ["nba-1"] and lineas["nba-1"]["mercados"][0]["filas"] == [["ORL", "Uno", 9.5, -115, -105]]
    assert len(fallos) == 1


def test_lesion_en_español():
    assert describe(InjuryReport("X", "A", "C", "Out", injury="Knee")) == "rodilla"
    assert describe(InjuryReport("X", "a", "", "Out", comment="Injury/Illness-LeftAnkle;Sprain", measured=0.0)) == "tobillo"
    assert describe(InjuryReport("X", "A", "C", "Out", injury="Spleen")) == "Spleen"
    assert describe(InjuryReport("X", "A", "C", "Out")) == ""
