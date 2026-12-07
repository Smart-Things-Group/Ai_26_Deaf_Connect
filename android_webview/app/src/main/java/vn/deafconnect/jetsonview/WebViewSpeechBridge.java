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
import android.content.Intent;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.function.Supplier;

/** Foreground Vietnamese STT for WebView versions without the browser SpeechRecognition API. */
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

    WebViewSpeechBridge(Activity activity, WebView web, Supplier<String> expectedUrl) {
        this.activity = activity; this.web = web; this.expectedUrl = expectedUrl;
    }

    @JavascriptInterface public void start() { main.post(this::requestStart); }
    @JavascriptInterface public void stop() { main.post(this::requestStop); }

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
        if (desired || stopping) emit("onStatus", "Mic đã dừng. Phiên hội thoại vẫn mở.");
        desired = false; stopping = false; generation++; partial = "";
        main.removeCallbacksAndMessages(null); releaseRecognizer();
    }

    void dispose() {
        if (desired || stopping) emit("onStatus", "Mic đã dừng. Phiên hội thoại vẫn mở.");
        desired = false; stopping = false; pendingPermission = false;
        generation++; partial = "";
        main.removeCallbacksAndMessages(null); releaseRecognizer();
    }
}
