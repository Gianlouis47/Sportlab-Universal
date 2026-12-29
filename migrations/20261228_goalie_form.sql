-- Porteros NHL con fecha de corte: abridor, tiros y goles recibidos.
-- Una fila por portero, equipo y dia; no se sobrescribe.

CREATE TABLE IF NOT EXISTS core.goalie_form (
    season        integer     NOT NULL,
    team          text        NOT NULL,
    goalie        text        NOT NULL,
    as_of         date        NOT NULL,
    starts        smallint    NOT NULL CHECK (starts >= 0),
    shots_against integer     NOT NULL CHECK (shots_against >= 0),
    goals_against integer     NOT NULL CHECK (goals_against BETWEEN 0 AND shots_against),
    save_pct      numeric(5,4) GENERATED ALWAYS AS
                  (CASE WHEN shots_against > 0 THEN 1 - goals_against::numeric / shots_against END) STORED,
    source        text        NOT NULL,
    recorded_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (season, team, goalie, as_of)
);

ALTER TABLE core.goalie_form ENABLE ROW LEVEL SECURITY;
