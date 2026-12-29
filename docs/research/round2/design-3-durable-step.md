# Design 3: durable-step-first

Labels: **[E]** established, **[P]** plausible, **[S]** speculative. "Measured here"
and "checked here" refer to small scratch scripts in `/tmp/d3step`, described where
used. Letters A to G name the Round 1 branches. Numbers in brackets refer to
section 14.

## 1. Position

1. **The bet:** the only unit of execution is a *step*. It reads a named state and some queued inputs, runs without waiting, and atomically replaces the state, consumes the inputs and records its outputs.
2. What is common to a process, driver, accelerator kernel and remote host is this **commit law**, not a continuation. What differs is **which failures a commit survives**, and that is written in the type.
3. A suspended computation is always a record at a label. No interface accepts, returns or stores a stack.
4. **Given up:** first-class continuations, suspension at arbitrary points, delimited capture across a boundary, and cheap synchronous calls between durable parties.
5. **Also given up:** the owner's thesis in its original form. Call/reply is derived from queues; it is not the foundation.

## 2. Layers

```
 L4  Source language: direct style, effects, "durable" labels
          |  compile: split at waits, close state, eliminate handlers
 L3  Step IR (portable, typed, content-addressed) + local native compilers
          |  verify, then generate code on the receiving host
 L2  Step runtime, one per domain: run loop, outbox, cursors, checkpoint
          |            |               |                  |
 L1  Services:   commit log     network link      device drivers
          |            |               |                  |
 L0  Host kernel: domains, regions, shared rings, wake-up, death notice, IOMMU
          |                                               |
     CPU cores                           GPU / FPGA / NIC / SRAM-mesh domains
```

Sizes below are **my estimates**, not measurements.

| Trusted component | Trusted for | Size |
|---|---|---|
| L0 kernel | isolation, death notice | QNX: closed, unknown. seL4: small and partly verified, but not in every configuration needed (A) |
| L0 adapter in C | mapping four objects to the kernel | 3k to 5k lines |
| L2 step runtime in C | atomic commit, release rule, queue acceptance | 4k to 6k lines |
| Commit log | durability and atomicity on storage | 3k lines, plus storage driver and firmware |
| IR checker | type and step-bound safety of mobile code | 3k to 5k lines |
| Code generator | faithful translation; trusted *per host* | 10k+ lines; replaceable by an interpreter of about 2k |
| Network link | nothing beyond confidentiality and peer identity | crypto library |
| Accelerator driver | setting the device's memory protection | device-specific; vendor firmware is trusted and unmeasurable |

- The compiler front end is not trusted for isolation. A wrong split gives a wrong program, not an escape. [P]
- L2 is trusted by the machines *inside* its domain. A malicious runtime can lie about its own commits, but it cannot forge another domain's state. [P]

**Why this position needs little from the kernel.** It never asks the kernel for a
reply object, a lent buffer tied to a call, or a cancellation race. It asks for
isolation, shared memory, a wake-up and a reliable death notice. QNX therefore
suffices as a host, and its reply-handle ambiguity (Citation check, correction 3)
does not matter because no receive ID is ever exposed. [P]

## 3. Primitives

Four objects and one law.

### 3.1 Objects

```
Domain  = { inc : N, class : Class, caps : Table, budget, fault : Set Domain,
            stop : MidStep | AtYield | ResetOnly }
Class   = v < r < s < q
          v  volatile: nothing survives the domain
          r  retained: survives domain death, held in a supervisor's memory
          s  stable: survives power loss
          q  quorum: survives loss of a host
Machine = { h : Hash, l : Label, st : State_{h,l}, cur : Queue -> N,
            wait : Set (Queue | Time), out : List (Queue, N, Msg) }
Queue   = { id, epoch, writer, reader, rule }
rule    = Seq n     in order, at most n unacknowledged
        | Once      at most one accepted item, then closed
        | Latch     sticky bits, merged by OR
Region  = { size, place, mode : Private m | Sealed hash | Torn }
```

- `inc` is an incarnation number. It rises each time a domain restarts without its volatile state.
- A server port is a family of `Seq` queues, one per client. A machine may wait on the family.
- `Region` holds bulk data. A `Private` region has one owning machine. `Sealed` regions are immutable and may be shared or named by hash.
- `fault` and `stop` come from E. They state which domains die together and whether a running step can be interrupted.

### 3.2 The step

```
step_{h,l} : State_{h,l} x Inputs  ->  Commit { l', st', consumed, outs, wait' }
                                     | Abort why
```

A step may allocate, compute, loop and call pure functions. It may not wait. It has a
declared bound (time, or IR operations). A data-parallel body is allowed inside a
step: `traverse n f` runs `n` pure instances, following B's rule that lanes hold no
queue or capability.

### 3.3 Transition rules

