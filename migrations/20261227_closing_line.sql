-- Precio de cierre en el libro de picks.
--
-- La linea justo antes del partido es la estimacion mas precisa que existe.
-- Comparar el precio tomado contra ella mide el modelo sin esperar resultados,
-- y converge en decenas de picks en vez de en cientos.
--
-- Aditiva a proposito: un pick ya sellado no cambia. El cierre se escribe una
-- sola vez, cuando el partido arranca, y no se corrige despues.

ALTER TABLE ledger.picks
    ADD COLUMN IF NOT EXISTS closing_odds integer,
    ADD COLUMN IF NOT EXISTS closing_opposite_odds integer,
    ADD COLUMN IF NOT EXISTS closing_captured_at timestamptz;

-- El cierre no puede capturarse antes de que el pick exista.
ALTER TABLE ledger.picks
    DROP CONSTRAINT IF EXISTS cierre_despues_del_sello;
ALTER TABLE ledger.picks
    ADD CONSTRAINT cierre_despues_del_sello
    CHECK (closing_captured_at IS NULL OR closing_captured_at >= sealed_at);

CREATE OR REPLACE VIEW ledger.closing_line_value AS
SELECT
    sport,
    league,
    market,
    model_version,
    count(*) AS picks,
    round(avg(
        CASE WHEN closing_odds > 0 THEN 1 + closing_odds / 100.0
             ELSE 1 + 100.0 / abs(closing_odds) END
    )::numeric, 4) AS cierre_decimal_medio,
    round(avg(
        ((CASE WHEN odds > 0 THEN 1 + odds / 100.0
               ELSE 1 + 100.0 / abs(odds) END)
         / (CASE WHEN closing_odds > 0 THEN 1 + closing_odds / 100.0
                 ELSE 1 + 100.0 / abs(closing_odds) END) - 1) * 100
    )::numeric, 2) AS clv_medio_pct,
    round(100.0 * sum(
        CASE WHEN (CASE WHEN odds > 0 THEN 1 + odds / 100.0
                        ELSE 1 + 100.0 / abs(odds) END)
                > (CASE WHEN closing_odds > 0 THEN 1 + closing_odds / 100.0
                        ELSE 1 + 100.0 / abs(closing_odds) END)
             THEN 1 ELSE 0 END) / count(*), 1) AS gana_al_cierre_pct
FROM ledger.picks
WHERE closing_odds IS NOT NULL
  AND decision <> 'NO_APUESTA'
GROUP BY sport, league, market, model_version;
