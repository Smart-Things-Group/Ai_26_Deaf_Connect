// Giao diện iPad bệnh nhân trong phiên khám (/patient/, 22-12-2026).
// Camera của iPad nhận ký hiệu (app.js), câu ký gửi ngay cho bác sĩ (nhãn "chưa xác nhận") rồi bệnh nhân Đúng / Xem lại / Bỏ.
// Câu bác sĩ hiện chữ lớn; avatar ký phần ký được (câu phủ định, số, mức độ chỉ hiện chữ). Avatar ký thì camera tạm dừng.
// Câu nhanh (23-12): bệnh nhân không cần ký vẫn nói được với bác sĩ.
// Xem lại (DCV-109): avatar phát lại câu bệnh nhân vừa ký; câu của bác sĩ luôn được ưu tiên. Gõ chữ: gõ, gửi và đọc to.
// Tiếng (23-12, chủ dự án): máy tính bảng đọc to những gì bệnh nhân gửi bác sĩ (câu ký, câu gõ, câu nhanh, phản hồi)
// bằng giọng trên Jetson (/v1/voice/offline); lỗi thì giọng trình duyệt chạy trên máy; không gửi nội dung ra Internet.
(function () {
"use strict";
if (!document.body || !document.body.classList.contains("role-patient")) return;
var sign = window.DeafConnectSign, C = window.DcvConsult;
if (!sign || !C) return;
function $(id) { return document.getElementById(id); }
var makePlayer = window.__dcvSignPlayerFactory || function (canvas, handlers) {
  return import("/web/signs.js").then(function (m) { return m.createSignPlayer(canvas, handlers); });
};

// DCV-107: phiên trình báo công an dùng lại màn này; lĩnh vực do máy cán bộ chọn lúc mở phiên. T() đổi cách gọi.
var area = "health", applyArea = C.areaSwitcher(document);
function T(text) { return C.areaText(area, text); }
function setArea(next) {
  area = next === "police" ? "police" : "health";
  applyArea(area);
  $("open-symptoms").hidden = area === "police";
  $("open-report").hidden = area !== "police";
}
var askedArea = /[?&]area=police(&|$)/.test(location.search || "") ? "police" : "health";

// Máy tính bảng mở thẳng địa chỉ /patient/ thì vào Trang chủ theo lĩnh vực trước (chủ dự án 29-12). Đi từ Trang chủ sang
// (areas.js đã ghi dcv_home) hoặc đang ở trong phiên thì ở lại màn này.
function openedDirectly(room) {
  try { return !room && !sessionStorage.getItem("dcv_home") && !/[?&]fps=1/.test(location.search); } catch (e) { return false; }
}

var inRoom = false, current = null, review = null;
var player = null, loading = null;
// job: lượt avatar đang nạp hoặc đang ký {owner: "doctor" | "self", seq, count}; playing = job khi avatar thật sự đang ký.
// replayWanted: seq câu người ký muốn xem lại, chờ avatar ký xong câu của bác sĩ.
var job = null, playing = null, replayWanted = null, typing = false;
var activity = { signing: false, cameraOk: true, paused: false }, sentStatus = "", statusTimer = null;

var client = C.createClient({
  role: "patient", storage: sessionStorage,
  fetch: function (url, opts) { return fetch(url, opts); },
  onEvents: handleEvents, onState: handleState
});
if (openedDirectly(client.hasRoom())) { location.replace("/?camera=browser"); return; }

// ---------- màn chờ / vào phiên ----------
function showWaiting(note, askCode) {
  $("patient-waiting").hidden = false;
  $("sign-page").hidden = true;
  $("patient-waiting-note").textContent = T(note || "");
  $("pair-form").hidden = !askCode;
  if (!inRoom) setArea(askedArea);
  $("patient-waiting-title").textContent = T(askCode ? "Nhập mã của bác sĩ" : "Chờ bác sĩ mở phiên khám");
  $("patient-waiting-hint").textContent = T(askCode ? "Bác sĩ đã mở phiên. Nhập mã 4 số đang hiện trên màn hình bác sĩ."
    : "Khi bác sĩ mở phiên, nhập mã 4 số hiện trên màn hình bác sĩ.");
  if (askCode && $("pair-input").focus) $("pair-input").focus();
}
function enterRoom() {
  inRoom = true;
  setArea(client.area());
  $("pair-input").value = "";
  $("pair-form").hidden = true;
  $("patient-waiting").hidden = true;
  $("patient-panel").hidden = false;
  $("patient-avatar-box").hidden = false;
  if (!current) { $("avatar-note").textContent = T("Avatar sẽ ký câu của bác sĩ ở đây."); $("doctor-text").textContent = T("Chờ bác sĩ…"); }
  sign.start();
  sentStatus = "";
  reportStatus();
}
function leaveRoom() {
  inRoom = false;
  stopSpeech();
  stopAvatar(false);
  sign.stop();
  current = null; review = null; replayWanted = null;
  closeType(true);
  $("doctor-text").textContent = "Chờ bác sĩ…";
  $("doctor-text").className = "doctor-text empty";
  $("doctor-signs").innerHTML = "";
  $("avatar-note").textContent = "Avatar sẽ ký câu của bác sĩ ở đây.";
  $("ack-row").hidden = true;
  $("doctor-offline").hidden = true;
  $("quick-sheet").hidden = true;
  $("patient-toast").hidden = true;
  renderReview();
  showWaiting("");
}
function handleState(state) {
  if (state === "open") { if (!inRoom) enterRoom(); $("doctor-offline").hidden = true; return; }
  if (state === "closed") { leaveRoom(); client.claim(); return; }
  if (inRoom) {
    if (state === "offline") {
      $("doctor-offline").textContent = "Mất kết nối tới máy chủ… Đang kết nối lại.";
      $("doctor-offline").hidden = false;
    }
    return;
  }
  if (state === "code") { showWaiting("", true); return; }
  if (state === "code_wrong") { $("pair-input").value = ""; showWaiting("Mã chưa đúng. Xem lại mã trên màn hình bác sĩ rồi nhập lại.", true); return; }
  if (state === "code_locked") {
    $("pair-input").value = "";
    showWaiting("Nhập sai nhiều lần. Chờ 30 giây; bác sĩ sẽ thấy mã mới.", true);
    return;
  }
  showWaiting(state === "taken" ? "Một máy tính bảng khác đang ở trong phiên khám. Bác sĩ có thể cho máy này vào."
    : state === "offline" ? "Đang kết nối tới máy chủ…" : "");
}

// ---------- sự kiện từ server ----------
function handleEvents(events, info) {
  var peers = info.peers || {};
  if (inRoom && peers.doctor === false) {
    $("doctor-offline").textContent = T("Bác sĩ đang mất kết nối… Bạn vẫn ký được, câu sẽ gửi khi có lại kết nối.");
    $("doctor-offline").hidden = false;
  } else if (inRoom && peers.doctor) {
    $("doctor-offline").hidden = true;
  }
  var latest = null, acks = {};
  events.forEach(function (event) {
    if (event.kind === "message" && event.from === "doctor") latest = event;
    else if (event.kind === "ack" && event.from === "patient" && event.value !== "replay") acks[event.message] = event.value;
    else if (event.kind === "sign" && event.from === "patient") review = { seq: event.seq, text: event.text, signs: (event.replay || {}).signs || [] };
    else if (event.kind === "sign_status" && review && event.sign === review.seq) review = null;
  });
  if (latest) showMessage(latest, latest.seq > info.handled && C.replayable(latest));
  if (current && acks[current.seq]) markAck(acks[current.seq]);   // tải lại trang: giữ dấu phản hồi đã chọn
  renderReview();
}

function showMessage(event, autoplay) {
  stopAvatar(true);
  if (typing) {   // lời bác sĩ được ưu tiên: cất ô gõ (giữ chữ đang gõ) để người ký thấy avatar
    closeType(false);
    toast(T("Bác sĩ vừa nói. Chữ bạn đang gõ vẫn còn, bấm Gõ chữ để viết tiếp."));
  }
  var view = C.messageView(event);
  current = { seq: event.seq, view: view };
  $("doctor-text").textContent = view.text;
  $("doctor-text").className = "doctor-text";
  var list = $("doctor-signs");
  list.innerHTML = "";
  view.meanings.forEach(function (meaning) {
    var item = document.createElement("li");
    item.textContent = meaning;
    list.appendChild(item);
  });
  $("ack-row").hidden = false;
  Array.prototype.forEach.call(document.querySelectorAll(".ack-row button"), function (b) { b.classList.remove("chosen"); });
  markAck(null);
  $("avatar-replay").hidden = !view.avatar;
  $("avatar-note").textContent = !view.avatar ? "Câu này chỉ có chữ, hãy đọc câu phía dưới."
    : !autoplay ? "Bấm Ký lại để xem avatar ký." : "";
  if (view.avatar && autoplay) playAvatar(); else wantReplay(null);
}

// ---------- avatar ----------
function loadPlayer() {
  if (!loading) {
    loading = Promise.resolve(makePlayer($("patient-avatar"), { onSign: onSign, onEnd: avatarEnded }))
      .then(function (p) { player = p; return p; }, function (error) { loading = null; throw error; });
  }
  return loading;
}
function playCodes(owner, seq, codes) {
  var mine = job = { owner: owner, seq: seq, count: 0 };
  $("avatar-note").textContent = "";
  loadPlayer().then(function (p) {
    if (job !== mine || !inRoom) return;   // trong lúc nạp đã có câu khác hoặc đã rời phiên
    codes = codes.filter(function (code) { return !p.has || p.has(code); });
    if (!codes.length) { avatarFailed(mine); return; }
    mine.count = codes.length;
    playing = mine;
    showOwner();
    updateCamera();
    p.play(codes);
    if (owner === "doctor") send("avatar", { message: seq, state: "playing", index: 0, count: codes.length });
    reportStatus();
  }, function () { if (job === mine) avatarFailed(mine); });
}
function playAvatar() {
  if (current && current.view.avatar) playCodes("doctor", current.seq, current.view.codes);
}
function avatarFailed(failed) {
  job = null;
  wantReplay(null);
  if (failed.owner === "self") { $("avatar-note").textContent = "Máy này chưa phát lại được câu này."; return; }
  $("avatar-note").textContent = "Máy này chưa hiện được avatar. Hãy đọc câu chữ phía trên.";
  send("avatar", { message: failed.seq, state: "failed", index: 0, count: 0 });
}
// Nhãn góc trên bên trái theo nguồn avatar đang ký thật; avatar nghỉ thì không có nhãn.
function showOwner() {
  $("avatar-owner-doctor").hidden = !playing || playing.owner !== "doctor";
  $("avatar-owner-self").hidden = !playing || playing.owner !== "self";
}
function signItems(owner) { return $(owner === "self" ? "sign-review-signs" : "doctor-signs").children; }
function onSign(index) {
  if (!playing) return;
  Array.prototype.forEach.call(signItems(playing.owner), function (item, i) { item.className = i === index ? "now" : ""; });
  if (playing.owner === "doctor" && index >= 0) send("avatar", { message: playing.seq, state: "playing", index: index, count: playing.count });
}
// Dừng avatar (hết câu, bệnh nhân chạm khung camera, câu mới tới). report: báo bác sĩ "done" nếu đang ký câu của bác sĩ.
function stopAvatar(report) {
  job = null;   // lượt còn đang nạp cũng bị hủy
  if (!playing) return;
  var done = playing;
  playing = null;
  if (player && player.playing !== false && player.pause) player.pause();
  Array.prototype.forEach.call(signItems(done.owner), function (item) { item.className = ""; });
  showOwner();
  if (report && done.owner === "doctor") send("avatar", { message: done.seq, state: "done", index: done.count, count: done.count });
  updateCamera();
  reportStatus();
}
function avatarEnded() {
  stopAvatar(true);
  if (review && replayWanted === review.seq) replaySign();
}
// Camera nghỉ khi avatar ký hoặc khi đang gõ chữ (tay gõ phím không bị nhận thành ký hiệu).
function updateCamera() { if (playing || typing) sign.pause(); else sign.resume(); }

// ---------- xem lại câu vừa ký (DCV-109) ----------
function wantReplay(seq) {
  replayWanted = seq;
  $("sign-review-note").hidden = seq === null;
  $("sign-review-note").textContent = seq === null ? "" : T("Avatar đang ký câu của bác sĩ. Ký xong sẽ phát lại câu của bạn.");
}
function replaySign() {
  if (!review || !(review.signs || []).length) return;
  if (job && job.owner === "doctor") { wantReplay(review.seq); return; }   // câu của bác sĩ được ưu tiên
  stopAvatar(false);
  wantReplay(null);
  playCodes("self", review.seq, review.signs.map(function (s) { return s.code; }));
}
$("sign-replay").addEventListener("click", replaySign);

// ---------- phát tiếng trên máy tính bảng ----------
// Phiên kết thúc / rời trang: stopSpeech() tăng speechEpoch, hủy tải giọng, dừng tiếng đang phát và bỏ hàng chờ, để câu
// của bệnh nhân này không phát cho người dùng máy tiếp theo (rà soát bảo mật 23-12).
var speechQueue = Promise.resolve(), speechEpoch = 0, speechAudio = null, speechAbort = null;
var ACK_SAY = { understood: "Bệnh nhân đã hiểu.", not_understood: "Bệnh nhân chưa hiểu.", replay: "Bệnh nhân xin ký lại." };
function localVoice(text, pace) {
  var synth = window.speechSynthesis;
  if (!synth || !window.SpeechSynthesisUtterance) return false;
  var voice = synth.getVoices().filter(function (v) { return /^vi/i.test(v.lang) && v.localService === true; })[0];
  if (!voice) return false;
  var u = new window.SpeechSynthesisUtterance(text);
  u.lang = "vi-VN";
  u.voice = voice;
  if (pace === "slow") u.rate = 0.8;
  synth.speak(u);
  return true;
}
// Tự phát tiếng, không bắt ai chạm (chủ dự án 28-12): lần chạm "Vào phiên khám" mở một AudioContext; trình duyệt (kể cả
// Chrome Android, Safari) cho AudioContext đã mở trong lúc chạm phát tiếp mọi câu về sau mà không cần chạm thêm.
// Thẻ <audio> chỉ là đường dự phòng. Trang tự tải lại thì AudioContext chưa mở được: bất kỳ lần chạm nào trên màn hình
// (ký xong, Đúng/Xem lại/Bỏ, Câu nhanh) cũng mở lại, và câu chưa phát được sẽ tự phát ngay, không cần nút riêng.
var audioCtx = null, mutedSpeech = null;
function unlockAudio() {
  var AC = window.AudioContext || window.webkitAudioContext;
  try {
    if (AC) {
      if (!audioCtx) audioCtx = new AC();
      if (audioCtx.state === "suspended" && audioCtx.resume) audioCtx.resume();
      var src = audioCtx.createBufferSource();
      src.buffer = audioCtx.createBuffer(1, 1, 22050);
      src.connect(audioCtx.destination); src.start(0);
    }
  } catch (e) { audioCtx = null; }
  if (mutedSpeech) { var again = mutedSpeech; mutedSpeech = null; speak(again.text, again.pace); }
}
["pointerdown", "touchstart", "keydown"].forEach(function (name) {
  document.addEventListener(name, function () {
    if (mutedSpeech || !audioCtx || audioCtx.state !== "running") unlockAudio();
  }, true);
});
function decodeWav(buffer) {
  return new Promise(function (resolve, reject) {
    var p = audioCtx.decodeAudioData(buffer, resolve, reject);   // Safari cũ chỉ có dạng callback
    if (p && p.then) p.then(resolve, reject);
  });
}
// epoch: speechEpoch lúc bắt đầu. Giải mã mất thời gian; nếu phiên kết thúc trong lúc đó (stopSpeech tăng speechEpoch)
// thì không phát, để câu của bệnh nhân này không phát cho người dùng máy tiếp theo (rà soát bảo mật 29-12).
function playContext(blob, epoch) {
  return blob.arrayBuffer().then(decodeWav).then(function (buffer) {
    if (epoch !== speechEpoch) return true;
    return new Promise(function (resolve) {
      var src = audioCtx.createBufferSource(), done = false;
      function finish(ok) { if (done) return; done = true; if (speechAudio && speechAudio.src === src) speechAudio = null; resolve(ok === true); }
      src.buffer = buffer; src.connect(audioCtx.destination);
      src.onended = function () { finish(true); };
      speechAudio = { src: src, audio: { pause: function () { try { src.stop(); } catch (e) { /* bỏ qua */ } } }, finish: finish };
      src.start(0);
      setTimeout(function () { finish(true); }, buffer.duration * 1000 + 2000);
    });
  });
}
function playBlob(blob) {
  var epoch = speechEpoch;
  if (audioCtx && audioCtx.state === "running" && blob && blob.arrayBuffer) {
    return playContext(blob, epoch).catch(function () { return epoch === speechEpoch ? playElement(blob) : true; });
  }
  return playElement(blob);
}
function playElement(blob) {
  return new Promise(function (resolve) {
    var url = URL.createObjectURL(blob), audio = new Audio(url), done = false;
    function finish(ok) {
      if (done) return;
      done = true;
      URL.revokeObjectURL(url);
      if (speechAudio && speechAudio.audio === audio) speechAudio = null;
      resolve(ok === true);
    }
    speechAudio = { audio: audio, finish: finish };
    audio.onended = function () { finish(true); }; audio.onerror = function () { finish(false); };
    setTimeout(finish, 30000);
    Promise.resolve(audio.play()).catch(function () { finish(false); });
  });
}
// pace "slow": câu nhanh của bệnh nhân đọc chậm hơn để bác sĩ nghe kịp (server đổi length_scale của giọng Piper).
function speak(text, pace) {
  if (!text || !inRoom) return;
  var epoch = speechEpoch;
  speechQueue = speechQueue.then(function () {
    if (epoch !== speechEpoch) return null;
    speechAbort = typeof AbortController === "function" ? new AbortController() : null;
    return fetch("/v1/voice/offline", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
                                        body: JSON.stringify(pace === "slow" ? { text: String(text).slice(0, 800), pace: "slow" } : { text: String(text).slice(0, 800) }),
                                        signal: speechAbort ? speechAbort.signal : undefined })
      .then(function (res) { if (!res.ok) throw new Error("voice_" + res.status); return res.blob(); })
      .then(function (blob) { return epoch === speechEpoch ? playBlob(blob) : true; })
      .catch(function (e) {   // giọng bận (429) hoặc chưa sẵn sàng (503) lúc nhận dạng đang chạy: chờ 1,5 giây rồi thử lại một lần
        if (!/voice_(429|503)/.test(String(e && e.message)) || epoch !== speechEpoch) throw e;
        return new Promise(function (r) { setTimeout(r, 1500); }).then(function () {
          if (epoch !== speechEpoch) return true;
          return fetch("/v1/voice/offline", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
                                              body: JSON.stringify(pace === "slow" ? { text: String(text).slice(0, 800), pace: "slow" } : { text: String(text).slice(0, 800) }) })
            .then(function (res) { if (!res.ok) throw new Error("voice_" + res.status); return res.blob(); })
            .then(function (blob) { return epoch === speechEpoch ? playBlob(blob) : true; });
        });
      })
      .then(function (played) { if (played === false && epoch === speechEpoch) throw new Error("play_blocked"); })
      .catch(function () {   // bị chặn và máy không có giọng Việt: giữ câu, lần chạm kế tiếp trên màn hình tự phát
        if (epoch === speechEpoch && !localVoice(text, pace)) mutedSpeech = { text: text, pace: pace };
      });
  });
}
function stopSpeech() {
  speechEpoch++;
  mutedSpeech = null;   // câu của bệnh nhân này không được để lại cho người dùng máy tiếp theo
  if (speechAbort) { try { speechAbort.abort(); } catch (e) { /* bỏ qua */ } speechAbort = null; }
  if (speechAudio) {
    var current = speechAudio;
    speechAudio = null;
    try { current.audio.pause(); } catch (e) { /* bỏ qua */ }
    current.finish();
  }
  try { if (window.speechSynthesis) window.speechSynthesis.cancel(); } catch (e) { /* bỏ qua */ }
  speechQueue = Promise.resolve();
}
window.addEventListener("pagehide", stopSpeech);

