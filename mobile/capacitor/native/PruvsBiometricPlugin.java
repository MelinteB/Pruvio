package io.pruvs.core;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.spec.ECGenParameterSpec;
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
    public void resumeState(PluginCall call) {
        if (!(getActivity() instanceof MainActivity)) {
            call.reject("Native activity unavailable.");
            return;
        }
        MainActivity activity = (MainActivity) getActivity();
        activity.runOnUiThread(() -> {
            JSObject result = new JSObject();
            result.put("lock", activity.takeResumeLock());
            call.resolve(result);
        });
    }

    @PluginMethod
    public void check(PluginCall call) {
        int result = BiometricManager.from(getContext()).canAuthenticate(STRONG);
        JSObject out = new JSObject();
        out.put("strongBiometryIsAvailable", result == BiometricManager.BIOMETRIC_SUCCESS);
        out.put("code", result);
        call.resolve(out);
    }

    private static String alias(String device) {
        if (device == null || !device.matches("[a-f0-9]{64}")) throw new IllegalArgumentException();
        return "pruvs.device.v1." + device;
    }

    private static KeyStore store() throws Exception {
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        return keys;
    }

    @PluginMethod
    public void forget(PluginCall call) {
        try {
            store().deleteEntry(alias(call.getString("device")));
            call.resolve();
        } catch (Exception e) { call.reject("Cannot remove device key."); }
    }

    private static Signature signingKey(String name, boolean create) throws Exception {
        if (create) {
            if (store().containsAlias(name)) throw new IllegalArgumentException();
            KeyPairGenerator generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC,"AndroidKeyStore");
            KeyGenParameterSpec.Builder spec = new KeyGenParameterSpec.Builder(name,KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256)
                .setUserAuthenticationRequired(true);
            if (android.os.Build.VERSION.SDK_INT >= 24) spec.setInvalidatedByBiometricEnrollment(true);
            if (android.os.Build.VERSION.SDK_INT >= 30) spec.setUserAuthenticationParameters(0,KeyProperties.AUTH_BIOMETRIC_STRONG);
            generator.initialize(spec.build());
            generator.generateKeyPair();
        }
        Signature signature = Signature.getInstance("SHA256withECDSA");
        signature.initSign((PrivateKey) store().getKey(name,null));
        return signature;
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
                String action = call.getString("action");
                String device = call.getString("device");
                String nonce = call.getString("nonce");
                boolean enroll = "enroll".equals(action);
                if (action != null && ((!enroll && !"login".equals(action)) || nonce == null || !nonce.matches("[a-f0-9]{64}"))) {
                    call.reject("Invalid device challenge."); return;
                }
                Signature signature = action == null ? null : signingKey(alias(device),enroll);
                prompting = true;
                BiometricPrompt prompt = new BiometricPrompt(activity, ContextCompat.getMainExecutor(activity),
                    new BiometricPrompt.AuthenticationCallback() {
                        @Override public void onAuthenticationSucceeded(@NonNull BiometricPrompt.AuthenticationResult result) {
                            prompting = false;
                            if (signature == null) { call.resolve(); return; }
                            try {
                                Signature authorized = result.getCryptoObject().getSignature();
                                authorized.update(("pruvs-android-v1:"+action+":"+device+":"+nonce).getBytes(StandardCharsets.UTF_8));
                                JSObject proof = new JSObject();
                                proof.put("signature",Base64.encodeToString(authorized.sign(),Base64.NO_WRAP));
                                if (enroll) proof.put("public_key",Base64.encodeToString(store().getCertificate(alias(device)).getPublicKey().getEncoded(),Base64.NO_WRAP));
                                call.resolve(proof);
                            } catch (Exception e) { call.reject("Device verification failed.", "invalid_key"); }
                        }
                        @Override public void onAuthenticationError(int code, @NonNull CharSequence message) {
                            prompting = false;
                            call.reject("Biometric authentication did not complete.", "prompt_" + code);
                        }
                    });
                BiometricPrompt.PromptInfo info = new BiometricPrompt.PromptInfo.Builder()
                    .setTitle("Pruvs")
                    .setSubtitle(reason)
                    .setAllowedAuthenticators(STRONG)
                    .setNegativeButtonText(negative)
                    .build();
                if (signature == null) prompt.authenticate(info);
                else prompt.authenticate(info,new BiometricPrompt.CryptoObject(signature));
            } catch (java.security.GeneralSecurityException | IllegalArgumentException exception) {
                prompting = false;
                call.reject("Set up fingerprint access again.", "invalid_key");
            } catch (Exception exception) {
                prompting = false;
                call.reject("Could not display the biometric prompt.", "prompt_unavailable");
            }
        });
    }
}
