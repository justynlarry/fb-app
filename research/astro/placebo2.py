# Random-calendar false-pass check, B=2000. Read-only.
import math, numpy as np
from scipy.stats import t as tdist
from cfb.db import connect
rng = np.random.default_rng(7)
ALPHA = 0.0125
SQL = """SELECT g.league, g.season, g.week, g.home_points+g.away_points, l.over_under
FROM games g JOIN lines l ON l.game_id=g.id
WHERE g.season_type='regular' AND g.completed AND g.home_points IS NOT NULL AND l.over_under IS NOT NULL
AND ((g.league='cfb' AND g.season BETWEEN 2021 AND 2025 AND l.provider='Bovada')
  OR (g.league='nfl' AND g.season BETWEEN 2018 AND 2025 AND l.provider='nflverse'))"""
with connect() as c: rows = c.execute(SQL).fetchall()

def run(league, frac, n=1000, B=2000):
    R = [r for r in rows if r[0]==league and float(r[3])!=float(r[4])]
    over = np.array([float(r[3])>float(r[4]) for r in R], float)
    cid, cl = np.unique([r[1]*100+r[2] for r in R], return_inverse=True)
    G = len(cid); seasons = cid//100
    no = np.bincount(cl, weights=over, minlength=G); nn = np.bincount(cl, minlength=G).astype(float)
    tG = tdist.ppf(1-ALPHA/2, G-1)
    hits = dict(simple=0, boot_tG=0, cr1_tG=0, boot_tG1=0, cr1_tG1=0); G1s=[]
    for _ in range(n):
        tw = np.zeros(G, bool)
        for s in np.unique(seasons):
            idx = np.where(seasons==s)[0]
            tw[rng.choice(idx, max(1, round(frac*len(idx))), replace=False)] = True
        n1, o1 = nn*tw, no*tw; n0, o0 = nn*~tw, no*~tw
        p1, p0 = o1.sum()/n1.sum(), o0.sum()/n0.sum(); d = p1-p0
        ss = math.sqrt(p1*(1-p1)/n1.sum() + p0*(1-p0)/n0.sum())
        W = rng.multinomial(G, np.ones(G)/G, size=B)
        with np.errstate(invalid="ignore", divide="ignore"):
            bd = (W@o1)/(W@n1) - (W@o0)/(W@n0)
        sb = np.nanstd(bd)
        # CR1 analytic: residuals summed per cluster (whole weeks are in one group)
        e1 = (o1 - p1*n1)/n1.sum(); e0 = (o0 - p0*n0)/n0.sum()
        g1, g0 = tw.sum(), (~tw).sum()
        sc = math.sqrt((e1**2).sum()*g1/(g1-1) + (e0**2).sum()*g0/(g0-1))
        tG1 = tdist.ppf(1-ALPHA/2, g1-1); G1s.append(g1)
        hits["simple"] += abs(d/ss) >= tdist.ppf(1-ALPHA/2, 1e6)
        hits["boot_tG"] += abs(d/sb) >= tG; hits["cr1_tG"] += abs(d/sc) >= tG
        hits["boot_tG1"] += abs(d/sb) >= tG1; hits["cr1_tG1"] += abs(d/sc) >= tG1
    print(f"{league} treated {int(frac*100):2d}% of weeks (G {G}, treated weeks ~{np.mean(G1s):.0f}): "
          + "  ".join(f"{k} {100*v/n:.1f}%" for k,v in hits.items()))

for lg in ("cfb","nfl"):
    for f in (0.15, 0.5):
        run(lg, f)
