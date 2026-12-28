// Chạy: node jetson/tests/doctor_page.test.js
// Trang bác sĩ (/doctor/, 22-12-2026): mở phiên, gõ chữ / Mic, xem trước phần avatar ký được, dòng thời gian, đọc câu ký.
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
    open: [() => ({ status: 201, body: { room: "r1", doctor_token: "D", seq: 1 } })],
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
    location: { pathname: "/doctor/", search: "", hash: "", hostname: "192.168.50.1" },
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
      if (u === "/v1/consult/phrases") return respond(200, { phrases: [{ code: "TN01", group: "Chung", stage: "tiếp nhận", say: "Xin chào, tôi là bác sĩ." },
                                                                             { code: "TN02", group: "Chung", stage: "tiếp nhận", say: "Bạn tên là [tên], đúng không?" },
                                                                             { code: "TC12", group: "TH", stage: "triệu chứng", say: "Bạn có đau bụng không?" },
                                                                             { code: "TC01", group: "Chung", stage: "triệu chứng", say: "Bạn có sốt không?" },
                                                                             { code: "TS01", group: "Chung", stage: "tiền sử", say: "Bạn có dị ứng thuốc không?" },
                                                                             { code: "VT03", group: "Chung", stage: "vị trí, thời gian, mức độ", say: "Bạn bị từ khi nào?" },
                                                                             { code: "HD01", group: "Chung", stage: "hướng dẫn khi khám", say: "Bạn nằm xuống giường." }] });
      if (u === "/v1/consult/open") { const r = (server.open.shift() || (() => ({ status: 201, body: { room: "r1", doctor_token: "D", seq: 1 } })))(body); return respond(r.status, r.body); }
      if (u === "/v1/consult/preview") return respond(200, server.preview(body.text));
      if (u === "/v1/consult/end") return respond(200, { status: "closed" });
      if (u === "/v1/voice/say") { cloudSay.push(body.text); return respond(200, {}); }
      if (u === "/v1/voice/offline") { spoken.push(body.text); const r = server.voice(body.text); return respond(r.status, {}); }
      if (u === "/v1/consult/events" && method === "POST" && server.postDelay) await new Promise((r) => setTimeout(r, server.postDelay));
      if (u === "/v1/consult/events" && method === "POST") return respond(200, { seq: ++seq + 100 });
      if (u.indexOf("/v1/consult/events") === 0) {
        const v = server.views.shift();
        await new Promise((r) => setTimeout(r, 10));
        if (v && "pair_code" in v) server.pairCode = v.pair_code;   // như server thật: mọi phản hồi đều có mã hiện tại
        return respond(200, v || { room: "r1", seq: 0, reset: false, open: true, events: [], peers: { doctor: true, patient: true }, pair_code: server.pairCode || null });
      }
      return respond(404, { error: "not_found" });
    },
  };
  ctx.window.document = document;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(WEB, "consult.js"), "utf8"), ctx);
  vm.runInContext(fs.readFileSync(path.join(WEB, "doctor.js"), "utf8"), ctx);
  return { get, log, spoken, synth, cloudSay, server, posts: (kind) => log.filter((r) => r.method === "POST" && r.url === "/v1/consult/events" && (!kind || r.body.kind === kind)).map((r) => r.body) };
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const view = (seq, events, extra) => Object.assign({ room: "r1", seq, reset: false, open: true, events, peers: { doctor: true, patient: true } }, extra || {});

async function openShowsTimelineAndComposer() {
  const app = run({});
  await wait(30);
  assert.strictEqual(app.get("start-screen").hidden, false);
  assert.strictEqual(app.get("room-screen").hidden, true);
  app.get("open-room").dispatch("click");
  await wait(300);
  assert.strictEqual(app.get("room-screen").hidden, false, "mở phiên: hiện màn khám");
  assert.strictEqual(app.get("start-screen").hidden, true);
  assert.deepStrictEqual(app.log.find((r) => r.url === "/v1/consult/open").body.takeover, false);
  assert.ok(textOf(app.get("phrases")).indexOf("Xin chào, tôi là bác sĩ.") >= 0, "có câu khám nhanh");
}

