// Game page line history chart (2026-12-02).  Data: <script id="game-chart-data"> =
//   { market: [{t, spread, total, books}], ours: [{t, spread, total}] }   (t = epoch ms; spread = home side)
// Market = step line (a line holds until the next save); ours = dots.  Kickoff = dashed rule.
// Hover / tap shows the nearest save.  Redraws on resize and on the Spread / Total buttons.
(function () {
  var box = document.getElementById("game-chart");
  var raw = document.getElementById("game-chart-data");
  if (!box || !raw) return;
  var data = JSON.parse(raw.textContent);
  var home = box.dataset.home;
  var kickoff = Number(box.dataset.kickoff);
  var tz = box.dataset.tz;
  var startLabel = box.dataset.startLabel || "kickoff";       // "tip-off" on NBA pages
  var marketLabel = box.dataset.marketLabel || "Market";      // the book's name when the line is one book (NBA)
  var kind = "spread";
  var NS = "http://www.w3.org/2000/svg";

  var fmtDay = new Intl.DateTimeFormat("en-US", { timeZone: tz, month: "short", day: "numeric" });
  var fmtFull = new Intl.DateTimeFormat("en-US", { timeZone: tz, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

  function el(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function num(v) {
    if (v === null || v === undefined) return "–";
    if (kind === "spread") return home + " " + (v > 0 ? "+" : "") + v.toFixed(1);
    return v.toFixed(1);
  }

  function draw() {
    box.textContent = "";
    var market = data.market.filter(function (p) { return p[kind] !== null; });
    var ours = data.ours.filter(function (p) { return p[kind] !== null; });
    if (!market.length && !ours.length) { box.textContent = "No " + kind + " saved yet."; return; }

    var W = Math.max(300, box.clientWidth), H = 240;
    var pad = { l: 46, r: 14, t: 12, b: 28 };
    var all = market.concat(ours);
    var t0 = Math.min.apply(null, all.map(function (p) { return p.t; }));
    var t1 = Math.max.apply(null, all.map(function (p) { return p.t; }).concat([Math.min(kickoff, Date.now())]));
    if (t1 - t0 < 3600e3) { t0 -= 1800e3; t1 += 1800e3; }
    var vals = all.map(function (p) { return p[kind]; });
    var v0 = Math.min.apply(null, vals), v1 = Math.max.apply(null, vals);
    var padV = Math.max(1, (v1 - v0) * 0.15);
    v0 = Math.floor(v0 - padV); v1 = Math.ceil(v1 + padV);

    function x(t) { return pad.l + (t - t0) / (t1 - t0) * (W - pad.l - pad.r); }
    function y(v) { return pad.t + (v1 - v) / (v1 - v0) * (H - pad.t - pad.b); }

    var svg = el("svg", { viewBox: "0 0 " + W + " " + H, width: W, height: H, role: "img",
      "aria-label": (kind === "spread" ? home + " spread" : "Total") + " over time" }, box);

    // y grid: about 5 whole-number steps
    var step = Math.max(0.5, Math.ceil((v1 - v0) / 5 * 2) / 2);
    for (var v = Math.ceil(v0 / step) * step; v <= v1 + 1e-9; v += step) {
      el("line", { x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v), class: "grid" }, svg);
      var lab = el("text", { x: pad.l - 6, y: y(v) + 4, class: "axis", "text-anchor": "end" }, svg);
      lab.textContent = (kind === "spread" && v > 0 ? "+" : "") + (step % 1 ? v.toFixed(1) : v);
    }
    // x labels: one per day
    var seen = {};
    for (var t = t0; t <= t1; t += 3600e3) {
      var d = fmtDay.format(t);
      if (seen[d]) continue;
      seen[d] = 1;
      var tx = el("text", { x: x(t), y: H - 8, class: "axis", "text-anchor": "middle" }, svg);
      tx.textContent = d;
      if (Object.keys(seen).length > 8) break;
    }
    // kickoff
    if (kickoff >= t0 && kickoff <= t1) {
      el("line", { x1: x(kickoff), x2: x(kickoff), y1: pad.t, y2: H - pad.b, class: "kickoff" }, svg);
      var kt = el("text", { x: x(kickoff) - 4, y: pad.t + 10, class: "axis", "text-anchor": "end" }, svg);
      kt.textContent = startLabel;
    }
    // market step line, held to now / kickoff
    if (market.length) {
      var d2 = "M" + x(market[0].t) + "," + y(market[0][kind]);
      for (var i = 1; i < market.length; i++) d2 += "H" + x(market[i].t) + "V" + y(market[i][kind]);
      d2 += "H" + x(Math.max(market[market.length - 1].t, Math.min(kickoff, Date.now(), t1)));
      el("path", { d: d2, class: "market" }, svg);
    }
    ours.forEach(function (p) { el("circle", { cx: x(p.t), cy: y(p[kind]), r: 4, class: "ours" }, svg); });

    // hover: nearest save of either series
    var tip = document.createElement("div");
    tip.className = "chart-tip";
    tip.hidden = true;
    box.appendChild(tip);
    var guide = el("line", { y1: pad.t, y2: H - pad.b, class: "guide", visibility: "hidden" }, svg);
    function at(series, t) {
      var best = null;
      series.forEach(function (p) { if (p.t <= t + 60e3) best = p; });
      return best;
    }
    function show(evt) {
      var r = svg.getBoundingClientRect();
      var px = (evt.touches ? evt.touches[0].clientX : evt.clientX) - r.left;
      var t = t0 + (px * W / r.width - pad.l) / (W - pad.l - pad.r) * (t1 - t0);
      t = Math.max(t0, Math.min(t1, t));
      var m = at(market, t), o = at(ours, t);
      if (!m && !o) { tip.hidden = true; guide.setAttribute("visibility", "hidden"); return; }
      var tt = Math.max(m ? m.t : 0, o ? o.t : 0);
      guide.setAttribute("x1", x(tt)); guide.setAttribute("x2", x(tt)); guide.setAttribute("visibility", "visible");
      tip.innerHTML = "";
      var head = document.createElement("strong"); head.textContent = fmtFull.format(tt); tip.appendChild(head);
      if (m) { var a = document.createElement("div"); a.textContent = marketLabel + " " + num(m[kind]) + (m.books ? " (" + m.books + " books)" : ""); tip.appendChild(a); }
      if (o) { var b = document.createElement("div"); b.textContent = "Ours " + num(o[kind]); tip.appendChild(b); }
      tip.hidden = false;
      var left = x(tt) / W * r.width;
      tip.style.left = Math.min(Math.max(0, left - tip.offsetWidth / 2), r.width - tip.offsetWidth) + "px";
    }
    svg.addEventListener("mousemove", show);
    svg.addEventListener("touchstart", show, { passive: true });
    svg.addEventListener("touchmove", show, { passive: true });
    svg.addEventListener("mouseleave", function () { tip.hidden = true; guide.setAttribute("visibility", "hidden"); });
  }

  document.querySelectorAll(".chart-tabs button").forEach(function (b) {
    b.addEventListener("click", function () {
      kind = b.dataset.kind;
      document.querySelectorAll(".chart-tabs button").forEach(function (o) { o.setAttribute("aria-pressed", String(o === b)); });
      draw();
    });
  });
  var timer;
  window.addEventListener("resize", function () { clearTimeout(timer); timer = setTimeout(draw, 150); });
  draw();
})();
