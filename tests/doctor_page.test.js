// Chạy: node jetson/tests/doctor_page.test.js
// Trang người nghe (/tro-chuyen, 22 và 29-12-2026): vào phiên bằng mã QR hoặc mã 4 số, gõ chữ / Mic, camera quay người ký, xem trước phần avatar ký được, dòng thời gian, đọc câu ký.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const WEB = path.join(__dirname, "..", "web");

function makeElement(tag, id) {
  const handlers = {};
  const set = new Set();
  const el = {
    tag, id, hidden: false, value: "", className: "", disabled: false, dataset: {}, style: {}, children: [], title: "",
    classList: { add: (c) => set.add(c), remove: (c) => set.delete(c), toggle: (c, on) => (on ? set.add(c) : set.delete(c)), contains: (c) => set.has(c) },
    addEventListener(type, fn) { (handlers[type] = handlers[type] || []).push(fn); },
    removeEventListener() {},
    dispatch(type) { (handlers[type] || []).forEach((fn) => fn.call(el, { target: el, preventDefault() {}, key: "" })); },
    appendChild(child) { el.children.push(child); child.parentNode = el; return child; },
    append(...kids) { kids.forEach((k) => el.appendChild(typeof k === "string" ? { textContent: k, children: [] } : k)); },
    prepend(child) { el.children.unshift(child); child.parentNode = el; return child; },
    insertBefore(child, ref) { const i = el.children.indexOf(ref); el.children.splice(i < 0 ? el.children.length : i, 0, child); child.parentNode = el; return child; },
    remove() { if (el.parentNode) el.parentNode.children = el.parentNode.children.filter((c) => c !== el); },
    focus() {}, scrollIntoView() {}, setAttribute() {}, removeAttribute() {},
    querySelector() { return null; }, querySelectorAll() { return []; },
    set innerHTML(v) { el.children = []; },
  };
  let text = "";
  Object.defineProperty(el, "textContent", { get() { return text; }, set(v) { text = String(v); el.children = []; } });
  return el;
}
const textOf = (el) => (el.children && el.children.length ? el.children.map(textOf).join(" ") : el.textContent || "");

