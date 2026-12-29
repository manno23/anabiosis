# Design 2: language-first

Labels: **[E]** established, **[P]** plausible, **[S]** speculative. "R1-A" to "R1-G" are the Round 1 reports, read with the corrections in `CITATION-CHECK.md`. "Measured here" means a scratch test (section 9), indicative only.

## 1. Position

1. **Bet:** most protection boundaries in a system separate parts that may see each other's data but must not damage each other. A checked language can enforce those for tens of nanoseconds.
2. The unit is a **cell**: a garbage-collected, single-threaded program in a portable typed IR, holding capabilities. Processes, drivers and accelerator kernels are all written in that IR.
3. The language enforces **integrity and authority**. It does **not** enforce secrecy. Every cell is assumed able to read all memory mapped in its address space.
4. Hardware therefore separates native code, devices and **classes of secret**. The third item is an addition to the starting position, and section 7 shows why it cannot be avoided.
5. **Gives up:** language isolation between mutually distrusting tenants, existing C programs as first-class citizens, hard preemption inside an address space, and verified-kernel assurance while hosted on QNX.

## 2. Layers and trusted base

### 2.1 What the history says

| System | What it showed | What went wrong or was left out |
|---|---|---|
| SPIN (1995) | Protected in-kernel call 0.13 µs, against 89 µs across address spaces [E] | Trusted the compiler. No per-extension resource limits found in the paper. |
| Inferno/Dis | One portable VM, compiled on arrival [E] | Compiled code ran 30 to 50% slower than native C [E]. |
| Singularity (2005-07) | Run-time checks cost under 5%. Adding hardware isolation cost up to 33% on one I/O benchmark, but about 2.5% on a compute-bound one [E] | Trusted a large optimising compiler, and planned typed assembly to remove it [E]. |
| Verve (2010) | A checker on the *output* takes the compiler out of the trusted base; built in 9 person-months [E] | One processor, no dynamic loading, collection with interrupts off [E]. |
| Midori | Its author reports a whole OS in safe code, competitive with C++ [E that he says so] | Compiler still trusted. Its author says the security benefits were not proven at scale. |
| RedLeaf (2020) | Cross-domain call 124 cycles, against 834 for seL4 on the same machine [E] | Trusts devices and the Rust compiler, and excludes side channels [E]. |
| Theseus (2020) | Language-managed resources and live replacement of components [E] | 31% of manifested faults not recovered, mainly for lack of asynchronous unwinding [E]. |
| safeL4 (Oct 2026) | On AArch64 (Raspberry Pi 3B+): call 32 cycles against 249, and SQLite 14.3% faster than a seL4 LibOS [E] | Trusts the Rust toolchain, drivers and DMA devices. The text I read does not discuss Spectre. |

Four lessons shape this design:

- **The crossing really is cheap.** The end-to-end gain is usually far smaller, 14.3% in the nearest modern case. The bet must be argued on that number.
- **The compiler is the weak link.** In 2026 a Cranelift bug, on **aarch64 only**, let a guest pass its bounds check and then access a different address. It gave arbitrary host memory access when 64-bit memories were enabled and Spectre mitigations or signal-based traps were off [E]. Checking IR is not enough; the machine code must be checked too.
- **Recovery must not depend on unwinding** the failed component.
- **Speculation broke the secrecy half of the claim**, after most of these systems were designed.

### 2.2 The layers

```
 +--------------------------------------------------------------------------+
 | applications, services, compiler, GC, libraries: cells in Core IR        |
 +--------------------------------------------------------------------------+
 VAULT (one secrecy class)        DRIVER VAULT (one device)    NATIVE VAULT
 +-----------------------------+  +------------------------+  +-------------+
 | cell  cell  cell   sealed   |  | driver cell            |  | C program   |
 | heap  heap  heap    pool    |  |  + MMIO, IRQ, DMA caps |  | proxy cell  |
 | --------------------------- |  | ---------------------- |  | outside it  |
 | runtime: cap tables, slots, |  | runtime                |  +-------------+
 |          scheduler, kill    |  +-----------|------------+
 +--------------|--------------+              |
 +--------------|-----------------------------|-----------------------------+
 | CHECKER VAULT: V1 (IR), V2 (machine code)     KEEPER VAULT: keys, tokens  |
 +--------------|-----------------------------|-----------------------------+
 | host kernel: QNX 8.0 processes, MsgSend, shared memory, SMMU manager      |
 +--------------------------------------------------------------------------+
        CPU, MMU                 GPU / Tensix / FPGA / NIC
```

- **Cell:** heap, capability table, activation stacks. One activation runs at a time.
- **Vault:** one hardware address space, holding any number of cells of one secrecy class. On QNX it is one process with one carrier thread per core.
- **Runtime:** C, one copy per vault, outside every cell's writable region.

### 2.3 Two checkers and an untrusted compiler

```
 bytes --> V1: types, effects,  --> compiler --> machine --> V2: stores and  --> map
           linearity, imports       (any)        code       jumps confined      read+exec
```

