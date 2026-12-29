# Review of Design 2: language-first

Reviewed: `round2/design-2-language-first.md`. "§" refers to that file. **[M]** marks something I measured or model-checked in `/tmp/r2` (section 9). Labels [E], [P], [S] are used as in the brief.

## Verdict: merge

Do not build this as the system's organising principle. Keep cells as an optional *integrity and fault-containment layer inside* a hardware domain owned by another design. Three reasons:

1. **The evidence for the bet is about crossings this design does not make cheap.** The measured wins come mostly from storage and driver stacks, and the design puts each driver in its own hardware vault. Its headline 14.3% compares against a baseline with no isolation between those components.
2. **The kill rules in §3.3 are wrong as printed.** Three short interleavings break I4 or the meaning of `Broken`. One breaks the central claim that `Unknown` is not needed on one machine.
3. **The compiler is not outside the trusted base in the design's normal case**, which is same class and same origin.

| # | Finding | Rank |
|---|---|---|
| 1 | Fine-grained crossings: measured cases are mostly driver, native or cross-class boundaries, which stay hardware | Critical |
| 2 | `Broken` does not mean "cannot act again"; orphaned child calls still run | Critical |
| 3 | `KILL` misses a token inside a queued message; `Holder` lacks a generation | Critical as written, fixable |
| 4 | Optimising compiler and GC are trusted for peers of the same origin | Important |
| 5 | QNX gives a process 512 GB, so at most about 127 cells of 4 GiB, not "any number" | Important |
| 6 | The read axiom's "low rate" is false once loads are unguarded | Important |
| 7 | The C runtime parses hostile heaps and is shared by all | Important |
| 8 | Secrecy classes have no representation in types, rules or interfaces | Important |
| 9 | I5 does not hold across vaults | Important |
| 10 | Vaults and transparent placement are Singularity's (2006); store-only checking is Wahbe's (1993) | Important |
| 11 | Shared-segment memory has no owner to charge | Important |
| 12 | No upgrade path for the runtime, V1 or V2 | Important |
| 13 | Benchmark omits bookkeeping the rules require | Minor |
| 14 | The store-only proof is less of a risk than advertised; its unstated obligations are the risk | Minor |

## 1. Security

### 1.1 Where are the same-class, fine-grained crossings? (Critical, §1, §2.2, §7.1, §9)

The design needs boundaries that are crossed often, **and** separate parts allowed to read each other, **and** involve neither native code nor a device. I looked for measured cases.

| Measured case | Crossing rate or gain | What this design does with it |
|---|---|---|
| Web server and TLS session keys (ERIM) | about 615,000 switches/s on a Wikipedia page mix; up to 1.34 million/s [E] | Keys go to the **keeper vault**: hardware |
| Managed runtime and native SQLite (ERIM) | "integrity only", which is exactly this design's property [E] | SQLite is native: **native vault** |
| File system and disk driver (Singularity "WebFiles") | full hardware separation costs 37.7% over no MMU, 29.6% over paging alone [E] | Driver is in its own **driver vault**: hardware |
| File system and SD driver (safeL4 against Redox) | 1.47x geometric mean [E] | Same |
| Postgres user-defined functions (Wahbe 1993) | 1.4 million calls in one query; measured overhead 5.7%, against an estimated 31.9% using pipes [E] | **Fits**, if the functions are in Core IR and of known origin |

Only the last clearly fits. The file-system-to-application half of rows 3 and 4 may also fit, but the sources do not isolate it. Code of *unknown* origin, which the owner asks about explicitly, gets a fresh vault by §7.4 step 4.

The first row shows the cost. Assume two switches per call, so about 307,000 calls/s. At the design's own guess of 1 to 5 µs per cross-vault call (§9), that is **31% to 154% of a core**. Even at the quoted 881 cycles on ERIM's 2.6 GHz machine it is about 10%. ERIM measured 2.7% total, using hardware keys. So the highest crossing rate I found is a *secrecy* boundary, and this design handles it worst.

Existing service boundaries are probably too coarse: in Google's fleet, 90% of RPC methods had a median latency of 10.7 ms or more [E]. That is latency between machines, not CPU work, so it is weak evidence.

**Fix:** run X1 *before* any other work, with two extra columns: "touches a device?" and "either side native?". Count a crossing only if it is same-class, IR-to-IR, and not a driver.

### 1.2 The compiler is trusted after all (Important, §2.3, §2.4)

