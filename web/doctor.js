// Trang bác sĩ của phiên khám (/doctor/, 22-12-2026).
// Bác sĩ gõ chữ hoặc dùng Mic -> Gửi (chữ lớn + avatar ký phần ký được trên máy tính bảng) hoặc Chỉ gửi chữ.
// Dòng thời gian đọc như biên bản: mỗi mục có giờ, chữ dành cho bác sĩ (23-12).
// Câu ký (tới ngay, "chưa xác nhận"), câu nhanh, triệu chứng, phản hồi của bệnh nhân hiện ở đây. Tiếng phát ở máy tính
// bảng; máy này chỉ tự đọc khi bác sĩ bật Âm thanh (mặc định tắt, 23-12). Mỗi sự kiện đọc một lần; Đọc lại luôn dùng được.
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
var nnkh = null;   // {text, order} thứ tự NNKH (Gemini) cho câu đang soạn, bác sĩ tick thì gửi kèm
var speechQueue = Promise.resolve();
// DCV-107: phiên trình báo công an dùng lại trang này; T() đổi "bệnh nhân" thành "người dân", "bác sĩ" thành "cán bộ".
var area = "health", report = null, danger = null, applyArea = C.areaSwitcher(document);
function T(text) { return C.areaText(area, text); }
function setArea(next) {
  if (next === area) return;
  area = next; phrases = []; phraseStage = null;
  applyArea(area);
}
// 23-12 (chủ dự án): máy tính bảng phát tiếng; máy bác sĩ tắt sẵn, bác sĩ bật khi cần (giữ trong tab).
var soundOn = false;   // 23-12 (chủ dự án): máy tính bảng phát tiếng; máy bác sĩ tắt sẵn, bác sĩ bật khi cần
try { soundOn = sessionStorage.getItem("dcv_doctor_sound") === "on"; } catch (e) { /* bỏ qua */ }

var client = C.createClient({
  role: "doctor", storage: sessionStorage,
  fetch: function (url, opts) { return fetch(url, opts); },
  onEvents: handleEvents, onState: handleState
});

// ---------- màn hình ----------
function showStart(note) {
  $("start-screen").hidden = false;
  $("room-screen").hidden = true;
  setArea("health");
  $("end-room").hidden = true;
  $("release-patient").hidden = true;
  $("sound-toggle").hidden = true;
  $("pair-code").hidden = true;
  $("room-started").textContent = "";
  $("start-note").textContent = note || "";
  $("patient-status").textContent = "Chưa mở phiên";
  $("patient-status").className = "patient-status";
  stopMic();
}
function showRoom() {
  setArea(client.area());
  $("start-screen").hidden = true;
  $("takeover-dialog").hidden = true;
  $("room-screen").hidden = false;
  $("end-room").hidden = false;
  $("release-patient").hidden = false;
  $("sound-toggle").hidden = false;
  if (!phrases.length) loadPhrases();
  renderStatus();
}
function clearTimeline() {
  $("timeline").innerHTML = "";
  $("timeline-empty").hidden = false;
  $("room-started").textContent = "";
  messages = {}; signs = {}; joined = false; status = null;
  showReport(null); showDanger(null);
  $("report-name").value = $("report-detail").value = "";
}
function handleState(state) {
  if (state === "open") { if ($("room-screen").hidden) showRoom(); renderStatus(); return; }
  if (state === "closed") { clearTimeline(); showStart("Phiên đã kết thúc."); return; }
  if (state === "offline") {
    $("patient-status").textContent = "Mất kết nối tới máy chủ… đang thử lại";
    $("patient-status").className = "patient-status bad";
  }
}

