"""Design 1 section 3.3 rules, transcribed, with one extra level of lending.
C --Once1--> K --Once2--> D, one Region, D may map it to a device (SMMU present and correct).
One boot, each Once used once, so generations are not the issue.
owner : who the kernel says owns the Region ('C','K' or None while lent/quarantined)
Variants:
  literal : RESOLVE(o): each lent Region -> Owned(caller of o) (or Quarantined, then Owned(caller of o))
  parent  : a Region returns to whoever lent it, and only if that lend is still live;
            resolving the outer Once also cancels every lend derived from it
Second axis:
  okwait  : on REPLY the generation is consumed at once and delivery waits for QUIET (section 3.4 prose)
"""
from collections import namedtuple, deque
import sys
S = namedtuple("S", "o1 o2 owner mK mD dev fl q")
# o1,o2: I idle, H held, R resolved.  mK,mD: CPU mapping held.  dev: SMMU mapping live and DMA running
# fl: translated write in flight.  q: None or the principal the quarantined Region will go to


def steps(s, parent):
    out = []
    def add(who, act, bad=None, **k):
        out.append((who, act, s._replace(**k), bad))
    if s.o1 == "I" and s.owner == "C":
        add("C", "C calls K (Once1), lends R", o1="H", owner=None, mK=True)
    # K sub-lends to D: Region becomes Lent(Once2)
    if s.o1 == "H" and s.mK and s.o2 == "I":
        add("K", "K calls D (Once2), sub-lends R", o2="H", mD=True, mK=False)
    if s.o2 == "H" and s.mD and not s.dev:
        add("D", "D maps R to device, starts DMA", dev=True)
    if s.dev and not s.fl:
        add("dev", "device emits a write", fl=True)
    if s.fl:
        bad = f"device write lands while kernel says Owned({s.owner})" if s.owner else None
        add("dev", "write lands", bad, fl=False)
    if s.mK and s.owner == "C":
        add("K", "K writes R", "K can write memory owned by C")
    if s.mD and s.owner:
        add("D", "D writes R", f"D can write memory owned by {s.owner}")

    def resolve(o, how):
        caller = "C" if o == 1 else "K"
        k = {f"o{o}": "R"}
        # "remove CPU mappings of all lends of (o,g), and of lends derived from them"
        k["mD"] = False
        if o == 1:
            k["mK"] = False
        target = caller
        if parent:
            if o == 1 and s.o2 == "H":
                k["o2"] = "R"                      # derived lend is cancelled too
            if o == 2 and s.o1 != "H":
                target = None                      # Once1 already gone: nothing to hand back
        if target is None:
            pass
        elif s.dev or s.fl:
            k.update(owner=None, q=target, dev=False)   # SMMU invalidate; sync outstanding
        elif s.q:                                       # already quarantined by an earlier resolve
            k.update(q=target)
        else:
            if parent and target == "K":
                k.update(owner=None, mK=True)           # K gets back its *borrow*, not ownership
            else:
                k.update(owner=target)
                if target == "K":
                    k.update(mK=True)
        add("kernel", f"Once{o} resolves ({how})", **k)
    if s.o2 == "H":
        resolve(2, "reply"); resolve(2, "deadline")
    if s.o1 == "H":
        resolve(1, "reply"); resolve(1, "deadline")
    if s.q and not s.fl:
        if parent and s.q == "K":
            if s.o1 == "H":
                add("kernel", "QUIET: borrow returns to K", q=None, mK=True)
            else:
                add("kernel", "QUIET: R returns to C", q=None, owner="C")
        else:
            add("kernel", f"QUIET: R becomes Owned({s.q})", q=None, owner=s.q, mK=s.mK or s.q == "K")
    return out


