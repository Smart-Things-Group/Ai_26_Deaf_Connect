// Mic của màn Hội thoại khi server nhận được lời nói ngay trên máy (POST /v1/speech/recognize).
// Trang tự tách câu theo khoảng lặng rồi gửi từng câu; không gửi lúc im lặng, không lưu âm thanh.
"use strict";
(function (root) {
  var BLOCK_S = 0.032, PRE_ROLL = 10, START_BLOCKS = 3, END_BLOCKS = 25;   // đầu câu giữ thêm 0,3 s; im 0,8 s thì chốt
  var MIN_VOICED = 6, MAX_BLOCKS = 312, SEARCH = 94;                       // câu ≥ 0,2 s có tiếng; dài 10 s thì cắt ở chỗ nhỏ tiếng nhất của 3 s cuối
  var MIN_LEVEL = 0.006, RATIO = 3;

  function Segmenter(onSegment, onSpeaking) {
    var recent = [], blocks = [], levels = [], floor = 0.002, run = 0, quiet = 0, voiced = 0, speaking = false;
    function level(block) {
      var sum = 0;
      for (var i = 0; i < block.length; i++) sum += block[i] * block[i];
      return Math.sqrt(sum / block.length);
    }
    function close() {
      if (voiced >= MIN_VOICED) onSegment(blocks);
      blocks = []; levels = []; recent = []; run = quiet = voiced = 0;
      if (speaking) { speaking = false; onSpeaking(false); }
    }
    this.push = function (block) {
      var rms = level(block);
      var loud = rms > Math.max(MIN_LEVEL, floor * RATIO);
      // Nền ồn: xuống nhanh, lên chậm (tiếng ồn mới kéo dài vài giây thì thành nền).
      floor = rms < floor ? floor * 0.8 + rms * 0.2 : Math.min(floor * (speaking ? 1.003 : 1.01), rms);
      if (floor < 0.0005) floor = 0.0005;
      if (!speaking) {
        recent.push(block);
        run = loud ? run + 1 : 0;
        if (recent.length > PRE_ROLL + START_BLOCKS) recent.shift();
        if (run < START_BLOCKS) return;
        speaking = true; blocks = recent; levels = blocks.map(level); recent = []; voiced = run; quiet = 0;
        onSpeaking(true);
        return;
      }
      blocks.push(block); levels.push(rms);
      if (loud) { voiced++; quiet = 0; } else quiet++;
      if (quiet >= END_BLOCKS) return close();
      if (blocks.length >= MAX_BLOCKS) {
        var cut = blocks.length - SEARCH;
        for (var i = cut; i < blocks.length; i++) if (levels[i] < levels[cut]) cut = i;
        onSegment(blocks.slice(0, cut));
        blocks = blocks.slice(cut); levels = levels.slice(cut); voiced = blocks.length;
      }
    };
    this.flush = close;
  }

  function toPcm(blocks) {
    var size = blocks.reduce(function (n, b) { return n + b.length; }, 0), out = new Int16Array(size), at = 0;
    blocks.forEach(function (b) {
      for (var i = 0; i < b.length; i++) out[at++] = Math.max(-1, Math.min(1, b[i])) * 32767;
    });
    return out.buffer;
  }

  // on: { ready(), speaking(bool), working(), text(chữ), error(thông báo, có phải dừng không) }
  function start(on) {
    var stopped = false, stream = null, context = null, node = null, queue = Promise.resolve(), segmenter = null;
    var session = navigator.audioSession, oldType = session && session.type;

    function recognize(blocks) {
      var pcm = toPcm(blocks), rate = context.sampleRate;
      queue = queue.then(function () {
        on.working();
        return fetch("/v1/speech/recognize", { method: "POST", body: pcm,
          headers: { "Content-Type": "application/octet-stream", "X-Requested-With": "DeafConnect", "X-Sample-Rate": String(rate) } });
      }).then(function (response) {
        if (!response.ok) throw new Error(response.status === 429 ? "Server đang bận, chưa nhận được câu vừa nói. Hãy nói lại."
          : "Server chưa nhận được lời nói (" + response.status + "). Hãy nói lại hoặc dùng Nhập chữ.");
        return response.json();
      }).then(function (result) { on.text(result.text); })
        .catch(function (error) { on.error(error.name === "TypeError" ? "Mất kết nối server, chưa nhận được câu vừa nói." : error.message, false); });
    }
    function release() {
      if (node) { node.port.onmessage = null; node.disconnect(); }
      if (stream) stream.getTracks().forEach(function (t) { t.stop(); });
      if (context) context.close();
      try { if (session) session.type = oldType; } catch (e) { /* không hỗ trợ */ }
    }
    // iPhone: chế độ "playback" (đặt lúc mở loa) chặn micro, phải đổi trước khi xin quyền.
    try { if (session) session.type = "play-and-record"; } catch (e) { /* không hỗ trợ */ }
    var AC = root.AudioContext || root.webkitAudioContext;
    context = new AC();
    var opening = navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      .then(function (media) {
        stream = media;
        if (stopped) return release();
        return Promise.all([context.resume(), context.audioWorklet.addModule("/web/mic_worklet.js")]).then(function () {
          if (stopped) return release();
          segmenter = new Segmenter(recognize, on.speaking);
          node = new AudioWorkletNode(context, "dcv-mic", { numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
          node.port.onmessage = function (event) { segmenter.push(event.data); };
          context.createMediaStreamSource(stream).connect(node);
          stream.getTracks()[0].onended = function () { if (!stopped) on.error("Mic đã bị ngắt. Bấm Mic để nghe lại.", true); };
          on.ready();
        });
      }).catch(function (error) {
        release();
        if (!stopped) on.error(error.name === "NotAllowedError" ? "Mic chưa có quyền. Hãy cho phép Mic trong trình duyệt."
          : error.name === "NotFoundError" ? "Thiết bị này không có Mic." : "Không mở được Mic; bạn vẫn có thể nhập chữ.", true);
      });
    return {
      // Chốt câu đang nói, đợi server trả hết rồi mới xong.
      stop: function () {
        if (stopped) return queue;
        stopped = true;
        if (segmenter) { segmenter.flush(); release(); return queue; }
        return opening;
      }
    };
  }
  root.DcvMic = { start: start, Segmenter: Segmenter, BLOCK_S: BLOCK_S };
})(typeof window === "undefined" ? globalThis : window);
