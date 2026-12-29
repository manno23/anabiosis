# Branch G: Wildcard

Marks: **[E]** established, **[P]** plausible, **[S]** speculative. "Measured here"
means the small scripts described in section 3.4.

## 1. Summary

- **Thesis: half survives.** One *interface* covers all three scales; one *behaviour*
  does not. After loss and a crash, the caller cannot always tell if a call took effect.
- **Best find:** state transformers that stay small when composed. Messages built from
  them can be fused in flight and run as plain data, so "computation inside
  serialisation" gets an exact meaning and an exact limit.
- CALM, DBSP and pebble games also earn a place: which replies may be duplicated,
  where state lives, and what a cache-sized unit can promise.
- **Main risk:** too few real handlers may fit. Section 6 tests that.

## 2. Key prior work

| Work | What it gives this project |
|---|---|
| [Kruskal, Rudolph, Snir 1986](https://archive.org/download/efficientsynchro00krus/efficientsynchro00krus.pdf) | A switch merges two requests by composing their functions, then splits the reply. Includes a correctness proof. |
| [SYMPLE, SOSP 2015](https://microsoft.com/en-us/research/wp-content/uploads/2016/02/143-raychev.pdf) | Partially evaluates user code on local data, ships the residual function, composes at the receiver. |
| [Hou, Arntzenius, Willsey 2025](https://arxiv.org/abs/2507.10799) | Stateful stream programs are homomorphisms into a monoid of functions `S -> S x N`; asks for a serialisable form of that monoid. |
| [Ink, OOPSLA 2025](https://arxiv.org/abs/2508.15109) | Decides whether an aggregation has a merge function, and synthesises it. |
| [Complete CALM, v7 Dec 2026](https://arxiv.org/abs/2602.09435) | A test for when an output is an irrevocable commitment. |
| [Dual-write recovery, 2026](https://arxiv.org/abs/2608.00501) | Isabelle/HOL proof that source-side state cannot decide whether to retry. |
| [Delta-CRDTs, 2014](https://arxiv.org/abs/1410.2803) | Join-based updates that tolerate loss, duplication and reordering. |
| [DBSP, 2022](https://arxiv.org/abs/2203.16684) | Stream programs built from stateless lifted functions and one delay operator. |
| [Partial-computation pebbling, 2025](https://arxiv.org/abs/2506.10854), [multiprocessor pebbling, 2024](https://arxiv.org/abs/2409.03898) | Cost model for small fast memory, with hardness results. |
| [Adaptive pushdown, 2023](https://arxiv.org/abs/2312.15405) | Measured crossover between shipping work and shipping data. |
| [Polynomial interfaces, 2026](https://arxiv.org/abs/2604.01303) | Compact notation for dependent request/reply interfaces. |

## 3. Established, plausible, speculative

### 3.1 Fusing messages

- **[E]** In the 1986 scheme, requests `<id1,X,f>` and `<id2,X,g>` meet at a
  switch. It stores `id1, id2, f` and forwards one request for "f then g". When
  reply `v` returns, it answers `v` to the first and `f(v)` to the second. The
  paper proves the result matches some run without merging.
- **[P]** That switch is a small send/receive/reply intermediary: two callers wait
  while it holds enough to resume both. This is the closest match I found between
  a hardware mechanism and the thesis.
- **[E]** The authors call a function family *tractable* when encodings have
  reasonable size, compose easily and apply easily. They leave "reasonable"
  informal.
- **[E]** Hou et al. independently ask for the same thing: a monoid `P` that is
  serialisable, has an "efficient" product and embeds the needed functions. They
  also leave "efficient" informal, and link the construction to
  defunctionalisation and partial evaluation.
- **[E]** SYMPLE restricts user code to types with compact canonical forms. It
  reports network reductions of up to several orders of magnitude and latency
  gains up to 5.9x on its chosen queries. When a summary exceeds 8 paths it
  emits the summary and starts another.
- I found no source that connects these three works to IPC, but did not search
  exhaustively.
- **[P]** So this is partial evaluation with the *receiver's state* unknown. It
  helps when the residual function is smaller than the data it absorbed.

### 3.2 Replies, duplication and failure

- **[E]** Complete CALM: a specification's runs are consistent exactly when it
  satisfies "lifted monotonicity". Otherwise some output is a commitment that
  rules out alternatives.
- **[P]** A one-shot reply that can carry different values is such a commitment.
  If one party owns the right to resume, the commitment is a local decision. If
  that right can be held in two places, it becomes a distributed agreement problem.
- **[E]** Join-based updates converge if each is delivered at least once, in any
  order, with duplicates.
- **[P]** Therefore two reply kinds are needed: `Once<R>` (one owner, one accepted
  value) and `Join<L>` (many partial replies that only grow).
- **[E]** The dual-write paper constructs two reachable crash states with equal
  durable source state but different receiver records. Any policy using only the
  source side duplicates in one or omits in the other.
- **[E]** In its model, an authoritative receiver record fixes this, provided
  in-flight and competing senders are fenced and the evidence is retained.

### 3.3 State and near memory

- **[E]** In DBSP's basic model, programs are built from pointwise lifted functions
  and the delay `z^-1`. Feedback must pass through a strict operator such as a delay.
- **[P]** So at a tick boundary, live program state is exactly the delay contents.
  Delays are natural durable points, visible in the program text.
- **[E]** This is not free: incremental joins must store data proportional to the
  relations. DBSP's theory also requires values to form a commutative group.
- **[E]** If a node's inputs can be accumulated one at a time, the pebble game's
  I/O cost can fall by up to a linear factor for some graphs. The authors tie this
  to associative and commutative operators.
- **[E]** Finding the best schedule is NP-hard to approximate within `n^(1-e)` in
  that model. For general graphs, a compiler cannot promise near-optimal data
  movement in polynomial time unless P = NP.
- **[P]** The same declared algebra therefore pays three times: fusion in transit,
  accumulation in small SRAM, and parallel reduction.

### 3.4 Small experiments run here

Scratch code in `/tmp/g-wild` (not kept in the project). Shared cloud VM, Xeon at
2.10 GHz, one thread, gcc 13.3 `-O3`. Treat timings as rough.

**Size of the composed function after n events:**

| Family | n=1 | n=16 | n=256 | Verdict |
|---|---|---|---|---|
| `x -> a*x+b` mod p | 2 | 2 | 2 | tractable |
| add, then clamp to a range | 3 | 3 | 3 | tractable |
| 16-state machine | 16 | 16 | 16 | tractable |
| `if x<c then x+a else x-b` (pieces, 4,096-value domain) | 2 | 18 | 243 | grows about linearly |
| `x -> x^2+c` (dense coefficients; formula, not run) | 3 | 65,537 | 2^256+1 | hopeless as a polynomial |

One comparison per step is enough to lose compactness. This is a real boundary.

**CPU price of fusing a state machine with the start state unknown** (random
permutation tables, so states never merge; simple scalar code):

| States | Run normally | Fuse | Serial break-even link speed |
|---|---|---|---|
| 4 | 0.64 GB/s | 0.43 GB/s | about 1.3 GB/s |
| 16 | 0.64 GB/s | 0.24 GB/s | about 0.38 GB/s |
| 64 | 0.64 GB/s | 0.06 GB/s | about 0.07 GB/s |

Break-even solves `n/B + n/K = n/F`, with `B` link, `K` normal and `F` fused speed,
ignoring the tiny summary. Above that link speed, sending raw events wins. In a
fully overlapped pipeline the test is stricter: fuse only if `F > min(B, K)`.

**Loss, duplication and reordering**, 20,000 random runs per rule, using
add-then-clamp (order matters, repeats matter, not invertible):

| Receiver rule for a fused message covering events `(a, b]` | Wrong final states |
|---|---|
| Accept only if `a` equals the last applied event; save state and position together | 0 |
| Accept any overlap that extends the position | 220 |
| Accept everything | 8,408 |
| First rule, but state and position saved separately | 952 |

This is a test, not a proof. It shows that **fusion erases the individual
identities that deduplication needs**, so the message must carry its interval.

## 4. Proposed architecture

### 4.1 One interface, three honest reply types

An interface is a set of operations `a : A`, each with reply type `B(a)`.

```
call_local  : (a : A) -> B(a)
call_ipc    : (a : A) -> B(a) + PeerDied
call_remote : (a : A) -> B(a) + Refused + Unknown(token)
```

`Unknown` means "it may have happened". It can be resolved only by asking the
receiver's acceptance record. `call_remote` may be lowered to `call_ipc` only when
a stated mechanism removes the extra case. **[P]** The split between `PeerDied` and
`Unknown` is my simplification; a dead IPC server may also have acted, so the IPC
branch should check it.

### 4.2 A tractable family

A driver or module may declare a family `T` over state `S` and output `R`:

```
encode  : T -> bytes            size(encode t) <= c, c fixed per family
compose : T x T -> T            associative, with identity
apply   : T x S -> S x R
law     : apply(compose(f,g), s) = run f at s, then g, joining outputs
flags   : commutative? idempotent? invertible?
```

If outputs must be kept per event they still grow with n; only the state part is
bounded. `c` is a contract checked at build time or enforced at run time.

### 4.3 The fused envelope

```
Env<T> = { stream, epoch, lo, hi, t : T }     // events lo+1 .. hi
```

- **Fuse:** `(lo,m,f)` and `(m,hi,g)` become `(lo,hi,compose(f,g))`. The ranges must
  touch, and stream and epoch must match.
- **Accept:** only if `epoch` is current and `lo = applied`. Then write
  `S := apply(t,S)` and `applied := hi` in one atomic durable step.
- **Otherwise:** change nothing and return `applied`. The sender re-fuses from there.
- **Relaxation:** if `T` is an idempotent, commutative join, any overlap is safe.
- **Fall back:** if the size bound `c` would be exceeded, close the envelope and
  start another. Correctness never depends on fusing.

```
 sender                 intermediary                    owner of S
 e1,e2,e3 --encode--> (0,3,f)
 e4,e5    --encode--> (3,5,g) --fuse--> (0,5,f;g) --> lo = applied?
                                                       yes: S, applied := ..., 5
 <------------------------- ack applied = 5 -------------------- (atomic)
```

An intermediary that merges *different callers* must also hold the split data, as
in the 1986 design. If it crashes, all merged callers get `Unknown`. **[P]** Limit
cross-caller merging to a reliable domain, such as an on-chip network, at first.

**Novelty.** Closest prior works are the 1986 combining scheme (no loss or crash in
the parts I read) and delta-CRDT intervals (loss-tolerant, but joins only). The
difference here is an interval rule for fused functions that are neither idempotent
nor commutative. I did not search exhaustively, so treat this as unconfirmed.

### 4.4 When to fuse, ship or send raw

Using the adaptive pushdown model, with input size `I`, output size `O`, sender
compute rate `C` and link rate `B`:

```
work at sender if   I/C  <  (I - O)/B
```

This ignores receiver compute, as that paper does. **[P]** Copy its mechanism too:
the side holding the data may refuse and return raw data when busy. That system
reports up to 1.9x over both fixed policies on TPC-H.

### 4.5 Placement of durable points and near-memory units

- A module is stateless code plus named delays. Only delays persist.
- A unit of work declares its near-memory need, `peak_bytes`, and which inputs may
  be accumulated. The runtime rejects a unit that does not fit.
- The system reports measured data movement. It makes no optimality claim.

## 5. Strongest objection

**The useful family may be nearly empty.** Real handlers branch on state, call other
services, allocate, and touch keyed maps. One threshold branch already made
summaries grow with input length. What remains is counters, sums, maxima, small state
machines and last-write-wins. Databases, stream processors and collective libraries
already handle those with hand-written combiners.

Where the family does apply, the gain may still vanish. Networks can be faster than
one core can fuse, and my own 16-state test lost above about 3 Gbit/s. General
compression needs no annotations and works on everything. The proposal would then add
a law-carrying type, an envelope protocol and a build-time checker to the *core* of a
system for a niche optimisation. It belongs in a library.

I think this objection is strong enough that fusion should **not** be a kernel
primitive. The kernel needs only opaque bytes, one-owner reply rights and an atomic
"state plus position" commit from the storage layer.

## 6. One cheap experiment that could kill it

**Question:** do enough real handlers fit, and does fusing beat plain compression?

1. Take 50 stateful *service* handlers from public repositories, such as Durable
   Object or actor code, by a sampling rule fixed before reading any code. Use Ink's
   published benchmark of 50 aggregations only as a separate control group. The
   paper reports that 45 of those 50 have a merge function, after filtering, so
   counting them would bias the result towards a pass.
2. For each, try to write a family `T` with an encoding of at most 256 bytes per key.
   Allow 30 minutes each. Test the law with random inputs.
3. For those that fit, replay 1 GB of events over links shaped to 1, 10 and 25 Gbit/s.
   Compare raw, raw with zstd level 1, and fused. Use the same cores for each.
4. Record end-to-end time, bytes moved and CPU seconds.

**The proposal is dead if either holds:**
- fewer than 15 of the 50 service handlers fit; or
- at 10 Gbit/s, fused is not at least 1.5x faster than the better raw option for at
  least half of those that fit.

The thresholds are my judgement. A merge function alone is not enough to fit: merged
state such as a map can still grow without bound, so check the size limit for the
control group too.

## 7. Answers to the owner's questions

**Smallest primitive set.** This branch adds no kernel primitive. It asks for one
storage operation, an atomic commit of state and position. **[P]**

**A one-shot continuation on a lossy network.** "Resumed once" becomes "at most one
resumption accepted by its single owner". The caller may be left with `Unknown`, and no
smarter local logging removes that. Moving the right to resume needs an epoch, so stale
holders are refused. **[E]** for the information limit in the cited model, **[P]** for
its transfer to continuations.

**What moves with a function.** Members of a declared family move as plain data. Other
code moves under whatever rules the mobile-code branch sets, or stays put behind a
remote reference. Refuse to fuse across an effect whose result is needed. **[P]**

**Semantics of partial evaluation during serialisation.** The law in 4.2 is the
semantics: decoding and applying must equal running the original events. It beats sending
data when the summary is bounded *and* section 4.4 holds. **[P]**

**Cache-sized units.** Peak use can be declared and checked. Accumulating inputs one at
a time can greatly cut traffic for some graphs. General near-optimal scheduling is out
of reach. **[E]** for the model results, **[P]** for the design.

**Containing untrusted code.** A family member is first-order data run by a fixed, total
`apply`. The receiver parses and bounds-checks it; no untrusted code runs. This is
narrower than bytecode but much easier to check. The sender can still lie about *values*,
so authority checks remain. **[P]**

**Where unification becomes harmful.**
- When a remote call has the same reply type as a local one.
- When `Once` and `Join` replies share one type. One needs an owner, the other does not.
- When fusion is automatic. It hides ordering, error attribution and per-event audit.
- When every operator must support every encoding. MorphStore notes that specialised
  operators need `n^(i+o)` variants for n formats, i inputs and o outputs. **[E]**

### Candidates examined and not adopted

| Candidate | Decision | Reason |
|---|---|---|
| Polynomial functors | **Notation only** | Fits request/reply types well. The cited semantics gives each call a reply and models no loss, crash or timeout. |
| [Polynomial trees](https://arxiv.org/abs/2602.17917) | **Weak analogy** | Interfaces that change after each exchange resemble passing capabilities. The author relates them to session types, which another branch covers. |
| [Square-root space simulation](https://arxiv.org/abs/2502.17779) | **Rejected, weak analogy** | "Recompute instead of store" sounds relevant. The result concerns Turing-machine space and offers no practical running-time gain here. |
| [Catalytic computing](https://arxiv.org/abs/2605.09648) | **Rejected, weak analogy** | Borrowing full memory and restoring it resembles lending SRAM. A crash would leave the lender's data corrupted, and concurrent access is not modelled. |
| [Computing on compressed columns](https://arxiv.org/abs/2004.09350) | **Evidence only** | Shows real gains (about 54% lower average query time, 52% less memory in its setup). Per-format operators do not generalise. |
| Lossy homomorphic compressors | **Rejected** | Results are exact only up to an error bound, which breaks the equality law. Based on one paper. |
| Homomorphic encryption | **Rejected** | Solves secrecy, which is not the question. Based on one paper. |
| Epistemic logic of coordinated attack | **Rejected as redundant** | The machine-checked recovery result gives a more direct design rule. Judged from abstracts only. |
| Reversible pebbling | **Rejected** | The work I found targets quantum circuits and cryptanalysis. Based on one paper and one abstract. |

## 8. Sources

"Part" means the retrieval tool returned selected pages, which I read.

- https://archive.org/download/efficientsynchro00krus/efficientsynchro00krus.pdf - opened (part: abstract, sections 1-2, 4-7; the memory-model section was not returned in full)
- https://microsoft.com/en-us/research/wp-content/uploads/2016/02/143-raychev.pdf - opened (part: sections 1-5; the evaluation section was not read, so its figures come from the abstract and introduction)
- https://arxiv.org/abs/2507.10799 - opened (part: sections 1-4, related work, some proofs)
- https://arxiv.org/abs/2508.15109 - opened (part: overview, calculus, algorithm, evaluation, related work)
- https://arxiv.org/abs/2602.09435 - opened (part: sections 1-2, 4.1, 6.1, theorem 2 and its proof sketch, notation table)
- https://arxiv.org/abs/2608.00501 - opened (part: abstract, theorems 1-3, 5 and 10, practical guidance, conclusion)
- https://arxiv.org/abs/1410.2803 - opened (part: most of the main text and proofs)
- https://arxiv.org/abs/2203.16684 - opened (part: sections 1-3, 5-6)
- https://arxiv.org/abs/2506.10854 - opened (part: sections 1-4, 5.2, 8)
- https://arxiv.org/abs/2409.03898 - opened (part: sections 1-4, parts of 5-6, appendix A)
- https://arxiv.org/abs/2312.15405 - opened (part: sections 1-3, 4.1, 6.2)
- https://arxiv.org/abs/2604.01303 - opened (part: most sections and appendix A)
- https://arxiv.org/abs/2602.17917 - opened (part: sections 1-4)
- https://arxiv.org/abs/2004.09350 - opened (part: sections 1-3)
- https://arxiv.org/abs/2605.09648 - opened (part: introduction, definitions, selected results)
- https://arxiv.org/abs/2502.17779 - opened (part: alphaXiv's generated summary only, not the paper text)
- https://arxiv.org/abs/2408.11971 (homomorphic lossy compressor) - opened (part: sections 1-4, conclusion)
- https://arxiv.org/abs/2507.07972 (homomorphic encryption tensors) - opened (part: sections 1-2, 5, 7-8)
- https://arxiv.org/abs/2606.17860 (epistemic coordinated attack) - search snippet only
- https://arxiv.org/abs/2510.08432 (reversible pebbling) - opened (part: section 1, parts of section 2)
- https://arxiv.org/abs/2609.15062 (reversible pebbling) - search snippet only
