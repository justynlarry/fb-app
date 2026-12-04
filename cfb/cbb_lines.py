"""Men's college basketball betting lines (phase 4; 2026-12-04).  Evaluation only: never a model input.

    docker compose exec -T worker python -m cfb.cbb_lines cbbd        (stored CBBD responses -> lines, 0 calls)
    for f in reference/ncaam/*.csv; do docker compose exec -T worker python -m cfb.cbb_lines sbro < "$f"; done

cbbd:   CollegeBasketballData /lines, already fetched and stored raw in api_responses (source 'cbbd'; 18 calls on
        2026-12-04 for 2020-21 to 2025-26, two or three date ranges per season because a response holds at most 3,000
        games).  Nothing here calls the API.  One `lines` row per game and provider, provider = 'cbbd-<book>':
        consensus / teamrankings / numberfire (2021-2023, untimed close-type numbers, no opener), espn-bet (2023-2025),
        bovada / draftkings (2026, with openers).  CBBD uses its own game ids and team names, so games are matched to
        ours by start time (within MATCH_HOURS) and final score; team names only break ties.  When CBBD lists the teams
        the other way round from ESPN (neutral courts), the spread and moneylines are flipped to our home team's side.
sbro:   sportsbookreviewsonline's college basketball archive, one CSV per season (2007-08 to 2021-22), the user's own
        download in reference/ncaam/ (git-ignored; SBRO's terms: personal use only, never republish), on stdin.  Rows
        come in pairs (visitor then home, or two neutral rows); in each pair the smaller Open / Close number is the
        favourite's spread, the larger the total ('pk' = 0, 'NL' = no line).  Provider 'sbro': close in spread /
        over_under, open in spread_open / over_under_open (SBRO's open is untimed: don't treat it as a bet-time line
        before it is checked), moneylines.  Matched by date (+-1 day) and final score, and each SBRO name must agree with
        the team it maps to (learned from the file's unambiguous games; sbro_team_map), so a same-score game elsewhere
        is never taken.  Known
        file flaws handled: a title line above the header (2021-22), date / rotation typos (the pair's other row gives
        the date), blank V/H markers (2012-13), non-breaking spaces in names (2013-14), impossible totals ('1414'), minus-signed spreads (two days of 2019-20).
"""

import csv
import io
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from cfb.db import connect

MATCH_HOURS = 30            # CBBD's and ESPN's start times for the same game agree to within this
PROVIDERS = {"consensus": "consensus", "teamrankings": "teamrankings", "numberfire": "numberfire",
             "ESPN BET": "espn-bet", "Bovada": "bovada", "Draft Kings": "draftkings", "DraftKings": "draftkings"}


def name_key(name):
    """A loose team-name key: lower case, letters only, 'state' -> 'st', 'saint' -> 'st'."""
    name = re.sub(r"[^a-z]", "", (name or "").lower().replace("&", "and"))
    return name.replace("state", "st").replace("saint", "st")      # works on SBRO's squashed names too


