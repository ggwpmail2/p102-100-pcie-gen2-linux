#include <cstdio>
#include <cstdlib>
#include <vector>
#include <cuda_runtime.h>
#define CK(x) do{ cudaError_t e=(x); if(e!=cudaSuccess){fprintf(stderr,"CUDA %s: %s\n",#x,cudaGetErrorString(e)); exit(1);} }while(0)
__global__ void fillp(unsigned *a, size_t n, unsigned seed){ size_t i=blockIdx.x*(size_t)blockDim.x+threadIdx.x; if(i<n) a[i]=seed+i*2654435761u; }
__global__ void rread(const unsigned *a, unsigned *b, size_t n){ size_t i=blockIdx.x*(size_t)blockDim.x+threadIdx.x; if(i<n) b[i]=a[i]^0x55aa55aau; }
__global__ void rwrite(unsigned *a, size_t n, unsigned v){ size_t i=blockIdx.x*(size_t)blockDim.x+threadIdx.x; if(i<n) a[i]=v+i; }
int main(){
  const size_t n=16ull*1024*1024, bytes=n*4;
  int count=0; CK(cudaGetDeviceCount(&count)); if(count<2) return 3;
  for(int s=0;s<2;s++){int acc=0; CK(cudaDeviceCanAccessPeer(&acc,s,1-s)); printf("canAccessPeer %d->%d: %d\n",s,1-s,acc); if(!acc) return 4;}
  for(int src=0;src<2;src++){
    int dst=1-src; unsigned *a=0,*b=0; std::vector<unsigned> h(n);
    CK(cudaSetDevice(src)); CK(cudaDeviceEnablePeerAccess(dst,0)); CK(cudaMalloc(&a,bytes));
    fillp<<<(n+255)/256,256>>>(a,n,1013904223u); CK(cudaGetLastError()); CK(cudaDeviceSynchronize());
    CK(cudaSetDevice(dst)); CK(cudaDeviceEnablePeerAccess(src,0)); CK(cudaMalloc(&b,bytes));
    rread<<<(n+255)/256,256>>>(a,b,n); CK(cudaGetLastError()); CK(cudaDeviceSynchronize());
    CK(cudaMemcpy(h.data(),b,bytes,cudaMemcpyDeviceToHost));
    for(size_t i=0;i<n;i++) if(h[i]!=((unsigned)(1013904223u+i*2654435761u)^0x55aa55aau)){fprintf(stderr,"READ FAIL %d->%d at %zu actual=%08x exp=%08x\n",src,dst,i,h[i],((1013904223u+i*2654435761u)^0x55aa55aau)); return 2;}
    rwrite<<<(n+255)/256,256>>>(a,n,0xc001c0deu); CK(cudaGetLastError()); CK(cudaDeviceSynchronize());
    CK(cudaSetDevice(src)); CK(cudaMemcpy(h.data(),a,bytes,cudaMemcpyDeviceToHost));
    for(size_t i=0;i<n;i++) if(h[i]!=(unsigned)(0xc001c0deu+i)){fprintf(stderr,"WRITE FAIL %d->%d at %zu\n",src,dst,i); return 2;}
    CK(cudaSetDevice(dst)); CK(cudaMemcpyPeer(b,dst,a,src,bytes)); CK(cudaDeviceSynchronize());
    CK(cudaMemcpy(h.data(),b,bytes,cudaMemcpyDeviceToHost));
    for(size_t i=0;i<n;i++) if(h[i]!=(unsigned)(0xc001c0deu+i)){fprintf(stderr,"COPY FAIL %d->%d at %zu\n",src,dst,i); return 2;}
    printf("P2P %d->%d READ/WRITE/MEMCPYPEER PASS (%zu MiB)\n",src,dst,bytes>>20); fflush(stdout);
    CK(cudaSetDevice(dst)); CK(cudaFree(b)); CK(cudaDeviceDisablePeerAccess(src));
    CK(cudaSetDevice(src)); CK(cudaFree(a)); CK(cudaDeviceDisablePeerAccess(dst));
  }
  puts("P2P_BIDIRECTIONAL_DATA_INTEGRITY_PASS"); return 0;
}
