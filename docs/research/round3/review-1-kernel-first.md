# Review 1: Kernel-first

Reviews `round2/design-1-kernel-first.md`. "§" refers to that document. Bracketed letters refer to Sources. Items marked **model** were checked by explicit-state search. Items marked **trace** are hand traces of the written rules. Scripts: `/tmp/r3d1/nested.py`, `/tmp/r3d1/iso/iso.py`.

## Verdict: revise

The choice of hardware protection survives. The mechanism the design calls its own, lending plus quarantine, does not in its present form, and the kernel it needs is further from seL4's proofs than §2 says.

### Ranked findings

| # | Finding | Rank | Fix |
|---|---|---|---|
| 1 | Nested or concurrent lends return a Region to the wrong owner, or too early (2.1) | **Critical** | Lend tree with state per range |
| 2 | Quarantine: evidence is a relabelling, benefit is absent where allowed, prior art missed (2.2, 8.1) | **Critical** | Demote to an option; withdraw the novelty claim |
| 3 | Required kernel is SMP + MCS + SMMUv3 + new IPC, none of it verified on AArch64 (1.1) | **Critical** | State it; start static and single-core per kernel |
| 4 | A client's deadline can freeze or fault a shared server (1.2) | Important | Servers run on their own Budget; borrowed access that fails with an error |
| 5 | "Native code from anyone can then run" contradicts the threat model (1.3) | Important | Narrow the claim |
| 6 | Nobody trusted performs or certifies device reset (1.4) | Important | Name the component and count it |
| 7 | Per-job device lending is the expensive mode that operating systems avoid (5.1) | Important | Default to a permanent mapping plus copy |
| 8 | The upgrade sequence lets the old server write during migration (4.1) | Important | Revoke state before migrating |
| 9 | Resolution is "one atomic step" but does unbounded work (2.4) | Important | Split it and re-check the invariants |
| 10 | The `Ok` path can strand the caller under the written rules (2.3) | Important | Add a state and a timeout rule |
| 11 | Remote handoff of capabilities has no protocol (3.1) | Important | Specify or refuse it |
| 12 | IPC cost uses the most favourable measurement (5.2) | Important | Give the range |
| 13 | "Who is blocking me?" is not always answerable (6.1) | Minor | Narrow the claim |
| 14 | Credits for devices cannot be enforced by the kernel (8.2) | Minor | Call it a driver convention |

## 1. Security

### 1.1 The kernel is not "seL4 plus 2 to 5 kSLOC" (Critical)

§2 admits that SMMU and MCS are outside the AArch64 proofs. That is correct [A, B], but incomplete in four ways.

1. **Multicore is not mentioned.** seL4's caveats file says SMP exists "without formal verification", that SMP with MCS "should still be considered experimental", and that SMP with MCS *and* hypervisor extensions is less tested, on three boards only (`odroidc4`, `tx1`, `tx2`) [B]. The design uses calls across cores (§9.2), and needs MCS for Budget. If it runs at EL2, as the verified AArch64 configuration does, it sits on the least-tested combination before any change is made.
2. **The verified AArch64 configuration has hypervisor extensions only** [B]. In that mode seL4's SMMU support uses stage 2 translation alone, with a private VMID space indexed by context bank [C]. The design does not say which mode it uses.
3. **SMMUv3 is a new driver, not a patch.** The manual describes only version 2 [C]. The current roadmap page does not mention SMMU work and puts AArch64 MCS completion at Q3 2027 [D].
4. **"Unless the binary is checked separately" (§2) is unavailable.** The binary verification tool chain is listed for AArch32 and RISC-V, not AArch64 [A, B].

The changes also fall in the worst place. `Once`, `Lend` and quarantine alter reply objects, capability deletion, mapping and scheduling donation, which is most of what the proofs are about. LionsOS cites about $350 per line for the original seL4 proof and effort growing with the *square* of specification size [E]. Taking the linear figure alone, 2 to 5 kSLOC is roughly $0.7M to $1.75M. That is my extrapolation from a 2009 figure, not a quote.

