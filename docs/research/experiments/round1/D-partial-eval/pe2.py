# Toy check: anytime PE on fine-grained CBV terms with an escaping op (tick/get),
# locally handled state, errors. Compare trace+result of M and residual R.
import random,itertools
# terms: ('n',k) ('v',x) ('+',a,b) ('let',x,a,b) ('if',a,b,c) ('op',a) ('div',a,b)
#        ('local',s0,body) : closed handler for ('lget',) and ('lput',a) inside body
class Err(Exception):pass
def ev(t,env,st,tr,world):
    k=t[0]
    if k=='n':return t[1]
    if k=='v':return env[t[1]]
    if k=='+':
        a=ev(t[1],env,st,tr,world);return a+ev(t[2],env,st,tr,world)
    if k=='div':
        a=ev(t[1],env,st,tr,world);b=ev(t[2],env,st,tr,world)
        if b==0: raise Err('div0')
        return a//b
    if k=='let':
        a=ev(t[2],env,st,tr,world);return ev(t[3],{**env,t[1]:a},st,tr,world)
    if k=='if':return ev(t[2] if ev(t[1],env,st,tr,world) else t[3],env,st,tr,world)
    if k=='op':
        a=ev(t[1],env,st,tr,world);tr.append(a);world[0]=(world[0]*3+a+1)%7;return world[0]
    if k=='local':
        s=[ev(t[1],env,st,tr,world)];return ev(t[2],env,s,tr,world)
    if k=='lget':return st[0]
    if k=='lput':st[0]=ev(t[1],env,st,tr,world);return st[0]
def obs(t,env,w):
    tr=[]
    try:r=ev(t,env,None,tr,[w])
    except Err as e:r=str(e)
    return r,tuple(tr)
cnt=itertools.count()
def pe(t,env,fuel,mode):
    """returns (binds, atom). atom is ('n',k)|('v',x). binds: residual lets, in order.
    local state is run at spec time only while straight-line; else left residual."""
    def go(t,env,st):
        """st: None or [atom]; returns binds,atom"""
        k=t[0]
        if fuel[0]<=0 and k not in('n','v'):
            return stop(t,env,st)
        fuel[0]-=1
        if k=='n':return [],t
        if k=='v':return [],env.get(t[1],t)
        if k in('+','div'):
            b1,a=go(t[1],env,st);b2,b=go(t[2],env,st)
            if a[0]==b[0]=='n' and (k=='+' or b[1]!=0):
                return b1+b2,('n',a[1]+b[1] if k=='+' else a[1]//b[1])
            x='r%d'%next(cnt);return b1+b2+[(x,(k,a,b))],('v',x)
        if k=='let':
            b1,a=go(t[2],env,st)
            b2,b=go(t[3],{**env,t[1]:a},st);return b1+b2,b
        if k=='op':
            b1,a=go(t[1],env,st)
            if mode=='run' and a[0]=='n':              # unsound control: perform at encode
                ENC.append(a[1]);W[0]=(W[0]*3+a[1]+1)%7;return b1,('n',W[0])
            x='r%d'%next(cnt);return b1+[(x,('op',a))],('v',x)
        if k=='lget':return [],st[0]
        if k=='lput':
            b1,a=go(t[1],env,st);st[0]=a;return b1,a
        if k=='local':
            b1,a=go(t[1],env,st);b2,b=go(t[2],env,[a]);return b1+b2,b
        if k=='if':
            b1,c=go(t[1],env,st)
            if c[0]=='n':
                b2,b=go(t[2] if c[1] else t[3],env,st);return b1+b2,b
            # dynamic: specialise arms separately; if local state may change, return (val,state) is
            # not expressible in toy, so residualise the join by duplicating nothing: use snapshot rule
            s1=None if st is None else [st[0]];s2=None if st is None else [st[0]]
            p=go(t[2],env,s1);q=go(t[3],env,s2)
            if st is not None and s1!=s2: raise Skip
            if st is not None: st[0]=s1[0]
            if st is not None and s1[0][0]=='v' and s1[0][1] in {x for x,_ in p[0]+q[0]}: raise Skip
            x='r%d'%next(cnt);return b1+[(x,('if',c,wrap(p),wrap(q)))],('v',x)
    def stop(t,env,st):
        if st is not None: raise Skip   # fuel out inside a static handler: caller keeps M
        r=t
        for x,a in env.items(): r=('let',x,a,r)
        x='r%d'%next(cnt);return [(x,r)],('v',x)
    return go(t,env,None)
class Skip(Exception):pass
def wrap(p):
    t=p[1]
    for x,a in reversed(p[0]):
        if DROP and a[0]=='div' and x not in fv(t): continue   # unsound control: drop unused partial op
        t=('let',x,a,t)
    return t
def fv(t):
    if t[0]=='v':return {t[1]}
    return set().union(*[fv(c) for c in t if isinstance(c,tuple)]) if len(t)>1 else set()
DROP=False
def gen(d,vs,loc):
    c=['n','v']
    if d>0:c+=['+','let','let','if','op','div','local']+(['lget','lput'] if loc else [])
    k=random.choice(c)
    if k=='n':return('n',random.randint(0,3))
    if k=='v':return('v',random.choice(vs))
    if k=='lget':return('lget',)
    if k in('op','lput'):return(k,gen(d-1,vs,loc))
    if k=='let':
        x='x%d'%len(vs);return('let',x,gen(d-1,vs,loc),gen(d-1,vs+[x],loc))
    if k=='if':return('if',gen(d-1,vs,loc),gen(d-1,vs,loc),gen(d-1,vs,loc))
    if k=='local':return('local',gen(d-1,vs,loc),gen(d-1,vs,True))
    return(k,gen(d-1,vs,loc),gen(d-1,vs,loc))
def run(mode,N):
    global ENC,W,DROP
    DROP=mode=='drop';cred=0
    random.seed(1);bad=skip=eff=0
    for _ in range(N):
        t=gen(5,['s','d'],False);s=random.randint(0,3)
        ENC=[];W=[0]
        try:R=wrap(pe(t,{'s':('n',s)},[random.choice([0,1,3,8,20,10**6])],mode))
        except Skip:skip+=1;continue
        ok=True
        if mode=='run': # generous scoring: credit encode-time trace, one delivery, same starting world
            for d in range(4):
                m=obs(t,{'s':s,'d':d},0); r=obs(R,{'d':d},W[0]); cred+= m!=(r[0],tuple(ENC)+r[1]) and d==0
        for d in range(4):
            for w in range(2):
                m=obs(t,{'s':s,'d':d},w); r=obs(R,{'d':d},w)
                ok&= m==r
        eff+= any(obs(t,{'s':s,'d':d},0)[1] for d in range(4))
        bad+=not ok
    print(mode,'tested',N-skip,'fell back to unspecialised',skip,'with effects',eff,'MISMATCHES',bad,'mismatch at d=0 even crediting encode-time effects',cred)
for m in('sound','run','drop'):run(m,200000)
