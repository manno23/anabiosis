# Branch F: streams, objects and durability

Labels: **[E]** established, **[P]** plausible, **[S]** speculative. Numbers in
brackets refer to Sources. Unmarked sentences are definitions or connective text.

## 1. Summary

- **Verdict: the strong thesis fails; a weaker one survives.** Request, reply and resume can share one interface. They cannot share one failure semantics.
- Inside one failure domain, consuming the continuation and learning that it was consumed are one step. Across a network they are separate facts, held by different parties, and either can be lost.
- So "one-shot" cannot mean "sent once" or "delivered once". It can mean **at most one accepted resumption**, enforced by a durable cell at the continuation's owner.
- Exactly-once *effect* holds only where the effect commits atomically with that cell. For any other effect one must choose possible repetition or possible omission.
- The holder of the resume right needs a third outcome, `Unknown`, which no protocol removes. It belongs in the type of the crossing operation.
- A durable point is an atomic commit of *state, consumed inputs and unsent outputs*, before which nothing that depends on it may escape. Serialising a stack is neither necessary nor sufficient.
- Production systems have moved towards the same place: explicit boundaries with named, typed state, rather than long-lived captured stacks.

## 2. Key prior work

**Object-capability RPC**

- **Cap'n Proto RPC** [1, 2]. When a connection is lost, all four tables are lost, all questions are cancelled and throw, and all imports break. Only persistent capabilities (`SturdyRef`s) survive. A `Return` can be `canceled`; a `Finish` before the return *may* cancel the work but need not. **[E]**
- **E and CapTP** [3, 4]. In E, a partial failure breaks references between vats, a broken reference stays broken, and connectivity is regained through offline capabilities. OCapN's CapTP draft requires a reliable, in-order channel beneath it, and its third-party handoff rejects a reused `handoff-count` to stop replay. **[E]**
- **Cap'n Web** [5]. State lasts one session and is never on disk; the documentation compares serialising an export ID to serialising a file descriptor. It advises idempotent mutations or client-supplied IDs, and never relying on a capability obtainable only once. **[E]**
- **Durable Objects** [6, 7, 8]. An output gate holds outgoing messages until pending writes finish; if a write fails, the messages become errors and the object restarts. Since November 2026 the runtime retries failed calls with a stable request identity, and the object rejects a retry whose first attempt arrived. It does **not** retry calls whose arguments contain a stream, stub or function, nor calls that use pipelining. **[E]**

**Durable execution**

- **Durable Functions semantics** [9]. A proof that a faulty implementation weakly simulates a fault-free model. It relies on atomically committing new state together with output messages, and on deterministic orchestration. External calls are outside the proven model and may be duplicated. **[E]**
- **Temporal** [10, 11, 12], **Restate** [13], **Cloudflare Workflows** [14]. Replay against a journal; see section 3 for versioning.
- **KAR** [15]. Reliable actors where completed invocations are never repeated, a retry of a caller waits for its callee's fate to be decided, and a *tail call* atomically finishes one task and issues the next. **[E]**
- **Resume Means Resume** [16]. A machine-checked contract for resume. It includes "consume-once", and shows that fork and retry must be distinguishable. It reports an agent framework in which *k* processes concurrently resuming one parked interrupt fired the gated effect *k* times. **[E]** (preprint)

**Limits and delivery protocols**

- **Coordinated attack** [17]. Common knowledge cannot be attained when communication is not guaranteed. **[E]**
- **Data-link impossibility** [18]. No data-link protocol tolerates host crashes that erase all state (for message-independent protocols over FIFO channels). One bit of non-volatile memory suffices for a known protocol. **[E]**
- **At-most-once messages by clocks** [19]. Duplicate rejection without per-sender state for idle senders, using loosely synchronised clocks and an occasional stable write. Clock error causes false rejection, never false acceptance. **[E]**
- **RIFL** [20]. Exactly-once RPC in RAMCloud through request identity, durable completion records, retry rendezvous and leased garbage collection; 530 ns added to a 13.5 µs durable write. **[E]**

**Persistence**