A domain holds two images of its machines: `vol`, the working one, and `dur`, the
last committed at its class. `N` is the multiset of messages in transit.

```
STEP     m in vol(D) waits on q ; (q,e,i,a) in N ; e = epoch(q) ; i = cur_m(q)
         step(st_m, a) = Commit{l',st',..,outs,..}
         ----------------------------------------------------------------
         vol(D) := vol(D)[ m := (l', st', cur_m[q:=i+1], outbox_m ++ outs) ]
ABORT    step fails, or exceeds its bound      vol(D) unchanged
FLUSH    dur(D) := vol(D)      one atomic write covering *all* machines of D
RELEASE  class(D) >= r ; msg in out(dur(D))    N := N + msg
         class(D) = v  ; msg in out(vol(D))    N := N + msg stamped inc(D)
RETIRE   reader's committed cursor > i         writer may drop (q,i)
DROP, DUP    messages between hosts may vanish or repeat ; within a host they do not
CRASH    class(D) >= r :  vol(D) := dur(D)
         class(D) = v  :  D := empty ; inc := inc+1 ; peers receive Gone
STALE    i < cur(q) : ignore, re-acknowledge ;  e /= epoch(q) : refuse
```

- **Time is an input.** A timer writes to a queue; there is no other way to time out.
- **`Once` settles races.** Reply, timeout and `Gone` all target one `Once` queue. The first accepted wins and the choice is part of the reader's own commit. A late reply is `STALE`. This replaces the slot arbiter of B and the cell of F. [P]
- **Messages inside one domain** need no `RELEASE` wait. All machines of a domain are in one `dur` image, so they roll back together. A multi-core domain needs a brief barrier between steps to take the cut. [P]

### 3.4 Invariants

| | Statement |
|---|---|
| **I1 Atomicity** | State, cursors and outbox change together or not at all. |
| **I2 Release** | A message from a domain of class `r` or higher leaves only after the step that produced it is in `dur`. |
| **I3 Single acceptance** | For each `(queue, epoch, index)` at most one step in any surviving history consumes it. |
| **I4 Completeness** | At a label, `st` is everything. No register, stack slot, device latch or transfer in flight is needed to continue. |
| **I5 Single owner** | At most one host runs a given machine identity at a given epoch. |
| **I6 Boundedness** | Every step ends within its bound or is aborted; on a `ResetOnly` device, the domain is reset. |
| **I7 Honest class** | A machine that relies on surviving failure `F` cannot typecheck in a domain whose class does not cover `F`. |

**Masking claim [P].** Take machines of class at least `r`, failures covered by
their classes, links that eventually deliver, reliable storage, and no direct device
input or output. Then every message sequence visible outside equals one from some
failure-free run, except that identical bytes may be repeated and time passes.

- Argument: by I1 and I2, nothing visible depends on a state that can be lost. By I3 a repeated input has no second effect. So a crash looks like delay.
- Steps may be **nondeterministic**. Results are committed, not recomputed from a log. A step rerun after a crash may choose differently, but nobody saw the first choice.
- A closely related result is proved for Durable Functions [F9], and Netherite defines nearly the same guarantee as "causally consistent commit" [1]. I have not proved it for these rules.

**Checked here.** Exhaustive search of one request, unlimited loss and duplication, at
most two crashes, and an optional move of the server between hosts:

| Variant | States | Result |
|---|---|---|
| Rules as above | 15 | no violation |
| Output released before commit | 19 | client saw a reply whose state was lost |
| State and cursor committed separately | 36 | step applied twice |
| Move with an owner cell | 99 | no violation |
| Move by copying, source not frozen | 141 | two active owners |

This is a toy with small bounds. It shows that I1, I2 and I5 are each needed; it does not show they are enough.

### 3.5 One set, three uses

| | Process | Driver | Accelerator kernel |
|---|---|---|---|
| Domain | address space, any class | address space, class `v` | device context, class `v`, `stop` as the device allows |
| Machine | application state | one per device function; labels mirror device states | one per tile group or command queue |
| Step | code between waits | response to one interrupt or request | one dispatch, or one block of a persistent kernel |
| Queue | requests, replies | interrupt is a `Latch`; doorbells are released outputs | circular buffers are `Seq`; completion is `Once` |
| Region | heap, sealed blobs | MMIO window, DMA buffers | device SRAM and DRAM |
| `traverse` | optional | no | yes, the normal body |

**Honest limit.** On AMD and NVIDIA GPUs the *inside* of a step is an opaque data-parallel function with a bound. The design explains when it starts, ends, fails and is retried. It does not explain lane-level control flow. This is the glossary's third failure condition, met only at step granularity. [P]

## 4. Interfaces

### 4.1 L0 to L2: what a host kernel must supply

