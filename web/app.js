// Giao diện web cho server nhận diện. Giao thức: docs/protocol.md (phiên bản 2).
// Logic cụm/câu theo yanshee_client/state.py: mỗi (phiên, cụm) chỉ một câu, từ đến sau câu bị bỏ.
(function () {
"use strict";

var SEND_FPS = 30;
var JPEG_QUALITY = 0.8;
var SPEECH_MAX_AGE_S = 8;
var DRAIN_S = 9;            // sau khi bấm Dừng, vẫn chờ câu của cụm cuối (ghép câu ~2 s + Gemini tối đa 6 s)
var HISTORY_SIZE = 10;
var SEEN_SIZE = 300;

var PHASES = {
  waiting_frame: "Đang chờ hình từ camera…",
  waiting_motion: "Sẵn sàng · giữ tay trong khung và ký",
  waiting_rest: "Giữ tay yên một nhịp trong khung rồi bắt đầu ký",
  motion_onset: "Đang theo dõi động tác…",
  in_motion: "Đang theo dõi động tác…",
  insufficient_motion_evidence: "Chưa thấy rõ tay · giữ cả bàn tay trong khung",
  checking_visible_rest: "Dừng tay nhẹ khi ký xong · giữ tay trong khung",
  checking_renewed_motion: "Đang theo dõi ký hiệu tiếp theo…",
  completed_motion_cycle_next_active: "Đang theo dõi ký hiệu tiếp theo…",
  accepted: "Đã nhận · bạn có thể ký tiếp",
  unknown: "Chưa nhận ra ký hiệu · hãy thử lại",
  insufficient_landmarks: "Chưa thấy rõ tay · giữ tay trong khung rồi ký lại",
  stale_result: "Kết quả đến quá muộn · hãy ký lại",
  reject_hand_lost_unclear: "Mất dấu tay · giữ tay trong khung, dừng một nhịp rồi ký lại",
  reject_camera_stale: "Hình bị gián đoạn · giữ tay yên một nhịp rồi ký lại",
  reject_incomplete_deadline: "Chưa tách được ký hiệu · dừng tay nhẹ rồi ký lại",
  reject_short_or_partial: "Động tác quá ngắn · hãy ký trọn ký hiệu",
  processing_error: "Máy chủ gặp lỗi xử lý · hãy ký lại"
};
var SOURCES = {
  model: "Từ model",
  word: "Một từ, đọc nguyên",
  template: "Câu mẫu đã duyệt",
  gemini: "Gemini ghép câu từ các ký hiệu",
  words: "Nguyên các ký hiệu",
  interrupted: "Bị gián đoạn · giữ nguyên các ký hiệu"
};

function $(id) { return document.getElementById(id); }
function now() { return performance.now(); }
function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
function clock() { var d = new Date(); return d.toTimeString().slice(0, 8); }

// ---------- trạng thái ----------
var token = null;
var running = false;        // camera đang gửi ảnh
var draining = false;       // đã bấm Dừng, còn chờ câu cuối
var sessionId = null;
var cursor = 0;
var seq = 0;
var lastCapture = 0;
var stream = null;
var seen = [];
var phrases = [];           // [{key, phrase, state, incomplete, words:[text]}]
var finished = [];          // key của cụm đã có câu
var shownLog = [];
var soundOn = true;
var loopToken = 0;
var stats = { sent: 0, captured: 0, ticks: 0, waitMs: 0, fetchMs: 0, encodeMs: 0 };  // xem trong console: deafConnectStats
window.deafConnectStats = stats;

function remember(list, value, size) {
  list.push(value);
  if (list.length > size) list.shift();
}

// ---------- token ----------
async function loadToken() {
  var hash = new URLSearchParams(location.hash.slice(1));
  if (hash.get("token")) return hash.get("token");
  var res = await fetch("/web/config.json", { cache: "no-store" });
  if (!res.ok) throw new Error("no_token");
  return (await res.json()).token;
}

function auth(extra) {
  var h = token ? { Authorization: "Bearer " + token } : {};
  for (var k in extra || {}) h[k] = extra[k];
  return h;
}

// ---------- kết nối ----------
function setConn(text, kind) {
  var el = $("conn");
  el.textContent = text.charAt(0).toLowerCase() + text.slice(1);
  el.className = "conn" + (kind ? " " + kind : "");
}

async function openSession() {
  var res = await fetch("/v1/sessions", {
    method: "POST", headers: auth({ "Content-Type": "application/json" }),
    body: JSON.stringify({ client_id: "web-" + Math.random().toString(36).slice(2, 10) })
  });
  if (res.status === 401) throw httpError(401);
  if (res.status === 423) throw httpError(423);
  if (!res.ok) throw httpError(res.status);
  endSession();             // cụm của phiên cũ không còn câu nào đến
  sessionId = (await res.json()).session_id;
  cursor = 0;
  setConn("Đã kết nối", "ok");
}

function httpError(status) { var e = new Error("http_" + status); e.status = status; return e; }

function closeSession() {
  if (!sessionId) return;
  var id = sessionId;
  sessionId = null;
  fetch("/v1/sessions/" + id, { method: "DELETE", headers: auth(), keepalive: true }).catch(function () {});
}

// ---------- camera ----------
async function openCamera() {
  $("camera-title").textContent = "Đang mở camera…";
  stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } }
  });
  var video = $("video");
  video.srcObject = stream;
  await video.play();
  video.classList.add("on");
  $("video-empty").hidden = true;
  $("camera-title").textContent = "Camera đang mở";
  stream.getVideoTracks()[0].addEventListener("ended", function () {
    $("camera-title").textContent = "Camera bị ngắt · đang thử mở lại";
    stream = null;
  });
}

