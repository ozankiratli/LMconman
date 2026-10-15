// Tests of the page's addresses, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { conversationOf, isTranscribe, route } from "../../lmconman/web/js/routes.js";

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

test("a conversation is opened by its number after #/chat/", () => {
  assert.equal(route("#/chat/12"), "chat");
  assert.equal(conversationOf("#/chat/12"), 12);
  assert.equal(conversationOf("#chat/3"), 3);
  for (const hash of ["", "#/chat", "#/chat/", "#/chat/x", "#/chat/1/2", "#/sign-in"]) {
    assert.equal(conversationOf(hash), null, hash);
  }
});

test("the Transcribe screen is #/transcribe, within the chat's view", () => {
  assert.equal(route("#/transcribe"), "chat");
  assert.deepEqual(["#/transcribe", "#transcribe"].map(isTranscribe), [true, true]);
  assert.deepEqual(["", "#/chat", "#/transcribe/1", "#/transcriber"].map(isTranscribe), [false, false, false, false]);
});
