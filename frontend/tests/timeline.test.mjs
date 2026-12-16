import assert from "node:assert/strict";
import test from "node:test";
import { buildTimeline, sceneAtFrame, previewFrame, previewPosition } from "../src/lib/timeline.ts";

const photo = { id: "photo", kind: "image", metadata: {} };
const clip = (id, duration) => ({ id, asset_id: "photo", start: 0, duration, effect: "none", revision: 1 });
const settings = clips => ({ clips, timing_mode: "scenes", target_duration: 30 });

test("preview follows its scene after reordering, shortening, replacement and deletion", () => {
  const clips = [clip("a", 3), clip("b", 4), clip("c", 5)];
  const first = buildTimeline(settings(clips), [photo]);
  const position = previewPosition(first, 120);
  assert.deepEqual(position, { clipId: "b", offset: 30 });
  const moved = buildTimeline(settings([clips[1], clips[2], clips[0]]), [photo]);
  assert.equal(previewFrame(moved, position), 30);
  const shortened = buildTimeline(settings([{ ...clips[1], duration: .5 }, clips[0]]), [photo]);
  assert.equal(previewFrame(shortened, position), 14);
  const removed = buildTimeline(settings([clips[0], clips[2]]), [photo]);
  assert.equal(previewFrame(removed, position), 30);
  assert.equal(previewFrame(buildTimeline(settings([]), []), position), 0);
});

test("scene-linked narration permits removing scenes but rejects out-of-range speech", () => {
  const voice = { id: "voice", kind: "audio", metadata: { audio_duration: 10 } };
  const edit = { ...settings([{ ...clip("a", 3), narration_start: 4 }]), narration_asset_id: "voice", timeline_narration: true };
  assert.equal(buildTimeline(edit, [photo, voice]).frames, 90);
  edit.clips[0].narration_start = 8;
  assert.match(buildTimeline(edit, [photo, voice]).error, /beyond/);
});

test("200 nine-second scenes fill 30 minutes; changing one keeps other durations", () => {
  const clips = Array.from({ length: 200 }, (_, i) => clip(String(i), 9));
  const original = buildTimeline(settings(clips), [photo]);
  assert.equal(original.frames, 54000);
  assert.equal(sceneAtFrame(original.scenes, 124 * 270).clip.id, "124");
  clips[124] = { ...clips[124], duration: 8 };
  const changed = buildTimeline(settings(clips), [photo]);
  assert.equal(changed.frames, 53970);
  assert.deepEqual(changed.scenes.map(scene => scene.endFrame - scene.startFrame), clips.map(item => item.duration * 30));
});

test("frame boundaries, fractional scene durations and empty projects", () => {
  const timeline = buildTimeline(settings([clip("a", 1.01), clip("b", 1)]), [photo]);
  assert.equal(timeline.frames, 61);
  assert.equal(sceneAtFrame(timeline.scenes, 30).clip.id, "a");
  assert.equal(sceneAtFrame(timeline.scenes, 31).clip.id, "b");
  assert.equal(sceneAtFrame(timeline.scenes, 61), undefined);
  assert.equal(sceneAtFrame(timeline.scenes, -1), undefined);
  assert.equal(buildTimeline(settings([]), []).frames, 0);
});

test("legacy fitting agrees with video capacity and extensible photos", () => {
  const video = { id: "video", kind: "video", metadata: { duration: 3 } };
  const timeline = buildTimeline({ timing_mode: "fit", target_duration: 10,
    clips: [{ ...clip("a", 3), asset_id: "video" }, clip("b", 2)] }, [video, photo]);
  assert.equal(timeline.frames, 300);
  assert.equal(timeline.scenes[0].endFrame, 90);
  assert.equal(timeline.scenes[1].endFrame, 300);
});

test("preview refuses missing sources, overlong narration, and oversized timelines", () => {
  assert.match(buildTimeline(settings([clip("a", 3)]), []).error, /photo or video/);
  assert.match(buildTimeline({ ...settings([clip("a", 3)]), narration_asset_id: "voice" },
    [photo, { id: "voice", kind: "audio", metadata: { audio_duration: 4 } }]).error, /Narration/);
  assert.match(buildTimeline(settings([clip("a", 1801)]), [photo]).error, /30 minutes/);
});
