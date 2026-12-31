// Chạy: node jetson/tests/web_patient_role.test.js
// Trang /ky-hieu (máy người ký, 22 và 29-12-2026): app.js chạy vai trò "patient" — bắt buộc camera của chính iPad,
// không ghi localStorage, có móc window.DeafConnectSign để patient.js nhận câu ký và tạm dừng camera khi avatar ký.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const WEB = path.join(__dirname, "..", "web");

function classes() {
  const set = new Set();
  return { set, add: (c) => set.add(c), remove: (c) => set.delete(c), toggle: (c, on) => (on === undefined ? (set.has(c) ? set.delete(c) : set.add(c)) : on ? set.add(c) : set.delete(c)), contains: (c) => set.has(c) };
}

function makeElement(id) {
  const handlers = {};
  const el = {
    id, hidden: false, value: "", className: "", src: "", disabled: false, width: 0, height: 0,
    naturalWidth: 0, naturalHeight: 0, videoWidth: 480, videoHeight: 640, clientWidth: 480, clientHeight: 640,
    dataset: {}, style: {}, children: [], firstChild: { textContent: "" }, parentNode: { hidden: false },
    classList: classes(),
    addEventListener(type, fn) { (handlers[type] = handlers[type] || []).push(fn); },
    removeEventListener() {},
    dispatch(type) { (handlers[type] || []).forEach((fn) => fn.call(el, { target: el, preventDefault() {} })); },
    appendChild(child) { el.children.push(child); return child; },
    append(...kids) { kids.forEach((k) => el.children.push(k)); },
    focus() {}, scrollIntoView() {}, querySelector() { return makeElement("q"); },
    querySelectorAll() { return []; }, setAttribute() {}, removeAttribute() {}, getAttribute() { return null; },
    play() { return Promise.resolve(); }, pause() {},
    getContext() { return { drawImage() {} }; },
    toBlob(cb) { cb({ size: 100 }); },
    get innerHTML() { return ""; }, set innerHTML(v) { el.children = []; },
  };
  let text = "";
  Object.defineProperty(el, "textContent", { get() { return text; }, set(v) { text = v; el.children = []; } });
  return el;
}

function run(opts) {
  const consult = { opens: (opts.opens || []).slice(), openBodies: [], pairCode: opts.pairCode || null, ended: 0, released: 0, views: [], posts: [], seq: 0, played: [], players: [], voice: [], voiceBodies: [], audioPlayed: 0, ctxStarted: 0 };
  const elements = {};
  const get = (id) => (elements[id] = elements[id] || makeElement(id));
  const storage = Object.assign({}, opts.saved || {});
  const writes = [];
  const calls = [];
  const states = [];
  let last = { phase: "waiting_motion", hands_visible: false, events: [], phrases: [] };
  const body = makeElement("body");
  const document = {
    readyState: "complete", activeElement: null, body,
    getElementById: get, querySelector: () => get("__q"), querySelectorAll: () => [],
    createElement: () => makeElement("new"), createTextNode: (t) => ({ textContent: t }), listeners: {},
    addEventListener(name, fn) { (this.listeners[name] = this.listeners[name] || []).push(fn); },
    fire(name) { (this.listeners[name] || []).forEach((fn) => fn({ type: name })); },
  };
  const window = { addEventListener() {}, crypto: require("crypto").webcrypto, DcvSignReview: { removeLastSign: (p) => p }, isSecureContext: true };
  if (opts.audioContext) {   // AudioContext giả: giải mã chậm opts.decodeDelay ms, đếm số lần phát
    window.AudioContext = function () {
      this.state = "running"; this.destination = {};
      this.resume = () => Promise.resolve();
      this.createBuffer = () => ({ duration: 0 });
      this.createBufferSource = () => ({ connect() {}, stop() {}, start: () => { if (this.decoded) consult.ctxStarted++; } });
      this.decodeAudioData = (buf, ok) => { setTimeout(() => { this.decoded = true; ok({ duration: 1 }); }, opts.decodeDelay || 0); };
    };
  }
  const track = { addEventListener() {}, stop() {} };
  const fakeStream = { getVideoTracks: () => [track], getTracks: () => [track] };
  function HTMLVideoElement() {}
  const reply = () => {
    const s = states.shift() || Object.assign({}, last, { events: [] });
    last = s;
    return { ok: true, status: 200, json: async () => s };
  };
  const ctx = {
    Audio: function () { this.pause = () => {}; this.play = () => {
      if (consult.blockPlay) return Promise.reject(Object.assign(new Error("blocked"), { name: "NotAllowedError" }));
      consult.audioPlayed++; setImmediate(() => this.onended && this.onended()); return Promise.resolve(); }; }, HTMLVideoElement,
    URL: { createObjectURL: () => "blob:x", revokeObjectURL() {} },
    window, document, console, URLSearchParams, JSON, Math, Date, Promise, Set, Array, Object, String, Number,
    location: { pathname: opts.pathname, href: "", search: opts.search || "", hash: "", hostname: "192.168.50.1", replace: (u) => { consult.replaced = u; } },
    navigator: { mediaDevices: { getUserMedia: async () => fakeStream, enumerateDevices: async () => [] } },
    performance: { now: () => Date.now() },
    localStorage: { getItem: (k) => storage[k] || null, setItem: (k, v) => { writes.push(k); storage[k] = String(v); }, removeItem() {} },
    sessionStorage: (() => { const d = Object.assign({}, opts.patient ? { dcv_home: "/?camera=browser" } : {}, opts.session || {}); if (opts.direct) delete d.dcv_home; return { data: d, getItem: (k) => (k in d ? d[k] : null), setItem: (k, v) => { d[k] = String(v); }, removeItem: (k) => { delete d[k]; } }; })(),
    setTimeout: (fn, ms) => { if (ms <= 5000) setImmediate(fn); return 1; }, clearTimeout() {},
    setInterval: () => 0, clearInterval() {}, confirm: () => true, alert() {},
    fetch: async (url, o) => {
      const method = (o && o.method) || "GET";
      calls.push(method + " " + String(url).split("?")[0]);
      if (String(url) === "/v1/voice/offline") { consult.voice.push(JSON.parse(o.body).text); consult.voiceBodies.push(JSON.parse(o.body)); if (opts.voiceDelay) await new Promise((r) => setTimeout(r, opts.voiceDelay)); return { ok: true, status: 200, json: async () => ({}), blob: async () => ({ arrayBuffer: async () => new ArrayBuffer(8) }) }; }
      if (String(url) === "/v1/phone-sessions") return { ok: true, status: 201, json: async () => ({ session_id: "p1", session_token: "tk" }) };
      if (String(url).indexOf("/v1/sessions/p1/") === 0) return reply();
      if (String(url).indexOf("/v1/consult/") === 0) {
        await new Promise((r) => setTimeout(r, 5));   // như mạng thật: nhường lượt
        const ok = (v) => ({ ok: true, status: 200, json: async () => v });
        if (String(url) === "/v1/consult/open") {
          consult.openBodies.push(JSON.parse(o.body));
          const c = consult.opens.shift() || { room: "r1", patient_token: "P", seq: 0, area: JSON.parse(o.body).area };
          return c.status ? { ok: false, status: c.status, json: async () => ({ error: c.error }) } : ok(c);
        }
        if (String(url) === "/v1/consult/invite") return ok({ code: consult.pairCode, area: "health", url: opts.offline ? null : "https://192.168.1.2:8443/tro-chuyen", qr: opts.offline ? null : ["101", "010", "101"] });
        if (String(url) === "/v1/consult/release-partner") { consult.released++; consult.pairCode = "5555"; return ok({}); }
        if (String(url) === "/v1/consult/end") { consult.ended++; return ok({}); }
        if (method === "POST" && String(url) === "/v1/consult/events") {
          consult.posts.push(JSON.parse(o.body));
          return ok({ seq: 100 + consult.posts.length });
        }
        if (String(url).indexOf("/v1/consult/events") === 0) {
          const v = consult.views.shift();
          if (v && v.status) return { ok: false, status: v.status, json: async () => ({ error: v.error }) };
          await new Promise((r) => setTimeout(r, 15));
          return ok(v || { room: "r1", seq: consult.seq, reset: false, open: true, events: [], peers: { doctor: true, patient: true }, pair_code: consult.pairCode });
        }
      }
      return { ok: true, status: 200, json: async () => ({}) };
    },
  };
  ctx.window.document = document;
  vm.createContext(ctx);
  if (opts.patient) {
    // Avatar giả: ghi lại câu được ký; test tự gọi onSign/onEnd như signs.js.
    window.__dcvSignPlayerFactory = async (canvas, handlers) => {
      const player = { handlers, codes: null, paused: false, has: () => true, play(codes) { this.codes = codes; consult.played.push(codes); }, pause() { this.paused = true; }, reset() {} };
      consult.players.push(player);
      return player;
    };
  }
  vm.runInContext(fs.readFileSync(path.join(WEB, "app.js"), "utf8"), ctx);
  if (opts.patient) {
    vm.runInContext(fs.readFileSync(path.join(WEB, "consult.js"), "utf8"), ctx);
    vm.runInContext(fs.readFileSync(path.join(WEB, "patient.js"), "utf8"), ctx);
  }
  return { get, body, writes, calls, push: (s) => states.push(s), window, document, consult, session: ctx.sessionStorage, location: ctx.location };
}

