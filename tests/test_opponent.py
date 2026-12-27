"""Fuerza de calendario, suerte en partidos cerrados y bajas ya absorbidas."""
from __future__ import annotations

import pytest

from sportlab.opponent import (
    ABSORBED_AFTER_GAMES, PYTHAGOREAN_EXPONENT, Absence, OpponentFaced,
    adjust_for_schedule, contribution_to_subtract, luck_profile, new_absences,
    pythagorean_win_pct, schedule_factor,
)


def rival(nombre: str, concede: float) -> OpponentFaced:
    return OpponentFaced(name=nombre, concedes_per_game=concede)


# --- Fuerza de calendario ---------------------------------------------------

def test_calendario_flojo_da_factor_mayor_que_uno():
    flojos = [rival("a", 120.0), rival("b", 118.0)]
    assert schedule_factor(flojos, league_average=112.0) > 1.0


def test_calendario_duro_da_factor_menor_que_uno():
    duros = [rival("a", 103.0), rival("b", 105.0)]
    assert schedule_factor(duros, league_average=112.0) < 1.0


def test_calendario_promedio_no_ajusta_nada():
    medios = [rival("a", 110.0), rival("b", 114.0)]
    assert schedule_factor(medios, league_average=112.0) == pytest.approx(1.0)
    assert adjust_for_schedule(115.0, medios, 112.0) == pytest.approx(115.0)


def test_anotar_contra_defensas_flojas_vale_menos():
    """El caso Dolphins 2023: el promedio crudo premia el calendario."""
    flojos = [rival("a", 124.0), rival("b", 122.0)]
    ajustado = adjust_for_schedule(118.0, flojos, league_average=112.0)
    assert ajustado < 118.0


def test_anotar_contra_defensas_duras_vale_mas():
    duros = [rival("a", 100.0), rival("b", 104.0)]
    assert adjust_for_schedule(108.0, duros, league_average=112.0) > 108.0


def test_el_ajuste_es_la_formula_del_libro_al_reves():
    """Si esperado = propio x factor, entonces propio = observado / factor."""
    rivales = [rival("a", 120.0)]
    f = schedule_factor(rivales, 112.0)
    assert adjust_for_schedule(118.0, rivales, 112.0) == pytest.approx(118.0 / f)


def test_rechaza_entradas_invalidas():
    with pytest.raises(ValueError):
        schedule_factor([], 112.0)
    with pytest.raises(ValueError):
        schedule_factor([rival("a", 110.0)], 0.0)
    with pytest.raises(ValueError):
        OpponentFaced(name="a", concedes_per_game=-1.0)


# --- Suerte en partidos cerrados --------------------------------------------

def test_mas_anotados_que_recibidos_da_mas_del_50():
    assert pythagorean_win_pct(120.0, 110.0, "nba") > 0.5


def test_marcador_parejo_da_exactamente_50():
    for deporte in PYTHAGOREAN_EXPONENT:
        assert pythagorean_win_pct(100.0, 100.0, deporte) == pytest.approx(0.5)


def test_cada_deporte_tiene_su_exponente():
    """El mismo diferencial relativo pesa distinto segun cuanto marcador hay."""
    nba = pythagorean_win_pct(115.0, 110.0, "nba")
    mlb = pythagorean_win_pct(115.0, 110.0, "mlb")
    assert nba > mlb   # exponente 14 contra 1.83


def test_ganar_los_apretados_se_detecta_como_suerte():
    """Record muy por encima de lo que la diferencia de puntos sostiene."""
    p = luck_profile(wins=20, losses=5, points_for=2800, points_against=2780, sport="nba")
    assert p.actual_win_pct == pytest.approx(0.80)
    assert p.overperforming
    assert p.luck > 0.2


def test_perder_los_apretados_se_detecta_al_reves():
    p = luck_profile(wins=5, losses=20, points_for=2800, points_against=2780, sport="nba")
    assert p.underperforming
    assert p.luck < -0.2


def test_un_record_sostenido_no_marca_suerte():
    p = luck_profile(wins=15, losses=10, points_for=2875, points_against=2800, sport="nba")
    assert not p.overperforming
    assert not p.underperforming


def test_el_texto_dice_en_que_direccion():
    bueno = luck_profile(20, 5, 2800, 2780, "nba")
    assert "por encima" in bueno.line()
    malo = luck_profile(5, 20, 2800, 2780, "nba")
    assert "por debajo" in malo.line()


def test_rechaza_deporte_desconocido():
    with pytest.raises(ValueError):
        pythagorean_win_pct(100.0, 100.0, "cricket")


def test_rechaza_sin_partidos_o_sin_anotacion():
    with pytest.raises(ValueError):
        luck_profile(0, 0, 100.0, 100.0, "nba")
    with pytest.raises(ValueError):
        pythagorean_win_pct(0.0, 0.0, "nba")


# --- Bajas ya absorbidas: el doble conteo -----------------------------------

def test_una_baja_vieja_no_se_resta_otra_vez():
    """El defecto real: sus puntos YA no estan en el promedio del equipo."""
    vieja = Absence("jugador", per_game_contribution=20.0, games_missed=15)
    assert new_absences([vieja]) == []
    assert contribution_to_subtract([vieja]) == pytest.approx(0.0)


def test_una_baja_nueva_si_se_resta():
    nueva = Absence("jugador", per_game_contribution=20.0, games_missed=1)
    assert len(new_absences([nueva])) == 1
    assert contribution_to_subtract([nueva]) == pytest.approx(20.0)


def test_solo_suma_las_nuevas_en_una_lista_mixta():
    bajas = [
        Absence("recien", 25.0, games_missed=0),
        Absence("hace poco", 15.0, games_missed=3),
        Absence("hace mucho", 30.0, games_missed=20),
    ]
    assert contribution_to_subtract(bajas) == pytest.approx(40.0)


def test_el_umbral_es_ajustable():
    baja = Absence("jugador", 20.0, games_missed=6)
    assert contribution_to_subtract([baja], absorbed_after=10) == pytest.approx(20.0)
    assert contribution_to_subtract([baja], absorbed_after=5) == pytest.approx(0.0)


def test_justo_en_el_umbral_cuenta_como_absorbida():
    justo = Absence("jugador", 20.0, games_missed=ABSORBED_AFTER_GAMES)
    assert contribution_to_subtract([justo]) == pytest.approx(0.0)


def test_lista_vacia_no_resta_nada():
    assert contribution_to_subtract([]) == pytest.approx(0.0)


def test_rechaza_bajas_invalidas():
    with pytest.raises(ValueError):
        Absence("x", 10.0, games_missed=-1)
    with pytest.raises(ValueError):
        Absence("x", -1.0, games_missed=1)