function closeCamera() {
  stopProducer();
  if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
  stream = null;
  var video = $("video");
  video.srcObject = null;
  video.classList.remove("on");
  $("video-empty").hidden = false;
  $("camera-title").textContent = "Camera đang tắt";
  setHands(false);
}

// Ảnh gửi đi: 640×480, cắt giữa nếu camera không phải 4:3, KHÔNG lật gương (protocol.md).
function capture() {
  var video = $("video");
  var w = video.videoWidth, h = video.videoHeight;
  if (!w || !h) return null;
  var canvas = $("canvas");
  var ctx = canvas.getContext("2d");
  var sw = w, sh = h;
  if (w / h > 4 / 3) sw = Math.round(h * 4 / 3); else sh = Math.round(w * 3 / 4);
  ctx.drawImage(video, (w - sw) / 2, (h - sh) / 2, sw, sh, 0, 0, 640, 480);
  var at = Math.max(Math.round(now()), lastCapture + 1);
  lastCapture = at;
  return new Promise(function (resolve) {
    canvas.toBlob(function (blob) { resolve(blob ? { blob: blob, at: at } : null); }, "image/jpeg", JPEG_QUALITY);
  });
}

// ---------- lấy ảnh ----------
// Mỗi khung camera mới chỉ được chụp một lần (không gửi ảnh trùng với mốc thời gian mới),
// và ảnh kế tiếp được nén trong lúc ảnh trước đang gửi, như yanshee_client/net.py.
var slot = null;
var slotWaiter = null;
var encoding = false;
var producerOn = false;

function startProducer() {
  if (producerOn) return;
  producerOn = true;
  var video = $("video");
  var perFrame = "requestVideoFrameCallback" in HTMLVideoElement.prototype;
  var lastTake = 0;
  function tick() {
    if (!producerOn) return;
    stats.ticks += 1;
    if (perFrame) video.requestVideoFrameCallback(tick); else setTimeout(tick, 1000 / SEND_FPS);
    if (encoding || !stream) return;
    var t = now();
    if (t - lastTake < 800 / SEND_FPS) return;      // trần khoảng SEND_FPS ảnh/s
    lastTake = t;
    encoding = true;
    Promise.resolve(capture()).then(function (f) {
      encoding = false;
      stats.captured += 1;
      stats.encodeMs += now() - t;
      if (!f) return;
      slot = f;                                       // ảnh mới thay ảnh cũ chưa gửi
      if (slotWaiter) { var w = slotWaiter; slotWaiter = null; w(); }
    }, function () { encoding = false; });
  }
  if (perFrame) video.requestVideoFrameCallback(tick); else tick();
}