// Ảnh được chụp theo thời gian thật (trần ~30 ảnh/s), nên chờ theo mili giây chứ không theo lượt.
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
// Chờ tới khi vào màn ký (máy đang bận thì lâu hơn), tối đa 3 s.
const joined = async (app) => { for (let i = 0; i < 300 && app.get("patient-panel").hidden !== false; i++) await wait(10); await wait(100); };
const state = (events, extra) => Object.assign({ phase: "in_motion", hands_visible: true, phrases: [], events }, extra || {});
const count = (calls, what) => calls.filter((c) => c === what).length;
const FRAMES = "POST /v1/sessions/p1/frames", EVENTS = "GET /v1/sessions/p1/events";
const KEY = "dcv_web_conversations_v1";
const OLD = JSON.stringify({ activeId: "a", draft: "nháp", autoSpeak: false, personal: [],
  sessions: [{ id: "a", createdAt: 1, lifecycle: "active", turns: [{ id: "t", text: "Câu cũ", source: "manual", role: "me", at: 1 }] }] });

async function patientRoleForcesPhoneCameraAndNeverTouchesStorage() {
  const app = run({ pathname: "/ky-hieu", saved: { [KEY]: OLD } });
  assert.ok(app.body.classList.contains("role-patient"), "phải có class role-patient");
  assert.strictEqual(app.get("toggle").hidden, true, "nút Về hội thoại phải ẩn");
  assert.deepStrictEqual(app.writes, [], "trang bệnh nhân không được ghi localStorage");
  const sign = app.window.DeafConnectSign;
  assert.ok(sign && sign.video === app.get("video"), "phải có window.DeafConnectSign với video");
  sign.start();
  await wait(200);
  assert.ok(app.calls.indexOf("POST /v1/phone-sessions") >= 0, "phải mở phiên camera điện thoại");
  assert.ok(count(app.calls, FRAMES) > 0, "phải gửi ảnh từ camera iPad");
  assert.ok(app.calls.every((c) => c.indexOf("/web/state") < 0 && c.indexOf("/web/config.json") < 0), "không dùng webcam Jetson");
  assert.strictEqual(app.get("sign-page").hidden, false);
  sign.stop();
  await wait(50);
  assert.ok(app.calls.indexOf("DELETE /v1/sessions/p1") >= 0, "stop() phải đóng phiên camera");
  assert.deepStrictEqual(app.writes, []);
}

