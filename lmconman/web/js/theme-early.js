// Applies the theme last chosen in this browser before the page is drawn, so
// that the page does not show another theme first. A classic script, run in
// the head; the modules apply the account's own choice once it is known.
(function () {
  try {
    var theme = localStorage.getItem("lmconman.theme");
    if (["device", "dark", "light", "dark-hc", "light-hc"].indexOf(theme) >= 0) {
      document.documentElement.dataset.theme = theme;
    }
  } catch (e) {
    // A browser that keeps no storage follows the device.
  }
})();
