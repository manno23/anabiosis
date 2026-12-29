# Design 1: Kernel-first

Labels: **[E]** established, **[P]** plausible, **[S]** speculative. Unlabelled sentences are definitions, choices or connective text. "R1-A" to "R1-G" are the Round 1 reports. Bracketed numbers refer to section 14.

## 1. Position

1. **Bet:** protection comes from page tables, SMMU tables and a small capability kernel, never from a type checker. Native code from anyone can then run, because containment does not depend on what the code is.
2. A process, a driver and a device queue are the same kind of object: a **Domain** with an address map, a capability table and a budget.
3. The kernel makes two things explicit that others leave implicit: the right to answer a call (**Once**) and memory lent for that call (**Lend**), tied to one generation number.
4. **It gives up:** cheap fine-grained isolation, live continuations as movable values, and encode-time computation as a system feature. Isolation units are pages and microseconds, not objects and nanoseconds.
5. **It also gives up QNX as the base.** QNX remains a prototype host and a semantic reference for stages 0 and 1, then stops being part of the system.

## 2. Layers and trusted base

```
 +--------------------------------------------------------------------+
 | L4  programs: modules, effects, streams, durable steps             |
 | L3  core language runtime (one instance PER domain, untrusted)     |
 |     handlers and fibers inside; reflects Once/Lend/Port as types   |
 +-----------+-----------+-------------+--------------+---------------+
 | app       | KV server | net proxy   | accel driver | store, loader |  L2
 | domain    | domain    | domain      | domain       | domains       |
 +-----------+-----------+-------------+------+-------+---------------+
 | Broker: root policy, deadlines, death notices, domain creation     |  L1
 +--------------------------------------------------------------------+
 | capability kernel: Domain Budget Port Once Signal Region (+Lend)   |  L0
 +-------------------------------+------------------------------------+
 | CPU MMU (EL2 / EL1 / EL0)     | SMMU: one context per device queue |
 +-------------------------------+--------------+---------------------+
                                                |
                                 +--------------+-------------+
                                 | device domains (no kernel  |
                                 | code runs in them)         |
                                 +----------------------------+
```

A device domain is drawn beside the CPU domains because the kernel holds the same kind of object for it. seL4 already works this way on SMMUv2: a device stream is bound to a context bank, the bank is bound to an ordinary VSpace, and the kernel applies that VSpace's TLB maintenance to the bank. [E, 1] A device domain is therefore a VSpace with a context bank where a process has a thread.

**Trusted base.** "Trusted" means that a bug here can break isolation between domains that do not trust each other.

| Component | Size | Trusted for |
|---|---|---|
| seL4 kernel | about 10 kSLOC [E, 2] | everything |
| Changes to it (Once, Lend, SMMUv3) | 2 to 5 kSLOC (estimate) | everything; **outside all existing proofs** |
| Broker | 3 to 5 kSLOC (estimate) | policy, deadlines, death notices |
| Loader and capability distributor | 1 to 2 kSLOC (estimate) | initial authority |
| Accelerator driver, **only if tenants share a device** | 10 to more than 100 kSLOC (guess) | isolation between those tenants |
| Boot ROM, EL3 firmware, device firmware, SMMU hardware | unknown, usually closed | everything they can reach |
| C compiler for L0 and L1 | large | everything, unless the binary is checked separately |

Not trusted: the language compiler, its runtime, bytecode verifiers, the network stack, the store (for isolation), and drivers of devices with one tenant.

Two rows deserve bluntness. The verified AArch64 configurations exclude the SMMU, and MCS proofs for AArch64 are still in progress. [E, 3] This design needs both, so **on day one it has a kernel derived from a verified kernel, not a verified kernel.** And the SMMU protects the host from a device, not one GPU tenant from another. [P]

## 3. Primitives

### 3.1 Objects

```
Domain  = { kind   : Cpu | Dev(streams, G)
          , map    : VAddr -> (Region, rights)
          , caps   : Slot -> Cap
          , budget : Budget }
G       = { stop    : Mid | Yield | Reset      -- R1-E's guarantee record
          , protect : Hw | None
          , fault   : Set Domain }             -- domains lost if this one is reset
Budget  = CpuTime(amount, period) | Credits(n)
Port ρ A B                                     -- where calls arrive; ρ in {local, kernel, net}
Once    = { gen : u64, st : Idle | Queued(p) | Held(d), lends : Set Lend, due : Time }
Signal  = u64 sticky bits
Region  = { frames, rights, st : Owned(d) | Lent(o, g) | Quarantined }
Lend    = (Region, range, rights, once o, gen g)  -- derived, not independent
```

A thread is an activation of a CPU domain: registers plus a bound or borrowed Budget. It is a mechanism, not an authority.

Six objects come from R1-A. The additions are the `Lend` rules, the `Quarantined` state (3.4), and R1-E's guarantee record on `Domain`, so that creating a domain a device cannot protect is **refused** rather than approximated.

### 3.2 Operations

