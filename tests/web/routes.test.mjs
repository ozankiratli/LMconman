// Tests of the page's addresses, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { route } from "../../lmconman/web/js/routes.js";

test("each view is named after the #", () => {
  assert.equal(route("#/sign-in"), "sign-in");
  assert.equal(route("#/sign-up"), "sign-up");
  assert.equal(route("#sign-up"), "sign-up");
  assert.equal(route("#/sign-up?from=menu"), "sign-up");
  assert.equal(route("#/chat"), "chat");
});

test("no address, or one naming no view, is the chat", () => {
  assert.equal(route(""), "chat");
  assert.equal(route("#/"), "chat");
  assert.equal(route("#/somewhere"), "chat");
});
