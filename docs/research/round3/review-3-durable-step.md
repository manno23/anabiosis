# Review of design 3: durable-step-first

Target: `round2/design-3-durable-step.md`. "§" refers to its sections. **[E]**,
**[P]** and **[S]** are as in Round 0. "Model" means an exhaustive search over a few
dozen to a few hundred states in `/tmp/r3s/mc.py`; "measured" means `/tmp/r3s/st.c`;
"simulated" means `/tmp/r3s/chain.py`. The models encode my reading of the rules as
written. They show that the text permits a failure, not that an implementation must
have it.

## Verdict: merge

The commit law looks sound (unproved) for small, self-contained records. It is not a foundation
for the whole system:

- As written it does not cover bulk memory, and it lets one bad client stop a shared server.
- For drivers and accelerators, which are all class `v`, it guarantees almost nothing.
- Where it does guarantee something, it has been published before.

Keep it as the durability layer and device-supervision contract beneath another
design's control model. Do not keep it as "the only unit of execution".

## Findings, ranked

| # | Rank | Finding | Fixable? |
|---|---|---|---|
| F1 | Critical | Region writes are outside the commit, so a crash applies a step twice | Yes, at a cost the design omits |
| F2 | Critical | One silent or hostile client stops a shared server, and also blocks timers and cancellation | Yes, by changing the queue rule |
| F3 | Critical to the thesis | For class `v` the commit law is nearly empty, so it does not unify processes, drivers and accelerators | No |
| F4 | Important | A late reply is acknowledged as if accepted; anything owned inside it is lost | Yes |
| F5 | Important | Masking claim omits propagating faults, deterministic crashes and overruns | Partly; the claim must shrink |
| F6 | Important | Anonymous labels are serialised continuations, and they do cross interfaces | Restate; the restriction is still useful |
| F7 | Important | The upgrade escape hatch is closed in almost every case that needs it | No, for existing pinned machines |
| F8 | Important | Flushes are undercounted, and the quoted 3x speedup comes from a technique the design bans | Partly |
| F9 | Important | Accelerator code that waits internally fits neither kind of step | Not on current streaming devices |
| F10 | Important | "No `Unknown` by default" conflicts with garbage collection | No; choose one |
| F11 | Important | Repeated moves can revive an old image | Yes; Round 1 had the fix |
| F12 | Important | Register reads with side effects make ABORT unsafe in drivers | Yes |
| F13 | Important | Closest prior work (CReSt/DARQ, intermittent computing, QuickSilver) is missing | Rewrite §12 |
| F14 | Minor | Commit scope, slot count and `Once` writers are inconsistent | Yes |

## 1. Security

**F2. A client can stop the server (§3.1, §6). Critical.** A server port is one `Seq`
queue per client. Under partition, "outboxes fill to their credit limit, then writers
stop being runnable". The unit that stops is the *machine*. Model, with one credit
per client: `K serves X`; X never acknowledges; K can no longer run, and healthy
client Y is never answered.

- The attacker needs no exploit. It sends requests and withholds acknowledgements, or just loses its network.
- The stalled machine also cannot take a step to accept its own timer or cancellation `Latch`. That contradicts §6's promise of "an expiry the program asked for".
- *Fix:* bound the outputs of each (label, input queue) pair statically, reserve space *before* taking an input, and block only that input. The model then finds no violation. Unbounded fan-out still needs a policy for dropping a client, which leads to F10.

**Forged and rolled-back images (§7). Important.** The rule for forged images is good:
resume only with the sender's authority. For returning images the design asks for
*authentication*, but the attack is *rollback*. A host that legitimately ran the
machine can return a genuine older image, before a quota was spent or a queue right
used up. Authentication accepts it. *Fix:* a counter held by the owner and bound to the image (see F11).

**Class `r` assumes a clean crash (§4.1). Important.** The estimate of "well under 1 µs"
implies that the domain writes directly into the supervisor's region. A domain that
dies from a wild write may already have corrupted its own retained image. That also
breaks recovery, since both slots may be writable. *Fix:* the supervisor validates
and copies each image, or remaps the committed slot read-only. Either puts a gate back
into the cheapest durable path.