§2.3 says that if the compiler is wrong, "that cell's own correctness" is lost. The next paragraph says that within one origin "the compiler is trusted" for well-formed messages. The base table then lists the optimising compiler and garbage collector as *outside*. These cannot all hold.

Scenario: a compiler or collector bug makes cell A seal a `Seg` whose tag or length is wrong. Receiver B, of the same origin, skips validation. B's compiled code trusts the type, computes a wrong index and stores through a legitimate capability. V2 is satisfied throughout. B has misused its authority on A's behalf, so I2 is formally true and practically useless.

Same origin and same class is precisely who shares a vault. **Fix:** always validate at `seal` or `recv`, and charge it to every figure in §9. The benchmark charges nothing.

### 1.3 "Low rate" is wrong (Important, §7.1)

The axiom says every cell can read its vault "at some low rate", and consequence 5 says misdirected loads "cost nothing extra". But V2 does not check loads. A type hole in V1 or a compiler bug therefore gives *architectural* reads at memory speed. The cited attack ran at 12 bits/s [E]. At that rate 1 GB takes about 21 years; an ordinary load loop takes under a second.

Under strict mutual permission this changes nothing; for anyone who judges a slow leak tolerable, it changes everything. **Fix:** state that vault-mates get full-speed reads.

### 1.4 Classes are not in the design's formal part (Important, §3.1, §4.2, §7.4)

Placement is "decided from declared classes", and data "whose class forbids the destination" is refused. Yet no type, capability, segment or rule in §3 carries a class. `call` from a high vault to a low one copies the payload with no check.

A service used by *n* classes must either run *n* instances or live alone in a vault, where all its crossings are hardware. Loggers, caches, databases and network stacks are such services. **Fix:** put a class on `Cap m` and check it at the vault boundary, or drop the claim and call placement advisory.

### 1.5 The runtime is the real boundary (Important, §2.4, §6)

The design admits that a runtime fault kills the vault. It understates the exposure:

- `seal` must walk an object graph inside a heap that the runtime must treat as hostile. This is where deployed software fault isolation breaks: a 2025 study injected faults into data read by trusted code from V8's heap sandbox and found **19 security bugs**, including use-after-free and double fetches [E]. V2 does not help; it checks cells, not the runtime.
- If a cell hands over a pointer to an *unmapped* page in its own 4 GiB region, the runtime faults while copying. Without explicit fault recovery, one buggy cell kills the vault. I4 is silent on this.
- `seal` size is unbounded, which contradicts the bounded-runtime-call assumption behind deferred kills (§3.4).

Every cell in the vault dies together, and vaults only pay off when they are large, so performance and fault containment pull in opposite directions.

**Fix:** put object traversal in untrusted cell code; let the runtime copy a flat, bounded, position-independent buffer, in chunks, with fault recovery. Fuzz that boundary with the published technique.

### 1.6 The store-only checker (Minor, but the reasoning needs repair; §2.3)

The author flags this as unproven. I think the basic proof is **[P] easy**: the LFI proof is an automated per-instruction check over the whitelist, about 20 hours on 160 cores, and removing the read conclusion weakens the theorem. Four obligations are missing, though:

- **Loads still matter for integrity.** A load can write `x30`, or change `sp` by pre- or post-indexing. LFI's stack-pointer argument relies on such loads *trapping* in unmapped guard regions [E]. A pool mapped read-only beside a cell would break the argument. So "V2 does not guard loads" is too strong: loads that write control registers must be checked, and guard regions must be unmapped, not just unwritable.
- **Atomics were commented out** of the specification used for the proof [E]. Any atomic store the whitelist allows is unproven.
- The **runtime** and its roughly 25 entry points are outside the proof.
- The **in-place pool pages** of §3.4 need stores outside the cell's region, contradicting I1 and the first bullet of V2.

The 1% figure is for LLVM-compiled C and C++ from SPEC, and LFI's authors say the mode suits "only certain use-cases" [E]. An allocation-heavy functional language may store far more, so measure it.

## 2. Failure handling

### 2.1 `Broken` hides an unknown (Critical, §3.1, §3.3, §6)

`Broken` is defined as "may have acted, **cannot act again**". This is what lets one grade cover the whole machine and keeps `Unknown` for networks. Trace [M]:

```
client: CALL s1 (slot t)
s1:     RECV t
s1:     CALL s2 (slot u, "debit account")     -- now in s2's queue
        KILL s1    -> t resolved Broken ; u marked Done ; the message stays queued
client: sees Broken, retries through a replacement for s1
s2:     RECV u -> debits.  Then the retry debits again.
```

