/* Live landmarks only; coordinates refer to the unmirrored image sent to the server. */
(function (root) {
  "use strict";
  var HAND = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
  var BODY = [[0,1],[1,2],[2,3],[3,7],[0,4],[4,5],[5,6],[6,8],[9,10],[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24],[23,25],[24,26],[25,27],[26,28],[27,29],[28,30],[29,31],[30,32],[27,31],[28,32]];
  function project(p, frame, view) {
    if (!p || !Number.isFinite(p[0]) || !Number.isFinite(p[1]) || p[0] < 0 || p[0] > 1 || p[1] < 0 || p[1] > 1) return null;
    var w = view.sourceWidth, h = view.sourceHeight;
    var sw = w, sh = h, ratio = frame.width / frame.height;
    if (view.cropped) {
      if (w / h > ratio) sw = Math.round(h * ratio); else sh = Math.round(w / ratio);
    }
    var x = (w - sw) / 2 + p[0] * sw, y = (h - sh) / 2 + p[1] * sh;
    if (view.mirrored) x = w - x;
    // cover: video phủ kín khung (cắt giữa), như màn bệnh nhân; mặc định contain (hiện đủ khung).
    var scale = (view.cover ? Math.max : Math.min)(view.width / w, view.height / h);
    return [(view.width - w * scale) / 2 + x * scale, (view.height - h * scale) / 2 + y * scale];
  }
  function create(canvas, getView) {
    var frame = null, expires = 0, timer = null;
    var ctx = canvas.getContext("2d");
    function clear() { frame = null; clearTimeout(timer); ctx.clearRect(0, 0, canvas.width, canvas.height); }
    function draw() {
      var view = getView();
      if (!frame || performance.now() >= expires || !view) { clear(); return; }
      var ratio = window.devicePixelRatio || 1;
      canvas.width = Math.round(view.width * ratio); canvas.height = Math.round(view.height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      function bones(points, edges, color, guessed) {
        if (guessed) { ctx.globalAlpha = .55; ctx.setLineDash([5, 5]); }  // luôn vẽ sau cùng; đổi cỡ canvas mỗi khung tự đặt lại nét
        var mapped = points.map(function (p) { return project(p, frame, view); });
        ctx.strokeStyle = color; ctx.fillStyle = "#ffe083"; ctx.lineWidth = 2.5; ctx.lineCap = "round";
        ctx.shadowColor = "#102326"; ctx.shadowBlur = 2;
        edges.forEach(function (edge) {
          var a = mapped[edge[0]], b = mapped[edge[1]];
          if (!a || !b) return;
          ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
        });
        mapped.forEach(function (p) { if (p) { ctx.beginPath(); ctx.arc(p[0], p[1], 3, 0, 2 * Math.PI); ctx.fill(); } });
      }
      bones(frame.pose || [], BODY, "#58ded4");
      (frame.hands || []).forEach(function (hand) { bones(hand, HAND, "#8fff92"); });
      // Tay đang bị che: vị trí do server đoán, vẽ nét đứt để phân biệt với tay thấy thật.
      (frame.guessed || []).forEach(function (hand) { bones(hand, HAND, "#ffb84d", true); });
    }
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(draw).observe(canvas.parentElement);
    return { clear: clear, update: function (value, transportMs) {
      clear();
      if (!value || !(value.width > 0) || !(value.height > 0)) return;
      var ttl = 500 - (value.age_ms || 0) - Math.max(0, transportMs || 0);
      if (ttl <= 0) return;
      frame = value; expires = performance.now() + ttl; draw(); timer = setTimeout(clear, ttl);
    }};
  }
  root.SignSkeleton = { project: project, create: create };
  if (typeof module !== "undefined") module.exports = root.SignSkeleton;
})(typeof window !== "undefined" ? window : globalThis);
