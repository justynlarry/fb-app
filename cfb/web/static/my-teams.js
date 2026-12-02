// Favourite teams (2026-12-02).
// 1. Team page: the ★ button adds or removes the team (POST /api/favorites/{team_id}).
// 2. Scores / predictions: the "My teams" button shows only games with a starred team (rows with data-fav="1").
//    It hides rows with a class, not `hidden`, so it stacks with the Power 4 filter and the sort; day headings
//    hide when none of their games are left.  Re-applied after HTMX refreshes the Scores rows.  Remembered per browser.
(function () {
  // ---------- Team page star ----------
  var star = document.getElementById("fav-toggle");
  if (star) {
    star.hidden = false;
    star.addEventListener("click", function () {
      var on = star.getAttribute("aria-pressed") !== "true";
      star.disabled = true;
      fetch("/api/favorites/" + star.dataset.team, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ favorite: on })
      }).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        star.setAttribute("aria-pressed", String(on));
        star.querySelector(".fav-label").textContent = on ? "One of my teams" : "Add to my teams";
      }).catch(function () {
        star.querySelector(".fav-label").textContent = "Couldn't save, try again";
      }).then(function () { star.disabled = false; });
    });
  }

  // ---------- "My teams" filter ----------
  var button = document.getElementById("fav-filter");
  if (!button) return;
  var key = "myTeamsOnly:" + location.pathname + ":" + (new URLSearchParams(location.search).get("league") || "cfb");

  function rows() {
    var t = document.querySelector("table.scores tbody");
    return t ? Array.prototype.slice.call(t.rows) : [];
  }

  function apply() {
    var only = button.getAttribute("aria-pressed") === "true";
    var heading = null, any = false;
    function close() { if (heading) heading.classList.toggle("fav-off", only && !any); }
    rows().forEach(function (row) {
      if (row.classList.contains("day-break")) {
        close(); heading = row; any = false;
      } else if (row.hasAttribute("data-fav")) {
        var off = only && row.dataset.fav !== "1";
        row.classList.toggle("fav-off", off);
        if (!off && !row.hidden) any = true;
      }
    });
    close();
  }

  button.addEventListener("click", function () {
    var on = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(on));
    try { if (on) localStorage.setItem(key, "1"); else localStorage.removeItem(key); } catch (e) {}
    apply();
  });
  // Other scripts change rows: the Power 4 filter, the sort, and HTMX on Scores.
  var p4 = document.getElementById("matchup-filter");
  if (p4) p4.addEventListener("click", function () { setTimeout(apply, 0); });
  var sort = document.getElementById("sort-select");
  if (sort) sort.addEventListener("change", function () { setTimeout(apply, 0); });
  document.addEventListener("htmx:afterSwap", apply);

  try { if (localStorage.getItem(key) === "1") button.setAttribute("aria-pressed", "true"); } catch (e) {}
  apply();
})();
