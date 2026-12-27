"""Enfrentamiento por facetas, agnóstico del deporte."""
from __future__ import annotations

import pytest

from sportlab.matchup import (
    DECISIVE_SIGMAS, MIN_GAMES, Facet, MatchupReport, Risk, UnitRate, Verdict,
    analyze_matchup, resolve_facet,
)


def unidad(games: int, per_game: float, dispersion: float | None = None) -> UnitRate:
    return UnitRate(games=games, per_game=per_game, dispersion=dispersion)


# --- UnitRate ---------------------------------------------------------------

def test_el_error_cae_con_la_raiz_de_los_partidos():
    pocos, muchos = unidad(4, 3.0), unidad(64, 3.0)
    assert pocos.standard_error == pytest.approx(muchos.standard_error * 4)


def test_sin_partidos_el_error_es_infinito():
    assert unidad(0, 3.0).standard_error == float("inf")


def test_usa_poisson_solo_si_no_le_dan_dispersion():
    from math import sqrt
    conteo = unidad(16, 4.0)
    assert conteo.standard_error == pytest.approx(sqrt(4.0) / sqrt(16))
    yardas = unidad(16, 240.0, dispersion=70.0)
    assert yardas.standard_error == pytest.approx(70.0 / sqrt(16))


def test_una_unidad_con_pocos_partidos_no_es_confiable():
    assert not unidad(MIN_GAMES - 1, 3.0).reliable
    assert unidad(MIN_GAMES, 3.0).reliable


def test_rechaza_valores_imposibles():
    with pytest.raises(ValueError):
        UnitRate(games=-1, per_game=3.0)
    with pytest.raises(ValueError):
        UnitRate(games=10, per_game=-1.0)
    with pytest.raises(ValueError):
        UnitRate(games=10, per_game=3.0, dispersion=-1.0)


# --- Resolución de una faceta -----------------------------------------------

def test_defensa_floja_sube_la_produccion_esperada():
    """Enfrentar a quien concede más que la liga produce más."""
    f = Facet("pase", unidad(16, 240, 70), unidad(16, 280, 70), league_average=220)
    r = resolve_facet(f)
    assert r.expected > r.baseline
    assert r.edge > 0


def test_defensa_dura_baja_la_produccion_esperada():
    f = Facet("pase", unidad(16, 240, 70), unidad(16, 174, 50), league_average=220)
    r = resolve_facet(f)
    assert r.expected < r.baseline
    assert r.edge < 0


def test_defensa_promedio_no_mueve_nada():
    """Factor defensivo igual a 1: la producción esperada es la propia."""
    f = Facet("pase", unidad(16, 240, 70), unidad(16, 220, 70), league_average=220)
    r = resolve_facet(f)
    assert r.expected == pytest.approx(r.baseline)
    assert r.verdict is Verdict.PAREJO


def test_la_formula_es_la_misma_del_libro_poisson():
    """ataque x (concedido del rival / promedio liga). Sin trucos."""
    f = Facet("goles", unidad(40, 3.5), unidad(40, 2.8), league_average=3.1)
    r = resolve_facet(f)
    assert r.expected == pytest.approx(3.5 * (2.8 / 3.1))


# --- La regla del ruido, que es el punto del módulo -------------------------

def test_una_ventaja_grande_con_poca_muestra_no_cuenta():
    """El error que medí hoy en NHL: diferencias de 1.3 sigmas que parecen reales."""
    f = Facet("pase", unidad(7, 240, 70), unidad(7, 174, 70), league_average=220)
    r = resolve_facet(f)
    assert r.edge < -50          # la diferencia bruta es enorme
    assert r.sigmas < DECISIVE_SIGMAS
    assert r.verdict is Verdict.PAREJO   # y aun así no se cuenta


def test_la_misma_ventaja_con_mucha_muestra_si_cuenta():
    """Mismas tasas, más partidos: la señal emerge del ruido."""
    f = Facet("pase", unidad(162, 240, 70), unidad(162, 174, 70), league_average=220)
    r = resolve_facet(f)
    assert r.sigmas > DECISIVE_SIGMAS
    assert r.verdict is Verdict.DEFENSOR


def test_mas_muestra_siempre_da_mas_sigmas():
    base = lambda n: resolve_facet(
        Facet("pase", unidad(n, 240, 70), unidad(n, 190, 70), league_average=220))
    assert base(64).sigmas > base(16).sigmas > base(4).sigmas


def test_el_umbral_es_ajustable():
    f = Facet("pase", unidad(20, 240, 70), unidad(20, 190, 70), league_average=220)
    assert resolve_facet(f, decisive_sigmas=0.5).decisive
    assert not resolve_facet(f, decisive_sigmas=9.0).decisive


def test_muestra_por_debajo_del_minimo_devuelve_sin_datos():
    """La regla del suplente: dos aperturas no son un promedio."""
    f = Facet("pase", unidad(2, 240, 70), unidad(16, 220, 70), league_average=220)
    assert resolve_facet(f).verdict is Verdict.SIN_DATOS


# --- El informe completo ----------------------------------------------------

