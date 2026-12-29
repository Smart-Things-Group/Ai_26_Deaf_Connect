// Gửi ảnh camera có hạn giờ (30-12-2026). Ảnh gửi lần lượt từng cái: một ảnh kẹt trên WiFi làm đứng khung xương và nhận diện
// 1-11 giây (log exe 02:43), tới nơi thì đã quá 500 ms nên server bỏ. Quá hạn: huỷ để trình duyệt mở kết nối mới, gửi ảnh mới nhất.
"use strict";
(function (root) {
  // Hạn nới dần khi hỏng liên tiếp, để mạng chậm đều vẫn đủ thời gian bắt tay TLS trên kết nối mới.
  var LIMITS_MS = [800, 1200, 2000, 3000];
  function create() {
    var slow = 0;
    // Trả {ok, status, json()} như fetch, phần thân đã đọc xong. Quá hạn thì ném lỗi có .slow = số lần quá hạn liên tiếp.
    return async function post(url, init) {
      var stop = root.AbortController ? new root.AbortController() : null, late = false, timer = null;
      if (stop) {
        init.signal = stop.signal;
        timer = setTimeout(function () { late = true; stop.abort(); }, LIMITS_MS[Math.min(slow, LIMITS_MS.length - 1)]);
      }
      try {
        var res = await fetch(url, init), body = res.ok ? await res.json() : null;
        slow = 0;
        return { ok: res.ok, status: res.status, json: function () { return Promise.resolve(body); } };
      } catch (e) {
        if (!late) throw e;
        slow += 1;
        throw Object.assign(new Error("frame_slow"), { slow: slow });
      } finally { clearTimeout(timer); }
    };
  }
  root.DcvFramePost = { create: create };
})(typeof window === "undefined" ? globalThis : window);