## 2. Failure handling

### F1. The region hole (§3.3, §3.4, §4.2). Critical.

`FLUSH` copies machine images. `CRASH` restores machine images. Neither rule mentions
regions. `Torn` is set only on ABORT. The shortest failure is two events:

```
vol = dur = (cursor 0)                       region = 0
step(in0): region += 1 in place, commit   -> vol cursor 1, region = 1
crash before FLUSH                        -> vol := dur, cursor 0, region = 1
in0 is redelivered (correctly, by I3)     -> region = 2
```

I1 and I4 both fail. No ABORT happened, so `on_torn` never runs. Flushing after
every step does not help, because the crash can fall between the write and the flush.
If instead regions die with the domain, a restored image points to missing memory.
The design never says which of the two applies.

The other modes have gaps too:

- *shadow* must keep the pre-image until FLUSH, not until commit.
- *fresh* must make the sealed region as durable as its class **before** the image that names it. That bulk write appears nowhere in §9.

*Fix:* for *in place*, flush a durable `Torn` mark before the first write, then flush
the commit that clears it. The model finds no violation. The cost is two flushes per
in-place step for class `s`, and a rebuild after any crash between them. The fastest
mode becomes the slowest in exactly the domains this design is about.

### F4. Late replies destroy what they carry (§3.3). Important.

§3.3 says a late item is "ignore, re-acknowledge", and an acknowledged item is
retired. Regions and queue rights may travel in messages. Model: the server commits a
reply giving away region ρ; the client's timer wins the `Once`; the reply arrives, is
ignored and re-acknowledged; the server retires it. Nobody owns ρ. The same happens to a lease, a
reserved seat or a queue right. *Fix:* separate "already accepted" from "refused, a
rival won", and return owned contents to the writer as an input. Refusal then becomes
visible to servers, which every reply path must handle. No invariant states that
owned things are conserved; one should.

### F5. The masking claim (§3.4). Important.

For small records, stop failures and FLUSH as one cut of the domain, I could not break
the claim. I also modelled two machines in one domain passing a nondeterministic
message without a release wait. That was safe with a domain-wide cut. I believe that narrow
version **[P]**. The claim as stated is too broad, for these reasons:

1. **Faults that spread before they crash.** Lowell, Chandra and Chen show that generic recovery needs two rules: commit before output ("Save-work"), and never commit on a path that leads to the crash ("Lose-work") [1]. I2 *requires* the first and so invites breaking the second. They conclude that transparency for stop failures is feasible, and that the two rules appear to conflict for over 90% of application faults. That figure combines their own fault injection with an earlier study, so its size is specific to that era.
2. **Deterministic crashes loop forever.** If input `i` kills the *domain*, not just the step, CRASH restores the image, redelivers `i` and dies again, taking every other machine with it. "Retry a limited number of times" has no counter in any rule: ABORT leaves `vol` unchanged, and `vol` is lost anyway. "A crash looks like delay" becomes infinite delay.
3. **Overrun is visible.** A time bound can expire because the host is slow. The machine then becomes `Poisoned` and its parent sees `Aborted`. No failure-free run contains that. Netherite avoids this by treating a user exception as a completed step and aborting only for infrastructure faults [2].
4. **Regions** (F1) and **owned values** (F4) are not covered.
5. **The evidence is thin.** The checker has one request, one client, no FLUSH batching, no region, no second machine and at most one move. I reran it and its numbers reproduce. It cannot see F1, F2, F4 or F11.

*Fix:* restrict the claim to fail-stop faults and image-only state, then prove it.
Netherite's definition and the Durable Functions proof (F9, not reopened here) are
the starting points. Store a persistent attempt counter outside the domain.

### F11. Moving more than once (§7). Important.

