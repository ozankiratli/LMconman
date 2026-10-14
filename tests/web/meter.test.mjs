// Tests of the context meter's words, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { compact, meterParts } from "../../lmconman/web/js/meter.js";

test("a number of tokens in a few characters", () => {
  assert.deepEqual([0, 950, 1000, 1234, 8192, 10500, 131072, 1500000].map(compact),
    ["0", "950", "1k", "1.2k", "8.2k", "11k", "131k", "1.5M"]);
});

test("an exact count against the window", () => {
  assert.deepEqual(meterParts({ tokens: 1234, exact: true, window: 8192, window_assumed: false, images_left_out: 0 }), {
    text: "1.2k / 8.2k", fraction: 1234 / 8192, level: "ok", title: "1,234 of 8,192 tokens",
  });
});

test("an estimate is marked, and so are an assumed window and images left out", () => {
  const parts = meterParts({ tokens: 3900, exact: false, window: 4096, window_assumed: true, images_left_out: 2 });
  assert.equal(parts.text, "~3.9k / 4.1k");
  assert.equal(parts.level, "high");
  assert.equal(parts.title,
    "3,900 of 4,096 tokens; estimated; the window is assumed, since the server does not say it; 2 images not counted");
});

test("past the window the bar is full, and without one there is no bar", () => {
  assert.deepEqual([meterParts({ tokens: 5000, exact: true, window: 4096 }).fraction,
    meterParts({ tokens: 5000, exact: true, window: 4096 }).level], [1, "over"]);
  const unknown = meterParts({ tokens: 20, exact: false, window: null, images_left_out: 1 });
  assert.deepEqual([unknown.text, unknown.fraction, unknown.level], ["~20", 0, "unknown"]);
  assert.equal(unknown.title, "20 tokens; the model's window is not known; estimated; 1 image not counted");
});
