# One Perfect Organ — HelixLLM's Goal, Ethos & Theory

**Date:** 2026-12-22
**Status:** Active **POC MVP** flagship direction (supersedes earlier HelixCTW-era planning archived in [`archive/pre-organ-era/`](archive/pre-organ-era/))
**Founding thesis article:** [`BRAVE_NEW_WORLD_II.md`](BRAVE_NEW_WORLD_II.md) *(John M. Santi — "Brave New World II: HelixCTW for Decentralized LLMs, RWAs, and Micropayments. The Future of DataCenters")*
**POC MVP Scope:** **NO payments. NO privacy yet.** Focus 100% on proving **one perfect Organ** — taking a datacenter and splitting it across shared computers (4 live physical hosts today, optional spinnable guests for control-plane tests, and potential first external collaborator **Mauricio**).

**Ethos (Free-range LLMs + the Big Red Commerce Bank principle):**

> **Free-range LLMs:** *Decentralization is freedom — no overlords to take, censor, or limit models that belong to the network.*
>
> **"We don't want to make a million perfect checks — we want to make *one* perfect check and copy that format a million times."**

For **HelixLLM**, that check is **one perfect Organ**: a reproducible, self-profiling, latency-agnostic, truly sharded multi-computer LLM module that **pools memory, disk, and compute** across ordinary machines where **no single node has to hold the whole model**. Once **one** Organ works cleanly and deterministically — *no matter how slow* — we optimize latency, add Midnight privacy, add DIDz/Cardano micropayments, and copy that format across the world.

---

## 1. How an AI Datacenter Actually Produces an Answer

Before spreading a datacenter across home computers, we have to be exact about what a datacenter actually *does* when a prompt arrives:

| Phase | What happens | Bottleneck | Frequency |
| --- | --- | --- | --- |
| **Prefill** | Reads the whole prompt at once and builds the **KV cache** (short-term attention memory). | **Compute (FLOPS)** | **Once** per request |
| **Decode** | Generates **one token at a time**, reading model weights + KV cache from memory for every token. | **Memory bandwidth** | **Once per output token** |

### Continuous batching (the datacenter secret)
A datacenter GPU does **not** finish User A before starting User B. On every step, it packs 32–256 users into one forward pass — reading the **exact same weights from memory once** to advance *every* user in the batch by 1 token.

### How much of a datacenter is dedicated to ONE user's prompt?
**Far less than most people assume:**
- **Model weights are 100% shared.** A 70B 4-bit model (~40 GB) is shared across every concurrent user — not duplicated per user.
- **Only the KV cache is dedicated to one user.** For a typical 4K-token prompt on a 70B grouped-query-attention model, that slice is roughly **~1–2 GB** of RAM.
- **At the exact millisecond of a decode step**, one user typically occupies **<1–3%** of a pod's GPU compute.
- **Why giant racks exist:** Not because *one user* needs 8× H100s of FLOPS, but because **all the weights must sit in fast memory together** so the system can read them cleanly for every user in the batch.

> **Key implication for HelixLLM:** To spread a datacenter across consumer hardware, we don't have to reproduce an H100's compute *per user* — we have to reproduce its **pooled memory** and **weight sharing across concurrent users**.

---

## 2. Two Strategies — And Why "Organs" Combine Both

| Strategy | What it does | Best for | Cost |
| --- | --- | --- | --- |
| **A. Split the weights across N nodes** *(true sharding — no single node holds the whole model)* | Each node stores & executes only its assigned layer range (e.g., 1/3 or 1/12 of the model). | **Models bigger than one machine's RAM/VRAM** (70B–400B) | Hidden vectors hop node-to-node between stages |
| **B. Full weights on M nodes, split the *users*** | Each node holds a full copy and serves whole requests independently. | **Models that fit on one machine** (4B–14B) — proven **`1.76×`** on our 4 hosts | Every node needs enough RAM/VRAM for the whole model |

**How Organs unite A and B:**
- **Inside one Organ** (nearby, low-RTT machines in the same LAN, metro, or fiber ring) → **Strategy A**: pool memory & disk so a model larger than any single member can live inside that Organ.
- **Across many Organs** (100s–1,000s of Organs globally) → **Strategy B**: replicate the Organ blueprint worldwide so closer Organs answer closer users.

