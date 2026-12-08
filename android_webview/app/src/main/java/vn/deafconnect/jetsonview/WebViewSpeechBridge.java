package vn.deafconnect.jetsonview;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.content.Intent;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Locale;
import java.util.UUID;
import java.util.function.Supplier;

/**
 * Foreground Vietnamese STT for WebView versions without the browser SpeechRecognition API, and Vietnamese TTS with
 * Android TextToSpeech (as android_app ProductActivity.speakCommitted): Mic pauses while the app speaks.
 */
final class WebViewSpeechBridge {
    static final int PERMISSION_REQUEST = 43;
    private final Activity activity;
    private final WebView web;
    private final Supplier<String> expectedUrl;
    private final Handler main = new Handler(Looper.getMainLooper());
    private SpeechRecognizer recognizer;
    private boolean desired, stopping, pendingPermission;
    private boolean foreground = true;
    private long generation;
    private String partial = "";
    private TextToSpeech tts;
    private boolean ttsReady, resumeMicAfterTts;
    private String activeUtterance;

    WebViewSpeechBridge(Activity activity, WebView web, Supplier<String> expectedUrl) {
        this.activity = activity; this.web = web; this.expectedUrl = expectedUrl;
        tts = new TextToSpeech(activity, result -> main.post(() -> {
            ttsReady = result == TextToSpeech.SUCCESS && tts != null
                    && tts.setLanguage(new Locale("vi", "VN")) >= TextToSpeech.LANG_AVAILABLE;
            if (ttsReady) tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override public void onStart(String id) { main.post(() -> ttsUpdate(id, "Đang phát bằng giọng đọc của máy.", true)); }
                @Override public void onDone(String id) { main.post(() -> ttsUpdate(id, "Đã phát xong.", false)); }
                @Override public void onError(String id) { main.post(() -> ttsUpdate(id, "Không phát được tiếng; chữ vẫn dùng được.", false)); }
            });
        }));
    }

    @JavascriptInterface public void start() { main.post(this::requestStart); }
    @JavascriptInterface public void stop() { main.post(this::requestStop); }
    @JavascriptInterface public void speak(String text) { main.post(() -> requestSpeak(text)); }
    @JavascriptInterface public void stopSpeaking() { main.post(this::stopTts); }
    /** true khi máy có giọng đọc tiếng Việt; nếu không, trang dùng giọng của server (/v1/voice/say). */
    @JavascriptInterface public boolean canSpeak() { return ttsReady; }

    /** Dòng chẩn đoán cho trang: bản app, giọng đọc, dịch vụ nhận lời nói, quyền mic. */
    @JavascriptInterface public String status() {
        try {
            return new JSONObject()
                    .put("app", BuildConfig.VERSION_NAME)
                    .put("tts", ttsReady)
                    .put("stt", SpeechRecognizer.isRecognitionAvailable(activity))
                    .put("mic", activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO)
                            == PackageManager.PERMISSION_GRANTED)
                    .toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    private void requestSpeak(String text) {
        if (!foreground || !trustedPage() || text == null || text.trim().isEmpty()) return;
        if (!ttsReady) { emit("onStatus", "Máy chưa có giọng đọc tiếng Việt; chữ vẫn dùng được."); return; }
        if (desired || stopping) {  // như APK: tạm dừng Mic khi phát để không thu lại tiếng của chính máy
            resumeMicAfterTts = desired;
            desired = false; stopping = false; generation++; partial = "";
            main.removeCallbacksAndMessages(null); releaseRecognizer();
        }
        String id = "say-" + UUID.randomUUID();
        activeUtterance = id;
        Bundle params = new Bundle();
        if (tts.speak(text.trim(), TextToSpeech.QUEUE_FLUSH, params, id) != TextToSpeech.SUCCESS) {
            ttsUpdate(id, "Không phát được tiếng; chữ vẫn dùng được.", false);
        }
    }

    private void ttsUpdate(String id, String message, boolean speaking) {
        if (id == null || !id.equals(activeUtterance)) return;
        emit("onStatus", message);
        if (speaking) return;
        activeUtterance = null;
        if (resumeMicAfterTts && foreground) {
            resumeMicAfterTts = false;
            main.postDelayed(this::requestStart, 450);
        }
    }

    private void stopTts() {
        if (tts != null) tts.stop();
        if (activeUtterance != null) ttsUpdate(activeUtterance, "Đã dừng phát.", false);
    }

    private boolean trustedPage() {
        Uri expected = Uri.parse(expectedUrl.get()), actual = Uri.parse(web.getUrl() == null ? "" : web.getUrl());
        return expected.getScheme() != null && expected.getScheme().equalsIgnoreCase(actual.getScheme())
                && expected.getHost() != null && expected.getHost().equalsIgnoreCase(actual.getHost())
                && expected.getPort() == actual.getPort();
    }

    private void emit(String method, String value) {
        if (!trustedPage()) return;
        web.evaluateJavascript("window.deafNativeSpeech&&window.deafNativeSpeech." + method
                + "(" + JSONObject.quote(value) + ")", null);
    }

    private void requestStart() {
        if (!foreground || !trustedPage() || desired) return;
        if (!SpeechRecognizer.isRecognitionAvailable(activity)) {
            emit("onStatus", "Máy chưa có dịch vụ nhận lời nói; hãy nhập chữ.");
            return;
        }
        if (activity.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            pendingPermission = true;
            activity.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, PERMISSION_REQUEST);
            return;
        }
        desired = true; stopping = false; partial = ""; begin();
    }

    void onPermissionResult(boolean granted) {
        if (!pendingPermission) return;
        pendingPermission = false;
        if (granted && foreground) requestStart();
        else emit("onStatus", granted ? "Mic đã dừng. Phiên hội thoại vẫn mở."
                                      : "Mic chưa có quyền; bạn vẫn có thể nhập chữ.");
    }

    private void begin() {
        if (!desired || !foreground || !trustedPage()) return;
        final long owner = ++generation;
        releaseRecognizer();
        recognizer = SpeechRecognizer.createSpeechRecognizer(activity);
        recognizer.setRecognitionListener(new RecognitionListener() {
            boolean finished;
            private boolean active() { return owner == generation && !finished; }
            @Override public void onReadyForSpeech(Bundle params) { if (active()) emit("onStatus", "Mic đang nghe."); }
            @Override public void onBeginningOfSpeech() { if (active()) emit("onStatus", "Đang nghe lời nói…"); }
            @Override public void onRmsChanged(float rmsdB) {}
            @Override public void onBufferReceived(byte[] buffer) {}
            @Override public void onEndOfSpeech() { if (active()) emit("onStatus", "Đang chốt lời nói…"); }
            @Override public void onPartialResults(Bundle bundle) {
                if (!active()) return;
                String text = first(bundle);
                if (!text.equals(partial)) { partial = text; emit("onPartial", text); }
            }
            @Override public void onResults(Bundle bundle) {
                if (!active()) return;
                finished = true;
                String text = first(bundle);
                if (text.isEmpty() && stopping) text = partial;
                partial = "";
                if (!text.isEmpty()) emit("onFinal", text);
                finishCycle(owner);
            }
            @Override public void onError(int error) {
                if (!active()) return;
                finished = true;
                if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                    desired = false; stopping = false;
                    emit("onStatus", "Mic chưa có quyền; bạn vẫn có thể nhập chữ.");
                } else if (stopping && !partial.isEmpty()) emit("onFinal", partial);
                else if (desired) emit("onStatus", "Mic gián đoạn · đang thử nghe lại.");
                finishCycle(owner);
            }
            @Override public void onEvent(int type, Bundle params) {}
            @Override public void onSegmentResults(Bundle results) {}
            @Override public void onEndOfSegmentedSession() {}
        });
        Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "vi-VN");
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        try { recognizer.startListening(intent); }
        catch (RuntimeException error) {
            desired = false; releaseRecognizer();
            emit("onStatus", "Không mở được Mic; bạn vẫn có thể nhập chữ.");
        }
    }

    private String first(Bundle bundle) {
        ArrayList<String> values = bundle == null ? null : bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        return values == null || values.isEmpty() ? "" : values.get(0).trim();
    }

    private void finishCycle(long owner) {
        if (owner != generation) return;
        releaseRecognizer();
        if (stopping) {
            stopping = false; desired = false; partial = "";
            emit("onStatus", "Mic đã dừng. Phiên hội thoại vẫn mở.");
        } else if (desired) main.postDelayed(() -> { if (desired && owner == generation) begin(); }, 450);
    }

    private void requestStop() {
        if (!desired || !trustedPage()) return;
        desired = false; stopping = true;
        final long owner = generation;
        try { if (recognizer != null) recognizer.stopListening(); }
        catch (RuntimeException ignored) { finishCycle(owner); }
        main.postDelayed(() -> {
            if (stopping && owner == generation) {
                if (!partial.isEmpty()) emit("onFinal", partial);
                partial = ""; finishCycle(owner);
            }
        }, 1500);
    }

    private void releaseRecognizer() {
        if (recognizer != null) {
            recognizer.cancel(); recognizer.destroy(); recognizer = null;
        }
    }

    void resume() { foreground = true; }

    void pause() {
        foreground = false;
        resumeMicAfterTts = false;
        if (tts != null) tts.stop();
        activeUtterance = null;
        if (desired || stopping) emit("onStatus", "Mic đã dừng. Phiên hội thoại vẫn mở.");
        desired = false; stopping = false; generation++; partial = "";
        main.removeCallbacksAndMessages(null); releaseRecognizer();
    }

    void dispose() {
        resumeMicAfterTts = false;
        if (tts != null) tts.stop();
        activeUtterance = null;
        if (desired || stopping) emit("onStatus", "Mic đã dừng. Phiên hội thoại vẫn mở.");
        desired = false; stopping = false; pendingPermission = false;
        generation++; partial = "";
        main.removeCallbacksAndMessages(null); releaseRecognizer();
    }

    /** Gọi khi Activity bị huỷ: giải phóng TextToSpeech. */
    void shutdown() {
        dispose();
        if (tts != null) { tts.shutdown(); tts = null; ttsReady = false; }
    }
}
