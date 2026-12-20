// Chạy: node jetson/tests/mic_segments.test.js — tách câu theo khoảng lặng của Mic (web/mic.js).
"use strict";
const assert = require("assert");
require("../web/mic.js");
const block = (level) => Float32Array.from({ length: 512 }, (_, i) => level * Math.SQRT2 * Math.sin(i));
function run(parts) {   // [[mức âm, số khối 32 ms], ...]
  const out = [], state = [];
  const s = new DcvMic.Segmenter((b) => out.push(b.length), (on) => state.push(on));
  parts.forEach(([level, n]) => { for (let i = 0; i < n; i++) s.push(block(level)); });
  s.flush();
  return { out, state };
}
assert.deepStrictEqual(run([[0.001, 300]]).out, [], "im lặng thì không gửi");
assert.deepStrictEqual(run([[0.001, 50], [0.1, 2], [0.001, 50]]).out, [], "tiếng gõ ngắn thì không gửi");
let r = run([[0.001, 50], [0.1, 60], [0.001, 60], [0.1, 60], [0.001, 60]]);
assert.strictEqual(r.out.length, 2, "hai câu cách nhau 1,9 s");
assert.deepStrictEqual(r.state, [true, false, true, false]);
assert.strictEqual(run([[0.001, 50], [0.1, 40], [0.001, 15], [0.1, 40], [0.001, 60]]).out.length, 1, "ngừng 0,5 s vẫn là một câu");
assert.strictEqual(run([[0.001, 50], [0.1, 40]]).out.length, 1, "bấm dừng giữa câu thì vẫn gửi câu đang nói");
r = run([[0.001, 50], [0.05, 250], [0.02, 3], [0.05, 400], [0.001, 60]]);
assert(r.out.every((n) => n <= 312), "không câu nào quá 10 s");
assert(r.out.reduce((a, b) => a + b) >= 653, "cắt câu dài không mất tiếng: " + r.out);
assert(Math.abs(r.out[0] - 260) <= 5, "cắt ở chỗ nhỏ tiếng nhất: " + r.out);
assert.strictEqual(run([[0.02, 400], [0.15, 60], [0.02, 60]]).out.length >= 1, true, "nền ồn đều vẫn bắt được tiếng nói to hơn");
console.log("OK");