```
domain_create(fault, stop, budget) -> Dom      domain_reset(Dom) -> inc'
region_create(size, place) -> Reg              region_map(Dom, Reg, rights) / unmap
wake(Dom)                                      gone(Dom) -> notification with inc
```

There is no kernel call for commit. Class `r` is a two-slot image in a region owned by
the supervisor domain; class `s` is a write to the log service.

`Gone` carries the dead domain's last committed cursor. A request with index at or
beyond it had **not been accepted** by any surviving state. This recovers the
distinction between "never received" and "may have run" that QNX's `ESRCH` loses
(B). For a class `v` domain the cursor is kept in the shared ring, so the answer is only
"not taken" or "taken, effects unknown". [P]

### 4.2 L2 to L3: the step ABI

```
struct image { u8 code[32]; u32 label; u32 epoch; u64 cursors[]; bytes state; outbox }
int step(const image *in, const input *msgs, image *next, budget *b);
```

`next` is a spare slot. Commit is one release-store that swaps the slots, so abort costs
nothing. State is a canonical, little-endian, pointer-free record, except for region and
capability indexes that the runtime translates.

**Bulk data does not fit double buffering.** A step may treat a region in three ways:

- *fresh*: write a new region and seal it at commit. Abort discards it. This is the default.
- *shadow*: copy the pages it touches.
- *in place*: fastest. An abort leaves the region `Torn`, and the machine continues at its declared `on_torn` label, which must rebuild or fail. The programmer must ask for this mode.

### 4.3 L3 to L4: how direct style becomes steps

1. **Split.** A function that may wait is cut at each wait. Code between waits stays ordinary code, with an ordinary stack that is empty again at the end of the step.
2. **Close state.** Values live across a cut go into a record fixed *before* optimisation, so its layout is the same for every target.
3. **Eliminate handlers.** Handlers that resume once at the end, or never, compile to direct calls or exits. Handling JAX does this for a first-order accelerator language [E, via E]. A handler that wants to keep a resumption must be rewritten as a separate machine with a `Once` queue.
4. **Two kinds of label.**
   - *Anonymous* labels are made by the compiler. If waiting functions are nested, the state contains a list of caller records. Such a state is **pinned to code hash `h`** and valid nowhere else.
   - *Named* labels are written `durable p(st : T)`. They may appear only in a machine's top-level body, so **the caller list is empty**. Only named labels may be upgraded, inspected or exposed.
5. A helper that needs its own durable label becomes a **child machine** with an identity and a `Once` result. Deep durable recursion is thus a tree of machines, visible as such.

The list of caller records in rule 4 *is* a defunctionalised continuation. This is not
hidden; section 4.5 says why it is still not the owner's primitive.

### 4.4 Device driver contract

A driver is a class `v` domain holding an MMIO region, an interrupt `Latch`, and the
right to map regions into device domains.

```
machine Driver
  label Reset(cfg)                           -- the only label entered after any crash
  label Ready(shadow : Regs, slots : [Free | Busy (Once Done)])
  label Draining(client, pending)

each step:  1 read inputs, including MMIO reads it declares
            2 compute the new shadow state and descriptors
            3 commit
            4 release: write descriptors, barrier, then doorbell
```

Obligations:

- **D1 Reset is always possible.** Device state is not in the image. After a crash the driver starts at `Reset`, makes the device quiet, and every outstanding `Once` receives `Gone`.
- **D2 Register effects are released outputs.** They follow the commit and may be repeated only if marked repeatable. A sequence that must not be split is one *native step*, which holds no other machine's data.
- **D3 Quiescence.** A region leaves a device domain only after the device reports, or a reset forces, no outstanding transfer. If neither is possible, the memory is lost until host reset. The contract makes A's DRAINING problem explicit; it does not solve it.
- **D4 Truthful guarantees.** `stop` and `fault` are declared. Mutually distrusting machines never share a fault set or an unprotected address space. On Wormhole-class devices this means one tenant per device (E).
- **D5 Bound.** A dispatch has a time limit. Exceeding it aborts where the device can stop mid-step, and resets it otherwise.

Polling drivers use a step that drains up to *k* completions and yields, so no interrupt
or commit write occurs per packet. [P]

### 4.5 What replaces the continuation

| Thesis element | Replacement here |
|---|---|
| Blocked sender is a suspended continuation | A machine at a label whose wait set contains a `Once` queue |
| Receive ID is a one-shot handle | The write right to that queue. Used at most once because the *reader's* cursor closes it |
| `perform op` captures `k` | Machine writes a request and commits. Nothing is captured or passed |
| Handler receives `k` | Handler receives a request and a queue name. It never holds the caller's state |
| Unification is one rewrite rule for `resume` | Unification is one commit law with a class parameter |

**What is lost, exactly:**

