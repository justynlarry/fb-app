# Exploratory placebo look (H-ASTRO, unregistered). Read-only. Run:
#   docker compose exec -T worker python - < astro.py
import math, datetime as dt
import numpy as np
from zoneinfo import ZoneInfo
from cfb.db import connect

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
rng = np.random.default_rng(20261201)

def jd_to_dt(jd):
    return dt.datetime(2000, 1, 1, 12, tzinfo=UTC) + dt.timedelta(days=jd - 2451545.0)

def dt_to_jd(t):
    return 2451545.0 + (t - dt.datetime(2000, 1, 1, 12, tzinfo=UTC)).total_seconds() / 86400

# ---- Full moons, Meeus ch. 49 (main terms; error a few minutes) ----
def full_moon(k):
    k = k + 0.5
    T = k / 1236.85
    r = math.radians
    jde = (2451550.09766 + 29.530588861 * k + 0.00015437 * T**2
           - 0.000000150 * T**3 + 0.00000000073 * T**4)
    E = 1 - 0.002516 * T - 0.0000074 * T**2
    M = r(2.5534 + 29.10535670 * k - 0.0000014 * T**2)
    Mp = r(201.5643 + 385.81693528 * k + 0.0107582 * T**2 + 0.00001238 * T**3)
    F = r(160.7108 + 390.67050284 * k - 0.0016118 * T**2 - 0.00000227 * T**3)
    Om = r(124.7746 - 1.56375588 * k + 0.0020672 * T**2)
    s = math.sin
    jde += (-0.40614 * s(Mp) + 0.17302 * E * s(M) + 0.01614 * s(2 * Mp)
            + 0.01043 * s(2 * F) + 0.00734 * E * s(Mp - M) - 0.00515 * E * s(Mp + M)
            + 0.00209 * E * E * s(2 * M) - 0.00111 * s(Mp - 2 * F) - 0.00057 * s(Mp + 2 * F)
            + 0.00056 * E * s(2 * Mp + M) - 0.00042 * s(3 * Mp) + 0.00042 * E * s(M + 2 * F)
            + 0.00038 * E * s(M - 2 * F) - 0.00024 * E * s(2 * Mp - M) - 0.00017 * s(Om))
    return jd_to_dt(jde - 69 / 86400)  # TT -> UTC, close enough

FULL_MOONS = [full_moon(k) for k in range(220, 340)]  # ~2017-2026

# ---- Mercury geocentric longitude, JPL approximate Keplerian elements ----
EL = {
    "merc": [(0.38709927, 0.00000037), (0.20563593, 0.00001906), (7.00497902, -0.00594749),
             (252.25032350, 149472.67411175), (77.45779628, 0.16047689), (48.33076593, -0.12534081)],
    "earth": [(1.00000261, 0.00000562), (0.01671123, -0.00004392), (-0.00001531, -0.01294668),
              (100.46457166, 35999.37244981), (102.93768193, 0.32327364), (0.0, 0.0)],
}

def helio(body, jd):
    T = (jd - 2451545.0) / 36525
    a, e, I, L, w, O = [v0 + v1 * T for v0, v1 in EL[body]]
    M = math.radians((L - w + 180) % 360 - 180)
    Ea = M + e * math.sin(M)
    for _ in range(20):
        Ea -= (Ea - e * math.sin(Ea) - M) / (1 - e * math.cos(Ea))
    xp, yp = a * (math.cos(Ea) - e), a * math.sqrt(1 - e * e) * math.sin(Ea)
    om, I, O = math.radians(w - O), math.radians(I), math.radians(O)
    x = ((math.cos(om) * math.cos(O) - math.sin(om) * math.sin(O) * math.cos(I)) * xp
         + (-math.sin(om) * math.cos(O) - math.cos(om) * math.sin(O) * math.cos(I)) * yp)
    y = ((math.cos(om) * math.sin(O) + math.sin(om) * math.cos(O) * math.cos(I)) * xp
         + (-math.sin(om) * math.sin(O) + math.cos(om) * math.cos(O) * math.cos(I)) * yp)
    return x, y

def merc_lon(jd):
    mx, my = helio("merc", jd)
    ex, ey = helio("earth", jd)
    return math.degrees(math.atan2(my - ey, mx - ex))

def retro(t):
    jd = dt_to_jd(t)
    d = merc_lon(jd + 0.25) - merc_lon(jd - 0.25)
    d = (d + 180) % 360 - 180
    return d < 0

_FM_CACHE = {}
def full_moon_day(t, offset_days=0.0):
    key = round(offset_days, 6)
    if key not in _FM_CACHE:
        days = set()
        for fm in FULL_MOONS:
            fd = (fm + dt.timedelta(days=offset_days)).astimezone(ET).date()
            days.update(fd + dt.timedelta(days=k) for k in (-1, 0, 1))
        _FM_CACHE[key] = days
    return t.astimezone(ET).date() in _FM_CACHE[key]

# ---- validation printout ----
print("Full moons (UTC), check vs published: 2021-11-19 08:57, 2024-09-18 02:34, 2025-11-05 13:19")
for fm in FULL_MOONS:
    if fm.date() in (dt.date(2021, 11, 19), dt.date(2024, 9, 18), dt.date(2025, 11, 5)):
        print("  ", fm.strftime("%Y-%m-%d %H:%M"))
