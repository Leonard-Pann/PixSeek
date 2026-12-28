#requires -Version 7.0
param([string]$AndroidSdkDirectory = '', [string]$JavaSdkDirectory = '', [switch]$Compact)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
$key = Join-Path $PSScriptRoot 'signing/pixseek-release.keystore'
$password = Join-Path $PSScriptRoot 'signing/password.txt'
$assets = Join-Path $PSScriptRoot 'assets'
foreach ($file in $key, $password, (Join-Path $assets 'asset-index.json')) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Fichier Android manquant : $file" }
}
foreach ($item in (Get-Content -LiteralPath "$assets/asset-index.json" -Raw | ConvertFrom-Json)) {
    $path = Join-Path $assets $item.Path
    if (!(Test-Path -LiteralPath $path -PathType Leaf) -or (Get-FileHash -LiteralPath $path).Hash -ne $item.Sha256) {
        throw "Ressource Android absente ou modifiée : $path"
    }
}
& "$repo/scripts/publish-android.ps1" @PSBoundParameters -SkipPrepare -KeyStore $key -PasswordFile $password `
    -AssetsDirectory $assets -OutputDirectory (Join-Path $repo 'build/androidbuild')
