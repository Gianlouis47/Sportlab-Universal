import json
import random
from datetime import date, timedelta
from pathlib import Path

from sportlab.evolve import cases, improve, judge, neighbours, run, watch
from sportlab.projection import CALIBRATION


def temporada(y, n=60, semilla=1, fuerza=None):
    rng, eq = random.Random(semilla + y), [f"T{i}" for i in range(10)]
    fuerza, out = fuerza or {}, []
    for d in range(n):
        dia = (date(y, 10, 1) + timedelta(days=2 * d)).isoformat()
        rng.shuffle(eq)
        for h, a in zip(eq[::2], eq[1::2]):
            out.append({"type": 2, "done": True, "date": dia, "home": h, "away": a,
                        "hs": round(rng.gauss(112 + fuerza.get(h, 0), 12)), "as": round(rng.gauss(110 + fuerza.get(a, 0), 12))})
    return out


def test_los_casos_no_miran_el_futuro():
    base = {2024: temporada(2024), 2025: temporada(2025)}
    a = cases("nba", base)
    ultimo = base[2025][-1]["date"]
    for g in base[2025]:
        if g["date"] == ultimo:
            g["hs"] = 300
    b = cases("nba", base)
    assert [(x.home, x.away, x.league) for x in a] == [(x.home, x.away, x.league) for x in b]
    assert all(x.season == 2025 for x in a)


def test_un_cambio_que_empeora_la_temporada_actual_no_entra():
    base = {y: temporada(y) for y in (2023, 2024, 2025, 2026)}
    data = cases("nba", base)
    antes = [1.0] * len(data)
    despues = [0.5 if x.season < 2026 else 1.1 for x in data]
    v = judge(data, antes, despues)
    assert v["confianza"] >= 0.99 and not v["pasa"]


def test_con_ruido_puro_no_inventa_memoria_de_la_temporada_pasada():
    data = cases("nba", {y: temporada(y) for y in (2023, 2024, 2025, 2026)})
    _, pruebas = improve("nba", data, CALIBRATION["nba"])
    assert not any(t["entra"] and t["parametro"] == "carry" and t["a"] > t["de"] for t in pruebas)
    assert sum(t["entra"] for t in pruebas) <= 1


def test_los_vecinos_respetan_los_limites():
    for sport, c in CALIBRATION.items():
        assert all(new >= 0 or name == "home_advantage" for name, _, new, _ in neighbours(sport, c))


def test_si_falla_la_fuente_el_modelo_no_cambia():
    def caida(_):
        raise OSError("sin red")
    viejo = json.loads(Path("sportlab/calibration.json").read_text())
    nuevo, reporte = run(None, caida, [], date(2026, 12, 28))
    assert nuevo["deportes"] == viejo["deportes"] and nuevo["version"] == viejo["version"]
    assert len(reporte["avisos"]) == 3


def test_vigilancia_avisa_cuando_se_desvia():
    malos = [{"sport": "nhl", "nota": {"prob": 0.8, "acerto": i % 2 == 0, "error_total": 0.0}} for i in range(60)]
    assert watch(malos)[0]["alerta"] is True
    buenos = [{"sport": "nhl", "nota": {"prob": 0.8, "acerto": i % 5 != 0, "error_total": 0.0}} for i in range(60)]
    assert watch(buenos)[0]["alerta"] is False
