// Chạy: node jetson/tests/consult_client.test.js
// Client phiên khám dùng chung trang bác sĩ và iPad bệnh nhân (web/consult.js, 22-12-2026).
"use strict";
const assert = require("assert");
require("../web/consult.js");
const C = globalThis.DcvConsult;

function memoryStorage(init) {
  const data = Object.assign({}, init || {});
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, removeItem: (k) => { delete data[k]; } };
}
const json = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body });
const wait = (ms) => new Promise((r) => setTimeout(r, ms || 5));
// fetch giả: handler(method, url, body, headers) trả Response giả hoặc ném lỗi mạng.
function fakeFetch(handler) {
  const log = [];
  const fn = async (url, opts) => {
    const body = opts && opts.body ? JSON.parse(opts.body) : null;
    log.push({ method: (opts && opts.method) || "GET", url, body, headers: (opts && opts.headers) || {} });
    await wait(1);   // như mạng thật: nhường lượt, không để vòng đọc chạy toàn microtask
    return handler(log[log.length - 1]);
  };
  fn.log = log;
  return fn;
}
const view = (seq, events, extra) => Object.assign({ room: "r1", seq, reset: false, open: true, events, peers: { doctor: true, patient: true } }, extra || {});
function client(opts) {
  return C.createClient(Object.assign({ role: "doctor", storage: memoryStorage(), onEvents() {}, onState() {}, clientId: "pc1", sleep: () => wait(1) }, opts));
}

async function retriesKeepCommandId() {
  let fails = 2;
  const fetch = fakeFetch((r) => {
    if (r.url === "/v1/consult/events" && r.method === "POST") {
      if (fails-- > 0) { if (fails === 1) throw new TypeError("network"); return json(503, { error: "x" }); }
      return json(200, { seq: 7 });
    }
    return json(200, view(0, []));
  });
  const storage = memoryStorage({ dcv_consult_doctor: JSON.stringify({ room: "r1", token: "T", seq: 0 }) });
  const c = client({ fetch, storage });
  const seq = await c.send("message", { text: "Xin chào", mode: "text" });
  c.stop();
  const posts = fetch.log.filter((r) => r.method === "POST");
  assert.strictEqual(seq, 7);
  assert.strictEqual(posts.length, 3);
  assert.ok(/^[A-Za-z0-9_-]{1,64}$/.test(posts[0].body.command_id));
  assert.ok(posts.every((p) => p.body.command_id === posts[0].body.command_id), "thử lại phải giữ command_id");
  assert.deepStrictEqual([posts[0].body.kind, posts[0].body.text, posts[0].body.mode], ["message", "Xin chào", "text"]);
  assert.strictEqual(posts[0].headers.Authorization, "Bearer T");
  assert.strictEqual(posts[0].headers["X-Requested-With"], "DeafConnect");
  // 4xx thì dừng ngay, không thử lại
  const bad = fakeFetch(() => json(400, { error: "invalid_text" }));
  const c2 = client({ fetch: bad, storage });
  await assert.rejects(c2.send("message", { text: "", mode: "text" }), (e) => e.status === 400 && e.code === "invalid_text");
  assert.strictEqual(bad.log.length, 1);
}

async function resumeAfterReloadRebuildsTimelineAndMarksHandled() {
  const storage = memoryStorage({ dcv_consult_doctor: JSON.stringify({ room: "r1", token: "T", seq: 5 }) });
  const events = [{ seq: 4, kind: "message" }, { seq: 6, kind: "sign" }];
  const got = [];
  const fetch = fakeFetch((r) => (r.url.indexOf("after=0") >= 0 ? json(200, view(6, events)) : json(200, view(6, []))));
  const c = client({ fetch, storage, onEvents: (ev, info) => got.push([ev.map((e) => e.seq), info.handled, info.reset]) });
  assert.strictEqual(c.resume(), true, "có token đã lưu thì tiếp tục phiên");
  await wait(120);
  c.stop();
  assert.ok(fetch.log[0].url.indexOf("/v1/consult/events?after=0&wait=") === 0, "tải lại: đọc lại cả nhật ký để dựng dòng thời gian");
  assert.deepStrictEqual(got[0], [[4, 6], 5, true], "sự kiện ≤ seq đã lưu được đánh dấu đã xử lý");
  assert.strictEqual(JSON.parse(storage.data.dcv_consult_doctor).seq, 6);
  assert.ok(fetch.log.some((r) => r.url.indexOf("after=6") >= 0), "sau đó đọc tiếp từ seq mới");
  assert.strictEqual(client({ fetch, storage: memoryStorage() }).resume(), false);
}

