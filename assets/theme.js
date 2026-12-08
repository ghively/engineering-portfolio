// Theme: follows the system unless the visitor picks light or dark.
// Runs in <head> so the saved choice applies before the page paints.
(function () {
  var KEY = "theme";
  var ORDER = ["auto", "light", "dark"];
  var root = document.documentElement;

  function saved() {
    try { return localStorage.getItem(KEY) || "auto"; } catch (e) { return "auto"; }
  }
  function apply(choice) {
    if (choice === "auto") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", choice);
  }
  var current = saved();
  apply(current);

  document.addEventListener("DOMContentLoaded", function () {
    var button = document.getElementById("theme-toggle");
    if (!button) return;
    function label(choice) {
      button.textContent = "Theme: " + choice;
      button.setAttribute("aria-label", "Color theme: " + choice + ". Press to change.");
    }
    label(current);
    button.hidden = false;
    button.addEventListener("click", function () {
      current = ORDER[(ORDER.indexOf(current) + 1) % ORDER.length];
      try { localStorage.setItem(KEY, current); } catch (e) {}
      apply(current);
      label(current);
    });
  });
})();
