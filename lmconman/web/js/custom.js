// A custom theme's colors: the ones chosen, and the others, which start as
// those of the theme it began from, BASE, and follow the chosen. Colors are
// #rrggbb, by the names of themes.css's properties without their dashes in
// front.

// The colors, each [name, label], the main ones and the others.
export const MAIN = [
  ["bg", "Page"], ["surface", "Side list and fields"], ["surface2", "Your messages"], ["text", "Text"],
  ["muted", "Quiet text"], ["accent", "Accent and links"], ["action", "Main buttons"], ["model-label", "Model names"],
];
export const MORE = [
  ["on-action", "Text on main buttons"], ["border", "Lines"], ["border-strong", "Field borders"],
  ["hover-border", "Borders under the pointer"], ["focus", "Keyboard focus"],
  ["error", "Errors and delete buttons"], ["on-error", "Text on errors"], ["warning", "Warnings"],
  ["reasoning", "Reasoning"], ["meter", "Context meter"],
  ["fill-hi", "Buttons and cards, top"], ["fill-lo", "Buttons and cards, bottom"],
  ["shadow-light", "Their light edge"], ["shadow-dark", "Their dark edge"],
  ["disabled-fill", "Unavailable buttons"], ["disabled-text", "Text on unavailable buttons"],
  ["disabled-border", "Border of unavailable buttons"], ["disabled-danger-fill", "Unavailable delete buttons"],
  ["disabled-danger-text", "Text on unavailable delete buttons"],
  ["brand-lm", "Logo, LM"], ["brand-con", "Logo, con"], ["brand-man", "Logo, man"],
];
// The depth of buttons and cards, which the flat, high contrast themes lack.
const DEPTH = ["fill-hi", "fill-lo", "shadow-light", "shadow-dark"];

const GROUNDS = ["bg", "surface", "surface2"];

export function isFlat(base) {
  return base.endsWith("-hc");
}

// The others a custom theme begun from BASE has.
export function moreColors(base) {
  return isFlat(base) ? MORE.filter(([name]) => !DEPTH.includes(name)) : MORE;
}

// Colors -------------------------------------------------------------------------

function parts(hex) {
  return [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255);
}

function hexOf(rgb) {
  return `#${rgb.map((part) => Math.round(Math.min(1, Math.max(0, part)) * 255).toString(16).padStart(2, "0")).join("")}`;
}