1. **Resumption as a value.** User-level schedulers, generators and async libraries cannot be written as handlers that store `k`. They are compiler features or explicit machines. This is a real loss of expressive elegance.
2. **Delimited capture.** One cannot freeze "from here up to that handler". The unit is a whole machine. To move part of a computation it must already have been a separate machine.
3. **Arbitrary suspension points.** Nothing can be serialised in the middle of a step. Migration waits up to one step bound.
4. **Foreign frames and higher-order waits.** A wait beneath a C callback is impossible. A higher-order function whose argument waits must be compiled in two versions or pass closure records.
5. **Multi-shot resumption.** Replaced by an explicit `fork` of a machine, refused if its state holds a queue right or `Private` region.
6. **Evolution cost.** Adya et al. call the splitting of functions "stack ripping" and show that making one function wait can force changes up the whole call graph [3]. The compiler performs the split, but the change is still visible in effect types and in upgrade behaviour.

**The owner's wish for serialisable continuations is met in substance and refused in
form.** Any computation can be stored, inspected and resumed, but only at a label and
as a whole machine. There is no `serialize(k)`.

**Cross-architecture resumption is kept, and is simpler than C's design. [P]** An image
is `(hash, label, record, cursors)`. The receiver fetches IR for the hash, generates
its own code and enters the label. No deoptimisation tables or native frame maps are
needed, because no optimised frame is live at a label. The cost is that values must be
written to the record at every wait. C's arithmetic rules still apply *inside* steps:
without fixed rules for fused multiply-add, NaN and conversions, the two machines agree
on format but not on results. Transfer in the middle of a long numeric loop is lost
unless the loop yields.

## 5. The three scales

**Program.** Client `C` asks key-value service `K` to scan a range. Blocks pass through a
filter `f` on accelerator `G`, and survivors stream to `C`.

```
client:  durable Collect(n, acc) =
           let q = K.scan(root, range, f, from = n) in
           for (i, block) in q { acc := merge acc block ; durable Collect(i+1, acc) }
           finish acc
```

Compiled machines:

| Machine | Labels | State |
|---|---|---|
| `C` | `Collect`, `Finish` | next index `n`, accumulator |
| `K.scan` (one child per scan) | `Feed`, `Drain` | sealed snapshot `root`, position, credits |
| `G.filter` | `Block` | hash of `f`; nothing else |

Design choices that carry the example:

- A scan reads an immutable snapshot, so block `i` is a function of `(root, f, i)`. `K.scan` and `G.filter` can therefore be class `v`. The only durable progress is `C`'s cursor.
- `G` emits exactly one output per input block, possibly empty, so indexes survive the filter.
- A `put` is different: `K`'s main machine is class `s`, and its reply waits for a flush.

```
   C                  K.main           K.scan            G.filter
   | scan(root,f,from=n)|                 |                  |
   |------------------->| spawn --------->|                  |
   |                    |                 |-- block n ------>|
   |                    |                 |-- block n+1 ---->|  step: traverse f
   |<--------------------------- (n, survivors) -------------|
   | step: merge, n:=n+1                  |                  |
   | FLUSH if class(C) >= r               |                  |
   |--- ack n ---------------------------->  credit +1       |
   |                    |                 |                  X reset
   |                    |                 |<-- Gone(inc) ----|
   |                    |                 |  new G', epoch+1
   |<-- epoch(q) := e+1 ------------------|                  |
   |<--------------------------- (n+1, survivors) --------- G'
   |  a late item from the old G has epoch e : refused
```

| | In one process | Across processes | Across machines |
|---|---|---|---|
| Domains | `C`, `K` share one; `G` is separate | one each | `C` on host 1; `K`, `G` on host 2 |
| Queue | ring in ordinary memory | shared ring plus wake-up | outbox, link, inbox |
| Block transfer | pass region index | remap a region, or copy | copy bytes, or send a hash |
| `f` | already present | hash; IR checked by `K`'s host | hash; IR fetched if missing, checked, compiled for `G` |
| Loss, duplication | impossible | impossible | rules DROP and DUP; same cursor |
| `C` crashes | everything in the domain dies | `C` resumes at `Collect(n)` if class ≥ `r` | same |
| `K` crashes | same domain, dies too | `C` gets `Gone`, calls `scan` from `n` | same after reconnect; until then `C` just waits |
| `G` resets | `K.scan` replaces it | same | same, and `C` sees only an epoch change |

**What stays the same:** the source of `C`, `K` and `G`, and the step tables. **What
differs:** the queue implementation, the class chosen for `C`, and any `on_gone` or
deadline clause. The claim that this holds for less friendly programs is untested; see
experiment X1.

**The example is flattering.** Snapshot reads need almost no durability. Three chained
*writes* between class `s` domains would wait for three flushes in sequence.

## 6. Failure model

