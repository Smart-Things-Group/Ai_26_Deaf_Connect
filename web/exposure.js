/* Ngược sáng (27-12-2026): đo sáng ở mặt + thân người ký và tăng phơi sáng của camera khi người bị tối trên nền chói.
   Ngưỡng lấy từ mô phỏng experiments/backlight_spike (người ~70/255 khi ngược sáng, ~127 khi bình thường).
   Trình duyệt hoặc camera không cho chỉnh thì không làm gì, chỉ báo để người dùng đổi chỗ. Không lưu ảnh. */
(function (root) {
  "use strict";
  var DARK = 85, ENOUGH = 125, BRIGHT_BACK = 200, TARGET = 150, TOO_BRIGHT = 200, MAX_EV = 3, HOLD = 5;

  function rank(list, q) {
    list.sort(function (a, b) { return a - b; });
    return list.length ? list[Math.min(list.length - 1, Math.floor(q * list.length))] : 0;
  }
  // image: ImageData của ảnh gửi server đã thu nhỏ; pose: 33 điểm [x, y] (0-1) hoặc null.
  function meter(image, pose) {
    var w = image.width, h = image.height, box = [.35, .3, .65, .8];   // chưa có khung xương: giữa khung
    var nose = pose && pose[0], a = pose && pose[11], b = pose && pose[12];
    if (nose && a && b && Math.abs(a[0] - b[0]) > .05) {
      var half = Math.abs(a[0] - b[0]) * .35, mid = (a[0] + b[0]) / 2, neck = (a[1] + b[1]) / 2;
      box = [mid - half, nose[1] - (neck - nose[1]) * .5, mid + half, neck + (neck - nose[1])];
    }
    var person = [], back = [];
    for (var y = 0; y < h; y++) for (var x = 0; x < w; x++) {
      var i = (y * w + x) * 4, v = .299 * image.data[i] + .587 * image.data[i + 1] + .114 * image.data[i + 2];
      var u = (x + .5) / w, t = (y + .5) / h;
      if (u >= box[0] && u <= box[2] && t >= box[1] && t <= box[3]) person.push(v); else back.push(v);
    }
    return { person: rank(person, .5), background: rank(back, .9) };
  }
  function backlit(m) { return m.person < DARK && m.background > BRIGHT_BACK; }
  // Mức EV kế tiếp. Bằng mức cũ = không gọi camera.
  function next(ev, m, caps) {
    var range = caps && caps.exposureCompensation;
    if (!range || !(range.max > 0)) return ev;
    var step = range.step > 0 ? range.step : .5, want = ev;
    // Đã can thiệp thì tăng tới khi người đủ sáng: mô phỏng cho thấy +2..+3 EV nhận tốt hơn hẳn +1 EV.
    if (backlit(m) || ev > 0 && m.person < ENOUGH && m.background > BRIGHT_BACK) want = ev + Math.min(1, 2.2 * Math.log(TARGET / Math.max(m.person, 1)) / Math.LN2);
    else if (ev > 0 && m.person > TOO_BRIGHT) want = ev - .5;
    else return ev;
    want = Math.max(0, Math.min(want, MAX_EV, range.max));
    return Math.min(range.max, Math.round(Math.round(want / step) * step * 1000) / 1000);
  }
  function create(track) {
    var ev = 0, dark = 0, broken = false, busy = false, caps = {};
    try { caps = (track.getCapabilities && track.getCapabilities()) || {}; } catch (e) { caps = {}; }
    return {
      step: async function (image, pose) {
        if (busy) return;
        busy = true;
        try {
          var m = meter(image, pose), to = broken ? ev : next(ev, m, caps);
          dark = backlit(m) ? dark + 1 : 0;
          if (to !== ev) {
            await track.applyConstraints({ advanced: [{ exposureCompensation: to }] });
            ev = to;
          }
        } catch (e) { broken = true; } finally { busy = false; }
      },
      warning: function () { return dark >= HOLD; },
      info: function () { return { ev: ev, supported: !!caps.exposureCompensation && !broken }; }
    };
  }
  root.SignExposure = { meter: meter, next: next, create: create };
  if (typeof module !== "undefined") module.exports = root.SignExposure;
})(typeof window !== "undefined" ? window : globalThis);
