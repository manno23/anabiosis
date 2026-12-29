#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
/* job: filter u32 keys < thr, sum of survivors; input N words */
__attribute__((noinline)) uint64_t kern(const uint32_t*p,size_t n,uint32_t thr){uint64_t s=0;for(size_t i=0;i<n;i++)s+=p[i]<thr?p[i]:0;return s;}
typedef struct{uint32_t label,epoch;uint64_t cursor,sum;uint64_t out_seq,out_val;uint64_t pad[2];}St; /* 64B */
typedef struct{St s[2];volatile uint32_t cur;}Img;
typedef int(*stepfn)(const St*,St*,const uint32_t*,size_t,size_t,uint32_t);
int step_run(const St*a,St*b,const uint32_t*p,size_t N,size_t blk,uint32_t thr){
 *b=*a; switch(a->label){case 0:{size_t n=N-a->cursor<blk?N-a->cursor:blk; b->sum+=kern(p+a->cursor,n,thr);b->cursor+=n;b->out_seq++;b->out_val=b->sum;if(b->cursor==N)b->label=1;return 1;} default:return 0;}}
stepfn volatile table[1]={step_run};
int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return x<y?-1:x>y;}
int main(){size_t N=1<<20;uint32_t*p=malloc(4*N);uint32_t x=1;for(size_t i=0;i<N;i++){x=x*1664525u+1013904223u;p[i]=x;}
 double r[51];volatile uint64_t sink;
 #define MED(body) ({for(int k=0;k<51;k++){double t=now();body;r[k]=now()-t;}qsort(r,51,8,cmp);r[25];})
 double base=MED(sink=kern(p,N,1u<<31));printf("plain loop over 4 MiB: %.0f us\n",base/1e3);
 for(size_t blk=16;blk<=262144;blk*=4){
  double t=MED({Img m;memset(&m,0,sizeof m);while(1){uint32_t c=m.cur;if(!table[0](&m.s[c],&m.s[c^1],p,N,blk,1u<<31))break;__atomic_store_n(&m.cur,c^1,__ATOMIC_RELEASE);}sink=m.s[m.cur].sum;});
  double c=MED({uint64_t s=0;for(size_t i=0;i<N;i+=blk)s+=kern(p+i,blk,1u<<31);sink=s;});
  printf("block %7zu B: step machine %+6.1f%%  (chunked call alone %+6.1f%%)  overhead/step vs chunked %.1f ns\n",blk*4,100*(t/base-1),100*(c/base-1),(t-c)/((double)N/blk));}
 int fd=open("log",O_CREAT|O_TRUNC|O_WRONLY,0600);char b[4096]={0};
 for(int sz=128;sz<=4096;sz*=32){for(int k=0;k<51;k++){double t=now();if(write(fd,b,sz)<0)return 1;fdatasync(fd);r[k]=now()-t;}qsort(r,51,8,cmp);printf("append %d B + fdatasync: median %.0f us, max %.0f us\n",sz,r[25]/1e3,r[50]/1e3);}
}
