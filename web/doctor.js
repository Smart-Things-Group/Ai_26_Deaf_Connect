// Trang người nghe (/tro-chuyen, 29-12-2026): bác sĩ, cán bộ, nhân viên... dùng chung một trang cho mọi tình huống.
// Vào phiên: quét mã QR trên máy người Điếc (khóa ở #k=...) hoặc nhập mã 4 số. Gõ chữ, nói bằng Mic hoặc chọn câu nhanh
// -> Gửi (người ký thấy chữ lớn và avatar ký) hoặc Chỉ gửi chữ. Có thể mở camera máy này để quay người ký.
// Câu ký hiện ngay với nhãn "Chưa xác nhận"; người ký bấm Đúng hoặc Bỏ trên máy của mình thì nhãn đổi theo.
// Máy người ký phát tiếng; máy này chỉ tự đọc khi bật Âm thanh. Không nói về điểm nhận diện hay AI sửa câu (07-12).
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
var messages = {}, signs = {}, spokenSeqs = new Set(), peers = {}, status = null;
var phrases = [], previewTimer = null, previewTurn = 0, mic = null, recognition = null, features = {};
var nnkh = null;   // {text, order} thứ tự NNKH (Gemini) cho câu đang soạn, bác sĩ tick thì gửi kèm
var speechQueue = Promise.resolve();
// Chữ giao diện viết theo "bác sĩ" / "bệnh nhân"; T() đổi sang cách gọi của tình huống (SITUATIONS trong consult.js).
var area = "health", report = null, danger = null;
function T(text) { return C.areaText(area, text); }
function setArea(next) {
  if (next !== area) { area = next; phrases = []; phraseStage = ""; }
  $("room-title").textContent = C.situation(area).title;
  $("cam-who").textContent = C.situation(area).peer;
}
var soundOn = false;   // 23-12 (chủ dự án): máy người ký phát tiếng; máy người nghe tắt sẵn, bật khi cần (giữ trong tab)
try { soundOn = sessionStorage.getItem("dcv_doctor_sound") === "on"; } catch (e) { /* bỏ qua */ }

var client = C.createClient({
  role: "doctor", storage: sessionStorage,
  fetch: function (url, opts) { return fetch(url, opts); },
  onEvents: handleEvents, onState: handleState
});

// ---------- màn hình ----------
function startNote(text, calm) { $("start-note").textContent = text || ""; $("start-note").className = "start-note" + (calm ? " calm" : ""); }
function showStart(note, calm) {
  $("start-screen").hidden = false;
  $("room-screen").hidden = true;
  $("code-input").value = "";
  paintCode();
  openMenu(false); openSheet(false);
  startNote(note, calm);
  stopMic();
  dropCamera();
}
function showRoom() {
  setArea(client.area());
  $("start-screen").hidden = true;
  $("room-screen").hidden = false;
  if (!phrases.length) loadPhrases();
  renderStatus();
}
function clearTimeline() {
  $("timeline").innerHTML = "";
  $("timeline-empty").hidden = false;
  messages = {}; signs = {}; status = null; live = null; lastSign = null;
  showReport(null); showDanger(null); showCaption();
  $("report-name").value = $("report-detail").value = "";
}
function clearDraft() { $("message-text").value = ""; onText(); }
function handleState(state) {
  if (state === "open") { if ($("room-screen").hidden) showRoom(); renderStatus(); return; }
  if (state === "closed") { clearTimeline(); clearDraft(); showStart("Cuộc trò chuyện đã kết thúc.", true); return; }
  if (state === "offline") {
    $("patient-status").textContent = "Mất kết nối, đang thử lại…";
    $("patient-status").className = "patient-status bad";
  }
}

