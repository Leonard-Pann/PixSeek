#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <vector>
extern "C" {
void* pxp_open(const uint8_t*,size_t); void pxp_free(void*);
void* pxp_encode(void*,float,int,int); const uint8_t* pxb_data(void*); size_t pxb_size(void*); void pxb_free(void*);
double pxp_score(void*,void*); int pxp_verify(void*,void*); int pxp_verify_jpeg(void*,void*); const char* pxp_error();
int pxp_info(void*,void*);
}
int main(int argc,char** argv) {
  if(argc!=3) return 2;
  std::ifstream input(argv[1],std::ios::binary); std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(input)),{});
  auto* source=pxp_open(bytes.data(),bytes.size()); if(!source) {std::fprintf(stderr,"%s\n",pxp_error());return 3;}
  uint32_t info[9]={};
  if(!pxp_info(source,info)) {std::fprintf(stderr,"%s\n",pxp_error());return 7;}
  std::printf("source=%ux%u depth=%u supported=%u\n",info[0],info[1],info[2],info[8]);
  auto* encoded=pxp_encode(source,1.0f,2,0); if(!encoded) {std::fprintf(stderr,"%s\n",pxp_error());return 4;}
  std::ofstream output(argv[2],std::ios::binary); output.write(reinterpret_cast<const char*>(pxb_data(encoded)),pxb_size(encoded)); output.close();
  auto* candidate=pxp_open(pxb_data(encoded),pxb_size(encoded)); if(!candidate) {std::fprintf(stderr,"%s\n",pxp_error());return 5;}
  const int valid=pxp_verify(source,candidate); std::printf("size=%zu score=%.8f verified=%d %s\n",pxb_size(encoded),pxp_score(source,candidate),valid,pxp_error());
  pxp_free(candidate);pxb_free(encoded);pxp_free(source);return valid?0:6;
}
