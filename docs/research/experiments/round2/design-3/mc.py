# Exhaustive BFS. Client step machine C sends one request (identity 0) to server step machine S; S's
# step adds 1 to state and emits a reply. Network: loss (never deliver), duplication, reordering.
# Volatile part = image not yet flushed. Crash restores the durable image. S may be moved A->B.
from collections import deque
def run(release='after', cursor='same', move=None, inc=False, maxcrash=2):
    # server image: (applied, cursor); dur, vol. outgoing replies carry value of applied.
    # owner: 'A','B'; frozen/installed flags for move
    init=dict(cd='wait',net=frozenset({'req'}),dA=(0,0),vA=(0,0),dB=None,vB=None,own='A',A='run',B='none',cr=0,got=None)
    key=lambda s:tuple(sorted(s.items(),key=lambda k:k[0]))
    seen={key(init):None};q=deque([init]);viol={}
    def put(s,t,l):
        k=key(t)
        if k not in seen: seen[k]=(key(s),l);q.append(t)
    while q:
        s=q.popleft()
        tot=[s['vA'] if s['A']=='run' else None, s['vB'] if s['B']=='run' else None]
        live=[t for t in tot if t]
        if len(live)>1: viol.setdefault('two active owners',key(s))
        if any(t[0]>1 for t in live): viol.setdefault('step applied twice',key(s))
        # client saw reply 1 but no surviving image can ever show it
        if s['got']==1 and max([0]+[x[0] for x in (s['dA'],s['dB']) if x])==0: viol.setdefault('reply seen, state lost',key(s))
        for n in 'AB':
            v,d,st=s['v'+n],s['d'+n],s[n]
            if st=='run':
                if 'req' in s['net']:
                    if v[1]==0:
                        nv=(v[0]+1,1)
                        t=dict(s);t['v'+n]=nv
                        if release=='before': t['net']=s['net']|{'rep'}
                        put(s,t,'step@'+n)
                    elif d[1]==1 or release=='before':
                        t=dict(s);t['net']=s['net']|{'rep'};put(s,t,'resend@'+n)
                if v!=d:
                    if cursor=='same':
                        t=dict(s);t['d'+n]=v;put(s,t,'commit@'+n)
                    else:
                        t=dict(s);t['d'+n]=(v[0],d[1]);put(s,t,'commit-state@'+n)
                        if d[0]==v[0]: t=dict(s);t['d'+n]=v;put(s,t,'commit-cursor@'+n)
                elif v[1]==1: t=dict(s);t['net']=s['net']|{'rep'};put(s,t,'release@'+n)
            if st in('run','frozen') and s['cr']<maxcrash:
                t=dict(s);t['v'+n]=d;t['cr']+=1;put(s,t,'crash@'+n)
        if 'rep' in s['net'] and s['cd']=='wait': t=dict(s);t['cd']='done';t['got']=1;put(s,t,'client step')
        if move:
            if s['A']=='run' and s['B']=='none' and s['vA']==s['dA']:
                t=dict(s)
                if move=='ledger': t['A']='frozen'
                t['net']=s['net']|{('img',s['dA'])};put(s,t,'freeze+send image')
            for m in s['net']:
                if isinstance(m,tuple) and s['B']=='none':
                    t=dict(s);t['dB']=t['vB']=m[1]
                    t['B']='run' if move=='naive' else 'inert';put(s,t,'install@B')
            if move=='ledger' and s['B']=='inert' and s['own']=='A' and s['A']=='frozen':
                t=dict(s);t['own']='B';put(s,t,'ledger flips owner')
                t=dict(s);t['A']='run';t['B']='dead';put(s,t,'ledger cancels move')
            if s['own']=='B' and s['B']=='inert': t=dict(s);t['B']='run';put(s,t,'start@B')
    def tr(k):
        o=[]
        while seen[k]: k,l=seen[k];o.append(l)
        return o[::-1]
    return len(seen),{k:tr(v) for k,v in viol.items()}
for nm,a in {'atomic commit, release after':{}, 'release before commit':dict(release='before'),
 'state and cursor committed separately':dict(cursor='split'),
 'move: owner cell (ledger)':dict(move='ledger'),'move: naive copy, source not frozen':dict(move='naive')}.items():
    n,v=run(**a);print(f'{nm:42s} states={n:5d}',v or 'no violation')
