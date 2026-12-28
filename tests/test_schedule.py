"""Pruebas del ajuste por calendario.

El caso que motivo el modulo: Edmonton jugo en Columbus el 27-dic-2026 y en
Washington el 28 — espalda con espalda, de visitante, cambiando de ciudad — y el
motor le dio +15.5 puntos de ventaja en el total porque no tenia ningun termino
de descanso.
"""
from __future__ import annotations

import pytest

from sportlab.schedule import (
    ALTITUDE_HOME_PREMIUM, B2B_GOALS_SCORED_PENALTY, B2B_MARGIN_PENALTY,
    BACKUP_GOALS_AGAINST, BACKUP_START_PROBABILITY, GoalEdge, RestEdge, TeamSchedule,
    altitude_bonus, analyze, goal_edge, rest_edge,
)

LOCAL = TeamSchedule(is_home=True)
LOCAL_CANSADO = TeamSchedule(back_to_back=True, is_home=True)
VISITA = TeamSchedule()
VISITA_CANSADA = TeamSchedule(back_to_back=True)


# --- Lo que define el diseño: es un diferencial, y se conserva -------------

def test_dos_equipos_igual_de_cansados_no_inclinan_el_partido():
    """El hallazgo que manda: con los dos en espalda con espalda vuelve a 50/50.

    Si se castigara a cada equipo por separado con castigos distintos, este caso
    daria una ventaja inventada. Por eso el castigo es simetrico.
    """
    assert rest_edge(LOCAL_CANSADO, VISITA_CANSADA).margin_shift == pytest.approx(0.0)
    assert analyze(LOCAL_CANSADO, VISITA_CANSADA).margin_shift == pytest.approx(0.0)


def test_el_caso_desigual_vale_el_castigo_entero():
    assert rest_edge(LOCAL, VISITA_CANSADA).margin_shift == pytest.approx(B2B_MARGIN_PENALTY)
    assert rest_edge(LOCAL_CANSADO, VISITA).margin_shift == pytest.approx(-B2B_MARGIN_PENALTY)


def test_el_efecto_es_espejo():
    """Lo que pierde el cansado es exactamente lo que gana el descansado."""
    a = rest_edge(LOCAL, VISITA_CANSADA).margin_shift
    b = rest_edge(LOCAL_CANSADO, VISITA).margin_shift
    assert a == pytest.approx(-b)


def test_sin_nadie_cansado_no_hay_ajuste():
    r = analyze(LOCAL, VISITA)
    assert r.margin_shift == pytest.approx(0.0)
    assert r.notes == []


def test_la_nota_no_puede_contradecir_al_numero():
    """Un bug real de la primera version: decia 'no inclina nada' y devolvia +1.5."""
    for local, visita in ((LOCAL_CANSADO, VISITA_CANSADA), (LOCAL, VISITA)):
        r = analyze(local, visita)
        if any("no inclina nada" in n for n in r.notes):
            assert r.margin_shift == pytest.approx(0.0)


def test_los_lados_van_con_nombre():
    assert RestEdge._fields == ("home_points", "away_points")
    assert GoalEdge._fields == ("home_goals", "away_goals")


# --- NHL: fatiga y porteria son dos cosas distintas ------------------------

def test_el_cansado_anota_menos_y_su_rival_anota_mas():
    """EDM@WSH: Edmonton en segunda noche de viaje."""
    e = goal_edge(LOCAL, VISITA_CANSADA)
    assert e.away_goals == pytest.approx(-B2B_GOALS_SCORED_PENALTY)
    assert e.home_goals == pytest.approx(BACKUP_GOALS_AGAINST * BACKUP_START_PROBABILITY)


def test_una_espalda_con_espalda_mueve_el_margen_mucho_mas_que_el_total():
    """Los dos efectos casi se cancelan en el total y se suman en el margen.

    El cansado anota ~0.20 menos y su rival ~0.22 mas contra el suplente: el
    total apenas se mueve. Pero el margen se mueve por los dos lados a la vez.
    """
    e = goal_edge(LOCAL, VISITA_CANSADA)
    total = e.home_goals + e.away_goals
    margen = e.home_goals - e.away_goals
    assert abs(total) < 0.1
    assert margen > 0.4


def test_la_porteria_se_pondera_por_la_probabilidad_del_suplente():
    """No se asume que arranca el suplente: se pondera."""
    seguro = goal_edge(LOCAL, VISITA_CANSADA, backup_probability=1.0)
    nunca = goal_edge(LOCAL, VISITA_CANSADA, backup_probability=0.0)
    assert seguro.home_goals == pytest.approx(BACKUP_GOALS_AGAINST)
    assert nunca.home_goals == pytest.approx(0.0)
    assert nunca.away_goals == pytest.approx(-B2B_GOALS_SCORED_PENALTY)


@pytest.mark.parametrize("mala", [-0.1, 1.1])
def test_una_probabilidad_imposible_de_suplente_se_rechaza(mala):
    with pytest.raises(ValueError, match="entre 0 y 1"):
        goal_edge(LOCAL, VISITA_CANSADA, backup_probability=mala)


def test_con_los_dos_cansados_los_goles_tambien_se_compensan():
    e = goal_edge(LOCAL_CANSADO, VISITA_CANSADA)
    assert e.home_goals == pytest.approx(e.away_goals)


# --- Altitud ---------------------------------------------------------------

def test_solo_las_sedes_con_evidencia_propia_tienen_premio():
    assert altitude_bonus("DEN", 1.92) == pytest.approx(1.92 * ALTITUDE_HOME_PREMIUM)
    assert altitude_bonus("UTA", 1.92) > 0
    assert altitude_bonus("BOS", 1.92) == 0.0
    assert altitude_bonus("phx", 1.92) == 0.0


def test_el_premio_es_el_añadido_no_la_ventaja_entera():
    """Devolver el total invitaria a sumarlo dos veces."""
    assert altitude_bonus("DEN", 1.92) < 1.92


def test_denver_recibe_la_altura_y_la_nota_lo_dice():
    r = analyze(LOCAL, VISITA, venue="DEN", base_home_advantage=1.92)
    assert r.margin_shift > 0
    assert any("altura" in n for n in r.notes)


def test_la_altura_y_el_descanso_se_suman():
    """MIN@DEN con Minnesota en segunda noche: los dos efectos van al local."""
    r = analyze(LOCAL, VISITA_CANSADA, venue="DEN", base_home_advantage=1.92)
    assert r.margin_shift == pytest.approx(B2B_MARGIN_PENALTY + 1.92 * ALTITUDE_HOME_PREMIUM)
    assert len(r.notes) == 2


def test_sin_sede_declarada_no_se_inventa_altura():
    assert analyze(LOCAL, VISITA, base_home_advantage=1.92).margin_shift == pytest.approx(0.0)