- **EROS/KeyKOS** [21]. Periodic snapshot of the whole machine, process state included. Invoking any copy of a *resume capability* consumes all copies, giving an "at most once" reply. The kernel checks consistency first because "once committed, an inconsistent checkpoint lives forever". **[E]**
- **Twizzler** [22]. Persistent object-relative pointers. After power loss a thread re-enters at a `_resume` entry point with its memory; the paper does not promise its registers or stack. **[E]**
- **Waterken** [23, 24]. Transactional turns whose outgoing messages leave only after the checkpoint. Its upgrade guide advises keeping the persistent object graph small. **[E]**

**Streams, state and collection**

- **DBSP** [25]: incremental computation over streams whose values form a commutative group. **Naiad** [26]: logical timestamps, and notification when no earlier message can arrive. **Delta CRDTs** [27]: idempotent joins tolerate loss, duplication and reordering, while operation-based CRDTs assume exactly-once causal delivery. **[E]**
- **Network Objects collector** [28]. Reference listing with dirty and clean calls. Sequence numbers make old calls harmless; pings detect dead clients; the basic algorithm does not collect cycles. **[E]**

**The opposing case**

- **A Note on Distributed Computing** [29]. Treating remote objects as local is fragile; treating local objects as remote makes local code needlessly complex. **[E]**

## 3. Established, plausible, speculative

### 3.1 Three facts that coincide locally and separate on a network

Consider a resume right for a continuation `K`. Three facts matter:

- **C**: `K` has been consumed (the owner knows).
- **X**: `K`'s effects have happened (the world knows).
- **A**: the resumer knows C.

| Setting | C and X | C and A | What the resumer can observe |
|---|---|---|---|
| Effect handler in one process | same step | same step | result, or the process is gone |
| One machine with a kernel | separable if the server dies midway | kernel reports death reliably | result, or "dead, effects uncertain" |
| Network | separable | always separable | result, refusal, or `Unknown` |

- The kernel row differs from the network row because a kernel is a common agent that knows which party failed. Waldo et al. name the absence of such an agent as the essential difference. **[E]** [29]
- EROS shows that a one-shot reply right can survive a crash on one machine: the snapshot includes the caller, the callee and the capability in one consistent cut, so they roll back together. **[P]**, my inference from [21]. Two machines have no joint cut unless a distributed snapshot or commit protocol makes one.

### 3.2 What happens to a one-shot continuation on a lossy, duplicating network

There are two cases, and they should not be confused.

**Case 1: the right to resume crosses; `K` stays with its owner.** This is an RPC reply, and it is the default.

| Event | Consequence without protection | Remedy |
|---|---|---|
| Resume message lost | `K` waits forever and pins its resources | sender resends the *same* bytes and identity; owner holds a lease |
| Resume duplicated | `K` runs twice | owner's cell accepts one |
| Acknowledgement lost | holder cannot tell acceptance from loss | resend; owner replays the recorded outcome |
| Owner crashes after running `K` | a volatile "used" bit is erased; a late duplicate runs `K` again | cell commits with `K`'s effects |
| Holder crashes, restarts, computes a *different* value | two conflicting resumptions | first accepted wins; other refused as `Conflict` |
| Record of use discarded | a delayed duplicate looks new | epoch fence, acknowledged cursor, or clock bound |
| Holder drops the right | the drop message can itself be lost | lease expiry, decided by the owner |

**Case 2: the body of `K` moves (migration).** Ownership itself crosses. If the source deletes its copy before an acknowledgement, `K` may exist nowhere; if afterwards, it may exist twice. **[E]** in substance: it is the coordinated-attack problem [17]. The workable form is: the source durably *freezes* `K`, the destination durably installs it as inert, and one designated cell records the new owner. If the machine holding that cell is unreachable, `K` is safe but stuck. **[P]**

Consequences:

1. **Affine types alone cannot enforce one-shot use across a trust or crash boundary. [P]** Bytes can be copied, and a restored holder may resend. Types prevent accidental reuse *inside* a domain; the owner's cell provides the guarantee.
2. **Linear ("exactly once") is a liveness property. [P]** Safety gives at most once. The rest needs a durable sender that keeps retrying, a link that eventually delivers, and an owner that eventually recovers.
3. **Timeout is not evidence of non-execution. [E]** A lease becomes sound only when *the owner* expires the cell, so that expiry and resumption compete at one serialisation point.
4. **Duplication matters only for some algebra. [E]** An idempotent join needs no cell [27]. DBSP deltas live in a group, where adding one twice is generally wrong [25], so they need identity or timestamps.

