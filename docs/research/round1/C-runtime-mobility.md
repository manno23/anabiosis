# Round 1, Branch C: runtime and mobility

Labels: **[E]** established, **[P]** plausible, **[S]** speculative. "Measured here" means a scratch test in `/tmp/cbranch/exp` on one shared x86_64 VM: indicative only.

## 1. Summary

- **Verdict: the thesis holds for handles and fails for moved continuations.** A reply handle, a one-shot effect continuation and an RPC resolver can share one resume rule while the suspended state stays where it is. IPC and RPC move only the *handle*. [P: argued here, not proved]
- Moving the *continuation* is a fourth operation. It needs a canonical frame format, a rule for each captured value, and an ownership ledger, because bytes can be copied and linearity does not survive serialisation.
- Cross-architecture resumption is **no longer a research question by itself**. Unison, Wanco, Popcorn/Unifico, MVVM and SOMA each cover much of it.
- What remains open is the combination: optimised code, one-shot handles, checked untrusted images and a lossy link. The roadmap experiment should target that.
- Recommendation: a typed ANF core with flat closures and named frames; code identified by hash; native code as a disposable cache; refusal before commitment.

## 2. Key prior work

**Abstract machines**
- The CAM's state is an environment, code and a stack of saved environments ([categorical understanding of environment machines](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/B9C0B6276C7F560A638902270459CA58/S0956796800000253a.pdf/categorical_understanding_of_environment_machines.pdf)). [E]
- ZINC adds an accumulator and separate argument and return stacks. Its bytecode was designed to be machine-independent and relocatable ([Leroy, ZINC](https://xavierleroy.org/publi/ZINC.pdf)). [E]
- ZAM2, OCaml's bytecode machine, merged the stacks and fixed at compile time which variables live on the stack or in the closure. Leroy's later talk finds eval/apply better than push/enter for optimising native compilers ([ZAM talk](https://xavierleroy.org/talks/zam-kazam05.pdf)). [E]

**Serialisable closures and continuations**
- [Termite Scheme](https://www.cs.tufts.edu/~nr/cs257/archive/marc-feeley/09-germain.pdf) migrates processes by sending continuations. Ports and devices are wrapped in processes, so they serialise as a process ID. Compiled code must be the same at both ends. Message delivery is not guaranteed. [E]
- [Unison](https://www.unison-lang.org/learn/the-big-idea/) names definitions by hash, and a receiver requests the hashes it lacks. [E]
- Unison's [JIT design](https://github.com/unisonweb/unison/blob/trunk/unison-runtime/src/Unison/Runtime/JIT/design.md) is the closest prior work to our experiment. It targets arm64 and x86-64. Continuations on the wire always use *base* (unoptimised) frames; optimised frames carry deoptimisation tables, applied only on serialisation; receivers keep base code to resume in. [E: primary documentation, read as source and not run]
- [Racket's stateless servlets](https://docs.racket-lang.org/web-server/stateless.html) convert to ANF and make each lambda serialisable data. Capture fails through untransformed code, and even a trivial edit invalidates saved continuations. [E]
- [Acute](https://www.cl.cam.ac.uk/~pes20/acute/acute2-long.pdf) ships modules below a *mark* and rebinds those above it. [HashCaml](https://www.cl.cam.ac.uk/~pes20/hashcaml/paper.pdf) checks type hashes when unmarshalling, against accident and not attack. [Cloud Haskell](https://scispace.com/pdf/towards-haskell-in-the-cloud-3x6gjylsqa.pdf) sends a static code label plus an explicit environment, and deliberately makes `MVar`, `TVar` and `ReceivePort` unserialisable. [E]

**OCaml 5**
- Continuations are one-shot; a second resume raises an exception. Effects do not cross C frames, because those frames would become part of the continuation ([Retrofitting Effect Handlers](https://arxiv.org/abs/2104.00250)). [E]
- [`Marshal`](https://github.com/ocaml/ocaml/blob/trunk/stdlib/marshal.mli) can send closures only to the identical program, checked by a code digest. The [runtime](https://github.com/ocaml/ocaml/blob/trunk/runtime/extern.c) rejects `Cont_tag` with "continuation value". **Stock OCaml 5 therefore cannot serve as the mobile runtime.** [E]

**WebAssembly**
- [Stack switching](https://github.com/WebAssembly/stack-switching/blob/main/proposals/stack-switching/Explainer.md) gives typed one-shot continuations; reuse traps. The explainer defines no serialisation. It is at [phase 3](https://github.com/WebAssembly/proposals). [E]
- In a [2026 evaluation](https://arxiv.org/abs/2612.03634), CPS slowed a computation-heavy OCaml benchmark by 42% with switching removed. Native stack switching avoids that transformation, but its stacks belong to the engine. [E]
- The [component model](https://github.com/WebAssembly/component-model/blob/main/design/mvp/Explainer.md) uses `own` and `borrow` resource handles for things too big or impossible to copy. [E]

**Cross-architecture migration**

| System | Method | Limit |
|---|---|---|
| [Popcorn](https://www.systor.org/2017/slides/Breaking_the_Boundaries.pdf) | compiler-inserted migration points; stack rewritten frame by frame | same program built for both ISAs |
| [Unifico](https://arxiv.org/abs/2512.24530) | identical stack layout on both ISAs; under 6% (high-end) and 10% (low-end) average overhead | constrains the compiler back end |
| [Wanco](https://conf.researchr.org/details/icfp-splash-2025/mplr-2025-papers/1/Bringing-Together-Cross-ISA-Checkpoint-Restoration-and-AOT-Compilation-of-WebAssembly) | AOT Wasm, stack maps, ISA-neutral state; 36% average overhead against CRIU | specific points only |
| [Chiwawa](https://arxiv.org/abs/2611.27225) | Wasm interpreter compiled to Wasm; 1,076 KB state on every host | 13.6x to 427x slower than Wasmtime on SQLite; no sockets or files |
| [MVVM](https://arxiv.org/abs/2410.15894) | AOT Wasm with checkpoint and restore branches | whole linear memory, not a function |
| [SOMA](https://arxiv.org/abs/2611.35142) | Python session capsule, journaled handoff | trusts the capsule; does not cover coordinator loss or partitions |

[E for each system's own reported result; not reproduced here.]

- [Rideau (Dec 2026)](https://arxiv.org/abs/2612.24412) argues for interrupting under one implementation and resuming under another, states that "a spent handle must remain spent", and proposes a prototype he says he has "barely started". It overlaps this project's goals directly. [E]

## 3. Established, plausible, speculative

**Established**
- Cross-ISA resumption works at chosen program points. Every fast system above restricts *where* it can happen. [E]
- One source program can compute different numbers on the two ISAs. Measured here: Clang 18 at `-O2` compiles `a*b+c` to `fmadd` for AArch64 and to `mulsd` + `addsd` for x86_64. [Arm documents this](https://learn.arm.com/learning-paths/cross-platform/floating-point-behavior/how-to-3/). SOMA saw float64 losses diverge across the ISAs, within 1.5e-14. [E]
- Out-of-range float-to-integer conversion [saturates on ARM and not on x86](https://learn.microsoft.com/en-us/cpp/build/common-visual-cpp-arm-migration-issues); NaN converts to 0 on ARM and 0x80000000 on x86. [E]
- NaN bits differ even within one machine. Measured here: Clang's constant-folded `0.0/0.0` was `7ff8…`, and the run-time result was `fff8…`. [E]
- Wasm's [deterministic profile](https://github.com/WebAssembly/spec/blob/main/document/core/appendix/profiles.rst) fixes NaNs and relaxed vector results, which is a usable precedent. [E]

**Safepoint cost, measured here** (x86_64, `-O3`, AVX2, median of 21)

| Kernel | GCC | Clang |
|---|---|---|
| Array loop, no poll | 7.8 ms | 8.6 ms |
| Poll every iteration | 35.7 ms | 34.4 ms |
| Poll every 1,024 iterations | 8.2 ms | 8.8 ms |
| `fib(35)`, no poll | 21.5 ms | 26.3 ms |
| `fib(35)`, poll at entry and unwind check | 53.8 ms | 47.0 ms |

- A per-iteration poll prevents vectorisation and costs about 4x. Strip-mining recovers nearly all of it. Clang's reports show the same vectorisation outcome when targeting AArch64. [E for this test]
- With inlining disabled, GCC's `fib` gap fell to 48.1 against 51.6 ms (about 7%). The cost there is mostly lost inlining, not the poll. [P: one compiler, one tiny function]

**Plausible**
- Canonical frames plus deoptimisation tables cost little on real code if safepoints sit at calls and strip-mined loops. [P]
- Verifying an image against typed frame descriptors takes one linear pass, because the image itself needs no control-flow fixpoint. [P]

**Speculative**
- Accelerator kernels can use the same image format *between* dispatches. Mid-kernel capture is out of scope. [S]
- Continuation images are usually small enough to fit in local SRAM. [S]

## 4. Proposed architecture

### 4.1 Three things that must have different types

```
Cont(ρ,A,B)   linear; live stack in this domain; ρ = effects it still needs
Reply(A)      linear capability; the continuation stays with the peer
Img(ρ,A,B)    inert bytes describing a continuation; freely copyable
```

```
resume : Cont(ρ,A,B) ⊸ A → B ! ρ
reply  : Reply(A)    ⊸ A → Delivered | PeerGone | InDoubt
freeze : Cont(ρ,A,B) ⊸ Frozen(cid, Img(ρ,A,B)) | Refused(path, why, Cont(ρ,A,B))
move   : Frozen      ⊸ Node → Moved | Kept(Frozen) | InDoubt(ticket)
thaw   : Img(ρ,A,B) × Env(ρ) × Lease(cid,epoch) ⊸ Cont(ρ,A,B)
```

- `Refused` returns the continuation. A failed freeze must never destroy the only copy.
- `thaw` consumes a `Lease`, not the image. One-shot use is enforced by the ledger, never by the bytes. [P]
- Sending a `Reply` moves the right to answer, not the waiting computation. Merging the two would hide the difference between a message of a few bytes and shipping a stack.

### 4.2 The abstract machine

A typed ANF lambda calculus with flat closures, eval/apply calls and explicit handlers:

```
state  ⟨ c | E | K | H ⟩      code, slots, frames, immutable heap graph
K ::= ε | Ret(h, ℓ, s̄) · K | Handle(h, ℓ, s̄) · K
closure ::= ⟨h, i, s̄⟩
```

- `h` is the hash of a mutually recursive code group, `ℓ` a resume point numbered by the normaliser, `i` a function index, and `s̄` the live slots in binder order.
- Each `(h, ℓ)` has a static descriptor `FD(h,ℓ) = (slot types, hole type, answer type, effects)`.
- ANF names every pending call, so a frame needs no machine return address. Racket and Unison both rely on ANF. [E]
- Eval/apply keeps ZAM-style partial-argument state out of most frames. [P]
- ZAM is a good *interpreter* model, but its stack layout should not be the wire format. [P]

**Invariants at every safepoint**

1. *Recoverable:* a total map `D(point, registers, native stack)` yields the canonical state.
2. *Closed:* no foreign frame, held lock, borrowed buffer or raw address is live.
3. *Bounded:* work between safepoints is bounded; vector loops are strip-mined.
4. *Neutral:* polling changes no observable result.

**Correctness condition** (the diagram must commute):

```
native x86 state ──D_x86──▶ canonical state ──encode──▶ image
                                 │                        │
                                 ▼ step*                  ▼ decode, enter
                              result     ◀──observably equal──  AArch64 run
```

**Core arithmetic:** 64-bit wrapping integers; shift counts masked; divide by zero is an effect; float-to-integer saturates with NaN to 0; NaNs canonical; no implicit fused multiply-add. Transcendental functions are code named by hash, not the platform's `libm`: SOMA hit a last-bit difference between Apple's math library and glibc.

### 4.3 What moves, what becomes a reference, what is refused

Freezing walks the live graph and applies exactly one rule to each value.

| Captured value | Rule | On the wire |
|---|---|---|
| Immutable data | **move** (copy, preserving sharing and cycles) | canonical data graph |
| Code | **move by name**; body sent only if the receiver asks | hash; verified on arrival |
| Closure | **move** if every captured slot passes | `⟨h, i, s̄⟩` |
| Frames and handlers inside the captured part | **move** | `Ret` and `Handle` frames |
| Local linear continuation | **move**, and mark the source spent | nested frames, own `cid` |
| Handlers outside the captured part | **not moved**; they are ρ | effect names and types |
| Object with identity or mutable state | **remote reference** | capability to its owner |
| File, socket, device or driver session | **remote reference** via its owning process | capability |
| Unanswered `Reply` | **move with forwarding**, or refuse if the kernel binds it to a process | capability plus epoch |
| Clock, allocator, scheduler, node-local services | **rebind** at the destination | symbolic name and interface hash |
| Cache or derived table | **drop and rebuild** | nothing, or its recipe |
| Large immutable buffer | **sender's choice**: copy, or hash with lazy fetch | bytes or hash |
| Foreign (C) frame, raw pointer, MMIO mapping, DMA-pinned memory | **refuse** | – |
| Held lock, open critical section, borrowed reference | **refuse now**; retry at the next safepoint | – |
| Capability marked non-exportable, enclave-bound secret | **refuse** | – |
| Unowned mutable cell | **refuse**; the program must copy it or give it an owner | – |

**Rules that prevent silent errors**

- Nothing changes category automatically. In particular, a mutable cell is never silently copied. Acute copies the reachable store on marshalling, so aliases diverge. [E for Acute; P that refusal is better]
- `Refused` reports the path, for example `frame 3 → closure parse → slot 1: C frame`.
- Function types carry mobility: `A →ᵐ B` is allowed only if every captured slot is mobile. Most refusals then become compile-time errors; locks and pins stay dynamic. [P]
- Remote references keep failure visible: calls through them have type `B + Lost + InDoubt`.
- **Residual dependency:** each remote reference ties the moved computation to its source. `freeze` should report the count, so that "moved" is not mistaken for "independent".

*Closest prior work:* Acute's marks (ship or rebind), Cloud Haskell's `Serializable`, Termite's process proxies. The difference is that linear handles, forwarding and residual effects are explicit rows in one typed table, and a refusal returns the live continuation. This is a recombination, not a new principle. [P]

### 4.4 Moving across a link that loses and duplicates messages

```
 source                      ledger (durable)             destination
   │ freeze; stop running       │                              │
   │── FROZEN(cid, e, hash) ───▶│                              │
   │────────────── image (any number of copies) ──────────────▶│ verify
   │                            │◀──────── READY(cid, e, dst) ─│ store
   │                            │ commit: owner = dst, e+1     │
   │                            │── LEASE(cid, e+1) ──────────▶│ thaw, run
   │◀──────── SPENT(cid) ───────│                              │
```

- **Safety:** at most one epoch holds the lease for a `cid`. Duplicate images and messages are harmless, because `(cid, epoch)` is idempotent. [P]
- **Abort:** the source may resume only if the ledger cancels before commit. A timeout alone never permits it.
- **Liveness is not guaranteed.** If the ledger is unreachable, both sides must wait. With the ledger on the source, permanent source loss strands the computation; replication reduces that risk.
- **Crash and replay:** if a leased computation restarts from an image, effects since that image may repeat. Each external effect carries `(cid, sequence number)`, and its *receiver* deduplicates. Without a cooperating receiver, exactly-once does not hold.

So one-shot is a local type property inside a process and a stable-storage protocol property across machines.

### 4.5 Receiving an image from an untrusted peer

1. Limit size, depth and node count before allocating.
2. Check every code body against its hash, then type-check it. A hash proves identity, not safety.
3. Check each frame's slots against `FD`, and check that each answer type fits the next frame's hole.
4. Check that ρ is covered by what the receiver grants. The image can name effects but not grant them.
5. Reject forged capabilities: references are swizzled through the authenticated session's table.
6. Generate native code locally. **Never accept native code or native frames.**
7. Run it in its own isolation domain with memory and time budgets.

Bytecode verification gives type and control-flow safety, but not limits on memory, running time or information flow ([Leroy's survey](https://xavierleroy.org/publi/survey-bytecode-verification.pdf)). [E] Hence types *and* a hardware domain.

**Role of Wasm:** a good code generator target and sandbox for a receiver, but not the image format. Using engine stacks makes continuations opaque; avoiding them brings back CPS or an interpreter. [P]

### 4.6 Computation during serialisation

Freezing may specialise. For a frame `⟨h, ℓ, s̄⟩` with known slots `s₁`, it may send `⟨h', ℓ', s₂⟩`, where `h' = PE(h, ℓ, s₁)`, if the specialised code is pure up to its next effect, `PE` terminates within a budget, and the two are observably equal under the core arithmetic. It pays only when

```
bytes(h') + bytes(s₂) + compile cost  <  bytes(h if missing) + bytes(s₁) + bytes(s₂) + remote work saved
```

with everything in the same unit of time. A specialised `h'` is usually unique, so it **loses content-addressed code sharing**. The default should be to send data plus a hash; specialise only when a small result replaces large slots, or when the code will run many times. [P]

### 4.7 Roadmap experiment 1, specified

**Goal:** show that suspend on x86_64 and resume on AArch64 is correct for *optimised code with one-shot handles over a faulty link*, not only for an interpreter.

**Artifacts**
- One portable C interpreter for the core, built for x86_64 Linux and AArch64 (Linux first, then the owner's QNX 8.0 system).
- A simple native path: each core function emitted as C, with a poll and cold exit blocks that write canonical frames.
- An image format: little-endian, fixed-width, explicit version, heap nodes numbered in traversal order and never by address.
- A move ledger: one append-only file with `fsync`.

**Programs**

| | Program | Exercises |
|---|---|---|
| P1 | deep non-tail recursion | many frames |
| P2 | tree fold with shared and cyclic data | graph identity |
| P3 | higher-order pipeline with partial application | closures, code hashes |
| P4 | generator and scheduler with nested handlers | delimited capture, nested `cid` |
| P5 | strip-mined numeric loop: division, NaN, conversions | arithmetic rules |
| P6 | request/reply client with one pending `Reply` | forwarding, spent handles |
| P7 | counter service using a remote reference | residual dependency |
| P8 | one program per *refuse* row | refusal |

**Procedure**
1. Run each program unsuspended and record its effect trace and result.
2. On small inputs, suspend at *every* safepoint; on large inputs, at 10,000 random ones.
3. Cover both directions, a round trip and ten successive hops, for each pairing of interpreter, native `-O0` and native `-O2`.
4. Start the destination with an empty code cache, so that all code arrives by hash.
5. Drop, duplicate, reorder and corrupt messages. Kill either side at each arrow of the 4.4 diagram.
6. Mutate images at random, at least 10 million times, under address and undefined-behaviour sanitizers.

**Pass criteria** (fixed before running)

| Check | Required |
|---|---|
| Trace and result equal the unsuspended run | 100% |
| Same program and logical step frozen on either ISA, by any engine | **byte-identical image** |
| Two active owners of one `cid` | never |
| Effects at a deduplicating receiver | each exactly once |
| P8 programs | refused with the correct path; source still runs |
| Mutated images | rejected, or well typed; no memory error |
| Slowdown from being suspendable, `-O2` | at most 10% geometric mean, 25% worst |

Also report image size by category, freeze and thaw time, and missing-code round trips.

The byte-identical test is the strongest one: it exposes leaked addresses, dead slots, layout and arithmetic differences without needing a failing program.

**Known weakness:** both machines are 64-bit and little-endian, so success says little about other architectures. Add a big-endian emulated target to test the format alone.

**Order:** interpreter to interpreter; then faults and refusal; then native code. If time is short, drop P5 vectorisation before dropping fault injection.

## 5. Strongest objection

**This is an expensive answer to a question that should rarely be asked.**

- Most distributed work can be expressed as "send a closed function and its arguments" or "send a request to where the state lives". Neither needs a captured stack. Systems with durable points can restart a small step from its logged input, with no frame format, deoptimisation tables or lease.
- The costs are permanent. The canonical frame layout becomes a compatibility promise that every later optimisation must honour. Unison keeps a second, unoptimised copy of affected code and a table for each rewritten section to meet it.
- Code hashes make upgrades worse as well as safer: a suspended continuation pins its exact old code, including its security bugs, for as long as it exists.
- A real computation holds sockets, locks and foreign frames. The refusal table may reject most interesting programs, or turn them into a web of remote references that is slower and less reliable than staying put.
- The ledger brings back the coordinator that "just move the function" was meant to avoid.

I think the first point is right for *most* moves. The default should be a moved closure at an explicit durable point, with full stack capture as the exceptional case. If P1 to P7 can be written naturally that way, deep capture should be cut.

## 6. One cheap experiment that could kill it

**Question:** can optimised code stay recoverable to canonical frames without losing the reason to compile it?

**Setup:** no new language and no network. Take eight small C kernels (recursion, tree fold, hash lookup, parser, matrix multiply, string scan, sort, closure-heavy pipeline). Write three versions of each:
- A: plain.
- B: poll at function entry and every 1,024 loop iterations, with cold blocks that write live slots to a canonical frame.
- C: as B, but the compiler may inline, with exits rebuilding *all* the inlined source frames.

**Steps**
1. Compile with GCC and Clang at `-O3` for x86_64 and AArch64.
2. Time all versions, 21 runs each, on real hardware for both.
3. Trigger the poll at every point. Compare the canonical frames between ISAs byte for byte, and re-enter on the other ISA.

**The proposal is wrong if either holds:**
- C is more than 25% slower than A in geometric mean on either ISA; or
- any trigger point yields different canonical frames on the two ISAs that cannot be explained by a stated arithmetic rule.

The first result means mobile code should stay interpreted, or suspend only at top-level durable points. The second means the canonical state is not well defined. My x86 numbers in section 3 make version B's failure on tiny recursive functions likely (1.8x to 2.5x), so version C is the real test.

## 7. Answers to the owner's questions

**When a function moves, what moves with it?** Its code by hash, captured immutable data, captured mobile closures and, for a continuation, the frames up to the handler. Stateful objects and devices become remote references. Foreign frames, raw memory, held locks, borrows and non-exportable authority are refused. Node services are rebound by name. See 4.3.

**What happens to a one-shot continuation on a lossy network?** Its bytes may arrive zero, one or many times. "One-shot" becomes "at most one accepted lease", which needs stable storage. There is an unavoidable in-doubt state, visible in the type. [P]

**Can partial evaluation during serialisation be precise, and when does it win?** Yes for the pure part up to the next effect, under fixed arithmetic and a budget. It wins when a small residual replaces large data or is reused often. It loses code sharing. See 4.6. [P]

**How is untrusted mobile code contained?** Hash for identity, type check for safety, effect row for authority, local code generation, then a hardware isolation domain with budgets. No single layer is enough. See 4.5.

**What about cache-sized units?** A canonical image holds only live slots and reachable data, so its size can be computed at freeze time and used for placement. Whether typical images fit in local SRAM is unknown; experiment 1 should report it. [S]

**Smallest set of primitives?** From this angle the kernel needs only isolated domains, message passing with a transferable reply handle, and memory grant and revoke. Freeze, thaw, code hashes and the ledger belong in user space. [P] A kernel that binds reply handles to one process forces a forwarding proxy. I did not check QNX's rule for this; the QNX branch should.

**Where is one abstraction harmful?**
- Treating a handle to a continuation as the continuation itself.
- Treating network resume as total. It has `InDoubt`; local resume does not.
- Treating a remote reference as a moved value, which hides residual dependencies.
- Treating thread stacks as mobile. A blocked kernel thread may hold foreign frames; an effect continuation in the core cannot.

**Against the Round 0 failure tests:** test 1 (behaviour the core cannot express) is triggered by moved continuations (the thesis fails) unless `Lease` and `InDoubt` are added. Test 2 (worst-case types everywhere) is avoided if `move` and remote calls are separate operations with their own result types. Test 3 (accelerators) is not settled here.

## 8. Sources

WebFetch returns a model-written extract, not the raw page; those entries are marked †. Others were read as raw text.

| Source | Status |
|---|---|
| https://xavierleroy.org/publi/ZINC.pdf † | opened (part: sections 2 to 4.2) |
| https://xavierleroy.org/talks/zam-kazam05.pdf † | opened (part: extract on machine state, calls, evolution) |
| https://www.cambridge.org/core/services/aop-cambridge-core/content/view/B9C0B6276C7F560A638902270459CA58/S0956796800000253a.pdf/categorical_understanding_of_environment_machines.pdf † | opened (part: CAM and Krivine extract); the original CAM paper was not opened |
| https://www.cs.tufts.edu/~nr/cs257/archive/marc-feeley/09-germain.pdf † | opened (part: sections 2 to 7 extract) |
| https://www.unison-lang.org/learn/the-big-idea/ † | opened (part: extract) |
| https://github.com/unisonweb/unison/blob/trunk/unison-runtime/src/Unison/Runtime/JIT/design.md | opened (part: overview, continuation, exits, re-entry, continuations across processes, stack growth, ability requests) |
| https://github.com/unisonweb/unison/blob/trunk/unison-runtime/src/Unison/Runtime/Machine.hs | opened (part: `reflectValue`, `reifyValue`) |
| https://github.com/unisonweb/unison/blob/trunk/unison-runtime/src/Unison/Runtime/ANF.hs | opened (part: `Value`, `Cont`, `BLit` types) |
| https://docs.racket-lang.org/web-server/stateless.html † | opened (part: restrictions) |
| https://www.cl.cam.ac.uk/~pes20/acute/acute2-long.pdf † | opened (part: extract, sections 1 to 9) |
| https://www.cl.cam.ac.uk/~pes20/hashcaml/paper.pdf † | opened (part: extract) |
| https://scispace.com/pdf/towards-haskell-in-the-cloud-3x6gjylsqa.pdf † | opened (part: extract) |
| https://arxiv.org/abs/2104.00250 (OCaml effect handlers) | opened (part: sections 2.1, 2.2, 3.1, fiber layout) |
| https://github.com/ocaml/ocaml/blob/trunk/stdlib/marshal.mli | opened (part: flags and `to_*` functions) |
| https://github.com/ocaml/ocaml/blob/trunk/runtime/extern.c | opened (part: closures, `Cont_tag`) |
| https://github.com/WebAssembly/stack-switching/blob/main/proposals/stack-switching/Explainer.md | opened (part: consuming continuations, one-shot; rest searched for "serial") |
| https://github.com/WebAssembly/proposals | opened (part: phase tables) |
| https://arxiv.org/abs/2612.03634 (Evaluating Stack Switching) | opened (part: abstract, sections 1 and 2, OCaml CPS baseline) |
| https://github.com/WebAssembly/component-model/blob/main/design/mvp/Explainer.md | opened (part: resource types) |
| https://github.com/WebAssembly/spec/blob/main/document/core/appendix/profiles.rst | opened (part: conventions, full and deterministic profiles) |
| https://www.systor.org/2017/slides/Breaking_the_Boundaries.pdf † | opened (part: extract) |
| https://arxiv.org/abs/2512.24530 (Unifico) | opened (part: abstract and introduction) |
| https://conf.researchr.org/details/icfp-splash-2025/mplr-2025-papers/1/Bringing-Together-Cross-ISA-Checkpoint-Restoration-and-AOT-Compilation-of-WebAssembly † | opened (part: abstract only; paper not opened) |
| https://www.llvm.org/devmtg/2025-06/slides/lightning-talk/tamura-webassembly.pdf † (Wanco) | opened (part: extract) |
| https://arxiv.org/abs/2611.27225 (Chiwawa) | opened (full) |
| https://arxiv.org/abs/2410.15894 (MVVM) | opened (part: abstract, section 7.3, 8.1, 9.3) |
| https://arxiv.org/abs/2611.35142 (SOMA) | opened (full) |
| https://arxiv.org/abs/2612.24412 (Rideau) | opened (part: abstract, sections 4.2, 5.2, 6.2, 7, 8.3) |
| https://xavierleroy.org/publi/survey-bytecode-verification.pdf † | opened (part: extract) |
| https://learn.arm.com/learning-paths/cross-platform/floating-point-behavior/how-to-3/ † | opened (part: extract) |
| https://learn.microsoft.com/en-us/cpp/build/common-visual-cpp-arm-migration-issues † | opened (part: extract) |

**Not verified:** nothing was run on AArch64 (only cross-compiled); no cited system was executed; QNX and seL4 reply-handle transfer rules were not checked.
