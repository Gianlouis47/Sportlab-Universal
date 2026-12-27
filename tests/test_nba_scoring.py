"""El modelo de puntos de la NBA y la ventaja de local."""
from __future__ import annotations

import pytest

from sportlab.forecast import forecast_basketball, forecast_basketball_from_teams
from sportlab.sports.nba.scoring import (
    HOME_ADVANTAGE_MARGIN, TeamScoring, expected_points, league_scoring_average,
)


def equipo(games: int, pf: float, pa: float) -> TeamScoring:
    return TeamScoring.from_per_game(games, pf, pa)


@pytest.fixture
def liga_simetrica() -> dict[str, TeamScoring]:
    """Dos equipos idénticos y promedio de liga igual al de ambos."""
    return {"A": equipo(30, 112.0, 112.0), "B": equipo(30, 112.0, 112.0)}


# --- Construcción -----------------------------------------------------------

def test_from_per_game_recupera_los_promedios():
    t = equipo(30, 118.2, 109.0)
    assert t.attack == pytest.approx(118.2)
    assert t.conceded == pytest.approx(109.0)


def test_rechaza_partidos_no_positivos():
    with pytest.raises(ValueError):
        TeamScoring(games=0, points_for=100, points_against=100)


def test_rechaza_puntos_negativos():
    with pytest.raises(ValueError):
        TeamScoring(games=10, points_for=-1, points_against=100)


def test_promedio_de_liga_pondera_por_partidos_jugados():
    """Un equipo con más partidos pesa más. Un promedio de promedios no lo haría."""
    teams = {"muchos": equipo(40, 100.0, 120.0), "pocos": equipo(10, 100.0, 100.0)}
    # Ponderado: (40*120 + 10*100) / 50 = 116.0
    assert league_scoring_average(teams) == pytest.approx(116.0)
    # El promedio simple daría 110.0, que es el error que esto evita.
    assert league_scoring_average(teams) != pytest.approx(110.0)


def test_promedio_de_liga_rechaza_vacio():
    with pytest.raises(ValueError):
        league_scoring_average({})


# --- Ventaja de local -------------------------------------------------------

def test_equipos_identicos_el_local_gana_por_la_ventaja(liga_simetrica):
    """Con dos equipos iguales, todo el margen es ventaja de local."""
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    assert e.margin == pytest.approx(HOME_ADVANTAGE_MARGIN)
    assert e.neutral_margin == pytest.approx(0.0, abs=1e-9)


def test_la_ventaja_se_reparte_en_mitades(liga_simetrica):
    """Medio punto arriba al local y medio abajo al visitante, no todo a uno."""
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga, home_advantage=4.0)
    assert e.home == pytest.approx(114.0)
    assert e.away == pytest.approx(110.0)
    assert e.total == pytest.approx(224.0)


def test_la_ventaja_no_cambia_el_total(liga_simetrica):
    """Repartir en mitades deja el total intacto: solo mueve el margen."""
    liga = league_scoring_average(liga_simetrica)
    sin_ventaja = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga, home_advantage=0.0)
    con_ventaja = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga, home_advantage=6.0)
    assert sin_ventaja.total == pytest.approx(con_ventaja.total)


def test_cancha_neutral_deja_iguales_a_equipos_iguales(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga, home_advantage=0.0)
    assert e.home == pytest.approx(e.away)


def test_invertir_la_cancha_mueve_el_margen_el_doble_de_la_ventaja():
    """El hallazgo que motivó el módulo: mover el mismo partido de cancha
    desplaza el margen el doble de la ventaja, no una vez."""
    teams = {"X": equipo(30, 116.0, 112.0), "Y": equipo(30, 114.0, 110.0)}
    liga = league_scoring_average(teams)
    en_casa_de_x = expected_points(teams["X"], teams["Y"], liga).margin
    en_casa_de_y = expected_points(teams["Y"], teams["X"], liga).margin
    # El margen de X en cada cancha, visto siempre desde X
    assert en_casa_de_x - (-en_casa_de_y) == pytest.approx(2 * HOME_ADVANTAGE_MARGIN)


