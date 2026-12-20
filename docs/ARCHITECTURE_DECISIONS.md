# HelixLLM Architecture Decisions (ADR Log)

**Date:** 2026-12-20
**Status:** Working architecture decisions and open choices for Ember V_1 / HelixLLM
**Related:** [Node architecture](NODE_ARCHITECTURE.md) · [TestWired plan](TESTWIRED_PLAN.md) · [Twelve-node experiment](TWELVE_NODE_COMPUTE.md) · [Terry hosting plan](TERRY_COMPUTE_PLAN.md) · [Compute and asset gaps](COMPUTE_AND_ASSET_GAPS.md)

---

## Toolchain & version check (2026-12-20)

Verified against `docs.midnight.network/relnotes/support-matrix` (via `midnight-kapa`) and `compact check` on Penelope:

| Component | Support matrix (Preview / Preprod / Mainnet) | Notes |
| --- | --- | --- |
| Ledger | 9 | Preprod upgraded in place 9 Nov 2026 |
| Node (Midnight) | 2.1.300 (Preprod/Mainnet); 2.1.101 (Preview) | Runtime spec 2001300 on Preprod/Mainnet |
| Compact devtools (`compact`) | 0.5.3 | |
| Compact toolchain (`compact compile`) | **0.37.0** (language **0.29.0**) | Updated 4 Dec 2026. Penelope currently has **0.36.1** and needs `compact update 0.37.0` before Preprod work |
| Compact runtime | 0.22.0 | `@midnight-ntwrk/compact-runtime` |
| Compact JS | 6.1.0 | `@midnightntwrk/compact-js` (no hyphen) |
| Platform JS | 4.0.0 | `@midnightntwrk/platform-js` |
| Wallet SDK | 2.0.1 | `@midnightntwrk/wallet-sdk` (1.x cannot transact on Preprod) |
| Midnight.js | 6.0.0 | Accepts **only** ledger 9 contracts compiled with Compact **0.37.0** |
| testkit-js | 6.0.0 | |
| Midnight Indexer | 4.4.101 | Served via Blockfrost on Preprod |
| Proof server | 9.0.2 | Local only (`http://localhost:6300`) |

---

## Accepted / Recommended ADRs

### ADR-001: Overlay architecture — neither a Cardano L2 nor pure Midnight

- **Context:** Earlier repo descriptions framed HelixCTW as a "Midnight-based L2 blockchain on Cardano."
- **Facts verified against official docs:**
  - Midnight is a **Cardano Partner Chain** (Substrate-based heterogeneous sidechain with its own validators, 6-second blocks, and direct observation of Cardano), **not** a Cardano L2.
  - Per Cardano's `suggest-scalability` guidance, **L1-first** is the default. Hydra Head (the only mainnet-ready Cardano L2) requires a **small, fixed, always-online** participant set. Emerging rollups (Midgard, Gummiworm) are pre-mainnet.
- **Decision:** Build HelixLLM / HelixCTW as an **off-chain decentralized compute and data overlay** that uses **Cardano L1 and Midnight as separate, minimal trust anchors** — never inside the token-generation hot path.
- **Consequence:** Do not couple TestWired to the C2M bridge (protocol-level bridge is one-way `cNIGHT -> mNIGHT` with governance checkpointing and no protocol-level M2C return path). Revisit Hydra only if a small, fixed, always-online operator group later needs high-frequency Cardano micropayments.

### ADR-002: Product thesis — compliant, auditable inference (not raw compute speed)

- **Context:** The repo currently carries three distinct claims:
  - **A.** Deterministic partitioning reproduces one model byte-for-byte across workers (**done** on two hosts).
  - **B.** Decentralized compute improves raw speed (**not shown** — the 2-host split was ~19.4% slower serially).
  - **C.** Authorized, auditable, privacy-respecting inference using DIDzM identity and dual-chain evidence (**designed, nothing on-chain yet**).
