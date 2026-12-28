// Client phiên khám dùng chung: trang bác sĩ (/doctor/) và iPad bệnh nhân (/patient/), 22-12-2026.
// Server giữ phiên trong RAM (server/consult/room.py); trang đọc sự kiện bằng long-poll và gửi lệnh có command_id
// để gửi lại khi mạng chập chờn không tạo câu thứ hai. Token chỉ nằm trong sessionStorage của tab.
"use strict";
(function (root) {
  var HEADERS = { "X-Requested-With": "DeafConnect", "Content-Type": "application/json" };
  var REPLAY_MS = 60000;      // câu avatar cũ hơn 60 s thì khi tải lại không tự phát
  var MAX_SEND_TRIES = 20;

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
                     pairCode: data.pair_code || null };
        rebuild = false;
        after = data.seq;
        // passive (trang trình báo mở từ phiên): không nhớ seq, để /patient/ vẫn xử lý các sự kiện này khi quay lại.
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
      // Lĩnh vực của phiên do máy bác sĩ / cán bộ chọn lúc mở: "health" hoặc "police".
      area: function () { return saved && saved.area === "police" ? "police" : "health"; },
      // Trang bác sĩ: mở phiên (takeover=true khi người dùng đồng ý tiếp quản máy khác).
      open: async function (takeover, area) {
        var res = await fetchFn("/v1/consult/open", { method: "POST", headers: HEADERS, cache: "no-store",
          body: JSON.stringify({ client_id: clientId, takeover: !!takeover, area: area || "health" }) });
        if (!res.ok) throw await errorOf(res);
        var data = await res.json();
        saved = { room: data.room, token: data.doctor_token, seq: 0, area: data.area }; save();
        startReading();
        return data;
      },
      // Tiếp tục phiên đã lưu sau khi tải lại trang.
      resume: function () {
        if (!saved) return false;
        startReading();
        return true;
      },
      // Máy tính bảng bệnh nhân: chờ bác sĩ mở phiên, rồi vào phiên bằng mã ghép đôi hiện ở màn bác sĩ.
      // Chưa có mã (hoặc mã sai / bị khóa) thì báo trạng thái "code" / "code_wrong" / "code_locked" và dừng,
      // chờ người dùng nhập mã rồi gọi claim(code). Máy đã vào phiên mà tải lại trang thì vào lại không cần mã.
      claim: function (code) {
        code = typeof code === "string" ? code.trim() : "";
        gen += 1;
        var my = gen;
        (async function () {
          var backoff = 200;
          while (my === gen) {
            var res;
            try {
              var claimBody = { client_id: clientId };
              if (code) claimBody.code = code;
              res = await fetchFn("/v1/consult/patient?wait=20", { method: "POST", headers: HEADERS, cache: "no-store",
                body: JSON.stringify(claimBody) });
            } catch (e) {
              if (my !== gen) return;
              setState("offline");
              await sleep(backoff); backoff = Math.min(backoff * 2, 3000);
              continue;
            }
            if (my !== gen) return;
            if (res.status === 409) { setState("taken"); await sleep(3000); continue; }
            if (res.status === 403 || res.status === 429) {
              var why = (await errorOf(res)).code;
              if (my !== gen) return;
              if (why === "code_required" || why === "code_wrong" || why === "code_locked") {
                state = null;   // báo lại cả khi trạng thái trùng (nhập sai hai lần liền)
                setState(why === "code_required" ? "code" : why);
                return;
              }
            }
            if (!res.ok) { setState("offline"); await sleep(backoff); backoff = Math.min(backoff * 2, 3000); continue; }
            backoff = 200;
            var data = await res.json();
            if (my !== gen) return;
            if (!data.room) { setState("waiting"); await sleep(200); continue; }
            var keep = saved && saved.room === data.room && saved.token === data.patient_token ? saved.seq : 0;
            saved = { room: data.room, token: data.patient_token, seq: keep, area: data.area }; save();
            startReading();
            return;
          }
        })();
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
        var res = await call("POST", "/v1/consult/release-patient", {});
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

  // Phiên trình báo dùng lại hai trang của phiên khám, chỉ đổi cách gọi. Chỉ áp cho chữ giao diện, không áp cho câu người dùng.
  function areaText(area, text) {
    if (area !== "police") return text;
    return String(text)
      .replace(/([Bb])ệnh nhân/g, function (m, c) { return (c === "B" ? "N" : "n") + "gười dân"; })
      .replace(/([Bb])ác sĩ/g, function (m, c) { return (c === "B" ? "C" : "c") + "án bộ"; })
      .replace(/(Phiên|phiên) khám/g, "$1 trình báo")
      .replace(/(Câu|câu) khám nhanh/g, "$1 hỏi nhanh")
      .replace(/người bệnh Điếc/g, "người Điếc");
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

  root.DcvConsult = { areaText: areaText, areaSwitcher: areaSwitcher, createClient: createClient, messageView: messageView, replayable: replayable, REPLAY_MS: REPLAY_MS };
})(typeof window === "undefined" ? globalThis : window);
