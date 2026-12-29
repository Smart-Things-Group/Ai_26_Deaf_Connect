// Camera của máy người nghe (/tro-chuyen, 29-12-2026): quay người đang ký, gửi ảnh cho server nhận diện, trả về từ và câu.
// Giao thức giống camera điện thoại của app.js (docs/protocol.md): POST /v1/phone-sessions rồi gửi từng ảnh 480 x 640.
// Ảnh chỉ gửi để nhận diện, trang không lưu ảnh hay video.
"use strict";
(function (root) {
  var GAP_MS = 26, DRAIN_MS = 9000;
  var BUSY = ["ready", "Đang ghi nhận…"];
  var PHASES = {
    waiting_frame: ["wait", "Đang mở camera…"], waiting_rest: ["wait", "Chờ người ký hạ tay"],
    reject_camera_stale: ["wait", "Hình bị gián đoạn, ký lại"], processing_error: ["off", "Lỗi xử lý ảnh, đang thử lại"],
    motion_onset: BUSY, in_motion: BUSY, checking_visible_rest: BUSY, checking_renewed_motion: BUSY, completed_motion_cycle_next_active: BUSY
  };
  function label(phase, hands) { return PHASES[phase] || ["ready", hands ? "Đang nhận ký hiệu" : "Đưa tay người ký vào khung"]; }

  // waiting: đã ký xong, server đang ghép câu. skeleton(khung xương, ms đi đường): tùy chọn.
  // h: { video, canvas, state(kind, text), words(list, waiting), skeleton(frame, ms), sentence({id, text, words}), closed() }
  function create(h) {
    var turn = 0, on = false, stream = null, facing = "environment", busy = false;
    var session = null, token = null, cursor = 0, seq = 0, lastAt = 0;
    var seen = [], words = {}, order = [], postFrame = root.DcvFramePost.create();

    function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
    function stopStream() {
      if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
      stream = null;
      h.video.srcObject = null;
    }
    async function openStream(my, exact) {
      var next = await navigator.mediaDevices.getUserMedia({ audio: false, video: {
        facingMode: exact ? { exact: facing } : facing, width: { ideal: 1280 }, height: { ideal: 960 }, frameRate: { ideal: 30 } } });
      if (my !== turn || !on) { next.getTracks().forEach(function (t) { t.stop(); }); return; }   // đã đóng trong lúc xin quyền
      stream = next;
      h.video.srcObject = next;
      h.video.classList.toggle("mirror", facing === "user");
      next.getVideoTracks()[0].addEventListener("ended", function () { if (stream === next) stream = null; });
      await h.video.play();
    }
    function grab() {
      var w = h.video.videoWidth, v = h.video.videoHeight;
      if (!w || !v) return Promise.resolve(null);
      var c = h.canvas, ratio = c.width / c.height, sw = w, sh = v;
      if (w / v > ratio) sw = Math.round(v * ratio); else sh = Math.round(w / ratio);
      c.getContext("2d").drawImage(h.video, (w - sw) / 2, (v - sh) / 2, sw, sh, 0, 0, c.width, c.height);
      var at = lastAt = Math.max(Math.round(performance.now()), lastAt + 1);
      return new Promise(function (done) { c.toBlob(function (b) { done(b && { blob: b, at: at }); }, "image/jpeg", .8); });
    }
    function auth(extra) {
      var out = { Authorization: "Bearer " + token };
      for (var k in extra || {}) out[k] = extra[k];
      return out;
    }
    async function openSession() {
      var res = await fetch("/v1/phone-sessions", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ client_id: "partner-" + Math.random().toString(36).slice(2, 10) }) });
      if (!res.ok) throw Object.assign(new Error("session"), { status: res.status });
      var data = await res.json();
      session = data.session_id; token = data.session_token; cursor = 0; words = {}; order = [];
    }
    function closeSession() {
      if (!session) return;
      fetch("/v1/sessions/" + session, { method: "DELETE", headers: auth(), keepalive: true }).catch(function () { /* server tự dọn */ });
      session = null;
    }
    function receive(state, ms) {
      if (on && h.skeleton) h.skeleton(state.skeleton, ms || 0);
      if (on) { var now = label(state.phase, state.hands_visible); h.state(now[0], now[1]); }
      (state.events || []).forEach(function (e) {
        if (e.cursor > cursor) cursor = e.cursor;
        if (seen.indexOf(e.event_id) >= 0) return;
        seen.push(e.event_id); if (seen.length > 200) seen.shift();
        if (e.kind === "word") {
          if (!words[e.phrase]) { words[e.phrase] = []; order.push(e.phrase); }
          words[e.phrase].push(e.text);
        } else {
          delete words[e.phrase]; order = order.filter(function (p) { return p !== e.phrase; });
          if (e.kind === "sentence") h.sentence({ id: e.event_id, text: e.text, words: (e.words || []).slice() });
        }
      });
      var last = order[order.length - 1];
      h.words(order.length ? words[last].slice() : [], (state.phrases || []).some(function (p) { return p.phrase === last && p.state === "pending"; }));
    }
    async function loop(my) {
      var wait = 200, drainUntil = 0, ready = null;
      while (my === turn) {
        try {
          if (!on) {   // đã đóng camera: chờ câu đang ghép dở
            if (!session || !order.length) break;
            drainUntil = drainUntil || performance.now() + DRAIN_MS;
            if (performance.now() > drainUntil) break;
            await sleep(300);
            var left = await fetch("/v1/sessions/" + session + "/events?after=" + cursor, { headers: auth() });
            if (!left.ok) break;
            receive(await left.json());
            continue;
          }
          if (busy) { await sleep(100); continue; }
          if (!session) await openSession();
          if (!stream) { h.state("wait", "Đang mở camera…"); await openStream(my, false); if (!stream) continue; }
          var frame = await (ready || grab());
          ready = null;
          if (!frame) { await sleep(60); continue; }
          var next = sleep(Math.max(0, GAP_MS - (performance.now() - frame.at))).then(function () { return on && stream && !busy ? grab() : null; });
          next.catch(function () { /* camera vừa đóng */ });
          var sent = performance.now();
          var res = await postFrame("/v1/sessions/" + session + "/frames?after=" + cursor, { method: "POST", body: frame.blob,
            headers: auth({ "Content-Type": "image/jpeg", "X-Frame-Seq": String(++seq), "X-Capture-Ms": String(frame.at),
                            "X-Frame-Age-Ms": (performance.now() - frame.at).toFixed(1) }) });
          if (res.status === 409 || res.status === 401) { session = null; continue; }
          if (!res.ok) throw Object.assign(new Error("frame"), { status: res.status });
          ready = next;   // ảnh kế tiếp đã nén trong lúc ảnh này đang gửi
          receive(await res.json(), performance.now() - sent);
          wait = 200;
        } catch (e) {
          if (my !== turn || !on) continue;
          if (e.slow) { ready = null; if (e.slow > 1) h.state("off", "WiFi yếu, hình gửi đi bị chậm"); continue; }   // bỏ ảnh kẹt, gửi ảnh mới
          if (/NotAllowed|NotFound|NotReadable|Overconstrained/.test(e.name || "")) {
            stopStream();
            h.state("off", e.name === "NotAllowedError" ? "Hãy cho phép trang dùng camera" : "Không mở được camera");
          } else h.state("off", e.status === 423 ? "Máy nhận diện đang bận, đang thử lại" : "Mất kết nối, đang thử lại");
          ready = null;
          await sleep(wait); wait = Math.min(wait * 2, 3000);
        }
      }
      if (my !== turn) return;
      closeSession();
      h.words([], false);
      h.closed();
    }
    return {
      supported: function () { return !!(root.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia); },
      isOn: function () { return on; },
      open: function () { if (on) return; on = true; turn += 1; closeSession(); loop(turn); },
      // Tắt hình ngay; câu đang ghép dở vẫn được chờ rồi mới gọi closed().
      close: function () { if (!on) return; on = false; stopStream(); },
      // Bỏ hẳn, không chờ câu dở (phiên kết thúc, rời trang).
      drop: function () { on = false; turn += 1; stopStream(); closeSession(); },
      flip: async function () {
        if (!on || busy) return true;
        busy = true;
        var my = turn, old = facing;
        facing = facing === "user" ? "environment" : "user";
        stopStream();
        try { await openStream(my, true); return true; }
        catch (e) { facing = old; return false; }   // vòng lặp tự mở lại camera cũ
        finally { busy = false; }
      }
    };
  }
  root.DcvPartnerCamera = { create: create, label: label };
})(typeof window === "undefined" ? globalThis : window);
