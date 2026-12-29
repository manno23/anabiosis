# Round 0: problem statement, glossary and key questions

Claim labels used throughout this research: **[E] established** (published proof,
shipped system or primary documentation), **[P] plausible** (argued, not shown),
**[S] speculative** (conjecture).

## Problem statement

Today one program that spans a process, a device, a network and an accelerator is
written in several unrelated models: function calls, system calls and IPC, RPC or
message queues, and a kernel or shader language. Each boundary has its own
notion of control transfer, authority, failure, data layout and persistence.

We want a system in which a small trusted core (C or similar, on a microkernel)
offers a few strictly defined primitives, drivers for CPUs, GPUs, FPGAs, NICs
and many-core local-memory machines implement the same abstractions, and
everything above is written in one small functional core language with effects,
serialisable continuations and capabilities. Streams carry live objects (data,
functions, capabilities). Moving a value may specialise or fuse the computation
in it. Local SRAM and cache are the normal working medium. Persistence points
are explicit in the program representation.

Real-time guarantees and embedded limits are not primary goals. The reference
microkernel is QNX 8.0 on AArch64, whose kernel is closed source; whether it is
the right base is an open question.

### The thesis under test

> Synchronous send/receive/reply, an algebraic effect with a one-shot handler,
> and an object-capability RPC call are one construct at three scales, so one
> calculus can describe computation within a process, between processes, across
> machines and on accelerators.

To make this falsifiable, "one construct" means: there is a single core
operation with typing and reduction rules, and three interpretations of it
(in-process, IPC, network) such that a program's observable behaviour,
**including its failure behaviour**, is preserved or the difference is visible in
its type. The thesis fails if any of these is true:

1. An interpretation needs behaviour the core rules cannot express (loss,
   duplication, cancellation, partial failure, timeout).
2. Making the difference visible in types forces every program to be written for
   the worst case, so nothing is gained over separate models.
3. An accelerator kernel cannot be expressed in the construct except as an opaque
   foreign call.

## Glossary

| Term | Meaning in this research |
|---|---|
| Computation | A running or suspendable program fragment with its own control state. |
| Continuation | The rest of a computation from a given point, reified as a value. |
| One-shot continuation | A continuation that may be resumed at most once. |
| Affine / linear | Used at most once / exactly once. |
| Effect, handler | An operation that a computation performs and an enclosing context interprets; the handler receives the continuation. |
| Capability | An unforgeable reference that both names an object and authorises operations on it. |
| Isolation domain | A unit whose memory and capabilities cannot be touched from outside except through granted capabilities. |
| Channel / endpoint | A kernel object on which messages are sent and received. |
| Receive ID (rcvid) | The QNX value returned by `MsgReceive` that identifies a blocked sender for a later `MsgReply`. |
| Reply capability | A capability whose only use is to answer one call (as in seL4). |
| Promise pipelining | Calling a method on a result that has not yet arrived, saving a round trip. |
| Mobile code | Code sent from one domain to another and run there. |
| Content addressing | Naming code or data by a hash of its contents. |
| Durable point | A program point at which state is recorded so execution can resume after failure. |
| Replay | Reconstructing state by re-running code against recorded effect results. |
| Orthogonal persistence | Persistence that the program does not express; all state survives. |
| Partial evaluation | Specialising a program on the inputs already known, leaving a residual program. |
| Staging | Explicitly separating code that runs now from code generated to run later. |
| Near memory | Memory private to or close to a compute unit: registers, cache, scratchpad SRAM. |
| Peer device | A device managed through the same primitives as a CPU process, not only as a subordinate of one. |

## The questions that most affect the design

1. **Is the reply handle really a one-shot continuation?** Where do rcvid,
   reply capabilities, effect continuations and RPC promises differ (ownership,
   transfer, cancellation, timeout, multi-reply, server death)?
2. **What is the failure semantics of a continuation that crosses a lossy,
   duplicating network?** Is "one-shot" enforceable, or only "at most one
   accepted resumption" given stable storage?
3. **What is the smallest primitive set that covers a process, a driver and an
   accelerator kernel**, and which invariants does each primitive carry?
4. **When a function moves, what moves with it**, what becomes a remote
   reference, and what must be refused? What identifies code across versions and
   architectures?
5. **How is untrusted mobile code contained**: bytecode verification, types,
   proof-carrying or typed assembly, hardware isolation, or a stated combination?
6. **What can software actually control about data placement** on CPUs, GPUs,
   FPGAs and many-core SRAM machines, and what unit of work follows from that?
7. **What are the precise semantics of computation during serialisation**, and
   when does it beat sending data?
8. **Where does one unified abstraction become harmful**, so that the design
   should keep two things distinct?