function stopProducer() {
  producerOn = false;
  slot = null;
  if (slotWaiter) { var w = slotWaiter; slotWaiter = null; w(); }
}

function takeFrame(timeoutMs) {
  if (slot) { var f = slot; slot = null; return Promise.resolve(f); }
  return new Promise(function (resolve) {
    var timer = setTimeout(function () { slotWaiter = null; resolve(null); }, timeoutMs);
    slotWaiter = function () { clearTimeout(timer); var g = slot; slot = null; resolve(g); };
  });
}

// ---------- vòng gửi ảnh / nhận sự kiện ----------
async function loop(id) {
  var backoff = 200;
  var drainUntil = 0;
  while (id === loopToken) {
    try {
      if (!sessionId) await openSession();
      var res, sent;
      if (running) {
        if (!stream) { await openCamera(); startProducer(); }
        var waitFrom = now();
        var frame = await takeFrame(1000);
        stats.waitMs += now() - waitFrom;
        if (!frame || !running) continue;
        seq += 1;
        sent = now();
        stats.sent += 1;
        res = await fetch("/v1/sessions/" + sessionId + "/frames?after=" + cursor, {
          method: "POST", body: frame.blob,
          headers: auth({
            "Content-Type": "image/jpeg",
            "X-Frame-Seq": String(seq),
            "X-Capture-Ms": String(frame.at),
            "X-Frame-Age-Ms": (now() - frame.at).toFixed(1)
          })
        });
      } else if (draining) {
        if (!drainUntil) drainUntil = now() + DRAIN_S * 1000;
        if (now() > drainUntil || phrases.length === 0) break;
        await sleep(300);
        sent = now();
        res = await fetch("/v1/sessions/" + sessionId + "/events?after=" + cursor, { headers: auth() });
      } else {
        break;
      }
      if (running) stats.fetchMs += now() - sent;
      if (res.status === 409) { sessionId = null; continue; }
      if (!res.ok) throw httpError(res.status);
      handleState(await res.json(), (now() - sent) / 1000);
      backoff = 200;
      setConn("Đã kết nối", "ok");
    } catch (err) {
      if (id !== loopToken) break;
      if (err.status === 401) setConn("Sai mã kết nối", "bad");
      else if (err.status === 423) setConn("Thiết bị khác đang dùng · thử lại", "bad");
      else if (err.name === "NotAllowedError" || err.name === "NotFoundError" || err.name === "NotReadableError") {
        $("camera-title").textContent = "Không mở được camera";
        $("guidance").textContent = "Cho phép trình duyệt dùng camera, hoặc đóng ứng dụng khác đang dùng camera.";
        stream = null;
      } else setConn("Mất kết nối · đang thử lại", "bad");
      await sleep(backoff);
      backoff = Math.min(backoff * 2, 3000);
    }
  }
  if (id === loopToken) {
    draining = false;
    endSession();
    closeSession();
    render();
    $("subtitle").textContent = "Nhận diện ký hiệu · đã dừng";
    setConn("Đã dừng", "");
  }
}

function handleState(state, roundTrip, session) {
  session = session || sessionId;
  if (state.phase && running) $("guidance").textContent = PHASES[state.phase] || "Giữ tay trong khung";
  if (running) setHands(!!state.hands_visible);
  var events = state.events || [];
  for (var i = 0; i < events.length; i++) {
    var item = events[i];
    if (item.cursor > cursor) cursor = item.cursor;
    accept(item, item.age_ms / 1000 + roundTrip);
  }
  (state.phrases || []).forEach(function (status) {
    var p = findPhrase(session + ":" + status.phrase);
    if (!p) return;
    p.incomplete = p.incomplete || !!status.incomplete;
    if (status.state === "pending") p.state = "pending";
  });
  render();
}

function setHands(seenHands) {
  var el = $("hands");
  el.textContent = seenHands ? "Đã thấy tay" : "Chưa thấy tay";
  el.classList.toggle("seen", seenHands);
}

// ---------- cụm từ và câu ----------
function findPhrase(key) {
  for (var i = 0; i < phrases.length; i++) if (phrases[i].key === key) return phrases[i];
  return null;
}

