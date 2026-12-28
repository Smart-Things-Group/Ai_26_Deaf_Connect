// Chạy: node jetson/tests/exposure.test.js
"use strict";
const assert = require("assert");
const X = require("../web/exposure.js");

// Khung 48x64: nền bg, người (cột giữa, từ đầu trở xuống) sáng fg.
function image(fg, bg) {
  const d = new Uint8ClampedArray(48 * 64 * 4);
  for (let y = 0; y < 64; y++) for (let x = 0; x < 48; x++) {
    const v = x > 13 && x < 34 && y > 12 ? fg : bg;
    d.set([v, v, v, 255], (y * 48 + x) * 4);
  }
  return { data: d, width: 48, height: 64 };
}
const pose = Array.from({ length: 33 }, () => null);
pose[0] = [.5, .28]; pose[11] = [.62, .45]; pose[12] = [.38, .45];

// Đo sáng: có khung xương thì đo ở mặt + vai; không có thì đo vùng giữa khung.
for (const p of [pose, null]) {
  const m = X.meter(image(70, 255), p);
  assert.ok(Math.abs(m.person - 70) < 3 && m.background > 250, JSON.stringify(m));
}

const caps = { exposureCompensation: { min: -4, max: 4, step: .5 } };
// Ngược sáng: tăng dần, mỗi lần tối đa 1 EV, không vượt 3 EV.
assert.strictEqual(X.next(0, { person: 70, background: 255 }, caps), 1);
assert.strictEqual(X.next(2.5, { person: 60, background: 255 }, caps), 3);
assert.strictEqual(X.next(3, { person: 60, background: 255 }, caps), 3);
// Ánh sáng thường, hoặc áo tối trên nền thường: không động vào camera.
assert.strictEqual(X.next(0, { person: 127, background: 164 }, caps), 0);
assert.strictEqual(X.next(0, { person: 75, background: 160 }, caps), 0);
assert.ok(X.next(1, { person: 97, background: 255 }, caps) >= 2, "đã can thiệp thì tăng tới khi đủ sáng");
// Đủ sáng thì giữ; đèn tắt, người quá sáng thì trả về dần, không xuống dưới 0.
assert.strictEqual(X.next(2, { person: 140, background: 255 }, caps), 2);
assert.strictEqual(X.next(2, { person: 215, background: 255 }, caps), 1.5);
assert.strictEqual(X.next(.5, { person: 215, background: 255 }, caps), 0);
// Camera không cho chỉnh, hoặc giới hạn thấp hơn.
assert.strictEqual(X.next(0, { person: 60, background: 255 }, {}), 0);
assert.strictEqual(X.next(0, { person: 60, background: 255 }, { exposureCompensation: { min: -1, max: .6, step: .2 } }), .6);

// Cả vòng: camera giả sáng thêm theo EV; tối kéo dài mà không chỉnh được thì báo người dùng.
(async () => {
  function track(supported, base) {
    const t = { ev: 0, calls: 0, readyState: "live",
      getCapabilities: () => (supported ? caps : {}),
      applyConstraints: async (c) => { t.calls++; t.ev = c.advanced[0].exposureCompensation; },
      shot: () => image(Math.min(255, base * Math.pow(2, t.ev / 2.2)), 255) };
    return t;
  }
  let t = track(true, 70), c = X.create(t);
  for (let i = 0; i < 20; i++) await c.step(t.shot(), pose);
  assert.ok(t.ev >= 2 && t.ev <= 3, "ev " + t.ev);
  assert.ok(t.calls <= 4, "không dao động: " + t.calls);
  assert.strictEqual(c.warning(), false);

  t = track(false, 70); c = X.create(t);
  await c.step(t.shot(), pose);
  assert.strictEqual(c.warning(), false, "một khung tối chưa báo");
  for (let i = 0; i < 6; i++) await c.step(t.shot(), pose);
  assert.strictEqual(c.warning(), true);
  assert.strictEqual(t.calls, 0);

  t = track(true, 70); t.applyConstraints = async () => { throw new Error("OverconstrainedError"); }; c = X.create(t);
  for (let i = 0; i < 7; i++) await c.step(t.shot(), pose);
  assert.strictEqual(c.warning(), true, "camera từ chối: vẫn báo, không văng lỗi");

  t = track(true, 127); c = X.create(t);
  for (let i = 0; i < 10; i++) await c.step(image(127, 160), pose);
  assert.strictEqual(t.calls, 0, "ánh sáng thường: không gọi camera");
  console.log("exposure: ok");
})().catch((e) => { console.error(e); process.exit(1); });
