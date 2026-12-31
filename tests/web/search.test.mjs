// Tests of finding text and of pairing messages, run with Node's own test
// runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { exchanges, excerpt, matches } from "../../lmconman/web/js/search.js";

test("a text matches when it holds every word, in any order and case", () => {
  assert.equal(matches("The old Harbor at noon", "harbor OLD"), true);
  assert.equal(matches("The old Harbor at noon", "harbor night"), false);
  assert.equal(matches("anything", "  "), true);
  assert.equal(matches("a (b) c", "(b)"), true);
});

test("an excerpt is one line, from the start when nothing is searched for", () => {
  assert.deepEqual(excerpt("one\n two\t three", ""), ["one two three", "", ""]);
  assert.deepEqual(excerpt("abcdefgh", "", 4), ["abcd...", "", ""]);
  assert.deepEqual(excerpt("abc", "z"), ["abc", "", ""]);
});

test("an excerpt shows the first word found, in the text's own case", () => {
  assert.deepEqual(excerpt("The old Harbor", "harbor"), ["The old ", "Harbor", ""]);
  const [before, hit, after] = excerpt(`${"x ".repeat(200)}Lighthouse ${"y ".repeat(200)}`, "lighthouse", 60);
  assert.equal(hit, "Lighthouse");
  assert.ok(before.startsWith("...x"), before);
  assert.ok(after.endsWith("..."), after);
  assert.ok((before + hit + after).length <= 66);
});

test("an excerpt starts at a word", () => {
  assert.equal(excerpt(`${"sparrow ".repeat(30)}kestrel`, "kestrel", 60)[0], "...sparrow sparrow ");
  assert.equal(excerpt(`${"s".repeat(300)}kestrel`, "kestrel", 60)[0], `...${"s".repeat(20)}`);
});

test("messages are paired, each question with its reply, and the last may have none", () => {
  const path = [[1, "user"], [2, "assistant"], [5, "user"], [6, "assistant"], [7, "user"]]
    .map(([message_id, role]) => ({ message_id, role }));
  assert.deepEqual(exchanges(path).map(({ ids, reply }) => [ids, reply?.message_id]), [[[1, 2], 2], [[5, 6], 6], [[7], undefined]]);
  assert.deepEqual(exchanges([]), []);
});