### 3.3 A small check I ran

An exhaustive search (`/tmp/fexp/mc.py`, a scratch file that will not persist; up to 25 states) covered one continuation, at most two conflicting sends, arbitrary loss, duplication and reordering, and at most two owner crashes. "Safe" means that the effect occurs at most once.

| Variant | Result |
|---|---|
| No deduplication | violated by one duplicate |
| Volatile "used" bit | safe with no crash; violated by *run, crash, duplicate* |
| Durable cell, effect in the same commit | safe |
| Same, but the record is deleted and "absent" means "new" | violated |
| Same, with a durable epoch fence before deletion | safe |
| Durable cell, effect *outside* the commit, redone on recovery | violated by *effect, crash, effect* |

This is a bounded toy, not a proof. It agrees with [18] and [19], and it isolates the point that matters most: **durability of the cell is not enough; the effect must share its commit.**

### 3.4 Versioning is the hard problem of durability

- Replay ties the *command sequence* of the code to the journal. In Temporal, adding, removing or reordering commands in a running workflow causes a non-determinism error. Patching inserts a marker and keeps both branches until old executions leave retention. **[E]** [10, 11]
- Pinning runs an execution on its original code. Old versions must then remain deployed until drained, and Restate advises against handlers that last days or months. **[E]** [13]
- Temporal's newer answer for long workflows is to stay pinned within a run and change version only at a *continue-as-new* boundary, where the old version's output must be valid input to the new one. **[E]** (documented as preview) [12]
- A raw stack snapshot removes the replay constraint but ties durability to frame layout, compiler and inlining decisions. **[P]**
- Therefore the stable unit is neither the journal nor the stack, but **a named entry point applied to a typed record**. Continue-as-new, KAR's tail call and Twizzler's `_resume` entry point all have this shape. **[P]**, my synthesis.

### 3.5 Distributed garbage collection

- Session-scoped reference counts are simple because disconnection releases everything. **[E]** [1]
- References that outlive sessions need reference listing plus either leases or failure detection. With unbounded delay a live client cannot be told from a dead one, so a collector must sometimes retain garbage or break a live reference. The first half is **[E]**; the trade-off as stated is **[P]**.
- Cap'n Web makes no attempt at cross-connection cycles and offers explicit disposal or short sessions. **[E]** [5]
- Resume rights are easier than general references: each has one owner, is used once, and can carry a deadline. **[P]**

## 4. Proposed architecture

Nothing here is a new mechanism. The proposal is to make four known mechanisms the *only* way a continuation leaves a failure domain, and to expose that fact in types.

### 4.1 Values

```
Data                    copied; content-addressable
Code h                  closed code named by hash h; copied
Live   s T              capability valid within session s; dies with s
Sturdy T                persistent capability; restoring it may fail
Resume e A              affine right to resume a cell at epoch e with an A

Durable ::= Data | Code h | Sturdy T | Resume e A
            | records and sums of Durable
```

`Live` is not `Durable`. A live capability needed after a durable point must first be saved as `Sturdy`, which its host may refuse.

### 4.2 The resume cell

```
Cell = { id, epoch, owner, deadline, state }
state ::= Armed   entry env            -- entry : named code, env : Durable
        | Spent   digest(v) outcome
        | Expired

resume : Resume e A ⊸ A → Outcome      -- performed by the holder
Outcome ::= Accepted B | Refused why | Unknown
why     ::= Conflict | Expired | StaleEpoch
```

Owner rules. Each right-hand side is **one atomic commit**:

```
ACCEPT  Armed f env,  msg(id,e,v),  e = epoch
          → Spent (digest v) r ; state' ; outbox += effects ; reply r
REPLAY  Spent d r,    msg(id,e,v),  digest v = d   → reply r        (no run)
CONFLICT Spent d r,   msg(id,e,v),  digest v ≠ d   → Refused Conflict
EXPIRE  Armed f env,  now > deadline  → Expired ; run f's failure arm
FORGET  Spent or Expired → delete, only after epoch := epoch+1
          (or after a cumulative acknowledgement covers id)
STALE   msg(id,e,v),  e ≠ epoch       → Refused StaleEpoch
```

