[CmdletBinding()]
param(
    [string]$Bundle = (Join-Path $PSScriptRoot 'pruvs-core-unsigned.aab'),
    [string]$KeyStore = (Join-Path $HOME 'pruvs-core-upload.p12'),
    [string]$KeyAlias = 'pruvs-core-upload',
    [switch]$CreateKey
)
$ErrorActionPreference = 'Stop'
foreach ($name in 'keytool', 'jarsigner') {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        throw "Install a JDK and add its bin directory to PATH so $name is available."
    }
}
$Bundle = (Resolve-Path -LiteralPath $Bundle).Path
$folder = Split-Path -Parent $Bundle
$output = Join-Path $folder 'pruvs-core-play-signed.aab'
$certificate = Join-Path $folder 'pruvs-core-upload-cert.pem'
if (Test-Path -LiteralPath $output) { throw "Move the existing signed bundle before signing again: $output" }
$checksums = Join-Path $folder 'SHA256SUMS'
$expected = (Get-Content -LiteralPath $checksums | Where-Object { $_ -match '^[a-fA-F0-9]{64}  pruvs-core-unsigned\.aab$' })
if (@($expected).Count -ne 1 -or (Get-FileHash -LiteralPath $Bundle -Algorithm SHA256).Hash -ne ($expected -split ' ')[0]) {
    throw 'The Android bundle does not match the SHA256SUMS file in this release.'
}
if ($CreateKey) {
    if (Test-Path -LiteralPath $KeyStore) { throw "The upload keystore already exists. Omit -CreateKey to use it." }
    & keytool -genkeypair -storetype PKCS12 -keystore $KeyStore -alias $KeyAlias -keyalg RSA -keysize 3072 -validity 10000 -dname 'CN=Pruvs Core Android Upload'
    if ($LASTEXITCODE -ne 0) { throw 'Upload key creation failed.' }
}
if (-not (Test-Path -LiteralPath $KeyStore -PathType Leaf)) { throw 'Use -CreateKey for a first release or supply your existing -KeyStore path.' }
$temp = Join-Path $folder ("pruvs-" + [guid]::NewGuid().ToString() + ".aab")
try {
    & jarsigner -keystore $KeyStore -digestalg SHA-256 -sigalg SHA256withRSA -signedjar $temp $Bundle $KeyAlias
    if ($LASTEXITCODE -ne 0) { throw 'Signing failed.' }
    & jarsigner -verify -strict -keystore $KeyStore $temp $KeyAlias
    if ($LASTEXITCODE -ne 0) { throw 'Signature verification failed.' }
    & keytool -exportcert -rfc -keystore $KeyStore -alias $KeyAlias -file $certificate
    if ($LASTEXITCODE -ne 0) { throw 'Unable to export the public upload certificate.' }
    Move-Item -LiteralPath $temp -Destination $output
    Write-Output "Google Play bundle: $output"
    Write-Output "Public upload certificate: $certificate"
    Write-Output "Keep a protected backup of $KeyStore and its password for future updates."
} finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp }
}
