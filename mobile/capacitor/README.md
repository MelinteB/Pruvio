## December mobile authentication preview

This branch builds an internal test package. The bundled frontend is based on Core 7.2.14 and calls the 7.2.15 staging service at https://pruvs-core-staging.onrender.com. Use staging accounts only. Do not publish these artifacts to either store.

Run `node --test native/sign-in.test.mjs` before the normal disposable-checkout build. The prepare step selects staging for local HTTPS routing and native API requests. The browser return requires the matching server capability. Password sign-in, account verification and recovery stay in Core. Configured social providers start in the system browser. When passkeys are enabled, browser sign-in also supports the website’s passkeys. Native enrollment, social account linking and native purchase changes remain disabled.

Check on a device with a staging account. Open an invitation while logged out, select a provider, confirm the account in the browser, and return to the same invitation. Check cancel, retry, wrong account, a closed app and an expired return. A session must survive reloading the app. A failed or intercepted callback must never sign the user in. Test both languages. If the OS discarded the app while the browser was open, restart sign-in. The verifier is intentionally held only in memory.

The callback uses the installed app identifier as its URL scheme. Production release still requires verified app links, platform signing and physical device checks. Keep provider secrets on the server. Never include a sign-in URL, return code, session cookie or verifier in screenshots or logs.

# Pruvs Core Android — Capacitor migration preview

The existing React frontend is built and packaged locally into the installed Android app. It is not the previous Expo split calculator and does not use a remote server.url. Normal Core navigation stays in the app. API, media and live bill connections use the HTTPS staging origin with existing cookies and CSRF. No API credentials, database or production deployment changes are needed for this preview.

Baseline: Core 7.2.14, production commit 9060c58c7d4df5d70cc18dc2dfa9cfb8a59f2174. Android package io.pruvs.core, internal version 1.0.2 (versionCode 3; increase before any subsequent upload). This is an unsigned internal candidate, NOT approved for Google Play.

## Build in a disposable checkout
Node 24, JDK 21, Android SDK 36. Run the existing frontend tests before the Android-only overlay. Then:
```sh
cd backend/business_frontend && npm ci && cd ../frontend && npm ci && npm test && cd ../../mobile/capacitor
npm install
npm run prepareCore
npx cap add android
python3 -m pip install Pillow==11.3.0
python3 configure-android.py
npx cap sync android
cd android && ./gradlew :app:assembleDebug :app:bundleRelease
```
The prepare step modifies the checked-out frontend source only for the Android build. Do not commit generated frontend changes. Android shell dependencies need a reviewed lockfile before release.

## Release gates
- Verify real-device email login, recovery, registration, cookies, CSRF, live split, receipt camera/upload and crop, wallet/loyalty, share links, downloads, back navigation, safe areas, both themes and languages; test network loss.
- Verify the system-browser return flow before release. Native text/link sharing and Android back navigation are wired but not device-verified. Native push, verified app links and native file sharing are not yet integrated. Web push is suppressed.
- Existing entitlement display is retained but paid actions must remain disabled until Google Play Billing or an applicable approved alternative is implemented and tested server-side. Do not publish this candidate.
- Review origin interception and bridge security, especially redirects, external links, WebView permissions, API methods and production-origin cookie handling. Test against a dedicated staging build before enabling real-user access.
- Complete signing locally with the existing upload key, verify the release AAB, and upload only after acceptance. Never commit signing keys.
