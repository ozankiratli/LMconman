// The theme: the account's choice, which the page follows and the browser
// keeps for the next visit's sign-in page.

export const THEMES = ["device", "dark", "light", "dark-hc", "light-hc"];
const KEY = "lmconman.theme";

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