Images can be duplicated and delayed. Model: move A→B, step on B, move B→A, then move
A→B again. A late copy of the *first* image is installed at B, the owner cell changes,
and B runs with old state. I3 fails although only one host is active, so I5 holds.
Round 1's branch C had already prevented this by putting the epoch in the image,
`READY` and `LEASE`, and the hash in the source's `FROZEN` record. §7
drops them from its text. The ABI has an unexplained `epoch` field that may be meant
for this. With the move number checked, the model finds no violation.

### F12. Reads that change the device (§4.4). Important.

Driver steps read registers first and commit later. On some hardware the read *is* an
effect. Linux's e1000e handlers note that reading the interrupt cause register masks
interrupts, and a kernel discussion of the same family reports that a read clears the
register under stated conditions [3, 4]. If the step then aborts, the retry reads a
different value and the interrupt is lost. "ABORT: `vol(D)` unchanged" is true and
useless. *Fix:* perform such a read as its own native step whose result is committed
as an input before any fallible code runs, or make ABORT go to `Reset`.

### F14. Inconsistencies. Minor individually.

- §3.3 needs one atomic write for the whole domain. §4.2 defines commit as swapping *one machine's* slot. If the swap is the durable commit, the model gives: A sends 1, B consumes 1, B swaps, crash, A reruns and sends 2. B has consumed a message A never sent.
- With batching, `vol`, `dur` and `next` are three images. Two slots overwrite `dur` on the second step.
- `Once` has three writers (reply, timer, `Gone`) but `Queue` has one `writer` field.
- `Gone` carries the "last committed cursor", yet a class `r` domain sends `Gone` only when the supervisor's memory, including that cursor, is lost. The feature works only for class `v`, and only if the cursor is stored before any effect. That ordering is not stated.

## 3. Distributed garbage collection

**F10. Two promises that conflict (§6, §8). Important.** §6 says that a remote call by
default has no `Unknown`; it stays pending as long as the partition lasts. §8 uses
leases for clients that may never return. Take a class `s` client that is partitioned
longer than its lease:

- If the server keeps its cursor and unacknowledged replies, any stranger can hold durable storage for ever.
- If it frees them, the client's resend is refused as stale. The client cannot tell whether its request ran. That is `Unknown`, imposed by the server, and §6 has no row for it.
- If it frees them *without* keeping an epoch fence, the resend looks new and runs twice. Round 1's branch F already showed this in its own model.

"Cursors replace tombstones" is therefore only half true. The per-client cursor or
epoch *is* a tombstone, one per client that ever connected. *Fix:* put an explicit
retention bound in the port's type, and `Unknown` in the call's.

**Also Important.** Cross-domain cycles leak, and with class `s` they survive every
restart. Parent links across hosts need leases too: during a partition, "ending a
parent ends its children" cannot happen.

## 4. Versioning and upgrade

**F6. Labels and continuations (§1, §4.3, §4.5). Important.** Defunctionalisation turns
each function into a constructor holding its free variables, plus one `apply` function
that dispatches on it [5]. A compiler-made label is the constructor, its record is
the free variables, the caller list is the stack and the step table is `apply`. Compare Round 1's
design, `Ret(h, ℓ, s̄) · K`: code hash, resume point, live slots, rest of stack. The two are the
same data.

§4.3 admits this, but the text then claims more than it can:

- "No interface accepts, returns or stores a stack" (§1) is false. The commit log stores it. The move protocol accepts it, because §7 says a "machine at a label" moves without excluding anonymous labels.
- §4.5 says any computation can be "stored, inspected and resumed", and §8 says every suspended machine has a "readable label". §4.3 says *only named* labels may be inspected.
- Turning a helper into a child machine does not remove the caller list. The parent's `Once` is the return address and the spawn edge is the frame link. The stack is now a linked list of durable objects, each with an identity, cursors and cleanup.

What survives is real but smaller: **no other party ever holds `k`, and durable entry
points are named, typed and have an empty tail.** That is a *restriction on*
continuations, which a continuation calculus can state as a type. It does not refute
continuations as the underlying notion.