**Consequence.** The bet in §1 is an argument from the kernel's *smallness*, not from proof.

**Fix.** Say so in §1. Consider seL4's static multi-kernel configuration, which has verification work under way [B], in place of SMP. Keep stage 2 ("no kernel change yet") as the *product* until a measurement forces a change.

### 1.2 The caller's exit is a weapon against the server (Important, trace)

I5 protects callers from servers. Nothing protects servers from callers.

```
C calls K with a 5 us deadline; RECV lends C's Budget to K
K is halfway through updating its index
TIMEOUT' fires -> RESOLVE: Budget returns to C
K now has no CPU time, holds a half-updated index, and is not at recv
C2 calls K and waits
```

The rule `RECV ... Budget lent to d` is unconditional, and I7 insists that the Budget returns "whichever rule fires". Any client can therefore stop a server that has no Budget of its own, repeatedly, at a point of its choosing.

Lent memory has the same problem. RESOLVE unmaps it while K may be executing a load from it, so K takes a page fault at an arbitrary instruction because a client's timer expired. §5.2 treats this as benign ("K's next push faults, and its runtime reports `Gone`"), but K is a C server as often as it is a language runtime. Hubris avoids exactly this: borrowed access goes through system calls, and a borrower whose lender has restarted gets an error code, not a fault [F]. §12 omits this cost.

**Fix.** Every shared server gets its own bound Budget, with the lent one used for accounting. CPU borrowers get checked-copy access by default.

### 1.3 The headline security claim is wider than the threat model (Important)

§1: containment does not depend on what the code is, so "native code from anyone can then run". §7.1: timing side channels are not defended and are "the most serious for untrusted mobile code". Both cannot stand.

**Fix.** Claim memory and authority isolation only. State a co-residency policy for mutually distrusting code, such as no shared core and partitioned cache.

### 1.4 Who resets the device? (Important)

`reset : Domain -> ()` is a kernel operation, and rule RESET moves memory from Quarantined to Owned when it "completes". For a GPU, NIC or FPGA region, reset is device-specific code that also has to know when the device is really quiet. That code has three possible homes, and the design picks none:

- in the kernel, which then grows a driver per device;
- in the Broker, whose 3 to 5 kSLOC does not include it;
- in the driver, which is **untrusted**, so a hostile driver can report completion and release memory under live DMA.

Zircon chose the third openly: the driver must quiesce DMA and then call `zx_bti_release_quarantine()` [G]. This design cannot, because its threat model includes a compromised driver.

**Fix.** Add a "reset agent" row to the trusted-base table, sized per device, or allow only devices with a generic, bus-level reset.

### 1.5 Stalled transactions (Minor)

QUIET relies on invalidate plus sync. The page the design cites also says stalled transactions are unaffected by invalidation and need separate termination commands [H]. The kernel must forbid stall mode or terminate stalls before QUIET.

## 2. Failure handling

### 2.1 Nested lending gives one page two owners (Critical, model)

The design says nested lending "was not modelled", yet §5.2 depends on it: K sub-lends to D, and D sub-lends to Q. I transcribed §3.3 with one extra level and a correct SMMU. The shortest failure is four steps:

```
1  C calls K (Once1), lends R              R: Lent(Once1)
2  K calls D (Once2), sub-lends R          R: Lent(Once2)   <- Once1 overwritten
3  K replies to Once1, or C's deadline     R: Owned(C); D's mapping removed
4  D replies to Once2, or K's deadline     R: Owned(K)      <- C's page now belongs to K
```

Step 3 removes derived *mappings*, but no rule strikes R from Once2's `lends` set or resolves Once2. Step 4 then runs "for each lent Region ... Owned(caller)", and Once2's caller is K. This breaks I4 and I6. Of 18 reachable states, 3 leave C unable ever to regain R by kernel and device steps. No crash or device misbehaviour is needed. The hostile version is K sub-lending to an accomplice D and replying at once.

The root cause is the type in §3.1. `Region.st` is a single value, `Lent(o, g)`, with no parent, and `Quarantined` records neither a generation nor whom the page returns to.