`FORGET` here fences every right issued under the old epoch, so an epoch should cover a small group of cells, not a whole machine. **[P]**

Invariants:

- **I1 (affine acceptance).** At most one of ACCEPT and EXPIRE ever fires for a cell.
- **I2 (atomic effect).** A cell is `Spent` exactly when its internal state change and outbox entries are durable.
- **I3 (stable resend).** A holder encodes a resume message once, stores those bytes durably, and retransmits them unchanged.
- **I4 (honest ignorance).** `Unknown` is returned only by the crossing operation. It never becomes `Refused` because of a local timeout.

```
 holder H                    network                    owner O
 commit{msg m in outbox}
   |---- m = (id,e,v) --------------X lost
   |---- m (same bytes) ------------------------------->| ACCEPT: one commit
   |                 X lost <---------- Accepted r -----|   {Spent, state', outbox}
   |   H's knowledge is now Unknown                     | --- crash, recover ---
   |---- m (same bytes) ------------------------------->| REPLAY: no rerun
   |<----------------------------------- Accepted r ----|
 commit{r consumed; outbox -= m}
   |---- ack(id) -------------------------------------->| FORGET permitted
```

### 4.3 Failure as an effect, by scale

```
local   perform op : A → B ! {op}
ipc     call  c   : A → B ! {op, PeerDied}
net     call  c   : A → B ! {op, Refused, Unknown, Broken}
```

- A program written for a network operation accepts a local handler, because the local one raises fewer effects. The reverse is a type error. **[P]**
- Code polymorphic in its effect row need not mention failure at all; only the code that *handles* the row must. This is the best available answer to failure condition 2 in the glossary. **[P]**, and the experiment targets it.
- When a session breaks, all its live references break, and later pipelined calls on them fail. Retrying individual calls across sessions could violate E-order; Durable Objects likewise give no ordering guarantee between stubs [8]. **[P]**

### 4.4 Durable point

> **Definition.** `durable p (env)` at program point *p* atomically commits, to storage that survives a stated failure model **F**, the tuple
> ⟨entry name *p*, code hash *h*, env : Durable, input cursor, armed cells, outbox⟩.
> **Release rule:** no message or external effect that depends on the commit leaves the domain before it completes.
> **Meaning:** after any failure in **F**, the domain resumes as if it had just reached its latest committed point, and no outside party has seen evidence of a later one.

What it does *not* mean:

- **Not absolute.** Power loss, disk loss and site loss are different models; F must be named.
- **Not serialisation.** Encoding a continuation gives bytes. It is durable only with storage, atomicity and the release rule.
- **Not "done once outside".** A payment provider is outside the commit. The program supplies an idempotency key, queries for the result, compensates, or accepts the risk explicitly.
- **Not free.** Each point costs at least one stable write unless batched. Group commit trades latency for this. **[E]** as a mechanism; cost here is unmeasured.
- **Not orthogonal.** The point is visible. This departs from KeyKOS and EROS deliberately, because hidden state must still be migrated when code changes.

**Upgrade rule.** A cell armed as `(p, h1, env1)` may run under `h2` only through a declared total function `migrate_p : Env_{p,h1} → Env_{p,h2}`. Otherwise it runs under `h1`, whose code must be retained. Arbitrary stack snapshots are allowed only when pinned to their exact code hash and target architecture. **[P]**

### 4.5 Streams

A stream is not *n* independent one-shot continuations, which would need *n* cells. It is one cell whose state is a cursor:

```
Stream A = { id, epoch, next : ℕ, credit : ℕ, entry, env }
accept (i,a) iff i = next   → commit { next+1, env' }
i < next → duplicate, acknowledge;   i > next → hold or refuse
```

