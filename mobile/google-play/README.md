# Pruvs Core for Android 1.0.0

Extract the Android release archive into a folder on your Windows computer. The standalone test APK has the identifier `io.pruvs.core.qa`. Open it on an Android device to test the app. Core account, scanning and history use pruvs.io. The equal split and share sheet also work offline.

## Sign the first Play release

With a JDK on PATH, open PowerShell in the extracted folder and run:

    .\Sign-PruvsCore.ps1 -CreateKey

The script checks the unsigned bundle against SHA256SUMS before signing. Type the password at the Java prompt. The script creates the upload key in your home folder, verifies the signed bundle, and exports its public certificate. Back up the keystore and its password securely. For future releases run the same script without `-CreateKey`. If needed, use `-KeyStore` to specify the location of your backed-up keystore.

Upload `pruvs-core-play-signed.aab` to your personal Google Play Console app using Play App Signing. The production identifier is `io.pruvs.core`, version 1.0.0, version code 1. For the next Play upload, increase the version code.

The en-GB and ro-RO folders contain the store listing text and localized feature graphics. Use icon.png as the store icon. Use genuine Android screenshots from the QA run or your device. Complete the app content and developer declarations using your actual publisher details and Core data practices.
