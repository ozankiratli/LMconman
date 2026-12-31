// Tests of how one's files are filtered and put in words, run with Node's own
// test runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { FILTERS, kindName, loss, offer, total, use } from "../../lmconman/web/js/filelist.js";

const used = { kind: "image", size: 1500, messages: 2 };
const once = { kind: "image", size: 500, messages: 1 };
const unused = { kind: "image", size: 900, messages: 0 };
const audio = { kind: "audio", size: 2000000, messages: 0 };
const transcript = { kind: "transcript", size: 40, messages: 0 };
const files = [used, once, unused, audio, transcript];

test("each filter keeps its own files, and only images count as not used in a chat", () => {
  const kept = Object.fromEntries(FILTERS.map(({ key, keeps }) => [key, files.filter(keeps)]));
  assert.deepEqual(kept, {
    all: files, images: [used, once, unused], audio: [audio], transcripts: [transcript], unused: [unused],
  });
});

test("files are counted with their size together", () => {
  assert.equal(total([]), "0 files, 0 B");
  assert.equal(total([once]), "1 file, 500 B");
  assert.equal(total(files), "5 files, 2.0 MB");
});

test("a file's kind and use, with no use for what no message holds", () => {
  assert.deepEqual(files.map(kindName), ["Image", "Image", "Image", "Audio", "Transcript"]);
  assert.deepEqual(files.map(use), ["in 2 messages", "in 1 message", "not used in a chat", null, null]);
});

test("deleting says what messages lose, and nothing when they lose nothing", () => {
  assert.equal(loss([unused]), null);
  assert.equal(loss([unused, audio]), null);
  assert.equal(loss([used]), "It is in 2 messages, which will no longer show it.");
  assert.equal(loss([used, unused]), "One of them is used in messages, which will no longer show it.");
  assert.equal(loss([used, once, audio]), "2 of them are used in messages, which will no longer show them.");
});

test("deleting a conversation offers its files by number and size", () => {
  assert.equal(offer([once]), "Also delete its image (500 B)");
  assert.equal(offer([used, once]), "Also delete its 2 images (2 KB)");
  assert.equal(offer([used, audio]), "Also delete its 2 files (2.0 MB)");
});