- Deduplication state is O(1) per stream, and one cumulative acknowledgement retires all earlier items. **[P]**; it is the ordinary sequence-number idea.
- A durable point need not follow each element: commit every *m* items with the cursor and replay the tail from the producer, who must retain it until acknowledged. **[P]**
- Partially ordered or parallel streams need a frontier, not one integer; Naiad's progress tracking is the closest existing model [26]. **[P]**
- Merges marked as idempotent joins may skip the cursor for correctness. The marker is a proof obligation, not a hint. **[P]**

### 4.6 Forking

Fork is a separate operation, `clone : Cell → Cell`, which creates a fresh identity by an explicit choice at the owner. Treating a second `resume` as a fork makes retry and fork indistinguishable, which [16] shows cannot satisfy both intents. Cloning is refused if `env` contains an affine value. **[P]**

### 4.7 Closest prior work and the exact difference

| Part | Closest prior work | Difference |
|---|---|---|
| Cell | EROS resume capability [21], RIFL record [20], consume-once [16] | the cell holds a typed continuation, with refusal and ignorance in the holder's type |
| Durable point | Durable Functions commit [9], KAR tail call [15] | live capabilities excluded by type; migration declared per point |
| Release rule | Waterken turns [24], output gate [7] | stated as a semantic law, not a runtime feature |

I claim the combination is worth testing, not that any row is novel.

## 5. Strongest objection

**This is not one construct. It is a distributed transaction protocol given the syntax of a function return.**

A local resume is a jump: a few instructions, no identity, no storage, no failure. The proposed network resume has an identifier, an epoch, a deadline, a digest, a stored outcome, a retry loop, a garbage collector and three results. Sharing the word `resume` hides the comparison a designer most needs to make. Waldo et al. argued this in the 1990s [29], and thirty years of RPC history gives little reason to expect a different outcome.

Effect rows do not rescue it. They *label* `Unknown`; they do not say what to do about it. The correct response depends on the application: reconcile, compensate, ask a person. If most interesting programs handle `Unknown` at a business-level boundary, then the calculus unifies only the easy half.

The evidence from practice is also unfriendly. Cloudflare's runtime automatically retries calls with plain data and declines precisely those carrying stubs, functions, streams or pipelining [6]. Those are the "live objects" at the centre of the owner's vision. One reading is that live capabilities and transparent recovery conflict fundamentally, and that a system should offer two tools: fast session-bound object calls, and slow durable messages of plain data.

**My reply is partial.** The conflict is with *session-bound* references; calls whose arguments are all `Durable` could be retried safely under I1 to I3. But this concedes that `Live` and `Sturdy` are different kinds of thing, so the unification holds at the level of typing and use, not of mechanism or cost. That should be stated openly rather than minimised.

## 6. One cheap experiment that could kill it

**Question.** Can one source program run under local, IPC and network interpretations so that every new behaviour is confined to the crossing operation, without rewriting the program for the worst case?

**Setup.** A single-process simulator (an estimated few hundred lines, in OCaml 5 or any language with one-shot effects) with three handlers for the same operations and a deterministic scheduler. No real network or disk. Three small programs, written *first* against the local handler:

1. A transfer between two accounts, with a callback capability for approval.
2. Three pipelined calls, one of which passes a returned capability.
3. A stream fold over 20 items with a durable point every 5.

**Steps.**

1. Freeze the programs. Count functions and record inferred effect rows.
2. Run them under the network handler. Enumerate every single and double fault at every message and commit: drop, duplicate, delay past completion, crash of either side.
3. Compare external observations with the set produced by the local handler. Each trace must equal a local trace, or a prefix of one ending in `Refused`, `Unknown`, `PeerDied` or `Broken` at an operation whose type allows it.
4. Add only the handlers needed for each program to reach a correct final state. Count changed functions.
5. Change one program's code between crash and recovery, using `migrate_p`.

**The proposal is wrong if any of these occurs:**

- **K1.** A trace has a duplicated internal effect, or an unlisted outcome. The rules are then unsound.
- **K2.** In two of the three programs, more than half the functions change in type or body when moving from local to network. Failure condition 2 of the thesis then holds, and unification buys nothing.
- **K3.** Program 2 cannot recover without re-executing calls that already completed, even when all capabilities are `Sturdy`. Pipelining and durability are then separate mechanisms and should stay separate.