// ---------- vào phiên ----------
var JOIN_ERROR = { key_used: "Mã QR này đã được dùng. Nhờ người Điếc bấm “Hiện mã mới” rồi quét lại.",
                   code_wrong: "Mã chưa đúng. Xem lại mã trên máy người Điếc.",
                   code_required: "Hãy nhập mã 4 số trên máy người Điếc.",
                   code_locked: "Nhập sai nhiều lần. Chờ ít nhất 30 giây rồi nhập lại, hoặc quét mã QR." };
var joining = false;
async function joinRoom(by) {
  if (joining) return;
  joining = true;
  $("code-submit").disabled = true;
  startNote("Đang kết nối…", true);
  try {
    clearTimeline();
    await client.join(by);
    showRoom();
  } catch (e) {
    $("code-input").value = ""; paintCode();
    startNote(JOIN_ERROR[e.code] || "Chưa kết nối được. Kiểm tra WiFi rồi thử lại.");
  } finally {
    joining = false;
    $("code-submit").disabled = false;
  }
}
function paintCode() {
  var input = $("code-input"), digits = String(input.value).replace(/\D/g, "").slice(0, 4);
  if (input.value !== digits) input.value = digits;
  Array.prototype.forEach.call(input.parentNode ? input.parentNode.querySelectorAll("i") : [], function (box, i) {
    box.textContent = digits[i] || "";
    box.classList.toggle("next", i === digits.length);
  });
  return digits;
}
$("code-input").addEventListener("input", function () { if (paintCode().length === 4) { unlockSpeech(); joinRoom({ code: $("code-input").value }); } });
$("code-form").addEventListener("submit", function (e) {
  e.preventDefault();
  var code = paintCode();
  if (code.length !== 4) { startNote("Mã gồm 4 chữ số."); return; }
  unlockSpeech();
  joinRoom({ code: code });
});
// Khóa trong QR nằm sau dấu #: không gửi lên server cùng địa chỉ; đọc xong thì xóa khỏi thanh địa chỉ.
function keyFromAddress() {
  var found = /[#&]k=([A-Za-z0-9_-]{8,64})/.exec(location.hash || "");
  if (found && window.history && history.replaceState) history.replaceState(null, "", location.pathname + location.search);
  return found ? found[1] : null;
}

function openMenu(on) { document.body.classList.toggle("menu-open", on); $("more").setAttribute("aria-expanded", on ? "true" : "false"); }
$("more").addEventListener("click", function (e) { if (e.stopPropagation) e.stopPropagation(); openMenu(!document.body.classList.contains("menu-open")); });
document.addEventListener("click", function () { openMenu(false); });
$("end-room").addEventListener("click", async function () {
  if (!confirm("Kết thúc cuộc trò chuyện? Nội dung trên cả hai máy sẽ bị xóa.")) return;
  try { await client.end(); } catch (e) { setComposerStatus("Chưa kết thúc được. Kiểm tra kết nối rồi thử lại."); return; }
  clearTimeline(); clearDraft();
  showStart("Cuộc trò chuyện đã kết thúc.", true);
});

// ---------- trạng thái bệnh nhân ----------
var ACTIVITY = { signing: "Bệnh nhân đang ký…", watching: "Bệnh nhân đang xem ký hiệu", symptoms: "Bệnh nhân đang chọn triệu chứng", report: "Bệnh nhân đang kể lại bằng hình",
                 idle: "Bệnh nhân đang kết nối" };
function renderStatus() {
  var text, bad = false;
  if (!peers.patient) { text = "Bệnh nhân đang mất kết nối"; bad = true; }
  else {
    text = ACTIVITY[status && status.activity] || "Bệnh nhân đang kết nối";
    if (cameraOn()) text = "Đang quay bằng camera máy này";
    else if (status && status.camera === "error") { text += " · camera máy bên kia lỗi"; bad = true; }
  }
  $("patient-status").textContent = T(text);
  $("patient-status").className = "patient-status" + (bad ? " bad" : " ok");
}

// ---------- dòng thời gian ----------
function handleEvents(events, info) {
  if (info.reset) clearTimeline();
  peers = info.peers || {};
  events.forEach(function (event) { apply(event, event.seq > info.handled); });
  // Trang vừa tải lại mà server còn ghi camera máy này đang bật: báo tắt, để camera máy người ký chạy lại.
  if (info.camera && !cameraOn() && !cameraClosing && !cameraPosts) setCamera(false);
  renderStatus();
}
function toEnd() { var box = $("scroll"); box.scrollTop = box.scrollHeight || 0; }
function add(item) {
  $("timeline-empty").hidden = true;
  $("timeline").appendChild(item);
  if (live) $("timeline").appendChild(live.item);   // dòng đang ký luôn ở cuối
  toEnd();
  return item;
}
// Một câu trong cuộc trò chuyện: chữ trong khung, dòng nhỏ bên dưới ghi nguồn, giờ và trạng thái.
function bubble(event, side, text, source) {
  var item = el("li", "event " + side);
  var body = item.appendChild(typeof text === "string" ? el("p", "text", text) : text);
  var meta = item.appendChild(el("div", "meta"));
  if (source) meta.appendChild(el("span", "who", T(source)));
  meta.appendChild(el("span", "time", clock(event.age_ms)));
  return { item: item, text: body, meta: meta };
}
function note(text, event) {
  add(el("li", "event note", T(text) + " · " + clock(event && event.age_ms)));
}
function apply(event, fresh) {
  switch (event.kind) {
    case "partner_joined": note("Bắt đầu trò chuyện", event); break;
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
  var button = el("button", "speak");
  button.type = "button";
  button.dataset.ic = "volume-2"; button.title = label; button.setAttribute("aria-label", label);
  button.addEventListener("click", function () { speak(typeof text === "function" ? text() : text); });
  return button;
}
function addMessage(event) {
  var view = C.messageView(event), b = bubble(event, "doctor", view.text);
  var how = event.mode !== "sign" ? "Đã gửi chữ" : view.blocked || !view.avatar ? "Đã gửi chữ, chưa có ký hiệu" : "Đã gửi";
  if (view.avatar) b.text.title = "Ký hiệu: " + capList(view.meanings);
  messages[event.seq] = { state: b.meta.appendChild(el("span", "progress", how)) };
  add(b.item);
}
function updateAvatar(event) {
  var m = messages[event.message];
  if (!m || m.answered) return;
  m.state.textContent = event.state === "playing" ? "Đang ký cho bên kia xem…" : event.state === "done" ? "Đã xem ký hiệu" : "Đã gửi chữ";
}
var ACK = { understood: "Bệnh nhân đã hiểu", not_understood: "Bệnh nhân chưa hiểu", replay: "Bệnh nhân xin ký lại" };
var ACK_SAY = { understood: "Bệnh nhân đã hiểu.", not_understood: "Bệnh nhân chưa hiểu.", replay: "Bệnh nhân xin ký lại." };
function updateAck(event, fresh) {
  var m = messages[event.message];
  if (m) { m.answered = true; m.state.textContent = T(ACK[event.value] || ""); m.state.className = "ack " + event.value; }
  if (ACK_SAY[event.value]) autoSpeak(event.seq, T(ACK_SAY[event.value]), fresh);
}
var STATUS = { unconfirmed: "Chưa xác nhận", confirmed: "Đã xác nhận", discarded: "Đã bỏ" };
var lastSign = null, live = null;   // câu ký mới nhất (phụ đề camera); dòng nét đứt khi người ký đang ký trước camera này
function addSign(event, fresh) {
  var b = bubble(event, "patient", event.text, "Ký hiệu");
  var label = b.meta.appendChild(el("span", "label unconfirmed", STATUS.unconfirmed));
  b.meta.appendChild(speakButton("Nghe câu này", function () { return b.text.textContent; }));
  signs[event.seq] = { item: b.item, text: b.text, label: label };
  lastSign = { seq: event.seq, text: event.text, time: clock(event.age_ms), status: "unconfirmed" };
  showCaption();
  add(b.item);
  autoSpeak(event.seq, event.text, fresh);
}
function addPhrase(event, fresh) {
  var b = bubble(event, "patient", event.text, event.source === "typed" ? "Gõ chữ" : "Câu nhanh");
  b.meta.appendChild(speakButton("Nghe câu này", event.text));
  add(b.item);
  autoSpeak(event.seq, event.text, fresh);
}
function updateSign(event, fresh) {
  var s = signs[event.sign];
  if (!s) return;
  if (event.value === "edited") {
    s.label.textContent = "Đã sửa: " + event.text; s.label.className = "label confirmed";
    autoSpeak(event.seq, event.text, fresh);
  } else {
    s.label.textContent = STATUS[event.value]; s.label.className = "label " + event.value;
    if (event.value === "discarded") s.item.classList.add("discarded");
  }
  if (lastSign && lastSign.seq === event.sign) { lastSign.status = event.value === "edited" ? "confirmed" : event.value; showCaption(); }
}
function addSymptoms(event, fresh) {
  var list = el("ul", "text symptom-list");
  (event.items || []).forEach(function (s) {
    var row = list.appendChild(el("li", "")), head = [s.place, s.label].filter(function (x) { return x; }).join(" · ");
    if (head) row.appendChild(el("b", "", head));
    row.appendChild(el("span", "", s.text));
  });
  var all = (event.items || []).map(function (s) { return s.text; }).join(" "), b = bubble(event, "patient", list, "Chọn triệu chứng");
  b.meta.appendChild(speakButton("Nghe các triệu chứng", all));
  add(b.item);
  autoSpeak(event.seq, all, fresh);
}

// ---------- trình báo công an (DCV-107) ----------
function showReport(event) {
  report = event;
  $("report-card").hidden = !event;
  if (!event) return;
  ["event", "items", "place", "time"].forEach(function (key) { $("report-" + key).textContent = event[key] || "Chưa có"; });
  $("report-text").textContent = event.text;
  $("report-brief").textContent = [event.event, event.items, event.place].filter(function (x) { return x; }).join(" · ");
}
function addReport(event, fresh) {
  showReport(event);   // người dân gửi lại thì bản tóm tắt là lần gửi mới nhất; mọi lần gửi vẫn còn ở Diễn biến
  var b = bubble(event, "patient", event.text, "Chọn hình");
  b.meta.appendChild(speakButton("Nghe câu này", event.text));
  add(b.item);
  autoSpeak(event.seq, event.text, fresh);
}
$("report-speak").addEventListener("click", function () { if (report) speak(report.text); });
$("report-print").addEventListener("click", function () { $("report-card").open = true; window.print(); });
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
  var safe = event.value === "safe";
  add(bubble(event, "patient" + (safe ? "" : " danger"), DANGER[event.value], safe ? "" : "Báo nguy hiểm").item);
  showDanger(safe ? null : event);
  if (!safe && fresh) { phraseStage = "khẩn cấp"; $("phrase-filter").value = ""; if (phrases.length) renderPhrases(); }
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
// chỉ giọng Piper trên máy chủ (/v1/voice/offline; /v1/voice/say có thể rơi sang NOVA/Edge qua Internet).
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
        if (!browserSpeak(text)) setComposerStatus("Chưa phát được tiếng. Bấm hình loa cạnh câu hoặc đọc chữ trên màn hình.");
      });
  });
}
// Lần chạm đầu (nhập mã, bật Âm thanh) mở khóa âm thanh của trình duyệt cho các câu đọc tự động về sau.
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
function setComposerStatus(text) {
  $("composer-status").textContent = text || "";
  if (cameraOn() && text) { $("cam-state").textContent = text; }   // đang mở camera thì ô soạn bị che
}
function textNow() { return $("message-text").value.trim(); }
function onText() {
  var box = $("message-text"), text = textNow();
  document.body.classList.toggle("has-text", !!text);
  box.style.height = "";
  if (box.scrollHeight) box.style.height = Math.min(box.scrollHeight + 2, 128) + "px";
  $("cam-draft").hidden = !text;
  $("cam-draft-text").textContent = text;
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
  $("send-sign").disabled = $("send-text").disabled = $("cam-send").disabled = true;
  setComposerStatus("Đang gửi…");
  try {
    var payload = { text: text, mode: mode };
    if (mode === "sign" && nnkh && nnkh.text === text) payload.order = nnkh.order;
    await client.send("message", payload);
    nnkh = null;
    if (textNow() === text) clearDraft();   // đang gửi mà người dùng đã gõ câu khác thì giữ câu đó
    $("preview").innerHTML = "";
    $("hint").hidden = true;
    setComposerStatus("");
  } catch (e) {
    setComposerStatus("Chưa gửi được (" + (e.code || "mất kết nối") + "). Câu vẫn còn trong ô nhập.");
  } finally {
    $("send-sign").disabled = $("send-text").disabled = $("cam-send").disabled = false;
  }
}
$("send-sign").addEventListener("click", function () { send("sign"); });
$("send-text").addEventListener("click", function () { send("text"); });
$("cam-send").addEventListener("click", function () { send("sign"); });

