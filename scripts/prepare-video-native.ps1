param([Parameter(Mandatory)][ValidateSet('android','linux-x64')][string]$Target, [switch]$Force)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$build = Join-Path $root 'native/video'
$inputs = Join-Path $root 'artifacts/android-video'
$archives = @{
    'https://downloads.videolan.org/pub/videolan/dav1d/1.5.3/dav1d-1.5.3.tar.xz' = '732010AA5EF461FA93355ED2C6C5FEDB48DDC4B74E697EAABE8907EAEB943011'
    'https://ffmpeg.org/releases/ffmpeg-8.1.2.tar.xz' = '464BEB5E7BF0C311E68B45AE2F04E9CC2AF88851ABB4082231742A74D97B524C'
    'https://codeload.github.com/Netflix/vmaf/tar.gz/refs/tags/v3.2.1' = '5DF7386911BC15FD1CA783132528748D219768AE4FC5F8E0B61184F041648092'
}
if ($Target -eq 'android') {
    $out = Join-Path $root 'runtimes/android-video'
    $expected = foreach ($abi in 'arm64-v8a','armeabi-v7a','x86_64','x86') {
        "$abi/libpixseekffmpeg.so"
        "$abi/libpixseekffprobe.so"
    }
    $archives += @{
        'https://dl.google.com/android/repository/android-ndk-r29-linux.zip' = '4ABBBCDC842F3D4879206E9695D52709603E52DD68D3C1FFF04B3B5E7A308ECF'
        'https://downloads.xiph.org/releases/opus/opus-1.5.2.tar.gz' = '65C1D2F78B9F2FB20082C38CBE47C951AD5839345876E46941612EE87F9A7CE1'
        'https://codeload.github.com/webmproject/libvpx/tar.gz/refs/tags/v1.15.2' = '26FCD3DB88045DEE380E581862A6EF106F49B74B6396EE95C2993A260B4636AA'
    }
} else {
    $out = Join-Path $root 'runtimes/linux-x64/native'
    $expected = @('ffmpeg-vmaf')
}
function Test-VideoRuntime {
    foreach ($name in $expected) {
        $path = Join-Path $out $name
        if (!(Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Item -LiteralPath $path).Length -lt 1000000) { return $false }
    }
    return $true
}
if (!$Force -and (Test-VideoRuntime)) { return }
[void][IO.Directory]::CreateDirectory($inputs)
[void][IO.Directory]::CreateDirectory($out)
foreach ($url in $archives.Keys) {
    $file = Join-Path $inputs ([IO.Path]::GetFileName($url))
    if (!(Test-Path -LiteralPath $file)) { Invoke-WebRequest -Uri $url -OutFile $file }
    if ((Get-FileHash -LiteralPath $file).Hash -ne $archives[$url]) { throw "SHA-256 mismatch: $file" }
}
docker run --rm --platform linux/amd64 -v "${inputs}:/inputs:ro" -v "${build}:/build:ro" -v "${out}:/out" -w /work `
    debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c bash /build/prepare.sh $Target
if ($LASTEXITCODE -or !(Test-VideoRuntime)) { throw "Video tools build failed: $Target" }
