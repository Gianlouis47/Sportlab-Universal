"""Encogimiento de probabilidades contra la sobreconfianza medida."""
from __future__ import annotations

import pytest

from sportlab.calibration import (
    DEFAULT_MARKET_WEIGHT, DEFAULT_SHRINK, CalibrationCheck, blend_with_market,
    logit, shrink, sigmoid,
)

# Los 15 picks reales del 27-dic-2026: (probabilidad que di, si acerto)
JORNADA = [(.59, False), (.70, False), (.77, True), (.64, False), (.72, False),
           (.55, False), (.88, False), (.65, True), (.78, True), (.72, True),
           (.70, True), (.76, False), (.62, True), (.66, False), (.65, True)]


# --- logit y sigmoide se deshacen mutuamente --------------------------------

def test_la_sigmoide_deshace_el_logit():
    for p in (0.01, 0.25, 0.5, 0.73, 0.99):
        assert sigmoid(logit(p)) == pytest.approx(p, abs=1e-9)


def test_la_sigmoide_no_desborda_en_los_extremos():
    assert sigmoid(-800) == pytest.approx(0.0, abs=1e-12)
    assert sigmoid(800) == pytest.approx(1.0, abs=1e-12)


def test_el_logit_no_explota_en_cero_ni_en_uno():
    assert logit(0.0) < -10
    assert logit(1.0) > 10


# --- Encogimiento -----------------------------------------------------------

def test_el_cincuenta_por_ciento_no_se_mueve():
    assert shrink(0.5) == pytest.approx(0.5)


def test_conserva_el_lado():
    assert shrink(0.88) > 0.5
    assert shrink(0.12) < 0.5


def test_acerca_al_cincuenta():
    assert 0.5 < shrink(0.88) < 0.88
    assert 0.12 < shrink(0.12) < 0.5


def test_es_simetrico():
    assert shrink(0.80) + shrink(0.20) == pytest.approx(1.0)


def test_menos_a_encoge_mas():
    assert shrink(0.88, 0.3) < shrink(0.88, 0.6) < shrink(0.88, 0.9) < 0.88


def test_a_igual_a_uno_no_cambia_nada():
    for p in (0.3, 0.5, 0.88):
        assert shrink(p, 1.0) == pytest.approx(p, abs=1e-9)


def test_conserva_el_orden():
    ps = [0.55, 0.62, 0.70, 0.88]
    enc = [shrink(p) for p in ps]
    assert enc == sorted(enc)


def test_nunca_devuelve_certeza():
    assert 0.0 < shrink(1.0) < 1.0
    assert 0.0 < shrink(0.0) < 1.0


def test_rechaza_entradas_invalidas():
    with pytest.raises(ValueError):
        shrink(1.5)
    with pytest.raises(ValueError):
        shrink(0.6, a=0.0)


# --- Mezcla con el mercado --------------------------------------------------

def test_peso_cero_devuelve_el_mercado():
    assert blend_with_market(0.88, 0.60, weight=0.0) == pytest.approx(0.60)


def test_peso_uno_devuelve_el_modelo():
    assert blend_with_market(0.88, 0.60, weight=1.0) == pytest.approx(0.88)


def test_el_peso_por_defecto_pesa_mas_el_mercado():
    assert DEFAULT_MARKET_WEIGHT < 0.5
    r = blend_with_market(0.88, 0.60)
    assert abs(r - 0.60) < abs(r - 0.88)


def test_la_mezcla_rechaza_entradas_invalidas():
    with pytest.raises(ValueError):
        blend_with_market(1.2, 0.5)
    with pytest.raises(ValueError):
        blend_with_market(0.5, 1.2)
    with pytest.raises(ValueError):
        blend_with_market(0.5, 0.5, weight=2.0)


# --- Medir la calibración sobre la jornada real -----------------------------

def test_detecta_la_sobreconfianza_de_la_jornada():
    c = CalibrationCheck(JORNADA)
    assert c.count == 15
    assert c.actual_hits == 7
    assert c.expected_hits == pytest.approx(10.39, abs=0.01)
    assert c.overconfidence > 0.20


def test_el_encogimiento_mejora_el_brier_de_esa_jornada():
    crudo = CalibrationCheck(JORNADA)
    encogido = CalibrationCheck([(shrink(p), w) for p, w in JORNADA])
    assert encogido.brier < crudo.brier


def test_el_encogimiento_reduce_la_sobreconfianza():
    crudo = CalibrationCheck(JORNADA)
    encogido = CalibrationCheck([(shrink(p), w) for p, w in JORNADA])
    assert abs(encogido.overconfidence) < abs(crudo.overconfidence)


def test_el_mejor_a_de_esa_jornada_es_menor_que_uno():
    """Confirma la direccion: los datos piden encoger, no estirar."""
    assert CalibrationCheck(JORNADA).best_shrink() < 1.0


def test_el_brier_de_una_moneda_al_aire_es_un_cuarto():
    assert CalibrationCheck([(0.5, True), (0.5, False)]).brier == pytest.approx(0.25)


def test_un_modelo_perfecto_tiene_brier_cero():
    assert CalibrationCheck([(1.0, True), (0.0, False)]).brier == pytest.approx(0.0)


def test_el_log_loss_castiga_la_certeza_equivocada():
    seguro = CalibrationCheck([(0.99, False)]).log_loss
    prudente = CalibrationCheck([(0.60, False)]).log_loss
    assert seguro > prudente


def test_rechaza_un_lote_vacio_o_invalido():
    with pytest.raises(ValueError):
        CalibrationCheck([])
    with pytest.raises(ValueError):
        CalibrationCheck([(1.5, True)])


def test_el_resumen_trae_las_metricas():
    t = CalibrationCheck(JORNADA).summary()
    assert "Sobreconfianza" in t and "Brier" in t


def test_el_valor_por_defecto_encoge():
    assert 0.0 < DEFAULT_SHRINK < 1.0


# --- La calibracion no puede fabricar valor --------------------------------

def test_la_calibracion_nunca_mejora_una_apuesta():
    """shrink sube todo lo que esta bajo 50%; for_betting no puede."""
    from sportlab.calibration import for_betting, shrink
    for p in (0.01, 0.05, 0.10, 0.20, 0.30, 0.40, 0.49):
        assert shrink(p) > p, "shrink sube la cola baja: por eso existe for_betting"
        assert for_betting(p) <= p


def test_sobre_el_cincuenta_sigue_corrigiendo_la_sobreconfianza():
    from sportlab.calibration import for_betting, shrink
    for p in (0.55, 0.60, 0.70, 0.80, 0.90, 0.99):
        assert for_betting(p) == pytest.approx(shrink(p))
        assert for_betting(p) < p


def test_nunca_sube_en_ningun_punto():
    from sportlab.calibration import for_betting
    for i in range(1, 100):
        p = i / 100
        assert for_betting(p) <= p + 1e-12


def test_el_caso_que_lo_delato():
    """EDM@WSH mas de 8.5 a +450 necesita 18.2%. Crudo ~20%, encogido 34.5%."""
    from sportlab.calibration import for_betting, shrink
    assert shrink(0.20) > 0.30
    assert for_betting(0.20) == pytest.approx(0.20)