@pytest.fixture
def facetas_mixtas() -> list[Facet]:
    return [
        Facet("pase", unidad(162, 250, 60), unidad(162, 174, 60), league_average=220),
        Facet("carrera", unidad(162, 130, 40), unidad(162, 150, 40), league_average=120),
        Facet("zona roja", unidad(162, 0.60, 0.20), unidad(162, 0.60, 0.20), league_average=0.60),
    ]


def test_el_guion_sale_de_las_facetas_no_al_reves(facetas_mixtas):
    """El defecto del reel: narrativa primero, simulación de adorno al final."""
    rep = analyze_matchup("Minnesota", "New England", facetas_mixtas)
    guion = rep.script()
    assert "New England" in guion and "pase" in guion       # la defensa frena el pase
    assert "Minnesota" in guion and "carrera" in guion      # el ataque impone la carrera
    assert "zona roja" not in guion                         # parejo, no entra al guion


def test_una_faceta_sin_datos_se_vuelve_riesgo():
    facets = [Facet("pase", unidad(1, 250, 60), unidad(16, 174, 60), league_average=220)]
    rep = analyze_matchup("A", "B", facets)
    assert rep.risks
    assert not rep.forecastable
    assert rep.script() == "SIN PRONOSTICO"


def test_un_riesgo_explicito_bloquea_el_pronostico(facetas_mixtas):
    """Paso cinco del método: si hay hueco grave, no hay pronóstico."""
    rep = analyze_matchup("A", "B", facetas_mixtas,
                          risks=[Risk("quarterback", "titular descartado")])
    assert not rep.forecastable
    assert rep.script() == "SIN PRONOSTICO"
    assert "riesgo abierto" in rep.summary()


def test_sin_riesgos_y_con_facetas_decididas_si_hay_pronostico(facetas_mixtas):
    rep = analyze_matchup("A", "B", facetas_mixtas)
    assert rep.forecastable


def test_todas_parejas_no_da_pronostico():
    facets = [Facet("pase", unidad(20, 220, 70), unidad(20, 220, 70), league_average=220)]
    rep = analyze_matchup("A", "B", facets)
    assert not rep.forecastable
    assert "Ninguna faceta" in rep.script()


def test_la_ventaja_neta_ignora_las_facetas_parejas(facetas_mixtas):
    rep = analyze_matchup("A", "B", facetas_mixtas)
    suma_decididas = sum(f.edge * f.weight for f in rep.facets if f.decisive)
    assert rep.net_advantage == pytest.approx(suma_decididas)
    assert all(f.verdict is not Verdict.PAREJO
               for f in rep.facets if f.edge * f.weight in (rep.net_advantage,) and f.decisive)


def test_el_peso_escala_la_ventaja_neta():
    base = [Facet("pase", unidad(162, 250, 60), unidad(162, 174, 60), league_average=220, weight=1.0)]
    doble = [Facet("pase", unidad(162, 250, 60), unidad(162, 174, 60), league_average=220, weight=2.0)]
    assert (analyze_matchup("A", "B", doble).net_advantage
            == pytest.approx(2 * analyze_matchup("A", "B", base).net_advantage))


def test_informe_vacio_no_es_pronosticable():
    assert not MatchupReport("A", "B").forecastable


def test_rechaza_configuracion_invalida():
    with pytest.raises(ValueError):
        Facet("x", unidad(16, 1.0), unidad(16, 1.0), league_average=0)
    with pytest.raises(ValueError):
        Facet("x", unidad(16, 1.0), unidad(16, 1.0), league_average=1.0, weight=-1)


# --- Que de verdad sirva para los cuatro deportes ---------------------------

def test_sirve_para_mlb_con_carreras():
    f = Facet("carreras", unidad(162, 4.6), unidad(162, 3.9), league_average=4.4)
    r = resolve_facet(f)
    assert r.expected == pytest.approx(4.6 * (3.9 / 4.4))
    assert r.verdict is not Verdict.SIN_DATOS


def test_sirve_para_nhl_con_goles():
    f = Facet("goles", unidad(40, 3.2), unidad(40, 2.6), league_average=3.1)
    assert resolve_facet(f).verdict is not Verdict.SIN_DATOS


def test_sirve_para_nba_con_puntos():
    f = Facet("puntos", unidad(30, 115.0, 12.5), unidad(30, 105.0, 12.5), league_average=112.5)
    assert resolve_facet(f).verdict is not Verdict.SIN_DATOS


def test_sirve_para_nfl_con_yardas():
    f = Facet("yardas pase", unidad(15, 250.0, 70.0), unidad(15, 174.0, 70.0), league_average=220.0)
    assert resolve_facet(f).verdict is not Verdict.SIN_DATOS


def test_distingue_riesgo_abierto_de_ninguna_faceta_decidida():
    """Dos razones distintas para no pronosticar, y el informe no las confunde."""
    parejo = analyze_matchup("A", "B", [
        Facet("pase", unidad(20, 220, 70), unidad(20, 220, 70), league_average=220)])
    con_riesgo = analyze_matchup("A", "B", [
        Facet("pase", unidad(162, 250, 60), unidad(162, 174, 60), league_average=220)],
        risks=[Risk("qb", "titular descartado")])
    assert "ninguna faceta decide" in parejo.summary()
    assert "riesgo abierto" in con_riesgo.summary()