The thresholds are fixed now to prevent later reinterpretation. My guess is that K1 passes, K2 is close, and K3 is the likeliest to fail. **[S]**

## 7. Answers to the owner's questions

**Smallest set of primitives?** From this branch, four: `perform/handle` within a domain; `call` across a domain, returning a typed outcome; `cell` (arm, resume, expire); and `commit` (atomic state, cursor, cells and outbox). Session capabilities and streams can be built on these. Whether a kernel should know about `commit` is doubtful: Twizzler and Durable Objects place it at different levels, and I would keep it in a storage service. **[P]** An accelerator kernel fits as a call whose durable points lie *between* dispatches; I found no evidence for resuming inside one. **[S]**

**A one-shot continuation on a lossy network?** Section 3.2. In one sentence: the right to resume may be lost, copied or delayed; the owner accepts at most one use if its record is durable and commits with the effect; and the holder may remain unable to know which happened.

**When a function moves, what moves with it?**

| Item | Treatment |
|---|---|
| Closed code | moves, named by hash |
| Immutable data in its environment | copied, or sent as a hash if the peer has it |
| Mutable state | stays; becomes a capability to it |
| Session capability | remote reference for the session; refused in durable storage |
| Sturdy capability | moves as a token; the holder gains its authority |
| Affine resume right | moves by handoff; the source copy becomes unusable |
| Locks, open transactions, raw addresses, device registers | refused |

Cap'n Web already uses the copy/reference/refuse split: data by value, functions and `RpcTarget`s by reference, other class instances and cyclic values refused. **[E]** [5] Extending it to durable and affine values is **[P]**.

**Partial evaluation during serialisation?** Cap'n Web's `map()` is a deployed, limited case. The callback runs once at the sender on a placeholder, RPC calls are recorded, and the recording is replayed per element. Local computation is baked in, so `n++` or `Date.now()` gives every element the same value. **[E]** [5] Three lessons:

- This preserves ordinary `map` semantics only when the callback's local computation is pure and does not inspect its argument. Tracing is not general partial evaluation. **[P]**
- Specialisation must happen **once, before the outbox commit** (I3). Re-specialising on each retry could send different code under one identity. **[P]**
- It beats sending data when it removes round trips or reduces bytes by more than the cost of specialising, checking and running the residue remotely. For chained lookups the round trip dominates. **[P]** I have no measurements.

**Containment of untrusted mobile code?** Mostly for other branches. Three points here: a resume token grants authority and must be unguessable and bound to its intended session or holder; recorded programs multiply work cheaply, as nested `map` does [5], so each needs a budget; and cells, leases and stream buffers are memory an attacker can pin, so they need quotas. **[P]**

**Where does unification become harmful?**

1. When `Unknown` is hidden, or a timeout is reported as "did not happen".
2. When every local resume pays for identity and logging. Local continuations must stay cell-free until they escape.
3. When live and persistent references share one type.
4. When persistence is invisible, so upgrade hazards are invisible too.
5. When idempotent merges are forced through one-shot cells, or non-idempotent deltas are treated as merges.

**Does this branch favour QNX?** It is nearly neutral: the durable cell can sit above any kernel. The EROS design, where kernel-visible state lives in checkpointable objects and a reply right is a consumable capability [21], is a closer conceptual match than a reply identifier private to a running server. **[P]** I did not open QNX sources, so treat the comparison as **unverified**.

## 8. Sources

Most web pages were read through a fetch tool that returns extracts and summaries, not raw text; those are marked *extract*. Before any quotation from an *extract* source is reused elsewhere, check it against the original.

