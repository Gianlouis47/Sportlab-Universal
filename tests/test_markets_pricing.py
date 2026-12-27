"""Pruebas del modulo de precios. Los casos reales vienen del 19-dic-2026."""
import pytest

from sportlab.markets import (
    Market, american_to_decimal, breakeven, decimal_to_american, edge_points,
    expected_value, fair_odds, implied_probability, kelly_fraction, no_vig_probabilities, vig,
)


def test_conversion_ida_y_vuelta():
    for o in (-350, -175, -110, 100, 145, 205, 1000):
        assert decimal_to_american(american_to_decimal(o)) == o


def test_cuota_justa_es_inversa_de_la_probabilidad():
    assert fair_odds(0.50) in (100, -100)
    assert american_to_decimal(fair_odds(0.25)) == pytest.approx(4.0, abs=0.02)


def test_vig_de_dos_lados_a_menos_110():
    assert vig(-110, -110) == pytest.approx(0.0476, abs=1e-4)
    assert sum(no_vig_probabilities(-110, -110)) == pytest.approx(1.0)
    a, b = no_vig_probabilities(-110, -110)
    assert a == pytest.approx(0.5) and b == pytest.approx(0.5)


def test_quitar_el_vig_reduce_la_probabilidad_implicita():
    """Comparar contra la implicita cruda exagera la ventaja del modelo."""
    cruda = implied_probability(-120)
    sin_vig, _ = no_vig_probabilities(-120, 100)
    assert sin_vig < cruda


def test_push_baja_el_punto_de_equilibrio():
    """Total de 6 goles a -120 con 11% de push: hace falta ganar menos veces."""
    assert breakeven(-120, push=0.11) < breakeven(-120, push=0.0)


def test_edmonton_19_dic_tenia_margen_real():
    """EDM ML a -120, modelo 64.9%. Fue acierto: Edmonton 3-2 en prorroga."""
    assert edge_points(0.649, -120) == pytest.approx(10.4, abs=0.2)
    assert expected_value(0.649, -120) == pytest.approx(0.190, abs=0.005)


def test_kelly_es_cero_sin_ventaja():
    assert kelly_fraction(0.50, -120) == 0.0
    assert kelly_fraction(0.649, -120) > 0.0


def test_kelly_fraccional_es_menor_que_el_completo():
    assert kelly_fraction(0.649, -120, 0.25) < kelly_fraction(0.649, -120, 1.0)


def test_market_evalua_los_dos_lados():
    """MIN -155 / MTL +130. El modelo daba MIN 65.3% y Montreal gano 4-3 en OT."""
    m = Market("Ganador", "MIN", -155, "MTL", 130)
    r = m.evaluate(0.653)
    assert r["MIN"]["margen_pts"] > 0
    assert r["MTL"]["margen_pts"] < 0
    assert r["MIN"]["modelo"] + r["MTL"]["modelo"] == pytest.approx(1.0)
    assert r["MIN"]["mercado"] + r["MTL"]["mercado"] == pytest.approx(1.0)
    assert 0.0 < m.vig < 0.10