async function onSentenceFiresOncePerSentenceEvenIfPolledTwice() {
  const app = run({ pathname: "/patient" });
  const got = [], acts = [];
  app.window.DeafConnectSign.onSentence((s) => got.push(s));
  app.window.DeafConnectSign.onActivity((a) => acts.push(a));
  const sentence = { cursor: 2, event_id: "p1:2", phrase: 1, kind: "sentence", text: "Tôi đau bụng.", words: ["Tôi", "Đau bụng"], age_ms: 5 };
  app.push(state([{ cursor: 1, event_id: "p1:1", phrase: 1, kind: "word", text: "Đau bụng", age_ms: 5 }]));
  app.push(state([sentence]));
  app.push(state([sentence]));
  app.window.DeafConnectSign.start();
  await wait(500);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(got)), [{ id: "p1:2", text: "Tôi đau bụng.", words: ["Tôi", "Đau bụng"], incomplete: false }]);
  assert.ok(acts.some((a) => a.signing === true), "onActivity phải báo đang ký khi cụm còn nhận");
  assert.ok(acts.length && acts[acts.length - 1].signing === false && acts[acts.length - 1].cameraOk === true);
  app.window.DeafConnectSign.stop();
}

async function pauseWaitsForReceivingPhraseThenPollsWithoutFrames() {
  const app = run({ pathname: "/ky-hieu" });
  const sign = app.window.DeafConnectSign;
  const acts = [];
  sign.onActivity((a) => acts.push(a));
  app.push(state([{ cursor: 1, event_id: "p1:1", phrase: 1, kind: "word", text: "Đau bụng", age_ms: 5 }]));
  sign.start();
  await wait(150);
  sign.pause();
  assert.strictEqual(acts[acts.length - 1].paused, false, "cụm còn nhận: chưa thật sự dừng");
  const before = count(app.calls, FRAMES);
  await wait(150);
  assert.ok(count(app.calls, FRAMES) > before, "cụm còn nhận thì vẫn gửi ảnh");
  app.push(state([{ cursor: 2, event_id: "p1:2", phrase: 1, kind: "sentence", text: "Đau bụng.", words: ["Đau bụng"], age_ms: 5 }]));
  await wait(150);
  assert.strictEqual(sign.paused(), true);
  const frames = count(app.calls, FRAMES), polls = count(app.calls, EVENTS);
  await wait(500);
  assert.strictEqual(count(app.calls, FRAMES), frames, "đã dừng thì không gửi ảnh");
  assert.ok(count(app.calls, EVENTS) > polls, "đã dừng vẫn đọc sự kiện");
  assert.strictEqual(acts[acts.length - 1].paused, true);

  sign.resume();
  assert.strictEqual(sign.paused(), false);
  await wait(200);
  assert.ok(count(app.calls, FRAMES) > frames, "resume phải gửi ảnh lại");
  assert.strictEqual(acts[acts.length - 1].paused, false);
  sign.stop();
}

async function indexPageKeepsOldBehaviour() {
  const app = run({ pathname: "/", saved: { [KEY]: OLD } });
  assert.ok(!app.body.classList.contains("role-patient"));
  assert.deepStrictEqual(app.writes.filter((k) => k !== "dcv_probe"), [KEY], "trang chính vẫn đóng hội thoại cũ như trước");
  assert.strictEqual(app.get("home-page").hidden, false);
  assert.strictEqual(app.get("toggle").hidden, false);
}

// ---------- patient.js: giao diện iPad trong phiên khám ----------
const roomView = (seq, events, extra) => Object.assign({ room: "r1", seq, reset: false, open: true, events, peers: { doctor: true, patient: true } }, extra || {});
const gloss = (codes, extra) => Object.assign({ signs: codes.map((c) => ({ code: c, meaning: "nghĩa " + c })), missing: [], total: codes.length, covered: codes.length, blocked: null, catalog: null }, extra || {});
const msg = (seq, text, g, age) => ({ seq, kind: "message", from: "doctor", age_ms: age === undefined ? 50 : age, text, mode: "sign", gloss: g });
const kinds = (posts, kind) => posts.filter((p) => p.kind === kind);

async function qrScreenUntilListenerJoins() {
  const app = run({ pathname: "/ky-hieu", search: "?area=police", patient: true, pairCode: "4821" });
  await wait(200);
  assert.deepStrictEqual(app.consult.openBodies.map((b) => b.area), ["police"], "người ký mở phiên đúng lĩnh vực đã chọn");
  assert.strictEqual(app.get("invite-box").hidden, false, "chưa có người nghe: hiện mã QR");
  assert.strictEqual(app.get("invite-code").textContent, "4821");
  assert.strictEqual(app.get("invite-url").textContent, "https://192.168.1.2:8443/tro-chuyen");
  assert.strictEqual(app.get("invite-qr").hidden, false);
  assert.ok(app.calls.indexOf("POST /v1/phone-sessions") < 0, "chưa có người nghe thì chưa bật camera");
  assert.strictEqual(app.calls.filter((c) => c === "GET /v1/consult/invite").length, 1, "mã không đổi thì không tải lại");
  app.get("invite-retry").dispatch("click");
  await wait(150);
  assert.strictEqual(app.get("invite-code").textContent, "5555", "Hiện mã mới");
  app.consult.pairCode = null;   // có người quét mã
  await wait(300);
  assert.strictEqual(app.get("patient-waiting").hidden, true, "tự chuyển sang màn ký");
  assert.strictEqual(app.get("patient-panel").hidden, false);
  assert.strictEqual(app.get("room-title").textContent, "Trình báo công an");
  assert.deepStrictEqual([app.get("open-report").hidden, app.get("open-symptoms").hidden], [false, true]);
  assert.ok(app.calls.indexOf("POST /v1/phone-sessions") >= 0, "bật camera");
  app.get("room-new-code").dispatch("click");   // đổi người nghe
  await wait(300);
  assert.strictEqual(app.consult.released, 2);
  assert.strictEqual(app.get("invite-box").hidden, false, "quay lại màn mã QR");
  assert.strictEqual(app.get("patient-waiting").hidden, false);
  app.window.DeafConnectSign.stop();
}