1. Cap'n Proto `rpc.capnp`: https://github.com/capnproto/capnproto/blob/master/c++/src/capnp/rpc.capnp. opened (part: raw text of connection loss, IDs, Return, Finish and exception sections)
2. Cap'n Proto RPC overview: https://capnproto.org/rpc.html. opened (part: extract)
3. Miller, *Robust Composition*: https://lispmeister.github.io/file/2011/06/6365052-robust-composition-mark.s.miller-thesis.pdf. opened (part: extract of early chapters; the chapter on partial failure was **not** reachable)
4. OCapN CapTP draft: https://github.com/ocapn/ocapn (file `draft-specifications/CapTP Specification.md`). opened (part: raw text, keyword search for ordering, abort, GC and handoff)
5. Cap'n Web documentation: https://github.com/cloudflare/capnweb (`packages/docs/src/content/docs/`: map, sessions, values, disposal, streaming, protocol). opened (part: raw text; the first three in full, the rest in part)
6. Durable Objects automatic retries: https://developers.cloudflare.com/durable-objects/best-practices/automatic-retries/. opened (part: documentation search excerpts); date from https://developers.cloudflare.com/changelog/post/2026-11-05-durable-objects-automatic-retries/, opened (part: same)
7. Durable Objects glossary (output gate): https://developers.cloudflare.com/durable-objects/reference/glossary/. opened (part: excerpts)
8. Durable Object stub (E-order): https://developers.cloudflare.com/durable-objects/api/stub/. opened (part: excerpts)
9. *Durable Functions: Semantics for Stateful Serverless*: https://microsoft.com/en-us/research/uploads/prod/2021/10/DF-Semantics-Final.pdf. opened (part: extract)
10. Temporal workflow definition: https://docs.temporal.io/workflow-definition.md. opened (part: extract)
11. Temporal TypeScript versioning: https://docs.temporal.io/develop/typescript/workflows/versioning.md. opened (part: extract)
12. Temporal upgrade on continue-as-new: https://docs.temporal.io/production-deployment/worker-deployments/worker-versioning/upgrade-on-continue-as-new.md. opened (part: extract); also https://docs.temporal.io/worker-versioning.md, opened (part: extract)
13. Restate versioning: https://docs.restate.dev/operate/versioning. opened (part: extract)
14. Cloudflare Rules of Workflows: https://developers.cloudflare.com/workflows/build/rules-of-workflows/. opened (part: excerpts)
15. *Reliable Actors with Retry Orchestration* (KAR): https://arxiv.org/pdf/2111.11562. opened (part: extract)
16. *Resume Means Resume*: https://arxiv.org/pdf/2608.03836v1. opened (part: extract; preprint)
17. Halpern and Moses, *Knowledge and Common Knowledge in a Distributed Environment*: https://arxiv.org/pdf/cs/0006009. opened (part: extract)
18. Lynch, Mansour and Fekete, *The Data Link Layer: Two Impossibility Results*: https://apps.dtic.mil/sti/pdfs/ADA200983.pdf. opened (part: extract)
19. Liskov, Shrira and Wroclawski, *Efficient At-Most-Once Messages Based on Synchronized Clocks*: https://apps.dtic.mil/sti/tr/pdf/ADA223004.pdf. opened (part: extract)
20. RIFL, *Implementing Linearizability at Large Scale and Low Latency*: https://web.eecs.umich.edu/~manosk/assets/papers/rifl.pdf. opened (part: extract)
21. *EROS: a fast capability system*: https://www.cs.yale.edu/flint/cs428/doc/eros.pdf. opened (part: extract). KeyKOS is described only through this paper.
22. *Twizzler*: https://par.nsf.gov//servlets/purl/10222952. opened (part: extract)
23. Waterken upgrade guide: https://waterken.sourceforge.net/upgrade/. opened (part: extract)
24. cap-talk thread on Waterken turns: https://groups.google.com/g/captalk/c/GupUpuzoEew. opened (part: extract; a mailing-list account, not a specification)
25. DBSP: https://arxiv.org/pdf/2203.16684. opened (part: extract)
26. Naiad (short paper): https://sing.stanford.edu/curis-fellowships/rh/naiad.pdf. opened (part: extract)
27. *Delta State Replicated Data Types*: https://arxiv.org/pdf/1603.01529. opened (part: extract)
28. *Birrell's Distributed Reference Listing Revisited*: https://eprints.soton.ac.uk/259448/1/content.pdf. opened (part: extract)
29. Waldo et al., *A Note on Distributed Computing*: https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf. opened (part: extract)

**Gaps.** I did not open the original differential dataflow paper, primary KeyKOS papers, DBOS documentation or Argus. The later paper by Fekete, Lynch, Mansour and Spinelli on crash impossibility was seen only as a search result; source 18 is the earlier report I used instead.
