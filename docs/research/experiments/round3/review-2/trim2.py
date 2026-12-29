p='review-2-language-first.md';s=open(p).read()
def r(a,b=''):
    global s
    assert s.count(a)==1,(s.count(a),a[:60]); s=s.replace(a,b)
r("- **Logs are a secrecy sink.** Logged inputs hold the full contents of a class. They need a class and a place to live.\n")
r(" The timer signal also needs a per-carrier alternate stack, since the interrupted stack is cell-controlled. QNX documents one, so this is an unstated obligation, not a blocker."," The timer signal also needs a per-carrier alternate stack, which QNX documents; the design should say so.")
r("5. The permanent interpreter as an oracle for the compiler.\n")
r("| Goals 5 and 7 | Honestly downgraded in §11, not quietly dropped |\n","| Goals 5 and 7 | Openly downgraded in §11, not quietly dropped |\n")
r("\nBefore writing the runtime, also run the §3.3 rules through a model checker with nested calls, forwarded tokens and slot reuse. It took minutes to find the three traces above.\n","\nAlso model-check repaired §3.3 rules, with nested calls, forwarded tokens and slot reuse, before writing the runtime.\n")
r(" The checker finds this at once."," ") if " The checker finds this at once." in s else r("The checker finds this at once. ")
r(" FlexOS (2022) also lets the isolation mechanism be chosen at build time behind abstract gates [E]."," FlexOS (2022) also chooses the isolation mechanism at build time behind abstract gates [E].")
r(" Structural validation also cannot check semantic invariants, so state that limit.")
r("- **\"Quiet point\" may never come.** A service holding forwarded tokens or long flows is never quiet. Draining has no deadline, and killing has the problem in section 2.1.","- **\"Quiet point\" may never come** for a service with long flows. Draining has no deadline, and killing has the problem in section 2.1.")
open(p,'w').write(s)
