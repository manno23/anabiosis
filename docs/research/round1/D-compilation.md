# Branch D: Compilation

## 1. Summary

- **Partial evaluation (PE) during serialisation can have precise semantics, with one hard limit.** The encoder may rewrite the moving term using equations that hold in the core language. It may never perform an effect whose handler lies outside the moving term.
- The useful side condition is *handler locality*: an effect handled inside the moved term is computation, and an effect that escapes is an instruction for the receiver.
- Termination is not an obstacle if PE is an *anytime* rewrite. Any prefix of a sound rewrite sequence is a correct message. Complete specialisation is impossible, but it is not needed.
- **Verdict on the thesis: half supported.** One effect operation does give one binding-time rule at all scales. But an in-process continuation may hold bare references, while a serialised one must be closed or name capabilities. That needs a second typing mode, so it is one operation in two modes, not one construct.
- **PE inside the encoder is usually the wrong place to spend effort.** Most of the gain comes from ahead-of-time codec generation, code caching, and choosing where to cut the program. Native compilation per message needs roughly 10^3 to 10^7 records to pay back.
- MLIR and equality saturation belong in the backend, not in the wire format or the trusted core.

## 2. Key prior work

| Work | What it settles | What it leaves open here |
|---|---|---|
| [Jones, Gomard, Sestoft](https://www.cs.utexas.edu/~novak/jonesgomardsestoft.pdf) | The mix equation, the three Futamura projections, and the break-even inequality `t_mix + t_residual < t_original` | Distribution, effects at a boundary |
| [Hatcliff and Danvy](https://www.brics.dk/RS/96/34/BRICS-RS-96-34.pdf) | A specialiser over a monadic metalanguage. Its duty is to keep the order of computations and neither drop nor duplicate any (let-insertion) | Moving the residual |
| [Tan and Wei 2026](https://arxiv.org/abs/2606.30854) | Mechanised proof (Lean) that generated code is contextually equivalent to the stage-erased program, with mutable references in stage two only | First-stage store effects. The authors name an encapsulated local store as a promising direction |
| [Lee, Xie, Kiselyov, Yallop 2026](https://www.arxiv.org/pdf/2601.18793) | Effect handlers in code generation can produce code with unbound variables (scope extrusion). Dynamic checks are formalised and compared | Distribution |
| [Ângelo, Igarashi, Vasconcelos 2024](https://arxiv.org/abs/2404.05475) | Linear contextual code values `[Γ ⊢ T]` sent over session-typed channels; servers prepare and ship code on demand | The session-typed part is only sketched; no failure, no cost |
| [MetaKlaim](https://www.cambridge.org/core/journals/mathematical-structures-in-computer-science/article/metaklaim-a-type-safe-multistage-language-for-global-computing/5E7A81596C048AAD60B2426AD23E0501) | Staging combined with code mobility and dynamic type checks at administrative boundaries | Specialisation by the encoder itself |
| [Staged programming with process separation](https://pl.cs.jhu.edu/projects/nest/papers/type-specialized-staged-programming-with-process-separation.pdf) | Stages run in separate processes. Lifting serialises the reachable sub-store; type safety is stated | Shared identity after the copy |
| [Specialised Sun RPC (Tempo)](https://www.eecg.utoronto.ca/~ashvin/publications/icdcs1998.pdf) | PE of a real marshaller: up to 3.75x on marshalling, but only 1.55x on round trip. Full unrolling grew code from 20 KB to 111 KB | Specialises the *codec*, not the moving value |
| [Remote Evaluation](https://dspace.mit.edu/handle/1721.1/149622) (1986) | Sending a program in place of a fixed request | |
| [Remote Batch Invocation](https://people.cs.vt.edu/~tilevich/papers/batches.pdf) | A compiler splits a block into one remote batch plus local code | It openly *reorders* effects, and warns only sometimes |
| [Cap'n Web `map()`](https://blog.cloudflare.com/capnweb-javascript-rpc-library/) | Runs a callback once on a placeholder, records its calls, replays them remotely | Straight-line recordings only |
| [Function-passing with spores](https://www.arxiv.org/pdf/1602.03598) | Explicit capture lists; lazy operation chains sent as one unit | Formal treatment of the model is future work |
| [Data, query and hybrid shipping](https://db.in.tum.de/research/publications/conferences/sigmod96.pdf) | Neither pure policy wins; hybrid at least matches the better one | User-defined code |
| [Kayak](https://par.nsf.gov/servlets/purl/10286550) and [FlexPushdownDB](https://par.nsf.gov/servlets/purl/10587521) | Choosing the shipped fraction online. Kayak gains [32.5 to 63.4%](https://www.usenix.org/node/265034) on compute-heavy work | Specialisation |
| [Three-Chains](https://arxiv.org/abs/2208.01154) | LLVM bitcode sent to CPUs and DPUs, with a code cache. Closest shipped mechanism | Security is explicitly out of scope |
| [weval](https://arxiv.org/pdf/2411.10559) | First Futamura projection for real interpreters: 2.17x (SpiderMonkey), 1.84x (Lua) | About 350 CPU-seconds for the SpiderMonkey module |
| [Truffle PE](https://static.aminer.org/pdf/20170130/pdfs/pldi/uliued0albjjzyskqcv7phz5qtoe2abg.pdf) | Explicit PE boundaries, and guards that fall back when speculation fails | Warm-up of 30 to 90 seconds |

## 3. Established, plausible, speculative

**Established**

- [E] Call-by-value PE without let-insertion can drop, reorder or duplicate effects, including divergence (Hatcliff and Danvy; Tan and Wei).
- [E] With automatic let-insertion, and references confined to stage two, generated code is equivalent to the unstaged program. With first-stage references this fails, for example when lifting a function whose body increments a counter (Tan and Wei, section 6.1).
- [E] Handlers used during code generation can cause scope extrusion.
- [E] Codec specialisation gives much less end-to-end than in isolation (Tempo: 3.75x against 1.55x).
- [E] JIT time dwarfs small messages. Three-Chains measured 0.83 to 6.59 ms to JIT one tiny kernel, against about 1.5 to 2.7 µs for a cached call.
- [E] Serialisation and deserialisation take [2.2% + 1.25% of fleet cycles](https://sagark.org/assets/pubs/protoacc-micro2021-preprint.pdf) at Google. Codec work alone therefore has a low ceiling in that fleet.

**Plausible**

- [P] Handler locality extends the "effects only in stage two" rule safely (section 4.3). I tested this on a toy and have no proof.
- [P] Fuel must be counted in abstract steps, never in time, or content hashes and reproducible builds break.
- [P] Specialising on high-entropy values defeats a content-addressed code cache.

**Speculative**

- [S] Sending an e-graph (many equivalent programs at once) so that the receiver extracts the version best for its hardware.
- [S] Specialising across an accelerator boundary with the same rules.

## 4. Proposed architecture

### 4.1 Where work can happen

```
 build time             sender: encode                  receiver: decode
+----------------+   +--------------------+  bytes   +---------------------+
| stage codecs   |   | 1 close + manifest |--------->| 4 check, bind caps  |
| choose cuts    |-->| 2 rewrite, fuel b  |          | 5 optional rewrite  |
| compile generic|   | 3 freeze bytes, id |<-retry---| 6 interpret or JIT  |
+----------------+   +--------------------+ (same    | 7 run; escaping     |
                                            bytes)   |   effects fire HERE |
                                                     +---------------------+
```

Steps 2 and 5 are the same rewrite relation with different static knowledge. The sender knows captured values; the receiver knows its hardware and its local data.

### 4.2 Core terms and the closed-code type

```
V ::= x | n | λx.M | cap(c)
M ::= return V | V W | let x = M in N | if V M N
    | op V | handle M with H
Mobile type:  □[Δ; ε] A
```

`□[Δ; ε] A` means: code with no free variables except the capability names in manifest `Δ`, whose *escaping* effects are at most `ε`, returning `A`. This follows the modal reading of `box` as [closed code for a later stage](https://www.cs.cmu.edu/%7Efp/papers/CMU-CS-99-153.pdf).

Typing rule for sending:

```
 Δ ⊢ M : A ! ε      every type in Δ is Lift or Cap      Δ affine where marked
 ----------------------------------------------------------------------------
                     · ⊢ mobile M : □[Δ; ε] A
```

- `Lift` types have a syntactic representation (numbers, immutable data, closed code).
- `Cap` entries become references.
- Raw mutable references are neither, so they are refused.

This separates *lifting* from *cross-stage persistence* (putting a live value directly into code). [A paper on cross-stage persistence](https://www.fos.kuis.kyoto-u.ac.jp/~igarashi/papers/pdf/csp-flops2014.pdf) notes that turning such a value into residual code needs lifting, which is not always possible. That is the exact point where in-process and cross-machine continuations part.

### 4.3 The encode-time rewrite relation

`M →e N` is the least relation, closed under all term contexts, containing:

```
(β)      (λx.M) V                      →e M[V/x]   V affine only if x used at most once per path
(let)    let x = return V in N         →e N[V/x]   same side condition
(assoc)  let y = (let x = M in N) in P →e let x = M in let y = N in P
(if)     if true M N                   →e M        (and the false case)
(δ)      f(V)                          →e W        f total and defined by the abstract machine
(ret)    handle (return V) with H      →e H.return V
(op)     handle E[op V] with H         →e H.op V (λy. handle E[y] with H)
                                                   H handles op; E does not
```

There is deliberately **no rule for an `op` with no enclosing handler in `M`**. It stays in the residual. Partial primitives such as division by zero also stay, so an error occurs at the receiver, at the right moment, or never.

Rule (op) fires only when `handle E[op V] with H` is itself a subterm of `M`. The handler travels with the code, so nobody outside could observe the operation. Private state, generators and local exceptions can therefore run in transit. I/O, shared state, clocks, randomness and capability calls cannot.

**Encoding** is `encode_b(M) = freeze(N)` where `M →e* N` in at most `b` steps.

### 4.4 Properties

1. **Anytime correctness [P].** If `M →e* N`, then `N` is contextually equivalent to `M` at any receiver that implements the same abstract machine.
   *Sketch:* each rule is a standard valid equation of a call-by-value handler calculus, equivalence is a congruence, and it is transitive. Stopping early is therefore always safe.
2. **Termination [E, by construction].** The encoder takes at most `b` steps. Given property 1, `N` diverges when run exactly when `M` would.
3. **No encoder can compute everything that is static [E].** Deciding whether static code finishes is the halting problem. Offline analyses such as [size-change](https://arxiv.org/pdf/0903.2202) prove termination for a subset of programs. Fuel covers the rest.
4. **Authority [P].** `caps(N) ⊆ caps(M)`, and encoding invokes no capability. No rule creates a `cap(c)`, so rewriting can only drop authority.
5. **Affinity [P].** A one-shot continuation or reply capability is never duplicated, because of the side condition on (β) and (let).

**Impossibility for escaping effects [E, by counterexample].** Let `M = λ(). tick()`. If the code is lost, never run, or run twice, there should be 0, 0 or 2 ticks. An encoder that performs `tick` gives 1 every time. No rule can fix this, because the encoder does not know how often the receiver will run the code.

**Conditions the proof depends on:**

- **No observing code.** If programs can compare hashes or read the bytes of code, `M` and `N` are distinguishable and property 1 fails. Code hashes must be runtime names, not values with equality. Time, memory use and message size are also outside the equivalence.
- **Same arithmetic everywhere.** (δ) must use abstract-machine arithmetic, not the host's. Floating-point contraction, NaN bits, word size and hash seeds must be fixed or left residual.
- **Dropping a capability may be an effect.** If a peer is told when a reply capability is dropped, then discarding an unused one at encode time is observable. Such capabilities must be linear, and only the receiver may drop them.
- **Freeze once.** A retry resends the *same bytes* under the same message identifier. Re-encoding could give different bytes, which defeats deduplication.

### 4.5 Reading live state is not an optimisation

Reading through a capability while encoding is observable if anyone can write in between. It must be written in the source:

- `snapshot c` performs the read *before* sending, as an ordinary effect with its own authority check. The value is then static.
- `inline c` replaces a reference by its contents. This is a **grant of information**, so it needs disclosure authority and is never automatic.
- `assume c@v in fast else slow` specialises on a version. The guard runs at the receiver. It pays only for state that the *receiver* owns; for sender-owned state the check costs the round trip it was meant to save.

### 4.6 Toy check

I wrote a small specialiser (`/tmp/dexp/pe2.py`, about 120 lines) and compared observable traces on 200,000 random terms, over 4 dynamic inputs and 2 starting worlds.

| Encoder | Terms compared | Mismatches |
|---|---|---|
| Rules above, random fuel | 177,427 | **0** |
| Control: performs escaping effects at encode time | 177,609 | 34,615 |
| Control: drops unused divisions | 177,427 | 4,854 |

- About 98,000 of the compared terms produced effects.
- The remaining 11% fell back to the unspecialised term. This happened when a dynamic `if` changed private state or fuel ran out inside a handler. It is the join problem that Tan and Wei also describe.
- Even when the first control was credited with its encode-time effects, 9,658 terms still differed, because effects were reordered.
- **Limits:** the toy has integers, state, errors and conditionals. It has no functions, multi-shot continuations or real network. It is evidence, not proof.

### 4.7 Cost model

For `n` uses of one residual at one receiver:

```
T_ship(n) = n·(t_M + λ·d_M)
T_spec(n) = C_pe + λ·B_N + C_verify + C_jit + n·(t_N + t_s + λ·d_N)

       C_pe + λ·B_N + C_verify + C_jit
n* = ------------------------------------
      (t_M − t_N − t_s) + λ·(d_M − d_N)
```

`λ` is wire time per byte, `B_N` the residual code size, `t` the receiver time per item, `t_s` the extra sender time per item, and `d` the bytes per item. If the denominator is not positive, never specialise. Each round trip removed is a separate gain of one RTT, and needs only shipped code, not PE. When one side is saturated, weight its time by its load; Kayak and FlexPushdownDB both show that this moves the optimum.

**Cache rule.** If a static value takes `k` distinct values across `n` uses, each residual gets about `n/k` uses. Specialise on a value only if `n/k > n*`. Schemas, queries and architectures qualify. User IDs and payloads do not, so send those as data next to shared generic code.

**One measurement (to see whether 1998 codec results still hold).** I encoded a six-field record into 34 bytes on one Xeon at 2.1 GHz, taking the median of 101 runs.

| Records | Schema-interpreting | Specialised | `memcpy` |
|---|---|---|---|
| 1,000 (gcc) | 11.5 ns | 1.9 ns | 0.8 ns |
| 100,000 (gcc) | 11.3 ns | 3.0 ns | 2.9 ns |
| 1,000,000 (gcc) | 11.9 ns | 4.4 ns | 3.5 ns |

Clang gave 9.0 to 10.0, 1.9 to 3.8, and 0.8 to 3.2 ns. Compiling the residual took 28 ms with gcc and 57 ms with clang, including process start and linking. The specialised encoder is about 3 to 6 times faster, and close to `memcpy` once data leaves cache.

Break-even `n*` in records, computed from the gcc 100,000-record saving (8.3 ns) and a 100-byte residual:

| Fixed cost per residual | Codec speed only | 1% filter, 1 Gb/s | 1% filter, 100 Gb/s |
|---|---|---|---|
| Interpreted at receiver (1 µs assumed) | 100 to 200 | 7 | 370 |
| JIT 0.83 ms (Three-Chains, Xeon) | 100,000 | 3,100 | 310,000 |
| JIT 6.59 ms (Three-Chains, Ookami) | 790,000 | 24,000 | 2.4 million |
| gcc process, 28 ms | 3.3 million | 100,000 | 10 million |

These combine numbers from different machines, and the filter columns ignore sender filter time, so read them as orders of magnitude. They say:

1. **Moving a filter across the wire is worth far more than speeding up the codec** on slow links.
2. Residuals should be **interpreted first** and compiled only when hot.
3. On fast links the balance moves to CPU time and round trips.

**When it beats sending data:** the residual cuts bytes or round trips, or the same residual is reused past `n*`. **When it does not:** one-off small messages, high-entropy static values, sender CPU as the bottleneck, or a result nearly as large as the input.

### 4.8 Compiler, IR and bootstrap

- **Core and backend.** Keep one small, formally defined core as the portable format. Lower it to MLIR for CPU and accelerator code. MLIR is a framework, not a semantics: [its operations carry their own meaning and passes treat unknown ones conservatively](https://arxiv.org/pdf/2002.11054v1). An MLIR module is therefore not a self-explanatory wire format [P].
- **Equality saturation** fits the pure fragment, at build time. The [`eqsat` dialect](https://arxiv.org/pdf/2505.09363) puts e-graphs inside MLIR, but the paper does not settle effects, and combining cost models is future work. Treat each residual effect as an ordered barrier [P].
- **Compiler by projection.** Write a C interpreter for the bytecode, then specialise it to programs (first projection), as weval does. This gives compiled code early, before a full native compiler exists. The specialiser then joins the trusted base unless its output is checked.
- **Bootstrap trust.** Three separate obligations:
  1. *The binary matches the source.* [Diverse double-compiling](https://arxiv.org/pdf/1004.5534) shows this, but needs a deterministic compiler and says nothing about malice in the source. Hence step-counted fuel.
  2. *There is a path from a small seed.* [Guix](https://guix.gnu.org/blog/2023/the-full-source-bootstrap-building-from-source-all-the-way-down/) starts from 357 bytes, but in that 2023 post covers only x86, still uses a 25 MiB Guile binary as driver, and leaves the kernel open. So it does not cover AArch64 or closed QNX.
  3. *A second implementation exists.* [Camlboot](https://arxiv.org/pdf/2202.09231) did this for OCaml 4.07 in about two person-months. Keep the C interpreter alive permanently as that second path.
- **Received code is never trusted because "our specialiser" produced it.** The receiver checks the residual itself. It need not check that `N` equals `M`: a hostile sender could have sent `N` anyway.

### 4.9 Novelty

The nearest works are Tan and Wei (semantics), Ângelo et al. (typed code in messages) and Three-Chains (mechanism).

- **Difference from Tan and Wei:** they confine store effects to stage two. I allow encode-time execution of *any* effect whose handler is inside the moved term. They suggest an encapsulated store as future work, so this is a generalisation of their suggestion, not a new idea from nothing.
- **Combination I did not find elsewhere:** anytime PE as the encoder, with freeze-once retries, authority monotonicity and a cache-aware break-even rule. My search was limited, so this is "not found", not "does not exist".

## 5. Strongest objection

**PE is in the wrong phase.** Everything valuable here is available without any computation in the serialiser:

- Codec speed comes from generating codecs at build time, which is routine.
- Fewer round trips come from shipping a recorded pipeline. Cap'n Web does this with a deliberately weak instruction set and no general evaluator.
- Fewer bytes come from choosing the cut point. That is a planner's decision, and databases have made it for decades.
- Fast repeated execution comes from a receiver-side JIT, which knows the hardware and the hot paths. The sender knows neither.

What remains for encode-time PE is folding captured constants into code that is sent rarely enough not to be prepared ahead, yet reused often enough to repay the work, with few enough distinct values to stay cached. That intersection may be almost empty.

Meanwhile the feature has real costs. It enlarges the attack surface. It makes message size and send latency depend on program content, which is a side channel. It also forces code identity to be unobservable, which conflicts with the content addressing the rest of the system wants. A sober engineer would ship generic code by hash plus data, and delete this layer.

I think this objection is probably right about *performance*. The semantics are still worth keeping, because they say exactly which work may move across a boundary, whoever moves it.

## 6. One cheap experiment that could kill it

**Question:** does encode-time PE add anything over good code shipping without it?

**Setup.** Two processes, first over loopback and then with 10 µs and 1 ms of added delay. One small bytecode with an interpreter and a baseline JIT. Three arms:

- **A:** send data only.
- **B:** build-time codecs, cut placement, and generic code cached by hash, with captures sent as data.
- **C:** B plus encode-time PE with fuel.

**Workloads.** (1) Filter and project with a user-supplied predicate. (2) A two-hop lookup. (3) A closure over a configuration record, called repeatedly. (4) Resuming a serialised continuation. Vary reuse (1 to 10^6), distinct captured values (1 to 10^5) and link delay.

**Steps.** Measure median and 99th-percentile latency, total CPU on both sides, bytes, and code-cache hit rate. Tune B as carefully as C.

**Killed if:** C fails to beat B by at least 15% on latency or total CPU in any workload with fewer than 10,000 reuses per residual, or its wins occur only where build-time specialisation was also possible. In that case, keep the rewrite rules as the specification for cut placement and remove PE from the serialiser. The 15% bar is my judgement of what justifies the extra trusted code.

## 7. Answers to the owner's questions

**Can PE during serialisation be given precise semantics?** Yes for closed code, by section 4.3, and it terminates by construction. No for effects that escape, for unmarked reads of live state, or for programs that can inspect code.

**When does it beat sending data?** When it removes bytes or round trips, or a residual is reused more than `n*` times. Expect tens to hundreds of uses if interpreted on small records, and thousands to millions if compiled.

**When a function moves, what moves with it?**

| Item | Treatment |
|---|---|
| Closed code, immutable data | Move, by hash where possible |
| Handlers inside the term | Move, and may be partly run away |
| Capabilities | Become remote references, listed in the manifest |
| One-shot continuation or reply handle | Move once; the sender's copy becomes invalid |
| Mutable references, raw pointers | Refuse, unless wrapped as a capability or snapshotted |
| Host-specific compiled code | Only as a cache entry; portable code is the authority |

**What happens when a one-shot continuation crosses a lossy network?** From this angle: PE must not duplicate it, retries must resend frozen bytes, and the receiver must record accepted message identifiers. Purity makes duplicate *decoding* harmless. It does not make duplicate *execution* harmless.

**How is untrusted code contained?** Type or bytecode verification of the residual, authority limited to the manifest, and hardware isolation around the interpreter and JIT. Receiver-side PE runs an attacker's program, so its fuel must be charged to the sender's budget.

**Smallest primitive set?** Compilation adds no new kernel primitive. It needs transfer of an immutable buffer, affine capability transfer, and a way to turn checked bytes into executable memory. That last one should be a capability of its own.

**Where does one abstraction become harmful?**

- Treating local capture and remote capture as the same thing. Copying silently breaks shared identity.
- Treating `inline` as an optimisation. It discloses data.
- Using one IR for semantics, wire format and accelerator scheduling. These need stability, compactness and freedom to change, in that order.

## 8. Sources

Shell downloads were blocked, so PDFs were read through an extraction tool that answers questions over the page text. "Part" means I saw targeted extracts, not the whole document. Quoted numbers come from those extracts.

| Source | Access |
|---|---|
| https://www.cs.utexas.edu/~novak/jonesgomardsestoft.pdf | opened (part: chapter 1) |
| https://www.brics.dk/RS/96/34/BRICS-RS-96-34.pdf | opened (part: sections 1 to 6, extracts) |
| https://arxiv.org/abs/2606.30854 | opened (part: abstract, sections 1, 6.1, 7) |
| https://www.arxiv.org/pdf/2601.18793 and https://www.cl.cam.ac.uk/~jdy22/papers/handling-scope-checks.pdf | opened (part: extracts of definitions and theorems) |
| https://arxiv.org/abs/2404.05475 | opened (full) |
| https://www.cambridge.org/core/journals/mathematical-structures-in-computer-science/article/metaklaim-a-type-safe-multistage-language-for-global-computing/5E7A81596C048AAD60B2426AD23E0501 | opened (part: abstract page) |
| https://pl.cs.jhu.edu/projects/nest/papers/type-specialized-staged-programming-with-process-separation.pdf | opened (part: abstract, sections 3 to 5, extracts) |
| https://www.eecg.utoronto.ca/~ashvin/publications/icdcs1998.pdf | opened (part: results and method extracts) |
| https://dspace.mit.edu/handle/1721.1/149622 | opened (part: abstract page) |
| https://people.cs.vt.edu/~tilevich/papers/batches.pdf | opened (part: extracts) |
| https://blog.cloudflare.com/capnweb-javascript-rpc-library/ | opened (part: `map()` and pass-by-reference) |
| https://www.arxiv.org/pdf/1602.03598 | opened (part: extracts) |
| https://db.in.tum.de/research/publications/conferences/sigmod96.pdf | opened (part: definitions and results) |
| https://par.nsf.gov/servlets/purl/10286550 (Kayak) | opened (part: sections 1, 2, 4) |
| https://www.usenix.org/node/265034 (Kayak) | opened (part: abstract page) |
| https://par.nsf.gov/servlets/purl/10587521 (FlexPushdownDB) | opened (part: cost model and results) |
| https://arxiv.org/abs/2208.01154 (Three-Chains) | opened (part: abstract, caching, tables I to VI) |
| https://arxiv.org/pdf/2411.10559 (weval) | opened (part: extracts) |
| https://static.aminer.org/pdf/20170130/pdfs/pldi/uliued0albjjzyskqcv7phz5qtoe2abg.pdf (Truffle) | opened (part: extracts) |
| https://arxiv.org/pdf/0903.2202 | opened (part: termination condition) |
| https://www.cs.cmu.edu/%7Efp/papers/CMU-CS-99-153.pdf | opened (part: extracts) |
| https://www.fos.kuis.kyoto-u.ac.jp/~igarashi/papers/pdf/csp-flops2014.pdf | opened (part: extracts) |
| https://sagark.org/assets/pubs/protoacc-micro2021-preprint.pdf | opened (part: fleet profile) |
| https://arxiv.org/pdf/2002.11054v1 (MLIR) | opened (part: extracts) |
| https://arxiv.org/pdf/2505.09363 (eqsat) | opened (part: extracts) |
| https://arxiv.org/pdf/1004.5534 (diverse double-compiling) | opened (part: abstract, assumptions, limits) |
| https://guix.gnu.org/blog/2023/the-full-source-bootstrap-building-from-source-all-the-way-down/ | opened (part: seed and caveats) |
| https://arxiv.org/pdf/2202.09231 (Camlboot) | opened (part: abstract, effort, result) |

**Unverified, from memory:** that the seven rewrite rules are each standard valid equations for call-by-value handler calculi; and that build-time codec generation is routine in current RPC systems.
