"""Que una linea mal copiada de la pantalla no llegue al motor.

El caso real: el 28-dic-2026 se anoto "LA +1.5 a +105" cuando la casa
publicaba "LA -1.5 a +105". Los Angeles era favorito a -250. El resultado fue
una ventaja calculada de +28.2 puntos sobre una apuesta que no existe.
"""
from __future__ import annotations

import pytest

from sportlab.markets.recording import RecordedSide, check, record

# Las siete lineas de NHL del 28-dic-2026, tal como las publicaba appuesta.do.
REALES = [
    ("VGK@MIN", RecordedSide("MIN", -155, -1.5, +175), RecordedSide("VGK", +130, +1.5, -210)),
    ("DET@BUF", RecordedSide("BUF", -135, -1.5, +190), RecordedSide("DET", +115, +1.5, -230)),
    ("TB@CAR",  RecordedSide("CAR", -230, -1.5, +115), RecordedSide("TB",  +190, +1.5, -140)),
    ("NSH@FLA", RecordedSide("FLA", -170, -1.5, +150), RecordedSide("NSH", +145, +1.5, -180)),
    ("EDM@WSH", RecordedSide("WSH", -155, -1.5, +165), RecordedSide("EDM", +130, +1.5, -200)),
    ("SJ@WPG",  RecordedSide("WPG", -150, -1.5, +175), RecordedSide("SJ",  +125, +1.5, -210)),
    ("LA@VAN",  RecordedSide("VAN", +200, +1.5, -125), RecordedSide("LA",  -250, -1.5, +105)),
]


@pytest.mark.parametrize("nombre,local,visita", REALES, ids=[r[0] for r in REALES])
def test_las_lineas_reales_pasan(nombre, local, visita):
    """Siete lineas verdaderas: ninguna puede dar falso positivo."""
    assert check(local, visita) == []
    assert record(local, visita) == (local, visita)


def test_el_error_que_se_cometio_de_verdad():
    """LA, favorito a -250, anotado RECIBIENDO 1.5 a +105."""
    local = RecordedSide("VAN", +200, -1.5, -125)
    visita = RecordedSide("LA", -250, +1.5, +105)
    fallos = check(local, visita)
    assert fallos
    assert any("recibir goles es mas facil que ganar" == f.rule for f in fallos)
    with pytest.raises(ValueError, match="mal copiada"):
        record(local, visita)


def test_el_mensaje_dice_que_equipo_y_que_cifras():
    """Para corregirlo hay que saber cual de los cuatro numeros esta mal."""
    local = RecordedSide("VAN", +200, -1.5, -125)
    visita = RecordedSide("LA", -250, +1.5, +105)
    texto = "; ".join(f.detail for f in check(local, visita))
    assert "LA" in texto and "+105" in texto and "-250" in texto


def test_handicaps_que_no_son_opuestos():
    local = RecordedSide("A", -150, -1.5, +130)
    visita = RecordedSide("B", +125, +2.5, -160)
    assert any("opuestos" in f.rule for f in check(local, visita))


def test_el_que_da_goles_tiene_que_ser_el_favorito():
    """Una casa no pide que el perdedor esperado gane por dos."""
    local = RecordedSide("Flojo", +250, -1.5, +600)
    visita = RecordedSide("Fuerte", -300, +1.5, -900)
    assert any("el que da goles es el favorito" == f.rule for f in check(local, visita))


def test_dar_goles_no_puede_pagar_menos_que_ganar():
    """Ganar por dos es mas dificil que ganar: tiene que pagar mas."""
    local = RecordedSide("A", -150, -1.5, -300)   # -1.5 mejor precio que el ganador
    visita = RecordedSide("B", +125, +1.5, +200)
    assert any("dar goles es mas dificil" in f.rule for f in check(local, visita))


def test_recibir_goles_no_puede_pagar_mas_que_ganar():
    local = RecordedSide("A", -150, -1.5, +130)
    visita = RecordedSide("B", +125, +1.5, +300)  # +1.5 peor precio que el ganador
    assert any("recibir goles es mas facil" in f.rule for f in check(local, visita))


def test_sin_handicap_no_hay_nada_que_comprobar():
    """Una linea sin ventaja (handicap 0) no activa las reglas de lados."""
    local = RecordedSide("A", -150, 0.0, -150)
    visita = RecordedSide("B", +125, 0.0, +125)
    assert check(local, visita) == []


def test_se_reportan_todas_las_contradicciones_juntas():
    """En una lectura de pantalla conviene verlas todas, no la primera."""
    local = RecordedSide("Flojo", +250, -1.5, -400)
    visita = RecordedSide("Fuerte", -300, +1.5, +500)
    assert len(check(local, visita)) >= 2


def test_una_linea_de_baloncesto_tambien_sirve():
    """Las reglas no son de hockey: valen para cualquier mercado de dos vias."""
    local = RecordedSide("BOS", -425, -10.5, -105)
    visita = RecordedSide("CLE", +325, +10.5, -115)
    assert check(local, visita) == []


# --- El modelo contra el mercado: la señal que delato las dos trampas ------

def test_los_cuatro_partidos_de_nba_del_28_dic():
    """Los dos con una estrella fuera que el modelo no conocia se separan mas.

    No es casualidad ni ajuste posterior: son los cuatro partidos del dia, y
    la separacion los ordena igual que las bajas reales.
    """
    from sportlab.markets.recording import compare_to_market
    # margen del LOCAL segun el modelo, y handicap del LOCAL segun la casa
    casos = [
        ("GSW@PHX", +0.8, -9.5, True),    # Golden State sin Curry y cinco mas
        ("MIN@DEN", -2.9, -5.5, True),    # Minnesota sin Anthony Edwards
        ("CLE@BOS", +14.0, -10.5, False), # los dos sanos
        ("NOP@TOR", +6.6, -3.5, False),
    ]
    for nombre, margen, handicap, esperado in casos:
        r = compare_to_market(margen, handicap)
        assert r.suspicious is esperado, f"{nombre}: {r.disagreement:.1f}"


def test_el_aviso_dice_que_hacer():
    from sportlab.markets.recording import compare_to_market
    r = compare_to_market(+0.8, -9.5)
    assert "Revisar bajas" in r.note
    assert r.disagreement == pytest.approx(8.7)


def test_acuerdo_perfecto_no_avisa():
    from sportlab.markets.recording import compare_to_market
    r = compare_to_market(7.1, -7.0)   # NYG@DET: clavado
    assert not r.suspicious
    assert r.disagreement == pytest.approx(0.1, abs=0.01)


def test_la_señal_no_depende_del_signo():
    from sportlab.markets.recording import compare_to_market
    assert compare_to_market(-10.0, -1.0).disagreement == pytest.approx(11.0)
    assert compare_to_market(+10.0, +1.0).disagreement == pytest.approx(11.0)


def test_los_campos_van_con_nombre():
    from sportlab.markets.recording import ModelVsMarket
    assert ModelVsMarket._fields == (
        "model_margin", "market_handicap", "disagreement", "suspicious", "note")