function accept(item, ageS) {
  if (seen.indexOf(item.event_id) >= 0) return;
  remember(seen, item.event_id, SEEN_SIZE);
  var session = item.event_id.slice(0, item.event_id.lastIndexOf(":"));
  var key = session + ":" + item.phrase;
  if (item.phrase !== null && finished.indexOf(key) >= 0) return;
  if (item.kind === "word") {
    var p = findPhrase(key);
    if (!p) {
      phrases.forEach(function (old) { old.state = "pending"; });
      p = { key: key, phrase: item.phrase, state: "receiving", incomplete: false, words: [] };
      phrases.push(p);
      while (phrases.length > 8) keepWords(phrases[0]);
    }
    p.words.push(item.text);
    return;
  }
  if (item.phrase !== null) {
    phrases = phrases.filter(function (x) { return x.key !== key; });
    remember(finished, key, SEEN_SIZE);
  }
  addHistory(item.text, item.source, item.words || [], !!item.incomplete);
  speak(item, ageS);
}

function keepWords(p) {
  phrases = phrases.filter(function (x) { return x !== p; });
  remember(finished, p.key, SEEN_SIZE);
  addHistory(p.words.map(function (w) { return w + "."; }).join(" "), "interrupted", p.words, true);
}

function endSession() { phrases.slice().forEach(keepWords); }

function addHistory(text, source, words, incomplete) {
  shownLog.unshift({ text: text, source: source, words: words, incomplete: incomplete, time: clock() });
  if (shownLog.length > HISTORY_SIZE) shownLog.pop();
}

var lastWordsKey = null;
var lastHistoryKey = null;
var historyOpen = false;

// Bố cục theo màn hình "Hội thoại" của app Android: danh sách ký hiệu đánh số, "Dự đoán tạm" màu cam,
// "Câu diễn đạt" chữ lớn kèm nguồn câu và ký hiệu gốc. Chỉ dựng lại phần nào đổi nội dung: trang cập nhật
// 10 lần/giây, dựng lại sẽ chạy lại hiệu ứng làm chữ mờ, nhấp nháy.
function render() {
  var current = phrases.length ? phrases[phrases.length - 1] : null;
  var last = shownLog[0] || null;
  var shown = current ? current.words : (last ? last.words : []);

  var wordsKey = JSON.stringify([shown, !!current, running]);
  if (wordsKey !== lastWordsKey) {
    lastWordsKey = wordsKey;
    var words = $("words");
    words.textContent = "";
    words.className = "signs" + (current ? " pending" : "");
    if (!shown.length) {
      var empty = document.createElement("span");
      empty.className = "hint";
      empty.textContent = running ? "Hãy ký trước camera…" : "Chưa có ký hiệu nào.";
      words.appendChild(empty);
    }
    shown.forEach(function (w, i) {
      if (i) { var sep = document.createElement("span"); sep.className = "sep"; sep.textContent = "·"; words.appendChild(sep); }
      var item = document.createElement("span");
      item.className = "item";
      item.textContent = (i + 1) + ". " + w + ".";
      words.appendChild(item);
    });
  }
  $("incomplete").hidden = !(current ? current.incomplete : (last && last.incomplete));

  var tentative = $("tentative");
  if (current && current.words.length) {
    var lastWord = current.words[current.words.length - 1];
    tentative.textContent = (current.state === "pending" ? "Đang ghép câu · " : "Dự đoán tạm · ") + lastWord + ".";
    tentative.hidden = false;
  } else {
    tentative.hidden = true;
  }

  var sentence = $("sentence");
  sentence.textContent = last ? last.text : "…";
  sentence.className = "sentence" + (last ? "" : " empty");
  $("source").textContent = last ? (SOURCES[last.source] || "") : "";
  $("detail").textContent = last && last.words.length ? "Ký hiệu gốc: " + last.words.join(", ") : "";

  var older = shownLog.slice(1);
  var historyKey = JSON.stringify([historyOpen, older.map(function (h) { return [h.time, h.text, h.incomplete]; })]);
  if (historyKey === lastHistoryKey) return;
  lastHistoryKey = historyKey;
  var toggle = $("history-toggle");
  toggle.textContent = (historyOpen ? "Ẩn lịch sử · " : "Xem lịch sử · ") + older.length + " câu trước";
  toggle.setAttribute("aria-expanded", String(historyOpen));
  toggle.hidden = older.length === 0;
  var list = $("history");
  list.hidden = !historyOpen || older.length === 0;
  list.textContent = "";
  older.forEach(function (h) {
    var li = document.createElement("li");
    var t = document.createElement("time"); t.textContent = h.time; li.appendChild(t);
    li.appendChild(document.createTextNode(h.text));
    if (h.incomplete) { var tag = document.createElement("span"); tag.className = "tag"; tag.textContent = "Chưa nhận đủ"; li.appendChild(tag); }
    list.appendChild(li);
  });
}

