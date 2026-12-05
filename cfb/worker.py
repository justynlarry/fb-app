"""Background worker.

- Live scores from ESPN, college and NFL: every 30 s while games are on, every 10 min otherwise.
- Every morning: refresh this season from CFBD (games, stats, lines, latest week's QBs: 4 calls),
  re-predict upcoming games, save kickoff weather forecasts (Open-Meteo); retried if it didn't finish.
  A retry reloads from the stored CFBD responses if the morning's fetch already succeeded (0 calls).
  Then the NFL update (nflverse; predictions first, injuries and weather after) with its own retry, and the
  odds snapshots, each followed by our picks.  A snapshot missed by a worker restart or a failure is caught
  up (snapshot_catch_up).  Every failed job pushes an alert, plus a daily digest (cfb/alerts.py).

The times and poll speeds are settings (cfb/schedule.py has the format and the defaults), editable on
the admin page.  The worker re-reads them every 5 minutes and rebuilds its jobs if they changed.
"""

import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from cfb import alerts, coach_watch, coordinators, espn, nfl_availability, nfl_injuries, nfl_model, nfl_venues, nflverse, schedule
from cfb import settings as app_settings
from cfb.backfill import refresh_recent_qbs
from cfb.db import connect
from cfb.drives import load_drives
from cfb.load import fetch_season_updates, load_season
from cfb import cbb_live, nba_live, paper, plays
from cfb.model import build_rows, predict_upcoming
from cfb.odds import save_snapshot
from cfb.picks import record_picks
from cfb.status import job_run, quota_remaining, ran_ok_today, runs_since
from cfb.weather import NFL_DAYS_AHEAD, update_forecasts

FAST = 30           # fallback poll speeds (seconds), used only if the settings can't be read
SLOW = 600
TIMEZONE = os.environ.get("TZ", "America/Denver")
RELOAD_MINUTES = 5  # how often the worker re-reads its schedule from the settings (and checks for missed snapshots)
CFBD_RETRY_FLOOR = 40   # a retry won't fetch from CFBD with fewer calls than this left this month
CATCH_UP_HOURS = 6      # a missed odds snapshot is made up if noticed within this long (inside the NFL Monday window)
CATCH_UP_WAIT = 10      # minutes after the scheduled time before treating a snapshot as missed
CATCH_UP_ATTEMPTS = 2   # extra snapshots allowed per missed time (each costs ~6 Odds API credits)
ODDS_FLOOR = 30         # no catch-up snapshot with fewer Odds API credits than this left

loaded_schedule = {}    # the schedule the scheduler is running now (job name -> times)


def games_window_open():
    """True if any game (any league) kicked off in the last 5 hours or kicks off in the next 15 minutes."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM games
                WHERE start_time BETWEEN now() - interval '5 hours'
                                       AND now() + interval '15 minutes'
            )
            """
        ).fetchone()
    return row[0]


def current_season():
    """The football season for today. January bowls belong to the previous fall's season."""
    today = datetime.now()
    return today.year if today.month >= 8 else today.year - 1