**F7. Pinned machines cannot be rescued (§8). Important.** A security fix may abort a
pinned machine to its last named label, "but only if nothing has been released since".
A machine usually sits at an anonymous label *because* it sent a request and is
waiting for the answer. So the condition fails in the normal case. The exceptions are
waits on a timer or on an unsolicited message. For a helper awaiting a week-long
approval, the choice really is vulnerable code or a stuck machine. *Fix:* forbid waits
above a declared duration at anonymous labels. That cannot help machines already
pinned, and it pushes X1's third test towards failure.

**Migration covers one field in four. Important.** `migrate_p` maps `State` only. A
machine is also `cur`, `wait` and `out`. Its outbox holds committed bytes in the old
message type, which I2 forbids changing after release. The design says it proposes no
rule for message types. For a system built on durable outboxes, that is the main
upgrade problem, not a side issue.

## 5. Performance

**F8. Flushes along a chain (§5, §9). Important.** "Three chained writes would wait
for three flushes in sequence" holds for tail-forwarding. For ordinary nested calls,
each intermediate domain commits twice: before forwarding, and again before replying.
A chain of depth *d* costs **2d − 1** flushes, so five at depth three, plus the client's
own commit before sending if it is class `s`. Simulated at 10,000 requests per
second with a 30 µs hop, no CPU cost and no variation in flush time (median, ms):

| Depth | Flushes | 0.1 ms flush, no window | 0.1 ms flush, 1 ms window | 1 ms flush, no window |
|---|---|---|---|---|
| 1 | 1 | 0.13 | 0.67 | 1.50 |
| 3 | 5 | 0.77 | 5.09 | 7.50 |
| 5 | 9 | 1.40 | 9.55 | 13.55 |

Two consequences:

- X2's class `s` test (under 5 ms at 10,000 per second, *any* window) passes easily on a 0.1 ms device and fails on a 1 ms one. It tests the disk, not the design. Fix the window and the storage in advance, and compare with a baseline that speculates.
- Later work reports the same problem: latency grows with depth, and speculation cuts it by up to ten times [6].

**The cited 3x does not apply.** Netherite's 3x on the bank workflow comes from *global*
speculation. The paper says *local* speculation gave **no** latency improvement there
[2]. §9 permits only local speculation. The design does say so, but it omits that the
permitted half had no effect in the very case quoted. Banning global speculation
between strangers is right; between domains that trust each other it discards the main remedy.

**Full-state copying is missing from the arithmetic.** The ABI writes a complete `next`
image, and §4.2 says "abort costs nothing". The benchmark used one machine with a
64-byte state. Measured here, on a shared VM, with one state word changed per step:

| State | One machine | 1,024 machines |
|---|---|---|
| 64 B | 8 ns | 3 ns |
| 4 KiB | 31 ns | 310 ns |
| 64 KiB | 1.5 µs | 5.6 µs |

The rule "1 µs of work keeps overhead under 1%" holds at 64 B. At 4 KiB with many
machines it is about 31 µs; at 64 KiB, over 500 µs. X2 itself plans for 64 KiB. *Fix:*
commit deltas, which reopens the undo-or-redo question of F1.

**Other numbers.**

- "Same-domain request and reply: about 20 ns (from the measurement)" was not measured. The benchmark has no queue, no outbox, no scheduler and no second machine. It is a lower bound.
- TreeSLS's 100 µs depends on non-volatile main memory [7]. The design does not say so beside its disk-flush figure.
- Class `q` has no cost estimate at all.

### F9. Accelerators inside a step (§3.2, §3.5). Important.

The table offers two readings, and each breaks a rule:

- **One dispatch is one step.** Then the step may not wait. But Tensix reader, compute and writer kernels wait on each other through circular buffers *during* a dispatch (Round 1, E). So the ordinary streaming kernel is not a legal step. Nor does it fit `traverse`, whose lanes may hold no queue.
- **One block is one step.** Then every tile's kernels need a joint quiet point per block, with double-buffered state in 1.5 MB. The design has not shown this is affordable. X3 is the right test, and has not been run.

For vendor code the bound is only a timeout, and on a `ResetOnly` device a timeout
destroys the whole fault set. §11's third test,
"opaque: true below step level", is the glossary's *failure* condition. Goal 2 should
read "mostly not met: supervised, not expressed".

