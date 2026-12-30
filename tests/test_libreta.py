from sportlab.libreta import last_games, sheet


def g(day, home, away, hs, as_, **k):
    return {"type": 2, "done": True, "date": f"2026-12-{day:02d}", "home": home, "away": away, "hs": hs, "as": as_} | k


GAMES = ([g(d, "A", "X", 4, 2) for d in range(1, 10)] + [g(10, "C", "A", 0, 3)]
         + [g(d, "Y", "B", 3, 2) for d in range(1, 6)] + [g(d, "B", "Z", 3, 2) for d in range(6, 10)] + [g(10, "C", "B", 5, 1)])


def test_solo_cuenta_lo_jugado_antes_y_lo_lee_desde_el_equipo():
    future = [g(28, "A", "X", 99, 0), g(12, "A", "X", 99, 0, done=False), g(12, "A", "X", 99, 0, type=1)]
    played = last_games(GAMES + future, "A", "2026-12-28")
    assert len(played) == 10
    assert played[0] == {"fecha": "2026-12-10", "rival": "C", "favor": 3, "contra": 0}


def test_señal_cuando_todo_apunta_al_mismo_equipo():
    s = sheet(GAMES, "A", "B", "2026-12-28")
    assert (s["A"]["ganados"], s["B"]["ganados"]) == (10, 4)
    assert s["comunes"] == [{"rival": "C", "A": [3, 0], "B": [1, 5]}]
    assert s["señal"] == "A" and sheet(GAMES, "B", "A", "2026-12-28")["señal"] == "A"


def test_sin_rival_comun_no_hay_señal():
    games = [x for x in GAMES if "C" not in (x["home"], x["away"])] + [g(11, "A", "X", 4, 2), g(11, "B", "Z", 3, 2)]
    assert sheet(games, "A", "B", "2026-12-28")["señal"] is None


def test_sin_diez_partidos_no_hay_hoja():
    assert sheet(GAMES[:5], "A", "B", "2026-12-28") is None
