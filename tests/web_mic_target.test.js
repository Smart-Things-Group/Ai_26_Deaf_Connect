// Chạy: node jetson/tests/web_mic_target.test.js
// Mic ở màn Chữ -> Ký hiệu: chữ chỉ vào ô nhập, không tự ký, không lọt vào Hội thoại (kể cả kết quả về trễ).
// Chạy app.js và avatar.js thật trong DOM giả lập; DcvMic, cầu DeafSpeech và dịch vụ trình duyệt là bản giả.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const WEB = path.join(__dirname, "..", "web");

function makeElement(id) {
  const handlers = {}, attributes = {};
  return {
    id, hidden: false, value: "", textContent: "", className: "", disabled: false, dataset: {}, style: {}, children: [],
    firstChild: { textContent: "" }, parentNode: { hidden: false },
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    addEventListener(type, fn) { (handlers[type] = handlers[type] || []).push(fn); }, removeEventListener() {},
    dispatch(type, event) { (handlers[type] || []).forEach((fn) => fn.call(this, Object.assign({ target: this, preventDefault() {} }, event))); },
    appendChild(child) { this.children.push(child); return child; }, append(...kids) { this.children.push(...kids); }, insertBefore() {}, focus() {}, blur() {}, scrollIntoView() {},
    querySelector() { return makeElement("q"); }, querySelectorAll() { return []; },
    setAttribute(k, v) { attributes[k] = String(v); }, getAttribute(k) { return k in attributes ? attributes[k] : null; }, removeAttribute(k) { delete attributes[k]; },
  };
}

