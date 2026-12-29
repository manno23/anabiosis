// CPU price of fusing DFA events when the start state is unknown: S lanes vs one, and break-even bandwidth.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <time.h>
static double now(){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec*1e-9;}
int main(){size_t n=1<<24;uint8_t*e=malloc(n);srand(1);for(size_t i=0;i<n;i++)e[i]=rand();
 int Ss[]={2,4,16,64};
 for(int z=0;z<4;z++){int S=Ss[z];static uint8_t T[256][64];
  // permutation tables: worst case, lanes never converge
  for(int c=0;c<256;c++){for(int s=0;s<S;s++)T[c][s]=s;for(int s=S-1;s>0;s--){int j=rand()%(s+1);uint8_t t=T[c][s];T[c][s]=T[c][j];T[c][j]=t;}}
  double b1=1e9,b2=1e9;uint8_t m[64];unsigned q=0;
  for(int r=0;r<5;r++){double t=now();q=0;for(size_t i=0;i<n;i++)q=T[e[i]][q];t=now()-t;if(t<b1)b1=t;
   for(int s=0;s<S;s++)m[s]=s;t=now();for(size_t i=0;i<n;i++){uint8_t*R=T[e[i]];for(int s=0;s<S;s++)m[s]=R[m[s]];}t=now()-t;if(t<b2)b2=t;}
  if(m[0]!=q)return 1;
  printf("S=%d known %.2f GB/s fused %.2f GB/s bytes %zu -> %d\n",S,n/b1/1e9,n/b2/1e9,n,S);}
}
