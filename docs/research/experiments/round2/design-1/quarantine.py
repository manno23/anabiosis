"""As lend.py, but a resolved caller resumes at once and the lent buffer is withheld
(ow=0) until unmapped and drained. Violation: a borrower write lands while the caller owns the buffer."""
from collections import namedtuple, deque
St=namedtuple("St","ph ow g hs srv ms sm dma fl")
def steps(s,c):
    o=[]; R=lambda **k:s._replace(**k)
    if s.ph=="RUN" and s.ow and s.g<2:
        g=s.g+1; o.append(("caller","call",R(ph="HELD",ow=0,g=g,hs=s.hs|({("S",g),("D",g)} if s.srv else set()),ms=g if s.srv else 0),None))
    if s.srv:
        if s.ms:
            o.append(("server","write",s,"server write to owned buffer" if s.ow else None))
            if not s.dma: o.append(("server","submit",R(sm=s.ms,dma=s.ms),None))
        o.append(("server","crash",R(srv=False,hs=frozenset(h for h in s.hs if h[0]!="S"),ms=0),None))
    for h in s.hs:
        r=s.hs-{h}
        o.append(("server","reply",R(ph="RUN",hs=r),None) if s.ph=="HELD" and h[1]==s.g else ("server","stale",R(hs=r),None))
    if s.dma and not s.fl and (s.sm==s.dma or not c["smmu"]): o.append(("device","emit",R(fl=s.dma),None))
    if s.fl: o.append(("hw","land",R(fl=0),"device write to owned buffer" if s.ow else None))
    if s.dma: o.append(("device","finish",R(dma=0),None))
    if s.ph=="HELD": o.append(("kernel","deadline",R(ph="RUN"),None))
    if s.ph=="RUN" and not s.ow:
        if s.ms or s.sm: o.append(("kernel","unmap",R(ms=0,sm=0),None))
        elif not s.fl and (c["smmu"] or not s.dma): o.append(("kernel","return",R(ow=1),None))
    return o
def check(c):
    i=St("RUN",1,0,frozenset(),True,0,0,0,0); seen={i};q=deque([i]);bad=set()
    while q:
        s=q.popleft()
        for w,a,n,b in steps(s,c):
            if b: bad.add(b)
            if n not in seen: seen.add(n);q.append(n)
    def reach(s,goal):
        v={s};st=[s]
        while st:
            x=st.pop()
            if goal(x): return True
            for w,a,n,b in steps(x,c):
                if w in("kernel","hw") and n not in v: v.add(n);st.append(n)
        return False
    return len(seen),bad,sum(not reach(s,lambda x:x.ph=="RUN") for s in seen),sum(not reach(s,lambda x:x.ow) for s in seen)
for n,c in(("SMMU",{"smmu":True}),("no SMMU, no reset",{"smmu":False})):
    a,b,x,m=check(c);print(f"{n:20} states={a} violations={b} caller-stuck={x} memory-stuck={m}")
