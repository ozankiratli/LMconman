// Tests of what the chat knows of images and sound, run with Node's own test
// runner:
//
//     node --test tests/web/

import assert from "node:assert/strict";
import { test } from "node:test";

import { duration, readsImages, recordingType, renamed, size, speechModels } from "../../lmconman/web/js/media.js";

test("a model may be sent images unless it is known not to read them", () => {
  assert.deepEqual([true, null, false].map((images) => readsImages({ images })), [true, true, false]);
  assert.equal(readsImages(null), false);
});

test("speech models known to transcribe, and those not known either way", () => {
  const models = [{ name: "a", speech: true }, { name: "b", speech: null }, { name: "c", speech: false },
    { name: "d", speech: true }];
  const found = speechModels(models);
  assert.deepEqual([found.known.map((m) => m.name), found.unknown.map((m) => m.name)], [["a", "d"], ["b"]]);
});

test("a recording takes the first format the browser makes", () => {
  assert.equal(recordingType(() => true), "audio/webm;codecs=opus");
  assert.equal(recordingType((type) => type !== "audio/webm;codecs=opus"), "audio/webm");
  assert.equal(recordingType((type) => type.startsWith("audio/ogg")), "audio/ogg;codecs=opus");
  assert.equal(recordingType((type) => type === "audio/mp4"), "audio/mp4");
  assert.equal(recordingType(() => false), "");
});

test("a converted image is named for its new type", () => {
  assert.deepEqual([renamed("harbor.webp", "png"), renamed("scan.tar.bmp", "png"), renamed("photo", "png"),
    renamed(".hidden", "png"), renamed("", "png")], ["harbor.png", "scan.tar.png", "photo.png", ".hidden.png", "image.png"]);
});

test("a size and a length in a few characters", () => {
  assert.deepEqual([940, 12345, 3400000].map(size), ["940 B", "12 KB", "3.4 MB"]);
  assert.deepEqual([0, 7.9, 65, 750].map(duration), ["0:00", "0:07", "1:05", "12:30"]);
});