// ---------- câu bệnh nhân ký ----------
sign.onSentence(function (said) {
  if (!inRoom) return;
  var text = String(said.text || "").slice(0, 500).trim();
  if (!text) return;
  var words = (said.words || []).slice(0, 16).map(function (w) { return String(w).slice(0, 40); })
    .filter(function (w) { return w; });
  speak(text);
  send("sign", { ref: String(said.id).slice(0, 64), text: text, words: words }).then(function (seq) {
    if (typeof seq !== "number" || (review && review.seq >= seq)) return;   // sự kiện từ server (có ký hiệu) đã tới trước
    review = { seq: seq, text: text }; renderReview();
  });
});
function renderReview() {
  var seq = review ? review.seq : null, signs = (review && review.signs) || [], list = $("sign-review-signs");
  if (job && job.owner === "self" && job.seq !== seq) stopAvatar(false);   // câu đang xem lại không còn trên màn hình
  if (replayWanted !== null && replayWanted !== seq) wantReplay(null);
  $("sign-review").hidden = !review;
  $("sign-review-text").textContent = review ? review.text : "";
  $("sign-replay").disabled = !signs.length;
  var shown = seq + "/" + signs.length;
  if (list.dataset.shown === shown) return;   // giữ dấu ký hiệu đang phát
  list.dataset.shown = shown;
  list.innerHTML = "";
  signs.forEach(function (s) {
    var item = document.createElement("li");
    item.textContent = s.meaning;
    list.appendChild(item);
  });
}
function finishReview(value) {
  if (!review) return;
  var seq = review.seq;
  review = null; renderReview();
  send("sign_status", { sign: seq, value: value });
}
$("sign-confirm").addEventListener("click", function () { finishReview("confirmed"); });
$("sign-discard").addEventListener("click", function () { finishReview("discarded"); });