print("Mercury retrograde spells (UTC dates, 6-h grid):")
t = dt.datetime(2018, 1, 1, tzinfo=UTC)
prev, start = retro(t), None
while t < dt.datetime(2026, 1, 1, tzinfo=UTC):
    t += dt.timedelta(hours=6)
    cur = retro(t)
    if cur and not prev:
        start = t
    if prev and not cur and start:
        print(f"   {start:%Y-%m-%d} -> {t:%Y-%m-%d}")
    prev = cur

# ---- data ----
SQL = """
SELECT g.league, g.season, g.week, g.start_time, g.home_points + g.away_points AS total,
       l.over_under AS line
FROM games g JOIN lines l ON l.game_id = g.id
WHERE g.season_type = 'regular' AND g.completed AND g.home_points IS NOT NULL
  AND l.over_under IS NOT NULL
  AND ((g.league = 'cfb' AND g.season BETWEEN 2021 AND 2025 AND l.provider = 'Bovada')
    OR (g.league = 'nfl' AND g.season BETWEEN 2018 AND 2025 AND l.provider = 'nflverse'))
"""
with connect() as conn:
    rows = conn.execute(SQL).fetchall()

def test(over, treat, cluster, B=2000):
    """Diff in over rate (treated - untreated). Returns diff, simple SE, cluster SE, G."""
    cl_ids, cl = np.unique(cluster, return_inverse=True)
    G = len(cl_ids)
    n1 = np.bincount(cl, weights=treat, minlength=G)
    o1 = np.bincount(cl, weights=treat * over, minlength=G)
    n0 = np.bincount(cl, weights=1 - treat, minlength=G)
    o0 = np.bincount(cl, weights=(1 - treat) * over, minlength=G)
    p1, p0 = o1.sum() / n1.sum(), o0.sum() / n0.sum()
    diff = p1 - p0
    se_s = math.sqrt(p1 * (1 - p1) / n1.sum() + p0 * (1 - p0) / n0.sum())
    W = rng.multinomial(G, np.ones(G) / G, size=B)
    with np.errstate(invalid="ignore", divide="ignore"):
        bd = (W @ o1) / (W @ n1) - (W @ o0) / (W @ n0)
    se_c = np.nanstd(bd)
    return diff, se_s, se_c, G, int(n1.sum()), int(n0.sum())

from scipy.stats import t as tdist
ALPHA = 0.0125  # two-sided, per test (4 tests, 5% family)
ZBAR = 2.4977

def summarise(league):
    R = [r for r in rows if r[0] == league]
    tot = np.array([float(r[4]) for r in R]); line = np.array([float(r[5]) for r in R])
    keep = tot != line
    R = [r for r, k in zip(R, keep) if k]
    over = (tot[keep] > line[keep]).astype(float)
    cluster = np.array([r[1] * 100 + r[2] for r in R])
    times = [r[3] for r in R]
    out = {}
    for name, fn in (("mercury_retro", retro), ("full_moon", full_moon_day)):
        treat = np.array([fn(t) for t in times], dtype=float)
        d, ss, sc, G, n1, n0 = test(over, treat, cluster)
        tbar = tdist.ppf(1 - ALPHA / 2, G - 1)
        print(f"{league} {name:14s} n_in {n1:5d} n_out {n0:5d}  diff {100*d:+5.2f} pts  "
              f"SE simple {100*ss:4.2f} -> z {d/ss:+5.2f} | SE cluster {100*sc:4.2f} -> z {d/sc:+5.2f}  "
              f"(G {G}, bar t {tbar:.2f}) {'PASS' if abs(d/sc) >= tbar else 'no'}")
    return over, cluster, times

def placebos(league, over, cluster, times, n=1000):
    """False-pass rates at the per-test bar for (a) random week sets, (b) shifted moon calendars."""
    cl_ids, cl = np.unique(cluster, return_inverse=True)
    G = len(cl_ids)
    tbar = tdist.ppf(1 - ALPHA / 2, G - 1)
    seasons = cl_ids // 100
    res = {"weeks": [0, 0], "moonshift": [0, 0]}
    frac = 0.15
    for i in range(n):
        # (a) random ~15% of each season's weeks treated
        tw = np.zeros(G, bool)
        for s in np.unique(seasons):
            idx = np.where(seasons == s)[0]
            tw[rng.choice(idx, max(1, round(frac * len(idx))), replace=False)] = True
        treat = tw[cl].astype(float)
        d, ss, sc, *_ = test(over, treat, cluster, B=400)
        res["weeks"][0] += abs(d / ss) >= ZBAR
        res["weeks"][1] += abs(d / sc) >= tbar
    for i in range(200):
        off = rng.uniform(0, 29.53)
        treat = np.array([full_moon_day(t, off) for t in times], dtype=float)
        d, ss, sc, *_ = test(over, treat, cluster, B=400)
        res["moonshift"][0] += abs(d / ss) >= ZBAR
        res["moonshift"][1] += abs(d / sc) >= tbar
    print(f"{league} false-pass rate (expect ~1.25%): random weeks n={n}: simple SE "
          f"{100*res['weeks'][0]/n:.1f}%, cluster SE {100*res['weeks'][1]/n:.1f}% | "
          f"shifted moon n=200: simple {100*res['moonshift'][0]/200:.1f}%, cluster {100*res['moonshift'][1]/200:.1f}%")

print()
for lg in ("cfb", "nfl"):
    o, c, t_ = summarise(lg)
    placebos(lg, o, c, t_)