function run(opts) {
  const elements = {};
  const get = (id) => (elements[id] = elements[id] || makeElement("div", id));
  const session = Object.assign({}, opts.session || {});
  const log = [];
  const spoken = [], synth = [], cloudSay = [];
  const server = Object.assign({
    join: () => ({ status: 200, body: { room: "r1", doctor_token: "D", seq: 0, area: "health" } }),
    views: [],
    voice: () => ({ status: 200 }),
    preview: (text) => ({ signs: [], missing: text.split(" "), total: 1, covered: 0, blocked: null, catalog: null }),
  }, opts.server || {});
  let seq = 0;
  const document = {
    readyState: "complete", body: makeElement("body", "body"),
    getElementById: get, querySelector: () => null, querySelectorAll: () => [],
    createElement: (tag) => makeElement(tag, ""), createTextNode: (t) => ({ textContent: t, children: [] }), addEventListener() {},
  };
  const voices = opts.voices || [{ lang: "vi-VN", name: "máy", localService: true }];
  const window = { addEventListener() {}, crypto: require("crypto").webcrypto, speechSynthesis: { speak: (u) => synth.push(u.text), cancel() {}, getVoices: () => voices } };
  window.SpeechSynthesisUtterance = function (t) { this.text = t; };
  const respond = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body, blob: async () => ({}), headers: { get: () => null } });
  const ctx = {
    window, document, console, JSON, Math, Date, Promise, Set, Map, Array, Object, String, Number,
    SpeechSynthesisUtterance: window.SpeechSynthesisUtterance,
    Audio: function () { this.play = () => { setTimeout(() => this.onended && this.onended(), 1); return Promise.resolve(); }; },
    URL: { createObjectURL: () => "blob:x", revokeObjectURL() {} },
    location: { pathname: "/tro-chuyen", search: "", hash: opts.hash || "", hostname: "192.168.50.1" },
    navigator: {},
    sessionStorage: { getItem: (k) => (k in session ? session[k] : null), setItem: (k, v) => { session[k] = String(v); }, removeItem: (k) => { delete session[k]; } },
    setTimeout: (fn, ms) => { if (ms <= 5000) setImmediate(fn); return 1; }, clearTimeout() {}, setInterval: () => 0, clearInterval() {},
    confirm: (q) => { log.push({ confirm: q }); return opts.confirm !== false; },
    fetch: async (url, o) => {
      const method = (o && o.method) || "GET", body = o && o.body ? JSON.parse(o.body) : null;
      log.push({ method, url: String(url), body, headers: (o && o.headers) || {} });
      await new Promise((r) => setTimeout(r, 3));
      const u = String(url);
      if (u === "/web/features.json") return respond(200, { extras: true, offline_voice: true, offline_stt: false });
      if (u.indexOf("/v1/consult/phrases") === 0) return respond(200, { phrases: [{ code: "TN01", group: "Chung", stage: "tiếp nhận", say: "Xin chào, tôi là bác sĩ." },
                                                                             { code: "TN02", group: "Chung", stage: "tiếp nhận", say: "Bạn tên là [tên], đúng không?" },
                                                                             { code: "TC12", group: "TH", stage: "triệu chứng", say: "Bạn có đau bụng không?" },
                                                                             { code: "TC01", group: "Chung", stage: "triệu chứng", say: "Bạn có sốt không?" },
                                                                             { code: "TS01", group: "Chung", stage: "tiền sử", say: "Bạn có dị ứng thuốc không?" },
                                                                             { code: "VT03", group: "Chung", stage: "vị trí, thời gian, mức độ", say: "Bạn bị từ khi nào?" },
                                                                             { code: "HD01", group: "Chung", stage: "hướng dẫn khi khám", say: "Bạn nằm xuống giường." }] });
      if (u === "/v1/consult/join") { const r = server.join(body); return respond(r.status, r.body); }
      if (u === "/v1/consult/preview") return respond(200, server.preview(body.text));
      if (u === "/v1/consult/end") return respond(200, { status: "closed" });
      if (u === "/v1/voice/say") { cloudSay.push(body.text); return respond(200, {}); }
      if (u === "/v1/voice/offline") { spoken.push(body.text); const r = server.voice(body.text); return respond(r.status, {}); }
      if (u === "/v1/consult/events" && method === "POST" && server.postDelay) await new Promise((r) => setTimeout(r, server.postDelay));
      if (u === "/v1/consult/events" && method === "POST") return respond(200, { seq: ++seq + 100 });
      if (u.indexOf("/v1/consult/events") === 0) {
        const v = server.views.shift();
        await new Promise((r) => setTimeout(r, 10));
        return respond(200, v || { room: "r1", seq: 0, reset: false, open: true, events: [], peers: { doctor: true, patient: true }, camera: false });
      }
      return respond(404, { error: "not_found" });
    },
  };
  ctx.window.document = document;
  // Camera giả: test tự gọi h.sentence / h.words / h.closed như partner_camera.js.
  const camera = { on: false, h: null };
  if (opts.camera) window.DcvPartnerCamera = { create(h) { camera.h = h; return { supported: () => true, isOn: () => camera.on,
    open() { camera.on = true; }, close() { camera.on = false; }, drop() { camera.on = false; }, flip: async () => true }; } };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(WEB, "consult.js"), "utf8"), ctx);
  vm.runInContext(fs.readFileSync(path.join(WEB, "doctor.js"), "utf8"), ctx);
  return { get, log, spoken, synth, cloudSay, server, camera, body: document.body,  posts: (kind) => log.filter((r) => r.method === "POST" && r.url === "/v1/consult/events" && (!kind || r.body.kind === kind)).map((r) => r.body) };
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const view = (seq, events, extra) => Object.assign({ room: "r1", seq, reset: false, open: true, events, peers: { doctor: true, patient: true } }, extra || {});

