"""Los dos modos de linea: fija de banca fisica y alterna de banca online."""
from __future__ import annotations

import pytest

from sportlab.lines import (
    CONFIDENCE_Z, MeasuredError, Playable, Side, assess_line,
    recommend_alternative, required_cushion, two_modes,
)


def err(media: float, n: int = 20, mercado: str = "total") -> MeasuredError:
    return MeasuredError(mean_absolute=media, observations=n, market=mercado)


# --- La incertidumbre de haber medido el error ------------------------------

def test_la_inflacion_cae_con_la_raiz_de_las_observaciones():
    """Degradacion continua, sin saltos arbitrarios por umbral."""
    from math import sqrt
    for n in (3, 10, 20, 50, 200):
        assert err(1.0, n=n).inflation == pytest.approx(1 + CONFIDENCE_Z / sqrt(n))


def test_mas_observaciones_exigen_menos_colchon():
    assert err(0.9, n=3).upper_bound > err(0.9, n=20).upper_bound > err(0.9, n=200).upper_bound


def test_la_cota_nunca_queda_debajo_del_error_medido():
    """Conservadora por construccion: la inflacion nunca baja de 1."""
    for n in (1, 5, 50, 10_000):
        e = err(0.9, n=n)
        assert e.inflation >= 1.0
        assert e.upper_bound >= e.mean_absolute


def test_la_cota_converge_al_error_con_muchisima_muestra():
    e = err(0.9, n=1_000_000)
    assert e.upper_bound == pytest.approx(0.9, abs=0.01)


def test_sin_ninguna_observacion_no_hay_medicion():
    e = err(0.9, n=0)
    assert not e.measured
    assert e.inflation == float("inf")


def test_no_hay_salto_brusco_entre_nueve_y_diez_observaciones():
    """El defecto que esto corrige: antes 9 no decia nada y 10 hablaba seguro."""
    a, b = err(0.9, n=9), err(0.9, n=10)
    assert abs(a.upper_bound - b.upper_bound) < 0.1
    assert a.measured and b.measured


def test_rechaza_error_o_muestra_invalidos():
    with pytest.raises(ValueError):
        MeasuredError(mean_absolute=-1, observations=10, market="t")
    with pytest.raises(ValueError):
        MeasuredError(mean_absolute=1, observations=-1, market="t")


# --- El lado lo decide la proyeccion ----------------------------------------

def test_proyeccion_debajo_de_la_linea_es_menos():
    a = assess_line(projection=5.7, line=6.5, error=err(0.9))
    assert a.side is Side.MENOS
    assert a.cushion == pytest.approx(0.8)


def test_proyeccion_encima_de_la_linea_es_mas():
    a = assess_line(projection=7.8, line=6.5, error=err(0.9))
    assert a.side is Side.MAS
    assert a.cushion == pytest.approx(1.3)


def test_linea_igual_a_la_proyeccion_da_colchon_cero():
    a = assess_line(projection=6.5, line=6.5, error=err(0.9))
    assert a.cushion == pytest.approx(0.0)
    assert a.playable is Playable.NO


# --- El caso real de hoy ----------------------------------------------------

def test_el_caso_de_hoy_no_era_jugada_en_banca_fisica():
    """Proyeccion 5.7, linea fija 6.5: colchon 0.8 contra un error medido de 0.9."""
    a = assess_line(projection=5.7, line=6.5, error=err(0.9, n=3))
    assert a.cushion == pytest.approx(0.8)
    assert a.cushion_ratio < 1.0
    assert a.playable is Playable.NO


def test_con_tres_partidos_la_alterna_se_aleja_mas():
    """Misma proyeccion y mismo error medido, pero muestra corta pide mas colchon."""
    corta = recommend_alternative(5.7, err(0.9, n=3), step=1.0)
    larga = recommend_alternative(5.7, err(0.9, n=200), step=1.0)
    assert corta.line >= larga.line


def test_el_caso_de_nba_de_hoy():
    fija = assess_line(226.0, 226.5, err(5.0, n=3))
    assert fija.playable is Playable.NO
    amplia = assess_line(226.0, 241.5, err(5.0, n=3))
    assert amplia.playable is Playable.SI


