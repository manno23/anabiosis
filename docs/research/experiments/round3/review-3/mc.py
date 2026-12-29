# Review models of design 3. BFS, shortest trace per violation.
from collections import deque
def bfs(init,succ,bad,terminal_bad=None):
    seen={init:None};q=deque([init]);out={}
    while q:
        s=q.popleft()
        for b in bad(s): out.setdefault(b,s)
        n=list(succ(s))
        if terminal_bad:
            for b in terminal_bad(s,n): out.setdefault(b,s)
        for l,t in n:
            if t not in seen: seen[t]=(s,l);q.append(t)
    def tr(k):
        o=[]
        while seen[k]: k,l=seen[k];o.append(l)
        return o[::-1]
    return len(seen),{b:tr(s) for b,s in out.items()}
def show(n,r): print(f'{n}\n   states={r[0]}', *(f'\n   VIOLATED {k}: '+' ; '.join(v) for k,v in r[1].items()) if r[1] else ['  no violation'])

# M1. Class>=r domain; one machine; k=2 inputs; each step adds 1 to a Private region IN PLACE; STEP updates vol,
# FLUSH dur:=vol later (batching). CRASH: vol:=dur. Region is outside the image (Domain/Machine def, 3.1, 4.2).
# mode: 'inplace' (as written, Torn only on ABORT) ; 'flush1' flush right after each step ;
# 'wal' durable "Torn" mark is flushed before first in-place write, cleared in the step's own commit+flush
def m1(mode,N=2,C=2):
    # (vol cursor,dur cursor,region,crashes, durTorn, phase)   phase: 0 idle, 1 marked/writing
    def succ(s):
        v,d,r,c,t,p=s
        if mode in('inplace','flush1'):
            if v<N and (mode=='inplace' or v==d): yield 'step in%d (region+=1 in place, vol commit)'%v,(v+1,d,r+1,c,t,0)
            if v!=d: yield 'flush',(v,v,r,c,t,0)
        else:
            if p==0 and v<N and not t: yield 'flush Torn mark',(v,d,r,c,1,1)
            if p==1: yield 'step+commit+flush',(v+1,v+1,r+1,c,0,0); yield 'partial write',(v,d,-1,c,1,2)
            if t and p in(0,): yield 'on_torn rebuild',(v,d,d,c,0,0)
        if c<C: yield 'crash',(d,d,r,c+1,t,0)
    def bad(s):
        v,d,r,c,t,p=s
        if p==0 and not t and r!=v: yield 'region != state at a label (I4,I1)'
    return bfs((0,0,0,0,0,0),succ,bad)
for m in('inplace','flush1','wal'): show('M1 in-place region, '+m,m1(m))

# M2. Two machines A,B in one domain, intra-domain message A->B not release-gated; payload nondeterministic (1|2).
# commit 'domain' = one cut ; 'machine' = 4.2's per-image slot swap treated as the durable commit.
def m2(commit,C=1):
    # vol: a (0 or payload sent), b (0 or payload consumed); dur same
    def succ(s):
        a,b,da,db,c=s
        if a==0:
            for x in(1,2): yield 'A step picks %d, sends'%x,(x,b,da,db,c)
        if a and b==0: yield 'B consumes %d'%a,(a,a,da,db,c)
        if commit=='domain':
            if (a,b)!=(da,db): yield 'flush D',(a,b,a,b,c)
        else:
            if a!=da: yield 'swap A',(a,b,a,db,c)
            if b!=db: yield 'swap B',(a,b,da,b,c)
        if c<C: yield 'crash',(da,db,da,db,c+1)
    def bad(s):
        a,b,_,_,_=s
        if b and a and a!=b: yield 'B consumed a message A never sent'
    return bfs((0,0,0,0,0),succ,bad)
for m in('domain','machine'): show('M2 commit scope, '+m,m2(m))