**V1** checks Core IR. It guarantees type safety and that a cell's effects lie within its declared imports.

**V2** checks AArch64 code. It follows LFI, whose verifier core is about 300 lines (disassembler not counted) and checks about 34 MB/s [E]. LFI's full-isolation verifier has a machine-checked soundness argument against Arm's specification, excluding atomics and the LFI runtime [E]. Each cell gets a 4 GiB region, and V2 accepts code only if:

- every store goes to the cell's own region or stack;
- every indirect jump lands in the cell's code or on a runtime entry point;
- there are no system calls, system-register writes or direct uses of reserved registers.

**V2 does not guard loads.** Secrecy inside a vault has already been given up, so guarding them would buy nothing. LFI reports about 1% overhead when loads are unguarded, against 6.4 to 7.3% with full isolation [E]. My store-only variant is weaker than the one that was machine-checked, so it needs its own proof. [P] that this is easy.

The two checkers protect different things:

| If this is wrong | What is lost |
|---|---|
| Compiler | That cell's own correctness. It cannot write another cell's memory or use a capability outside its own table. [P] |
| V1 | Type guarantees of accepted code. V2 still confines stores and authority. |
| V2 | Everything in the vault, but only when the compiler is also wrong or hostile |
| Runtime | Everything in the vault |
| Host kernel | Everything |

**A remaining gap.** A miscompiled cell can send a malformed object, which misleads a receiver that trusts its type. Between code from different origins, the receiver re-validates messages in one linear pass. Within one origin the compiler is trusted for this. [P]

### 2.4 Trusted base

| Component | Size (**my estimates** unless marked) | Notes |
|---|---|---|
| QNX kernel and process manager | unknown, closed source | the largest act of trust here |
| Vault runtime (C) | 8,000 to 12,000 lines | tables, slots, scheduler, pool, kill |
| V1 | 3,000 to 5,000 lines | |
| V2 with its decoder | 2,000 to 4,000 lines | LFI's 300-line core excludes the decoder [E] |
| Supervisor: placement policy, device reset | 2,000 lines | |
| Keeper: keys, persistent tokens, sessions | 3,000 lines plus a crypto library | |
| Drivers of devices with no working SMMU | varies | trusted, because DMA bypasses both checkers |

Outside it: optimising compiler, garbage collector, interpreter, libraries, and drivers behind an SMMU. For contrast, safeL4 reports 11,688 lines of microkernel and also trusts the Rust toolchain [E].

## 3. Primitives

### 3.1 Types

Core IR is typed ANF with flat closures and named frames, following R1-C.

```
grade  ρ ::= 0 | m | n               same cell | same machine | network
A,B  ::= Int | A×B | A+B | Bytes     immutable data
       | U C                         closure, tied to one cell
       | Cap ρ (A ⇒ B)               capability: an index into a table the cell cannot write
       | Tok ρ B                     affine right to resolve one slot (server side)
       | Fut ρ B                     affine right to await it (client side)
       | Seg A                       sealed immutable segment
       | Flow± A                     producer / consumer end of a bounded stream (affine)
       | Code[Ψ;ε] C                 closed code: imports Ψ, effects ε
       | Kern[ε] C                   first-order accelerator code

Fail 0 = ∅
Fail m = NotStarted | Refused | Broken          Broken: may have acted, cannot act again
Fail n = Fail m | Unknown                       Unknown: may still act later
```

One grade covers every call on a machine. **Moving a cell between vaults changes cost and secrecy, never types.** This is possible because messages are immutable, so sharing and copying look the same. [P]

### 3.2 The seven primitives

```
spawn  : Vault × Code[Ψ;ε] C × caps for Ψ × Budget  → Cell
call   : Cap ρ (A⇒B) × A → Fut ρ B      await   : Fut ρ B → B + Fail ρ
recv   : Port (A⇒B) → A × Tok ρ B       resolve : Tok ρ B × B → Accepted | Stale | Sent
seal   : Builder A → Seg A              (Seg A is mobile; Builder A is not)
flow   : credit → Flow+ A × Flow- A     push, pop, close
kern   : Cap m Queue × Kern[ε] C × segs × flows → Fut m Yield
commit : Store × state × cursors × outbox → 1      (atomic; from R1-F)
```

`perform` (an effect handled in the same cell), `fail` (a resolve with `Refused`), `cancel` and synchronous send/receive/reply are derived.

Two supporting rules are not optional:

- **Dropping a token resolves it to `Refused`.** seL4 MCS instead silently deactivates the caller [E, R1-A].
- **`kill` belongs to the supervisor** and needs no cooperation from the cell.

### 3.3 State and rules

