-- Libro de picks: el registro que cierra el ciclo.
--
-- Regla unica: una fila se escribe ANTES del partido y nunca se edita salvo
-- para poner el resultado. `sealed_at` lo pone la base, no el cliente, asi que
-- no se puede antedatar un pick.

CREATE SCHEMA IF NOT EXISTS ledger;

CREATE TABLE IF NOT EXISTS ledger.picks (
    id              bigserial PRIMARY KEY,

    -- sellado
    sealed_at       timestamptz NOT NULL DEFAULT now(),
    starts_at       timestamptz NOT NULL,

    -- que partido
    sport           text        NOT NULL,
    league          text        NOT NULL,
    event_key       text        NOT NULL,          -- 'NHL:2026-12-19:UTA@EDM'
    home_team       text        NOT NULL,
    away_team       text        NOT NULL,

    -- que se apuesta
    market          text        NOT NULL,          -- moneyline | spread | total | prop
    selection       text        NOT NULL,          -- 'EDM' | 'Mas 6.5' | 'Doncic Mas 33.5'
    line            numeric(6,2),
    odds            integer     NOT NULL,          -- americano
    book            text        NOT NULL,          -- appuesta | starsport

    -- que dijo el modelo
    model_version   text        NOT NULL,
    model_prob      numeric(6,5) NOT NULL CHECK (model_prob > 0 AND model_prob < 1),
    market_prob     numeric(6,5),                  -- sin vig, para medir desacuerdo
    push_prob       numeric(6,5) NOT NULL DEFAULT 0,
    edge_points     numeric(6,2) NOT NULL,
    expected_value  numeric(7,4) NOT NULL,
    stake_units     numeric(6,3) NOT NULL DEFAULT 0,
    decision        text        NOT NULL CHECK (decision IN ('PRINCIPAL','SECUNDARIO','NO_APUESTA')),
    notes           text,

    -- que paso (se llena despues)
    settled_at      timestamptz,
    result          text        CHECK (result IN ('WIN','LOSS','PUSH','VOID')),
    actual_value    numeric(8,2),                  -- goles, puntos o lo que midiera la linea
    profit_units    numeric(8,3),

    CONSTRAINT pick_unico UNIQUE (event_key, market, selection, line, book),
    CONSTRAINT sellado_antes_del_partido CHECK (sealed_at < starts_at)
);

CREATE INDEX IF NOT EXISTS picks_pendientes ON ledger.picks (starts_at) WHERE settled_at IS NULL;
CREATE INDEX IF NOT EXISTS picks_por_deporte ON ledger.picks (sport, sealed_at DESC);

-- Rendimiento por deporte y mercado. Solo cuenta lo jugado.
CREATE OR REPLACE VIEW ledger.performance AS
SELECT
    sport, league, market, decision,
    count(*)                                            AS picks,
    count(*) FILTER (WHERE result = 'WIN')              AS wins,
    count(*) FILTER (WHERE result = 'LOSS')             AS losses,
    count(*) FILTER (WHERE result = 'PUSH')             AS pushes,
    round(avg(model_prob)::numeric, 4)                  AS prob_media_modelo,
    round((count(*) FILTER (WHERE result = 'WIN'))::numeric
          / nullif(count(*) FILTER (WHERE result IN ('WIN','LOSS')), 0), 4) AS acierto_real,
    round(sum(stake_units), 2)                          AS unidades_jugadas,
    round(sum(profit_units), 2)                         AS unidades_ganadas,
    round(sum(profit_units) / nullif(sum(stake_units), 0), 4) AS roi
FROM ledger.picks
WHERE settled_at IS NOT NULL AND decision <> 'NO_APUESTA'
GROUP BY sport, league, market, decision;

-- Calibracion: cuando el modelo dice 60%, ¿gana 60% de las veces?
-- Es la unica forma de saber si el modelo esta bien ajustado o solo tuvo suerte.
CREATE OR REPLACE VIEW ledger.calibration AS
SELECT
    sport,
    width_bucket(model_prob, 0, 1, 10) AS decil,
    round(min(model_prob)::numeric, 2) || ' - ' || round(max(model_prob)::numeric, 2) AS rango,
    count(*)                            AS picks,
    round(avg(model_prob)::numeric, 4)  AS prob_predicha,
    round((count(*) FILTER (WHERE result = 'WIN'))::numeric
          / nullif(count(*) FILTER (WHERE result IN ('WIN','LOSS')), 0), 4) AS prob_observada
FROM ledger.picks
WHERE settled_at IS NOT NULL AND result IN ('WIN','LOSS')
GROUP BY sport, decil
ORDER BY sport, decil;