async function qrKeyJoinsAtOnceAndIsRemovedFromAddress() {
  const app = run({ hash: "#k=abcDEF123_-xyz" });
  await wait(300);
  assert.deepStrictEqual(app.log.filter((r) => r.url === "/v1/consult/join").map((r) => r.body.key), ["abcDEF123_-xyz"]);
  assert.strictEqual(app.get("room-screen").hidden, false, "quét mã là vào thẳng cuộc trò chuyện");
  assert.strictEqual(app.get("start-screen").hidden, true);
  assert.strictEqual(app.get("room-title").textContent, "Khám với bác sĩ");
  assert.ok(textOf(app.get("phrases")).indexOf("Xin chào, tôi là bác sĩ.") >= 0, "có câu nhanh");
  assert.ok(/history\.replaceState\(null, "", location\.pathname/.test(fs.readFileSync(path.join(WEB, "doctor.js"), "utf8")), "xóa khóa khỏi thanh địa chỉ");
}

async function computerJoinsWithFourDigits() {
  const app = run({ server: { join: (b) => (b.code === "4821" ? { status: 200, body: { room: "r1", doctor_token: "D", seq: 0, area: "police" } } : { status: 403, body: { error: "code_wrong" } }) } });
  await wait(30);
  assert.strictEqual(app.get("start-screen").hidden, false, "không có mã QR: hỏi mã 4 số");
  assert.strictEqual(app.get("room-screen").hidden, true);
  const type = (v) => { app.get("code-input").value = v; app.get("code-input").dispatch("input"); };
  type("48");
  await wait(20);
  assert.ok(!app.log.some((r) => r.url === "/v1/consult/join"), "chưa đủ 4 số thì chưa gửi");
  type("1111");
  await wait(60);
  assert.ok(/chưa đúng|không đúng|sai/i.test(app.get("start-note").textContent), app.get("start-note").textContent);
  assert.strictEqual(app.get("code-input").value, "");
  type("4821");
  await wait(200);
  assert.strictEqual(app.get("room-screen").hidden, false);
  assert.strictEqual(app.get("room-title").textContent, "Trình báo công an");
  assert.ok(app.log.some((r) => r.url === "/v1/consult/phrases?area=police"));
  const used = run({ hash: "#k=usedusedused", server: { join: () => ({ status: 403, body: { error: "key_used" } }) } });
  await wait(80);
  assert.strictEqual(used.get("start-screen").hidden, false);
  assert.ok(used.get("start-note").textContent.length > 10, "mã đã dùng: nói rõ phải làm gì");
}

// 29-12: người nghe quay người ký bằng máy của mình. Câu nhận được vào phiên như lời người ký; đóng camera khi câu còn đang ghép
// thì câu đó vẫn được gửi trước, rồi mới báo tắt camera.
async function cameraSendsSignsAndClosesAfterLastSentence() {
  const app = run({ camera: true, session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0, area: "health" }) } });
  await wait(60);
  app.get("open-camera").dispatch("click");
  await wait(60);
  assert.deepStrictEqual(app.posts("camera").map((b) => b.on), [true]);
  assert.strictEqual(app.get("camera-view").hidden, false);
  app.camera.h.words(["Tôi", "Đau bụng"]);
  await new Promise((r) => setTimeout(r, 60));
  app.camera.h.words(["Tôi", "Đau bụng"], true);
  assert.strictEqual(app.get("cam-status").textContent, "Đang ghép thành câu…");
  assert.strictEqual(app.get("cam-caption").classList.contains("waiting"), true);
  await new Promise((r) => setTimeout(r, 60));
  assert.strictEqual(app.get("cam-text").textContent, "Tôi · Đau bụng", "phụ đề các từ đang ký");
  app.get("cam-close").dispatch("click");
  assert.strictEqual(app.get("camera-view").hidden, true);
  for (let i = 0; i < 4; i++) app.server.views.push(view(1, [], { camera: true }));   // server vẫn ghi camera đang bật
  await wait(120);
  assert.deepStrictEqual(app.posts("camera").map((b) => b.on), [true], "câu còn đang ghép: chưa báo tắt");
  app.camera.h.words([]);
  app.camera.h.sentence({ id: "p1:2", text: "Tôi đau bụng.", words: ["Tôi", "Đau bụng"] });
  app.camera.h.closed();
  await wait(80);
  // Báo tắt có thể lặp lại khi server chưa kịp ghi (server bỏ qua lần trùng); thứ tự mới là điều cần đúng.
  assert.deepStrictEqual(app.posts().map((b) => b.kind + (b.kind === "camera" ? ":" + b.on : "")).filter((k, i, all) => k !== "live" && k !== all[i - 1]), ["camera:true", "sign", "camera:false"]);
  assert.deepStrictEqual(app.posts("live").map((b) => [b.words.length, b.waiting]).slice(0, 2), [[2, false], [2, true]], "báo máy người ký từ đã nhận và lúc đang ghép câu");
  assert.deepStrictEqual(app.posts("sign").map((b) => [b.ref, b.text, b.words]), [["p1:2", "Tôi đau bụng.", ["Tôi", "Đau bụng"]]]);
  // Tải lại trang khi server còn ghi camera bật: báo tắt để camera máy người ký chạy lại.
  const again = run({ camera: true, session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 3, area: "health" }) } });
  again.server.views.push(view(3, [], { camera: true }));
  await wait(120);
  assert.deepStrictEqual(again.posts("camera").map((b) => b.on), [false]);
}

