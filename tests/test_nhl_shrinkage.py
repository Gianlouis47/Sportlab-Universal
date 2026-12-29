"""Encogimiento de los splits local/visita hacia la temporada."""
from __future__ import annotations

import pytest

from sportlab.sports.nhl.poisson import (
    SHRINKAGE_GAMES, TeamSplit, VenueRecord, shrink_to_season,
)


@pytest.fixture
def desigual() -> TeamSplit:
    """Equipo mucho mejor en casa: 4.0 goles a favor local, 2.0 visitante."""
    return TeamSplit(
        home=VenueRecord(games=20, goals_for=80, goals_against=40),
        away=VenueRecord(games=20, goals_for=40, goals_against=80),
    )


def test_k_cero_deja_el_split_intacto(desigual):
    s = shrink_to_season(desigual, k=0.0)
    assert s.home.attack == pytest.approx(4.0)
    assert s.away.attack == pytest.approx(2.0)


def test_k_enorme_borra_la_diferencia_de_cancha(desigual):
    """Con k muy grande, local y visita convergen a la tasa de temporada."""
    s = shrink_to_season(desigual, k=1e9)
    assert s.home.attack == pytest.approx(s.away.attack, abs=1e-6)
    assert s.home.attack == pytest.approx(3.0, abs=1e-6)  # (80+40)/40


def test_encoge_hacia_la_temporada_nunca_mas_alla(desigual):
    """La tasa encogida queda entre el split y la temporada, nunca fuera."""
    s = shrink_to_season(desigual, k=SHRINKAGE_GAMES)
    assert 3.0 < s.home.attack < 4.0
    assert 2.0 < s.away.attack < 3.0


def test_mas_k_encoge_mas(desigual):
    poco = shrink_to_season(desigual, k=5.0)
    mucho = shrink_to_season(desigual, k=60.0)
    assert poco.home.attack > mucho.home.attack > 3.0


def test_con_k_igual_a_los_partidos_pesa_mitad_y_mitad(desigual):
    """20 partidos y k=20: la tasa queda justo en el medio."""
    s = shrink_to_season(desigual, k=20.0)
    assert s.home.attack == pytest.approx(3.5)  # (4.0 + 3.0) / 2
    assert s.away.attack == pytest.approx(2.5)  # (2.0 + 3.0) / 2


def test_conserva_los_partidos_jugados(desigual):
    s = shrink_to_season(desigual, k=SHRINKAGE_GAMES)
    assert s.home.games == desigual.home.games
    assert s.away.games == desigual.away.games


def test_encoge_tambien_la_defensa(desigual):
    s = shrink_to_season(desigual, k=SHRINKAGE_GAMES)
    assert 2.0 < s.home.conceded < 3.0
    assert 3.0 < s.away.conceded < 4.0


def test_un_equipo_sin_diferencia_de_cancha_no_cambia():
    """Si local y visita ya son iguales, encoger no mueve nada."""
    plano = TeamSplit(
        home=VenueRecord(games=20, goals_for=60, goals_against=60),
        away=VenueRecord(games=20, goals_for=60, goals_against=60),
    )
    s = shrink_to_season(plano, k=SHRINKAGE_GAMES)
    assert s.home.attack == pytest.approx(3.0)
    assert s.away.attack == pytest.approx(3.0)


def test_menos_partidos_encoge_mas():
    """La muestra chica se acerca más a la temporada. Esa es la idea."""
    muchos = TeamSplit(home=VenueRecord(40, 160, 80), away=VenueRecord(40, 80, 160))
    pocos = TeamSplit(home=VenueRecord(5, 20, 10), away=VenueRecord(5, 10, 20))
    # Ambos tienen las mismas tasas: 4.0 local, 2.0 visita, 3.0 de temporada
    assert muchos.home.attack == pytest.approx(pocos.home.attack)
    s_muchos = shrink_to_season(muchos, k=SHRINKAGE_GAMES)
    s_pocos = shrink_to_season(pocos, k=SHRINKAGE_GAMES)
    # El de muestra chica queda más cerca de 3.0
    assert abs(s_pocos.home.attack - 3.0) < abs(s_muchos.home.attack - 3.0)


def test_rechaza_k_negativo(desigual):
    with pytest.raises(ValueError):
        shrink_to_season(desigual, k=-1.0)


def test_season_only_es_inmune_al_encogimiento():
    """Un equipo sin desglose ya está en su tasa de temporada."""
    so = TeamSplit.season_only(games=40, goals_for=120, goals_against=120)
    s = shrink_to_season(so, k=SHRINKAGE_GAMES)
    assert s.home.attack == pytest.approx(3.0)
    assert s.away.attack == pytest.approx(3.0)


def test_el_valor_por_defecto_sale_de_una_medicion():
    """171 sale de la fiabilidad 0.09 medida para el split de una temporada,
    no de una suposición. Con ~19 partidos por condición deja peso ~0.10."""
    assert SHRINKAGE_GAMES == pytest.approx(171.0)
    peso = 19 / (19 + SHRINKAGE_GAMES)
    assert peso == pytest.approx(0.10, abs=0.01)


def test_encoge_mucho_mas_que_el_valor_viejo():
    """El 20 anterior daba peso 0.49: le creia cinco veces de mas al split."""
    viejo, nuevo = 19 / (19 + 20.0), 19 / (19 + SHRINKAGE_GAMES)
    assert viejo > 4 * nuevo
