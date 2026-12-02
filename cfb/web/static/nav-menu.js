// Header hamburger menu (1024 px and narrower; CSS decides when the button shows).
// Opens/closes .site-menu, keeps aria-expanded in step, closes on Escape, an outside tap,
// or when the screen grows past the breakpoint.  Without this script the links stay visible.
(function () {
  const header = document.querySelector(".site-header");
  const button = header && header.querySelector(".menu-toggle");
  const menu = header && document.getElementById("site-menu");
  if (!button || !menu) return;

  header.classList.add("has-menu");
  button.hidden = false;

  function setOpen(open) {
    menu.classList.toggle("open", open);
    button.setAttribute("aria-expanded", open ? "true" : "false");
  }

  button.addEventListener("click", () => setOpen(!menu.classList.contains("open")));

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && menu.classList.contains("open")) {
      setOpen(false);
      button.focus();
    }
  });

  document.addEventListener("click", (e) => {
    if (menu.classList.contains("open") && !menu.contains(e.target) && !button.contains(e.target)) setOpen(false);
  });

  // Back/forward cache restores the page as it was left: start closed.
  window.addEventListener("pageshow", () => setOpen(false));
  window.matchMedia("(max-width: 1024px)").addEventListener("change", (e) => { if (!e.matches) setOpen(false); });
})();
