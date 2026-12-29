// Chạy: node jetson/tests/frame_post.test.js
// Ảnh kẹt trên WiFi không được chặn các ảnh sau (30-12-2026: khung xương đứng 4-11 giây).
"use strict";
const assert = require("assert");
require("../web/frame_post.js");
(async () => {
  let stuck = true, aborted = 0;
  globalThis.fetch = (url, o) => new Promise((ok, bad) => {
    if (!stuck) return ok({ ok: true, status: 200, json: async () => ({ phase: "x" }) });
    o.signal.addEventListener("abort", () => { aborted++; bad(Object.assign(new Error("aborted"), { name: "AbortError" })); });
  });
  const post = globalThis.DcvFramePost.create();
  const lost = async () => { const t = Date.now(); try { await post("/f", {}); } catch (e) { return [e.slow, Date.now() - t]; } };
  let [n, ms] = await lost();
  assert.strictEqual(n, 1); assert.ok(ms >= 750 && ms < 1150, "bỏ ảnh kẹt sau 0,8 s: " + ms);
  [n, ms] = await lost();
  assert.strictEqual(n, 2); assert.ok(ms >= 1150 && ms < 1600, "lần sau chờ lâu hơn: " + ms);
  stuck = false;
  const res = await post("/f", {});
  assert.deepStrictEqual([res.ok, res.status, await res.json()], [true, 200, { phase: "x" }]);
  stuck = true;
  [n] = await lost();
  assert.strictEqual(n, 1, "gửi được một ảnh thì đếm lại từ đầu");
  assert.strictEqual(aborted, 3);
  globalThis.fetch = async () => { throw new TypeError("offline"); };
  await assert.rejects(post("/f", {}), (e) => e.name === "TypeError" && e.slow === undefined, "mất mạng hẳn: giữ nguyên lỗi gốc");
  globalThis.fetch = async () => ({ ok: false, status: 409, json: async () => ({}) });
  assert.strictEqual((await post("/f", {})).status, 409);
  console.log("frame_post: PASS");
})().catch((e) => { console.error(e); process.exit(1); });
