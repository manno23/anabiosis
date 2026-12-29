#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <time.h>
#define NI __attribute__((noinline))
#define COLD __attribute__((noinline,cold))
volatile int req; 
typedef struct{uint64_t code,pt,n;int64_t s[4];}Frame; Frame img[4096]; int nimg;
/* canonical frame writer: cold path only */
COLD void cap(uint64_t pt,int64_t a,int64_t b,int64_t c){Frame*f=&img[nimg++&4095];f->pt=pt;f->n=3;f->s[0]=a;f->s[1]=b;f->s[2]=c;}
#define UNW ((int64_t)0x8000000000000001LL)
NI int64_t sum0(const int64_t*p,int64_t n){int64_t s=0;for(int64_t i=0;i<n;i++)s+=p[i]^i;return s;}
NI int64_t sum1(const int64_t*p,int64_t n){int64_t s=0;for(int64_t i=0;i<n;i++){if(__builtin_expect(req,0)){cap(1,(int64_t)p,i,s);return UNW;}s+=p[i]^i;}return s;}
NI int64_t sum2(const int64_t*p,int64_t n){int64_t s=0;for(int64_t i=0;i<n;){if(__builtin_expect(req,0)){cap(1,(int64_t)p,i,s);return UNW;}int64_t e=i+1024<n?i+1024:n;for(;i<e;i++)s+=p[i]^i;}return s;}
NI int64_t fib0(int64_t n){return n<2?n:fib0(n-1)+fib0(n-2);}
/* poll at entry + caller checks for unwinding callee, writes its own canonical frame */
NI int64_t fib1(int64_t n){if(__builtin_expect(req,0)){cap(0,n,0,0);return UNW;}if(n<2)return n;int64_t a=fib1(n-1);if(__builtin_expect(a==UNW,0)){cap(1,n,0,0);return UNW;}int64_t b=fib1(n-2);if(__builtin_expect(b==UNW,0)){cap(2,a,0,0);return UNW;}return a+b;}
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return x<y?-1:x>y;}
int64_t sink;
#define T(name,e) {double r[21];for(int k=0;k<21;k++){double t=now();sink+=(e);r[k]=now()-t;}qsort(r,21,8,cmp);printf("%-28s median %.2f ms  min %.2f  p90 %.2f\n",name,r[10],r[0],r[18]);}
int main(){int64_t n=4096,R=20000;int64_t*p=malloc(n*8);for(int64_t i=0;i<n;i++)p[i]=i*2654435761u;
#define L(f) ({int64_t z=0;for(int64_t j=0;j<R;j++){asm volatile("":::"memory");z+=f(p,n);};z;})
for(int rep=0;rep<2;rep++){T("loop none",L(sum0))T("loop poll each iter",L(sum1))T("loop poll per 1024",L(sum2))T("fib(35) none",fib0(35))T("fib(35) poll+unwind check",fib1(35))}
if(sum0(p,n)!=sum1(p,n)||sum0(p,n)!=sum2(p,n)||fib0(20)!=fib1(20))puts("MISMATCH");
req=1;nimg=0;fib1(5);printf("frames captured on entry %d\n",nimg);}
