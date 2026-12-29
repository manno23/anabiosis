# Branch E: heterogeneous hardware

## 1. Summary

**Verdict: the thesis holds at the edge of a device and fails inside it.**

- An accelerator kernel can be a process in the project's sense only as a *step machine*: code that runs without interruption between compiler-chosen yield points, where its whole continuation is explicit data (a label plus live state).
- An arbitrary running kernel is not a suspendable computation on most devices. AMD GPUs save and restore it in hardware, and NVIDIA GPUs switch it privately. Wormhole Tensix cores and deployed FPGA systems do neither.
- Call/reply fits host-to-device control and event-driven NIC handlers. It does not fit on-chip streaming, where nobody holds a reply handle: the resume signal is a counter increment.
- Isolation varies more than control flow does. No single "process" type can promise it honestly, so the device's guarantees must appear in the type.
- "Cache as working medium" is a real contract on SRAM machines, but only a statistical preference on x86 and Arm.

## 2. Key prior work

| Work | Why it matters here |
|---|---|
| [M3](https://vodafone-chair.org/pbls/gerhard-fettweis/M3_A_HardwareOperating-System_Co-Design_to_Tame_Heterogeneous_Manycores.pdf) | **Closest prior work.** A microkernel on its own core isolates other cores by remotely configuring each core's network interface (DTU). Capabilities, credits and direct replies are supported in hardware. |
| [M3x](https://files.usenix.org/s3fs-public/cdn/atc19-asmussen.pdf) (ATC'19) | Extends this to context-switched accelerators through a small hardware support module. Evaluated in gem5 simulation. |
| [XSched](https://ipads.se.sjtu.edu.cn/zh/publications/osdi25-shen-weihang.pdf) (OSDI'25) | A preemptible command queue over many accelerators, with three explicit preemption levels. |
| [Proxics](https://arxiv.org/abs/2604.18120) (2026) | Processes and pipes on near-memory cores, in a real FPGA prototype. Cooperative scheduling. |
| [Handling JAX](https://arxiv.org/abs/2611.03918) (2026) | Effect handlers compiled away statically for a first-order accelerator IR, mechanised in Lean 4. |
| [Bombyx](https://arxiv.org/abs/2511.21346) (2025) | Fork-join code converted to explicit continuations (Cilk-1 closures) for FPGA processing elements. |
| [Concordia](https://arxiv.org/abs/2606.23521) (2026) | Cooperative GPU safe points that save live registers and a label. |
| [Funky](https://arxiv.org/html/2510.15755v1) (2025) | FPGA eviction, checkpoint and migration at request boundaries. |

## 3. Established, plausible, speculative

### 3.1 What each device supports

| Device | Stop a running kernel | Save and resume it | Isolation between tenants |
|---|---|---|---|
| **Tenstorrent Wormhole** | No interrupts [E, third-party reverse engineering]. A soft-reset register exists. | Nothing found in the documentation read. L1 and DRAM survive a soft reset. | None found between Tensix tiles. Any tile can address any other tile's SRAM [E]. |
| **NVIDIA GPU** | Yes. Time-slice switching between contexts. | Resumes on the same GPU. The state is not exposed as a value. `cuda-checkpoint` waits for submitted work to finish [E]. | Address space per context. MIG adds separate cache banks, memory controllers and error isolation. MPS has no error isolation [E]. |
| **AMD GPU** | Yes. Compute wave save/restore (CWSR) [E]. | Yes, mid-kernel. Registers, local memory and PC go to a per-queue save area [E]. | Per-process GPU virtual memory. |
| **FPGA** | Research only: stop the clock and read back configuration. | Research prototype on a small Zynq-7000: about 3.1 ms save [E]. Funky saves only between requests [E]. | Coyote v2 gives each virtual FPGA its own MMU [E]. |
| **BlueField DPA (NIC)** | Watchdog only. A handler that overruns may be terminated with a fatal error, and the context must be rebuilt [E]. | Not mid-handler. Run to completion, then `reschedule`. The stack is not guaranteed to survive, but the heap does [E]. | Separate address space per process [E]. |
| **Linux eBPF** | Not needed. The verifier bounds the program before loading. | No, by design [P]. | By verification and restricted helper calls [E]. |

### 3.2 Tenstorrent in detail

- [E] Each Tensix tile has five small single-threaded RISC-V cores with fixed roles: two for data movement and three driving unpack, math and pack. The Metalium guide says they cannot switch tasks.
- [E] SRAM ("L1") is about 1.5 MB per tile. It is addressable memory, not a cache. DRAM is not in the cores' address space and is reached only by asynchronous network-on-chip (NoC) transfers plus barriers.
- [E] Kernels communicate through circular buffers: `reserve_back`/`push_back` on one side, `wait_front`/`pop_front` on the other. TT-Lang, the newer language, keeps this model as dataflow buffers and adds compile-time checks on block use.
- [E] On Wormhole there is no user/kernel mode split and no hypervisor. Source: an independent reverse-engineering article, not Tenstorrent.
- [E] The Watcher tool checks NoC addresses in software. It is a debugging aid, not a security boundary.
- [E] "Sub-devices" partition the cores but do not isolate them. An issue opened in October 2026 reports that a host-side L1 allocation can land on a circular buffer still in use by another sub-device. Both sides get wrong data and no error is raised.
- [P] Newer parts may differ. Watcher documents hardware exception reporting for Quasar only. I did not establish Blackhole's or Quasar's protection model.

**Gap:** Tenstorrent's ISA repository contains a `SystemSecurity.md` about isolation boundaries, plus a page on the baby RISC-V cores. Both failed to load twice because of a fetch-service limit. Read them before relying on the isolation row above.

### 3.3 GPU preemption costs

- [E] XSched, with 0.5 ms commands, reports P99 preemption latency of about 4 ms when only unsent commands are held back, about 0.5 ms when queued commands are also stopped, and 32 µs when the running command is interrupted (GV100).
- [E] XSched's queue-based interrupt method restarts the kernel from the beginning, so it needs idempotent kernels.
- [E] GPreempt reports preemption within 40 µs, including for non-idempotent work.
- [E] On two Jetson boards, the average context-switch overhead was above 200 µs. The full scheduling update reached about 1 ms.
- [E] Choosing *what* to save matters. In a 2016 study of Kepler- and Fermi-era GPUs, liveness analysis alone cut register context by 34.3% on average, and liveness plus compression by 91.5%.
- [E] Waiting for natural completion is unbounded in practice. The same study measured an average of 1,431 µs for one kernel, against roughly 4 µs for selective saving.

### 3.4 What software controls about cache

| Mechanism | What it gives | What it does not give |
|---|---|---|
| x86 L3/L2 allocation (Linux `resctrl`) | Limits which part of the cache a group may *fill* [E] | Control over hits. Moving a task to a smaller partition does not evict its old lines [E]. |
| Pseudo-locking | Preloads data into a region nobody else can fill [E] | A guarantee. The kernel documentation says so, and `WBINVD` or `CLFLUSH` can evict it. The source tree I opened enables it only for Broadwell-X and Goldmont/Goldmont Plus [E]. |
| `io_alloc` (AMD SDCIAE) | Reserves cache for device traffic [E] | Exclusivity. The portion is shared between hardware and software. |
| Arm MPAM through `resctrl` | L2/L3 portion bitmaps, bandwidth limits, occupancy counters [E for the v6 patch text] | Use on mismatched big/little designs. It also needs firmware tables. Code/data split was dropped from that series. |
| Arm DSU | L3 partitioning, with each core assigned to one of eight schemes [E, Agilex 5 page]. DSU-120 adds stashing and MPAM [E]. | Locking of particular lines. |
| Cache lockdown on Armv8 | Implementation defined. Arm staff say Cortex-A57 has none [E, forum]. | Portability |
| PCIe steering tags (TPH) | A *hint* placing DMA data near a chosen CPU [E] | A guarantee. Tags are platform-specific and need device, firmware and kernel support. |
| Intel DDIO | Device writes go to the last-level cache, two ways by default [E] | Scaling. It became a bottleneck past roughly 75 Gb/s on the tested system, because new packets evicted unprocessed ones [E]. |
| Tensix L1 | Direct placement of every byte [E] | Automatic reuse. The program must fit or stream. |

- [P] On CPUs, the useful contract is therefore "size the unit to fit and limit the neighbours", not "this data is in cache".
- [E] SRAM placement pays off when the problem fits. On Grayskull, softmax fused into an SRAM-resident kernel was 1.8 to 4.1 times faster than the dedicated version, but the fused form limited each core's block to about 707×707 values.

### 3.5 CXL

- [E] CXL 3.0 defines hardware coherence between hosts. Two 2026 papers say no hardware offering it is available. Today's shared pools rely on software flushing.
- [E] A four-server measurement (as reported by Tom's Hardware) found about 1 µs one-way visibility. A cross-server lock took a median of 3.7 µs uncontended and 132 µs at the 95th percentile under contention. The setup had no cross-host atomics.
- [E, conditional] A 2026 paper proves that when a host crashes, values another host has already observed survive, while unobserved ones may vanish. It rests on the authors' reading of the specification and covers single-store operations.
- [P] CXL is thus a shared *region* with partial failure, not a channel. Mapping it to call/reply hides the case where a writer dies halfway.

### 3.6 Where the unified construct fits and breaks

- [E] M3 shows that send, receive, reply and memory access can be enforced at the network interface, without trusting the core or accelerator behind it.
- [E] Handling JAX shows that effect handlers can be eliminated statically for a first-order accelerator target. Across an unbounded loop, only handlers that resume once at the end, or never resume, are supported.
- [P] That boundary matters for this project. Such a handler never needs its continuation as a value, so inside a hot accelerator loop effects are available but *suspension is not*.
- [P] A core blocked in `wait_front` is a suspended computation, but no other party has a handle to it. The producer advances a counter. That increment is anonymous, repeatable and carries no authority, unlike a receive ID.
- [P] So on-chip dataflow needs its own primitive: a bounded stream with credits. Encoding it as call/reply adds a return message per item and hides the pipelining that makes the hardware fast.

## 4. Proposed architecture: step machines with declared device guarantees

**A process is a set of steps over explicit state.**

```
Cell  = { code  : Hash            -- content address of a device-specific binary
        , label : StepId          -- which step runs next
        , live  : Region          -- all state that survives a yield
        , ports : Set Port }      -- streams, reply handles, region grants

step  : (label, live, inputs) -> (label', live', outputs, wait-set)
```

A step runs to completion. Between steps, the pair `(label, live)` *is* the continuation: finite, first-order and serialisable. A CPU process may also be preempted inside a step, but that is an implementation detail and never a portable continuation.

**Primitives (six):**

| Primitive | Meaning |
|---|---|
| `domain(dev, guarantees)` | Create an isolation domain, or refuse if the device cannot meet the guarantees |
| `grant(region, rights, domain)` / `revoke` | Give or remove access to a memory region |
| `call(port, msg) -> reply` | Control transfer with a one-shot reply handle |
| `stream(credits)`: `push`, `pop` | Bounded one-way flow. No reply handle. |
| `copy(src, dst) -> completion` | Split-phase bulk data movement |
| `reset(domain)` | Destroy a domain without its cooperation |

**Device guarantees are part of the domain's type:**

```
Guarantees = { stop    : MidStep | AtYield | ResetOnly
             , save    : Transparent | AtYield | None
             , protect : Hardware | Mediated | Verified | None
             , fault   : the set of domains lost when this one is reset }
```

Suggested values, all [P]:

| Device | stop | save | protect |
|---|---|---|---|
| CPU process | MidStep | AtYield (portable form) | Hardware |
| AMD GPU queue | MidStep | Transparent (same GPU type) | Hardware |
| NVIDIA context | MidStep | AtYield | Hardware |
| DPA thread | AtYield, or watchdog kill | AtYield | Hardware |
| FPGA region | AtYield | AtYield | Hardware (shell MMU) |
| Wormhole tile group | AtYield, or reset | AtYield | None, so one tenant per device |

**Invariants**

1. **Quiescence.** At a yield, no transfer started by the cell is outstanding, and stream credits are fully accounted for. Otherwise a late write can hit memory that has been reassigned.
2. **Completeness.** Everything needed to continue is in `live`. Registers, stack and FPGA flip-flops are dead at a yield.
3. **Single reply.** A reply handle is consumed at most once. If a domain is reset, the *supervisor* answers every outstanding handle with `Dead`, because the device cannot.
4. **Fault honesty.** Two mutually distrusting cells never share a reset set or an unprotected address space.
5. **Placement.** `live` has a declared size and a declared memory. On an SRAM device it is a hard limit. On a cached CPU it is a sizing hint.

```
host supervisor              device domain
     | call(step, reply r)        |
     |--------------------------->|  run step ... push/pop on streams
     |                            |  yield: drain transfers, write live
     |<---------------------------|  reply r = Yielded(label', live')
     |                            |
     | (no reply before deadline) |
     | reset(domain)              X  everything in its fault set is lost
     | r := Dead                     (the supervisor consumes the handle)
```

**What is new.** Step machines, safe points and explicit continuations are not new (Concordia, Bombyx, Cilk-1). Neither is network-level isolation (M3). The difference from M3x is that suspension is a compiler-produced value rather than a hardware snapshot, and that the device's guarantees are visible in the domain's type. The difference from XSched, whose levels resemble `stop`, is the addition of protection and fault scope. I did not find a system combining these, but my search was not exhaustive.

**Consequences for the QNX base**

- [P] A device's SRAM could be exposed as QNX typed memory. However, the documentation says new typed-memory regions can be added only during startup, which suits fixed boards better than hot-plugged devices.
- [P] Per-thread cache partition labels must be switched by the kernel. With a closed kernel, that depends on the vendor. One search found no QNX 8.0 documentation for MPAM or cache allocation, which is weak evidence of absence.

## 5. Strongest objection

**The step machine wins by redefining "process" until accelerators qualify.** A process in an operating system is something the system can stop against its will. A cell on Wormhole or in an FPGA region stops only if its code cooperates. If it does not, the only remedy is a reset that may destroy its neighbours. That is a batch job with a polite protocol. The `Guarantees` record then makes the failure explicit without fixing it: portable code must assume `AtYield`, `None` and a device-wide fault set, which is the glossary's second failure condition, "every program written for the worst case". Meanwhile the fastest device code consists of persistent streaming kernels that never yield, so the abstraction covers the control path and leaves the real computation as an opaque foreign call, which is the third failure condition.

**My partial answer.** Yield points can be placed by a compiler at stream-block boundaries, where little is live, and most programs need only `AtYield`. The objection stands wherever untrusted code runs on a device without hardware protection. There, the design should refuse to share rather than pretend.

## 6. One cheap experiment that could kill it

**Question:** can a streaming kernel yield often enough to be controllable, with small enough state, and without losing its speed?

**Setup.** One Tenstorrent card and one stock Metalium example with reader, compute and writer kernels, such as a multi-core matrix multiply. The official simulator `ttsim` can check correctness first, but should not be used for timing.

**Steps**

1. Measure baseline throughput.
2. At each block boundary, poll a flag in L1. If it is set, finish outstanding NoC transfers, drain the circular buffers, write `(label, live)` to a fixed region and return.
3. Sweep the polling interval from every block to every 1,024 blocks.
4. Record throughput with the flag never set, time from flag to quiescence, and size of `live`.
5. Yield at randomly chosen boundaries, reset the tiles, reload and continue. Compare the final output bit for bit with an uninterrupted run.

**The proposal is wrong if any of these holds:**

- No interval gives both under 10% throughput loss and under 1 ms to quiescence.
- `live` is routinely more than half of L1, so yielding amounts to copying the whole memory.
- Any resumed run differs from the uninterrupted one *after* all transfers are known to be drained. That would mean hidden state outside `live`, breaking invariant 2.

The thresholds are my judgement: 1 ms is about the GPU scheduling delay measured on Jetson. I have not run this experiment.

## 7. Answers to the owner's questions

**Can an accelerator kernel be a process?** Yes as a step machine, no as an arbitrary running program. AMD GPUs come closest to the ordinary meaning.

**Smallest set of primitives?** Six: `domain`, `grant`/`revoke`, `call`, `stream`, `copy`, `reset`. Call/reply alone is not enough. `stream` and `copy` carry most of the data on real accelerators, and `reset` is needed because a device cannot be trusted to answer.

**What happens to a one-shot continuation when things fail?** Device loss looks like network loss to the caller: no reply arrives. It is easier in one respect, because after a reset the supervisor *knows* the old computation cannot answer. That holds only if the reset also stops in-flight transfers, which must be checked per device.

**What moves with a function?**
- *Moves:* the code hash, label, live state and stream descriptions.
- *Becomes a remote reference:* device memory regions, queues and doorbells.
- *Must be refused:* raw device addresses, NoC coordinates, unfinished transfers, and binaries for another architecture unless portable IR travels too.

**Is anything achievable with cache-sized units?** Yes, but by different means:
- *SRAM machines:* the unit is a hard size limit, checkable at compile time.
- *CPUs:* size units to the private L2, partition the shared cache to limit neighbours, and never rely on residency for correctness [P].
- *Device input:* direct cache delivery helps only while consumers keep up.

**How is untrusted code contained?** It depends on the device. Use hardware protection on GPUs, FPGAs with an MMU shell, and the DPA. Use verification for small bounded handlers. On Wormhole-class devices, give the whole device to one tenant, or generate every NoC address in trusted code. The latter resembles AgileOS, which inserts access guards into GPU code [P].

**Can partial evaluation during serialisation help here?** Specialising a step to a known tile grid, buffer size and data shape is natural, since device binaries are already built that way. I found no evidence on when doing it *during transfer* beats doing it beforehand [S].

**Where does one abstraction become harmful?**
1. Treating streams as calls.
2. Treating shared CXL memory as a channel.
3. Using one word, "process", for both hardware-isolated and cooperative cells.
4. Treating a cache hint as a placement guarantee.

## 8. Sources

Unless marked otherwise, web pages were read through a fetch tool that returns extracts, not the raw page. Those entries are "part". Figures should be rechecked against the originals before publication.

**Tenstorrent**
- https://github.com/tenstorrent/tt-metal/blob/main/METALIUM_GUIDE.md : opened (part: extract)
- https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tt_metal/advanced_topics/memory_for_kernel_developers.html : opened (part: extract)
- https://docs.tenstorrent.com/tt-metal/latest/tt-metalium/tools/watcher.html : opened (part: extract)
- https://docs.tenstorrent.com/tt-lang/specs/TTLangSpecification.html : opened (part: page truncated)
- https://github.com/tenstorrent/tt-metal/issues/63472 : opened (part: extract)
- http://www.corsix.org/content/tt-wh-part5 : opened (part: extract; independent author)
- https://arxiv.org/pdf/2611.04740 : opened (part: extract; Tensix simulator, soft reset and memory sizes)
- https://arxiv.org/pdf/2407.13885 : opened (part: extract; attention in SRAM on Grayskull)
- https://github.com/tenstorrent/tt-isa-documentation : opened (part: README; names `ttsim`)
- https://deepwiki.com/tenstorrent/tt-isa-documentation : opened (part: overview; secondary source for the existence of `SystemSecurity.md`)

**GPUs**
- https://github.com/NVIDIA/cuda-checkpoint : opened (part: extract)
- https://docs.nvidia.com/datacenter/tesla/pdf/MIG_User_Guide.pdf : opened (part: first 100,000 characters)
- https://lists.freedesktop.org/archives/amd-gfx/2017-November/015892.html : opened (part: extract; CWSR patch)
- https://docs.kernel.org/7.1/gpu/amdgpu/userq.html : opened (part: extract)
- https://ipads.se.sjtu.edu.cn/zh/publications/osdi25-shen-weihang.pdf : opened (part: first 100,000 characters)
- https://www.usenix.org/conference/atc25/presentation/fan : opened (part: abstract; GPreempt)
- https://arxiv.org/pdf/2406.05221 : opened (part: extract; Jetson measurements)
- https://hzhou.wordpress.ncsu.edu/files/2022/12/sc16.pdf : opened (part: extract; lightweight context switching)
- https://arxiv.org/abs/2606.06697 : opened (part: abstract, sections II.C and III; AgileOS)
- https://arxiv.org/abs/2606.23521 : opened (part: abstract, JIT lowering and pause/resume text, limitations; Concordia)

**FPGA, NIC, near-memory**
- https://arxiv.org/html/2501.16205v3 : opened (part: extract; EPOCH, the Zynq-7000 save/restore figures)
- https://arxiv.org/html/2510.15755v1 : opened (part: first 100,000 characters; Funky)
- https://arxiv.org/html/2504.21538v1 : opened (part: first 100,000 characters; Coyote v2)
- https://networking-docs.nvidia.com/doca/archive/3-6-1/dpa-development : opened (part: extract)
- https://networking-docs.nvidia.com/doca/sdk/dpa-subsystem : opened (part: extract)
- https://networking-docs.nvidia.com/doca/sdk/doca-dpa : opened (part: first 100,000 characters)
- https://kernel.org/doc/html/latest/bpf/bpf_design_QA.html : opened (part: extract)
- https://arxiv.org/abs/2604.18120 : opened (part: alphaXiv's AI-generated report, not the paper; Proxics)

**Cache and interconnect**
- https://docs.kernel.org/7.3/filesystems/resctrl.html : opened (part: extract)
- https://git.zx2c4.com/linux-rng/plain/arch/x86/kernel/cpu/resctrl/pseudo_lock.c : opened (part: platform function; a developer tree, not checked against current mainline)
- https://lkml.iu.edu/hypermail/linux/kernel/2603.1/12040.html : opened (part: extract; MPAM documentation patch v6, merge status not checked)
- https://intel.com/content/www/us/en/docs/programmable/814346/25-1/cache-partitioning.html : opened (part: extract)
- https://documentation-service.arm.com/static/6473fbd016f0f201aa6b68f9 : opened (part: contents list and overview; DSU-120 manual)
- https://community.arm.com/support-forums/f/architectures-and-processors-forum/3028/does-armv8-soc-support-cache-lockdown : opened (part: extract)
- https://docs.kernel.org/7.3/PCI/tph.html : opened (part: extract)
- https://files.usenix.org/s3fs-public/cdn/atc20-farshin.pdf : opened (part: extract; DDIO)
- https://arxiv.org/pdf/2611.29335 : opened (part: first 100,000 characters; CXL crash semantics)
- https://netdevconf.org/0x1A/docs/netdev-0x1a-paper21-talk-paper.pdf : opened (part: extract)
- https://www.tomshardware.com/pc-components/dram/shared-cxl-memory-pools-come-with-steep-software-tax-that-could-stall-multi-server-scaling-ut-arlington-shares-real-world-test-that-measured-four-servers-sharing-the-same-pool-at-sc26 : opened (part: extract; press report, not the paper)

**Systems and languages**
- https://vodafone-chair.org/pbls/gerhard-fettweis/M3_A_HardwareOperating-System_Co-Design_to_Tame_Heterogeneous_Manycores.pdf : opened (part: extract)
- https://files.usenix.org/s3fs-public/cdn/atc19-asmussen.pdf : opened (part: extract; M3x)
- https://arxiv.org/abs/2611.03918 : opened (part: abstract, introduction, section 2 excerpts and the opening of section 5; Handling JAX)
- https://arxiv.org/abs/2511.21346 : opened (full; Bombyx)
- https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc_Typed_memory.html : opened (part: extract)

**Tried and not readable:** `SystemSecurity.md` and `WormholeB0/TensixTile/BabyRISCV/README.md` in `tenstorrent/tt-isa-documentation`. Nothing above is cited to them.