### F3. The commit law is nearly empty where it is meant to unify. Critical to the thesis.

§3.5 puts both drivers and accelerators in class `v`. For class `v`: I2 does not apply
by its own wording; a crash discards everything, so I1 is unobservable after one; there is no
`dur`; and messages leave from `vol`. What remains is an event handler that runs to
completion, plus epochs, credits and a death notice. ABORT is the only other benefit,
and F1 and F12 show it does not cover regions or registers. So "what is common to a
process, driver, accelerator kernel and remote host is this commit law" (§1) holds for
durable processes. For the other two, what is shared is a **supervision contract**:
label, bound, `stop`, `fault`, epoch, `Gone`. That is worth having, but it is a different and more modest
bet. Nothing fixes this, because device state cannot join the commit.

## 6. Debugging and operability

- **"The log gives past states" (Important)** is true only for class `s` with history kept. FLUSH overwrites `dur`, and class `r` has no log. With batching, intermediate states are never written.
- **Poisoned machines (Important)** are the usual operational incident in such systems. The design has a label for them, but no way to inspect, skip or edit an input, and no account of the owned values it held.
- **Choosing a class (Important)** is left to the programmer, although the right choice depends on the *callers'* needs and may differ between them.

## 7. Has this been tried?

**F13. Important.**

| Work | What it already does | Lesson |
|---|---|---|
| **CReSt / DARQ** (2023) [8] | Fault-tolerant "steps" that receive, process and send messages as one atomic unit, offered as a *general* composable abstraction | This is §3.2, by name. Not cited. It pairs steps with speculation because waiting for persistence was too slow |
| **Intermittent computing**: Samoyed, Karma [9, 10] | Restartable atomic tasks on devices that lose power constantly, including peripherals and accelerators | Nearest precedent for "commit law meets driver". Karma shows that checkpointing the processor and not the peripheral violates both safety and liveness. Samoyed needs atomic regions that disable checkpoints, undo logs, work splitting and a software fallback |
| **QuickSilver** (IBM) [11] | An operating system on a small kernel in which *all* IPC is transactional, including servers with only volatile state; run on about 40 machines as the main environment of some researchers | A favourable report: 5% on local IPC. But the kernel tables of idle long-lived transactions overflowed and crashed a file server, the log needed collection, and complex servers stayed hard to write |
| **Netherite** [2] | Atomic, nondeterministic steps and batched partition commit | See F8 |

Durable steps succeeded in cloud workflow
engines, where a step takes milliseconds and storage dominates. In the sources I
opened, attempts to extend the idea down to peripherals each needed a *second*
mechanism for device state. I did not find evidence of why QuickSilver was not
continued, and make no claim about it.

**Novelty.** §12 is modest and claims only the combination. After the additions above,
what is left is "failure class in the domain's type" together with one supervision
contract. I ran a limited search and did not find that exact pair. **[P]**

## 8. Wrong, unsupported or mislabelled

| Claim | Problem |
|---|---|
| "Goal 7: met on paper" | Not until regions join the commit (F1) |
| "Goal 1: met on paper" | About a dozen transition rules, and §2's own sizes sum to 23,000 to 29,000 trusted lines |
| "By default a remote call has no `Unknown`" | Contradicts leases (F10) |
| "`Once` ... replaces the slot arbiter" [P] | Safe for plain data only (F4) |
| "Commit is one release-store" | One machine, volatile only (F14) |
| "Nothing is captured or passed" | The compiler captures; the log and the move protocol receive (F6) |
| X1 "I expect the first to pass" | Its fault list has no regions, batching, hostile peer, owned payload or repeated move, so it would pass for the wrong reason |
| Goal 5 "mostly dropped", goal 3 "partly" | Honest. No quiet dropping found there |
| Goal 2 "partly" | Overstated (F3, F9) |

## What is worth keeping regardless