### Additional datacenter patterns we can borrow over time
- **Micro-batch pipelining (latency hiding):** Keep 12+ requests inside a sharded pipeline simultaneously so every node stays busy. A single request still feels slow, **but total throughput scales**. Ideal for async/background jobs (research, summaries, coding agents, audits).
- **Disaggregated Prefill / Decode (Splitwise / DistServe pattern):** Run compute-heavy **Prefill** once on a strong GPU node, then hand off **Decode** to a closer memory-rich node or Organ.
- **Mixture-of-Experts (MoE) sparsity:** Large sparse models activate only **~5–10% of weights per token** — nodes hold distinct experts rather than duplicating a dense monolith.
- **Tensor parallelism (within a single layer):** **Skipped** across the internet — requires NVLink / microsecond interconnects.

---

## 3. Passive Node Profiling (7–30 Day Onboarding)

Before a computer joins an Organ, HelixLLM software should **never** trust a peak spec sheet. Instead, a lightweight passive profiler runs over **7–30 days** of normal real-world use and measures:

- **True usable headroom:** Free RAM, VRAM, and SSD space *during the owner's normal daily workload* (e.g., protecting background services like Terry's Proof or Bluff server).
- **Sustained performance & stability:** Actual tok/s, memory bandwidth, thermal throttling, sleep/reboot frequency, and reliable uptime windows.
- **Network topology:** Upload/download throughput and **pairwise RTT latency matrix to nearby peers** — the exact data used to cluster machines into low-latency **Organs**.

---

## 4. Our Verified Asset Inventory (as of 2026-12-22)

### Physical machines (4 live hosts, same operator/LAN)

| Machine | CPU / SIMD | RAM (total / free measured) | Storage | Existing roles |
| --- | --- | --- | --- | --- |
| **Penelope** (WSL2) | x86-64 **AVX2** + RTX 4060 (8 GB VRAM) | 32 GiB | Local SSD | Coordinator, fast worker, Voter #1, `ember-proof-server:9.0.2` |
| **Chuck** (native Ubuntu) | 8T **AVX2** | 31 GiB / **29 GiB free** | 562 GiB free | Full worker, Voter #2 |
| **Terry** (native Ubuntu) | 8T **AVX2** | 19 GiB / **15 GiB free** (+31 GiB swap) | 1.6 TB internal + **1.8 TB free Crucial X9** | Bounded worker (`4G` cap), PoB `9.0.0` (untouched), **10-model library** |
| **Sparkle** (`Desktop-Dad-1`, WSL2) | i7-2600 (8T), **`avx` + `sse4_2`** (no `avx2`) | 15 GiB / **15 GiB free** | **942 GiB free** | Voter #3, independent observer, accounting auditor, Sandy Bridge worker |

### Stored LLMs on Terry (`/media/j5i/j5i-media/HelixCTW/ollama/models/...`, ~30.2 GB total)
All 10 manifests verified on disk:
`qwen3` · `llama3.2` · `gemma3` · `phi4-mini` · `qwen2.5-coder` · `deepseek-r1` · `mistral` · `granite3.3` · `smollm2` · `nemotron-mini`.

### Software & ecosystem assets
- **`TestTownDIDz`** (`/home/js/DIDzMonolith/TestTownDIDz`): **The nouns** — synthetic dossiers, authorities, intents, public wallet halves, and villain impostors.
- **`TestTownAgents`** (`/home/js/DIDzMonolith/TestTownAgents`): **The verbs** — autonomous, reproducible agent swarms for testing, chaos drills, privacy audits, and two-way synergy with HelixLLM.
- **`HelixLLM` proven baseline (preserved):**
  - 4-host tail-aware replicated burst: **`10.04 tok/s` (`1.76×` vs. Penelope)**, 48/48 exact tokens.
  - Live **2-of-3** quorum (`Penelope + Chuck + Sparkle`): `3/3 → 2/3 → 1/3`.
  - Live **dual-Preprod `MATCHED`** evidence (`Cardano` + `Midnight`) & 5-way batched `43.20 tADA` settlement.
- **Status of the "12 VMs":** Confirmed via live check (`virsh list --all` → `NO_LIBVIRT_VMS`) — there are **no persistent 12 VMs** on Terry right now. Terry has a **single proven disposable cold-start guest harness** (`experiments/qwen/guest.py`, 0.483 s boot/shutdown) that we can ramp (`3 → 6 → 12`) in reserved idle windows for control-plane testing only.

- **Collaborator horizon:** **Mauricio** has offered interest in joining with additional resources — a strong candidate for our first **external, independent operator node** (using our outbound-only `architecture/pull_worker.py` with zero inbound port forwarding).

---

