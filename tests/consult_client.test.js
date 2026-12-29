// Chạy: node jetson/tests/consult_client.test.js
// Client dùng chung của máy người ký và máy người nghe (web/consult.js, 22 và 29-12-2026).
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
    const entry = { method: (opts && opts.method) || "GET", url, body, headers: (opts && opts.headers) || {} };
    log.push(entry);
    await wait(1);   // như mạng thật: nhường lượt, không để vòng đọc chạy toàn microtask
    return handler(entry);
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

async function signerOpensAndRetriesUntilServerHasRoom() {
  let n = 0;
  const states = [], codes = [], storage = memoryStorage();
  const fetch = fakeFetch((r) => {
    if (r.url === "/v1/consult/open") {
      n += 1;
      if (n === 1) throw new TypeError("network");
      return n === 2 ? json(503, { error: "rooms_full" }) : json(201, { room: "r1", patient_token: "P", seq: 1, area: "police", pair_code: "4821" });
    }
    if (r.url === "/v1/consult/invite") return json(200, { code: "4821", area: "police", url: "https://x/tro-chuyen", qr: ["1"] });
    return json(200, view(1, [], { pair_code: "4821", area: "police" }));
  });
  const c = client({ role: "patient", clientId: "tab1", fetch, storage, onState: (s) => states.push(s), onEvents: (ev, info) => codes.push(info.pairCode) });
  c.open("police");
  await wait(200);
  assert.deepStrictEqual(fetch.log[0].body, { client_id: "tab1", area: "police" });
  assert.deepStrictEqual(states.slice(0, 3), ["offline", "full", "open"]);
  assert.strictEqual(codes[0], "4821", "chưa có người nghe: có mã để hiện");
  assert.strictEqual(c.area(), "police");
  assert.strictEqual((await c.invite()).url, "https://x/tro-chuyen");
  c.stop();
  assert.strictEqual(JSON.parse(storage.data.dcv_consult_patient).token, "P");
  assert.strictEqual(fetch.log.find((r) => r.url === "/v1/consult/invite").headers.Authorization, "Bearer P");
}

async function listenerJoinsByKeyOrCode() {
  const storage = memoryStorage();
  const fetch = fakeFetch((r) => {
    if (r.url === "/v1/consult/join") return r.body.code === "1111" ? json(403, { error: "code_wrong" }) : json(200, { room: "r1", doctor_token: "D", seq: 2, area: "health" });
    return json(200, view(2, [], { camera: true }));
  });
  const cameras = [];
  const c = client({ fetch, storage, onEvents: (ev, info) => cameras.push(info.camera) });
  await assert.rejects(c.join({ code: "1111" }), (e) => e.status === 403 && e.code === "code_wrong");
  assert.strictEqual(storage.data.dcv_consult_doctor, undefined);
  await c.join({ key: "K" });
  await wait(60);
  c.stop();
  assert.deepStrictEqual(fetch.log.filter((r) => r.url === "/v1/consult/join").map((r) => r.body), [{ client_id: "pc1", code: "1111" }, { client_id: "pc1", key: "K" }]);
  assert.strictEqual(JSON.parse(storage.data.dcv_consult_doctor).token, "D");
  assert.strictEqual(cameras[0], true);
}

function situationNames() {
  assert.strictEqual(C.areaText("police", "Bác sĩ nói với bệnh nhân. Bệnh nhân chờ bác sĩ."), "Cán bộ nói với người dân. Người dân chờ cán bộ.");
  assert.strictEqual(C.areaText("health", "Chờ bệnh nhân xác nhận"), "Chờ người bệnh xác nhận");
  Object.keys(C.SITUATIONS).forEach((k) => ["title", "me", "peer", "tool"].forEach((f) => assert.ok(C.SITUATIONS[k][f], k + "." + f)));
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
  await signerOpensAndRetriesUntilServerHasRoom();
  await listenerJoinsByKeyOrCode();
  situationNames();
  messageViewRules();
  clientIdUsesSecureRandom();
  console.log("PASS consult_client");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