```
call    : Port ρ A B * A * Lend[] * Deadline -> Outcome ρ B
recv    : Port ρ A B                    -> (A, Cap Once B, Borrow[])
reply   : Cap Once B * B                -> Ok | Stale        consumes; never blocks
fail    : Cap Once B * Err              -> Ok | Stale        consumes
move    : Cap Once B * Port             -> ()                move, never copy
submit  : call without waiting; the caller holds a Signal that fires on resolution
signal  : Signal * bits -> ()           wait : Signal -> bits
grant   : Region * rights * Domain -> Region'    long-lived, revocable
revoke  : Region' | Port | Domain -> ()          returns when CPU maps are gone;
                                                 device maps finish via a Signal
create  : Untyped * kind * Budget -> Domain | Refused(G)
reset   : Domain -> ()                  kills everything in G.fault

Outcome local  B = B
Outcome kernel B = Ok B | Failed Err | NotDelivered | Broken | Abandoned
Outcome net    B = Outcome kernel B | Unknown
```

`submit` is needed so that a driver never blocks on its own device and so that calls can be pipelined. R1-B showed that a synchronous call alone cannot do this. `call` is `submit` followed by `wait`; a fast path makes the combination one kernel entry.

### 3.3 Transition rules

`o ↦ (g, st)` is the state of a Once object. Every rule is one atomic kernel step.

```
CALL     o ↦ (g, Idle)
         => o ↦ (g, Queued p); each Lend moves its Region to Lent(o,g);
            caller blocks (call) or continues (submit)
RECV     o ↦ (g, Queued p), d receives on p
         => o ↦ (g, Held d); d gets Cap(o,g); lends mapped in d; Budget lent to d
REPLY    o ↦ (g, Held d), d presents Cap(o,g)      => RESOLVE(o, Ok b)
FAIL     as REPLY                                  => RESOLVE(o, Failed e)
STALE    presented gen /= current gen              => Stale; nothing else changes
DROP     Cap(o,g) deleted, or d dies, while Held   => RESOLVE(o, Broken)
TIMEOUT  now > due, Queued                         => RESOLVE(o, NotDelivered)
TIMEOUT' now > due, Held                           => RESOLVE(o, Abandoned)

RESOLVE(o, r) =
   gen := g+1; st := Idle; Budget returns to the caller
   remove CPU mappings of all lends of (o,g), and of lends derived from them
   for each lent Region:
      if no device context ever mapped it   -> Owned(caller)
      else -> Quarantined; invalidate the SMMU, start a sync
   deliver r to the caller, with the list of Quarantined regions

QUIET    SMMU sync completes for a Quarantined Region => Owned(caller); Signal
RESET    reset(D) completes for D that held it        => Owned(caller); Signal
```

### 3.4 Quarantine

R1-A promised two things that conflict: a server or device can never hold a caller, and a caller never runs while someone else can write its memory. Its own strongest objection was that a device in flight makes both impossible in bounded time.

They conflict only if resuming the caller also returns the memory. **Here they are separate.** The caller resumes at once and is told which regions are quarantined. Those pages are unmapped from it until the device is quiet. If it touches one, it faults or waits, by its own choice. A device that never becomes quiet costs the caller memory, never control.

On the ordinary `Ok` path the caller wants its results, so the kernel waits for quiescence before delivering, but only up to the call's own deadline.

I checked this with a small explicit-state model: one caller making two calls that reuse one buffer, a server that can crash, write, submit DMA or reply, a delegate holding an old handle, and one DMA engine. All interleavings were explored.

| Variant | States | Late write to memory the caller owns | Caller can be stuck | Memory can be stuck |
|---|---|---|---|---|
| Resume immediately, no quarantine or draining | 661 | **yes** | no | no |
| Handles without a generation | 389 | no, but an **old reply resolves the next call** | no | no |
| R1-A draining, SMMU | 389 | no | no | n/a |
| R1-A draining, no SMMU, no reset | 299 | no | **yes** (120 states) | n/a |
| Quarantine, SMMU | 389 | no | no | no |
| Quarantine, no SMMU, no reset | 299 | no | **no** | yes (120 states) |

[E for this model.] It covers one buffer, one device and one level of lending. **Nested lending was not modelled**, and nothing was run on hardware. "Stuck" means that kernel and hardware steps alone cannot fix it. Scripts: `/tmp/r2d1/lend.py` and `/tmp/r2d1/quarantine.py`.

### 3.5 Invariants

- **I1 Unique resolution.** Each `(o, g)` is resolved at most once. All resolvers compete on one generation change.
- **I2 No misdirection.** A capability for generation g cannot affect generation g' ≠ g.
- **I3 No silent loss.** Losing the last right to answer resolves the call with `Broken`.
- **I4 Memory separation.** No borrower, CPU or device, can write a page while the lender has it mapped, except under a `Shared` lend or a granted ring (4.2), which opt out explicitly.
- **I5 Caller-owned exit.** From `Held`, the caller becomes runnable at its deadline using kernel steps only.
- **I6 Confinement.** A domain gains authority only from its creator, a received message or a reply.
- **I7 Budget return.** A lent Budget returns with the resolution, whichever rule fires.
- **I8 Accounting.** Every kernel object is charged to memory supplied by some domain.
- **I9 Honest devices.** `create(Dev(...))` fails if a stream cannot be confined. Two domains that distrust each other never share a `fault` set or an unprotected device.

