// Site-wide helpers (2026-12-02): the light/dark theme switch and the top loading bar.

// ---------- Theme switch ----------
// Auto (follow the device) -> Light -> Dark -> Auto.  The choice is kept per browser in localStorage
// ("theme"); the inline script in base.html's <head> applies it before the page paints, so no flash.
(function () {
  const ORDER = ["auto", "light", "dark"];
  const LABELS = { auto: "Auto", light: "Light", dark: "Dark" };
  const root = document.documentElement;

  function current() {
    const t = root.getAttribute("data-theme");
    return t === "light" || t === "dark" ? t : "auto";
  }

  function apply(theme) {
    if (theme === "auto") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", theme);
    try {
      if (theme === "auto") localStorage.removeItem("theme");
      else localStorage.setItem("theme", theme);
    } catch (e) { /* private mode: the choice lasts for this page only */ }
    // Browser bar colour (phones / installed app) follows the header.
    const dark = theme === "dark" || (theme === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.querySelectorAll('meta[name="theme-color"]').forEach((m) => {
      m.setAttribute("content", dark ? "#0b0c0f" : "#1a1d23");
    });
    document.querySelectorAll(".theme-toggle").forEach((b) => {
      b.dataset.theme = theme;
      b.querySelector(".theme-label").textContent = LABELS[theme];
      b.setAttribute("aria-label", "Theme: " + LABELS[theme] + (theme === "auto" ? " (follows your device)" : "") + ". Change theme");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".theme-toggle").forEach((b) => {
      b.hidden = false;
      b.addEventListener("click", () => apply(ORDER[(ORDER.indexOf(current()) + 1) % ORDER.length]));
    });
    apply(current());
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (current() === "auto") apply("auto");
  });
})();

// ---------- Loading bar ----------
// A thin bar along the top while a page or an HTMX fragment loads, so a tap on a week picker or a link
// visibly "took".  HTMX polling (hx-trigger="every 30s" on Scores) never shows it.
(function () {
  let bar = null;
  let busy = 0;
  let hideTimer = null;

  function el() {
    if (!bar) {
      bar = document.createElement("div");
      bar.className = "load-bar";
      bar.setAttribute("aria-hidden", "true");
      document.body.appendChild(bar);
    }
    return bar;
  }

  function start() {
    const b = el();
    clearTimeout(hideTimer);
    b.classList.remove("done");
    b.classList.remove("going");
    void b.offsetWidth;            // restart the transition
    b.classList.add("going");
    // Safety net: a link that turns out to be a download never unloads the page.
    hideTimer = setTimeout(finish, 15000);
  }

  function finish() {
    if (!bar) return;
    bar.classList.add("done");
    hideTimer = setTimeout(() => bar.classList.remove("going", "done"), 400);
  }

  function isPolling(elt) {
    const trigger = elt && elt.getAttribute && elt.getAttribute("hx-trigger");
    return !!trigger && /\bevery\b/.test(trigger);
  }

  // Page loads: the browser is leaving this page (a link, a form, the week <select> setting location).
  window.addEventListener("beforeunload", start);
  // Coming back with Back/Forward restores the page from cache with the bar still showing.
  window.addEventListener("pageshow", () => { busy = 0; finish(); });

  document.addEventListener("htmx:beforeRequest", (e) => {
    if (isPolling(e.detail.elt)) return;
    busy += 1;
    start();
  });
  document.addEventListener("htmx:afterRequest", (e) => {
    if (isPolling(e.detail.elt)) return;
    busy = Math.max(0, busy - 1);
    if (busy === 0) finish();
  });
})();

// ---------- Time zone picker ----------
// Saved to the account (POST /api/account/time-zone), so it follows you to every device; then reload so every
// kickoff time is redrawn in the new zone.
(function () {
  document.addEventListener("DOMContentLoaded", () => {
    const select = document.getElementById("tz-select");
    if (!select) return;
    select.closest(".tz-picker").hidden = false;
    let saved = select.value;
    select.addEventListener("change", () => {
      select.disabled = true;
      fetch("/api/account/time-zone", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ time_zone: select.value })
      }).then((r) => {
        if (!r.ok) throw new Error(r.status);
        location.reload();
      }).catch(() => {
        select.value = saved;
        select.disabled = false;
        select.title = "Couldn't save the time zone, try again";
      });
    });
  });
})();
