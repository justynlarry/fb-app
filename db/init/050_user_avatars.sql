-- Each user's avatar (2026-12-03): one key from main.py AVATARS (e.g. 'loki-toboggan'), NULL = not chosen yet
-- (pages show the user's initials instead).  The keys are the file names in static/img/avatars/.

ALTER TABLE users ADD COLUMN avatar TEXT;