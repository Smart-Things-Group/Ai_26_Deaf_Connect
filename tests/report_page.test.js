// Chạy: node jetson/tests/report_page.test.js
// Câu trình báo ghép theo mẫu cố định (web/report.js, DCV-107).
"use strict";
const assert = require("assert");
require("../web/report.js");
const { sentence, labels } = globalThis.DcvReport;
const draft = (d) => Object.assign({ event: "trom_cap", eventText: "", items: ["dien_thoai"], itemText: "", place: "", placeText: "", day: "", part: "" }, d);
const cases = [
  [{ place: "ben_xe", day: "today", part: "sáng" }, "Tôi bị lấy trộm điện thoại ở bến xe vào buổi sáng hôm nay."],
  [{ event: "roi", items: ["tien", "vi", "giay_to"], place: "con_duong", day: "yesterday" }, "Tôi làm rơi tiền, ví và giấy tờ trên đường hôm qua."],
  [{ event: "quen", items: [], itemText: "Mũ bảo hiểm Honda", place: "text", placeText: "ở công viên", day: "other", part: "tối" }, "Tôi để quên Mũ bảo hiểm Honda ở công viên vào buổi tối của một ngày trước đó."],
  [{ event: "cuop_giat", items: ["day_chuyen"], place: "nha_cua", day: "forgot" }, "Tôi bị cướp giật dây chuyền ở nhà. Tôi không nhớ mất lúc nào."],
  [{ event: "text", eventText: "Có người lừa tôi.", items: ["tien"], part: "chiều" }, "Có người lừa tôi. Tôi bị mất tiền vào buổi chiều."],
];
cases.forEach(([d, want]) => assert.strictEqual(sentence(draft(d)), want));
assert.deepStrictEqual(labels(draft({ place: "ben_xe", day: "today", part: "sáng" })), { event: "Bị lấy trộm", items: "Điện thoại", place: "Bến xe", time: "Hôm nay, buổi sáng" });
assert.strictEqual(labels(draft({ part: "sáng" })).time, "Buổi sáng");
assert.strictEqual(labels(draft({ day: "forgot" })).time, "Không nhớ ngày");
console.log("PASS report_page");
