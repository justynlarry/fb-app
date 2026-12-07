# Dec 7 queue scripts

Written 2026-12-05 (Claude keyed them at the user's request; rule unchanged), from the registrations in
`docs/model-tests.md`. The original November research scripts lived in the old VM's scratch folder and are gone, so
each script is rebuilt from the written text. Choices the text leaves open are written at the top of each script.

**Each script runs ONCE, on or after 2026-12-07, in this order. No reruns, variants, other books or cut-offs.**
Save every log, and record every result in `docs/model-tests.md`, pass or fail.

| # | Script | Registration | Bar |
|---|---|---|---|
| 1 | `a5_coach_career.py` | §5A (+ §11.2) | Δslope ≥ 2.24 paired SE + checks |
| 2 | `c_cens.py` | C-CENS Stage 1 | z ≥ 2.54 |
| 3 | `h_g5.py` | H-G5 (frozen e23f062) | 1.96 each (M1, M2) |
| 4 | `h_over.py` | H-OVER (frozen e23f062) | 1.645 on the larger SE + 4 of 5 seasons |
| 5 | `h_late_over.py` | H-LATE-OVER | 1.645 on the larger SE + 4 of 5 seasons |
| 6 | `h_avail.py` | H-AVAIL | t(G − 1) at one-sided 0.025, each |
| 7 | `t_top.py` | T-TOP | accuracy rule |
| 8 | `t_spot.py` | NFL T-SPOT | NFL accuracy rule |
| 9 | `t_cpoe.py` | NFL T-CPOE | NFL accuracy rule |
| 10 | `h_p4lean.py` | H-P4LEAN (approved 2026-12-07) | d at the Bovada close ≥ 1.96 × larger SE, and d at the open > 0 |

Then the P4 Pass-lean candidate (rule still to be written and approved), then neutral-pace Stage A (plan-2027 §10.2,
script still to be written).

Run (containers mount only `cfb/`, so the helpers are piped in first):

```
cat research/dec7/common.py research/dec7/h_over.py | docker compose exec -T worker python - | tee research/dec7/h_over-2026-12-07.log
```

`--count` prints only counts (games, picks, qualifying bets, replay checks), never a result. These were run on
2026-12-05 and match the registrations' own pre-run counts where one exists:

- H-OVER: 3,955 games, 459 crossing games, the same in every season.
- H-LATE-OVER: 698 overs, 220 in weeks 10+.
- H-AVAIL: 269 treated games (2024: 65, 2025: 204) and 3,449 comparison games. T2 uses the 3,715 games with a v5 number.
- 5A: 885 completed 2026 games so far (about 750 expected), 12 confirmed coach changes.
- C-CENS: 546 qualifying games, against about 250 expected (the registration's guess).
- H-P4LEAN (`--count` 2026-12-07): 4,242 games (P4 1,639, rest 2,603, = H-G5's group A); Pass leans at the Bovada
  close P4 907 / rest 1,034, at the open 886 / 1,014.
- T-SPOT: rest days are read from nflverse `games.csv`, because `nfl_schedule_info` only holds 2026. The rebuilt
  nfl-v3 replay is 10.083, against the stored 10.088.