async function captionFollowsSignerConfirmation() {
  const app = run({ camera: true, session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0, area: "police" }) } });
  const sign = { seq: 4, kind: "sign", from: "patient", via: "partner", age_ms: 10, ref: "e1", text: "Tôi cần giúp đỡ.", words: [], status: "unconfirmed" };
  app.server.views.push(view(4, [sign], { area: "police" }));
  await wait(120);
  assert.deepStrictEqual([app.get("cam-text").textContent, app.get("cam-status").textContent], ["Tôi cần giúp đỡ.", "Chờ người dân xác nhận"]);
  app.server.views.push(view(5, [{ seq: 5, kind: "sign_status", from: "patient", age_ms: 10, sign: 4, value: "confirmed" }], { area: "police" }));
  await wait(120);
  assert.strictEqual(app.get("cam-status").textContent, "Đã xác nhận");
}

async function sendUsesSignModeAndTextOnly() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 1 }) } });
  await wait(60);
  assert.strictEqual(app.get("room-screen").hidden, false, "có phiên đã lưu: vào thẳng màn khám");
  app.get("message-text").value = "Bạn đau bụng ở đâu?";
  app.get("send-sign").dispatch("click");
  await wait(60);
  app.get("message-text").value = "Chờ một chút";
  app.get("send-text").dispatch("click");
  await wait(60);
  assert.deepStrictEqual(app.posts("message").map((b) => [b.text, b.mode]), [["Bạn đau bụng ở đâu?", "sign"], ["Chờ một chút", "text"]]);
  assert.strictEqual(app.get("message-text").value, "", "gửi xong thì xóa ô nhập");
  app.get("send-sign").dispatch("click");
  await wait(30);
  assert.strictEqual(app.posts("message").length, 2, "ô trống thì không gửi");
}

async function hintShownWhenPreviewCoversLessThanHalf() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 1 }) },
    server: { preview: () => ({ signs: [{ code: "K10", meaning: "Đau bụng" }], missing: ["bạn", "ở", "đâu"], total: 4, covered: 1, blocked: null, catalog: null }) } });
  await wait(40);
  app.get("message-text").value = "Bạn đau bụng ở đâu?";
  app.get("message-text").dispatch("input");
  await wait(60);
  assert.strictEqual(app.get("hint").hidden, false);
  assert.strictEqual(app.get("hint").textContent, "Chỉ ký được 1/4 từ. Nên bấm Chỉ gửi chữ.");
  assert.ok(textOf(app.get("preview")).indexOf("Đau bụng") >= 0, "xem trước: từ avatar ký");
  assert.ok(textOf(app.get("preview")).indexOf("bạn, ở, đâu") >= 0, "xem trước: từ chưa có ký hiệu");
  const blocked = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 1 }) },
    server: { preview: () => ({ signs: [], missing: ["không", "nguy hiểm"], total: 2, covered: 1, blocked: "Câu có câu phủ định «không»: chỉ gửi chữ.", catalog: null }) } });
  await wait(40);
  blocked.get("message-text").value = "Không nguy hiểm";
  blocked.get("message-text").dispatch("input");
  await wait(60);
  assert.ok(textOf(blocked.get("preview")).indexOf("chỉ gửi chữ") >= 0, "câu bị chặn: báo chỉ gửi chữ");
}

