// Tests of reading a streamed reply's events, run with Node's own test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { eventReader } from "../../lmconman/web/js/events.js";

const STREAM = 'event: user\ndata: {"message_id": 7}\n\n'
  + 'event: delta\ndata: {"content": "Hel", "reasoning": ""}\n\n'
  + 'event: delta\ndata: {"content": "lo\\n\\nworld", "reasoning": ""}\n\n'
  + 'event: done\ndata: {"message_id": 8, "state": "complete", "prompt_tokens": 12, "completion_tokens": 2}\n\n';

const EXPECTED = [
  { event: "user", data: { message_id: 7 } },
  { event: "delta", data: { content: "Hel", reasoning: "" } },
  { event: "delta", data: { content: "lo\n\nworld", reasoning: "" } },
  { event: "done", data: { message_id: 8, state: "complete", prompt_tokens: 12, completion_tokens: 2 } },
];

test("the events of a stream, in order, with their data", () => {
  assert.deepEqual(eventReader().push(STREAM), EXPECTED);
});

test("a stream cut anywhere gives the same events", () => {
  for (let size = 1; size <= 40; size += 1) {
    const reader = eventReader();
    const events = [];
    for (let at = 0; at < STREAM.length; at += size) events.push(...reader.push(STREAM.slice(at, at + size)));
    assert.deepEqual(events, EXPECTED, `pieces of ${size}`);
  }
});

test("comments, data that is not JSON, and a block left unfinished give nothing", () => {
  const reader = eventReader();
  assert.deepEqual(reader.push(": a comment\n\nevent: delta\ndata: not json\n\nevent: done\ndata: {"), []);
  assert.deepEqual(reader.push('"message_id": 1}\n\n'), [{ event: "done", data: { message_id: 1 } }]);
});