var wanted = "health";
async function openRoom(takeover) {
  $("open-room").disabled = $("open-police").disabled = true;
  $("start-note").textContent = "Đang mở phiên…";
  try {
    clearTimeline();
    await client.open(takeover, wanted);
    showRoom();
  } catch (e) {
    if (e.status === 409) { $("start-note").textContent = ""; $("takeover-dialog").hidden = false; }
    else $("start-note").textContent = "Không mở được phiên (" + (e.code || "mất kết nối") + "). Thử lại.";
  } finally {
    $("open-room").disabled = $("open-police").disabled = false;
  }
}
$("open-room").addEventListener("click", function () { wanted = "health"; unlockSpeech(); openRoom(false); });
$("open-police").addEventListener("click", function () { wanted = "police"; unlockSpeech(); openRoom(false); });
$("takeover-yes").addEventListener("click", function () { $("takeover-dialog").hidden = true; openRoom(true); });
$("takeover-no").addEventListener("click", function () { $("takeover-dialog").hidden = true; });
$("end-room").addEventListener("click", async function () {
  if (!confirm(T("Kết thúc phiên khám? Nội dung trên máy tính bảng và trên máy này sẽ bị xóa."))) return;
  try { await client.end(); } catch (e) { setComposerStatus("Chưa kết thúc được (" + (e.code || "mất kết nối") + ")."); return; }
  clearTimeline();
  showStart("Phiên đã kết thúc.");
});
$("release-patient").addEventListener("click", async function () {
  if (!confirm("Cho máy tính bảng khác vào phiên? Máy hiện tại sẽ ra khỏi phiên.")) return;
  try { await client.release(); joined = false; renderStatus(); }
  catch (e) { setComposerStatus("Chưa làm được (" + (e.code || "mất kết nối") + ")."); }
});

// ---------- trạng thái bệnh nhân ----------
var ACTIVITY = { signing: "Bệnh nhân đang ký…", watching: "Bệnh nhân đang xem avatar", symptoms: "Bệnh nhân đang chọn triệu chứng", report: "Bệnh nhân đang kể lại bằng hình",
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
  $("patient-status").textContent = T(text);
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
  $("timeline-empty").hidden = true;
  $("timeline").appendChild(item);
  if (item.scrollIntoView) item.scrollIntoView({ block: "end" });
  return item;
}
function note(text, event) {
  var item = el("li", "event note");
  item.appendChild(el("span", "", T(text)));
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
    case "ack": updateAck(event, fresh); break;
    case "sign": addSign(event, fresh); break;
    case "sign_status": updateSign(event, fresh); break;
    case "symptoms": addSymptoms(event, fresh); break;
    case "phrase": addPhrase(event, fresh); break;
    case "report": addReport(event, fresh); break;
    case "danger": addDanger(event, fresh); break;
    case "danger_ack": if (danger && event.danger >= danger.seq) showDanger(null); break;
  }
}
// Tự đọc một sự kiện mới đúng một lần (tải lại trang hay đọc lại nhật ký không đọc lại).
function autoSpeak(seq, text, fresh) {
  if (!fresh || spokenSeqs.has(seq)) return;
  spokenSeqs.add(seq);
  if (soundOn) speak(text);
}
function speakButton(label, text) {
  var button = el("button", "speak", label);
  button.type = "button";
  button.addEventListener("click", function () { speak(typeof text === "function" ? text() : text); });
  return button;
}
function addMessage(event) {
  var view = C.messageView(event);
  var item = el("li", "event doctor");
  item.appendChild(el("span", "who", T("Bác sĩ")));
  item.appendChild(el("p", "text", view.text));
  var how = event.mode !== "sign" ? "Đã gửi chữ"
    : view.blocked ? "Đã gửi chữ · " + view.blocked
    : view.avatar ? "Ký hiệu: " + capList(view.meanings)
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
    : event.state === "done" ? "Đã ký xong trên máy tính bảng" : T("Máy tính bảng không ký được · bệnh nhân đọc chữ");
}
var ACK = { understood: "Bệnh nhân: Đã hiểu", not_understood: "Bệnh nhân: Chưa hiểu", replay: "Bệnh nhân: Xin ký lại" };
var ACK_SAY = { understood: "Bệnh nhân đã hiểu.", not_understood: "Bệnh nhân chưa hiểu.", replay: "Bệnh nhân xin ký lại." };
function updateAck(event, fresh) {
  var m = messages[event.message];
  if (m) { m.ack.textContent = T(ACK[event.value] || ""); m.ack.className = "ack " + event.value; }
  if (ACK_SAY[event.value]) autoSpeak(event.seq, T(ACK_SAY[event.value]), fresh);
}
function addSign(event, fresh) {
  var item = el("li", "event patient");
  item.appendChild(el("span", "who", T("Bệnh nhân ký")));
  var text = item.appendChild(el("p", "text", event.text));
  var label = item.appendChild(el("small", "label unconfirmed", "chưa xác nhận"));
  item.appendChild(speakButton("Đọc lại", function () { return text.textContent; }));
  signs[event.seq] = { item: item, text: text, label: label };
  add(item, event);
  autoSpeak(event.seq, event.text, fresh);
}
function addPhrase(event, fresh) {
  var item = el("li", "event patient phrase");
  item.appendChild(el("span", "who", T(event.source === "typed" ? "Bệnh nhân gõ chữ" : "Bệnh nhân chọn câu nhanh")));
  item.appendChild(el("p", "text", event.text));
  item.appendChild(speakButton("Đọc lại", event.text));
  add(item, event);
  autoSpeak(event.seq, event.text, fresh);
}
function updateSign(event, fresh) {
  var s = signs[event.sign];
  if (!s) return;
  if (event.value === "confirmed") { s.label.textContent = "đã xác nhận"; s.label.className = "label confirmed"; }
  else if (event.value === "edited") {
    s.label.textContent = "đã sửa: " + event.text; s.label.className = "label edited";
    autoSpeak(event.seq, event.text, fresh);
  } else { s.label.textContent = T("bệnh nhân đã bỏ câu này"); s.label.className = "label discarded"; s.item.classList.add("discarded"); }
}
function addSymptoms(event, fresh) {
  var item = el("li", "event symptoms");
  item.appendChild(el("span", "who", "Triệu chứng bệnh nhân chọn"));
  var list = item.appendChild(el("ul", "symptom-list"));
  (event.items || []).forEach(function (s) {
    var row = list.appendChild(el("li", ""));
    var head = [s.place, s.label].filter(function (x) { return x; }).join(" · ");
    if (head) row.appendChild(el("b", "", head));
    row.appendChild(el("span", "", s.text));
    row.appendChild(speakButton("Đọc", s.text));
  });
  add(item, event);
  autoSpeak(event.seq, (event.items || []).map(function (s) { return s.text; }).join(" "), fresh);
}

