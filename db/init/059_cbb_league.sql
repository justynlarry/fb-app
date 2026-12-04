-- Men's college basketball joins as a fourth league, 'cbb' (live scores first, 2026-12-04).
-- Teams and games come from ESPN's Division I scoreboard, like the NBA. Widen the league checks on games and teams.
ALTER TABLE games DROP CONSTRAINT games_league_check;
ALTER TABLE games ADD CONSTRAINT games_league_check CHECK (league IN ('cfb', 'nfl', 'nba', 'cbb'));

ALTER TABLE teams DROP CONSTRAINT teams_league_check;
ALTER TABLE teams ADD CONSTRAINT teams_league_check CHECK (league IN ('cfb', 'nfl', 'nba', 'cbb'));