A related failure needs no nesting (**model**). A `Lend` has a *range*, but the state is on the whole Region. "Several jobs in flight" over one ring or table (§5.2) then gives:

```
job A resolves -> QUIET -> Region: Owned(caller)
job B's device write lands in the same Region
```

**Fix.** Make lends a tree. Keep state per range. A lend returns to its *parent lend*, and only if that is live. Resolving an outer Once must cancel every Once holding a derived lend. My repaired variant passes for one region and two levels (12 states, no violation, C always recovers R). It is not cheap: outer resolution now cancels inner calls recursively, so K sees calls it made fail because its own caller gave up. That needs an outcome name.

### 2.2 The quarantine result is a relabelling (Critical, model)

§3.4 compares "R1-A draining" and "Quarantine" and reports that quarantine removes the 120 stuck-caller states. Both scripts reproduce. But both rows have the same state counts (389 and 299), so I compared the graphs. Under the renaming

```
draining model  DRAIN   ->   quarantine model  (RUN, buffer not owned)
```

the state sets **and every transition** are identical: 389 states and 1,816 edges with an SMMU, 299 and 1,423 without. The caller "is not stuck" because the state in which it waits has been renamed as running. In the quarantine model the caller does nothing in that state. Its only action, `call`, is guarded by owning the buffer. The model cannot show that a caller running with a page missing is safe or useful.

The table also undermines the idea. With an SMMU, draining has **no** stuck states. The stuck case is "no SMMU, no reset", and I9 says `create(Dev(...))` **fails** if a stream cannot be confined. The remaining case, a device that fails to acknowledge a translation-cache invalidation, arises with ATS, which §4.4 refuses by default. In the permitted default configuration, quarantine saves the caller one sync: 0.88 µs uncontended in the cited thread, 24 µs in its 96-thread case [I]. That is a latency optimisation, not a resolution of R1-A's conflict.

**What would rescue it:** a device class the design admits and cannot quiesce promptly (ATS accelerators are the obvious candidate), and a model in which the caller makes further calls while a page is withheld.

### 2.3 The `Ok` path (Important, model)

§3.4's prose says that on `Ok` the kernel waits for quiescence, "only up to the call's own deadline". §3.3 has no such state. REPLY increments the generation and sets `Idle`, and both timeout rules require `Queued` or `Held`. Implement the prose on top of the rules and a sync that never completes leaves the caller blocked with no enabled rule, which breaks I5.

The outcome at that deadline is also undefined. The server succeeded, but the result is in a page the caller may not read. `Ok` misleads and `Abandoned` is false. A caller that retries on `Abandoned` repeats a completed effect.

**Fix.** Add `Resolving(r)`, a timeout from it, and an outcome such as `OkPending regions`.

### 2.4 Atomic and unbounded (Important)

"Every rule is one atomic kernel step." RESOLVE unmaps every lend and every derived lend, invalidates TLBs on every core that ran a borrower, and issues SMMU commands. Work grows with pages, depth and cores. Either the kernel is uninterruptible for that time, or the step is preemptible and I1 to I5 must be re-proved with intermediate states visible. A hostile caller chooses the size.

### 2.5 `move` has no rule (Minor)

`move : Cap Once B * Port` appears in §3.2 but not in §3.3. Does the lent memory follow the Once? If yes, the caller's data reaches a server it never named. If no, the new holder must answer without the data. A Once sitting in the queue of a port nobody serves is neither dropped nor `Held(d)`, so I3 does not fire and only the deadline saves the caller. Similarly, `rebind` (§8) and the `cancelled` Signal (§6) are used but never defined.

## 3. Distributed garbage collection

### 3.1 No handoff protocol (Important, trace)

§8 gives each proxy *pair* an export table. Three machines break it:

```
P1 holds a reference to X, homed at P2
P1 sends the reference to P3, then drops its own
P2 processes P1's drop: export count reaches zero, X is reclaimed
P3's first use arrives and is refused
```