| Event | What the system does | What a program can observe |
|---|---|---|
| Step fault or overrun | ABORT; retry a limited number of times, then the machine enters a `Poisoned` label | input `Aborted(why)` to its parent |
| Domain crash, class `v` | domain destroyed; supervisor closes its `Once` writers with `Gone(inc, cursor)` | `Gone` |
| Domain crash, class ≥ `r` | restored from `dur`, unreleased work reruns | delay only |
| Host power loss | classes `s` and `q` recover; `v` and `r` are `Gone` with a new incarnation | delay or `Gone` |
| Message loss | writer resends the same bytes from its outbox | delay |
| Duplication | `STALE` | nothing |
| Partition | outboxes fill to their credit limit, then writers stop being runnable | delay, or an expiry the program asked for |
| Cancellation | a `Latch` to the callee, checked between steps | callee finishes its current step, then replies `Cancelled` or completes |
| Revocation | capability epoch rises; running steps finish or are aborted; device regions follow D3 | next use gives `Refused` |
| Device reset | every domain in `fault` is `Gone` | `Gone` |

**What becomes of `Unknown`.** By default a remote call has no `Unknown` outcome. It is
*pending*, for as long as the partition lasts, and a class ≥ `r` caller can wait through
its own restarts. A program that will not wait adds a timer. If the timer wins the
`Once`, the outcome is `Expired`, which carries exactly the same ignorance as `Unknown`:
the callee may have acted and may yet act. The impossibility results cited by F still hold.
The gain is only that the program chooses when to become ignorant. [P]

**The outside world.** A payment service or a motor is not in the commit. A machine
commits its *intent* with an identifier, releases the request, and has a label for
reconciling after `Gone` or `Expired`. The type marks such outputs `external`.

**Storage loss** beyond the class (all disks, or a lying disk cache) breaks every claim.

**Mutual waiting.** Two machines awaiting each other wait forever, across restarts.
Durability makes deadlock durable too. The runtime can report cycles inside a host;
across hosts, only deadlines help. [P]

## 7. Security model

**Attacker:** can send arbitrary bytes, supply code and images, run its own hosts, and
delay or drop traffic. **Trusted:** section 2's list, and device hardware to the
extent of its declared guarantees. **Not covered:** timing and other side channels,
physical attack, malicious firmware.

**Untrusted code** passes through these gates:

1. Resource limits before parsing; hash check; IR type check.
2. **No native code is accepted.** The receiver compiles or interprets the IR.
3. Code reaches the world only through queues in its capability table.
4. Every step is metered. CPU domains can also be stopped mid-step.
5. Mutually distrusting code runs in separate hardware domains. IR typing allows sharing one domain only between parties that accept the risk of a checker or compiler bug.
6. For accelerators, only the restricted `traverse` form with bounded loops is accepted from strangers. On devices without memory protection, code from two tenants never coexists.

**Untrusted images need more than type checks.** A forged record can be well typed and
still be a state the program never reaches, such as `approved = true`. So a host
resumes a foreign image **only with the sender's authority**, never with authority implied
by the machine's name. Images returning to their owner are authenticated. [P]

| Item | Treatment |
|---|---|
| IR, sealed regions, plain records | move, by hash where possible |
| Machine at a label | moves with cursors and outbox; owner cell changes |
| Queue write or read right | moves; `epoch` rises and the old holder is refused |
| `Live` capability | remote reference for this session; not allowed in class ≥ `r` state |
| `Sturdy` capability | moves as a token its host can revoke |
| Clock, scheduler, accelerator | rebound by interface at the destination |
| `Private` region | sealed and copied, or refused |
| MMIO, interrupt, device address, native step in progress | refused |

The `Live`/`Sturdy` split is F's. Quotas cover machines, outbox bytes, retained regions and leases, because each lets a stranger pin memory.

**Moving a machine.** The source commits `Frozen`; the target commits an inert copy; one
designated owner cell changes hosts; then the target runs. Peers find the new host
through the cell. If the host holding the cell is unreachable, the machine is safe but
stuck.

## 8. Garbage collection, versioning, debugging

**Garbage collection.**

- *Structure first.* Machines form a spawn tree. Ending or killing a parent ends its children. This collects most control state without tracing.
- *Inside a domain:* ordinary tracing, run between steps, when there are no stack roots.
- *Between domains:* reference listing for `Sturdy` references, session tables for `Live` ones, and leases for clients that may never return. F's trade-off applies: with unbounded delay a collector either keeps garbage or breaks a live reference. [P]
- *Cross-domain cycles* are not collected automatically. They end when a lease or a parent ends. This is a limitation.
- *Sealed regions and code* are counted by hash per host.
- *Cursors* replace tombstones: acknowledging item *i* retires everything before it. Closing a queue raises its epoch.

