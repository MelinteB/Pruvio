package io.pruvs.core;

import android.os.Bundle;
import android.graphics.Color;
import android.view.View;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowCompat;
import android.content.Intent;
import android.net.Uri;
import android.webkit.WebView;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.CookieManager;
import com.getcapacitor.BridgeActivity;
import com.getcapacitor.Bridge;
import com.getcapacitor.BridgeWebViewClient;
import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;

public class MainActivity extends BridgeActivity {
    @Override public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Bridge bridge = getBridge();
        if (bridge == null) return;
        WebView view = bridge.getWebView();
        // Own native insets instead of relying on WebView CSS env() availability.
        // Keep the entire Core viewport between the real system bars/cutout.
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        View content = findViewById(android.R.id.content);
        content.setBackgroundColor(Color.rgb(9,18,37));
        WindowCompat.getInsetsController(getWindow(), content).setAppearanceLightStatusBars(false);
        WindowCompat.getInsetsController(getWindow(), content).setAppearanceLightNavigationBars(false);
        ViewCompat.setOnApplyWindowInsetsListener(content, (target, insets) -> {
            Insets safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            target.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            return new WindowInsetsCompat.Builder(insets)
                .setInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout(), Insets.NONE)
                .build();
        });
        ViewCompat.requestApplyInsets(content);
        // Request a fresh dispatch once the native hierarchy is laid out.
        content.post(() -> ViewCompat.requestApplyInsets(content));
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(view, false);
        view.getSettings().setAllowFileAccess(false);
        // Content URIs selected through Android's file picker are needed for receipt uploads.
        view.getSettings().setAllowContentAccess(true);
        view.setWebViewClient(new CoreClient(bridge));
        if (savedInstanceState == null) view.loadUrl("https://pruvs.io/");
    }

    private static boolean core(Uri uri) {
        return "https".equals(uri.getScheme()) && "pruvs.io".equals(uri.getHost())
            && (uri.getPort() == -1 || uri.getPort() == 443) && uri.getUserInfo() == null;
    }
    private static boolean network(String path) {
        return path.equals("/api") || path.startsWith("/api/") ||
            path.equals("/notifications-api") || path.startsWith("/notifications-api/") ||
            path.startsWith("/static/") || path.equals("/favicon.ico");
    }
    private static boolean page(String path) {
        return path.equals("/") || path.matches("/(?:login|register|reset|reset-password|password-reset|join|bills|projects|history|expenses|rewards|upload|receipt|bill|subscription|account|inbox|notifications|support|terms|privacy|admin)(?:/[^/]*)*");
    }
    private static WebResourceResponse blocked() {
        return new WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden",
            Collections.emptyMap(), new ByteArrayInputStream("Unavailable in Android preview".getBytes(StandardCharsets.UTF_8)));
    }
    private class CoreClient extends BridgeWebViewClient {
        CoreClient(Bridge bridge) { super(bridge); }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!core(url)) {
                // Remote campaign images and videos are ordinary HTTPS resources,
                // not files in the locally bundled SPA. Never intercept their range requests.
                return "https".equals(url.getScheme()) && !request.isForMainFrame() ? null :
                    super.shouldInterceptRequest(view, request);
            }
            String p = url.getPath();
            if (p == null) return blocked();
            if (network(p)) {
                if (request.isForMainFrame()) return blocked();
                // Do not proxy, rewrite, or copy cookies. Chromium uses normal TLS and first-party session cookies.
                return null;
            }
            if (request.isForMainFrame() && !page(p)) return blocked();
            return super.shouldInterceptRequest(view, request);
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (core(url)) {
                String p = url.getPath();
                return p == null || !page(p);
            }
            if (!request.isForMainFrame()) return true;
            if ("https".equals(url.getScheme()) &&
                (("pruvs"+".io").equals(url.getHost()) || "pruvs-core-staging.onrender.com".equals(url.getHost()))) return true;
            if ("https".equals(url.getScheme()) || "mailto".equals(url.getScheme()) || "tel".equals(url.getScheme())) {
                try { startActivity(new Intent(Intent.ACTION_VIEW, url)); } catch (Exception ignored) { }
            }
            return true;
        }
    }
}
