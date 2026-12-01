// Power 4 filter on the college predictions page: All / P4 vs P4 / P4 vs non-P4 / No P4.
// Each game row carries data-p4 = how many Power 4 teams play (2, 1 or 0). A day heading hides
// when none of its games are shown. Works with predictions-sort.js (re-checks after a re-sort).
// The choice is remembered in this browser.
(function () {
  var bar = document.getElementById("matchup-filter");
  var table = document.getElementById("predictions");
  if (!bar || !table) return;
  var body = table.tBodies[0];
  var buttons = Array.prototype.slice.call(bar.querySelectorAll("button[data-p4]"));

  function apply(value) {
    if (!buttons.some(function (b) { return b.dataset.p4 === value; })) value = "all";
    buttons.forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.p4 === value)); });

    // Games first, then each day heading by the games after it (until the next heading)
    var heading = null, headingHasGame = false;
    function closeHeading() { if (heading) heading.hidden = !headingHasGame; }
    Array.prototype.forEach.call(body.rows, function (row) {
      if (row.classList.contains("day-break")) {
        closeHeading();
        heading = row;
        headingHasGame = false;
      } else if (row.classList.contains("game")) {
        row.hidden = value !== "all" && row.dataset.p4 !== value;
        if (!row.hidden) headingHasGame = true;
      }
    });
    closeHeading();
    try { localStorage.setItem("predictionsMatchup", value); } catch (e) {}
  }

  function current() {
    var on = buttons.filter(function (b) { return b.getAttribute("aria-pressed") === "true"; })[0];
    return on ? on.dataset.p4 : "all";
  }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () { apply(b.dataset.p4); });
  });
  // The sort script moves rows; back in kickoff order the day headings need checking again
  var sort = document.getElementById("sort-select");
  if (sort) sort.addEventListener("change", function () { apply(current()); });

  var saved = "all";
  try { saved = localStorage.getItem("predictionsMatchup") || "all"; } catch (e) {}
  apply(saved);
})();
