[CmdletBinding()]
param(
    [string]$ProjectDirectory = (Join-Path $HOME 'pruvs-core-twa'),
    [switch]$Build,
    [string]$KeyStore,
    [string]$KeyAlias = 'pruvs-core-upload'
)
$ErrorActionPreference = 'Stop'
if (-not (Get-Command npx.cmd -ErrorAction SilentlyContinue)) {
    throw 'Install a supported Node.js LTS release and reopen PowerShell.'
}
$manifestUrl = 'https://pruvs.io/static/manifest.webmanifest'
$web = Invoke-RestMethod -Uri $manifestUrl -TimeoutSec 30
if ($web.start_url -ne '/' -or $web.display -ne 'standalone') {
    throw 'Unexpected production web manifest; review before packaging.'
}
New-Item -ItemType Directory -Force -Path $ProjectDirectory | Out-Null
Push-Location $ProjectDirectory
try {
    if (-not (Test-Path 'twa-manifest.json')) {
        Write-Host 'Use io.pruvs.core as application ID and Pruvs Core as name.'
        Write-Host 'Keep the start URL at / and display mode standalone.'
        Write-Host 'Use your existing Play upload key if the package was previously uploaded.'
        & npx.cmd --yes --package=@bubblewrap/cli -- bubblewrap init --manifest=$manifestUrl
        if ($LASTEXITCODE -ne 0) { throw 'Bubblewrap initialization failed.' }
    }
    $twa = Get-Content 'twa-manifest.json' -Raw | ConvertFrom-Json
    if ($twa.packageId -ne 'io.pruvs.core' -or $twa.host -ne 'pruvs.io' -or
        $twa.startUrl -ne '/' -or $twa.display -ne 'standalone') {
        throw 'Review twa-manifest.json: expected io.pruvs.core, pruvs.io, /, standalone.'
    }
    Write-Host 'Confirm the version code is higher than any previous Play upload.'
    if ($Build) {
        $argsForBuild = @('bubblewrap', 'build')
        if ($KeyStore) {
            $argsForBuild += "--signingKeyPath=$((Resolve-Path -LiteralPath $KeyStore).Path)"
            $argsForBuild += "--signingKeyAlias=$KeyAlias"
        }
        & npx.cmd --yes --package=@bubblewrap/cli -- @argsForBuild
        if ($LASTEXITCODE -ne 0) { throw 'Bubblewrap build failed.' }
        Write-Host 'Expected Play upload: app-release-bundle.aab'
        Write-Host 'Expected test install: app-release-signed.apk'
    }
    Write-Host "Project directory: $ProjectDirectory"
    Write-Host 'Full-screen mode requires the appropriate signing certificate SHA-256 on pruvs.io.'
    Write-Host 'Do not publish until Digital Asset Links, current Play target API and payment policy are verified.'
} finally { Pop-Location }
