#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
/* schema-interpreting encoder vs its specialisation to one schema; record:
   {u32 id; u64 ts; f64 px; u32 qty; char sym[8]; u16 flags} , LE fixed wire */
typedef struct {uint32_t id; uint64_t ts; double px; uint32_t qty; char sym[8]; uint16_t flags;} R;
typedef struct {uint8_t kind; uint16_t off; uint16_t len;} F;
size_t enc_i(uint8_t*o,const uint8_t*r,const F*f,int n){uint8_t*s=o;
 for(int i=0;i<n;i++){const uint8_t*p=r+f[i].off;
  switch(f[i].kind){case 2:{uint16_t v;memcpy(&v,p,2);memcpy(o,&v,2);o+=2;break;}
   case 4:{uint32_t v;memcpy(&v,p,4);memcpy(o,&v,4);o+=4;break;}
   case 8:{uint64_t v;memcpy(&v,p,8);memcpy(o,&v,8);o+=8;break;}
   default:memcpy(o,p,f[i].len);o+=f[i].len;}}
 return o-s;}
size_t enc_s(uint8_t*o,const uint8_t*r);
/* consumer: predicate + projection. mode A ship all; mode B filter first */
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return (x>y)-(x<y);}
int main(int c,char**v){int N=atoi(v[1]);int reps=atoi(v[2]);R*r=malloc(sizeof(R)*N);uint8_t*o=malloc(64*(size_t)N);
 for(int i=0;i<N;i++){memset(&r[i],0,sizeof(R));r[i].id=i;r[i].ts=i*7ull;r[i].px=i*.5;r[i].qty=rand()%1000;memcpy(r[i].sym,"ABCDEFG",8);r[i].flags=i;}
 F f[6];volatile int nf=6; F g[6]={{4,offsetof(R,id),4},{8,offsetof(R,ts),8},{8,offsetof(R,px),8},{4,offsetof(R,qty),4},{0,offsetof(R,sym),8},{2,offsetof(R,flags),2}};memcpy(f,g,sizeof f);
 double A[501],B[501],C[501];volatile size_t sink=0;if(reps>501)reps=501;
 for(int k=0;k<reps;k++){double t=now();uint8_t*p=o;for(int i=0;i<N;i++)p+=enc_i(p,(uint8_t*)&r[i],f,nf);sink+=p-o;A[k]=(now()-t)/N;
  t=now();p=o;for(int i=0;i<N;i++)p+=enc_s(p,(uint8_t*)&r[i]);sink+=p-o;B[k]=(now()-t)/N;
  t=now();memcpy(o,r,sizeof(R)*(size_t)N);sink+=o[N];C[k]=(now()-t)/N;}
 qsort(A,reps,8,cmp);qsort(B,reps,8,cmp);qsort(C,reps,8,cmp);
 printf("N=%d interp %.2f spec %.2f memcpy %.2f ns/rec (medians)\n",N,A[reps/2],B[reps/2],C[reps/2]);}
