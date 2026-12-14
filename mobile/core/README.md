# Pruvs Core mobile

The Android and iOS clients provide an offline RON bill split with exact-cent allocation and native sharing. Receipt upload, history and account management open the production Core site in a system browser view. The app uses the existing Core login, account deletion and privacy pages. The language switch covers the native interface.

Run from this directory using Node 24 and npm:

    npm ci
    npm test
    npx expo prebuild
    npx expo run:android
    npx expo run:ios

For store distribution, link the project to the publisher's Expo account with EAS, verify ownership of `io.pruvs.core` in both personal store accounts, and configure signing there. Use the existing application's identifier, signing credentials and build number sequence if updating an existing listing. For a new listing the proposed mobile version is 1.0.0.

    eas build --profile production --platform all
    eas submit --profile production --platform ios --id <ios-build-id>
    eas submit --profile production --platform android --id <android-build-id>

On devices, verify receipt capture, login, account deletion entry point, browser dismissal, offline split and sharing before selecting the signed builds for review. A submission uploads a build. Complete the privacy disclosures, screenshots and review information in each publisher console and submit for public release.
