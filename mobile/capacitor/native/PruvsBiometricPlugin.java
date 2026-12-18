package io.pruvs.core;

import androidx.biometric.BiometricManager;
import androidx.biometric.BiometricPrompt;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.FragmentActivity;
import androidx.annotation.NonNull;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "PruvsBiometrics")
public final class PruvsBiometricPlugin extends Plugin {
    private boolean prompting;
    private static final int STRONG = BiometricManager.Authenticators.BIOMETRIC_STRONG;

    @PluginMethod
    public void check(PluginCall call) {
        int result = BiometricManager.from(getContext()).canAuthenticate(STRONG);
        JSObject out = new JSObject();
        out.put("strongBiometryIsAvailable", result == BiometricManager.BIOMETRIC_SUCCESS);
        out.put("code", result);
        call.resolve(out);
    }

    @PluginMethod
    public void authenticate(PluginCall call) {
        if (!(getActivity() instanceof FragmentActivity)) {
            call.reject("Native biometric activity is unavailable.", "activity_unavailable");
            return;
        }
        FragmentActivity activity = (FragmentActivity) getActivity();
        activity.runOnUiThread(() -> {
            if (prompting || activity.isFinishing() || activity.isDestroyed()) {
                call.reject("Biometric prompt unavailable.", "activity_unavailable");
                return;
            }
            int result = BiometricManager.from(activity).canAuthenticate(STRONG);
            if (result != BiometricManager.BIOMETRIC_SUCCESS) {
                call.reject("Strong biometrics are not currently available.", String.valueOf(result));
                return;
            }
            String reason = call.getString("reason", "Unlock Pruvs");
            if (reason == null || reason.isEmpty() || reason.length() > 120) reason = "Unlock Pruvs";
            String negative = call.getString("cancelTitle", "Cancel");
            if (negative == null || negative.isEmpty() || negative.length() > 30) negative = "Cancel";
            try {
                prompting = true;
                BiometricPrompt prompt = new BiometricPrompt(activity, ContextCompat.getMainExecutor(activity),
                    new BiometricPrompt.AuthenticationCallback() {
                        @Override public void onAuthenticationSucceeded(@NonNull BiometricPrompt.AuthenticationResult result) {
                            prompting = false;
                            call.resolve();
                        }
                        @Override public void onAuthenticationError(int code, @NonNull CharSequence message) {
                            prompting = false;
                            call.reject("Biometric authentication did not complete.", "prompt_" + code);
                        }
                    });
                prompt.authenticate(new BiometricPrompt.PromptInfo.Builder()
                    .setTitle("Pruvs")
                    .setSubtitle(reason)
                    .setAllowedAuthenticators(STRONG)
                    .setNegativeButtonText(negative)
                    .build());
            } catch (Exception exception) {
                prompting = false;
                call.reject("Could not display the biometric prompt.", "prompt_unavailable");
            }
        });
    }
}
