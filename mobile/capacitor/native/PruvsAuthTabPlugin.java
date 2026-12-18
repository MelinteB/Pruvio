package io.pruvs.core;

import android.net.Uri;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "PruvsAuthTab")
public class PruvsAuthTabPlugin extends Plugin {
    @PluginMethod
    public void available(PluginCall call) {
        JSObject result = new JSObject();
        boolean supported = false;
        try {
            supported = getActivity() instanceof MainActivity &&
                ((MainActivity) getActivity()).authBrowser() != null;
        } catch (Exception ignored) {}
        result.put("supported", supported);
        call.resolve(result);
    }

    @PluginMethod
    public void open(PluginCall call) {
        String raw = call.getString("url");
        if (!(getActivity() instanceof MainActivity) || raw == null || raw.length() > 4096) {
            call.reject("Invalid authentication request"); return;
        }
        try {
            ((MainActivity) getActivity()).openAuthTab(call, Uri.parse(raw));
        } catch (Exception ignored) {
            call.reject("Invalid authentication request");
        }
    }
}
