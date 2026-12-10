/* Shortcuts from the Review panel's suggestion box onto forms the panel
   already has (docs/decisions.md, 2026-12-09). They only fill
   and reveal: nothing here submits, the person still presses Reject, Approve
   or "Check what changes". Delegated on document because htmx swaps the panel
   and the box in after load. Each handler stays inside the clicked button's
   own `.review-panel`. The note and the reason must match
   `_suggest_box.html` and `REJECT_REASONS` in web/app.py (tests/test_web_suggest.py
   reads this file to keep them in step). */
(function () {
  "use strict";
  var REJECT_REASON = "Not one of our items";
  var REJECT_NOTE = "Reading the document found nothing in our catalogue.";

  function panelOf(el) { return el.closest(".review-panel"); }

  function reject(panel) {
    var form = panel.querySelector(".reject-form");
    if (!form) { return; }
    form.hidden = false;
    var radios = form.querySelectorAll("input[type=radio][name=reason]");
    for (var i = 0; i < radios.length; i++) {
      if (radios[i].value === REJECT_REASON) { radios[i].checked = true; }
    }
    var note = form.querySelector("[name=reason_note]");
    if (note && !note.value.trim()) { note.value = REJECT_NOTE; }
    var submit = form.querySelector("button[type=submit]");
    if (submit) { submit.focus(); }
  }

  function hasOption(select, name) {
    for (var i = 0; i < select.options.length; i++) {
      if (select.options[i].value === name) { return true; }
    }
    return false;
  }

  function manufacturer(panel, name) {
    var select = panel.querySelector("select[data-mfr-picker]");
    if (!select) { return; }
    // base.html's type-to-filter box (inserted right before the select)
    // removes the options that do not match. When it has removed this one,
    // clear the box through its own input handler, which puts every option
    // back; setting the value of a missing option would select nothing.
    var box = select.previousElementSibling;
    if (!hasOption(select, name) && box && box.classList.contains("select-filter")) {
      var filter = box.querySelector("input[type=search]");
      if (filter) {
        filter.value = "";
        filter.dispatchEvent(new Event("input", { bubbles: true }));
      }
    }
    if (!hasOption(select, name)) { return; }
    select.value = name;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function retype(panel) {
    var form = panel.querySelector(".retype-form");
    if (!form) { return; }
    form.hidden = false;
    var scope = form.querySelector("select[name=coverage_scope]");
    if (scope) { scope.value = "group"; }
    var submit = form.querySelector("button[type=submit]");
    if (submit) { submit.focus(); }
  }

  document.addEventListener("click", function (evt) {
    var target = evt.target;
    if (!target || !target.closest) { return; }
    var button = target.closest("[data-suggest-reject], [data-suggest-mfr], [data-suggest-retype]");
    if (!button) { return; }
    var panel = panelOf(button);
    if (!panel) { return; }
    if (button.hasAttribute("data-suggest-reject")) {
      reject(panel);
    } else if (button.hasAttribute("data-suggest-mfr")) {
      manufacturer(panel, button.getAttribute("data-suggest-mfr"));
    } else {
      retype(panel);
    }
  });
})();
