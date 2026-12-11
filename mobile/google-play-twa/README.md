# Pruvs Core Android — full-screen web application (TWA)

This is the replacement packaging approach for the previous Expo shortcut menu.
It opens the existing responsive Core app at https://pruvs.io/ in a verified
Trusted Web Activity, using the existing web manifest. No duplication of the
React screens or normal navigation through a separate launcher menu.

## Windows preparation

Run Prepare-PruvsTwa.ps1 with a supported Node.js LTS installation. Bubblewrap
may install Java and the Android SDK and will request initial configuration.
Use application ID io.pruvs.core, app name Pruvs Core, host pruvs.io, start URL /,
display standalone. Confirm an increasing Play version code and current target
API requirements. If an earlier package was uploaded, retain its upload key.

    powershell -ExecutionPolicy Bypass -File .\Prepare-PruvsTwa.ps1
    powershell -ExecutionPolicy Bypass -File .\Prepare-PruvsTwa.ps1 -Build

The signed output is expected at app-release-bundle.aab in the generated project.
The local testing APK is app-release-signed.apk. The script has not been run
against the live website or Android build tools; inspect the results before use.
The CLI is resolved at execution, so record the resolved version for reproducible
subsequent builds. The existing Expo artifact remains a separate legacy kit.

## Domain verification (required)

After Play App Signing is configured, obtain the SHA-256 fingerprint from
Play Console > App integrity > App signing key certificate (not merely the
upload certificate). For a separately signed local APK, its own certificate
fingerprint is required for verification.

Publish a reviewed Digital Asset Links declaration at
https://pruvs.io/.well-known/assetlinks.json using the exact package name and
public signing certificate fingerprint. Use assetlinks.example.json as a
template only. Never publish placeholders or upload private signing keys.
No production server modifications are included in this branch.
If association fails, TWA falls back to browser UI.

## Acceptance gates

- Launch directly into the real Core home/login with no browser controls.
- Test authenticated navigation, camera/file uploads, receipt OCR, live split,
  invitations, campaigns, wallet, language switching, social login and return,
  back navigation, notifications, and loss of connectivity on physical devices.
- Third-party authentication or off-origin links can show browser UI; check
  secure return to Pruvs. Do not promise complete offline operation.
- Verify Play target SDK, signing and store listing screenshots.
- Existing Core web Stripe checkout must be reviewed for Google Play payments
  compliance. Do not submit a wrapper exposing noncompliant digital purchases.
  A compliant consumption-only or supported billing integration requires
  separate design and verification, not just a user-agent string.
- Verify privacy, deletion, reviewer access and all Play declarations.

The TWA branch is preparation only; it is not a tested or publishable AAB.