```
S = ⟨ Cells, Θ, Holder, Q, Pool, D ⟩
Θ      : slot ↦ (owner cell, generation, Open | Wait K | Done)
Holder : slot ↦ cell or queue now holding its token        both kept by the runtime

CALL     cap valid, slot t fresh in cell c
         ⟨call k V⟩_c → ⟨fut t⟩_c ;  Θ[t ↦ (c,g,Open)] ;  Q_k += (V, t, g)
RECV     Q_k = (V,t,g)::q             → server s gets (V, tok t g) ; Holder(t) := s
RESOLVE  Θ(t) = (c,g,_), token gen g  → Θ[t ↦ (c,g+1,Done)] ; result to c ; Accepted
STALE    Θ(t) has a generation ≠ g    → no change ; Stale
CANCEL   c abandons t                 → Θ[t ↦ (c,g+1,Done)] ; c continues NOW
KILL s   for each t with Holder(t)=s  → resolve t with Broken
         for each (V,t,g) in s's port → resolve t with NotStarted
         for each t owned by s        → Θ[t ↦ (s,g+1,Done)]
         flows of s closed ; pool references dropped ; heap freed whole
PUSH     credit > 0                   → item queued, credit − 1      else suspend
POP      item present                 → item, credit + 1             else suspend
SEAL     builder in s's region        → bytes copied once to Pool, now shared by reference
```

`Fut` for a kernel returns `Yield = Finished r | Paused label live`, following the step machine in R1-E.

### 3.4 Invariants

- **I1 Write confinement.** A cell's stores reach only its own region. *(V2)*
- **I2 Authority confinement.** A cell acts outside itself only through its table, and the table grows only by `spawn`, `recv` and `await`. *(V2 and runtime)*
- **I3 One resolution.** Each slot leaves `Open` or `Wait` once, by one atomic generation change. *(runtime)*
- **I4 Death is total.** Killing a cell at *any* instruction resolves every token it held and leaves no other cell inconsistent. No code of the dead cell runs. *(runtime)*
- **I5 Sealed means immutable.** Only the runtime, or a device before completion, writes the pool.
- **I6 No secrecy claim.** Nothing in I1 to I5 says what a cell can *read*.

I4 is the direct answer to Theseus's recovery problem. Nothing needs unwinding, because everything a cell owes to others is in the runtime's tables, not on its stack. The exception is a kill while the cell is executing *inside* the runtime, which is deferred to runtime exit; runtime calls are therefore bounded. [P]

`CANCEL` does not wait for a borrow to drain, the hardest problem in R1-A, because nothing is lent. A caller that abandons a call loses access to the result and never to its own memory. The price is one copy at `seal`. For large data the pool pages can be built in place and remapped, or filled by DMA.

### 3.5 Kernels

```
Γ, i:Idx n ⊢ M : 1    ε ⊆ { rd Seg, wr Out[i], accum⊕, push, pop }   ⊕ associative
no Tok, Fut, Cap or U free in M ;  loops bounded, or advance a Flow and yield per block
---------------------------------------------------------------------------------------
Γ ⊢ traverse n (i.M) : Kern[ε]
```

Failure is per launch, never per lane. Suspension happens only at a yield, with no transfer outstanding.

### 3.6 Which primitives each uses

| Primitive | Process | Driver | Accelerator kernel |
|---|---|---|---|
| `spawn` | yes | yes, in a driver vault | no; the driver cell launches it |
| `call` / `resolve` | yes | yes | no |
| `seal` | yes | yes, for DMA buffers | reads segments, writes outputs |
| `flow` | yes | yes; an interrupt is a coalescing flow | yes, its main interface |
| `kern` | as a client | implements it | is one |
| `commit` | yes | rarely | no, only between launches |

**This is one language with two sublanguages, not one construct.** Kernels share the IR's types, checker and flows, but not its calls. That confirms Round 1's finding that call/reply does not reach inside an accelerator.

## 4. Interfaces

### 4.1 Cell to runtime

About 25 entry points [estimate], reached by a checked jump, not a system call. The runtime validates every index against the caller's table. Cells receive no addresses of runtime objects.

### 4.2 Vault to vault

The same calls, carried differently:

- **Control:** `MsgSend` between vault runtimes. Each runtime keeps its own `{rcvid, generation}` table and never relies on rcvid staleness checks, which remain unsettled (Citation check, item 3).
- **Bulk:** shared-memory rings mapped read-only in the consumer.
- **Vault death:** `ESRCH` merges "never received" with "may have acted" [E, R1-B]. It maps to `Broken`, unless the message is known to be still in the sender's queue.
- **Unblocking:** a flag at the client's runtime cannot stop a server from holding a `MsgSend` caller. Vaults therefore use `MsgSend` only for a short enqueue that the receiving runtime answers at once. Results return as separate messages.

### 4.3 Vault to host kernel

| Need | QNX 8.0 mechanism |
|---|---|
| Vault | process with a security policy |
| Mapping checked code | the checker writes a file; vaults map it executable and not writable, which needs `prot_exec` but **not** `prot_write_and_exec` [E from the ability definitions; P that a shared-memory object works too] |
| Stopping a runaway cell | timer signal to the carrier thread, then `KILL` |
| Device memory, interrupts | `mem_phys` and `interrupt` abilities, given to driver vaults only [E] |
| DMA isolation | the SMMU manager, where the board supports it |

This is a narrow interface, so another host such as seL4 or Linux can replace QNX. [P]

