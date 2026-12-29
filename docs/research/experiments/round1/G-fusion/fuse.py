"""Size of composed state transformers vs log of raw events, and duplicate/loss behaviour of replies.
Deterministic; checks composed == sequential everywhere it claims equality."""
import random, itertools, math
random.seed(1)
# 1 representation growth (count of machine words/coefficients)
def affine(n):
    p=2**31-1; a,b=1,0; ev=[(random.randrange(1,p),random.randrange(p)) for _ in range(n)]
    for c,d in ev: a,b=a*c%p,(b*c+d)%p
    x=12345;y=x
    for c,d in ev:y=(y*c+d)%p
    assert y==(a*x+b)%p; return 2
def clamp(n): # x -> min(hi,max(lo,x+k))
    k,lo,hi=0,-10**9,10**9; ev=[]
    for _ in range(n):
        d=random.randint(-9,9);l=-50;h=50;ev.append((d,l,h))
        k+=d;lo=min(h,max(l,lo+d));hi=min(h,max(l,hi+d))
    for x in range(-60,61):
        y=x
        for d,l,h in ev:y=min(h,max(l,y+d))
        assert y==min(hi,max(lo,x+k))
    return 3
def dfa(n,S=16):
    T=[[random.randrange(S) for _ in range(S)] for _ in range(8)]
    m=list(range(S)); ev=[random.randrange(8) for _ in range(n)]
    for e in ev:m=[T[e][s] for s in m]
    for s in range(S):
        q=s
        for e in ev:q=T[e][q]
        assert q==m[s]
    return S, len(set(m))
def threshold_add(n): # if x<c then x+a else x-b : piecewise, count merged pieces by brute force over domain
    ev=[(random.randint(0,4095),random.randint(1,999),random.randint(1,999)) for _ in range(n)]
    off=[]
    for x in range(4096):
        y=x
        for c,a,b in ev:y=y+a if y<c else y-b
        off.append(y-x)
    return 1+sum(off[i]!=off[i-1] for i in range(1,4096))
def poly(n): return 2**n+1 # x->x^2+c, dense coefficients
print("n  raw affine clamp dfa(distinct) threshold_pieces poly_coeffs")
for n in (1,2,4,8,16,32,64,256):
    print(n,n,affine(n),clamp(n),dfa(n),threshold_add(n),poly(n) if n<=32 else "2^%d+1"%n)
# 2 message anomalies: apply every delivery word (loss after retry => at least once; dup; reorder) for 3 msgs
msgs=[{"id":0,"v":3},{"id":1,"v":5},{"id":2,"v":7}]
words=[w for L in (3,4,5) for w in itertools.product(range(3),repeat=L) if set(w)=={0,1,2}]
def run(f,z): return len({f(w) for w in words})
add=lambda w:sum(msgs[i]["v"] for i in w)
mx=lambda w:max(msgs[i]["v"] for i in w)
gmap=lambda w:tuple(sorted({i:msgs[i]["v"] for i in w}.items()))
first=lambda w:w[0]
def ded(w):
    seen=set();s=0
    for i in w:
        if i not in seen: seen.add(i);s+=msgs[i]["v"]
    return s
def dedcrash(w,k): # volatile id set lost after k deliveries, sum durable
    seen=set();s=0
    for j,i in enumerate(w):
        if j==k: seen=set()
        if i not in seen: seen.add(i);s+=msgs[i]["v"]
    return s
print("delivery words",len(words))
for n,f in dict(add=add,max=mx,keyed_join=gmap,first_wins=first,add_dedup=ded).items(): print(n,"distinct outcomes",run(f,0))
print("add_dedup_volatile_ids",len({dedcrash(w,k) for w in words for k in range(6)}))
