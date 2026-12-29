-- Lo que cada equipo PERMITE por juego, con fecha de corte.
-- Una fila por equipo y dia: no se sobrescribe, para poder medir sin mirar el futuro.

CREATE TABLE IF NOT EXISTS core.team_allowed (
    sport       text         NOT NULL,
    team        text         NOT NULL,
    as_of       date         NOT NULL,
    games       smallint     NOT NULL CHECK (games > 0),
    points      numeric(5,1) NOT NULL,
    rebounds    numeric(5,1) NOT NULL,
    assists     numeric(5,1) NOT NULL,
    threes      numeric(5,1) NOT NULL,
    source      text         NOT NULL,
    recorded_at timestamptz  NOT NULL DEFAULT now(),
    PRIMARY KEY (sport, team, as_of)
);

ALTER TABLE core.team_allowed ENABLE ROW LEVEL SECURITY;
