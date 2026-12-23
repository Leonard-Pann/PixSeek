#requires -Version 7.0
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
$output = Join-Path $repo 'build/windowsbuild'
$publish = Join-Path $repo 'artifacts/publish/win-x64'
& "$repo/scripts/publish-windows.ps1"
# Remove RID-specific entries generated in the tracked NuGet locks.
dotnet restore "$repo/PixSeek.Desktop/PixSeek.Desktop.csproj" -v:q
if ($LASTEXITCODE) { throw 'Échec de la restauration NuGet après publication.' }

[void][IO.Directory]::CreateDirectory($output)
$archive = Join-Path $output 'PixSeek-win-x64.zip'
$temporary = "$archive.$([guid]::NewGuid().ToString('N')).partial"
try {
    [IO.Compression.ZipFile]::CreateFromDirectory($publish, $temporary, [IO.Compression.CompressionLevel]::Fastest, $false)
    $zip = [IO.Compression.ZipFile]::OpenRead($temporary)
    try {
        if (!$zip.GetEntry('PixSeek.exe')) { throw 'PixSeek.exe absent du ZIP.' }
    } finally { $zip.Dispose() }
    [IO.File]::Move($temporary, $archive, $true)
    Write-Output "ZIP : $archive"
} finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
}
