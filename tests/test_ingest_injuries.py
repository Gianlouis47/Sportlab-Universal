"""Partes de lesiones: normalizar el JSON de ESPN y pesar por probabilidad de jugar."""
from __future__ import annotations

from datetime import date

import pytest

from sportlab.ingest.injuries import (
    PLAY_PROBABILITY, SPORT_PATHS, UNKNOWN_PLAY_PROBABILITY, InjuryReport,
    by_team, expected_loss, fetch_payload, parse_payload, team_expected_loss,
)


def atleta(nombre: str, pos: str = "C", abbr: str = "OKC") -> dict:
    return {"displayName": nombre, "shortName": nombre,
            "position": {"abbreviation": pos, "name": "Center"},
            "team": {"abbreviation": abbr, "displayName": "Oklahoma City Thunder"}}


def entrada(nombre: str, estado: str, fecha: str = "2026-12-20T00:00Z", **kw) -> dict:
    e = {"id": "1", "status": estado, "date": fecha, "athlete": atleta(nombre, **kw),
         "shortComment": "comentario", "details": {"returnDate": "2027-01-05"}}
    return e


@pytest.fixture
def payload() -> dict:
    """La forma real que devuelve ESPN, con dos equipos."""
    return {
        "timestamp": "2026-12-28T02:00Z",
        "status": {"status": "success"},
        "season": {"year": 2027, "type": 2},
        "injuries": [
            {"id": "25", "displayName": "Oklahoma City Thunder", "injuries": [
                entrada("Shai Gilgeous-Alexander", "Out"),
                entrada("Chet Holmgren", "Doubtful"),
            ]},
            {"id": "10", "displayName": "Houston Rockets", "injuries": [
                entrada("Fred VanVleet", "Questionable", abbr="HOU"),
            ]},
        ],
    }


# --- Parseo -----------------------------------------------------------------

def test_saca_todas_las_lineas(payload):
    assert len(parse_payload(payload)) == 3


def test_normaliza_los_campos(payload):
    r = parse_payload(payload)[0]
    assert r.player == "Shai Gilgeous-Alexander"
    assert r.team == "OKC"
    assert r.position == "C"
    assert r.status == "Out"
    assert r.since == date(2026, 12, 20)
    assert r.return_date == date(2027, 1, 5)


def test_usa_la_abreviatura_del_equipo_del_atleta(payload):
    equipos = {r.team for r in parse_payload(payload)}
    assert equipos == {"OKC", "HOU"}


def test_cae_al_nombre_del_bloque_si_el_atleta_no_trae_equipo():
    p = {"injuries": [{"displayName": "Anaheim Ducks", "injuries": [
        {"status": "Out", "athlete": {"displayName": "X"}}]}]}
    assert parse_payload(p)[0].team == "Anaheim Ducks"


def test_descarta_entradas_sin_jugador_sin_romper_la_corrida():
    """Una linea ilegible no puede tumbar el parte de los otros 29 equipos."""
    p = {"injuries": [{"displayName": "T", "injuries": [
        {"status": "Out", "athlete": {}},
        {"status": "Out", "athlete": {"displayName": "Si tiene nombre"}},
    ]}]}
    r = parse_payload(p)
    assert len(r) == 1 and r[0].player == "Si tiene nombre"


def test_tolera_bloques_y_listas_ausentes():
    assert parse_payload({}) == []
    assert parse_payload({"injuries": None}) == []
    assert parse_payload({"injuries": ["basura"]}) == []
    assert parse_payload({"injuries": [{"displayName": "T", "injuries": None}]}) == []


def test_rechaza_un_payload_que_no_es_diccionario():
    with pytest.raises(ValueError):
        parse_payload([1, 2, 3])


def test_una_fecha_ilegible_queda_en_none():
    p = {"injuries": [{"displayName": "T", "injuries": [
        {"status": "Out", "date": "ayer", "athlete": {"displayName": "X"}}]}]}
    assert parse_payload(p)[0].since is None


def test_recorta_comentarios_largos():
    p = {"injuries": [{"displayName": "T", "injuries": [
        {"status": "Out", "shortComment": "x" * 900, "athlete": {"displayName": "X"}}]}]}
    assert len(parse_payload(p)[0].comment) == 300


# --- El estado no es binario ------------------------------------------------

