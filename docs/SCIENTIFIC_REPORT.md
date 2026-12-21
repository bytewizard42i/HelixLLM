# HelixLLM (Ember V_1) — Scientific Progress & Evidence Report

**Date:** 2026-12-20
**Stage:** **TestWired** (Preview / Preprod test networks only; no Mainnet deployment)
**Evidence label:** `REALDEAL_TEST` for confirmed Preprod transactions; `SOURCE_ONLY` for offline code/simulator results

---

## 1. Abstract

HelixLLM investigates whether independent consumer computers can cooperatively execute a language model with **bit-exact reproducibility**, enforce **bounded, single-use authorization** without revealing private secrets, **timestamp verifiable evidence** on a public ledger, and account for contributor work under **one user-funded fee**. As of December 20, 2026, all four foundational building blocks are independently demonstrated in controlled experiments and live Preprod transactions. Payments/micropayments and multi-operatorWAN benchmarks remain future milestones.

---

## 2. Research Questions & Hypotheses

| ID | Question | Hypothesis | Status |
| --- | --- | --- | --- |
| **RQ-1** | Can two physically separate hosts execute one partitioned model identically? | With pinned weights, libraries, and greedy decoding, every output token and full logit vector matches byte-for-byte. | **Supported** (two-host Qwen3-4B trial) |
| **RQ-2** | Does replicating whole models outperform layer partitioning for concurrent queues? | For independent requests on one host, replicas scale aggregate throughput while partitioning lowers per-worker peak memory. | **Supported** (192-request Penelope burst; 2.52× throughput) |
| **RQ-3** | Can Midnight Preprod enforce bounded, single-use job authorization without leaking raw secrets? | Admin-issued commitments binding `(grantId, networkId, opHash, job, model, scope, nullifier, expiresAt)` block exact replay, fresh-challenge reuse, and cross-network misuse. | **Supported** (6/6 simulator + live Preprod contract & replay rejection) |
| **RQ-4** | Can Cardano Preprod provide tamper-evident timestamping of the same commitment? | Anchoring the SHA-256 digest under metadata label `16777` detects any 1-byte modification and pairs cleanly with Midnight via `policy.paired_status()`. | **Supported** (live M1 + paired anchor confirming on Preprod) |
| **RQ-5** | Does one user fee cleanly split across N contributors without double-paying? | Exact integer proportional allocation guarantees `sum(payouts) + refund == budget_units` and rejects duplicate jobs/receipts. | **Supported** (offline accounting ledger, 5/5 tests) |

---

## 3. Experimental Methodology & Pinned Environment

- **Model & runtime:** `qwen3:4b` (SHA-256 `3e4cb141...4e4f`, 36 decoder layers), Ollama `0.40.25`, `worker.cpp` linked against `libggml-cpu-haswell.so` + `libggml-base.so.1` with `-O3 -ffp-contract=off`.
- **Hardware:**
  - **Penelope:** x86-64 Ubuntu (WSL2), RTX 4060 Laptop (8 GB VRAM), 32 GB RAM.
  - **Terry:** Native Ubuntu, Intel i5-1135G7 (4C/8T), ~19.2 GiB usable RAM, 2 TB Crucial X9 SSD. Proof or Bluff proof server `9.0.0` (peak 13.69 GiB / 14 GiB cap) prioritized.
- **Blockchain toolchain (verified 2026-12-20 support matrix):**
  - **Midnight Preprod:** Ledger 9 (`protocolVersion: 2001300`), Compact `0.37.0` (`language_version 0.29`), runtime `0.22.0`, Midnight.js `6.0.0`, Wallet SDK `2.0.1`, local `ember-proof-server` `9.0.2` (`127.0.0.1:6300`).
  - **Cardano Preprod:** Network magic `1`, Conway era (epoch `332`), PyCardano `0.14.0`, free Koios Preprod (`https://preprod.koios.rest/api/v1`).

---

## 4. Quantitative Results

### 4.1 Experiment 1 — Two-host layer partitioning (`experiments/qwen/two-host-report.json`)

| Configuration | Hosts | Workers | First token (median) | Decode (median tok/s) | End-to-end (tok/s) | Largest worker peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single worker | 1 | 1 | 418 ms | 10.68 | 5.74 | 2,384 MiB |
| Local split | 1 | 12 | 451 ms | 9.96 | 5.28 | 493 MiB |
| Penelope + Terry split | 2 | 12 | 530 ms | 8.61 | 4.44 | 493 MiB (Terry: 175.2 MiB) |

- **Exactness:** 12/12 output tokens and 12/12 full 151,936-element score-vector SHA-256 digests matched byte-for-byte.
- **Cost:** Serial two-host decoding was **~19.4% slower** than the single-worker reference; Terry's individual peak dropped to **175.2 MiB**.
- **Privacy improvement applied (`8716ba9`):** Removed unnecessary token IDs from intermediate workers (`begin > 0`); only stage 0 receives token IDs.