This is the standard third-party handoff race. The design needs a rule: P1 keeps its entry until P3 confirms, or all traffic goes through P1. §5.3 depends on the missing rule when it says FractOS-style continuation passing "can be built here by moving a Once capability between proxies". By its own account the kernel's Once ends at the machine. What moves is an `(id, epoch)` pair, which is copyable, so the affine property is lost at that hop and rests on the home.

### 3.2 Session-scoped references do not fit goal 4 (Important)

"A broken link drops it all." Any partition longer than the lease destroys every live object and stream between two machines, unless each was explicitly saved. A callback held in each direction forms a cross-machine cycle, which is admitted never to be collected. The leak is bounded only by the session.

## 4. Versioning and upgrade

### 4.1 The old server is still writing (Important, trace)

```
3  K answers held calls or times out   -> Once1 = Abandoned; K is still running
4  K' runs migrate on the state Region -> K still has it mapped, read-write
   K finishes the abandoned call and writes the old layout into the new state
6  destroy K
```

`Abandoned` ends the *caller's* wait. By design it does not stop the server. Revoking K's mapping must therefore come before step 4. Device lends from the state Region must also reach QUIET first, so upgrade latency includes device drain. There is no rollback after step 4 unless the state is snapshotted.

### 4.2 The hash rule prevents interface evolution (Important)

A Port "carries the hash of its interface" and a mismatch gives `NotDelivered`. Adding one optional field breaks every existing client until all are rebuilt, and calls queued across the `rebind` in step 2 carry the old hash. The design needs a compatibility relation, or ports that serve several hashes. The cited LionsOS swap does not help: a stand-by program with the same interface was loaded into a transmit virtualiser [E]. The 17 µs says nothing about migration.

## 5. Performance

The arithmetic is right. I recomputed 9,800 cycles, 12,500 cycles, 37 µs and the 0.37 µs round trip. The problem is the choice of inputs.

### 5.1 Device lending is the slow mode (Important)

The 1.96 µs figure is for a **4 KiB** mapping, which the design does not say [I]. "One uncontended lend needs about 37 µs of device work" is therefore a statement about one small page. The contract in §4.5 lends at least `in` and `out`, so a job needs about 74 µs on the design's own rule, before its guessed 5 to 20 µs of driver cost. The worked example uses "64 KiB+" blocks. 64 KiB in 74 µs is about 0.9 GB/s: a faster device exceeds the 5% budget. Batching may improve this.

The literature has already compared the alternatives, and the design cites none of it. Markuze et al. (ASPLOS 2016) replaced per-DMA mapping with permanently mapped shadow buffers and a copy [J]:

- On 16 cores, strict zero-copy receive gave about one fifth of the copying design's throughput.
- On one core with 64 KiB buffers, the copy took 4.65 µs and the IOMMU work 4.58 µs. That is a tie.
- They still recommend mapping for huge, infrequent buffers, and name GPU work.

Those are 2016 x86 numbers. They extend the design's "default to copy" to devices, and leave `Lend` a niche: large, infrequent accelerator jobs.

### 5.2 IPC cost is the best case (Important)

| Round trip | Cycles | Work per call for 5% overhead |
|---|---|---|
| A53, safeL4's measurement, used in §9.2 [K] | 517 | 9,800 |
| A57 with MCS, listed in §9.2, unused in the derivation | 881 | 16,700 |
| Raspberry Pi 4B, HongMeng's measurement of seL4 [L] | 1,376 | 26,100 |

The design needs MCS plus additions. It should use the second or third row. safeL4's table also has a row "SMP intra-core IPC round-trip" at 6,889 cycles for seL4 [K]. It is a different benchmark, but a design that needs multicore should have mentioned it.

### 5.3 The supporting evidence is for a different design (Important)

LionsOS is quoted as showing that "isolation need not mean slow I/O". It does, with static data regions mapped once, shared rings and an explicit *copy* component. Its virtualisers are trusted [E]. It is evidence for the `Copy` and `Grant ring` rows of §4.2, and none for `Lend`.

## 6. Debugging and operability

**6.1 The blocking graph (Minor).** "Every wait is a Once with a known holder" is false within the design. Streams block on Signals, and a Signal has no holder. The most common data-plane stall ("the consumer stopped returning credits") is invisible to `Held(d)`.

