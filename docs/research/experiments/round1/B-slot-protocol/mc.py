"""Exhaustive check of the remote rule for `perform op v` with a resumption token.
Client: durable state = resolved outcome or None; volatile program counter lost on crash.
Net: set-with-duplication (messages persist => dup+reorder; loss = never delivered).
Server: effect counter (ground truth), volatile or durable memo keyed by token id.
Knobs: stable client epoch/slot, stable server memo, atomic(effect,memo).
Checked: R = continuation resumed more than once (observable outputs of the rest of the program),
         E = handler body effect executed more than once per logical call,
         O = client continuation ran with Lost/timeouts while effect had happened (indeterminate)."""
import itertools,collections
def run(c_stable,s_stable,atomic,crashC=1,crashS=1,resend=2,dedup=True):
    # state: (slot, resumed, reqs(int sent), req_in_net, rep_in_net, memo, s_pc, effects, cc, cs, outcome)
    init=(0,0,0,False,False,False,0,0,0,0,None)
    seen={init};q=collections.deque([init]);bad=set();
    while q:
        s=q.popleft()
        slot,res,sent,rq,rp,memo,pc,eff,cc,cs,out=s
        n=[]
        if not slot and sent<resend: n.append((slot,res,sent+1,True,rp,memo,pc,eff,cc,cs,out))
        if rq and pc==0:                      # deliver request (stays in net => may be duplicated)
            if dedup and memo: n.append((slot,res,sent,rq,True,memo,0,eff,cc,cs,out))
            elif atomic: n.append((slot,res,sent,rq,True,True,0,eff+1,cc,cs,out))
            else: n.append((slot,res,sent,rq,rp,memo,1,eff+1,cc,cs,out)) # effect done, memo not yet
        if pc==1: n.append((slot,res,sent,rq,True,True,0,eff,cc,cs,out))
        if rp and not slot: n.append((1,res+1,sent,rq,rp,memo,pc,eff,cc,cs,'ok'))   # accept first resolution
        if not slot and sent>0: n.append((1,res+1,sent,rq,rp,memo,pc,eff,cc,cs,'lost')) # timeout
        if cc<crashC and sent>0: n.append((slot if c_stable else 0,res,sent if c_stable else 0,rq,rp,memo,pc,eff,cc+1,cs,out))
        if cs<crashS: n.append((slot,res,sent,rq,rp,memo if s_stable else False,0,eff,cc,cs+1,out))
        for t in n:
            if t[1]>1: bad.add('R')
            if t[7]>1: bad.add('E')
            if t[10]=='lost' and t[7]>0: bad.add('O')
            if t[7]<4 and t[1]<4 and t not in seen: seen.add(t);q.append(t)
    return len(seen),''.join(sorted(bad))
print("stableClientSlot stableServerMemo atomicEffectMemo crashes -> states violations")
for cr in (0,1):
  for c,s,a in itertools.product((0,1),repeat=3):
    print(c,s,a,'crash' if cr else 'nocrash',*run(c,s,a,cr,cr))
print('no dedup, no crash',run(1,1,1,0,0,dedup=False))
