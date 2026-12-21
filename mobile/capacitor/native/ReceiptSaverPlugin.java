package io.pruvs.core;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.util.Base64;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.IOException;
import java.io.OutputStream;

@CapacitorPlugin(name = "ReceiptSaver")
public class ReceiptSaverPlugin extends Plugin {
    @PluginMethod
    public void save(PluginCall call) {
        String type = call.getString("type", "");
        if (!type.matches("image/(jpeg|png|webp)|application/pdf") || call.getString("data", "").isEmpty()) {
            call.reject("Invalid receipt");
            return;
        }
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(type)
                .putExtra(Intent.EXTRA_TITLE, call.getString("filename", "receipt"));
        try {
            startActivityForResult(call, intent, "writeReceipt");
        } catch (RuntimeException error) {
            call.reject("Cannot open file picker", error);
        }
    }

    @ActivityCallback
    private void writeReceipt(PluginCall call, ActivityResult result) {
        if (call == null) return;
        JSObject response = new JSObject();
        if (result.getResultCode() == Activity.RESULT_CANCELED) {
            response.put("saved", false);
            call.resolve(response);
            return;
        }
        Uri uri = result.getData() == null ? null : result.getData().getData();
        if (result.getResultCode() != Activity.RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            call.reject("No destination");
            return;
        }
        new Thread(() -> {
            try (OutputStream out = getContext().getContentResolver().openOutputStream(uri, "wt")) {
                if (out == null) throw new IOException("Cannot open destination");
                out.write(Base64.decode(call.getString("data"), Base64.DEFAULT));
            } catch (IOException | RuntimeException error) {
                call.reject("Cannot save receipt", error);
                return;
            }
            response.put("saved", true);
            call.resolve(response);
        }, "ReceiptSaver").start();
    }
}