# M3. Server machine K, one Seq outbox per client with n=1 credit. Client X never acks (partitioned or hostile).
# Rule (6): full outbox => writer not runnable. Y is healthy. Y's timer / cancel are inputs to K as well.
def m3(rule):
    # inbox x,y counts, outbox x,y counts, yDone
    def succ(s):
        ix,iy,ox,oy,y=s
        run=(ox<1 and oy<1) if rule=='machine' else True
        if run and ix and ox<1: yield 'K serves X',(ix-1,iy,ox+1,oy,y)
        if run and iy and oy<1: yield 'K serves Y',(ix,iy-1,ox,oy+1,y)
        if oy: yield 'Y acks',(ix,iy,ox,oy-1,y+1)
    def term(s,n):
        if not n and s[4]<2: yield 'healthy client Y never answered'
    return bfs((2,2,0,0,0),succ,lambda s:[],term)
show('M3 machine-wide stall (as written)',m3('machine')); show('M3 per-queue reservation',m3('queue'))

# M4. Reply carries an owned thing (Private region / queue right). Once settled by first acceptance; STALE => re-ack; RETIRE on ack.
def m4(ack):
    # owner: S,'net','C',None ; once: open/reply/expired ; outbox present
    def succ(s):
        own,once,ob=s
        if own=='S' and not ob and once!='x': yield 'server commits reply, gives away rho',('net',once,1)
        if once=='open': yield 'timer accepted: Expired',(own,'expired',ob)
        if ob:
            if once=='open': yield 'reply accepted',('C','reply',0)
            elif once=='expired':
                if ack=='stale-ack': yield 'late reply: ignore, re-ack; writer retires',('nobody','expired',0)
                else: yield 'late reply: refused, contents returned',('S','x',0)
    return bfs(('S','open',0),succ,lambda s:['rho owned by nobody'] if s[0]=='nobody' else [])
show('M4 late reply, STALE re-ack (as written)',m4('stale-ack')); show('M4 refusal distinguishable',m4('refuse'))

# M5. Repeated moves A->B->A->B, image messages may be duplicated/delayed. ver = progress of machine.
def m5(check,M=3):
    # host images (ver,move) or None ; cell ; phase; msgs set of (dst,ver,move)
    def succ(s):
        hA,hB,cell,mv,msgs,ph=s   # ph: run / sent(move mv in progress)
        H={'A':hA,'B':hB}; o='B' if cell=='A' else 'A'
        def mk(H,cell,mv,msgs,ph): return (H['A'],H['B'],cell,mv,msgs,ph)
        if ph=='run':
            if H[cell][0]<mv+1 and mv<M+1:
                G=dict(H);G[cell]=(H[cell][0]+1,H[cell][1]);yield 'step@'+cell,mk(G,cell,mv,msgs,ph)
            if mv<M: yield 'freeze@%s, send image v%d (move %d)'%(cell,H[cell][0],mv+1),mk(H,cell,mv+1,msgs|{(o,H[cell][0],mv+1)},'sent')
        for d,v,m in msgs:
            if d!=cell and H[d] is None and (not check or (ph=='sent' and m==mv)):
                G=dict(H);G[d]=(v,m);yield 'install inert v%d (from move %d)@%s'%(v,m,d),mk(G,cell,mv,msgs,ph)
        if ph=='sent' and H[o] is not None:
            G=dict(H);G[cell]=None;yield 'cell->%s, %s runs, old copy collected'%(o,o),mk(G,o,mv,msgs,'run')
    seen_max={}
    def bad(s):
        # regress: running image version below the version frozen for the latest move
        hA,hB,cell,mv,msgs,ph=s
        if ph=='run' and mv:
            fr=max(v for d,v,m in msgs if m==mv)
            if {'A':hA,'B':hB}[cell][0]<fr: yield 'running host has a rolled-back image (I3)'
    return bfs(((0,0),None,'A',0,frozenset(),'run'),succ,bad)
show('M5 repeated move, no move number checked (7 as written)',m5(False)); show('M5 with move number in image+cell',m5(True))