async function noWifiShowsHowToFixAndHomeEndsRoom() {
  const app = run({ pathname: "/ky-hieu", patient: true, pairCode: "4821", offline: true });
  await wait(200);
  assert.strictEqual(app.get("invite-qr").hidden, true);
  assert.ok(app.get("invite-note").textContent.indexOf("chưa nối WiFi") >= 0, app.get("invite-note").textContent);
  app.get("invite-home").dispatch("click");
  await wait(150);
  assert.strictEqual(app.consult.ended, 1);
  assert.strictEqual(app.location.href, "/?camera=browser");
  assert.strictEqual(app.consult.openBodies.length, 1, "về Trang chủ thì không mở phiên mới");
}

async function openRetriesWhenServerFull() {
  const app = run({ pathname: "/ky-hieu", patient: true, opens: [{ status: 503, error: "rooms_full" }, { status: 503, error: "rooms_full" }], pairCode: "4821" });
  await wait(300);
  assert.strictEqual(app.consult.openBodies.length, 3);
  assert.strictEqual(app.get("invite-box").hidden, false);
}

// 29-12 (chủ dự án): câu nhận từ camera của người nghe cũng phải phát tiếng trên máy người ký, có Đúng / Xem lại / Bỏ.
async function partnerCameraSentenceIsSpokenHereAndConfirmed() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  await wait(100);
  const sign = Object.assign(signed(7, ["K01", "K10"]), { via: "partner" });
  app.consult.views.push(roomView(6, [], { camera: true }));
  app.consult.views.push(roomView(7, [sign], { camera: true }));
  app.consult.views.push(roomView(7, [sign], { camera: true, reset: true }));
  for (let i = 0; i < 40; i++) app.consult.views.push(roomView(7, [], { camera: true }));
  await wait(250);
  assert.strictEqual(app.get("partner-camera").hidden, false, "báo người nghe đang quay");
  assert.ok(app.window.DeafConnectSign.paused(), "camera máy này nghỉ");
  app.consult.views.unshift(roomView(7, [], { camera: true, live: { words: ["Tôi", "Ho"], waiting: true } }));
  let shown = false;
  for (let i = 0; i < 60 && !shown; i++) { await wait(5); shown = app.get("compose").hidden === false && app.get("compose").className === "compose waiting"; }
  assert.ok(shown, "người nghe quay hộ: máy người ký vẫn thấy ký hiệu đã nhận và lúc chờ câu");
  assert.deepStrictEqual(app.consult.voice, ["Tôi đau bụng."], "đọc bằng giọng nội bộ, đúng một lần");
  assert.strictEqual(app.consult.audioPlayed, 1);
  assert.strictEqual(app.get("sign-review").hidden, false);
  assert.strictEqual(app.get("sign-replay").disabled, false);
  app.get("sign-confirm").dispatch("click");
  await wait(60);
  assert.deepStrictEqual(kinds(app.consult.posts, "sign_status").map((p) => [p.sign, p.value]), [[7, "confirmed"]]);
  app.consult.views.length = 0;
  app.consult.views.push(roomView(7, [], { camera: true, peers: { doctor: false, patient: true } }));
  await wait(20);
  for (let i = 0; i < 20 && app.window.DeafConnectSign.paused(); i++) await wait(10);
  assert.strictEqual(app.window.DeafConnectSign.paused(), false, "máy người nghe mất kết nối hoặc tắt camera: camera máy này chạy lại");
  app.window.DeafConnectSign.stop();
}

async function reloadDoesNotSpeakOldPartnerSentence() {
  const app = run({ pathname: "/ky-hieu", patient: true, session: { dcv_consult_patient: JSON.stringify({ room: "r1", token: "P", seq: 7, area: "police" }) } });
  app.consult.views.push(roomView(7, [Object.assign(signed(7, ["K01"]), { via: "partner" })]));
  await wait(200);
  assert.strictEqual(app.consult.openBodies.length, 0, "tải lại: vào tiếp phiên đang mở");
  assert.strictEqual(app.get("room-title").textContent, "Trình báo công an");
  assert.deepStrictEqual(app.consult.voice, []);
  assert.strictEqual(app.get("sign-review").hidden, false, "vẫn chờ xác nhận");
  app.window.DeafConnectSign.stop();
}

async function signMessagePausesCameraReportsProgressResumesAtEnd() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(5, [msg(5, "Bạn đau bụng ở đâu?", gloss(["K10"], { total: 4, covered: 1, missing: ["bạn", "ở", "đâu"] }))]));
  await wait(500);
  assert.strictEqual(app.get("doctor-text").textContent, "Bạn đau bụng ở đâu?");
  assert.deepStrictEqual(app.consult.played, [["K10"]], "avatar phải ký phần ký được");
  assert.strictEqual(app.get("patient-avatar-box").hidden, false);
  const player = app.consult.players[0];
  player.handlers.onSign(0);
  await wait(80);
  const playing = kinds(app.consult.posts, "avatar").filter((p) => p.state === "playing");
  assert.ok(playing.length >= 1 && playing[0].message === 5 && playing[0].count === 1, "phải báo avatar đang ký");
  assert.ok(app.window.DeafConnectSign.paused(), "avatar ký thì camera tạm dừng");
  assert.ok(kinds(app.consult.posts, "status").some((p) => p.activity === "watching"), "báo bác sĩ bệnh nhân đang xem");
  player.handlers.onEnd();
  await wait(80);
  assert.ok(kinds(app.consult.posts, "avatar").some((p) => p.state === "done" && p.message === 5));
  assert.strictEqual(app.window.DeafConnectSign.paused(), false, "avatar xong thì camera chạy lại");
  app.get("ack-understood").dispatch("click");
  await wait(80);
  assert.deepStrictEqual(kinds(app.consult.posts, "ack").map((p) => [p.message, p.value]), [[5, "understood"]]);
  app.window.DeafConnectSign.stop();
}