`KILL` retires the dead cell's slots but recalls nothing. The effect happens *after* the client was told nothing more could happen. Launched kernels behave the same way until quiescence. No network is involved.

Fixing it means recursively cancelling a dead cell's descendants before resolving its callers. That wait cannot finish while a descendant is running, and it contradicts "the caller continues now". The honest alternative is weaker: "`Broken`: may have acted, and work it started may still act". Then the client's handler is the same as for `Unknown`, and the claim that local and remote failure differ usefully shrinks to `NotStarted`.

Vault death adds another case (§4.2). `ESRCH` maps to `Broken`, but the dead server may already have forwarded the token to a live cell in a third vault. That cell acts later and gets `Stale`. §3.3 has one global `Holder` map and does not say which runtime owns it once a token leaves a vault.

### 2.2 Two gaps in `KILL` (Critical as written, easy to fix; §3.3)

**A token inside a queued message is lost** [M]. `s1` holds `tok t` and passes it to `s2` in a call (`Tok` is mobile, §7.4). `s2` is killed before `RECV`. `Holder(t)` is the queue, so the first clause misses it. The second clause resolves only the message's *own* slot. The original caller waits forever, so I4 fails. The same loss follows when a result carrying a token is resolved `Stale`, and when a flow closes with tokens queued. **Fix:** discarding any value must recursively refuse the tokens in it. That is a traversal inside the runtime, so it must also be bounded.

**`Holder` is keyed by slot, not by generation** [M]:

```
CALL t,gen0 -> s1 ; RECV s1   (Holder t = s1) ; CANCEL ; slot reused:
CALL t,gen1 -> s2 (queued)    ; KILL s1  -> "Holder(t)=s1" -> client told Broken
s2 later receives gen1 and acts.
```

With `Holder` keyed by `(slot, generation)`, the same model passes all 136 states. "Fresh" slots might mean "never reused", but then generations have no purpose.

### 2.3 I5 across vaults (Important, §3.4, §4.2)

"Only the runtime writes the pool" holds within one vault. Across vaults, bulk data sits in a ring mapped read-only in the *consumer*; the producer's side can still write it. If the producer's runtime is faulty or compromised, data can change after the consumer validates it. The vault boundary is meant to contain exactly that. **Fix:** copy before validating, or have a third party revoke the producer's write mapping. Either cost belongs in §9.

## 3. Distributed garbage collection

- **Nobody pays for shared memory (Important, §8).** A receiver can hold a small reference that keeps a large pool segment alive after its sender dies. §7.3 says a hostile cell "can exhaust its own budget", but the pool belongs to the vault. KaffeOS met this in 2000 and charged *every* sharer the full size, precisely so that no one needs asynchronous recharging when a sharer leaves [E]. Adopt that rule or state another.
- **The collector is untrusted for isolation but trusted for release.** It reports when a segment is dead. A bug that under-reports leaks vault memory until `KILL`, and nothing identifies the culprit.
- **"Segments cannot form cycles"** is true only for data. `Seg A` places no restriction on `A`, and flows carry capabilities, so segment → capability → cell → segment is possible. This belongs with the capability cycles the design admits it cannot collect. With streams of live objects, that is a normal case.

## 4. Versioning and upgrade

- **The trusted parts have no upgrade story (Important).** A bug in V2 means every mapped code page must be rechecked, and code already running is suspect. A bug in the runtime means killing the vault. The design covers neither.
- **"Clients keep their capabilities"** assumes the port type `A ⇒ B` is unchanged. Interface change is the common hard case and is absent.
- **"Quiet point" may never come** for a service with long flows. Draining has no deadline, and killing has the problem in section 2.1.

## 5. Performance

**The 14.3% is not evidence about this bet (part of finding 1).** §2.1 says "the bet must be argued on that number". The safeL4 paper says that in the seL4 baseline "SQLite3, the file system and drivers run in the same address space, and there is no IPC overhead between them". SQLite on safeL4 runs in *hardware-isolated* user space and makes system calls. So the number compares two different systems, neither isolating components as the design assumes. The nearer comparison is 1.47x against Redox, which does put the file system and drivers in processes, though that is also confounded by different kernels. The correction helps the bet in principle but not this design, because those crossings are largely to drivers.

