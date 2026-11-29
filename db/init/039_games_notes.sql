-- 039: CFBD's game notes ("Allstate Sugar Bowl", "CFP Semifinal at the ...") and a CFP flag derived from them.
-- Results (college, All weeks) counts CFP games with the regular season and shows bowls in their own row; stopping
-- rule 5C does the same (model-tests §11.9).
-- Rule: postseason + notes mention "playoff" or the word "CFP". It matches every CFP game 2017-2025 in CFBD's data;
-- only the two 2016 semifinals have blank notes (before any backtest season we judge on).
-- Claude typed it at the user's request (rule unchanged).

ALTER TABLE games ADD COLUMN IF NOT EXISTS notes TEXT;

ALTER TABLE games ADD COLUMN IF NOT EXISTS is_cfp BOOLEAN
    GENERATED ALWAYS AS (season_type = 'postseason' AND coalesce(notes, '') ~* '(playoff|\mcfp\M)') STORED;

-- Backfill from the stored /games responses (one per season; no API calls).
UPDATE games g
SET notes = n.notes
FROM (
    SELECT (e->>'id')::int AS cfbd_id, nullif(e->>'notes', '') AS notes
    FROM api_responses a, jsonb_array_elements(a.body) e
    WHERE a.source = 'cfbd' AND a.endpoint = '/games'
) n
WHERE g.league = 'cfb'
  AND g.cfbd_id = n.cfbd_id
  AND g.notes IS DISTINCT FROM n.notes;
