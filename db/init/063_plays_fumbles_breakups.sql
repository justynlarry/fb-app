-- 063_plays_fumbles_breakups.sql (2026-12-05, plan-2027 section 10.1, X-PBP): two more play flags from the
-- sportsdataverse file, for the play-level luck measure. Filled by cfb/plays.py on the next load of each season.
--   is_fumble   the file's fumble_vec = 1: every fumble, whoever recovered it
--   is_breakup  the file's pass_breakup_player is filled: a pass broken up by a defender
ALTER TABLE plays
    ADD COLUMN is_fumble  boolean NOT NULL DEFAULT false,
    ADD COLUMN is_breakup boolean NOT NULL DEFAULT false;
