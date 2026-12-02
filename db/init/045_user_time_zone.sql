-- Each user's display time zone for kickoff times on the pages. Times are stored in UTC; the worker,
-- its schedules and the pick bet-time rules stay in Mountain. main.py TIME_ZONES lists the allowed values.
ALTER TABLE users ADD COLUMN time_zone TEXT NOT NULL DEFAULT 'America/Denver';