// ---------- âm thanh ----------
var speechQueue = [];
var speaking = false;

function speak(item, ageS) {
  if (!item.audio || !soundOn || ageS >= SPEECH_MAX_AGE_S) return;
  speechQueue.push({ path: item.audio, deadline: now() + (SPEECH_MAX_AGE_S - ageS) * 1000 });
  if (!speaking) playNext();
}

async function playNext() {
  speaking = true;
  while (speechQueue.length) {
    var job = speechQueue.shift();
    var blob = null;
    while (now() < job.deadline && soundOn) {
      try {
        var res = await fetch(job.path, { headers: auth() });
        if (res.ok) { blob = await res.blob(); break; }
        if (res.status !== 503) break;
      } catch (e) { /* thử lại */ }
      await sleep(400);
    }
    if (!blob || !soundOn || now() >= job.deadline) continue;
    var url = URL.createObjectURL(blob);
    try {
      await new Promise(function (resolve) {
        var a = new Audio(url);
        a.onended = a.onerror = resolve;
        a.play().catch(function (e) {
          if (e && e.name === "NotAllowedError") $("sound-hint").hidden = false;
          resolve();
        });
      });
    } finally { URL.revokeObjectURL(url); }
  }
  speaking = false;
}

// ---------- chế độ xem: camera do yanshee_client đọc, trang chỉ hiển thị ----------
// Mặc định. Client Python gửi ảnh đều 30 ảnh/giây; trình duyệt không phải nén ảnh.
var CLIENT_MODE = new URLSearchParams(location.search).get("camera") !== "browser";
var watchedSession = null;

function viewerQuery() {
  var local = location.hostname === "127.0.0.1" || location.hostname === "localhost";
  return local || !token ? "" : "t=" + encodeURIComponent(token) + "&";
}

async function watchLoop(id) {
  var backoff = 200;
  while (id === loopToken) {
    try {
      var sent = now();
      var res = await fetch("/web/state?" + viewerQuery() + "after=" + (watchedSession ? cursor : 0), { cache: "no-store" });
      if (!res.ok) throw httpError(res.status);
      var state = await res.json();
      if (state.session !== watchedSession) {
        endSession();         // phiên cũ không còn câu nào đến
        watchedSession = state.session;
        cursor = 0;
        if (state.session) {  // phiên mới: bỏ các sự kiện cũ hơn lúc bắt đầu xem để không đọc lại
          state.events = state.events.filter(function (e) { return e.age_ms < 3000; });
        }
      }
      if (!state.session || !state.connected) {
        setConn("Chưa có camera", "bad");
        $("camera-title").textContent = "Đang chờ camera";
        $("guidance").textContent = "Đang chờ chương trình camera kết nối (yanshee_client).";
        setHands(false);
      } else if (state.frame_age_ms === null || state.frame_age_ms > 2000) {
        // Chương trình camera đã kết nối nhưng không gửi ảnh: webcam trên Jetson có vấn đề.
        setConn("Camera chưa gửi hình", "bad");
        $("camera-title").textContent = "Camera Jetson chưa gửi hình";
        $("guidance").textContent = "Kiểm tra webcam cắm vào Jetson. Trên Jetson: journalctl -u deafconnect-camera -n 40";
        setHands(false);
      } else {
        setConn("Đã kết nối", "ok");
        $("camera-title").textContent = "Camera đang mở";
      }
      if (state.session) handleState(state, (now() - sent) / 1000, state.session);
      else render();
      backoff = 200;
      await sleep(100);
    } catch (err) {
      setConn(err.status === 401 ? "Sai mã kết nối" : "Mất kết nối · đang thử lại", "bad");
      await sleep(backoff);
      backoff = Math.min(backoff * 2, 3000);
    }
  }
}