def games_near(season, league="cfb"):
    """True if the league has games within 3 days back or 10 days ahead (i.e. it's in season)."""
    with connect() as conn:
        row = conn.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM games
                WHERE league = %s
                  AND season = %s
                  AND start_time BETWEEN now() - interval '3 days'
                                     AND now() + interval '10 days'
            )
            """,
            (league, season),
        ).fetchone()
    return row[0]


def fetch_cfbd(season, retry):
    """Today's CFBD refresh (games, stats, lines, then the latest week's QBs: 4 calls), recorded as its own job
    'cfbd_fetch'.  If it already succeeded today, only reload from the stored responses (0 calls), so a retry
    after a later step failed doesn't pay again.  A retry won't fetch below CFBD_RETRY_FLOOR calls left."""
    if ran_ok_today("cfbd_fetch"):
        print("CFBD already fetched today: reloading from the stored responses (0 calls)")
        load_season(season)
        return
    if retry:
        left = quota_remaining("cfbd")
        if left is not None and left < CFBD_RETRY_FLOOR:
            raise RuntimeError(f"retry skipped: {left} CFBD calls left this month (floor {CFBD_RETRY_FLOOR})")
    with job_run("cfbd_fetch") as run:
        fetch_season_updates(season)
        load_season(season)
        refresh_recent_qbs(season)
        run.message = f"refreshed {season} (4 calls)"


def drives_job(season):
    """This season's CFBD drives (1 call; job 'drives'), for possession time and the drive stats.
    Runs on its own after the predictions, so a failure here can't touch them.  If it already
    succeeded today (a retry of the daily update), it reloads the stored copy instead (0 calls)."""
    refresh = not ran_ok_today("drives")
    with job_run("drives") as run:
        try:
            loaded, skipped = load_drives(season, refresh=refresh)
            calls = 1 if refresh else 0
            run.message = f"{loaded} drives, {skipped} skipped ({calls} CFBD call)"
        except Exception as err:
            print(f"drives FAILED: {err!r}")
            run.fail(repr(err))


def daily_update(retry=False):
    """Refresh this season from CFBD and re-predict upcoming games. Skips in the off-season."""
    season = current_season()
    with job_run("daily_update") as run:
        if not games_near(season):
            print(f"daily update: no {season} games this week or next, skipping")
            run.message = "skipped: no games this week or next"
            return
        print(f"daily update: refreshing {season} (5 CFBD calls) and re-predicting")
        try:
            fetch_cfbd(season, retry)
            rows = build_rows(season)       # built once, shared with the paper models below
            predict_upcoming(season, rows=rows)
            update_forecasts()
            run.message = f"refreshed {season}, re-predicted, weather saved"
        except Exception as err:
            print(f"daily update FAILED: {err!r}")
            run.fail(repr(err))
            return
    drives_job(season)
    paper_models(season, rows)


def paper_models(season, rows):
    """The paper models (cfb/paper.py), after the live prediction so a failure here can't touch it; then the
    health check.  Each is its own job_runs row ('paper_models', 'paper_check')."""
    with job_run("paper_models") as run:
        try:
            saved, errors = paper.run(season, rows)
            run.message = ", ".join(f"{v} {n}" for v, n in saved.items())
            for e in errors:
                run.fail(e)
        except Exception as err:
            print(f"paper models FAILED: {err!r}")
            run.fail(repr(err))
    try:
        paper.check(season)
    except Exception as err:
        print(f"paper check FAILED: {err!r}")


def daily_retry():
    """Run the daily update again if this morning's didn't finish (checked in job_runs, so restarts don't matter)."""
    if not ran_ok_today("daily_update"):
        print("daily update hasn't finished today, retrying.")
        daily_update(retry=True)


def nfl_injuries_job(season):
    """Today's nflverse injury reports for the Overrides page (job 'nfl_injuries').  Runs on its own,
    so a failure here doesn't stop the NFL predictions."""
    with job_run("nfl_injuries") as run:
        try:
            saved = nfl_injuries.load_injuries(season)
            run.message = f"{saved} injury rows"
        except Exception as err:
            print(f"NFL injuries FAILED: {err!r}")
            run.fail(repr(err))


def nfl_weather_job():
    """NFL stadiums from ESPN, then kickoff forecasts for open-air NFL games (job 'nfl_weather').
    Runs on its own, so a failure here never stops the NFL predictions."""
    with job_run("nfl_weather") as run:
        try:
            linked, missing = nfl_venues.sync_venues(days=NFL_DAYS_AHEAD)
            saved = update_forecasts("nfl", days=NFL_DAYS_AHEAD)
            run.message = f"{linked} games linked to stadiums, {saved} forecasts"
            if missing:
                run.message += f", {missing} without stadium coordinates"
        except Exception as err:
            print(f"NFL weather FAILED: {err!r}")
            run.fail(repr(err))


def nfl_daily_update():
    """Reload this NFL season from nflverse (free, no API key) and re-predict upcoming games.
    Order (review 2026-11-29): predictions and paper models first, so they're saved well before the 6 AM snapshot
    (the NFL Monday bet time); then injuries and weather, which are display only and can be slow (Open-Meteo retries)."""
    season = current_season()
    if not games_near(season, "nfl"):
        with job_run("nfl_daily_update") as run:
            print(f"NFL daily update: no {season} games this week or next, skipping")
            run.message = "skipped: no NFL games this week or next"
        return
    rows = None
    with job_run("nfl_daily_update") as run:
        print(f"NFL daily update: reloading {season} from nflverse and re-predicting")
        try:
            nflverse.load_seasons([season])
            rows = nfl_model.season_rows_through(season)      # built once, shared with the NFL paper models
            nfl_model.predict_upcoming(season, rows=rows)
            run.message = f"reloaded {season} from nflverse and re-predicted"
        except Exception as err:
            print(f"NFL daily update FAILED: {err!r}")
            run.fail(repr(err))
            rows = None
    if rows is not None:
        nfl_paper_models(season, rows)
    nfl_injuries_job(season)            # each on its own: a failure here never touches the predictions
    nfl_availability_job(season)        # after the injury report: non-QB starters' availability (Overrides, shadow)
    nfl_weather_job()


def nfl_availability_job(season):
    """Flagged non-QB starters for the next 10 days' NFL games (cfb/nfl_availability.py, table nfl_availability):
    display on Overrides and input of the nfl-v3-auto-avail shadow, never the model (job 'nfl_availability')."""
    with job_run("nfl_availability") as run:
        try:
            saved, games = nfl_availability.run(season)
            run.message = f"{saved} flagged starters in {games} games"
        except Exception as err:
            print(f"NFL availability FAILED: {err!r}")
            run.fail(repr(err))


def nfl_retry():
    """Run the NFL update again if this morning's didn't finish OK (before the 6 AM NFL bet time)."""
    if not ran_ok_today("nfl_daily_update"):
        print("NFL update hasn't finished today, retrying.")
        nfl_daily_update()


def nfl_paper_models(season, rows):
    """NFL paper models (cfb/paper.py run_nfl) after the live NFL prediction, then their check
    (jobs 'paper_models_nfl', 'paper_check_nfl')."""
    with job_run("paper_models_nfl") as run:
        try:
            saved, errors = paper.run_nfl(season, rows)
            run.message = ", ".join(f"{v} {n}" for v, n in saved.items())
            for e in errors:
                run.fail(e)
        except Exception as err:
            print(f"NFL paper models FAILED: {err!r}")
            run.fail(repr(err))
    try:
        paper.check(season, "nfl")
    except Exception as err:
        print(f"NFL paper check FAILED: {err!r}")


def odds_snapshot():
    """Save every book's current lines (3 Odds API credits per league in season), then our picks."""
    season = current_season()
    with job_run("odds_snapshot") as run:
        saved = []
        notes = []
        for league in ("cfb", "nfl"):
            if not games_near(season, league):
                continue
            try:
                _, unmatched = save_snapshot(league)
                if unmatched:
                    notes.append(f"{league} {len(unmatched)} unmatched: " + ", ".join(unmatched[:3]))
            except Exception as err:
                print(f"odds snapshot ({league}) FAILED: {err!r}")
                run.fail(f"{league} snapshot: {err!r}")
                continue        # no fresh lines: don't record picks against old ones
            try:
                _, stale = record_picks(league)
                if stale:
                    notes.append(f"{league} {stale} picks from a stale prediction")
            except Exception as err:
                print(f"recording {league} picks FAILED: {err!r}")
                run.fail(f"{league} picks: {err!r}")
                continue
            saved.append(league)
        if run.ok:
            run.message = "saved " + (", ".join(saved) if saved else "nothing (no games near)")
            if notes:
                run.message += "; " + "; ".join(notes)


def last_scheduled_snapshot(now):
    """The most recent scheduled odds-snapshot time at or before `now` (local, aware), or None."""
    latest = None
    for entry in loaded_schedule.get("odds_snapshot", []):
        hour, minute = (int(x) for x in entry["time"].split(":"))
        for back in range(8):
            day = (now - timedelta(days=back)).date()
            when = datetime(day.year, day.month, day.day, hour, minute, tzinfo=now.tzinfo)
            if when <= now and schedule.runs_on(entry, schedule.DAYS[when.weekday()]):
                latest = when if latest is None or when > latest else latest
                break
    return latest


def snapshot_catch_up(scheduler):
    """Make up a missed odds snapshot (worker down at its time, or it failed).  Runs at start and every
    RELOAD_MINUTES.  A late snapshot inside the same window is what the bet-time rules (019/022) already use, so
    this changes no rule: it only stops a missed 6 AM Monday from leaving NFL games with no Early pick."""
    now = datetime.now(ZoneInfo(TIMEZONE))
    due = last_scheduled_snapshot(now)
    if due is None or not (timedelta(minutes=CATCH_UP_WAIT) <= now - due <= timedelta(hours=CATCH_UP_HOURS)):
        return
    ok_runs, all_runs = runs_since("odds_snapshot", due - timedelta(minutes=1))
    if ok_runs or all_runs > CATCH_UP_ATTEMPTS:
        return          # it ran, or it was already retried enough (each failure has pushed an alert)
    upcoming = [j.next_run_time for j in scheduler.get_jobs() if j.id.startswith("odds_snapshot_") and j.next_run_time]
    if upcoming and min(upcoming) - now < timedelta(hours=1):
        return          # the next scheduled one is close enough
    left = quota_remaining("odds_api")
    if left is not None and left < ODDS_FLOOR:
        print(f"snapshot catch-up skipped: {left} Odds API credits left (floor {ODDS_FLOOR})")
        return
    print(f"odds snapshot due {due:%a %H:%M} didn't run OK: catching up now")
    odds_snapshot()


def alert_digest():
    """Once a day: failures and hung jobs, quota, backups, stale picks (cfb/alerts.py), as a push."""
    with job_run("alert_digest") as run:
        problems = alerts.digest()
        run.message = f"{len(problems)} to check" if problems else "all OK"


def coach_watch_job():
    """Look for mid-season head-coach changes on ESPN; they stay pending until an admin confirms them."""
    season = current_season()
    with job_run("coach_watch") as run:
        if not games_near(season):
            run.message = "skipped: no games this week or next"
            return
        counts = coach_watch.run(season)
        run.message = ", ".join(f"{k} {v}" for k, v in counts.items() if v)
        if counts["failed"]:
            run.fail(f"{counts['failed']} teams failed")


def nba_schedule_job():
    """Load the next 7 days of NBA games from ESPN (the live poll only sees today's)."""
    with job_run("nba_schedule") as run:
        seen = espn.sync_upcoming("nba")
        run.message = f"{seen} games in the next 7 days"


def cbb_schedule_job():
    """Load the next 7 days of men's college basketball games from ESPN (the live poll only sees today's)."""
    with job_run("cbb_schedule") as run:
        seen = espn.sync_upcoming("cbb")
        run.message = f"{seen} games in the next 7 days"


def season_schedule_job():
    """Weekly: the rest of the NBA and college basketball seasons from ESPN (espn.sync_season_ahead), so team pages
    list every scheduled game, not just the next 7 days.  Each league in its own try; any failure fails the run."""
    with job_run("season_schedule") as run:
        parts, failed = [], []
        for league in ("nba", "cbb"):
            try:
                seen = espn.sync_season_ahead(league)
            except Exception as err:            # one league's failure shouldn't stop the other
                failed.append(f"{league}: {err!r}")
                continue
            if seen is None:
                parts.append(f"{league}: no week-1 Monday set for this season (espn.py)")
            else:
                parts.append(f"{league} {seen} games")
        run.message = "; ".join(parts + failed)
        if failed:
            raise RuntimeError(run.message)


def nba_daily_job():
    """nba-v1, paper only (model-tests.md 13.6): last night's box scores from ESPN, then predictions for the next
    days.  Runs before the 06:00 MT game-day bet time, so the morning's paper row is the one graded."""
    season = nba_live.current_season()
    with job_run("nba_daily") as run:
        if not games_near(season, "nba"):
            run.message = "skipped: no NBA games this week or next"
            return
        boxes = nba_live.load_boxscores()
        predicted = nba_live.predict_upcoming(season)
        run.message = f"{boxes} box scores, {predicted} games predicted"


def cbb_daily_job():
    """cbb-v1, paper only (model-tests.md section 15): this season's box scores from sportsdataverse, then predictions
    for the next days.  The first run after a worker restart also trains the points model (~5 minutes)."""
    season = cbb_live.current_season()
    with job_run("cbb_daily") as run:
        if not games_near(season, "cbb"):
            run.message = "skipped: no college basketball games this week or next"
            return
        games, boxes, missing = cbb_live.load_boxscores(season)
        predicted = cbb_live.predict_upcoming(season)
        run.message = (f"{games} finished games, {boxes} box rows ({missing} games without a box), "
                       f"{predicted} games predicted")


def plays_job():
    """This season's college football play-by-play from sportsdataverse (free, 0 CFBD calls; job 'plays'),
    for the game and team pages.  Display only, never a model input.  sportsdataverse refreshes the
    file around 07:00 MT."""
    season = current_season()
    with job_run("plays") as run:
        if not games_near(season):
            run.message = "skipped: no games this week or next"
            return
        games, saved = plays.load_season(season)
        run.message = f"{saved} plays in {games} games"


def paper_models_late_job():
    """v6-all (paper.LATE_VERSIONS, plan-2027 11.2) after the 08:00 plays job, then its own check
    (jobs 'paper_models_late', 'paper_check_late').  Never a pick; skipped off-season like the plays job."""
    season = current_season()
    with job_run("paper_models_late") as run:
        if not games_near(season):
            run.message = "skipped: no games this week or next"
            return
        saved, errors = paper.run_late(season)
        run.message = ", ".join(f"{v} {n}" for v, n in saved.items())
        for e in errors:
            run.fail(e)
    try:
        paper.check(season, "late")
    except Exception as err:
        print(f"late paper check FAILED: {err!r}")


def coordinator_watch_job():
    """Keep coordinators current from Wikipedia: add the season's rows, queue mid-season changes for an admin."""
    season = current_season()
    with job_run("coordinator_watch") as run:
        if not games_near(season):
            run.message = "skipped: no games this week or next"
            return
        counts = coordinators.run(season)
        run.message = ", ".join(f"{k} {v}" for k, v in counts.items() if v)


# Job name (as in cfb/schedule.py) -> the function that runs it
JOB_FUNCTIONS = {
    "daily_update": daily_update,
    "daily_retry": daily_retry,
    "nfl_daily_update": nfl_daily_update,
    "nfl_retry": nfl_retry,
    "alert_digest": alert_digest,
    "odds_snapshot": odds_snapshot,
    "coach_watch": coach_watch_job,
    "coordinator_watch": coordinator_watch_job,
    "nba_schedule": nba_schedule_job,
    "nba_daily": nba_daily_job,
    "cbb_schedule": cbb_schedule_job,
    "cbb_daily": cbb_daily_job,
    "season_schedule": season_schedule_job,
    "plays": plays_job,
    "paper_models_late": paper_models_late_job,
}


def wanted_schedule():
    """The schedule in the settings, checked the same way the admin page checks it."""
    jobs = schedule.check(app_settings.get("job_schedule"), schedule.DEFAULT_JOB_SCHEDULE)
    odds = schedule.check(app_settings.get("odds_schedule"), schedule.DEFAULT_ODDS_SCHEDULE)
    return {**jobs, **odds}


def apply_schedule(scheduler):
    """(Re)build the scheduled jobs from the settings, if they changed.  A bad or unreadable
    schedule is reported and the jobs already running are kept."""
    try:
        wanted = wanted_schedule()
    except Exception as err:
        print(f"schedule NOT reloaded, keeping the current one: {err!r}")
        return
    if wanted == loaded_schedule:
        return
    for job in scheduler.get_jobs():
        if job.id not in ("reload_schedule", "snapshot_catch_up"):
            scheduler.remove_job(job.id)
    for name, entries in wanted.items():
        for i, entry in enumerate(entries):
            scheduler.add_job(JOB_FUNCTIONS[name], schedule.trigger(entry, TIMEZONE), id=f"{name}_{i}",
                              misfire_grace_time=3600, coalesce=True)
    loaded_schedule.clear()
    loaded_schedule.update(wanted)
    for name, entries in wanted.items():
        print(f"schedule: {name}: {schedule.describe(entries)}")


def poll_speeds():
    """Seconds between ESPN polls (while games are on, otherwise), from the settings."""
    try:
        return app_settings.get("poll_fast_seconds"), app_settings.get("poll_slow_seconds")
    except Exception as err:
        print(f"poll speeds not readable, using {FAST}/{SLOW} s: {err!r}")
        return FAST, SLOW


def main():
    print("worker started")

    # Scheduled jobs run in the background; the live-score loop below keeps going
    scheduler = BackgroundScheduler(timezone=TIMEZONE)
    apply_schedule(scheduler)
    scheduler.add_job(apply_schedule, "interval", minutes=RELOAD_MINUTES, args=[scheduler],
                      id="reload_schedule", coalesce=True)
    # Missed odds snapshots: checked once right after start (a restart is the usual cause), then every few minutes
    scheduler.add_job(snapshot_catch_up, "interval", minutes=RELOAD_MINUTES, args=[scheduler],
                      id="snapshot_catch_up", coalesce=True, next_run_time=datetime.now(ZoneInfo(TIMEZONE)) + timedelta(seconds=30))
    scheduler.start()
    first = min((j for j in scheduler.get_jobs() if j.id not in ("reload_schedule", "snapshot_catch_up")),
                key=lambda j: j.next_run_time)
    print(f"next scheduled job: {first.id} at {first.next_run_time}")

    while True:
        live = 0
        try:
            live = espn.poll()
        except Exception as err:
            # A network blip or a strange ESPN response shouldn't kill the worker
            print(f"ESPN poll failed: {err!r}")

        fast, slow = poll_speeds()
        if live > 0 or games_window_open():
            time.sleep(fast)
        else:
            time.sleep(slow)


if __name__ == "__main__":
    main()
