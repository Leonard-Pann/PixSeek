param([string]$Device = 'emulator-5580',
    [string]$AndroidSdkDirectory = 'C:/Program Files (x86)/Android/android-sdk',
    [string]$JavaSdkDirectory = 'C:/Program Files (x86)/Android/openjdk/jdk-21.0.8',
    [string]$Dotnet = 'dotnet')
$ErrorActionPreference = 'Stop'
if (!$Device.StartsWith('emulator-')) { throw 'Use an isolated Android emulator for this test build.' }
$repo = Split-Path $PSScriptRoot -Parent
Push-Location $repo
try {
    $adb = Join-Path $AndroidSdkDirectory platform-tools/adb.exe
    $magick = Join-Path $repo runtimes/win-x64/native/magick.exe
    $fixtures = (New-Item -ItemType Directory -Path artifacts/photo-native/fixtures -Force).FullName
    foreach ($fixture in @('rgb8','rgb16','alpha','regions')) {
        $size = if ($fixture -eq 'regions') { '1536x1024' } else { '640x480' }
        $depth = if ($fixture -eq 'rgb16') { '16' } else { '8' }
        $arguments = @('-size',$size,'plasma:fractal','-blur','0x2')
        if ($fixture -eq 'alpha') { $arguments += @('-alpha','on','-channel','A','-fx','i/w','+channel') }
        & $magick @arguments -depth $depth -strip -define png:exclude-chunks=all (Join-Path $fixtures ($fixture + '.png'))
        if ($LASTEXITCODE) { throw 'Fixture generation failed' }
    }
    & $magick (Join-Path $fixtures rgb8.png) -strip -quality 95 (Join-Path $fixtures rgb.jpg)
    if ($LASTEXITCODE) { throw 'JPEG fixture generation failed' }
    & $Dotnet build PixSeek.Android/PixSeek.Android.csproj -c Debug -r android-x64 -p:RuntimeIdentifiers=android-x64 -p:PhotoCompressionSmoke=true "-p:AndroidSdkDirectory=$AndroidSdkDirectory" "-p:JavaSdkDirectory=$JavaSdkDirectory"
    if ($LASTEXITCODE) { throw 'Android build failed' }
    & $adb -s $Device install -r PixSeek.Android/bin/Debug/net10.0-android36.0/android-x64/app.pixseek.mobile-Signed.apk
    if ($LASTEXITCODE) { throw 'Android install failed' }
    & $adb -s $Device shell am force-stop app.pixseek.mobile
    & $adb -s $Device shell run-as app.pixseek.mobile rm -f cache/photo-smoke.json
    & $adb -s $Device shell am start -n app.pixseek.mobile/app.pixseek.mobile.PhotoCompressionSmokeActivity
    if ($LASTEXITCODE) { throw 'Android launch failed' }
    $deadline = [DateTime]::UtcNow.AddMinutes(5)
    do {
        Start-Sleep -Seconds 2
        $raw = & $adb -s $Device shell run-as app.pixseek.mobile cat cache/photo-smoke.json 2>$null
        if ($LASTEXITCODE -eq 0 -and $raw) {
            $report = $raw | ConvertFrom-Json
            if (!$report.running) {
                [IO.File]::WriteAllText((Join-Path $repo artifacts/photo-native/android-results.json), $raw)
                if ($report.error) { throw $report.error }
                if ($report.records.Count -ne 15 -or @($report.records | Where-Object attempts -eq 0).Count) { throw 'Incomplete Android photo search.' }
                if (@($report.records | Where-Object { !$_.converted -or !$_.Candidate.TechnicalValidationPassed }).Count) { throw 'An Android fixture did not produce a validated compressed image.' }
                $report.records | Select-Object fixture,mode,attempts,converted,RegionCount,elapsed | Format-Table
                return
            }
        }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw 'Android photo test timed out; inspect cache/photo-smoke-state.txt and logcat.'
} finally { Pop-Location }