### 4.4 Device driver contract

```
driver : Code[ mmio : Regs R, irq : Flow- Irq, dma : DmaPool, sup : Cap m Lifecycle ; ε ] 1

probe    : 1 → Guarantees
submit   : Kern[ε] C × segs × flows → Yield         -- the Queue capability of section 3.2
quiesce  : 1 → 1                                    -- no transfer outstanding on return

Guarantees = { stop    : MidStep | AtYield | ResetOnly
             , save    : Transparent | AtYield | None
             , protect : Hardware | Mediated | None
             , fault   : set of queues lost together }   -- from R1-E
```

Obligations:

1. **Registers are typed.** `Regs R` gives each register's width, rights and side effects. Only driver vaults map MMIO, because an unguarded or speculative load from a device register could have effects.
2. **DMA is bounded by hardware.** The driver sees device addresses from `dma` only. The SMMU enforces them. Without an SMMU the driver joins the trusted base.
3. **Memory returns only after quiescence.** Buffers under DMA belong to the driver. If a client cancels, the client continues and the buffer waits.
4. **Reset belongs to the supervisor.** After reset, the runtime resolves every slot in the `fault` set with `Broken`.
5. **A driver holds no client secrets beyond the data it carries.** One driver vault per secrecy class, or a device that separates them itself.

## 5. One example at three scales

A client asks a key-value service for a key range. The service streams rows through a filter on an accelerator. The client reads the survivors.

```
client(kv : Cap ρ (Range ⇒ Flow- Row), r) =
  let f = call kv r in
  match await f with
  | inl rows → fold rows ...                 -- pop until closed
  | inr e    → on_fail e                     -- unreachable when ρ = 0

service(kv, gpu, pred) = loop
  let (r, h)     = recv kv in
  let (out+,out-) = flow 4 in
  let raw = scan r in                        -- Seg of rows, already in the pool
  let k   = kern gpu (filter pred) raw out+ in
  resolve h out- ;                           -- reply first, stream afterwards
  await k                                    -- out+ moved into the kernel; if k fails
                                             -- the runtime closes it with a reason
```

```
client        runtime(s)           service            driver / device
  | call(r) ---->|                    |                     |
  |   (fut t)    |-- (r, tok t) ----->|                     |
  | await t      |                    |-- kern filter ----->| launch
  |              |<- resolve t, out- -|                     |
  |<-- rows -----|                    |                     |
  | pop -------->|<=============== rows, up to credit 4 ====| push, push
  |<== row ======|--- credit +1 --------------------------->|
  | ...          |                    |<-- Finished --------| yield / end
  |<-- closed ---|<-- close(Ok) ------|                     |
```

| | In one vault | Across vaults | Across machines |
|---|---|---|---|
| Call | table lookup, slot, stack switch | ring entry or `MsgSend`, then the same rules | encoded message with identity `(slot, generation, epoch)` |
| Range argument | shared by reference | copied, or a shared mapping | copied |
| Row stream | pool references | read-only shared ring | numbered blocks; credit in the acknowledgements |
| Filter code | already resident, by hash | same | sent by hash; fetched if missing; rechecked by V1 and compiled locally |
| Client death | `KILL`, flow closed | same, on process death | credit stops; a lease expires |
| Service death before reply | `Broken` | `Broken` | `Unknown`, unless the peer machine reports it |
| Possible duplicates | none | none | rejected by the cursor and generation |
| New code in the client | none | none | `Unknown` arm in `on_fail` |

At grade `0` the service is a handler and `scan` a local function; the driver call remains grade `m`. The body of `client` is the same at all three scales, and `on_fail` is not. Moving `pred` to the machine that holds the data is usually the most valuable optimisation, and needs only code shipping, not encode-time specialisation (R1-D).

## 6. Failure model

| Event | In a vault or on one machine | Across machines |
|---|---|---|
| **Cell crash** (trap, bad type, budget) | `KILL`. Waiters get `Broken` or `NotStarted`. Other cells unaffected. | The peer runtime reports `Broken`. |
| **Vault crash** | All its cells die together. Peers learn from the host kernel. | Session breaks; pending calls become `Unknown`. |
| **Loss** | does not occur | Same bytes resent under the same identity |
| **Duplication** | does not occur | The generation or cursor rejects it. Repeated *execution* is prevented only if the server commits its record with the effect (R1-B, R1-F). |
| **Partition** | does not occur | `Unknown` after the deadline. The caller may query the server's record later. |
| **Cancellation** | Immediate for the caller. The server sees `cancelled` and later gets `Stale`. | Best effort; the outcome stays `Unknown`. |
| **Revocation** | Clear one table entry. The next use returns `Refused`; calls already received continue. Sealed data already delivered cannot be recalled. | The proxy entry is cleared; effective when the message arrives. |
| **Device reset** | Slots in the fault set get `Broken`, flows close. Memory returns after confirmed quiescence. | as for the service |
| **Runtime bug** | The vault is lost. | as for a vault crash |

`Broken` does not hide that the effect may have happened. It adds only that the callee can no longer act.