def similar(a, b):
    """How alike two team names are (0 to 1): shared characters of the loose keys, a crude but stable measure."""
    a, b = name_key(a), name_key(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.9
    common = sum((Counter(a) & Counter(b)).values())
    return common / max(len(a), len(b))


def number(value):
    """A line from CBBD (float or None) as a float, or None."""
    return None if value is None else float(value)


def our_games():
    """Every finished college basketball game: by final score (home, away) -> [(id, start, home name, away name)]."""
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT g.id, g.start_time, g.home_points, g.away_points, h.school, a.school
            FROM games g JOIN teams h ON h.id = g.home_id JOIN teams a ON a.id = g.away_id
            WHERE g.league = 'cbb' AND g.completed AND g.home_points IS NOT NULL
            """
        ).fetchall()
    by_score = defaultdict(list)
    for game_id, start, hp, ap, home, away in rows:
        by_score[(hp, ap)].append((game_id, start, home, away))
    return by_score


def match(g, by_score):
    """(our game id, flipped) for one CBBD game, or (None, reason)."""
    if g.get("homeScore") is None or g.get("awayScore") is None:
        return None, "no final score"
    if g["homeScore"] == 0 and g["awayScore"] == 0:
        return None, "cancelled or postponed (0-0)"         # mostly COVID seasons: 688 in 2020-21, 289 in 2021-22
    start = datetime.fromisoformat(g["startDate"].replace("Z", "+00:00"))
    window = timedelta(hours=MATCH_HOURS)
    candidates = []
    for flipped, key in ((False, (g["homeScore"], g["awayScore"])), (True, (g["awayScore"], g["homeScore"]))):
        for game_id, ours_start, home, away in by_score.get(key, []):
            if abs(ours_start - start) > window:
                continue
            ours = (away, home) if flipped else (home, away)
            score = similar(g["homeTeam"], ours[0]) + similar(g["awayTeam"], ours[1])
            candidates.append((score, game_id, flipped))
    if not candidates:
        return None, "no game with that score and time"
    candidates.sort(reverse=True)
    best = candidates[0]
    if best[0] < 1.0:
        return None, "names too different"
    if len(candidates) > 1 and candidates[1][0] >= best[0] - 0.2:
        return None, "two games fit"
    return best[1], best[2]


def load_cbbd():
    """Stored CBBD /lines responses -> lines.  Returns (rows saved, Counter of skipped reasons)."""
    with connect() as conn:
        bodies = [r[0] for r in conn.execute(
            "SELECT body FROM api_responses WHERE source = 'cbbd' AND endpoint = '/lines' ORDER BY id").fetchall()]
    games = {}
    for body in bodies:
        for g in body:
            games[g["gameId"]] = g              # overlapping date ranges: one copy per CBBD game
    by_score = our_games()

    saved, skipped, flips = 0, Counter(), 0
    with connect() as conn:
        for g in games.values():
            if not g["lines"]:
                continue
            game_id, flipped = match(g, by_score)
            if game_id is None:
                skipped[flipped] += 1
                continue
            flips += flipped
            sign = -1 if flipped else 1
            for line in g["lines"]:
                provider = PROVIDERS.get(line["provider"])
                if provider is None:
                    skipped["unknown provider " + line["provider"]] += 1
                    continue
                spread, spread_open = number(line["spread"]), number(line["spreadOpen"])
                home_ml, away_ml = line["homeMoneyline"], line["awayMoneyline"]
                if flipped:
                    home_ml, away_ml = away_ml, home_ml
                if spread is None and line["overUnder"] is None:
                    continue
                conn.execute(
                    """
                    INSERT INTO lines (game_id, provider, spread, spread_open, over_under, over_under_open,
                                       home_moneyline, away_moneyline)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (game_id, provider) DO UPDATE SET
                        spread = EXCLUDED.spread, spread_open = EXCLUDED.spread_open,
                        over_under = EXCLUDED.over_under, over_under_open = EXCLUDED.over_under_open,
                        home_moneyline = EXCLUDED.home_moneyline, away_moneyline = EXCLUDED.away_moneyline
                    """,
                    (game_id, "cbbd-" + provider,
                     None if spread is None else sign * spread,
                     None if spread_open is None else sign * spread_open,
                     number(line["overUnder"]), number(line["overUnderOpen"]),
                     None if home_ml is None else int(home_ml), None if away_ml is None else int(away_ml)),
                )
                saved += 1
    games_with_lines = sum(1 for g in games.values() if g["lines"])
    print(f"cbbd: {games_with_lines} CBBD games with lines, {saved} lines saved, {flips} games flipped home/away; "
          f"skipped {dict(skipped)}")
    return saved, skipped


# ---------- SBRO ----------

EASTERN = ZoneInfo("America/New_York")
SPREAD_MAX = 60             # an Open / Close number up to this is a spread; above it, a total (college totals > 100)


def sbro_value(text):
    """'5.5' -> 5.5, 'pk' -> 0.0, 'NL' / '' / junk -> None."""
    text = (text or "").strip().lower()
    if text == "pk":
        return 0.0
    try:
        return float(text)
    except ValueError:
        return None


def sbro_day(text, first_year):
    """SBRO's MMDD ('1105', '323') as a date in the season starting `first_year`, or None if it isn't one."""
    text = (text or "").strip()
    if not text.isdigit() or len(text) not in (3, 4):
        return None
    month, day = int(text[:-2]), int(text[-2:])
    year = first_year if month >= 8 else first_year + 1
    try:
        return date(year, month, day)
    except ValueError:
        return None


def sbro_pair_lines(away_text, home_text):
    """(home spread, total) from one Open or Close column of a pair.  The favourite's row holds the spread."""
    spread = total = None
    for value, is_home in ((sbro_value(away_text), False), (sbro_value(home_text), True)):
        if value is None:
            continue
        if abs(value) <= SPREAD_MAX:
            if spread is not None:
                return None, None               # two spreads: can't tell which is which
            # The favourite's row holds the spread.  Normally a positive number, but on 2020-02-22 and 2020-02-29
            # the 2019-20 file writes it with a minus sign ('-7.5'): only the size counts (that read flipped 268
            # games' favourites until 2026-12-04, found by the cbb-v1 backtest, model-tests.md section 15.4).
            spread = -abs(value) if is_home else abs(value)
        else:
            if total is not None:
                return None, None
            total = value
    return spread, total


def sbro_games(text):
    """Parse one season's CSV text into (rows, pairs of {away_row, home_row}, Counter of file flaws)."""
    text = text.replace("\xa0", " ").lstrip("\ufeff")
    text = text[text.index("Date,Rot"):]               # 2021-22 has a title line above the header
    rows = list(csv.DictReader(io.StringIO(text)))
    games, flaws = [], Counter()
    for i in range(0, len(rows) - 1, 2):
        away, home = rows[i], rows[i + 1]
        if away["VH"].strip() == "H" and home["VH"].strip() == "V":
            away, home = home, away
            flaws["home row first"] += 1
        if "" in (away["VH"].strip(), home["VH"].strip()):
            flaws["blank V/H"] += 1
        games.append({"away_row": away, "home_row": home})
    return rows, games, flaws


def sbro_candidates(p, first_year, by_day_score):
    """Our games one SBRO pair could be: [(day offset, game id, flipped, our home team id, our away team id)], or
    None when the pair has no date or final score.  Same final score, date within a day either way."""
    a, h = p["away_row"], p["home_row"]
    day = sbro_day(h["Date"], first_year) or sbro_day(a["Date"], first_year)
    hp, ap = sbro_value(h["Final"]), sbro_value(a["Final"])
    if day is None or hp is None or ap is None:
        return None
    found = []
    for k in (0, -1, 1):
        d = day + timedelta(days=k)
        for flipped, key in ((False, (d, int(hp), int(ap))), (True, (d, int(ap), int(hp)))):
            for game_id, home_id, away_id in by_day_score.get(key, []):
                ours_home, ours_away = (away_id, home_id) if flipped else (home_id, away_id)
                found.append((abs(k), game_id, flipped, ours_home, ours_away))
    return found


def sbro_team_map(pairs, first_year, by_day_score):
    """SBRO's team name -> our team id, learned from the whole file: every pair whose date and score fit exactly one
    of our games votes for its two teams; a name maps to the team with a clear majority (3+ votes, over half)."""
    votes = defaultdict(Counter)
    for p in pairs:
        found = sbro_candidates(p, first_year, by_day_score)
        if found and len(found) == 1:
            _, _, _, home_id, away_id = found[0]
            votes[p["home_row"]["Team"].strip()][home_id] += 1
            votes[p["away_row"]["Team"].strip()][away_id] += 1
    mapping = {}
    for name, c in votes.items():
        team, n = c.most_common(1)[0]
        if n >= 3 and n > sum(c.values()) / 2:
            mapping[name] = team
    return mapping


def sbro_line(value, low, high):
    """A spread or total inside its plausible range, else None (file typos such as a total of '1414')."""
    return value if value is not None and low <= abs(value) <= high else None


def load_sbro(text):
    """One SBRO season (CSV text) -> lines (provider 'sbro').  Returns (saved, Counter of skipped reasons)."""
    rows, pairs, flaws = sbro_games(text)
    by_day_score = defaultdict(list)
    with connect() as conn:
        ours = conn.execute(
            """
            SELECT g.id, (g.start_time AT TIME ZONE 'America/New_York')::date, g.home_points, g.away_points,
                   g.home_id, g.away_id
            FROM games g
            WHERE g.league = 'cbb' AND g.completed AND g.home_points IS NOT NULL
            """
        ).fetchall()
    for game_id, day, hp, ap, home_id, away_id in ours:
        by_day_score[(day, hp, ap)].append((game_id, home_id, away_id))

    # Which season is this file?  Try each plausible first year; keep the one whose pairs match the most games.
    def matches(first_year):
        return sum(bool(sbro_candidates(p, first_year, by_day_score)) for p in pairs[:200])
    first_year = max(range(2007, 2026), key=matches)
    season = first_year + 1
    mapping = sbro_team_map(pairs, first_year, by_day_score)

    saved, skipped, flips, bad_values = 0, Counter(), 0, 0
    with connect() as conn:
        for p in pairs:
            a, h = p["away_row"], p["home_row"]
            found = sbro_candidates(p, first_year, by_day_score)
            if found is None:
                skipped["no date or final score"] += 1
                continue
            if not found:
                skipped["no game with that date and score"] += 1
                continue
            # A candidate counts only if both teams agree with the learned names (one may be unknown to the map).
            want = (mapping.get(h["Team"].strip()), mapping.get(a["Team"].strip()))
            good = [f for f in found
                    if all(w is None or w == ours for w, ours in zip(want, (f[3], f[4])))
                    and any(w is not None for w in want)]
            if not good:
                skipped["teams don't match the date and score"] += 1
                continue
            good.sort()
            if len(good) > 1 and good[1][0] == good[0][0]:
                skipped["two games fit"] += 1
                continue
            _, game_id, flipped, _, _ = good[0]

            open_spread, open_total = sbro_pair_lines(a["Open"], h["Open"])
            close_spread, close_total = sbro_pair_lines(a["Close"], h["Close"])
            values = (open_spread, open_total, close_spread, close_total)
            open_total, close_total = sbro_line(open_total, 90, 250), sbro_line(close_total, 90, 250)
            bad_values += sum(x is not None for x in values) - sum(
                x is not None for x in (open_spread, open_total, close_spread, close_total))
            home_ml, away_ml = sbro_value(h["ML"]), sbro_value(a["ML"])
            if close_spread is None and close_total is None and open_spread is None and open_total is None:
                skipped["no line (NL)"] += 1
                continue
            if flipped:
                flips += 1
                open_spread = None if open_spread is None else -open_spread
                close_spread = None if close_spread is None else -close_spread
                home_ml, away_ml = away_ml, home_ml
            conn.execute(
                """
                INSERT INTO lines (game_id, provider, spread, spread_open, over_under, over_under_open,
                                   home_moneyline, away_moneyline)
                VALUES (%s, 'sbro', %s, %s, %s, %s, %s, %s)
                ON CONFLICT (game_id, provider) DO UPDATE SET
                    spread = EXCLUDED.spread, spread_open = EXCLUDED.spread_open,
                    over_under = EXCLUDED.over_under, over_under_open = EXCLUDED.over_under_open,
                    home_moneyline = EXCLUDED.home_moneyline, away_moneyline = EXCLUDED.away_moneyline
                """,
                (game_id, close_spread, open_spread, close_total, open_total,
                 None if home_ml is None else int(home_ml), None if away_ml is None else int(away_ml)),
            )
            saved += 1
    unmapped = sorted({r["Team"].strip() for r in rows} - set(mapping))
    print(f"sbro {season}: {len(pairs)} pairs, {saved} games saved, {flips} flipped home/away, {bad_values} "
          f"impossible totals dropped; skipped {dict(skipped)}; file {dict(flaws)}; {len(mapping)} names mapped, "
          f"unmapped {unmapped[:8]}{'...' if len(unmapped) > 8 else ''}")
    return saved, skipped


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "cbbd":
        load_cbbd()
    elif len(sys.argv) == 2 and sys.argv[1] == "sbro":
        load_sbro(sys.stdin.read())
    else:
        sys.exit(__doc__)