// ---------- phản hồi cho bác sĩ ----------
var ACK_BUTTON = { understood: "ack-understood", not_understood: "ack-not-understood" };
function markAck(value) {
  for (var key in ACK_BUTTON) $(ACK_BUTTON[key]).classList.toggle("chosen", key === value);
}
function ack(value, button) {
  if (!current) return;
  Array.prototype.forEach.call(document.querySelectorAll(".ack-row button"), function (b) { b.classList.remove("chosen"); });
  if (button && button.classList) button.classList.add("chosen");
  speak(T(ACK_SAY[value]));
  send("ack", { message: current.seq, value: value });
}
$("ack-understood").addEventListener("click", function () { ack("understood", this); });
$("ack-not-understood").addEventListener("click", function () { ack("not_understood", this); });
$("avatar-replay").addEventListener("click", function () { ack("replay", this); wantReplay(null); stopAvatar(false); playAvatar(); });

// Chạm khung camera khi avatar đang ký: dừng avatar, ký tiếp.
var cameraBox = document.querySelector(".camera");
if (cameraBox) cameraBox.addEventListener("click", function () { if (playing) { wantReplay(null); stopAvatar(true); } });

sign.onActivity(function (info) { activity = info; reportStatus(); });
// Trạng thái gửi bác sĩ: chỉ khi đổi, tối đa một lần mỗi giây.
function statusNow() {
  return { activity: playing ? "watching" : activity.signing ? "signing" : "idle",
           camera: !activity.cameraOk ? "error" : activity.paused ? "paused" : "on" };
}
function reportStatus() {
  if (!inRoom || statusTimer) return;
  var next = statusNow(), key = next.activity + "/" + next.camera;
  if (key === sentStatus) return;
  sentStatus = key;
  send("status", next);
  statusTimer = setTimeout(function () { statusTimer = null; reportStatus(); }, 1000);
}