async function startViewer() {
  running = true;
  var img = $("preview");
  // Luồng MJPEG không bao giờ "tải xong": chỉ mở sau sự kiện load của trang, nếu không trình duyệt
  // báo đang tải mãi và WebView không gọi onPageFinished.
  var openPreview = function () { img.src = "/web/preview.mjpg?" + viewerQuery() + "r=" + Date.now(); };
  // Server giới hạn số luồng xem trước; bị từ chối hoặc luồng đứt thì 5 giây sau thử lại.
  img.addEventListener("error", function () { setTimeout(openPreview, 5000); });
  // Ảnh dọc (khung dọc cắt từ webcam): đổi khung camera sang 3:4 dọc như màn hình Android.
  // Luồng MJPEG không chắc có sự kiện load: kiểm tra cỡ ảnh mỗi giây.
  setInterval(function () {
    if (img.naturalWidth) document.querySelector(".camera").classList.toggle("portrait", img.naturalHeight > img.naturalWidth);
  }, 1000);
  if (document.readyState === "complete") openPreview();
  else window.addEventListener("load", openPreview, { once: true });
  img.classList.add("on");
  $("video-empty").hidden = true;
  $("toggle").textContent = "Xoá màn hình";
  $("toggle").classList.add("stop");
  $("subtitle").textContent = "Nhận diện ký hiệu · đang mở";
  render();
  loopToken += 1;
  watchLoop(loopToken);
}

function clearScreen() {
  phrases.slice().forEach(function (p) { remember(finished, p.key, SEEN_SIZE); });
  phrases = [];
  shownLog = [];
  speechQueue = [];
  render();
}

// ---------- nút ----------
async function start() {
  if (!token) {
    try { token = await loadToken(); }
    catch (e) {
      // Chế độ xem công khai: không có token vẫn xem được; server báo lỗi nếu cần token.
      if (CLIENT_MODE) return startViewer();
      setConn("Thiếu mã kết nối", "bad");
      $("guidance").textContent = "Mở trang này trên chính máy chạy server (http://127.0.0.1:8000), hoặc thêm #token=… vào địa chỉ.";
      return;
    }
  }
  if (CLIENT_MODE) return startViewer();
  if (!navigator.mediaDevices || !window.isSecureContext) {
    $("guidance").textContent = "Trình duyệt chỉ cho mở camera ở http://127.0.0.1 hoặc localhost.";
    return;
  }
  running = true;
  draining = false;
  $("toggle").textContent = "Dừng";
  $("toggle").classList.add("stop");
  $("subtitle").textContent = "Nhận diện ký hiệu · đang mở";
  render();
  loopToken += 1;
  loop(loopToken);
}

function stop() {
  running = false;
  draining = true;          // vòng lặp tự đóng phiên khi câu cuối đến hoặc hết hạn
  closeCamera();
  $("toggle").textContent = "Bắt đầu";
  $("toggle").classList.remove("stop");
  $("guidance").textContent = phrases.length ? "Đang chờ câu cuối cùng…" : "Đã dừng.";
  $("subtitle").textContent = "Nhận diện ký hiệu · đang dừng";
}

$("toggle").addEventListener("click", function () {
  if (CLIENT_MODE) return running ? clearScreen() : start();
  running ? stop() : start();
});
$("sound").addEventListener("click", function () {
  soundOn = !soundOn;
  this.setAttribute("aria-pressed", String(soundOn));
  if (!soundOn) speechQueue = [];
});
$("history-toggle").addEventListener("click", function () { historyOpen = !historyOpen; render(); });
$("fullscreen").addEventListener("click", function () {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(function () {});
});
window.addEventListener("pagehide", closeSession);
// Trình duyệt chỉ cho phát tiếng sau lần chạm/bấm đầu tiên vào trang.
document.addEventListener("pointerdown", function () { $("sound-hint").hidden = true; });
render();
// Chế độ xem tự chạy: màn hình kiosk không cần ai bấm. Nếu trình duyệt chặn tự phát tiếng,
// lần bấm đầu tiên (nút bất kỳ) sẽ mở khóa âm thanh.
if (CLIENT_MODE) start();
})();
