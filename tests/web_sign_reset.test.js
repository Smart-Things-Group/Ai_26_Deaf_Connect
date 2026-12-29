// Chạy: node jetson/tests/web_sign_reset.test.js
// Mở lại màn "Nhận diện ký hiệu" phải bắt đầu trống: không còn từ / câu phiên dịch của lần trước.
// Chạy app.js thật trong DOM giả lập; luồng /web/state giả như chế độ xem camera Jetson (WebView và web local).
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const WEB = path.join(__dirname, "..", "web");

function makeElement(id) {
  const handlers = {};
  const el = {
    id, hidden: false, value: "", textContent: "", className: "", src: "", disabled: false,
    naturalWidth: 0, naturalHeight: 0, dataset: {}, style: {}, children: [], firstChild: { textContent: "" }, parentNode: { hidden: false },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    addEventListener(type, fn) { (handlers[type] = handlers[type] || []).push(fn); },
    removeEventListener() {},
    dispatch(type) { (handlers[type] || []).forEach((fn) => fn.call(el, { target: el, preventDefault() {} })); },
    appendChild(child) { el.children.push(child); return child; },
    append(...kids) { kids.forEach((k) => el.children.push(k)); },
    focus() {}, scrollIntoView() {}, querySelector() { return makeElement("q"); },
    querySelectorAll() { return []; }, setAttribute() {}, removeAttribute() {}, getAttribute() { return null; },
    get innerHTML() { return ""; }, set innerHTML(v) { el.children = []; if (v === "") el.textContent = ""; },
  };
  // Nội dung hiển thị của #words = các span con ghép lại.
  Object.defineProperty(el, "text", { get() { return el.children.map((c) => c.textContent).join("") || el.textContent; } });
  const setText = Object.getOwnPropertyDescriptor(el, "textContent");
  let text = setText.value;
  Object.defineProperty(el, "textContent", { get() { return text; }, set(v) { text = v; el.children = []; } });
  return el;
}

function run(saved) {
  const elements = {};
  const get = (id) => (elements[id] = elements[id] || makeElement(id));
  const stateQueue = [];
  let lastState = { session: "s1", connected: true, frame_age_ms: 10, events: [], phrases: [] };
  const storage = Object.assign({}, saved || {});
  const spoken = [];
  const document = {
    readyState: "complete", activeElement: null,
    getElementById: get,
    querySelector: () => get("__q"), querySelectorAll: () => [],
    createElement: () => makeElement("new"),
    createTextNode: (t) => ({ textContent: t }),
    addEventListener() {},
  };
  const window = { addEventListener() {}, DcvSignReview: { removeLastSign: (p) => p } };
  function Audio() { this.play = () => Promise.resolve(); }
  const ctx = {
    Audio, URL: { createObjectURL: () => "blob:x", revokeObjectURL() {} },
    window, document, console, URLSearchParams, JSON, Math, Date, Promise, Set, Array, Object, String, Number,
    location: { search: "", hash: "", hostname: "127.0.0.1" },
    navigator: {}, performance: { now: () => Date.now() },
    localStorage: { getItem: (k) => storage[k] || null, setItem: (k, v) => { storage[k] = String(v); }, removeItem() {} },
    // sleep() của app dùng setTimeout: chờ ngắn thì chạy ngay ở lượt sau; hẹn giờ dài (xả câu cuối) bỏ qua.
    setTimeout: (fn, ms) => { if (ms <= 5000) setImmediate(fn); return 1; }, clearTimeout() {},
    setInterval: () => 0, clearInterval() {}, confirm: () => true, alert() {},
    fetch: async (url, opts) => {
      if (String(url) === "/v1/voice/say") {
        spoken.push(JSON.parse(opts.body).text);
        return { ok: true, status: 200, headers: { get: () => "edge" }, blob: async () => ({}) };
      }
      if (String(url).indexOf("/web/config.json") === 0) return { ok: true, status: 200, json: async () => ({ token: "t" }) };
      if (String(url).indexOf("/web/state") === 0) {
        // Hết hàng đợi: server lặp lại trạng thái gần nhất, không có sự kiện mới.
        const s = stateQueue.shift() || Object.assign({}, lastState, { events: [] });
        lastState = s;
        return { ok: true, status: 200, json: async () => s };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    },
  };
  ctx.window.document = document;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(WEB, "app.js"), "utf8"), ctx);
  return { get, push: (s) => stateQueue.push(s), storage, spoken };
}

