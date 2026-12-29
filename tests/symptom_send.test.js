// Chạy: node jetson/tests/symptom_send.test.js
// Màn Mô tả triệu chứng mở từ máy người ký trong phiên khám: xác nhận là gửi luôn cho bác sĩ (29-12-2026) và quay về /ky-hieu.
// Chạy symptom.js thật (ES module) với DOM giả tối giản: màn hình là chuỗi HTML trong #app.
"use strict";
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { pathToFileURL } = require("url");

const WEB = path.join(__dirname, "..", "web");
const CATALOG = JSON.parse(fs.readFileSync(path.join(WEB, "symptom_catalog.json"), "utf8"));
globalThis.window = globalThis;
require("../web/consult.js");
let loads = 0;

async function open(session, search) {
  const data = Object.assign({}, session);
  const app = { innerHTML: "", dataset: {}, scrollTop: 0, focus() {}, contains: () => false, querySelector: () => null,
    addEventListener(type, fn) { if (type === "click") app.click = fn; } };
  const end = { hidden: true }, brand = {}, status = { textContent: "" };
  const posts = [], replaced = [], voice = [];
  Object.assign(globalThis, {
    document: { querySelector: (q) => ({ "#app": app, "#end": end, "#brand": brand, "#status": status })[q], activeElement: null },
    location: { search: search || "", hash: "", replace: (u) => replaced.push(u) },
    history: { state: null, pushState() {} },
    sessionStorage: { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, removeItem: (k) => { delete data[k]; } },
    innerWidth: 1180, innerHeight: 820, addEventListener() {},
    MouseEvent: function () {},
    fetch: async (url, o) => {
      const ok = (v) => ({ ok: true, status: 200, json: async () => v });
      if (url === "/web/symptom_catalog.json") return ok(CATALOG);
      if (url === "/web/features.json") return ok({ offline_voice: true });
      if (url === "/v1/consult/events") { posts.push({ body: JSON.parse(o.body), headers: o.headers }); return ok({ seq: 9 }); }
      if (url === "/v1/voice/offline") { voice.push(JSON.parse(o.body).text); return { ok: false, status: 503, json: async () => ({}) }; }
      return { ok: false, status: 404, json: async () => ({}) };
    },
  });
  await import(pathToFileURL(path.join(WEB, "symptom.js")).href + "?load=" + (++loads));
  const click = (dataset) => app.click({ target: { closest: () => ({ dataset }) } });
  return { app, status, posts, replaced, brand, click, voice, end };
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
// Thêm một triệu chứng: Ngực · đau, rồi mở màn cho nhân viên xem.
async function addChestPain(page) {
  page.click({ region: "chest" });
  page.click({ action: "after-region" });
  page.click({ symptom: "pain" });
  page.click({ action: "review" });
}
// Không có phiên: thêm vào danh sách rồi mở màn đưa cho người khác xem, như trước.
async function present(page) {
  page.click({ action: "save" });
  page.click({ action: "present" });
  await wait(10);
}
const ROOM = { dcv_role: "patient", dcv_consult_patient: JSON.stringify({ room: "r1", token: "P", seq: 3 }) };

(async () => {
  // Không có phiên khám: không có nút gửi (màn triệu chứng dùng một mình như trước).
  const alone = await open({}, "?camera=phone");
  await addChestPain(alone);
  assert.ok(alone.app.innerHTML.indexOf('data-action="save-send"') < 0, "không có phiên khám thì không có nút gửi");
  await present(alone);
  assert.ok(alone.app.innerHTML.indexOf("Đọc toàn bộ") >= 0, "vẫn có Đọc toàn bộ");
  const roleOnly = await open({ dcv_role: "patient" });
  await addChestPain(roleOnly);
  assert.ok(roleOnly.app.innerHTML.indexOf('data-action="save-send"') < 0, "phiên đã kết thúc (không còn token) thì không có nút gửi");

  // Có phiên khám: một nút ở màn xem lại là gửi tới bác sĩ, không qua màn danh sách và màn đưa cho người khác xem.
  const page = await open(ROOM);
  await addChestPain(page);
  assert.ok(page.app.innerHTML.indexOf("Đúng, gửi cho bác sĩ") >= 0, "màn xem lại có nút gửi thẳng");
  assert.ok(page.app.innerHTML.indexOf('data-action="save-more"') >= 0, "vẫn thêm được triệu chứng khác trước khi gửi");
  page.click({ action: "save-send" });
  page.click({ action: "save-send" });   // bấm hai lần liền chỉ gửi một lần
  await wait(20);
  assert.strictEqual(page.posts.length, 1);
  const sent = page.posts[0];
  assert.strictEqual(sent.headers.Authorization, "Bearer P");
  assert.strictEqual(sent.body.kind, "symptoms");
  const region = CATALOG.regions.find((r) => r.id === "chest"), pain = region.symptoms.find((s) => s.id === "pain");
  assert.deepStrictEqual(sent.body.items.map((i) => [i.place, i.label]), [[region.label, pain.label]]);
  assert.ok(sent.body.items[0].text.length > 5, "kèm câu mô tả đầy đủ");
  assert.ok(page.status.textContent.indexOf("Đã gửi cho bác sĩ.") === 0, page.status.textContent);
  // 23-12: máy tính bảng đọc to triệu chứng vừa gửi (bác sĩ nghe từ máy tính bảng).
  assert.deepStrictEqual(page.voice, [sent.body.items[0].text], "đọc to câu vừa gửi");

  // 23-12: trong phiên khám, nút kết thúc của bệnh nhân là "Về phiên khám" (không trùng "Kết thúc phiên" của bác sĩ);
  // đã gửi bác sĩ rồi thì về /ky-hieu ngay, không ở lại màn chọn vị trí.
  assert.ok(page.app.innerHTML.indexOf("Đã gửi cho bác sĩ") >= 0, "màn báo đã gửi");
  assert.ok(page.app.innerHTML.indexOf("Về cuộc trò chuyện") >= 0, "nút dưới là Về cuộc trò chuyện");
  assert.ok(page.app.innerHTML.indexOf("Kết thúc phiên") < 0, "không có chữ Kết thúc phiên trên máy bệnh nhân");
  assert.strictEqual(page.end.textContent, "Về phiên khám", "nút đầu trang cũng là Về phiên khám");
  page.click({ action: "finish" });
  assert.deepStrictEqual(page.replaced, ["/ky-hieu"], "đã gửi thì về phiên khám ngay");
  page.replaced.length = 0;
  // Gửi rồi thêm triệu chứng khác: chỉ gửi mục mới, không gửi lại mục cũ. Hai mục trước khi gửi thì đi chung một lần.
  const again = await open(ROOM);
  await addChestPain(again);
  again.click({ action: "save-more" });
  await addChestPain(again);
  again.click({ action: "save-send" });
  await wait(20);
  assert.strictEqual(again.posts[0].body.items.length, 2);
  again.click({ action: "more" });
  await addChestPain(again);
  again.click({ action: "save-send" });
  await wait(20);
  assert.deepStrictEqual(again.posts.map((p) => p.body.items.length), [2, 1]);
  // Gửi hỏng: giữ danh sách và còn nút để gửi lại.
  const broken = await open(ROOM), good = globalThis.fetch;
  await addChestPain(broken);
  globalThis.fetch = async (url, o) => url === "/v1/consult/events" ? { ok: false, status: 400, json: async () => ({}) } : good(url, o);
  broken.click({ action: "save-send" });
  await wait(20);
  assert.ok(broken.app.innerHTML.indexOf('data-action="send-doctor"') >= 0, "còn nút gửi lại");
  assert.ok(broken.status.textContent.indexOf("Chưa gửi được") === 0, broken.status.textContent);
  globalThis.fetch = good;
  broken.click({ action: "send-doctor" });
  await wait(20);
  assert.strictEqual(broken.posts.length, 1);

  // Ký hiệu cho từng ý hỏi thêm vùng bụng: đủ số ý như danh mục, tệp hình có thật, thứ tự theo NNKH.
  const source = fs.readFileSync(path.join(WEB, "symptom.js"), "utf8");
  const SIGNS = new Function(source.slice(source.indexOf("const PAIN="), source.indexOf("const stepOf=")) + "return SIGNS;")();
  for (const [id, set] of Object.entries(SIGNS.abdomen)) {
    const s = CATALOG.regions.find((r) => r.id === "abdomen").symptoms.find((x) => x.id === id);
    assert.strictEqual(set.kinds.length, s.ask ? s.ask.options.length : 0, id + ": số ý mô tả");
    assert.strictEqual(set.facts.length, s.facts.length, id + ": số ý khác");
    for (const step of set.kinds.concat(set.facts).flat()) {
      const [file, label, seconds] = step.split("|");
      assert.ok(fs.existsSync(path.join(WEB, file[0] === "~" ? "hinh_" + file.slice(1) + ".svg" : "clip_" + file + ".webp")), step);
      assert.ok(label && Number(seconds) > 1, step);
    }
  }
  const labels = (list) => list.map((x) => x.split("|")[1]);
  assert.deepStrictEqual(labels(SIGNS.abdomen.pain.facts[0]), ["Ăn", "Đau bụng", "Nhiều hơn"]);
  assert.deepStrictEqual(labels(SIGNS.abdomen.pain.facts[3]), ["Đau bụng", "Đột ngột"]);
  assert.deepStrictEqual(labels(SIGNS.abdomen.constipation.facts[0]), ["Nhiều ngày", "Đi vệ sinh", "Không có"]);

  // Chưa gửi: hỏi trước khi bỏ danh sách, rồi về /ky-hieu.
  const unsent = await open(ROOM);
  await addChestPain(unsent);
  unsent.click({ action: "finish" });
  assert.ok(unsent.app.innerHTML.indexOf("Về phiên khám?") >= 0, unsent.app.innerHTML.slice(0, 200));
  assert.deepStrictEqual(unsent.replaced, [], "chưa rời trang khi đang hỏi");
  unsent.click({ action: "end" });
  assert.deepStrictEqual(unsent.replaced, ["/ky-hieu"]);

  // Về: trang bệnh nhân quay lại /ky-hieu (vẫn trong phiên); trang thường giữ địa chỉ cũ.
  const back = await open(ROOM);
  back.click({ region: "chest" });
  back.brand.onclick({ preventDefault() {} });
  back.click({ action: "end" });
  assert.deepStrictEqual(back.replaced, ["/ky-hieu"]);
  const plain = await open({}, "?camera=phone");   // location là biến toàn cục: mở trang mới cho lần kiểm tra này
  plain.click({ region: "chest" });
  plain.brand.onclick({ preventDefault() {} });
  plain.click({ action: "end" });
  assert.deepStrictEqual(plain.replaced, ["/?camera=phone"]);
  console.log("PASS symptom_send");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
