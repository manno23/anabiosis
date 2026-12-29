# Design-2 section 3.3 with nested calls and token forwarding; Holder keyed by (slot,gen) so finding 1 cannot fire.
# Client calls s1 (slot t). s1 may (a) make a child call to s2 (slot u), or (b) forward tok t to s2 inside a message.
# Checks: B  client told Broken while work caused by its call can still run ("cannot act again")
#         H  slot t open, but no live cell or rule will ever resolve it
from collections import deque
# state: t_open, t_out, h (holder of tok t: 'q1','c1','q2','c2',None), child ('-','q2','c2','ran'), a1,a2
init=(1,None,'q1','-',1,1)
def step(s):
    t,o,h,c,a1,a2=s
    if a1 and h=='q1': yield 'RECV s1 (tok t)',(t,o,'c1',c,a1,a2)
    if a1 and a2 and h=='c1' and c=='-':
        yield 'CALL s1->s2 (child, slot u)',(t,o,h,'q2',a1,a2)
        yield 'CALL s1->s2 with tok t in the payload',(t,o,'q2','fwd',a1,a2)
    if a1 and h=='c1': yield 'RESOLVE t',(0,'ok',None,c,a1,a2)
    if a2 and c=='q2': yield 'RECV s2, child effect runs',(t,o,h,'ran',a1,a2)
    if a2 and h=='q2': yield 'RECV s2 (tok t)',(t,o,'c2',c,a1,a2)
    if a2 and h=='c2': yield 'RESOLVE t',(0,'ok',None,c,a1,a2)
    for i in 1,2:
        if (a1,a2)[i-1]:
            n=(t,o,h)
            if h==f'c{i}': n=(0,'Broken',None)          # Holder(t)=s
            elif h==f'q{i}' and i==1: n=(0,'NotStarted',None)  # t is the message's own slot
            # h=='q2': tok t is inside V of a message for slot u; printed rule resolves only u
            yield f'KILL s{i}',(*n,c,a1 and i!=1,a2 and i!=2)
def run(name,bad):
    seen={init:None};d=deque([init])
    while d:
        s=d.popleft()
        if bad(s):
            tr=[];x=s
            while seen[x]: l,x=seen[x];tr.append(l)
            print(name,'VIOLATION:',' ; '.join(['CALL c->s1 (slot t)']+tr[::-1]));return
        for l,x in step(s):
            if x not in seen: seen[x]=(l,s);d.append(x)
    print(name,'ok')
run('B',lambda s:s[1]=='Broken' and s[3]=='q2' and s[5])
run('H',lambda s:s[0] and s[2]=='q2' and not s[5])