**Weak point.** One fault in a vault's C runtime kills every cell in it. A process-per-component design loses one component. Vaults should be kept to a size whose joint loss is acceptable.

## 7. Security model

### 7.1 Speculative execution, directly

**The facts.**

- V8's engineers concluded in 2019 that speculative vulnerabilities on current hardware "defeat all language-enforced confidentiality". They described a well-typed procedure that reads any address in its process, and moved Chrome to process isolation. [E]
- Fences at every branch cost V8 about 2.8x. For variant 4 they wrote that it "defeats everything we could think of". [E]
- In August 2026, researchers used production Cloudflare Workers to read a token from another isolate **in the same process**, at 12 bits per second with over 99% accuracy, using *remote* timers. Removing local clocks did not stop it. [E]
- Cloudflare's response included memory protection keys, which are hardware. The paper says keys alone blocked about 92% of cross-isolate accesses, and concludes that hardware-enforced isolation is the most effective defence. [E]
- Swivel's deterministic WebAssembly hardening costs 47% (geometric mean, SPEC 2006). Its cheap variants only make one attack class harder. [E]
- Arm states that software-enforced boundaries within one exception level may be affected, and gives a masked-load sequence using `CSDB` for variant 1. Arm "strongly recommends" that only trusted parties supply eBPF code. [E]

**The conclusion.** The strong form of this design, "types are the protection boundary", is **false for secrecy** on the owner's hardware. I drop that claim instead of adding partial mitigations.

> **Read axiom.** Assume every cell can read every byte mapped in its vault, at some low rate, without detection.

Everything else must hold when the axiom is true. The consequences are concrete:

1. **Integrity survives.** Transient execution can leak but does not commit writes, so I1 to I5 do not depend on speculation. [E in principle; hardware faults such as Rowhammer are outside the model]
2. **Capabilities must be table entries, never secret numbers.** A leaked index is useless in another cell. A leaked password-style token *is* the authority. So persistent tokens, session keys and signing keys live only in the **keeper vault**, and cells use them through ordinary capabilities.
3. **Placement is a secrecy decision.** Two cells may share a vault only if *each* is allowed to read all data the other handles. This check is made by the supervisor from declared classes.
4. **Load guards and timer removal are not needed for safety**, which is why V2 can be small and cheap.
5. **Compiler bugs that misdirect loads cost nothing extra**, since those reads were already assumed possible.

**What this costs the position.** Two companies' data, two browser sites or an untrusted plug-in beside a password store need separate vaults. In a multi-tenant host, cells give *no* isolation benefit between tenants, only within one. If most boundaries are of that kind, this design collapses into Design 1 with a nicer language. Section 13 tests it.

### 7.2 Between vaults

Separate address spaces are much stronger, not perfect. Arm notes that `FEAT_CSV2` filters branch prediction by hardware context but does not stop Spectre-BHB, which uses shared history [E]. Cache timing also crosses processes. seL4 research closed most tested on-core channels by flushing and colouring, at about 27 to 31 µs per switch on Arm [E]. QNX's kernel is closed, so I do not claim this here. A partial substitute is to pin high-secrecy vaults to their own cores. [P]

### 7.3 Threat model

| Attacker | Defence | Residual |
|---|---|---|
| Hostile IR | V1, V2, own table, budget, vault by class | reads its vault; can exhaust its own budget |
| Hostile network peer | message validation, keeper-held session | `Unknown`; traffic analysis |
| Hostile native code | native vault, one proxy cell | host kernel bugs |
| Hostile device | SMMU, reset | everything the SMMU does not cover |
| Compiler bug | V2 | wrong results; malformed messages (section 2.3) |

Out of scope: physical attacks, QNX kernel bugs, power and electromagnetic channels, and denial of service through shared caches or memory bandwidth.

### 7.4 Mobile code

Arrival takes six steps, and native code is **never** accepted:

1. Bound sizes, then check hashes. A hash proves identity, not safety.
2. V1 checks types, effects and linearity.
3. The receiver fills imports `Ψ` from what it chooses to grant.
4. The supervisor picks the vault. **Code of unknown origin gets a fresh vault, holding only data that its sender may see.**
5. Compile locally, or start in the interpreter.
6. V2 checks the result. Budgets start.

| | |
|---|---|
| **Moves** | code by hash, immutable data, closures whose captures are all mobile, `Tok` (as a right to answer, with its holder recorded) |
| **Becomes a remote reference** | capabilities, mutable objects, device queues, producer or consumer ends of flows |
| **Moves only as a whole, on request** | a quiescent cell: frozen as canonical frames, with a durable ownership record (R1-C section 4.4) |
| **Refused** | builders, `Fut`, raw closures, MMIO and DMA capabilities, keeper entries, native code, data whose class forbids the destination |

## 8. Collection, versioning, debugging

**Garbage collection.**