**6.2 Operators get a new failure with no handle on it (Important).** Quarantined memory accumulates silently when a device misbehaves. The design gives no quota, no alarm and no way to force release. Zircon's kernel *leaks* such pages deliberately when the owner has gone, and logs the count and the responsible process [G]. Copy at least the logging.

## 7. Has this been tried?

**Fine-grained domains.** HongMeng is the closest large-scale trial, and the design does not cite it. Its authors began with *every* service in its own address space. To reach phone performance they moved the performance-critical ones into kernel space and merged the file system with the memory manager [L]. The causes were IPC *frequency*, duplicated state between servers, and capabilities slowing hot kernel objects. §13's kill condition for experiment 2 ("users would then merge domains") has thus already been met once, in production, for phones. HongMeng kept third-party drivers isolated, so the lesson is about services that share state, not about drivers.

LionsOS disputes that IPC cost matters, for static embedded systems with small components [E]. This project's goals (general programs, dynamic code, live objects) are nearer HongMeng's.

**Per-DMA protection.** Tried. Operating systems of the time defaulted to batched, weaker invalidation because the strict mode was too slow [J].

**Accelerators as peers.** §3.6 concedes that a device kernel cannot hold a Once and is opaque, so the unification fails the glossary's third test. "The same kind of object" (§1) should be withdrawn: a `Dev` domain cannot call, receive, reply, hold capabilities or be scheduled.

## 8. Wrong, unsupported or mislabelled claims

### 8.1 Novelty of quarantine (Critical)

§12 calls the separation of the caller's exit from the memory's return "the claim I would defend as new". The project brief names Zircon as a comparison system, and R1-A opened its sources. Zircon's Bus Transaction Initiator has a **quarantine**, by that name. If a pin token is closed without an unpin, the kernel unmaps the pages for the device, keeps them pinned and holds them "to protect against stray DMA", until the driver has quiesced the device and releases them [G]. Memory return is thus already separate from the exit of the process that asked for the DMA.

What differs here is the trigger (a call's resolution, not handle closure), the key (reply generation) and the release (hardware sync, not the driver's word). That is an incremental combination, not a new mechanism.

Zircon's current documentation also supports 2.2. With an SMMU enforcing translation, pages are now returned **at once**. They are held only with the stub IOMMU [G]. The nearest shipped system keeps memory back only in the configuration this design refuses to create.

The other comparisons hold up:

- **Arm FF-A:** supported. The owner may not change ownership or access until all borrowers relinquish [M].
- **Hubris:** the distinction is accurate [F, N], but the cost it reintroduces is omitted (1.2).

### 8.2 Other claims

| Claim | Problem |
|---|---|
| Goal 1 "**Met**" (§11) | Six objects plus Lend, and about a dozen operations, several without rules. "Partly". |
| `Budget = Credits(n)` for devices (§3.1) | The driver rings the doorbell through its own MMIO mapping. The kernel never sees a submission, so it cannot count one. It is a driver convention. |
| 33 vulnerabilities per driver (§7.2) | Accurately cited, but these are statically identified instances across 11 *Linux* drivers and the Linux kernel interface [O]. It does not predict the count for a small typed interface. |

**Goals.** Goal 5 is dropped openly. Goal 3 is weaker than "Partly, late" suggests: the language arrives at stage 5 as a C interpreter, with no help from the kernel.

## What to keep regardless

1. **Hardware domains for foreign code and drivers**, one per distrust boundary, with many tasks inside. Any design that runs vendor binaries needs this.
2. **`create` refuses what the device cannot protect.**
3. **Outcome types by scale**, especially `NotDelivered` against `Broken`.
4. **A per-call generation** and unique resolution. Not affected by finding 2.
5. **Copy by default; rings for streams; the end of a stream as a Once.**
6. **Stage 2**: stock seL4 with no kernel change. Make it the plan and treat kernel changes as exceptions that must be earned.

Drop from the core: `Exclusive` lending to CPU servers, mapped sub-lending, and quarantine as a headline. Reintroduce a lend tree only if the experiment below calls for it.

