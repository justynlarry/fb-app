"""Live scores from ESPN's public scoreboard feed.

ESPN doesn't document this feed and can change it without notice, so every
field is read with .get() and one strange game never stops the rest.
For college football, ESPN's event and team ids are the same as CFBD's.
For the NFL, ESPN is also the schedule source: each poll adds or updates
that week's teams and games (sync_schedule).  ESPN reuses id numbers across
leagues, so every lookup is by (league, espn_id).
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import psycopg

from cfb.db import connect

# One ESPN scoreboard per league.  "groups": 80 = all FBS games, 50 = all Division I basketball games
# (a Saturday has ~120); the NFL and NBA feeds need no filter.
SCOREBOARDS = {
    "cfb": ("https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard",
            {"groups": 80, "limit": 300}),
    "nfl": ("https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard",
            {}),
    "nba": ("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
            {}),
    "cbb": ("https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard",
            {"groups": 50, "limit": 400}),
}
LEAGUES = ("cfb", "nfl", "nba", "cbb")

# The NBA scoreboard leaves out timeouts; ESPN's per-game summary has them, one request per live game.
# (It has a possession flag too, but ESPN never sets it for the NBA, so NBA games show no ball.)
SUMMARIES = {
    "nba": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary",
}
SCHEDULE_FROM_ESPN = ("nfl", "nba", "cbb")    # leagues whose teams/games come from ESPN (college football uses CFBD)
SEASON_TYPES = {1: "preseason", 2: "regular", 3: "postseason"}  # ESPN's season "type" codes

# ESPN numbers NFL playoff weeks 1-5; nflverse (our schedule of record) numbers them 19-22.
# ESPN's week 4 is the Pro Bowl, which we don't store.
NFL_PLAYOFF_WEEKS = {1: 19, 2: 20, 3: 21, 5: 22}   # wild card, divisional, conference, Super Bowl

# ESPN sends no week number for the NBA, so we count our own: Monday to Sunday in Mountain time,
# week 1 = the week of opening night.  Add each new season's opening Monday in October.
MOUNTAIN = ZoneInfo("America/Denver")
NBA_WEEK1_MONDAY = {2027: date(2026, 10, 19)}     # 2026-27 opened Tue Oct 20

# Men's college basketball: same Monday-to-Sunday weeks, week 1 = the week of the first full day of games.
# A few openers come the day before (2026-27: 2 games on Sun Nov 1, 182 on Mon Nov 2); they count as week 0,
# like football's week 0.  Add each new season's Monday in early November.
CBB_WEEK1_MONDAY = {2027: date(2026, 11, 2)}

# ESPN's Division I basketball conferences: conferenceId -> short name.  From ESPN's core API
# (seasons/2027/types/2/groups/50/children, 32 conferences), checked 2026-12-04.  A team whose conference
# is listed here is Division I (teams.classification = 'd1'); opponents from lower divisions aren't.
# Recheck each November: conferences change members and names over the summer.
CBB_CONFERENCES = {
    1: "America East", 2: "ACC", 3: "A-10", 4: "Big East", 5: "Big Sky", 6: "Big South", 7: "Big Ten",
    8: "Big 12", 9: "Big West", 10: "CAA", 11: "CUSA", 12: "Ivy", 13: "MAAC", 14: "MAC", 16: "MEAC",
    18: "MVC", 19: "NEC", 20: "OVC", 21: "Pac-12", 22: "Patriot", 23: "SEC", 24: "SoCon", 25: "Southland",
    26: "SWAC", 27: "Sun Belt", 29: "WCC", 30: "UAC", 44: "Mountain West", 45: "Horizon",
    46: "Atlantic Sun", 49: "Summit", 62: "American",
}


def fetch_scoreboard(league, week=None, season_type=None, day=None):
    """Download one league's scoreboard from ESPN: this week's (today's for the NBA), a given week, or a
    given day (a date; ESPN takes one day per request, not a range).
    season_type uses ESPN's numbers: 2 = regular season, 3 = postseason."""
    url, params = SCOREBOARDS[league]
    params = dict(params)          # a copy, so the shared defaults never change
    if week is not None:
        params["week"] = week
        params["seasontype"] = season_type
    if day is not None:
        params["dates"] = day.strftime("%Y%m%d")
    resp = httpx.get(url, params=params, timeout=20)
    resp.raise_for_status()
    return resp.json()


def parse_time(value):
    """ESPN's '2026-11-15T18:00Z' as a UTC datetime.  Missing or odd becomes None."""
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def to_int(value):
    """Turn '7' or 7 into 7.  Anything missing or odd becomes None."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def to_price(value):
    """American odds from ESPN's text ("-110", "+368", "EVEN") as a number.  Missing or odd becomes None."""
    if isinstance(value, str) and value.strip().upper() in ("EVEN", "EV"):
        return 100
    return to_int(value)


def to_number(value):
    """A line from ESPN (-10.5 or "-10.5") as a float.  Missing or odd becomes None."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ESPN spells some books more than one way from day to day ("DraftKings" / "Draft Kings", seen 2026-12-03).
# save_espn_lines compares each line with the last row for the same game AND book, so one spelling per book matters.
PROVIDER_NAMES = {"Draft Kings": "DraftKings"}


def line_fields(odds):
    """The book's full line from ESPN's odds block: spread (home number), total, moneylines, with prices,
    and the book's opener.  None when there's no line (ESPN drops the block once a game starts)."""
    provider = (odds.get("provider") or {}).get("name")
    if not provider:
        return None
    provider = PROVIDER_NAMES.get(provider, provider)

    def price(market, side, when="close"):
        return to_price((((odds.get(market) or {}).get(side) or {}).get(when) or {}).get("odds"))

    def open_line(market, side):
        text = (((odds.get(market) or {}).get(side) or {}).get("open") or {}).get("line")
        return to_number(text.lstrip("ou")) if isinstance(text, str) else None   # "o232.5" -> 232.5

    return {
        "provider": provider,
        "home_spread": to_number(odds.get("spread")),
        "home_spread_price": price("pointSpread", "home"),
        "away_spread_price": price("pointSpread", "away"),
        "total": to_number(odds.get("overUnder")),
        "over_price": price("total", "over"),
        "under_price": price("total", "under"),
        "home_ml": price("moneyline", "home"),
        "away_ml": price("moneyline", "away"),
        "open_home_spread": open_line("pointSpread", "home"),
        "open_total": open_line("total", "over"),
        "open_home_ml": price("moneyline", "home", "open"),
        "open_away_ml": price("moneyline", "away", "open"),
    }


def team_rank(side):
    """Poll ranking 1-25, or None.  ESPN uses 99 for unranked."""
    rank = to_int(side.get("curatedRank", {}).get("current"))
    if rank is None or rank > 25:
        return None
    return rank


def team_record(side, record_type):
    """Record summary like '7-2'.  record_type: 'total' (overall) or 'vsconf' (conference)."""
    for record in side.get("records", []):
        if record.get("type") == record_type:
            return record.get("summary")
    return None


def team_info(side):
    """The team fields we store, from one competitor."""
    team = side.get("team", {})
    return {
        "espn_id": to_int(team.get("id")),
        "name": team.get("displayName"),            # 'Detroit Lions'
        "location": team.get("location"),           # 'Detroit'; for college teams the school: "St. John's"
        "mascot": team.get("name"),                 # 'Lions'
        "abbreviation": team.get("abbreviation"),   # 'DET'
        "conference_id": to_int(team.get("conferenceId")),     # college only
    }


def broadcast_list(comp):
    """TV / streaming networks for one game as [(market, network), ...], e.g. [('national', 'ABC')].
    Anything missing or oddly shaped is skipped, so a strange broadcast entry never costs us the score."""
    pairs = []
    for b in comp.get("broadcasts") or []:
        if not isinstance(b, dict):
            continue
        market = str(b.get("market") or "unknown")
        for name in b.get("names") or []:
            if isinstance(name, str) and name:
                pairs.append((market, name))
    return pairs


def parse_event(event):
    """Turn one ESPN event into a flat dict of the fields we store."""
    comp = event["competitions"][0]
    status = event.get("status", {})
    status_type = status.get("type", {})
    situation = comp.get("situation", {})       # Only present while a game is live
    odds = (comp.get("odds") or [{}])[0]        # Only present before kickoff

    # Competitors is a list of two teams.  Index them by 'home' / 'away'
    sides = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    home = sides.get("home", {})
    away = sides.get("away", {})

    return {
        "espn_id": to_int(event.get("id")),
        "start_time": parse_time(event.get("date")),
        "time_valid": comp.get("timeValid", True),      # False while the kickoff is TBD
        "completed": status_type.get("completed", False),   # True only for a real final
        "season": event.get("season", {}).get("year"),
        "season_type": SEASON_TYPES.get(event.get("season", {}).get("type")),
        "week": event.get("week", {}).get("number"),
        "neutral_site": comp.get("neutralSite", False),
        "broadcasts": broadcast_list(comp),
        "home_team": team_info(home),
        "away_team": team_info(away),
        "state": status_type.get("state"),              # 'pre', 'in', 'post'
        "status_detail": status_type.get("shortDetail"),
        "period": status.get("period"),
        "clock": status.get("displayClock"),
        "home_score": to_int(home.get("score")),
        "away_score": to_int(away.get("score")),
        "possession_espn_id": to_int(situation.get("possession")),
        "home_timeouts": situation.get("homeTimeouts"),
        "away_timeouts": situation.get("awayTimeouts"),
        "down_distance": situation.get("downDistanceText"),
        "spread": odds.get("spread"),
        "over_under": odds.get("overUnder"),
        "odds_details": odds.get("details"),
        "line": line_fields(odds),                      # the full line for espn_lines, or None
        "away_rank": team_rank(away),
        "home_rank": team_rank(home),
        "away_record": team_record(away, "total"),
        "home_record": team_record(home, "total"),
        "away_conf_record": team_record(away, "vsconf"),
        "home_conf_record": team_record(home, "vsconf"),
    }


def parse_scoreboard(data):
    """Parse every event, skipping (and reporting) any that ESPN sent in a strange shape."""
    games = []
    for event in data.get("events", []):
        try:
            games.append(parse_event(event))
        except (KeyError, IndexError, TypeError) as err:
            print(f"ESPN: couldn't parse event {event.get('id')}: {err!r}")
    return games


# Fields of parse_event that come in home / away pairs, and the line's home-signed numbers.
SIDE_PAIRS = [("home_team", "away_team"), ("home_score", "away_score"), ("home_timeouts", "away_timeouts"),
              ("home_rank", "away_rank"), ("home_record", "away_record"), ("home_conf_record", "away_conf_record")]
LINE_PAIRS = [("home_spread_price", "away_spread_price"), ("home_ml", "away_ml"), ("open_home_ml", "open_away_ml")]
LINE_SIGNED = ("home_spread", "open_home_spread")


def negate(x):
    return -x if x is not None else None


def match_stored_sides(league, games):
    """Turn each game around when ESPN lists home / away the other way from our stored row.

    Home / away are never changed on a stored game (pick_log's "home" / "away" refer to it), but ESPN and CFBD
    sometimes swap a neutral-site game later (2026 Big Ten title game, UCLA @ Indiana).  Without this, ESPN's
    home score would be saved as our home team's score.  Changes the dicts in place; returns how many were swapped."""
    with connect() as conn:
        stored_home = dict(
            conn.execute(
                """SELECT g.espn_id, t.espn_id FROM games g JOIN teams t ON t.id = g.home_id
                   WHERE g.league = %s AND g.espn_id IS NOT NULL""",
                (league,),
            ).fetchall()
        )
    swapped = 0
    for g in games:
        home_espn = stored_home.get(g["espn_id"])
        if home_espn is None or g["away_team"].get("espn_id") != home_espn:
            continue        # a new game, or ESPN agrees with us
        for home_key, away_key in SIDE_PAIRS:
            g[home_key], g[away_key] = g[away_key], g[home_key]
        g["spread"] = negate(to_number(g["spread"]))      # ESPN's spread is the home number
        line = g.get("line")
        if line:
            for home_key, away_key in LINE_PAIRS:
                line[home_key], line[away_key] = line[away_key], line[home_key]
            for key in LINE_SIGNED:
                line[key] = negate(line[key])
        swapped += 1
    return swapped


def schedule_week(league, g):
    """The week number we store.  NFL playoff weeks are renumbered to match nflverse."""
    if league == "nfl" and g["season_type"] == "postseason":
        return NFL_PLAYOFF_WEEKS.get(g["week"])     # None for the Pro Bowl
    if league == "nba":
        monday = NBA_WEEK1_MONDAY.get(g["season"])
        if monday is None or g["season_type"] != "regular":
            return None         # preseason, or a season without an opening Monday yet: not stored
        day = g["start_time"].astimezone(MOUNTAIN).date()
        return (day - monday).days // 7 + 1
    if league == "cbb":
        # Conference tournaments are regular season; the NCAA tournament, NIT and the like are postseason (type 3).
        # Weeks keep counting through March.  Exhibitions (preseason) aren't stored.
        monday = CBB_WEEK1_MONDAY.get(g["season"])
        if monday is None or g["season_type"] not in ("regular", "postseason"):
            return None
        day = g["start_time"].astimezone(MOUNTAIN).date()
        return max(0, (day - monday).days // 7 + 1)       # 0 = openers before the first Monday
    return g["week"]


def team_fields(league, t):
    """(school, conference, classification) for the teams table.  NFL / NBA: the full name ('Detroit Lions'),
    nothing else.  College basketball: the school as ESPN calls it ("St. John's", unique among Division I),
    its conference's short name, and 'd1' when the conference is a Division I one."""
    if league != "cbb":
        return t["name"], None, None
    conference = CBB_CONFERENCES.get(t["conference_id"])
    return t["location"] or t["name"], conference, ("d1" if conference else None)


TEAM_SQL = """
INSERT INTO teams (league, espn_id, school, mascot, abbreviation, conference, classification)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (league, espn_id) DO UPDATE SET
    school         = EXCLUDED.school,
    mascot         = EXCLUDED.mascot,
    abbreviation   = EXCLUDED.abbreviation,
    conference     = COALESCE(EXCLUDED.conference, teams.conference),
    classification = COALESCE(EXCLUDED.classification, teams.classification)
RETURNING id
"""


def save_team(conn, league, t):
    """Add or update one team from ESPN and return our id.  COALESCE: the NFL / NBA send no conference, and
    must not wipe one stored by another loader.  Two lower-division schools ESPN names alike (two "Concordia"s)
    would break the one-name-per-league rule; the second one then gets ESPN's full name ("Concordia Golden Bears").
    Each try runs in its own savepoint, so a clash never undoes the rest of the day's games."""
    school, conference, classification = team_fields(league, t)
    names = [school] if school == t["name"] else [school, t["name"]]
    for name in names:
        try:
            with conn.transaction():
                return conn.execute(
                    TEAM_SQL, (league, t["espn_id"], name, t["mascot"], t["abbreviation"], conference, classification),
                ).fetchone()[0]
        except psycopg.errors.UniqueViolation:
            print(f"ESPN: {league} team name {name!r} is taken (ESPN id {t['espn_id']})")
    raise ValueError(f"no free name for {league} team {t['espn_id']}")


def sync_schedule(league, games):
    """Add or update this week's teams and games from ESPN (leagues in SCHEDULE_FROM_ESPN)."""
    with connect() as conn:
        for g in games:
            home, away = g["home_team"], g["away_team"]
            week = schedule_week(league, g)
            needed = (g["espn_id"], g["start_time"], g["season"], week, g["season_type"],
                      home["espn_id"], home["name"], away["espn_id"], away["name"])
            if league == "cbb" and week is None:
                continue        # exhibitions, or a season without its first Monday yet: quietly not stored
            if None in needed:
                print(f"ESPN: {league} game {g['espn_id']} is missing schedule fields, skipping")
                continue
            # Matchups not decided yet (e.g. NBA Cup knockout games) come with placeholder "TBD" teams, ids -1 / -2.
            # Skip them; once ESPN fills in the real teams, a later sync adds the game.
            if home["espn_id"] < 0 or away["espn_id"] < 0:
                continue

            team_ids, classes = {}, {}
            for side, t in (("home", home), ("away", away)):
                team_ids[side] = save_team(conn, league, t)
                classes[side] = team_fields(league, t)[2]     # college basketball: 'd1' that season, else None

            # Final scores go in games only once ESPN says the game is over (not postponed);
            # live scores stay in live_scores.
            done = g["completed"]
            conn.execute(
                """
                INSERT INTO games (league, espn_id, season, week, season_type, start_time,
                                   start_time_tbd, neutral_site, home_id, away_id,
                                   home_points, away_points, completed, home_classification, away_classification)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (league, espn_id) DO UPDATE SET
                    season         = EXCLUDED.season,
                    week           = EXCLUDED.week,
                    season_type    = EXCLUDED.season_type,
                    start_time     = EXCLUDED.start_time,
                    start_time_tbd = EXCLUDED.start_time_tbd,
                    neutral_site   = EXCLUDED.neutral_site,
                    home_id        = EXCLUDED.home_id,
                    away_id        = EXCLUDED.away_id,
                    home_points    = EXCLUDED.home_points,
                    away_points    = EXCLUDED.away_points,
                    completed      = EXCLUDED.completed,
                    home_classification = EXCLUDED.home_classification,
                    away_classification = EXCLUDED.away_classification
                """,
                (league, g["espn_id"], g["season"], week, g["season_type"], g["start_time"],
                 not g["time_valid"], g["neutral_site"], team_ids["home"], team_ids["away"],
                 g["home_score"] if done else None, g["away_score"] if done else None, done,
                 classes["home"], classes["away"]),
            )


def add_live_details(league, games):
    """Fill in timeouts and the foul bonus for live games from ESPN's per-game summary (leagues in SUMMARIES).
    The bonus goes in down_distance, the football down-and-distance slot: the name of the team shooting
    free throws on every foul ("Grizzlies"), or None.  A failed request leaves that game as it was."""
    for g in games:
        if g["state"] != "in":
            continue
        try:
            resp = httpx.get(SUMMARIES[league], params={"event": g["espn_id"]}, timeout=10)
            resp.raise_for_status()
            competitors = resp.json()["header"]["competitions"][0]["competitors"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as err:
            print(f"ESPN {league} summary for {g['espn_id']} failed: {err!r}")
            continue
        for c in competitors:
            # By team, not ESPN's homeAway: match_stored_sides may have turned the game around
            team_id = to_int((c.get("team") or {}).get("id"))
            side = {g["home_team"].get("espn_id"): "home", g["away_team"].get("espn_id"): "away"}.get(team_id)
            if side is None:
                continue
            g[side + "_timeouts"] = to_int(c.get("timeoutsRemaining"))
            # bonusState is set on the team that is IN the bonus (the other team is over its foul limit)
            if (c.get("fouls") or {}).get("bonusState") not in (None, "NONE"):
                g["down_distance"] = (c.get("team") or {}).get("shortDisplayName")


def nba_box(event_id):
    """A finished NBA game's team and player box scores from ESPN's summary (nba_team_games, nba_player_games).

    Returns {"home": {...}, "away": {...}, "players": [...]} with each team's ESPN id and counts, and one dict per
    player who played (ESPN athlete id, name, team's ESPN id, counts, starter); None when the game isn't final or
    the team box is incomplete.  Turnovers are `totalTurnovers` (includes team turnovers), which is what NBA.com counts;
    minutes = 48 + 5 per overtime, from the number of periods.  Checked 2026-12-03: identical to NBA.com's box on 80
    team-games of 2025-26."""
    resp = httpx.get(SUMMARIES["nba"], params={"event": event_id}, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    try:
        competition = data["header"]["competitions"][0]
        if not competition["status"]["type"]["completed"]:
            return None
        header = {c["team"]["id"]: c for c in competition["competitors"]}
        out = {}
        for team in data["boxscore"]["teams"]:
            stats = {s["name"]: s.get("displayValue") for s in team["statistics"]}
            made_tried = {}
            for key, names in (("fg", "fieldGoalsMade-fieldGoalsAttempted"),
                               ("fg3", "threePointFieldGoalsMade-threePointFieldGoalsAttempted"),
                               ("ft", "freeThrowsMade-freeThrowsAttempted")):
                made, tried = stats[names].split("-")
                made_tried[key] = (int(made), int(tried))
            competitor = header[team["team"]["id"]]
            periods = len(competitor.get("linescores") or [])
            row = {
                "espn_team_id": team["team"]["id"],
                "pts": to_int(competitor.get("score")),
                "minutes": 48 + 5 * max(0, periods - 4),
                "fgm": made_tried["fg"][0], "fga": made_tried["fg"][1],
                "fg3m": made_tried["fg3"][0], "fg3a": made_tried["fg3"][1],
                "ftm": made_tried["ft"][0], "fta": made_tried["ft"][1],
                "oreb": to_int(stats.get("offensiveRebounds")), "dreb": to_int(stats.get("defensiveRebounds")),
                "ast": to_int(stats.get("assists")), "tov": to_int(stats.get("totalTurnovers")),
                "stl": to_int(stats.get("steals")), "blk": to_int(stats.get("blocks")), "pf": to_int(stats.get("fouls")),
            }
            if periods < 4 or any(v is None for v in row.values()):
                return None
            out[competitor["homeAway"]] = row
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None
    if set(out) != {"home", "away"}:
        return None
    out["players"] = nba_player_rows(data)
    return out


def nba_player_rows(data):
    """Players who played (minutes > 0) from an NBA summary's boxscore.players.  Rows that don't parse are skipped."""
    players = []
    for team in (data.get("boxscore") or {}).get("players") or []:
        team_id = (team.get("team") or {}).get("id")
        for block in team.get("statistics") or []:
            keys = block.get("keys") or []
            for a in block.get("athletes") or []:
                if a.get("didNotPlay") or not a.get("stats"):
                    continue
                stats = dict(zip(keys, a["stats"]))
                try:
                    split = {}
                    for key, name in (("fg", "fieldGoalsMade-fieldGoalsAttempted"),
                                      ("fg3", "threePointFieldGoalsMade-threePointFieldGoalsAttempted"),
                                      ("ft", "freeThrowsMade-freeThrowsAttempted")):
                        made, tried = stats[name].split("-")
                        split[key] = (int(made), int(tried))
                    minutes = to_number(stats.get("minutes"))
                    if not minutes or minutes <= 0:
                        continue
                    players.append({
                        "espn_id": to_int(a["athlete"]["id"]), "name": a["athlete"].get("displayName") or "",
                        "espn_team_id": team_id, "starter": bool(a.get("starter")), "minutes": minutes,
                        "pts": to_int(stats.get("points")),
                        "fgm": split["fg"][0], "fga": split["fg"][1], "fg3m": split["fg3"][0], "fg3a": split["fg3"][1],
                        "ftm": split["ft"][0], "fta": split["ft"][1],
                        "oreb": to_int(stats.get("offensiveRebounds")), "dreb": to_int(stats.get("defensiveRebounds")),
                        "ast": to_int(stats.get("assists")), "tov": to_int(stats.get("turnovers")),
                        "stl": to_int(stats.get("steals")), "blk": to_int(stats.get("blocks")),
                        "pf": to_int(stats.get("fouls")),
                        "plus_minus": to_int(str(stats.get("plusMinus", "")).lstrip("+")),
                    })
                except (KeyError, ValueError, TypeError, AttributeError):
                    continue
    return players


def sync_upcoming(league, days=7):
    """Add the next `days` days of games to the schedule, one ESPN request per day, with their records and
    ESPN's line (live_scores, espn_lines).  The NBA and college basketball scoreboards show only today's games,
    so without this the Scores page couldn't list the days ahead, and lines posted days early would be missed.
    Returns how many games ESPN listed."""
    today = datetime.now(MOUNTAIN).date()
    return sync_days(league, today + timedelta(days=1), today + timedelta(days=days))


# Basketball regular seasons and the NCAA tournament are over by this day of the season's ending year
SEASON_LAST_DAY = (4, 15)
SEASON_STARTS = {"nba": NBA_WEEK1_MONDAY, "cbb": CBB_WEEK1_MONDAY}


def sync_season_ahead(league, after_days=7):
    """The rest of a basketball season's schedule, past the `after_days` that sync_upcoming covers each day: one ESPN
    request per day from then to SEASON_LAST_DAY (2026-12-04: team pages listed only the next week's games).  Run
    weekly, it also catches games ESPN adds or moves.  Postseason matchups (conference tournaments, the NCAA
    tournament, NBA playoffs) appear only once ESPN names the teams; placeholders are skipped as usual.
    Returns how many games ESPN listed, 0 outside the season, or None when the season's week-1 Monday isn't set
    (NBA_WEEK1_MONDAY / CBB_WEEK1_MONDAY, the yearly rollover)."""
    today = datetime.now(MOUNTAIN).date()
    season = today.year + 1 if today.month >= 8 else today.year       # seasons are named by their ending year
    week1 = SEASON_STARTS[league].get(season)
    if week1 is None:
        return None
    first = max(today + timedelta(days=after_days + 1), week1 - timedelta(days=14))
    last = date(season, *SEASON_LAST_DAY)
    if first > last:
        return 0
    return sync_days(league, first, last)


def sync_days(league, first, last):
    """Load every day from `first` to `last` (dates, both included) from ESPN's scoreboard: schedule, scores,
    records and lines, one request per day.  Also the way to fill in past days, e.g. a season's start:
    python -c 'from datetime import date; from cfb import espn; espn.sync_days("cbb", date(2026, 11, 1), date(2026, 12, 3))'
    Returns how many games ESPN listed."""
    seen = 0
    day = first
    while day <= last:
        games = parse_scoreboard(fetch_scoreboard(league, day=day))
        match_stored_sides(league, games)
        sync_schedule(league, games)
        save_live_scores(league, games)
        save_espn_lines(league, games)
        seen += len(games)
        day += timedelta(days=1)
    return seen


# The columns of espn_lines that make up one line.  A new row is saved only when one of the first eight changes.
LINE_COLUMNS = ("home_spread", "home_spread_price", "away_spread_price", "total", "over_price", "under_price",
                "home_ml", "away_ml", "open_home_spread", "open_total", "open_home_ml", "open_away_ml")
CURRENT_COLUMNS = LINE_COLUMNS[:8]


def save_todays_lines(league, games):
    """Until ESPN's default scoreboard turns over to today (about 9 AM Mountain), log today's pre-game
    lines from the dated scoreboard, so the 6 AM bet time can see them.  Returns rows added."""
    today = datetime.now(MOUNTAIN).date()
    if any(g["start_time"] and g["start_time"].astimezone(MOUNTAIN).date() == today for g in games):
        return 0      # the default scoreboard already shows today's games
    todays = parse_scoreboard(fetch_scoreboard(league, day=today))
    match_stored_sides(league, todays)
    return save_espn_lines(league, todays)


def save_espn_lines(league, games):
    """Log ESPN's line for each game that hasn't started, whenever it differs from the last row we saved
    (same game and book), so seen_at is when we first saw each line.  Returns how many rows were added."""
    added = 0
    with connect() as conn:
        game_ids = dict(
            conn.execute(
                "SELECT espn_id, id FROM games WHERE league = %s AND espn_id IS NOT NULL",
                (league,),
            ).fetchall()
        )
        # The last saved line per (game, book), for this league's games
        last = {}
        rows = conn.execute(
            f"""
            SELECT DISTINCT ON (e.game_id, e.provider) e.game_id, e.provider, {", ".join(CURRENT_COLUMNS)}
            FROM espn_lines e
            JOIN games g ON g.id = e.game_id
            WHERE g.league = %s AND g.start_time > now() - interval '1 day'
            ORDER BY e.game_id, e.provider, e.seen_at DESC
            """,
            (league,),
        ).fetchall()
        for row in rows:
            last[(row[0], row[1])] = tuple(None if v is None else float(v) for v in row[2:])

        for g in games:
            line, game_id = g.get("line"), game_ids.get(g["espn_id"])
            if g["state"] != "pre" or not line or game_id is None:
                continue
            current = tuple(None if line[c] is None else float(line[c]) for c in CURRENT_COLUMNS)
            if all(v is None for v in current) or last.get((game_id, line["provider"])) == current:
                continue
            conn.execute(
                f"""
                INSERT INTO espn_lines (game_id, provider, {", ".join(LINE_COLUMNS)})
                VALUES (%s, %s, {", ".join(["%s"] * len(LINE_COLUMNS))})
                """,
                (game_id, line["provider"], *[line[c] for c in LINE_COLUMNS]),
            )
            last[(game_id, line["provider"])] = current
            added += 1
    return added


def save_live_scores(league, games):
    """Insert or update one live_scores row per game.  Returns how many were saved."""
    with connect() as conn:
        # ESPN id -> our id, for games and for teams (possession)
        game_ids = dict(
            conn.execute(
                "SELECT espn_id, id FROM games WHERE league = %s AND espn_id IS NOT NULL",
                (league,),
            ).fetchall()
        )
        team_ids = dict(
            conn.execute(
                "SELECT espn_id, id FROM teams WHERE league = %s AND espn_id IS NOT NULL",
                (league,),
            ).fetchall()
        )

        saved = 0
        for g in games:
            game_id = game_ids.get(g["espn_id"])
            if game_id is None:
                print(f"ESPN: {league} game {g['espn_id']} isn't in our games table, skipping")
                continue

            conn.execute(
                """
                INSERT INTO live_scores (game_id, state, status_detail, period, clock,
                                         home_score, away_score, possession_team_id,
                                         home_timeouts, away_timeouts, down_distance,
                                         spread, over_under, odds_details,
                                         away_rank, home_rank, away_record, home_record,
                                         away_conf_record, home_conf_record)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (game_id) DO UPDATE SET
                    state              = EXCLUDED.state,
                    status_detail      = EXCLUDED.status_detail,
                    period             = EXCLUDED.period,
                    clock              = EXCLUDED.clock,
                    home_score         = EXCLUDED.home_score,
                    away_score         = EXCLUDED.away_score,
                    possession_team_id = EXCLUDED.possession_team_id,
                    home_timeouts      = EXCLUDED.home_timeouts,
                    away_timeouts      = EXCLUDED.away_timeouts,
                    down_distance      = EXCLUDED.down_distance,
                    -- ESPN drops the odds at kickoff; COALESCE keeps the last line we saw.
                    spread             = COALESCE(EXCLUDED.spread, live_scores.spread),
                    over_under         = COALESCE(EXCLUDED.over_under, live_scores.over_under),
                    odds_details       = COALESCE(EXCLUDED.odds_details, live_scores.odds_details),
                    away_rank          = EXCLUDED.away_rank,
                    home_rank          = EXCLUDED.home_rank,
                    away_record        = COALESCE(EXCLUDED.away_record, live_scores.away_record),
                    home_record        = COALESCE(EXCLUDED.home_record, live_scores.home_record),
                    away_conf_record   = COALESCE(EXCLUDED.away_conf_record, live_scores.away_conf_record),
                    home_conf_record   = COALESCE(EXCLUDED.home_conf_record, live_scores.home_conf_record),
                    updated_at         = now()
                """,
                (
                    game_id,
                    g["state"],
                    g["status_detail"],
                    g["period"],
                    g["clock"],
                    g["home_score"],
                    g["away_score"],
                    team_ids.get(g["possession_espn_id"]),   # None if nobody has it
                    g["home_timeouts"],
                    g["away_timeouts"],
                    g["down_distance"],
                    g["spread"],
                    g["over_under"],
                    g["odds_details"],
                    g["away_rank"],
                    g["home_rank"],
                    g["away_record"],
                    g["home_record"],
                    g["away_conf_record"],
                    g["home_conf_record"],
                ),
            )
            saved += 1
    return saved


def save_broadcasts(league, games):
    """Record each game's TV / streaming networks in game_broadcasts.  A network we've seen before
    only gets its last_seen moved forward, so first_seen keeps when we first knew it.
    Returns how many (game, network) rows were saved."""
    with connect() as conn:
        game_ids = dict(
            conn.execute(
                "SELECT espn_id, id FROM games WHERE league = %s AND espn_id IS NOT NULL",
                (league,),
            ).fetchall()
        )
        saved = 0
        for g in games:
            game_id = game_ids.get(g["espn_id"])
            if game_id is None:
                continue        # save_live_scores already reports games we don't have
            for market, network in g["broadcasts"]:
                conn.execute(
                    """
                    INSERT INTO game_broadcasts (game_id, market, network)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (game_id, market, network) DO UPDATE SET last_seen = now()
                    """,
                    (game_id, market, network),
                )
                saved += 1
        return saved


def update_start_times(league, games):
    """Move kickoffs that ESPN has changed since CFBD's 5 AM refresh.  Returns how many moved."""
    moved = 0
    with connect() as conn:
        for g in games:
            # Only games that haven't started, with a real time (not TBD)
            if g["state"] != "pre" or g["start_time"] is None or not g["time_valid"]:
                continue
            row = conn.execute(
                """
                UPDATE games
                SET start_time = %s, start_time_tbd = false
                WHERE league = %s
                  AND espn_id = %s
                  AND (start_time <> %s OR start_time_tbd)
                RETURNING id
                """,
                (g["start_time"], league, g["espn_id"], g["start_time"]),
            ).fetchone()
            if row:
                print(f"ESPN: {league} game {row[0]} kickoff moved to {g['start_time']:%Y-%m-%d %H:%M} UTC")
                moved += 1
    return moved


def save_final_scores(league, games):
    """Copy ESPN's final scores into games as soon as a game ends.  Returns how many were new.

    College games come from CFBD, which fills in final scores only at the 5 AM refresh.
    Saving ESPN's final right away lets the Results page grade picks that night.
    The 5 AM refresh still overwrites these with CFBD's numbers.
    (NFL finals are already saved by sync_schedule.)
    """
    saved = 0
    with connect() as conn:
        for g in games:
            # Only real finals (not postponed games) with both scores
            if not g["completed"] or g["home_score"] is None or g["away_score"] is None:
                continue
            row = conn.execute(
                """
                UPDATE games
                SET home_points = %s, away_points = %s, completed = true
                WHERE league = %s
                  AND espn_id = %s
                  AND (NOT completed OR home_points IS NULL OR away_points IS NULL)
                RETURNING id
                """,
                (g["home_score"], g["away_score"], league, g["espn_id"]),
            ).fetchone()
            if row:
                print(f"ESPN: {league} game {row[0]} final {g['away_score']}-{g['home_score']} saved")
                saved += 1
    return saved


def poll():
    """One poll of every league: fetch, parse, save.  Returns how many games are live right now."""
    live = 0
    for league in LEAGUES:
        try:
            games = parse_scoreboard(fetch_scoreboard(league))
            match_stored_sides(league, games)       # before anything is saved: our home team's score in home_score
            if league in SCHEDULE_FROM_ESPN:
                sync_schedule(league, games)
            else:
                save_final_scores(league, games)
            if league in SUMMARIES:
                add_live_details(league, games)     # catches its own errors: never costs us the scores
            saved = save_live_scores(league, games)
            update_start_times(league, games)
            try:
                save_broadcasts(league, games)
            except Exception as err:
                # A broadcast problem must never cost us the scores, which are already saved above
                print(f"ESPN {league} broadcasts failed: {err!r}")
            try:
                save_espn_lines(league, games)
            except Exception as err:
                # Same for the line log
                print(f"ESPN {league} line log failed: {err!r}")
            if league in ("nba", "cbb"):
                # ESPN's default basketball scoreboard shows yesterday's games until ~9 AM Mountain
                try:
                    save_todays_lines(league, games)
                except Exception as err:
                    print(f"ESPN {league} today's lines failed: {err!r}")
        except Exception as err:
            # One league's feed failing must not stop the other
            print(f"ESPN {league} poll failed: {err!r}")
            continue
        league_live = sum(1 for g in games if g["state"] == "in")
        print(f"ESPN {league} poll: {saved} saved, {league_live} live")
        live += league_live
    return live
