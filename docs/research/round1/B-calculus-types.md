# B: Calculus and types

## 1. Summary

The thesis is **false as stated and useful once weakened**.

- What the three scales share is not a one-shot continuation. It is a **single-assignment slot whose arbiter sits with the suspended frames**. The server only ever holds a *name* for that slot.
- In-process, the handler is the slot's only writer, so slot and one-shot continuation coincide. Across a protection boundary, timeout, cancellation and death also write to it. Across a network, the writer cannot even learn whether its write won.
- One syntax and one typing rule can cover all three if every call returns `B + Fail(ρ)`, with `Fail(0)` the empty type. The reduction rules still differ, visibly, in ρ.
- Two parts of the thesis fail outright. Synchronous call/reply cannot express **promise pipelining**, and it cannot express **data-parallel kernels**. Slots plus one-way sends fix the first. The second needs another construct (`traverse`).
- Nothing here is mechanically proved. A bounded model check covers the slot protocol only.

## 2. Key prior work

| Work | What it gives us |
|---|---|
| [Handlers in Action](https://www.cs.ox.ac.uk/people/ohad.kammar/publications/kammar-lindley-oury-handlers-in-action.pdf) | A call-by-push-value effect calculus. The resumption is a thunk `U(B → C)` that re-installs the handler and **returns the answer C to the handler**. |
| [One-shot control operators and coroutines](https://arxiv.org/abs/2509.11901) | One-shot use needs a store marking each continuation live or `nil`. A naive coroutine encoding wrongly revives stale continuations; a **generation counter** fixes it. |
| [Linearly Used Continuations](https://jberdine.github.io/pub/2001_cw.pdf) | Call/return, exceptions and goto use continuations linearly. Discarding a coroutine needs affine typing. |
| [Soundly Handling Linearity](https://arxiv.org/pdf/2307.09383) | A multi-shot handler that captured a linear session endpoint caused a real segfault in Links. The fix is control-flow linearity. |
| [Exceptional Asynchronous Session Types](https://jgbm.github.io/pubs/fowler-popl2019-sessions-extended.pdf), [Affine Sessions](https://arxiv.org/abs/1809.02781) | Explicit cancellation that propagates, so abandoned peers do not get stuck. |
| [Crash-stop MPST](https://arxiv.org/abs/2311.11851) | A crash branch is required exactly when the sender is not in the reliable set. Assumes a perfect failure detector. |
| [MAGπ](https://arxiv.org/abs/2301.10827), [MAGπ!](https://arxiv.org/abs/2404.16213) | Types for loss, delay, reordering, crash and partition, using timeout branches and per-role reliability sets. Replicated servers push failure handling to the client. |
| [Modal Types for Mobile Code](https://www.csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-08-126.pdf) (ML5) | A `mobile` judgement and typed `get`. Failure is explicitly out of scope. |
| [Modal Analysis of Staged Computation](https://www.cs.cmu.edu/%7Efp/papers/CMU-CS-99-153.pdf) | `□A` is closed code; equivalence with a two-level (binding-time) language. |
| [Asynchronous Effects](https://arxiv.org/abs/2003.02110) | Splits an operation call into a signal and a later interrupt. |
| [Parallel Algebraic Effect Handlers](https://xnning.github.io/papers/icfp24parallel.pdf) | Every handler must supply a `traverse` clause for parallel loops. |
| [Impossibility of reliable communication under crashes](https://groups.csail.mit.edu/tds/papers/Lynch/jacm93.pdf) | No correct protocol exists if crashes erase all state, even over FIFO, loss-only channels. |
| [Fault Tolerance via Idempotence](https://microsoft.com/en-us/research/wp-content/uploads/2016/02/popl38-ramalingam.pdf), [Durable Functions](https://microsoft.com/en-us/research/uploads/prod/2021/10/DF-Semantics-With-Proofs.pdf), [KAR](https://arxiv.org/pdf/2111.11562) | Formal retry and replay semantics given durable state. |
| [A Note on Distributed Computing](https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf) | The classic argument against this thesis. |
| [HVM2](https://docs.rs/crate/hvm/latest/source/paper/PAPER.typst) | Interaction combinators on GPUs, with stated restrictions. |

## 3. Established, plausible, speculative

**Established**

- [E] A deep handler's resumption has type `B → C` and hands the body's final answer back to the handler (Handlers in Action). `MsgReply` instead unblocks a client that then runs on independently. The two types differ.
- [E] A QNX receive ID permits one reply per receive, from any thread in the receiving process. It fails with `ESRCH` if the client is no longer REPLY-blocked ([MsgReply](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreply.html)).
- [E] The ID includes an iterator "to prevent the use of stale rcvids" ([MsgReceive](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html)). This resembles the generation counter in the one-shot paper. The "Getting Started" guide nevertheless describes a second thread receiving a request with the *same* ID. I did not resolve that conflict; test it on the real system.
- [E] Without `_NTO_CHF_UNBLOCK`, a QNX client can stop waiting on a signal or timeout and the server is not told. With it, the client stays blocked until the server answers ([doc](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_msg_ntochfunblock.html)). So even locally the handle is not the only way to resume the client.
- [E] seL4 reply capabilities are single-use and are destroyed if the caller can no longer be replied to ([manual](https://cgi.cse.unsw.edu.au/~cs9242/23/project/sel4-manual.pdf)).
- [E] QNX reports server death as `ESRCH` whether the client was SEND-blocked or REPLY-blocked ([MsgSendnc](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsendnc.html)). That merges "never received" with "may have run", which a retry decision needs separated.
- [E] When a Cap'n Proto connection drops, outstanding calls throw and imported capabilities break; only persistent references survive ([rpc.capnp](https://hackage.haskell.org/package/capnp-0.9.0.0/candidate/src/core-schema/capnp/rpc.capnp)).
- [E] Durable replay hides failures for internal state only. Durable Functions says duplicated external calls remain observable.

**Plausible**

- [P] Graded failure keeps local code free of failure branches (section 4.3).
- [P] The three interpretations agree on the fragment defined in section 4.5. I sketch why; I have not proved it.
- [P] Dynamic one-shot checks are enough for memory safety with untrusted code. Linear types then add early errors, not containment. The WebAssembly continuation proposal already takes this route: resuming twice [traps](https://github.com/WebAssembly/stack-switching/blob/main/proposals/continuations/Overview.md).

**Speculative**

- [S] Failure-polymorphic code stays reusable in real programs. This is what section 6 tests.
- [S] One grade algebra can also carry latency and placement.

## 4. Proposed architecture: the slot calculus

### 4.1 Syntax

Call-by-push-value separates values (which may move) from computations (which run). That is the split serialisation needs.

```
failure grade  ρ ::= 0 | c | n          0 ≤ c ≤ n   (same domain, crash, network)
value types    A,B ::= 1 | A×B | A+B | U C          thunk, tied to one domain
                    | Cap ρ (A ⇒ B)                 endpoint capability
                    | Tok ρ B                       affine name of a slot (server side)
                    | Fut ρ B                       affine right to await it (client side)
                    | Code[Ψ;Σ] C                   closed code: imports Ψ, effects Σ
comp. types    C ::= F A | A → C

primitives     call c V : Tok/Fut created together, request sent one-way
               await f          receive c (x,h).M         resolve h W
               cancel f         discard h                 run code with imports
               traverse n M     (section 4.6)
derived        perform c V  =  let f = call c V in await f
```

### 4.2 Failure as a graded type

```
Fail 0 = 0 (empty)     Fail c = Fail n = NotStarted | Unknown | Refused
Ack  0 = 1             Ack  c = Accepted | Stale        Ack n = Sent

Γ ⊢ c : Cap ρ (A⇒B)   Γ' ⊢ V : A   mobile_ρ A   mobile_ρ B
----------------------------------------------------------- (call)
Γ,Γ' ⊢ call c V : F (Fut ρ B)

Γ ⊢ f : Fut ρ B                        Γ ⊢ h : Tok ρ B   Γ' ⊢ W : B
------------------------------ (await) ------------------------------ (resolve)
Γ ⊢ await f : F (B + Fail ρ)           Γ,Γ' ⊢ resolve h W : F (Ack ρ)
```

`Tok` and `Fut` are affine. Dropping a `Tok` is not silent: it elaborates to `discard h`. Across a boundary that resolves the slot to `Refused`; at grade 0, where `Fail` is empty, it unwinds the client's stack, as an aborting handler does. This is the cancellation rule from affine sessions. Without it, a forgotten token means a client blocked forever.

### 4.3 Reduction

`Θ` maps a slot `t = (owner, index, generation)` to `Wait K` or `Done`, where `K` is the client's stack. **Θ always lives at the owner.**

```
call      ⟨call c V | K⟩            → ⟨ret (fut t) | K⟩ , Req(c,V,t)      t fresh, open
await     ⟨await t | K⟩             → owner suspended, Θ[t ↦ Wait K]
receive   ⟨receive c (x,h).M⟩, Req(c,V,t) → ⟨M[V/x, tok t/h]⟩
resolve   Θ(t)=Wait K, resolve t W  → ⟨ret (inl W) | K⟩ , Θ[t ↦ Done]
stale     Θ(t)=Done,   resolve t W  → no effect on the owner
discard   ρ = 0:  K is unwound, running its cleanup; await never returns
          ρ ≥ c:  resolves t with inr Refused
--------------------------------------------------- only if ρ ≥ c
timeout   Θ(t)=Wait K → ⟨ret (inr e) | K⟩, Θ[t ↦ Done]
          e = NotStarted if Req is known to be still queued, else Unknown
crash m   queued Req to m → NotStarted ;  tokens held by m → Unknown
--------------------------------------------------- only if ρ = n
drop      Req or Res  → removed        dup   Req or Res → two copies
memo      Req(t) seen before → server re-sends its recorded Res, body not re-run
restart   owner resumes from its last durable point, with Θ as stored there
```

If `resolve` arrives before `await`, the value is stored in the slot (rule omitted).

### 4.4 Where the interpretations agree and diverge

| Point | In-process (0) | IPC (c) | Network (n) |
|---|---|---|---|
| Who holds the frames | handler can hold `K` as a value | kernel; server has a name | client node; server has a name |
| Who may write the slot | handler only | server, timeout, signal, kernel on death | the same, plus duplicates of old replies |
| Second reply | dynamic error | `Stale`, reported to the replier | ignored; replier cannot tell |
| Dropping the token | the body is unwound | client stuck unless `discard` is enforced | client times out |
| Did the operation run? | always known | known if the kernel separates queued from received | `Unknown` is unavoidable |
| Payload | shared references allowed | copy or explicit page grant | copy, code or proxy |
| Resumption's result | answer `C` returned to handler | replier gets a status only | replier gets nothing |
| Control after reply | handler waits for the body | both run concurrently | both run concurrently |

**The answer-type mismatch can be repaired, at a price.** Run the handled body `M : C` as a process on a *private* channel whose protocol is

```
S(Σ,C) = μX. ⊕{ op_i : !A_i. ?B_i. X ,   ret : !C. end }
```

The handler becomes a loop, and `k W` means "resolve `h` with `W`, then wait for the next message from this same body". [P] This recovers non-tail resumption such as `let r = k W in r+1`. It fails on a *shared* endpoint, because the next message may come from another client. **A deep handler is therefore a server with one client, not a server in general.** An ordinary QNX server corresponds only to handlers that use the resumption as `B → 1`.

**Handler lookup also differs.** An effect finds its nearest enclosing handler dynamically, while IPC and capability RPC name their target. The calculus uses named targets everywhere. Dynamic lookup is then a local convenience that passes the capability implicitly.

**Pipelining breaks the "blocked sender" picture.** In capability RPC a client can send to the result of a call that has not returned. In `perform`, that client is suspended and cannot. Splitting `call` from `await` restores it, so the primitive is the slot, and synchronous send is derived.

```
client             server A            server B
  | f = call a.open  |                   |
  | g = call f.read ->  (target is an unresolved slot)
  |                  |-- forwards g ---->|
  |<------------ resolve g --------------|   one client round trip
```

### 4.5 Claims to prove

1. **Agreement** [P]. Take a program whose payloads are all mobile, with no shared mutable state across the boundary, each token resolved exactly once, private channels, and a trace with no crash, timeout or loss. The three interpretations should give the same observable results. Reason: the remaining rules are identical up to where messages queue.
2. **At most one accepted resumption** [P]. This holds if the owner durably commits `Θ[t ↦ Done]` together with the chosen outcome *before* running `K`.
3. **At most one execution** [P]. This also needs the server's memo to be durable *and* atomic with its effect.
4. **`Unknown` cannot be removed** [E for the underlying results]. The Fekete et al. theorem rules out reliable delivery if crashes erase all state. MAGπ builds in that lost and delayed messages are indistinguishable. Durable state buys safety, not certainty at a given moment.

I model-checked claims 2 to 4 for one call. Bounds: at most two sends, unlimited duplication, at most one crash per side, all interleavings, and a memo that is never garbage-collected.

| Durable client slot | Durable server memo | Effect atomic with memo | Violations with crashes |
|---|---|---|---|
| no | yes | yes | resumed twice; `Unknown` after effect ran |
| yes | no | yes | executed twice; `Unknown` after effect ran |
| yes | yes | no | executed twice; `Unknown` after effect ran |
| **yes** | **yes** | **yes** | **only `Unknown` after effect ran** |

With no crashes, every configuration showed only the last violation. Turning off deduplication gave double execution even without crashes. This is evidence at small bounds, not a proof. The script is `/tmp/branchB/mc.py`, a scratch file that will not persist.

### 4.6 Accelerators need a second construct

Launching a kernel fits: it is `call dev.launch (code, buffers)`, and completion resolves the slot. The *inside* of a kernel does not. A data-parallel loop runs `n` bodies, while a one-shot continuation captured around the loop may be used once.

Parallel handlers solve this with a separate `traverse` clause giving each iteration its own body continuation, with the rest of the program resumed once after the loop. I adopt that:

```
Γ, i:Idx n ⊢ M : F A    Σ(M) ⊆ {accum⊕}    ⊕ associative
no Tok, Fut or Cap free in M
------------------------------------------------------------
Γ ⊢ traverse n (i.M) : F (Array n A)         runs at grade 0
```

So failure is per launch, never per lane, and a kernel cannot suspend midway. [P] Many-core machines with a network-on-chip fit better: each core is a domain, and streams are one-way sends without slots. I did not examine a real device in this branch.

### 4.7 Mobility

```
mobile_0 A          always
mobile_c, mobile_n: 1, A×B, A+B                if the parts are mobile
                    Cap ρ' (A⇒B)               yes: moves as a name, grade becomes max(ρ',ρ)
                    Tok ρ B                    yes: moves as a name; the slot stays with its owner
                    Code[Ψ;Σ] C                yes: moves by content hash; Ψ filled by receiver
                    U C (raw closure)          no
                    mutable reference, Fut     no
```

This matches ML5, where `□A`, `◇A` and `A at w` are always mobile and functions are not. A closure moves only after conversion to `Code` plus a mobile environment. A suspended stack `K` moves on the same condition applied to every frame, *and* its slot arbiter must move with it. That is a handover protocol, so refuse it while calls are outstanding unless the old owner forwards.

### 4.8 Computation during serialisation

Encoding may apply one rewrite: static reduction inside `Code`.

```
encode(Code(x.M), V)  =  Code( pe(M[lift V / x]) )       requires lift V defined

pe may reduce β, case and let when the redex has Σ = ∅ and grade 0,
within a fuel bound. It never reduces call, await, resolve or traverse,
and never copies a Tok or Fut.
```

- [E] `□` gives the meaning of the result, and `lift` exists only for types whose functions sit under `□`. So one cannot specialise on an arbitrary closure.
- [P] Correctness is the usual one: the residual program equals `M V` on every input. Fuel exhaustion returns the partly reduced term, which is still correct.
- [P] Specialising wins over sending code and data when

```
T_pe + size(R)/bw + k·run(R)  <  (size(M)+size(V))/bw + k·run(M V)
```

  With content-addressed code, `size(M)` is often zero because the receiver already has it. Specialising then *destroys* cache hits, since each residual has a new hash. It pays when `k` is large (a query run over many rows) or the residual is much smaller (a filter pushed to the data). It normally loses for one-off calls.

### 4.9 Interaction nets

They suit the pure fragment as a compiler back end, not as the system calculus.

- [P] A slot is a race between reply and timeout. Interaction nets are valued for deterministic, order-independent reduction, so the race must live outside them.
- [E] HVM2 reports 74,000 million interactions per second on an RTX 4090 against 400 on one M3 Max thread. It also reports that single-thread speed is about 5x slower than GHC, and that a higher-order function that clones its variable cannot itself be cloned.
- [E] Parallel β-steps have no elementary cost bound, though one [later analysis](https://arxiv.org/pdf/1701.04240.pdf) notes this does not show optimal reduction to be inefficient. An abstract step count is not a cost model.

### 4.10 Novelty

I claim no new theorem. The combination I did not find in this session's searches is a single call rule graded by failure domain, with the empty type at grade 0, spanning effects and IPC.

- Closest is MAGπ, whose reliability sets decide when a timeout branch is required. The difference is that MAGπ types message-passing processes only, with no handlers, code mobility or in-process case.
- Exceptional session types link sessions and exceptions but leave linear effect handlers to future work. My searching was not exhaustive.

## 5. Strongest objection

**This is not a unification. It is RPC with a status code, and Waldo et al. rejected it in 1994.**

They considered both ways to merge the models. Treating everything as local gives fragile programs. Designing everything as remote burdens local code. The grade ρ appears to escape by switching the burden off at 0, but a type parameter does not write the failure logic. A correct client at grade `n` needs idempotency keys, a retry policy, a durable point before each call, and a plan for `Unknown`. None of that has a grade-0 counterpart, so "one program, three interpretations" describes only programs that ignore failure.

The rules concede the point. Half the rules in section 4.3 sit under a side condition on ρ, and section 4.4 disagrees in every row. Grades are also contagious: one network capability deep in a library raises the grade of every caller. The likely outcome is that all interesting code is written at `n`, which is exactly falsifier 2 in the problem statement.

Finally, ρ does not show latency. Moving a call from grade 0 to `n` can typecheck once failure is handled and still make a program unusably slow.

**My partial answer.** Waldo's own recommendation was to mark the difference in the interface, and ρ does that, with a compiler enforcing it. The shared core still buys one token discipline, one cancellation rule, one mobility judgement and one test harness. That is worth having, but it is much less than "the same thing at three scales".

## 6. One cheap experiment that could kill it

**Question:** does failure-polymorphic code survive contact with real programs?

**Setup.** A small OCaml 5 library exposing `call`, `await`, `receive`, `resolve` and `discard`, with three back ends:
- effect handlers in one process;
- forked processes over Unix sockets, or `MsgSend` on the owner's QNX 8.0 setup;
- the same processes through a proxy that drops, duplicates and delays messages, with random `kill -9` on either side.

**Steps.**
1. Write three programs once each, polymorphic in ρ: a key-value server with a pipelined read, a block-device-style driver with cancellation, and a transfer between two accounts.
2. Allow failure code only in declared `on_fail` clauses at the boundary.
3. Run each on all three back ends with a trace recorder, over several thousand seeds.
4. Compare traces with an executable version of section 4.3, and count lines that had to branch on ρ.

**The proposal is wrong if any of these happens:**
- Two of the three programs need different *handler or client bodies* at grades 0 and `n`, not just different `on_fail` clauses.
- A failure-free trace differs between back ends for a program that satisfies the conditions of claim 1.
- A real behaviour appears that no rule in section 4.3 can produce.

The first result would confirm falsifier 2, and separate models should then be kept. The transfer program is the one I expect to fail.

## 7. Answers to the owner's questions

**Smallest set of primitives?** From this angle: create a slot, one-way send, receive, resolve, await, and run closed code. That covers a process and a driver; an interrupt is a one-way send with no slot. An accelerator kernel also needs `traverse`. Synchronous send/receive/reply is derived.

**What happens when a one-shot continuation crosses a lossy network?** It should not cross. Its name crosses and the frames stay home. "One-shot" becomes "at most one *accepted* resolution", enforced by the owner, and it survives crashes only if acceptance is committed durably before resuming. At-most-once *execution* additionally needs a durable server memo that is atomic with the effect. The client may still see `Unknown`, and must be typed to expect it.

**When a function moves, what moves?**
- *Moves:* closed code by hash, and mobile values in its environment.
- *Becomes a remote reference:* mutable state and local services, exported as capabilities at the higher grade.
- *Refused:* raw closures, borrowed memory, `Fut`, and stacks with outstanding calls or non-mobile frames.

**Precise semantics for partial evaluation in serialisation?** Yes, for closed code specialised on liftable values, limited to pure redexes with fuel (section 4.8). It beats sending data with heavy reuse or a much smaller residual, and must be weighed against lost code caching.

**How is untrusted code contained?** Use a combination. The receiver re-checks the bytecode's types and never trusts the sender's. Code reaches the world only through its imports Ψ. One-shot use is checked dynamically with generations. Fuel or preemption bounds time. Types do not address side channels or bugs in the checker, so mutually distrusting code still needs a hardware domain [P].

**Where does unification become harmful?**
- Hiding `Unknown`, or offering "exactly once" as a primitive.
- Implicit handler lookup across a protection boundary.
- Passing references locally and copies remotely under one type; mutation then behaves differently.
- Letting kernels suspend per lane.
- Hiding latency.

**Is QNX the right base?** Its call/reply fits grade `c` well, but three details matter. `_NTO_CHF_UNBLOCK` should be mandatory. `ESRCH` merges `NotStarted` with `Unknown`. Qnet is [discontinued in 8.0](https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.discontinuation_notice/topic/networking.html), so the network case must be built regardless. seL4's explicit reply objects are closer to `Tok`. This angle alone does not settle the choice.

## 8. Sources

Most pages were read through a fetch tool that returns extracts and summaries, so "part" means the relevant sections as extracted, not a line-by-line reading.

| Source | Status |
|---|---|
| https://arxiv.org/abs/2301.10827 (MAGπ) | opened (part: syntax, semantics, types, main theorems, related work) |
| https://arxiv.org/abs/2404.16213 (MAGπ!) | opened (part: most of the body, appendix A) |
| https://arxiv.org/abs/2311.11851 (crash-stop MPST) | opened (part: sections 1-3, projection, related work) |
| https://arxiv.org/abs/1809.02781 (Affine Sessions) | opened (part: most of the body) |
| https://arxiv.org/abs/2509.11901 (one-shot operators) | opened (part: main body, some appendices) |
| https://jgbm.github.io/pubs/fowler-popl2019-sessions-extended.pdf | opened (part: extract; last sixth not read) |
| https://arxiv.org/pdf/2307.09383 (Soundly Handling Linearity) | opened (part: extract; last sixth not read) |
| https://www.cs.ox.ac.uk/people/ohad.kammar/publications/kammar-lindley-oury-handlers-in-action.pdf | opened (part: calculus and theorems) |
| https://jberdine.github.io/pub/2001_cw.pdf | opened (part: extract of main claims) |
| https://www.csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-08-126.pdf (ML5) | opened (part: early chapters; the later language chapters not read) |
| https://www.cs.cmu.edu/%7Efp/papers/CMU-CS-99-153.pdf | opened (part: extract; end not read) |
| https://arxiv.org/abs/2003.02110 (Asynchronous Effects) | opened (part: abstract) |
| https://xnning.github.io/papers/icfp24parallel.pdf | opened (part: extract; end not read) |
| https://groups.csail.mit.edu/tds/papers/Lynch/jacm93.pdf | opened (part: abstract, model, main theorem) |
| https://microsoft.com/en-us/research/wp-content/uploads/2016/02/popl38-ramalingam.pdf | opened (part: sections 2-3 extract) |
| https://microsoft.com/en-us/research/uploads/prod/2021/10/DF-Semantics-With-Proofs.pdf | opened (part: extract; end not read) |
| https://arxiv.org/pdf/2111.11562 (KAR) | opened (part: guarantees, theorems, caveats) |
| https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf | opened (part: sections 4, 7, 8) |
| https://hackage.haskell.org/package/capnp-0.9.0.0/candidate/src/core-schema/capnp/rpc.capnp | opened (part: comments on failure and ordering) |
| https://github.com/WebAssembly/stack-switching/blob/main/proposals/continuations/Overview.md | opened (part: reduction rules) |
| https://docs.rs/crate/hvm/latest/source/paper/PAPER.typst (HVM2) | opened (part: performance, limitations) |
| https://arxiv.org/pdf/1701.04240.pdf | opened (part: discussion of Asperti and Mairson, whose paper I did not open) |
| https://cgi.cse.unsw.edu.au/~cs9242/23/project/sel4-manual.pdf | opened (part: chapters 2-4; a course-hosted copy, not checked against the current release) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreply.html | opened (full page, as extract) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html | opened (full page, as extract) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsendnc.html | opened (part: errors, blocking states) |
| https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_msg_ntochfunblock.html | opened (full page, as extract) |
| https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.discontinuation_notice/topic/networking.html | opened (part: Qnet entry) |

**Believed but not verified:** that deleting a seL4 reply object leaves the caller blocked (the extract did not cover it), and Lafont's original confluence result for interaction nets (not opened). The first is not used above; the second underlies the determinism remark in section 4.9, which is why that is marked [P].

**Not covered in depth:** graded modal types beyond the use made here. I read only the abstract of [Marshall and Orchard](https://arxiv.org/abs/2203.12875), which combines them with session types.
