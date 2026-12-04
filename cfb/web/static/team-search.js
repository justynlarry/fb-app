// Header team search: suggestions from /api/teams as you type; Enter or a click opens the team page.
// Without JS the form still works for an exact name (GET /team?name=...&league=cfb).
(function () {
  const form = document.querySelector(".team-search");
  if (!form) return;
  const input = form.querySelector("input[name=name]");
  const list = form.querySelector(".team-search-list");
  let teams = [];       // current suggestions: [{league, school}]
  let active = -1;      // highlighted suggestion, -1 = none
  let timer = null;
  let lastQuery = "";

  function teamUrl(t) {
    const p = new URLSearchParams({ league: t.league, name: t.school });
    return "/team?" + p.toString();
  }

  function close() {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    active = -1;
  }

  function highlight(i) {
    const items = list.querySelectorAll("li");
    items.forEach((li, j) => li.setAttribute("aria-selected", j === i ? "true" : "false"));
    active = i;
    if (i >= 0) input.setAttribute("aria-activedescendant", items[i].id);
    else input.removeAttribute("aria-activedescendant");
  }

  function render() {
    list.replaceChildren();
    if (teams.length === 0) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "No team found";
      list.append(li);
    }
    teams.forEach((t, i) => {
      const li = document.createElement("li");
      li.id = "team-search-" + i;
      li.setAttribute("role", "option");
      const a = document.createElement("a");
      a.href = teamUrl(t);
      a.tabIndex = -1;
      const name = document.createElement("span");
      name.textContent = t.school;
      const tag = document.createElement("span");
      tag.className = "league-tag";
      tag.textContent = { nfl: "NFL", nba: "NBA", cbb: "NCAAB" }[t.league] || "CFB";
      a.append(name, tag);
      li.append(a);
      li.addEventListener("mousemove", () => highlight(i));
      list.append(li);
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    highlight(teams.length ? 0 : -1);
  }

  async function search(q) {
    try {
      const resp = await fetch("/api/teams?q=" + encodeURIComponent(q), { headers: { Accept: "application/json" } });
      if (!resp.ok) return;            // e.g. 401 when the session ran out: leave the box alone
      const rows = await resp.json();
      if (q !== lastQuery) return;     // a newer search is on its way
      teams = rows;
      render();
    } catch (e) {
      // network hiccup: no suggestions this time
    }
  }

  input.addEventListener("input", () => {
    const q = input.value.trim();
    lastQuery = q;
    clearTimeout(timer);
    if (q.length < 2) { teams = []; close(); return; }
    timer = setTimeout(() => search(q), 150);
  });

  input.addEventListener("keydown", (e) => {
    if (list.hidden || teams.length === 0) {
      if (e.key === "Escape") close();
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); highlight((active + 1) % teams.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); highlight((active - 1 + teams.length) % teams.length); }
    else if (e.key === "Escape") { close(); }
  });

  form.addEventListener("submit", (e) => {
    // Enter: open the highlighted team (or the first one); with no suggestions fall back to the plain form.
    if (teams.length > 0) {
      e.preventDefault();
      window.location.href = teamUrl(teams[active >= 0 ? active : 0]);
    }
  });

  input.addEventListener("focus", () => { if (teams.length && input.value.trim().length >= 2) render(); });
  document.addEventListener("click", (e) => { if (!form.contains(e.target)) close(); });
})();