async function goneClearsStorageAndReportsClosed() {
  const storage = memoryStorage({ dcv_consult_doctor: JSON.stringify({ room: "r1", token: "T", seq: 2 }) });
  const states = [];
  const fetch = fakeFetch(() => json(410, { error: "room_closed" }));
  const c = client({ fetch, storage, onState: (s) => states.push(s) });
  c.resume();
  await wait(120);
  c.stop();
  assert.strictEqual(storage.data.dcv_consult_doctor, undefined, "410 phải xóa token đã lưu");
  assert.strictEqual(states[states.length - 1], "closed");
}

async function resetFlagPassedToOnEvents() {
  const storage = memoryStorage({ dcv_consult_doctor: JSON.stringify({ room: "r1", token: "T", seq: 0 }) });
  let n = 0;
  const infos = [];
  const fetch = fakeFetch(() => json(200, n++ === 1 ? view(9, [{ seq: 9, kind: "message" }], { reset: true }) : view(n === 1 ? 3 : 9, n === 1 ? [{ seq: 3, kind: "room_opened" }] : [])));
  const c = client({ fetch, storage, onEvents: (ev, info) => infos.push(info.reset) });
  c.resume();
  await wait(120);
  c.stop();
  assert.deepStrictEqual(infos.slice(0, 2), [false, true]);
}

async function closedRoomEventStopsReading() {
  const storage = memoryStorage({ dcv_consult_doctor: JSON.stringify({ room: "r1", token: "T", seq: 0 }) });
  const states = [];
  const fetch = fakeFetch(() => json(200, view(4, [{ seq: 4, kind: "room_closed" }], { open: false })));
  const c = client({ fetch, storage, onState: (s) => states.push(s) });
  c.resume();
  await wait(120);
  assert.strictEqual(fetch.log.length, 1, "phiên đã đóng thì không đọc tiếp");
  assert.strictEqual(states[states.length - 1], "closed");
  assert.strictEqual(storage.data.dcv_consult_doctor, undefined);
}

async function patientClaimLoopsUntilRoom() {
  let n = 0;
  const states = [];
  const storage = memoryStorage();
  const fetch = fakeFetch((r) => {
    if (r.url.indexOf("/v1/consult/patient") === 0) return json(200, ++n < 3 ? { room: null } : { room: "r1", patient_token: "P", seq: 2 });
    return json(200, view(2, []));
  });
  const c = client({ role: "patient", clientId: "ipad1", fetch, storage, onState: (s) => states.push(s) });
  c.claim();
  await wait(200);
  c.stop();
  assert.strictEqual(n, 3);
  assert.deepStrictEqual(fetch.log[0].body, { client_id: "ipad1" });
  assert.deepStrictEqual(states.slice(0, 2), ["waiting", "open"]);
  assert.strictEqual(JSON.parse(storage.data.dcv_consult_patient).token, "P");
  const read = fetch.log.find((r) => r.url.indexOf("/v1/consult/events") === 0);
  assert.strictEqual(read.headers.Authorization, "Bearer P");
}

async function patientClaimNeedsPairingCode() {
  const states = [], storage = memoryStorage();
  let open = true;
  const fetch = fakeFetch((r) => {
    if (r.url.indexOf("/v1/consult/patient") === 0) {
      if (!r.body.code) return json(403, { error: "code_required" });
      if (r.body.code !== "4821") return json(403, { error: open ? "code_wrong" : "code_locked" });
      return json(200, { room: "r1", patient_token: "P", seq: 2 });
    }
    return json(200, view(2, [], { pair_code: null }));
  });
  const c = client({ role: "patient", clientId: "tab1", fetch, storage, onState: (s) => states.push(s) });
  c.claim();
  await wait(120);
  assert.strictEqual(states[states.length - 1], "code", "có phiên: chờ nhập mã");
  const tries = fetch.log.length;
  await wait(60);
  assert.strictEqual(fetch.log.length, tries, "đang chờ mã thì không gọi lại liên tục");
  c.claim("1111");
  await wait(120);
  assert.strictEqual(states[states.length - 1], "code_wrong");
  c.claim(" 4821 ");
  await wait(150);
  c.stop();
  assert.strictEqual(fetch.log.filter((r) => r.url.indexOf("/v1/consult/patient") === 0).pop().body.code, "4821");
  assert.strictEqual(states[states.length - 1], "open");
  open = false;
  const locked = client({ role: "patient", clientId: "tab2", fetch, storage: memoryStorage(), onState: (s) => states.push(s) });
  locked.claim("9999");
  await wait(120);
  locked.stop();
  assert.strictEqual(states[states.length - 1], "code_locked");
}

async function doctorSeesPairCode() {
  const storage = memoryStorage({ dcv_consult_doctor: JSON.stringify({ room: "r1", token: "T", seq: 0 }) });
  const infos = [];
  const fetch = fakeFetch(() => json(200, view(1, [{ seq: 1, kind: "room_opened" }], { pair_code: "4821" })));
  const c = client({ fetch, storage, onEvents: (ev, info) => infos.push(info.pairCode) });
  c.resume();
  await wait(60);
  c.stop();
  assert.strictEqual(infos[0], "4821");
}

