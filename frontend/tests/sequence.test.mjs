import assert from "node:assert/strict";
import test from "node:test";
import { moveClip } from "../src/lib/sequence.ts";

const nodes = () => [
  { id: "opening", asset_id: "same-video", start: 1, duration: 2 },
  { id: "photo", asset_id: "image", start: 0, duration: 5 },
  { id: "closing", asset_id: "same-video", start: 7, duration: 3 },
];

test("moving a repeated asset moves only its selected occurrence and keeps trims", () => {
  const original = nodes();
  const moved = moveClip(original, "closing", 0);
  assert.deepEqual(moved.map(node => node.id), ["closing", "opening", "photo"]);
  assert.equal(moved[0], original[2]);
  assert.equal(moved[0].start, 7);
  assert.equal(moved[0].duration, 3);
  assert.deepEqual(original.map(node => node.id), ["opening", "photo", "closing"]);
  assert.notEqual(moved, original);
});

test("moving forward uses the requested final position, including the last slot", () => {
  const original = nodes();
  assert.deepEqual(moveClip(original, "opening", 2).map(node => node.id), ["photo", "closing", "opening"]);
  assert.deepEqual(moveClip(original, "opening", 1).map(node => node.id), ["photo", "opening", "closing"]);
});

test("invalid, unchanged, empty and stale-node moves are safe no-ops", () => {
  const original = nodes();
  for (const position of [-1, 3, NaN, Infinity, 1.5, 0]) {
    assert.equal(moveClip(original, "opening", position), original);
  }
  assert.equal(moveClip(original, "removed-node", 1), original);
  const empty = [];
  assert.equal(moveClip(empty, "opening", 0), empty);
});

test("many moves preserve the complete 40-node permutation and original objects", () => {
  const original = Array.from({ length: 40 }, (_, index) => Object.freeze({ id: String(index), asset_id: "shared", start: index }));
  let current = original;
  for (const node of original) current = moveClip(current, node.id, 0);
  assert.deepEqual(current.map(node => node.id), original.map(node => node.id).reverse());
  assert.equal(new Set(current.map(node => node.id)).size, 40);
  for (const node of original) assert.equal(current.find(item => item.id === node.id), node);
});