async function newSignSpokenOnceAndFallsBackOn429() {
  let busy = false;
  const app = run({ session: { dcv_doctor_sound: "on", dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) },
    server: { voice: () => ({ status: busy ? 429 : 200 }) } });
  const sign = { seq: 4, kind: "sign", from: "patient", age_ms: 10, ref: "e1", text: "Tôi đau bụng.", words: ["Đau bụng"], status: "unconfirmed" };
  app.server.views.push(view(4, [sign]));
  app.server.views.push(view(4, [sign], { reset: true }));
  await wait(400);
  assert.deepStrictEqual(app.spoken, ["Tôi đau bụng."], "câu ký mới đọc đúng một lần");
  assert.ok(textOf(app.get("timeline")).indexOf("Chưa xác nhận") >= 0);
  busy = true;
  app.server.views.push(view(5, [Object.assign({}, sign, { seq: 5, text: "Tôi cần giúp đỡ." })]));
  await wait(400);
  assert.deepStrictEqual(app.synth, ["Tôi cần giúp đỡ."], "giọng server bận (429): đọc bằng giọng trình duyệt");
}

async function oldSignAfterReloadNotSpoken() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 6 }) } });
  app.server.views.push(view(6, [{ seq: 6, kind: "sign", from: "patient", age_ms: 10, ref: "e1", text: "Câu cũ.", words: [], status: "unconfirmed" }]));
  await wait(150);
  assert.deepStrictEqual(app.spoken, [], "tải lại trang: không đọc lại câu đã xử lý");
  assert.ok(textOf(app.get("timeline")).indexOf("Câu cũ.") >= 0, "nhưng vẫn hiện trong dòng thời gian");
}

async function signStatusUpdatesSameTimelineItem() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  app.server.views.push(view(4, [{ seq: 4, kind: "sign", from: "patient", age_ms: 10, ref: "e1", text: "Tôi đau bụng.", words: [], status: "unconfirmed" }]));
  await wait(300);
  const count = app.get("timeline").children.length;
  app.server.views.push(view(5, [{ seq: 5, kind: "sign_status", from: "patient", age_ms: 10, sign: 4, value: "confirmed" }]));
  await wait(300);
  assert.strictEqual(app.get("timeline").children.length, count, "trạng thái câu ký sửa đúng mục cũ");
  const text = textOf(app.get("timeline"));
  assert.ok(text.indexOf("Đã xác nhận") >= 0 && text.indexOf("Chưa xác nhận") < 0, text);
  app.server.views.push(view(6, [{ seq: 6, kind: "sign_status", from: "patient", age_ms: 10, sign: 4, value: "edited", text: "Tôi đau bụng nhiều." }]));
  await wait(300);
  assert.ok(textOf(app.get("timeline")).indexOf("Đã sửa: Tôi đau bụng nhiều.") >= 0);
}

async function endAsksForConfirmationThenReturnsToCodeScreen() {
  const no = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 1 }) }, confirm: false });
  await wait(40);
  no.get("end-room").dispatch("click");
  await wait(40);
  assert.ok(no.log.some((r) => r.confirm), "phải hỏi xác nhận");
  assert.ok(!no.log.some((r) => r.url === "/v1/consult/end"), "không đồng ý thì không kết thúc");
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 1 }) } });
  await wait(40);
  app.get("end-room").dispatch("click");
  await wait(80);
  assert.ok(app.log.some((r) => r.url === "/v1/consult/end"));
  assert.strictEqual(app.get("start-screen").hidden, false, "về màn nhập mã");
  assert.strictEqual(app.get("room-screen").hidden, true);
}

// 23-12: dòng thời gian đọc như biên bản khám: có giờ, chữ cho bác sĩ (không "Avatar", "BN:"), nút Đọc lại có chữ, giờ bắt đầu phiên.
async function timelineShowsTimesAndPlainStatus() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  const now = Date.now();
  const hhmm = (ms) => { const d = new Date(ms); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
  app.server.views.push(view(5, [
    { seq: 1, kind: "partner_joined", from: "server", age_ms: 300000 },
    { seq: 2, kind: "message", from: "doctor", age_ms: 60000, text: "Bạn đau bụng ở đâu?", mode: "sign",
      gloss: { signs: [{ code: "K10", meaning: "Đau bụng" }], missing: ["bạn", "ở", "đâu"], total: 4, covered: 1, blocked: null, catalog: null } },
    { seq: 3, kind: "avatar", from: "patient", age_ms: 50000, message: 2, state: "done", index: 0, count: 1 },
    { seq: 4, kind: "ack", from: "patient", age_ms: 40000, message: 2, value: "understood" },
    { seq: 5, kind: "sign", from: "patient", age_ms: 10, ref: "e1", text: "Tôi đau bụng.", words: [], status: "unconfirmed" },
  ]));
  await wait(400);
  const text = textOf(app.get("timeline"));
  assert.ok(text.indexOf(hhmm(now - 60000)) >= 0, "mỗi mục có giờ: " + text);
  assert.ok(text.indexOf("Bắt đầu trò chuyện · " + hhmm(now - 300000)) >= 0, text);
  assert.ok(!/Avatar|BN:/.test(text), "không dùng chữ kỹ thuật: " + text);
  assert.ok(text.indexOf("Người bệnh đã hiểu") >= 0, text);
}

