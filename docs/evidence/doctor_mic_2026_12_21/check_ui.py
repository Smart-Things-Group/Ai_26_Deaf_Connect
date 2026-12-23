"""Kiểm tra trình duyệt: Mic bác sĩ, xoay avatar, kết thúc phiên triệu chứng (bằng chứng 21-12-2026).

Chạy server: python -m server --host 127.0.0.1 --port 8799 --multi-session --model k16_a6 --extras --no-gemini --public-view
rồi: python docs/evidence/doctor_mic_2026_12_21/check_ui.py <thư mục tạm>. Micro là tệp giọng máy, không phải micro thật.
"""
import io, json, os, sys, time, urllib.request, wave
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, OUT = "http://127.0.0.1:8799", Path(__file__).resolve().parent
WAV = Path(sys.argv[1]).resolve() / "doctor.wav"
SAID = "Tôi là bác sĩ, tôi giúp đỡ"
SIZES = {"phone": (390, 844, True), "phone_small": (360, 640, True), "ipad": (820, 1180, True), "ipad_landscape": (1180, 820, True), "desktop": (1366, 768, False)}
CHROME = sorted((Path(os.environ["LOCALAPPDATA"]) / "ms-playwright").glob("chromium-*/chrome-win64/chrome.exe"))[-1]
results = []


def ok(name, value, detail=""):
    results.append((bool(value), name, detail)); print("PASS" if value else "FAIL", name, detail, flush=True)


def make_wav():
    request = urllib.request.Request(BASE + "/v1/voice/offline", json.dumps({"text": SAID}).encode(),
        {"Content-Type": "application/json", "X-Requested-With": "DeafConnect", "Origin": BASE})
    for _ in range(60):
        try:
            data = urllib.request.urlopen(request).read(); break
        except OSError:
            time.sleep(1)
    source = wave.open(io.BytesIO(data)); rate = source.getframerate(); sound = source.readframes(source.getnframes())
    with wave.open(str(WAV), "wb") as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(rate)
        out.writeframes(b"\0\0" * rate * 2 + sound + b"\0\0" * rate * 30)


def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth-innerWidth")


def shot_diff(a, b):
    from PIL import Image, ImageChops, ImageStat
    a, b = (Image.open(io.BytesIO(x)).convert("RGB") for x in (a, b))
    return round(sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3, 3)


# Ghi lại thứ tự ký hiệu được tô và lúc câu kết thúc.
WATCH = """()=>{window.seen=[];window.t0=performance.now();window.t1=0;
 new MutationObserver(()=>{const i=[...document.querySelectorAll('#avatar-signs li')].findIndex(x=>x.getAttribute('aria-current'));
 if(i>=0&&window.seen[window.seen.length-1]!==i)window.seen.push(i);}).observe(document.querySelector('#avatar-signs'),{subtree:true,attributes:true,childList:true});
 new MutationObserver(()=>{if(document.querySelector('#avatar-play').textContent==='Ký lại')window.t1=performance.now();}).observe(document.querySelector('#avatar-play'),{childList:true,subtree:true,characterData:true});}"""


def play(page, rotate):
    page.evaluate(WATCH)
    page.fill("#avatar-text", SAID); page.click("#avatar-sign")
    page.wait_for_function("document.querySelector('#avatar-signs li[aria-current]')")
    started = page.evaluate("performance.now()")
    if rotate:
        box = page.locator("#avatar-canvas").bounding_box(); x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y); page.mouse.down()
        for i in range(60):
            page.mouse.move(x + (i % 30) * 4, y + (i % 15) * 3); page.wait_for_timeout(16)
        page.mouse.up()
    page.wait_for_function("window.t1>0", timeout=60000)
    return page.evaluate("window.seen"), page.evaluate("window.t1") - started


def symptom_to_present(page, whole=True):
    page.click('button[data-region="whole"]'); page.click('[data-action="after-region"]')
    page.locator("[data-symptom]").first.click(); page.locator(".chip").first.click()
    page.click('[data-action="review"]'); page.click('[data-action="save"]'); page.click('[data-action="present"]')


def step_one_clean(page):
    return page.locator("#app").get_attribute("data-page") == "region" and page.locator('[data-region][aria-pressed="true"]').count() == 0 \
        and page.locator('[data-action="after-region"]').is_disabled()


