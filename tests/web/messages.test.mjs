// Tests of what a refused import says, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { importRefusal, refusal } from "../../lmconman/web/js/messages.js";

test("a rule of the database an imported file broke is said as a file not LMconman's", () => {
  for (const key of ["import_invalid", "parent_invalid", "title_invalid", "error_invalid", "request_invalid"]) {
    assert.equal(importRefusal(key), "That file is not one LMconman exported as JSON, or it was changed after.", key);
  }
});

test("a refusal not of the file's own making keeps its words, and an image that is none has words of its own", () => {
  for (const key of ["unreachable", "unexpected", "session_invalid", "origin_refused", "file_too_large"]) {
    assert.equal(importRefusal(key), refusal(key), key);
  }
  assert.equal(importRefusal("file_type_invalid"), "An image in that file is not a PNG, JPEG or GIF image.");
});