// ---------- trình báo công an (DCV-107) ----------
function showReport(event) {
  report = event;
  $("report-card").hidden = !event;
  if (!event) return;
  ["event", "items", "place", "time"].forEach(function (key) { $("report-" + key).textContent = event[key] || "Chưa có"; });
  $("report-text").textContent = event.text;
}
function addReport(event, fresh) {
  showReport(event);   // người dân gửi lại thì bản tóm tắt là lần gửi mới nhất; mọi lần gửi vẫn còn ở Diễn biến
  var item = el("li", "event patient");
  item.appendChild(el("span", "who", "Người dân chọn hình"));
  item.appendChild(el("p", "text", event.text));
  item.appendChild(speakButton("Đọc lại", event.text));
  add(item, event);
  autoSpeak(event.seq, event.text, fresh);
}
$("report-speak").addEventListener("click", function () { if (report) speak(report.text); });
$("report-print").addEventListener("click", function () { window.print(); });
var DANGER = { now: "Tôi đang gặp nguy hiểm. Cần giúp ngay.", hurt: "Tôi bị thương.", here: "Kẻ xấu còn ở đây.",
               follow: "Có người theo dõi tôi.", aid: "Tôi cần cấp cứu.", safe: "Tôi đã an toàn." };
function showDanger(event) {
  danger = event;
  $("danger-bar").hidden = !event;
  if (!event) return;
  $("danger-text").textContent = "Người dân báo: " + (event.value === "now" ? "đang gặp nguy hiểm, cần giúp ngay" : DANGER[event.value]);
  $("danger-time").textContent = clock(event.age_ms);
}
function addDanger(event, fresh) {
  var safe = event.value === "safe", item = el("li", "event patient" + (safe ? "" : " danger"));
  item.appendChild(el("span", "who", safe ? "Người dân" : "Người dân báo nguy hiểm"));
  item.appendChild(el("p", "text", DANGER[event.value]));
  add(item, event);
  showDanger(safe ? null : event);
  if (!safe && fresh) { phraseStage = "khẩn cấp"; if (phrases.length) renderPhrases(); }
  autoSpeak(event.seq, DANGER[event.value], fresh);
}
$("danger-ack").addEventListener("click", function () {
  if (!danger) return;
  var seq = danger.seq;   // báo động mới tới trong lúc gửi thì thanh đỏ phải còn
  client.send("danger_ack", { danger: seq }).then(function () { if (danger && danger.seq <= seq) showDanger(null); },
    function (e) { setComposerStatus("Chưa báo lại được (" + (e.code || "mất kết nối") + ")."); });
});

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
    function finish(ok) { if (done) return; done = true; URL.revokeObjectURL(url); resolve(ok === true); }
    audio.onended = function () { finish(true); }; audio.onerror = function () { finish(false); };
    setTimeout(finish, 30000);
    Promise.resolve(audio.play()).catch(function () { finish(false); });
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
      .then(function (played) { if (played === false) throw new Error("play_blocked"); })
      .catch(function () {
        if (!browserSpeak(text)) setComposerStatus("Chưa phát được tiếng: bấm nút Nghe cạnh câu, hoặc đọc câu trên màn hình.");
      });
  });
}
// Lần chạm đầu (Mở phiên khám) mở khóa âm thanh của trình duyệt cho các câu đọc tự động về sau.
function unlockSpeech() {
  try {   // phát một đoạn im lặng để trình duyệt cho phép tự phát tiếng ở các câu về sau
    var a = new Audio("data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=");
    a.volume = 0; Promise.resolve(a.play()).catch(function () { /* bỏ qua */ });
  } catch (e) { /* bỏ qua */ }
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
    box.appendChild(el("p", "signed", "Sẽ ký: " + capList(view.meanings)));
    if (view.missing.length) box.appendChild(el("p", "missing", "Chưa có ký hiệu: " + view.missing.join(", ")));
  }
  if (view.avatar && gloss.note) box.appendChild(el("p", "blocked", gloss.note));
  if (view.hint) { $("hint").textContent = view.hint; $("hint").hidden = false; }
  nnkh = null;
  if (features.vsl_order && view.avatar && !view.blocked && view.codes.length >= 2) previewOrder(text, turn, box);
}
// Thứ tự NNKH (chủ dự án 28-12): không hiện khung chọn nữa. Server sắp lại các ký hiệu theo quy tắc ngữ pháp,
// dòng "Sẽ ký" đổi sang đúng thứ tự avatar sẽ ký, và thứ tự này tự gửi kèm khi bác sĩ bấm Gửi ký hiệu.
function cap(word) { word = String(word || ""); return word.charAt(0).toUpperCase() + word.slice(1); }
function capList(list) { return list.map(cap).join(", "); }
async function previewOrder(text, turn, box) {
  var found;
  try {
    var res = await client.call("POST", "/v1/consult/order", { text: text.slice(0, MAX_TEXT) });
    found = res.ok ? await res.json() : null;
  } catch (e) { found = null; }
  if (turn !== previewTurn) return;
  if (!found || !found.available) return;   // không sắp được: giữ thứ tự câu tiếng Việt như dòng "Sẽ ký" đang hiện
  nnkh = { text: text, order: found.order };
  var line = box.querySelector(".signed");
  if (line) line.textContent = "Sẽ ký: " + capList(found.signs.map(function (s) { return s.meaning; }));
}
async function send(mode) {
  var text = textNow();
  if (!text) { setComposerStatus("Hãy nhập câu trước khi gửi."); return; }
  if (text.length > MAX_TEXT) { setComposerStatus("Câu tối đa 500 ký tự."); return; }
  $("send-sign").disabled = $("send-text").disabled = true;
  setComposerStatus("Đang gửi…");
  try {
    var payload = { text: text, mode: mode };
    if (mode === "sign" && nnkh && nnkh.text === text) payload.order = nnkh.order;
    await client.send("message", payload);
    nnkh = null;
    $("message-text").value = "";
    $("preview").innerHTML = "";
    $("hint").hidden = true;
    $("message-count").textContent = "0 / " + MAX_TEXT;
    setComposerStatus("");
    $("message-text").focus();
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
    var res = await client.call("GET", "/v1/consult/phrases" + (area === "police" ? "?area=police" : ""));
    if (!res.ok) return;
    phrases = (await res.json()).phrases || [];
  } catch (e) { return; }
  buildStages();
  renderPhrases();
}
// 23-12 (chủ dự án): chia theo giai đoạn khám (thẻ chọn nhóm); trong nhóm, câu chung trước rồi tới từng chuyên đề.
// Ô tìm: không cần gõ dấu, tìm trong mọi nhóm; xóa ô tìm thì về nhóm đang chọn.
var TOPICS = { Chung: "Chung", TH: "Tiêu hóa", HH: "Hô hấp", CC: "Cảm lạnh, cúm" }, TOPIC_ORDER = ["Chung", "TH", "HH", "CC"];
var phraseStage = null;
function fold(s) { return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase(); }
function upperFirst(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
// Nhãn thẻ ngắn để mọi thẻ hiện cùng lúc (xuống dòng, không phải kéo thanh cuộn ngang).
var STAGE_SHORT = { "vị trí, thời gian, mức độ": "vị trí, mức độ", "hướng dẫn khi khám": "hướng dẫn khám" };
function stageLabel(stage) { return upperFirst(STAGE_SHORT[stage] || stage); }
function stagesOf() {
  var list = [];
  phrases.forEach(function (p) { if (list.indexOf(p.stage) < 0) list.push(p.stage); });
  return list;
}
// Thẻ dựng một lần khi tải danh sách (bấm thẻ không mất focus), mỗi lần vẽ chỉ đổi trạng thái chọn.
var stageTabs = [];
function buildStages() {
  var bar = $("phrase-stages"), stages = stagesOf();
  if (stages.indexOf(phraseStage) < 0) phraseStage = stages[0] || null;
  bar.innerHTML = "";
  stageTabs = stages.map(function (stage) {
    var count = phrases.filter(function (p) { return p.stage === stage; }).length;
    var tab = el("button", "stage-tab", stageLabel(stage) + " (" + count + ")");
    tab.title = upperFirst(stage);
    tab.type = "button";
    tab.addEventListener("click", function () { phraseStage = stage; $("phrase-filter").value = ""; renderPhrases(); });
    bar.appendChild(tab);
    return { stage: stage, tab: tab };
  });
}
function renderStages() {
  var filtering = !!$("phrase-filter").value.trim();
  stageTabs.forEach(function (s) {
    var on = !filtering && s.stage === phraseStage;
    s.tab.classList.toggle("chosen", on);
    s.tab.setAttribute("aria-pressed", on ? "true" : "false");
  });
}
function phraseButton(p) {
  var button = el("button", "phrase", p.say);
  button.type = "button";
  button.addEventListener("click", function () { choosePhrase(p.say); });
  return button;
}
function renderPhrases() {
  var box = $("phrases"), filter = fold($("phrase-filter").value.trim());
  renderStages();
  box.innerHTML = "";
  var stages = filter ? stagesOf() : [phraseStage], found = 0;
  stages.forEach(function (stage) {
    var rows = phrases.filter(function (p) { return p.stage === stage && (!filter || fold(p.say).indexOf(filter) >= 0); });
    if (!rows.length) return;
    found += rows.length;
    if (filter) box.appendChild(el("h3", "stage", upperFirst(stage)));
    var topics = TOPIC_ORDER.filter(function (g) { return rows.some(function (p) { return (TOPICS[p.group] ? p.group : "Chung") === g; }); });
    topics.forEach(function (g) {
      if (topics.length > 1) box.appendChild(el("h4", "topic", TOPICS[g]));
      rows.filter(function (p) { return (TOPICS[p.group] ? p.group : "Chung") === g; })
        .forEach(function (p) { box.appendChild(phraseButton(p)); });
    });
  });
  if (filter && !found) box.appendChild(el("p", "phrases-empty", "Không có câu nào khớp. Gõ câu của bạn vào ô phía trên."));
}
// Câu có chỗ cần điền ([tên], [số]…): chọn sẵn chỗ đó để bác sĩ gõ đè ngay.
function choosePhrase(say) {
  var box = $("message-text");
  box.value = say;
  onText();
  box.focus();
  var start = say.indexOf("["), end = say.indexOf("]", start);
  if (start >= 0 && end > start && box.setSelectionRange) box.setSelectionRange(start, end + 1);
}
$("phrase-filter").addEventListener("input", renderPhrases);

// ---------- âm thanh ----------
function renderSound() {
  $("sound-toggle").textContent = "Âm thanh: " + (soundOn ? "Bật" : "Tắt");
  $("sound-toggle").setAttribute("aria-pressed", soundOn ? "true" : "false");
  $("sound-toggle").className = "sound" + (soundOn ? "" : " off");
}
$("sound-toggle").addEventListener("click", function () {
  soundOn = !soundOn;
  try { sessionStorage.setItem("dcv_doctor_sound", soundOn ? "on" : "off"); } catch (e) { /* bỏ qua */ }
  if (soundOn) unlockSpeech();
  renderSound();
});
renderSound();

fetch("/web/features.json", { cache: "no-store" }).then(function (r) { return r.json(); })
  .then(function (f) { features = f || {}; }, function () { features = {}; });
window.addEventListener("pagehide", stopMic);
if (client.resume()) showRoom(); else showStart("");
})();