Nothing guarantees a *useful* answer.

### 3.6 Which primitive each of the three uses

| | Process | Driver | Accelerator kernel |
|---|---|---|---|
| Domain | CPU | CPU | Dev, with G |
| Budget | CPU time | CPU time | credits (command slots) |
| Port | serves and calls | serves `submit` | none; the driver answers for it |
| Once | holds and waits | **holds one per job** | cannot hold one; writes a completion record |
| Signal | wait, notify | receives the interrupt | raises the interrupt |
| Region, Lend | heap, code | MMIO, rings | code, arguments and output, all lent |

An accelerator kernel is therefore *protected* by the primitives but does not *use* most of them. It cannot call, reply or suspend. Its inside (loops, on-chip streams, barriers) is opaque to the kernel. By the glossary's third test, **the unification thesis fails here**, and this design accepts that. Only hardware such as M³, where a unit beside each core enforces messages, credits and replies, would let the device hold a Once itself. [E for M³ mechanisms, 4; P for the extension]

## 4. Interfaces

### 4.1 Kernel to language

The runtime reflects kernel objects as types and adds no authority.

| Kernel | Language type | Rule |
|---|---|---|
| `Cap Once B` | `Answer B`, affine | dropping it compiles to `fail`; if the program cheats, the kernel's I2 and I3 still hold |
| `Lend` | `&'c Buf`, second class | cannot be stored, captured or outlive call `'c` |
| `Quarantined` region | absent from the environment until its Signal | access is a type error; the hardware backs it up |
| `Port ρ A B` | `Cap ρ (A => B)` | ρ fixes the outcome type (3.2) |
| Local handler | ordinary effect handler | no kernel object at all |

Types catch mistakes early. They are **never** the reason one domain is safe from another. A wrong compiler produces a wrong program inside its own domain.

**Module and domain are different things.** A module is a unit of code. A domain is a unit of distrust. A deployment file maps modules to domains. Inside one domain, calls are function calls. This is the design's main performance control: too many domains costs time, too few costs isolation.

### 4.2 Three ways to pass data

| Mode | Semantics | Use when |
|---|---|---|
| **Copy** | snapshot; receiver owns it | small messages; mutual distrust; default |
| **Lend** `Exclusive` | unmapped from the lender's whole domain; returned at resolution | large pages; devices |
| **Lend** `Shared` | only the calling thread is stopped; other threads may race | the callee treats the data as volatile |
| **Grant ring** | long-lived shared memory plus credits and Signals | streams |

The `Shared` row corrects an easy mistake: a blocked *thread* does not freeze a multi-threaded *domain*. A callee that checks shared memory and then uses it can be tricked in between. The same class of bug occurs with isolated Linux drivers. [E, 5]

### 4.3 Stream contract

A stream is not a primitive. It is a granted Region holding a single-producer, single-consumer ring, two Signals and a credit count, following the structure of seL4's driver framework (sDDF). [E for sDDF's structure, 2]

```
Stream A = { ring : Region, credit : Nat, next : Nat, epoch : Nat
           , ready : Signal, space : Signal, done : Once End }
push : credit > 0  =>  write slot; credit-1; signal ready if the ring was empty
pop  : next < tail =>  copy out THEN validate; next+1; signal space if it was full
```

The stream's *end* is a Once, so abnormal termination always reaches the consumer. Items carry no reply right. This keeps R1-E's finding that per-item replies are wrong for dataflow.

### 4.4 Device driver contract

A driver is a CPU domain given exactly:

```
{ MMIO : Region, irq : Signal, dev : Cap Domain(Dev), ports, Budget }
```

It must implement:

```
submit   : Port (Job, Lend in, Lend out) Completion
cancel   : Signal                    -- advisory; the kernel does not rely on it
describe : () -> G                   -- checked against a board table; not believed
```

Its obligations:

1. It holds the Once for every job in flight and answers from the device's completion record. It treats that record as **untrusted input**.
2. It may sub-lend job memory to its device domain only through the kernel. It never sees physical addresses.
3. After a cancel it should stop the job. If it does not, the kernel still resolves the caller (I5) and quarantines the memory.
4. On restart it receives a fresh device domain after a reset. It never adopts the old queue.

Kernel obligations: program the SMMU before the device can see an address; invalidate and sync before returning memory; refuse device-held translation caches (ATS) by default. Linux developers had to add code that identifies and blocks devices whose cached-translation invalidations time out, which shows that a device can fail to acknowledge. [E, 6]

**Driver size.** sDDF NIC drivers are 397 to 668 lines, against 3,019 to 10,678 for Linux. [E, 2] That result is for NICs. GPU drivers will not shrink this way. [P]

### 4.5 Accelerator contract

```
Job = { code : Region ro, args : Region ro, entry : Label
      , in, out : Lend, yield : Nat or None }
Completion = Finished n | Yielded label live | Fault addr | Stopped
```

