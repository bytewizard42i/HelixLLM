# HelixLLM Architecture Decisions (ADR Log)

**Date:** 2026-12-20
**Status:** Consensus reached between John, Clara, and Penny — ready for staged experimentation
**Related:** [Compute-first demonstration](COMPUTE_FIRST.md) · [Node architecture](NODE_ARCHITECTURE.md) · [TestWired plan](TESTWIRED_PLAN.md) · [Twelve-node experiment](TWELVE_NODE_COMPUTE.md) · [Terry hosting plan](TERRY_COMPUTE_PLAN.md) · [Compute and asset gaps](COMPUTE_AND_ASSET_GAPS.md)

---

## Toolchain & version check (2026-12-20)

Verified against `docs.midnight.network/relnotes/support-matrix` (via `midnight-kapa`) and local checks on Penelope and Terry:

| Component | Currently installed | Target (Preview / Preprod / Mainnet) | Notes |
| --- | --- | --- | --- |
| Ledger | 9 | 9 | Preprod upgraded in place 9 Nov 2026 |
| Node (Midnight) | — | 2.1.300 (Preprod/Mainnet); 2.1.101 (Preview) | Runtime spec 2001300 on Preprod/Mainnet |
| Compact devtools (`compact`) | 0.5.3 | 0.5.3 | |
| Compact toolchain (`compact compile`) | **0.36.1** (Penelope) | **0.37.0** (language **0.29.0**) | Updated 4 Dec 2026. Install side-by-side with `compact update 0.37.0 --no-set-default` |
| Compact runtime | — | 0.22.0 | `@midnight-ntwrk/compact-runtime` |
| Compact JS | — | 6.1.0 | `@midnightntwrk/compact-js` (no hyphen) |
| Platform JS | — | 4.0.0 | `@midnightntwrk/platform-js` |
| Wallet SDK | — | 2.0.1 | `@midnightntwrk/wallet-sdk` (1.x cannot transact on Preprod) |
| Midnight.js | — | 6.0.0 | Accepts **only** ledger 9 contracts compiled with Compact **0.37.0** |
| testkit-js | — | 6.0.0 | |
| Midnight Indexer | — | 4.4.101 | Served via Blockfrost on Preprod |
| Proof server | **9.0.0** (Terry PoB) | **9.0.2** (separate Ember instance) | Local only (`http://localhost:6300`). Preserve Proof or Bluff's working `9.0.0` container |

---

## Accepted ADRs (D-1..D-4 resolved)

### ADR-001: Overlay architecture — neither a Cardano L2 nor pure Midnight

- **Context:** Earlier repo descriptions framed HelixCTW as a "Midnight-based L2 blockchain on Cardano."
- **Verified facts:**
  - Midnight is a **Cardano Partner Chain** (Substrate-based heterogeneous sidechain with its own validators, 6-second blocks, and direct observation of Cardano), **not** a Cardano L2.
  - Per Cardano's `suggest-scalability` guidance, **L1-first** is the default. Hydra Head (the only mainnet-ready Cardano L2) requires a **small, fixed, always-online** participant set. Emerging rollups (Midgard, Gummiworm) are pre-mainnet.
- **Decision:** Build HelixLLM / HelixCTW as an **off-chain decentralized compute and data overlay** that uses **Cardano L1 and Midnight as separate, minimal trust anchors** — never inside the token-generation hot path.
- **Consequence:** Do not couple TestWired to the C2M bridge (protocol-level bridge is one-way `cNIGHT -> mNIGHT` with governance checkpointing and no protocol-level M2C return path). Revisit Hydra only if a small, fixed, always-online operator group later needs high-frequency Cardano micropayments.

### ADR-002: Product thesis — authorized, verifiable, auditable inference (funded by users)

