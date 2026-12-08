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
    naturalWidth: 0, naturalHeight: 0, dataset: {}, style: {}, children: [], firstChild: { textContent: "" },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    addEventListener(type, fn) { (handlers[type] = handlers[type] || []).push(fn); },
    removeEventListener() {},
    dispatch(type) { (handlers[type] || []).forEach((fn) => fn.call(el, { target: el, preventDefault() {} })); },
    appendChild(child) { el.children.push(child); return child; },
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

function run() {
  const elements = {};
  const get = (id) => (elements[id] = elements[id] || makeElement(id));
  const stateQueue = [];
  const storage = {};
  const document = {
    readyState: "complete", activeElement: null,
    getElementById: get,
    querySelector: () => get("__q"), querySelectorAll: () => [],
    createElement: () => makeElement("new"),
    createTextNode: (t) => ({ textContent: t }),
    addEventListener() {},
  };
  const window = { addEventListener() {}, DcvSignReview: { removeLastSign: (p) => p } };
  const ctx = {
    window, document, console, URLSearchParams, JSON, Math, Date, Promise, Set, Array, Object, String, Number,
    location: { search: "", hash: "", hostname: "127.0.0.1" },
    navigator: {}, performance: { now: () => Date.now() },
    localStorage: { getItem: (k) => storage[k] || null, setItem: (k, v) => { storage[k] = String(v); }, removeItem() {} },
    // sleep() của app dùng setTimeout: chờ ngắn thì chạy ngay ở lượt sau; hẹn giờ dài (xả câu cuối) bỏ qua.
    setTimeout: (fn, ms) => { if (ms <= 5000) setImmediate(fn); return 1; }, clearTimeout() {},
    setInterval: () => 0, clearInterval() {}, confirm: () => true, alert() {},
    fetch: async (url) => {
      if (String(url).indexOf("/web/config.json") === 0) return { ok: true, status: 200, json: async () => ({ token: "t" }) };
      if (String(url).indexOf("/web/state") === 0) {
        const s = stateQueue.shift() || { session: "s1", connected: true, frame_age_ms: 10, events: [], phrases: [] };
        return { ok: true, status: 200, json: async () => s };
      }
      return { ok: true, status: 200, json: async () => ({}) };
    },
  };
  ctx.window.document = document;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(WEB, "app.js"), "utf8"), ctx);
  return { get, push: (s) => stateQueue.push(s) };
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
  assert.ok(app.get("words").text.indexOf("Đau bụng") >= 0, "lần 1 phải hiện từ đã nhận");
  assert.strictEqual(app.get("sentence").textContent, "Đau bụng.");

  app.get("toggle").dispatch("click");          // VỀ HỘI THOẠI
  await tick(5);
  app.get("open-sign").dispatch("click");       // mở lại Ký hiệu
  await tick(20);
  assert.strictEqual(app.get("words").text, "", "mở lại: dòng từ phải trống, đang là: " + app.get("words").text);
  assert.notStrictEqual(app.get("sentence").textContent, "Đau bụng.", "mở lại: câu phiên dịch cũ còn hiện");

  // Câu muộn của cụm đang dở từ lần trước không được hiện ở lần mới.
  app.push(state([{ cursor: 5, event_id: "s1:5", phrase: 2, kind: "sentence", text: "Nguy hiểm.", words: ["Nguy hiểm"], source: "gemini", age_ms: 10 }]));
  await tick(20);
  assert.notStrictEqual(app.get("sentence").textContent, "Nguy hiểm.", "câu muộn của lần trước lọt vào lần mới");

  // Ký mới ở lần mở lại vẫn hiện bình thường.
  app.push(state([{ cursor: 6, event_id: "s1:6", phrase: 3, kind: "word", text: "Gọi điện", age_ms: 10 }]));
  await tick(20);
  assert.strictEqual(app.get("words").text, "Gọi điện");
  console.log("PASS web_sign_reset");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.message); process.exit(1); });
