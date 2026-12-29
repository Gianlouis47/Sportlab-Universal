"""Trayectorias de partido: el camino, no solo el resultado final."""
from __future__ import annotations

import random

import pytest

from sportlab.trajectory import (
    LEAGUE_PPP, THREE_SHARE, Band, Trajectory, build_band, run_many,
    simulate_basketball, simulate_hockey,
)


def basket(seed=1, **kw):
    kw.setdefault("expected_home", 115.0)
    kw.setdefault("expected_away", 110.0)
    return simulate_basketball("LOC", "VIS", rng=random.Random(seed), **kw)


def hockey(seed=1, **kw):
    kw.setdefault("expected_home", 3.2)
    kw.setdefault("expected_away", 2.8)
    return simulate_hockey("LOC", "VIS", rng=random.Random(seed), **kw)


# --- Lo que produce una trayectoria ----------------------------------------

def test_el_marcador_solo_sube():
    t = basket()
    for a, b in zip(t.events, t.events[1:]):
        assert b.home_score >= a.home_score
        assert b.away_score >= a.away_score


def test_los_eventos_van_en_orden_de_reloj():
    for t in (basket(), hockey()):
        relojes = [e.clock for e in t.events]
        assert relojes == sorted(relojes)


def test_ningun_evento_pasa_del_tiempo_reglamentario():
    for t in (basket(), hockey()):
        assert all(e.clock <= t.regulation for e in t.events)


def test_cada_evento_suma_los_puntos_que_dice():
    t = basket()
    h = a = 0
    for e in t.events:
        if e.team == "LOC":
            h += e.points
        else:
            a += e.points
        assert (e.home_score, e.away_score) == (h, a)


def test_el_margen_de_un_evento_es_la_resta():
    for e in basket().events:
        assert e.margin == e.home_score - e.away_score


def test_baloncesto_solo_anota_de_2_o_de_3():
    t = basket()
    assert all(e.points in (2, 3) for e in t.events)


def test_hockey_anota_de_a_un_gol():
    t = hockey()
    assert all(e.points == 1 for e in t.events)


# --- Consultar el camino en un minuto --------------------------------------

def test_antes_del_primer_evento_el_margen_es_cero():
    t = basket()
    assert t.margin_at(0.0) == 0
    assert t.total_at(0.0) == 0


def test_al_final_coincide_con_el_marcador_final():
    for t in (basket(), hockey()):
        assert t.margin_at(t.regulation) == t.final_margin
        assert t.total_at(t.regulation) == t.final_total


def test_el_total_nunca_baja_con_el_reloj():
    t = basket()
    previo = 0
    for c in (0, 6, 12, 24, 36, 48):
        actual = t.total_at(c)
        assert actual >= previo
        previo = actual


# --- Que el camino termine donde el modelo analitico dice -------------------

def test_baloncesto_promedia_los_puntos_esperados():
    """Si el camino no termina donde dice el modelo exacto, se contradicen."""
    ts = run_many(simulate_basketball, runs=600, seed=7, home="A", away="B",
                  expected_home=115.0, expected_away=110.0)
    locales = sum(t.final_home for t in ts) / len(ts)
    visitas = sum(t.final_away for t in ts) / len(ts)
    assert locales == pytest.approx(115.0, abs=2.0)
    assert visitas == pytest.approx(110.0, abs=2.0)


def test_hockey_promedia_los_goles_esperados():
    ts = run_many(simulate_hockey, runs=1500, seed=7, home="A", away="B",
                  expected_home=3.2, expected_away=2.8)
    assert sum(t.final_home for t in ts) / len(ts) == pytest.approx(3.2, abs=0.2)
    assert sum(t.final_away for t in ts) / len(ts) == pytest.approx(2.8, abs=0.2)


def test_mas_puntos_esperados_dan_mas_puntos():
    flojo = run_many(simulate_basketball, runs=200, seed=3, home="A", away="B",
                     expected_home=100.0, expected_away=110.0)
    fuerte = run_many(simulate_basketball, runs=200, seed=3, home="A", away="B",
                      expected_home=125.0, expected_away=110.0)
    assert (sum(t.final_home for t in fuerte) / 200
            > sum(t.final_home for t in flojo) / 200)