**The arithmetic.** `X/W` is saving relative to *work*, while the text says "time saved". As a share of total time, 20% needs `W` below about 3,500 cycles, not 4,400. The choice of `X` matters more: 881 cycles is from a Cortex-A57 with MCS. In the safeL4 paper, seL4 call plus reply is 249 + 268 = 517 cycles, against 44. With `X ≈ 473`, a 20% saving relative to work needs under about 2,400 cycles, roughly 1.7 µs on that 1.4 GHz board. For the actual host, QNX, `X` is an unmeasured guess. If it is 1 to 5 µs, the design wins more often, but only because the chosen kernel is slow. Changing hosts then beats changing models.

**The benchmark (Minor, §9).** I reproduced it: 29 ns, about 84 ns and about 3,000 ns [M]. It omits the atomic generation change that I3 requires, the `Holder` table, segment reference counts and a budget check. Adding uncontended versions of those took the 64 B round trip from **29 to 62 ns** and the 4 KiB one from 84 to 107 ns [M]. It still lacks a scheduler, validation and graph traversal. The published 20 to 100 ns range survives; 30 ns does not.

**Address space (Important, §2.2).** QNX 8.0 documents an absolute maximum of **512 GB** of user address space per AArch64 process [E]. At 4 GiB each that is at most 128 regions, and one or more go to the runtime and pool. LFI's *sparse* layout, which surrounds each region with 4 GiB unmapped on both sides, gives about 64. LFI's 65,000 sandboxes assume 48 bits. "Any number of cells" is false on the reference platform, and §14's "unverified" item on this was a documentation lookup away. Smaller regions need extra masking and a different proof.

## 6. Debugging and operability

- **Replay is oversold (§8).** "All outside input comes through the runtime" fails in the cases one most wants to debug. Unguarded loads let a miscompiled cell read anything in the vault, so its behaviour depends on unlogged memory. Replaying IR in the interpreter also cannot reproduce a compiler bug, only reveal a divergence. For correct code, the claim is good and worth keeping.
- **The host sees one process** with private stacks, so host debuggers and crash dumps need new tooling [P].
- **Budget expiry kills (§6).** The table lists "budget" as a crash. A cell doing long legitimate work is destroyed, not descheduled. If expiry only suspends, say so and give the rule. The timer signal also needs a per-carrier alternate stack, which QNX documents; the design should say so.

## 7. Has it been tried, and why did it stop?

**Singularity is this design's architecture, twenty years earlier (Important, §12).** "Deconstructing Process Isolation" describes hardware protection domains that "can contain one or more" software-isolated processes, with the mapping "determined by system policy configuration". It says channel semantics make in-domain and cross-domain communication "indistinguishable to application code (except for performance)" [E]. That is the vault, supervisor placement, and most of "moving a cell between vaults changes cost, never types". The design cites Singularity only for optional MMU domains, and credits grades and MAGπ for the placement claim. FlexOS (2022) also chooses the isolation mechanism at build time behind abstract gates [E].

**Store-and-jump-only checking is the original form of the idea.** Wahbe et al. (1993) prevent a module "from writing or jumping to an address outside its fault domain", leave loads alone, share memory read-only for that reason, use dedicated registers and include a verifier [E]. LFI is not the closest prior work for this mode; it is a recent optimisation of it.

**Safe kill with deferred termination in the runtime is KaffeOS's design (2000):** user mode can be terminated arbitrarily, kernel mode defers, and exceptions are explicitly rejected as insufficient [E]. It is missing from §12.

**Against safeL4.** The real differences are a portable IR, no trusted Rust compiler for *memory* confinement, and an explicit statement that secrecy is excluded. I checked version 2 and also found no mention of speculation. One further difference is unclaimed and genuine: safeL4 recovers a failed callee by *unwinding* its stack [E], which Theseus's experience argues against. In exchange, this design puts a trusted C runtime on top of a closed kernel; safeL4's 11,688 lines *are* the kernel.

**Why such systems stopped.** I could not establish it. Duffy's introductory Midori post says decisions about the technology "weren't entirely technology-driven", and gives no reason. The design rightly lists this as unverified, and no technical failure should be inferred. This design does repeat one known cost: C programs are not first-class.

**Spectre.** The Cloudflare facts match the paper, with one omission: after the attack, Cloudflare did *not* give up in-process isolation. It combined protection keys, rotated so that neighbouring sandboxes never share one, with V8's sandbox [E]. The authors still list residual risk. "Give up secrecy in-process" is therefore a choice forced by *this board*, not by the state of the art.

## 8. Claims and goals

