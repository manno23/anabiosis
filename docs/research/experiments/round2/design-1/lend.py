"""Once+Lend with a device borrower. Explicit-state, 1 caller, 2 calls, server S,
delegate D holding an old handle, one DMA engine. One buffer reused by both calls."""
from collections import namedtuple, deque
St=namedtuple("St","ph g hs srv ms sm dma fl")
# ph RUN|HELD|DRAIN ; g generation ; hs handles {(who,g)} ; srv alive ; ms server mapping
# sm SMMU mapping ; dma device job (gen) ; fl translated write in flight (gen)
K=dict(gen=True,smmu=True,wait=True,reset=True,snapwait=True)
def bad_write(s,w): return s.ph=="RUN" or w!=s.g
def steps(s,c):
    o=[]; R=lambda **k:s._replace(**k)
    if s.ph=="RUN" and s.g<2:
        g=s.g+1
        o.append(("caller","call",R(ph="HELD",g=g,hs=s.hs|({("S",g),("D",g)} if s.srv else set()),ms=g if s.srv else 0),None))
    if s.srv:
        if s.ms: o.append(("server","write",s,"server write after return" if bad_write(s,s.ms) else None))
        if s.ms and not s.dma: o.append(("server","submit",R(sm=s.ms,dma=s.ms),None))
        o.append(("server","crash",R(srv=False,hs=frozenset(h for h in s.hs if h[0]!="S"),ms=0),None))
    for h in s.hs:
        r=s.hs-{h}
        if s.ph=="HELD" and (not c["gen"] or h[1]==s.g):
            o.append(("server","reply%d"%h[1],R(ph="DRAIN",hs=r),"reply misdirected" if h[1]!=s.g else None))
        else: o.append(("server","stale",R(hs=r),None))
    if s.dma and not s.fl and (s.sm==s.dma or not c["smmu"]): o.append(("device","emit",R(fl=s.dma),None))
    if s.fl: o.append(("hw","land",R(fl=0),"device write after return" if bad_write(s,s.fl) else None))
    if s.dma: o.append(("device","finish",R(dma=0),None))
    if s.ph=="HELD": o.append(("kernel","deadline",R(ph="DRAIN"),None))
    if s.ph=="DRAIN":
        if s.ms or s.sm: o.append(("kernel","unmap",R(ms=0,sm=0),None))
        elif s.dma and not c["smmu"] and c["reset"]: o.append(("kernel","reset",R(dma=0,fl=0),None))
        elif (not c["wait"]) or (not s.fl and (c["smmu"] or not s.dma)): o.append(("kernel","resume",R(ph="RUN"),None))
    return o
def check(**kw):
    c={**K,**kw}; i=St("RUN",0,frozenset(),True,0,0,0,0); par={i:None}; q=deque([i]); bad={}
    while q:
        s=q.popleft()
        for w,a,n,b in steps(s,c):
            if b and b not in bad:
                t=[a];x=s
                while par[x]: x,l=par[x]; t.append(l)
                bad[b]=t[::-1]
            if n not in par: par[n]=(s,a); q.append(n)
    # caller-owned exit: kernel+hw steps alone reach RUN from every state
    stuck=0
    for s in par:
        seen={s};st=[s];ok=False
        while st:
            x=st.pop()
            if x.ph=="RUN": ok=True;break
            for w,a,n,b in steps(x,c):
                if w in("kernel","hw") and n not in seen: seen.add(n);st.append(n)
        stuck+=not ok
    return len(par),bad,stuck
for name,kw in [("full design",{}),("no generation",{"gen":False}),("resume before DMA drains",{"wait":False}),
  ("no SMMU, no reset",{"smmu":False,"reset":False}),("no SMMU, with reset",{"smmu":False}),
  ("no SMMU, no wait",{"smmu":False,"wait":False,"reset":False})]:
    n,b,k=check(**kw); print(f"{name:26} states={n:4} stuck={k:3} violations={b}")
