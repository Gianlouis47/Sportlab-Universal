"""Pruebas de la escalera de líneas."""
import pytest

from sportlab.markets import Rung, best_rung, build_ladder, format_ladder, safest_rung

# EDM vs UTA del 19-dic: probabilidades del modelo Poisson por peldaño
EDM = {-3.5: 0.161, -2.5: 0.273, -1.5: 0.417, 1.5: 0.839, 2.5: 0.917, 3.5: 0.962}
CUOTAS = {-3.5: 750, -2.5: 350, -1.5: 210, 1.5: -300, 2.5: -650, 3.5: -2000}


def _ladder(quotes=None):
    return build_ladder(lambda ln: EDM[ln], sorted(EDM), quotes=quotes)


def test_la_escalera_existe_sin_ninguna_casa():
    """El modelo da la probabilidad de cada peldaño sin consultar precios."""
    esc = _ladder()
    assert len(esc) == 6
    assert all(r.odds is None and r.edge is None for r in esc)
    assert all(r.fair != 0 for r in esc), "la cuota justa sale solo del modelo"


def test_la_probabilidad_crece_con_la_linea():
    esc = _ladder()
    probs = [r.probability for r in esc]
    assert probs == sorted(probs)


def test_sin_cuotas_no_hay_mejor_peldano():
    """Sin precio no se puede decidir: ese es el limite real del modelo solo."""
    assert best_rung(_ladder()) is None


def test_con_cuotas_elige_el_de_mas_margen():
    b = best_rung(_ladder(CUOTAS))
    assert b is not None and b.line == -1.5
    assert b.edge == pytest.approx(9.4, abs=0.3)


def test_el_mas_seguro_es_distinto_del_de_mas_margen():
    esc = _ladder(CUOTAS)
    b, s = best_rung(esc), safest_rung(esc)
    assert s.probability > b.probability
    assert s.edge >= 3.0, "el seguro sigue necesitando margen, no solo probabilidad"


def test_el_peldano_sin_margen_se_descarta():
    """+3.5 a -2000 paga tan poco que el margen casi desaparece."""
    esc = _ladder(CUOTAS)
    rung = next(r for r in esc if r.line == 3.5)
    assert rung.edge < 3.0
    assert safest_rung(esc).line != 3.5


def test_misma_probabilidad_distinto_precio_cambia_todo():
    """41.7% es ganancia a +210 y perdida a +130."""
    bueno = Rung(-1.5, 0.417, odds=210)
    malo = Rung(-1.5, 0.417, odds=130)
    assert bueno.value > 0 and malo.value < 0


def test_la_tabla_se_puede_imprimir_sin_cuotas():
    salida = format_ladder(_ladder(), "EDM")
    assert "P modelo" in salida and "—" in salida
