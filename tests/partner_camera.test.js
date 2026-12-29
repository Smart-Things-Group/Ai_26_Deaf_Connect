// Chạy: node jetson/tests/partner_camera.test.js
// Camera máy người nghe (web/partner_camera.js, 29-12-2026): gửi ảnh nhận diện, trả từ và câu; đóng camera vẫn chờ câu dở.
"use strict";
const assert = require("assert");
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let stopped = 0, asked = [];
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { mediaDevices: { getUserMedia: async (c) => {
  asked.push(c.video.facingMode);
  const track = { stop() { stopped++; }, addEventListener() {} };
  return { getTracks: () => [track], getVideoTracks: () => [track] };
} } } });
globalThis.isSecureContext = true;
require("../web/frame_post.js");
require("../web/partner_camera.js");

(async () => {
  const calls = [], bones = [], waits = [], states = [], said = [], words = [], queue = [];
  let closed = 0;
  globalThis.fetch = async (url, o) => {
    const method = (o && o.method) || "GET";
    calls.push(method + " " + String(url).split("?")[0]);
    await wait(2);
    const ok = (body) => ({ ok: true, status: 200, json: async () => body });
    if (url === "/v1/phone-sessions") return ok({ session_id: "p1", session_token: "tk" });
    if (method === "DELETE") return ok({});
    assert.strictEqual(o.headers.Authorization, "Bearer tk");
    return ok(Object.assign({ phase: "waiting_motion", hands_visible: true, events: [] }, queue.shift()));
  };
  const canvas = { width: 480, height: 640, getContext: () => ({ drawImage() {} }), toBlob: (cb) => cb({ size: 9 }) };
  const video = { videoWidth: 1280, videoHeight: 960, classList: { toggle() {} }, play: async () => {} };
  const cam = globalThis.DcvPartnerCamera.create({ video, canvas, state: (k, t) => states.push(t), words: (w, waiting) => { words.push(w.join("+")); waits.push(waiting); }, skeleton: (f) => { if (f) bones.push(f.width); },
    sentence: (s) => said.push(s), closed: () => { closed++; } });
  assert.strictEqual(cam.supported(), true);
  const word = (cursor, text) => ({ cursor, event_id: "p1:" + cursor, phrase: 1, kind: "word", text });
  queue.push({}, { events: [word(1, "Tôi")] }, { events: [word(1, "Tôi"), word(2, "Đau bụng")], skeleton: { width: 480, height: 640, hands: [] } });
  cam.open();
  await wait(250);
  assert.strictEqual(asked[0], "environment", "mở camera sau trước");
  assert.ok(states.indexOf("Đang nhận ký hiệu") >= 0, states.join());
  assert.strictEqual(words[words.length - 1], "Tôi+Đau bụng", "sự kiện lặp lại không thêm từ");
  assert.deepStrictEqual(bones, [480], "khung xương của ảnh vừa nhận diện phải tới trang");
  assert.strictEqual(waits[waits.length - 1], false);
  queue.push({ phrases: [{ phrase: 1, state: "pending" }] });
  for (let i = 0; i < 40 && !waits.includes(true); i++) await wait(5);
  assert.ok(waits.includes(true), "ký xong, server đang ghép câu: báo chờ");
  cam.close();
  assert.ok(stopped >= 1, "tắt hình ngay");
  await wait(50);
  const frames = calls.filter((c) => c.endsWith("/frames")).length;
  assert.strictEqual(closed, 0, "câu còn đang ghép: chờ");
  queue.push({ events: [{ cursor: 3, event_id: "p1:3", phrase: 1, kind: "sentence", text: "Tôi đau bụng.", words: ["Tôi", "Đau bụng"] }] });
  await wait(900);
  assert.deepStrictEqual(said, [{ id: "p1:3", text: "Tôi đau bụng.", words: ["Tôi", "Đau bụng"] }]);
  assert.strictEqual(closed, 1);
  assert.strictEqual(calls.filter((c) => c.endsWith("/frames")).length, frames, "đã tắt thì không gửi ảnh nữa");
  assert.ok(calls.indexOf("DELETE /v1/sessions/p1") >= 0, "đóng phiên nhận diện");
  cam.open();
  await wait(60);
  assert.strictEqual(await cam.flip(), true);
  assert.deepStrictEqual(asked[asked.length - 1], { exact: "user" }, "đổi sang camera trước");
  cam.drop();
  await wait(60);
  assert.deepStrictEqual([closed, cam.isOn()], [1, false], "bỏ hẳn thì không báo closed");
  console.log("PASS partner_camera");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
