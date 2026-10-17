// Tests of how the profile and the admin's screens put things in words, run
// with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  accountStatus, capability, checkError, checkResult, connectionLabel, connectionProtocol, modelSettings, outcome,
  reported, waysIn, windowHint,
} from "../../lmconman/web/js/describe.js";

test("a connection's protocol, as set, as detected, or not yet", () => {
  assert.equal(connectionProtocol({ protocol: "ollama", detected_protocol: "openai" }), "Ollama, set");
  assert.equal(connectionProtocol({ protocol: null, detected_protocol: "openai" }), "OpenAI-compatible, detected");
  assert.equal(connectionProtocol({ protocol: null, detected_protocol: null }), "Not detected yet");
});

test("a connection's last check, a count of models or why it failed", () => {
  assert.deepEqual(checkResult({ checked_at: "t", check_error: null, models_found: 1 }), { failed: false, text: "1 model" });
  assert.deepEqual(checkResult({ checked_at: "t", check_error: null, models_found: 3 }), { failed: false, text: "3 models" });
  assert.deepEqual(checkResult({ checked_at: null, check_error: null, models_found: 0 }), { failed: false, text: "Not checked yet" });
  assert.deepEqual(checkResult({ checked_at: "t", check_error: "unreachable" }), { failed: true, text: "Unreachable" });
  assert.deepEqual([checkError("http_502"), checkError("something_new")], ["Answered with HTTP 502", "Failed (something_new)"]);
});

test("an account's status and its ways in", () => {
  assert.equal(accountStatus({ active: false, must_change_password: true }), "Deactivated");
  assert.equal(accountStatus({ active: true, must_change_password: true }), "Must change password");
  assert.equal(accountStatus({ active: true, must_change_password: false }), "Active");
  assert.deepEqual(waysIn({ has_password: true, identities: { nextcloud: "alex@cloud" } }), ["password", "nextcloud"]);
  assert.deepEqual(waysIn({ has_password: false, identities: {} }), []);
});

test("what a model can do, as the server says or as the admin sets it", () => {
  const model = { set_chat: null, reported_chat: true, set_images: false, reported_images: true,
    set_speech: true, reported_speech: null, set_context: null };
  assert.deepEqual(capability(model, "chat"), { chosen: "server", server: true, tested: null });
  assert.deepEqual(capability(model, "images"), { chosen: "no", server: true, tested: null });
  assert.deepEqual(capability({ ...model, tested_speech: true }, "speech"), { chosen: "yes", server: null, tested: true });
  assert.deepEqual([true, false, null].map((value) => reported(value)), ["Yes, reported", "No, reported", "Not reported"]);
  assert.deepEqual([reported(null, true), reported(null, false), reported(false, true), reported(true, false)],
    ["Yes, tested", "No, tested", "No, reported", "Yes, reported"]);
  assert.deepEqual(modelSettings(model, { chat: false }), { chat: false, images: false, speech: true, context: null });
  assert.deepEqual(modelSettings(model, { context: 8192 }), { chat: null, images: false, speech: true, context: 8192 });
});

test("what Find out found, a line for each test", () => {
  assert.deepEqual([
    outcome({ name: "a", test: "chat", succeeded: true }),
    outcome({ name: "a", test: "chat", succeeded: false }),
    outcome({ name: "w", test: "speech", succeeded: true }),
    outcome({ name: "w", test: "speech", succeeded: false }),
    outcome({ name: "v", test: "images", succeeded: true }),
    outcome({ name: "v", test: "images", succeeded: false }),
  ], ["a: chats", "a: did not chat", "w: transcribes audio", "w: did not transcribe audio", "v: reads images",
    "v: did not read images"]);
});

test("a transcript's accuracy is in its line, and a line without one has none", () => {
  assert.deepEqual([
    outcome({ name: "w", test: "speech", succeeded: true, answer: null, accuracy: 93 }),
    outcome({ name: "q", test: "speech", succeeded: false, answer: "speech_unheard: Explain this.", accuracy: 6 }),
    outcome({ name: "q", test: "speech", succeeded: false, answer: "http_404", accuracy: null }),
    outcome({ name: "s", test: "speech", succeeded: false, answer: "speech_unheard", accuracy: 0 }),
    outcome({ name: "h", test: "describes", succeeded: true, answer: null, accuracy: 13 }),
    outcome({ name: "a", test: "chat", succeeded: true, answer: null, accuracy: null }),
  ], ["w: transcribes audio (93% accurate)", "q: did not transcribe audio (6% accurate)", "q: did not transcribe audio",
    "s: did not transcribe audio (0% accurate)", "h: describes audio (13% accurate)", "a: chats"]);
});

test("a window search's line gives the window and the tries, or that none was found", () => {
  assert.deepEqual([
    outcome({ name: "l", test: "context", succeeded: true, answer: null, window: 2026, tries: 7 }),
    outcome({ name: "e", test: "context", succeeded: false, answer: "window_unbounded", window: null, tries: 5 }),
    outcome({ name: "f", test: "context", succeeded: false, answer: "http_500", window: null, tries: 1 }),
  ], ["l: window 2026 tokens, tested (7 tries)", "e: no window found (5 tries)", "f: no window found (1 try)"]);
});

test("a model's connection is named, and marked when it is one's own", () => {
  assert.deepEqual([
    connectionLabel({ connection_name: "pi", own: false }),
    connectionLabel({ connection_name: "pi", own: true }),
  ], ["pi", "pi [Personal]"]);
});

test("a window not set reads as the server reported it, or else as testing found it", () => {
  const model = { reported_context: null, tested_context: null };
  assert.deepEqual([
    windowHint({ ...model, reported_context: 8192, tested_context: 2026 }),
    windowHint({ ...model, tested_context: 2026 }),
    windowHint(model),
  ], ["8192, reported", "2026, tested", "Not reported"]);
});