- **Decision (combines D-1 + John's business-model ruling + physics boundary):**
  - **HelixLLM is a peer-to-peer, user-funded, authorized, and verifiable decentralized AI inference network built for small-to-medium models (4B–32B).**
  - **Honest physics boundary:** We do **not** compete with H100 datacenters on single-prompt latency for frontier monoliths (NVLink ~900 GB/s / ~0.002 ms vs. home internet ~50–100 MB/s / ~20–60 ms = ~10,000x gap). Decentralized networks win on **parallel throughput for everyday models**, open audits, resilience, and user-owned economics.
  - **Economic model:** The people requesting inference fund the people supplying it (*"instead of paying Anthropic, we pay each other"*). Every participant can be both consumer and provider.
  - **Sequencing:** Prove the **compute side first** ([COMPUTE_FIRST.md](COMPUTE_FIRST.md)). Keep payment implementation out of the first milestone while keeping the funding source and accounting constraints explicit.

### ADR-003: Inference topology — replicate by default, partition purposefully

- **Verified evidence:**
  - [Two-host comparison](../experiments/qwen/two-host-report.json) (Penelope + Terry, 12 stages): **530 ms** first token, **8.61 tok/s** decode (~19.4% slower than single worker's **10.68 tok/s**), Terry peak **175.2 MiB**, 10,240-byte hidden vector per hop.
  - [Penelope 12-request burst benchmark](../experiments/evidence/penelope-burst.json) (192/192 answers matched):
    - 1 complete model: **8.38 s** median batch, **5.65 tok/s**, **2,384 MiB** peak.
    - **4 complete replicas**: **3.33 s** median batch, **14.23 tok/s** (**2.52× throughput**), **2,384 MiB** peak.
    - 4 sequential stages: **8.53 s** median batch, **5.61 tok/s**, **846 MiB** peak.
    - 12 sequential stages: **8.95 s** median batch, **5.36 tok/s**, **493 MiB** peak.
- **Decision:**
  - **Replicate whole models by default** for concurrent throughput.
  - **Partition when necessary** for memory capacity (preferring **2–4 fat stages** over 12 thin ones when crossing a network).
  - **Experiment with partitioning** for resilience and heterogeneous hardware.
  - **Privacy class selects topology (D-2):** Private prompts stay on a single trusted local worker until TEEs/confidentiality are solved. Maintain separate public and private queues.
- **Immediate worker-privacy fix identified:** `experiments/qwen/peer.py` / `worker.cpp` currently send the actual **token identifier** to intermediate workers even though only the first stage uses it. Remove unnecessary token IDs from intermediate workers. Intermediate activations still require protection — distributed execution remains **public/synthetic-only**.

### ADR-004: Supernode "complete Helix ledger" is a CFT coordination log, not a blockchain

- **Decision (D-3):** Closed federation first, using a **Raft-replicated coordination log** (etcd-style: leases, fencing tokens, membership, resource commitments, assignments, receipts, verification outcomes, disputes).
- **Quorum & governance:** **2-of-3** voting across three supernodes initially. Require **three independently controlled failure domains** before claiming decentralized coordination — three VMs on Terry remain a simulation of that arrangement.
- **Trade-off:** Crash-fault-tolerant (CFT), **not** Byzantine-fault-tolerant (BFT). Open enrollment requires a separate threat model, attestation, and dispute design.
- **Stateful verification caveat:** A receipt containing only input and output fingerprints **cannot** reproduce a stateful transformer stage. An observer also needs the **authorized activation history, attention (KV) cache state, exact weights, numerical runtime, and execution settings**. Define a reproducible audit procedure (starting with short/fixed-context fixtures) before claiming independently verified computation.

### ADR-005: Chain responsibilities and token-privacy reality

| Layer | Can attest | Cannot attest |
| --- | --- | --- |
| **Cardano Preprod** (tx metadata; structured CBOR byte chunks 1–64 B if using proposed `CIP-0190` label `309`) | A commitment existed by block N from a known signer | Truthfulness of metrics, machine count, timing |
| **Midnight Preprod** (Compact contract + private witness) | Operator authorization membership; one-time challenge consumption (nullifier); minimal disclosed commitment | Which model ran, accuracy of any activation |
| **Reproducible stage audit** | Stage computed what it claimed given exact context/state/weights/runtime | That the input was the user's real prompt |
| **TEE attestation (future)** | Binary/model/host identity and prompt confidentiality | Semantic correctness of an answer |

- **High-value Cardano artifact:** Anchor a **publisher-signed model manifest** (weights digest, tokenizer, prompt template, quantization, license, runtime pins) on Cardano so every receipt, grant, and benchmark references one immutable `model_id`.
- **Cardano Archive boundary:** Mainnet-only (launched 18 Dec 2026); keep outside Preprod experiments. Reserve for small, intentionally public documents whose full bytes must outlive our servers. Never use for model weights (16,384-byte tx ceiling => >152,588 txs for a 2.5 GB model before overhead) or private/revocable data (even encrypted).
- **Token-privacy rule (Midnight docs):** **NIGHT is always unshielded** (balances/transfers public), **DUST is shielded and non-transferable** (fee resource generated by NIGHT), and tokens cannot move between shielded and unshielded pools. Future private compute payments require a **shielded custom/contract token** (`mintShieldedToken` / `sendShielded` / `receiveShielded`). On Mainnet, cNIGHT-funded wallets generate DUST but hold no native NIGHT inside Midnight wallets.

### ADR-006: VM sizing — ramp 3 → 6 → 12 for control-plane lab

- **Decision:** Do **not** build "12 VMs for throughput + 12 VMs for redundancy" on Terry.
  - **Terry memory reality:** ~19.2 GiB usable RAM; Proof or Bluff proof server recorded up to **13.69 GiB** (14 GiB cap). Combined guest memory: `12 × 384 MiB = 4.5 GiB`, `12 × 512 MiB = 6 GiB`, `12 × 768 MiB = 9 GiB` (plus overhead).
  - **Staged launch:** Ramp control-plane guests (**no models**) **3 → 6 → 12**, measuring memory and proof-server health at each stage, **only** inside a reserved idle window with enforced cgroup limits.
  - **Reporting rule:** Always count **physical machines, independent operators, sites, processes, and identities** separately. Never let VM counts stand in for hardware or independent operators.

### ADR-007: DIDzM identity mapping

- **Node enrollment** -> DIDz credential (rotatable key, operator commitment, failure domain).
- **Job grant** -> AgenticDID scoped grant (purpose, `model_id`, layer range, expiry, challenge), checked at admission and before delivery.
- **Equipment claim** -> RWAz object.
- **Action enforcement** -> TaskFence gate before every non-public job (**note:** preserve existing TaskFence freeze; treat live integration as a future dependency).
- **Synthetic actors & adverse cases** -> TestTown.

### ADR-008: Resource accounting (prerequisite for payments)

- Measure **CPU time, peak memory, bandwidth, and useful completed work** separately from attempted work.
- **One billable answer rule:** Twelve workers contributing to one token/answer receive proportional credit for their stages without counting twelve generated tokens or twelve customer charges.
- Failed attempts, replays, and duplicated receipts never create extra customer charges.

### ADR-009: Worker reputation, unpredictable audit challenges, and disputes

- Select audit challenges **after** workers commit their results, using unpredictable, independently chosen challenges (public/synthetic workloads only until TEEs; never duplicate private prompts across untrusted nodes).
- Include reproducible execution context and an explicit dispute/resolution process.
- Track worker reliability and historical performance to feed `architecture/policy.py` scheduling decisions.

### ADR-010: Model and runtime identity, reproducibility, and version migration

- Pin weights digest, quantization, tokenizer, prompt template, license, numerical runtime, and library digests into one immutable manifest per release.
- Handle version migration explicitly alongside old indexes/manifests; reject silent fallback to a different model or runtime.

### ADR-011: Automatic recovery, spare capacity, coordinator replacement, and partitions

- Cover loss of worker, loss of coordinator, network partition, spare capacity allocation, and log replay reconstruction against an independent replica.
- Include network congestion, power consumption, memory pressure, reliability, and historical performance when auto-balancing new jobs.

### ADR-012: Economic sustainability and operator incentives (D-4)

- **Business model:** Customer-funded micropayments pay contributors (compute, memory, coordination, auditing, protocol maintenance) within one disclosed request budget. Avoid introducing a proprietary token initially; evaluate existing settlement assets first.
- **Measure real costs first:** Track electricity, bandwidth, hardware utilization, and unsuccessful computation.
- **Deferred implementation:** Prove the compute side and resource accounting first ([COMPUTE_FIRST.md](COMPUTE_FIRST.md)); use synthetic credits during early TestWired and design toward **preauthorized budgets -> incremental vouchers -> batched settlement**.

### ADR-013: Specialist routing / Agentic MoE (how small LLMs compose a larger system)

- **Context:** Splitting one giant dense model into thin layer pipelines forces **N internet hops *per token***, hitting the fiber latency wall.
- **Decision:** Favor **specialist routing (Agentic Mixture-of-Experts)** when scaling capability beyond one small model:
  - Participating nodes host **complete small-to-medium specialist LLMs** (coding, legal, math, medical, domain-specific fine-tunes) on a single 8–24 GB consumer GPU.
  - A router dispatches the **whole prompt once** to the 1–2 relevant specialists (**1–2 hops *per question***, not per token) and merges the final answer.
- **Why it fits HelixLLM:** Avoids NVLink/interconnect bottlenecks, enables clean per-specialist manifests and Ed25519 signed receipts, splits **one** customer fee across router + specialists via `architecture/accounting.py`, and lets operators earn from **niche domain expertise** (not just raw FLOPS).

### ADR-014: One Perfect Organ (Big Red Commerce Bank principle)

- **Date:** 2026-12-22
- **Ethos:** *"We don't want to make a million perfect checks — we want to make one perfect check and copy that format a million times."*
- **Decision:** Build and verify **one reproducible, latency-agnostic, truly disk-sharded multi-machine Organ** first (where no single worker holds the whole model on disk), then optimize latency via micro-batching, regional low-RTT clustering, and passive 7–30 day node profiling (`helix-profile`), before re-attaching Midnight privacy and DIDz/Cardano micropayments.
- **Full specification:** [ONE_PERFECT_ORGAN.md](ONE_PERFECT_ORGAN.md). Pre-Organ HelixCTW-era planning docs are preserved in [`archive/pre-organ-era/`](archive/pre-organ-era/).

---

## Resolved decisions (D-1..D-4)

| ID | Decision | Resolution |
| --- | --- | --- |
| **D-1** | Primary thesis | Authorized, verifiable, auditable decentralized inference — funded by users; distributed performance tracked as a research objective |
| **D-2** | Private prompt policy | Restricted to trusted local execution until TEEs/confidentiality are solved (separate public & private queues) |
| **D-3** | Initial governance | Closed federation first (**2-of-3** CFT supernodes), then independently operated nodes |
| **D-4** | Payment timing & asset | Compute first + explicit funding rule; synthetic credits during early TestWired; defer settlement asset until ADR-008 accounting is verified; avoid new proprietary token initially |