async function conflictAsksBeforeTakeover() {
  const app = run({ server: { open: [() => ({ status: 409, body: { error: "room_open_elsewhere" } }), () => ({ status: 201, body: { room: "r1", doctor_token: "D2", seq: 3 } })] } });
  app.get("open-room").dispatch("click");
  await wait(80);
  assert.strictEqual(app.get("takeover-dialog").hidden, false, "409: hỏi trước khi tiếp quản");
  assert.strictEqual(app.get("room-screen").hidden, true);
  app.get("takeover-yes").dispatch("click");
  await wait(300);
  const opens = app.log.filter((r) => r.url === "/v1/consult/open");
  assert.deepStrictEqual(opens.map((r) => r.body.takeover), [false, true]);
  assert.strictEqual(app.get("room-screen").hidden, false);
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
  assert.ok(textOf(app.get("timeline")).indexOf("chưa xác nhận") >= 0);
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
  assert.ok(text.indexOf("đã xác nhận") >= 0 && text.indexOf("chưa xác nhận") < 0, text);
  app.server.views.push(view(6, [{ seq: 6, kind: "sign_status", from: "patient", age_ms: 10, sign: 4, value: "edited", text: "Tôi đau bụng nhiều." }]));
  await wait(300);
  assert.ok(textOf(app.get("timeline")).indexOf("đã sửa: Tôi đau bụng nhiều.") >= 0);
}

async function pairCodeShownWhileSeatEmpty() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  app.server.views.push(view(1, [{ seq: 1, kind: "room_opened" }], { pair_code: "4821", peers: { doctor: true, patient: false } }));
  await wait(300);
  assert.strictEqual(app.get("pair-code").hidden, false, "ghế trống: hiện mã");
  assert.strictEqual(app.get("pair-code-value").textContent, "4821");
  app.server.views.push(view(2, [{ seq: 2, kind: "patient_joined" }], { pair_code: null }));
  await wait(300);
  assert.strictEqual(app.get("pair-code").hidden, true, "đã ghép: ẩn mã");
}

async function endAsksForConfirmationThenReturnsToOpenButton() {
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
  assert.strictEqual(app.get("start-screen").hidden, false, "về màn Mở phiên khám");
  assert.strictEqual(app.get("room-screen").hidden, true);
}

// 23-12: dòng thời gian đọc như biên bản khám: có giờ, chữ cho bác sĩ (không "Avatar", "BN:"), nút Đọc lại có chữ, giờ bắt đầu phiên.
async function timelineReadsLikeAClinicRecord() {
  const app = run({ session: { dcv_consult_doctor: JSON.stringify({ room: "r1", token: "D", seq: 0 }) } });
  const now = Date.now();
  const hhmm = (ms) => { const d = new Date(ms); return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); };
  app.server.views.push(view(5, [
    { seq: 1, kind: "room_opened", from: "server", age_ms: 300000 },
    { seq: 2, kind: "message", from: "doctor", age_ms: 60000, text: "Bạn đau bụng ở đâu?", mode: "sign",
      gloss: { signs: [{ code: "K10", meaning: "Đau bụng" }], missing: ["bạn", "ở", "đâu"], total: 4, covered: 1, blocked: null, catalog: null } },
    { seq: 3, kind: "avatar", from: "patient", age_ms: 50000, message: 2, state: "done", index: 0, count: 1 },
    { seq: 4, kind: "ack", from: "patient", age_ms: 40000, message: 2, value: "understood" },
    { seq: 5, kind: "sign", from: "patient", age_ms: 10, ref: "e1", text: "Tôi đau bụng.", words: [], status: "unconfirmed" },
  ]));
  await wait(400);
  const text = textOf(app.get("timeline"));
  assert.ok(text.indexOf(hhmm(now - 60000)) >= 0, "mỗi mục có giờ: " + text);
  assert.ok(app.get("room-started").textContent.indexOf("Bắt đầu " + hhmm(now - 300000)) >= 0, app.get("room-started").textContent);
  assert.ok(!/Avatar|BN:/.test(text), "không dùng chữ kỹ thuật: " + text);
  assert.ok(text.indexOf("Ký hiệu: Đau bụng") >= 0, text);
  assert.ok(text.indexOf("Đã ký xong trên máy tính bảng") >= 0, text);
  assert.ok(text.indexOf("Bệnh nhân: Đã hiểu") >= 0, text);
  assert.ok(text.indexOf("Đọc lại") >= 0, "nút đọc lại có chữ: " + text);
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
  assert.deepStrictEqual(app.spoken, ["Tôi cần đi vệ sinh.", "Tôi bị đau ở bụng. Tôi bị sốt.", "Bệnh nhân chưa hiểu."]);
  const text = textOf(app.get("timeline"));
  assert.ok(text.indexOf("Bệnh nhân chọn câu nhanh") >= 0 && text.indexOf("Tôi cần đi vệ sinh.") >= 0, text);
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
  item.children.find((c) => c.className === "speak").dispatch("click");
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
  app.server.views.push(view(1, [{ seq: 1, kind: "room_opened", from: "server", age_ms: 10 }]));
  await wait(300);
  assert.strictEqual(app.get("timeline-empty").hidden, true);
  const box = app.get("message-text");
  box.setSelectionRange = (a, b) => { box.selection = [a, b]; };
  const phrase = "Bạn tên là [tên], đúng không?";
  const button = app.get("phrases").children.find((c) => c.textContent === phrase);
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
  assert.deepStrictEqual(tabs.map((b) => b.textContent), ["Tiếp nhận (2)", "Triệu chứng (2)", "Tiền sử (1)", "Vị trí, mức độ (1)", "Hướng dẫn khám (1)"],
    "thẻ hiện hết cùng lúc: nhãn dài được rút gọn");
  const shown = () => textOf(app.get("phrases"));
  assert.ok(tabs[0].classList.contains("chosen"), "mặc định nhóm đầu");
  assert.ok(shown().indexOf("Xin chào, tôi là bác sĩ.") >= 0 && shown().indexOf("dị ứng thuốc") < 0, shown());
  tabs[1].dispatch("click");
  assert.ok(tabs[1].classList.contains("chosen") && !tabs[0].classList.contains("chosen"));
  assert.ok(shown().indexOf("Bạn có đau bụng không?") >= 0 && shown().indexOf("Xin chào") < 0, shown());
  assert.ok(shown().indexOf("Tiêu hóa") >= 0, "chuyên đề Tiêu hóa có tiêu đề riêng");
  assert.ok(shown().indexOf("Bạn có sốt không?") < shown().indexOf("Tiêu hóa"), "câu chung đứng trước chuyên đề");
  const filter = app.get("phrase-filter");
  filter.value = "thuoc";
  filter.dispatch("input");
  assert.ok(shown().indexOf("Bạn có dị ứng thuốc không?") >= 0, "gõ không dấu vẫn tìm thấy, ở nhóm khác: " + shown());
  assert.ok(shown().indexOf("Bạn có đau bụng không?") < 0);
  filter.value = "";
  filter.dispatch("input");
  assert.ok(shown().indexOf("Bạn có đau bụng không?") >= 0, "xóa ô tìm thì về nhóm đang chọn");
}

