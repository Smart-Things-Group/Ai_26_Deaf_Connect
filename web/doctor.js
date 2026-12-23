// Trang bác sĩ của phiên khám (/doctor/, 22-12-2026).
// Bác sĩ gõ chữ hoặc dùng Mic -> Gửi (chữ lớn + avatar ký phần ký được trên máy tính bảng) hoặc Chỉ gửi chữ.
// Dòng thời gian đọc như biên bản: mỗi mục có giờ, chữ dành cho bác sĩ (23-12).
// Câu bệnh nhân ký tới ngay (chưa xác nhận) và được đọc ở máy này; triệu chứng bệnh nhân chọn hiện thành danh sách.
// Không hiện điểm nhận diện, không nói về AI sửa câu (chỉ đạo 07-12).
(function () {
"use strict";
var C = window.DcvConsult;
if (!C) return;
function $(id) { return document.getElementById(id); }
// Giờ của sự kiện theo đồng hồ máy này: server gửi tuổi (age_ms), không gửi giờ tuyệt đối.
function clock(ageMs) {
  var d = new Date(Date.now() - (ageMs || 0));
  return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}
function el(tag, className, text) {
  var node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

var MAX_TEXT = 500;
var messages = {}, signs = {}, spokenSeqs = new Set(), joined = false, peers = {}, status = null;
var phrases = [], previewTimer = null, previewTurn = 0, mic = null, recognition = null, features = {};
var speechQueue = Promise.resolve();

var client = C.createClient({
  role: "doctor", storage: sessionStorage,
  fetch: function (url, opts) { return fetch(url, opts); },
  onEvents: handleEvents, onState: handleState
});

// ---------- màn hình ----------
function showStart(note) {
  $("start-screen").hidden = false;
  $("room-screen").hidden = true;
  $("end-room").hidden = true;
  $("release-patient").hidden = true;
  $("pair-code").hidden = true;
  $("room-started").textContent = "";
  $("start-note").textContent = note || "";
  $("patient-status").textContent = "Chưa mở phiên";
  $("patient-status").className = "patient-status";
  stopMic();
}
function showRoom() {
  $("start-screen").hidden = true;
  $("takeover-dialog").hidden = true;
  $("room-screen").hidden = false;
  $("end-room").hidden = false;
  $("release-patient").hidden = false;
  if (!phrases.length) loadPhrases();
  renderStatus();
}
function clearTimeline() {
  $("timeline").innerHTML = "";
  $("room-started").textContent = "";
  messages = {}; signs = {}; joined = false; status = null;
}
function handleState(state) {
  if (state === "open") { if ($("room-screen").hidden) showRoom(); renderStatus(); return; }
  if (state === "closed") { clearTimeline(); showStart("Phiên khám đã kết thúc."); return; }
  if (state === "offline") {
    $("patient-status").textContent = "Mất kết nối tới máy chủ… đang thử lại";
    $("patient-status").className = "patient-status bad";
  }
}

async function openRoom(takeover) {
  $("open-room").disabled = true;
  $("start-note").textContent = "Đang mở phiên…";
  try {
    clearTimeline();
    await client.open(takeover);
    showRoom();
  } catch (e) {
    if (e.status === 409) { $("start-note").textContent = ""; $("takeover-dialog").hidden = false; }
    else $("start-note").textContent = "Không mở được phiên (" + (e.code || "mất kết nối") + "). Thử lại.";
  } finally {
    $("open-room").disabled = false;
  }
}
$("open-room").addEventListener("click", function () { unlockSpeech(); openRoom(false); });
$("takeover-yes").addEventListener("click", function () { $("takeover-dialog").hidden = true; openRoom(true); });
$("takeover-no").addEventListener("click", function () { $("takeover-dialog").hidden = true; });
$("end-room").addEventListener("click", async function () {
  if (!confirm("Kết thúc phiên khám? Nội dung trên máy tính bảng và trên máy này sẽ bị xóa.")) return;
  try { await client.end(); } catch (e) { setComposerStatus("Chưa kết thúc được (" + (e.code || "mất kết nối") + ")."); return; }
  clearTimeline();
  showStart("Phiên khám đã kết thúc.");
});
$("release-patient").addEventListener("click", async function () {
  if (!confirm("Cho máy tính bảng khác vào phiên? Máy hiện tại sẽ ra khỏi phiên.")) return;
  try { await client.release(); joined = false; renderStatus(); }
  catch (e) { setComposerStatus("Chưa làm được (" + (e.code || "mất kết nối") + ")."); }
});

// ---------- trạng thái bệnh nhân ----------
var ACTIVITY = { signing: "Bệnh nhân đang ký…", watching: "Bệnh nhân đang xem avatar", symptoms: "Bệnh nhân đang chọn triệu chứng",
                 idle: "Bệnh nhân sẵn sàng" };
function renderStatus() {
  var text, bad = false;
  if (!peers.patient) {
    text = joined ? "Máy tính bảng mất kết nối" : "Chờ máy tính bảng nhập mã";
    bad = joined;
  } else {
    text = ACTIVITY[status && status.activity] || "Bệnh nhân đã vào phiên";
    if (status && status.camera === "error") { text += " · camera máy tính bảng lỗi"; bad = true; }
  }
  $("patient-status").textContent = text;
  $("patient-status").className = "patient-status" + (bad ? " bad" : peers.patient ? " ok" : "");
}

// ---------- dòng thời gian ----------
function handleEvents(events, info) {
  if (info.reset) clearTimeline();
  peers = info.peers || {};
  // Mã ghép đôi: chỉ hiện khi ghế máy tính bảng còn trống (server trả null khi đã có máy).
  $("pair-code-value").textContent = info.pairCode || "";
  $("pair-code").hidden = !info.pairCode;
  events.forEach(function (event) { apply(event, event.seq > info.handled); });
  renderStatus();
}
function add(item, event) {
  item.insertBefore(el("time", "time", clock(event && event.age_ms)), item.children[0] || null);
  $("timeline").appendChild(item);
  if (item.scrollIntoView) item.scrollIntoView({ block: "end" });
  return item;
}
function note(text, event) {
  var item = el("li", "event note");
  item.appendChild(el("span", "", text));
  add(item, event);
}
function apply(event, fresh) {
  switch (event.kind) {
    case "room_opened":
      $("room-started").textContent = "Bắt đầu " + clock(event.age_ms);
      note("Đã mở phiên khám.", event); break;
    case "patient_joined": joined = true; note("Máy tính bảng của bệnh nhân đã vào phiên.", event); break;
    case "patient_released": joined = false; status = null; note("Đã đổi máy tính bảng.", event); break;
    case "doctor_takeover":
      if (!$("room-started").textContent) $("room-started").textContent = "Tiếp quản " + clock(event.age_ms);
      note("Máy bác sĩ khác đã tiếp quản phiên.", event); break;
    case "status": status = event; break;
    case "message": addMessage(event); break;
    case "avatar": updateAvatar(event); break;
    case "ack": updateAck(event); break;
    case "sign": addSign(event, fresh); break;
    case "sign_status": updateSign(event, fresh); break;
    case "symptoms": addSymptoms(event); break;
  }
}
function addMessage(event) {
  var view = C.messageView(event);
  var item = el("li", "event doctor");
  item.appendChild(el("span", "who", "Bác sĩ"));
  item.appendChild(el("p", "text", view.text));
  var how = event.mode !== "sign" ? "Đã gửi chữ"
    : view.blocked ? "Đã gửi chữ · " + view.blocked
    : view.avatar ? "Ký hiệu: " + view.meanings.join(", ")
    : "Đã gửi chữ · chưa có ký hiệu cho câu này";
  item.appendChild(el("small", "how", how));
  var progress = item.appendChild(el("small", "progress", ""));
  var ack = item.appendChild(el("small", "ack", ""));
  messages[event.seq] = { progress: progress, ack: ack };
  add(item, event);
}
function updateAvatar(event) {
  var m = messages[event.message];
  if (!m) return;
  m.progress.textContent = event.state === "playing" ? "Đang ký trên máy tính bảng…"
    : event.state === "done" ? "Đã ký xong trên máy tính bảng" : "Máy tính bảng không ký được · bệnh nhân đọc chữ";
}
var ACK = { understood: "Bệnh nhân: Đã hiểu", not_understood: "Bệnh nhân: Chưa hiểu", replay: "Bệnh nhân: Xin ký lại" };
function updateAck(event) {
  var m = messages[event.message];
  if (m) { m.ack.textContent = ACK[event.value] || ""; m.ack.className = "ack " + event.value; }
}
function addSign(event, fresh) {
  var item = el("li", "event patient");
  item.appendChild(el("span", "who", "Bệnh nhân ký"));
  var text = item.appendChild(el("p", "text", event.text));
  var label = item.appendChild(el("small", "label unconfirmed", "chưa xác nhận"));
  var again = el("button", "speak", "Đọc lại");
  again.type = "button";
  again.addEventListener("click", function () { speak(text.textContent); });
  item.appendChild(again);
  signs[event.seq] = { item: item, text: text, label: label };
  add(item, event);
  if (fresh && !spokenSeqs.has(event.seq)) { spokenSeqs.add(event.seq); speak(event.text); }
}
function updateSign(event, fresh) {
  var s = signs[event.sign];
  if (!s) return;
  if (event.value === "confirmed") { s.label.textContent = "đã xác nhận"; s.label.className = "label confirmed"; }
  else if (event.value === "edited") {
    s.label.textContent = "đã sửa: " + event.text; s.label.className = "label edited";
    if (fresh && !spokenSeqs.has(event.seq)) { spokenSeqs.add(event.seq); speak(event.text); }
  } else { s.label.textContent = "bệnh nhân đã bỏ câu này"; s.label.className = "label discarded"; s.item.classList.add("discarded"); }
}
function addSymptoms(event) {
  var item = el("li", "event symptoms");
  item.appendChild(el("span", "who", "Triệu chứng bệnh nhân chọn"));
  var list = item.appendChild(el("ul", "symptom-list"));
  (event.items || []).forEach(function (s) {
    var row = list.appendChild(el("li", ""));
    var head = [s.place, s.label].filter(function (x) { return x; }).join(" · ");
    if (head) row.appendChild(el("b", "", head));
    row.appendChild(el("span", "", s.text));
    var play = el("button", "speak", "Đọc");
    play.type = "button";
    play.addEventListener("click", function () { speak(s.text); });
    row.appendChild(play);
  });
  add(item, event);
}

// ---------- đọc câu bệnh nhân ----------
// Câu bệnh nhân là nội dung khám, không được ra khỏi mạng (rà soát bảo mật 23-12):
// chỉ giọng Piper trên Jetson (/v1/voice/offline; /v1/voice/say có thể rơi sang NOVA/Edge qua Internet).
// Bận hoặc lỗi thì chỉ dùng giọng trình duyệt chạy trên máy (localService); không có thì không đọc, bác sĩ đọc chữ.
var MAX_SPEAK = 800;   // giới hạn của /v1/voice/offline (server/speech/offline.py)
function browserSpeak(text) {
  var synth = window.speechSynthesis;
  if (!synth || !window.SpeechSynthesisUtterance) return false;
  var voice = synth.getVoices().filter(function (v) { return /^vi/i.test(v.lang) && v.localService === true; })[0];
  if (!voice) return false;
  var u = new window.SpeechSynthesisUtterance(text);
  u.lang = "vi-VN";
  u.voice = voice;
  synth.speak(u);
  return true;
}
function playBlob(blob) {
  return new Promise(function (resolve) {
    var url = URL.createObjectURL(blob), audio = new Audio(url), done = false;
    function finish() { if (done) return; done = true; URL.revokeObjectURL(url); resolve(); }
    audio.onended = finish; audio.onerror = finish;
    setTimeout(finish, 30000);
    Promise.resolve(audio.play()).catch(finish);
  });
}
function speak(text) {
  if (!text) return;
  speechQueue = speechQueue.then(function () {
    return fetch("/v1/voice/offline", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
                                        body: JSON.stringify({ text: text.slice(0, MAX_SPEAK) }) })
      .then(function (res) {
        if (!res.ok) throw new Error("voice_" + res.status);
        return res.blob();
      })
      .then(playBlob)
      .catch(function () {
        if (!browserSpeak(text)) setComposerStatus("Máy này chưa phát được tiếng (chỉ dùng giọng trên máy); hãy đọc câu trên màn hình.");
      });
  });
}
// Lần chạm đầu (Mở phiên khám) mở khóa âm thanh của trình duyệt cho các câu đọc tự động về sau.
function unlockSpeech() {
  try {
    var synth = window.speechSynthesis;
    if (synth && window.SpeechSynthesisUtterance) { var u = new window.SpeechSynthesisUtterance(""); u.volume = 0; synth.speak(u); }
  } catch (e) { /* bỏ qua */ }
}

// ---------- soạn câu ----------
function setComposerStatus(text) { $("composer-status").textContent = text || ""; }
function textNow() { return $("message-text").value.trim(); }
function onText() {
  $("message-count").textContent = $("message-text").value.length + " / " + MAX_TEXT;
  clearTimeout(previewTimer);
  previewTimer = setTimeout(preview, 400);
}
$("message-text").addEventListener("input", onText);
$("message-text").addEventListener("keydown", function (e) {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send("sign"); }
});
async function preview() {
  var text = textNow(), turn = ++previewTurn, box = $("preview");
  box.innerHTML = "";
  $("hint").hidden = true;
  if (!text) return;
  var gloss;
  try {
    var res = await client.call("POST", "/v1/consult/preview", { text: text.slice(0, MAX_TEXT) });
    if (!res.ok) return;
    gloss = await res.json();
  } catch (e) { return; }
  if (turn !== previewTurn) return;
  var view = C.messageView({ text: text, mode: "sign", gloss: gloss });
  if (view.blocked) box.appendChild(el("p", "blocked", view.blocked));
  else if (!view.avatar) box.appendChild(el("p", "blocked", "Chưa có ký hiệu cho câu này: Gửi sẽ chỉ gửi chữ."));
  else {
    box.appendChild(el("p", "signed", "Sẽ ký: " + view.meanings.join(", ")));
    if (view.missing.length) box.appendChild(el("p", "missing", "Chưa có ký hiệu: " + view.missing.join(", ")));
  }
  if (view.hint) { $("hint").textContent = view.hint; $("hint").hidden = false; }
}
async function send(mode) {
  var text = textNow();
  if (!text) { setComposerStatus("Hãy nhập câu trước khi gửi."); return; }
  if (text.length > MAX_TEXT) { setComposerStatus("Câu tối đa 500 ký tự."); return; }
  $("send-sign").disabled = $("send-text").disabled = true;
  setComposerStatus("Đang gửi…");
  try {
    await client.send("message", { text: text, mode: mode });
    $("message-text").value = "";
    $("preview").innerHTML = "";
    $("hint").hidden = true;
    $("message-count").textContent = "0 / " + MAX_TEXT;
    setComposerStatus("");
  } catch (e) {
    setComposerStatus("Chưa gửi được (" + (e.code || "mất kết nối") + "). Câu vẫn còn trong ô nhập.");
  } finally {
    $("send-sign").disabled = $("send-text").disabled = false;
  }
}
$("send-sign").addEventListener("click", function () { send("sign"); });
$("send-text").addEventListener("click", function () { send("text"); });

// ---------- Mic ----------
function appendText(text) {
  text = (text || "").trim();
  if (!text) return;
  var box = $("message-text"), now = box.value.trim();
  box.value = (now ? now + " " : "") + text;
  if (box.value.length > MAX_TEXT) box.value = box.value.slice(0, MAX_TEXT);
  onText();
}
function stopMic() {
  if (mic) { var m = mic; mic = null; Promise.resolve(m.stop()).catch(function () {}); }
  if (recognition) { var r = recognition; recognition = null; try { r.stop(); } catch (e) { /* bỏ qua */ } }
  $("mic").textContent = "Mic";
  $("mic").classList.remove("on");
}
function startMic() {
  $("mic").textContent = "Dừng Mic";
  $("mic").classList.add("on");
  if (features.offline_stt && window.DcvMic) {
    setComposerStatus("Đang mở Mic…");
    mic = window.DcvMic.start({
      ready: function () { setComposerStatus("Đang nghe… nói từng câu, ngừng một chút để chốt."); },
      speaking: function () {},
      working: function () { setComposerStatus("Đang nhận lời nói…"); },
      text: function (t) { appendText(t); setComposerStatus("Đã thêm vào ô nhập. Kiểm tra rồi bấm Gửi."); },
      error: function (message, fatal) { setComposerStatus(message); if (fatal) stopMic(); }
    });
    return;
  }
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { stopMic(); setComposerStatus("Mic chưa dùng được, hãy gõ chữ."); return; }
  recognition = new SR();
  recognition.lang = "vi-VN";
  recognition.interimResults = false;
  recognition.onresult = function (event) {
    for (var i = event.resultIndex; i < event.results.length; i++) if (event.results[i].isFinal) appendText(event.results[i][0].transcript);
  };
  recognition.onerror = function () { setComposerStatus("Mic chưa dùng được, hãy gõ chữ."); };
  recognition.onend = function () { if (recognition) stopMic(); };
  setComposerStatus("Đang nghe…");
  recognition.start();
}
$("mic").addEventListener("click", function () { if (mic || recognition) { stopMic(); setComposerStatus(""); } else startMic(); });

// ---------- câu khám nhanh ----------
async function loadPhrases() {
  try {
    var res = await client.call("GET", "/v1/consult/phrases");
    if (!res.ok) return;
    phrases = (await res.json()).phrases || [];
  } catch (e) { return; }
  renderPhrases();
}
function renderPhrases() {
  var box = $("phrases"), filter = $("phrase-filter").value.trim().toLowerCase(), stage = null;
  box.innerHTML = "";
  phrases.forEach(function (p) {
    if (filter && p.say.toLowerCase().indexOf(filter) < 0) return;
    if (p.stage !== stage) { stage = p.stage; box.appendChild(el("h3", "stage", stage)); }
    var button = el("button", "phrase", p.say);
    button.type = "button";
    button.addEventListener("click", function () { $("message-text").value = p.say; onText(); $("message-text").focus(); });
    box.appendChild(button);
  });
}
$("phrase-filter").addEventListener("input", renderPhrases);

fetch("/web/features.json", { cache: "no-store" }).then(function (r) { return r.json(); })
  .then(function (f) { features = f || {}; }, function () { features = {}; });
window.addEventListener("pagehide", stopMic);
if (client.resume()) showRoom(); else showStart("");
})();
