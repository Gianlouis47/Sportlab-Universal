"""Libro de picks: sellar antes del partido, calificar despues.

Es la pieza que convierte un modelo en un sistema medible. Sin ella no se puede
distinguir un motor que gana de uno que tuvo una buena semana.

Dos reglas, y ninguna es negociable:
  1. Un pick se sella ANTES del partido. La base pone la hora, no el cliente.
  2. El resultado se escribe tal como ocurrio, gane o pierda. Un libro que
     borra las perdidas no mide nada.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sportlab.markets.pricing import american_to_decimal, edge_points, expected_value

DECISIONS = ("PRINCIPAL", "SECUNDARIO", "NO_APUESTA")
RESULTS = ("WIN", "LOSS", "PUSH", "VOID")


@dataclass(frozen=True)
class Pick:
    """Un pick listo para sellar. Los campos derivados se calculan solos."""
    sport: str
    league: str
    event_key: str
    home_team: str
    away_team: str
    starts_at: datetime
    market: str
    selection: str
    odds: int
    book: str
    model_version: str
    model_prob: float
    line: float | None = None
    market_prob: float | None = None
    push_prob: float = 0.0
    stake_units: float = 0.0
    decision: str = "NO_APUESTA"
    notes: str = ""

    def __post_init__(self) -> None:
        if not 0.0 < self.model_prob < 1.0:
            raise ValueError("model_prob debe estar entre 0 y 1")
        if self.decision not in DECISIONS:
            raise ValueError(f"decision debe ser una de {DECISIONS}")
        if self.decision != "NO_APUESTA" and self.stake_units <= 0:
            raise ValueError("un pick jugado necesita stake_units > 0")

    @property
    def edge_points(self) -> float:
        return edge_points(self.model_prob, self.odds, self.push_prob)

    @property
    def expected_value(self) -> float:
        return expected_value(self.model_prob, self.odds, self.push_prob)


def settle(pick_odds: int, stake_units: float, result: str) -> float:
    """Ganancia en unidades. PUSH y VOID devuelven la apuesta: 0."""
    if result not in RESULTS:
        raise ValueError(f"result debe ser uno de {RESULTS}")
    if result == "WIN":
        return stake_units * (american_to_decimal(pick_odds) - 1.0)
    if result == "LOSS":
        return -stake_units
    return 0.0


def grade_total(actual: float, line: float, side: str) -> str:
    """Califica un total. `side` es 'over' o 'under'."""
    if side not in ("over", "under"):
        raise ValueError("side debe ser 'over' o 'under'")
    if actual == line:
        return "PUSH"
    went_over = actual > line
    return "WIN" if went_over == (side == "over") else "LOSS"


def grade_spread(margin: float, line: float) -> str:
    """Califica un hándicap. `margin` es a favor del equipo apostado.

    Un equipo que gana por 2 con -1.5 cubre; con -2 empuja; con -2.5 no cubre.
    """
    adjusted = margin + line
    if adjusted == 0:
        return "PUSH"
    return "WIN" if adjusted > 0 else "LOSS"


def grade_moneyline(won: bool) -> str:
    return "WIN" if won else "LOSS"


INSERT_SQL = """
INSERT INTO ledger.picks (
    starts_at, sport, league, event_key, home_team, away_team,
    market, selection, line, odds, book,
    model_version, model_prob, market_prob, push_prob,
    edge_points, expected_value, stake_units, decision, notes
) VALUES (
    %(starts_at)s, %(sport)s, %(league)s, %(event_key)s, %(home_team)s, %(away_team)s,
    %(market)s, %(selection)s, %(line)s, %(odds)s, %(book)s,
    %(model_version)s, %(model_prob)s, %(market_prob)s, %(push_prob)s,
    %(edge_points)s, %(expected_value)s, %(stake_units)s, %(decision)s, %(notes)s
)
ON CONFLICT (event_key, market, selection, line, book) DO NOTHING
RETURNING id
"""

SETTLE_SQL = """
UPDATE ledger.picks
   SET settled_at = now(), result = %(result)s,
       actual_value = %(actual_value)s, profit_units = %(profit_units)s
 WHERE id = %(id)s AND settled_at IS NULL
RETURNING id
"""

PENDING_SQL = """
SELECT id, event_key, market, selection, line, odds, stake_units, home_team, away_team
  FROM ledger.picks
 WHERE settled_at IS NULL AND starts_at < now() - interval '4 hours'
 ORDER BY starts_at
"""


def seal(conn, pick: Pick) -> int | None:
    """Guarda un pick. Devuelve su id, o None si ya estaba sellado."""
    with conn.cursor() as cur:
        cur.execute(INSERT_SQL, {
            "starts_at": pick.starts_at, "sport": pick.sport, "league": pick.league,
            "event_key": pick.event_key, "home_team": pick.home_team, "away_team": pick.away_team,
            "market": pick.market, "selection": pick.selection, "line": pick.line,
            "odds": pick.odds, "book": pick.book, "model_version": pick.model_version,
            "model_prob": pick.model_prob, "market_prob": pick.market_prob,
            "push_prob": pick.push_prob, "edge_points": pick.edge_points,
            "expected_value": pick.expected_value, "stake_units": pick.stake_units,
            "decision": pick.decision, "notes": pick.notes,
        })
        row = cur.fetchone()
        conn.commit()
        return int(row[0]) if row else None


def record_result(conn, pick_id: int, odds: int, stake_units: float,
                  result: str, actual_value: float | None = None) -> bool:
    """Escribe el resultado. No toca un pick ya calificado."""
    with conn.cursor() as cur:
        cur.execute(SETTLE_SQL, {
            "id": pick_id, "result": result, "actual_value": actual_value,
            "profit_units": settle(odds, stake_units, result),
        })
        ok = cur.fetchone() is not None
        conn.commit()
        return ok
