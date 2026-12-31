// Profile settings' Appearance tab: the text size, applied to the whole page as
// it is pressed and kept in this browser; and the custom theme, kept with the
// account, whose colors are picked in a dialog and shown by the page meanwhile.

import { api } from "../api.js";
import { MAIN, fromHsl, isDarkColor, moreColors, resolve, toHsl, typedColor, warnings } from "../custom.js";
import { h, icon, replace } from "../dom.js";
import { refusal } from "../messages.js";
import { SIZES, applyTextSize, applyTheme, flipped, textSize, themeColors } from "../theme.js";
import { bandSlot, dialog, section, switchField } from "../ui.js";

function sizes() {
  const buttons = SIZES.map((size) => h("button", {
    type: "button", class: "button", "data-text-size": size,
    onclick: () => { applyTextSize(size); mark(); },
  }, `${size[0].toUpperCase()}${size.slice(1)}`));
  function mark() {
    for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.textSize === textSize()));
  }
  mark();
  return section("Text size",
    h("p", { class: "hint" }, "Kept in this browser. Your other devices keep their own."),
    h("div", { class: "text-sizes", role: "group", "aria-label": "Text size" }, ...buttons));
}

// The theme the page shows by THEME, one of the four, following the device
// where THEME does.
function shown(theme) {
  if (theme !== "device") return theme;
  return flipped(theme, window.matchMedia("(prefers-color-scheme: dark)").matches) === "light" ? "dark" : "light";
}

// Asks for a color in a dialog titled TITLE that grows out of SWATCH, starting
// from BEFORE: its hue, saturation and lightness, each a slider over the colors
// it gives, and its code, to type or paste. ON_PICK is given each color as it is
// moved to, and gives the line the dialog then shows, if any. Resolves to the
// color, or null when the dialog is cancelled, closed or pressed outside of.
function askColor(title, swatch, before, onPick) {
  let hsl = toHsl(before);
  let current = before;
  let save = null;
  const sliders = [["Hue", 359], ["Saturation", 100], ["Lightness", 100]].map(([part, max]) => h("input", {
    type: "range", class: "slider", min: "0", max: String(max), "data-part": part,
    oninput: () => {
      hsl = sliders.map((slider) => Number(slider.value));
      pick(fromHsl(hsl));
      code.value = current;
    },
  }));
  const code = h("input", {
    type: "text", class: "input", spellcheck: "false", autocapitalize: "none", autocomplete: "off", maxlength: "9", value: before,
    oninput: () => {
      const color = typedColor(code.value);
      if (!color || color === current) return;
      hsl = toHsl(color);
      pick(color);
    },
    onchange: () => { code.value = current; },
    onkeydown: (event) => { if (event.key === "Enter" && typedColor(code.value)) save.click(); },
  });
  const sample = h("div", { class: "color-sample", "aria-hidden": "true" }, h("span", {}, "Before"), h("span", {}, "Now"));
  const warning = h("p", { class: "swatch-warning", role: "status" });
  function pick(color) {
    current = color;
    show(onPick(color));
  }
  function show(line) {
    const [hue, saturation, lightness] = hsl;
    const over = [
      [0, 60, 120, 180, 240, 300, 359].map((each) => fromHsl([each, 100, 50])),
      [0, 100].map((each) => fromHsl([hue, each, lightness])),
      [0, 50, 100].map((each) => fromHsl([hue, saturation, each])),
    ];
    sliders.forEach((slider, index) => {
      slider.value = String(hsl[index]);
      slider.style.setProperty("--track", `linear-gradient(to right, ${over[index].join(", ")})`);
    });
    [before, current].forEach((color, index) => {
      sample.children[index].style.setProperty("--swatch", color);
      sample.children[index].style.setProperty("--on-swatch", isDarkColor(color) ? "#ffffff" : "#000000");
    });
    replace(warning, line ? [icon("alert-triangle"), h("span", {}, line)] : null);
  }
  show(null);
  return dialog({
    title, icon: "settings", focus: sliders[0], light: true, from: swatch,
    content: h("div", { class: "color-picker" }, sample,
      ...sliders.map((slider) => h("label", { class: "slider-row" }, h("span", {}, slider.dataset.part), slider)),
      h("label", { class: "slider-row" }, h("span", {}, "Code"), code), warning),
    actions: [{ label: "Save", kind: "main", press: () => current, bind: (button) => { save = button; } }],
  });
}

