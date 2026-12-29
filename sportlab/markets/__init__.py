"""Mercados: precios, vig, valor y tamaño de apuesta.

Un motor de apuestas no termina en la probabilidad. Termina en la comparación
entre esa probabilidad y el precio que paga la casa, descontado su margen.
"""
from sportlab.markets.ladder import (  # noqa: F401
    Rung, best_rung, build_ladder, format_ladder, safest_rung,
)
from sportlab.markets.pricing import (  # noqa: F401
    Market, american_to_decimal, breakeven, decimal_to_american, edge_points,
    expected_value, fair_odds, implied_probability, kelly_fraction, no_vig_probabilities, vig,
)
