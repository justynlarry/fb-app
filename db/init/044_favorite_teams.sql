-- Teams each user has starred ("My teams"): a star on their rows and a filter on Scores / Predictions.
CREATE TABLE favorite_teams (
    user_id   INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    team_id   INTEGER NOT NULL REFERENCES teams (id),
    added_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, team_id)
);

