import pytest
from sportlab.projection import (AbsenceImpact, TeamForm, nba_absence, nhl_goalie_absence,
                                 nhl_skater_absence, project)

GSW, PHX = TeamForm("GSW", 32, 3610, 3632, True), TeamForm("PHX", 31, 3470, 3525)
NADIE = {"GSW": [], "PHX": []}
L = 112.44


def test_no_se_proyecta_sin_revisar_bajas():
    with pytest.raises(ValueError, match="faltan las bajas de: GSW"):
        project("nba", PHX, GSW, L, absences={"PHX": []})


def test_la_baja_de_curry_mueve_el_partido():
    curry = nba_absence("Curry", 19, 541, 11.8, 0.4, 32)
    con = project("nba", PHX, GSW, L, absences=NADIE)
    sin = project("nba", PHX, GSW, L, absences={"GSW": [curry], "PHX": []})
    assert sin.margin > con.margin + 3 and sin.total < con.total


def test_quien_no_ha_jugado_ya_esta_en_el_promedio():
    assert nba_absence("Butler", 0, 0, 5, 1, 32).scored == 0


def test_dos_lados_suman_uno_y_mas_handicap_cubre_mas():
    for sport, h, a, lg in (("nba", PHX, GSW, L),
                            ("nhl", TeamForm("PHX", 35, 127, 116), TeamForm("GSW", 40, 145, 108), 3.166)):
        p = project(sport, h, a, lg, absences=NADIE)
        assert p.covers("PHX", 0) + p.covers("GSW", 0) == pytest.approx(1, abs=1e-6)
        assert p.covers("PHX", 2.5) > p.covers("PHX", 1.5) > p.covers("PHX", -1.5)
        assert p.over(p.total - 2) > p.over(p.total + 2)


def test_dos_cansados_se_cancelan():
    a = project("nba", TeamForm("PHX", 31, 3470, 3525, True), GSW, L, absences=NADIE)
    b = project("nba", PHX, TeamForm("GSW", 32, 3610, 3632), L, absences=NADIE)
    assert a.margin == pytest.approx(b.margin)


def test_discrepar_del_mercado_bloquea_la_recomendacion():
    p = project("nba", PHX, GSW, L, absences=NADIE, market_handicap=-9.5, prices_observed=True)
    assert not p.provenance.recommendable


def test_porteria_y_patinador():
    peor = nhl_goalie_absence("A", [("A", 800, 60), ("B", 300, 45)])
    assert peor.allowed > 0
    assert nhl_skater_absence("Hagel", 23, 13, 12, 38).scored < 0


def test_equipo_equivocado_falla():
    with pytest.raises(ValueError):
        project("nba", PHX, GSW, L, absences=NADIE).covers("BOS", 1)


def test_red_vacia_baja_el_mas_dos_y_medio():
    # Con Poisson puro un partido parejo de 6.2 goles daba ~85 %; la realidad fue ~80 %.
    from sportlab.projection import CALIBRATION, nhl_final_scores
    d = nhl_final_scores(3.1, 3.1, CALIBRATION["nhl"])
    assert abs(sum(d.values()) - 1) < 1e-9
    assert all(h != a for h, a in d)
    assert 0.79 < sum(p for (h, a), p in d.items() if h - a > -2.5) < 0.82
    assert abs(sum(p * (h + a) for (h, a), p in d.items()) - 6.2) < 0.12