`Yielded` is R1-E's step machine: between dispatches, `(label, live)` is data the driver can hold, store or resubmit. The kernel neither knows nor checks this.

| Device | How it becomes a domain | What is refused |
|---|---|---|
| GPU behind an SMMU | one device domain per GPU context if each has its own stream ID; otherwise one per GPU | mutually distrusting tenants, unless the driver and firmware are accepted as trusted |
| FPGA with a shell MMU | one per virtual region | regions without their own MMU |
| NIC | one per hardware queue with its own stream ID | shared receive buffers without a copy |
| Tenstorrent Wormhole | **the whole card is one domain** | per-tile domains: R1-E found no protection between tiles |

SMMUv2 allows at most 128 context banks. [E, 1] That is a hard ceiling on device domains per SMMU, and real parts may have fewer.

## 5. The three scales

**Program.** A client asks a key-value service for a key range. The service streams the rows through an accelerator filter. Results reach the client as a stream.

```
scan : Port ρ (Range, Pred, Stream Row) Summary

client:  let s = stream 64KiB credits=8
         let f = submit kv.scan (range, pred, s)
         for block in s { use block }
         match wait f { Ok sum -> ... | other -> on_fail other }
```

### 5.1 In one process

Client and service modules are deployed in the same domain. `submit` starts a fiber, `s` is a heap queue and `wait` is an effect. There is no Once object and no kernel entry for `kv.scan`. The accelerator is **still** a separate domain, so the service still calls the driver through the kernel. If the service crashes, the client dies too, which is why the outcome type is just `B`.

If the filter runs on the CPU instead, it is a function call.

### 5.2 Across processes

```
client C        kernel        KV service K       driver D        device Q (SMMU)
  | submit scan   |               |                 |                 |
  |-------------->| Once1 g=7     |                 |                 |
  |               |-------------->| recv, Held      |                 |
  |  (ring granted to K; K may sub-lend slots)      |                 |
  |               | <-- submit job: lend rows ro, lend slot rw        |
  |               | Once2 g=3; Region: Lent(Once2)  |                 |
  |               |-------------------------------->| recv, Held      |
  |               | <-- sub-lend rows, slot to Q ---|                 |
  |               | SMMU map ---------------------------------------->|
  |               |                                 | doorbell ------>|
  |               |                                 |                 | DMA read rows
  |               |                                 |                 | DMA write slot
  |               | <------------------------- irq (Signal) ----------|
  |               |-------------------------------->| check record    |
  |               | <-- reply Once2 Finished n -----|                 |
  |               | unmap D; SMMU invalidate + sync (QUIET)           |
  |               |-------------->| Ok n            |                 |
  | <---- Signal ready -----------| push(slot)      |                 |
  | pop, copy, validate           |                 |                 |
  |  ... repeated per 64 KiB+ block, several jobs in flight ...       |
  |               | <- reply Once1|                 |                 |
  | <-------------| Ok Summary    |                 |                 |
```

The bytes are read once by the device from K's store and written once into C's ring. C copies out only what it must validate and keep. Control crosses the kernel once per block, not per row.

**If C's deadline passes in the middle of a block:** Once1 resolves `Abandoned` and C runs. C then revokes the ring's grant, which removes K's right to sub-lend it, removes the SMMU mapping and quarantines the slot. K's next push faults, and its runtime reports `Gone`. Q's late write aborts at the SMMU or completes before QUIET. K is not killed.

### 5.3 Across machines

```
 machine 1: client C      proxy P1             P2    machine 2: KV K, D, Q
   | submit scan  |          |                  |          |
   |------------->| Held     |                  |          |
   |              |--(id, epoch, range, pred)-->| submit -->| as in 5.2, into
   |              |                             |          | P2's own ring
   |              |<- block 0..3 (id,epoch,i) --|<- pop ---|
   | <- push -----| accept iff i = next         |          |
   |              |-- ack 4, credit +4 -------->|          |
   |              |        X link lost          |          |
   |              | lease expires               | lease expires: revoke, reset job
   | <------------| fail Once = Unknown         |          |
```

- P1 and P2 are ordinary untrusted domains. P1's authority is to answer C and to use the network. A bad P1 can lie to C but cannot touch C's memory.
- The kernel's Once ends at the machine. Between machines there is `(id, epoch)` and the owner-side cell from R1-F. Epochs include a boot number, so a restarted machine cannot accept old replies.
- `Lend` has **no remote form**. The type checker rejects it, and P1 has no encoding for it. The ring becomes a cursor stream.
- `pred` moves as data or as code by hash (7.3). The driver is always the remote one.
- FractOS passes a continuation capability with each request so that one remote device can invoke the next without returning to the caller. [E, 7] The same can be built here by moving a Once capability between proxies.

### 5.4 What stayed the same

The client's body is the same text in all three cases. The differences are the `on_fail` clause (absent, four cases, five cases), the cost, and the loss of `Lend`. That is the honest size of the unification. [P]

## 6. Failure model

