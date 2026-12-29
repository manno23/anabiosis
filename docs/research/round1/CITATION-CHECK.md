# Citation check, round 1

43 claims checked: 38 supported, 5 partly, 0 not supported, 0 could not open.

This is a selection, not every citation. "Supported" means the source says it, not that the claim is true or the experiment reproduces. Long sources were often read in part. Where WebFetch was rate-limited on GitHub pages, the same public files were fetched from raw.githubusercontent.com.

| Report | Claim | Source | Verdict | What the source says |
|---|---|---|---|---|
| A,B | rcvid has an iterator to prevent use of stale rcvids | https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceive.html | supported | Encodes thread ID, scoid, chid and "an iterator to prevent the use of stale rcvids". See row on "exact same receive ID". |
| A,B | Getting Started shows a second receive with the same rcvid | https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_msg_ntochfunblock.html | supported | "another message from the client, with the exact same receive ID!" (multithreaded server, flag off). Sits uneasily with the row above; the pages do not settle it. |
| A | Without _NTO_CHF_UNBLOCK the server is not told of unblocking; with it, client stays blocked until server replies | https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_msg_ntochfunblock.html | supported | Flag off: server "has no idea". Flag on: server gets a pulse and must reply. |
| A | rcvid_t is 64-bit signed in 8.0 | https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.migration/topic/kernel.html | supported | "of type rcvid_t (64-bit signed), instead of int (32-bit signed)". |
| A | Any thread of the receiving process may reply, once; later ESRCH | https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreply.html | supported | States exactly this for a client no longer REPLY-blocked. |
| A,B | Server death gives ESRCH whether caller was SEND- or REPLY-blocked | https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsendnc.html | supported | "The server died while the calling thread was SEND-blocked or REPLY-blocked." |
| A | Adaptive partitioning is discontinued in 8.0 | https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.discontinuation_notice/topic/general.html | supported | Listed as discontinued. |
| B (vs A) | Qnet is discontinued in 8.0 | https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.discontinuation_notice/topic/networking.html | supported | Qnet "Discontinued"; its code was in the removed io-pkt package. A lists this as not confirmed. |
| A | seL4 MCS: deleting the last cap to an in-use reply object silently leaves the caller inactive | https://github.com/seL4/seL4 (commit 8ba0f98) | supported | Source: finaliseCap calls reply_remove; reply_unlink sets ThreadState_Inactive; no message sent. |
| A | seL4 MCS: receiving on a bound reply object silently cancels the earlier caller | https://github.com/seL4/seL4 (commit 8ba0f98) | supported | receiveIPC calls cancelIPC on it (debug builds print "Reply object already has unexecuted reply!"). |
| A | seL4 MCS reply caps can be copied; a stale copy can answer a later call | https://github.com/seL4/seL4 (commit 8ba0f98) | supported | Code facts confirmed (copy not restricted under MCS; doReplyTransfer checks no call identity). The aliasing trace was not run or verified. |
| B | seL4 reply capabilities are single-use and destroyed if the caller can no longer be replied to | https://cgi.cse.unsw.edu.au/~cs9242/23/project/sel4-manual.pdf | partly | Manual (first 100,000 characters read) supports this for non-MCS. In MCS source the cap names a reusable reply object and is copyable. |
| A | A non-grant call leaves the caller suspended | https://github.com/seL4/seL4 (commit 8ba0f98) (manual ipc.tex) | supported | Manual source says so. |
| A | Verified AArch64 C proof lacks MCS and SMMU; SMP unverified | https://docs.sel4.systems/projects/sel4/verified-configurations.html | supported | Matches the page and CAVEATS.md; MCS proofs complete for RISC-V, in progress for AArch64. |
| A | seL4 MCS on A57/TX1: call 433, reply 448 cycles | https://sel4.systems/performance.html | supported | Same figures. |
| A,E | M3 puts reply information in the receiver's ring buffer, protected from software; credits bound messages | https://vodafone-chair.org/pbls/gerhard-fettweis/M3_A_HardwareOperating-System_Co-Design_to_Tame_Heterogeneous_Manycores.pdf | supported | Pages 3-7 say so; a kernel on its own core configures the other cores' DTUs remotely. |
| B | A handler receives a resumption that returns the handler's result type | https://www.cs.ox.ac.uk/people/ohad.kammar/publications/kammar-lindley-oury-handlers-in-action.pdf | supported | Resumption typed B -> C, C the handler's result. |
| C | OCaml Marshal: closures only within the identical program; continuations cannot be marshalled | https://github.com/ocaml/ocaml/blob/trunk/stdlib/marshal.mli | supported | Code digest check; runtime/extern.c fails with "output_value: continuation value". The conclusion about mobile runtimes is the report's inference. |
| C | Unison JIT: arm64 and x86-64; wire continuations are in base frames | https://github.com/unisonweb/unison/blob/trunk/unison-runtime/src/Unison/Runtime/JIT/design.md | supported | "a continuation on the wire is always in base frames" (design document; code not run). |
| C | Wasm stack switching continuations are one-shot; no serialisation; phase 3 | https://github.com/WebAssembly/stack-switching/blob/main/proposals/stack-switching/Explainer.md | supported | Reuse traps; no "serial" text found; WebAssembly/proposals lists it under Phase 3. |
| C | CPS slowed an OCaml benchmark by 42% with switching removed | https://arxiv.org/abs/2612.03634 | partly | 42% is right, but for wasm_of_ocaml (OCaml compiled to Wasm), not native OCaml. |
| C | Rideau: a spent handle must remain spent; author says work has barely started | https://arxiv.org/abs/2612.24412 | supported | Both statements are in the v2 text. |
| C | Unifico: under 6% / 10% average overhead on high / low-end CPUs | https://arxiv.org/abs/2512.24530 | supported | Abstract: same figures, identical stack layout on x86-64 and ARMv8. |
| C | SOMA: float64 losses diverge within 1.5e-14; no coverage of coordinator-storage loss or partitions | https://arxiv.org/abs/2611.35142 | supported | "agreed within 1.5 x 10^-14"; section 4.6 states the two exclusions. |
| C | Wanco: 36% average overhead against CRIU | https://conf.researchr.org/details/icfp-splash-2025/mplr-2025-papers/1/Bringing-Together-Cross-ISA-Checkpoint-Restoration-and-AOT-Compilation-of-WebAssembly | supported | Abstract compares with CRIU, "with 36% overhead on average". Abstract only. |
| D | Tan and Wei: Lean 4 preservation proof; first-stage references break it | https://arxiv.org/abs/2606.30854 | supported | References only in stage two; counter-increment counterexample in section 6.1. |
| D | Tempo: 3.75x marshalling, 1.55x round trip, code 20,004 to 111,348 bytes | https://www.eecg.utoronto.ca/~ashvin/publications/icdcs1998.pdf | supported | Figures are for the SunOS platform; the PC gives 3.3x and 1.35x. |
| D | Three-Chains: JIT 0.83-6.59 ms, cached about 1.5-2.7 us; security not addressed | https://arxiv.org/abs/2208.01154 | supported | Figures match. |
| D | Serialisation is 2.2% + 1.25% of Google fleet cycles, so codec work has a low ceiling | https://sagark.org/assets/pubs/protoacc-micro2021-preprint.pdf | partly | Those are C++ protobuf deserialisation and serialisation only. All protobuf operations are 9.6% of fleet cycles. |
| D,F | Cap'n Web map() records once on a placeholder and replays | https://blog.cloudflare.com/capnweb-javascript-rpc-library/ | supported | Post and repo docs (concepts/map.mdx) agree; n++ and timestamps are sampled once by the caller. |
| E | Tensix: five RISC-V cores, no task switching, 1.5 MB addressable SRAM, DRAM outside address space | https://github.com/tenstorrent/tt-metal/blob/main/METALIUM_GUIDE.md | supported | "without task switching capabilities"; SRAM is "addressable memory rather than transparent cache". |
| E | Tensix has no user/kernel split or interrupts; other tiles can access a tile's SRAM | http://www.corsix.org/content/tt-wh-part5 | supported | Third-party author's account. Absence of protection is partly inference. |
| E | XSched: P99 preemption about 4 ms / 0.5 ms / 32 us on GV100; queue level needs idempotent kernels | https://ipads.se.sjtu.edu.cn/zh/publications/osdi25-shen-weihang.pdf | supported | Interrupted kernels restart from the beginning. |
| E | AMD CWSR saves registers, LDS and PC to a per-queue area | https://lists.freedesktop.org/archives/amd-gfx/2017-November/015892.html | supported | Patch description says so. |
| F | Cap'n Proto connection loss cancels questions and breaks imports; SturdyRefs survive | https://github.com/capnproto/capnproto/blob/master/c++/src/capnp/rpc.capnp | supported | Lines 149-152. |
| F | Durable Objects retries reuse request identity and reject a retry whose first attempt arrived; none for streams, stubs, pipelining | https://developers.cloudflare.com/durable-objects/best-practices/automatic-retries/ | partly | Exclusions are right. But retryable() methods may run again, and retries are bounded (up to 4 within 10 s). |
| F,B | KAR: completed calls not repeated; caller retry waits for callee; tail call atomic | https://arxiv.org/pdf/2111.11562 | supported | Assumes failed components are cut off from external services; external store operations are not KAR tasks. |
| F | Resume Means Resume: k concurrent resumers fire the gated effect k times | https://arxiv.org/pdf/2608.03836v1 | partly | Measured on LangGraph: saturation 1.0 in 36 of 40 cells, never below 0.933. Typical, not universal. |
| G | Kruskal et al.: a switch composes two requests and splits the reply; proof given | https://archive.org/download/efficientsynchro00krus/efficientsynchro00krus.pdf | supported | Forwards f then g; replies val and f(val); correctness theorem in section 4.3. |
| G | SYMPLE: latency gains up to 5.9x; over 8 paths it emits a summary and restarts | https://microsoft.com/en-us/research/wp-content/uploads/2016/02/143-raychev.pdf | supported | Both stated (abstract; section 5.2). |
| G | Dual-write: source-side state cannot decide retry; receiver record fixes it under conditions | https://arxiv.org/abs/2608.00501 | supported | Theorems as described; conditions include current complete record, fencing, retention, ordered source coordinates. |
| G | Ink: 45 of 50 benchmark aggregations have a merge function, after filtering | https://arxiv.org/abs/2508.15109 | supported | Section 6: 50 after filtering, 45 homomorphisms. |
| G | Adaptive pushdown: up to 1.9x over both fixed policies on TPC-H | https://arxiv.org/abs/2312.15405 | supported | Abstract says so. |

