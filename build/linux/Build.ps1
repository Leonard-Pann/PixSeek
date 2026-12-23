#requires -Version 7.0
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
$lock = Join-Path $repo 'runtimes/linux-x64/native/native-lock.sha256'
$manifest = Join-Path $repo 'tools/binaries/linux-x64.lock.json'
$prepared = (Test-Path -LiteralPath $lock) -and
    (Get-Content -LiteralPath $lock -Raw) -eq (Get-FileHash -LiteralPath $manifest).Hash
if (!$prepared -and $IsWindows) { & "$repo/scripts/prepare-packaging-tools.ps1" }
& "$repo/scripts/publish-unix.ps1" -Rid linux-x64 -SkipBootstrap:$prepared `
    -ArchiveDirectory (Join-Path $repo 'build/linuxbuild')
# Remove RID-specific entries generated in the tracked NuGet locks.
dotnet restore "$repo/PixSeek.Desktop/PixSeek.Desktop.csproj" -v:q
if ($LASTEXITCODE) { throw 'Échec de la restauration NuGet après publication.' }