**Versioning.** A named label has a declared type. New code `h2` may take over from `h1`
at `p` only with a total `migrate_p : State_{h1,p} -> State_{h2,p}`. Machines at anonymous
labels stay on `h1` until they reach a named label, and a deployment lists the machines
still pinned. A security fix can force the issue by aborting a pinned machine to its last
named label, but only if nothing has been released since. If something has, the choice is
old code or a stuck machine. [P] Queue message types need their own compatibility rule;
none is proposed here.

**Debugging.**

- *Better than today:* every suspended machine has a readable label and record. The log gives past states. A failing step can be rerun offline from one image plus its inputs, if inputs were retained.
- *Worse than today:* there is no cross-wait stack trace. The runtime rebuilds one from parent links and `Once` queues, so a causal chain shows only what the program made explicit.
- Inside a step an ordinary debugger works, but on a live peer the pause looks like delay.

## 9. Placement and performance

**What a step gives placement.** Its inputs, state and output regions are known before
it runs, so the runtime can check that they fit and prefetch them.

| Hardware | What is really controllable |
|---|---|
| SRAM mesh (Tensix) | every byte. Fit is a compile-time error or a hard fact [E, via E] |
| GPU | register and local-memory use; caches are hints |
| CPU | which part of a shared cache a group may fill, on some parts. Residency is never guaranteed [E, via E] |
| DMA into cache | a hint, useful only while consumers keep up |

So "cache as working medium" is a contract on SRAM machines and a sizing habit on CPUs.
Double-buffered state costs twice its size in near memory, which matters on a 1.5 MB tile.

**Cost of stepping, measured here.** One vectorised filter-and-sum over 4 MiB, gcc 13
`-O3 -mavx2`, shared x86 VM at 2.1 GHz, median of 51, two runs. Each step copies a 64-byte state
record and makes an indirect call. Repeated runs differ by about 10%.

| Block per step | Slowdown against a plain loop |
|---|---|
| 64 B | +190% to +230% |
| 256 B | +9% to +11% |
| 1 KiB | +3% to +4% |
| 4 KiB and up | within noise |

Overhead was about 8 to 10 ns per step at 64 B. One simple kernel says nothing about
code with large live state.

**Rough cost of one request and reply:**

| Scale | Class `v` | Class `r` | Class `s` |
|---|---|---|---|
| Same domain | two steps, about 20 ns (from the measurement) | same; no gate inside a domain | same |
| Between processes | 0.5 to 5 µs (guess; seL4 reports 881 cycles for call plus reply on one Cortex-A57 [A], and QNX is unmeasured) | adds two small image writes, well under 1 µs (guess) | adds one or two flushes |
| Between machines | 10 to 100 µs in a data centre (guess) | same | same plus one or two flushes |

- **A flush** cost 77 to 117 µs median, with maxima of 0.4 to 1.2 ms, for `fdatasync` appends on this VM's virtual disk (measured here; not proof of media durability).
- Reported systems vary widely. RIFL adds 530 ns to a 13.5 µs durable write [F20]. TreeSLS reports persisting a whole system in about 100 µs, with a checkpoint every 1 ms [2]. Ambrosia's median round trip was 6.57 ms against 0.5 ms for gRPC in its setup, although its throughput was far higher for small messages [5]. [E as reported]
- **Batching** shares a flush between all machines of a domain. It raises throughput and adds up to one window of latency. Netherite reports that treating uncommitted messages as speculative improved median latency by 3x on a bank workflow that crosses partitions [1]. I allow that only inside a domain. Across domains it lets a stranger's crash roll back my state.
- **Rule of thumb.** For stepping overhead under 1%, give a step at least about 1 µs of work (100 times 10 ns). For a 100 µs flush under 10%, do about 1 ms of work between gated outputs.

**Computation during transfer.** A block sitting in an outbox may be filtered, projected or
fused by any step, because that is just another machine on the path. There is no special
serialisation semantics: D's rewriting is allowed on IR, once, before the commit that
creates the message. G's fused messages fit directly, since their interval is a cursor
range. This keeps the semantics but drops the idea that the *encoder* is a place of
computation.

## 10. Bootstrap path