make_wav()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=str(CHROME), args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
        "--use-file-for-fake-audio-capture=%s" % WAV, "--autoplay-policy=no-user-gesture-required", "--enable-unsafe-swiftshader", "--use-gl=angle", "--use-angle=d3d11"])
    for name, (w, h, touch) in SIZES.items():
        context = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch, permissions=["microphone"])
        page = context.new_page(); errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(BASE + "/"); page.click("#home-avatar")
        page.wait_for_function("document.querySelector('#avatar-loading').hidden", timeout=60000)
        ok(name + ": avatar không tràn ngang", overflow(page) <= 0)
        page.wait_for_timeout(400); canvas = page.locator("#avatar-canvas"); front = canvas.screenshot()
        page.screenshot(path=str(OUT / (name + "_avatar.png")))
        # Cảm ứng thật qua CDP (hoặc chuột), lúc đang nghỉ.
        box = canvas.bounding_box(); x, y = box["x"] + box["width"] * .4, box["y"] + box["height"] / 2
        reach = min(box["width"] * .5, 150)
        if touch:
            cdp = context.new_cdp_session(page)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
            for i in range(1, 11): cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + reach * i / 10, "y": y + 2 * i}]})
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        else:
            page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + reach, y + 20, steps=10); page.mouse.up()
        page.wait_for_timeout(200); turned = canvas.screenshot()
        ok(name + ": kéo làm đổi góc", shot_diff(front, turned) > 1, str(shot_diff(front, turned)))
        ok(name + ": hiện nút Góc mặc định", page.locator("#avatar-view").is_visible())
        page.screenshot(path=str(OUT / (name + "_turned.png")))
        page.click("#avatar-view"); page.wait_for_timeout(200)
        ok(name + ": về đúng góc ban đầu", shot_diff(front, canvas.screenshot()) == 0)
        if name in ("phone", "desktop"):
            page.evaluate("document.querySelector('#avatar-text').value=''")
            page.click("#avatar-mic"); page.wait_for_function("document.querySelector('#avatar-mic-status').textContent.startsWith('Đang nghe')", timeout=20000)
            page.screenshot(path=str(OUT / (name + "_mic.png")))
            ok(name + ": đang nghe thì khóa Ký", page.locator("#avatar-sign").is_disabled())
            page.wait_for_function("document.querySelector('#avatar-text').value.length>0", timeout=40000)
            heard = page.input_value("#avatar-text"); page.click("#avatar-mic")
            page.wait_for_function("!document.querySelector('#avatar-sign').disabled", timeout=20000)
            ok(name + ": lời nói thành chữ trong ô", "bác" in heard.lower(), heard)
            ok(name + ": chưa tự ký", page.locator("#avatar-signs li").count() == 0)
            page.screenshot(path=str(OUT / (name + "_text.png")))
            still, plain = play(page, False); page.wait_for_timeout(300); turning, rotated = play(page, True)
            ok(name + ": xoay không đổi thứ tự ký hiệu", still == turning == [0, 1, 2, 3], str(turning))
            ok(name + ": xoay không đổi thời lượng", abs(plain - rotated) < 250, "%d / %d ms" % (plain, rotated))
            page.click("#avatar-back"); page.click("#home-avatar"); page.wait_for_timeout(200)
            ok(name + ": rời màn thì về góc mặc định", page.locator("#avatar-view").is_hidden() and shot_diff(front, canvas.screenshot()) == 0)
        if name == "desktop":
            for label, dx in (("side", 168), ("back", 336)):
                page.click("#avatar-view") if page.locator("#avatar-view").is_visible() else None
                size = max(280, min(box["width"], box["height"])); dist = size * (dx / 336)
                cx = box["x"] + 10; page.mouse.move(cx, y); page.mouse.down(); page.mouse.move(cx + dist, y, steps=12); page.mouse.up()
                page.wait_for_timeout(200); canvas.screenshot(path=str(OUT / ("view_%s.png" % label)))
            page.click("#avatar-back"); page.click("#open-conversation"); page.click("#open-mic")
            page.wait_for_function("document.querySelector('#latest-turn').textContent.toLowerCase().includes('bác')", timeout=40000)
            ok("Hội thoại: Mic vẫn thành lượt nói", "Người đối diện" in page.inner_text("#latest-heading")); page.click("#open-mic")
        # ---- triệu chứng ----
        page.goto(BASE + "/web/symptom.html"); page.wait_for_selector('[data-region="whole"]')
        symptom_to_present(page)
        ok(name + ": triệu chứng không tràn", overflow(page) <= 0)
        page.screenshot(path=str(OUT / (name + "_present.png")))
        page.click('[data-action="finish"]')
        ok(name + ": chưa đọc thì hỏi lại", page.locator("#app").get_attribute("data-page") == "end-confirm")
        page.click('[data-action="back"]'); page.click("#speech"); page.wait_for_timeout(700)
        page.click('[data-action="finish"]')
        ok(name + ": đang đọc dở cũng hỏi lại", page.locator("#app").get_attribute("data-page") == "end-confirm")
        page.click('[data-action="end"]'); page.wait_for_timeout(200)
        ok(name + ": kết thúc về Bước 1, trống", step_one_clean(page))
        symptom_to_present(page); page.click("#speech")
        page.wait_for_function("document.querySelector('#status').textContent.startsWith('Đã đọc xong')", timeout=60000)
        page.screenshot(path=str(OUT / (name + "_heard.png")))
        page.click('[data-action="finish"]'); page.wait_for_timeout(200)
        ok(name + ": đọc xong thì kết thúc ngay về Bước 1", step_one_clean(page))
        page.screenshot(path=str(OUT / (name + "_restart.png")))
        symptom_to_present(page); ok(name + ": phiên mới chỉ có 1 mục", page.locator(".presenter p").count() == 1)
        page.click("#brand"); page.click('[data-action="end"]'); page.wait_for_selector("#home-page:not([hidden])")
        ok(name + ": logo về Trang chủ", True)
        page.goto(BASE + "/web/symptom.html"); page.wait_for_selector('[data-region="whole"]'); symptom_to_present(page)
        page.click("#end"); page.click('[data-action="end"]'); page.wait_for_timeout(100); page.go_back(); page.wait_for_selector("#home-page:not([hidden])")
        ok(name + ": nút Back sau khi kết thúc về Trang chủ", True)
        ok(name + ": không lỗi JS", not errors, "; ".join(errors)); context.close()
    browser.close()
failed = sum(not r[0] for r in results)
(OUT / "result.txt").write_text("\n".join(("PASS " if r[0] else "FAIL ") + r[1] + (" | " + r[2] if r[2] else "") for r in results) + "\n", "utf-8")
print(len(results), "kiểm tra,", failed, "lỗi"); sys.exit(bool(failed))
