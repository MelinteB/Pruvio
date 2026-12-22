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

    private OutputStream output;
    private String token;
    private Uri destination;
    private boolean picking;

    @PluginMethod
    public synchronized void openReport(PluginCall call) {
        String type = call.getString("type", "");
        String name = call.getString("filename", "");
        if (picking || output != null ||
            !(("application/pdf".equals(type) && name.matches("pruvs-expense-[0-9]+(-summary)?[.]pdf"))
            || ("text/csv".equals(type) && name.matches("pruvs-expense-[0-9]+[.]csv")))) {
            call.reject("Cannot start report export");
            return;
        }
        picking = true;
        try {
            startActivityForResult(call, new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType(type)
                .putExtra(Intent.EXTRA_TITLE, name), "pickReport");
        } catch (RuntimeException e) {
            picking = false;
            call.reject("Cannot open file picker", e);
        }
    }

    @ActivityCallback
    private synchronized void pickReport(PluginCall call, ActivityResult result) {
        picking = false;
        if (call == null) return;
        if (result.getResultCode() == Activity.RESULT_CANCELED) {
            call.resolve(new JSObject());
            return;
        }
        Uri uri = result.getData() == null ? null : result.getData().getData();
        if (result.getResultCode() != Activity.RESULT_OK || uri == null || !"content".equals(uri.getScheme())) {
            call.reject("No report destination");
            return;
        }
        try {
            output = getContext().getContentResolver().openOutputStream(uri, "wt");
            if (output == null) throw new IOException("Cannot open report destination");
            destination = uri;
            token = java.util.UUID.randomUUID().toString();
            JSObject response = new JSObject();
            response.put("token", token);
            call.resolve(response);
        } catch (IOException | RuntimeException e) {
            call.reject("Cannot open report destination", e);
        }
    }

    @PluginMethod
    public synchronized void writeReport(PluginCall call) {
        String data = call.getString("data", "");
        if (token == null || !token.equals(call.getString("token")) || data.isEmpty() || data.length() > 262144) {
            call.reject("Invalid report data");
            return;
        }
        try {
            output.write(Base64.decode(data, Base64.NO_WRAP));
            call.resolve();
        } catch (IOException | RuntimeException e) {
            call.reject("Cannot write report", e);
        }
    }

    private void releaseReport(boolean abort) throws IOException {
        try {
            if (output != null) output.close();
        } finally {
            output = null;
            token = null;
            Uri uri = destination;
            destination = null;
            if (abort && uri != null) {
                try { android.provider.DocumentsContract.deleteDocument(getContext().getContentResolver(), uri); }
                catch (Exception ignored) { /* Some storage providers disallow removal. */ }
            }
        }
    }

    @PluginMethod
    public synchronized void closeReport(PluginCall call) {
        if (token == null || !token.equals(call.getString("token"))) {
            call.reject("Invalid report destination");
            return;
        }
        try {
            releaseReport(Boolean.TRUE.equals(call.getBoolean("abort", false)));
            call.resolve();
        } catch (IOException | RuntimeException e) {
            call.reject("Cannot finish report", e);
        }
    }

    @Override
    protected synchronized void handleOnDestroy() {
        try { releaseReport(true); } catch (Exception ignored) {}
        super.handleOnDestroy();
    }

    @PluginMethod
    public void printReport(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            try {
                android.print.PrintManager manager = (android.print.PrintManager)
                    getActivity().getSystemService(android.content.Context.PRINT_SERVICE);
                String title = "Pruvs";
                manager.print(title, getBridge().getWebView().createPrintDocumentAdapter(title), null);
                call.resolve();
            } catch (RuntimeException e) {
                call.reject("Cannot open print dialog", e);
            }
        });
    }
}
