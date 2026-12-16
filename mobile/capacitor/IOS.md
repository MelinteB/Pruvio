## December mobile authentication preview

This branch builds an internal test package. The bundled frontend is based on Core 7.2.14 and calls the 7.2.15 staging service at https://pruvs-core-staging.onrender.com. Use staging accounts only. Do not publish these artifacts to either store.

Run `node --test native/sign-in.test.mjs` before the normal disposable-checkout build. The prepare step selects staging for local HTTPS routing and native API requests. The browser return requires the matching server capability. Password sign-in, account verification and recovery stay in Core. Configured social providers start in the system browser. When passkeys are enabled, browser sign-in also supports the website’s passkeys. Native enrollment, social account linking and native purchase changes remain disabled.

Check on a device with a staging account. Open an invitation while logged out, select a provider, confirm the account in the browser, and return to the same invitation. Check cancel, retry, wrong account, a closed app and an expired return. A session must survive reloading the app. A failed or intercepted callback must never sign the user in. Test both languages. If the OS discarded the app while the browser was open, restart sign-in. The verifier is intentionally held only in memory.

The callback uses the installed app identifier as its URL scheme. Production release still requires verified app links, platform signing and physical device checks. Keep provider secrets on the server. Never include a sign-in URL, return code, session cookie or verifier in screenshots or logs.

# Pruvs iOS Capacitor preview

This is a locally bundled build of the shared production Core React source, based on Core 7.2.14. iOS uses WKWebView with a local capacitor scheme, not a remote server URL. Native HTTPS transport is configured for API requests and multipart upload; session cookies and CSRF must be verified on a real device. No production settings, secrets, or database migrations are changed. Live bill WebSocket is replaced for this preview by five-second visible-screen HTTP polling with revision-protected writes; real-time native transport remains a release gate.

## Outputs
- Simulator .app ZIP (Mac/Xcode only; cannot install on an iPhone).
- Unsigned device .xcarchive ZIP (requires Apple signing before installing/distributing).
- Simulator launch screenshot, build logs and dependency lock.

## Local build (Mac, Xcode 26+, Node 24)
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

## Not ready for public release
Verify local asset routing, first-party cookies, authenticated login/recovery, receipt upload and camera, live split polling and concurrency, wallet, localization/theme, safe areas, navigation and native sharing. Sign in with Apple where required, native passkey enrollment, push/APNs, verified universal links, file sharing/downloads and StoreKit 2 purchase/restore with server validation remain pending. Web Stripe purchase actions are disabled in this internal preview. Verify privacy declarations, SDK requirements, signing, TestFlight and App Review separately. Use only a dedicated test account; no production purchase tests.