const tick = (n) => new Promise((r) => { let i = 0; const f = () => (++i >= n ? r() : setImmediate(f)); f(); });
const state = (events) => ({ session: "s1", connected: true, frame_age_ms: 10, phrases: [], events });

(async () => {
  const app = run();
  app.push(state([
    { cursor: 1, event_id: "s1:1", phrase: 1, kind: "word", text: "Giúp đỡ", age_ms: 10 },
    { cursor: 2, event_id: "s1:2", phrase: 1, kind: "word", text: "Đau bụng", age_ms: 10 },
    { cursor: 3, event_id: "s1:3", phrase: 1, kind: "sentence", text: "Đau bụng.", words: ["Giúp đỡ", "Đau bụng"], source: "gemini", age_ms: 10 },
    { cursor: 4, event_id: "s1:4", phrase: 2, kind: "word", text: "Nguy hiểm", age_ms: 10 },
  ]));
  app.get("open-sign").dispatch("click");
  await tick(50);
  // Dòng từ chỉ giữ cụm đang ký: cụm 1 đã thành câu nên không còn dồn ở dòng từ (chủ dự án 11-12).
  assert.strictEqual(app.get("words").text, "Nguy hiểm", "dòng từ phải chỉ có cụm đang ký, đang là: " + app.get("words").text);
  assert.strictEqual(app.get("sentence").textContent, "Đau bụng.");
  assert.deepStrictEqual(app.spoken, ["Đau bụng."], "câu phiên dịch phải được đọc ngay trên màn Ký hiệu (cả webcam Jetson)");
  assert.ok(app.get("voice-note").textContent.indexOf("Đang đọc câu") >= 0, "phải hiện trạng thái đang đọc, đang là: " + app.get("voice-note").textContent);
  assert.strictEqual(app.get("voice-note").className, "voice-note busy");

  app.get("toggle").dispatch("click");          // VỀ HỘI THOẠI
  await tick(5);
  app.get("open-sign").dispatch("click");       // mở lại Ký hiệu
  await tick(20);
  assert.strictEqual(app.get("words").text, "", "mở lại: dòng từ phải trống, đang là: " + app.get("words").text);
  assert.strictEqual(app.get("voice-note").textContent, "Câu phiên dịch sẽ được đọc tự động.", "mở lại: trạng thái giọng đọc phải về ban đầu");
  assert.notStrictEqual(app.get("sentence").textContent, "Đau bụng.", "mở lại: câu phiên dịch cũ còn hiện");

  // Câu muộn của cụm đang dở từ lần trước không được hiện ở lần mới.
  app.push(state([{ cursor: 5, event_id: "s1:5", phrase: 2, kind: "sentence", text: "Nguy hiểm.", words: ["Nguy hiểm"], source: "gemini", age_ms: 10 }]));
  await tick(20);
  assert.notStrictEqual(app.get("sentence").textContent, "Nguy hiểm.", "câu muộn của lần trước lọt vào lần mới");

  // Ký xong mà câu chưa về: phải thấy các ký hiệu đã nhận và báo đang ghép câu, không để câu cũ đứng yên (30-12-2026).
  app.push(Object.assign(state([{ cursor: 5.5, event_id: "s1:55", phrase: 9, kind: "word", text: "Bác sĩ", age_ms: 10 }]), { phrases: [{ phrase: 9, state: "pending" }] }));
  await tick(12);
  assert.strictEqual(app.get("compose").hidden, false, "phải hiện khung chờ");
  assert.strictEqual(app.get("compose-signs").text, "Bác sĩ");
  assert.strictEqual(app.get("compose").className, "compose waiting");
  assert.strictEqual(app.get("sentence").textContent, "Đang ghép thành câu…");
  app.push(state([{ cursor: 5.6, event_id: "s1:56", phrase: 9, kind: "sentence", text: "Tôi cần bác sĩ.", words: ["Bác sĩ"], source: "ai", age_ms: 10 }]));
  await tick(20);
  assert.strictEqual(app.get("compose").hidden, true, "có câu thì khung chờ tắt");

  // Ký mới ở lần mở lại vẫn hiện bình thường.
  app.push(state([{ cursor: 6, event_id: "s1:6", phrase: 3, kind: "word", text: "Gọi điện", age_ms: 10 }]));
  await tick(20);
  assert.strictEqual(app.get("words").text, "Gọi điện");
  app.push(state([{ cursor: 7, event_id: "s1:7", phrase: 3, kind: "sentence", text: "Tôi muốn gọi điện.", words: ["Gọi điện"], source: "ai", age_ms: 10 }]));
  await tick(20);
  assert.strictEqual(app.get("words").text, "", "cụm thành câu thì dòng từ phải trống");
  assert.strictEqual(app.get("sentence").textContent, "Tôi muốn gọi điện.");
  // Nhãn sẵn sàng: chờ tay yên thì KHÔNG báo "Sẵn sàng".
  app.push({ session: "s1", connected: true, frame_age_ms: 10, phrases: [], events: [], phase: "waiting_rest",
             hands_visible: true, camera_fps: 29.6, processed_fps: 14.2 });
  await tick(20);
  assert.strictEqual(app.get("ready-pill").className, "ready-pill wait");
  assert.strictEqual(app.get("fps").textContent, "30 FPS · xử lý 14");
  app.push({ session: "s1", connected: true, frame_age_ms: 10, phrases: [], events: [], phase: "waiting_motion",
             hands_visible: true, camera_fps: 30, processed_fps: 8 });
  await tick(20);
  assert.strictEqual(app.get("ready-pill").className, "ready-pill ready");
  assert.strictEqual(app.get("ready-text").textContent, "Sẵn sàng · bắt đầu ký");
  assert.strictEqual(app.get("fps").className, "fps low", "xử lý dưới 12 ảnh/s phải báo màu cảnh báo");
  // Camera Jetson ngừng gửi hình: nhãn đỏ, không bị "Sẵn sàng" ghi đè.
  app.push({ session: "s1", connected: true, frame_age_ms: 5000, phrases: [], events: [], phase: "waiting_motion",
             hands_visible: false, camera_fps: 0, processed_fps: 0 });
  await tick(20);
  assert.strictEqual(app.get("ready-pill").className, "ready-pill off");
  assert.strictEqual(app.get("ready-text").textContent, "Camera chưa gửi hình");

  // Người dùng mới mở trang: hội thoại dở của lần trước không được hiện lại (chủ dự án 08-12).
  const KEY = "dcv_web_conversations_v1";
  const old = { activeId: "a", draft: "nháp cũ", autoSpeak: false, personal: [{ id: "p", context: "default", text: "Câu riêng" }],
    sessions: [
      { id: "a", createdAt: 1, lifecycle: "active", turns: [{ id: "t", text: "Tôi đang cần hỗ trợ vì tôi là người bị điếc", source: "manual", role: "me", at: 1 }] },
      { id: "e", createdAt: 2, lifecycle: "active", turns: [] },
    ] };
  const fresh = run({ [KEY]: JSON.stringify(old) });
  const kept = JSON.parse(fresh.storage[KEY]);
  assert.strictEqual(kept.activeId, null, "phiên dở phải đóng khi mở trang");
  assert.strictEqual(kept.draft, "", "nháp cũ phải xoá");
  assert.deepStrictEqual(kept.sessions.map((x) => x.id + ":" + x.lifecycle), ["a:complete"], "phiên có lượt vào Lịch sử, phiên trống bỏ");
  assert.strictEqual(kept.personal.length, 1, "câu nhanh cá nhân vẫn giữ");
  assert.strictEqual(fresh.get("open-conversation-note").textContent, "Ký hiệu, chữ, lời nói");
  fresh.get("open-conversation").dispatch("click");
  assert.notStrictEqual(fresh.get("latest-turn").textContent, "Tôi đang cần hỗ trợ vì tôi là người bị điếc", "câu của người trước còn hiện");
  assert.strictEqual(fresh.get("talk-list").children.length, 0, "Trò chuyện nhanh phải bắt đầu trống");
  assert.strictEqual(fresh.get("talk-empty").hidden, false);
  // Kết thúc phiên: kết quả ký hiệu chưa lưu không lọt sang phiên mới; phiên trống không vào Lịch sử.
  fresh.get("end-conversation").dispatch("click");
  const after = JSON.parse(fresh.storage[KEY]);
  assert.deepStrictEqual(after.sessions.map((x) => x.id), ["a"], "phiên trống không được lưu vào Lịch sử");
  assert.strictEqual(fresh.get("sign-review-actions").hidden, true);
  console.log("PASS web_sign_reset");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.message); process.exit(1); });
