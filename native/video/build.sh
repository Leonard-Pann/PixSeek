#!/bin/bash
# Called in the isolated NDK builder. Each ABI has a separate static prefix.
set -euo pipefail
cd /work
export PATH="/work/android-ndk-r29/toolchains/llvm/prebuilt/linux-x86_64/bin:$PATH"
export AR=llvm-ar RANLIB=llvm-ranlib NM=llvm-nm STRIP=llvm-strip
for abi in "${@:-x86_64}"; do
  case $abi in
    x86_64) arch=x86_64; triple=x86_64-linux-android ;;
    x86) arch=x86; triple=i686-linux-android ;;
    arm64-v8a) arch=aarch64; triple=aarch64-linux-android ;;
    armeabi-v7a) arch=arm; triple=armv7a-linux-androideabi ;;
    *) exit 2 ;;
  esac
  export CC=${triple}28-clang CXX=${triple}28-clang++
  prefix=/work/$abi/dist
  export PKG_CONFIG_LIBDIR=$prefix/lib/pkgconfig
  mkdir -p "$prefix" /out/$abi
  cd /work/$abi
  cat >android.ini <<EOF
[binaries]
c = '$CC'
cpp = '$CXX'
ar = 'llvm-ar'
strip = 'llvm-strip'
[host_machine]
system = 'android'
cpu_family = '$arch'
cpu = '$arch'
endian = 'little'
[properties]
needs_exe_wrapper = true
EOF
  common=(--cross-file android.ini --prefix "$prefix" --libdir lib --default-library static --buildtype release)
  if [[ ! -f $prefix/lib/libvmaf.a ]]; then
    meson setup vmaf ../vmaf-3.2.1/libvmaf "${common[@]}" -Denable_tests=false -Denable_docs=false -Denable_tools=false -Dbuilt_in_models=false
    ninja -C vmaf -j10 install
  fi
  if [[ ! -f $prefix/lib/libdav1d.a ]]; then
    meson setup dav1d ../dav1d-1.5.3 "${common[@]}" -Denable_tests=false -Denable_tools=false
    ninja -C dav1d -j10 install
  fi
  if [[ ! -f $prefix/lib/libopus.a ]]; then
    mkdir -p opus
    (cd opus && ../../opus-1.5.2/configure --prefix="$prefix" --host="$triple" --disable-shared --enable-static --disable-extra-programs --disable-doc --with-pic && make -j10 install)
  fi
  if [[ ! -f $prefix/lib/libvpx.a ]]; then
    mkdir -p vpx
    (cd vpx && LD="$CC" ../../libvpx-1.15.2/configure --prefix="$prefix" --target=generic-gnu --enable-pic --enable-vp9-highbitdepth --disable-vp8 --disable-vp9-decoder --disable-examples --disable-tools --disable-unit-tests --disable-docs && make -j10 && make install)
  fi
  extra=()
  # x86 hand-written assembly uses absolute relocations that Android PIE rejects.
  if [[ $abi == x86 ]]; then extra+=(--disable-asm); fi
  mkdir -p ff-portable
  cd ff-portable
  if [[ ! -f ffbuild/config.mak ]]; then
    ../../ffmpeg-8.1.2/configure "${extra[@]}" --target-os=android --arch="$arch" --enable-cross-compile --cc="$CC" --cxx="$CXX" --ar="$AR" --nm="$NM" --ranlib="$RANLIB" --strip="$STRIP" \
      --extra-libs="-lc++_static -lc++abi -lm" --pkg-config=pkg-config --pkg-config-flags=--static --extra-ldflags="-Wl,-z,max-page-size=16384" --enable-pic --disable-debug --disable-doc --disable-network --disable-autodetect --disable-ffplay --disable-everything \
      --enable-jni --enable-mediacodec --enable-libvmaf --enable-libdav1d --enable-libvpx --enable-libopus --enable-zlib \
      --enable-decoder=h264,hevc,vp8,vp9,av1,libdav1d,mpeg1video,mpeg2video,mpeg4,mjpeg,wmv2,wmv3,vc1,h263,flv,ffv1,rawvideo,aac,ac3,eac3,mp3,mp2,opus,vorbis,flac,alac,pcm_s16le,pcm_s24le,pcm_f32le \
      --enable-encoder=av1_mediacodec,hevc_mediacodec,vp9_mediacodec,libvpx_vp9,libopus,ffv1,rawvideo,wrapped_avframe,pcm_s16le \
      --enable-demuxer=mov,matroska,avi,asf,mpegps,mpegts,mpegvideo,flv,ogg,yuv4mpegpipe,hevc,h264,ivf \
      --enable-muxer=matroska,null,yuv4mpegpipe,streamhash --enable-protocol=file,pipe --enable-parsers --enable-bsfs \
      --enable-indev=lavfi --enable-filter=scale,setpts,asetpts,setsar,settb,select,trim,atrim,concat,format,aformat,aresample,testsrc2,libvmaf,null,anull,buffer,buffersink,abuffer,abuffersink,transpose,hflip,vflip
  fi
  make -j10 ffmpeg ffprobe
  for tool in ffmpeg ffprobe; do
    llvm-strip "$tool" -o "/out/$abi/libpixseek$tool.so"
    llvm-readelf -d "/out/$abi/libpixseek$tool.so" | grep NEEDED
  done
done
