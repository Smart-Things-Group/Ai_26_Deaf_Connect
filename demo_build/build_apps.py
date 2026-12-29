"""Đóng gói DeafConnectFull.exe hoặc DeafConnectDemo.exe, mỗi bản một file (quyết định chủ dự án 23-12 và 24-12-2026).

  full: như server Jetson 8443 hiện tại (A6 16 từ, avatar 86 ký hiệu, triệu chứng đủ, phiên khám). Dùng nội bộ.
  demo: đủ chức năng nhưng dữ liệu cắt (model 5 từ, avatar 5 ký hiệu, triệu chứng 4 vùng, câu khám 23/60, Câu nhanh
        2 bối cảnh); không có Gemini/NOVA.

Chỉ chép file trong danh sách cho phép vào thư mục tạm, (demo) cắt dữ liệu, nén JS, tự kiểm tra gói không có bí mật,
model ngoài danh sách hay dataset, rồi biên dịch bằng Nuitka (Python -> C -> mã máy, một file).

.venv/Scripts/python.exe demo_build/build_apps.py --edition full|demo [--stage-only] [--no-minify] [--packer pyinstaller]
Ra: dist/<edition>/DeafConnect<Full|Demo>.exe, manifest.json (file trong gói + SHA256), HUONG_DAN.txt.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
DEMO_SIGNS = ("K01", "K03", "K07", "K10", "K15")
SYMPTOM_REGIONS = ("head", "abdomen", "whole", "unknown")
PIPER = ("vi_VN-vais1000-medium.onnx", "vi_VN-vais1000-medium.onnx.json")
MODELS = {"full": {"k16_a6": None, "k16_live": None, "mediapipe": None, "hand_rescue": None, "piper": PIPER, "zipformer-vi-30M-int8": None},
          "demo": {"k5_demo": None, "mediapipe": None, "piper": PIPER, "zipformer-vi-30M-int8": None}}
SERVER_SKIP = {"tools", "models", "__pycache__", ".env", "config.local.json", "requirements.txt"}
DEMO_SKIP = {"gemini.py", "nova.py", "vsl_order.py", "vsl_sentences.json"}  # bản Demo không gọi dịch vụ ngoài
FORBIDDEN = re.compile(r"(\.env$|config\.local\.json|\.key$|\.pem$|\.crt$|/private/|dataset|\.pt$|\.pyc$|/tools/)", re.I)
DEMO_FORBIDDEN = re.compile(r"(gemini|nova\.py|vsl_order)", re.I)
OWN_JS = ("app.js", "avatar.js", "mic.js", "mic_worklet.js", "sign_review.js", "skeleton.js", "exposure.js", "consult.js", "frame_post.js", "partner_camera.js",
          "patient.js", "doctor.js", "signs.js", "areas.js", "report.js", "symptom.js", "symptom_body.js", "symptom_icons.js", "symptom_shape.js")
DATA_PACKAGES = ("mediapipe", "piper_tts", "sherpa_onnx", "onnxruntime")
RUNTIME_DLLS = ("mediapipe/tasks/c/libmediapipe.dll", "sherpa_onnx/lib/onnxruntime.dll",
                "sherpa_onnx/lib/sherpa-onnx-c-api.dll", "sherpa_onnx/lib/sherpa-onnx-cxx-api.dll")
VC_RUNTIME = ("msvcp140.dll", "msvcp140_1.dll")  # vcruntime140*.dll: Nuitka tự đóng kèm
NO_FOLLOW = ("torch", "edge_tts", "tkinter", "matplotlib", "IPython", "pytest", "server.tools")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def copy_server(stage, edition):
    skip = SERVER_SKIP | (DEMO_SKIP if edition == "demo" else set())
    shutil.copytree(ROOT / "server", stage / "server",
                    ignore=lambda folder, names: [n for n in names if n in skip or n.endswith(".pyc")])
    for name, files in MODELS[edition].items():
        source, dest = ROOT / "server" / "models" / name, stage / "server" / "models" / name
        if not source.is_dir():
            raise SystemExit("thiếu model %s" % source)
        if files is None:
            shutil.copytree(source, dest)
        else:
            dest.mkdir(parents=True)
            for f in files:
                shutil.copy2(source / f, dest / f)
    (stage / "dc_build.py").write_text('EDITION = "%s"\n' % edition, encoding="utf-8")
    shutil.copy2(HERE / "launcher.py", stage / "launcher.py")


def trim_avatar(web):
    head = json.loads((web / "signs.json").read_text(encoding="utf-8"))
    keep = DEMO_SIGNS + ("REST",)
    data = np.fromfile(web / "signs.bin", dtype="<i2")
    full, arm = len(head["bones"]) * 4 + len(head["face"]), len(head["arm"]) * 4
    parts, at, signs, joins = [], 0, {}, {}
    for code in keep:
        s = dict(head["signs"][code])
        chunk = data[s["off"]:s["off"] + s["n"] * full]
        s["off"], at = at, at + len(chunk)
        parts.append(chunk)
        signs[code] = s
    for key, j in head["joins"].items():
        a, b = key.split(">")
        if a in keep and b in keep:
            j = dict(j)
            chunk = data[j["off"]:j["off"] + j["n"] * arm]
            j["off"], at = at, at + len(chunk)
            parts.append(chunk)
            joins[key] = j
    blob = np.concatenate(parts).astype("<i2").tobytes()
    (web / "signs.bin").write_bytes(blob)
    head["signs"], head["joins"] = signs, joins
    head["v"]["signs.bin"] = hashlib.sha256(blob).hexdigest()[:12]
    (web / "signs.json").write_text(json.dumps(head, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def trim_symptoms(web):
    path = web / "symptom_catalog.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    catalog["regions"] = [r for r in catalog["regions"] if r["id"] in SYMPTOM_REGIONS]
    catalog["note"] = "Bản Demo: chỉ vùng Đầu, Bụng, Toàn thân và Chưa rõ vị trí. " + catalog.get("note", "")
    path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")


def minify(web):
    """Nén JS của dự án (bỏ chú thích, đổi tên biến cục bộ). Thư viện ngoài (three.js, ...) giữ nguyên."""
    for name in OWN_JS:
        path = web / name
        source = path.read_text(encoding="utf-8")
        module = bool(re.search(r"^\s*(import|export)\s", source, re.M))
        cmd = ["npx", "--yes", "terser@5", str(path), "--compress", "--mangle", "--comments", "false",
               "--ecma", "2020", "-o", str(path)] + (["--module"] if module else [])
        subprocess.run(cmd, check=True, shell=sys.platform == "win32")
        check = path.with_suffix(".check.mjs") if module else path
        if module:
            shutil.copy2(path, check)
        try:
            subprocess.run(["node", "--check", str(check)], check=True)
        finally:
            if module:
                check.unlink()


def copy_web(stage, edition, do_minify):
    web = stage / "web"
    shutil.copytree(ROOT / "web", web)
    if edition == "demo":
        trim_avatar(web)
        trim_symptoms(web)
    if do_minify:
        minify(web)


def check_stage(stage, edition):
    files = sorted(p for p in stage.rglob("*") if p.is_file())
    names = ["/" + str(p.relative_to(stage)).replace("\\", "/") for p in files]
    bad = [n for n in names if FORBIDDEN.search(n) or (edition == "demo" and DEMO_FORBIDDEN.search(n))]
    bad += [n for n in names if n.startswith("/server/models/") and n.split("/")[3] not in MODELS[edition]
            and n != "/server/models/SHA256SUMS.txt"]
    if bad:
        raise SystemExit("gói có file không được phép: %s" % bad)
    for path in files:  # không lọt token hay khóa dạng văn bản
        if path.suffix in (".py", ".js", ".json", ".html", ".txt") and path.stat().st_size < 5_000_000:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"(AIza[0-9A-Za-z_\-]{30}|sk-[A-Za-z0-9]{20}|BEGIN (EC |RSA )?PRIVATE KEY)", text):
                raise SystemExit("gói có thứ giống khóa bí mật: %s" % path)
    return [{"path": n[1:], "bytes": p.stat().st_size, "sha256": sha(p)} for n, p in zip(names, files)]


def build_nuitka(stage, out, exe_name, work):
    cmd = [sys.executable, "-m", "nuitka", "--onefile", "--assume-yes-for-downloads", "--mingw64", "--jobs=8",
           "--output-dir=%s" % work, "--output-filename=%s" % exe_name, "--remove-output",
           "--include-package=server", "--include-module=dc_build",
           "--include-data-dir=%s=web" % (stage / "web"),
           "--include-data-dir=%s=server/models" % (stage / "server" / "models"),
           "--include-data-dir=%s=server/language" % (stage / "server" / "language"),
           "--windows-console-mode=force", "--onefile-tempdir-spec={TEMP}/DeafConnect-{PID}",
           "--product-name=%s" % exe_name[:-4], "--file-version=1.0.0.0", "--product-version=1.0.0.0"]
    # --include-data-dir của Nuitka tự bỏ tệp .bin (coi là mã nhị phân): web/signs.bin (động tác avatar) phải ghi rõ,
    # thiếu nó trang Bệnh nhân báo "Máy này chưa hiện được avatar" (lỗi đã gặp 26-12).
    for top in ("web", "server/models", "server/language"):
        for path in sorted((stage / top).rglob("*.bin")):
            cmd.append("--include-data-files=%s=%s" % (path, path.relative_to(stage).as_posix()))
    cmd += ["--include-package-data=%s" % p for p in DATA_PACKAGES]
    # DLL nạp bằng ctypes lúc chạy: Nuitka không tự thấy và không gom theo package data.
    site = Path(__import__("mediapipe").__file__).parents[1]
    for rel in RUNTIME_DLLS:
        cmd.append("--include-data-files=%s=%s" % (site / rel, rel))
    # Visual C++ runtime (Microsoft cho phép đóng kèm ứng dụng): máy chưa cài VC++ Redistributable vẫn chạy được.
    for name in VC_RUNTIME:
        cmd.append("--include-data-files=%s=%s" % (Path("C:/Windows/System32") / name, name))
    cmd += ["--nofollow-import-to=%s" % ",".join(NO_FOLLOW)]
    cmd.append(str(stage / "launcher.py"))
    subprocess.run(cmd, check=True, cwd=stage, env=dict(__import__("os").environ, PYTHONPATH=str(stage)))
    shutil.move(str(work / exe_name), str(out / exe_name))


def build_pyinstaller(stage, out, exe_name, work):
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console",
           "--name", exe_name[:-4], "--distpath", str(out), "--workpath", str(work), "--specpath", str(out),
           "--paths", str(stage), "--collect-submodules", "server", "--hidden-import", "dc_build"]
    for p in DATA_PACKAGES + ("piper",):
        cmd += ["--collect-all", p]
    for name in NO_FOLLOW:
        cmd += ["--exclude-module", name]
    for source, dest in [(stage / "web", "web"), (stage / "server" / "models", "server/models"),
                         (stage / "server" / "language", "server/language")]:
        cmd += ["--add-data", "%s;%s" % (source, dest)]
    cmd.append(str(stage / "launcher.py"))
    subprocess.run(cmd, check=True, cwd=stage)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--edition", required=True, choices=("full", "demo"))
    parser.add_argument("--stage-only", action="store_true")
    parser.add_argument("--no-minify", action="store_true")
    parser.add_argument("--packer", default="nuitka", choices=("nuitka", "pyinstaller"))
    parser.add_argument("--work", help="thư mục tạm cho stage và build (ổ khác khi ổ dự án đầy); exe vẫn ra dist/")
    args = parser.parse_args()
    out = ROOT / "dist" / args.edition
    base = Path(args.work) / args.edition if args.work else out
    stage = base / "stage"
    exe_name = "DeafConnect%s.exe" % args.edition.capitalize()
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    copy_server(stage, args.edition)
    copy_web(stage, args.edition, not args.no_minify)
    files = check_stage(stage, args.edition)
    report = {"edition": args.edition, "packer": args.packer, "minified_js": not args.no_minify, "files": files}
    if not args.stage_only:
        (build_nuitka if args.packer == "nuitka" else build_pyinstaller)(stage, out, exe_name, base / "build")
        report["exe"] = {"name": exe_name, "bytes": (out / exe_name).stat().st_size, "sha256": sha(out / exe_name)}
        shutil.copy2(HERE / ("HUONG_DAN_%s.txt" % args.edition.upper()), out / "HUONG_DAN.txt")
    (out / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "files"}, ensure_ascii=False), len(files), "files")


if __name__ == "__main__":
    main()
