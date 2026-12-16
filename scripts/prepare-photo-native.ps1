param([string]$CMake = 'cmake', [string]$Ninja = 'ninja', [string]$Ndk = '',
    [string[]]$Abis = @('arm64-v8a','armeabi-v7a','x86_64','x86'), [int]$Jobs = 6, [switch]$Diagnostics)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
Push-Location $repo
try {
    if (!(Get-Command $CMake -ErrorAction SilentlyContinue) -and $IsWindows) {
        $vswhere = "${env:ProgramFiles(x86)}/Microsoft Visual Studio/Installer/vswhere.exe"
        if (Test-Path -LiteralPath $vswhere) { $CMake = & $vswhere -latest -products '*' -find 'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe' | Select-Object -First 1 }
    }
    if (!(Get-Command $Ninja -ErrorAction SilentlyContinue) -and $IsWindows) {
        $vswhere = "${env:ProgramFiles(x86)}/Microsoft Visual Studio/Installer/vswhere.exe"
        if (Test-Path -LiteralPath $vswhere) { $Ninja = & $vswhere -latest -products '*' -find 'Common7/IDE/CommonExtensions/Microsoft/CMake/Ninja/ninja.exe' | Select-Object -First 1 }
    }
    $root = (New-Item -ItemType Directory -Path artifacts/photo-native -Force).FullName
    $lock = Get-Content tools/binaries/photo-native.lock.json -Raw | ConvertFrom-Json
    $source = Join-Path $root src/libjxl
    if (!(Test-Path -LiteralPath (Join-Path $source .git))) {
        git clone --no-checkout $lock.repository $source
        if ($LASTEXITCODE) { throw 'libjxl clone failed' }
    }
    # zlib's upstream CMake renames this tracked header during out-of-tree configuration.
    $zlib = Join-Path $source third_party/zlib
    if (!(Test-Path -LiteralPath (Join-Path $zlib zconf.h)) -and (Test-Path -LiteralPath (Join-Path $zlib zconf.h.included))) {
        Move-Item -LiteralPath (Join-Path $zlib zconf.h.included) -Destination (Join-Path $zlib zconf.h)
    }
    if ((git -C $source status --porcelain --untracked-files=no)) { throw 'Native source checkout contains local edits.' }
    git -C $source checkout --detach $lock.commit
    if ($LASTEXITCODE) { throw 'libjxl checkout failed' }
    $submodules = @($lock.submodules.PSObject.Properties | ForEach-Object { 'third_party/' + $_.Name })
    git -C $source submodule update --init --depth 1 -- $submodules
    if ($LASTEXITCODE) { throw 'libjxl dependencies unavailable' }
    foreach ($entry in $lock.submodules.PSObject.Properties) {
        if ((git -C (Join-Path $source ('third_party/' + $entry.Name)) rev-parse HEAD) -ne $entry.Value) { throw ('Unexpected native dependency: ' + $entry.Name) }
    }
    if (!$Ndk) {
        $Ndk = Join-Path $repo artifacts/android/toolchain/android-ndk-r30
        if (!(Test-Path -LiteralPath $Ndk)) { $Ndk = Join-Path $root toolchain/android-ndk-r30 }
    }
    if (!(Test-Path -LiteralPath (Join-Path $Ndk source.properties))) {
        $asset = (Get-Content tools/binaries/android.lock.json -Raw | ConvertFrom-Json).ndk
        $toolchain = (New-Item -ItemType Directory -Path (Split-Path $Ndk -Parent) -Force).FullName
        $archive = Join-Path $toolchain android-ndk-r30-windows.zip
        if (!(Test-Path -LiteralPath $archive) -or (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $asset.sha256) {
            Invoke-WebRequest $asset.url -OutFile ($archive + '.partial')
            if ((Get-FileHash -LiteralPath ($archive + '.partial') -Algorithm SHA256).Hash -ne $asset.sha256) { throw 'NDK checksum mismatch' }
            Move-Item -LiteralPath ($archive + '.partial') -Destination $archive -Force
        }
        & "$PSScriptRoot/prepare-packaging-tools.ps1"
        & artifacts/cross-build/downloads/7zip/7z.exe x $archive "-o$toolchain" -y -bso0 -bsp0
        if ($LASTEXITCODE) { throw 'NDK extraction failed' }
    }
    foreach ($abi in $Abis) {
        if ($abi -notin @('arm64-v8a','armeabi-v7a','x86_64','x86')) { throw 'Unsupported Android ABI' }
        $build = Join-Path $root ('build/android-' + $abi)
        & $CMake -S native/photo -B $build -G Ninja "-DCMAKE_MAKE_PROGRAM=$Ninja" "-DCMAKE_TOOLCHAIN_FILE=$Ndk/build/cmake/android.toolchain.cmake" "-DANDROID_ABI=$abi" -DANDROID_PLATFORM=android-28 -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Release "-DPIXSEEK_JXL_SOURCE=$source" "-DPIXSEEK_PHOTO_TRACE=$($Diagnostics ? 'ON' : 'OFF')"
        if ($LASTEXITCODE) { throw "Native configuration failed: $abi" }
        & $CMake --build $build --target pixseekphoto pixseekphoto_probe -j $Jobs
        if ($LASTEXITCODE) { throw "Native build failed: $abi" }
        $destination = (New-Item -ItemType Directory -Path "runtimes/android/$abi" -Force).FullName
        Copy-Item -LiteralPath (Join-Path $build libpixseekphoto.so) -Destination $destination -Force
        $strip = Join-Path $Ndk toolchains/llvm/prebuilt/windows-x86_64/bin/llvm-strip.exe
        if (Test-Path -LiteralPath $strip) {
            & $strip --strip-debug (Join-Path $destination libpixseekphoto.so)
            if ($LASTEXITCODE) { throw "Native strip failed: $abi" }
        }
    }
    $licenses = (New-Item -ItemType Directory -Path licenses/photo -Force).FullName
    Copy-Item -LiteralPath (Join-Path $source LICENSE) -Destination (Join-Path $licenses libjxl.txt) -Force
    foreach ($entry in @(@('brotli','LICENSE'),@('highway','LICENSE'),@('libjpeg-turbo','LICENSE.md'),@('libpng','LICENSE'),@('skcms','LICENSE'),@('zlib','LICENSE'))) {
        Copy-Item -LiteralPath (Join-Path $source ('third_party/' + $entry[0] + '/' + $entry[1])) -Destination (Join-Path $licenses ($entry[0] + '.txt')) -Force
    }
    Copy-Item tools/binaries/photo-native.lock.json $licenses -Force
    $apngSource = [IO.File]::ReadAllText((Join-Path $source lib/extras/dec/apng.cc))
    $licenseStart = $apngSource.IndexOf('/* APNG Disassembler 2.8')
    $licenseEnd = $apngSource.IndexOf('*/', $licenseStart) + 2
    [IO.File]::WriteAllText((Join-Path $licenses apngdis.txt), $apngSource.Substring($licenseStart, $licenseEnd - $licenseStart))
} finally { Pop-Location }