// DCV-107: phiên trình báo dùng lại trang này: gọi "cán bộ / người dân", có tóm tắt trình báo và cảnh báo nguy hiểm.
async function policeRoomShowsReportAndDanger() {
  const app = run({ server: { open: [() => ({ status: 201, body: { room: "r1", doctor_token: "D", seq: 1, area: "police" } })] } });
  app.get("open-police").dispatch("click");
  await wait(120);
  assert.strictEqual(app.log.find((r) => r.url === "/v1/consult/open").body.area, "police");
  assert.ok(app.log.some((r) => r.url === "/v1/consult/phrases?area=police"), "tải câu hỏi của cán bộ");
  const text = "Tôi bị lấy trộm điện thoại ở bến xe.";
  app.server.views.push(view(5, [
    { seq: 2, kind: "message", from: "doctor", mode: "text", text: "Bạn tên là gì?", age_ms: 5 },
    { seq: 3, kind: "report", from: "patient", event: "Bị lấy trộm", items: "Điện thoại", place: "Bến xe", time: "", text, age_ms: 5 },
    { seq: 4, kind: "sign", from: "patient", text: "Tôi cần giúp đỡ.", age_ms: 5 },
    { seq: 5, kind: "danger", from: "patient", value: "now", age_ms: 5 }], { area: "police" }));
  await wait(200);
  const shown = textOf(app.get("timeline"));
  assert.ok(/Cán bộ/.test(shown) && /Người dân ký/.test(shown) && !/Bệnh nhân|Bác sĩ/.test(shown), shown);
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
  await openShowsTimelineAndComposer();
  await timelineReadsLikeAClinicRecord();
  await patientSpeechNeverLeavesTheNetwork();
  await everythingFromPatientIsSpokenOnce();
  await soundToggleStopsAutoSpeechOnly();
  await emptyTimelineAndPlaceholderSelection();
  await phrasesGroupedByStageAndAccentFreeSearch();
  await conflictAsksBeforeTakeover();
  await sendUsesSignModeAndTextOnly();
  await hintShownWhenPreviewCoversLessThanHalf();
  await newSignSpokenOnceAndFallsBackOn429();
  await oldSignAfterReloadNotSpoken();
  await signStatusUpdatesSameTimelineItem();
  await pairCodeShownWhileSeatEmpty();
  await endAsksForConfirmationThenReturnsToOpenButton();
  console.log("PASS doctor_page");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
