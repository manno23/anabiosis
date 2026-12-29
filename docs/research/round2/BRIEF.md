# Common brief for Round 2: whole-system designs

Research and design only. No production code.

## Read first
1. `docs/research/round1/BRIEF.md` (the owner's goals and questions, and the source rules, which still apply).
2. `docs/research/00-problem-and-glossary.md`.
3. All of `docs/research/round1/`: seven branch reports, `CITATION-CHECK.md` (apply its corrections) and `SYNTHESIS.md`.

Do NOT read other files in `docs/research/round2/`. Do not dispatch subagents. Do not commit or push.

## Your task
Develop ONE whole-system design from the starting position in your dispatch.
Commit to that position and make the strongest version of it. Do not drift
toward a compromise with the other two designs. If the position cannot meet a
goal, say so plainly; do not paper over it. You may borrow any Round 1 finding.

## Required sections (about 4,000 to 6,000 words)
1. **Position** in five lines: the bet, and what it gives up.
2. **Layers**, with an ASCII diagram, and what is in the trusted base (name each
   component and estimate its size, labelled as estimate).
3. **Primitives** with semi-formal semantics: signatures, state, transition or
   reduction rules, invariants. The set must cover a process, a driver and an
   accelerator kernel. Say which primitive each of the three uses.
4. **Interfaces** between layers, including the device driver contract.
5. **The three scales**: one worked example (a client calling a key-value
   service that streams results through an accelerator filter) traced
   in-process, across processes and across machines, with a sequence diagram.
6. **Failure model**: crash, loss, duplication, partition, cancellation,
   revocation, device reset.
7. **Security model**: threat model, how untrusted mobile code is contained,
   what moves, what becomes a remote reference, what is refused.
8. **Distributed garbage collection, versioning and upgrade, debugging.**
9. **Data placement and performance**: what is really controllable; a rough cost
   estimate for a call at each scale, with sources or labelled as guesses.
10. **Bootstrap path**: from the owner's QNX 8.0 AArch64 setup to a self-hosted
    compiler, in ordered stages, each with an exit criterion.
11. **Which of the owner's seven goals are met, partly met or dropped.**
12. **Novelty**: for each thing you would call new, the closest prior work and
    the exact difference.
13. **Three experiments** that could kill the design, each with the result that
    would prove it wrong. At least one must be runnable in under a week.
14. **Sources** (only ones you or a Round 1 branch actually opened; say which).

Mark substantive claims [E] established, [P] plausible or [S] speculative.
Prefer a small precise definition to a broad metaphor.

Your final message to the lead: under 150 words. The bet, the weakest point,
and anything a reviewer should attack first.
