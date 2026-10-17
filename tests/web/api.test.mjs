// Tests of the calls to the backend telling the page when its session is gone,
// run with Node's own test runner, with the browser's fetch and document made
// up:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

globalThis.document = { baseURI: "http://lmconman.example.lan/" };

const { ApiError, api, onSessionLost, stream, upload } = await import("../../lmconman/web/js/api.js");

// Answers every request with STATUS and BODY, as JSON.
function answering(status, body) {
  globalThis.fetch = async () => new Response(JSON.stringify(body), { status });
}

test("an answer saying the session is gone tells the page, from every kind of call", async () => {
  let told = 0;
  onSessionLost(() => { told += 1; });
  answering(401, { error: "session_invalid" });
  await assert.rejects(api("GET", "me"), (error) => error instanceof ApiError && error.key === "session_invalid");
  await assert.rejects(upload("files?name=a.png", new Blob(["x"])), ApiError);
  await assert.rejects(stream("conversations/1/messages", {}, undefined, () => {}), ApiError);
  assert.equal(told, 3);
});

test("any other answer does not", async () => {
  let told = 0;
  onSessionLost(() => { told += 1; });
  answering(401, { error: "wrong_credentials" });
  await assert.rejects(api("POST", "auth/sign-in", {}), ApiError);
  answering(403, { error: "not_admin" });
  await assert.rejects(api("GET", "admin/settings"), ApiError);
  answering(200, { username: "alex" });
  assert.deepEqual(await api("GET", "me"), { username: "alex" });
  globalThis.fetch = async () => { throw new TypeError("network down"); };
  await assert.rejects(api("GET", "me"), (error) => error.key === "unreachable");
  assert.equal(told, 0);
});
