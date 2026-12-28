"""Valor contra la linea de cierre."""
from __future__ import annotations

import pytest

from sportlab.clv import ClosingComparison, ClosingReport


def comp(taken: int, closing: int, opposite: int | None = None) -> ClosingComparison:
    return ClosingComparison(selection="x", taken_odds=taken,
                             closing_odds=closing, closing_opposite_odds=opposite)


# --- Un pick contra su cierre -----------------------------------------------

def test_mejor_precio_que_el_cierre_es_ganarle():
    c = comp(taken=+110, closing=-110)
    assert c.beat_closing
    assert c.clv_pct > 0


def test_peor_precio_que_el_cierre_es_perder():
    c = comp(taken=-130, closing=-110)
    assert not c.beat_closing
    assert c.clv_pct < 0


def test_mismo_precio_no_es_ganarle():
    c = comp(taken=-110, closing=-110)
    assert not c.beat_closing
    assert c.clv_pct == pytest.approx(0.0)


def test_el_clv_mide_la_mejora_del_pago():
    """+100 paga 2.00, -110 paga 1.909: la mejora es 4.76%."""
    assert comp(+100, -110).clv_pct == pytest.approx(4.76, abs=0.01)


# --- La probabilidad de cierre necesita las dos caras -----------------------

def test_sin_la_cara_opuesta_no_hay_probabilidad():
    """Una sola cara trae el margen adentro y daria un numero inflado."""
    assert comp(+110, -110).closing_probability is None
    assert comp(+110, -110).edge_vs_closing(0.55) is None


def test_con_las_dos_caras_quita_el_margen():
    """Dos lados a -110 suman 104.8%; repartido da 50% por lado."""
    c = comp(taken=+110, closing=-110, opposite=-110)
    assert c.closing_probability == pytest.approx(0.5, abs=1e-9)


def test_la_ventaja_contra_el_cierre_sale_en_puntos():
    c = comp(taken=+110, closing=-110, opposite=-110)
    assert c.edge_vs_closing(0.58) == pytest.approx(8.0, abs=1e-6)


def test_un_modelo_por_debajo_del_cierre_da_ventaja_negativa():
    c = comp(taken=+110, closing=-110, opposite=-110)
    assert c.edge_vs_closing(0.45) < 0


def test_el_cierre_desparejo_mueve_la_probabilidad():
    favorito = comp(taken=-200, closing=-200, opposite=+170)
    assert favorito.closing_probability > 0.6


# --- El informe -------------------------------------------------------------

def test_cuenta_cuantos_le_ganan_al_cierre():
    r = ClosingReport([comp(+110, -110), comp(+120, -110), comp(-130, -110)])
    assert r.count == 3
    assert r.beat_rate == pytest.approx(2 / 3)


def test_el_promedio_es_el_promedio():
    r = ClosingReport([comp(+100, -110), comp(+100, -110)])
    assert r.average_clv == pytest.approx(comp(+100, -110).clv_pct)


def test_con_pocos_picks_no_afirma_nada():
    """19 picks no alcanzan ni para el CLV, que es lo que converge rapido."""
    r = ClosingReport([comp(+150, -110) for _ in range(19)])
    assert "muestra insuficiente" in r.verdict
    assert "19" in r.verdict


def test_con_muestra_suficiente_y_buen_clv_lo_dice():
    r = ClosingReport([comp(+150, -110) for _ in range(20)])
    assert "le gana al cierre" in r.verdict


def test_con_muestra_suficiente_y_mal_clv_lo_dice():
    r = ClosingReport([comp(-150, -110) for _ in range(20)])
    assert "suerte, no ventaja" in r.verdict


def test_empatar_con_el_cierre_no_es_ventaja():
    r = ClosingReport([comp(-110, -110) for _ in range(20)])
    assert "sin ventaja demostrable" in r.verdict


def test_un_informe_vacio_no_promedia():
    """Comprueba el mensaje, no solo el tipo.

    Sin la guarda explicita, mean([]) lanza StatisticsError, que hereda de
    ValueError: un pytest.raises(ValueError) a secas pasa igual y no
    distingue la guarda de dominio del error incidental de la libreria.
    """
    vacio = ClosingReport([])
    for leer in (lambda: vacio.average_clv, lambda: vacio.beat_rate):
        with pytest.raises(ValueError, match="no comparisons"):
            leer()


def test_el_resumen_trae_el_veredicto():
    r = ClosingReport([comp(+150, -110) for _ in range(20)])
    assert "Veredicto" in r.summary()
    assert "Promedio" in r.summary()