async function blockedMessageShowsTextOnlyAndNeverPauses() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(3, [msg(3, "Không nguy hiểm", gloss([], { blocked: "Câu có phủ định", total: 2, covered: 1, missing: ["không"] }))]));
  await wait(500);
  assert.strictEqual(app.get("doctor-text").textContent, "Không nguy hiểm");
  assert.deepStrictEqual(app.consult.played, []);
  assert.strictEqual(app.get("avatar-note").textContent, "Câu này chỉ có chữ, hãy đọc lời bác sĩ.");
  assert.strictEqual(app.window.DeafConnectSign.paused(), false);
  assert.ok(!app.get("avatar-replay").hidden, "nút Ký lại luôn hiện");
  assert.strictEqual(app.get("avatar-replay").disabled, true, "câu chỉ có chữ thì nút mờ");
  app.window.DeafConnectSign.stop();
}

async function sentenceForwardedOnceAsSignAndConfirmSendsStatus() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  const sentence = { cursor: 2, event_id: "p1:2", phrase: 1, kind: "sentence", text: "Tôi đau bụng.", words: ["Tôi", "Đau bụng"], age_ms: 5 };
  app.push(state([{ cursor: 1, event_id: "p1:1", phrase: 1, kind: "word", text: "Đau bụng", age_ms: 5 }]));
  app.push(state([sentence]));
  app.push(state([sentence]));
  await wait(500);
  const sent = kinds(app.consult.posts, "sign");
  assert.deepStrictEqual(sent.map((p) => [p.ref, p.text, p.words]), [["p1:2", "Tôi đau bụng.", ["Tôi", "Đau bụng"]]]);
  assert.strictEqual(app.get("sign-review").hidden, false);
  assert.strictEqual(app.get("sign-review-text").textContent, "Tôi đau bụng.");
  app.get("sign-confirm").dispatch("click");
  await wait(80);
  const seq = 100 + app.consult.posts.indexOf(sent[0]) + 1;
  assert.deepStrictEqual(kinds(app.consult.posts, "sign_status").map((p) => [p.sign, p.value]), [[seq, "confirmed"]]);
  assert.strictEqual(app.get("sign-review").hidden, true);
  app.window.DeafConnectSign.stop();
}

async function roomClosedStopsCameraAndClearsScreen() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(2, [msg(2, "Chờ một chút", gloss(["K01"]))]));
  app.consult.views.push(roomView(3, [{ seq: 3, kind: "room_closed", from: "server", age_ms: 1 }], { open: false }));
  await wait(500);
  assert.ok(app.calls.indexOf("DELETE /v1/sessions/p1") >= 0, "kết thúc phiên: tắt camera, đóng phiên nhận diện");
  assert.strictEqual(app.get("patient-waiting").hidden, false);
  assert.strictEqual(app.get("ended-box").hidden, false, "báo đã kết thúc");
  assert.strictEqual(app.consult.openBodies.length, 1, "không tự mở phiên mới");
  assert.strictEqual(app.get("doctor-text").textContent, "Chờ bác sĩ…");
  assert.strictEqual(app.session.getItem("dcv_consult_patient"), null);
  app.get("ended-again").dispatch("click");
  await wait(80);
  assert.strictEqual(app.consult.openBodies.length, 2, "Trò chuyện mới");
  app.window.DeafConnectSign.stop();
}

async function oldMessageAfterReloadIsNotAutoPlayed() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(4, [msg(4, "Uống thuốc", gloss(["K02"]), 70000)]));
  await wait(500);
  assert.strictEqual(app.get("doctor-text").textContent, "Uống thuốc");
  assert.deepStrictEqual(app.consult.played, [], "câu cũ hơn 60 s không tự phát");
  assert.ok(!app.get("avatar-replay").hidden, "vẫn có nút Ký lại");
  assert.strictEqual(app.get("avatar-replay").disabled, false);
  app.get("avatar-replay").dispatch("click");
  await wait(80);
  assert.deepStrictEqual(app.consult.played, [["K02"]]);
  assert.ok(kinds(app.consult.posts, "ack").some((p) => p.value === "replay"));
  app.window.DeafConnectSign.stop();
}

// 23-12: tải lại trang (ví dụ quay về từ màn triệu chứng) vẫn đánh dấu phản hồi bệnh nhân đã chọn cho câu bác sĩ.
async function chosenAckSurvivesReload() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(5, [msg(4, "Uống thuốc", gloss(["K02"]), 70000),
    { seq: 5, kind: "ack", from: "patient", message: 4, value: "understood", age_ms: 60000 }]));
  await wait(500);
  assert.strictEqual(app.get("doctor-text").textContent, "Uống thuốc");
  assert.ok(app.get("ack-understood").classList.contains("chosen"), "Đã hiểu vẫn được đánh dấu");
  assert.ok(!app.get("ack-not-understood").classList.contains("chosen"));
  assert.deepStrictEqual(kinds(app.consult.posts, "ack"), [], "không gửi lại phản hồi");
  app.window.DeafConnectSign.stop();
}

