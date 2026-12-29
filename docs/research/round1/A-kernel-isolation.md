# Branch A: Kernel and isolation

## 1. Summary

- **Verdict: the thesis survives only in a weakened form.** What the three scales share is an *affine right to resume a suspended caller*, not a continuation. In IPC the continuation stays in the caller's domain and other parties can destroy or interrupt it. An effect handler owns its continuation.
- No kernel I examined provides the ideal object. QNX lets a server veto a client's cancellation. seL4 MCS drops callers silently, and a copied reply cap can reach a later caller. Zircon matches replies by an integer. EROS and Mach came closest decades ago.
- A QNX rcvid is a one-shot resume right **plus** a many-use borrow of the caller's buffers. These must be separate concepts with linked lifetimes.
- The main semantic difference between local and remote is what a failure tells you: a kernel can *prove* that a call can no longer be answered; a network endpoint cannot.
- I propose six kernel objects: Domain, Budget, Port, Once, Signal, Region.
- **QNX is the wrong base for the core, and a good first host for a prototype.** seL4 is the better base, but its reply objects probably need two changes (generations, notify on drop), which would leave its current proofs.

## 2. Key prior work

| Work | Relevance |
|---|---|
| [EROS](https://www.princeton.edu/~rblee/ELE572Papers/Fall04Readings/Eros.pdf) (SOSP 1999) | Resume capabilities represent the caller's continuation. Invoking any copy consumes all copies, giving an "at most once" reply. Closest prior work to half the thesis. |
| [Mach `mach_msg`](https://opensource.apple.com/source/xnu/xnu-344/osfmk/man/mach_msg.html) | Each send-once right guarantees the receipt of one message; destroying it unused yields a notification. |
| [Mach continuations](https://www.cs.cmu.edu/afs/cs/project/mach/public/www/doc/abstracts/threadmgnt.html) | Continuations inside the kernel: 85% less space per thread, 14% faster cross-address-space RPC. |
| [seL4 manual source](https://github.com/seL4/seL4/blob/master/manual/parts/ipc.tex), [reply.c](https://github.com/seL4/seL4/blob/master/src/object/reply.c) | Reply capabilities, reply objects, donation of scheduling contexts. |
| [Scheduling-context capabilities](https://sel4.systems/Research/pdfs/scheduling-context-capabilities.pdf) | CPU time as a capability; passive servers. |
| [QNX 8.0 MsgReceive](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html), [MsgReply](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreply.html) | Reference semantics for rcvid. |
| [Zircon channel_call](https://fuchsia.googlesource.com/fuchsia/+/5e786c3/docs/reference/syscalls/channel_call.md) | Call built on asynchronous channels. |
| [Barrelfish](https://pdos.csail.mit.edu/6.828/2010/readings/barrelfish_sosp09.pdf) | Cores as a distributed system; split-phase messages; two-phase commit for capability retyping. |
| [Exokernel](https://pdos.csail.mit.edu/6.1810/2019/readings/engler95exokernel.pdf) | Secure bindings, visible revocation, abort protocol. |
| [M3](https://vodafone-chair.org/pbls/gerhard-fettweis/M3_A_HardwareOperating-System_Co-Design_to_Tame_Heterogeneous_Manycores.pdf) | Heterogeneous processing elements as peers behind a uniform hardware communication unit. |
| [Unikernels](https://sites.cs.ucsb.edu/~rich/class/cs270/papers/unikernel.pdf) | One sealed address space; the hypervisor is the unit of isolation. |
| [CuriOS](https://www.usenix.org/legacy/events/osdi08/tech/full_papers/david/david_html/index.html) | What happens to client state when a microkernel server restarts. |
| [OCaml 5.2 effects](https://ocaml.org/manual/5.2/effects.html) | The in-process comparison point. |

## 3. Established, plausible, speculative

### 3.1 What QNX 8.0 actually does

**State sequence.** [E] `MsgSend` makes the client SEND-blocked, or directly REPLY-blocked if a receiver is waiting. `MsgReceive` returns an rcvid. `MsgReply` makes the client READY and never blocks.

**rcvid contents and lifetime.** [E] An rcvid encodes the sending thread, the server connection ID (scoid), the channel ID (chid) and "an iterator to prevent the use of stale rcvids". In 8.0 `rcvid_t` is a 64-bit signed type. It is usable while the client is REPLY-blocked on that channel; afterwards `MsgReply` returns `ESRCH`.

- **Documentation conflict.** The 8.0 "Getting Started" page describes a second message arriving with the *same* receive ID after an unblock, so that a late reply answers the wrong request. The 8.0 `MsgReceive` page describes an iterator against exactly this. [E that both texts exist.] The first may be older text, or the iterator may be small enough to wrap. [S] The owner's machine can settle it (section 6, step 1).

**Who may reply.** [E] "Any thread in the receiving process", and only once per receive. The documentation describes no way to give the right to another process, so an rcvid is a process-local name, not a capability. [P: the absence of a mechanism is my reading of the pages opened.]

**Intermediate use.** [E] `MsgRead` and `MsgWrite` take the rcvid and copy from or to the blocked client's address space any number of times without unblocking it.

**Unblock and timeout.** This is the most surprising part.

| Event | Without `_NTO_CHF_UNBLOCK` | With `_NTO_CHF_UNBLOCK` |
|---|---|---|
| Signal or `TimerTimeout` while SEND-blocked | Client returns `EINTR` or `ETIMEDOUT` | Same; the server has not received the message |
| Same, while REPLY-blocked | Client returns; the server "has no idea" | Client **stays blocked**. The server gets a pulse and must reply or error |
| Client terminates while REPLY-blocked | Not described in the pages I opened | The server gets a chance to clean up; a client left REPLY-blocked is "expected behavior" if the server never handles it |

All [E]. The consequence is that a client's timeout is *not* a guarantee: a bad server can hold it indefinitely. QNX ships a [`server-monitor`](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/server-monitor.html) utility that signals servers (up to SIGKILL) or reboots the system when they ignore unblock pulses.

The race between a reply and an unblock pulse cannot be solved by a flag in the server. The kernel must hold it (`_NTO_MI_UNBLOCK_REQ`, read through `MsgInfo`). [E]

**Server death.** [E] A SEND- or REPLY-blocked client gets `ESRCH`. One error covers both, so the client cannot tell "never received" from "received and perhaps acted upon". The `coid` remains until detached.

**Priority.** [E] The server inherits the client's priority on receive, and keeps it after the reply until another receive or an explicit change. The adaptive partitioning scheduler is discontinued in 8.0. I found no QNX 8.0 object equivalent to a transferable CPU budget.

**Pulses.** Small non-blocking messages that arrive on the same channel and take no reply (from memory, unverified in this session). They are normally allocated from a global pool, though a channel can have a private one. [E] `MsgDeliverEvent` lets a server notify a client that has registered the event.

**Shared memory.** [E] `shm_create_handle(pid, ...)` makes a handle usable once and only by the named process. Objects can be anonymous, sealed and revocable (`SHMCTL_REVOCABLE`, `shm_revoke`). This is the most capability-like part of QNX. By contrast, a channel is addressed by `pid` and `chid`, and access is controlled by a private flag, an ability and security policy, not by holding a reference.

### 3.2 What seL4 actually does

**Without MCS.** [E] `seL4_Call` creates a reply capability pointing to the caller's thread, independent of the endpoint. It cannot be copied (derivation fails), but can be saved and moved. Replying cannot block. If the caller is destroyed or suspended, the kernel deletes the reply capability.

**With MCS.** [E] The server supplies a reply *object* to `Recv`. It records the blocked caller and tracks the donated scheduling context: a passive server runs on its client's budget, which returns with the reply.

I read the master source (commit `8ba0f98`) and found three behaviours that matter here:

1. **Silent drop.** [E, source] Deleting the last capability to an in-use reply object calls `reply_remove`, then `reply_unlink`, which sets the caller to `ThreadState_Inactive`. The caller gets its scheduling context back but no message, and does not run again unless someone resumes it. The non-MCS manual text says likewise that a call without grant rights leaves the caller suspended.
2. **Silent replacement.** [E, source] Receiving with a reply object still bound to another caller cancels that caller (`cancelIPC`), again leaving it inactive.
3. **Handle aliasing.** [E, source; P that it is exploitable in real designs] `doReplyTransfer` checks only that the object currently holds a caller blocked on reply. It does not check *which call* the invoker had in mind. In MCS the `deriveCap` switch has no reply case, so reply caps fall through to the copyable default. A holder of an old copy can therefore resume a *later* caller. A small explicit-state model of this rule finds the trace in four steps:

   ```
   recv call0 ; D replies call0 ; recv call1 ; S replies for call0 -> resumes client1
   ```

   With a generation number in the handle, the same model (32 states) has no violation. This was a model, not a run of the kernel. seL4 leaves this to server design, so it is not a kernel bug. It does mean **an MCS reply cap is one-shot per binding, not per capability.**

**Failure and cancellation.** [E] There is no timeout argument to `seL4_Call`. The manual states that a call is "an inherently trusted operation as the server could never reply". Timeout faults act on budget exhaustion, and a handler may reply with an error on the server's behalf.

**Verification.** [E] AArch64 has proofs to C level without MCS and explicitly with **no SMMU**. MCS proofs are complete for one RISC-V configuration and in progress for AArch64. SMP is unverified.

### 3.3 The reply handle compared

| Property | QNX 8.0 rcvid | seL4 non-MCS | seL4 MCS | Zircon txid | EROS resume cap | Mach send-once | OCaml 5 `k` |
|---|---|---|---|---|---|---|---|
| What it is | Integer naming a blocked thread | Kernel cap to the thread | Cap to a reusable object | Integer in the message, plus a channel handle | Cap to the process | Port right | Heap value, the stack itself |
| Who may use it | Any thread of the receiving process | Holder | Any holder of a copy | Anyone able to write the peer endpoint | Any holder | Holder | Any code with the value |
| Transferable to another domain | No | Move | Yes | Only with the whole channel | Yes | Move | Not between processes |
| Copyable | Name yes, use no | No | Yes | Yes (a number) | Yes; one use consumes all | No | Reference yes, use no |
| Second use | `ESRCH` | Cap is gone | Silent no-op, **or hits the next caller** | Queued as an ordinary message | Prevented | Right is gone | `Continuation_already_resumed` |
| Dropped unused | Client stays blocked | Caller stays blocked (P) | Caller made inactive, silently | Caller waits until its deadline or closure | Not found | **Caller side is notified** | Leaks |
| Caller abandons | Server may veto | Kernel destroys the cap | Kernel unlinks the object | Caller leaves; a late reply is queued | Not found | Reply port may be destroyed | Not possible from outside |
| Server dies | `ESRCH` | Caps are destroyed; no message (P) | As "dropped" when the last cap goes | `ZX_ERR_PEER_CLOSED` | Not found | Notification | Exception, if the handler code raises |
| Extra powers | Read and write caller buffers | Optional cap transfer | Cap transfer, returns CPU budget | None | Cap transfer | One message | Resume with value **or exception** |

[E] unless marked (P). "Not found" means I did not find it in the text I opened.

Other systems:

- **Barrelfish** [E]: across cores, messages are cache-line sized and split-phase; the sender continues. The paper describes no kernel reply handle, so the waiting continuation is entirely user-level.
- **Exokernel (Aegis)** [E]: the kernel offers protected control transfer. A synchronous transfer donates the current and future time slices. "Reply" is just another transfer, so there is no one-shot guarantee in the kernel.
- **M3** [E]: reply information sits in the message header in the receiver's ring buffer, which software must not be able to modify; credits limit outstanding messages. This is the nearest existing design to a reply right enforced in hardware for non-CPU peers.
- **Unikernels** [E]: no processes inside; isolation is the hypervisor's. They have no reply handle because they removed the boundary. They suit *packaging* a domain, not replacing the kernel.

### 3.4 What this says about the thesis

**Holds.** [P] The common core is: `suspend; publish an affine right; someone resolves it`. EROS states the correspondence itself: its resume capability makes the caller's continuation explicit. The idea is prior art.

**Breaks, in four places:**

1. **Ownership.** [E] In OCaml the handler *has* the continuation. In IPC the server has only the right to resume; the state remains in the client. One consequence is that moving a reply right between machines is small, while moving a continuation means moving a stack, its code and its references. The two must be different types.
2. **Interruption.** [E] A blocked client can be killed, signalled or timed out. The core calculus needs asynchronous cancellation, which ordinary one-shot handlers do not have. Without it, the unblock race in section 3.1 is inexpressible.
3. **Borrowed memory.** [E] `MsgRead` and `MsgWrite` work *because* the client is stopped. In-process this is ordinary aliasing; over a network it is not available. QNX's veto is probably explained by this: releasing a client while a server is still writing to its buffer would be unsafe. [P]
4. **Knowledge after failure.** [P] See section 4.4.

## 4. Proposed architecture

### 4.1 Six kernel objects

| Object | Meaning | CPU realisation | Device realisation |
|---|---|---|---|
| **Domain** | Protection context: address map plus capability table | Page tables | SMMU context plus queue ownership |
| **Budget** | Right to consume a resource over a period | Scheduling context | Command slots or credits (not preemptible time) |
| **Port** | Where calls are received | Endpoint | Submission queue served by a driver, or hardware |
| **Once** | Affine right to resolve one call | Generational reply object | Completion record |
| **Signal** | Idempotent sticky bits; no payload | Notification | Interrupt, doorbell |
| **Region** | Memory with rights, revocable, lendable | Frames | DMA window, device SRAM, MMIO |

A thread is a Domain's schedulable activation: registers plus a bound or borrowed Budget. It adds a mechanism but no new authority.

- **Process** = Domain + CPU Budget + Regions + Ports.
- **Driver** = process + MMIO Region + interrupt Signal + authority to lend Regions into a device Domain. Nothing else is special.
- **Accelerator kernel** = code Region + argument Regions + one `submit` that yields a Once for completion. Its *interior* is opaque to the kernel.

Is six minimal? One can encode Signal as a Port with a bounded queue, but then interrupt delivery needs allocation or can block. One can encode Once as a fresh Port, as Mach nearly does, but then uniqueness and drop detection become conventions. I kept both separate because their invariants differ. [P]

### 4.2 Interfaces

```
call    : Port<A,B> * A * Lend[] * Deadline  -> Outcome<B>
recv    : Port<A,B>                          -> (A, Once<B>, Borrow[])
reply   : Once<B> * B                        -> Ok | Stale          -- consumes, never blocks
fail    : Once<B> * Err                      -> Ok | Stale          -- consumes
move    : Once<B> * Port<..>                 -> ()                  -- transfer; never copy
cancelled : Once<B>                          -> bool                -- also raised as a Signal

lend    : Region * rights * range            -> Lend                -- scoped to one Once
grant   : Region * Domain * rights           -> Region'             -- outlives calls
revoke  : Region                             -> ()                  -- returns when quiesced
signal  : Signal * bits -> () ;  wait : Signal -> bits

Outcome<B> = Ok B
           | Failed Err            -- callee chose to fail
           | NotDelivered          -- never received; no effect; safe to retry
           | Broken                -- received, then resolution became impossible;
                                   -- effects unknown, but no answer can ever arrive
           | Abandoned             -- caller gave up after delivery; same knowledge as Broken
```

`Once` is a kernel object with a generation number. A handle is `(object, generation)`. `Port`, `Once` and `Region` are named only through a Domain's capability table, never by a global number.

### 4.3 Transitions and invariants

```
           call                recv                 reply/fail
 READY ----------> QUEUED ------------> HELD(g) ---------------> READY  Ok/Failed
                     |                    |
        deadline or  |                    | holder dies / drops Once ---> READY  Broken
        port closed  |                    |
                     v                    | deadline / cancel
              READY NotDelivered          v
                                     DRAINING(g+1) --quiesced--> READY  Abandoned
                                     (borrows being revoked;
                                      late reply gets Stale)
```

All arrows out of HELD compete for one atomic change of the generation.

- **I1 Unique resolution.** For each call, exactly one of reply, fail, break or abandon takes effect.
- **I2 No misdirection.** A handle of generation *g* cannot affect a call of generation *g' ≠ g*.
- **I3 No silent loss.** While the kernel runs, destroying a Once resolves its caller with `Broken`. (Mach has this; seL4 does not.)
- **I4 Scoped borrow.** A Borrow is valid only in HELD. The caller does not run until all its borrows are unmapped from CPU *and device* contexts.
- **I5 Caller-owned exit.** No server can prevent the move from HELD to DRAINING. The time in DRAINING depends only on kernel and device quiescence, never on server cooperation. (QNX lacks this.)
- **I6 Authority confinement.** A Domain gains capabilities only by creation from its own resources, by a message, or by a reply.
- **I7 Budget return.** A Budget lent with a call returns with its resolution, whichever arrow is taken.
- **I8 Accounting.** Every kernel object is charged to memory supplied by a Domain. No global pools.

I3 does not cover a server that stays alive and never replies; only deadlines do. "Exactly once" thus holds for *resolution*, not for useful answers.

**Data path.** Synchronous calls are for control. Bulk or streaming data uses a shared Region ring plus Signals. seL4's own guidance is to use IPC only for RPC-like invocation, not for bulk data, and to avoid it across cores. [E] Across cores, the binding should therefore be asynchronous underneath, with `call` built as send plus a wait on a Once. [P]

**Scheduling.** Budgets move only within a core, or between cores sharing a scheduler. Devices get credits because a running GPU or fixed-function job generally cannot be charged or preempted like a thread. [P]

### 4.4 Local versus remote: where the type must differ

A kernel is an authority over both ends. After `Broken` or `Abandoned` it guarantees that the reply can never arrive and that all lent memory is quiet. A network has no such authority, so a remote call needs one more outcome:

```
Remote outcome = Outcome<B> | Unknown   -- callee may still be running, may still act later
```

So `Local <: Remote` as an outcome type. A program written for Remote runs locally. A program written for Local cannot be moved to Remote without handling `Unknown`. The types also differ because `Lend` has no remote form: it must be refused, copied, or changed into a remote Region capability.

Tested against the lead's three falsification conditions:

1. *Rules cannot express failure*: true of plain one-shot handlers, repaired by adding cancellation and outcomes. [P]
2. *Everyone writes for the worst case*: avoided for `Unknown` and `Lend`. But even local callers must face `Broken`, because a server can die after acting. CuriOS documents that a crashed server's restart loses client state and affects every client using it. [E]
3. *Accelerator kernels are opaque*: **true from this angle.** The construct covers submission and completion only.

### 4.5 Is QNX the wrong base?

**For the core, yes.** [P, from E facts]

| Need | QNX 8.0 | seL4 |
|---|---|---|
| Transferable reply right | No | Yes |
| Caller-owned exit (I5) | No, by design of the unblock flag | Partly: a supervisor can suspend the caller; no call deadline |
| Drop detection (I3) | On server death only | No |
| Budget as a capability | No; APS discontinued | Yes, under MCS |
| Unforgeable references | Shared-memory handles only | Throughout |
| Kernel modifiable | No, closed source | Yes |
| Device isolation | SMMUMAN service | Exists, but outside the AArch64 proof |
| Drivers and tools on the owner's board | **Better** | Much less |

**For a prototype, no.** The semantics above can be emulated on QNX by a library. `Once` becomes a table entry `{rcvid, generation, state}`; cross-process transfer needs the receiving process to act as a proxy; `Region` maps to revocable shared-memory handles. I5 holds only against servers that use the library honestly.

**Recommendation.** Define the six objects as an interface with a conformance test. Run it first on QNX, then on seL4 MCS. Change seL4's reply object only if a user-level wrapper cannot meet the invariants. The two pull against each other: I2 is easy if reply caps are never copied, but catching a dead server's callers (I3) suggests a supervisor holding a second copy. Changing the kernel leaves the verified configurations. Nothing found here justifies writing a new kernel.

**Novelty.** The parts are old. Closest prior work is EROS (consumed resume caps), Mach (drop notification) and seL4 MCS (budget return). The difference I propose is the *combination*, especially tying borrowed memory, including device mappings, to the generation of a single reply right with a DRAINING state. I did not run a dedicated novelty search, so treat it as unconfirmed.

## 5. Strongest objection

**The design moves the hard problem into DRAINING and then calls it an invariant.**

I5 promises that a server cannot hold a caller. I4 promises that a caller does not run until lent memory is quiet. When memory has been lent to a device, both cannot hold in bounded time. A device may have transactions in flight, its firmware may ignore a stop request, and the only general remedy may be a device reset that destroys other clients' work. The veto has not been removed; it has passed from the server to the hardware. QNX is at least honest: it says the client waits until the server says it is safe.

Even with no device, revocation needs unmapping and TLB invalidation on every core that ran the server, on *every* call that lends memory. That is likely to cost far more than a fast IPC path. Engineers will then avoid `Lend`, use long-lived shared rings, and lose I4 exactly where performance matters. At that point `Once` is a small convenience over a ring with sequence numbers, which io-ring style interfaces already provide without a new kernel concept.

**The unification is also doubtful for the same reason.** If heavy traffic uses rings and Signals, the synchronous call is a control-plane feature. A theory that describes the control plane and not the data plane is not a theory of the whole system.

I consider the cost argument (second paragraph) the most likely way for this proposal to fail.

## 6. One cheap experiment that could kill it

**Question.** Is per-call lending with enforced revocation worth having, compared with copying?

**Setup.** The owner's existing QNX 8.0 AArch64 machine. Two processes, C only.

**Steps.**

1. *Semantics check (about 50 lines).* Channel without `_NTO_CHF_UNBLOCK`. Client sends, times out with `TimerTimeout`, and sends again from the same thread. A second server thread receives. Record both rcvids. Then reply with the **old** one. Repeat for 2^20 iterations and look for a repeated value. This settles the documentation conflict.
2. *Lend path.* The client creates a revocable, anonymous shared-memory object. Each call creates a handle for the server; the server maps it, touches every cache line and replies; the client revokes.
3. *Copy path.* The same work with `MsgSend`, and with `MsgRead` into a server buffer.
4. *Ring path.* The same work on a permanently shared region with a pulse as doorbell.
5. Sweep sizes from 4 KiB to 4 MiB, with the server pinned to the client's core and to another core. Record the median and 99th percentile.
6. *Safety.* The server ignores cancellation and writes continuously. The client revokes, then checks its private view for 10 ms. Count bytes changed after revoke returns.

**Results that kill it.**

- Lending is slower than copying at every size up to the L2 capacity. Cache-sized units are the project's stated working medium, so `Lend` would then have no use in the normal case, and Region should offer only long-lived grants.
- Any byte changes after revoke returns. Then I4 cannot be provided on this base at all.
- For step 1, an old rcvid that successfully replies to a newer message. Then an rcvid is not even locally one-shot, and QNX must not be used as the semantic reference.

**Limit.** The test measures QNX's implementation of revocation, not the lowest possible cost. A narrow loss should be repeated on seL4 before the idea is dropped. It says nothing about SMMU quiescence.

## 7. Answers to the owner's questions

**Smallest set of primitives for a process, a driver and an accelerator kernel?** Six objects: Domain, Budget, Port, Once, Signal, Region. A process and a driver are fully covered. An accelerator kernel is covered at its boundary only. [P]

**What happens when a one-shot continuation crosses an unreliable network?** From the kernel angle: do not send the continuation, send the *right to resume*. The kernel's uniqueness (I1) ends at the machine's edge. The home machine must keep the Once and act as arbiter: it accepts the first resolution for `(call id, generation)` and answers `Stale` to later ones. That gives at most one *accepted* resumption, even with duplicates. Loss cannot be distinguished from delay, hence `Unknown`. If the home machine restarts, the generation must come from stable storage or include a boot epoch, otherwise I2 fails. [P]

**When a function moves, what moves with it?** Kernel-level rules only:

| Item | Rule |
|---|---|
| Once | May move; never copied; the home kernel still arbitrates |
| Port, Region capabilities | Become remote references through a proxy |
| Borrow | Refused: its validity depends on the caller being stopped *here* |
| Budget | Refused: time on this core means nothing elsewhere |
| MMIO Region, interrupt Signal | Refused |

[P]

**What is achievable with cache-sized units?** One derived bound. seL4 MCS on a Cortex-A57 (Tx1) reports 433 cycles for call and 448 for reply, so 881 for a round trip. [E] Keeping IPC below 5% of total time therefore needs at least about 16,700 cycles of work per call (881 / 0.05 less the 881 itself). [Derived; ignores cache and TLB refill.] So a task that merely scans an L1-sized buffer is too small to deserve its own cross-domain call. Batch them, or place several mutually trusting tasks in one Domain.

**How is untrusted mobile code contained?** By a Domain with an empty capability table except for what is explicitly granted, plus a Budget. This limits authority and time without trusting a verifier. Types or verification then matter *inside* a Domain, to make the many small tasks above cheap. The unikernel paper shows the same division: type safety within, hypervisor outside. For devices, containment is only as good as the SMMU setup; the QNX documentation notes that some boards cannot identify or control individual devices. [E] Side channels are not addressed. [open]

**Where does one abstraction become harmful?**

1. Calling the reply right "a continuation", which hides who owns the state.
2. Presenting a remote call as a local one. `Unknown` and the absence of `Lend` must be visible.
3. Using synchronous calls for data movement.
4. Treating device time as a CPU Budget.
5. Merging Signals with messages.

## 8. Sources

QNX and several PDF pages were read through a fetch tool that returns extracts and short quotations, not the full raw page. They are marked "part" for that reason. The seL4 source was downloaded and read directly.

**QNX 8.0 documentation** (all under `https://www.qnx.com/developers/docs/8.0/`)

- `com.qnx.doc.neutrino.lib_ref/topic/m/msgreply.html`: opened (part: description, errors)
- `com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html`: opened (part: rcvid, errors)
- `com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html`: opened (part: states, errors)
- `com.qnx.doc.neutrino.lib_ref/topic/m/_msg_info.html`: opened (part: flags)
- `com.qnx.doc.neutrino.lib_ref/topic/m/msgdeliverevent.html`: opened (part: registration, errors)
- `com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html`: opened (part: flags, pulse pools)
- `com.qnx.doc.neutrino.lib_ref/topic/c/channeldestroy.html`: opened (part: blocked threads)
- `com.qnx.doc.neutrino.lib_ref/topic/c/connectattach.html`: opened (part: errors, persistence)
- `com.qnx.doc.neutrino.lib_ref/topic/c/connectdetach.html`: opened (part: blocked threads)
- `com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html`: opened (part: SEND and REPLY states)
- `com.qnx.doc.neutrino.lib_ref/topic/s/shm_create_handle.html`: opened (part: pid, options)
- `com.qnx.doc.neutrino.getting_started/topic/s1_msg_ntochfunblock.html`: opened (part: race, fix)
- `com.qnx.doc.neutrino.getting_started/topic/s1_msg_Synchronization_problem.html`: opened (part: race, conclusion)
- `com.qnx.doc.neutrino.getting_started/topic/s1_msg_Reading_writing_data.html`: opened (part: MsgRead, MsgWrite)
- `com.qnx.doc.neutrino.resmgr/topic/signals_HANDLING_UNBLOCKING.html`: opened (part: unblock handling)
- `com.qnx.doc.neutrino.sys_arch/topic/ipc_Sync_messaging.html`: opened (part: states)
- `com.qnx.doc.neutrino.sys_arch/topic/ipc_Priority_inheritance_messages.html`: opened (part: rules)
- `com.qnx.doc.neutrino.prog/topic/shared_memory_handles.html`: opened (part: single use)
- `com.qnx.doc.neutrino.prog/topic/shared_memory_secure.html`: opened (part: revocable, sealed)
- `com.qnx.doc.neutrino.utilities/topic/s/server-monitor.html`: opened (part: description, actions)
- `com.qnx.doc.qnxsdp.migration/topic/kernel.html`: opened (part: rcvid, interrupts, scheduling)
- `com.qnx.doc.smmuman.user/topic/arch/dma.html`: opened (part: isolation)
- <https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.discontinuation_notice/topic/general.html>: opened (part: list, APS)

**seL4** (files from <https://github.com/seL4/seL4>, commit `8ba0f98`)

- `src/object/reply.c`: opened (full)
- `include/object/reply.h`: opened (part: `reply_unlink`)
- `src/object/endpoint.c`: opened (part: `receiveIPC`, `cancelIPC`)
- `src/kernel/thread.c`: opened (part: `doReplyTransfer`)
- `src/object/objecttype.c`: opened (part: `deriveCap`, `finaliseCap`, invocation of reply caps)
- `manual/parts/ipc.tex`: opened (part: endpoints, calling and replying)
- `manual/parts/threads.tex`: opened (part: passive threads, donation, timeout exceptions)
- `manual/parts/cspace.tex`: opened (part: rights, derivation)
- `CAVEATS.md`: opened (part: verified configurations, MCS, SMP)
- <https://docs.sel4.systems/releases/sel4/9.0.0-mcs.html>: opened (part: API changes)
- <https://docs.sel4.systems/projects/sel4/verified-configurations.html>: opened (part: AArch64, MCS)
- <https://sel4.systems/performance.html>: opened (part: tables)
- <https://sel4.systems/Research/pdfs/scheduling-context-capabilities.pdf>: opened (part: resume objects, passive servers, overheads)
- <https://microkerneldude.org/2019/03/07/how-to-and-how-not-to-use-sel4-ipc/>: opened (part: main rules)

**Others**

- <https://fuchsia.googlesource.com/fuchsia/+/5e786c3/docs/reference/syscalls/channel_call.md>: opened (part: txid, deadline, errors)
- <https://fuchsia.googlesource.com/fuchsia/+/HEAD/zircon/kernel/object/channel_dispatcher.cc>: opened (part: waiter matching, cancellation)
- <https://fuchsia.googlesource.com/fuchsia/+/HEAD/zircon/vdso/channel.fidl>: opened (part: call; page truncated)
- <https://www.princeton.edu/~rblee/ELE572Papers/Fall04Readings/Eros.pdf>: opened (part: sections 3.2, 3.3, 3.5)
- <https://opensource.apple.com/source/xnu/xnu-344/osfmk/man/mach_msg.html>: opened (part: send-once rights)
- <https://ftp.fi.muni.cz/pub/gnu/old-gnu/Manuals/machinfo/html_node/mach_20.html>: opened (part: send-once transfer)
- <https://www.cs.cmu.edu/afs/cs/project/mach/public/www/doc/abstracts/threadmgnt.html>: opened (full; abstract only)
- <https://pdos.csail.mit.edu/6.828/2010/readings/barrelfish_sosp09.pdf>: opened (part: messaging, retype)
- <https://pdos.csail.mit.edu/6.1810/2019/readings/engler95exokernel.pdf>: opened (part: control transfer, bindings, revocation)
- <https://vodafone-chair.org/pbls/gerhard-fettweis/M3_A_HardwareOperating-System_Co-Design_to_Tame_Heterogeneous_Manycores.pdf>: opened (part: sections 3.2, 4.3, 4.4, 5.8)
- <https://sites.cs.ucsb.edu/~rich/class/cs270/papers/unikernel.pdf>: opened (part: isolation, sealing)
- <https://www.usenix.org/legacy/events/osdi08/tech/full_papers/david/david_html/index.html>: opened (part: recovery model)
- <https://ocaml.org/manual/5.2/effects.html>: opened (part: one-shot continuations)

**Not confirmed**

- Whether QNX 8.0 still supports Qnet (native remote message passing). The pages I opened do not mention it.
- What QNX does with a REPLY-blocked client when only the channel, not the server, is destroyed.
- Whether M3 enforces a single reply per message in hardware. The passages I read do not say so.
- The statement about completion rings in section 5 ("io-ring style") is from memory and unverified.
- The aliasing model is a 30-line script in `/tmp/A/aba.py`, not kept in the repository. It models the source rule; it was not run against seL4.
