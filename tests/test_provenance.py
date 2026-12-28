"""Que no se pueda presentar como completo lo que no lo esta.

El 28-dic-2026 se entregaron picks tres veces en un dia sin que ninguna
proyeccion supiera de las bajas. Dos de tres recomendaciones se cayeron cuando
por fin se miro, y una apuntaba al lado contrario. La regla ya estaba escrita
en AGENTS.md; lo que faltaba era que el codigo la impusiera.
"""
from __future__ import annotations

import pytest

from sportlab.provenance import COMPLETE, Gap, Provenance


def test_lo_que_no_se_declara_cuenta_como_no_verificado():
    """Por defecto todo en False: hay que declarar lo comprobado, no lo omitido."""
    p = Provenance()
    assert not p.recommendable
    assert len(p.gaps) == 4


def test_una_proyeccion_completa_si_se_recomienda():
    assert COMPLETE.recommendable
    assert COMPLETE.gaps == []


def test_sin_mirar_bajas_no_se_recomienda():
    """El caso exacto de GSW@PHX."""
    p = Provenance(prices_observed=True, model_agrees_with_market=True,
                   measured_error=True)
    assert not p.recommendable
    assert any(g.field == "injuries_checked" for g in p.gaps)


def test_sin_precio_no_se_recomienda():
    """Las alternativas que resultaron negativas a su precio real."""
    p = Provenance(injuries_checked=True, model_agrees_with_market=True,
                   measured_error=True)
    assert not p.recommendable


def test_discrepar_del_mercado_bloquea():
    """Ya esta medido que señala falta de datos, no ventaja."""
    p = Provenance(injuries_checked=True, prices_observed=True,
                   model_agrees_with_market=False, measured_error=True)
    assert not p.recommendable
    assert any(g.field == "model_agrees_with_market" for g in p.gaps)


def test_no_haber_comparado_con_el_mercado_no_bloquea():
    """None es "no se comparo", que no es lo mismo que "discrepa"."""
    p = Provenance(injuries_checked=True, prices_observed=True,
                   model_agrees_with_market=None, measured_error=True)
    assert p.recommendable


def test_la_falta_de_error_medido_avisa_pero_no_bloquea():
    """Exigirlo dejaria el sistema mudo: casi ningun mercado lo tiene aun."""
    p = Provenance(injuries_checked=True, prices_observed=True,
                   model_agrees_with_market=True)
    assert p.recommendable
    assert any(g.field == "measured_error" for g in p.gaps)


def test_el_aviso_dice_la_consecuencia_no_solo_el_campo():
    """Saber que falta un dato no sirve si no se sabe que implica que falte."""
    aviso = Provenance().warnings()[0]
    assert "injuries_checked" in aviso
    assert "lado contrario" in aviso


def test_los_huecos_van_en_orden_de_cuanto_duelen():
    assert Provenance().gaps[0].field == "injuries_checked"


def test_el_hueco_lleva_sus_dos_partes_con_nombre():
    assert Gap._fields == ("field", "consequence")


@pytest.mark.parametrize("partido,prov,esperado", [
    # Los tres estados reales del 28-dic-2026, tal como quedaron.
    ("GSW@PHX", Provenance(injuries_checked=True, prices_observed=True,
                           model_agrees_with_market=False), False),
    ("MIN@DEN", Provenance(injuries_checked=True, prices_observed=True,
                           model_agrees_with_market=False), False),
    ("EDM@WSH", Provenance(injuries_checked=True, prices_observed=True,
                           model_agrees_with_market=True, measured_error=True), True),
])
def test_los_partidos_reales_quedan_del_lado_correcto(partido, prov, esperado):
    assert prov.recommendable is esperado, partido
