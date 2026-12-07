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

// Câu trạng thái theo màn hình K12 của Android: chỉ 3 trạng thái cho người ký.
var READY = "Sẵn sàng · đưa tay vào khung", BUSY = "Đang nhận diện…", DONE = "Đã nhận · bạn có thể ký tiếp";
var PHASES = {
  waiting_frame: "Đang mở camera và model",
  waiting_motion: READY, waiting_rest: READY, insufficient_motion_evidence: READY, insufficient_landmarks: READY,
  motion_onset: BUSY, in_motion: BUSY, checking_visible_rest: BUSY, checking_renewed_motion: BUSY,
  completed_motion_cycle_next_active: BUSY,
  accepted: DONE
};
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
var allWords = [];           // mọi từ đã nhận từ lúc bắt đầu/xoá, như dòng chữ của màn hình K12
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
async function openCamera() {
  setCameraNote(null);
  stream = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: PHONE_MODE
      ? { facingMode: "user", width: { ideal: 480 }, height: { ideal: 640 }, frameRate: { ideal: 30 } }
      : { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30 } }
  });
  var video = $("video");
  video.srcObject = stream;
  await video.play();
  video.classList.add("on");
  $("video-empty").hidden = true;
  setCameraNote(null);
  stream.getVideoTracks()[0].addEventListener("ended", function () {
    setCameraNote("Camera bị ngắt · đang thử mở lại");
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
  setCameraNote(null);
  setHands(false);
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
        setCameraNote("Không mở được camera");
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
  if (state.phase && running) $("guidance").textContent = PHASES[state.phase] || READY;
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
  if (!$("hands")) return;  // màn hình K12 không có dòng "Đã thấy tay"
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
    allWords.push(item.text);
    return;
  }
  if (item.phrase !== null) {
    phrases = phrases.filter(function (x) { return x.key !== key; });
    remember(finished, key, SEEN_SIZE);
  }
  addHistory(item.text, item.source, item.words || [], !!item.incomplete, item.ai_corrections || [], item.ai_confidence || "");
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

// Màn hình K12: dòng chữ lớn ghép các từ đã nhận; khối "Phiên dịch" chỉ hiện câu đã dịch.
function render() {
  var wordsKey = JSON.stringify(allWords);
  if (wordsKey !== lastWordsKey) {
    lastWordsKey = wordsKey;
    var line = $("words");
    line.textContent = "";
    allWords.slice(-12).forEach(function (w, i, list) {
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
  sentence.textContent = last ? last.text : (pending ? "Đang phiên dịch…" : "…");
  sentence.className = "ai" + (last ? "" : " empty");
  // Giao diện không nói AI đã sửa hay can thiệp (chủ dự án 04-12); chỗ sửa chỉ ghi trong logs/recognized.csv trên Jetson.
  $("source").textContent = last && last.incomplete ? "Có thể thiếu ký hiệu" : "";
  renderConversation();
}

// Dữ liệu Hội thoại ở mỗi trình duyệt. Video/landmark vẫn chỉ đi theo phiên camera server.
var CHAT_KEY = "dcv_web_conversations_v1";
var currentPage = "home", quickFromConversation = false, composing = false;
var signDraftParts = [], pendingSign = null, composerSource = "manual";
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
               autoSpeak: !!value.autoSpeak };
    }
  } catch (e) { /* Private browsing may reject storage. The UI still works in memory. */ }
  return { sessions: [], personal: [], activeId: null, draft: "", autoSpeak: false };
}
var chat = loadChat();
function saveChat() {
  try { localStorage.setItem(CHAT_KEY, JSON.stringify(chat)); }
  catch (e) { $("conversation-status").textContent = "Không lưu được trên trình duyệt này; hãy kiểm tra dung lượng hoặc chế độ riêng tư."; }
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
  saveChat(); renderConversation();
  if (chat.autoSpeak && role === "me") speakText(text);
  return true;
}
function sourceLabel(turn) {
  return turn.source === "sign" ? "Ký hiệu" : turn.source === "quick" ? "Câu nhanh"
       : turn.source === "speech_partial" ? "Lời nói · chốt từ chữ tạm"
       : turn.source === "speech" ? "Lời nói" : "Nhập chữ";
}
function showPage(page) {
  currentPage = page;
  ["home", "conversation", "sign", "quick", "phrase-editor", "history", "presenter"].forEach(function (id) {
    $(id + "-page").hidden = id !== page;
  });
  if (page === "home") $("open-conversation").firstChild.textContent = activeChat() ? "Tiếp tục hội thoại " : "Bắt đầu hội thoại ";
  if (page === "conversation") renderConversation();
  if (page === "quick") renderQuick();
  if (page === "history") renderHistory();
}
function setChatStatus(message) {
  $("conversation-status").textContent = message || "";
  $("presenter-status").textContent = message || "";
}
function renderConversation() {
  var session = activeChat(), turns = session ? session.turns : [];
  var last = turns.length ? turns[turns.length - 1] : null;
  var partial = micRequested && micPartial.trim();
  $("latest-heading").textContent = partial ? "Lời nói · nghe tạm · chưa lưu"
    : composing ? "Đang soạn · chưa lưu"
    : pendingSign ? "Kết quả ký hiệu · chưa lưu"
    : last ? (last.role === "partner" ? "Người đối diện" : "Bạn") + " · " + sourceLabel(last) + " · Đã chốt"
    : "Lượt mới nhất";
  $("latest-turn").textContent = partial || (composing ? chat.draft || "Gõ câu ở ô bên dưới rồi bấm Chốt."
    : (pendingSign && pendingSign.text) || (last && last.text) || "Bắt đầu bằng một cách giao tiếp.");
  $("latest-actions").hidden = !last || !!partial || composing || !!pendingSign;
  $("nova-disclosure").hidden = $("latest-actions").hidden || voiceName !== "nova";
  $("sign-review-actions").hidden = !pendingSign || !!partial || composing;
  if (pendingSign) $("remove-last-sign").textContent = pendingSign.parts[pendingSign.parts.length - 1].words.length
    ? "Bỏ ký hiệu cuối" : "Bỏ đoạn cuối";
  $("composer-row").hidden = !composing;
  $("open-text").setAttribute("aria-pressed", String(composing));
  $("open-mic").setAttribute("aria-pressed", String(micRequested));
  $("text-button-state").textContent = composing ? "Đang nhập" : "Mở bàn phím";
  $("mic-button-state").textContent = micStopping ? "Đang chốt" : micRequested ? "Đang nghe" : "Nghe lời nói";
  var previous = turns.slice(0, -1).reverse();
  $("previous-heading").textContent = "Các lượt trước · " + previous.length + " lượt";
  var host = $("previous-turns");
  host.textContent = "";
  if (!previous.length) { host.textContent = "Chưa có lượt trước."; return; }
  previous.forEach(function (turn) {
    var row = document.createElement("div"); row.className = "previous-item";
    var label = document.createElement("small");
    label.textContent = (turn.role === "partner" ? "Người đối diện" : "Bạn") + " · " + sourceLabel(turn);
    var value = document.createElement("span"); value.textContent = turn.text;
    row.append(label, value); host.appendChild(row);
  });
}
function renderHistory() {
  var host = $("history-list"); host.textContent = "";
  if (!chat.sessions.length) { host.textContent = "Chưa có cuộc trò chuyện."; return; }
  chat.sessions.forEach(function (session) {
    var card = document.createElement("div");
    var open = document.createElement("button"); open.className = "history-item";
    var date = new Date(session.createdAt).toLocaleString("vi-VN");
    open.textContent = date + " · " + (session.lifecycle === "active" ? "Đang mở" : "Đã kết thúc");
    var meta = document.createElement("small");
    meta.textContent = session.turns.length + " lượt" + (session.turns.length ? " · " + session.turns[0].text : "");
    open.appendChild(meta);
    open.onclick = function () {
      if (session.lifecycle === "active") { chat.activeId = session.id; saveChat(); showPage("conversation"); }
      else {
        host.textContent = "";
        var back = document.createElement("button"); back.className = "full-action"; back.textContent = "← Lịch sử";
        back.onclick = renderHistory; host.appendChild(back);
        session.turns.forEach(function (turn) {
          var row = document.createElement("div"); row.className = "previous-item";
          row.textContent = sourceLabel(turn) + " · " + turn.text; host.appendChild(row);
        });
      }
    };
    var actions = document.createElement("div"); actions.className = "history-actions";
    var remove = document.createElement("button"); remove.textContent = "Xóa phiên";
    remove.onclick = function () {
      if (!confirm("Xóa phiên này và mọi lượt trên trình duyệt này?")) return;
      chat.sessions = chat.sessions.filter(function (x) { return x.id !== session.id; });
      if (chat.activeId === session.id) chat.activeId = null;
      saveChat(); renderHistory();
    };
    actions.appendChild(remove); card.append(open, actions); host.appendChild(card);
  });
}
var quickContext = "default";
var samplePhrases = {
  default: ["Xin chào, tôi giao tiếp bằng chữ.", "Vui lòng nói chậm hoặc viết giúp tôi."],
  hospital: ["Tôi cần hỗ trợ giao tiếp bằng chữ.", "Vui lòng cho tôi biết bước tiếp theo."],
  restaurant: ["Cho tôi xem thực đơn, xin cảm ơn.", "Vui lòng ghi giúp tôi món này có thành phần gì."],
  transport: ["Vui lòng chỉ giúp tôi đường đi.", "Khi nào chúng ta đến nơi?"],
  school: ["Vui lòng viết lại nội dung quan trọng.", "Tôi cần thêm thời gian để đọc."]
};
function choosePhrase(text) {
  if (quickFromConversation) { addChatTurn(text, "quick", "me"); showPage("conversation"); }
  else { presenterText = text; $("presenter-text").textContent = text; showPage("presenter"); }
}
function renderQuick() {
  var query = $("phrase-search").value.trim().toLocaleLowerCase("vi");
  quickContext = $("phrase-context").value;
  var sample = $("sample-phrases"), personal = $("personal-phrases");
  sample.textContent = ""; personal.textContent = "";
  samplePhrases[quickContext].filter(function (x) { return x.toLocaleLowerCase("vi").includes(query); }).forEach(function (text) {
    var button = document.createElement("button"); button.className = "phrase-item"; button.textContent = text;
    button.onclick = function () { choosePhrase(text); }; sample.appendChild(button);
  });
  chat.personal.filter(function (x) { return x.context === quickContext && x.text.toLocaleLowerCase("vi").includes(query); }).forEach(function (phrase) {
    var wrapper = document.createElement("div");
    var row = document.createElement("div"); row.className = "phrase-personal";
    var button = document.createElement("button"); button.className = "phrase-item"; button.textContent = phrase.text;
    button.onclick = function () { choosePhrase(phrase.text); };
    var more = document.createElement("button"); more.className = "phrase-more"; more.textContent = "⋮";
    more.setAttribute("aria-label", "Tùy chọn câu cá nhân");
    var options = document.createElement("div"); options.className = "phrase-options"; options.hidden = true;
    var edit = document.createElement("button"); edit.textContent = "Sửa câu";
    edit.onclick = function () { openPhraseEditor(phrase); };
    var remove = document.createElement("button"); remove.textContent = "Xóa câu";
    remove.onclick = function () {
      if (confirm("Xóa câu cá nhân này?")) {
        chat.personal = chat.personal.filter(function (x) { return x.id !== phrase.id; });
        saveChat(); renderQuick();
      }
    };
    options.append(edit, remove);
    more.onclick = function () { options.hidden = !options.hidden; };
    row.append(button, more); wrapper.append(row, options); personal.appendChild(wrapper);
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

// Web Speech chỉ chốt kết quả final. Chữ interim được hiện lớn nhưng chưa lưu.
// Khi người dùng chủ động dừng, chờ final trước; chỉ dùng partial nếu dịch vụ kết thúc mà không có final.
function finishMicFromPartial() {
  var text = micPartial.trim(); micPartial = ""; micStopping = false;
  if (text) addChatTurn(text, "speech_partial", "partner");
  renderConversation();
}
function stopMic() {
  if (!micRequested && !micStopping) return;
  micRequested = false; micStopping = true;
  clearTimeout(micRestartTimer);
  if (window.DeafSpeech) {
    window.DeafSpeech.stop();
    clearTimeout(micStopTimer);
    micStopTimer = setTimeout(function () { if (micStopping) finishMicFromPartial(); }, 1800);
    renderConversation(); return;
  }
  try { if (micRecognition) micRecognition.stop(); else finishMicFromPartial(); }
  catch (e) { finishMicFromPartial(); }
  clearTimeout(micStopTimer);
  micStopTimer = setTimeout(function () {
    if (micStopping) { try { if (micRecognition) micRecognition.abort(); } catch (e) {} finishMicFromPartial(); }
  }, 1600);
  renderConversation();
}
function startMic() {
  if (window.DeafSpeech) {
    if (composing) composing = false;
    micRequested = true; micStopping = false; micPartial = "";
    setChatStatus("Đang mở Mic…"); renderConversation();
    window.DeafSpeech.start(); return;
  }
  var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  // Theo quyết định 07-12: Mic chỉ dùng trong app WebView Android (SpeechRecognizer như APK). Trình duyệt chỉ thử
  // khi có HTTPS hoặc chạy trên chính máy (secure context); http://IP thì trình duyệt luôn từ chối mic.
  if (!Recognition || !window.isSecureContext) {
    setChatStatus("Mic dùng được trong app Deaf Connect trên Android. Trên trình duyệt, hãy dùng Nhập chữ.");
    return;
  }
  if (composing) { composing = false; saveChat(); }
  micRequested = true; micStopping = false; micPartial = "";
  var generation = ++micGeneration;
  function begin() {
    if (!micRequested || generation !== micGeneration || currentPage !== "conversation") return;
    var recognizer = new Recognition(); micRecognition = recognizer;
    micCommitted = new Set();
    recognizer.lang = "vi-VN"; recognizer.continuous = true;
    recognizer.interimResults = true; recognizer.maxAlternatives = 1;
    recognizer.onstart = function () { if (generation === micGeneration) setChatStatus("Đang nghe lời nói…"); };
    recognizer.onresult = function (event) {
      if (generation !== micGeneration) return;
      var provisional = "";
      for (var i = event.resultIndex; i < event.results.length; i++) {
        var result = event.results[i], text = result[0] && result[0].transcript.trim();
        if (!text) continue;
        if (result.isFinal) {
          if (!micCommitted.has(i)) {
            micCommitted.add(i); micPartial = "";
            addChatTurn(text, "speech", "partner");
          }
        } else provisional += (provisional ? " " : "") + text;
      }
      micPartial = provisional; renderConversation();
    };
    recognizer.onerror = function (event) {
      if (generation !== micGeneration) return;
      var fatal = event.error === "not-allowed" || event.error === "service-not-allowed";
      setChatStatus(fatal ? "Mic chưa có quyền hoặc dịch vụ nhận lời nói bị từ chối." : "Mic gián đoạn · đang thử nghe lại.");
      if (fatal) { micRequested = false; micStopping = false; micPartial = ""; renderConversation(); }
    };
    recognizer.onend = function () {
      if (generation !== micGeneration) return;
      micRecognition = null;
      if (micStopping) { clearTimeout(micStopTimer); finishMicFromPartial(); setChatStatus("Mic đã dừng. Phiên hội thoại vẫn mở."); return; }
      if (micRequested) micRestartTimer = setTimeout(begin, 450);
    };
    try { recognizer.start(); }
    catch (e) { micRequested = false; micRecognition = null; setChatStatus("Không mở được Mic; bạn vẫn có thể nhập chữ."); renderConversation(); }
  }
  begin(); renderConversation();
}
window.deafNativeSpeech = {
  onStatus: function (message) {
    setChatStatus(message);
    if (message.includes("chưa có quyền") || message.includes("chưa có dịch vụ") || message.includes("Không mở được")) {
      micRequested = false; micStopping = false; micPartial = "";
    }
    if (message.startsWith("Mic đã dừng")) { micRequested = false; micStopping = false; clearTimeout(micStopTimer); }
    renderConversation();
  },
  onPartial: function (text) { if (micRequested || micStopping) { micPartial = text; renderConversation(); } },
  onFinal: function (text) {
    if (!micRequested && !micStopping) return;
    clearTimeout(micStopTimer); micPartial = "";
    addChatTurn(text, "speech", "partner");
    if (micStopping) micStopping = false;
    renderConversation();
  }
};
// Phát câu đã chốt. App WebView: giọng Android (TextToSpeech, như APK). Trình duyệt: giọng của server
// (/v1/voice/say: NOVA nếu server có cấu hình, nếu không thì giọng đọc Edge như câu ký hiệu);
// server không phát được thì dùng giọng đọc tiếng Việt của trình duyệt nếu máy có.
var voiceName = null;   // giọng server vừa dùng: "nova" thì phải hiện thông báo giọng AI
function showVoiceNote() {
  var nova = voiceName === "nova";
  document.querySelectorAll(".nova-disclosure").forEach(function (el) { el.hidden = !nova; });
  if (nova) $("nova-disclosure").hidden = $("latest-actions").hidden;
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
function speakText(text) {
  if (!text) return;
  if (micRequested || micStopping) { setChatStatus("Hãy dừng Mic trước khi phát để tránh thu lại tiếng."); return; }
  if (window.DeafSpeech && window.DeafSpeech.speak) { window.DeafSpeech.speak(text); return; }
  setChatStatus("Đang tạo giọng đọc…");
  fetch("/v1/voice/say", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
    body: JSON.stringify({ text: text }) }).then(function (response) {
    if (!response.ok) throw new Error(response.status === 429 ? "Giọng đọc đang bận; hãy thử lại sau."
      : "Server chưa tạo được giọng đọc.");
    voiceName = response.headers.get("X-Voice") || "edge";
    return response.blob();
  }).then(function (blob) {
    var url = URL.createObjectURL(blob), audio = new Audio(url);
    audio.onended = function () { URL.revokeObjectURL(url); setChatStatus("Đã phát xong."); };
    audio.onerror = function () { URL.revokeObjectURL(url); };
    return audio.play().catch(function (error) { URL.revokeObjectURL(url); throw error; });
  }).then(function () {
    showVoiceNote();
    setChatStatus(voiceName === "nova" ? "Đang phát giọng NOVA do AI tạo." : "Đang phát.");
  }).catch(function (error) {
    if (browserSpeak(text)) return;
    setChatStatus((error && error.message && error.message.indexOf("giọng") >= 0 ? error.message
      : "Không phát được tiếng") + " Chữ vẫn dùng được.");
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
var CAMERA_MODE = new URLSearchParams(location.search).get("camera");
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
        setCameraNote("Đang chờ chương trình camera");
        $("guidance").textContent = "Đang chờ chương trình camera kết nối (yanshee_client).";
        setHands(false);
      } else if (state.frame_age_ms === null || state.frame_age_ms > 2000) {
        // Chương trình camera đã kết nối nhưng không gửi ảnh: webcam trên Jetson có vấn đề.
        setConn("Camera chưa gửi hình", "bad");
        setCameraNote("Camera Jetson chưa gửi hình");
        $("guidance").textContent = "Kiểm tra webcam cắm vào Jetson. Trên Jetson: journalctl -u deafconnect-camera -n 40";
        setHands(false);
      } else {
        setConn("Đã kết nối", "ok");
        setCameraNote(null);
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
  $("subtitle").textContent = "Nhận diện ký hiệu · đang mở";
  render();
  loopToken += 1;
  watchLoop(loopToken);
}

function clearScreen() {
  phrases.slice().forEach(function (p) { remember(finished, p.key, SEEN_SIZE); });
  phrases = [];
  shownLog = [];
  allWords = [];
  speechQueue = [];
  render();
}

// ---------- nút ----------
async function start() {
  if (PHONE_MODE && (!navigator.mediaDevices || !window.isSecureContext)) {
    setConn("Cần HTTPS để dùng camera điện thoại", "bad");
    $("guidance").textContent = "Mở bản HTTPS có chứng chỉ được điện thoại tin cậy để dùng camera riêng.";
    return;
  }
  if (!token && !PHONE_MODE) {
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
  if (PHONE_MODE) { $("canvas").width = 480; $("canvas").height = 640; }
  draining = false;
  $("subtitle").textContent = "Nhận diện ký hiệu · đang mở";
  render();
  loopToken += 1;
  loop(loopToken);
}

function stop() {
  running = false;
  draining = true;          // vòng lặp tự đóng phiên khi câu cuối đến hoặc hết hạn
  closeCamera();
  $("guidance").textContent = phrases.length ? "Đang chờ câu cuối cùng…" : "Đã dừng.";
  $("subtitle").textContent = "Nhận diện ký hiệu · đang dừng";
}

$("open-conversation").addEventListener("click", function () { ensureChat(); showPage("conversation"); });
$("conversation-back").addEventListener("click", function () { stopMic(); showPage("home"); });
$("home-quick").addEventListener("click", function () { quickFromConversation = false; showPage("quick"); });
$("home-history").addEventListener("click", function () { showPage("history"); });
$("conversation-menu-button").addEventListener("click", function () { $("conversation-menu").hidden = !$("conversation-menu").hidden; });
$("auto-speak").addEventListener("click", function () {
  chat.autoSpeak = !chat.autoSpeak; saveChat();
  this.textContent = "Tự phát sau khi chốt: " + (chat.autoSpeak ? "Bật" : "Tắt");
  $("conversation-menu").hidden = true;
});
$("end-conversation").addEventListener("click", function () {
  if (micRequested || micStopping) { setChatStatus("Hãy dừng Mic và chờ chốt lượt cuối trước khi kết thúc phiên."); return; }
  if (!confirm("Kết thúc phiên? Phiên sẽ chỉ còn trong Lịch sử.")) return;
  var session = activeChat(); if (session) session.lifecycle = "complete";
  chat.activeId = null; chat.draft = ""; composing = false; saveChat();
  $("conversation-menu").hidden = true; showPage("history");
});
$("open-text").addEventListener("click", function () {
  if (micRequested || micStopping) stopMic();
  composing = true; composerSource = "manual"; $("text-draft").value = chat.draft;
  setChatStatus(""); renderConversation(); $("text-draft").focus();
  keepComposerVisible();
});
function keepComposerVisible() {
  setTimeout(function () { $("composer-row").scrollIntoView({ block: "end" }); }, 350);
}
$("text-draft").addEventListener("focus", keepComposerVisible);
if (window.visualViewport) window.visualViewport.addEventListener("resize", function () {
  if (composing && document.activeElement === $("text-draft")) keepComposerVisible();
});
$("text-draft").addEventListener("input", function () {
  chat.draft = this.value; saveChat(); renderConversation();
});
$("commit-text").addEventListener("click", function () {
  var text = $("text-draft").value.trim();
  if (!text) { setChatStatus("Hãy nhập câu trước khi chốt."); return; }
  if (text.length > 500) { setChatStatus("Câu tối đa 500 ký tự."); return; }
  composing = false; chat.draft = ""; $("text-draft").value = ""; saveChat();
  if (composerSource === "sign") pendingSign = null;
  addChatTurn(text, composerSource, "me"); setChatStatus(""); renderConversation();
});
$("open-mic").addEventListener("click", function () { if (micRequested) stopMic(); else startMic(); });
$("conversation-quick").addEventListener("click", function () { stopMic(); quickFromConversation = true; showPage("quick"); });
$("quick-back").addEventListener("click", function () { showPage(quickFromConversation ? "conversation" : "home"); });
$("phrase-search").addEventListener("input", renderQuick);
$("phrase-context").addEventListener("change", function () { $("phrase-search").value = ""; renderQuick(); });
$("add-phrase").addEventListener("click", function () { openPhraseEditor(null); });
$("phrase-editor-text").addEventListener("input", function () { $("phrase-counter").textContent = this.value.length + " / 300"; });
$("phrase-editor-back").addEventListener("click", function () {
  if ($("phrase-editor-text").value !== editingPhraseOriginal && !confirm("Bỏ thay đổi chưa lưu?")) return;
  showPage("quick");
});
$("save-phrase").addEventListener("click", function () {
  var text = $("phrase-editor-text").value.trim();
  if (!text || text.length > 300) { $("phrase-counter").textContent = "Câu phải có 1–300 ký tự."; return; }
  var existing = chat.personal.find(function (x) { return x.id === editingPhraseId; });
  if (existing) existing.text = text;
  else chat.personal.push({ id: newId(), context: quickContext, text: text });
  saveChat(); showPage("quick");
});
$("history-back").addEventListener("click", function () { showPage("home"); });
$("presenter-back").addEventListener("click", function () { showPage(quickFromConversation ? "conversation" : "quick"); });
$("presenter-play").addEventListener("click", function () { speakText(presenterText); });
$("play-latest").addEventListener("click", function () { var s = activeChat(); if (s && s.turns.length) speakText(s.turns[s.turns.length - 1].text); });
$("show-opposite").addEventListener("click", function () {
  var s = activeChat(); if (!s || !s.turns.length) return;
  presenterText = s.turns[s.turns.length - 1].text;
  $("presenter-text").textContent = presenterText; quickFromConversation = true; showPage("presenter");
});
$("use-sign-result").addEventListener("click", function () {
  if (!pendingSign) return;
  var text = pendingSign.text, id = pendingSign.id;
  pendingSign = null; signDraftParts = []; signCaptureActive = false;
  addChatTurn(text, "sign", "me", id); renderConversation();
});
$("edit-sign-result").addEventListener("click", function () {
  if (!pendingSign) return;
  composerSource = "sign"; composing = true; chat.draft = pendingSign.text;
  $("text-draft").value = chat.draft; saveChat(); renderConversation(); $("text-draft").focus();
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
  showPage("sign");
  if (!running) start();
});
$("toggle").addEventListener("click", function () {
  if (!CLIENT_MODE && running) stop();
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
  }, DRAIN_S * 1000);
  showPage("conversation");
});
$("sound").addEventListener("click", function () {
  soundOn = !soundOn;
  this.setAttribute("aria-pressed", String(soundOn));
  if (!soundOn) speechQueue = [];
});
$("fullscreen").addEventListener("click", function () {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(function () {});
});
window.addEventListener("pagehide", function () { stopMic(); closeSession(); });
// Trình duyệt chỉ cho phát tiếng sau lần chạm/bấm đầu tiên vào trang.
document.addEventListener("pointerdown", function () { $("sound-hint").hidden = true; });
if (PHONE_MODE) $("sound").hidden = true;  // phiên điện thoại chưa có TTS riêng
render();
$("auto-speak").textContent = "Tự phát sau khi chốt: " + (chat.autoSpeak ? "Bật" : "Tắt");
showPage("home");
})();
