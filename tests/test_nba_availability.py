"""Pruebas del ajuste por bajas de la NBA.

El caso de regresión usa Orlando @ Atlanta del 19-dic-2026, cuyo resultado real
se conoce: Atlanta 99 - Orlando 91, total 190. El mercado cerró en 217.5.
"""
import pytest

from sportlab.sports.nba.availability import (
    BASE_ORTG, MAX_MIN, TEAM_MINUTES, USAGE_MINUTES, PlayerLine, calibration_error,
    efficiency_after_usage, estimate_usage, project_team, redistribute_minutes,
)

P = PlayerLine

ORL = [
    P("Franz Wagner", 23, 35.6, 24.7, 6.8, 7.7), P("Paolo Banchero", 2, 34.0, 24.5, 6.5, 7.5),
    P("Desmond Bane", 24, 34.1, 18.9, 3.6, 3.0), P("Tristan da Silva", 23, 29.7, 14.1, 3.6, 1.6),
    P("Anthony Black", 21, 31.2, 13.7, 5.0, 5.2), P("Wendell Carter Jr.", 25, 31.5, 12.1, 8.8, 1.4),
    P("Kevin Porter Jr.", 6, 17.8, 11.3, 4.0, 2.7), P("Jalen Suggs", 17, 28.1, 10.5, 5.4, 4.7),
    P("Goga Bitadze", 23, 18.0, 5.5, 5.6, 0.9), P("Jevon Carter", 20, 13.4, 4.8, 1.1, 1.6),
    P("Jase Richardson", 18, 14.8, 4.4, 1.3, 1.7), P("Nikola Vucevic", 22, 12.5, 4.2, 3.6, 1.1),
    P("Jamal Cain", 20, 12.5, 3.9, 2.2, 0.3), P("Alex Morales", 13, 9.1, 1.3, 1.6, 0.6),
]
ATL = [
    P("Nickeil Alexander-Walker", 26, 31.8, 20.7, 3.3, 2.9), P("Jalen Johnson", 21, 33.0, 19.7, 8.9, 6.2),
    P("CJ McCollum", 14, 26.4, 14.5, 3.1, 3.9), P("Onyeka Okongwu", 26, 30.7, 14.4, 7.9, 2.6),
    P("Aaron Wiggins", 26, 25.7, 13.7, 3.3, 2.2), P("Luguentz Dort", 24, 25.0, 9.7, 3.1, 1.4),
    P("Dyson Daniels", 26, 32.4, 9.5, 8.3, 5.8), P("Corey Kispert", 19, 15.3, 9.4, 2.9, 1.1),
    P("Kingston Flemings", 22, 25.0, 8.4, 3.0, 5.0), P("Jock Landale", 13, 15.1, 7.2, 4.6, 1.4),
    P("Zuby Ejiofor", 20, 14.9, 5.4, 3.7, 1.2), P("RayJ Dennis", 6, 7.8, 4.2, 1.8, 2.0),
    P("Asa Newell", 5, 11.0, 3.6, 2.6, 1.0), P("Dorian Finney-Smith", 7, 4.0, 0.7, 0.7, 0.3),
]
ORL_OUT = {"Franz Wagner", "Paolo Banchero"}
ATL_OUT = {"Jalen Johnson", "CJ McCollum", "Aaron Wiggins", "Asa Newell", "Dorian Finney-Smith"}


def test_minutes_sum_to_team_total():
    mins = redistribute_minutes([p for p in ORL if p.name not in ORL_OUT])
    assert sum(mins.values()) == pytest.approx(TEAM_MINUTES, abs=0.5)


def test_no_player_exceeds_cap():
    mins = redistribute_minutes([p for p in ATL if p.name not in ATL_OUT])
    assert max(mins.values()) <= MAX_MIN + 1e-9


def test_full_roster_reproduces_team_scoring():
    """Con el roster completo el metodo debe quedar cerca del PPG real del equipo."""
    assert abs(calibration_error(ATL, 114.4)) < 3.0


def test_absences_lower_the_projection():
    full = project_team(ORL, set()).total
    adjusted = project_team(ORL, ORL_OUT).total
    assert adjusted < full