// Câu bệnh nhân là nội dung khám: chỉ đọc bằng giọng trên máy (/v1/voice/offline, không rơi sang NOVA/Edge),
// lỗi thì chỉ dùng giọng trình duyệt chạy trên máy (localService), không có thì không đọc (rà soát bảo mật 23-12).
async function patientSpeechNeverLeavesTheNetwork() {
  const sign = { seq: 4, kind: "sign", from: "patient", age_ms: 10, ref: "e1", text: "Tôi đau bụng.", words: [], status: "unconfirmed" };
  const app = run({ session: { dcv_doctor_sound: "on", dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) },
    server: { voice: () => ({ status: 503 }) }, voices: [{ lang: "vi-VN", name: "Google tiếng Việt", localService: false }] });
  app.server.views.push(view(4, [sign]));
  await wait(400);
  assert.deepStrictEqual(app.cloudSay, [], "không gọi /v1/voice/say (có thể rơi sang giọng cloud)");
  assert.deepStrictEqual(app.spoken, ["Tôi đau bụng."], "đọc bằng giọng trên máy");
  assert.deepStrictEqual(app.synth, [], "giọng trình duyệt qua mạng: không dùng");
  assert.ok(app.get("composer-status").textContent.toLowerCase().indexOf("chưa phát được tiếng") >= 0, app.get("composer-status").textContent);
}

