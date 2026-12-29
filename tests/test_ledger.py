"""Pruebas del libro de picks, con los resultados reales del 19-dic-2026."""
from datetime import datetime, timedelta, timezone

import pytest

from sportlab.ledger import Pick, grade_moneyline, grade_spread, grade_total, settle

FUTURE = datetime.now(timezone.utc) + timedelta(hours=5)


def _pick(**kw):
    base = dict(
        sport="NHL", league="NHL", event_key="NHL:2026-12-19:UTA@EDM",
        home_team="EDM", away_team="UTA", starts_at=FUTURE, market="moneyline",
        selection="EDM", odds=-120, book="starsport", model_version="poisson-1.0",
        model_prob=0.649, decision="PRINCIPAL", stake_units=1.0,
    )
    base.update(kw)
    return Pick(**base)


def test_campos_derivados_se_calculan_solos():
    p = _pick()
    assert p.edge_points == pytest.approx(10.4, abs=0.2)
    assert p.expected_value == pytest.approx(0.190, abs=0.005)


def test_un_pick_jugado_necesita_stake():
    with pytest.raises(ValueError):
        _pick(decision="PRINCIPAL", stake_units=0.0)


def test_no_apuesta_puede_ir_sin_stake():
    assert _pick(decision="NO_APUESTA", stake_units=0.0).decision == "NO_APUESTA"


def test_probabilidad_fuera_de_rango_se_rechaza():
    with pytest.raises(ValueError):
        _pick(model_prob=1.0)


# --- calificacion con los resultados reales del 19-dic ---

def test_edmonton_gano_en_prorroga():
    assert grade_moneyline(True) == "WIN"
    assert settle(-120, 1.0, "WIN") == pytest.approx(0.8333, abs=1e-4)


def test_minnesota_perdio_el_ml_pero_cubrio_el_mas_1_5():
    """Montreal 4-3 en prorroga: MIN pierde por 1."""
    assert grade_moneyline(False) == "LOSS"
    assert settle(-150, 1.0, "LOSS") == -1.0
    assert grade_spread(margin=-1, line=1.5) == "WIN"   # MIN +1.5 cubre


def test_total_de_washington_st_louis():
    """St. Louis 5 - Washington 2 = 7 goles, linea 6.5."""
    assert grade_total(actual=7, line=6.5, side="over") == "WIN"
    assert grade_total(actual=7, line=6.5, side="under") == "LOSS"


def test_orlando_atlanta_under_gano_por_mucho():
    """Atlanta 99 - Orlando 91 = 190 puntos, linea 216."""
    assert grade_total(actual=190, line=216, side="under") == "WIN"


def test_linea_entera_puede_empujar():
    assert grade_total(actual=6, line=6, side="over") == "PUSH"
    assert settle(-120, 1.0, "PUSH") == 0.0
    assert grade_spread(margin=2, line=-2) == "PUSH"


def test_void_devuelve_la_apuesta():
    assert settle(150, 2.0, "VOID") == 0.0
