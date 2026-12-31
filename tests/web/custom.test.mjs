// Tests of a custom theme's colors, over the four themes as themes.css has
// them, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { MAIN, MORE, contrast, fit, fromHsl, isDarkColor, mix, moreColors, resolve, toHsl, typedColor, warnings } from "../../lmconman/web/js/custom.js";

const css = readFileSync(new URL("../../lmconman/web/themes.css", import.meta.url), "utf8");
const themes = Object.fromEntries(["dark", "light", "dark-hc", "light-hc"].map((name) => {
  const block = css.slice(css.indexOf("{", css.indexOf(`[data-theme="${name}"]`)));
  return [name, Object.fromEntries([...block.slice(0, block.indexOf("}")).matchAll(/--([a-z0-9-]+): (#[0-9a-fA-F]{6});/g)]
    .map(([, key, value]) => [key, value.toLowerCase()]))];
}));

test("every color of the themes can be changed, once", () => {
  const names = [...MAIN, ...MORE].map(([name]) => name);
  assert.equal(new Set(names).size, names.length);
  assert.equal(names.length, 30);
  for (const values of Object.values(themes)) assert.deepEqual([...names].sort(), Object.keys(values).sort());
  assert.equal(moreColors("dark").length, 22);
  assert.equal(moreColors("dark-hc").length, 18);
});

test("with nothing chosen a custom theme is the theme it began from, with nothing hard to read", () => {
  for (const [base, values] of Object.entries(themes)) {
    assert.deepEqual(resolve(base, values, {}), values);
    assert.deepEqual(warnings(values), {}, base);
  }
});

test("a chosen color is kept as chosen, and what does not follow it stays", () => {
  const colors = resolve("dark", themes.dark, { accent: "#101010" });
  assert.equal(colors.accent, "#101010");
  assert.equal(colors.focus, "#101010");
  const changed = Object.keys(colors).filter((name) => colors[name] !== themes.dark[name]);
  assert.deepEqual(changed.sort(), ["accent", "focus"]);
  assert.match(warnings(colors).accent, /^Hard to read on the page, the side list and fields, your messages\.$/);
});

test("a page of any color alone gives a theme with nothing hard to read", () => {
  const steps = ["00", "40", "80", "c0", "ff"];
  for (const [base, values] of Object.entries(themes)) {
    for (const r of steps) for (const g of steps) for (const b of steps) {
      const bg = `#${r}${g}${b}`;
      assert.deepEqual(warnings(resolve(base, values, { bg })), {}, `${base} ${bg}`);
    }
  }
});

test("text on a main button follows its color, unless it is chosen", () => {
  assert.equal(resolve("dark", themes.dark, { action: "#ffff00" })["on-action"], "#000000");
  assert.equal(resolve("dark", themes.dark, { action: "#000080" })["on-action"], "#ffffff");
  const chosen = resolve("dark", themes.dark, { action: "#000080", "on-action": "#000000" });
  assert.equal(chosen["on-action"], "#000000");
  assert.equal(warnings(chosen)["on-action"], "Hard to read on main buttons.");
});

test("a name the page does not know is passed over", () => {
  assert.deepEqual(resolve("dark", themes.dark, { nothing: "#123456" }), themes.dark);
});

test("hue, saturation and lightness, and back", () => {
  for (const [color, hsl] of [["#ff0000", [0, 100, 50]], ["#00ff00", [120, 100, 50]], ["#0000ff", [240, 100, 50]],
    ["#ffffff", [0, 0, 100]], ["#000000", [0, 0, 0]], ["#808000", [60, 100, 25]], ["#ff00ff", [300, 100, 50]]]) {
    assert.deepEqual(toHsl(color), hsl, color);
    assert.equal(fromHsl(hsl), color);
  }
  for (const color of Object.values(themes.light)) {
    const back = fromHsl(toHsl(color));
    for (const at of [1, 3, 5]) assert.ok(Math.abs(parseInt(back.slice(at, at + 2), 16) - parseInt(color.slice(at, at + 2), 16)) <= 4, `${color} ${back}`);
  }
});

test("a color typed or pasted", () => {
  assert.deepEqual(["#1A2b3C", "1a2b3c", " #abc ", "f0f"].map(typedColor), ["#1a2b3c", "#1a2b3c", "#aabbcc", "#ff00ff"]);
  assert.deepEqual(["", "#", "#12", "#1234", "red", "#12345g", "#1234567"].map(typedColor), Array(7).fill(null));
});

test("contrast, mixing, and fitting a color", () => {
  assert.equal(Math.round(contrast("#ffffff", "#000000")), 21);
  assert.equal(mix("#000000", "#ffffff", 0.5), "#808080");
  assert.deepEqual([isDarkColor("#252a34"), isDarkColor("#f4f6fa")], [true, false]);
  assert.equal(fit("#eaeaea", ["#252a34"], 4.5), "#eaeaea");
  assert.ok(contrast(fit("#252a34", ["#252a34"], 4.5), "#252a34") >= 4.5);
});
