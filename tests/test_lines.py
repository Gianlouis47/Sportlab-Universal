"""Los dos modos de linea: fija de banca fisica y alterna de banca online."""
from __future__ import annotations

import pytest

from sportlab.lines import (
    MIN_OBSERVATIONS, MeasuredError, Playable, Side, assess_line,
    recommend_alternative, required_cushion, two_modes,
)


def err(media: float, n: int = 20, mercado: str = "total") -> MeasuredError:
    return MeasuredError(mean_absolute=media, observations=n, market=mercado)


# --- El error medido lleva su muestra al lado ------------------------------

def test_un_error_con_pocas_observaciones_no_es_confiable():
    assert not err(0.9, n=MIN_OBSERVATIONS - 1).trustworthy
    assert err(0.9, n=MIN_OBSERVATIONS).trustworthy


def test_sin_medicion_suficiente_no_da_veredicto():
    """Los 3 partidos de hoy no alcanzan para afirmar nada."""
    a = assess_line(5.7, 7.5, err(0.9, n=3))
    assert a.playable is Playable.SIN_MEDICION


def test_rechaza_error_o_muestra_invalidos():
    with pytest.raises(ValueError):
        MeasuredError(mean_absolute=-1, observations=10, market="t")
    with pytest.raises(ValueError):
        MeasuredError(mean_absolute=1, observations=-1, market="t")


# --- El lado lo decide la proyeccion ---------------------------------------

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


# --- El caso real de hoy ---------------------------------------------------

def test_el_caso_de_hoy_en_nhl_no_era_jugada_en_banca_fisica():
    """Proyeccion 5.7, linea fija 6.5, error medido 0.9: el colchon era 0.8."""
    a = assess_line(projection=5.7, line=6.5, error=err(0.9))
    assert a.cushion == pytest.approx(0.8)
    assert a.cushion_ratio < 1.0          # el error no cabe
    assert a.playable is Playable.NO


def test_la_misma_proyeccion_con_alterna_si_entra():
    a = assess_line(projection=5.7, line=7.5, error=err(0.9))
    assert a.cushion == pytest.approx(1.8)
    assert a.cushion_ratio == pytest.approx(2.0)
    assert a.playable is Playable.SI


def test_el_caso_de_nba_de_hoy():
    """Proyeccion 226.0, error 5.0. Contra 226.5 el colchon es medio punto."""
    fija = assess_line(226.0, 226.5, err(5.0))
    assert fija.playable is Playable.NO
    alterna = assess_line(226.0, 231.5, err(5.0))
    assert alterna.playable in (Playable.SI, Playable.JUSTO)


# --- Colchon requerido y linea sugerida ------------------------------------

def test_el_colchon_requerido_escala_con_el_error():
    assert required_cushion(err(0.9)) == pytest.approx(0.9)
    assert required_cushion(err(0.9), ratio=2.0) == pytest.approx(1.8)


def test_rechaza_ratio_no_positivo():
    with pytest.raises(ValueError):
        required_cushion(err(0.9), ratio=0)


def test_la_alterna_sugerida_cubre_el_error():
    a = recommend_alternative(projection=5.7, error=err(0.9), side=Side.MENOS, step=1.0)
    assert a.cushion >= 0.9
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
    """NBA se mueve de a 1 punto, NHL de a 1 gol: la linea cae en medios."""
    a = recommend_alternative(226.0, err(5.0), side=Side.MENOS, step=1.0)
    assert (a.line * 2) % 2 == 1          # termina en .5
    assert a.cushion >= 5.0


def test_rechaza_salto_no_positivo():
    with pytest.raises(ValueError):
        recommend_alternative(5.7, err(0.9), step=0.0)


# --- Los dos modos juntos --------------------------------------------------

def test_entrega_los_dos_modos():
    r = two_modes("PHI @ CHI", projection=5.7, error=err(0.9), fixed_line=6.5)
    assert r.fixed is not None
    assert r.fixed.playable is Playable.NO
    assert r.alternative.playable in (Playable.SI, Playable.JUSTO)
    assert r.alternative.line > r.fixed.line


def test_la_alterna_se_calcula_sin_banca_fisica():
    """La linea de papel llega por foto y puede no estar: la alterna no depende de eso."""
    r = two_modes("PHI @ CHI", projection=5.7, error=err(0.9), fixed_line=None)
    assert r.fixed is None
    assert r.alternative.cushion >= 0.9
    assert "sin linea aportada" in r.summary()


def test_el_resumen_nombra_las_dos_bancas():
    texto = two_modes("X @ Y", 5.7, err(0.9), fixed_line=6.5).summary()
    assert "BANCA FISICA" in texto
    assert "BANCA ONLINE" in texto
    assert "Error medido" in texto


def test_el_resumen_dice_cuantos_partidos_respaldan_el_error():
    texto = two_modes("X @ Y", 5.7, err(0.9, n=3), fixed_line=6.5).summary()
    assert "3 partidos" in texto
    assert "sin error medido" in texto