- *In a cell:* any precise collector. It is untrusted for isolation, because V2 confines it too. No global pauses.
- *In a vault:* reference counts on sealed segments, dropped in bulk at `KILL`. Segments cannot form cycles, being immutable and built before sealing.
- *Between machines:* reference listing with leases. A partition longer than the lease breaks a live reference, reported as `Refused`.
- *Not solved:* capability cycles between cells. They are ended by the supervisor that owns both cells, or leak until then.

**Versioning.**

- Code groups are named by hash. Hashes are not visible to programs as values, as R1-D requires.
- An upgrade starts a new cell, runs a declared total `migrate : State₁ → State₂` at a quiet point, and repoints the port. Clients keep their capabilities.
- If `migrate` is absent, the old cell runs until drained.
- A vulnerable code hash can be revoked, which kills the cells that use it. That is safe under I4 but loses uncommitted work.
- **The IR itself is a compatibility promise.** The instruction set is versioned, and V1 must accept old versions or have a translator.

**Debugging.** This is the clearest advantage of the position. [P]

- A cell is single-threaded with fixed arithmetic and gets all outside input through the runtime. Logging those inputs allows exact replay in the interpreter, on any machine.
- Slots record who waits for whom, so a stack trace can cross cells and vaults.
- The runtime can list every token a cell holds, so "why is this hung?" has a direct answer.
- Not covered: races inside the C runtime, device behaviour, and timing.

## 9. Data placement and performance

**What is controllable.**

- *Between cells on one core:* almost everything stays warm. There is no address-space switch, and messages are shared by reference after one copy.
- *On CPUs:* sizes and neighbours, not residency (R1-E). A cell declares a working-set target, and the scheduler keeps communicating cells on one core. Cache partitioning needs kernel support that I could not confirm for QNX 8.0.
- *On SRAM machines:* placement is a hard limit in the kernel's type.
- *Heap layout:* the collector compacts, which helps locality but makes placement less predictable.

**Measured here** (one shared x86-64 VM, 2.1 GHz Xeon, GCC `-O2`, median of 21, run twice; Linux processes over a socket pair, **not** QNX or AArch64):

| Round trip, payload each way | Cell to cell | Process, same core | Process, other core |
|---|---|---|---|
| 64 B | 30 ns | about 3,200 ns | about 23,000 ns |
| 4 KiB | 84 ns | about 3,700 ns | 26,000 to 30,000 ns |
| 64 KiB | about 3,000 ns | about 12,900 ns | about 64,000 ns |

The cell path is a table check, slot generation check, two copies and two stack switches. The comparison **flatters cells**: Linux sockets are a slow form of IPC. The advantage also shrinks with size.

| Extra cost of guards, three array loops | Pointer chase | Histogram | Shell sort |
|---|---|---|---|
| Mask stores only | 1.00x | 1.00 to 1.06x | 0.96 to 0.97x |
| Mask loads and stores | 1.11x | 1.00x | 1.06x |
| Bounds check | 0.99x | 1.01 to 1.04x | 1.11x |
| Bounds check and fence on loads | 2.7x | 26 to 29x | 5.1x |

The last row is a crude worst case, but it shows why secrecy by fencing is not an option.

**Estimated call cost**

| Scale | Round trip | Basis |
|---|---|---|
| Same cell (`perform`) | tens of ns | OCaml 5: 5 ns perform, 11 ns resume, 23 ns to set up a handler fibre [E, Xeon] |
| Same vault | 20 to 100 ns | measured here; safeL4's call plus reply is 44 cycles on a Pi 3B+ [E] |
| Other vault, one machine | 1 to 5 µs on QNX | **guess**. seL4 MCS needs 881 cycles on a Cortex-A57 [E, R1-A] |
| Other machine | 10 to 500 µs plus transfer | **guess** |
| Accelerator launch | 5 to 100 µs | **guess**; batch accordingly |

**When does it pay?** Compare with the *same* language using one process per component. Let `W` be cycles of work per call and `X` the cycles a hardware crossing adds. The time saved is about `X/W`:

- with `X ≈ 881` (fast seL4 IPC), saving 20% needs `W` below about 4,400 cycles, or roughly 2 µs of work;
- above about 17,000 cycles per call, the saving is 5% or less.

So **this design matters only for fine-grained systems.** Against C, slower generated code can cancel the gain: Dis ran 30 to 50% slower than C, while Singularity's checks cost under 5% [E]. My guess is 2 to 5x slower than C for the first compiler, and 1.2 to 1.5x after sustained work. [S]

**Kernels.** Bounds checks inserted into GPU code cost 4 to 12% in Guardian [E]. Typed indexing removes some of them. [P]

## 10. Bootstrap path