// 23-12 (yêu cầu chủ dự án): mọi thứ bệnh nhân gửi đều có tiếng ở máy bác sĩ: câu ký, câu nhanh, triệu chứng,
// phản hồi Đã hiểu / Chưa hiểu / Xin ký lại. Mỗi sự kiện đọc một lần; tải lại trang không đọc lại.
async function everythingFromPatientIsSpokenOnce() {
  const app = run({ session: { dcv_doctor_sound: "on", dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  const events = [
    { seq: 1, kind: "message", from: "doctor", age_ms: 10, text: "Bạn đau ở đâu?", mode: "text" },
    { seq: 2, kind: "phrase", from: "patient", age_ms: 10, text: "Tôi cần đi vệ sinh." },
    { seq: 3, kind: "symptoms", from: "patient", age_ms: 10, items: [{ place: "Bụng", label: "Đau", text: "Tôi bị đau ở bụng." }, { place: "", label: "", text: "Tôi bị sốt." }] },
    { seq: 4, kind: "ack", from: "patient", age_ms: 10, message: 1, value: "not_understood" },
  ];
  app.server.views.push(view(4, events));
  app.server.views.push(view(4, events, { reset: true }));
  await wait(500);
  assert.deepStrictEqual(app.spoken, ["Tôi cần đi vệ sinh.", "Tôi bị đau ở bụng. Tôi bị sốt.", "Người bệnh chưa hiểu."]);
  const text = textOf(app.get("timeline"));
  assert.ok(text.indexOf("Câu nhanh") >= 0 && text.indexOf("Tôi cần đi vệ sinh.") >= 0, text);
}

// Bác sĩ tắt âm thanh: không tự đọc nữa, nút Đọc lại vẫn đọc. Trạng thái giữ trong tab.
async function soundToggleStopsAutoSpeechOnly() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  await wait(40);
  // 23-12 (chủ dự án): máy tính bảng phát tiếng; máy bác sĩ tắt sẵn, bác sĩ bật khi cần.
  assert.strictEqual(app.get("sound-toggle").textContent, "Âm thanh: Tắt", "mặc định tắt");
  app.server.views.push(view(2, [{ seq: 2, kind: "phrase", from: "patient", age_ms: 10, text: "Cảm ơn bác sĩ." }]));
  await wait(300);
  assert.deepStrictEqual(app.spoken, [], "tắt âm thanh: không tự đọc");
  const item = app.get("timeline").children.find((c) => textOf(c).indexOf("Cảm ơn bác sĩ.") >= 0);
  item.children.find((c) => c.className === "meta").children.find((c) => c.className === "speak").dispatch("click");
  await wait(60);
  assert.deepStrictEqual(app.spoken, ["Cảm ơn bác sĩ."], "Đọc lại vẫn đọc");
  app.get("sound-toggle").dispatch("click");
  assert.strictEqual(app.get("sound-toggle").textContent, "Âm thanh: Bật");
  app.server.views.push(view(3, [{ seq: 3, kind: "phrase", from: "patient", age_ms: 10, text: "Tôi muốn uống nước." }]));
  await wait(300);
  assert.deepStrictEqual(app.spoken, ["Cảm ơn bác sĩ.", "Tôi muốn uống nước."], "bật: tự đọc câu mới");
}

// Trang trống: dòng hướng dẫn thay cho cột trắng; câu khám nhanh có [..] thì chọn sẵn phần cần điền.
async function emptyTimelineAndPlaceholderSelection() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  await wait(120);
  assert.strictEqual(app.get("timeline-empty").hidden, false, "chưa có gì: hiện hướng dẫn");
  app.server.views.push(view(1, [{ seq: 1, kind: "partner_joined", from: "server", age_ms: 10 }]));
  await wait(300);
  assert.strictEqual(app.get("timeline-empty").hidden, true);
  const box = app.get("message-text");
  box.setSelectionRange = (a, b) => { box.selection = [a, b]; };
  const phrase = "Bạn tên là [tên], đúng không?";
  const button = app.get("phrases").children.find((c) => textOf(c) === phrase);
  assert.ok(button, "có câu khám nhanh có chỗ cần điền");
  button.dispatch("click");
  assert.strictEqual(box.value, phrase);
  assert.deepStrictEqual(box.selection, [phrase.indexOf("["), phrase.indexOf("]") + 1], "chọn sẵn [tên]");
}

// 23-12 (chủ dự án): câu khám nhanh chia theo giai đoạn khám (thẻ chọn nhóm), trong nhóm tách theo chuyên đề;
// tìm không cần gõ dấu và tìm trong mọi nhóm.
async function phrasesGroupedByStageAndAccentFreeSearch() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  await wait(120);
  const tabs = app.get("phrase-stages").children;
  assert.deepStrictEqual(tabs.map((b) => b.textContent), ["Tất cả", "Tiếp nhận", "Triệu chứng", "Tiền sử", "Vị trí, mức độ", "Hướng dẫn khám"]);
  const shown = () => textOf(app.get("phrases"));
  assert.ok(tabs[0].classList.contains("chosen"), "mặc định Tất cả");
  assert.strictEqual(app.get("phrase-count").textContent, "7 câu");
  assert.ok(shown().indexOf("Xin chào, tôi là bác sĩ.") >= 0 && shown().indexOf("dị ứng thuốc") >= 0, shown());
  tabs[2].dispatch("click");
  assert.ok(tabs[2].classList.contains("chosen") && !tabs[0].classList.contains("chosen"));
  assert.ok(shown().indexOf("Bạn có đau bụng không?") >= 0 && shown().indexOf("Xin chào") < 0, shown());
  assert.ok(shown().indexOf("Tiêu hóa") >= 0, "chuyên đề Tiêu hóa có tiêu đề riêng");
  assert.ok(shown().indexOf("Bạn có sốt không?") < shown().indexOf("Tiêu hóa"), "câu chung đứng trước chuyên đề");
  const filter = app.get("phrase-filter");
  filter.value = "thuoc";
  filter.dispatch("input");
  const marks = [];
  const walk = (n) => { if (n.tag === "mark") marks.push(n.textContent); (n.children || []).forEach(walk); };
  walk(app.get("phrases"));
  assert.deepStrictEqual(marks, ["thuốc"], "gõ không dấu vẫn tìm thấy ở nhóm khác, tô đúng chữ có dấu");
  assert.strictEqual(app.get("phrase-count").textContent, "1 câu phù hợp");
  assert.strictEqual(app.get("phrase-clear").hidden, false);
  assert.ok(shown().indexOf("Bạn có đau bụng không?") < 0);
  filter.value = "xyz";
  filter.dispatch("input");
  assert.ok(shown().indexOf("Không có câu nào khớp") >= 0);
  app.get("phrase-clear").dispatch("click");
  assert.ok(shown().indexOf("Bạn có đau bụng không?") >= 0, "xóa ô tìm thì về nhóm đang chọn");
}

