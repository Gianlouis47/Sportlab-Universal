"""Guardas contra desempacar mal un resultado.

Por qué existe este archivo
---------------------------
El 28-dic-2026 una tupla de tres floats se desempacó al revés: se leyó `under`
donde correspondía `push`. El cálculo no falló, no hubo excepción, y los
números que salieron eran verosímiles — un umbral de rentabilidad del 23% en
vez del 55%. Se detectó solo porque una probabilidad dio 0,0%, que es
imposible; con un número creíble habría pasado.

Las funciones ahora devuelven tuplas con nombre. Estos tests fijan el orden y
los nombres, así que reordenar los campos rompe la prueba en vez de romper el
resultado en silencio.
"""
from __future__ import annotations

import pytest

from sportlab.markets.pricing import NoVigProbabilities, no_vig_probabilities
from sportlab.models.recent_form import RecentBlend
from sportlab.sports.nhl.poisson import (
    MarginCover, TotalProbabilities, TwoWayMoneyline, margin_cover,
    score_matrix, total_goals_probabilities, two_way_moneyline,
)


@pytest.fixture
def matriz():
    return score_matrix(3.2, 2.8, 16)


# --- El caso exacto que fallo ----------------------------------------------

def test_los_campos_del_total_van_en_su_orden(matriz):
    """over, under, push. Reordenarlos rompe aqui y no en produccion."""
    r = total_goals_probabilities(matriz, 6.5)
    assert TotalProbabilities._fields == ("over", "under", "push")
    assert r[0] == r.over and r[1] == r.under and r[2] == r.push


def test_las_tres_del_total_suman_uno(matriz):
    """La identidad que habria delatado el bug sin necesidad de mirar nombres.

    La tolerancia es 1e-6 y no 1e-9 porque la matriz se trunca en 16 goles por
    equipo y deja fuera ~6e-08 de masa. Un desempacado al reves se desvia del
    orden de 0.4, asi que esta tolerancia lo detecta igual.
    """
    for linea in (5.5, 6.0, 6.5, 7.0):
        r = total_goals_probabilities(matriz, linea)
        assert r.over + r.under + r.push == pytest.approx(1.0, abs=1e-6)


def test_la_matriz_truncada_pierde_masa_despreciable(matriz):
    """Documenta la aproximacion: 16 goles por equipo deja fuera menos de 1e-6."""
    masa = matriz.probability(lambda h, a: True)
    assert 1.0 - masa < 1e-6
    assert masa < 1.0


def test_una_linea_con_media_no_puede_empatar(matriz):
    assert total_goals_probabilities(matriz, 6.5).push == pytest.approx(0.0)


def test_una_linea_entera_si_puede_empatar(matriz):
    """En 6.0 el empuje es real y baja el umbral de rentabilidad."""
    assert total_goals_probabilities(matriz, 6.0).push > 0.05


def test_ninguna_de_las_tres_es_cero_ni_uno(matriz):
    """Un 0.0% en un mercado normal fue la senal que delato el error."""
    r = total_goals_probabilities(matriz, 6.5)
    assert 0.0 < r.over < 1.0
    assert 0.0 < r.under < 1.0


def test_mas_linea_baja_el_over_y_sube_el_under(matriz):
    bajo = total_goals_probabilities(matriz, 4.5)
    alto = total_goals_probabilities(matriz, 8.5)
    assert bajo.over > alto.over
    assert bajo.under < alto.under


# --- Los dos lados de un handicap -------------------------------------------

def test_el_handicap_nombra_sus_dos_lados(matriz):
    r = margin_cover(matriz, 2)
    assert MarginCover._fields == ("home_covers", "away_covers")
    assert r.home_covers + r.away_covers == pytest.approx(1.0)


def test_el_local_cubre_menos_cuanto_mas_alto_el_handicap(matriz):
    assert margin_cover(matriz, 1).home_covers > margin_cover(matriz, 3).home_covers


# --- Moneyline a dos vias ---------------------------------------------------

def test_el_moneyline_pone_al_local_primero():
    r = two_way_moneyline(home_win=0.45, draw=0.20)
    assert TwoWayMoneyline._fields == ("home", "away")
    assert r.home == pytest.approx(0.55)   # 0.45 + mitad del empate
    assert r.home + r.away == pytest.approx(1.0)


# --- Sin margen -------------------------------------------------------------

def test_el_devig_conserva_el_orden_de_entrada():
    """side_a es el primero que entro, no el favorito."""
    assert NoVigProbabilities._fields == ("side_a", "side_b")
    r = no_vig_probabilities(-200, +170)
    assert r.side_a > r.side_b          # -200 es el favorito y entro primero
    assert r.side_a + r.side_b == pytest.approx(1.0)


def test_el_devig_invertido_invierte_el_resultado():
    directo = no_vig_probabilities(-200, +170)
    invertido = no_vig_probabilities(+170, -200)
    assert directo.side_a == pytest.approx(invertido.side_b)


def test_el_devig_quita_el_margen():
    """Dos lados a -110 suman 104.8% crudo; sin margen suman 100%."""
    r = no_vig_probabilities(-110, -110)
    assert r.side_a == pytest.approx(0.5)
    assert r.side_a + r.side_b == pytest.approx(1.0)


# --- La funcion que va al reves que todas las demas -------------------------

