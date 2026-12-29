// Máy khác (điện thoại, tablet) mở Trang chủ qua HTTPS: camera phải dùng phiên riêng /v1/phone-sessions, vì server chỉ
// trao mã kết nối chung (/web/config.json) cho trình duyệt trên chính máy chủ (lỗi camera không mở, 30-12-2026).
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const source = fs.readFileSync(path.join(__dirname, "..", "web", "app.js"), "utf8");
const from = source.indexOf("var REMOTE = "), to = source.indexOf("var watchedSession");
assert.ok(from > 0 && to > from);
function mode(role, url) {
  const u = new URL(url);
  const ctx = { ROLE: role, URLSearchParams, location: { protocol: u.protocol, hostname: u.hostname, search: u.search, hash: u.hash } };
  vm.runInNewContext(source.slice(from, to), ctx);
  return ctx.PHONE_MODE ? "phone" : ctx.CLIENT_MODE ? "viewer" : "browser";
}
for (const p of ["/", "/?camera=browser", "/?camera=phone"]) {
  assert.strictEqual(mode("", "https://192.168.1.2:8443" + p), "phone", p);
  assert.strictEqual(mode("", "https://192.168.50.1:8443" + p), "phone", p);
}
assert.strictEqual(mode("patient", "https://192.168.50.1:8443/ky-hieu"), "phone");
assert.strictEqual(mode("", "http://127.0.0.1:8765/?camera=browser"), "browser", "trên chính laptop: như cũ");
assert.strictEqual(mode("", "https://127.0.0.1:8443/?camera=browser"), "browser");
assert.strictEqual(mode("", "http://127.0.0.1:8090/"), "viewer", "webcam cắm vào Jetson: như cũ");
assert.strictEqual(mode("", "http://192.168.50.1:8090/"), "viewer", "HTTP không mở được camera: chỉ xem");
assert.strictEqual(mode("", "https://192.168.50.1:8443/?camera=browser#token=abc"), "browser", "địa chỉ có mã: như cũ");
console.log("web_remote_camera OK");