| Event | Same process | Same machine | Between machines |
|---|---|---|---|
| **Callee crash** | shared fate | `Broken`; caller's memory returned or quarantined | `Unknown`, unless the peer's kernel is alive and reports the death |
| **Caller crash** | shared fate | lends revoked; callee's reply gets `Stale`; `cancelled` Signal | lease expiry |
| **Loss** | none | none for messages; Signals merge | resend the same bytes |
| **Duplication** | none | impossible (I1) | rejected by `(id, epoch)`, only while the receiver keeps its record |
| **Partition** | none | none | `Unknown` until healed; both sides expire independently |
| **Cancellation** | cooperative, at effects | `Abandoned` at the deadline, without the callee's help | advisory message; the truth may stay unknown |
| **Revocation** | not applicable | CPU access ends before `revoke` returns; device access ends at QUIET | the resource's home refuses; remote copies may be stale but are harmless |
| **Device reset** | – | every Once held for that queue gives `Broken`; every domain in `G.fault` is told | as `Unknown`, then an explicit answer |
| **Kernel or power failure** | all lost | all lost | peers see a new boot epoch |

- `NotDelivered` against `Broken` is a distinction QNX does not make: it returns `ESRCH` for both. [E, R1-B] A caller may retry the first freely. The second may have had effects.
- `Unknown` is not removable. R1-B, F and G establish this from separate literature. [E]
- A CPU server that corrupts its *own* state is not detected. Restarting it loses client state unless it was stored elsewhere. [E, CuriOS via R1-A]
- Kernel objects are **not durable**. A Once never survives a reboot. Durable resumption is the store service's job (R1-F's cell), above the kernel.

## 7. Security model

### 7.1 Threat model

**Attackers:** any L2, L3 or L4 code, including native code written by an adversary; a compromised driver; a device that issues arbitrary DMA; a malicious network peer.

**Trusted:** the table in section 2, and the SMMU hardware as built. Tegra264 shows the risk in the last item: a translation can survive an invalidation that races with traffic, and the workaround is to issue every invalidation twice. [E, 8] An erratum of this kind silently breaks I4.

**Not defended:** cache and timing side channels; physical attack; malicious firmware; denial of service by a device that hangs the interconnect; wrong answers from an authorised service. The first is the most serious for untrusted mobile code. Cache partitioning reduces it. This design does not claim to remove it.

### 7.2 Containing untrusted mobile code

```
receive bytes -> new CPU Domain:
   caps   = { result : Once, plus exactly what the grant list names }
   memory = one Region, charged to the requester's quota
   budget = finite CpuTime
   entry  = the received code, native or bytecode
timeout or fault -> destroy the Domain -> requester gets Broken
```

- No verifier is required for containment. A wrong binary, or a hostile one, faults or runs out of budget. [P: standard capability confinement, subject to 7.1]
- This is the clearest advantage over a language-based boundary: it admits C, Rust, vendor libraries and JIT output on equal terms.
- **Cost:** a domain needs page tables, a capability table, a thread and a stack. I guess 20 to 100 µs to create and 30 to 100 KiB minimum. A pool of prepared empty domains hides the time, not the memory. Running 100,000 mutually distrusting closures, as edge platforms do, is **not practical this way**. Group them by owner: one domain per tenant, language isolation inside.
- Kernel isolation alone does not secure an interface. A study of isolated Linux drivers found an average of 33 potential interface vulnerabilities per driver even with memory isolation in place. [E, 5] Generated message decoders and copy-then-check are mandatory, and they are type-system work. Types return here as *correctness* tools.

### 7.3 What moves

| Item | Rule |
|---|---|
| Plain data | copied |
| Code | moves by hash; portable IR, or native for the same ISA; runs in a fresh or same-owner domain |
| Closure | code hash plus its environment, if every captured value is allowed |
| Once | moves within a machine (never copied); between machines becomes `(id, epoch)` with the home as arbiter |
| Port, long-lived Region | becomes a remote reference served by a proxy |
| Stream | becomes a cursor stream |
| Lend, Budget, MMIO, interrupt Signal, device domain | **refused** |
| Running thread, suspended kernel call | **refused** |
| Language continuation at a yield point | allowed as a closure, only if the runtime can produce one; the kernel offers no help |

**Remote revocation** needs no new idea. The machine that owns a resource invalidates its own object, and every stale remote capability then fails there. FractOS does this in software and SADRA in SmartNIC hardware. [E, 7, 9]

## 8. Garbage collection, versioning, debugging

**Collection.**
- *Kernel objects* are never garbage collected. Memory is reclaimed by destroying its domain or revoking its parent capability. This is simple, but someone must decide to do it.
- *Once* objects collect themselves: one owner, one use, one deadline.
- *Between machines*, each proxy pair keeps an export table for the session. A broken link drops it all. References that outlive a session are explicit saved tokens with a lease, renewed by the holder.
- *Cycles between machines are not collected.* Leases bound the leak. Unrenewed references break, even if a slow holder still wanted them.
- *Language heaps* are per domain. No collector ever crosses a domain, so one domain's pauses cannot stop another.

**Versioning and upgrade.** A Port carries the hash of its interface. Calls with a different hash fail as `NotDelivered`. To upgrade a service:

```
1 start K' with its own Budget         4 K' runs migrate on the state Region
2 rebind(Port, K'); new calls queue    5 K' begins recv; the queue drains
3 K answers held calls or times out    6 destroy K
```

Clients see delay, not errors, if step 3 completes. State must sit in a named Region with a declared layout, and `migrate` is ordinary code. LionsOS reports swapping a policy component at run time in 17 µs, using state kept in shared memory. [E, 2] Kernel upgrade means reboot.

**Debugging.** The kernel offers a trace capability that emits `(time, once, gen, rule, domain)` for each transition in 3.3. Because every wait is a Once with a known holder, "who is blocking me?" always has an exact local answer: follow `Held(d)`. This is better than a language runtime can offer for foreign code. [P] SMMU faults name the stream, so a stray DMA identifies its device.

*Limits.* Shared rings are invisible to the kernel, so data-plane bugs need runtime tracing. Deterministic replay does not work across Shared lends or rings. A debugger's capability to read a domain is total authority over it and must be granted explicitly.

## 9. Placement and performance

### 9.1 What can be controlled

| Level | Controlled here | Not controlled |
|---|---|---|
| Physical page and NUMA node | yes, by capability | – |
| Core and CPU time | yes, by Budget | – |
| Shared cache share | only where MPAM or a DSU partition exists; the kernel must switch it per domain | residency of any line (R1-E) |
| Private L1 and L2 | only by sizing work and avoiding switches | – |
| Device SRAM | as a Region if it is addressable | what the device does inside a job |
| On-chip network | no | routes and congestion |

An open kernel matters here: a cache partition label per domain needs a change to the context switch, which a closed kernel does not allow.

Isolation works *against* cache-sized units, because every crossing adds TLB and cache pressure. The rule is therefore: **one domain per distrust boundary, and as many cache-sized tasks as you like inside it.**

### 9.2 Cost of a call

| Scale | Estimate | Basis |
|---|---|---|
| Same domain | 1 to 10 ns; an effect that switches fibers, tens of ns | guess |
| Two CPU domains, same core | **517 cycles** round trip (249 + 268) on a 1.4 GHz Cortex-A53, about 0.37 µs | measured [10] |
| Same, Cortex-A57 with MCS | 881 cycles | measured, R1-A |
| Two CPU domains, different cores | 2 to 10 µs | guess; an interrupt plus a wake-up |
| Job through a driver | 5 to 20 µs plus the job | guess; two calls, doorbell, interrupt, SMMU |
| Two machines | 10 to 100 µs in a data centre | guess; FractOS cites 24 µs average for one cloud's RDMA [7] |

Derived limits:

- **CPU call.** To keep calls under 5% of time: 517 / 0.05 − 517, or about **9,800 cycles** (7 µs) of work per call. This ignores cache and TLB refill, so the real figure is higher.
- **Lending small pages barely pays.** On the same A53, mapping one page costs 390 cycles. [E, 10] If unmapping costs about the same (guess), a 64 KiB lend in 4 KiB pages costs 16 × 780 = 12,500 cycles. One copy at 4 to 8 bytes per cycle (guess) costs 8,000 to 16,000. That is a tie. `Lend` earns its place only with large pages, with a batched map operation, when several copies are avoided, or for devices. **Default to copy.**
- **Device lending.** One Linux SMMUv3 `dma_unmap` took 1.96 µs, of which 0.88 µs was waiting for the sync. With 96 CPUs doing it at once, it took 102 µs. [E, 11] At 5% overhead, one uncontended lend needs about **37 µs** of device work. Under contention that becomes milliseconds. Per-block lending works for coarse blocks. Fine streaming needs long-lived grants, and then I4 is weaker: the memory is shared for the stream's lifetime.

### 9.3 What the literature says about the bet

*For:* LionsOS on seL4 saturated a 1 Gb/s NIC with a third of the CPU spare, on a board where Linux levelled off near 500 Mb/s. [E, 2] Isolation need not mean slow I/O when the data path uses rings.

*Against:* safeL4 replaces hardware isolation with Rust's type system and reports calls 7.8 times and replies 22 times faster than seL4 on the same board. On SQLite the gap was 14%. [E, 10] The macro figure is **not** evidence that isolation is cheap: the seL4 configuration is a library OS, so much of the stack appears to share one address space.

The price of this design on *finely divided* applications is therefore unknown. Experiment 2 measures it.

## 10. Bootstrap path

**What happens to the QNX setup.** Stages 0 and 1 use it as it is. From stage 2 it is a comparison system and a development machine. QNX drivers do not carry over, since they depend on a closed kernel's interfaces. If the board is among seL4's supported platforms (these include Raspberry Pi 4B and 5B, several i.MX8 boards, ZCU102 and QEMU [12]), the same hardware can be re-used. The Round 0 notes do not name the board, so **this must be checked first**. Boards without an SMMU covering their DMA devices cannot run untrusted drivers at all.