### 4.2 Experiment 2 — Penelope 12-request burst (`experiments/evidence/penelope-burst.json`)

Four rounds × 12 simultaneous queued requests per layout (**192 total measured answers**; seeded order rotated across rounds):

| Layout | Correct answers | Median batch time | p95 request latency | Throughput (tok/s) | Largest worker peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 complete model | 48 / 48 | 8.38 s | 8.35 s | 5.65 | 2,384 MiB |
| **4 complete replicas** | **48 / 48** | **3.33 s** | **3.69 s** | **14.23 (2.52×)** | 2,384 MiB |
| 4 sequential stages | 48 / 48 | 8.53 s | 8.53 s | 5.61 | 846 MiB |
| 12 sequential stages | 48 / 48 | 8.95 s | 8.89 s | 5.36 | 493 MiB |

### 4.2b Experiment 2b — Real two-host full-model burst (`experiments/evidence/penelope-chuck-burst.json`)

Four rounds × 12 simultaneous queued requests across **Penelope (WSL2) + Chuck (native Ubuntu, 8T AVX2, 31 GiB)** (**144 total measured answers**, `local_simulation: false`, 0 retries, 0 failures):

| Layout | Correct answers | Median batch time | p95 request latency | Throughput (tok/s) | Work by host |
| --- | ---: | ---: | ---: | ---: | --- |
| Penelope alone | 48 / 48 | 8.30 s | 8.29 s | 5.78 | Penelope: 48 |
| Chuck alone | 48 / 48 | 23.37 s | 23.28 s | 2.05 | Chuck: 48 |
| **Penelope + Chuck (pair)** | **48 / 48** | **6.21 s** | **6.19 s** | **7.71 (1.33× faster)** | **Penelope: 36 · Chuck: 12** |

Natural work-stealing achieved **98.5% parallel scaling efficiency** (`7.71` vs. theoretical `7.83 tok/s`), balancing heterogeneous hardware cleanly (75% Penelope / 25% Chuck) with **144/144 byte-for-byte matching tokens and score-vector digests**.

### 4.2c Experiment 2c — Real 3-physical-host burst (`experiments/evidence/three-host-burst.json`)