function send(kind, payload) {
  return client.send(kind, payload).catch(function () { return null; });
}

// ---------- vùng ảnh gửi đi ----------
// Chỉ khung 3:4 dọc ở giữa được gửi đi nhận diện (capture() của app.js). Trước 27-12 màn hình hiện cả khung ngang
// thu nhỏ rồi làm mờ hai bên, nên vùng nhận diện chỉ còn một ô nhỏ. Nay video và khung xương chiếm ô 3:4 lớn nhất
// vừa khung camera, video phủ kín (object-fit: cover, cắt giữa) => thấy đúng và đủ vùng được nhận diện.
function updateCropGuide() {
  var video = sign.video, skel = $("skeleton"), canvas = $("canvas");
  var box = video && video.parentNode;
  $("crop-guide").hidden = true;
  if (!video || !box || !canvas) return;
  var bw = box.clientWidth, bh = box.clientHeight, ratio = canvas.width / canvas.height;
  if (!bw || !bh) return;
  var w = bw, h = bw / ratio;
  if (h > bh) { h = bh; w = bh * ratio; }
  [video, skel].forEach(function (el) {
    if (!el) return;
    el.style.inset = "auto";
    el.style.left = Math.round((bw - w) / 2) + "px"; el.style.top = Math.round((bh - h) / 2) + "px";
    el.style.width = Math.round(w) + "px"; el.style.height = Math.round(h) + "px";
  });
}
setInterval(updateCropGuide, 1000);
if (typeof ResizeObserver !== "undefined" && sign.video && sign.video.parentNode) {
  new ResizeObserver(updateCropGuide).observe(sign.video.parentNode);
}
if (sign.video) sign.video.addEventListener("loadedmetadata", updateCropGuide);
updateCropGuide();