| Stage | Work | Exit criterion |
|---|---|---|
| **0. Facts about the board** | Test rcvid reuse (R1-A step 1), 4 GiB region reservation, register reservation, executable mappings without write access, SMMU presence | A written answer to each. If regions or mappings fail, change hosts before writing more. |
| **1. Core and interpreter** | IR specification, C interpreter, V1 in C; x86-64 Linux and QNX AArch64 | Same traces on both for the whole test suite; mutated IR never crashes V1 in 10⁷ cases |
| **2. One vault** | Runtime: tables, slots, flows, `KILL` | I3 and I4 hold when a cell is killed at every step of 1,000 random schedules |
| **3. First native code** | IR to C to assembly, with an LFI-style rewriter; V2 | V2 accepts all compiler output and rejects every seeded violation; overhead against unguarded code under 5% |
| **4. Several vaults and a driver** | `MsgSend` and ring transport; a simple network driver; keeper | The section 5 example runs unchanged in one vault and in three |
| **5. Network** | Sessions, cursors, leases, code by hash (Qnet is discontinued, so this must be built) | Fault enumeration as in R1-F section 6 shows no duplicated internal effect |
| **6. Compiler in Core** | Native AArch64 back end written in Core IR's surface language, running under the interpreter | It compiles the test suite, and V2 accepts the output |
| **7. Self-hosting** | The compiler compiles itself on the QNX board | **Two successive generations are byte-identical**, and the interpreter-run compiler gives the same bytes |
| **8. Accelerator** | `Kern` back end for one device | The filter example runs with yield and reset; results equal the CPU version |
| **9. Shrink the base** | Rewrite V1 in Core, prove store-only V2, port the runtime to a second host | The old and new V1 agree on the full corpus; one non-QNX host passes stages 2 to 5 |

The interpreter is kept permanently as the second path that checks the compiler. It can itself be compiled through the rewriter and run inside a cell region, so it stays outside the trusted base. The C compiler and QNX toolchain remain trusted seeds: **stage 7 self-hosts the language, not the whole system.** Camlboot suggests an independent bootstrap interpreter is months of work, not years [P, from R1-D].

## 11. The owner's seven goals

| Goal | Status | Reason |
|---|---|---|
| 1. Small C core, few strict primitives | **Partly** | Seven primitives with stated invariants. But the core includes a closed kernel, a C runtime and two checkers, and isolation is mostly not the kernel's job. |
| 2. Heterogeneous devices as peers | **Partly** | One IR, one driver contract, kernels as typed code. Devices are served by a CPU driver cell, so they are not true peers. |
| 3. Lambda-calculus model, self-hosted compiler | **Met** by design | This is the design's centre. |
| 4. Streams of live objects | **Met**, with visible failure | `Flow` carries data, code and capabilities. Remote ends break with the session. |
| 5. Computation in serialisation | **Mostly dropped** | Kept as a library: closed-code rewriting before the bytes are frozen. The default is code by hash plus data, as R1-D advises. |
| 6. Cache and SRAM as working medium | **Partly** | Hard on SRAM devices, a hint on CPUs. A garbage-collected heap works against it. |
| 7. Durable points | **Partly** | `commit` and `migrate` are explicit. They are a service, not the organising idea. Design 3 should do this better. |

## 12. Novelty

I found no single new mechanism. My searches were short, so "not found" is weak evidence.

| Element | Closest prior work | Exact difference |
|---|---|---|
| Language-isolated components with revocable capabilities on AArch64 | **safeL4** (Oct 2026) | It trusts the Rust compiler and shares the kernel's privilege level. Here the compiler is checked by V2, code is portable IR, and the boundary is defined not to include secrecy. |
| Giving up read isolation to simplify the machine-code checker | **LFI**, which already offers a mode without load isolation; MMU-optional domains in **Singularity** | LFI presents it as fault isolation. Here it follows from the read axiom, which also decides placement, token storage and capability form. |
| Placement by secrecy class | **Chrome site isolation**, **Cloudflare cordons** | Those group code by site or trust level. Here the rule is mutual permission to read, checked by a supervisor. The idea is close; I claim only the formulation. |
| Checking IR and machine code separately | **Verve**, proof-carrying and typed-assembly work (the latter two not opened) | Verve type-checks the machine code. V2 checks only stores and jumps, which is weaker but far smaller. |
| Kill at any instruction without unwinding | **RedLeaf** and **Singularity** heaps freed whole; **Mach** send-once notification | Obligations are affine tokens in a runtime table, so each waiter gets a typed outcome. |
| One failure type for all calls on a machine | R1-B's grades, **MAGπ** | Vault placement can change without changing types. |

The most defensible contribution is the combination: **a language-based system designed on the assumption that Spectre always wins.** [P]

## 13. Three experiments that could kill it

### X1. Does fine-grained, same-class crossing exist? (under one week)

- **Setup.** Three existing multi-component programs with source, chosen before measuring: for example a web service with cache and database, a message broker with plug-ins, and a desktop application that uses several local services.
- **Steps.** Label each component with the data it may read. Trace every cross-component call with its class pair and the CPU time between calls. On the QNX board, measure the `MsgSend` round trip at 64 B and 4 KiB, and a port of the cell benchmark above. Compute the predicted saving as same-class calls × (process cost − cell cost) / total CPU time.
- **Wrong if** the predicted saving is under 10% in at least two of three programs, **or** under half of the crossings are between components of one class.
- **My expectation:** the first condition is a real danger, since these programs were built for expensive crossings. If the owner wants finer components than exist today, one program should be split further and measured again, and reported separately.

