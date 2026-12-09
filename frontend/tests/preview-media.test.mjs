import assert from "node:assert/strict";
import test from "node:test";
import { createPreviewMediaController } from "../src/lib/preview-media.ts";

const flush = () => new Promise(resolve => setImmediate(resolve));
function fakeMedia() {
  let resolve, reject;
  const element = { volume: 1, duration: 30, readyState: 4, currentTime: 0, paused: true, calls: 0,
    pause() { this.paused = true; },
    play() { this.calls++; return new Promise((a,b) => { resolve = () => { this.paused = false; a(); }; reject = b; }); } };
  return { element, resolve: () => resolve(), reject: name => reject({ name }) };
}

test("pause and seek during a pending play do not report a blocked browser", async () => {
  const errors = [], media = fakeMedia(), controller = createPreviewMediaController(x => errors.push(x));
  controller.sync("voice", media.element, 0, true, 1);
  controller.sync("voice", media.element, 1, true, 1);
  assert.equal(media.element.calls, 1);
  assert.equal(media.element.currentTime, 0);
  controller.sync("voice", media.element, 8, false, 1);
  media.reject("AbortError"); await flush();
  assert.deepEqual(errors, []);
  controller.sync("voice", media.element, 8, true, 1);
  assert.equal(media.element.calls, 2);
  assert.equal(media.element.currentTime, 8);
  media.resolve(); await flush();
  assert.equal(media.element.paused, false);
});

test("real permission failures report once and a user retry can recover", async () => {
  const errors = [], media = fakeMedia(), controller = createPreviewMediaController(x => errors.push(x));
  controller.sync("voice", media.element, 0, true, 1);
  media.reject("NotAllowedError"); await flush();
  controller.sync("voice", media.element, 0, true, 1);
  assert.equal(media.element.calls, 1);
  assert.equal(errors.length, 1);
  assert.match(errors[0], /browser blocked/);
  controller.sync("voice", media.element, 0, false, 1);
  controller.sync("voice", media.element, 0, true, 1);
  media.resolve(); await flush();
  assert.equal(media.element.paused, false);
});

test("retiring a media element ignores stale failures and stops late playback", async () => {
  const errors = [], old = fakeMedia(), next = fakeMedia(), controller = createPreviewMediaController(x => errors.push(x));
  controller.sync("video", old.element, 0, true, 0);
  controller.sync("video", next.element, 0, true, 0);
  old.reject("NotSupportedError"); await flush();
  assert.deepEqual(errors, []);
  controller.stop(); next.resolve(); await flush();
  assert.equal(next.element.paused, true);
});

test("music wraps, clamps volume, and stops outside its active range", async () => {
  const media = fakeMedia(), controller = createPreviewMediaController(assert.fail);
  controller.sync("music", media.element, 63, true, 2, true);
  assert.equal(media.element.currentTime, 3);
  assert.equal(media.element.volume, 1);
  media.resolve(); await flush();
  controller.sync("music", media.element, -1, false, .2, true);
  assert.equal(media.element.paused, true);
  assert.equal(media.element.currentTime, 0);
});
