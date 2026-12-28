-- Proyecciones por jugador: una fila por linea, escrita ANTES del partido.
--
-- Guarda tambien lo que no se recomendo: calibrar solo con los elegidos sesga
-- la medicion. `recorded_at` lo pone la base, asi que una carga tardia se nota.

CREATE SCHEMA IF NOT EXISTS core;

CREATE TABLE IF NOT EXISTS core.player_projections (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sport          text          NOT NULL,
    event_key      text          NOT NULL,   -- 'NBA:2026-12-28:NO@TOR'
    starts_at      timestamptz   NOT NULL,
    team           text          NOT NULL,
    player         text          NOT NULL,
    market         text          NOT NULL CHECK (market IN
                   ('points','rebounds','assists','pts_reb','pts_ast','reb_ast','pts_reb_ast','threes')),
    book           text          NOT NULL,
    line           numeric(5,1)  NOT NULL,
    over_odds      integer       NOT NULL,
    under_odds     integer       NOT NULL,
    projection     numeric(6,2)  NOT NULL,
    prob_over      numeric(5,4)  NOT NULL CHECK (prob_over > 0 AND prob_over < 1),  -- sin contar empates
    pick_rank      smallint,                 -- 1..5 si se recomendo; NULL si no
    pick_side      text          CHECK (pick_side IN ('over','under')),
    risk_note      text,
    model_version  text          NOT NULL,
    projected_at   timestamptz   NOT NULL,
    recorded_at    timestamptz   NOT NULL DEFAULT now(),
    actual_value   numeric(6,2),
    settled_at     timestamptz,
    CONSTRAINT proyeccion_unica UNIQUE (event_key, player, market, book, line, model_version),
    CONSTRAINT proyectada_antes_del_partido CHECK (projected_at < starts_at),
    CONSTRAINT recomendacion_completa CHECK ((pick_rank IS NULL) = (pick_side IS NULL))
);

CREATE INDEX IF NOT EXISTS player_projections_pendientes
    ON core.player_projections (starts_at) WHERE settled_at IS NULL;

ALTER TABLE core.player_projections ENABLE ROW LEVEL SECURITY;
