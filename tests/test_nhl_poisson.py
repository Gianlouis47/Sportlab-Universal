import json
from pathlib import Path

import pytest

from sportlab.sports.nhl.poisson import (
    MAX_GOALS_EXACT,
    WORKBOOK_MAX_GOALS,
    TeamSplit,
    VenueRecord,
    expected_goals,
    league_averages,
    margin_cover,
    markets,
    score_matrix,
    total_goals_probabilities,
    two_way_moneyline,
    value,
)

FIXTURE = Path(__file__).parent / "fixtures" / "eerste_divisie_2526.json"


@pytest.fixture(scope="module")
def workbook():
    data = json.loads(FIXTURE.read_text())
    teams = {
        name: TeamSplit(home=VenueRecord(*t["home"]), away=VenueRecord(*t["away"]))
        for name, t in data["teams"].items()
    }
    return teams, data["expected"]


def test_expected_goals_match_workbook(workbook):
    teams, expected = workbook
    league = league_averages(teams)
    xg = expected_goals(teams[expected["home"]], teams[expected["away"]], league)
    assert xg.home == pytest.approx(expected["lambda_home"], abs=1e-3)
    assert xg.away == pytest.approx(expected["lambda_away"], abs=1e-3)


def test_workbook_truncation_reproduces_cached_probabilities(workbook):
    teams, expected = workbook
    xg = expected_goals(teams[expected["home"]], teams[expected["away"]], league_averages(teams))
    result = markets(score_matrix(xg.home, xg.away, WORKBOOK_MAX_GOALS))
    assert result.home_win == pytest.approx(expected["home_win"], abs=1e-6)
    assert result.draw == pytest.approx(expected["draw"], abs=1e-6)
    assert result.away_win == pytest.approx(expected["away_win"], abs=1e-6)
    assert result.btts_yes == pytest.approx(expected["btts_yes"], abs=1e-6)
    for line in (0.5, 1.5, 2.5, 3.5, 4.5):
        key = "over_" + str(line).replace(".", "_")
        assert result.over[line] == pytest.approx(expected[key], abs=1e-6)


def test_exact_grid_probabilities_are_complete(workbook):
    teams, expected = workbook
    xg = expected_goals(teams[expected["home"]], teams[expected["away"]], league_averages(teams))
    matrix = score_matrix(xg.home, xg.away, MAX_GOALS_EXACT)
    result = markets(matrix)
    assert matrix.total_mass == pytest.approx(1.0, abs=1e-9)
    assert result.home_win + result.draw + result.away_win == pytest.approx(1.0, abs=1e-9)
    assert result.over[0.5] > expected["over_0_5"]


def test_value_column():
    assert value(0.5, 2.2) == pytest.approx(0.1)


def test_margin_cover_and_push():
    matrix = score_matrix(3.0, 3.0)
    home_covers, away_covers = margin_cover(matrix, 2)
    assert home_covers + away_covers == pytest.approx(1.0)
    over, under, push = total_goals_probabilities(matrix, 6.0)
    assert over + under + push == pytest.approx(1.0, abs=1e-9)
    assert push > 0
    _, _, no_push = total_goals_probabilities(matrix, 6.5)
    assert no_push == pytest.approx(0.0, abs=1e-12)


def test_two_way_moneyline_is_symmetric_for_equal_teams():
    matrix = score_matrix(3.0, 3.0)
    result = markets(matrix)
    home, away = two_way_moneyline(result.home_win, result.draw)
    assert home == pytest.approx(0.5)
    assert away == pytest.approx(0.5)


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValueError):
        VenueRecord(0, 1, 1)
    with pytest.raises(ValueError):
        score_matrix(0.0, 1.0)


# --- Reglamentario contra prorroga ----------------------------------------

def test_bajar_a_reglamentario_reduce_los_goles():
    from sportlab.sports.nhl.poisson import regulation_rates
    r = regulation_rates(3.30, 3.58)
    assert r.home < 3.30 and r.away < 3.58


def test_el_ajuste_es_consistente_de_ida_y_vuelta():
    """Reglamentario mas la probabilidad de empate devuelve el total original."""
    from sportlab.sports.nhl.poisson import regulation_rates, score_matrix
    for lh, la in ((3.30, 3.58), (2.64, 4.17), (3.25, 2.72), (1.8, 1.9)):
        r = regulation_rates(lh, la)
        m = score_matrix(r.home, r.away)
        empate = m.probability(lambda h, a: h == a)
        assert r.home + r.away + empate == pytest.approx(lh + la, abs=1e-6)


def test_la_diferencia_ronda_la_tasa_de_empates_medida():
    """1778 de 7945 partidos pasan de reglamentario: ~0.22 goles."""
    from sportlab.sports.nhl.poisson import REGULATION_TIE_RATE, regulation_rates
    r = regulation_rates(3.30, 3.58)
    assert 0.15 < (3.30 + 3.58) - (r.home + r.away) < 0.30
    assert 0.20 < REGULATION_TIE_RATE < 0.25


def test_la_prorroga_solo_mueve_las_lineas_pares():
    """Propiedad nada obvia, y el motivo es aritmetico.

    Un empate es siempre un total PAR. La prorroga le suma uno, dejandolo
    impar. Por eso cruza una linea X.5 solo cuando X es par: 4 pasa a 5 y cruza
    el 4.5; 6 pasa a 7 y cruza el 6.5. Para cruzar el 5.5 haria falta un empate
    de total 5, que no existe.

    Consecuencia practica: en 5.5 y 7.5 da igual si el mercado incluye
    prorroga o no. En 4.5, 6.5 y 8.5 no da igual en absoluto.
    """
    from sportlab.sports.nhl.poisson import (final_total_probabilities,
                                             score_matrix, total_goals_probabilities)
    m = score_matrix(3.1, 3.3)
    for par in (4.5, 6.5, 8.5):
        reg = total_goals_probabilities(m, par)
        fin = final_total_probabilities(m, par)
        assert fin.over > reg.over
        assert fin.under < reg.under
    for impar in (5.5, 7.5, 9.5):
        reg = total_goals_probabilities(m, impar)
        fin = final_total_probabilities(m, impar)
        assert fin.over == pytest.approx(reg.over)
        assert fin.under == pytest.approx(reg.under)


def test_el_total_final_tambien_suma_uno():
    from sportlab.sports.nhl.poisson import final_total_probabilities, score_matrix
    m = score_matrix(3.1, 3.3)
    for linea in (5.5, 6.0, 6.5, 7.0):
        r = final_total_probabilities(m, linea)
        assert r.over + r.under + r.push == pytest.approx(1.0, abs=1e-6)


def test_un_empate_en_reglamentario_siempre_suma_un_gol():
    """3-3 queda bajo 6.5 al final del tercero y sobre 6.5 tras la prorroga."""
    from sportlab.sports.nhl.poisson import (final_total_probabilities,
                                             score_matrix, total_goals_probabilities)
    m = score_matrix(3.1, 3.3)
    empate = m.probability(lambda h, a: h == a)
    reg = total_goals_probabilities(m, 6.5)
    fin = final_total_probabilities(m, 6.5)
    # Los empates 3-3 (total 6) cruzan el 6.5; ningun otro empate par lo hace
    cruzan = m.probability(lambda h, a: h == a and h + a < 6.5 and h + a + 1 > 6.5)
    assert fin.over - reg.over == pytest.approx(cruzan)
    assert cruzan < empate
