// Tests of the password checklist, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { checklist, normalized, ruleLabels } from "../../lmconman/web/js/password.js";

const THRESHOLDS = { length: 16, uppercase: 2, lowercase: 2, digits: 2, symbols: 2 };

test("a password meeting every rule", () => {
  assert.deepEqual(checklist("Correct-Horse-42-Battery!", THRESHOLDS),
    { length: true, uppercase: true, lowercase: true, digits: true, symbols: true });
});

test("a short password misses what it lacks", () => {
  assert.deepEqual(checklist("short", THRESHOLDS),
    { length: false, uppercase: false, lowercase: true, digits: false, symbols: false });
});

test("whitespace at either end is not counted", () => {
  assert.equal(checklist("  Correct-Horse!\t", { ...THRESHOLDS, length: 14 }).length, true);
  assert.equal(checklist("  Correct-Horse!\t", { ...THRESHOLDS, length: 15 }).length, false);
});

test("digits are not symbols", () => {
  assert.equal(checklist("AAbb123456789012", THRESHOLDS).symbols, false);
});

test("a password is counted in NFC, so a letter typed in two parts counts once", () => {
  assert.equal(normalized("e\u0301"), "\u00e9");
  assert.equal([...normalized("e\u0301")].length, 1);
});

test("the labels say each threshold, in the singular for one", () => {
  const labels = ruleLabels({ ...THRESHOLDS, digits: 1 });
  assert.equal(labels.length, "At least 16 characters");
  assert.equal(labels.uppercase, "2 uppercase letters");
  assert.equal(labels.digits, "1 digit");
  assert.deepEqual(Object.keys(labels), ["length", "uppercase", "lowercase", "digits", "symbols"]);
});
