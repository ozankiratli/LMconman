// The website's theme: dark until the reader chooses another, which this browser
// remembers. Run in the head, before the page is drawn.
(function () {
  var KEY = "lmconman.site.theme";
  var root = document.documentElement;
  var stored = null;
  try { stored = localStorage.getItem(KEY); } catch (e) { /* a browser that keeps no storage starts dark */ }
  if (["dark", "light", "dark-hc", "light-hc"].indexOf(stored) >= 0) root.dataset.theme = stored;

  document.addEventListener("DOMContentLoaded", function () {
    var lightDark = document.getElementById("light-dark");
    var contrast = document.getElementById("contrast");

    function light() { return root.dataset.theme.indexOf("light") === 0; }
    function high() { return root.dataset.theme.slice(-3) === "-hc"; }

    function show() {
      var label = light() ? "Switch to the dark theme" : "Switch to the light theme";
      lightDark.setAttribute("aria-label", label);
      lightDark.title = label;
      contrast.setAttribute("aria-pressed", String(high()));
    }

    function choose(isLight, isHigh) {
      root.dataset.theme = (isLight ? "light" : "dark") + (isHigh ? "-hc" : "");
      try { localStorage.setItem(KEY, root.dataset.theme); } catch (e) { /* kept until the page is left */ }
      show();
    }

    lightDark.addEventListener("click", function () { choose(!light(), high()); });
    contrast.addEventListener("click", function () { choose(light(), !high()); });
    show();
    document.querySelector(".theme-buttons").hidden = false;
  });
})();