def test_mas_triples_dan_mas_dispersion():
    """El reparto 2/3 controla lo dentado del camino."""
    pocos = run_many(simulate_basketball, runs=400, seed=5, home="A", away="B",
                     expected_home=115.0, expected_away=110.0, three_share=0.05)
    muchos = run_many(simulate_basketball, runs=400, seed=5, home="A", away="B",
                      expected_home=115.0, expected_away=110.0, three_share=0.70)
    var = lambda ts: (sum((t.final_home - sum(x.final_home for x in ts) / len(ts))**2
                          for t in ts) / len(ts))
    assert var(muchos) > var(pocos)


# --- Reproducibilidad -------------------------------------------------------

def test_la_misma_semilla_da_el_mismo_partido():
    a, b = basket(seed=42), basket(seed=42)
    assert [(e.clock, e.points) for e in a.events] == [(e.clock, e.points) for e in b.events]


def test_semillas_distintas_dan_partidos_distintos():
    a, b = basket(seed=1), basket(seed=2)
    assert a.final_margin != b.final_margin or len(a.events) != len(b.events)


def test_run_many_es_reproducible():
    a = run_many(simulate_hockey, runs=30, seed=9, home="A", away="B",
                 expected_home=3.0, expected_away=3.0)
    b = run_many(simulate_hockey, runs=30, seed=9, home="A", away="B",
                 expected_home=3.0, expected_away=3.0)
    assert [t.final_margin for t in a] == [t.final_margin for t in b]


# --- La banda, que es lo que de verdad se muestra ---------------------------

@pytest.fixture
def banda() -> Band:
    ts = run_many(simulate_basketball, runs=400, seed=11, home="A", away="B",
                  expected_home=115.0, expected_away=110.0)
    return build_band(ts, line=-4.5)


def test_la_banda_contiene_a_la_mediana(banda):
    for lo, med, hi in zip(banda.low_margin, banda.median_margin, banda.high_margin):
        assert lo <= med <= hi


def test_la_banda_se_abre_con_el_tiempo(banda):
    """Al principio todos los caminos estan juntos; al final, separados."""
    ancho = [h - l for l, h in zip(banda.low_margin, banda.high_margin)]
    assert ancho[-1] > ancho[0]


def test_la_banda_arranca_cerca_de_cero(banda):
    assert abs(banda.median_margin[0]) < 5


def test_el_total_mediano_sube_con_el_reloj(banda):
    assert banda.median_total == sorted(banda.median_total)


def test_la_probabilidad_de_cubrir_esta_entre_cero_y_uno(banda):
    assert all(0.0 <= p <= 1.0 for p in banda.cover_probability)


def test_una_linea_mas_favorable_se_cubre_mas_seguido():
    ts = run_many(simulate_basketball, runs=400, seed=11, home="A", away="B",
                  expected_home=115.0, expected_away=110.0)
    facil = build_band(ts, line=+10.5)
    dificil = build_band(ts, line=-10.5)
    assert facil.cover_probability[0] > dificil.cover_probability[0]


def test_cover_at_devuelve_la_probabilidad_del_minuto(banda):
    assert 0.0 <= banda.cover_at(24.0) <= 1.0
    assert banda.cover_at(999.0) == banda.cover_probability[-1]


def test_la_banda_guarda_cuantas_corridas_la_respaldan(banda):
    assert banda.runs == 400


def test_la_banda_rechaza_entradas_vacias():
    with pytest.raises(ValueError):
        build_band([], line=-4.5)


def test_la_banda_rechaza_cero_puntos():
    ts = run_many(simulate_hockey, runs=10, seed=1, home="A", away="B",
                  expected_home=3.0, expected_away=3.0)
    with pytest.raises(ValueError):
        build_band(ts, line=-1.5, points=0)


# --- Guardas ----------------------------------------------------------------

def test_rechaza_posesiones_o_tiempo_invalidos():
    with pytest.raises(ValueError):
        basket(possessions=0)
    with pytest.raises(ValueError):
        basket(regulation=0)
    with pytest.raises(ValueError):
        hockey(regulation=0)


def test_rechaza_cero_corridas():
    with pytest.raises(ValueError):
        run_many(simulate_hockey, runs=0, home="A", away="B",
                 expected_home=3.0, expected_away=3.0)


def test_un_equipo_sin_ataque_no_anota():
    t = simulate_hockey("A", "B", expected_home=3.0, expected_away=0.0,
                        rng=random.Random(1))
    assert t.final_away == 0