## The one experiment to run first

**Does per-job device lending beat a permanent mapping plus copy?** It decides whether `Lend`, quarantine and most of the 2 to 5 kSLOC need to exist. It needs no seL4 port.

- *Setup:* Linux on any Arm machine with an SMMU and a DMA-capable device.
- *Compare:* (a) strict map, DMA, unmap and sync per job; (b) DMA into permanently mapped buffers plus a copy.
- *Sweep:* 4 KiB to 4 MiB; 4 KiB and 2 MiB pages; 1 to 16 concurrent queues. Record CPU time per byte and the 99th percentile unmap time.
- *Kills `Lend`:* (b) uses no more CPU than (a) at every size up to 1 MiB with four or more queues.
- *Saves it:* (a) wins clearly from 256 KiB upwards. Then build the lend tree and model it at three levels, with several ranges, before writing kernel code.
- *Limit:* Linux's SMMU path is not seL4's. A narrow result must be repeated.

Fix the rules in 2.1 and 2.3 on paper first. That costs days.

## Sources

"Extract" means the fetch tool returned a summary with quotations. "Selected pages" means page text chosen by the retrieval tool.

- **A.** seL4 verified configurations, https://docs.sel4.systems/projects/sel4/verified-configurations.html : opened (part: extract)
- **B.** seL4 CAVEATS.md, https://raw.githubusercontent.com/seL4/seL4/master/CAVEATS.md : opened (part: proof scope, MCS, SMP and DMA sections, raw text)
- **C.** seL4 Reference Manual 17.0.0, https://sel4.systems/Info/Docs/seL4-manual-latest.pdf : opened (part: contents, section 8.3)
- **D.** seL4 roadmap, https://sel4.systems/roadmap.html : opened (part: extract)
- **E.** LionsOS, https://arxiv.org/abs/2501.06234 : opened (part: selected pages)
- **F.** Hubris reference, https://hubris.oxide.computer/reference/ : opened (part: extract; page truncated)
- **G.** Zircon: https://fuchsia.dev/docs/reference/kernel_objects/bus_transaction_initiator ; https://fuchsia.googlesource.com/fuchsia/+/master/zircon/kernel/object/pinned_memory_token_dispatcher.cc ; https://fuchsia.googlesource.com/fuchsia/+/master/zircon/kernel/object/bus_transaction_initiator_dispatcher.cc : opened (part: extracts)
- **H.** SMMUv3 commands, https://smmu-docs.pages.dev/ch04 : opened (part: extract; unofficial copy, truncated)
- **I.** SMMUv3 unmap latencies, https://lore.kernel.org/linux-iommu/B926444035E5E2439431908E3842AFD24B86DB@DGGEMI525-MBS.china.huawei.com/ : opened (part: extract)
- **J.** Markuze, Morrison, Tsafrir, ASPLOS 2016, https://www.cs.tau.ac.il/%7Emad/publications/asplos2016-iommu.pdf : opened (part: selected pages, including evaluation)
- **K.** safeL4, https://arxiv.org/abs/2610.35999 : opened (part: selected pages, including Table 6)
- **L.** HongMeng, https://www.usenix.org/system/files/osdi24-chen-haibo.pdf : opened (part: selected pages, including sections 4.2 and 4.3). The 1,376 figure is read from extracted labels of Figure 4; its order matches the text, which says HongMeng's own user-space IPC is slightly slower than seL4's.
- **M.** Arm FF-A Memory Management Protocol, https://documentation-service.arm.com/static/66aa557ebfeace716f9dd4a4 : opened (part: extract; reclaim interface section truncated)
- **N.** Gluttony, https://arxiv.org/abs/2612.15415 : opened (part: selected pages)
- **O.** SoK on driver isolation, https://arxiv.org/abs/2412.16754 : opened (part: selected pages)

**Not checked.** FractOS, SADRA, M³v, the Linux ATS patch and the Microkit board list's SMMU coverage. The Zircon search was enough to defeat the novelty claim as written, so I did not search further for a reply-keyed version. The models cover one region, two lending levels and one device. Nothing was run on hardware.