def check(parent):
    i = S("I", "I", "C", False, False, False, False, None)
    par = {i: None}; q = deque([i]); bad = {}
    def trace(s, last):
        t = [last]
        while par[s]:
            s, a = par[s]; t.append(a)
        return t[::-1]
    while q:
        s = q.popleft()
        if s.o1 == "R" and s.owner == "K":
            bad.setdefault("Once1 resolved, yet kernel says R is Owned(K)", trace(s, "--"))
        for w, a, n, b in steps(s, parent):
            if b and b not in bad:
                bad[b] = trace(s, a)
            if n not in par:
                par[n] = (s, a); q.append(n)
    # can C get R back once Once1 has resolved, using kernel and device-drain steps only?
    lost = 0
    for s in par:
        if s.o1 != "R":
            continue
        seen = {s}; st = [s]; ok = False
        while st:
            x = st.pop()
            if x.owner == "C":
                ok = True; break
            for w, a, n, b in steps(x, parent):
                if w in ("kernel", "dev") and n not in seen:
                    seen.add(n); st.append(n)
        lost += not ok
    return len(par), bad, lost


for name, p in (("literal", False), ("parent-tree", True)):
    n, bad, lost = check(p)
    print(f"== {name}: states={n} states where C never regains R={lost}")
    for b, t in bad.items():
        print("  VIOLATION:", b)
        for x in t:
            print("     ", x)


# Second model: one Region, two concurrent lends of different ranges (or two read-only lends).
# Region has ONE st field in section 3.1; RESOLVE and QUIET act on the Region.
def two_ranges(per_range):
    # state: lendA, lendB in {L live, Q quarantined, D done}, flB in-flight write of job B
    init = ("L", "L", False)
    par = {init: None}; q = deque([init]); bad = None
    def owned(s):
        return "D" in (s[0], s[1]) if not per_range else s[1] == "D"
    while q:
        s = q.popleft(); a, b, f = s; nx = []
        if a == "L": nx.append(("job A resolves", ("Q", b, f)))
        if a == "Q": nx.append(("QUIET for A: Region -> Owned(caller)", ("D", b, f)))
        if b == "L" and not f: nx.append(("device job B emits a write", (a, b, True)))
        if f:
            if owned(s) and not bad:
                t = ["job B's write lands: Region is Owned(caller)"]; x = s
                while par[x]: x, l = par[x]; t.append(l)
                bad = t[::-1]
            nx.append(("lands", (a, b, False)))
        if b == "L": nx.append(("job B resolves", (a, "Q", f)))
        if b == "Q" and not f: nx.append(("QUIET for B", (a, "D", f)))
        for l, n in nx:
            if n not in par: par[n] = (s, l); q.append(n)
    return len(par), bad
for name, p in (("one state per Region (as written)", False), ("state per lent range", True)):
    print("== two jobs,", name, two_ranges(p))


# Third model: the Ok path. Section 3.3: REPLY requires Held and RESOLVE sets gen+1, Idle.
# Section 3.4 prose: on Ok the kernel waits for quiescence before delivering, up to the deadline.
def okwait(timeout_from_resolving, quiet_possible):
    init = "Held"
    seen = {init}; st = [init]
    while st:
        x = st.pop(); nx = []
        if x == "Held": nx = ["OkWait", "Delivered"]     # reply / TIMEOUT'
        if x == "OkWait":
            if quiet_possible: nx.append("Delivered")
            if timeout_from_resolving: nx.append("Delivered")
        for n in nx:
            if n not in seen: seen.add(n); st.append(n)
    def reach(x):
        s2 = {x}; q = [x]
        while q:
            y = q.pop()
            if y == "Delivered": return True
            n = (["OkWait", "Delivered"] if y == "Held" else
                 ["Delivered"] if y == "OkWait" and (quiet_possible or timeout_from_resolving) else [])
            for z in n:
                if z not in s2: s2.add(z); q.append(z)
        return False
    return [x for x in seen if not reach(x)]
print("== Ok path, sync never completes, TIMEOUT rules as written: stuck in", okwait(False, False))
print("== Ok path, sync never completes, extra timeout rule from OkWait: stuck in", okwait(True, False))
