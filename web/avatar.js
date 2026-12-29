// Màn Chữ -> Ký hiệu và lối vào Mô tả triệu chứng. Chỉ bật khi server chạy với --extras (/web/features.json).
// Câu không ký trọn được thì không ký: hiện câu chữ lớn, tô từ chưa có ký hiệu và nói lý do.
(function () {
"use strict";
function $(id) { return document.getElementById(id); }
var pages = window.DeafConnectPages;
if (!pages) return;
var SAMPLES = ["Xin chào", "Tôi giúp đỡ bạn", "Tôi không hiểu", "Bạn cần nghỉ ngơi", "Tôi gọi điện cho bác sĩ",
  "Bạn bị sốt và ho", "Nguy hiểm, bạn cần cấp cứu"];
// Bản Demo (features.edition = "demo"): dữ liệu cắt bớt; avatar chỉ có 5 ký hiệu Tôi, Cấp cứu, Bác sĩ, Đau bụng, Tiêu chảy.
var DEMO_SAMPLES = ["Tôi bị đau bụng", "Tôi bị tiêu chảy", "Tôi cần bác sĩ", "Cấp cứu",
  "Tôi đau bụng và tiêu chảy", "Cấp cứu, tôi cần bác sĩ", "Tôi bị đau bụng, cần bác sĩ"];
var player = null, loading = null, turn = 0, backTo = "home", open = false, slow = false;
var talking = false, muted = false;   // nhân vật đang ở Trò chuyện nhanh; người dùng đã đóng nên không tự mở lại
var MAX_TEXT = 300, visit = 0, micBusy = false, micOn = false, micNote = "";

function loadPlayer() {
  if (loading) return loading;
  note("Đang tải nhân vật 3D…");
  loading = import("/web/signs.js").then(function (module) {
    return module.createSignPlayer($("avatar-canvas"), { onSign: highlight, onEnd: controls,
      onView: function (turned) { $("avatar-view").hidden = !turned; } });
  }).then(function (created) {
    player = created;
    player.setSpeed(slow ? 0.5 : 1);
    note("");
    return player;
  }, function (error) {
    loading = null;   // lần bấm sau thử tải lại
    note("Máy này chưa hiện được nhân vật 3D. Câu chữ vẫn xem được; bấm Ký để thử lại.");
    throw error;
  });
  return loading;
}
function note(text) { $("avatar-loading").textContent = text; $("avatar-loading").hidden = !text; }
function highlight(index) {
  Array.prototype.forEach.call($("avatar-signs").children, function (item, i) {
    if (i === index) item.setAttribute("aria-current", "true"); else item.removeAttribute("aria-current");
  });
}
function controls() {
  var button = $("avatar-play"), has = !!(player && player.duration);
  button.disabled = !has;
  button.dataset.ic = !has || player.playing ? "pause" : player.ended ? "rotate-ccw" : "play";
  button.textContent = !has || player.playing ? "Tạm dừng" : player.ended ? "Ký lại" : "Ký tiếp";
}
function clear() {
  turn += 1;
  $("avatar-sentence").textContent = ""; $("avatar-signs").textContent = "";
  $("avatar-problem").hidden = true;
  $("avatar-to-chat").hidden = true;
  if (player) player.reset();
  controls();
}
// Tô từ chưa ký được ngay trong câu, để người nhập biết cần đổi chữ nào.
function showSentence(text, word) {
  var host = $("avatar-sentence"), at = -1;
  host.textContent = "";
  text = text.normalize("NFC");
  if (word) {
    var lower = text.toLocaleLowerCase("vi"), letter = /[\p{L}\p{N}]/u;
    for (at = lower.indexOf(word); at >= 0; at = lower.indexOf(word, at + 1)) {
      if (!letter.test(word) || (!letter.test(lower[at - 1] || " ") && !letter.test(lower[at + word.length] || " "))) break;
    }
  }
  if (at < 0) { host.textContent = text; return; }
  var mark = document.createElement("mark");
  mark.textContent = text.slice(at, at + word.length);
  host.append(text.slice(0, at), mark, text.slice(at + word.length));
}
function problem(text) { $("avatar-problem").textContent = text; $("avatar-problem").hidden = false; }

// ---- Mic: lời nói chỉ vào ô nhập; người nói kiểm tra, sửa rồi tự bấm Ký ----
function micMessage(text) { $("avatar-mic-status").textContent = text; $("avatar-mic-status").hidden = !text; }
function showMic(state) {
  var ended = micBusy && !state.listening && !state.stopping;
  micOn = state.listening; micBusy = state.listening || state.stopping;
  $("avatar-mic").setAttribute("aria-pressed", String(micOn));
  $("avatar-mic").disabled = state.stopping;
  $("avatar-mic-label").textContent = micOn ? "Dừng" : state.stopping ? "Đang chốt" : "Mic";
  $("avatar-sign").disabled = micBusy;
  Array.prototype.forEach.call($("avatar-samples").children, function (button) { button.disabled = micBusy; });
  if (micOn && state.partial && state.partial !== "…") micMessage("Đang nghe: " + state.partial);
  // Lỗi hoặc báo quá dài thì giữ nguyên; còn lại nhắc kiểm tra.
  else if (ended && !micNote) micMessage($("avatar-text").value.trim() ? "Hãy kiểm tra, sửa chữ nếu cần rồi bấm Ký." : "");
}
function micTarget() {
  var mine = visit;   // kết quả của lần mở màn trước thì bỏ
  micNote = "";
  return {
    text: function (text) {
      if (mine !== visit || !open) return;
      var box = $("avatar-text"), joined = (box.value.trim() + " " + text.trim()).trim();
      if (joined.length > MAX_TEXT) { micNote = "Câu quá " + MAX_TEXT + " ký tự nên chưa thêm phần vừa nói. Hãy xóa bớt chữ."; micMessage(micNote); return; }
      box.value = joined; micNote = "";
      box.scrollTop = box.scrollHeight;
    },
    status: function (message) {
      if (mine !== visit || !open || message.indexOf("Mic đã dừng") === 0) return;
      if (message.indexOf("Đang") !== 0) micNote = message;
      else if (micNote) return;
      micMessage(message);
    },
    state: function (state) { showMic(mine === visit && open ? state : { listening: false, stopping: state.listening || state.stopping }); }
  };
}

async function gloss(text, words) {
  var response = await fetch("/v1/signs/gloss", { method: "POST", body: JSON.stringify(words ? { text: text, words: words } : { text: text }),
    headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" } });
  if (!response.ok) throw new Error("http_" + response.status);
  return response.json();
}
function listSigns(signs) {
  signs.forEach(function (item) {
    var row = document.createElement("li"); row.textContent = item.meaning; $("avatar-signs").appendChild(row);
  });
}

// ---- Nhân vật 3D ngay trong Trò chuyện nhanh: cùng một khung hình, chuyển chỗ giữa hai màn ----
function place(inTalk) {
  var stage = $("avatar-stage"), result = $("avatar-result"), buttons = $("avatar-controls"), slot = $("talk-avatar");
  if (inTalk) slot.append(stage, buttons, result);
  else { $("avatar-body").insertBefore(stage, $("avatar-panel")); $("avatar-panel").insertBefore(result, $("avatar-to-chat")); $("avatar-panel").insertBefore(buttons, $("avatar-to-chat")); }
  slot.hidden = !inTalk;
  talking = inTalk;
}
function closeTalk(forget) {
  if (forget) muted = false;
  if (!talking) return;
  turn += 1; open = false;
  clear(); if (player) player.resetView();
  place(false);
}
// auto: lời người đối diện vừa tới. Câu không ký được thì không tự mở khung, người Điếc đọc chữ.
async function talk(text, words, auto) {
  if (auto && muted) return;
  if (!auto) muted = false;
  var mine = turn += 1, result = null;
  try { result = text.length > MAX_TEXT ? { status: "long", reason: "Câu dài quá " + MAX_TEXT + " ký tự." } : await gloss(text, words); }
  catch (error) { result = { status: "error", reason: "Chưa kết nối được máy chủ." }; }
  if (mine !== turn || $("conversation-page").hidden) return;
  if (result.status !== "ok" && auto && !talking) return;
  if (!talking) { place(true); pages.toEnd(); }
  open = true;
  clear(); mine = turn;
  if (result.status !== "ok") { loadPlayer().catch(function () {}); problem(result.reason + " Câu này chỉ có chữ."); return; }
  if (words && result.reason) problem(result.reason);
  listSigns(result.signs);
  try { await loadPlayer(); } catch (error) { return; }
  if (mine !== turn || !open) return;
  player.play(result.signs.map(function (item) { return item.code; }));
  controls();
}

// words: Xem lại câu vừa ký, phát đúng các từ đã nhận theo thứ tự ký (DCV-109).
async function sign(text, words) {
  if (micBusy) { micMessage("Hãy dừng Mic và kiểm tra chữ trước khi ký."); return; }
  micMessage("");
  text = text.trim();
  if (!text) { $("avatar-text").focus(); return; }
  clear();
  var mine = turn;
  showSentence(text);
  $("avatar-to-chat").hidden = false;
  try {
    var ready = loadPlayer();
    ready.catch(function () {});
    var result = await gloss(text, words);
    if (mine !== turn) return;
    if (result.status !== "ok") {
      showSentence(text, result.word);
      if (words) { problem(result.reason); return; }
      problem(result.reason + " Câu này không được ký để tránh sai nghĩa; hãy đổi câu hoặc cho xem chữ.");
      return;
    }
    if (words && result.reason) problem(result.reason);
    listSigns(result.signs);
    await ready;
    if (mine !== turn || !open) return;
    player.play(result.signs.map(function (item) { return item.code; }));
    controls();
  } catch (error) {
    if (mine !== turn) return;
    if (player) problem("Chưa kết nối được máy chủ. Câu chữ vẫn hiển thị; hãy thử lại.");
  }
}
function show(from, text, words) {
  pages.stopMic(); closeTalk();
  backTo = from; open = true; visit += 1; micNote = "";
  micMessage("");
  pages.show("avatar");
  clear();
  $("avatar-text").value = text || "";
  if (text) sign(text, words); else loadPlayer().catch(function () {});
}

window.SignAvatar = { leave: function () {
  open = false; pages.stopMic(); clear();
  if (player) player.resetView();
}, show: show, talk: talk, closeTalk: closeTalk };
$("talk-avatar-close").addEventListener("click", function () { muted = true; closeTalk(); });
$("avatar-to-chat").addEventListener("click", function () {
  var text = $("avatar-sentence").textContent;
  if (text) pages.toChat(text);
});
$("avatar-back").addEventListener("click", function () { pages.show(backTo); });
$("avatar-form").addEventListener("submit", function (event) { event.preventDefault(); $("avatar-text").blur(); sign($("avatar-text").value); });
$("avatar-text").addEventListener("keydown", function (event) {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("avatar-text").blur(); sign($("avatar-text").value); }
});
$("avatar-play").addEventListener("click", function () {
  if (!player) return;
  if (player.playing) player.pause(); else if (player.ended) player.replay(); else player.resume();
  controls();
});
$("avatar-mic").addEventListener("click", function () { if (micOn) pages.stopMic(); else pages.startMic(micTarget()); });
$("avatar-view").addEventListener("click", function () { if (player) player.resetView(); });
$("avatar-slow").addEventListener("click", function () {
  slow = !slow;
  $("avatar-slow").setAttribute("aria-pressed", String(slow));
  if (player) player.setSpeed(slow ? 0.5 : 1);
});
document.addEventListener("visibilitychange", function () { if (document.hidden && player && player.playing) { player.pause(); controls(); } });
function showSamples(list) {
  $("avatar-samples").textContent = "";
  list.forEach(function (text) {
    var button = document.createElement("button"); button.type = "button"; button.dataset.ic = "hand"; button.textContent = text;
    button.addEventListener("click", function () { $("avatar-text").value = text; sign(text); });
    $("avatar-samples").appendChild(button);
  });
}
showSamples(SAMPLES);
$("home-avatar").addEventListener("click", function () { show("home", ""); });
$("replay-sign-result").addEventListener("click", function () {
  var said = pages.pendingSign();
  if (said && said.words.length) talk(said.text.slice(0, 300), said.words.slice(0, 64), false);
});
fetch("/web/features.json", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (features) {
  if (!features.extras) { $("home-areas").hidden = true; return; }   // server không bật --extras: chỉ có Hội thoại
  $("home-avatar").hidden = false;
  pages.enableReplay();
  if (features.edition === "demo") {
    $("avatar-subtitle").textContent = "Bản Demo · 5 ký hiệu";
    // Câu nhanh: bản Demo chỉ có bối cảnh Đời sống và Bệnh viện.
    Array.prototype.slice.call($("phrase-context").options).forEach(function (option) {
      if (option.value !== "default" && option.value !== "hospital") option.remove();
    });
    showSamples(DEMO_SAMPLES);
  }
}).catch(function () {});
})();
