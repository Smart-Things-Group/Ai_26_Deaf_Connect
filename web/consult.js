// Phần dùng chung của phiên trò chuyện: máy người ký (/ky-hieu) và máy người nghe (/tro-chuyen), 22 và 29-12-2026.
// Server giữ phiên trong RAM (server/consult/room.py); trang đọc sự kiện bằng long-poll và gửi lệnh có command_id
// để gửi lại khi mạng chập chờn không tạo câu thứ hai. Token chỉ nằm trong sessionStorage của tab.
// Vai trò trong mã: "patient" là người ký, "doctor" là người nghe (bác sĩ, cán bộ, nhân viên...).
"use strict";
(function (root) {
  var HEADERS = { "X-Requested-With": "DeafConnect", "Content-Type": "application/json" };
  var REPLAY_MS = 60000;      // câu avatar cũ hơn 60 s thì khi tải lại không tự phát
  var MAX_SEND_TRIES = 20;

  // Mỗi tình huống chỉ khai báo ở đây; hai trang dùng chung một giao diện. Thêm lĩnh vực mới: thêm một mục ở đây,
  // câu nhanh của người nghe (PHRASES trong http_api.py), AREAS trong room.py và ô ở areas.js.
  //   title: tên cuộc trò chuyện; me: người nghe; peer: người ký; tool: nút riêng ở máy người ký (id trong index.html)
  var SITUATIONS = {
    health: { title: "Khám với bác sĩ", me: "Bác sĩ", peer: "Người bệnh", tool: "open-symptoms" },
    police: { title: "Trình báo công an", me: "Cán bộ", peer: "Người dân", tool: "open-report" }
  };
  function situation(area) { return SITUATIONS[area] || SITUATIONS.health; }

  // 128 bit ngẫu nhiên an toàn. client_id của máy tính bảng là chìa khóa vào lại phiên không cần mã ghép đôi,
  // nên không bao giờ dùng Math.random (rà soát bảo mật 23-12). getRandomValues có cả ở trang HTTP.
  function newCommandId() {
    var c = root.crypto;
    if (!c || !c.getRandomValues) throw new Error("secure_random_unavailable");
    var bytes = c.getRandomValues(new Uint8Array(16)), out = "";
    for (var i = 0; i < bytes.length; i++) out += ("0" + bytes[i].toString(16)).slice(-2);
    return out;
  }

  function apiError(status, code) {
    var e = new Error(code || "http_" + status);
    e.status = status; e.code = code || "http_" + status;
    return e;
  }

  function createClient(opts) {
    var role = opts.role, storage = opts.storage, fetchFn = opts.fetch;
    var sleep = opts.sleep || function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
    var onEvents = opts.onEvents || function () {}, onState = opts.onState || function () {};
    var KEY = "dcv_consult_" + role, ID_KEY = "dcv_consult_id_" + role;
    var gen = 0, state = null, saved = load();
    var clientId = opts.clientId || read(ID_KEY) || newCommandId();
    write(ID_KEY, clientId);

    function read(key) { try { return storage.getItem(key); } catch (e) { return null; } }
    function write(key, value) { try { storage.setItem(key, value); } catch (e) { /* chế độ riêng tư */ } }
    function load() {
      try {
        var v = JSON.parse(read(KEY) || "null");
        return v && typeof v.token === "string" && v.token ? v : null;
      } catch (e) { return null; }
    }
    function save() { if (saved) write(KEY, JSON.stringify(saved)); }
    function clear() { saved = null; try { storage.removeItem(KEY); } catch (e) { /* bỏ qua */ } }
    function setState(next) { if (next !== state) { state = next; onState(next); } }

    function call(method, path, body) {
      var headers = {};
      for (var k in HEADERS) headers[k] = HEADERS[k];
      if (saved) headers.Authorization = "Bearer " + saved.token;
      return fetchFn(path, { method: method, headers: headers, cache: "no-store",
                             body: body === undefined ? undefined : JSON.stringify(body) });
    }
    async function errorOf(res) {
      var code = null;
      try { code = (await res.json()).error; } catch (e) { /* thân không phải JSON */ }
      return apiError(res.status, code);
    }

    function closed() {
      gen += 1;
      clear();
      setState("closed");
    }

    // Đọc sự kiện. handled = seq đã xử lý trước khi tải lại trang: trang không phát/đọc lại các sự kiện đó.
    async function readLoop(my) {
      var handled = saved.seq || 0, after = handled > 0 ? 0 : handled, rebuild = handled > 0, backoff = 200;
      while (my === gen && saved) {
        var res;
        try {
          res = await call("GET", "/v1/consult/events?after=" + after + "&wait=2");
        } catch (e) {
          if (my !== gen) return;
          setState("offline");
          await sleep(backoff); backoff = Math.min(backoff * 2, 3000);
          continue;
        }
        if (my !== gen) return;
        if (res.status === 401 || res.status === 410) { closed(); return; }
        if (!res.ok) {
          setState("offline");
          await sleep(backoff); backoff = Math.min(backoff * 2, 3000);
          continue;
        }
        var data = await res.json();
        if (my !== gen) return;
        backoff = 200;
        if (data.area && saved.area !== data.area) saved.area = data.area;
        setState("open");
        var info = { reset: !!data.reset || rebuild, open: data.open, peers: data.peers || {}, handled: handled,
                     pairCode: data.pair_code || null, camera: !!data.camera, live: data.live || null };
        rebuild = false;
        after = data.seq;
        // passive (trang trình báo mở từ phiên): không nhớ seq, để /ky-hieu vẫn xử lý các sự kiện này khi quay lại.
        if (data.area) saved.area = data.area;
        if (!opts.passive) saved.seq = data.seq;
        save();
        if ((data.events && data.events.length) || info.reset) onEvents(data.events || [], info);
        else onEvents([], info);
        if (!data.open) { closed(); return; }
      }
    }
    function startReading() {
      gen += 1;
      var my = gen;
      readLoop(my);
    }

    return {
      clientId: clientId,
      state: function () { return state; },
      hasRoom: function () { return !!saved; },
      // Lĩnh vực của phiên, do người ký chọn ở Trang chủ lúc mở (khóa của SITUATIONS).
      area: function () { return saved && SITUATIONS[saved.area] ? saved.area : "health"; },
      // Máy người ký mở phiên; mất mạng hoặc server đang đủ phiên thì tự thử lại.
      open: function (area) {
        gen += 1;
        var my = gen;
        return (async function () {
          var backoff = 200;
          while (my === gen) {
            var res = null;
            try {
              res = await fetchFn("/v1/consult/open", { method: "POST", headers: HEADERS, cache: "no-store",
                body: JSON.stringify({ client_id: clientId, area: area || "health" }) });
            } catch (e) { /* mất mạng: thử lại */ }
            if (my !== gen) return;
            if (res && res.ok) {
              var data = await res.json();
              if (my !== gen) return;
              var keep = saved && saved.token === data.patient_token ? saved.seq : 0;
              saved = { room: data.room, token: data.patient_token, seq: keep, area: data.area }; save();
              startReading();
              return;
            }
            setState(res && res.status === 503 ? "full" : "offline");
            await sleep(backoff); backoff = Math.min(backoff * 2, 3000);
          }
        })();
      },
      // Máy người nghe vào phiên: by = { key } từ mã QR hoặc { code } 4 số. Sai mã thì ném lỗi có .code của server.
      join: async function (by) {
        var body = { client_id: clientId };
        for (var k in by || {}) body[k] = by[k];
        var res = await fetchFn("/v1/consult/join", { method: "POST", headers: HEADERS, cache: "no-store", body: JSON.stringify(body) });
        if (!res.ok) throw await errorOf(res);
        var data = await res.json();
        var seen = saved && saved.token === data.doctor_token ? saved.seq : 0;
        saved = { room: data.room, token: data.doctor_token, seq: seen, area: data.area }; save();
        startReading();
        return data;
      },
      // Mã QR và mã 4 số cho người nghe (chỉ máy người ký, khi chưa có người nghe).
      invite: async function () {
        var res = await call("GET", "/v1/consult/invite");
        if (!res.ok) throw await errorOf(res);
        return res.json();
      },
      // Tiếp tục phiên đã lưu sau khi tải lại trang.
      resume: function () {
        if (!saved) return false;
        startReading();
        return true;
      },
      // Gửi một lệnh. Lỗi mạng hoặc 5xx: gửi lại với CÙNG command_id. 4xx: dừng và báo lỗi.
      send: async function (kind, payload) {
        var body = { kind: kind, command_id: newCommandId() };
        for (var k in payload || {}) body[k] = payload[k];
        var backoff = 200;
        for (var attempt = 0; attempt < MAX_SEND_TRIES; attempt++) {
          if (!saved) throw apiError(410, "room_closed");
          var res = null;
          try { res = await call("POST", "/v1/consult/events", body); } catch (e) { res = null; }
          if (res && res.ok) return (await res.json()).seq;
          if (res && res.status < 500) {
            var err = await errorOf(res);
            if (res.status === 401 || res.status === 410) closed();
            throw err;
          }
          await sleep(backoff); backoff = Math.min(backoff * 2, 3000);
        }
        throw apiError(0, "offline");
      },
      call: call,
      end: async function () {
        var res = await call("POST", "/v1/consult/end", {});
        if (!res.ok && res.status !== 401 && res.status !== 410) throw await errorOf(res);
        closed();
      },
      release: async function () {
        var res = await call("POST", "/v1/consult/release-partner", {});
        if (!res.ok) throw await errorOf(res);
      },
      stop: function () { gen += 1; }
    };
  }

  // Câu bác sĩ -> những gì màn hình cần: chữ, mã ký hiệu, từ chưa ký được, có avatar không, gợi ý cho bác sĩ.
  function messageView(event) {
    var gloss = event.gloss || null;
    var signs = gloss && Array.isArray(gloss.signs) ? gloss.signs : [];
    var sign = event.mode === "sign" && !!gloss && !gloss.blocked && signs.length > 0;
    var hint = null;
    if (sign && gloss.covered * 2 < gloss.total) {
      hint = "Chỉ ký được " + gloss.covered + "/" + gloss.total + " từ. Nên bấm Chỉ gửi chữ.";
    }
    return { text: event.text || "", codes: signs.map(function (s) { return s.code; }),
             meanings: signs.map(function (s) { return s.meaning; }),
             missing: gloss && Array.isArray(gloss.missing) ? gloss.missing.slice() : [],
             avatar: sign, hint: hint, blocked: gloss ? gloss.blocked || null : null };
  }

  function replayable(event) { return typeof event.age_ms === "number" && event.age_ms <= REPLAY_MS; }

  // Chữ giao diện viết theo "bác sĩ" / "bệnh nhân"; ở đây đổi thành cách gọi của tình huống. Chỉ áp cho chữ giao diện,
  // không áp cho câu người dùng.
  function areaText(area, text) {
    var s = situation(area);
    function put(word) { return function (m, c) { return c === c.toUpperCase() ? word : word.charAt(0).toLowerCase() + word.slice(1); }; }
    return String(text).replace(/([Bb])ệnh nhân/g, put(s.peer)).replace(/([Bb])ác sĩ/g, put(s.me));
  }
  // Đổi chữ tĩnh của trang theo lĩnh vực; giữ bản gốc để đổi lại được.
  function areaSwitcher(doc) {
    var nodes = [], attrs = [];
    if (doc.createTreeWalker) {
      var walker = doc.createTreeWalker(doc.body, 4), node;
      while ((node = walker.nextNode())) {
        if (node.parentNode.nodeName !== "SCRIPT" && areaText("police", node.nodeValue) !== node.nodeValue) nodes.push([node, node.nodeValue]);
      }
      Array.prototype.forEach.call(doc.querySelectorAll("[placeholder],[aria-label]"), function (el) {
        ["placeholder", "aria-label"].forEach(function (name) {
          var value = el.getAttribute(name);
          if (value && areaText("police", value) !== value) attrs.push([el, name, value]);
        });
      });
    }
    return function (area) {
      nodes.forEach(function (n) { n[0].nodeValue = areaText(area, n[1]); });
      attrs.forEach(function (a) { a[0].setAttribute(a[1], areaText(area, a[2])); });
      doc.body.classList.toggle("area-police", area === "police");
    };
  }

  root.DcvConsult = { SITUATIONS: SITUATIONS, situation: situation, areaText: areaText, areaSwitcher: areaSwitcher, createClient: createClient, messageView: messageView, replayable: replayable, REPLAY_MS: REPLAY_MS };
})(typeof window === "undefined" ? globalThis : window);
