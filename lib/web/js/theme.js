// The theme: the account's choice, which the page follows and the browser
// keeps for the next visit's sign-in page. And the text size: this browser's
// choice, whoever is signed in.

import { isDarkColor, resolve } from "./custom.js";

export const THEMES = ["device", "dark", "light", "dark-hc", "light-hc"];
export const SIZES = ["small", "medium", "large", "huge"];
const KEY = "lmconman.theme";
const CUSTOM_KEY = "lmconman.customTheme";
const SIZE_KEY = "lmconman.textSize";

// Whether THEME shows dark; DEVICE_DARK, whether the device asks for dark.
export function isDark(theme, deviceDark) {
  return theme === "device" ? deviceDark : theme.startsWith("dark");
}

// The theme the light and dark button makes of THEME: light for dark and dark
// for light, high contrast kept; following the device, the one it is not
// showing. With CUSTOM_ON, one's custom theme comes after dark, and light after
// it.
export function flipped(theme, deviceDark, customOn = false) {
  if (theme === "custom") return "light";
  if (customOn && isDark(theme, deviceDark)) return "custom";
  return `${isDark(theme, deviceDark) ? "light" : "dark"}${theme.endsWith("-hc") ? "-hc" : ""}`;
}

// The theme the contrast button makes of THEME: high contrast taken away, or
// added, light or dark kept; following the device, the one it is showing,
// with high contrast.
export function contrasted(theme, deviceDark) {
  if (theme.endsWith("-hc")) return theme.slice(0, -"-hc".length);
  return `${isDark(theme, deviceDark) ? "dark" : "light"}-hc`;
}

// The colors of the theme NAME, one of the four, as themes.css has them.
export function themeColors(name) {
  const colors = {};
  for (const sheet of document.styleSheets) {
    for (const rule of sheet.cssRules) {
      if (!rule.selectorText?.split(", ").includes(`:root[data-theme="${name}"]`)) continue;
      for (const property of rule.style) {
        const value = rule.style.getPropertyValue(property).trim().toLowerCase();
        if (property.startsWith("--") && /^#[0-9a-f]{6}$/.test(value)) colors[property.slice(2)] = value;
      }
    }
  }
  return colors;
}

// Shows THEME, or for "custom" the theme begun from CUSTOM's base with its
// colors, set on the page's root over the base's. theme-early.js sets the same
// from what is kept here.
export function applyTheme(theme, custom = null) {
  const root = document.documentElement;
  const own = theme === "custom" && custom;
  const chosen = own ? "custom" : THEMES.includes(theme) ? theme : "device";
  const properties = {};
  if (own) {
    const colors = resolve(custom.base, themeColors(custom.base), custom.colors);
    for (const [name, value] of Object.entries(colors)) properties[`--${name}`] = value;
    properties["color-scheme"] = isDarkColor(colors.bg) ? "dark" : "light";
  }
  root.dataset.theme = own ? custom.base : chosen;
  for (const property of [...root.style]) if (!(property in properties)) root.style.removeProperty(property);
  for (const [property, value] of Object.entries(properties)) root.style.setProperty(property, value);
  try {
    localStorage.setItem(KEY, chosen);
    if (own) localStorage.setItem(CUSTOM_KEY, JSON.stringify({ base: custom.base, properties }));
    else localStorage.removeItem(CUSTOM_KEY);
  } catch {
    // A browser that keeps no storage applies the theme for this page alone.
  }
}

// The text size the page shows.
export function textSize() {
  const size = document.documentElement.dataset.size;
  return SIZES.includes(size) ? size : "medium";
}

export function applyTextSize(size) {
  document.documentElement.dataset.size = size;
  try {
    localStorage.setItem(SIZE_KEY, size);
  } catch {
    // A browser that keeps no storage applies the size for this page alone.
  }
}
