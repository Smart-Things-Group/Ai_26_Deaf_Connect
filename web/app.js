// Giao diện web cho server nhận diện. Giao thức: docs/protocol.md (phiên bản 2).
// Logic cụm/câu theo yanshee_client/state.py: mỗi (phiên, cụm) chỉ một câu, từ đến sau câu bị bỏ.
(function () {
"use strict";

// Đổi mỗi lần sửa web: dòng chẩn đoán ở Trang chủ cho biết máy đang chạy đúng bản chưa.
var WEB_BUILD = "2026-12-30-network";
// Trang /ky-hieu (máy người ký trong phiên trò chuyện; địa chỉ cũ /ky-hieu): luôn dùng camera của iPad, không lưu hội thoại,
// patient.js điều khiển qua window.DeafConnectSign. Mọi địa chỉ khác giữ hành vi cũ.
var ROLE = /^\/(ky-hieu|patient)\/?$/.test(location.pathname || "") ? "patient" : "";
var skeleton = window.SignSkeleton ? window.SignSkeleton.create(document.getElementById("skeleton"), function () {
  var media = $(CLIENT_MODE ? "preview" : "video");
  if (!running || currentPage !== "sign" || linkProblem || cameraSwitch || !media.classList.contains("on")) return null;
  var w = CLIENT_MODE ? media.naturalWidth : media.videoWidth;
  var h = CLIENT_MODE ? media.naturalHeight : media.videoHeight;
  if (!w || !h) return null;
  return { width: media.clientWidth, height: media.clientHeight, sourceWidth: w, sourceHeight: h,
    cropped: !CLIENT_MODE, cover: ROLE === "patient", mirrored: CLIENT_MODE || !media.classList.contains("rear") };
}) : { clear: function () {}, update: function () {} };
var SEND_FPS = 30;
var JPEG_QUALITY = 0.8;
var FINISH_S = 5;           // bấm Về hội thoại khi cụm còn đang nhận: camera chạy tiếp tối đa 5 s để server đóng cụm bình thường
var DRAIN_S = 9;            // sau khi bấm Dừng, vẫn chờ câu của cụm cuối (ghép câu ~2 s + Gemini tối đa 6 s)
var HISTORY_SIZE = 10;
var SEEN_SIZE = 300;

// Nhãn trên camera cho người ký biết hệ thống đã sẵn sàng ghi nhận chưa: [mức, nhãn, câu hướng dẫn].
// Mức: off (lỗi, không ký được), wait (chưa ký được), ready (bắt đầu ký), busy (đang ghi nhận), done (vừa nhận).
// Trước 08-12, waiting_rest cũng báo "Sẵn sàng" dù hệ thống còn chờ tay yên và bỏ qua động tác lúc đó.
var CONNECTING = ["off", "Đang kết nối…", "Đang kết nối tới máy nhận diện."];
var PAUSED = ["wait", "Tạm dừng · đang xem avatar ký", "Chạm vào khung camera để ký tiếp."];
var BUSY = ["busy", "Đang ghi nhận…", "Ký trọn động tác, rồi dừng nhẹ."];
var PHASES = {
  waiting_frame: ["wait", "Đang mở camera và model", "Chờ vài giây, chưa ký được."],
  waiting_rest: ["wait", "Chưa sẵn sàng · hạ tay", "Hạ tay xuống hoặc giữ yên tay một chút, rồi bắt đầu ký."],
  reject_camera_stale: ["wait", "Hình bị gián đoạn", "Hạ tay xuống rồi ký lại ký hiệu vừa rồi."],
  processing_error: ["off", "Lỗi xử lý ảnh", "Hệ thống đang thử lại. Chờ vài giây rồi ký lại."],
  motion_onset: BUSY, in_motion: BUSY, checking_visible_rest: BUSY, checking_renewed_motion: BUSY,
  completed_motion_cycle_next_active: BUSY,
  accepted: ["done", "Đã nhận · ký tiếp", "Bạn có thể ký ký hiệu tiếp theo."]
};
function readyFor(phase, handsVisible) {
  if (PHASES[phase]) return PHASES[phase];
  return handsVisible ? ["ready", "Sẵn sàng · bắt đầu ký", "Ký trọn động tác, dừng nhẹ giữa các ký hiệu."]
                      : ["ready", "Sẵn sàng · đưa tay vào khung", "Đưa tay vào khung rồi bắt đầu ký."];
}
var MIN_PROCESSED_FPS = 12;   // A5 cần khoảng 12 ảnh/s qua nhận diện
var SOURCES = {
  model: "Từ model",
  word: "Một từ, đọc nguyên",
  template: "Câu mẫu đã duyệt",
  gemini: "AI phiên dịch",
  ai: "AI phiên dịch",
  words: "Nguyên các ký hiệu (AI không dùng được)",
  interrupted: "Bị gián đoạn · giữ nguyên các ký hiệu"
};

function $(id) { return document.getElementById(id); }
var linkProblem = null;       // lỗi kết nối/camera đang có; khi có thì nhãn không báo "Sẵn sàng"
function showReady(info) {
  var pill = $("ready-pill");
  pill.className = "ready-pill " + info[0];
  $("ready-text").textContent = info[1];
  $("guidance").textContent = info[2];
}
// Lỗi kết nối hoặc camera: nhãn đỏ, câu hướng dẫn nói cách sửa.
function showProblem(label, guidance) {
  skeleton.clear();
  linkProblem = ["off", label, guidance];
  showReady(linkProblem);
}
// Tốc độ khung ảnh: camera gửi lên và số ảnh qua nhận diện mỗi giây (server tính, xem hub._Rate).
function showFps(state) {
  var el = $("fps");
  if (!state || typeof state.camera_fps !== "number") { el.textContent = "— FPS"; el.className = "fps"; return; }
  var camera = Math.round(state.camera_fps), processed = Math.round(state.processed_fps || 0);
  el.textContent = camera + " FPS · xử lý " + processed;
  el.title = "Camera gửi " + camera + " ảnh/giây, nhận diện xử lý " + processed + " ảnh/giây";
  el.className = "fps" + (camera > 0 && processed < MIN_PROCESSED_FPS ? " low" : "");
}
// Ghi chú nhỏ trên camera, chỉ hiện khi có vấn đề (camera chưa gửi hình, chưa kết nối...).
function setCameraNote(text) {
  var el = $("camera-title");
  el.textContent = text || "";
  el.hidden = !text;
}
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
var leaving = false;         // đang chờ cụm cuối đóng trước khi rời màn Ký hiệu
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
  el.parentNode.hidden = kind !== "bad";   // chân trang chỉ hiện khi có lỗi (WebView cũ không có CSS :has)
}

async function openSession() {
  var res = await fetch(PHONE_MODE ? "/v1/phone-sessions" : "/v1/sessions", {
    method: "POST", headers: PHONE_MODE ? { "Content-Type": "application/json" } : auth({ "Content-Type": "application/json" }),
    body: JSON.stringify({ client_id: "web-" + Math.random().toString(36).slice(2, 10) })
  });
  if (res.status === 401) throw httpError(401);
  if (res.status === 423) throw httpError(423);
  if (!res.ok) throw httpError(res.status);
  endSession();             // cụm của phiên cũ không còn câu nào đến
  var opened = await res.json();
  sessionId = opened.session_id;
  if (PHONE_MODE) token = opened.session_token;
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
var facing = "user";          // camera đang dùng khi trình duyệt/điện thoại tự mở camera: "user" (trước) hoặc "environment" (sau)
var cameraSwitch = null;      // Promise khi đang đổi camera: vòng gửi ảnh chờ xong mới mở lại
function cameraConstraints(face, exact) {
  var mode = exact ? { exact: face } : face;
  // Máy tính bảng bệnh nhân (27-12): camera trả khung ngang 640x480 thì vùng 3:4 gửi đi chỉ còn 360x480 rồi bị phóng to.
  // Xin khung lớn hơn (ideal, không bắt buộc) để vùng cắt đủ điểm ảnh; ảnh gửi server vẫn 480x640.
  if (ROLE === "patient") return { audio: false, video:
    { facingMode: mode, width: { ideal: 1280 }, height: { ideal: 960 }, frameRate: { ideal: 30 } } };
  return { audio: false, video: PHONE_MODE
    ? { facingMode: mode, width: { ideal: 480 }, height: { ideal: 640 }, frameRate: { ideal: 30 } }
    : { facingMode: mode, width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } } };
}
// Ngược sáng (27-12): chỉ trang /ky-hieu. Đo sáng ở người ký mỗi 0,7 s trên ảnh sắp gửi, xem web/exposure.js.
var exposure = null, exposureAt = 0, exposureCanvas = null, lastPose = null;
var BACKLIT = ["wait", "Ngược sáng · khó thấy tay", "Đèn hoặc cửa sổ ở sau lưng người ký. Xoay máy hoặc tắt đèn phía sau."];
function checkExposure(canvas) {
  if (!exposure || now() - exposureAt < 700) return;
  exposureAt = now();
  try {
    if (!exposureCanvas) { exposureCanvas = document.createElement("canvas"); exposureCanvas.width = 48; exposureCanvas.height = 64; }
    var small = exposureCanvas.getContext("2d", { willReadFrequently: true });
    small.drawImage(canvas, 0, 0, 48, 64);
    exposure.step(small.getImageData(0, 0, 48, 64), lastPose);
  } catch (e) { exposure = null; }   // không đo được thì thôi, không ảnh hưởng việc gửi ảnh
}
async function useStream(next, face) {
  stream = next;
  var video = $("video");
  video.srcObject = stream;
  // Camera trước hiện như gương; camera sau hiện đúng chiều. Ảnh gửi server không lật trong cả hai trường hợp.
  video.classList.toggle("rear", face === "environment");
  await video.play();
  video.classList.add("on");
  $("video-empty").hidden = true;
  setCameraNote(null);
  var track = stream.getVideoTracks()[0];
  exposure = ROLE === "patient" && window.SignExposure ? window.SignExposure.create(track) : null;
  track.addEventListener("ended", function () {
    if (stream !== next) return;   // luồng cũ bị dừng do đổi camera
    setCameraNote("Camera bị ngắt · đang thử mở lại");
    stream = null;
  });
}
async function openCamera() {
  setCameraNote(null);
  await useStream(await navigator.mediaDevices.getUserMedia(cameraConstraints(facing, false)), facing);
}
function cameraToast(text) {
  var el = $("camera-toast");
  el.textContent = text; el.hidden = false;
  clearTimeout(cameraToast.timer);
  cameraToast.timer = setTimeout(function () { el.hidden = true; }, 4000);
}
// Đổi camera trước/sau. Không đổi được thì báo lý do và giữ camera cũ.
async function switchCamera() {
  skeleton.clear();
  if (cameraSwitch) return;
  if (CLIENT_MODE) {
    cameraToast("Đang dùng webcam gắn với máy Jetson nên không đổi camera trước/sau được. "
      + "Đổi camera chỉ có khi ký bằng camera của chính điện thoại (bản HTTPS).");
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices || !stream) {
    cameraToast("Thiết bị này chưa mở camera nên chưa đổi được.");
    return;
  }
  var cams = (await navigator.mediaDevices.enumerateDevices()).filter(function (d) { return d.kind === "videoinput"; });
  if (cams.length < 2) { cameraToast("Thiết bị này chỉ có một camera, không đổi trước/sau được."); return; }
  var next = facing === "user" ? "environment" : "user";
  var name = next === "user" ? "camera trước" : "camera sau";
  var done;
  cameraSwitch = new Promise(function (r) { done = r; });
  // Nhiều điện thoại không mở được hai camera cùng lúc: dừng camera cũ trước.
  var old = stream;
  stream = null;
  old.getTracks().forEach(function (t) { t.stop(); });
  try {
    await useStream(await navigator.mediaDevices.getUserMedia(cameraConstraints(next, true)), next);
    facing = next;
    cameraToast("Đã chuyển sang " + name + ".");
  } catch (e) {
    cameraToast("Thiết bị không hỗ trợ " + name + ". Vẫn dùng camera cũ.");
    try { await useStream(await navigator.mediaDevices.getUserMedia(cameraConstraints(facing, false)), facing); }
    catch (e2) { setCameraNote("Không mở lại được camera"); }
  } finally {
    cameraSwitch = null; done();
  }
}

function closeCamera() {
  skeleton.clear();
  stopProducer();
  if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
  stream = null;
  var video = $("video");
  video.srcObject = null;
  video.classList.remove("on");
  $("video-empty").hidden = false;
  setCameraNote(null);
}

// Ảnh gửi đi: 640×480 (webcam) hoặc 480×640 (điện thoại), cắt giữa, KHÔNG lật gương.
function capture() {
  var video = $("video");
  var w = video.videoWidth, h = video.videoHeight;
  if (!w || !h) return null;
  var canvas = $("canvas");
  var ctx = canvas.getContext("2d");
  var sw = w, sh = h;
  var canvasW = canvas.width, canvasH = canvas.height, ratio = canvasW / canvasH;
  if (w / h > ratio) sw = Math.round(h * ratio); else sh = Math.round(w / ratio);
  ctx.drawImage(video, (w - sw) / 2, (h - sh) / 2, sw, sh, 0, 0, canvasW, canvasH);
  checkExposure(canvas);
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
var postFrame = window.DcvFramePost ? window.DcvFramePost.create() : function (url, init) { return fetch(url, init); };
async function loop(id) {
  var backoff = 200;
  var drainUntil = 0;
  while (id === loopToken) {
    try {
      if (!sessionId) await openSession();
      var res, sent;
      if (running && pausedNow()) {
        // Avatar đang ký trên iPad: ngừng chụp và gửi ảnh, vẫn đọc câu của cụm vừa xong (như nhánh draining).
        if (producerOn) stopProducer();
        await sleep(300);
        if (!running || !pausedNow()) continue;
        sent = now();
        res = await fetch("/v1/sessions/" + sessionId + "/events?after=" + cursor, { headers: auth() });
      } else if (running) {
        if (cameraSwitch) await cameraSwitch;
        if (!stream) { await openCamera(); startProducer(); }
        if (!producerOn) startProducer();
        var waitFrom = now();
        var frame = await takeFrame(1000);
        stats.waitMs += now() - waitFrom;
        if (!frame || !running) continue;
        seq += 1;
        sent = now();
        stats.sent += 1;
        res = await postFrame("/v1/sessions/" + sessionId + "/frames?after=" + cursor, {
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
      if (running && !pausedNow()) stats.fetchMs += now() - sent;
      if (res.status === 409) { sessionId = null; continue; }
      if (!res.ok) throw httpError(res.status);
      linkProblem = null;
      handleState(await res.json(), (now() - sent) / 1000);
      backoff = 200;
      setConn("Đã kết nối", "ok");
    } catch (err) {
      if (id !== loopToken) break;
      if (err.slow) {   // ảnh kẹt trên WiFi đã bị huỷ: gửi ngay ảnh mới, chỉ báo khi kẹt liên tiếp
        if (err.slow > 1) { setConn("WiFi yếu", "bad"); showProblem("WiFi yếu", "Hình gửi đi bị chậm. Lại gần bộ phát WiFi hơn."); }
        continue;
      }
      if (err.status === 401) { setConn("Sai mã kết nối", "bad"); showProblem("Chưa kết nối", ROLE === "patient" ? "Camera chưa vào được máy nhận diện. Đang thử lại…" : "Mã kết nối không đúng."); }
      else if (err.status === 423) {
        setConn("Thiết bị khác đang dùng · thử lại", "bad");
        showProblem("Máy nhận diện đang bận", "Thiết bị khác đang dùng. Đang thử lại…");
      } else if (err.name === "NotAllowedError" || err.name === "NotFoundError" || err.name === "NotReadableError") {
        setCameraNote("Không mở được camera");
        showProblem("Chưa mở được camera", "Cho phép dùng camera, hoặc đóng ứng dụng khác đang dùng camera.");
        stream = null;
      } else { setConn("Mất kết nối · đang thử lại", "bad"); showProblem("Mất kết nối", "Đang kết nối lại tới máy nhận diện…"); }
      await sleep(backoff);
      backoff = Math.min(backoff * 2, 3000);
    }
  }
  if (id === loopToken) {
    draining = false;
    endSession();
    closeSession();
    render();
    setConn("Đã dừng", "");
  }
}

function handleState(state, roundTrip, session) {
  skeleton.update(state.skeleton, roundTrip * 1000);
  lastPose = state.skeleton && state.skeleton.pose && state.skeleton.pose.length ? state.skeleton.pose : null;
  session = session || sessionId;
  if (running && !leaving) {
    var ready = readyFor(state.phase, state.hands_visible);
    if (exposure && exposure.warning() && ready[0] === "ready") ready = BACKLIT;
    showReady(linkProblem || (pausedNow() ? PAUSED : ready));
    showFps(state);
  }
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
  lastPhase = state.phase || "";
  reportActivity();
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
  addHistory(item.text, item.source, item.words || [], !!item.incomplete, item.ai_corrections || [], item.ai_confidence || "");
  if (item.kind === "sentence") {
    var said = { id: item.event_id, text: item.text, words: Array.isArray(item.words) ? item.words.slice() : [],
                 incomplete: !!item.incomplete };
    sentenceHooks.forEach(function (fn) { fn(said); });
  }
  if (signCaptureActive) speakSign(item.text);
  if (signCaptureActive) {
    signDraftParts.push({ id: item.event_id, text: item.text, words: Array.isArray(item.words) ? item.words.slice() : [] });
    if (currentPage === "conversation") {
      pendingSign = { parts: signDraftParts.slice(),
        id: signDraftParts.map(function (x) { return x.id; }).join("|"),
        text: signDraftParts.map(function (x) { return x.text; }).join(" ") };
    }
    renderConversation();
  }
}

function keepWords(p) {
  phrases = phrases.filter(function (x) { return x !== p; });
  remember(finished, p.key, SEEN_SIZE);
  addHistory(p.words.map(function (w) { return w + "."; }).join(" "), "interrupted", p.words, true);
}

function endSession() { phrases.slice().forEach(keepWords); }

function addHistory(text, source, words, incomplete, corrections, confidence) {
  shownLog.unshift({ text: text, source: source, words: words, incomplete: incomplete, time: clock(),
                     corrections: corrections || [], confidence: confidence || "" });
  if (shownLog.length > HISTORY_SIZE) shownLog.pop();
}

var lastWordsKey = null;

// Dòng chữ lớn: chỉ các từ của cụm đang ký. Cụm thành câu thì dòng từ trống, câu hiện ở khối "Phiên dịch".
// Trước 11-12 dòng này giữ 12 từ gần nhất của mọi lần ký nên dồn đống (chủ dự án 11-12).
function currentWords() {
  var p = phrases[phrases.length - 1];
  return p ? p.words : [];
}
function render() {
  var words = currentWords(), wordsKey = JSON.stringify(words);
  if (wordsKey !== lastWordsKey) {
    lastWordsKey = wordsKey;
    var line = $("words");
    line.textContent = "";
    words.forEach(function (w, i, list) {
      if (i) line.appendChild(document.createTextNode(" "));
      var item = document.createElement("span");
      item.className = i === list.length - 1 ? "item" : "";
      item.textContent = w;
      line.appendChild(item);
    });
  }
  var last = shownLog[0] || null;
  var pending = phrases.length && phrases[phrases.length - 1].state === "pending";
  var sentence = $("sentence");
  // Đang chờ câu mới thì không để câu cũ đứng yên: người ký tưởng máy không nhận.
  sentence.textContent = last && !pending ? last.text : "…";
  sentence.className = "ai" + (last && !pending ? "" : " empty");
  sentence.parentNode.hidden = !last;   // khối Phiên dịch chỉ hiện khi đã có câu; lúc chờ có phụ đề trên camera
  if (pending && !signSpeaking && voiceKind !== "wait") setVoiceNote("Chờ câu phiên dịch xong để đọc…", "wait");
  $("replay-voice").disabled = !lastSignText;
  showCompose();
  // Giao diện không nói AI đã sửa hay can thiệp (chủ dự án 04-12); chỗ sửa chỉ ghi trong logs/recognized.csv trên Jetson.
  var notes = [];
  if (last && last.incomplete) notes.push("Có thể thiếu ký hiệu");
  if (signDraftParts.length > 1) notes.push(signDraftParts.length + " câu sẽ đưa về trò chuyện");
  $("source").textContent = notes.join(" · ");
  renderConversation();
}

// Phụ đề ở đáy camera: các ký hiệu đã nhận; chữ chạy sáng (lớp waiting) trong lúc server ghép câu.
// partnerLive: câu đang nhận qua camera của người nghe (patient.js đưa vào), hiện cả lúc còn đang ký vì camera máy này nghỉ.
var partnerLive = null, composeKey = "";
function showCompose() {
  var own = phrases.filter(function (p) { return p.state === "pending"; })[0], box = $("compose");
  var words = own ? own.words : partnerLive ? partnerLive.words : [], waiting = !!own || !!(partnerLive && partnerLive.waiting);
  var key = words.length ? (own ? own.key : "p") + "|" + waiting + "|" + words.join("|") : "";
  if (key === composeKey) return;
  composeKey = key;
  box.hidden = !key;
  if (!key) return;
  box.className = "compose" + (waiting ? " waiting" : "");
  $("compose-signs").textContent = words.join(" · ");
}

// Mỗi lần mở màn Ký hiệu bắt đầu trống. Cụm còn dở của lần trước đánh dấu đã xong,
// để câu đến muộn của nó không hiện ở lần mới (bản nháp hội thoại cũng bị bỏ lúc mở).
function clearSignScreen() {
  phrases.forEach(function (p) { remember(finished, p.key, SEEN_SIZE); });
  phrases = []; shownLog = [];
  lastWordsKey = null;
  linkProblem = null;
  showReady(CONNECTING);   // chưa có trạng thái mới từ server thì chưa báo "Sẵn sàng"
  showFps(null);
  lastSignText = "";
  setVoiceNote("Câu phiên dịch sẽ được đọc tự động.", "wait");
  $("camera-toast").hidden = true;
  render();
}

// Dữ liệu Hội thoại ở mỗi trình duyệt. Video/landmark vẫn chỉ đi theo phiên camera server.
var CHAT_KEY = "dcv_web_conversations_v1";
var presenterBack = null;   // màn lĩnh vực (areas.js) mở Đối diện thì quay lại đúng màn đó
var currentPage = "home", quickFromConversation = false, composing = false;
var canReplay = false;   // avatar.js bật khi server có --extras
var signDraftParts = [], pendingSign = null, composerRole = "me", partnerDraft = "";
var signCaptureActive = false, signDrainTimer = null;
var micRequested = false, micStopping = false, micRecognition = null, micPartial = "";
var micGeneration = 0, micCommitted = new Set(), micStopTimer = null, micRestartTimer = null;
var editingPhraseId = null, editingPhraseOriginal = "", presenterText = "";
function loadChat() {
  try {
    var value = JSON.parse(localStorage.getItem(CHAT_KEY) || "{}");
    if (value && Array.isArray(value.sessions) && Array.isArray(value.personal)) {
      return { sessions: value.sessions, personal: value.personal,
               activeId: value.activeId || null, draft: value.draft || "",
               speak: value.speak !== false };
    }
  } catch (e) { /* Private browsing may reject storage. The UI still works in memory. */ }
  return { sessions: [], personal: [], activeId: null, draft: "", speak: true };
}
var chat = loadChat();
function saveChat() {
  if (ROLE === "patient") return;   // iPad dùng chung: không giữ gì của bệnh nhân trên máy
  try { localStorage.setItem(CHAT_KEY, JSON.stringify(chat)); }
  catch (e) { setChatStatus("Không lưu được trên trình duyệt này; hãy kiểm tra dung lượng hoặc chế độ riêng tư."); }
}
// Mỗi lần mở trang là một người dùng mới (chủ dự án 08-12): không mở lại hội thoại dở của lần trước.
// Phiên dở có lượt thì chuyển sang Lịch sử (đã kết thúc); phiên trống thì bỏ. Câu nhanh cá nhân và cài đặt vẫn giữ.
function startFreshVisit() {
  var changed = !!(chat.activeId || chat.draft);
  chat.sessions = chat.sessions.filter(function (s) {
    if (s.lifecycle !== "active") return true;
    changed = true;
    if (!s.turns || !s.turns.length) return false;
    s.lifecycle = "complete";
    return true;
  });
  chat.activeId = null; chat.draft = "";
  if (changed) saveChat();
}
// Xóa trạng thái tạm của màn Hội thoại (kết quả ký chưa lưu, chữ mic tạm, ô soạn) khi phiên kết thúc.
function resetConversationUi() {
  clearTimeout(signDrainTimer);
  pendingSign = null; signDraftParts = []; signCaptureActive = false;
  micPartial = ""; composing = false; partnerDraft = ""; chosenTurn = null; $("text-draft").value = "";
  if (window.SignAvatar && window.SignAvatar.closeTalk) window.SignAvatar.closeTalk(true);
  $("conversation-menu").hidden = true;
  setChatStatus("");
}
function newId() { return window.crypto && crypto.randomUUID ? crypto.randomUUID() : Date.now() + "-" + Math.random().toString(36).slice(2); }
function activeChat() { return chat.sessions.find(function (x) { return x.id === chat.activeId && x.lifecycle === "active"; }) || null; }
function ensureChat() {
  var session = activeChat();
  if (session) return session;
  session = { id: newId(), createdAt: Date.now(), lifecycle: "active", turns: [] };
  chat.sessions.unshift(session); chat.activeId = session.id; chat.draft = "";
  saveChat(); return session;
}
function addChatTurn(text, source, role, id) {
  text = String(text || "").trim();
  if (!text) return false;
  var session = ensureChat();
  id = id || newId();
  if (session.turns.some(function (x) { return x.id === id; })) return false;
  session.turns.push({ id: id, text: text, source: source, role: role, at: Date.now() });
  saveChat();
  chosenTurn = null; renderConversation();
  // Câu của người Điếc: máy đọc to cho người đối diện (câu ký thì màn Ký hiệu đã đọc rồi). Lời người đối diện: nhân vật 3D ký lại.
  if (role === "me") { if (chat.speak && !(source === "sign" && spokenSigns.has(text))) speakText(text); }
  else if (canReplay && currentPage === "conversation") window.SignAvatar.talk(text, null, true);
  return true;
}
function sourceLabel(turn) {
  return turn.source === "sign" ? "Ký hiệu" : turn.source === "quick" ? "Câu nhanh"
       : turn.source === "speech_partial" ? "Lời nói (nghe chưa trọn)"
       : turn.source === "speech" ? "Lời nói" : "Gõ chữ";
}
function storageWorks() {
  try { localStorage.setItem("dcv_probe", "1"); localStorage.removeItem("dcv_probe"); return true; }
  catch (e) { return false; }
}
// Dòng nhỏ cuối Trang chủ: bản web, bản app, giọng đọc, nhận lời nói, quyền mic, lưu trữ và lỗi gần nhất.
function renderDiag() {
  var parts = ["Web " + WEB_BUILD], bridge = window.DeafSpeech;
  if (!bridge) parts.push("Trình duyệt (không phải app Android)");
  else if (!bridge.status) parts.push("App Android bản cũ: hãy cài APK mới");
  else {
    try {
      var s = JSON.parse(bridge.status());
      parts.push("App " + s.app, "Giọng máy: " + (s.tts ? "có tiếng Việt" : "không có tiếng Việt, dùng giọng server"),
                 "Nhận lời nói: " + (s.stt ? "có" : "không có"), "Quyền mic: " + (s.mic ? "đã cho" : "chưa cho"));
    } catch (e) { parts.push("App: không đọc được trạng thái"); }
  }
  parts.push("Lưu trên máy: " + (storageWorks() ? "được" : "KHÔNG được"));
  var errors = window.__dcvErrors || [];
  if (errors.length) parts.push("Lỗi: " + errors[errors.length - 1]);
  $("diag").textContent = parts.join(" · ");
}
function showPage(page) {
  if (currentPage === "avatar" && page !== "avatar" && window.SignAvatar) window.SignAvatar.leave();
  if (currentPage === "conversation" && page !== "conversation" && window.SignAvatar && window.SignAvatar.closeTalk) window.SignAvatar.closeTalk();
  if (page !== currentPage && page !== "conversation" && page !== "presenter") stopSpeaking();
  if (page !== currentPage) setChatStatus("");   // thông báo của màn trước không đi theo sang màn khác
  currentPage = page;
  $("conversation-menu").hidden = true;
  ["home", "health", "police", "conversation", "sign", "quick", "phrase-editor", "history", "presenter", "avatar"].forEach(function (id) {
    $(id + "-page").hidden = id !== page;
  });
  var tabs = page === "home" || page === "health" || page === "police" || page === "history";
  $("tab-bar").hidden = !tabs;
  if (page === "history") $("home-history").setAttribute("aria-current", "page"); else $("home-history").removeAttribute("aria-current");
  if (tabs) {
    var open = activeChat();
    $("open-conversation-note").textContent = open && open.turns.length ? "Đang mở, nói tiếp" : "Ký hiệu, chữ, lời nói";
    if (page === "home") renderDiag();
  }
  if (page === "conversation") renderConversation();
  if (page === "quick") renderQuick();
  if (page === "history") { if (historyOpen && chat.sessions.indexOf(historyOpen) >= 0) renderHistoryDetail(historyOpen); else renderHistory(); }
}
// Thông báo dưới màn Hội thoại / Đối diện. Kết quả và lỗi tự ẩn sau 8 giây; việc đang làm ("Đang …") giữ tới khi
// có thông báo mới (tối đa 30 giây, trừ lúc Mic còn nghe). Trước 08-12 mọi thông báo ở lại mãi, kể cả sang phiên mới.
var statusTimer = null;
function setChatStatus(message) {
  message = message || "";
  $("conversation-status").textContent = message;
  $("presenter-status").textContent = message;
  clearTimeout(statusTimer);
  if (!message) return;
  var busy = message.indexOf("Đang") === 0;
  statusTimer = setTimeout(function () {
    if ($("conversation-status").textContent !== message) return;
    if (busy && (micRequested || micStopping)) setChatStatus(message);
    else setChatStatus("");
  }, busy ? 30000 : 8000);
}
// Một câu trong Trò chuyện nhanh / Lịch sử. Chạm vào câu nào thì các nút Đọc to, Phóng to, Xem ký hiệu hiện dưới câu đó.
function bubble(turn, selected, choose) {
  var me = turn.role !== "partner", box = document.createElement("div");
  box.className = "bubble " + (me ? "me" : "partner") + (selected ? " selected" : "");
  var label = document.createElement("small"); label.textContent = (me ? "Bạn" : "Người đối diện") + " · " + sourceLabel(turn);
  var text = document.createElement("button"); text.type = "button"; text.className = "bubble-text"; text.textContent = turn.text;
  text.setAttribute("aria-expanded", String(selected)); text.onclick = choose;
  box.append(label, text);
  if (!selected) return box;
  var tools = document.createElement("div"); tools.className = "bubble-tools";
  function tool(icon, name, run) {
    var b = document.createElement("button"); b.type = "button"; b.dataset.ic = icon; b.textContent = name; b.onclick = run; tools.appendChild(b);
  }
  if (canReplay) tool("hand", "Xem ký hiệu", function () {
    if (currentPage === "conversation") window.SignAvatar.talk(turn.text, null, false);
    else window.SignAvatar.show(currentPage, turn.text.slice(0, 300));
  });
  tool("volume-2", "Đọc to", function () { speakText(turn.text); });
  tool("maximize", "Phóng to", function () { present(turn.text, currentPage); });
  box.appendChild(tools);
  return box;
}
function present(text, back) {
  presenterBack = back; presenterText = text;
  $("presenter-text").textContent = text;
  showPage("presenter");
}
var chosenTurn = null, listKey = "", liveKey = "";
function renderConversation() {
  var session = activeChat(), turns = session ? session.turns : [];
  var partial = micRequested && micPartial.trim();
  var translating = !partial && signCaptureActive && currentPage === "conversation" && phrases.length > 0;
  var live = !!(partial || translating || pendingSign);
  $("talk-live").hidden = !live;
  $("talk-live").className = "bubble live " + (partial ? "partner" : "me") + (translating ? " waiting" : "");
  $("latest-heading").textContent = partial ? "Người đối diện · đang nói…" : translating ? "Bạn · đang dịch…"
    : pendingSign ? "Câu bạn vừa ký. Đúng chưa?" : "";
  $("latest-turn").textContent = partial || (translating ? ((pendingSign ? pendingSign.text + " " : "") + phrases.map(function (p) { return p.words.join(" · "); }).join(" · ") + " …")
    : pendingSign ? pendingSign.text : "");
  $("sign-review-actions").hidden = !pendingSign || !!partial || translating;
  var signWords = pendingSign && !partial ? signWordsOf(pendingSign) : [];
  $("sign-words").hidden = !signWords.length;
  $("sign-words").textContent = signWords.length ? "Ký hiệu đã nhận: " + signWords.join(" · ") : "";
  $("replay-sign-result").hidden = !canReplay || !signWords.length;
  if (pendingSign) $("remove-last-sign").textContent = pendingSign.parts[pendingSign.parts.length - 1].words.length
    ? "Bỏ ký hiệu cuối" : "Bỏ đoạn cuối";
  $("composer-row").hidden = !composing;
  $("composer-row").className = "composer-row " + composerRole;
  $("text-draft").placeholder = composerRole === "partner" ? "Người đối diện gõ ở đây…" : "Gõ câu của bạn…";
  $("commit-text").textContent = composerRole === "me" && chat.speak ? "Gửi và đọc to" : "Gửi";
  $("open-text").setAttribute("aria-pressed", String(composing && composerRole === "me"));
  $("open-partner-text").setAttribute("aria-pressed", String(composing && composerRole === "partner"));
  $("open-mic").setAttribute("aria-pressed", String(micRequested));
  $("mic-button-state").textContent = micStopping ? "Đang chốt" : micRequested ? "Dừng" : "Nói";
  $("talk-empty").hidden = live || turns.length > 0;
  // Danh sách chỉ vẽ lại khi có gì đổi: màn này được gọi lại nhiều lần mỗi giây lúc nhận ký hiệu hoặc nghe.
  var last = turns.length ? turns[turns.length - 1].id : null;
  var chosen = turns.some(function (t) { return t.id === chosenTurn; }) ? chosenTurn : live ? null : last;
  var key = [session && session.id, turns.length, last, chosen, canReplay].join("|");
  if (key !== listKey) {
    listKey = key;
    var host = $("talk-list"); host.textContent = "";
    turns.forEach(function (turn) {
      host.appendChild(bubble(turn, turn.id === chosen, function () { chosenTurn = turn.id === chosen ? "" : turn.id; renderConversation(); }));
    });
  }
  var where = last + "|" + $("latest-heading").textContent + $("latest-turn").textContent;
  if (where !== liveKey) { liveKey = where; talkToEnd(); }
}
// Khung nhân vật 3D, ô gõ hay dòng báo làm vùng câu thấp đi thì vẫn thấy trọn câu mới nhất.
if (window.ResizeObserver) new ResizeObserver(function () { talkToEnd(); }).observe($("talk-scroll"));
function talkToEnd() { var box = $("talk-scroll"); box.scrollTop = box.scrollHeight || 0; }
function signWordsOf(pending) {
  var words = [];
  (pending.parts || []).forEach(function (part) { words = words.concat(part.words || []); });
  return words;
}
function timeOf(ms) {
  return new Date(ms).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric" });
}
var historyOpen = null;   // đang xem câu của lần nào: quay lại từ Phóng to / Xem ký hiệu thì về đúng chỗ
function renderHistory() {
  historyOpen = null;
  var host = $("history-list"); host.textContent = "";
  if (!chat.sessions.length) { host.textContent = "Chưa có cuộc trò chuyện."; return; }
  chat.sessions.forEach(function (session) {
    var card = document.createElement("div"); card.className = "history-card";
    var active = session.lifecycle === "active";
    var open = document.createElement("button"); open.className = "history-item"; open.dataset.ic = "messages-square"; open.type = "button";
    var head = document.createElement("span"); head.className = "history-head";
    var when = document.createElement("span"); when.textContent = timeOf(session.createdAt);
    var state = document.createElement("span"); state.className = "history-state" + (active ? " active" : "");
    state.textContent = active ? "Đang mở" : "Đã kết thúc";
    head.append(when, state);
    var meta = document.createElement("small");
    var last = session.turns[session.turns.length - 1];
    meta.textContent = session.turns.length + " câu" + (last ? " · " + last.text : "");
    open.append(head, meta);
    open.onclick = function () {
      if (active) resumeChat(session);
      else renderHistoryDetail(session);
    };
    var actions = document.createElement("div"); actions.className = "history-actions";
    var more = document.createElement("button"); more.type = "button"; more.dataset.ic = "messages-square"; more.textContent = "Trò chuyện tiếp";
    more.onclick = function () { resumeChat(session); };
    actions.appendChild(more);
    var remove = document.createElement("button"); remove.type = "button"; remove.dataset.ic = "trash-2"; remove.textContent = "Xóa";
    remove.onclick = function () {
      if (!confirm("Xóa cuộc trò chuyện này khỏi máy?")) return;
      chat.sessions = chat.sessions.filter(function (x) { return x.id !== session.id; });
      if (chat.activeId === session.id) chat.activeId = null;
      saveChat(); renderHistory();
    };
    actions.appendChild(remove); card.append(open, actions); host.appendChild(card);
  });
}
// Các câu của một lần trò chuyện đã kết thúc: đọc to, phóng to từng câu, hoặc nói tiếp.
function renderHistoryDetail(session) {
  var host = $("history-list"), chosen = null; host.textContent = "";
  historyOpen = session;
  var bar = document.createElement("div"); bar.className = "history-actions";
  function action(icon, name, run, main) {
    var b = document.createElement("button"); b.type = "button"; b.dataset.ic = icon; b.textContent = name; b.onclick = run;
    if (main) b.className = "main"; bar.appendChild(b);
  }
  action("arrow-left", "Danh sách", renderHistory);
  action("messages-square", "Trò chuyện tiếp", function () { resumeChat(session); }, true);
  host.appendChild(bar);
  var title = document.createElement("p"); title.className = "history-detail-title";
  title.textContent = timeOf(session.createdAt) + " · " + session.turns.length + " câu";
  host.appendChild(title);
  if (!session.turns.length) { host.appendChild(document.createTextNode("Chưa có câu nào.")); return; }
  var list = document.createElement("div"); list.className = "talk-list"; host.appendChild(list);
  function draw() {
    list.textContent = "";
    session.turns.forEach(function (turn) {
      list.appendChild(bubble(turn, turn.id === chosen, function () { chosen = turn.id === chosen ? null : turn.id; draw(); }));
    });
  }
  draw();
}
// Mở lại một lần trò chuyện cũ để nói tiếp. Mỗi lúc chỉ một lần đang mở: lần kia (nếu có) vào Lịch sử.
function resumeChat(session) {
  if (session.id !== chat.activeId) {
    startFreshVisit();
    resetConversationUi();
    session.lifecycle = "active"; chat.activeId = session.id; saveChat();
  }
  showPage("conversation");
}
var quickContext = "default";
var samplePhrases = {
  default: ["Xin chào, tôi là người Điếc.", "Tôi giao tiếp bằng ký hiệu và chữ viết.", "Vui lòng nói vào máy này, tôi sẽ đọc chữ.", "Vui lòng nói chậm hoặc viết giúp tôi.",
    "Tôi chưa hiểu, vui lòng nói lại.", "Vui lòng chờ tôi một chút.", "Có.", "Không.", "Cảm ơn bạn."],
  hospital: ["Tôi cần hỗ trợ giao tiếp bằng chữ.", "Vui lòng cho tôi biết bước tiếp theo.", "Tôi cần gặp bác sĩ.", "Tôi cần đi vệ sinh.", "Xin gọi người nhà giúp tôi."],
  restaurant: ["Cho tôi xem thực đơn, xin cảm ơn.", "Vui lòng ghi giúp tôi món này có thành phần gì.", "Món này giá bao nhiêu?", "Cho tôi tính tiền."],
  transport: ["Vui lòng chỉ giúp tôi đường đi.", "Khi nào chúng ta đến nơi?", "Vui lòng báo tôi khi đến trạm.", "Vé này giá bao nhiêu?"],
  school: ["Vui lòng viết lại nội dung quan trọng.", "Tôi cần thêm thời gian để đọc.", "Tôi có câu hỏi."]
};
function choosePhrase(text) {
  if (quickFromConversation) { showPage("conversation"); addChatTurn(text, "quick", "me"); }
  else present(text, "quick");
}
function renderQuick() {
  var query = $("phrase-search").value.trim().toLocaleLowerCase("vi");
  quickContext = $("phrase-context").value;
  var sample = $("sample-phrases"), personal = $("personal-phrases");
  sample.textContent = ""; personal.textContent = "";
  samplePhrases[quickContext].filter(function (x) { return x.toLocaleLowerCase("vi").includes(query); }).forEach(function (text) {
    var button = document.createElement("button"); button.className = "phrase-item"; button.dataset.ic = "message-square-text"; button.textContent = text;
    button.onclick = function () { choosePhrase(text); }; sample.appendChild(button);
  });
  chat.personal.filter(function (x) { return x.context === quickContext && x.text.toLocaleLowerCase("vi").includes(query); }).forEach(function (phrase) {
    var wrapper = document.createElement("div");
    var row = document.createElement("div"); row.className = "phrase-personal";
    var button = document.createElement("button"); button.className = "phrase-item"; button.dataset.ic = "message-square-text"; button.textContent = phrase.text;
    button.onclick = function () { choosePhrase(phrase.text); };
    var options = document.createElement("div"); options.className = "phrase-options";
    var edit = document.createElement("button"); edit.dataset.ic = "pencil"; edit.textContent = "Sửa câu";
    edit.onclick = function () { openPhraseEditor(phrase); };
    var remove = document.createElement("button"); remove.dataset.ic = "trash-2"; remove.textContent = "Xóa câu";
    remove.onclick = function () {
      if (confirm("Xóa câu cá nhân này?")) {
        chat.personal = chat.personal.filter(function (x) { return x.id !== phrase.id; });
        saveChat(); renderQuick();
      }
    };
    options.append(edit, remove);
    row.append(button); wrapper.append(row, options); personal.appendChild(wrapper);
  });
  if (!sample.childNodes.length) sample.textContent = "Không tìm thấy câu mẫu phù hợp.";
  if (!personal.childNodes.length) personal.textContent = "Chưa có câu cá nhân trong bối cảnh này.";
}
function openPhraseEditor(phrase) {
  editingPhraseId = phrase ? phrase.id : null;
  editingPhraseOriginal = phrase ? phrase.text : "";
  $("phrase-editor-title").textContent = phrase ? "Sửa câu cá nhân" : "Thêm câu cá nhân";
  $("phrase-editor-text").value = editingPhraseOriginal;
  $("phrase-counter").textContent = editingPhraseOriginal.length + " / 300";
  showPage("phrase-editor"); $("phrase-editor-text").focus();
}

// Nơi nhận lời nói, chọn lúc bắt đầu nghe: null là Hội thoại; màn khác đưa { text(chữ), status(thông báo), state(trạng thái) }.
// Chữ về trễ vẫn đi đúng nơi đã chọn, không lọt sang màn đang mở.
var micTarget = null;
function micText(target, text, source) { if (target) target.text(text); else addChatTurn(text, source, "partner"); }
function micStatus(target, message) { if (target) target.status(message); else setChatStatus(message); }
function micRender() {
  var target = micTarget;
  if (!micRequested && !micStopping) micTarget = null;
  if (target) target.state({ listening: micRequested, stopping: micStopping, partial: micPartial });
  renderConversation();
}
// Web Speech chỉ chốt kết quả final. Chữ interim được hiện lớn nhưng chưa lưu.
// Khi người dùng chủ động dừng, chờ final trước; chỉ dùng partial nếu dịch vụ kết thúc mà không có final.
function finishMicFromPartial() {
  var text = micPartial.trim(); micPartial = ""; micStopping = false;
  if (text) micText(micTarget, text, "speech_partial");
  micRender();
}
function stopMic() {
  if (!micRequested && !micStopping) return;
  micRequested = false; micStopping = true;
  clearTimeout(micRestartTimer);
  if (serverMic) {
    var mic = serverMic; serverMic = null;
    mic.stop().then(function () {
      micStopping = false; micPartial = "";
      micStatus(micTarget, "Mic đã dừng."); micRender();
    });
    micRender(); return;
  }
  if (window.DeafSpeech) {
    window.DeafSpeech.stop();
    clearTimeout(micStopTimer);
    micStopTimer = setTimeout(function () { if (micStopping) finishMicFromPartial(); }, 1800);
    micRender(); return;
  }
  try { if (micRecognition) micRecognition.stop(); else finishMicFromPartial(); }
  catch (e) { finishMicFromPartial(); }
  clearTimeout(micStopTimer);
  micStopTimer = setTimeout(function () {
    if (micStopping) { try { if (micRecognition) micRecognition.abort(); } catch (e) {} finishMicFromPartial(); }
  }, 1600);
  micRender();
}
// Lời nói nhận ngay trên server (offline, mic.js): dùng khi server đã nạp model và trang mở bằng HTTPS hoặc trên chính máy.
// App Android cũ không cho trang web dùng Mic nên vẫn đi đường DeafSpeech.
var serverMic = null;
function startServerMic() {
  var target = micTarget;
  if (!target && composing) { composing = false; saveChat(); }
  micRequested = true; micStopping = false; micPartial = "";
  micStatus(target, "Đang mở Mic…");
  var handle = serverMic = window.DcvMic.start({
    ready: function () { if (serverMic === handle) micStatus(target, "Đang nghe lời nói…"); },
    speaking: function (on) { if (serverMic === handle) { micPartial = on ? "…" : ""; micRender(); } },
    working: function () { micStatus(target, "Đang chuyển lời nói thành chữ…"); },
    text: function (text) {
      if (text) micText(target, text, "speech");
      if (serverMic === handle) micStatus(target, text ? "Đang nghe lời nói…" : "Đang nghe lời nói… Chưa rõ câu vừa rồi, hãy nói lại.");
    },
    error: function (message, fatal) {
      if (fatal) {
        if (serverMic === handle) { handle.stop(); serverMic = null; }
        micRequested = false; micStopping = false; micPartial = "";
      }
      micStatus(target, message); micRender();
    }
  });
  micRender();
}
// target: không có thì lời nói thành lượt Hội thoại.
function startMic(target) {
  stopSpeaking();   // không để Mic thu lại tiếng máy đang đọc
  if (micRequested || (micStopping && (micTarget || target))) return;   // màn kia còn đang chốt câu cuối
  micTarget = target || null;
  if (!window.DeafSpeech && window.DcvMic && window.isSecureContext && navigator.mediaDevices) {
    if (micStopping) return;   // đang chốt câu cuối
    micRequested = true; micRender();
    fetch("/web/features.json", { cache: "no-store" }).then(function (r) { return r.json(); })
      .catch(function () { return {}; }).then(function (features) {
        if (!micRequested) return;   // người dùng đã bấm dừng
        if (features.offline_stt) startServerMic(); else { micRequested = false; startDeviceMic(); micRender(); }
      });
    return;
  }
  startDeviceMic();
}
function startDeviceMic() {
  var target = micTarget;
  if (window.DeafSpeech) {
    if (!target && composing) composing = false;
    micRequested = true; micStopping = false; micPartial = "";
    micStatus(target, "Đang mở Mic…"); micRender();
    window.DeafSpeech.start(); return;
  }
  var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  // Theo quyết định 07-12: Mic chỉ dùng trong app WebView Android (SpeechRecognizer như APK). Trình duyệt chỉ thử
  // khi có HTTPS hoặc chạy trên chính máy (secure context); http://IP thì trình duyệt luôn từ chối mic.
  if (!Recognition || !window.isSecureContext) {
    micStatus(target, "Mic dùng được trong ứng dụng Android. Trên trình duyệt, hãy dùng Gõ chữ.");
    micRender(); return;
  }
  if (!target && composing) { composing = false; saveChat(); }
  micRequested = true; micStopping = false; micPartial = "";
  var generation = ++micGeneration;
  function begin() {
    if (!micRequested || generation !== micGeneration || currentPage !== (target ? "avatar" : "conversation")) return;
    var recognizer = new Recognition(); micRecognition = recognizer;
    micCommitted = new Set();
    recognizer.lang = "vi-VN"; recognizer.continuous = true;
    recognizer.interimResults = true; recognizer.maxAlternatives = 1;
    recognizer.onstart = function () { if (generation === micGeneration) micStatus(target, "Đang nghe lời nói…"); };
    recognizer.onresult = function (event) {
      if (generation !== micGeneration) return;
      var provisional = "";
      for (var i = event.resultIndex; i < event.results.length; i++) {
        var result = event.results[i], text = result[0] && result[0].transcript.trim();
        if (!text) continue;
        if (result.isFinal) {
          if (!micCommitted.has(i)) {
            micCommitted.add(i); micPartial = "";
            micText(target, text, "speech");
          }
        } else provisional += (provisional ? " " : "") + text;
      }
      micPartial = provisional; micRender();
    };
    recognizer.onerror = function (event) {
      if (generation !== micGeneration) return;
      var fatal = event.error === "not-allowed" || event.error === "service-not-allowed";
      micStatus(target, fatal ? "Mic chưa có quyền hoặc dịch vụ nhận lời nói bị từ chối." : "Mic gián đoạn · đang thử nghe lại.");
      if (fatal) { micRequested = false; micStopping = false; micPartial = ""; micRender(); }
    };
    recognizer.onend = function () {
      if (generation !== micGeneration) return;
      micRecognition = null;
      if (micStopping) { clearTimeout(micStopTimer); finishMicFromPartial(); micStatus(target, "Mic đã dừng."); return; }
      if (micRequested) micRestartTimer = setTimeout(begin, 450);
    };
    try { recognizer.start(); }
    catch (e) { micRequested = false; micRecognition = null; micStatus(target, "Không mở được Mic; bạn vẫn có thể nhập chữ."); micRender(); }
  }
  begin(); micRender();
}
window.deafNativeSpeech = {
  onStatus: function (message) {
    micStatus(micTarget, message);
    if (message.includes("chưa có quyền") || message.includes("chưa có dịch vụ") || message.includes("Không mở được")) {
      micRequested = false; micStopping = false; micPartial = "";
    }
    if (message.startsWith("Mic đã dừng")) { micRequested = false; micStopping = false; clearTimeout(micStopTimer); }
    micRender();
  },
  onPartial: function (text) { if (micRequested || micStopping) { micPartial = text; micRender(); } },
  onFinal: function (text) {
    if (!micRequested && !micStopping) return;
    clearTimeout(micStopTimer); micPartial = "";
    micText(micTarget, text, "speech");
    if (micStopping) micStopping = false;
    micRender();
  }
};
// Phát câu đã chốt. App WebView: giọng Android (TextToSpeech, như APK) nếu máy có tiếng Việt. Còn lại: giọng server
// (/v1/voice/say: giọng offline trên máy nếu server đã nạp, nếu không thì NOVA hoặc Edge qua Internet);
// server không phát được thì dùng giọng đọc tiếng Việt của trình duyệt nếu máy có.
var voiceName = null;   // giọng server vừa dùng: "nova" thì phải hiện thông báo giọng AI
function showVoiceNote() {
  var nova = voiceName === "nova";
  document.querySelectorAll(".nova-disclosure").forEach(function (el) { el.hidden = !nova; });
}
function browserSpeak(text) {
  var synth = window.speechSynthesis;
  if (!synth || !window.SpeechSynthesisUtterance) return false;
  var voice = synth.getVoices().filter(function (v) { return /^vi/i.test(v.lang); })[0];
  if (!voice) return false;
  var utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "vi-VN"; utterance.voice = voice;
  utterance.onend = function () { setChatStatus("Đã phát xong."); };
  utterance.onerror = function () { setChatStatus("Không phát được tiếng; chữ vẫn dùng được."); };
  synth.cancel(); synth.speak(utterance);
  setChatStatus("Đang phát bằng giọng đọc của máy.");
  return true;
}
// Màn Ký hiệu, mọi thiết bị và mọi chế độ camera (chủ dự án 11-12): câu đã phiên dịch được đọc ngay khi về, lần lượt
// từng câu. App WebView đọc bằng giọng Android như nút Phát; còn lại dùng giọng server. Trình duyệt (nhất là iPhone) chỉ
// cho phát tiếng sau một lần chạm: unlockSignAudio chạy lúc bấm Ký hiệu và mở sẵn một trình phát dùng lại cho mọi câu.
var signQueue = [], signSpeaking = false, audioCtx = null, signPlayer = null, lastSignText = "";
// Trạng thái giọng đọc luôn hiện dưới câu phiên dịch (chủ dự án 11-12): chờ câu, đang tạo giọng, đang đọc, đã đọc xong,
// hoặc không tạo/không phát được và vì sao. kind: wait | busy | ok | error (màu chữ).
var voiceKind = "wait";
function setVoiceNote(text, kind) {
  voiceKind = kind || "wait";
  var el = $("voice-note");
  if (!el) return;
  el.textContent = text || "";
  el.className = "voice-note " + voiceKind;
}
function queuedNote() { return signQueue.length ? " · còn " + signQueue.length + " câu chờ đọc" : ""; }
function unlockSignAudio() {
  // Web Audio: mở trong lúc chạm thì iPhone/Safari giữ quyền phát cho các câu sau, kể cả khi câu về sau vài giây.
  var AC = window.AudioContext || window.webkitAudioContext;
  // iPhone gạt im lặng thì Web Audio bị tắt tiếng; "playback" (Safari 17+) cho phát như trình nghe nhạc.
  try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch (e) {}
  try {
    if (AC) {
      if (!audioCtx) audioCtx = new AC();
      if (audioCtx.state === "suspended" && audioCtx.resume) audioCtx.resume();
      var src = audioCtx.createBufferSource();
      src.buffer = audioCtx.createBuffer(1, 1, 22050);
      src.connect(audioCtx.destination); src.start(0);
    }
  } catch (e) { audioCtx = null; }
  if (!signPlayer && typeof Audio === "function") signPlayer = new Audio();
  // Giọng của máy là đường dự phòng; iPhone chỉ cho nói sau một lần nói trong lúc chạm.
  if (window.speechSynthesis && window.SpeechSynthesisUtterance) {
    try { window.speechSynthesis.speak(new SpeechSynthesisUtterance(" ")); } catch (e) {}
  }
}
function deviceVoice() {
  var synth = window.speechSynthesis;
  if (!synth || !window.SpeechSynthesisUtterance) return null;
  return synth.getVoices().filter(function (v) { return /^vi/i.test(v.lang); })[0] || null;
}
function speakSign(text, manual) {
  if (!text || ROLE === "patient") return;   // câu của bệnh nhân được đọc ở máy bác sĩ, iPad không tự đọc
  lastSignText = text; spokenSigns.add(text);
  var bridge = window.DeafSpeech;
  if (bridge && bridge.speak && (!bridge.canSpeak || bridge.canSpeak())) {
    bridge.speak(text);
    setVoiceNote("🔊 Đang đọc câu bằng giọng của máy.", "busy");
    return;
  }
  if (manual) { signQueue = []; if (signSpeaking) stopSignAudio(); }
  signQueue.push(text);
  if (!signSpeaking) nextSignSpeech();
  else if (voiceKind === "busy") setVoiceNote($("voice-note").textContent.split(" · còn ")[0] + queuedNote(), "busy");
}
var stopSignAudio = function () {}, spokenSigns = new Set();
function decodeMp3(buffer) {
  return new Promise(function (resolve, reject) {
    var p = audioCtx.decodeAudioData(buffer, resolve, reject);   // Safari cũ chỉ có dạng callback
    if (p && p.then) p.then(resolve, reject);
  });
}
function nextSignSpeech() {
  var text = signQueue.shift();
  if (!text) { signSpeaking = false; return; }
  signSpeaking = true;
  var finished = false, url = null;
  function next(failed) {
    if (finished) return; finished = true;
    if (url) URL.revokeObjectURL(url);
    stopSignAudio = function () {};
    if (failed !== true && !signQueue.length) setVoiceNote("✓ Đã đọc xong câu.", "ok");
    nextSignSpeech();
  }
  function playing() { setVoiceNote("🔊 Đang đọc câu…" + queuedNote(), "busy"); showVoiceNote(); }
  setVoiceNote("⏳ Đang tạo giọng đọc…" + queuedNote(), "busy");
  fetch("/v1/voice/say", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
    body: JSON.stringify({ text: text }) }).then(function (response) {
    if (!response.ok) {
      throw new Error(response.status === 429 ? "Giọng đọc đang bận (đọc quá nhiều câu trong 1 phút)."
        : response.status === 503 ? "Server chưa tạo được giọng đọc."
        : response.status === 403 ? "Server không cho trang này dùng giọng đọc."
        : "Server lỗi giọng đọc (" + response.status + ").");
    }
    voiceName = response.headers.get("X-Voice") || "edge";
    if (audioCtx && audioCtx.state === "running" && response.arrayBuffer) {
      return response.arrayBuffer().then(decodeMp3).then(function (buffer) {
        var src = audioCtx.createBufferSource();
        src.buffer = buffer; src.connect(audioCtx.destination);
        src.onended = next;
        stopSignAudio = function () { try { src.stop(); } catch (e) {} };
        src.start(0);
        playing();
      });
    }
    return response.blob().then(function (blob) {
      url = URL.createObjectURL(blob);
      var player = signPlayer || (signPlayer = new Audio());
      player.onended = next; player.onerror = next;
      stopSignAudio = function () { try { player.pause(); } catch (e) {} next(); };
      player.src = url;
      return Promise.resolve(player.play()).then(playing);
    });
  }).catch(function (error) {
    var message = error && error.message || "";
    // Server không tạo được giọng (dịch vụ Edge chập chờn): đọc bằng giọng tiếng Việt của máy nếu có.
    var voice = error && error.name !== "NotAllowedError" ? deviceVoice() : null;
    if (voice) {
      var u = new SpeechSynthesisUtterance(text);
      u.lang = "vi-VN"; u.voice = voice;
      u.onend = function () { next(); };
      u.onerror = function () { setVoiceNote("⚠ Không đọc được câu bằng giọng của máy. Bấm Nghe để thử lại.", "error"); next(true); };
      setVoiceNote("🔊 Đang đọc bằng giọng của máy (server chưa tạo được giọng)…" + queuedNote(), "busy");
      window.speechSynthesis.speak(u);
      return;
    }
    var reason = error && error.name === "NotAllowedError"
      ? "Trình duyệt chặn tự phát tiếng, chưa đọc câu. Bấm Nghe để nghe."
      : (message.indexOf("Server") === 0 || message.indexOf("Giọng") === 0)
        ? "Không tạo được giọng đọc: " + message + " Bấm Nghe để thử lại."
        : "Không phát được tiếng. Bấm Nghe để thử lại.";
    setVoiceNote("⚠ " + reason, "error");
    next(true);
  });
}
$("replay-voice").addEventListener("click", function () {
  unlockSignAudio();
  speakSign(lastSignText, true);
});
var speaking = null, speakTurn = 0;   // tiếng đang phát của nút Đọc to / tự đọc
function stopSpeaking() {
  speakTurn += 1;
  if (speaking) { try { speaking.pause(); } catch (e) {} speaking = null; }
}
function speakText(text) {
  if (!text) return;
  if (micStopping && !micRequested) { setTimeout(function () { if (!micStopping) speakText(text); }, 1900); return; }
  if (micRequested) { setChatStatus("Hãy dừng Mic trước khi phát để tránh thu lại tiếng."); return; }
  var bridge = window.DeafSpeech;
  // App bản cũ không có canSpeak(): giữ cách cũ. Máy không có giọng Việt: dùng giọng server.
  if (bridge && bridge.speak && (!bridge.canSpeak || bridge.canSpeak())) { bridge.speak(text); return; }
  stopSpeaking();
  var mine = speakTurn;
  setChatStatus("Đang tạo giọng đọc…");
  fetch("/v1/voice/say", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
    body: JSON.stringify({ text: text }) }).then(function (response) {
    if (!response.ok) throw new Error(response.status === 429 ? "Giọng đọc đang bận; hãy thử lại sau."
      : "Server chưa tạo được giọng đọc.");
    voiceName = response.headers.get("X-Voice") || "edge";
    return response.blob();
  }).then(function (blob) {
    if (mine !== speakTurn) return;
    var url = URL.createObjectURL(blob), audio = speaking = new Audio(url);
    audio.onended = function () { URL.revokeObjectURL(url); setChatStatus("Đã phát xong."); };
    audio.onerror = function () { URL.revokeObjectURL(url); };
    return audio.play().catch(function (error) { URL.revokeObjectURL(url); throw error; });
  }).then(function () {
    if (mine !== speakTurn) return;
    showVoiceNote();
    setChatStatus(voiceName === "nova" ? "Đang phát giọng NOVA do AI tạo." : "Đang phát.");
  }).catch(function (error) {
    if (mine !== speakTurn) return;
    if (browserSpeak(text)) return;
    setChatStatus((error && error.message && error.message.indexOf("giọng") >= 0 ? error.message
      : "Không phát được tiếng") + " Chữ vẫn dùng được.");
  });
}

// ---------- chế độ xem: camera do yanshee_client đọc, trang chỉ hiển thị ----------
// Mặc định. Client Python gửi ảnh đều 30 ảnh/giây; trình duyệt không phải nén ảnh.
// Máy khác mở qua HTTPS (điện thoại, tablet): server không trao mã kết nối chung, nên dùng phiên camera riêng như /ky-hieu.
var REMOTE = location.protocol === "https:" && ["127.0.0.1", "localhost", "[::1]"].indexOf(location.hostname) < 0 &&
  !/[#&]token=/.test(location.hash || "");
var CAMERA_MODE = ROLE === "patient" || REMOTE ? "phone" : new URLSearchParams(location.search).get("camera");
var PHONE_MODE = CAMERA_MODE === "phone";
var CLIENT_MODE = CAMERA_MODE !== "browser" && !PHONE_MODE;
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
      if (state.sign_count) $("sign-count").textContent = state.sign_count;  // số từ của model đang chạy
      if (state.session !== watchedSession) {
        endSession();         // phiên cũ không còn câu nào đến
        watchedSession = state.session;
        cursor = 0;
        if (state.session) {  // phiên mới: bỏ các sự kiện cũ hơn lúc bắt đầu xem để không đọc lại
          state.events = state.events.filter(function (e) { return e.age_ms < 3000; });
        }
      }
      // Trước 08-12, handleState ghi đè ngay câu báo lỗi camera bằng "Sẵn sàng"; nay lỗi giữ nhãn đỏ.
      if (!state.session || !state.connected) {
        setConn("Chưa có camera", "bad");
        setCameraNote(null);
        showProblem("Chưa có camera", "Đang chờ chương trình camera trên Jetson kết nối (yanshee_client).");
      } else if (state.frame_age_ms === null || state.frame_age_ms > 2000) {
        // Chương trình camera đã kết nối nhưng không gửi ảnh: webcam trên Jetson có vấn đề.
        setConn("Camera chưa gửi hình", "bad");
        setCameraNote(null);
        showProblem("Camera chưa gửi hình", "Kiểm tra webcam cắm vào Jetson (journalctl -u deafconnect-camera -n 40).");
      } else {
        setConn("Đã kết nối", "ok");
        setCameraNote(null);
        linkProblem = null;
      }
      showFps(state);
      if (state.session) handleState(state, (now() - sent) / 1000, state.session);
      else { skeleton.clear(); render(); }
      backoff = 200;
      await sleep(100);
    } catch (err) {
      setConn(err.status === 401 ? "Sai mã kết nối" : "Mất kết nối · đang thử lại", "bad");
      showProblem(err.status === 401 ? "Chưa kết nối" : "Mất kết nối", err.status === 401
        ? "Không có quyền xem camera từ máy này." : "Đang kết nối lại tới máy nhận diện…");
      showFps(null);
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
  img.onerror = function () {
    img.classList.remove("on");
    $("video-empty").hidden = false;
    if (running && currentPage === "sign") setTimeout(function () { if (running && currentPage === "sign") openPreview(); }, 5000);
  };
  // Ảnh dọc (khung dọc cắt từ webcam): đổi khung camera sang 3:4 dọc như màn hình Android.
  // Luồng MJPEG không chắc có sự kiện load: kiểm tra cỡ ảnh mỗi giây.
  if (!img.dataset.orientationWatch) {
    img.dataset.orientationWatch = "1";
    setInterval(function () {
      if (img.naturalWidth) {
        document.querySelector(".camera").classList.toggle("portrait", img.naturalHeight > img.naturalWidth);
        img.classList.add("on");
        $("video-empty").hidden = true;
      }
    }, 1000);
  }
  if (document.readyState === "complete") openPreview();
  else window.addEventListener("load", openPreview, { once: true });
  img.classList.remove("on");
  $("video-empty").hidden = false;
  render();
  loopToken += 1;
  watchLoop(loopToken);
}

// ---------- nút ----------
async function start() {
  if (PHONE_MODE && (!navigator.mediaDevices || !window.isSecureContext)) {
    setConn("Cần HTTPS để dùng camera điện thoại", "bad");
    showProblem("Chưa dùng được camera", "Mở bản HTTPS có chứng chỉ được điện thoại tin cậy để dùng camera riêng.");
    return;
  }
  if (!token && !PHONE_MODE) {
    try { token = await loadToken(); }
    catch (e) {
      // Chế độ xem công khai: không có token vẫn xem được; server báo lỗi nếu cần token.
      if (CLIENT_MODE) return startViewer();
      setConn("Thiếu mã kết nối", "bad");
      showProblem("Chưa kết nối", "Mở trang này trên chính máy chạy server (http://127.0.0.1:8090), hoặc thêm #token=… vào địa chỉ.");
      return;
    }
  }
  if (CLIENT_MODE) return startViewer();
  if (!navigator.mediaDevices || !window.isSecureContext) {
    showProblem("Chưa dùng được camera", "Trình duyệt chỉ cho mở camera ở http://127.0.0.1, localhost hoặc HTTPS.");
    return;
  }
  running = true;
  if (PHONE_MODE) { $("canvas").width = 480; $("canvas").height = 640; }
  draining = false;
  render();
  loopToken += 1;
  loop(loopToken);
}

function stop() {
  running = false;
  draining = true;          // vòng lặp tự đóng phiên khi câu cuối đến hoặc hết hạn
  closeCamera();
  $("guidance").textContent = phrases.length ? "Đang chờ câu cuối cùng…" : "Đã dừng.";
}

$("open-conversation").addEventListener("click", function () { ensureChat(); showPage("conversation"); });
$("conversation-back").addEventListener("click", function () { stopMic(); composing = false; showPage("home"); });
function openQuick(fromConversation) {
  quickFromConversation = fromConversation;
  $("phrase-search").value = "";   // mỗi lần vào Câu nhanh bắt đầu không lọc
  showPage("quick");
}
$("home-history").addEventListener("click", function () { historyOpen = null; showPage("history"); });
$("conversation-menu-button").addEventListener("click", function () { $("conversation-menu").hidden = !$("conversation-menu").hidden; });
function showAutoSpeak() {
  $("auto-speak").dataset.ic = chat.speak ? "volume-2" : "volume-x";
  $("auto-speak").textContent = "Tự đọc to câu của bạn: " + (chat.speak ? "Bật" : "Tắt");
}
$("auto-speak").addEventListener("click", function () {
  chat.speak = !chat.speak; saveChat(); showAutoSpeak(); renderConversation();
  $("conversation-menu").hidden = true;
});
$("end-conversation").addEventListener("click", function () {
  if (micRequested || micStopping) { setChatStatus("Hãy bấm Dừng ở nút Nói và chờ câu cuối trước khi kết thúc."); return; }
  if (!confirm("Kết thúc cuộc trò chuyện? Bạn vẫn xem lại và nói tiếp được trong Lịch sử.")) return;
  var session = activeChat();
  if (session && session.turns.length) session.lifecycle = "complete";
  else if (session) chat.sessions = chat.sessions.filter(function (x) { return x !== session; });  // phiên trống: không lưu
  chat.activeId = null; chat.draft = ""; saveChat();
  historyOpen = null; resetConversationUi(); showPage("history");
});
// Hai ô gõ dùng chung một chỗ; mỗi người giữ câu đang gõ dở của mình. Chạm lại nút đang sáng thì cất ô gõ.
function openComposer(role) {
  if (micRequested || micStopping) stopMic();
  if (composing && composerRole === role) { composing = false; renderConversation(); return; }
  composing = true; composerRole = role;
  $("text-draft").value = role === "me" ? chat.draft : partnerDraft;
  setChatStatus(""); renderConversation(); $("text-draft").focus();
  keepComposerVisible();
}
$("open-text").addEventListener("click", function () { openComposer("me"); });
$("open-partner-text").addEventListener("click", function () { openComposer("partner"); });
function keepComposerVisible() {
  setTimeout(function () { talkToEnd(); $("composer-row").scrollIntoView({ block: "end" }); }, 350);
}
$("text-draft").addEventListener("focus", keepComposerVisible);
if (window.visualViewport) window.visualViewport.addEventListener("resize", function () {
  if (composing && document.activeElement === $("text-draft")) keepComposerVisible();
});
$("text-draft").addEventListener("input", function () {
  if (composerRole === "me") { chat.draft = this.value; saveChat(); } else partnerDraft = this.value;
});
$("commit-text").addEventListener("click", function () {
  var text = $("text-draft").value.trim();
  if (!text) { setChatStatus("Hãy gõ câu trước khi gửi."); return; }
  if (text.length > 500) { setChatStatus("Câu tối đa 500 ký tự."); return; }
  composing = false; $("text-draft").value = ""; setChatStatus("");
  if (composerRole === "me") { chat.draft = ""; saveChat(); } else partnerDraft = "";
  addChatTurn(text, "manual", composerRole);
});
$("open-mic").addEventListener("click", function () { if (micRequested) stopMic(); else startMic(); });
$("conversation-quick").addEventListener("click", function () { stopMic(); composing = false; openQuick(true); });
$("quick-back").addEventListener("click", function () { showPage(quickFromConversation ? "conversation" : "home"); });
$("phrase-search").addEventListener("input", renderQuick);
$("phrase-context").addEventListener("change", function () { $("phrase-search").value = ""; renderQuick(); });
$("add-phrase").addEventListener("click", function () { openPhraseEditor(null); });
$("phrase-editor-text").addEventListener("input", function () { $("phrase-counter").textContent = this.value.length + " / 300"; });
function leavePhraseEditor() {
  if ($("phrase-editor-text").value !== editingPhraseOriginal && !confirm("Bỏ thay đổi chưa lưu?")) return;
  showPage("quick");
}
$("phrase-editor-back").addEventListener("click", leavePhraseEditor);
$("cancel-phrase").addEventListener("click", leavePhraseEditor);
$("save-phrase").addEventListener("click", function () {
  var text = $("phrase-editor-text").value.trim();
  if (!text || text.length > 300) { $("phrase-counter").textContent = "Câu phải có 1–300 ký tự."; return; }
  var existing = chat.personal.find(function (x) { return x.id === editingPhraseId; });
  if (existing) existing.text = text;
  else chat.personal.push({ id: newId(), context: quickContext, text: text });
  saveChat(); showPage("quick");
});
$("history-back").addEventListener("click", function () { showPage("home"); });
$("presenter-back").addEventListener("click", function () { showPage(presenterBack || (quickFromConversation ? "conversation" : "quick")); presenterBack = null; });
$("presenter-play").addEventListener("click", function () { speakText(presenterText); });
$("use-sign-result").addEventListener("click", function () {
  if (!pendingSign) return;
  var text = pendingSign.text, id = pendingSign.id;
  if (pendingSign.parts.every(function (part) { return spokenSigns.has(part.text); })) spokenSigns.add(text);
  pendingSign = null; signDraftParts = []; signCaptureActive = false;
  addChatTurn(text, "sign", "me", id);
});
$("discard-sign-result").addEventListener("click", function () { pendingSign = null; signDraftParts = []; signCaptureActive = false; renderConversation(); });
$("remove-last-sign").addEventListener("click", function () {
  if (!pendingSign) return;
  var removedWord = pendingSign.parts[pendingSign.parts.length - 1].words.length > 0;
  pendingSign = window.DcvSignReview.removeLastSign(pendingSign);
  if (removedWord && pendingSign) setChatStatus("Đã bỏ ký hiệu cuối. Đoạn vừa sửa hiện ở dạng từ ký; hãy kiểm tra trước khi dùng.");
  signCaptureActive = false; signDraftParts = [];
  renderConversation();
});
$("open-sign").addEventListener("click", function () {
  stopMic(); composing = false; renderConversation();
  clearTimeout(signDrainTimer); signDraftParts = []; pendingSign = null; signCaptureActive = true;
  unlockSignAudio();          // trong lúc chạm: iPhone mới cho phát tiếng câu ký về sau
  clearSignScreen();
  showPage("sign");
  if (!running) start();
});
$("switch-camera").addEventListener("click", function () {
  switchCamera().catch(function () { cameraToast("Không đổi được camera trên thiết bị này."); });
});
function stillReceiving() { return phrases.some(function (p) { return p.state === "receiving"; }); }
// Camera của trình duyệt/điện thoại: tắt camera giữa cụm làm server coi là gián đoạn, cụm bị trả nguyên các từ, không qua
// Gemini. Nên khi cụm còn đang nhận, camera chạy tiếp tới khi server đóng cụm (dừng ~2 s) rồi mới tắt.
// Webcam Jetson (CLIENT_MODE) không bị tắt nên không cần chờ.
async function leaveSign() {
  if (leaving) return;
  leaving = true;
  var button = $("toggle");
  try {
    if (!CLIENT_MODE && running) {
      if (stillReceiving()) {
        button.disabled = true; button.textContent = "Đang hoàn tất câu…";
        showReady(["busy", "Đang hoàn tất câu…", "Hạ tay, giữ yên một chút để hệ thống chốt câu."]);
        var until = now() + FINISH_S * 1000;
        while (running && stillReceiving() && now() < until) await sleep(150);
      }
      stop();
    }
  } finally {
    leaving = false; button.disabled = false; button.textContent = "Xong, về trò chuyện";
  }
  backToConversation();
}
function backToConversation() {
  skeleton.clear();
  if (signDraftParts.length) {
    pendingSign = { id: signDraftParts.map(function (x) { return x.id; }).join("|"),
      parts: signDraftParts.slice(), text: signDraftParts.map(function (x) { return x.text; }).join(" ") };
  }
  signDrainTimer = setTimeout(function () {
    signCaptureActive = false;
    if (CLIENT_MODE && currentPage !== "sign") {
      running = false; loopToken += 1;
      $("preview").src = ""; $("preview").classList.remove("on");
      $("video-empty").hidden = false;
    }
    renderConversation();
  }, DRAIN_S * 1000);
  showPage("conversation");
}
$("toggle").addEventListener("click", function () { leaveSign(); });
window.addEventListener("pagehide", function () { stopMic(); closeSession(); });
// Vừa quay lại từ màn Mô tả triệu chứng (trang riêng) thì vẫn là người dùng đó: giữ hội thoại đang mở.
var returning = false;
try { returning = sessionStorage.getItem("dcv_returning") === "1"; sessionStorage.removeItem("dcv_returning"); } catch (e) { /* bị chặn lưu */ }
if (!returning && ROLE !== "patient") startFreshVisit();
render();
showAutoSpeak();
if (ROLE === "patient") {
  document.body.classList.add("role-patient");
  $("toggle").hidden = true;
  // Bệnh nhân không cần thông số kỹ thuật; khi đo tốc độ thì mở /ky-hieu?fps=1 (23-12).
  if (!/[?&]fps=1(&|$)/.test(location.search || "")) $("fps").hidden = true;
} else {
  showPage("home");
}
if (ROLE !== "patient") setTimeout(renderDiag, 1500);  // giọng đọc Android báo sẵn sàng sau khi app mở một lúc
// Phần bổ sung (avatar.js): chỉ hiện khi server chạy với --extras.
window.DeafConnectPages = {
  enableReplay: function () { canReplay = true; renderConversation(); },
  pendingSign: function () { return pendingSign ? { text: pendingSign.text, words: signWordsOf(pendingSign) } : null; },
  show: showPage,
  // Chữ → Ký hiệu: câu người đối diện vừa gõ hoặc nói thành một câu trong Trò chuyện nhanh.
  toChat: function (text) { showPage("conversation"); addChatTurn(text, "manual", "partner"); },
  toEnd: talkToEnd,
  // Câu nhanh ở màn lĩnh vực: hiện chữ lớn cho người đối diện và đọc ngay.
  present: function (text, back) {
    present(text, back); speakText(text);
  },
  startMic: startMic,
  stopMic: stopMic
};
// Móc cho patient.js (trang /ky-hieu): bật/tắt camera, tạm dừng khi avatar ký, nhận câu ký đã ghép.
var sentenceHooks = [], activityHooks = [], pauseWanted = false, lastPhase = "";
function pausedNow() { return pauseWanted && !stillReceiving(); }
function reportActivity() {
  var info = { signing: stillReceiving(), phase: lastPhase, cameraOk: !linkProblem, paused: running && pausedNow() };
  activityHooks.forEach(function (fn) { fn(info); });
}
window.DeafConnectSign = {
  start: function () {
    pauseWanted = false;
    clearSignScreen();
    showPage("sign");
    if (!running) start();
  },
  stop: function () {
    pauseWanted = false;
    running = false; draining = false; loopToken += 1;
    closeCamera();
    endSession();
    closeSession();
    render();
  },
  pause: function () { pauseWanted = true; reportActivity(); },
  resume: function () { pauseWanted = false; reportActivity(); },
  paused: function () { return running && pausedNow(); },
  onSentence: function (fn) { sentenceHooks.push(fn); },
  onActivity: function (fn) { activityHooks.push(fn); },
  partnerLive: function (live) { partnerLive = live; showCompose(); },
  video: $("video")
};
window.__dcvReady = true;
})();