| Stage | Work | Exit criterion |
|---|---|---|
| 0 | C library on Linux: machines, three queue rules, two-slot images, simulator with fault injection | X1 passes; all crash points covered for three programs |
| 1 | Same library on QNX 8.0 AArch64: domain is a process, queue is a shared ring plus pulse, supervisor holds class `r` images | killing any domain at random 10,000 times gives outputs allowed by the simulator |
| 2 | Log service and class `s`; link over TCP (Qnet is discontinued, so it must be built) | pull power during load on the board; no released output is lost |
| 3 | Step IR, checker and interpreter in C, on x86-64 and AArch64 | byte-identical images at every label on both; resume in both directions |
| 4 | One real driver and one device domain. SMMU isolation is delegated to QNX's SMMU manager | driver killed mid-transfer; no write lands after the region is reassigned |
| 5 | Front end and splitter, hosted in an existing ML-family language | the stage 0 programs, written in direct style, generate equivalent step tables |
| 6 | Accelerator back end for `traverse` and block steps | section 5's example runs on the device, survives a reset, and meets X3 |
| 7 | IR-to-AArch64 back end written in the source language | beats the interpreter by at least 5x on the compiler itself |
| 8 | Self-hosting: compiler built by itself, one machine per module | second and third generations are identical; interpreter path kept as an independent check |
| 9 | Optional: replace QNX with seL4 or another open kernel | the stage 1 to 4 tests pass unchanged |

- A compiler is a good step program: each module is one step, outputs are sealed by hash, and a crash resumes the build. Its individual phases may exceed any small step bound, so batch domains need generous bounds.
- Stages 0 to 2 need no language. They test the bet first.

## 11. The owner's seven goals

| Goal | Status | Reason |
|---|---|---|
| 1. Small core, few strict primitives | **Met on paper** | four objects, one law. The runtime and compiler are not small |
| 2. Heterogeneous devices as peers | **Partly** | same interface and failure rules; bodies are opaque at step granularity, and a device never holds class above `v` by itself |
| 3. Lambda-calculus system, effects, serialisable continuations | **Partly** | functional language and effects kept. First-class continuations are **dropped** and replaced by machine images |
| 4. Streams of live objects | **Partly** | streams are native. Functions and capabilities travel, but `Live` ones cannot be stored, so long-lived streams of live objects need `Sturdy` references |
| 5. Computation inside serialisation | **Mostly dropped** | allowed as a step on the path, not as a property of encoding |
| 6. Cache and SRAM as working medium | **Partly** | real on SRAM machines; advisory on CPUs. Double buffering works against it |
| 7. Durable points in the representation | **Met on paper** | this is the design's centre |

**The thesis.** Refuted as the basis. One rule remains across all scales, but it is a
transaction, not a control operator. Against the glossary's tests:

1. *Failure not expressible*: avoided, since loss, crash and timeout are inputs or delay.
2. *Everyone pays for the worst case*: avoided inside a domain. **At risk between durable domains.**
3. *Accelerators opaque*: true below step level.

## 12. Novelty

I would not claim a new mechanism. Closest work and exact differences:

| Part | Closest prior work | Difference |
|---|---|---|
| Step commit of state, inputs, outputs | Netherite and Durable Functions [1, F9]; Waterken turns [F23, F24] | They are cloud or language runtimes over an ordinary OS. Here it is the interface to drivers and accelerators as well |
| Persistent small kernel | TreeSLS [2], EROS [F21] | They checkpoint everything transparently. Here persistence is visible, per domain, and state has a declared type so it can be upgraded |
| Failure-oblivious services | Ambrosia [5] | It logs inputs and needs deterministic replay. Here results are committed, so steps may be nondeterministic |
| Drivers as state machines | P [4], used for the Windows 8 USB 3.0 stack | P has events and run-to-completion, but in the parts I read no durable commit. Its call transitions push states on a stack |
| Direct style split into stateful pieces | Styx [6]; Rocq-verified compiler to dataflow [7] | Neither targets drivers. The verified compiler covers a first-order language, and its future-work list, not its theorems, names cluster and serverless back ends |
| Accelerator step with label and live data | E's proposal; Concordia and Bombyx (via E) | Adds input cursors and outputs to the same commit |
| Failure class in the domain's type | F's named failure model; B's graded failure | Grades **what survives**, not only what may go wrong |

What I did not find, in a limited search: one step contract used for a driver, an
accelerator and a remote durable service, with the survived failure in the type. The
combination is **[P]** new and untested. A reviewer may fairly call it "Durable Functions
pushed down into the operating system".

## 13. Experiments that could kill the design

### X1. Do real programs fit? (under one week, one laptop)

**Setup.** The stage 0 simulator, about 500 lines in any language. Three programs written
first in plain direct style: the scan in section 5; a transfer between accounts with an
approval callback and one external payment; and a recursive parallel tree build with
durable progress. Then take 20 published workflow or Durable Object handlers, chosen by a
rule fixed before reading them, and hand-convert each to named labels, 30 minutes at most.

**Steps.** Enumerate every single and double fault: crash before and after each commit,
drop, duplicate, reorder, device reset. Compare external outputs with failure-free runs.
Count changed functions and record the state size at each named label.

**Proved wrong if any holds:**

- a trace breaks the masking claim, other than at an output marked `external`;
- in two of the three programs, more than half the functions change between local and faulty-network versions;
- more than 7 of the 20 handlers cannot be written with empty caller lists at their durable points, without splitting one natural function into three or more child machines.