// ---------- Mic ----------
function appendText(text) {
  text = (text || "").trim();
  if (!text) return;
  var box = $("message-text"), now = box.value.trim();
  box.value = (now ? now + " " : "") + text;
  if (box.value.length > MAX_TEXT) box.value = box.value.slice(0, MAX_TEXT);
  onText();
}
function micButtons(on) {
  [$("mic"), $("cam-mic")].forEach(function (b) { b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false"); });
}
function stopMic() {
  if (mic) { var m = mic; mic = null; Promise.resolve(m.stop()).catch(function () {}); }
  if (recognition) { var r = recognition; recognition = null; try { r.stop(); } catch (e) { /* bỏ qua */ } }
  micButtons(false);
}
function startMic() {
  micButtons(true);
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
function toggleMic() { if (mic || recognition) { stopMic(); setComposerStatus(""); } else startMic(); }
$("mic").addEventListener("click", toggleMic);
$("cam-mic").addEventListener("click", toggleMic);

// ---------- camera máy này quay người ký (29-12) ----------
// Câu nhận được gửi vào phiên như lời người ký, chưa xác nhận; máy người ký hiện Đúng / Xem lại / Bỏ và đọc to câu đó.
// Khi camera này bật, server báo để camera máy người ký tạm nghỉ: một câu không bị nhận hai lần.
var cameraPosts = 0, cameraClosing = false, signSending = Promise.resolve();
var camera = window.DcvPartnerCamera ? window.DcvPartnerCamera.create({
  video: $("cam-video"), canvas: $("cam-canvas"),
  state: function (kind, text) { $("cam-state").className = "cam-state " + kind; $("cam-state").textContent = text; },
  words: function (words, waiting) { showLive(words, waiting); tellLive(words, waiting); },
  skeleton: function (frame, ms) { camSkeleton.update(frame, ms); },
  sentence: function (said) {
    var text = String(said.text || "").trim().slice(0, 500);
    if (!text) return;
    signSending = client.send("sign", { ref: String(said.id).slice(0, 64), text: text,
      words: said.words.slice(0, 16).map(function (w) { return String(w).slice(0, 40); }).filter(function (w) { return w; }) })
      .catch(function (e) { setComposerStatus(e.status === 410 || e.status === 401 ? "" : "Câu vừa ký chưa gửi được. Nhờ người ký làm lại."); });
  },
  closed: function () { signSending.then(function () { cameraClosing = false; if (!cameraOn()) setCamera(false); }); }   // câu cuối tới trước rồi mới báo tắt
}) : null;
// Khung xương vẽ trên hình camera, để người quay thấy máy có bắt được tay không. Tọa độ theo ảnh 3:4 cắt giữa đã gửi đi.
var camSkeleton = window.SignSkeleton ? window.SignSkeleton.create($("cam-skeleton"), function () {
  var v = $("cam-video");
  if (!cameraOn() || !v.videoWidth || !v.videoHeight) return null;
  return { width: v.clientWidth, height: v.clientHeight, sourceWidth: v.videoWidth, sourceHeight: v.videoHeight,
    cropped: true, cover: true, mirrored: v.classList.contains("mirror") };
}) : { clear: function () {}, update: function () {} };
// Báo máy người ký các từ vừa nhận và lúc đang ghép câu. Chỉ gửi trạng thái mới nhất, lần lượt; lỗi thì bỏ qua.
var liveSent = "", liveNext = null, liveBusy = false;
function tellLive(words, waiting) {
  liveNext = { words: words.slice(0, 16).map(function (w) { return String(w).slice(0, 40); }).filter(function (w) { return w; }), waiting: !!waiting };
  pumpLive();
}
function pumpLive() {
  if (liveBusy || !liveNext) return;
  var next = liveNext, key = JSON.stringify(next);
  liveNext = null;
  if (key === liveSent) return;
  liveSent = key; liveBusy = true;
  signSending.then(function () { return client.send("live", next); }).catch(function () { /* chỉ là phần hiển thị */ })
    .then(function () { liveBusy = false; pumpLive(); });
}
function cameraOn() { return !!camera && camera.isOn(); }
function setCamera(on) {
  cameraPosts++;
  return client.send("camera", { on: on }).then(function () { cameraPosts--; return true; }, function () { cameraPosts--; return false; });
}
async function openCamera() {
  if (!camera || !camera.supported()) { setComposerStatus("Trình duyệt này không mở được camera. Cần mở trang bằng https."); return; }
  if (cameraOn()) return;
  $("camera-view").hidden = false;
  $("cam-state").textContent = "Đang mở camera…"; $("cam-state").className = "cam-state wait";
  lastSign = null; liveSent = JSON.stringify({ words: [], waiting: false }); showCaption();
  cameraClosing = false;
  camera.open();
  renderStatus();
  if (!await setCamera(true)) { camera.drop(); $("camera-view").hidden = true; setComposerStatus("Chưa mở được camera. Kiểm tra kết nối rồi thử lại."); }
}
function hideCamera() { $("camera-view").hidden = true; renderStatus(); toEnd(); }
// Tắt hình ngay nhưng câu đang ghép dở vẫn được gửi; closed() ở trên báo server khi xong.
function closeCamera() { cameraClosing = true; camera.close(); camSkeleton.clear(); hideCamera(); }
function dropCamera() { cameraClosing = false; if (camera) camera.drop(); camSkeleton.clear(); showLive([]); $("camera-view").hidden = true; }
$("open-camera").addEventListener("click", openCamera);
$("open-camera-top").addEventListener("click", openCamera);
$("cam-close").addEventListener("click", closeCamera);
$("cam-flip").addEventListener("click", function () {
  camSkeleton.clear();
  camera.flip().then(function (ok) { if (!ok) setComposerStatus("Máy này không đổi được camera."); });
});
// Các từ đang ký: phụ đề trên camera và dòng nét đứt cuối cuộc trò chuyện.
function showLive(words, waiting) {
  var text = words.join(" · ");
  if (!text) { if (live) { live.item.remove(); live = null; showCaption(); } return; }
  if (!live) {
    var item = el("li", "event patient live");
    live = { item: item, text: item.appendChild(el("p", "text")) };
    live.meta = item.appendChild(el("div", "meta"));
    item.appendChild(el("i", "wait-bar"));
    $("timeline-empty").hidden = true;
    $("timeline").appendChild(item);
  }
  live.waiting = !!waiting;
  live.text.textContent = text + (waiting ? "" : "…");
  live.meta.textContent = waiting ? "Đã nhận đủ ký hiệu, đang ghép thành câu…" : "Đang ký";
  live.item.classList.toggle("waiting", live.waiting);
  showCaption(); toEnd();
}
function showCaption() {
  var now = live ? "live" : lastSign ? lastSign.status : "";
  $("cam-caption").hidden = !now;
  $("cam-caption").classList.toggle("waiting", !!(live && live.waiting));
  if (!now) return;
  $("cam-caption").classList.toggle("dropped", now === "discarded");
  $("cam-text").textContent = live ? live.text.textContent : lastSign.text;
  $("cam-status").textContent = live ? live.waiting ? "Đang ghép thành câu…" : "Đang ký" : now === "unconfirmed" ? T("Chờ bệnh nhân xác nhận") : STATUS[now];
  $("cam-status").className = now;
}

// ---------- câu khám nhanh ----------
async function loadPhrases() {
  try {
    var res = await client.call("GET", "/v1/consult/phrases?area=" + area);
    if (!res.ok) return;
    phrases = (await res.json()).phrases || [];
  } catch (e) { return; }
  buildStages();
  renderPhrases();
}
// 23-12 (chủ dự án): chia theo giai đoạn khám (thẻ chọn nhóm); trong nhóm, câu chung trước rồi tới từng chuyên đề.
// Ô tìm: không cần gõ dấu, tìm trong mọi nhóm; xóa ô tìm thì về nhóm đang chọn.
var TOPICS = { Chung: "Chung", TH: "Tiêu hóa", HH: "Hô hấp", CC: "Cảm lạnh, cúm" }, TOPIC_ORDER = ["Chung", "TH", "HH", "CC"];
var phraseStage = "";   // "": Tất cả
function fold(s) { return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase(); }
function upperFirst(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
var STAGE_SHORT = { "vị trí, thời gian, mức độ": "vị trí, mức độ", "hướng dẫn khi khám": "hướng dẫn khám" };
function stageLabel(stage) { return stage ? upperFirst(STAGE_SHORT[stage] || stage) : "Tất cả"; }
function stagesOf() {
  var list = [];
  phrases.forEach(function (p) { if (list.indexOf(p.stage) < 0) list.push(p.stage); });
  return list;
}
// Thẻ dựng một lần khi tải danh sách (bấm thẻ không mất focus), mỗi lần vẽ chỉ đổi trạng thái chọn.
var stageTabs = [];
function buildStages() {
  var bar = $("phrase-stages"), stages = [""].concat(stagesOf());
  if (stages.indexOf(phraseStage) < 0) phraseStage = "";
  bar.innerHTML = "";
  stageTabs = stages.map(function (stage) {
    var tab = el("button", "stage-tab", stageLabel(stage));
    tab.type = "button";
    tab.addEventListener("click", function () { phraseStage = stage; $("phrase-filter").value = ""; renderPhrases(); });
    bar.appendChild(tab);
    return { stage: stage, tab: tab };
  });
}
// Nút một câu; chữ khớp với ô tìm được tô nền (so không dấu, từng ký tự nên vị trí khớp với câu gốc).
function phraseButton(p, filter) {
  var button = el("button", "phrase"), say = p.say.normalize("NFC"), chars = Array.from(say);
  var line = button.appendChild(el("span", "say", say));
  var at = filter ? chars.map(function (c) { return fold(c).slice(0, 1) || " "; }).join("").indexOf(filter) : -1;
  if (at >= 0) {
    line.textContent = "";
    line.appendChild(el("span", "", chars.slice(0, at).join("")));
    line.appendChild(el("mark", "", chars.slice(at, at + filter.length).join("")));
    line.appendChild(el("span", "", chars.slice(at + filter.length).join("")));
  }
  button.type = "button";
  button.addEventListener("click", function () { choosePhrase(p.say); });
  return button;
}
function renderPhrases() {
  var box = $("phrases"), filter = fold($("phrase-filter").value.trim());
  $("phrase-stages").hidden = !!filter;
  $("phrase-clear").hidden = !$("phrase-filter").value;
  stageTabs.forEach(function (s) {
    s.tab.classList.toggle("chosen", s.stage === phraseStage);
    s.tab.setAttribute("aria-pressed", s.stage === phraseStage ? "true" : "false");
  });
  box.innerHTML = "";
  box.scrollTop = 0;
  var all = !!filter || !phraseStage, stages = all ? stagesOf() : [phraseStage], found = 0;
  stages.forEach(function (stage) {
    var rows = phrases.filter(function (p) { return p.stage === stage && (!filter || fold(p.say).indexOf(filter) >= 0); });
    if (!rows.length) return;
    found += rows.length;
    if (all) box.appendChild(el("h3", "stage", upperFirst(stage)));
    var topics = TOPIC_ORDER.filter(function (g) { return rows.some(function (p) { return (TOPICS[p.group] ? p.group : "Chung") === g; }); });
    topics.forEach(function (g) {
      if (topics.length > 1 && !all) box.appendChild(el("h4", "topic", TOPICS[g]));
      rows.filter(function (p) { return (TOPICS[p.group] ? p.group : "Chung") === g; })
        .forEach(function (p) { box.appendChild(phraseButton(p, filter)); });
    });
  });
  $("phrase-count").textContent = found + (filter ? " câu phù hợp" : " câu");
  if (!found && phrases.length) box.appendChild(el("p", "phrases-empty", "Không có câu nào khớp. Hãy gõ câu của bạn vào ô nhập."));
}
// Điện thoại: câu nhanh trượt lên từ dưới. Laptop: luôn hiện ở cột phải, hai nút này ẩn.
function openSheet(on) {
  document.body.classList.toggle("sheet-open", on);
  $("sheet-shade").hidden = !on;
  if (!on && $("phrase-filter").value) { $("phrase-filter").value = ""; renderPhrases(); }
}
$("open-phrases").addEventListener("click", function () { openSheet(true); });
$("cam-phrases").addEventListener("click", function () { openSheet(true); });
$("close-phrases").addEventListener("click", function () { openSheet(false); });
$("sheet-shade").addEventListener("click", function () { openSheet(false); });
$("phrase-clear").addEventListener("click", function () { $("phrase-filter").value = ""; renderPhrases(); $("phrase-filter").focus(); });
// Câu có chỗ cần điền ([tên], [số]…): chọn sẵn chỗ đó để bác sĩ gõ đè ngay.
function choosePhrase(say) {
  var box = $("message-text");
  openSheet(false);
  box.value = say;
  onText();
  if (cameraOn() && say.indexOf("[") < 0) return;   // đang quay: câu hiện ở dải Gửi, không mở bàn phím
  if (cameraOn()) closeCamera();   // câu cần điền: về ô soạn để điền
  box.focus();
  var start = say.indexOf("["), end = say.indexOf("]", start);
  if (start >= 0 && end > start && box.setSelectionRange) box.setSelectionRange(start, end + 1);
}
$("phrase-filter").addEventListener("input", renderPhrases);

// ---------- âm thanh ----------
function renderSound() {
  var b = $("sound-toggle"), text = "Âm thanh: " + (soundOn ? "Bật" : "Tắt"), label = b.querySelector("span");
  b.dataset.ic = soundOn ? "volume-2" : "volume-x";
  if (label) label.textContent = text; else b.textContent = text;
  b.title = text;
  b.setAttribute("aria-pressed", soundOn ? "true" : "false");
  b.classList.toggle("on", soundOn);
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
window.addEventListener("pagehide", function () { stopMic(); if (camera) camera.drop(); });
var key = keyFromAddress();
if (key) { showStart("", true); joinRoom({ key: key }); }
else if (client.resume()) showRoom();
else showStart("");
})();
