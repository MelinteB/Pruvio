# Pruvs Core iOS 1.0.23 (24)

Internal preview based on Android ba3b5fb. The macOS workflow builds two simulator packages and one unsigned production archive. Check MOBILE-ENVIRONMENT.json and SOURCE-COMMIT before testing. Only the production archive uses io.pruvs.core. Simulator packages share io.pruvs.core.qa and replace each other.

Test on a signed iPhone before distribution. Check Face ID or Touch ID after login, decline, relaunch, logout, device challenge, changed biometric enrollment, and disable. Test provider cancellation and retry, new registration, account linking, session persistence, receipt capture, notification routing, and live split updates. Biometric sign-in requires Secure Enclave hardware. The existing server protocol uses the pruvs-android-v1 prefix on both platforms.

APNs requires PRUVS_IOS_PUSH_CONFIGURED, matching provisioning and server credentials. Paid checkout remains disabled. No Apple signing credentials or store upload are included.

```sh
cd backend/business_frontend && npm ci
cd ../frontend && npm ci && npm test
cd ../../mobile/capacitor
npm install
PRUVS_MOBILE_PLATFORM=ios npm run prepareCore
cp capacitor.ios.config.json capacitor.config.json
npx cap add ios --packagemanager SPM
python3 -m venv .build-venv
.build-venv/bin/pip install Pillow==11.3.0
.build-venv/bin/python configure-ios.py
npx cap sync ios
npx cap open ios
```
Run in a disposable checkout; Android config and web source are transformed only for build. Select your Apple team in Xcode. For phone testing use a signed debug build or TestFlight. The final App Store identifier is io.pruvs.core; simulator uses io.pruvs.core.qa. Retain the same App Store identifier for subsequent releases and increment build number.