| Stage | Work | Exit criterion |
|---|---|---|
| **0** | On QNX: Round 1 rcvid test; copy, lend and ring costs | Experiment 1 has a result; the rcvid documentation conflict is settled |
| **1** | On QNX: a C library for Once, Lend and Stream over `MsgSend` and revocable shared memory; a conformance test for I1 to I5 | Suite runs. Failures caused by QNX are listed. Expected: I5 fails against a hostile server |
| **2** | Stock seL4 MCS on QEMU, then a board. Same library. Generations by using a fresh reply object per call and revoking old copies; deadlines by a Broker holding a master reply capability | Same suite passes, except silent drop by a live server (visible only at the deadline). **No kernel change yet** |
| **3** | One NIC or storage driver as in 4.4, on a board with an SMMU | A hostile driver that programs random DMA causes SMMU faults and no corruption in 10^9 attempts |
| **4** | Kernel changes, only those that stage 2 measurements justify: drop notice, generation, quarantine, SMMUv3 | Suite passes in full; IPC within 15% of stock |
| **5** | Core language: bytecode interpreter in C, one per domain; kernel objects reflected as types | The scan example runs in the 5.1 and 5.2 deployments from one source |
| **6** | One accelerator through the contract in 4.5 | Kill the driver mid-job 10,000 times: every caller resolves, no lent page changes after return |
| **7** | Cross-machine proxies and the durable cell service | Fault injection finds only outcomes that the types allow |
| **8** | Native compiler written in the core language, cross-compiled | Its output passes the interpreter's test suite |
| **9** | Self-hosting: the compiler builds itself on the system | Second and third generation binaries are identical; the C interpreter still rebuilds stage 8 |

The compiler arrives **late**, a real cost to goal 3. The C kernel is never self-hosted in the core language: it still needs a C compiler.

Effort, as a guess: stages 0 to 2, months for one person. Stage 6 with a modern GPU, possibly never without vendor help. Choose an accelerator with open documentation.

## 11. The owner's seven goals

| Goal | Verdict | Reason |
|---|---|---|
| 1. Small C core; processes at the level of drivers | **Met** | six objects; a driver is a process with an MMIO Region, an interrupt and a device domain |
| 2. Heterogeneous devices as peers | **Partly** | peers in *protection*, not in *behaviour*: a device cannot call, reply or suspend. Wormhole-class cards are one domain each |
| 3. Lambda-calculus system with its own compiler | **Partly, late** | nothing blocks it and nothing in the kernel helps it |
| 4. Streams of live objects | **Partly** | capabilities in messages are native locally. Functions move as code. Across machines a proxy does the work. Very small objects cost too much to isolate individually |
| 5. Computation inside serialisation | **Dropped** as a system feature | the kernel moves bytes and capabilities. A library may do it inside a domain. R1-D itself doubts its performance value |
| 6. Cache and SRAM as the working medium | **Partly** | device SRAM can be a Region; an open kernel can apply cache partitions; but crossings pollute caches |
| 7. Durable points | **Partly** | a store service, not a kernel feature. Kernel state is deliberately not durable, so this is weaker than EROS |

**The thesis.** Kept: one affine right to resume, with one outcome type indexed by scale. Rejected: that it covers accelerator kernels, and that moving the right is the same as moving the continuation.

## 12. Novelty

The parts are old. I searched only briefly, so read "I did not find" literally.

| Element | Closest prior work | Exact difference |
|---|---|---|
| Lend bound to a blocked caller | **Hubris leases**: valid only until the sender unblocks, revoked atomically [13] | In Hubris, a server reaches leased memory through copying system calls checked at each use. [E, 14] Here it is mapped, so devices can use it and it needs draining |
| Lending to devices with ownership states | **Arm FF-A** lend: the owner loses access, borrowers may be device streams [15] | FF-A's owner cannot reclaim until borrowers relinquish. Here the owner regains control unilaterally and only the *memory* waits |
| **Quarantine: the caller's exit separated from the memory's return, both keyed to one reply generation** | the two above, plus Mach drop notices and EROS resume capabilities (R1-A) | I did not find this combination. It is a small idea, and the claim I would defend as new |
| Generational reply right | Hubris task generations; EROS; seL4 reply objects | the generation is per call, not per task or per object |
| Device queue as a domain | seL4 SMMU capabilities [1]; M³ activities [4]; FractOS devices [7] | only the refusal rule: `create` fails if the guarantee record cannot be met. R1-E proposed the record |
| Remote revocation at the home | FractOS, SADRA | none |
| Streams | sDDF | the end of stream is a Once |

A fair summary is "seL4 plus sDDF plus Hubris leases that work for DMA".

## 13. Three experiments that could kill the design

Thresholds are my judgement, fixed now.

**Experiment 1. Is lending worth a kernel object? (under one week, on the existing QNX setup)**
- *Do:* two processes, 4 KiB to 4 MiB per call. Compare `MsgSend` copy, per-call revocable shared-memory lend with 4 KiB and large pages, and a permanent ring. Repeat with 1, 2 and 3 successive servers handling the same data. The client revokes while a hostile server writes continuously, then watches for changes for 10 ms.
- *Kills:* `Lend` for CPU servers, if copying wins at every size up to L2 capacity even with large pages and three hops. The data model then shrinks to copy and ring, and the "explicit memory-lending object" in this design's position survives only for devices.
- *Also kills:* I4 on QNX, if any byte changes after revoke returns.
- *Limit:* a loss on QNX must be repeated on seL4 before it counts, because it may be QNX's implementation.

