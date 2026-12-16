package io.pruvs.core;

import android.os.Bundle;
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
        return path.equals("/") || path.matches("/(?:login|register|reset|reset-password|password-reset|join|bills|projects|history|expenses|rewards|upload|receipt|bill|subscription|account|inbox|notifications|support|terms|privacy)(?:/[^/]*)*");
    }
    private static WebResourceResponse blocked() {
        return new WebResourceResponse("text/plain", "UTF-8", 403, "Forbidden",
            Collections.emptyMap(), new ByteArrayInputStream("Unavailable in Android preview".getBytes(StandardCharsets.UTF_8)));
    }
    private class CoreClient extends BridgeWebViewClient {
        CoreClient(Bridge bridge) { super(bridge); }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!core(url)) return super.shouldInterceptRequest(view, request);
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
            if ("https".equals(url.getScheme()) || "mailto".equals(url.getScheme()) || "tel".equals(url.getScheme())) {
                try { startActivity(new Intent(Intent.ACTION_VIEW, url)); } catch (Exception ignored) { }
            }
            return true;
        }
    }
}
