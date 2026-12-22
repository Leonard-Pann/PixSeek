#!/bin/bash
# Keep the distribution FFmpeg (GPU drivers and media formats) for encoding.
# This offline helper decodes the short reference/trial pairs for libvmaf only.
set -euo pipefail
cd /work
prefix=/work/linux/dist
mkdir -p linux/ff
cd linux
common=(--prefix "$prefix" --libdir lib --default-library static --buildtype release)
meson setup vmaf ../vmaf-3.2.1/libvmaf "${common[@]}" -Denable_tests=false -Denable_docs=false -Denable_tools=false -Dbuilt_in_models=false
ninja -C vmaf -j5 install
meson setup dav1d ../dav1d-1.5.3 "${common[@]}" -Denable_tests=false -Denable_tools=false
ninja -C dav1d -j5 install
cd ff
export PKG_CONFIG_PATH=$prefix/lib/pkgconfig
../../ffmpeg-8.1.2/configure --pkg-config-flags=--static --extra-libs="-lstdc++ -lm" \
  --disable-debug --disable-doc --disable-network --disable-autodetect --disable-ffplay --disable-ffprobe --disable-everything \
  --enable-libvmaf --enable-libdav1d --enable-decoder=libdav1d,av1,hevc,vp9,rawvideo,ffv1 --enable-encoder=wrapped_avframe \
  --enable-demuxer=matroska,yuv4mpegpipe --enable-muxer=null --enable-protocol=file,pipe --enable-parsers \
  --enable-filter=scale,setpts,setsar,settb,trim,format,libvmaf,null,buffer,buffersink
make -j5 ffmpeg
strip ffmpeg -o /out/ffmpeg-vmaf