**Experiment 2. What does decomposition cost? (two to four weeks)**
- *Do:* write the scan example once, with the filter on the CPU. On seL4, deploy it as one domain, as two, and as five (client, service, store, filter, network). Sweep block sizes from 1 KiB to 1 MiB, on one core and on several. Measure total CPU time per byte and cache refills.
- *Kills the bet:* the five-domain version needs more than 25% extra CPU at 64 KiB blocks **and** the best use of L2-sized blocks is lost. Users would then merge domains until isolation no longer separated distrusting parts, and a language boundary would be the better foundation.

**Experiment 3. Does revocation really stop a device? (two to four weeks once a suitable board is available)**
- *Do:* on hardware with an SMMU, a DMA engine writes a known pattern continuously. The kernel revokes, invalidates, syncs, then hands the page to a checker. Run 10^8 rounds under heavy interconnect load, with several queues. Record the time to QUIET.
- *Kills:* a single late write that is not explained by a documented and fixable erratum. Hardware isolation of devices is then not real on that platform, and the position with it.
- *Damages:* a 99th percentile time to QUIET above 1 ms under load. Quarantine would then hold so much memory that per-job lending is useless.

Run experiment 1 first because it is cheap. Experiment 2 is the most important.

## 14. Sources

"Extract" means the fetch tool returned a summary with quotations, not the raw page. "Selected pages" means raw page text chosen by the retrieval tool.

**Opened in this session**

1. seL4 Reference Manual 17.0.0, https://sel4.systems/Info/Docs/seL4-manual-latest.pdf : opened (part: chapter 8 on the SMMU, contents, glossary)
2. LionsOS, https://arxiv.org/html/2501.06234v2 : opened (part: extract)
3. seL4 verified configurations, https://docs.sel4.systems/projects/sel4/verified-configurations.html : opened (part: extract; also used by R1-A)
4. M³v, https://www.barkhauseninstitut.org/fileadmin/user_upload/Publikationen/2022/202202_Asmussen_ASPLOS_M3v.pdf : opened (part: selected pages). Hardware replies and credits come from the original M³ paper, opened by R1-A and R1-E.
5. SoK: driver isolation attack surface, https://arxiv.org/abs/2412.16754 : opened (part: selected pages)
6. Linux patch on ATC invalidation timeouts, https://lkml.iu.edu/2607.1/10666.html : opened (part: extract; merge status not checked)
7. FractOS, https://www.doc.ic.ac.uk/~lvilanov/publications/files/eurosys22_fractos.pdf : opened (part: pages 1 to 7)
8. Tegra264 SMMU workaround, https://lkml.iu.edu/2607.3/03234.html : opened (part: extract)
9. SADRA, https://arxiv.org/abs/2609.31119 : opened (part: selected pages; preprint)
10. safeL4, https://arxiv.org/abs/2610.35999 : opened (part: selected pages, including the seL4 cycle table on Raspberry Pi 3B+)
11. SMMUv3 unmap latencies, https://lore.kernel.org/linux-iommu/B926444035E5E2439431908E3842AFD24B86DB@DGGEMI525-MBS.china.huawei.com/ : opened (part: extract; the message does not name the platform)
12. Microkit platforms, https://docs.sel4.systems/projects/microkit/platforms.html : opened (part: extract; the page says nothing about SMMUs)
13. Hubris reference, https://hubris.oxide.computer/reference/ : opened (part: extract)
14. Gluttony, https://arxiv.org/abs/2612.15415 : opened (part: selected pages; describes Hubris leases and generations)
15. Arm FF-A Memory Management Protocol, DEN0140, https://documentation-service.arm.com/static/66aa557ebfeace716f9dd4a4 : opened (part: extract)
16. SMMUv3 commands, https://smmu-docs.pages.dev/ch04 : opened (part: extract; an unofficial copy). It says that a sync following an invalidation completes only after transactions that used the old structures are visible. The QUIET rule relies on this. **Check it against Arm's own document.**

**Taken from Round 1, not reopened here:** QNX semantics; seL4 reply object source reading; A57 cycle counts; EROS, Mach, M³ and CuriOS (R1-A); slot calculus and pipelining (R1-B); encode-time evaluation (R1-D); device guarantee record, Tenstorrent and cache control (R1-E); durable cell and stream cursor (R1-F). Corrections in `CITATION-CHECK.md` are applied: Qnet is treated as gone, seL4 MCS reply capabilities as copyable, and rcvid reuse as open.

**Not verified**

- That a Raspberry Pi 4 or any particular board has an SMMU covering its DMA devices. The pages opened do not say.
- That a Broker can hold a master reply capability on stock seL4 MCS without disturbing the call path (stage 2). This is inferred from R1-A's source reading and was not tried.
- Unmap cost on seL4, copy bandwidth, domain creation cost and cross-core call cost. All are guesses, marked where used.
- Nested lending. The models cover one level.
