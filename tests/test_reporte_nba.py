from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from sportlab.ingest import reporte_nba as r
from sportlab.ingest.injuries import InjuryReport

TEXTO = (Path(__file__).parent / "datos" / "nba_reporte_oficial_30dic2026.txt").read_text(encoding="utf-8")
HOY, MANANA = date(2026, 12, 30), date(2026, 12, 31)


@pytest.fixture(scope="module")
def reporte():
    return r.parse(TEXTO)


def test_lee_todos_los_jugadores_del_pdf(reporte):
    assert reporte.published == "12/30/26 08:45 PM" and len(reporte.teams) == 30
    assert sum(len(t.players) for t in reporte.teams.values()) == 134
    detroit = {p.player: p.status for p in reporte.teams[HOY, "detroitpistons"].players}
    assert detroit["Cade Cunningham"] == "Out" and detroit["Jalen Duren"] == "Available"


def test_distingue_un_equipo_que_no_ha_entregado(reporte):
    assert not reporte.teams[MANANA, "newyorkknicks"].submitted and reporte.teams[HOY, "newyorkknicks"].submitted


def test_el_reporte_oficial_manda_sobre_espn(reporte):
    espn = [InjuryReport("Michael Porter Jr.", "NO", "F", "Questionable"), InjuryReport("Zion Williamson", "NO", "F", "Out")]
    bajas, oficial = r.merge(espn, reporte, HOY, "New Orleans Pelicans")
    assert oficial and {p.player: p.play_probability for p in bajas} == {"Michael Porter Jr.": 0.0, "Saddiq Bey": 0.0}


def test_reconoce_el_nombre_corto_y_quita_al_disponible(reporte):
    bajas, _ = r.merge([InjuryReport("Nicolas Claxton", "CHI", "C", "Day-To-Day")], reporte, HOY, "Chicago Bulls")
    assert [p.player for p in bajas] == ["Jalen Smith"]
    dudoso, _ = r.merge([InjuryReport("Alperen Sengun", "HOU", "C", "Out")], reporte, HOY, "Houston Rockets")
    assert next(p for p in dudoso if p.player == "Alperen Sengun").play_probability == 0.58


@pytest.mark.parametrize("dia,equipo", [(MANANA, "New York Knicks"), (date(2027, 1, 1), "Boston Celtics")])
def test_sin_reporte_del_equipo_queda_espn(reporte, dia, equipo):
    espn = [InjuryReport("X Y", "T", "G", "Out")]
    assert r.merge(espn, reporte, dia, equipo) == (espn, False) and r.merge(espn, None, dia, equipo) == (espn, False)


def test_un_pdf_con_otro_formato_falla_en_vez_de_decir_que_no_hay_bajas():
    with pytest.raises(ValueError):
        r.parse("cualquier otra cosa")


def test_busca_el_reporte_mas_reciente_y_usa_la_fecha_de_nueva_york():
    local = timezone(timedelta(hours=-4))
    nombres = list(r.stamps(datetime(2026, 12, 30, 21, 58, tzinfo=local)))
    assert nombres[:2] == ["2026-12-30_08_45PM", "2026-12-30_08_30PM"] and len(nombres) == r.LOOK_BACK
    assert r.game_day("2026-12-31", "00:00", local) == HOY and r.game_day("2026-12-30", "20:30", local) == HOY
