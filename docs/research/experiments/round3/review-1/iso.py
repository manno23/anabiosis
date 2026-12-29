# Is quarantine.py's reachable graph (SMMU / no SMMU) just lend.py's with DRAIN renamed to (RUN, not owned)?
import re
from collections import deque
D="/home/claude/anabiosis/docs/research/experiments/round2/design-1/"
def load(f):
    src=open(D+f).read(); src=re.split(r"\nfor (?:name|n),",src)[0]; g={}; exec(src,g); return g
L,Q=load("lend.py"),load("quarantine.py")
def graph(g,init,c,key):
    seen={init};q=deque([init]);E=set()
    while q:
        s=q.popleft()
        for w,a,n,b in g["steps"](s,c):
            E.add((key(s),w,key(n)))
            if n not in seen: seen.add(n);q.append(n)
    return {key(s) for s in seen},E
kl=lambda s:(s.ph,)+tuple(s)[1:]
kq=lambda s:({"HELD":"HELD"}.get(s.ph,"RUN" if s.ow else "DRAIN"),)+tuple(s)[2:]
for smmu in (True,False):
    c=dict(gen=True,smmu=smmu,wait=True,reset=False,snapwait=True)
    a=graph(L,L["St"]("RUN",0,frozenset(),True,0,0,0,0),c,kl)
    b=graph(Q,Q["St"]("RUN",1,0,frozenset(),True,0,0,0,0),{"smmu":smmu},kq)
    print("smmu",smmu,"states equal",a[0]==b[0],"edges equal",a[1]==b[1],len(a[0]),len(a[1]),len(b[1]))