1. Atomic commit of state, consumed inputs and unsent outputs, for image-only machines.
2. Named, typed, empty-tail durable points, with compiler-made ones barred from upgrade.
3. `inc`, `fault`, `stop` and `Gone` as one supervision contract for drivers and devices, without calling it a commit.
4. Survived-failure class in the type.
5. Resuming a foreign image only with its sender's authority.
6. Choosing when to become ignorant: a timer as an ordinary input.

## The one experiment to run first

Not X1 as written. Extend its simulator before converting any handlers. Under a week,
no hardware:

- **Add:** the three region modes; FLUSH separate from commit; two machines per domain; two clients, one of which stops acknowledging; replies carrying an owned region; three successive moves with delayed duplicates; an input that always kills the domain; lease expiry.
- **Check:** outputs match a failure-free run; every owned item has exactly one owner; healthy clients always progress.
- **Count:** flushes per request in the *repaired* rules, for the scan and for a three-deep nested write.
- **The bet fails if** the repaired rules need a second recovery mechanism for regions (undo log, or copy on write until flush) *and* in-place steps then cost at least two flushes each. My model suggests both. The step would then be one record type inside a conventional recovery system, not the system's primitive.

If it survives, run X3 next, since F3 and F9 decide whether accelerators belong at all.

## Sources

Opened in this session:

1. Lowell, Chandra, Chen, *Exploring Failure Transparency and the Limits of Generic Recovery*, OSDI 2000: https://www.usenix.org/legacy/events/osdi00/full_papers/lowell/lowell_html/index.html. Opened (part: extract through a fetch tool).
2. Netherite: https://arxiv.org/abs/2103.00033. Opened (part: pages 1-2, 5-6, 8, 10-12).
3. Linux e1000e `netdev.c`: https://android-kvm.googlesource.com/linux/+/a1df7efedab047a8ea4d5850737f03d3679726a7/drivers/net/ethernet/intel/e1000e/netdev.c. Opened (part: interrupt-handler comments, extract).
4. Kernel list thread on reading the e1000e cause register: https://lkml.rescloud.iu.edu/1801.3/03523.html. Opened (part: extract; clearing depends on a status bit, as reported there).
5. Danvy and Millikin, *Refunctionalization at Work*: https://www.brics.dk/RS/07/7/BRICS-RS-07-7.pdf. Opened (part: introduction, sections 2 to 4, conclusion).
6. *Distributed Speculative Execution for Resilient Cloud Applications*: https://arxiv.org/abs/2412.13314. Opened (part: pages 1-4, 9-10, 12-13).
7. TreeSLS project page: https://ipads.se.sjtu.edu.cn/projects/treesls.html. Opened (part: extract).
8. *DARQ Matter Binds Everything*, SIGMOD 2023: https://dspace.mit.edu/handle/1721.1/151085 and https://lsds.doc.ic.ac.uk/content/darq-matter-binds-everything-performant-and-composable-cloud-programming-resilient-steps. Opened (part: abstract only, summarised by a fetch tool; the PDF host was blocked here). Source 6 also describes its workflow engine as following CReSt. **Read the paper before settling novelty.**
9. Samoyed, PLDI 2019: https://par.nsf.gov/servlets/purl/10129925. Opened (part: pages 1-2, 7, 9, 13).
10. Karma, SenSys 2019: https://re.public.polimi.it/bitstream/11311/1125033/1/branco19intermittent.pdf. Opened (part: pages 1-5, 7).
11. Schmuck and Wyllie, *Experience with Transactions in QuickSilver*, SOSP 1991: https://www.cs.utexas.edu/~witchel/S25-380L/papers/shmuck91sosp-quicksilver.pdf. Opened (part: pages 1-2, 8, 10-14).

Used through Round 1, not reopened: branch C's frame format and move protocol; branch
E's Tensix facts; branch F's deletion-without-fence result and its source 9.

**Not verified:** any behaviour on QNX or real accelerators; whether `epoch` in the
image ABI was meant to guard moves; storage flush times other than the design's own.

**Scratch files:** `/tmp/r3s/` (`mc.py`, `st.c`, `chain.py`). They are outside the project
and may not persist.