async function doctorOpenConflictAndTakeover() {
  const storage = memoryStorage();
  const fetch = fakeFetch((r) => {
    if (r.url === "/v1/consult/open") return r.body.takeover ? json(201, { room: "r1", doctor_token: "D2", seq: 3 }) : json(409, { error: "room_open_elsewhere" });
    return json(200, view(3, []));
  });
  const c = client({ fetch, storage });
  await assert.rejects(c.open(false), (e) => e.status === 409 && e.code === "room_open_elsewhere");
  await c.open(true);
  c.stop();
  assert.strictEqual(JSON.parse(storage.data.dcv_consult_doctor).token, "D2");
  assert.strictEqual(fetch.log[1].body.takeover, true);
}

function messageViewRules() {
  const gloss = (signs, extra) => Object.assign({ signs: signs.map((c) => ({ code: c, meaning: c })), missing: [], total: signs.length, covered: signs.length, blocked: null, catalog: null }, extra || {});
  const blocked = C.messageView({ text: "Không nguy hiểm", mode: "sign", gloss: gloss([], { blocked: "Câu có phủ định", total: 2, missing: ["không", "nguy hiểm"] }) });
  assert.strictEqual(blocked.avatar, false, "câu bị chặn không có avatar");
  const half = C.messageView({ text: "Bạn đau bụng ở đâu?", mode: "sign", gloss: gloss(["K10"], { total: 4, covered: 1, missing: ["bạn", "ở", "đâu"] }) });
  assert.deepStrictEqual([half.avatar, half.codes, half.missing], [true, ["K10"], ["bạn", "ở", "đâu"]]);
  assert.strictEqual(half.hint, "Chỉ ký được 1/4 từ. Nên bấm Chỉ gửi chữ.");
  const full = C.messageView({ text: "Tôi là bác sĩ", mode: "sign", gloss: gloss(["K01", "K07"], { total: 2, covered: 2 }) });
  assert.deepStrictEqual([full.avatar, full.hint], [true, null]);
  const text = C.messageView({ text: "Chờ một chút", mode: "text" });
  assert.deepStrictEqual([text.avatar, text.codes, text.hint], [false, [], null]);
  assert.strictEqual(C.replayable({ age_ms: 59000 }), true);
  assert.strictEqual(C.replayable({ age_ms: 61000 }), false, "quá 60 s không tự phát");
}

// client_id của máy tính bảng là chìa khóa vào lại phiên không cần mã ghép đôi: phải ngẫu nhiên an toàn, đủ 128 bit,
// không bao giờ dùng Math.random (rà soát bảo mật 23-12).
function clientIdUsesSecureRandom() {
  const fs = require("fs"), vm = require("vm"), path = require("path");
  const src = fs.readFileSync(path.join(__dirname, "..", "web", "consult.js"), "utf8");
  const load = (crypto) => {
    const ctx = { Math: Object.assign(Object.create(Math), { random() { throw new Error("Math.random bị gọi"); } }), Date, JSON, Promise, setTimeout };
    if (crypto) ctx.crypto = crypto;
    ctx.globalThis = ctx; ctx.self = ctx; ctx.window = ctx;
    vm.createContext(ctx);
    vm.runInContext(src, ctx);
    return ctx.DcvConsult;
  };
  let n = 0;
  const onlyGetRandom = { getRandomValues: (a) => { for (let i = 0; i < a.length; i++) a[i] = (n++ * 37 + 11) & 255; return a; } };
  const M = load(onlyGetRandom);
  const store = memoryStorage();
  M.createClient({ role: "patient", storage: store, fetch: async () => json(200, {}) });
  const id = store.data.dcv_consult_id_patient;
  assert.ok(/^[0-9a-f]{32}$/.test(id), "client_id 128 bit từ getRandomValues: " + id);
  assert.throws(() => load(null).createClient({ role: "patient", storage: memoryStorage(), fetch: async () => json(200, {}) }),
                /secure_random_unavailable/, "không có crypto thì không tự tạo id yếu");
}

(async () => {
  await retriesKeepCommandId();
  await resumeAfterReloadRebuildsTimelineAndMarksHandled();
  await goneClearsStorageAndReportsClosed();
  await resetFlagPassedToOnEvents();
  await closedRoomEventStopsReading();
  await patientClaimLoopsUntilRoom();
  await patientClaimNeedsPairingCode();
  await doctorSeesPairCode();
  await doctorOpenConflictAndTakeover();
  messageViewRules();
  clientIdUsesSecureRandom();
  console.log("PASS consult_client");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
