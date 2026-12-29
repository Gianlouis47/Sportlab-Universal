import pytest
from sportlab.mercado import fair
from sportlab.props import Allowed, blended_mean, house_mean, MARKETS, PlayerGame, prob_over, project_player

MEDIO = Allowed(112, 44, 26, 13)
LIGA = {"X": MEDIO, "CIERRA_ARO": Allowed(100, 44, 30, 13), "SUELTA": Allowed(124, 44, 22, 13)}
JUEGOS = [PlayerGame("X", 34, 22, 10, 8, 2)] * 12


def test_rival_promedio_no_mueve_el_promedio_propio():
    assert project_player(JUEGOS, "points", "X", LIGA) == pytest.approx(22)


def test_cada_estadistica_mira_lo_suyo():
    # Cierra el aro pero regala asistencias: puntos bajan, asistencias suben, rebotes igual.
    assert project_player(JUEGOS, "points", "CIERRA_ARO", LIGA) < 22
    assert project_player(JUEGOS, "assists", "CIERRA_ARO", LIGA) > 8
    assert project_player(JUEGOS, "rebounds", "CIERRA_ARO", LIGA) == pytest.approx(10)


def test_no_se_cobra_dos_veces_al_rival_ya_enfrentado():
    blandos = [PlayerGame("SUELTA", 34, 24, 10, 8, 2)] * 12
    assert project_player(blandos, "points", "SUELTA", LIGA) == pytest.approx(24)
    assert project_player(blandos, "points", "X", LIGA) < 24


def test_sin_datos_del_rival_no_proyecta():
    with pytest.raises(ValueError, match="falta lo que permiten: MIN"):
        project_player(JUEGOS, "points", "MIN", LIGA)


@pytest.mark.parametrize("market", MARKETS)
def test_probabilidad_baja_cuando_sube_la_linea(market):
    p = [prob_over(20, market, x) for x in (15.5, 20.5, 25.5)]
    assert 1 > p[0] > p[1] > p[2] > 0


@pytest.mark.parametrize("market", MARKETS)
def test_la_media_de_la_casa_devuelve_su_propio_precio(market):
    casa = house_mean(market, 6.5, -150, 120)
    assert prob_over(casa, market, 6.5) == pytest.approx(fair(-150, 120), abs=1e-4)


def test_la_mezcla_pesa_mas_a_la_casa_y_sin_modelo_queda_ella_sola():
    assert blended_mean(30, 20) == pytest.approx(22)
    assert blended_mean(None, 20) == 20