def test_fuera_es_cero_y_activo_es_uno():
    assert InjuryReport("X", "T", "C", "Out").play_probability == 0.0
    assert InjuryReport("X", "T", "C", "Injured Reserve").play_probability == 0.0
    assert InjuryReport("X", "T", "C", "Active").play_probability == 1.0


def test_los_estados_intermedios_van_en_orden():
    p = lambda s: InjuryReport("X", "T", "C", s).play_probability
    assert p("Doubtful") < p("Questionable") < p("Day-To-Day") < p("Probable")


def test_el_estado_no_distingue_mayusculas_ni_espacios():
    assert InjuryReport("X", "T", "C", "  OUT  ").play_probability == 0.0
    assert InjuryReport("X", "T", "C", "QuEsTiOnAbLe").play_probability == 0.50


def test_un_estado_desconocido_se_trata_como_fuera():
    """Lado conservador: contar de menos una baja infla la proyeccion."""
    r = InjuryReport("X", "T", "C", "Inventado")
    assert r.play_probability == UNKNOWN_PLAY_PROBABILITY == 0.0
    assert r.out


def test_fuera_y_dudoso_se_distinguen():
    assert InjuryReport("X", "T", "C", "Out").out
    assert not InjuryReport("X", "T", "C", "Doubtful").out
    assert InjuryReport("X", "T", "C", "Doubtful").uncertain
    assert not InjuryReport("X", "T", "C", "Out").uncertain


# --- Lo que de verdad se pierde ---------------------------------------------

def test_un_descartado_descuenta_todo():
    assert expected_loss(InjuryReport("X", "T", "C", "Out"), 30.0) == pytest.approx(30.0)


def test_un_dudoso_descuenta_solo_una_parte():
    """El defecto de hoy: tratar 'dudoso' como 'descartado' infla el ajuste."""
    perdida = expected_loss(InjuryReport("X", "T", "C", "Doubtful"), 30.0)
    assert perdida == pytest.approx(22.5)
    assert perdida < 30.0


def test_un_cuestionable_descuenta_la_mitad():
    assert expected_loss(InjuryReport("X", "T", "C", "Questionable"), 30.0) == pytest.approx(15.0)


def test_un_activo_no_descuenta_nada():
    assert expected_loss(InjuryReport("X", "T", "C", "Active"), 30.0) == pytest.approx(0.0)


def test_rechaza_contribucion_negativa():
    with pytest.raises(ValueError):
        expected_loss(InjuryReport("X", "T", "C", "Out"), -1.0)


def test_suma_las_bajas_de_un_equipo():
    rs = [InjuryReport("A", "T", "C", "Out"), InjuryReport("B", "T", "G", "Questionable")]
    total = team_expected_loss(rs, {"A": 30.0, "B": 20.0})
    assert total == pytest.approx(40.0)   # 30 entero + 20 a la mitad


def test_un_jugador_sin_numeros_aporta_cero():
    """El modelo no inventa cuanto anota alguien que no tiene datos cargados."""
    rs = [InjuryReport("Desconocido", "T", "C", "Out")]
    assert team_expected_loss(rs, {}) == pytest.approx(0.0)


# --- Agrupar y rutas --------------------------------------------------------

def test_agrupa_por_equipo(payload):
    g = by_team(parse_payload(payload))
    assert set(g) == {"OKC", "HOU"}
    assert len(g["OKC"]) == 2 and len(g["HOU"]) == 1


def test_cubre_los_cuatro_deportes_con_api():
    assert set(SPORT_PATHS) == {"nhl", "nba", "nfl", "mlb"}
    assert SPORT_PATHS["nhl"] == "hockey/nhl"
    assert SPORT_PATHS["nba"] == "basketball/nba"


def test_rechaza_un_deporte_que_no_tiene_ruta():
    with pytest.raises(ValueError):
        fetch_payload("tenis")
    with pytest.raises(ValueError):
        fetch_payload("soccer")


# --- Dias fuera -------------------------------------------------------------

def test_cuenta_los_dias_desde_que_empezo_la_baja():
    r = InjuryReport("X", "T", "C", "Out", since=date(2026, 12, 20))
    assert r.days_out(today=date(2026, 12, 27)) == 7


def test_sin_fecha_no_cuenta_dias():
    assert InjuryReport("X", "T", "C", "Out").days_out(today=date(2026, 12, 27)) is None
