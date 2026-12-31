// Applies the theme and the text size last chosen in this browser before the
// page is drawn, so that the page does not show others first. A classic script,
// run in the head; the modules apply the account's own theme once it is known,
// and the text size is the browser's alone.
(function () {
  try {
    var theme = localStorage.getItem("lmconman.theme");
    if (["device", "dark", "light", "dark-hc", "light-hc"].indexOf(theme) >= 0) {
      document.documentElement.dataset.theme = theme;
    }
    var custom = theme === "custom" && JSON.parse(localStorage.getItem("lmconman.customTheme"));
    if (custom) {
      document.documentElement.dataset.theme = custom.base;
      for (var property in custom.properties) document.documentElement.style.setProperty(property, custom.properties[property]);
    }
    var size = localStorage.getItem("lmconman.textSize");
    if (size) document.documentElement.dataset.size = size;
  } catch (e) {
    // A browser that keeps no storage follows the device, at medium.
  }
})();
