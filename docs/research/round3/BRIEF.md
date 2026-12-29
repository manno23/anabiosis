# Common brief for Round 3: adversarial review

You are a fresh reviewer. Your job is to break one design, not to improve its
prose. Research only; no production code.

Read `round1/BRIEF.md` (goals, questions, source rules), `00-problem-and-glossary.md`,
`round1/SYNTHESIS.md`, `round1/CITATION-CHECK.md`, then your design in `round2/`.
Consult Round 1 reports as needed. Do not read the other designs or reviews. Do
not dispatch subagents, commit or push.

Attack, with a section for each:
1. Security.
2. Failure handling (find a concrete interleaving that breaks a stated invariant;
   model-check it in /tmp if you can).
3. Distributed garbage collection.
4. Versioning and upgrade.
5. Performance (check the arithmetic and whether cited numbers support the claims).
6. Debugging and operability.
7. Has this been tried, and why did it fail? Open the sources.
8. Claims that are wrong, unsupported or mislabelled; goals quietly dropped;
   novelty claims that do not survive a search.

Rank findings Critical / Important / Minor. Each needs the place in the design,
the failure scenario, and what would fix it (or that nothing would). End with a
verdict: **revise**, **merge** or **drop**, what is worth keeping regardless, and
the one experiment to run first. About 2,500 to 3,500 words. Open sources before
citing them and list them.

Final message: under 150 words, verdict and the worst findings.
