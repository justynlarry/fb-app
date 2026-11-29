-- pick_log.predicted_at: when the prediction a pick used was made (predictions.created_at at record time).
-- Review 2026-11-29 finding 4: record_picks never checked the prediction's age, so a failed or slow morning
-- update made the 6 AM bet-time pick from the previous day's line with nothing to show it.
-- Stale picks are flagged (cfb/picks.py, the snapshot's job_runs message and the alert), never excluded:
-- excluding them would change the 019/022 bet-time rule.  NULL on rows saved before this column existed.
-- Claude typed this at the user's request (CLAUDE.md typing rule unchanged).
-- Adding a column doesn't change pick_results / pick_results_bettable (their p.* was fixed when they were made).

ALTER TABLE pick_log ADD COLUMN predicted_at TIMESTAMPTZ;