// 29-12 (chủ dự án): mở thẳng /ky-hieu thì vào Trang chủ theo lĩnh vực; đi từ Trang chủ sang thì ở lại màn mã QR.
{
  const direct = run({ pathname: "/ky-hieu", patient: true, direct: true });
  assert.strictEqual(direct.consult.replaced, "/?camera=browser", "mở thẳng: về Trang chủ");
  assert.strictEqual(run({ pathname: "/ky-hieu", patient: true }).consult.replaced, undefined, "từ Trang chủ sang: ở lại");
}

// 23-12: màn bệnh nhân không hiện thông số FPS (chỉ khi đo: /ky-hieu?fps=1); trang chủ giữ như cũ.
// Chân trang bệnh nhân: một dòng "Bản thử nghiệm · Chưa thẩm định", không hiện dòng lỗi kết nối trùng với nhãn trên camera.
async function patientHidesFpsAndShowsOneFootLine() {
  assert.strictEqual(run({ pathname: "/ky-hieu" }).get("fps").hidden, true, "bệnh nhân: ẩn FPS");
  assert.strictEqual(run({ pathname: "/ky-hieu", search: "?fps=1" }).get("fps").hidden, false, "?fps=1: hiện FPS để đo");
  assert.strictEqual(run({ pathname: "/" }).get("fps").hidden, false, "trang chủ: giữ FPS");
  const html = fs.readFileSync(path.join(WEB, "index.html"), "utf8");
  const foot = (html.match(/<p id="patient-foot"[^>]*>([^<]*)<\/p>/) || [])[1] || "";
  assert.ok(foot.indexOf("Chưa thẩm định") >= 0 && foot.indexOf("khám chữa bệnh") < 0, "chân trang bệnh nhân: " + foot);
  const css = fs.readFileSync(path.join(WEB, "app.css"), "utf8");
  assert.ok(/\.role-patient \.sign-panel \.foot\s*\{[^}]*display:\s*none/.test(css), "ẩn chân trang lỗi trùng ở màn bệnh nhân");
}

// 23-12 (yêu cầu chủ dự án): bệnh nhân không cần ký vẫn nói được với bác sĩ bằng Câu nhanh; chọn câu là gửi ngay,
// bảng đóng lại và báo "Đã gửi cho bác sĩ". Máy bác sĩ đọc câu thành tiếng (doctor_page.test.js).
async function quickPhraseSendsToDoctor() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.get("patient-panel").hidden = true;
  await joined(app);
  assert.strictEqual(app.get("quick-sheet").hidden, true);
  app.get("open-quick").dispatch("click");
  assert.strictEqual(app.get("quick-sheet").hidden, false, "mở bảng câu nhanh");
  const buttons = app.get("quick-list").children.filter((c) => c.className === "quick-phrase");
  assert.ok(buttons.length >= 8, "đủ câu nhanh: " + buttons.length);
  const pick = buttons.find((b) => b.textContent === "Tôi cần đi vệ sinh.");
  assert.ok(pick, "có câu Tôi cần đi vệ sinh.");
  pick.dispatch("click");
  await wait(80);
  assert.deepStrictEqual(kinds(app.consult.posts, "phrase").map((p) => p.text), ["Tôi cần đi vệ sinh."]);
  // 28-12 (giám sát): câu nhanh đọc chậm hơn; server đổi tốc độ theo "pace", các câu khác giữ tốc độ gốc.
  assert.deepStrictEqual(app.consult.voiceBodies, [{ text: "Tôi cần đi vệ sinh.", pace: "slow" }], "câu nhanh gửi pace slow");
  assert.strictEqual(app.get("quick-sheet").hidden, true, "gửi xong thì đóng bảng");
  assert.strictEqual(app.get("patient-toast").hidden, false);
  assert.ok(app.get("patient-toast").textContent.indexOf("Đã gửi cho bác sĩ") >= 0, app.get("patient-toast").textContent);
  app.get("open-quick").dispatch("click");
  app.get("quick-close").dispatch("click");
  assert.strictEqual(app.get("quick-sheet").hidden, true, "nút Đóng");
  app.window.DeafConnectSign.stop();
}

// Lỗi phiên camera (401) trên màn bệnh nhân: không nói "mã kết nối" (dễ lẫn với mã ghép đôi).
async function patientCameraErrorDoesNotMentionCode() {
  const src = fs.readFileSync(path.join(WEB, "app.js"), "utf8");
  const line = src.split("\n").find((l) => l.indexOf("err.status === 401") >= 0 && l.indexOf("setConn") >= 0) || "";
  assert.ok(/ROLE === "patient"/.test(line) && line.indexOf("Camera chưa vào được máy nhận diện") >= 0, line);
}

