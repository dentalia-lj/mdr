/* Today's board: a tile with `data-list` opens its list under the board and
   closes the one that was open. The lists are on the page already, hidden; the
   server opens the one the address names (`/?open=filed`), so what this writes
   into the address is all that Back and a reload need. Delegated on document,
   because the Printed, not linked tile and list arrive after the page, and
   loaded from base.html's head: in the body, a page swapped back in by htmx
   would run it again, and two listeners open and close a list in one click. */
(function () {
  "use strict";

  function show(name) {
    document.querySelectorAll("[data-list]").forEach(function (tile) {
      tile.setAttribute("aria-expanded", String(tile.dataset.list === name));
    });
    document.querySelectorAll(".work").forEach(function (list) {
      list.hidden = list.id !== "today-" + name;
    });
    history.replaceState(history.state, "",
      location.pathname + (name ? "?open=" + encodeURIComponent(name) : ""));
  }

  document.addEventListener("click", function (evt) {
    var tile = evt.target.closest("[data-list]");
    if (tile) {
      var opening = tile.getAttribute("aria-expanded") !== "true";
      show(opening ? tile.dataset.list : null);
      var list = document.getElementById("today-" + tile.dataset.list);
      // Under a tall board the list can open below the window: bring it up.
      if (opening && list.getBoundingClientRect().top > window.innerHeight * 0.6) {
        list.scrollIntoView({ block: "start" });
      }
      return;
    }
    var close = evt.target.closest("[data-list-close]");
    if (close) {
      var name = close.closest(".work").id.slice("today-".length);
      show(null);
      document.getElementById("tile-" + name).focus();
    }
  });
})();