def test_win_probabilities_avisa_que_el_visitante_va_primero():
    """Unica del motor con el visitante primero. El nombre lo deja ver."""
    from sportlab.simulations.monte_carlo import WinProbabilities
    assert WinProbabilities._fields == ("away", "home")


def test_recent_blend_nombra_ataque_y_defensa():
    assert RecentBlend._fields == ("offense", "defense")


# --- Que sigan siendo tuplas: nada de lo viejo se rompe ---------------------

def test_todo_sigue_desempacandose_como_antes(matriz):
    """La conversion es compatible: el codigo viejo no se rompe."""
    over, under, push = total_goals_probabilities(matriz, 6.5)
    assert over == total_goals_probabilities(matriz, 6.5).over
    a, b = no_vig_probabilities(-110, -110)
    assert a == pytest.approx(0.5)


# --- Series paralelas: el invariante de la banda --------------------------

def _banda(**cambios):
    from sportlab.trajectory import Band
    base = dict(clocks=[0.0, 12.0, 24.0], median_margin=[0.0, 1.0, 2.0],
                low_margin=[-8.0, -7.0, -6.0], high_margin=[8.0, 9.0, 10.0],
                median_total=[0.0, 55.0, 110.0], cover_probability=[0.5, 0.52, 0.55],
                line=-3.5, runs=8000)
    return Band(**{**base, **cambios})


def test_una_banda_coherente_se_construye():
    assert _banda().cover_at(12.0) == pytest.approx(0.52)


@pytest.mark.parametrize("serie", [
    "clocks", "median_margin", "low_margin", "high_margin",
    "median_total", "cover_probability",
])
def test_ninguna_serie_puede_medir_distinto(serie):
    """Si una de las seis se desalinea, construir la banda falla.

    Antes no fallaba: el zip recortaba por la lista corta y cover_at
    devolvia una probabilidad de otro minuto, sin aviso.
    """
    with pytest.raises(ValueError, match="no miden igual"):
        _banda(**{serie: [0.0, 1.0]})


def test_el_error_dice_que_serie_se_desalineo():
    """El mensaje trae los largos, para no tener que adivinar cual fallo."""
    with pytest.raises(ValueError) as e:
        _banda(clocks=[0.0])
    assert "clocks" in str(e.value) and "1" in str(e.value)


def test_una_banda_sin_corridas_no_describe_nada():
    with pytest.raises(ValueError, match="sin corridas"):
        _banda(runs=0)


def test_la_banda_es_inmutable_asi_que_el_invariante_no_caduca():
    """Band es frozen: ninguna serie se puede cambiar tras construirla.

    Por eso comprobar el invariante en __post_init__ basta — no hay un
    momento posterior en que las seis series puedan desalinearse por la via
    normal.
    """
    from dataclasses import FrozenInstanceError
    b = _banda()
    with pytest.raises(FrozenInstanceError):
        b.cover_probability = [0.5, 0.52]


def test_strict_cubre_el_desajuste_que_burla_a_frozen():
    """object.__setattr__ salta la inmutabilidad; strict=True lo detiene igual.

    Es defensa en profundidad, no la guarda principal: por la via normal este
    estado no se alcanza.
    """
    b = _banda()
    object.__setattr__(b, "cover_probability", [0.5, 0.52])
    with pytest.raises(ValueError):
        b.cover_at(99.0)


# --- Handicap por lado: el error de los picks del 28-dic -------------------

def test_el_handicap_se_da_desde_el_local_y_resuelve_los_dos_lados(matriz):
    from sportlab.sports.nhl.poisson import HandicapCover, handicap_cover
    assert HandicapCover._fields == ("home", "away", "push")
    r = handicap_cover(matriz, -1.5)
    assert r.home + r.away + r.push == pytest.approx(1.0, abs=1e-6)


def test_recibir_goles_siempre_cubre_mas_que_darlos(matriz):
    """El que recibe +1.5 cubre mas que el mismo equipo dando -1.5. Si se
    invierten los lados esta desigualdad se da vuelta."""
    from sportlab.sports.nhl.poisson import handicap_cover
    recibe = handicap_cover(matriz, +1.5).home
    da = handicap_cover(matriz, -1.5).home
    assert recibe > da


def test_el_handicap_concuerda_con_margin_cover(matriz):
    """Dar -1.5 es ganar por 2 o mas: las dos funciones deben coincidir."""
    from sportlab.sports.nhl.poisson import handicap_cover, margin_cover
    assert handicap_cover(matriz, -1.5).home == pytest.approx(margin_cover(matriz, 2).home_covers)
    assert handicap_cover(matriz, -2.5).home == pytest.approx(margin_cover(matriz, 3).home_covers)


def test_un_handicap_de_media_no_empata(matriz):
    from sportlab.sports.nhl.poisson import handicap_cover
    assert handicap_cover(matriz, -1.5).push == pytest.approx(0.0)


def test_un_handicap_entero_si_empata(matriz):
    """Con -1.0 el local gana por 1 y empata el handicap."""
    from sportlab.sports.nhl.poisson import handicap_cover
    assert handicap_cover(matriz, -1.0).push > 0.05


def test_el_caso_que_delato_el_error(matriz):
    """+1.5 al que no es favorito no puede dar 24.5%.

    Con la matriz de este fixture (local 3.2, visitante 2.8) el local esta algo
    por delante, asi que el VISITANTE con +1.5 tiene que cubrir holgado.
    """
    from sportlab.sports.nhl.poisson import handicap_cover
    assert handicap_cover(matriz, -1.5).away > 0.60
