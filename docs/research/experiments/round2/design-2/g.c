#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <x86intrin.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return (x>y)-(x<y);}
#define N (1<<14)
/* M: 0 plain,1 store mask,2 load+store mask,3 bounds check,4 bounds+lfence on loads*/
static uint32_t mask=N-1;
#define L(a,i) (M==2?a[(i)&mask]:(M==3||M==4)?({uint32_t _i=(i);if(_i>=lim)abort();if(M==4)_mm_lfence();a[_i];}):a[i])
#define SS(a,i,v) do{uint32_t _j=(i);if(M==1||M==2)_j&=mask;if(M>=3&&_j>=lim)abort();a[_j]=(v);}while(0)
#define DEF(M_) \
static __attribute__((noinline)) uint32_t chase##M_(uint32_t*a,uint32_t*b,uint32_t lim){enum{M=M_};uint32_t p=1,s=0;for(int i=0;i<4000000/(M==4?4:1);i++){p=L(a,p);s+=p;}return s;}\
static __attribute__((noinline)) uint32_t hist##M_(uint32_t*a,uint32_t*b,uint32_t lim){enum{M=M_};for(int r=0;r<200/(M==4?4:1);r++)for(uint32_t i=0;i<N;i++){uint32_t k=L(a,i);SS(b,k,L(b,k)+1);}return b[3];}\
static __attribute__((noinline)) uint32_t sort##M_(uint32_t*a,uint32_t*b,uint32_t lim){enum{M=M_};memcpy(b,a,N*4);for(uint32_t g=N/2;g;g/=2)for(uint32_t i=g;i<N;i++){uint32_t t=L(b,i),j=i;while(j>=g){uint32_t u=L(b,j-g);if(u<=t)break;SS(b,j,u);j-=g;}SS(b,j,t);}return b[9];}
DEF(0)DEF(1)DEF(2)DEF(3)DEF(4)
typedef uint32_t(*F)(uint32_t*,uint32_t*,uint32_t);
int main(){uint32_t*a=malloc(N*4),*b=malloc(N*4);for(uint32_t i=0;i<N;i++)a[i]=i;for(uint32_t i=N-1;i;i--){uint32_t j=rand()%i;uint32_t t=a[i];a[i]=a[j];a[j]=t;}
F f[3][5]={{chase0,chase1,chase2,chase3,chase4},{hist0,hist1,hist2,hist3,hist4},{sort0,sort1,sort2,sort3,sort4}};char*n[]={"chase","hist","sort"};volatile uint32_t s;
for(int k=0;k<3;k++){double base=0;printf("%s",n[k]);for(int m=0;m<5;m++){double r[21];for(int j=0;j<21;j++){memset(b,0,N*4);double t=now();s=f[k][m](a,b,N);r[j]=(now()-t)*((m==4&&k<2)?4:1);}qsort(r,21,8,cmp);if(!m)base=r[10];printf("  %.2fx",r[10]/base);}puts("");}}
