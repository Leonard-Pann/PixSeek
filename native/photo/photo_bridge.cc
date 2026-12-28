// C ABI for the C# photo engine. Third-party implementation stays in the pinned libjxl tree.
#if defined(__ANDROID__) && defined(PIXSEEK_PHOTO_TRACE)
#include <android/log.h>
#endif
#include <jxl/decode.h>
#ifdef __ANDROID__
#include <android/asset_manager_jni.h>
#include <cstdio>
#endif
#include <jxl/thread_parallel_runner.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include "lib/extras/codec.h"
#include "lib/extras/dec/decode.h"
#include "lib/extras/dec/jxl.h"
#include "lib/extras/enc/jxl.h"
#include "lib/extras/packed_image_convert.h"
#include "lib/extras/size_constraints.h"
#include "lib/jxl/memory_manager_internal.h"
#include "tools/ssimulacra2.h"
#if defined(__ANDROID__) && defined(PIXSEEK_PHOTO_TRACE)
#include <android/log.h>
#define PXP_STAGE(text) __android_log_write(ANDROID_LOG_INFO,"PixSeekPhoto",text)
#else
#define PXP_STAGE(text) ((void)0)
#endif

#ifdef _WIN32
#define PX extern "C" __declspec(dllexport)
#else
#define PX extern "C" __attribute__((visibility("default")))
#endif
using jxl::extras::PackedPixelFile;
struct Photo { PackedPixelFile pixels; std::vector<uint8_t> original; int codec = 0; bool metadata_safe = true; };
struct PhotoInfo { uint32_t width, height, depth, color_channels, alpha_bits, frames, orientation, codec, supported; };
static thread_local std::string last_error;
static void Require(bool condition, const char* message) { if (!condition) throw std::runtime_error(message); }
template<class T, class F> static T Guard(T fallback, F operation) {
  try { last_error.clear(); return operation(); }
  catch (const std::exception& e) { last_error = e.what(); }
  catch (...) { last_error = "Native photo operation failed"; }
  return fallback;
}
static bool Contains(const std::vector<uint8_t>& data, const char* text) {
  return std::search(data.begin(), data.end(), text, text + std::strlen(text)) != data.end();
}
static bool SafeMetadata(const std::vector<uint8_t>& data, int codec) {
  if (codec == 2) { // Unknown PNG text is not silently discarded when exporting to JXL.
    for (size_t p = 8; p + 12 <= data.size();) {
      uint32_t n = (uint32_t(data[p]) << 24) | (uint32_t(data[p+1]) << 16) | (uint32_t(data[p+2]) << 8) | data[p+3];
      if (n > data.size() - p - 12) return false;
      const auto* type = data.data() + p + 4;
      if (!std::memcmp(type, "tEXt", 4) || !std::memcmp(type, "zTXt", 4)) return false;
      if (!std::memcmp(type, "iTXt", 4) && (n < 18 || std::memcmp(data.data()+p+8, "XML:com.adobe.xmp", 17))) return false;
      p += n + 12;
    }
  }
  if (codec == 1) {
    size_t p = 2;
    while (p + 4 <= data.size() && data[p] == 0xff) {
      while (p < data.size() && data[p] == 0xff) ++p;
      if (p >= data.size()) return false;
      const auto marker = data[p++];
      if (marker == 0xda || marker == 0xd9) break;
      if (marker == 0x01 || (marker >= 0xd0 && marker <= 0xd7)) continue;
      if (p + 2 > data.size()) return false;
      const size_t n = (size_t(data[p]) << 8) | data[p+1];
      if (n < 2 || n > data.size() - p) return false;
      const auto* payload = data.data() + p + 2;
      if (marker == 0xfe || marker == 0xed) return false; // Comments/IPTC need an explicit transport adapter.
      if (marker >= 0xe0 && marker <= 0xef) {
        bool known = marker == 0xe0 && n >= 16 && !std::memcmp(payload, "JFIF\0", 5) && payload[7] == 0 && payload[12] == 0 && payload[13] == 0;
        known |= marker == 0xe1 && ((n >= 8 && !std::memcmp(payload, "Exif\0\0", 6)) ||
          (n >= 31 && !std::memcmp(payload, "http://ns.adobe.com/xap/1.0/\0", 29)));
        known |= marker == 0xe2 && n >= 16 && !std::memcmp(payload, "ICC_PROFILE\0", 12);
        if (!known) return false;
      }
      p += n;
    }
  }
  return true;
}
static void CopyHeader(const PackedPixelFile& source, PackedPixelFile* dest, bool metadata) {
  dest->info = source.info; dest->color_encoding = source.color_encoding;
  dest->primary_color_representation = source.primary_color_representation;
  dest->icc = source.icc; dest->orig_icc = source.orig_icc;
  dest->input_bitdepth = source.input_bitdepth; dest->extra_channels_info = source.extra_channels_info;
  if (metadata) dest->metadata = source.metadata;
}
static jxl::Status Crop(const Photo& source, int x, int y, int width, int height, Photo* result) {
  Require(x >= 0 && y >= 0 && width > 0 && height > 0 && uint64_t(x)+width <= source.pixels.info.xsize &&
    uint64_t(y)+height <= source.pixels.info.ysize, "Invalid crop bounds");
  CopyHeader(source.pixels, &result->pixels, false);
  result->pixels.info.xsize = width; result->pixels.info.ysize = height;
  result->pixels.info.orientation = JXL_ORIENT_IDENTITY;
  const auto& input = source.pixels.frames[0].color;
  JXL_ASSIGN_OR_RETURN(auto frame, jxl::extras::PackedFrame::Create(width, height, input.format));
  for (int row = 0; row < height; row++)
    std::memcpy(frame.color.pixels(row, 0, 0), input.const_pixels(y + row, x, 0), width * input.pixel_stride());
  result->pixels.frames.emplace_back(std::move(frame));
  return true;
}
static std::unique_ptr<Photo> Open(const uint8_t* bytes, size_t count) {
  PXP_STAGE("open buffer");
  Require(bytes && count > 0 && count <= 512ULL*1024*1024, "Invalid image buffer size");
  if (count >= 8 && !std::memcmp(bytes,"\x89PNG\r\n\x1a\n",8)) {
    // Reject animation before allocating frames; originals are exported unchanged.
    for (size_t p=8;p+12<=count;) {
      const uint32_t n=(uint32_t(bytes[p])<<24)|(uint32_t(bytes[p+1])<<16)|(uint32_t(bytes[p+2])<<8)|bytes[p+3];
      Require(n<=count-p-12,"Invalid PNG chunk");
      if (!std::memcmp(bytes+p+4,"acTL",4)) {
        Require(n==8 && bytes[p+8]==0 && bytes[p+9]==0 && bytes[p+10]==0 && bytes[p+11]==1,"Animated PNG is preserved unchanged");
      }
      p+=n+12;
    }
  }
  auto result = std::make_unique<Photo>();
  const auto signature = JxlSignatureCheck(bytes, count);
  const bool png=count>=8 && !std::memcmp(bytes,"\x89PNG\r\n\x1a\n",8);
  const bool jpeg=count>=2 && bytes[0]==0xff && bytes[1]==0xd8;
  const bool pnm=count>=2 && bytes[0]=='P' && ((bytes[1]>='1' && bytes[1]<='7') || bytes[1]=='F' || bytes[1]=='f' || bytes[1]=='G');
  Require(signature==JXL_SIG_CODESTREAM || signature==JXL_SIG_CONTAINER || png || jpeg || pnm,"Unsupported image signature; original preserved");
  if (signature == JXL_SIG_CODESTREAM || signature == JXL_SIG_CONTAINER) {
    std::unique_ptr<JxlDecoder,decltype(&JxlDecoderDestroy)> header(JxlDecoderCreate(nullptr),JxlDecoderDestroy);
    Require(bool(header),"Decoder allocation failed");
    Require(JxlDecoderSubscribeEvents(header.get(),JXL_DEC_BASIC_INFO)==JXL_DEC_SUCCESS,"Decoder setup failed");
    JxlDecoderSetInput(header.get(),bytes,count); JxlDecoderCloseInput(header.get());
    Require(JxlDecoderProcessInput(header.get())==JXL_DEC_BASIC_INFO,"Invalid JXL header");
    JxlBasicInfo basic;
    Require(JxlDecoderGetBasicInfo(header.get(),&basic)==JXL_DEC_SUCCESS && !basic.have_animation &&
      uint64_t(basic.xsize)*basic.ysize <= (sizeof(void*)==8?32000000:16000000),"Animated or oversized JXL is preserved unchanged");
    jxl::extras::JXLDecompressParams options;
    options.keep_orientation = true;
    options.output_bitdepth.type = JXL_BIT_DEPTH_FROM_CODESTREAM;
    for (uint32_t c : {1u,2u,3u,4u}) options.accepted_formats.push_back({c,JXL_TYPE_FLOAT,JXL_NATIVE_ENDIAN,0});
    size_t consumed = 0;
    Require(jxl::extras::DecodeImageJXL(bytes,count,options,&consumed,&result->pixels), "JXL decoding failed");
    result->codec = 3;
  } else {
    PXP_STAGE("decode bytes");
    jxl::SizeConstraints bounds; bounds.dec_max_pixels = sizeof(void*) == 8 ? 32000000 : 16000000;
    jxl::extras::Codec codec;
    Require(bool(jxl::extras::DecodeBytes(jxl::Span<const uint8_t>(bytes,count),{},&result->pixels,&bounds,&codec)), "Unsupported image or decode failed");
    PXP_STAGE("bytes decoded");
    result->codec = codec == jxl::extras::Codec::kJPG ? 1 : codec == jxl::extras::Codec::kPNG ? 2 : 4;
  }
  result->original.assign(bytes,bytes+count);
  result->metadata_safe = SafeMetadata(result->original,result->codec);
  PXP_STAGE("open complete");
  return result;
}
static jxl::Status Score(const Photo& reference, const Photo& candidate, double* score) {
  JxlMemoryManager manager;
  JXL_RETURN_IF_ERROR(jxl::MemoryManagerInit(&manager,nullptr));
  jxl::CodecInOut a(&manager), b(&manager);
  JXL_RETURN_IF_ERROR(jxl::extras::ConvertPackedPixelFileToCodecInOut(reference.pixels,nullptr,&a));
  JXL_RETURN_IF_ERROR(jxl::extras::ConvertPackedPixelFileToCodecInOut(candidate.pixels,nullptr,&b));
  JXL_ASSIGN_OR_RETURN(auto black,ComputeSSIMULACRA2(a.Main(),b.Main(),0.0f));
  *score = black.Score();
  if (reference.pixels.info.alpha_bits) {
    JXL_ASSIGN_OR_RETURN(auto white,ComputeSSIMULACRA2(a.Main(),b.Main(),1.0f));
    *score = std::min(*score,white.Score());
  }
  return true;
}
PX const char* pxp_error() { return last_error.c_str(); }
PX uint32_t pxp_abi() { return 1; }
#ifdef __ANDROID__
// Android's ImageDecoder may not recognize the JXL images we export. Return a
// bounded ARGB preview for Bitmap.createBitmap, with orientation applied by libjxl.
PX void* pxp_jxl_preview(const uint8_t* bytes, size_t count, int max_edge, int* width, int* height) {
  return Guard<void*>(nullptr, [&]() -> void* {
    Require(bytes && count && max_edge > 0 && max_edge <= 4096 && width && height, "Invalid JXL request");
    std::unique_ptr<JxlDecoder, decltype(&JxlDecoderDestroy)> dec(JxlDecoderCreate(nullptr), JxlDecoderDestroy);
    Require(dec && JxlDecoderSubscribeEvents(dec.get(), JXL_DEC_BASIC_INFO | JXL_DEC_FULL_IMAGE) == JXL_DEC_SUCCESS,
            "JXL decoder unavailable");
    Require(JxlDecoderSetInput(dec.get(), bytes, count) == JXL_DEC_SUCCESS, "Invalid JXL input");
    JxlDecoderCloseInput(dec.get());
    JxlBasicInfo info{};
    Require(JxlDecoderProcessInput(dec.get()) == JXL_DEC_BASIC_INFO &&
            JxlDecoderGetBasicInfo(dec.get(), &info) == JXL_DEC_SUCCESS && info.xsize && info.ysize &&
            uint64_t(info.xsize) * info.ysize <= (sizeof(void*) == 8 ? 32000000 : 16000000),
            "Invalid or oversized JXL image");
    const JxlPixelFormat format{4, JXL_TYPE_UINT8, JXL_NATIVE_ENDIAN, 0};
    Require(JxlDecoderProcessInput(dec.get()) == JXL_DEC_NEED_IMAGE_OUT_BUFFER, "Invalid JXL frame");
    const size_t w = info.xsize, h = info.ysize;
    std::vector<uint8_t> rgba(w * h * 4);
    Require(JxlDecoderSetImageOutBuffer(dec.get(), &format, rgba.data(), rgba.size()) == JXL_DEC_SUCCESS &&
            JxlDecoderProcessInput(dec.get()) == JXL_DEC_FULL_IMAGE, "JXL decoding failed");
    const double scale = std::min(1.0, double(max_edge) / std::max(w, h));
    *width = std::max(1, int(w * scale));
    *height = std::max(1, int(h * scale));
    auto output = std::make_unique<std::vector<uint8_t>>(*width * *height * 4);
    for (int y = 0; y < *height; ++y) {
      for (int x = 0; x < *width; ++x) {
        uint64_t sums[4]{};
        size_t pixels = 0;
        for (size_t j = y * h / *height; j < (y + 1) * h / *height; ++j)
          for (size_t i = x * w / *width; i < (x + 1) * w / *width; ++i) {
            for (int k = 0; k < 4; ++k) sums[k] += rgba[(j * w + i) * 4 + k];
            ++pixels;
          }
        auto* dst = output->data() + (y * *width + x) * 4;
        dst[0] = sums[2] / pixels; dst[1] = sums[1] / pixels;
        dst[2] = sums[0] / pixels; dst[3] = sums[3] / pixels;
      }
    }
    return output.release();
  });
}
PX int pxp_copy_asset(JNIEnv* env,jobject java_assets,const char* name,const char* destination) {
  return Guard(0,[&] {
    Require(env && java_assets && name && destination,"Invalid asset copy request");
    auto* manager=AAssetManager_fromJava(env,java_assets);
    Require(manager,"Asset manager unavailable");
    std::unique_ptr<AAsset,decltype(&AAsset_close)> asset(AAssetManager_open(manager,name,AASSET_MODE_STREAMING),AAsset_close);
    Require(bool(asset),"Bundled asset unavailable");
    std::unique_ptr<FILE,decltype(&fclose)> output(fopen(destination,"wb"),fclose);
    Require(bool(output),"Asset destination cannot be written");
    uint8_t buffer[65536]; int count;
    while ((count=AAsset_read(asset.get(),buffer,sizeof(buffer)))>0)
      Require(fwrite(buffer,1,count,output.get())==size_t(count),"Asset write failed");
    Require(count==0 && fflush(output.get())==0,"Asset copy failed");
    return 1;
  });
}
#endif
PX void* pxp_open(const uint8_t* bytes, size_t count) { PXP_STAGE("pxp_open entered"); return Guard<void*>(nullptr,[&] { return Open(bytes,count).release(); }); }
PX void pxp_free(void* handle) { delete static_cast<Photo*>(handle); }
PX int pxp_info(void* handle, PhotoInfo* info) {
  return Guard(0,[&] {
    Require(handle && info,"Null image"); const auto& photo = *static_cast<Photo*>(handle); const auto& p = photo.pixels;
    const uint64_t limit = sizeof(void*) == 8 ? 32000000 : 16000000;
    const bool supported = p.frames.size() == 1 && uint64_t(p.info.xsize)*p.info.ysize <= limit &&
      p.info.bits_per_sample <= 16 && p.info.exponent_bits_per_sample == 0 &&
      p.color_encoding.transfer_function != JXL_TRANSFER_FUNCTION_PQ && p.color_encoding.transfer_function != JXL_TRANSFER_FUNCTION_HLG &&
      (p.info.num_color_channels == 1 || p.info.num_color_channels == 3) &&
      (photo.codec == 3 ? p.info.num_extra_channels == (p.info.alpha_bits ? 1u : 0u) : p.extra_channels_info.empty()) && p.metadata.jhgm.empty() &&
      !Contains(p.metadata.xmp,"hdrgm:") && !Contains(p.metadata.xmp,"GainMap");
    *info = {p.info.xsize,p.info.ysize,p.info.bits_per_sample,p.info.num_color_channels,p.info.alpha_bits,
      uint32_t(p.frames.size()),uint32_t(p.info.orientation),uint32_t(photo.codec),uint32_t(supported && photo.metadata_safe)};
    return 1;
  });
}
PX void* pxp_crop(void* handle,int x,int y,int width,int height) {
  return Guard<void*>(nullptr,[&] { Require(handle,"Null image"); auto result = std::make_unique<Photo>();
    Require(bool(Crop(*static_cast<Photo*>(handle),x,y,width,height,result.get())),"Crop allocation failed"); return result.release(); });
}
PX void* pxp_encode(void* handle,float distance,int threads,int jpeg) {
  return Guard<void*>(nullptr,[&] {
    Require(handle && std::isfinite(distance) && distance >= 0 && distance <= 8 && threads >= 1 && threads <= 8,"Invalid encoding parameters");
    const auto& source = *static_cast<Photo*>(handle);
    auto encoded = std::make_unique<std::vector<uint8_t>>();
    jxl::extras::JXLCompressParams options;
    options.distance=distance; options.alpha_distance=0; options.use_container=true;
    options.AddOption(JXL_ENC_FRAME_SETTING_EFFORT,5);
    std::unique_ptr<void,decltype(&JxlThreadParallelRunnerDestroy)> pool(JxlThreadParallelRunnerCreate(nullptr,threads),JxlThreadParallelRunnerDestroy);
    options.runner_opaque=pool.get();
    Require(!jpeg || source.codec==1,"JPEG reconstruction requires a JPEG source");
    Require(jxl::extras::EncodeImageJXL(options,source.pixels,jpeg?&source.original:nullptr,encoded.get()),"JXL encoding failed");
    return encoded.release();
  });
}
PX const uint8_t* pxb_data(void* handle) { return handle ? static_cast<std::vector<uint8_t>*>(handle)->data() : nullptr; }
PX size_t pxb_size(void* handle) { return handle ? static_cast<std::vector<uint8_t>*>(handle)->size() : 0; }
PX void pxb_free(void* handle) { delete static_cast<std::vector<uint8_t>*>(handle); }
PX double pxp_score(void* reference,void* candidate) {
  return Guard(std::numeric_limits<double>::quiet_NaN(),[&] {
    Require(reference && candidate,"Null metric input"); double score=0;
    Require(bool(Score(*static_cast<Photo*>(reference),*static_cast<Photo*>(candidate),&score)),"SSIMULACRA2 evaluation failed");
    return score;
  });
}
PX int pxp_verify(void* reference,void* candidate) {
  return Guard(0,[&] {
    Require(reference && candidate,"Null validation input");
    const auto& a=static_cast<Photo*>(reference)->pixels; const auto& b=static_cast<Photo*>(candidate)->pixels;
    Require(a.info.xsize==b.info.xsize && a.info.ysize==b.info.ysize && a.info.bits_per_sample==b.info.bits_per_sample &&
      a.info.num_color_channels==b.info.num_color_channels && a.info.alpha_bits==b.info.alpha_bits &&
      a.info.orientation==b.info.orientation && b.frames.size()==1,"Dimensions, depth, orientation or channels changed");
    const auto& profile=a.orig_icc.empty()?a.icc:a.orig_icc; const auto& out_profile=b.orig_icc.empty()?b.icc:b.orig_icc;
    Require(profile.empty() || profile==out_profile,"ICC profile changed");
    Require(a.metadata.exif==b.metadata.exif && a.metadata.xmp==b.metadata.xmp && a.metadata.iptc==b.metadata.iptc &&
      a.metadata.jumbf==b.metadata.jumbf && a.metadata.jhgm==b.metadata.jhgm,"Descriptive metadata changed");
    if (a.info.alpha_bits) {
      const auto channel=a.info.num_color_channels; const auto scale=std::ldexp(1.0,a.info.alpha_bits)-1;
      for (uint32_t y=0;y<a.info.ysize;y++) for (uint32_t x=0;x<a.info.xsize;x++)
        Require(std::llround(a.frames[0].color.GetPixelValue(y,x,channel)*scale)==
          std::llround(b.frames[0].color.GetPixelValue(y,x,channel)*scale),"Alpha channel changed");
    }
    return 1;
  });
}
PX int pxp_verify_jpeg(void* reference,void* encoded) {
  return Guard(0,[&] {
    Require(reference && encoded,"Null JPEG reconstruction input"); const auto& source=*static_cast<Photo*>(reference);
    const auto& bytes=*static_cast<std::vector<uint8_t>*>(encoded); jxl::extras::PackedPixelFile unused;
    jxl::extras::JXLDecompressParams options; std::vector<uint8_t> jpeg; size_t consumed=0;
    Require(jxl::extras::DecodeImageJXL(bytes.data(),bytes.size(),options,&consumed,&unused,&jpeg) && jpeg==source.original,"JPEG reconstruction differs");
    return 1;
  });
}
