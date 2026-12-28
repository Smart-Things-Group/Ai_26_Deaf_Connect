"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { project, create } = require("../web/skeleton.js");
test("contain, mirror and phone centre crop map back to the displayed video", () => {
  const frame = { width: 480, height: 640 };
  const view = { width: 400, height: 400, sourceWidth: 640, sourceHeight: 480, cropped: true, mirrored: false };
  assert.deepEqual(project([0, 0], frame, view), [87.5, 50]);
  assert.deepEqual(project([1, 1], frame, view), [312.5, 350]);
  assert.deepEqual(project([0, 0], frame, { ...view, mirrored: true }), [312.5, 50]);
  assert.deepEqual(project([0, 0], { width: 640, height: 480 }, { ...view, cropped: false }), [0, 50]);
  assert.equal(project([NaN, .5], frame, view), null);
  assert.equal(project(null, frame, view), null);
  assert.equal(project([1.1, .5], frame, view), null);
});
test("overlay clears when no landmarks arrive, including network loss", async () => {
  global.window = { devicePixelRatio: 1 };
  let lines = 0, clears = 0;
  const ctx = { clearRect() { clears++; }, setTransform() {}, beginPath() {}, moveTo() {}, lineTo() { lines++; }, stroke() {}, arc() {}, fill() {} };
  const overlay = create({ getContext: () => ctx }, () => ({ width: 400, height: 400, sourceWidth: 640, sourceHeight: 480 }));
  const frame = { width: 640, height: 480, age_ms: 460, hands: [Array(21).fill([.3, .5])] };
  overlay.update(frame, 0);
  assert.equal(lines, 21);
  const before = clears;
  await new Promise(resolve => setTimeout(resolve, 60));
  assert.ok(clears > before);
  lines = 0;
  overlay.update({ ...frame, age_ms: 501 }, 0);
  assert.equal(lines, 0);
  overlay.update(null);
});

test("a guessed (hidden) hand is drawn dashed, seen hands are not", () => {
  let dashed = 0, lines = 0;
  const ctx = { clearRect() {}, setTransform() {}, beginPath() {}, moveTo() {}, lineTo() { lines++; }, stroke() {}, arc() {}, fill() {}, setLineDash() { dashed++; } };
  const overlay = create({ getContext: () => ctx }, () => ({ width: 400, height: 400, sourceWidth: 640, sourceHeight: 480 }));
  const hand = Array.from({ length: 21 }, () => [.5, .5]);
  overlay.update({ width: 640, height: 480, hands: [hand], pose: [], guessed: [] }, 0);
  assert.equal(dashed, 0); assert.equal(lines, 21);
  overlay.update({ width: 640, height: 480, hands: [], pose: [], guessed: [hand] }, 0);
  assert.equal(dashed, 1); assert.equal(lines, 42);
  overlay.clear();
});
