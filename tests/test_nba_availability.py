"""Pruebas del ajuste por bajas de la NBA.

El caso de regresión usa Orlando @ Atlanta del 19-dic-2026, cuyo resultado real
se conoce: Atlanta 99 - Orlando 91, total 190. El mercado cerró en 217.5.
"""
import pytest

from sportlab.sports.nba.availability import (
    MAX_MIN, TEAM_MINUTES, PlayerLine, calibration_error, project_team, redistribute_minutes,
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
    _, full = project_team(ORL, set())
    _, adjusted = project_team(ORL, ORL_OUT)
    assert adjusted < full


def test_regression_orl_atl_total_beat_the_market():
    """19-dic-2026: real 190 puntos, mercado 217.5. El ajuste debe acercarse mas que el mercado."""
    _, orl_full = project_team(ORL, set())
    _, orl_adj = project_team(ORL, ORL_OUT)
    _, atl_full = project_team(ATL, set())
    _, atl_adj = project_team(ATL, ATL_OUT)
    projected = 109.1 * (orl_adj / orl_full) + 114.4 * (atl_adj / atl_full)

    real, market = 190.0, 217.5
    assert abs(projected - real) < abs(market - real), (
        f"proyectado {projected:.1f}, real {real}, mercado {market}"
    )
    assert projected < market, "el ajuste por bajas debe apuntar por debajo del mercado"
