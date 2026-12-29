"""El parser de la pagina de lesiones, contra texto REAL capturado.

El ejemplo en tests/datos/ no esta inventado: es lo que devolvio la pagina de
ESPN el 28-dic-2026, leida por el navegador del usuario. Un parser probado solo
contra un ejemplo sintetico no prueba nada, porque el ejemplo lo escribe quien
escribe el parser y los dos comparten el mismo malentendido.

Por que esta via y no la API: el entorno donde corre el motor no alcanza
site.api.espn.com — el proxy la rechaza, y se intento muchas veces. El
navegador si la alcanza. Esta es la unica ruta que de verdad funciona.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from sportlab.ingest.injuries import (
    InjuryReport, by_team, parse_league_page, team_expected_loss,
)

HOY = date(2026, 12, 28)
TEXTO = (Path(__file__).parent / "datos" / "espn_nhl_lesiones_28dic2026.txt").read_text()


@pytest.fixture
def partes():
    return parse_league_page(TEXTO, today=HOY)


def test_lee_los_tres_equipos_del_ejemplo(partes):
    assert set(by_team(partes)) == {"Anaheim Ducks", "Edmonton Oilers", "Washington Capitals"}


def test_cuenta_bien_los_jugadores(partes):
    equipos = by_team(partes)
    assert len(equipos["Edmonton Oilers"]) == 5
    assert len(equipos["Washington Capitals"]) == 3
    assert len(equipos["Anaheim Ducks"]) == 2


def test_no_toma_la_cabecera_ni_el_pie_como_jugadores(partes):
    nombres = {p.player for p in partes}
    for basura in ("NAME", "Team Injuries", "NHL Injuries", "Data Provided by Rotowire",
                   "Terms of Use", "Privacy Policy"):
        assert basura not in nombres


def test_el_equipo_sale_de_la_linea_antes_de_la_cabecera(partes):
    hyman = next(p for p in partes if p.player == "Zach Hyman")
    assert hyman.team == "Edmonton Oilers"
    assert hyman.position == "LW"
    assert hyman.status == "Injured Reserve"


def test_una_fila_sin_comentario_no_rompe(partes):
    """Zach Hyman viene con la ultima columna vacia."""
    assert next(p for p in partes if p.player == "Zach Hyman").comment == ""


def test_el_comentario_largo_se_conserva_entero(partes):
    kyrou = next(p for p in partes if p.player == "Jordan Kyrou")
    assert "will miss Monday's game against Edmonton" in kyrou.comment


# --- Los estados, que es para lo que sirve todo esto -----------------------

def test_injured_reserve_cuenta_como_fuera(partes):
    assert next(p for p in partes if p.player == "Zach Hyman").out


def test_out_cuenta_como_fuera(partes):
    assert next(p for p in partes if p.player == "Jordan Kyrou").out


def test_day_to_day_no_es_lo_mismo_que_fuera(partes):
    """El defecto que este modulo existe para corregir: tratar toda baja igual."""
    roy = next(p for p in partes if p.player == "Matt Roy")
    assert not roy.out
    assert roy.uncertain
    assert roy.play_probability == pytest.approx(0.65)


def test_un_estado_desconocido_se_trata_como_fuera():
    """Lado conservador: una proyeccion inflada es la que hace perder."""
    raro = InjuryReport(player="X", team="Y", position="C", status="Reasignado")
    assert raro.out


# --- Las fechas, que la pagina publica sin año -----------------------------

def test_una_fecha_de_este_mes_queda_en_este_año(partes):
    assert next(p for p in partes if p.player == "Jordan Kyrou").return_date == date(2026, 12, 30)


def test_una_fecha_de_enero_leida_en_diciembre_salta_al_año_siguiente():
    """La pagina no trae el año: "Jan 2" leido el 28-dic es del año que viene."""
    hyman = next(p for p in parse_league_page(TEXTO, today=HOY) if p.player == "Zach Hyman")
    assert hyman.return_date == date(2027, 1, 2)


def test_la_fecha_no_salta_cuando_es_del_año_en_curso():
    partes = parse_league_page(
        "Equipo X\nNAME\tPOS\tEST. RETURN DATE\tSTATUS\tCOMMENT\nA B\tC\tDec 30\tOut\t",
        today=date(2026, 12, 28))
    assert partes[0].return_date == date(2026, 12, 30)


# --- Lo que el motor hace con esto -----------------------------------------

def test_se_puede_descontar_la_contribucion_de_los_ausentes(partes):
    """Washington sin Kyrou: se descuenta entero. Roy, dudoso: se pondera."""
    wsh = by_team(partes)["Washington Capitals"]
    perdida = team_expected_loss(wsh, {"Jordan Kyrou": 0.60, "Matt Roy": 0.20})
    assert perdida == pytest.approx(0.60 * 1.0 + 0.20 * (1 - 0.65))


def test_un_texto_vacio_no_revienta():
    assert parse_league_page("") == []


def test_un_texto_sin_tabulaciones_no_inventa_jugadores():
    assert parse_league_page("Esto es una pagina de error\nsin tablas") == []