### X2. Is confinement real without trusting the compiler? (three to five weeks)

- **Setup.** Stage 3 prototype on AArch64: runtime, store-only V2, eight C kernels passed through a rewriter.
- **Steps.** Mutate accepted machine code 10⁷ times and re-run V2, then execute whatever it accepts. Kill cells at random instructions, including in runtime calls. Checksum all other regions and compare every slot with a model of section 3.3.
- **Wrong if** any accepted program changes memory outside its region, any slot is lost or resolved twice, guard overhead exceeds 5% (geometric mean), or V2 with its decoder needs more than 5,000 lines.

### X3. Does the secrecy boundary hold where I put it? (about four weeks)

- **Setup.** The owner's board. An attacker cell in V1-accepted IR, with a remote timer. A known 128-bit value in (a) another cell of the same vault, (b) another vault on the same core, (c) the keeper vault on its own core.
- **Steps.** Build variant 1 and type-confusion gadgets for (a). Then try the same, plus branch-history training and cache probing, on (b) and (c), with a fixed effort limit.
- **Wrong if** the value is recovered in (b) or (c) at better than one bit per minute. Process separation on this host would then be too weak to carry the claims moved onto it.
- **If (a) also fails,** the read axiom is pessimistic for this core. That does not kill the design, but it removes one reason for its shape. Failing to find an attack proves nothing about safety.

## 14. Sources

Web pages were read through a tool that returns extracts, so "part" means extracts, not a full reading. Check quotations against the originals before reuse.

**Opened for this design**

| Source | Status |
|---|---|
| https://arxiv.org/abs/1902.05178 and /pdf/1902.05178 (Spectre is here to stay) | opened (abstract; part) |
| https://blog.cloudflare.com/revisiting-spectre-attacks-on-workers/ | opened (part) |
| https://arxiv.org/pdf/2608.17043 (Remote-Timer-as-a-Service) | opened (part) |
| https://developers.cloudflare.com/workers/reference/security-model/ | opened (part: Spectre section) |
| https://arxiv.org/pdf/2102.12730 (Swivel) | opened (part) |
| https://documentation-service.arm.com/static/61f904cafa8173727a1b7286 (Arm, Cache Speculation Side-channels v2.5) | opened (part) |
| https://documentation-service.arm.com/static/6582fe1db52744113be61756 (Arm, Spectre-BHB) | opened (part) |
| https://arxiv.org/pdf/1810.05345 (Time Protection) | opened (part) |
| https://osv.dev/vulnerability/CVE-2026-34971 (Cranelift aarch64) | opened (part) |
| https://www.scs.stanford.edu/~zyedidia/docs/papers/lfi.pdf (LFI) | opened (part) |
| https://arxiv.org/html/2508.15898v1 (LFI verifier verification) | opened (part) |
| https://arxiv.org/pdf/2610.35999 (safeL4) | opened (part) |
| https://pdos.csail.mit.edu/6.828/2024/readings/redleaf.pdf (RedLeaf) | opened (part) |
| https://par.nsf.gov/servlets/purl/10250904 (Theseus) | opened (part) |
| https://research.cs.wisc.edu/areas/os/Seminar/papers/Deconstructing_Process_Isolation_final.pdf | opened (part) |
| https://pdos.csail.mit.edu/6.828/2008/readings/hunt07singularity.pdf (Singularity) | opened (part) |
| https://cacm.acm.org/research/safe-to-the-last-instruction (Verve) | opened (part) |
| https://www.cs.columbia.edu/~nieh/teaching/e6118_s00/papers/p267-bershad.pdf (SPIN) | opened (part) |
| https://www.inferno-os.org/inferno/papers/hotchips.pdf (Dis) | opened (part) |
| https://joeduffyblog.com/2015/12/19/safe-native-code, /2015/11/10/objects-as-secure-capabilities/, /2015/11/03/a-tale-of-three-safeties/ (Midori) | opened (part) |
| https://www.arxiv.org/pdf/2401.09290 (Guardian) | opened (part) |
| https://arxiv.org/pdf/2104.00250 (OCaml effect handlers) | opened (part: measurements) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/abilities_reference.html | opened (part) |

**Relied on through Round 1, not reopened:** QNX message-passing pages, seL4 source and performance page, M3, Mach (R1-A); MAGπ (R1-B); canonical frames and the ownership ledger (R1-C); Camlboot (R1-D); device guarantees (R1-E); the durable cell and commit rules (R1-F); Qnet's status (Citation check).

**Unverified**

- Why Midori ended. The pages I read do not say.
- Whether QNX 8.0 allows many 4 GiB reservations, leaves LFI's reserved registers free, and accepts shared-memory objects under `prot_exec`. Stage 0 checks these.
- Arm's permission overlays could give key-based isolation inside a vault, as Cloudflare does on x86. I found no evidence that the owner's board or QNX supports them, so the design does not use them.
- The benchmark sources are scratch files, `/tmp/d2/b.c` and `/tmp/d2/g.c`, and will not persist unless copied. Nothing was run on QNX or AArch64.
