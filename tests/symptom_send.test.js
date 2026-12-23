// Chạy: node jetson/tests/symptom_send.test.js
// Màn Mô tả triệu chứng mở từ iPad bệnh nhân trong phiên khám (22-12-2026): nút "Gửi cho bác sĩ" và quay về /patient/.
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
  page.click({ action: "save" });
  page.click({ action: "present" });
  await wait(10);
}
const ROOM = { dcv_role: "patient", dcv_consult_patient: JSON.stringify({ room: "r1", token: "P", seq: 3 }) };

(async () => {
  // Không có phiên khám: không có nút gửi (màn triệu chứng dùng một mình như trước).
  const alone = await open({}, "?camera=phone");
  await addChestPain(alone);
  assert.ok(alone.app.innerHTML.indexOf("Đọc toàn bộ") >= 0, "vẫn có Đọc toàn bộ");
  assert.ok(alone.app.innerHTML.indexOf('data-action="send-doctor"') < 0, "không có phiên khám thì không có nút gửi");
  const roleOnly = await open({ dcv_role: "patient" });
  await addChestPain(roleOnly);
  assert.ok(roleOnly.app.innerHTML.indexOf('data-action="send-doctor"') < 0, "phiên đã kết thúc (không còn token) thì không có nút gửi");

  // Có phiên khám: gửi danh sách có cấu trúc cho bác sĩ.
  const page = await open(ROOM);
  await addChestPain(page);
  assert.ok(page.app.innerHTML.indexOf("Gửi cho bác sĩ") >= 0, "có nút Gửi cho bác sĩ");
  assert.ok(page.app.innerHTML.indexOf("Đọc toàn bộ") >= 0, "vẫn giữ Đọc toàn bộ");
  page.click({ action: "send-doctor" });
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
  // đã gửi bác sĩ rồi thì về /patient/ ngay, không ở lại màn chọn vị trí.
  assert.ok(page.app.innerHTML.indexOf("Về phiên khám") >= 0, "nút dưới là Về phiên khám");
  assert.ok(page.app.innerHTML.indexOf("Kết thúc phiên") < 0, "không có chữ Kết thúc phiên trên máy bệnh nhân");
  assert.strictEqual(page.end.textContent, "Về phiên khám", "nút đầu trang cũng là Về phiên khám");
  page.click({ action: "finish" });
  assert.deepStrictEqual(page.replaced, ["/patient/"], "đã gửi thì về phiên khám ngay");
  page.replaced.length = 0;
  // Chưa gửi: hỏi trước khi bỏ danh sách, rồi về /patient/.
  const unsent = await open(ROOM);
  await addChestPain(unsent);
  unsent.click({ action: "finish" });
  assert.ok(unsent.app.innerHTML.indexOf("Về phiên khám?") >= 0, unsent.app.innerHTML.slice(0, 200));
  assert.deepStrictEqual(unsent.replaced, [], "chưa rời trang khi đang hỏi");
  unsent.click({ action: "end" });
  assert.deepStrictEqual(unsent.replaced, ["/patient/"]);

  // Về: trang bệnh nhân quay lại /patient/ (vẫn trong phiên); trang thường giữ địa chỉ cũ.
  const back = await open(ROOM);
  back.click({ region: "chest" });
  back.brand.onclick({ preventDefault() {} });
  back.click({ action: "end" });
  assert.deepStrictEqual(back.replaced, ["/patient/"]);
  const plain = await open({}, "?camera=phone");   // location là biến toàn cục: mở trang mới cho lần kiểm tra này
  plain.click({ region: "chest" });
  plain.brand.onclick({ preventDefault() {} });
  plain.click({ action: "end" });
  assert.deepStrictEqual(plain.replaced, ["/?camera=phone"]);
  console.log("PASS symptom_send");
  process.exit(0);
})().catch((e) => { console.error("FAIL", e.stack || e.message); process.exit(1); });
