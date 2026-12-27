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