Four rounds × 12 simultaneous queued requests across **Penelope (WSL2) + Chuck (native Ubuntu, 8T AVX2, 31 GiB) + Terry (native Ubuntu, 8T AVX2, 19 GiB, `MemoryMax=4G`, `Nice=15`)** (`local_simulation: false`, 96/96 exact token + full score-vector matches, Terry's `pob-terry-proof-server-1` verified `status: ok` before and after):

| Layout | Correct answers | Median batch time | Throughput (tok/s) | Speedup vs. Penelope | Work by host |
| --- | ---: | ---: | ---: | ---: | --- |
| Penelope alone | 48 / 48 | 8.45 s | 5.69 | 1.00× | Penelope: 48 |
| Penelope + Chuck (2 hosts, Exp 2b) | 48 / 48 | 6.21 s | 7.71 | 1.33× | Penelope: 36 · Chuck: 12 |
| **Penelope + Chuck + Terry (3 hosts)** | **48 / 48** | **5.64 s** | **8.52** | **1.50×** | **Penelope: 24 · Chuck: 12 · Terry: 12** |

### 4.2d Experiment 2d — Real 4-physical-host heterogeneous burst (`experiments/evidence/four-host-burst.json`)

Four rounds × 12 simultaneous queued requests across **Penelope + Chuck + Terry + Sparkle (`Desktop-Dad-1`, i7-2600 Sandy Bridge AVX, `worker-sandybridge`)** (`local_simulation: false`, **96/96 exact matching tokens**, Terry PoB `9.0.0` `status: ok` before & after):

| Cluster | Correct tokens | Median batch time | Throughput (tok/s) | Speedup vs. Penelope | Work by host |
| --- | ---: | ---: | ---: | ---: | --- |
| Penelope alone | 48 / 48 | 8.50 s | 5.65 | 1.00× | Penelope: 48 |
| **Penelope + Chuck + Terry (3 hosts, Exp 2c)** | 48 / 48 | **5.64 s** | **8.52** | **1.50×** | Penelope: 24 · Chuck: 12 · Terry: 12 |
| **All 4 hosts (+ Sparkle Sandy Bridge)** | 48 / 48 | 6.51 s | 7.37 | 1.31× | Penelope: 22 · Terry: 10 · Chuck: 8 · Sparkle: 8 |

- **Two scientific findings:**
  1. **Heterogeneous FP parity:** The 3 Haswell AVX2 hosts matched full 151,936-element score digests byte-for-byte; Sparkle (`libggml-cpu-sandybridge.so`) matched **all 48/48 output tokens** while honestly differing on score-vector digests (`score_digests_equal=False`).
  2. **Straggler effect on small queues:** With only 12 jobs per batch, Sparkle grabbing a late job caused the faster nodes to wait at batch end (`6.51 s` vs `5.64 s`), demonstrating why real schedulers need **tail-aware dispatch / larger queues** (the exact motivation for `architecture/policy.py`).

### 4.3 Experiment 3 — On-chain `TestWired` evidence (`REALDEAL_TEST`)

| Milestone | Network | Key identifiers | Verified result |
| --- | --- | --- | --- |
| **M1 (Report anchor)** | Cardano Preprod | TX `5b87172c0533ea2ec6890a5b9be5262015931564338944bcfa943a32a6c36d4b`, block **`5,553,865`**, fee `173,137` lovelace, label `16777`, SHA-256 `d0b76a71...1a7e7` | Read-back **`MATCHED`**; 1-byte-flip **`MISMATCH`** (`exit 1`) |
| **M2 (Bounded grant contract)** | Midnight Preprod | Contract **`4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6`** · deploy `008766e8...551f` · `enrollOperator` `00401740...15de` (block `3,926,522`) · `issueGrant` (confirmed) · `authorizeJob` `00cc89a0...06c5` (block `3,926,627`) · receipt `8f927d1c...5739` | Live ledger read-back: all **6/6** assertions `true` (`accepted_jobs_size = "1"`); replay rejected (`failed assert: challenge already used`) |
| **Paired anchor** | Cardano Preprod + Midnight Preprod | Shared commitment: M2 `receipt_digest` (`8f927d1c...5739`) confirmed on Cardano block **`5,554,112`** (`e16959c1...b538`) and Midnight block **`3,926,627`** (`00cc89a0...06c5`) | **`policy.paired_status() = MATCHED`** (`anchors/paired-preprod-evidence.json`) |

### 4.4 Automated Verification Matrix

| Suite | Tests | Result |
| --- | ---: | --- |
| `experiments/qwen` (verifier, burst, two-host burst) | 19 | **19 / 19 OK** |
| `architecture` (policy + accounting ledger) | 9 | **9 / 9 OK** |
| `anchors` (metadata hardening + paired reconciliation) | 7 | **7 / 7 OK** |
| `contracts` (Compact `0.29` / runtime `0.22.0` Vitest) | 6 | **6 / 6 OK** |
| **Total** | **41** | **41 / 41 OK** |

---

## 5. Threats to Validity & Honest Limitations

1. **Single operator / limited failure domains:** Penelope and Terry share one operator and site; Chuck (`192.168.1.101`) was offline during this phase.
2. **Confidentiality:** Intermediate hidden activations can leak inputs (inversion attacks). Distributed execution remains restricted to **public/synthetic** fixtures until TEEs/confidential compute are integrated.
3. **What blockchains prove:** On-chain records attest **commitment inclusion and encoded authorization rules** — not physical machine count, truthful timing, or faithful neural computation.
4. **Mainnet vs. Preprod:** Preprod uses tNIGHT/tDUST; Mainnet cNIGHT wallets do not automatically hold native NIGHT inside Midnight wallets.
5. **Single-source M1 reader:** Koios both submitted and read back M1; a second independent Preprod reader (e.g., Cardanoscan or Blockfrost) is recommended for full reader independence.
6. **Self-hosted indexer parked:** Dedicated 32 GB host required (Terry's ~19.2 GiB RAM is insufficient alongside Proof or Bluff). See [INDEXER_FEASIBILITY.md](INDEXER_FEASIBILITY.md).

---

## 6. Reproducible Verification Commands

```bash
python3 -B experiments/qwen/verify.py
python3 -B experiments/qwen/burst.py --verify experiments/evidence/penelope-burst.json
python3 -B -m unittest discover -s experiments/qwen -v
python3 -B -m unittest discover -s architecture -v
python3 -B -m unittest discover -s anchors -v
(cd contracts && npm test)
node contracts/check-preview.mjs
python3 -B anchors/cardano_anchor.py verify 5b87172c0533ea2ec6890a5b9be5262015931564338944bcfa943a32a6c36d4b experiments/qwen/two-host-report.json --run-id ember-v1-two-host-baseline
```

---

## 7. Next Milestones

1. **Two-host full-model burst** across Penelope + Chuck (or Terry) using `experiments/qwen/two_host_burst.py` to measure real multi-machine concurrent throughput.
2. **Track A control-plane lab** on Terry: ramp cold-start no-model guests `3 → 6 → 12` (enrollment, fenced leases, 2-of-3 quorum, coordinator loss/replay, safe drain, duplicate receipt rejection).
3. **Stateful single-stage audit** (ADR-009): specify reproducible execution context (activation history, KV cache, weights, runtime) + post-commit unpredictable audit challenge selection.
4. **Preprod micropayments** (ADR-012): wire preauthorized budgets → incremental vouchers → batched settlement → unspent-budget refund using existing settlement assets (no new proprietary token).
