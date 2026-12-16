// Parlay slip on the predictions pages (college and NFL).  Legs come from the bet form's "Add to parlay" button
// (static/bet-form.js sends a "parlay:add" event) and are kept in this browser's localStorage, so one parlay can
// mix games from both pages.  Each leg keeps its own price; the parlay price is computed from them (product of
// decimal odds) unless the user types the book's price, which is required for a same-game parlay (two legs from
// one game).  "Save parlay" posts to /api/parlays; spreads are sent as the HOME team's number, like straight bets.
(function () {
  var slip = document.getElementById("parlay-slip");
  if (!slip) return;
  function el(id) { return document.getElementById(id); }
  var bar = el("parlay-bar"), body = el("parlay-body"), list = el("parlay-legs");
  var price = el("parlay-price"), book = el("parlay-book"), stake = el("parlay-stake"), note = el("parlay-note");
  var message = el("parlay-message");
  var KEY = "parlaySlip", MAX_LEGS = 12;

  function num(v) { var n = parseFloat(String(v).replace("−", "-")); return isNaN(n) ? null : n; }
  function remembered(key) { try { return localStorage.getItem(key) || ""; } catch (e) { return ""; } }
  function remember(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }
  function show(text, isError) { message.textContent = text; message.classList.toggle("error", !!isError); }

  // Slip state: { legs: [...], typedPrice: "" }.  typedPrice = what the user typed in Price ("" = use computed).
  var state = { legs: [], typedPrice: "" };
  try {
    var saved = JSON.parse(localStorage.getItem(KEY) || "null");
    if (saved && Array.isArray(saved.legs)) state = { legs: saved.legs, typedPrice: saved.typedPrice || "" };
  } catch (e) {}
  function store() { remember(KEY, JSON.stringify(state)); }

  // American odds <-> decimal odds
  function toDecimal(p) { return p > 0 ? 1 + p / 100 : 1 + 100 / -p; }
  function toAmerican(d) { return d >= 2 ? Math.round((d - 1) * 100) : -Math.round(100 / (d - 1)); }
  function signed(n) { return n > 0 ? "+" + n : String(n); }
  function validPrice(p) { return p !== null && Math.abs(p) >= 100 && p === Math.round(p); }

  function isSameGame() {
    var seen = {};
    return state.legs.some(function (l) { if (seen[l.game_id]) return true; seen[l.game_id] = 1; return false; });
  }
  // Computed parlay price from the legs, or null if a leg's price isn't valid
  function computedPrice() {
    if (state.legs.length < 2) return null;
    var d = 1;
    for (var i = 0; i < state.legs.length; i++) {
      if (!validPrice(state.legs[i].price)) return null;
      d *= toDecimal(state.legs[i].price);
    }
    return toAmerican(d);
  }
  function parlayPrice() {
    var typed = num(state.typedPrice);
    if (state.typedPrice !== "" && validPrice(typed)) return typed;
    return isSameGame() ? null : computedPrice();
  }

  function payoutText() {
    var p = parlayPrice(), s = num(stake.value);
    if (p === null || s === null || s <= 0) return "";
    var win = s * (toDecimal(p) - 1);
    return "To win $" + win.toFixed(2) + " (returns $" + (win + s).toFixed(2) + ")";
  }

  function render() {
    slip.hidden = state.legs.length === 0;
    var n = state.legs.length, sgp = isSameGame(), comp = computedPrice(), p = parlayPrice();
    el("parlay-summary").textContent = n + (n === 1 ? " leg" : " legs") +
      (p !== null ? " · " + signed(p) : "") + (sgp ? " · SGP" : "") + (n === 1 ? " · add 1 more" : "");
    el("parlay-sgp").hidden = !sgp;

    list.textContent = "";
    state.legs.forEach(function (leg, i) {
      var li = document.createElement("li");
      var text = document.createElement("div");
      var strong = document.createElement("strong");
      strong.textContent = leg.label;
      var game = document.createElement("div");
      game.className = "muted small";
      game.textContent = leg.away + " at " + leg.home + (leg.league === "nfl" ? " · NFL" : "");
      text.appendChild(strong);
      text.appendChild(game);

      var legPrice = document.createElement("input");
      legPrice.type = "text";
      legPrice.className = "parlay-leg-price";
      legPrice.value = validPrice(leg.price) ? signed(leg.price) : "";
      legPrice.setAttribute("aria-label", "Price for " + leg.label);
      legPrice.addEventListener("change", function () {
        leg.price = num(legPrice.value);
        store();
        render();
      });

      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "link-button parlay-remove";
      remove.textContent = "✕";
      remove.title = "Take this leg off the slip";
      remove.setAttribute("aria-label", "Remove " + leg.label);
      remove.addEventListener("click", function () {
        state.legs.splice(i, 1);
        store();
        render();
      });

      li.appendChild(text);
      li.appendChild(legPrice);
      li.appendChild(remove);
      list.appendChild(li);
    });

    // Price: the computed one unless the user typed their own (always typed for a same-game parlay)
    if (document.activeElement !== price) price.value = state.typedPrice !== "" ? state.typedPrice : (sgp || comp === null ? "" : signed(comp));
    el("parlay-price-hint").textContent = sgp ? "(the book's price)"
      : state.typedPrice !== "" ? (comp !== null ? "(yours; legs give " + signed(comp) + ")" : "(yours)")
      : "(from the legs; type the book's if it differs)";
    el("parlay-payout").textContent = payoutText();
  }

  function setOpen(open) {
    body.hidden = !open;
    bar.setAttribute("aria-expanded", open ? "true" : "false");
    slip.classList.toggle("open", open);
  }
  bar.addEventListener("click", function () { setOpen(body.hidden); });

  // A leg from the bet form.  detail.error tells the form why it was refused.
  document.addEventListener("parlay:add", function (e) {
    var leg = e.detail.leg;
    if (state.legs.length >= MAX_LEGS) { e.detail.error = "A parlay can have at most " + MAX_LEGS + " legs."; return; }
    var dup = state.legs.some(function (l) { return l.game_id === leg.game_id && l.bet_type === leg.bet_type; });
    if (dup) { e.detail.error = "That game's " + (leg.bet_type === "moneyline" ? "moneyline" : leg.bet_type) + " is already on the parlay slip."; return; }
    state.legs.push(leg);
    store();
    if (!book.value) book.value = remembered("betBook");
    if (!stake.value) stake.value = remembered("parlayStake");
    show("");
    render();
  });

  price.addEventListener("input", function () { state.typedPrice = price.value.trim(); store(); render(); });
  stake.addEventListener("input", function () { el("parlay-payout").textContent = payoutText(); });
  el("parlay-clear").addEventListener("click", function () {
    state = { legs: [], typedPrice: "" };
    store();
    note.value = "";
    setOpen(false);
    render();
  });

  body.addEventListener("submit", function (e) {
    e.preventDefault();
    var p = parlayPrice(), amount = num(stake.value);
    if (state.legs.length < 2) return show("A parlay needs at least 2 legs.", true);
    var badLeg = state.legs.filter(function (l) { return !validPrice(l.price); })[0];
    if (badLeg) return show("Enter a price for " + badLeg.label + ", like -110.", true);
    if (p === null) return show(isSameGame() ? "Same-game parlay: type the price the book gave you." : "Price must be American odds, like +264.", true);
    if (!book.value.trim()) return show("Which book?", true);
    if (amount === null || amount <= 0) return show("Enter the stake in dollars.", true);

    show("Saving…");
    fetch("/api/parlays", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        legs: state.legs.map(function (l) {
          return { game_id: l.game_id, bet_type: l.bet_type, side: l.side, line: l.line, price: l.price };
        }),
        price: p, book: book.value.trim(), stake: amount.toFixed(2), note: note.value.trim()
      })
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (b) { return { ok: r.ok, body: b }; });
    }).then(function (res) {
      if (!res.ok) {
        var detail = res.body && res.body.detail;
        return show(typeof detail === "string" ? detail : "Couldn't save that parlay. Check the numbers.", true);
      }
      remember("betBook", book.value.trim());
      remember("parlayStake", amount.toFixed(2));
      state = { legs: [], typedPrice: "" };
      store();
      note.value = "";
      render();
      slip.hidden = false;                       // keep the confirmation on screen for a moment
      message.innerHTML = 'Parlay saved. <a href="/bets">My bets</a>';
      document.dispatchEvent(new CustomEvent("parlay:saved"));   // My bets reloads to show it
      setTimeout(function () { setOpen(false); render(); show(""); }, 2500);
    }).catch(function () { show("Couldn't reach the server.", true); });
  });

  // Another tab changed the slip: follow it
  window.addEventListener("storage", function (e) {
    if (e.key !== KEY) return;
    try { var s = JSON.parse(e.newValue || "null"); state = s && Array.isArray(s.legs) ? s : { legs: [], typedPrice: "" }; } catch (err) {}
    render();
  });

  if (state.legs.length) { book.value = remembered("betBook"); stake.value = remembered("parlayStake"); }
  render();
})();