function run(options = {}) {
  const elements = {}, storage = {}, requests = [], spoken = [], mics = [], native = { started: 0, stopped: 0 }, recognizers = [];
  const get = (id) => (elements[id] = elements[id] || makeElement(id));
  const document = { readyState: "complete", activeElement: null, hidden: false, getElementById: get, querySelector: () => get("__q"),
    querySelectorAll: () => [], createElement: () => makeElement("new"), createTextNode: (t) => ({ textContent: t }), addEventListener() {} };
  const window = { addEventListener() {}, isSecureContext: true, DcvSignReview: { removeLastSign: (p) => p } };
  if (options.native) window.DeafSpeech = { start() { native.started++; }, stop() { native.stopped++; }, status: () => "{}" };
  else if (options.browser) window.SpeechRecognition = function () { recognizers.push(this); this.start = () => {}; this.stop = () => {}; this.abort = () => {}; };
  else window.DcvMic = { start(on) {
    const mic = { on, stopped: 0, finish: null };
    const done = new Promise((r) => { mic.finish = r; });
    mics.push(mic);
    return { stop() { mic.stopped++; return done; } };
  } };
  const ctx = {
    window, document, console, URLSearchParams, JSON, Math, Date, Promise, Set, Array, Object, String, Number,
    Audio: function () { this.play = () => Promise.resolve(); }, URL: { createObjectURL: () => "blob:x", revokeObjectURL() {} },
    location: { search: "", hash: "", hostname: "127.0.0.1" }, navigator: { mediaDevices: {} }, performance: { now: () => Date.now() },
    localStorage: { getItem: (k) => storage[k] || null, setItem: (k, v) => { storage[k] = String(v); }, removeItem() {} },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    setTimeout: () => 1, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, confirm: () => true, alert() {},
    fetch: async (url, opts) => {
      requests.push(String(url));
      if (String(url) === "/v1/voice/say") spoken.push(JSON.parse(opts.body).text);
      if (String(url) === "/web/features.json") return { ok: true, status: 200, json: async () => ({ extras: true, offline_stt: !options.browser }) };
      if (String(url) === "/v1/signs/gloss") return { ok: true, status: 200, json: async () => options.signs ? { status: "ok", signs: [{ code: "K1", meaning: "Tôi" }] } : { status: "reject", word: null, reason: "x" } };
      return { ok: true, status: 200, json: async () => ({}) };
    },
  };
  vm.createContext(ctx);
  ["app.js", "avatar.js"].forEach((name) => vm.runInContext(fs.readFileSync(path.join(WEB, name), "utf8"), ctx));
  const turns = () => JSON.parse(storage.dcv_web_conversations_v1 || '{"sessions":[]}').sessions.flatMap((s) => s.turns.map((t) => t.text));
  const sessions = () => JSON.parse(storage.dcv_web_conversations_v1).sessions;
  return { get, window, sessions, spoken, mics, native, recognizers, turns, signed: () => requests.filter((u) => u === "/v1/signs/gloss").length };
}
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(setImmediate); };
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test("lời nói vào ô nhập, nối tiếp chữ đã có, chỉ ký khi bấm Ký", async () => {
  const app = run();
  app.get("home-avatar").dispatch("click");
  app.get("avatar-text").value = "Tôi là bác sĩ";
  app.get("avatar-mic").dispatch("click"); await settle();
  assert.strictEqual(app.mics.length, 1);
  assert.strictEqual(app.get("avatar-mic").getAttribute("aria-pressed"), "true");
  assert.strictEqual(app.get("avatar-sign").disabled, true, "đang nghe thì chưa ký được");
  app.mics[0].on.ready(); app.mics[0].on.text("tôi giúp đỡ");
  assert.strictEqual(app.get("avatar-text").value, "Tôi là bác sĩ tôi giúp đỡ");
  app.get("avatar-text").dispatch("keydown", { key: "Enter" }); await settle();
  assert.strictEqual(app.signed(), 0, "Enter khi đang nghe không được ký");
  app.get("avatar-mic").dispatch("click");
  assert.strictEqual(app.mics[0].stopped, 1);
  assert.strictEqual(app.get("avatar-sign").disabled, true, "đang chốt câu cuối thì chưa ký được");
  app.mics[0].on.text("bác sĩ"); app.mics[0].finish(); await settle();
  assert.strictEqual(app.get("avatar-text").value, "Tôi là bác sĩ tôi giúp đỡ bác sĩ");
  assert.strictEqual(app.get("avatar-sign").disabled, false);
  assert.strictEqual(app.signed(), 0);
  assert.deepStrictEqual(app.turns(), []);
  app.get("avatar-form").dispatch("submit"); await settle();
  assert.strictEqual(app.signed(), 1);
});
test("rời màn thì dừng Mic và bỏ kết quả về trễ", async () => {
  const app = run();
  app.get("home-avatar").dispatch("click");
  app.get("avatar-mic").dispatch("click"); await settle();
  app.get("avatar-back").dispatch("click");
  assert.strictEqual(app.mics[0].stopped, 1);
  app.get("home-avatar").dispatch("click");      // mở lại trước khi kết quả cũ về
  app.mics[0].on.text("câu cũ"); app.mics[0].finish(); await settle();
  assert.strictEqual(app.get("avatar-text").value, "");
  assert.deepStrictEqual(app.turns(), []);
  assert.strictEqual(app.get("avatar-sign").disabled, false);
  app.get("avatar-mic").dispatch("click"); await settle();
  app.mics[1].on.text("câu mới");
  assert.strictEqual(app.get("avatar-text").value, "câu mới");
});
test("lỗi dừng Mic: báo tại màn này, kết quả sau lỗi không vào Hội thoại", async () => {
  const app = run();
  app.get("home-avatar").dispatch("click");
  app.get("avatar-mic").dispatch("click"); await settle();
  app.mics[0].on.error("Mic đã bị ngắt.", true);
  assert.strictEqual(app.get("avatar-mic-status").textContent, "Mic đã bị ngắt.");
  assert.strictEqual(app.get("avatar-sign").disabled, false);
  app.mics[0].on.text("ho");
  assert.strictEqual(app.get("avatar-text").value, "ho");
  assert.deepStrictEqual(app.turns(), []);
});
test("quá 300 ký tự thì giữ chữ cũ và báo", async () => {
  const app = run();
  app.get("home-avatar").dispatch("click");
  app.get("avatar-text").value = "a".repeat(298);
  app.get("avatar-mic").dispatch("click"); await settle();
  app.mics[0].on.text("khó thở"); app.mics[0].on.ready();
  assert.strictEqual(app.get("avatar-text").value, "a".repeat(298));
  assert.ok(/300/.test(app.get("avatar-mic-status").textContent));
});
test("app Android (DeafSpeech) và dịch vụ trình duyệt cũng vào ô nhập", async () => {
  const app = run({ native: true });
  app.get("home-avatar").dispatch("click");
  app.get("avatar-mic").dispatch("click"); await settle();
  assert.strictEqual(app.native.started, 1);
  app.window.deafNativeSpeech.onPartial("khó");
  app.window.deafNativeSpeech.onFinal("khó thở");
  app.get("avatar-mic").dispatch("click");
  app.window.deafNativeSpeech.onFinal("nguy hiểm");
  assert.strictEqual(app.get("avatar-text").value, "khó thở nguy hiểm");
  assert.deepStrictEqual(app.turns(), []);
  const web = run({ browser: true });
  web.get("home-avatar").dispatch("click");
  web.get("avatar-mic").dispatch("click"); await settle();
  assert.strictEqual(web.recognizers.length, 1);
  web.recognizers[0].onresult({ resultIndex: 0, results: [Object.assign([{ transcript: "đau bụng" }], { isFinal: true })] });
  assert.strictEqual(web.get("avatar-text").value, "đau bụng");
  assert.deepStrictEqual(web.turns(), []);
});
test("Mic ở Hội thoại vẫn lưu thành lượt nói", async () => {
  const app = run();
  app.get("open-conversation").dispatch("click");
  app.get("open-mic").dispatch("click"); await settle();
  app.mics[0].on.text("Chào bạn");
  assert.deepStrictEqual(app.turns(), ["Chào bạn"]);
  assert.strictEqual(app.get("avatar-text").value, "");
});