// DCV-107: phiên trình báo dùng lại trang này: gọi "cán bộ / người dân", có tóm tắt trình báo và cảnh báo nguy hiểm.
async function policeRoomShowsReportAndDanger() {
  const app = run({ hash: "#k=policepolice", server: { join: () => ({ status: 200, body: { room: "r1", doctor_token: "D", seq: 0, area: "police" } }) } });
  await wait(120);
  assert.ok(app.log.some((r) => r.url === "/v1/consult/phrases?area=police"), "tải câu hỏi của cán bộ");
  const text = "Tôi bị lấy trộm điện thoại ở bến xe.";
  app.server.views.push(view(5, [
    { seq: 2, kind: "message", from: "doctor", mode: "text", text: "Bạn tên là gì?", age_ms: 5 },
    { seq: 3, kind: "report", from: "patient", event: "Bị lấy trộm", items: "Điện thoại", place: "Bến xe", time: "", text, age_ms: 5 },
    { seq: 4, kind: "sign", from: "patient", text: "Tôi cần giúp đỡ.", age_ms: 5 },
    { seq: 5, kind: "danger", from: "patient", value: "now", age_ms: 5 }], { area: "police" }));
  await wait(200);
  const shown = textOf(app.get("timeline"));
  assert.ok(!/Bệnh nhân|Bác sĩ/i.test(shown), shown);
  assert.ok(/Người dân đang/.test(app.get("patient-status").textContent), app.get("patient-status").textContent);
  assert.deepStrictEqual(["event", "items", "place", "time"].map((k) => app.get("report-" + k).textContent), ["Bị lấy trộm", "Điện thoại", "Bến xe", "Chưa có"]);
  assert.strictEqual(app.get("report-card").hidden, false);
  assert.strictEqual(app.get("danger-bar").hidden, false, "báo nguy hiểm: hiện thanh đỏ");
  app.get("danger-ack").dispatch("click");
  await wait(60);
  assert.deepStrictEqual(app.posts("danger_ack").map((b) => b.danger), [5]);
  assert.strictEqual(app.get("danger-bar").hidden, true);
  // Báo động mới tới trong lúc "Đã nhận" của báo động cũ đang gửi: thanh đỏ phải còn.
  const alarm = (seq, value) => view(seq, [{ seq, kind: "danger", from: "patient", value, age_ms: 5 }], { area: "police" });
  app.server.views.push(alarm(8, "now"));
  await wait(80);
  app.server.postDelay = 120;
  app.get("danger-ack").dispatch("click");
  app.server.views.push(alarm(9, "aid"));
  await wait(260);
  assert.deepStrictEqual(app.posts("danger_ack").map((b) => b.danger), [5, 8]);
  assert.strictEqual(app.get("danger-bar").hidden, false, "không được xóa báo động mới");
}

(async () => {
  await policeRoomShowsReportAndDanger();
  await qrKeyJoinsAtOnceAndIsRemovedFromAddress();
  await computerJoinsWithFourDigits();
  await cameraSendsSignsAndClosesAfterLastSentence();
  await captionFollowsSignerConfirmation();
  await timelineShowsTimesAndPlainStatus();
  await patientSpeechNeverLeavesTheNetwork();
  await everythingFromPatientIsSpokenOnce();
  await soundToggleStopsAutoSpeechOnly();
  await emptyTimelineAndPlaceholderSelection();
  await phrasesGroupedByStageAndAccentFreeSearch();
  await sendUsesSignModeAndTextOnly();
  await hintShownWhenPreviewCoversLessThanHalf();
  await newSignSpokenOnceAndFallsBackOn429();
  await oldSignAfterReloadNotSpoken();
  await signStatusUpdatesSameTimelineItem();
  await endAsksForConfirmationThenReturnsToCodeScreen();
  console.log("PASS doctor_page");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
