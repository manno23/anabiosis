# Round 3: what to revise, merge or drop (lead)

Proposed; the owner has not decided. Findings come from the three reviews. Their
model checks were run on the reviewer's reading of each design's rules and were
not re-run by the lead.

| Design | Disposition | Deciding reasons | Kept |
|---|---|---|---|
| 1 Kernel-first | **Revise** (proposed base) | Nested lending gives one page two owners; "quarantine" is a relabelling of draining and Zircon already has one; the kernel needed (SMP, MCS, SMMUv3, new IPC) is far from seL4's AArch64 proofs; a client's deadline can freeze or fault a shared server | Hardware domains for foreign code and drivers; refusing devices that cannot be confined; per-call generations; outcome types by scale; copy by default, rings for streams; stock seL4 first |
| 2 Language-first | **Merge**: optional integrity layer inside hardware domains | Measured fine-grained crossings mostly involve drivers, native code or secrets, which stay in hardware; the kill rules fail as printed; the compiler is still trusted between same-origin cells; QNX limits a process to about 127 cells of 4 GiB | Cells for user functions of known origin |
| 3 Durable-step-first | **Merge**: durability and device-supervision layer | Region writes are outside the commit, so a crash applies a step twice; one silent client stalls a shared server; for drivers and accelerators the commit guarantees almost nothing; CReSt/DARQ is uncited prior work | Atomic commit for image-only state; named durable points; failure class in the type; one supervision contract for devices |

No design is dropped outright. No design survived as written.

## What this does to the thesis

None of the three covers accelerator kernels with the same construct as calls.
Each ends with a supervised, opaque device step or an explicit second construct.
That is now the strongest evidence against the thesis as stated.

## Proposed Round 4

- **Recommended:** revised design 1 on an unmodified seL4 to begin with, with
  design 3's commit rule above it for state that fits in the image, and kernel
  changes only where a measurement forces them. QNX stays the first prototyping
  host.
- **Riskier alternative:** language-first cells as the main boundary. It only
  makes sense if a trace of real workloads shows frequent crossings between code
  of the same secrecy class that touches no device and no native code.

## Experiments the reviews want first

1. Per-job SMMU mapping against permanent mapping plus copy (Linux on Arm).
2. A stricter trace of which boundary crossings are same-class and device-free.
3. Extend the durable-step simulator with regions, batching, a silent client and
   repeated moves.
