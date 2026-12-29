# Round 1 synthesis (lead)

## Verdict on the thesis

The strong form fails. All seven branches reached some version of this.

**What survives [P]:** one rule for an *affine right to resume a suspended
caller*, held by name, with the state and the arbiter staying where the caller
is. Argued by several branches, proved by none.

**Where it breaks:**

| Break | Branches | Consequence |
|---|---|---|
| Across a network the holder may never learn whether its resume was accepted. | A, B, F, G (D, C consistent) | Remote calls have an `Unknown` outcome in their type. |
| Moving a continuation is not the same operation as moving a handle to it. | C, D | Separate operation with its own typing: closed or capability-only captures. |
| Accelerator kernels and on-chip streams have no reply handle and, on several devices, no preemption. | B, E | Second construct (`traverse` or a step machine with yield points). |
| Kernels add outside cancellation, lent memory and proof of death, which a network cannot give. | A | Local and remote differ in mechanism even where types agree. |
| Synchronous call/reply cannot express promise pipelining. | B | Split call from await. |

**How much to trust the agreement.** The branches did not see each other's work,
but they share one model family and the Round 0 framing, which already named
failure behaviour as the test. Treat agreement as weaker evidence than the
experiments, most of which have not been run.

## Disagreements carried into Round 2

- **What moves.** C: full continuations in canonical frames are possible but
  should be exceptional. F: serialising a stack is neither necessary nor
  sufficient for durability.
- **Primitives.** A proposes six kernel objects (Domain, Budget, Port, Once,
  Signal, Region). E says device guarantees must appear in the type.
- **Computation in serialisation.** D: semantics are possible, but the encoder is
  usually the wrong place. G: it has an exact meaning for a narrow family of
  state transformers, as a library.
- **Content addressing.** D needs code hashes unobservable to programs; C uses
  hashes to identify code.
- **Base kernel.** A: QNX is the wrong base for the core and a good first
  prototype host; seL4 is better, with changes that would leave its proofs.

## Kill experiments proposed (none run as specified)

| Branch | Experiment | Dies if |
|---|---|---|
| A | Lend memory per call vs copy, on the QNX setup | Lending loses at every size up to L2, or bytes change after revoke |
| B | Same three programs local, IPC, lossy network | Bodies, not only failure clauses, must differ |
| C | Recoverable safepoints in optimised C kernels | Over 25% slower, or frames differ across ISAs unexplainably |
| D | Encode-time partial evaluation vs good code shipping | Under 15% gain below 10,000 reuses |
| E | Yield points in a Tenstorrent matrix multiply | No interval gives under 10% loss and under 1 ms to stop |
| F | Fault enumeration on a simulator | Duplicated effects, or most functions must change |
| G | Fuse 50 real service handlers | Under 15 fit, or fusion rarely beats compression |

B and F propose nearly the same experiment and should be merged.

## Proposed Round 2 designs

Chosen to differ in **where the protection boundary and the unit of suspension
are**, which is what Round 1 disagrees about.

1. **Kernel-first.** A seL4-class capability kernel with explicit reply and
   memory-lending objects. Processes, drivers and device queues are hardware
   isolation domains. The language sits above and reflects kernel objects.
2. **Language-first.** A verified, portable IR is the main protection boundary,
   with effects and continuations in the runtime. The kernel is small or hosted
   (QNX works). Hardware isolation is kept for untrusted native code and devices.
3. **Durable-step-first.** The unit is a step machine: named state, explicit
   yield points, atomic commit of state, consumed inputs and unsent outputs. No
   stack capture. Accelerators, streams and remote hosts run the same shape;
   call/reply is derived.

## Corrections to the reports

See `CITATION-CHECK.md` (43 claims checked: 38 supported, 5 partly, none
unsupported). The reports are left as written.