// ---------- câu nhanh ----------
// Câu mẫu giao tiếp chung, chưa được chuyên gia y tế / người Điếc duyệt (ghi trong README).
var QUICK = [
  ["Trả lời", [["Có.", "check"], ["Không.", "x"], ["Tôi không chắc.", "circle-question-mark"]]],
  ["Giao tiếp", [["Tôi chưa hiểu, vui lòng viết lại.", "pencil"], ["Vui lòng nói chậm hơn.", "turtle"], ["Vui lòng chờ tôi một chút.", "hourglass"],
                 ["Tôi cần phiên dịch viên ngôn ngữ ký hiệu.", "hand"]]],
  ["Nhu cầu", [["Tôi đang bị đau.", "frown"], ["Tôi cần đi vệ sinh.", "toilet"], ["Tôi muốn uống nước.", "glass-water"], ["Tôi muốn người nhà vào cùng.", "users"],
               ["Tôi bị dị ứng thuốc.", "pill"]]],
  ["Kết thúc", [["Tôi đã hiểu, cảm ơn bác sĩ.", "thumbs-up"]]]
];
var QUICK_POLICE = [
  ["Trả lời", [["Có.", "check"], ["Không.", "x"], ["Tôi không nhớ.", "circle-question-mark"]]],
  ["Giao tiếp", [["Tôi là người Điếc.", "ear-off"], ["Tôi không nói được.", "mic-off"], ["Tôi chưa hiểu, vui lòng viết lại.", "pencil"], ["Vui lòng chờ tôi một chút.", "hourglass"],
                 ["Tôi cần phiên dịch viên ngôn ngữ ký hiệu.", "hand"]]],
  ["Trình báo", [["Tôi bị mất đồ.", "package-search"], ["Tôi không thấy người lấy.", "eye-off"], ["Tôi có thấy người lấy.", "eye"], ["Xin gọi người nhà giúp tôi.", "phone"]]],
  ["Kết thúc", [["Tôi đã hiểu, cảm ơn cán bộ.", "thumbs-up"]]]
];
var toastTimer = null;
function toast(text) {
  $("patient-toast").textContent = text;
  $("patient-toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function () { $("patient-toast").hidden = true; }, 5500);
}
function renderQuick() {
  var list = $("quick-list");
  list.innerHTML = "";
  (area === "police" ? QUICK_POLICE : QUICK).forEach(function (group) {
    var head = document.createElement("h3");
    head.className = "quick-group";
    head.textContent = group[0];
    list.appendChild(head);
    group[1].forEach(function (item) {
      var text = item[0];
      var button = document.createElement("button");
      button.type = "button";
      button.className = "quick-phrase";
      button.dataset.ic = item[1];
      button.textContent = text;
      button.addEventListener("click", function () { sendQuick(text); });
      list.appendChild(button);
    });
  });
}
function sendQuick(text) {
  $("quick-sheet").hidden = true;
  speak(text, "slow");
  send("phrase", { text: text }).then(function (seq) {
    toast(typeof seq === "number" ? T("Đã gửi cho bác sĩ: ") + text : "Chưa gửi được. Kiểm tra kết nối rồi chọn lại.");
  });
}
$("open-quick").addEventListener("click", function () { renderQuick(); $("quick-sheet").hidden = false; });
$("quick-close").addEventListener("click", function () { $("quick-sheet").hidden = true; });

// ---------- gõ chữ (DCV-109) ----------
// Gõ xong bấm một nút: gửi cho bác sĩ và máy tính bảng đọc to. Câu gõ giữ nguyên chữ, không qua Gemini.
var typeSending = false;
function typeNote(text) { $("type-note").textContent = text; $("type-note").hidden = !text; }
function typeReady() { $("type-send").disabled = typeSending || !$("type-text").value.trim(); }
function closeType(clear) {
  typing = false;
  if (clear) { $("type-text").value = ""; typeSending = false; }
  if ($("type-text").blur) $("type-text").blur();
  $("type-sheet").hidden = true;
  if (inRoom) updateCamera();
}
$("open-type").addEventListener("click", function () {
  if (job && job.owner === "self") stopAvatar(false);
  typing = true;
  typeNote(""); typeReady();
  $("type-sheet").hidden = false;
  updateCamera();
  $("type-text").focus();
});
$("type-text").addEventListener("input", typeReady);
$("type-close").addEventListener("click", function () { closeType(false); });
$("type-form").addEventListener("submit", function (event) {
  event.preventDefault();
  var text = $("type-text").value.trim().slice(0, 500), epoch = speechEpoch;
  if (!text || typeSending || !inRoom) return;
  typeSending = true; typeReady(); typeNote("Đang gửi…");
  send("phrase", { text: text, source: "typed" }).then(function (seq) {
    if (epoch !== speechEpoch) return;   // phiên đã kết thúc: không đọc, không báo cho người dùng máy tiếp theo
    typeSending = false; typeReady();
    if (typeof seq !== "number") {
      typeNote("Chưa gửi được. Kiểm tra kết nối rồi bấm gửi lại.");
      if (!typing) toast("Câu vừa gõ chưa gửi được. Bấm Gõ chữ để gửi lại.");
      return;
    }
    speak(text);
    toast(T("Đã gửi cho bác sĩ: ") + text);
    // Bác sĩ nói xen vào lúc đang gửi thì ô gõ đã cất; người ký đã gõ câu khác thì giữ câu đó.
    if ($("type-text").value.trim().slice(0, 500) === text) $("type-text").value = "";
    if (typing) closeType(false);
  });
});

$("open-symptoms").addEventListener("click", function () {
  try { sessionStorage.setItem("dcv_role", "patient"); } catch (e) { /* bỏ qua */ }
  send("status", { activity: "symptoms", camera: "off" }).then(function () { location.href = "/web/symptom.html"; });
});

$("open-report").addEventListener("click", function () {
  try { sessionStorage.setItem("dcv_role", "patient"); } catch (e) { /* bỏ qua */ }
  send("status", { activity: "report", camera: "off" }).then(function () { location.href = "/web/report.html"; });
});

$("pair-form").addEventListener("submit", function (event) {
  event.preventDefault();
  var code = String($("pair-input").value || "").replace(/\D/g, "");
  if (code.length !== 4) { $("patient-waiting-note").textContent = "Mã gồm 4 chữ số."; return; }
  $("patient-waiting-note").textContent = "Đang kiểm tra mã…";
  unlockAudio();   // lần chạm này mở khóa âm thanh cho các câu đọc tự động về sau
  client.claim(code);
});

try { $("patient-home").href = sessionStorage.getItem("dcv_home") || "/?camera=browser"; } catch (e) { /* giữ mặc định */ }
$("quick-sheet").hidden = true;
$("type-sheet").hidden = true;
showOwner();
$("patient-toast").hidden = true;
showWaiting("");
client.claim();
})();