// ---------- Trò chuyện nhanh trên một máy (29-12-2026) ----------
const roles = (app) => app.sessions()[0].turns.map((t) => t.role + ":" + t.text);
function type(app, button, text) {
  app.get(button).dispatch("click");
  app.get("text-draft").value = text; app.get("text-draft").dispatch("input");
  app.get("commit-text").dispatch("click");
}
test("mỗi người một nút gõ: câu của người Điếc được đọc to, câu người đối diện được nhân vật 3D ký", async () => {
  const app = run({ signs: true }); await settle();
  app.get("open-conversation").dispatch("click");
  type(app, "open-text", "Cho tôi hỏi"); await settle();
  assert.deepStrictEqual(app.spoken, ["Cho tôi hỏi"]);
  assert.strictEqual(app.signed(), 0, "câu của chính mình không tự ký lại");
  app.get("talk-avatar").hidden = true;
  type(app, "open-partner-text", "Tôi giúp đỡ bạn"); await settle();
  assert.deepStrictEqual(roles(app), ["me:Cho tôi hỏi", "partner:Tôi giúp đỡ bạn"]);
  assert.deepStrictEqual(app.spoken, ["Cho tôi hỏi"], "lời người đối diện không cần đọc lại");
  assert.strictEqual(app.get("talk-avatar").hidden, false);
  app.get("talk-avatar-close").dispatch("click");
  type(app, "open-partner-text", "Tôi hiểu"); await settle();
  assert.strictEqual(app.get("talk-avatar").hidden, true, "đã đóng thì không tự mở lại");
});
test("câu người đối diện không ký được: không mở khung nhân vật, chữ vẫn hiện", async () => {
  const app = run(); await settle();
  app.get("open-conversation").dispatch("click"); app.get("talk-avatar").hidden = true;
  type(app, "open-partner-text", "Bạn tên gì?"); await settle();
  assert.strictEqual(app.get("talk-avatar").hidden, true);
  assert.deepStrictEqual(app.turns(), ["Bạn tên gì?"]);
});
test("câu đang gõ dở của hai người không lẫn nhau", async () => {
  const app = run(); app.get("open-conversation").dispatch("click");
  app.get("open-text").dispatch("click"); app.get("text-draft").value = "của tôi"; app.get("text-draft").dispatch("input");
  app.get("open-partner-text").dispatch("click");
  assert.strictEqual(app.get("text-draft").value, "");
  app.get("text-draft").value = "của họ"; app.get("text-draft").dispatch("input");
  app.get("open-text").dispatch("click");
  assert.strictEqual(app.get("text-draft").value, "của tôi");
});
test("tắt tự đọc to thì câu gõ không phát tiếng", async () => {
  const app = run(); app.get("open-conversation").dispatch("click"); app.get("auto-speak").dispatch("click");
  type(app, "open-text", "Xin chào"); await settle();
  assert.deepStrictEqual(app.spoken, []);
});
test("Chữ → Ký hiệu: đưa câu sang Trò chuyện nhanh là lời người đối diện", async () => {
  const app = run({ signs: true }); await settle();
  app.get("home-avatar").dispatch("click"); app.get("avatar-text").value = "Tôi giúp đỡ bạn"; app.get("avatar-form").dispatch("submit"); await settle();
  app.get("avatar-to-chat").dispatch("click"); await settle();
  assert.deepStrictEqual(roles(app), ["partner:Tôi giúp đỡ bạn"]);
  assert.strictEqual(app.get("conversation-page").hidden, false);
});
test("Lịch sử: kết thúc rồi trò chuyện tiếp đúng cuộc cũ; thanh dưới chỉ ở Trang chủ, lĩnh vực, Lịch sử", async () => {
  const app = run(); assert.strictEqual(app.get("tab-bar").hidden, false);
  app.get("open-conversation").dispatch("click"); assert.strictEqual(app.get("tab-bar").hidden, true);
  type(app, "open-text", "một"); app.get("end-conversation").dispatch("click");
  assert.strictEqual(app.get("tab-bar").hidden, false);
  assert.strictEqual(app.sessions()[0].lifecycle, "complete");
  const more = app.get("history-list").children[0]; assert.ok(more, "phải có thẻ lịch sử");
  const find = (el) => el.textContent === "Trò chuyện tiếp" ? el : (el.children || []).map(find).find(Boolean);
  find(more).onclick(); type(app, "open-text", "hai");
  assert.strictEqual(app.sessions().length, 1);
  assert.deepStrictEqual(app.turns(), ["một", "hai"]);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log("PASS " + name); } catch (error) { failed++; console.log("FAIL " + name + "\n  " + error.message); }
  }
  process.exit(failed ? 1 : 0);
})();