## 5. Revised POC MVP Build Sequence — "One Perfect Organ" (No Payments, No Privacy Yet)

We intentionally defer **both payments and privacy** so every ounce of focus proves **one perfect, reproducible Organ** first:

| Phase | Goal | Exit proof |
| --- | --- | --- |
| **Phase 1 — True Sharded Organ** *(Verified on 3 physical hosts!)* | Split `qwen3:4b` into **3 separate physical shard files** (`shard-0.bin` 995.47 MiB, `shard-1.bin` 676.36 MiB, `shard-2.bin` 1,008.37 MiB). **Zero workers open or map the full model file.** | **DONE** on **`Penelope (shard-0) + Chuck (shard-1) + Terry (shard-2)`**: **`any_worker_holds_full_model: false`**, **12/12 tokens & 12/12 full score digests exact**, decode **2.84–4.42 tok/s**, Terry PoB `9.0.0` healthy ([`phase1-three-host-true-sharded-organ.json`](../experiments/evidence/phase1-three-host-true-sharded-organ.json)). |
| **Phase 2 — Async Micro-Batch Pipeline** *(Verified!)* | Push 12 concurrent requests through the **true disk-sharded Organ** using multi-slot shared-weight KV caches (`pipe_worker.cpp`), comparing serial (`c=1`) vs. pipelined (`c=3`) on LAN and `+30 ms` simulated WAN hops. | **DONE** on `Penelope + Terry` (`48/48` exact tokens & full score digests): LAN jumped **`2.63 -> 5.83 tok/s` (`2.22×`)**; **`+30 ms` WAN jumped `2.50 -> 5.75 tok/s` (`2.30×`)** — adding `+30 ms`/hop cost only **`1.4%`** pipelined throughput! ([`phase2-microbatch-pipeline.json`](../experiments/evidence/phase2-microbatch-pipeline.json)). |
| **Phase 3 — Passive Node Profiler + External Node (Mauricio)** *(Verified!)* | Built pure-stdlib zero-dependency [`helix_profile.py`](../experiments/organ/helix_profile.py) + [`organ_builder.py`](../experiments/organ/organ_builder.py) (`2/2` tests). Auto-detects port `6300` proof servers (reserves 14 GiB + 4 GiB OS margin), measures pairwise TCP RTT, clusters low-RTT Organs, and outputs an onboarding command for **Mauricio**. | **DONE** live on `Penelope + Terry + Sparkle` ([`phase3-organ-topology.json`](../experiments/evidence/phase3-organ-topology.json)): auto-clustered `["penelope", "sparkle", "terry"]` (`3.24–7.31 ms` RTT), protected BOTH proof-server hosts automatically, assigned `shard-2.bin` to Terry (`251 MiB` margin), and excluded Sandy Bridge Sparkle to `dedicated_observers`. |
| **Phase 4 — Chaos, Recovery & Copy the Organ** *(Verified!)* | **Operation "Oh Shit"** (`run_phase4_oh_shit.py`): `SIGKILL` Chuck's `shard-1.bin` mid-flight during `Germany`, prove loud failure (`silent_fallback: false`), restart **only** Chuck, prove exact recovery on `Germany` + `Italy`, and emit the SHA-256-pinned **One Perfect Organ blueprint**. | **DONE** live on `Penelope + Chuck + Terry`: `BrokenPipeError` caught visibly, recovered `Germany (1.537 s)` & `Italy (1.495 s)` byte-for-byte exact, Terry PoB `9.0.0` healthy. Blueprint: [`one-perfect-organ-blueprint.json`](../experiments/evidence/one-perfect-organ-blueprint.json) · Evidence: [`phase4-oh-shit-chaos.json`](../experiments/evidence/phase4-oh-shit-chaos.json). *(Sparkle offline during check.)* |

**Explicitly parked for Post-MVP (already prototyped and preserved):**
- **Privacy & authorization** (Midnight `contracts/job-auth.compact`, local PII sanitization)
- **Micropayments & fee settlement** (DIDz, `architecture/accounting.py`, Cardano batched payouts)

---

## 6. What Stays Honest Throughout
- **Physics never bends:** Cross-internet serial hops are slow for a single prompt; **async micro-batching**, **regional Organs**, **Prefill/Decode splitting**, and **MoE sparsity** are how we work *around* physics rather than denying it.
- **No pretending VMs or one operator = decentralization:** Always report **physical hosts, operators, sites, and VMs** separately.
- **Private prompts stay local** until confidential compute (TEEs) or validated local sanitization is in place.
