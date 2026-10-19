// The theme: the account's choice, which the page follows and the browser
// keeps for the next visit's sign-in page.

export const THEMES = ["device", "dark", "light", "dark-hc", "light-hc"];
const KEY = "lmconman.theme";

// Whether THEME shows dark; DEVICE_DARK, whether the device asks for dark.
export function isDark(theme, deviceDark) {
  return theme === "device" ? deviceDark : theme.startsWith("dark");
}

// The theme the light and dark button makes of THEME: light for dark and dark
// for light, high contrast kept; following the device, the one it is not
// showing.
export function flipped(theme, deviceDark) {
  return `${isDark(theme, deviceDark) ? "light" : "dark"}${theme.endsWith("-hc") ? "-hc" : ""}`;
}

// The theme the contrast button makes of THEME: high contrast taken away, or
// added, light or dark kept; following the device, the one it is showing,
// with high contrast.
export function contrasted(theme, deviceDark) {
  if (theme.endsWith("-hc")) return theme.slice(0, -"-hc".length);
  return `${isDark(theme, deviceDark) ? "dark" : "light"}-hc`;
}

export function applyTheme(theme) {
  const chosen = THEMES.includes(theme) ? theme : "device";
  document.documentElement.dataset.theme = chosen;
  try {
    localStorage.setItem(KEY, chosen);
  } catch {
    // A browser that keeps no storage applies the theme for this page alone.
  }
  return chosen;
}
