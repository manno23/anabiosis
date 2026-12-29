# Exhaustive BFS over a one-shot resume protocol on a lossy, duplicating, reordering link.
# Holder A sends resume(token,v). Host B owns continuation K.
# K's effect: 'int' = part of B's atomic commit; 'ext' = external, performed separately.
# Net is a set: a message once sent may be delivered any number of times (dup) or never (loss).
# B crash wipes volatile state. Budget: 2 crashes, 2 sends with different values (faulty/rebooted holder).
from collections import deque
def run(dedup, gc, epoch, ext, maxcrash=2):
    # state: net frozenset, dur (status,epoch), vol status, runs count, acked, crashes, sends, gcd, pend
    init=(frozenset(),'armed','armed',0,0,0,0,0)
    # fields: net, dstat, vstat, runs, crashes, sends, epochB, extpending(1=dispatched, effect not yet marked)
    seen={init:None};q=deque([init]);bad=None;n=0
    while q:
        s=q.popleft();n+=1
        net,d,v,r,c,k,e,p=s
        if r>1: bad=s;break
        nx=[]
        if k<2: nx.append((f'send v{k} ep0',(net|{(k,0)},d,v,r,c,k+1,e,p)))
        for m in net:
            if epoch and m[1]!=e: continue          # stale incarnation: refuse
            st = v if dedup!='none' else 'armed'
            if st in('armed','absent') and not p:
                if dedup=='none': nx.append((f'run {m}',(net,d,v,r+1,c,k,e,p)))
                elif dedup=='volatile': nx.append((f'run {m}',(net,d,'spent',r+1,c,k,e,p)))
                elif not ext:                         # atomic commit: spent+effect
                    nx.append((f'commit {m}',(net,'spent','spent',r+1,c,k,e,p)))
                else:                                 # accept durably, effect later
                    nx.append((f'accept {m}',(net,'spent','spent',r,c,k,e,1)))
        if p==1: nx.append(('ext effect',(net,d,v,r+1,c,k,e,2)))   # effect done, not journalled
        if p==2: nx.append(('journal done',(net,d,v,r,c,k,e,0)))
        if gc and d=='spent' and not p:               # forget tombstone
            nx.append(('gc',(net,'absent','absent',r,c,k,e+1 if epoch else e,p)))
        if c<maxcrash: nx.append(('crash',(net,d,d,r,c+1,k,e,1 if p else 0))) # recovery re-drives pending
        for l,t in nx:
            if t not in seen: seen[t]=(s,l);q.append(t)
    tr=[]
    while bad and seen[bad]: bad,l=seen[bad];tr.append(l)
    return n,tr[::-1]
for name,a in {'no dedup':('none',0,0,0),'volatile dedup':('volatile',0,0,0),'durable, atomic effect':('durable',0,0,0),
 'durable, early GC (absent=accept)':('durable',1,0,0),'durable, GC + epoch fence':('durable',1,1,0),
 'durable, external effect':('durable',0,0,1)}.items():
    n,t=run(*a);print(f'{name:36s} states={n:4d}', 'VIOLATION: '+' ; '.join(t) if t else 'safe (<=1 effect)')
print('volatile dedup, 0 crashes:',run('volatile',0,0,0,0))
