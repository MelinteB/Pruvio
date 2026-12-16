# Pruvs Core Android — Capacitor migration preview

The existing production React frontend is built and packaged locally into the installed Android app. It is not the previous Expo split calculator and does not use a remote server.url. Normal Core navigation stays in the app. API, media and live bill connections use the real HTTPS production origin with existing cookies and CSRF. No API credentials, database or production deployment changes are needed for this preview.

Baseline: Core 7.2.14, production commit 9060c58c7d4df5d70cc18dc2dfa9cfb8a59f2174. Android package io.pruvs.core, initial store version 1.0.0 (versionCode 1; increase before any subsequent upload). This is an unsigned internal candidate, NOT approved for Google Play.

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
- Social sign-in and passkeys are intentionally suppressed until a native OAuth/verified app-link handoff is implemented; do not use embedded provider sign-in. Native text/link sharing and Android back navigation are wired but not device-verified. Native push, verified app links and native file sharing are not yet integrated. Web push is suppressed.
- Existing entitlement display is retained but paid actions must remain disabled until Google Play Billing or an applicable approved alternative is implemented and tested server-side. Do not publish this candidate.
- Review origin interception and bridge security, especially redirects, external links, WebView permissions, API methods and production-origin cookie handling. Test against a dedicated staging build before enabling real-user access.
- Complete signing locally with the existing upload key, verify the release AAB, and upload only after acceptance. Never commit signing keys.
