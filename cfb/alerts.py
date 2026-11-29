"""Push alerts to a phone through ntfy (https://ntfy.sh), so a failure doesn't sit unseen in job_runs.

Review 2026-11-29 finding 2.  Claude typed this module at the user's request (CLAUDE.md typing rule unchanged).

Set NTFY_URL in .env to the full topic URL, e.g. https://ntfy.sh/<a long random topic name>, and subscribe to the
same topic in the ntfy phone app.  Unset = alerts are only printed (the worker log).
On the public ntfy.sh server anyone who knows the topic name can read it, so messages carry only job names, counts
and short error texts, never keys or data; redact() removes anything that looks like a key first.

Two kinds:
    failure(job, message)   right away, from status.job_run whenever a job ends not OK
    digest()                once a day (job 'alert_digest'): failures and hung jobs in the last 24 h, API quota,
                            the newest backup's age and size, picks made from stale predictions
"""

import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from cfb.db import connect

BACKUP_DIR = Path("/backups")      # mounted read-only into the worker (docker-compose.yml)
BACKUP_MAX_HOURS = 30              # the nightly dump runs once a day
BACKUP_MIN_BYTES = 20_000_000      # the nightly dump is ~33 MB (Nov 2026); much smaller = something went wrong
CFBD_LOW = 100                     # warn when CFBD calls left this month fall below this
ODDS_LOW = 60                      # ... Odds API credits (10 snapshots)
HUNG_HOURS = 2                     # a job_runs row this old with no finished_at is hung (or killed by a restart)

KEY_PATTERN = re.compile(r"(apiKey=|api_key=|Bearer\s+|token=)[^\s&'\"]+", re.I)


def redact(text):
    return KEY_PATTERN.sub(r"\1***", text or "")


def send(title, message, priority="default", tags=None):
    """One push.  Never raises: an alert that fails must not break the job that sent it."""
    title, message = redact(title)[:120], redact(message)[:1000]
    url = os.environ.get("NTFY_URL")
    if not url:
        print(f"ALERT (NTFY_URL not set): {title}: {message}")
        return False
    headers = {"Title": title, "Priority": priority}
    if tags:
        headers["Tags"] = tags
    for attempt in (1, 2, 3):
        try:
            resp = httpx.post(url, content=message.encode(), headers=headers, timeout=15)
            if resp.status_code < 300:
                return True
            print(f"ntfy answered {resp.status_code}")
        except httpx.HTTPError as err:
            print(f"ntfy send failed ({attempt}/3): {err!r}")
        time.sleep(5 * attempt)
    return False


# Jobs with a retry later in the morning: their first failure is a normal-priority push (no alarm), since the
# retry usually fixes it; the digest at 07:45 says whether it did.
RETRIED_JOBS = {"daily_update": "05:30 and 07:30", "cfbd_fetch": "05:30 and 07:30", "nfl_daily_update": "05:45"}


def failure(job, message):
    if job in RETRIED_JOBS:
        send(f"Sports Predictor: {job} failed (retry at {RETRIED_JOBS[job]})", message or "no message",
             priority="default", tags="hourglass")
    else:
        send(f"Sports Predictor: {job} failed", message or "no message", priority="high", tags="warning")


def newest_backup():
    """(age in hours, size in bytes, file name) of the newest dump, or None if there's none."""
    if not BACKUP_DIR.is_dir():
        return None
    dumps = sorted(BACKUP_DIR.glob("cfb-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].dump"),   # nightly only, not manual
                   key=lambda p: p.stat().st_mtime)
    if not dumps:
        return None
    newest = dumps[-1]
    age = (time.time() - newest.stat().st_mtime) / 3600
    return age, newest.stat().st_size, newest.name


# Per job, last 24 h; last_ok = the latest finished run was OK (a failure a retry fixed is "recovered", not a problem)
DIGEST_SQL = """
SELECT job,
       count(*) FILTER (WHERE finished_at IS NOT NULL AND NOT ok) AS failed,
       count(*) FILTER (WHERE finished_at IS NULL AND started_at < now() - %(hung)s * interval '1 hour') AS hung,
       count(*) FILTER (WHERE ok) AS ok,
       (array_agg(ok ORDER BY started_at DESC) FILTER (WHERE finished_at IS NOT NULL))[1] AS last_ok
FROM job_runs
WHERE started_at >= now() - interval '24 hours'
GROUP BY job
ORDER BY job
"""

STALE_PICKS_SQL = """
SELECT count(*)
FROM pick_log
WHERE recorded_at >= now() - interval '24 hours'
  AND predicted_at < recorded_at - %(hours)s * interval '1 hour'
"""

# The latest odds snapshot's message, if it found events that matched none of our games (odds.save_snapshot)
UNMATCHED_SQL = """
SELECT message FROM job_runs
WHERE job = 'odds_snapshot' AND started_at >= now() - interval '24 hours' AND message LIKE '%%unmatched%%'
ORDER BY started_at DESC LIMIT 1
"""


def digest():
    """The daily summary.  High priority if anything needs a look, otherwise a quiet 'all OK'."""
    from cfb.picks import STALE_HOURS          # here, not at the top: picks imports the models (slow, heavy)

    problems, lines = [], []
    with connect() as conn:
        for job, failed, hung, ok, last_ok in conn.execute(DIGEST_SQL, {"hung": HUNG_HOURS}).fetchall():
            if hung or (failed and not last_ok):
                problems.append(f"{job}: {failed} failed, {hung} hung, {ok} OK")
            elif failed:
                lines.append(f"{job}: {failed} failed, then recovered")
        quota = dict(conn.execute("SELECT source, remaining FROM api_quota").fetchall())
        stale = conn.execute(STALE_PICKS_SQL, {"hours": STALE_HOURS}).fetchone()[0]
        unmatched = conn.execute(UNMATCHED_SQL).fetchone()

    for source, low in (("cfbd", CFBD_LOW), ("odds_api", ODDS_LOW)):
        left = quota.get(source)
        lines.append(f"{source}: {left if left is not None else '?'} left")
        if left is not None and left < low:
            problems.append(f"{source} quota low: {left} left this month")
    if unmatched:
        problems.append(f"odds events not matched to our games: {unmatched[0]}")
    if stale:
        problems.append(f"{stale} picks in the last 24 h used a prediction over {STALE_HOURS} h old")

    backup = newest_backup()
    if backup is None:
        problems.append("no backup file found in ./backups")
    else:
        age, size, name = backup
        lines.append(f"backup {name}: {age:.0f} h old, {size / 1e6:.0f} MB")
        if age > BACKUP_MAX_HOURS:
            problems.append(f"newest backup is {age:.0f} h old")
        if size < BACKUP_MIN_BYTES:
            problems.append(f"newest backup is only {size / 1e6:.1f} MB")

    today = datetime.now(timezone.utc).astimezone().strftime("%a %b %-d")
    if problems:
        send(f"Sports Predictor: {len(problems)} to check ({today})", "\n".join(problems + [""] + lines),
             priority="high", tags="warning")
    else:
        send(f"Sports Predictor: all OK ({today})", "\n".join(lines), priority="low", tags="white_check_mark")
    return problems


if __name__ == "__main__":
    # docker compose exec worker python -m cfb.alerts      sends a test push and today's digest
    send("Sports Predictor: test", "If you can read this, alerts work.")
    print(digest())
