# Literal BFS of design-2 section 3.3. One client c with one slot t, servers s1,s2.
# Holder keyed by slot exactly as printed: RECV sets it, nothing else clears it.
import sys
from collections import deque
FIX=len(sys.argv)>1   # Holder keyed by (slot,gen)
# state: gen, open(target or None), outcome, q1,q2 (gens), held1,held2(gens), holder(dict tuple), alive1,alive2, cancels, calls
init=(0,None,None,(),(),(),(),(),True,True,0)
def step(s):
    g,op,out,q1,q2,h1,h2,H,a1,a2,n=s
    q=[q1,q2];h=[h1,h2];a=[a1,a2]
    def mk(**k):
        d=dict(g=g,op=op,out=out,q=q,h=h,H=H,a=a,n=n);d.update(k)
        return (d['g'],d['op'],d['out'],*d['q'],*d['h'],d['H'],*d['a'],d['n'])
    if op is None and n<2:
        for i in 0,1:
            if a[i]:
                qq=list(q);qq[i]=q[i]+(g,);yield f'CALL slot t gen {g} -> s{i+1}',mk(op=i,out=None,q=qq,n=n+1)
    if op is not None: yield f'CANCEL gen {g}',mk(g=g+1,op=None,out=('cancel',g))
    for i in 0,1:
        if a[i] and q[i]:
            qq=list(q);hh=list(h);qq[i]=q[i][1:];x=q[i][0];hh[i]=h[i]+(x,)
            key=(x if FIX else 't')
            HH=tuple(sorted(dict(H,) .items())) if 0 else tuple(sorted({**dict(H),key:i}.items(),key=str))
            yield f'RECV s{i+1} gen {x}',mk(q=qq,h=hh,H=HH)
        if a[i]:
            aa=list(a);aa[i]=False;qq=list(q);hh=list(h);G,O,X=g,op,out
            ks=[k for k,v in H if v==i]
            if (FIX and g in ks or not FIX and 't' in ks) and op is not None: G,O,X=g+1,None,('Broken',g)
            elif op is not None and g in q[i]: G,O,X=g+1,None,('NotStarted',g)
            qq[i]=();hh[i]=()
            yield f'KILL s{i+1}',mk(g=G,op=O,out=X,q=qq,h=hh,a=aa)
def bad(s):
    g,op,out,q1,q2,h1,h2,H,a1,a2,n=s
    if out and out[0]=='Broken' and (out[1] in q1+q2+h1+h2): return 'client told Broken but a live server still has the request'
    if op is not None:
        if g not in (q1+q2+h1+h2): return 'open slot nobody will ever resolve'
seen={init:None};d=deque([init])
while d:
    s=d.popleft();b=bad(s)
    if b:
        t=[];x=s
        while seen[x]: l,x=seen[x];t.append(l)
        print('VIOLATION:',b);print('\n'.join(reversed(t)));break
    for l,x in step(s):
        if x not in seen: seen[x]=(l,s);d.append(x)
else: print('ok',len(seen),'states')