## Corrections a later reader must apply

1. **Qnet is discontinued in QNX 8.0.** A's "not confirmed" item is resolved; B is right. A network transport must be built or obtained separately.
2. **seL4 "single-use reply capability" (B) holds for non-MCS only.** Under MCS the capability names a reusable reply object and can be copied. Use A's account.
3. **QNX rcvid reuse is open.** MsgReceive documents a stale-rcvid iterator; Getting Started shows the same ID arriving again after an unblock. Do not rely on either for staleness protection until A's experiment (step 1) is run on the target.
4. **Durable Objects (F):** duplicate rejection does not cover `retryable()` methods, which may run again, and automatic retry is bounded.
5. **Protobuf cost (D):** 3.45% is C++ serialisation plus deserialisation, not the whole protobuf cost (9.6%). Do not use 3.45% as a ceiling for everything done around messages.
6. **42% CPS slowdown (C):** measured for OCaml compiled to Wasm.
7. **Resume Means Resume (F):** k-fold duplication was measured on LangGraph and was not exactly k in every cell.

## Other cross-report notes (not citation errors)

- G section 4.1 gives IPC calls `PeerDied` and no `Unknown`, and itself says a dead server may already have acted. The QNX `ESRCH` result (B) supports treating that case as unknown.
- C leaves reply-handle transfer unchecked for QNX and seL4. A covers it; the QNX part (no transfer to another process) is A's reading of the pages, marked plausible.
- F says it opened no QNX sources, so its kernel comparison stays unverified.
