#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
static uint64_t b(double d){uint64_t u;memcpy(&u,&d,8);return u;}
int main(void){volatile double z=0.0,h=1e300;volatile double a=1.0+0x1p-27;double f=0.0/0.0;
printf("folded 0/0  %016llx\nruntime 0/0 %016llx\n",(unsigned long long)b(f),(unsigned long long)b(z/z));
printf("(long)1e300 runtime %016llx\n",(unsigned long long)(long)h);
double p=a*a;volatile double q=p;printf("a*a-p separate %a  fused %a\n",a*a-q,fma(a,a,-q));}
