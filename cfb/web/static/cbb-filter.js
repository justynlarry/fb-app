// College basketball Scores filters (2026-12-04): "Top 25" (rows with data-ranked="1") and one conference
// (rows whose data-conf "Away conf|Home conf" includes it).  Rows are hidden with the `hidden` attribute, so this
// stacks with the "My teams" filter (my-teams.js, class fav-off).  A row of the viewer's bets follows its game.
// Re-applied after HTMX refreshes the rows.  Both choices are remembered per browser.
(function () {
  var top25 = document.getElementById("top25-filter");
  var conf = document.getElementById("conf-filter");
  var shown = document.getElementById("cbb-shown");
  var none = document.getElementById("cbb-none");
  if (!top25 && !conf) return;
  var KEY_TOP = "cbbTop25", KEY_CONF = "cbbConf";

  function rows() {
    var t = document.querySelector("table.scores tbody");
    return t ? Array.prototype.slice.call(t.rows) : [];
  }

  function apply() {
    var onlyTop = top25 && top25.getAttribute("aria-pressed") === "true";
    var pick = conf ? conf.value : "";
    var lastHidden = false, total = 0, visible = 0;
    rows().forEach(function (row) {
      if (row.hasAttribute("data-conf")) {
        var off = (onlyTop && row.dataset.ranked !== "1") ||
                  (pick && row.dataset.conf.split("|").indexOf(pick) === -1);
        row.hidden = off;
        lastHidden = off;
        total += 1;
        if (!off) visible += 1;
      } else if (row.classList.contains("my-bets")) {
        row.hidden = lastHidden;      // the viewer's bets on the game just above
      }
    });
    var filtering = onlyTop || pick;
    if (shown) shown.textContent = filtering ? visible + " of " + total + " games" : "";
    if (none) none.hidden = !(filtering && total > 0 && visible === 0);
  }

  if (top25) {
    top25.addEventListener("click", function () {
      var on = top25.getAttribute("aria-pressed") !== "true";
      top25.setAttribute("aria-pressed", String(on));
      try { if (on) localStorage.setItem(KEY_TOP, "1"); else localStorage.removeItem(KEY_TOP); } catch (e) {}
      apply();
    });
  }
  if (conf) {
    conf.addEventListener("change", function () {
      try { if (conf.value) localStorage.setItem(KEY_CONF, conf.value); else localStorage.removeItem(KEY_CONF); } catch (e) {}
      apply();
    });
  }
  document.addEventListener("htmx:afterSwap", apply);

  try {
    if (top25 && localStorage.getItem(KEY_TOP) === "1") top25.setAttribute("aria-pressed", "true");
    var saved = localStorage.getItem(KEY_CONF);
    // Only if that conference plays today; otherwise show all (the choice stays saved for another day)
    if (conf && saved && Array.prototype.some.call(conf.options, function (o) { return o.value === saved && !o.disabled; })) {
      conf.value = saved;
    }
  } catch (e) {}
  apply();
})();
