// Tests of grouping conversations by day, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { byDay, dayLabel } from "../../lmconman/web/js/days.js";

const NOW = new Date(2026, 9, 14, 0, 30);

test("today, yesterday, and earlier days by their date", () => {
  assert.equal(dayLabel(new Date(2026, 9, 14, 0, 1), NOW, "en-US"), "Today");
  assert.equal(dayLabel(new Date(2026, 9, 13, 23, 59), NOW, "en-US"), "Yesterday");
  assert.equal(dayLabel(new Date(2026, 9, 12, 9, 0), NOW, "en-US"), "Mon, Oct 12");
  assert.equal(dayLabel(new Date(2025, 11, 31, 9, 0), NOW, "en-US"), "Wed, Dec 31, 2025");
  assert.equal(dayLabel(new Date(2026, 9, 15, 9, 0), NOW, "en-US"), "Today");
});

test("conversations fall into one group per day, in the order given", () => {
  const at = (day, hour) => ({ updated_at: new Date(2026, 9, day, hour).toISOString() });
  const groups = byDay([at(14, 0), at(13, 22), at(13, 1), at(10, 8)], NOW, "en-US");
  assert.deepEqual(groups.map((g) => [g.label, g.conversations.length]),
    [["Today", 1], ["Yesterday", 2], ["Sat, Oct 10", 1]]);
});
