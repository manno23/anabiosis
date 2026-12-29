#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/mman.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return x<y?-1:x>y;}
/* step touches 64 B of state; design's ABI writes complete `next` image; machines = working set */
int main(){for(int M=1;M<=1024;M*=1024)for(size_t sz=64;sz<=65536;sz*=4){size_t tot=2*sz*M;char*p=aligned_alloc(4096,(tot+4095)&~4095ul);memset(p,1,tot);
 unsigned char*cur=calloc(M,1);double r[31];size_t it=200000/(1+sz/1024);if(it<4096)it=4096;
 for(int k=0;k<31;k++){double t=now();for(size_t i=0;i<it;i++){size_t m=(i*7)%M;char*a=p+(2*m+cur[m])*sz,*b=p+(2*m+(cur[m]^1))*sz;memcpy(b,a,sz);(*(uint64_t*)b)++;__atomic_store_n(&cur[m],cur[m]^1,__ATOMIC_RELEASE);}r[k]=(now()-t)/it;}
 qsort(r,31,8,cmp);printf("machines %4d state %6zu B: commit copy %.0f ns/step\n",M,sz,r[15]);free(p);free(cur);}}
