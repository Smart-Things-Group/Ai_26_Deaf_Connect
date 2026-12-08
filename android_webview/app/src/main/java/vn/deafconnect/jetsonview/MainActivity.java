package vn.deafconnect.jetsonview;

import android.app.Activity;
import android.app.AlertDialog;
import android.Manifest;
import android.content.pm.PackageManager;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.http.SslError;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.util.Log;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Màn hình WebView cho server nhận diện trên Jetson (http://192.168.50.1:8090/).
 *
 * WiFi "DeafConnect" của Jetson có thể không có Internet; khi đó Android chuyển các kết nối sang 4G
 * và địa chỉ 192.168.50.1 không tới được. App buộc cả tiến trình đi qua WiFi (bindProcessToNetwork),
 * kể cả khi Android báo WiFi "không có Internet".
 * Nhấn giữ nút Quay lại (hoặc nhấn giữ màn hình báo lỗi) để đổi địa chỉ server.
 */
public final class MainActivity extends Activity {
    private static final String TAG = "DC_JETSON_VIEW";
    private static final long RETRY_MS = 3000;
    private static final long WIFI_WAIT_MS = 4000;
    private static final int CAMERA_PERMISSION_REQUEST = 42;

    private final Handler main = new Handler(Looper.getMainLooper());
    private ConnectivityManager connectivity;
    private ConnectivityManager.NetworkCallback wifiCallback;
    private WebView web;
    private TextView status;
    private SharedPreferences prefs;
    private boolean pageFailed;
    private boolean loadedOnce;
    private long lastBack;
    private PermissionRequest pendingCameraRequest;
    private WebViewSpeechBridge speechBridge;

    private final Runnable retry = this::loadServer;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences("server", MODE_PRIVATE);
        connectivity = getSystemService(ConnectivityManager.class);

        // Bản debug: xem lỗi JavaScript của trang qua chrome://inspect trên máy tính (cắm USB).
        if (BuildConfig.DEBUG) WebView.setWebContentsDebuggingEnabled(true);
        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);  // trang tự đọc câu bằng MP3
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        speechBridge = new WebViewSpeechBridge(this, web, this::serverUrl);
        web.addJavascriptInterface(speechBridge, "DeafSpeech");
        web.setBackgroundColor(Color.rgb(246, 249, 247));
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.cancel();
                pageFailed = true;
                main.removeCallbacks(retry);
                Log.w(TAG, "tls_rejected url=" + error.getUrl() + " primary_error=" + error.getPrimaryError());
                showStatus("Chứng chỉ HTTPS chưa được tin cậy hoặc không khớp địa chỉ máy chủ."
                        + "\n\nHãy kiểm tra CA pilot và địa chỉ server; không bỏ qua cảnh báo chứng chỉ.");
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (!request.isForMainFrame()) return;
                if (pageFailed) return;
                pageFailed = true;
                Log.w(TAG, "load_failed url=" + request.getUrl() + " error=" + error.getErrorCode() + " " + error.getDescription());
                showStatus("Chưa kết nối được máy chủ\n" + serverUrl()
                        + "\n\nHãy nối WiFi “DeafConnect” và bật server trên Jetson.\nTự thử lại sau 3 giây…");
                main.removeCallbacks(retry);
                main.postDelayed(retry, RETRY_MS);
            }

            @Override
            public void onPageCommitVisible(WebView view, String url) {
                // Trang đã hiện: ẩn màn hình chờ ngay, không đợi các luồng dài (ảnh xem trước) tải xong.
                if (!pageFailed) {
                    loadedOnce = true;
                    status.setVisibility(View.GONE);
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (!pageFailed) {
                    loadedOnce = true;
                    status.setVisibility(View.GONE);
                    Log.i(TAG, "page_loaded url=" + url);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest request) {
                runOnUiThread(() -> allowCameraForCurrentServer(request));
            }
            @Override public void onPermissionRequestCanceled(PermissionRequest request) {
                if (pendingCameraRequest == request) pendingCameraRequest = null;
            }
        });

        status = new TextView(this);
        status.setGravity(Gravity.CENTER);
        status.setTextSize(20);
        status.setTextColor(Color.rgb(28, 48, 52));
        status.setBackgroundColor(Color.rgb(246, 249, 247));
        status.setPadding(48, 48, 48, 48);
        status.setOnLongClickListener(v -> { askUrl(); return true; });

        FrameLayout root = new FrameLayout(this);
        root.addView(web);
        root.addView(status);
        setContentView(root);
        hideSystemBars();
        keepAboveKeyboard(root);

        showStatus("Đang tìm WiFi “DeafConnect”…");
        bindToWifi();
        // Không có WiFi (ví dụ đang thử qua cáp USB): vẫn tải bằng mạng mặc định.
        main.postDelayed(() -> { if (!loadedOnce && !pageFailed) loadServer(); }, WIFI_WAIT_MS);
    }

    /**
     * Toàn màn hình (ẩn thanh hệ thống) làm adjustResize không co WebView khi bàn phím mở: ô Nhập chữ ở đáy trang
     * bị bàn phím che. Đo phần cửa sổ còn nhìn thấy và chừa đáy đúng bằng chiều cao bàn phím.
     */
    private void keepAboveKeyboard(View root) {
        android.graphics.Rect visible = new android.graphics.Rect();
        root.getViewTreeObserver().addOnGlobalLayoutListener(() -> {
            root.getWindowVisibleDisplayFrame(visible);
            int height = root.getRootView().getHeight();
            int covered = height - visible.bottom;
            int padding = covered > height * 0.15 ? covered : 0;  // < 15% màn hình: thanh hệ thống, không phải bàn phím
            if (root.getPaddingBottom() != padding) root.setPadding(0, 0, 0, padding);
        });
    }

    /** Buộc mọi kết nối của app đi qua WiFi, kể cả WiFi không có Internet. */
    private void bindToWifi() {
        NetworkRequest request = new NetworkRequest.Builder()
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .build();
        wifiCallback = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network network) {
                boolean bound = connectivity.bindProcessToNetwork(network);
                Log.i(TAG, "wifi_available bound=" + bound);
                main.post(MainActivity.this::loadServer);
            }

            @Override
            public void onLost(Network network) {
                connectivity.bindProcessToNetwork(null);
                Log.w(TAG, "wifi_lost");
                main.post(() -> showStatus("Mất WiFi “DeafConnect”.\nĐang chờ kết nối lại…"));
            }
        };
        connectivity.requestNetwork(request, wifiCallback);
    }

    private String serverUrl() {
        return prefs.getString("url", BuildConfig.DEFAULT_URL);
    }

    private void allowCameraForCurrentServer(PermissionRequest request) {
        Uri expected = Uri.parse(serverUrl());
        Uri actual = request.getOrigin();
        boolean sameOrigin = "https".equalsIgnoreCase(expected.getScheme())
                && "https".equalsIgnoreCase(actual.getScheme())
                && expected.getHost() != null && expected.getHost().equalsIgnoreCase(actual.getHost())
                && expected.getPort() == actual.getPort();
        boolean videoOnly = request.getResources().length == 1
                && PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(request.getResources()[0]);
        if (!sameOrigin || !videoOnly) { request.deny(); return; }
        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
            return;
        }
        if (pendingCameraRequest != null) pendingCameraRequest.deny();
        pendingCameraRequest = request;
        requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA_PERMISSION_REQUEST);
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == WebViewSpeechBridge.PERMISSION_REQUEST) {
            speechBridge.onPermissionResult(results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED);
            return;
        }
        if (requestCode != CAMERA_PERMISSION_REQUEST || pendingCameraRequest == null) return;
        PermissionRequest request = pendingCameraRequest;
        pendingCameraRequest = null;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
            request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
        } else {
            request.deny();
        }
    }

    private void loadServer() {
        main.removeCallbacks(retry);
        if (speechBridge != null) speechBridge.dispose();
        pageFailed = false;
        Log.i(TAG, "load url=" + serverUrl());
        web.loadUrl(serverUrl());
    }

    private void showStatus(String text) {
        status.setText(text + "\n\n(Nhấn giữ để đổi địa chỉ máy chủ)");
        status.setVisibility(View.VISIBLE);
    }

    private void askUrl() {
        EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(serverUrl());
        new AlertDialog.Builder(this)
                .setTitle("Địa chỉ máy chủ")
                .setView(input)
                .setPositiveButton("Lưu", (d, w) -> {
                    String url = input.getText().toString().trim();
                    if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://" + url;
                    if (!url.endsWith("/")) url = url + "/";
                    prefs.edit().putString("url", url).apply();
                    loadServer();
                })
                .setNeutralButton("Mặc định", (d, w) -> {
                    prefs.edit().remove("url").apply();
                    loadServer();
                })
                .setNegativeButton("Huỷ", null)
                .show();
    }

    @Override
    public boolean onKeyLongPress(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            askUrl();
            return true;
        }
        return super.onKeyLongPress(keyCode, event);
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            event.startTracking();  // cho phép nhấn giữ
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    public boolean onKeyUp(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && !event.isCanceled() && event.isTracking()) {
            long now = System.currentTimeMillis();
            if (now - lastBack < 2000) {
                finish();
            } else {
                lastBack = now;
                Toast.makeText(this, "Nhấn Quay lại lần nữa để thoát · nhấn giữ để đổi địa chỉ", Toast.LENGTH_SHORT).show();
            }
            return true;
        }
        return super.onKeyUp(keyCode, event);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemBars();
    }

    private void hideSystemBars() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController controller = getWindow().getInsetsController();
            if (controller != null) {
                controller.hide(WindowInsets.Type.systemBars());
                controller.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        }
    }

    @Override protected void onResume() {
        super.onResume();
        if (speechBridge != null) speechBridge.resume();
    }

    @Override protected void onPause() {
        if (speechBridge != null) speechBridge.pause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        main.removeCallbacksAndMessages(null);
        if (speechBridge != null) speechBridge.shutdown();
        if (pendingCameraRequest != null) { pendingCameraRequest.deny(); pendingCameraRequest = null; }
        if (wifiCallback != null) {
            try { connectivity.unregisterNetworkCallback(wifiCallback); } catch (IllegalArgumentException ignored) { }
        }
        connectivity.bindProcessToNetwork(null);
        web.destroy();
        super.onDestroy();
    }
}
