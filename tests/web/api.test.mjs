// Tests of the calls to the backend telling the page when its session is gone,
// and of a download's name, run with Node's own test runner, with the
// browser's fetch and document made up:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

globalThis.document = { baseURI: "http://lmconman.example.lan/" };

const { ApiError, api, download, onSessionLost, stream, upload } = await import("../../lmconman/web/js/api.js");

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
  await assert.rejects(download("export?format=json", "a.json"), ApiError);
  assert.equal(told, 4);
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
  await assert.rejects(download("export", "a.json"), (error) => error.key === "unreachable");
  answering(404, { error: "no_such_conversation" });
  await assert.rejects(download("conversations/9/export", "a.json"), (error) => error.key === "no_such_conversation");
  assert.equal(told, 0);
});

test("a download is the file answered, under the name its answer gives, else the one asked for", async () => {
  let asked = null;
  globalThis.fetch = async (address) => {
    asked = String(address);
    return new Response("# Trip\n", { status: 200, headers: { "Content-Disposition": 'attachment; filename="trip.md"' } });
  };
  const found = await download("conversations/3/export?format=markdown", "conversation.md");
  assert.deepEqual([asked, found.name, await found.blob.text()],
    ["http://lmconman.example.lan/api/conversations/3/export?format=markdown", "trip.md", "# Trip\n"]);
  globalThis.fetch = async () => new Response("{}", { status: 200 });
  assert.equal((await download("export", "lmconman-conversations.json")).name, "lmconman-conversations.json");
});