- **Recommended decision (pending John's confirmation):** Make **C the thesis** and treat **A** as the capability that enables per-stage commitments and single-stage re-execution auditing. Do not sell B against dedicated GPU hosts or frameworks like vLLM/Petals.

### ADR-003: Inference topology — replicate by default, partition only when needed

- **Context:** In the recorded [two-host report](../experiments/qwen/two-host-report.json), each generated token traverses 12 stages in series, sending a 10,240-byte hidden vector per hop:
  - Local single worker: **418 ms** first token, **10.68 tok/s** decode (5.74 tok/s e2e), **2,384 MiB** peak.
  - Local 12-worker split: **451 ms** first token, **9.96 tok/s** decode (5.28 tok/s e2e), **493 MiB** largest worker peak.
  - Penelope + Terry 12-worker split: **530 ms** first token, **8.61 tok/s** decode (4.44 tok/s e2e, **~19.4% slower** than single), Terry peak **175.2 MiB**.
- **Decision:**
  - **Replicate whole models by default** to scale concurrent throughput.
  - **Partition only when a model does not fit one worker**, and prefer **2–4 fat stages** over 12 thin ones unless pipelining with micro-batching is proven faster at matched concurrency.
  - **Privacy class selects topology:** hidden activations can leak inputs (inversion attacks). Private prompts belong on a single trusted worker (owner's machine or a future TEE-attested node); public/synthetic jobs can replicate or split freely. Maintain separate queues.

### ADR-004: Supernode "complete Helix ledger" is a coordination log, not a blockchain

- **Decision:** Keep the supernode event history as a **Raft-replicated coordination log** (etcd-style: leases, fencing tokens, membership, receipts).
- **Trade-offs:** Crash-fault-tolerant (2-of-3 quorum across three supernodes), **not** Byzantine-fault-tolerant. Appropriate for a closed federation / TestWired; open enrollment requires a separate threat model, attestation, and dispute design.
- **Verification spine:** Signed stage receipts (`prior receipt, input commitment, output commitment, model digest, layer range, worker signature`) enable **deterministic single-stage re-execution** by an independent observer — far more practical than zkML at 4B parameters.

### ADR-005: Chain responsibilities and token-privacy reality

| Layer | Can attest | Cannot attest |
| --- | --- | --- |
| **Cardano Preprod** (tx metadata; structured CBOR byte chunks 1–64 B if using proposed `CIP-0190` label `309`) | A commitment existed by block N from a known signer | Truthfulness of metrics, machine count, timing |
| **Midnight Preprod** (Compact contract + private witness) | Operator authorization membership; one-time challenge consumption (nullifier); minimal disclosed commitment | Which model ran, accuracy of any activation |
| **Signed stage receipts + re-execution** | Stage computed what it claimed from its input | That the input was the user's real prompt |
| **TEE attestation (future)** | Binary/model/host identity and prompt confidentiality | Semantic correctness of an answer |

- **High-value Cardano artifact:** Anchor a **publisher-signed model manifest** (weights digest, tokenizer, prompt template, quantization, license, runtime pins) on Cardano so every receipt, grant, and benchmark references one immutable `model_id`.
- **Cardano Archive boundary:** Launched on Cardano Mainnet (18 Dec 2026); keep it outside Preprod experiments. Reserve it only for small, intentionally public documents whose full bytes must outlive our servers. Never use it for model weights (16,384-byte tx ceiling => >152,588 txs for a 2.5 GB model before overhead) or private/revocable data (even encrypted).
- **Token-privacy rule (Midnight docs):** **NIGHT is always unshielded** (balances/transfers public), **DUST is shielded and non-transferable** (fee resource generated by NIGHT), and tokens cannot move between shielded and unshielded pools. Future private compute payments require a **shielded custom/contract token** (`mintShieldedToken` / `sendShielded` / `receiveShielded`). On Mainnet, cNIGHT-funded wallets generate DUST but hold no native NIGHT inside Midnight wallets.
- **Payments deferral:** Use synthetic credits for all of TestWired; design toward off-chain incremental vouchers with batch settlement (x402 pattern).

### ADR-006: VM sizing — control-plane lab vs real inference vs decentralization

- **Decision:** Do **not** build "12 VMs for throughput + 12 VMs for redundancy" on Terry.
  - **Throughput is silicon-bound:** Terry has 4 cores / 8 threads and ~19 GiB usable RAM, with the Proof or Bluff proof server recorded up to **13.69 GiB** (14 GiB cap). Twelve model-running VMs on Terry slice the same 4 cores thinner rather than adding throughput.
  - **Redundancy is a replication factor (RF 2–3), not a spare-VM count**, and **decentralization requires independent operators/failure domains**, not more processes on one box.
- **Use Terry's disposable VMs for the control plane:** 12 tiny cold-start guests (~384–768 MiB each, **no model**, ~4.5 GiB total) are ideal for testing enrollment, leases, fencing tokens, coordinator loss, etcd quorum, drain/rebalance, duplicate receipts, and `policy.py` admission under conflicting reports.
- **Reporting rule:** Always count **physical machines, independent operators, sites, processes, and identities** separately.

### ADR-007: DIDzM identity mapping

- **Node enrollment** -> DIDz credential (rotatable key, operator commitment, failure domain).
- **Job grant** -> AgenticDID scoped grant (purpose, `model_id`, layer range, expiry, challenge), checked at admission and before delivery.
- **Equipment claim** -> RWAz object.
- **Action enforcement** -> TaskFence gate before every non-public job.
- **Synthetic actors & adverse cases** -> TestTown.

---

## Open decisions (pending John's confirmation)

| ID | Question | Current lean |
| --- | --- | --- |
| D-1 | Primary thesis: compute marketplace (B) vs compliant, auditable inference (C)? | **C** |
| D-2 | Private prompt policy: single trusted worker until TEEs? | **Yes** (separate public & private queues) |
| D-3 | Initial 12-node governance: closed federation vs open enrollment? | **Closed federation** (crash-fault-tolerant first) |
| D-4 | First paid settlement asset/chain after TestWired? | Synthetic -> Cardano public vouchers -> Midnight shielded credit |