// 23-12 (chủ dự án): máy tính bảng phát tiếng những gì bệnh nhân gửi bác sĩ (giọng trên máy, /v1/voice/offline):
// câu ký, câu nhanh, phản hồi. Mỗi thứ một lần.
// 28-12 (chủ dự án): câu ký xong tự phát cho người đối diện nghe, không có nút "Chạm để nghe". Trình duyệt chặn tự phát
// (trang tự tải lại) và máy không có giọng Việt: câu được giữ lại và tự phát ở lần chạm kế tiếp bất kỳ trên màn hình.
async function blockedAutoplayPlaysAtNextTouchWithoutButton() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.blockPlay = true;
  const sentence = { cursor: 2, event_id: "p1:2", phrase: 1, kind: "sentence", text: "Tôi đau bụng.", words: ["Đau bụng"], age_ms: 5 };
  app.push(state([sentence]));
  await wait(400);
  assert.strictEqual(app.consult.audioPlayed, 0, "bị chặn: chưa phát");
  app.consult.blockPlay = false;
  app.document.fire("pointerdown");
  await wait(200);
  assert.deepStrictEqual(app.consult.voice, ["Tôi đau bụng.", "Tôi đau bụng."], "lần chạm kế tiếp: tự phát lại đúng câu");
  assert.strictEqual(app.consult.audioPlayed, 1, "played after touch; voice=" + JSON.stringify(app.consult.voice));
  app.document.fire("pointerdown");
  await wait(100);
  assert.strictEqual(app.consult.voice.length, 2, "chạm thêm không đọc lại");
  app.window.DeafConnectSign.stop();
}
async function tabletSpeaksWhatPatientSends() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  const sentence = { cursor: 2, event_id: "p1:2", phrase: 1, kind: "sentence", text: "Tôi đau bụng.", words: ["Đau bụng"], age_ms: 5 };
  app.push(state([sentence]));
  app.push(state([sentence]));
  app.consult.views.push({ room: "r1", seq: 5, reset: false, open: true, peers: { doctor: true, patient: true },
    events: [{ seq: 5, kind: "message", from: "doctor", age_ms: 10, text: "Bạn đau ở đâu?", mode: "text" }] });
  await wait(500);
  app.get("open-quick").dispatch("click");
  app.get("quick-list").children.find((b) => b.textContent === "Tôi muốn uống nước.").dispatch("click");
  await wait(80);
  app.get("ack-not-understood").dispatch("click");
  await wait(200);
  assert.deepStrictEqual(app.consult.voice, ["Tôi đau bụng.", "Tôi muốn uống nước.", "Người bệnh chưa hiểu."]);
  app.window.DeafConnectSign.stop();
}

// Rà soát bảo mật 23-12: phiên kết thúc thì câu đang chờ đọc bị hủy, không phát cho người dùng máy tiếp theo.
async function speechQueueClearedWhenRoomCloses() {
  const app = run({ pathname: "/ky-hieu", patient: true, voiceDelay: 150 });
  await wait(120);
  ["Có.", "Không.", "Tôi muốn uống nước."].forEach((text) => {
    app.get("open-quick").dispatch("click");
    app.get("quick-list").children.find((b) => b.textContent === text).dispatch("click");
  });
  app.consult.views.push(roomView(3, [{ seq: 3, kind: "room_closed", from: "server", age_ms: 1 }], { open: false }));
  await wait(600);
  assert.strictEqual(app.get("patient-waiting").hidden, false, "đã rời màn ký");
  assert.deepStrictEqual(app.consult.voice, ["Có."], "câu sau không còn được gửi đi đọc");
  assert.strictEqual(app.consult.audioPlayed, 0, "câu đang tải giọng cũng không phát sau khi phiên kết thúc");
  app.window.DeafConnectSign.stop();
}

// Rà soát bảo mật 29-12: phiên kết thúc đúng lúc đang giải mã tiếng thì câu đó không được phát cho người dùng sau.
async function decodedSpeechIsDroppedWhenRoomClosesDuringDecode() {
  const app = run({ pathname: "/ky-hieu", patient: true, audioContext: true, decodeDelay: 300 });
  await wait(120);
  app.document.fire("pointerdown");   // mở AudioContext như lần chạm trên màn hình
  app.get("open-quick").dispatch("click");
  app.get("quick-list").children.find((b) => b.textContent === "Có.").dispatch("click");
  await wait(60);
  assert.deepStrictEqual(app.consult.voice, ["Có."], "đã gửi đi đọc");
  app.consult.views.push(roomView(3, [{ seq: 3, kind: "room_closed", from: "server", age_ms: 1 }], { open: false }));
  await wait(700);
  assert.strictEqual(app.consult.ctxStarted, 0, "giải mã xong sau khi phiên kết thúc: không phát");
  assert.strictEqual(app.consult.audioPlayed, 0);
  app.window.DeafConnectSign.stop();
}

// ---------- DCV-109: Xem lại, nhãn avatar, Gõ chữ ----------
const signed = (seq, codes, age) => ({ seq, kind: "sign", from: "patient", age_ms: age || 20, text: "Tôi đau bụng.", words: ["x"], status: "unconfirmed",
  replay: { signs: codes.map((c) => ({ code: c, meaning: "nghĩa " + c })), missing: [] } });
const owner = (app) => [app.get("avatar-owner-doctor").hidden ? "" : "doctor", app.get("avatar-owner-self").hidden ? "" : "self"].join("");

async function replayPlaysOwnSignsWithSelfTagAndDoesNotReportToDoctor() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(4, [signed(4, ["K01", "K10"])]));
  await wait(300);
  assert.strictEqual(owner(app), "", "avatar nghỉ: không có nhãn");
  app.get("sign-replay").dispatch("click");
  await wait(80);
  assert.deepStrictEqual(app.consult.played, [["K01", "K10"]], "phát đúng các ký hiệu đã nhận, đúng thứ tự");
  assert.strictEqual(owner(app), "self");
  assert.ok(app.window.DeafConnectSign.paused(), "đang xem lại thì camera nghỉ");
  app.consult.players[0].handlers.onSign(1);
  assert.deepStrictEqual(app.get("sign-review-signs").children.map((c) => c.className), ["", "now"]);
  app.consult.players[0].handlers.onEnd();
  await wait(80);
  assert.strictEqual(owner(app), "");
  assert.strictEqual(app.window.DeafConnectSign.paused(), false);
  assert.deepStrictEqual(kinds(app.consult.posts, "avatar"), [], "xem lại câu mình không báo tiến độ câu bác sĩ");
  assert.strictEqual(app.get("sign-review").hidden, false, "xem lại xong vẫn chọn được Đúng/Bỏ");
  app.window.DeafConnectSign.stop();
}

async function doctorMessageInterruptsReplay() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(4, [signed(4, ["K01"])]));
  await wait(300);
  app.get("sign-replay").dispatch("click");
  await wait(80);
  assert.strictEqual(owner(app), "self");
  app.consult.views.push(roomView(5, [msg(5, "Bạn đau bụng?", gloss(["K10"]))]));
  await wait(200);
  assert.deepStrictEqual(app.consult.played, [["K01"], ["K10"]], "câu bác sĩ thay ngay câu đang xem lại");
  assert.strictEqual(owner(app), "doctor");
  app.consult.players[0].handlers.onEnd();
  await wait(80);
  assert.strictEqual(app.consult.played.length, 2, "không tự phát lại câu đã bị ngắt");
  app.window.DeafConnectSign.stop();
}