def test_la_constante_es_la_medida_de_la_temporada_no_la_regla_vieja():
    """1.92 medido, no los 3-4 que se repiten como regla general."""
    assert HOME_ADVANTAGE_MARGIN == pytest.approx(1.92)
    assert HOME_ADVANTAGE_MARGIN < 3.0


def test_factor_defensivo_premia_a_quien_enfrenta_mala_defensa():
    """Mismo ataque, rival que concede más: más puntos esperados."""
    base = equipo(30, 112.0, 112.0)
    liga = 112.0
    contra_buena = expected_points(base, equipo(30, 112.0, 100.0), liga, home_advantage=0.0)
    contra_mala = expected_points(base, equipo(30, 112.0, 124.0), liga, home_advantage=0.0)
    assert contra_mala.home > contra_buena.home


def test_rechaza_promedio_de_liga_no_positivo(liga_simetrica):
    with pytest.raises(ValueError):
        expected_points(liga_simetrica["A"], liga_simetrica["B"], 0.0)


# --- Pronóstico -------------------------------------------------------------

def test_las_dos_probabilidades_suman_uno(liga_simetrica):
    """No hay empate: la NBA juega prórroga hasta desempatar."""
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    f = forecast_basketball("A", "B", e)
    assert f.home_win + f.away_win == pytest.approx(1.0)


def test_equipos_identicos_el_local_pasa_del_50(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    f = forecast_basketball("A", "B", e)
    assert f.home_win > 0.50
    assert f.likeliest_winner == "A"


def test_en_cancha_neutral_equipos_identicos_quedan_en_50(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga, home_advantage=0.0)
    f = forecast_basketball("A", "B", e)
    # Con línea en 0.5 el local necesita ganar, así que queda justo debajo de 50
    assert f.home_win == pytest.approx(0.484, abs=0.005)


def test_el_handicap_recibido_es_mas_probable_que_el_dado(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    f = forecast_basketball("A", "B", e, handicaps=(-5.5, 5.5))
    assert f.cover[5.5] > f.cover[-5.5]
    assert f.cover[5.5] > 0.5 > f.cover[-5.5]


def test_pasar_de_mas_puntos_es_menos_probable(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    f = forecast_basketball("A", "B", e, totals=(210.5, 220.5, 230.5))
    assert f.totals[210.5] > f.totals[220.5] > f.totals[230.5]


def test_el_total_esperado_cae_cerca_del_50_por_ciento(liga_simetrica):
    """La línea igual al total esperado debe dar casi exactamente 50%."""
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    f = forecast_basketball("A", "B", e, totals=(e.total,))
    assert f.totals[e.total] == pytest.approx(0.50, abs=1e-9)


def test_mas_dispersion_acerca_todo_al_50(liga_simetrica):
    """Con más incertidumbre, un favorito claro se vuelve menos claro."""
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga, home_advantage=10.0)
    estrecho = forecast_basketball("A", "B", e, margin_sd=8.0)
    ancho = forecast_basketball("A", "B", e, margin_sd=20.0)
    assert estrecho.home_win > ancho.home_win > 0.5


def test_rechaza_dispersion_no_positiva(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    with pytest.raises(ValueError):
        forecast_basketball("A", "B", e, margin_sd=0.0)


def test_el_atajo_da_lo_mismo_que_los_dos_pasos(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    por_pasos = forecast_basketball("A", "B", e, totals=(220.5,))
    directo = forecast_basketball_from_teams("A", "B", liga_simetrica, totals=(220.5,))
    assert directo.home_win == pytest.approx(por_pasos.home_win)
    assert directo.totals[220.5] == pytest.approx(por_pasos.totals[220.5])


def test_el_resumen_nombra_los_equipos_y_la_ventaja(liga_simetrica):
    liga = league_scoring_average(liga_simetrica)
    e = expected_points(liga_simetrica["A"], liga_simetrica["B"], liga)
    texto = forecast_basketball("A", "B", e).summary()
    assert "B @ A" in texto
    assert "Ventaja de local" in texto
