"""Screenshots + sideways-overflow check for every page (runs inside the Playwright container; scripts/check-layout.sh
starts it). Reads the session token from /work/token.txt, writes PNGs and report.json to /work/shots.

Usage (inside the container): python check_layout.py BASE_URL GAME_ID [phone|tablet|desktop ...]
"""
import json
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1]
GAME_ID = sys.argv[2]
SIZES = {"phone": (390, 844), "tablet": (820, 1180), "desktop": (1440, 900)}
ONLY = sys.argv[3:] or list(SIZES)
PAGES = {
    "home": "/", "scores": "/scores", "scores-bowls": "/scores?league=cfb&season=2026&week=1&season_type=postseason", "scores-nfl": "/scores?league=nfl", "scores-nba": "/scores?league=nba", "scores-cbb": "/scores?league=cbb&day=2026-12-05",
    "pred": "/predictions", "pred-nfl": "/predictions?league=nfl", "pred-nba": "/predictions?league=nba", "pred-cbb": "/predictions?league=cbb&day=2026-12-05", "results-nba": "/results?league=nba", "results-cbb": "/results?league=cbb", "backtest-nba": "/backtest?league=nba", "team-nba": "/team?league=nba&name=Denver%20Nuggets&season=2026", "bowls": "/bowls",
    "results": "/results", "results-nfl": "/results?league=nfl", "bets": "/bets", "backtest": "/backtest", "models": "/models", "models-nfl": "/models?league=nfl",
    "overrides": "/overrides", "overrides-nfl": "/overrides?league=nfl",
    "team": "/team?league=cfb&name=Alabama", "game": f"/game/{GAME_ID}", "game-nba": "/game/493983",
    "admin": "/admin", "password": "/account/password",
}

# Elements that stick out past the right edge of the window, unless a parent scrolls or clips them on purpose
OVERFLOW_JS = """() => {
  const W = document.documentElement.clientWidth;
  const out = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.right <= W + 1) continue;
    let p = el.parentElement, clipped = false;
    while (p) {
      const o = getComputedStyle(p).overflowX;
      if (o === 'auto' || o === 'scroll' || o === 'hidden') { clipped = true; break; }
      p = p.parentElement;
    }
    if (!clipped) out.push((el.tagName + '.' + [...el.classList].join('.')).slice(0, 60) + ' right=' + Math.round(r.right));
  }
  return {W, scrollW: document.documentElement.scrollWidth, path: location.pathname, over: out.slice(0, 6)};
}"""


def main():
    token = open("/work/token.txt").read().strip()
    report = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size in ONLY:
            width, height = SIZES[size]
            for scheme in (["light", "dark"] if size == "phone" else ["light"]):
                ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme,
                                          is_mobile=(size == "phone"), has_touch=(size != "desktop"))
                ctx.add_cookies([{"name": "session", "value": token, "url": BASE}])
                page = ctx.new_page()
                for name, path in PAGES.items():
                    page.goto(BASE + path, wait_until="networkidle")
                    info = page.evaluate(OVERFLOW_JS)
                    info.update(page=name, size=size, scheme=scheme, wanted=path.split("?")[0])
                    report.append(info)
                    page.screenshot(path=f"/work/shots/{name}-{size}-{scheme}.png", full_page=True)
                ctx.close()
        browser.close()
    json.dump(report, open("/work/shots/report.json", "w"), indent=1)

    problems = 0
    for r in report:
        notes = []
        if r["scrollW"] > r["W"] + 1 or r["over"]:
            notes.append(f"OVERFLOW page {r['scrollW']} px wide in a {r['W']} px window {r['over'][:3]}")
        if r["path"] != r["wanted"]:
            notes.append(f"redirected to {r['path']}")
        problems += bool(notes)
        print(f"{r['page']:14} {r['size']:7} {r['scheme']:5} {'; '.join(notes) or 'ok'}")
    print(f"\n{len(report)} page loads, {problems} with problems")
    sys.exit(1 if problems else 0)


main()
