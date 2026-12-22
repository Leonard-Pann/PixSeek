#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends build-essential meson ninja-build python3 pkg-config nasm yasm xxd unzip xz-utils perl ca-certificates
tar xf /inputs/ffmpeg-8.1.2.tar.xz
tar xf /inputs/dav1d-1.5.3.tar.xz
tar xf /inputs/v3.2.1
case "$1" in
  android)
    unzip -q /inputs/android-ndk-r29-linux.zip
    tar xf /inputs/v1.15.2
    tar xf /inputs/opus-1.5.2.tar.gz
    bash /build/build.sh x86_64 arm64-v8a armeabi-v7a x86 ;;
  linux-x64) bash /build/linux-metric.sh ;;
  *) exit 2 ;;
esac