| Claim | Status |
|---|---|
| "A combination: a system designed on the assumption that Spectre always wins" (§12) | One search found no system stating it this way. The *mechanisms* are Singularity's domains, Wahbe's checks and Chrome's placement rule. It is a useful design rule, not a mechanism. |
| "One failure type for all calls on a machine" | Fails; section 2.1 |
| "Optimising compiler, garbage collector: outside the trusted base" | True for memory writes; false for same-origin peers |
| Goal 1 "partly" | Generous. The trusted base is a closed kernel, about 18,000 to 26,000 estimated lines and a crypto library. |
| Goal 4 "met" | Depends on the cycle and token fixes above |
| Goals 5 and 7 | Openly downgraded in §11, not quietly dropped |

I spot-checked citations for safeL4, LFI, its verification, Remote-Timer and Singularity. The quoted figures were accurate; the fault is in what the 14.3% is taken to show. The 33% Singularity figure is also not the full microkernel configuration, which cost 37.7%.

## What to keep regardless

1. The **read axiom** (without "low rate") and its consequences: capabilities as table entries, bearer secrets in a separate keeper, placement as a secrecy decision. Any design should adopt this.
2. **Obligations held outside the failed component**, so that death needs no unwinding. Repair the rules first.
3. **Two checkers with an untrusted compiler**, described honestly as protecting memory, not peers.
4. **Exchange by copy or immutable segment**, avoiding memory lending and its cancellation problem.

## The one experiment to run first

**X1, tightened, on paper and traces, in days.** Take three programs plus a database with IR-hosted user functions (the best case for this design). Label each crossing with class on both sides, device involvement, and native code. Count only crossings that remain inside one vault under the design's *own* rules. Measure `MsgSend` on the board, and use at least 62 ns, not 30, for a cell call.

*Drop the layer entirely if* no program saves 10% of CPU time. *Merge it as an extension mechanism* if only the user-function case does, which is what I expect [S]. *Reopen the standalone design* only if two ordinary programs do.

Also model-check repaired §3.3 rules, with nested calls, forwarded tokens and slot reuse, before writing the runtime.

## 9. Tests run

Scratch files in `/tmp/r2`; they will not persist.

- `mc.py`: breadth-first search of one client slot, two servers, two calls, with `Holder` keyed as printed. Finds the reuse trace. Keyed by `(slot, generation)`: 136 states, no violation.
- `mc2.py`: one client, two servers, one nested call or forwarded token. Finds the orphan trace and the lost-token trace. It encodes my literal reading of the printed rules; the author may have intended more than was written.
- `b.c` (the design's benchmark) and `b2.c` (added compare-and-swap, `Holder` store, two reference counts, budget load): same x86-64 class of machine, GCC `-O2`, two runs each. Indicative only.

## 10. Sources

| Source | Status |
|---|---|
| https://arxiv.org/abs/2610.35999 (safeL4, v2) | opened (part: introduction, §4.2, §4.5, §5.4 to §7) |
| https://www.scs.stanford.edu/~zyedidia/docs/papers/lfi.pdf (LFI) | opened (part: pp. 1 to 5, 7, 8) |
| https://arxiv.org/abs/2508.15898 (LFI verification) | opened (full) |
| https://homes.cs.washington.edu/~tom/pubs/sfi.pdf (Wahbe et al. 1993) | opened (part) |
| https://research.cs.wisc.edu/areas/os/Seminar/papers/Deconstructing_Process_Isolation_final.pdf (Singularity) | opened (most) |
| https://users.cs.utah.edu/flux/papers/kaffeos-osdi00.pdf (KaffeOS) | opened (part) |
| https://arxiv.org/abs/1801.06822 (ERIM) | opened (part) |
| https://homes.cs.washington.edu/~arvind/papers/google-rpc.pdf (Google RPC study) | opened (part) |
| https://arxiv.org/abs/2608.17043 (Remote-Timer-as-a-Service) | opened (part: introduction, evaluation, mitigations) |
| https://arxiv.org/abs/2509.07757 (fault injection into V8's sandbox) | opened (part) |
| https://arxiv.org/abs/2112.06566 (FlexOS) | opened (part: design sections) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.user_guide/topic/limits_PlatformSpecific.html | opened (through an extracting tool) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/sigaltstack.html | opened (through an extracting tool) |
| https://joeduffyblog.com/2015/11/03/blogging-about-midori/ | opened (through an extracting tool) |

Not reopened, and relied on only through the design: Theseus, RedLeaf, Chrome and V8 material, the Cranelift advisory, MAGπ. Arm permission overlays: from the design's own note, unverified. The novelty check was one literature search plus the papers above, so "not found" is weak evidence.
