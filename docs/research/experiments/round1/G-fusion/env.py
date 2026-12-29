"""Randomised check of the fused envelope rule. T = clamp maps (non-commutative, not idempotent, not invertible)."""
import random
def comp(f,g): # f then g; (k,lo,hi): x->min(hi,max(lo,x+k))
    k,lo,hi=f;d,l,h=g
    c=lambda x:min(h,max(l,x+d))
    return (k+d,c(lo),c(hi))
ap=lambda f,x:min(f[2],max(f[1],x+f[0]))
def trial(rng,rule,atomic=True):
    n=8;ev=[]
    for _ in range(n):
        lo=rng.randint(-9,3);ev.append((rng.randint(-6,6),lo,lo+rng.randint(1,9)))
    want=0
    for e in ev:want=ap(e,want)
    s,hi=0,0;acked=0;wire=[]
    for step in range(4000):
        if hi==n and acked==n:break
        r=rng.random()
        if r<.4 and acked<n:          # sender fuses any interval starting at last ack
            b=rng.randint(acked+1,n);f=ev[acked]
            for e in ev[acked+1:b]:f=comp(f,e)
            wire.append(('m',acked,b,f))
        elif wire:
            i=rng.randrange(len(wire));m=wire[i]
            if rng.random()<.7:wire.pop(i)     # else stays: duplicate, any order
            if rng.random()<.25:continue       # lost
            if m[0]=='a':acked=max(acked,m[1]);continue
            _,a,b,f=m
            if rule=='exact': ok=(a==hi)
            elif rule=='overlap': ok=(b>hi and a<=hi)
            else: ok=True
            if ok:
                s=ap(f,s);
                if atomic or rng.random()>.2: hi=max(hi,b)   # non-atomic: crash between state and hi
            wire.append(('a',hi))
    return hi==n, s==want
for rule,at in (('exact',True),('overlap',True),('none',True),('exact',False)):
    rng=random.Random(7);R=[trial(rng,rule,at) for _ in range(20000)]
    done=[ok for d,ok in R if d];print(rule,'atomic' if at else 'nonatomic','finished',len(done),'wrong',sum(not o for o in done))
# combining at an intermediary: replies must equal the serial ones
rng=random.Random(3)
for _ in range(20000):
    F=[]
    for _ in range(2):
        lo=rng.randint(-9,3);F.append((rng.randint(-6,6),lo,lo+rng.randint(1,9)))
    x=rng.randint(-20,20);f,g=F;v=x;x2=ap(comp(f,g),x)
    assert (v,ap(f,v),x2)==(x,ap(f,x),ap(g,ap(f,x)))
print('decombine ok')
