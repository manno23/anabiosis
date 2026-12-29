#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <sched.h>
#include <time.h>
#include <sys/wait.h>
#include <signal.h>
#include <sys/socket.h>
#include <x86intrin.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return (x>y)-(x<y);}
static void pin(int c){cpu_set_t s;CPU_ZERO(&s);CPU_SET(c,&s);sched_setaffinity(0,sizeof s,&s);}
/* stack switch */
__attribute__((naked,noinline)) void sw(void**save,void*to){__asm__("push %rbp;push %rbx;push %r12;push %r13;push %r14;push %r15;mov %rsp,(%rdi);mov %rsi,%rsp;pop %r15;pop %r14;pop %r13;pop %r12;pop %rbx;pop %rbp;ret");}
typedef struct{uint32_t gen;uint32_t cell;void*obj;}Cap;   /* runtime-owned table */
typedef struct{uint32_t gen;int state;void*k;}Slot;
static uint32_t rc[512],budget;static uint64_t hold[256];static Cap tab[256];static Slot slots[256];
static void*cli,*srv;static char*pool,*sbuf,*cbuf;static size_t sz;static volatile uint32_t h_idx,h_gen;static volatile uint64_t sink;
#define R 21
static void server(){for(;;){ /* touch request, reply copied into pool */
  uint64_t x=*(volatile uint64_t*)pool;*(uint64_t*)sbuf=x+1;
  /* resolve: generation check */
  Slot*s=&slots[h_idx];if(s->gen!=h_gen||s->state!=1)abort();
  memcpy(pool+sz,sbuf,sz);{uint32_t e=h_gen;if(!__atomic_compare_exchange_n(&s->gen,&e,e+1,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))abort();}s->state=2;__atomic_fetch_sub(&rc[h_idx],1,__ATOMIC_ACQ_REL);__atomic_fetch_sub(&rc[h_idx+256],1,__ATOMIC_ACQ_REL);hold[h_idx]=0;sw(&srv,cli);} }
static void call(int c){Cap*k=&tab[c];if(k->gen!=7)abort();
  Slot*s=&slots[c];s->state=1;h_idx=c;__atomic_fetch_add(&rc[c],1,__ATOMIC_ACQ_REL);__atomic_fetch_add(&rc[c+256],1,__ATOMIC_ACQ_REL);__atomic_store_n(&hold[c],1,__ATOMIC_SEQ_CST);if(__atomic_load_n(&budget,__ATOMIC_ACQUIRE))abort();h_gen=s->gen;memcpy(pool,cbuf,sz);sw(&cli,srv);sink+=*(volatile uint64_t*)(pool+sz);}
static void rd(int f,char*b,size_t n){while(n){ssize_t r=read(f,b,n);if(r<=0)_exit(1);b+=r;n-=r;}}
static void wr(int f,char*b,size_t n){while(n){ssize_t r=write(f,b,n);if(r<=0)_exit(1);b+=r;n-=r;}}
int main(){pin(1);size_t S[]={64,4096,65536};pool=aligned_alloc(64,1<<18);sbuf=aligned_alloc(64,1<<17);cbuf=aligned_alloc(64,1<<17);memset(sbuf,1,1<<17);memset(cbuf,1,1<<17);memset(pool,0,1<<18);
 for(int i=0;i<256;i++)tab[i].gen=7;
 for(int q=0;q<3;q++){sz=S[q];double r[R],p[R],p2[R];int N=q==2?20000:200000;
  char*st=aligned_alloc(64,1<<16);void**sp=(void**)(st+(1<<16)-16);*--sp=(void*)server;for(int i=0;i<6;i++)*--sp=0;srv=sp;
  for(int j=0;j<R;j++){double t=now();for(int i=0;i<N;i++)call(i&255);r[j]=(now()-t)/N;}
  for(int same=0;same<2;same++){int v[2];socketpair(AF_UNIX,SOCK_STREAM,0,v);int pid=fork();
   if(!pid){pin(same?1:2);for(;;){rd(v[1],sbuf,sz);wr(v[1],sbuf,sz);}}
   int M=4000;for(int j=0;j<R;j++){double t=now();for(int i=0;i<M;i++){wr(v[0],cbuf,sz);rd(v[0],sbuf,sz);}(same?p:p2)[j]=(now()-t)/M;}
   kill(pid,9);waitpid(pid,0,0);close(v[0]);close(v[1]);}
  qsort(r,R,8,cmp);qsort(p,R,8,cmp);qsort(p2,R,8,cmp);
  printf("size %zu: cell call %.0f ns | process same-core %.0f ns | process other-core %.0f ns\n",sz,r[R/2],p[R/2],p2[R/2]);}
}
