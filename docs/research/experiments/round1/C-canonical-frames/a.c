double muladd(double a,double b,double c){return a*b+c;}
long toint(double x){return (long)x;}
long idiv(long a,long b){return a/b;}
extern double g(double);
double frame(double a,double b,long n,double*p){double s=a*b;for(long i=0;i<n;i++)s+=g(p[i]*a)+b;return s+a;}