# --- Colchon requerido y linea sugerida -------------------------------------

def test_el_colchon_requerido_usa_la_cota_no_el_promedio():
    e = err(0.9, n=20)
    assert required_cushion(e) == pytest.approx(e.upper_bound)
    assert required_cushion(e) > e.mean_absolute


def test_el_colchon_requerido_escala_con_el_ratio():
    e = err(0.9, n=20)
    assert required_cushion(e, ratio=2.0) == pytest.approx(2 * required_cushion(e))


def test_rechaza_ratio_no_positivo():
    with pytest.raises(ValueError):
        required_cushion(err(0.9), ratio=0)


def test_no_dimensiona_colchon_sin_ninguna_medicion():
    with pytest.raises(ValueError):
        required_cushion(err(0.9, n=0))


def test_la_alterna_sugerida_cubre_el_error_tolerable():
    e = err(0.9, n=20)
    a = recommend_alternative(projection=5.7, error=e, side=Side.MENOS, step=1.0)
    assert a.cushion >= e.upper_bound
    assert a.playable in (Playable.SI, Playable.JUSTO)


def test_la_alterna_de_menos_queda_por_encima_de_la_proyeccion():
    a = recommend_alternative(5.7, err(0.9), side=Side.MENOS, step=1.0)
    assert a.line > 5.7
    assert a.side is Side.MENOS


def test_la_alterna_de_mas_queda_por_debajo():
    a = recommend_alternative(7.8, err(0.9), side=Side.MAS, step=1.0)
    assert a.line < 7.8
    assert a.side is Side.MAS


def test_mas_error_empuja_la_linea_mas_lejos():
    poco = recommend_alternative(5.7, err(0.5), side=Side.MENOS, step=1.0)
    mucho = recommend_alternative(5.7, err(2.5), side=Side.MENOS, step=1.0)
    assert mucho.line > poco.line


def test_el_salto_de_la_escalera_se_respeta():
    a = recommend_alternative(226.0, err(5.0), side=Side.MENOS, step=1.0)
    assert (a.line * 2) % 2 == 1
    assert a.cushion >= err(5.0).upper_bound


def test_rechaza_salto_no_positivo():
    with pytest.raises(ValueError):
        recommend_alternative(5.7, err(0.9), step=0.0)


# --- Los dos modos juntos ---------------------------------------------------

def test_entrega_los_dos_modos():
    r = two_modes("PHI @ CHI", projection=5.7, error=err(0.9, n=20), fixed_line=6.5)
    assert r.fixed is not None and r.alternative is not None
    assert r.fixed.playable is Playable.NO
    assert r.alternative.playable in (Playable.SI, Playable.JUSTO)
    assert r.alternative.line > r.fixed.line


def test_la_alterna_se_calcula_sin_banca_fisica():
    """La linea de papel llega por foto y puede no estar."""
    r = two_modes("PHI @ CHI", projection=5.7, error=err(0.9), fixed_line=None)
    assert r.fixed is None
    assert r.alternative is not None
    assert "sin linea aportada" in r.summary()


def test_sin_ninguna_medicion_no_sugiere_alterna():
    r = two_modes("X @ Y", 5.7, err(0.9, n=0), fixed_line=6.5)
    assert r.alternative is None
    assert r.fixed.playable is Playable.SIN_DATOS
    assert "sin ninguna medicion" in r.summary()


def test_el_resumen_nombra_las_dos_bancas():
    texto = two_modes("X @ Y", 5.7, err(0.9), fixed_line=6.5).summary()
    assert "BANCA FISICA" in texto
    assert "BANCA ONLINE" in texto


def test_el_resumen_muestra_la_inflacion_por_muestra_corta():
    texto = two_modes("X @ Y", 5.7, err(0.9, n=3), fixed_line=6.5).summary()
    assert "3 partidos" in texto
    assert "Error a tolerar" in texto
    assert "muestra corta" in texto