I expect the first to pass and the third to be close. [S]

### X2. Is the gate affordable between processes? (about two weeks, QNX board)

**Setup.** Chains of 1 to 5 domains, 64-byte to 64 KiB state, light and saturated load.
Compare plain `MsgSend` with classes `v`, `r` and `s`, using batch windows of 0, 100 µs and
1 ms.

**Proved wrong if:** class `r` with 64-byte state more than doubles the median round trip
of plain `MsgSend` under light load; or, for a three-domain class `s` write chain, no window
gives both a median under 5 ms and at least 10,000 requests per second. The first means
programmers will not use the uniform model for local services. The second means durable
domains must be so coarse that the step is no longer the system's unit.

### X3. Can streaming kernels be step machines? (two to four weeks, needs a device)

**Setup.** E's test: a Tensix matrix multiply with reader, compute and writer kernels, or on
a GPU a persistent streaming kernel. Yield every *k* blocks: drain transfers, write cursors
and live state, commit locally, continue. Reset at random yields and resume.

**Proved wrong if:** no *k* gives both under 10% throughput loss and under 1 ms to a
quiet state; or live state exceeds a quarter of local SRAM, because double buffering
would then use half; or a resumed run differs from an uninterrupted one under fixed
arithmetic. Any of these makes "the same shape on every device" false exactly where devices are fastest.

### Strongest objections, for the reviewer

- **"You renamed the continuation."** At anonymous labels, partly true: the record list is a defunctionalised continuation. The design's answer is that it never crosses an interface unpinned, is never handed to another party, and is absent at named labels. If X1's third test fails, this objection wins.
- **"Transactions everywhere is a tax."** True between durable domains. The escape is class `v`, but a programmer who picks `v` for speed is back to handling `Gone` by hand. The class annotation may simply move the hard choice.
- **"Steps are run-to-completion, so one slow step stalls its peers."** In one single-threaded domain, yes. Mid-step preemption helps other domains, not machines in the same one.
- **"Atomic step" is not "atomic operation".** A transfer over two machines still needs a saga or commit protocol. Nothing here gives isolation across machines, as Styx does [6].

## 14. Sources

**Opened in this session**

1. Burckhardt et al., *Serverless Workflows with Durable Functions and Netherite*: https://arxiv.org/abs/2103.00033. Opened (part: pages 1-2, 6-8, 10-12 of the PDF).
2. TreeSLS project page: https://ipads.se.sjtu.edu.cn/projects/treesls.html. Opened (part: extract of the page; the SOSP 2023 paper was not opened).
3. Adya et al., *Cooperative Task Management without Manual Stack Management*: https://www.usenix.org/legacy/events/usenix02/full_papers/adyahowell/adyahowell_html/index.html. Opened (part: extract).
4. Desai et al., *P: Safe Asynchronous Event-Driven Programming*: https://microsoft.com/en-us/research/wp-content/uploads/2016/02/pldi212_desai.pdf. Opened (part: extract).
5. *A.M.B.R.O.S.I.A*: https://microsoft.com/en-us/research/uploads/prod/2018/12/AmbrosiaPaper.pdf?lang=fr_ca. Opened (part: extract; figures come from the extract).
6. Styx: https://arxiv.org/abs/2312.06893. Opened (part: pages 1-2, 4, 6-7, 9).
7. Ertel et al., *From Sequential to Dataflow*: https://arxiv.org/abs/2611.40888. Opened (part: introduction, sections 3, 4 and 6 in part, conclusion, some appendix pages).

**Opened by a Round 1 branch, not reopened here** (access notes are in that branch's report)

- **[A]** seL4 performance page and the QNX 8.0 pages on messaging, timeouts and shared memory; SMMU manager documentation.
- **[F9]** Durable Functions semantics; **[F20]** RIFL; **[F21]** EROS; **[F23, F24]** Waterken. F numbers follow F's own source list. The impossibility results are F's sources 17 and 18.
- **Via B:** parallel effect handlers (`traverse`), QNX `ESRCH`, Qnet discontinuation (confirmed in the citation check).
- **Via C:** arithmetic differences between architectures; Unison's base-frame design.
- **Via D:** encode-time rewriting conditions. **Via G:** interval rule for fused messages.
- **Via E:** Tensix, GPU, cache-control and Handling JAX facts; Concordia; Bombyx.

**Not verified:** cost cells labelled "guess"; component sizes; how QNX 8.0 delivers
a death notice to a supervisor; whether any QNX call can quiesce an arbitrary device; and
that defunctionalising the split program yields exactly the records described in 4.3, which
I state from general knowledge.

**Scratch experiments:** `/tmp/d3step/mc.py` (model search) and `/tmp/d3step/bench.c`
(stepping and flush cost). They are not in the project and may not persist.
