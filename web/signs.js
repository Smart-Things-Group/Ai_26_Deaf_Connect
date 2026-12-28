// Avatar ký hiệu: tải avatar + động tác đã tính sẵn (signs.json/signs.bin, xuất bằng experiments/avatar_spike/export_jetson.py)
// rồi phát. Mọi việc vẽ chạy trên máy đang mở trang; server chỉ gửi tệp và đổi câu chữ thành chuỗi mã ký hiệu.
import * as THREE from "./three.js";
import { GLTFLoader } from "./gltfloader.js";
import { VRMLoaderPlugin, VRMUtils } from "./threevrm.js";

const FOV = 28, SPAN = 1.08, NEAR_WIDTH = 0.78, HOLD_S = 0.15, PITCH_MIN = -0.35, PITCH_MAX = 1;   // SPAN: chiều cao nhìn thấy (m) quanh ngực; NEAR_WIDTH: bề ngang nhỏ nhất ở khung dọc hẹp, câu dang tay rộng thì tự nới

async function need(url, kind) {
  const response = await fetch(url);
  if (!response.ok) throw new Error("http_" + response.status);
  return response[kind]();
}

// onSign(i): đang ký ký hiệu thứ i của câu (-1: chưa ký / đã xong). onEnd(): phát hết câu.
// onView(đã xoay?): góc nhìn vừa rời hoặc vừa về mặc định.
export async function createSignPlayer(canvas, { onSign = () => {}, onEnd = () => {}, onView = () => {} } = {}) {
  const [head, buffer] = await Promise.all([need("/web/signs.json", "json"), need("/web/signs.bin", "arrayBuffer")]);
  const data = new Int16Array(buffer);
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  const gltf = await loader.loadAsync("/web/avatar.vrm");
  const vrm = gltf.userData.vrm;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xe8eeec);
  const camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 20);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8899aa, 1.6));
  const key = new THREE.DirectionalLight(0xffffff, 1.4);
  key.position.set(0.6, 1.8, 2.0);
  scene.add(key);
  VRMUtils.removeUnnecessaryVertices(gltf.scene);
  if (VRMUtils.combineSkeletons) VRMUtils.combineSkeletons(gltf.scene);
  scene.add(vrm.scene);
  const bones = head.bones.map((name) => vrm.humanoid.getNormalizedBoneNode(name));
  const at = Object.fromEntries(head.bones.map((name, i) => [name, i]));
  const arm = head.arm.map((name) => at[name]);
  const isArm = new Set(arm);
  const nb = head.bones.length, nf = head.face.length, full = nb * 4 + nf, armStride = arm.length * 4;
  const faceNames = head.face.map((name) => name.slice(2));

  // ---- tư thế: pose = { q: Float32Array(nb*4), f: Float32Array(nf) } ----
  const newPose = () => ({ q: new Float32Array(nb * 4), f: new Float32Array(nf) });
  const pose = newPose(), from = newPose(), to = newPose();
  // trộn hai bộ bốn số theo đường ngắn nhất rồi chuẩn hoá (hai khung sát nhau nên như slerp)
  function mix(out, o, a, ao, b, bo, u, scale) {
    let dot = 0;
    for (let k = 0; k < 4; k++) dot += a[ao + k] * b[bo + k];
    const sign = dot < 0 ? -1 : 1;
    let len = 0;
    for (let k = 0; k < 4; k++) { const v = (a[ao + k] * (1 - u) + sign * b[bo + k] * u) * scale; out[o + k] = v; len += v * v; }
    len = Math.sqrt(len) || 1;
    for (let k = 0; k < 4; k++) out[o + k] /= len;
  }
  function readSign(code, t, out) {
    const s = head.signs[code], x = s.T ? Math.min(1, Math.max(0, t / s.T)) * (s.n - 1) : 0;
    const i = Math.min(Math.floor(x), Math.max(0, s.n - 2)), j = Math.min(i + 1, s.n - 1), u = s.n > 1 ? x - i : 0;
    const a = s.off + i * full, b = s.off + j * full;
    for (let k = 0; k < nb; k++) mix(out.q, k * 4, data, a + k * 4, data, b + k * 4, u, 1 / head.scale);
    for (let k = 0; k < nf; k++) out.f[k] = (data[a + nb * 4 + k] * (1 - u) + data[b + nb * 4 + k] * u) / head.scale;
  }
  const smooth = (x) => x * x * x * (x * (x * 6 - 15) + 10);
  const qa = new THREE.Quaternion(), qb = new THREE.Quaternion();
  function readJoin(a, b, t, out) {
    const join = head.joins[a + ">" + b], p = Math.min(1, Math.max(0, t / join.T)), u = smooth(p);
    readSign(a, head.signs[a].T, from);
    readSign(b, 0, to);
    for (let k = 0; k < nb; k++) {
      if (isArm.has(k)) continue;
      qa.fromArray(from.q, k * 4).slerp(qb.fromArray(to.q, k * 4), u).toArray(out.q, k * 4);
    }
    for (let k = 0; k < nf; k++) out.f[k] = from.f[k] + (to.f[k] - from.f[k]) * u;
    const x = p * (join.n - 1), i = Math.min(Math.floor(x), join.n - 2), v = x - i;
    const fa = join.off + i * armStride, fb = fa + armStride;
    arm.forEach((bone, k) => mix(out.q, bone * 4, data, fa + k * 4, data, fb + k * 4, v, 1 / head.scale));
  }
  function apply(p) {
    for (let k = 0; k < nb; k++) bones[k].quaternion.fromArray(p.q, k * 4);
    // bắp tay lưu theo hệ thân, xương là con của xương đòn
    for (const s of ["left", "right"]) bones[at[s + "UpperArm"]].quaternion.premultiply(qa.fromArray(p.q, at[s + "Shoulder"] * 4).invert());
    for (let k = 0; k < nf; k++) vrm.expressionManager.setValue(faceNames[k], p.f[k]);
    vrm.update(0);
  }

  // ---- phát ----
  let segs = [], duration = 0, time = 0, speed = 1, playing = false, request = 0, last = 0, shown = -2;
  function sample(t) {
    const s = segs.find((x) => t < x.end) || segs[segs.length - 1];
    if (!s) { readSign("REST", 0, pose); return -1; }
    if (s.to) readJoin(s.code, s.to, t - s.start, pose); else readSign(s.code, t - s.start, pose);
    return s.index;
  }
  function draw() {
    const index = sample(time);
    apply(pose);
    renderer.render(scene, camera);
    if (index !== shown) { shown = index; onSign(index); }
  }
  function tick(now) {
    request = 0;
    if (!playing) return;
    time += Math.min(0.1, (now - last) / 1000) * speed;   // trang bị treo lâu thì không nhảy cóc
    last = now;
    if (time >= duration) { time = duration; playing = false; }
    draw();
    if (playing) request = requestAnimationFrame(tick); else onEnd();
  }
  function run() {
    playing = true; last = performance.now();
    if (!request) request = requestAnimationFrame(tick);
  }
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    placeCamera();
  }
  // ---- góc nhìn: chỉ dời camera quanh ngực, không đụng tới thời gian hay tư thế nên câu đang ký chạy tiếp ----
  let yaw = 0, pitch = 0, drag = null, width = NEAR_WIDTH;
  function placeCamera() {
    const distance = Math.max(SPAN, width / camera.aspect) / (2 * Math.tan(FOV * Math.PI / 360));
    const up = Math.atan2(0.04, distance) + pitch, radius = Math.hypot(0.04, distance);   // mặc định: cao hơn ngực 4 cm
    camera.position.set(radius * Math.sin(yaw) * Math.cos(up), 1.17 + radius * Math.sin(up), radius * Math.cos(yaw) * Math.cos(up));
    camera.lookAt(0, 1.17, 0);
    if (!playing) draw();
  }
  // Bề ngang đủ thấy trọn hai tay của cả câu (29-12-2026): đo khuỷu, cổ tay, đầu ngón ở các tư thế sẽ ký. Giữ nguyên suốt câu.
  const reach = [], spot = new THREE.Vector3();
  for (const s of ["left", "right"]) for (const b of ["LowerArm", "Hand", "ThumbDistal", "IndexDistal", "MiddleDistal", "LittleDistal"]) {
    const bone = vrm.humanoid.getRawBoneNode(s + b);
    if (bone) reach.push(bone);
  }
  function fitWidth() {
    const distance = SPAN / (2 * Math.tan(FOV * Math.PI / 360));
    let half = 0;
    for (const s of segs) for (let i = 0; i <= 8; i++) {
      sample(s.start + (s.end - s.start) * Math.min(0.999, i / 8));
      apply(pose);
      vrm.scene.updateMatrixWorld(true);
      for (const bone of reach) {
        bone.getWorldPosition(spot);
        half = Math.max(half, Math.abs(spot.x) * distance / (distance - spot.z));   // tay đưa ra trước trông rộng hơn
      }
    }
    width = Math.max(NEAR_WIDTH, 2 * (half + 0.04));   // 4 cm: bề dày bàn tay và đốt ngón cuối
  }
  function turnTo(newYaw, newPitch) {
    yaw = newYaw; pitch = Math.min(PITCH_MAX, Math.max(PITCH_MIN, newPitch));
    placeCamera();
    onView(yaw !== 0 || pitch !== 0);
  }
  canvas.addEventListener("pointerdown", (event) => {
    if (drag || event.button !== 0) return;   // ngón thứ hai không làm nhảy góc
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!drag || event.pointerId !== drag.id) return;
    const turn = Math.PI / Math.max(280, Math.min(canvas.clientWidth, canvas.clientHeight));   // kéo hết khung: nửa vòng
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    drag.x = event.clientX; drag.y = event.clientY;
    turnTo(yaw - dx * turn, pitch + dy * turn);
  });
  const drop = (event) => { if (drag && event.pointerId === drag.id) drag = null; };
  canvas.addEventListener("pointerup", drop);
  canvas.addEventListener("pointercancel", drop);
  canvas.addEventListener("lostpointercapture", drop);
  if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas); else window.addEventListener("resize", resize);
  resize();

  return {
    has: (code) => code in head.signs && code !== "REST",
    get playing() { return playing; },
    get ended() { return segs.length > 0 && time >= duration; },
    get duration() { return duration; },
    play(codes) {
      segs = []; duration = 0; shown = -2;
      const add = (length, seg) => { segs.push({ ...seg, start: duration, end: duration + length }); duration += length; };
      const line = ["REST", ...codes, "REST"];
      for (let i = 0; i + 1 < line.length; i++) {
        if (i > 0) add(head.signs[line[i]].T, { code: line[i], index: i - 1 });
        // đoạn nối thuộc về ký hiệu sắp tới; đoạn hạ tay cuối câu không thuộc ký hiệu nào
        add(head.joins[line[i] + ">" + line[i + 1]].T, { code: line[i], to: line[i + 1], index: i < codes.length ? i : -1 });
      }
      add(HOLD_S, { code: "REST", index: -1 });
      time = 0; fitWidth(); placeCamera(); run();
    },
    replay() { if (segs.length) { time = 0; shown = -2; run(); } },
    pause() { playing = false; },
    resume() { if (segs.length && time < duration) run(); },
    setSpeed(value) { speed = value; },
    resetView() { drag = null; turnTo(0, 0); },
    seek(t) { playing = false; time = Math.min(Math.max(0, t), duration); draw(); },
    // về tư thế nghỉ và dừng vẽ hẳn (rời màn hình, câu không ký được)
    reset() { playing = false; segs = []; duration = 0; time = 0; shown = -2; draw(); },
  };
}