// The custom theme: its switch, and while it is on, its colors, each with what
// is hard to read in it and a Reset once it is changed, and Reset all colors,
// which can be undone until another color is changed. That button's own colors
// are fixed in app.css. APP holds the account; ON_CHANGE is given it as the
// backend gives it after a change.
function customTheme(app, onChange) {
  const band = bandSlot();
  const own = { base: app.me.custom_theme?.base || "dark", colors: { ...app.me.custom_theme?.colors } };
  const toggle = switchField("Use a custom theme",
    Boolean(app.me.custom_theme_on),
    "The light and dark button then has your theme too. It starts as a copy of the theme you are using, and is kept with your account.");
  const body = h("div", { class: "custom-theme" });
  let saving = false;
  let unsaved = false;
  let undone = null;
  let update = () => {};

  // Stores the theme as it is now, and again when it was changed meanwhile.
  // Resolves to whether it was stored.
  async function save() {
    unsaved = true;
    if (saving) return true;
    saving = true;
    band.clear();
    try {
      while (unsaved) {
        unsaved = false;
        const me = await api("PUT", "me/custom-theme", { on: toggle.input.checked, base: own.base, colors: own.colors });
        if (!unsaved) onChange(me);
      }
      return true;
    } catch (error) {
      band.show(refusal(error.key));
      return false;
    } finally {
      saving = false;
    }
  }

  function change(edit, store) {
    edit();
    applyTheme("custom", own);
    update();
    if (store) save();
  }

  function draw() {
    if (!toggle.input.checked) {
      replace(body);
      return;
    }
    const values = themeColors(own.base);
    const more = moreColors(own.base);
    // Asks for the color NAME, shown on the page while the dialog is open, and
    // stores it, or goes back to the colors there were.
    async function ask(name, label, swatch) {
      const before = own.colors;
      const from = resolve(own.base, values, before)[name];
      const color = await askColor(label, swatch, from, (picked) => {
        change(() => { own.colors = { ...before, [name]: picked }; }, false);
        return warnings(resolve(own.base, values, own.colors))[name];
      });
      const picked = color !== null && color !== from;
      change(() => {
        own.colors = picked ? { ...before, [name]: color } : before;
        if (picked) undone = null;
      }, picked);
    }
    const row = ([name, label]) => {
      const swatch = h("button", {
        type: "button", class: "swatch", "aria-label": `Change ${label}`, "aria-haspopup": "dialog", "data-color": name,
        onclick: () => ask(name, label, swatch),
      });
      const code = h("span", { class: "swatch-code" });
      const warning = h("span", { class: "swatch-warning" });
      const reset = h("button", {
        type: "button", class: "button button-small", "aria-label": `Reset ${label}`,
        onclick: () => { change(() => { delete own.colors[name]; }, true); swatch.focus(); },
      }, "Reset");
      return {
        name,
        el: h("li", { class: "swatch-row" }, reset, swatch,
          h("span", { class: "swatch-about" }, h("span", {}, label), code, warning)),
        set(color, line) {
          swatch.style.setProperty("--swatch", color);
          code.textContent = color;
          replace(warning, line ? [icon("alert-triangle"), h("span", {}, line)] : null);
          reset.hidden = !(name in own.colors);
        },
      };
    };
    const rows = [...MAIN, ...more].map(row);
    const count = h("span", { class: "quiet" });
    const all = h("button", {
      type: "button", class: "button-fixed",
      onclick: () => change(() => {
        [own.colors, undone] = undone ? [undone, null] : [{}, own.colors];
      }, true),
    });
    update = () => {
      const colors = resolve(own.base, values, own.colors);
      const lines = warnings(colors);
      for (const each of rows) each.set(colors[each.name], lines[each.name]);
      const hidden = more.filter(([name]) => lines[name]).length;
      count.textContent = hidden ? ` (${hidden} hard to read or see)` : "";
      all.textContent = undone ? "Undo the reset" : "Reset all colors";
      all.hidden = !undone && Object.keys(own.colors).length === 0;
    };
    update();
    const list = (some) => h("ul", { class: "swatches" }, ...some.map((each) => each.el));
    replace(body,
      h("p", { class: "hint" }, "The colors you leave follow the ones you change, and are kept readable."),
      all, list(rows.slice(0, MAIN.length)),
      h("details", { class: "more-colors" }, h("summary", {}, "More colors", count), list(rows.slice(MAIN.length))));
  }

  toggle.input.addEventListener("change", async () => {
    const on = toggle.input.checked;
    undone = null;
    if (on && Object.keys(own.colors).length === 0) own.base = shown(app.me.theme);
    draw();
    if (!await save()) {
      toggle.input.checked = !on;
      draw();
    }
  });
  draw();
  return section("Custom theme", toggle.el, band.el, body);
}

export function appearanceTab(app, onChange) {
  return h("div", { class: "settings-stack" }, sizes(), customTheme(app, onChange));
}