def test_regression_orl_atl_total_beat_the_market():
    """19-dic-2026: real 190 puntos, mercado 217.5.

    Corre en modo SOLO MINUTOS, porque de estos rosters no se tiene usage_pct.
    Se deja asi a proposito: es el caso real: la mayoria de las veces solo hay
    PTS y MIN. El test comprueba que incluso el minimo honesto se acerca mas que
    el mercado — el modelo da ~203 frente a 190 real, error 13 contra 27.5.

    Un partido NO decide si el modelo es bueno. Esto fija que una reescritura no
    empeore un caso medido, no que el metodo este calibrado.
    """
    orl_full = project_team(ORL, set()).total
    orl_adj = project_team(ORL, ORL_OUT).total
    atl_full = project_team(ATL, set()).total
    atl_adj = project_team(ATL, ATL_OUT).total
    projected = 109.1 * (orl_adj / orl_full) + 114.4 * (atl_adj / atl_full)

    assert project_team(ATL, ATL_OUT).usage_modeled is False, (
        "si algun dia estos rosters traen usage_pct, hay que remedir el caso"
    )

    real, market = 190.0, 217.5
    assert abs(projected - real) < abs(market - real), (
        f"proyectado {projected:.1f}, real {real}, mercado {market}"
    )
    assert projected < market, "el ajuste por bajas debe apuntar por debajo del mercado"


# --- Los dos modos, y la leccion del proxy de uso --------------------------

CON_USO = [
    P("Estrella", 26, 33.0, 24.0, 8.0, 6.0, usage_pct=30.0),
    P("Pivot eficiente", 26, 30.0, 14.0, 8.0, 2.0, usage_pct=16.0),
    P("Rol", 26, 25.0, 9.0, 3.0, 2.0, usage_pct=15.0),
    P("Banca A", 26, 20.0, 7.0, 3.0, 2.0, usage_pct=17.0),
    P("Banca B", 26, 15.0, 4.0, 2.0, 1.0, usage_pct=14.0),
]


def test_sin_usage_pct_el_resultado_declara_que_no_modelo_el_uso():
    """No se presenta como ajuste completo lo que solo repartio minutos."""
    assert project_team(ORL, ORL_OUT).usage_modeled is False


def test_con_usage_pct_si_modela_el_uso():
    assert project_team(CON_USO, {"Estrella"}).usage_modeled is True


def test_el_uso_no_se_estima_desde_los_puntos_por_minuto():
    """El error del primer arreglo: uso ~ PTS/MIN implica misma eficiencia por
    posesion para todos, y entonces repartir posesiones no cambia el total."""
    with pytest.raises(ValueError, match="no se estima"):
        estimate_usage(ORL)


def test_el_uso_se_conserva_como_uso_por_minutos():
    """Lo conservado es uso x minutos, no la suma de usos del plantel."""
    p = project_team(CON_USO, {"Estrella"})
    carga = sum(x.usage_after * x.minutes_after for x in p.players)
    assert carga == pytest.approx(USAGE_MINUTES, rel=1e-9)


def test_quien_mas_usa_absorbe_mas_uso():
    """El balon va a quien ya lo maneja, no al que mas minutos juega."""
    por_nombre = {x.name: x for x in project_team(CON_USO, {"Estrella"}).players}
    assert por_nombre["Banca A"].usage_gained > por_nombre["Rol"].usage_gained
    assert por_nombre["Banca A"].usage_before > por_nombre["Rol"].usage_before


def test_subir_el_uso_baja_la_eficiencia():
    for x in project_team(CON_USO, {"Estrella"}).players:
        assert x.usage_gained > 0
        assert 0.0 < x.efficiency_factor < 1.0


def test_sin_bajas_no_hay_uso_ganado_ni_castigo():
    """La linea base se mide sobre la rotacion ya cuadrada: cuadrar no es carga."""
    for x in project_team(CON_USO, set()).players:
        assert x.usage_gained == pytest.approx(0.0, abs=1e-9)
        assert x.efficiency_factor == pytest.approx(1.0)


def test_los_rebotes_no_se_castigan_por_uso():
    """El uso apenas toca los rebotes y no cuenta las asistencias."""
    por_nombre = {x.name: x for x in project_team(CON_USO, {"Estrella"}).players}
    base = {p.name: p for p in CON_USO}
    x = por_nombre["Pivot eficiente"]
    esperado = base["Pivot eficiente"].reb_per_min * x.minutes_after
    assert x.rebounds == pytest.approx(esperado)
    assert x.assists == pytest.approx(base["Pivot eficiente"].ast_per_min * x.minutes_after)


def test_la_caida_de_eficiencia_sigue_la_pendiente_de_falk():
    """-0.6 de rating ofensivo por punto de uso, sobre BASE_ORTG."""
    assert efficiency_after_usage(10.0) == pytest.approx(1 - 0.6 * 10 / BASE_ORTG)
    assert efficiency_after_usage(0.0) == 1.0
    assert efficiency_after_usage(-5.0) == 1.0
    assert efficiency_after_usage(1e6) == 0.0


def test_las_bajas_bajan_la_proyeccion_en_los_dos_modos():
    assert project_team(CON_USO, {"Estrella"}).total < project_team(CON_USO, set()).total
    assert project_team(ORL, ORL_OUT).total < project_team(ORL, set()).total