async function replayWaitsForDoctorMessage() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.consult.views.push(roomView(5, [signed(4, ["K01"]), msg(5, "Bạn đau bụng?", gloss(["K10"]))]));
  await wait(300);
  assert.strictEqual(owner(app), "doctor");
  app.get("sign-replay").dispatch("click");
  await wait(80);
  assert.deepStrictEqual(app.consult.played, [["K10"]], "không chen ngang câu bác sĩ");
  assert.strictEqual(app.get("sign-review-note").hidden, false, "báo là đang chờ");
  app.consult.players[0].handlers.onEnd();
  await wait(80);
  assert.deepStrictEqual(app.consult.played, [["K10"], ["K01"]], "bác sĩ xong thì tự phát lại");
  assert.strictEqual(owner(app), "self");
  assert.strictEqual(app.get("sign-review-note").hidden, true);
  app.get("sign-discard").dispatch("click");
  assert.strictEqual(owner(app), "", "bỏ câu thì dừng phát lại");
  app.window.DeafConnectSign.stop();
}

async function typedTextIsSentAndSpokenOnce() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.get("patient-panel").hidden = true;
  await joined(app);
  app.get("open-type").dispatch("click");
  assert.strictEqual(app.get("type-sheet").hidden, false);
  assert.strictEqual(app.get("type-send").disabled, true, "chưa gõ thì chưa gửi được");
  assert.ok(app.window.DeafConnectSign.paused(), "đang gõ thì camera nghỉ");
  app.get("type-text").value = "  Tôi để quên thẻ bảo hiểm. ";
  app.get("type-text").dispatch("input");
  app.get("type-form").dispatch("submit");
  app.get("type-form").dispatch("submit");
  await wait(150);
  assert.deepStrictEqual(kinds(app.consult.posts, "phrase").map((p) => [p.text, p.source]), [["Tôi để quên thẻ bảo hiểm.", "typed"]]);
  assert.deepStrictEqual(app.consult.voice, ["Tôi để quên thẻ bảo hiểm."], "đọc to đúng một lần");
  assert.strictEqual(app.get("type-sheet").hidden, true);
  assert.strictEqual(app.get("type-text").value, "");
  assert.strictEqual(app.window.DeafConnectSign.paused(), false);
  app.window.DeafConnectSign.stop();
}

async function doctorMessageHidesTypingButKeepsDraftUntilRoomCloses() {
  const app = run({ pathname: "/ky-hieu", patient: true });
  app.get("patient-panel").hidden = true;
  await joined(app);
  app.get("open-type").dispatch("click");
  app.get("type-text").value = "Tôi đang gõ dở";
  app.consult.views.push(roomView(5, [msg(5, "Bạn đau bụng?", gloss(["K10"]))]));
  await wait(200);
  assert.strictEqual(app.get("type-sheet").hidden, true, "lời bác sĩ được ưu tiên");
  assert.strictEqual(app.get("type-text").value, "Tôi đang gõ dở", "giữ chữ đang gõ");
  assert.deepStrictEqual(app.consult.played, [["K10"]]);
  app.consult.views.push(roomView(6, [{ seq: 6, kind: "room_closed", from: "server", age_ms: 1 }], { open: false }));
  await wait(200);
  assert.strictEqual(app.get("type-text").value, "", "phiên kết thúc thì xóa chữ, không để lại cho người sau");
  app.window.DeafConnectSign.stop();
}

async function editDialogIsGone() {
  const html = fs.readFileSync(path.join(WEB, "index.html"), "utf8");
  ["edit-dialog", "sign-edit", "edit-sign-result"].forEach((id) => assert.ok(html.indexOf(id) < 0, "còn " + id));
}

(async () => {
  await editDialogIsGone();
  await replayPlaysOwnSignsWithSelfTagAndDoesNotReportToDoctor();
  await doctorMessageInterruptsReplay();
  await replayWaitsForDoctorMessage();
  await typedTextIsSentAndSpokenOnce();
  await doctorMessageHidesTypingButKeepsDraftUntilRoomCloses();
  await patientRoleForcesPhoneCameraAndNeverTouchesStorage();
  await patientHidesFpsAndShowsOneFootLine();
  await onSentenceFiresOncePerSentenceEvenIfPolledTwice();
  await pauseWaitsForReceivingPhraseThenPollsWithoutFrames();
  await indexPageKeepsOldBehaviour();
  await qrScreenUntilListenerJoins();
  await noWifiShowsHowToFixAndHomeEndsRoom();
  await openRetriesWhenServerFull();
  await partnerCameraSentenceIsSpokenHereAndConfirmed();
  await reloadDoesNotSpeakOldPartnerSentence();
  await signMessagePausesCameraReportsProgressResumesAtEnd();
  await blockedMessageShowsTextOnlyAndNeverPauses();
  await sentenceForwardedOnceAsSignAndConfirmSendsStatus();
  await roomClosedStopsCameraAndClearsScreen();
  await oldMessageAfterReloadIsNotAutoPlayed();
  await chosenAckSurvivesReload();
  await quickPhraseSendsToDoctor();
  await patientCameraErrorDoesNotMentionCode();
  await tabletSpeaksWhatPatientSends();
  await blockedAutoplayPlaysAtNextTouchWithoutButton();
  await speechQueueClearedWhenRoomCloses();
  await decodedSpeechIsDroppedWhenRoomClosesDuringDecode();
  console.log("PASS web_patient_role");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.message); process.exit(1); });
