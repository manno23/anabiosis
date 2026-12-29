"""Explicit-state check of reply-handle designs.
Clients A,B each make one call. Server S receives into one kernel reply slot,
hands a duplicate of the handle to delegate D, and may itself reply.
mode 'object': handle names the slot (seL4 MCS reply_transfer checks only 'slot occupied').
mode 'gen'   : handle = (slot, generation); generation bumps on each bind.
Violation: a reply computed for call X resumes client Y != X."""
from collections import deque
def run(mode):
    # state: per-client phase(0 idle,1 replywait,2 done), slot occupant, gen, handles held (frozenset of (call,gen))
    init=((0,0),None,0,frozenset()); q=deque([(init,())]); seen={init}; bad=None
    while q:
        (ph,occ,g,hs),tr=q.popleft(); nxt=[]
        for c in (0,1):
            if ph[c]==0 and occ is None:
                p=list(ph);p[c]=1
                nxt.append(((tuple(p),c,g+1,hs|{("S",c,g+1),("D",c,g+1)}),f"recv call{c}"))
        for h in hs:
            who,c,hg=h; live = occ is not None and (mode=="object" or hg==g)
            if live:
                if occ!=c:
                    return len(seen),tr+(f"{who} replies for call{c} -> resumes client{occ}",)
                p=list(ph);p[occ]=2; nxt.append(((tuple(p),None,g,hs-{h}),f"{who} replies call{c}"))
            else: nxt.append(((ph,occ,g,hs-{h}),f"{who} stale reply rejected/no-op"))
        for s,l in nxt:
            if s not in seen: seen.add(s); q.append((s,tr+(l,)))
    return len(seen),None
for m in("object","gen"): print(m,run(m))
