// Tests of the light and dark button's theme, and the contrast button's, run
// with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { contrasted, flipped, isDark } from "../../lmconman/web/js/theme.js";

test("light and dark swap, and high contrast stays", () => {
  assert.deepEqual(["dark", "light", "dark-hc", "light-hc"].map((theme) => flipped(theme, false)),
    ["light", "dark", "light-hc", "dark-hc"]);
});

test("following the device, the button gives the theme the device is not showing", () => {
  assert.equal(flipped("device", true), "light");
  assert.equal(flipped("device", false), "dark");
  assert.deepEqual([isDark("device", true), isDark("device", false), isDark("light-hc", true)], [true, false, false]);
});

test("with the custom theme on, the button goes light, dark, custom and light again", () => {
  assert.deepEqual(["light", "dark", "custom"].map((theme) => flipped(theme, false, true)), ["dark", "custom", "light"]);
  assert.deepEqual(["light-hc", "dark-hc"].map((theme) => flipped(theme, false, true)), ["dark-hc", "custom"]);
  assert.deepEqual([flipped("device", true, true), flipped("device", false, true)], ["custom", "dark"]);
});

test("high contrast comes and goes, and light or dark stays", () => {
  assert.deepEqual(["dark", "light", "dark-hc", "light-hc"].map((theme) => contrasted(theme, true)),
    ["dark-hc", "light-hc", "dark", "light"]);
});

test("following the device, high contrast takes the theme the device is showing", () => {
  assert.equal(contrasted("device", true), "dark-hc");
  assert.equal(contrasted("device", false), "light-hc");
});
