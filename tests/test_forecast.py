"""Pruebas de la capa de pronostico. No conoce cuotas: eso es deliberado."""
import inspect

import pytest

from sportlab import forecast as forecast_module
from sportlab.forecast import forecast_hockey


@pytest.fixture
def edm():
    """EDM vs UTA del 19-dic-2026. Real: Edmonton 3-2 en prorroga."""
    return forecast_hockey("EDM", "UTA", 3.82, 2.82)


def test_la_capa_no_sabe_de_cuotas():
    """Si el pronostico importara precios, estaria anclado al mercado."""
    fuente = inspect.getsource(forecast_module)
    for palabra in ("odds", "cuota", "vig", "kelly", "edge_points", "expected_value"):
        assert palabra not in fuente.lower(), f"el pronostico no debe conocer '{palabra}'"


def test_marcador_mas_probable(edm):
    assert edm.likeliest_score == (3, 2)


def test_las_tres_vias_suman_uno(edm):
    total = edm.home_win_regulation + edm.draw_regulation + edm.away_win_regulation
    assert total == pytest.approx(1.0, abs=1e-6)


def test_la_prorroga_favorece_al_que_ya_iba_ganando(edm):
    """Repartir el empate sube al favorito por encima de su cifra en 60'."""
    assert edm.home_win_including_ot > edm.home_win_regulation


def test_total_esperado_es_la_suma(edm):
    assert edm.expected_total == pytest.approx(6.64, abs=0.01)


def test_el_rango_central_contiene_el_total_esperado(edm):
    lo, hi = edm.total_range_68
    assert lo <= edm.expected_total <= hi


def test_handicap_positivo_siempre_cubre_mas_que_el_negativo(edm):
    assert edm.cover[1.5] > edm.cover[-1.5]
    assert edm.cover[2.5] > edm.cover[1.5]


def test_los_totales_bajan_al_subir_la_linea(edm):
    probs = [edm.totals[ln] for ln in sorted(edm.totals)]
    assert probs == sorted(probs, reverse=True)


def test_el_resumen_se_lee_sin_mencionar_dinero(edm):
    texto = edm.summary()
    assert "EDM" in texto and "Marcador más probable" in texto
    assert "$" not in texto and "cuota" not in texto.lower()
