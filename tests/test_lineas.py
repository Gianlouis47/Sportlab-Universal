from datetime import date

import pytest
from sportlab import lineas
from sportlab.projection import TeamForm, project
from tests.test_daily import HOY, PASADO
from sportlab.daily import build

JUEGO = {"sport": "nhl", "date": "2026-12-28", "away": "B", "home": "A", "ganador": {"A": -130, "B": 110},
         "totales": [[5.5, -150, 125], [6.5, 100, -120], [7.5, 190, -240]],
         "totales_reglamento": [[5.5, -125, 100]],
         "handicaps": [["A", 1.5, -260], ["A", 2.5, -600], ["B", 1.5, -210], ["A", -1.5, 180]]}


def proy():
    f = lambda t: TeamForm(t, 30, 93, 93)
    return project("nhl", f("A"), f("B"), 3.1, absences={"A": [], "B": []})


def test_lo_que_pide_cada_precio():
    assert lineas.needed(-130) == pytest.approx(0.5652, abs=1e-4)
    assert lineas.needed(150) == pytest.approx(0.4)


def test_una_captura_buena_pasa():
    assert lineas.problems(JUEGO) == []
    assert lineas.main_total(JUEGO) == 6.5


@pytest.mark.parametrize("cambio", [
    {"totales": [[5.5, -150, 125], [6.5, -400, 300]]},          # el mas no puede encarecerse al subir la linea
    {"totales": [[65, 100, -120]]},                            # punto decimal perdido
    {"totales": [[6.5, 10, -120]]},                            # digito perdido
    {"totales": [[6.5, 300, 300]]},      # los dos lados pagan demasiado
    {"handicaps": [["C", 1.5, -200]]},                         # equipo que no juega
    {"handicaps": [["A", 1.5, -600], ["A", 2.5, -260]]},       # precios cruzados
    {"ganador": {"A": -130, "X": 110}},
])
def test_un_error_de_copia_no_entra(cambio):
    assert lineas.problems(JUEGO | cambio)


def test_lineas_de_otro_dia_no_se_usan():
    ok, avisos = lineas.index({"leido": "2026-12-27T16:00-04:00", "juegos": [JUEGO]}, "2026-12-28")
    assert ok == {} and "no se usan" in avisos[0]


def test_la_prorroga_solo_mueve_las_lineas_que_siguen_a_un_total_par():
    p = proy()      # solo hay prorroga si el partido va empatado: total par, y suma un gol
    assert p.regulation_over(6.5) < p.over(6.5)
    assert p.regulation_over(5.5) == pytest.approx(p.over(5.5))
    assert p.regulation_over(5.5) + p.regulation_under(5.5) == pytest.approx(1)


def test_cada_linea_trae_modelo_y_precio_y_la_que_no_se_vio_no_aparece():
    r = {x["jugada"]: x for x in lineas.evaluate(proy(), JUEGO | {"totales": [[6.5, None, -120]]})}
    assert "más 6.5" not in r and "menos 6.5" in r
    assert r["A +1.5"]["prob"] < r["A +2.5"]["prob"]
    assert r["A +2.5"]["ventaja"] == pytest.approx(r["A +2.5"]["prob"] - lineas.needed(-600), abs=1e-3)


def test_el_tablero_usa_las_lineas_de_la_casa():
    book, _ = lineas.index({"leido": "2026-12-28T16:00-04:00", "juegos": [JUEGO]}, "2026-12-28")
    r = build("nhl", PASADO + [HOY], [], ({}, {}, {}), date(2026, 12, 28), {}, book=book)[0]
    assert r["mkt_total"] == 6.5 and len(r["casa"]) == 14


LECTURA = {"1": {"liga": "nhl", "head": "BB|29/12 • 20:00|NHL • Estados Unidos|EN VIVO|CLB Blue Jackets|NY Rangers|+125|-150",
                 "gan": "CLB Blue Jackets|+125|NY Rangers|-150",
                 "lad": [["Hándicap (incl. prórroga)|BB|CLB Blue Jackets|+1.5|-220|NY Rangers|-1.5|+180|-1.5"],
                         ["Totales (incl. prórroga y penaltis)|BB|Más de 5.5|-125|Menos de 5.5|+105|5.5"]],
                 "reg": "|Total|Más de 4.5|-240|Más de 5.5|-125|Menos de 4.5|+175|Menos de 5.5|+105|Totales (incl. x)|Más de 9.5|+900"}}


def test_convierte_la_lectura_del_navegador():
    import json

    from sportlab.lineas import convert, parse_capture, problems
    plano = "@@INI@@" + json.dumps(LECTURA, ensure_ascii=False) + "@@FIN@@ relleno"
    envuelto = json.dumps([{"type": "text", "text": json.dumps(plano, ensure_ascii=False)}], ensure_ascii=False)
    assert parse_capture(plano) == parse_capture(envuelto) == LECTURA
    g, = convert(LECTURA, "2026-12-29")
    assert (g["away"], g["home"], g["ganador"]) == ("CBJ", "NYR", {"CBJ": 125, "NYR": -150})
    assert g["totales"] == [[5.5, -125, 105]] and g["totales_reglamento"] == [[4.5, -240, 175], [5.5, -125, 105]]
    assert g["handicaps"] == [["CBJ", 1.5, -220], ["NYR", -1.5, 180]] and problems(g) == []


def test_una_lectura_a_medias_no_pasa():
    import pytest

    from sportlab.lineas import convert
    mala = {"1": LECTURA["1"] | {"lad": [["Totales (incl. prórroga)|BB|Más de 5.5|-125|Menos de 6.5|+105|5.5"]]}}
    with pytest.raises(ValueError, match="distintas"):
        convert(mala, "2026-12-29")


def oferta(mercado, jugada, precio, prob, ventaja):
    return {"mercado": mercado, "jugada": jugada, "precio": precio, "prob": prob, "pide": prob - ventaja, "ventaja": ventaja}


def test_una_sola_abertura_por_partido_y_sin_handicap_positivo():
    casa = [oferta("hándicap", "HOU +1", -130, .62, .09), oferta("hándicap", "HOU -8", 215, .374, .057),
            oferta("ganador", "HOU", -120, .593, .047), oferta("total", "más 170.5", -900, .97, .08)]
    assert lineas.opening(casa)["jugada"] == "HOU -8"
    assert lineas.opening([oferta("ganador", "HOU", -120, .55, .005)]) is None and lineas.opening([]) is None


@pytest.mark.parametrize("mercado,jugada,gano", [
    ("ganador", "LAL", True), ("ganador", "HOU", False), ("hándicap", "LAL -18", None), ("hándicap", "LAL -10.5", True),
    ("hándicap", "HOU -8", False), ("total", "más 243.5", True), ("total", "menos 244", None), ("total", "menos 240.5", False)])
def test_califica_la_abertura_con_el_marcador_final(mercado, jugada, gano):
    assert lineas.won(oferta(mercado, jugada, -110, .5, .03), "LAL", 131, 113) is gano


def test_la_abertura_de_un_juego_sin_terminar_queda_pendiente():
    r = {"id": "x", "date": "2026-12-29", "sport": "nba", "away": "HOU", "home": "LAL", "hs": 0, "as": 0, "done": False,
         "casa": [oferta("ganador", "HOU", -120, .593, .047)]}
    assert [(x["terminado"], x["gano"]) for x in lineas.openings([r, r | {"casa": None}])] == [(False, None)]