// A color's relative luminance, and two colors' contrast ratio, by WCAG 2.
function luminance(hex) {
  const [r, g, b] = parts(hex).map((part) => (part <= 0.03928 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(one, other) {
  const [high, low] = [luminance(one), luminance(other)].sort((a, b) => b - a);
  return (high + 0.05) / (low + 0.05);
}

// Whether white is easier to read on COLOR than black.
export function isDarkColor(color) {
  return contrast(color, "#ffffff") >= contrast(color, "#000000");
}

// COLOR moved toward TOWARD by SHARE of the way.
export function mix(color, toward, share) {
  const to = parts(toward);
  return hexOf(parts(color).map((part, index) => part + (to[index] - part) * share));
}

// COLOR as [hue, saturation, lightness], a whole number of degrees and two of
// percents; and the color of three such.
export function toHsl(color) {
  const [r, g, b] = parts(color);
  const high = Math.max(r, g, b);
  const low = Math.min(r, g, b);
  const spread = high - low;
  const light = (high + low) / 2;
  let hue = 0;
  if (spread) {
    if (high === r) hue = ((g - b) / spread + 6) % 6;
    else hue = high === g ? (b - r) / spread + 2 : (r - g) / spread + 4;
  }
  const saturation = spread ? spread / (1 - Math.abs(2 * light - 1)) : 0;
  return [Math.round(hue * 60) % 360, Math.round(saturation * 100), Math.round(light * 100)];
}

export function fromHsl([hue, saturation, lightness]) {
  const light = lightness / 100;
  const reach = (saturation / 100) * Math.min(light, 1 - light);
  return hexOf([0, 8, 4].map((offset) => {
    const at = (offset + hue / 30) % 12;
    return light - reach * Math.max(-1, Math.min(at - 3, 9 - at, 1));
  }));
}

// What TEXT, typed or pasted, gives as #rrggbb, with or without its #, in three
// digits or six; null when it is no color.
export function typedColor(text) {
  const digits = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/.exec(text.trim().toLowerCase())?.[1];
  if (!digits) return null;
  return `#${digits.length === 3 ? [...digits].map((digit) => digit + digit).join("") : digits}`;
}

function worst(color, grounds) {
  return Math.min(...grounds.map((ground) => contrast(color, ground)));
}

// COLOR while its contrast with every one of GROUNDS is at least TARGET;
// otherwise the nearest lighter or darker that has it, moving toward white or
// black; and where neither gets there, the better of the two.
export function fit(color, grounds, target) {
  if (worst(color, grounds) >= target) return color;
  for (let step = 1; step <= 100; step += 1) {
    const found = ["#ffffff", "#000000"].map((pole) => mix(color, pole, step / 100))
      .find((moved) => worst(moved, grounds) >= target);
    if (found) return found;
  }
  return worst("#ffffff", grounds) >= worst("#000000", grounds) ? "#ffffff" : "#000000";
}

// A theme ---------------------------------------------------------------------------

// Every color of the theme begun from BASE, whose own colors are VALUES, with
// the colors CHOSEN. One not chosen is BASE's own while none it follows has
// changed.
export function resolve(base, values, chosen) {
  const flat = isFlat(base);
  const [reading, seeing] = flat ? [7, 4.5] : [4.5, 3];
  const color = { ...values };
  const changed = new Set();
  for (const name of Object.keys(values)) {
    if (chosen[name]) {
      color[name] = chosen[name];
      changed.add(name);
    }
  }
  const follow = (name, sources, make) => {
    if (chosen[name] || !sources.some((source) => changed.has(source))) return;
    color[name] = make();
    changed.add(name);
  };
  const dark = isDarkColor(color.bg);
  const ink = dark ? "#ffffff" : "#000000";
  // Where the panels move from the page: toward the text's side, or away from it
  // on a page of middling lightness, which has little contrast to spare.
  const lift = contrast(color.bg, ink) >= 7 ? ink : dark ? "#000000" : "#ffffff";
  const grounds = () => GROUNDS.map((name) => color[name]);

  follow("surface", ["bg"], () => mix(color.bg, dark ? lift : "#ffffff", dark ? 0.04 : 0.9));
  follow("surface2", ["bg"], () => mix(color.bg, lift, dark ? 0.075 : 0.06));
  follow("fill-hi", ["bg", "surface"], () => (flat ? color.surface : mix(color.bg, dark ? lift : "#ffffff", dark ? 0.025 : 0.7)));
  follow("fill-lo", ["bg", "surface"], () => (flat ? color.surface : mix(color.bg, dark ? "#000000" : lift, dark ? 0.12 : 0.06)));
  follow("text", GROUNDS, () => fit(values.text, grounds(), reading));
  for (const name of ["muted", "accent", "model-label", "warning", "reasoning", "meter", "brand-lm", "brand-con"]) {
    follow(name, GROUNDS, () => fit(values[name], grounds(), reading));
  }
  for (const name of ["action", "hover-border"]) follow(name, GROUNDS, () => fit(values[name], grounds(), seeing));
  follow("border-strong", GROUNDS, () => fit(mix(color.bg, ink, 0.4), grounds(), seeing));
  follow("border", ["bg", "border-strong"], () => (flat ? color["border-strong"] : mix(color.bg, ink, 0.17)));
  follow("shadow-light", ["bg", "border-strong"], () => (flat ? color["border-strong"] : mix(color.bg, "#ffffff", dark ? 0.13 : 0.9)));
  follow("shadow-dark", ["bg", "border-strong"], () => (flat ? color["border-strong"] : mix(color.bg, "#000000", dark ? 0.9 : 0.25)));
  follow("on-action", ["action"], () => (isDarkColor(color.action) ? "#ffffff" : "#000000"));
  follow("on-error", ["error"], () => (isDarkColor(color.error) ? "#ffffff" : "#000000"));
  follow("focus", ["accent"], () => color.accent);
  follow("brand-man", ["text"], () => color.text);
  follow("disabled-fill", ["surface2"], () => color.surface2);
  follow("disabled-text", ["muted", "disabled-fill"], () => fit(color.muted, [color["disabled-fill"]], reading));
  follow("disabled-border", ["border"], () => color.border);
  follow("disabled-danger-fill", ["surface2"], () => (flat ? mix(color.surface2, ink, 0.2) : color["disabled-fill"]));
  follow("disabled-danger-text", ["text", "disabled-text", "disabled-danger-fill"],
    () => fit(flat ? color.text : color["disabled-text"], [color["disabled-danger-fill"]], reading));
  return color;
}

// What each color is shown on, and the contrast it needs there: 4.5 to be read,
// 3 to be seen.
const PLACES = { bg: "the page", surface: "the side list and fields", surface2: "your messages", action: "main buttons", error: "errors" };
const READ = {
  text: [...GROUNDS, "fill-hi", "fill-lo"], muted: GROUNDS, accent: GROUNDS, "model-label": ["bg"], warning: GROUNDS,
  reasoning: ["bg"], "on-action": ["action"], "on-error": ["error"],
  "disabled-text": ["disabled-fill"], "disabled-danger-text": ["disabled-danger-fill"],
};
const SEE = {
  action: GROUNDS, "border-strong": GROUNDS, "hover-border": GROUNDS, focus: GROUNDS, meter: GROUNDS,
  "brand-lm": ["bg", "surface"], "brand-con": ["bg", "surface"], "brand-man": ["bg", "surface"],
};

// What is hard to read or to see among COLORS, a line by each color's name.
export function warnings(colors) {
  const lines = {};
  for (const [table, target, verb] of [[READ, 4.5, "read"], [SEE, 3, "see"]]) {
    for (const [name, grounds] of Object.entries(table)) {
      const hard = grounds.filter((ground) => contrast(colors[name], colors[ground]) < target)
        .map((ground) => PLACES[ground] || (ground.startsWith("fill") ? "buttons and cards" : "them"));
      if (hard.length) lines[name] = `Hard to ${verb} on ${[...new Set(hard)].join(", ")}.`;
    }
  }
  return lines;
}
