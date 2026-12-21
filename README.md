# HelixLLM — Ember V_1

> **Instead of paying hyperscalers for everyday AI, we pay each other.**
> **HelixLLM** is a peer-to-peer, user-funded, authorized, and verifiable decentralized inference network built for **small-to-medium models (4B–32B)** — where every participant can contribute compute, earn micropayments, and audit every receipt on **Cardano** and **Midnight**.

**Stage:** `TestWired` *(Preview / Preprod test networks only — no Mainnet deployment)*
**One-command proof:** `python3 -B scripts/full_testwired_showcase.py` -> `"all_checks_passed": true`

[Scientific report](docs/SCIENTIFIC_REPORT.md) · [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md) · [TestWired plan](docs/TESTWIRED_PLAN.md) · [Node architecture](docs/NODE_ARCHITECTURE.md) · [Meet Ember V_1](docs/EMBER_V_1.md)

---

## Why Anyone Cares

> **Centralized AI sells *speed*. HelixLLM sells *proof, permission, and ownership* — for the millions of AI decisions where "trust us" isn't good enough.**

1. **The lawsuit / insurance claim (verifiable):** Six months later, when a regulator asks *"Which exact model answered, was it allowed to run, and were the logs altered?"* — a pinned model manifest, Ed25519 signed receipt, and Cardano timestamp answer with math instead of *"trust us."*
2. **The runaway AI agent (policy-bound):** API keys let rogue agents loop and drain cards. With Midnight, every call requires a **single-use, expiring grant bound to one job, one model, one scope, and one budget** — once spent or revoked, even a compromised agent cannot replay it.
3. **The vendor-lock-in / margin trap (user-owned):** Instead of renting intelligence forever while hardware sits idle, a co-op, university, lab, or Build Club network runs its own pool, splits fees fairly with automatic accounting, and keeps the value inside the network.

---

## Why Small-to-Medium Models Win Decentralized

We do **not** try to beat an H100 datacenter on a single giant 400B-parameter prompt over home internet. Physics decides that race before a single line of code runs:

| Factor | H100 Datacenter | Home PCs on the Internet | Gap |
| --- | --- | --- | --- |
| **Interconnect bandwidth** | NVLink: **900 GB/s** | Home upload: **~50–100 MB/s** | **~10,000x slower** |
| **Latency per hop** | **~0.002 ms** (microseconds) | **~20–60 ms** (milliseconds) | **~10,000x slower** |
| **Memory per box** | **80–192 GB HBM** (~3.3 TB/s) | **8–24 GB VRAM** (~50 GB/s RAM) | **~10–60x slower** |
| **Reliability** | Identical hardware, 99.99% uptime | Heterogeneous CPUs/GPUs, sleeps, reboots | Always noisy |

**Our lane — the "BitTorrent / Airbnb of everyday AI":**
- **10,000 nodes running full small-to-medium models (4B–32B)** serving **10,000 users at once** — zero giant hidden vectors crossing the internet per token, near-linear scaling, lower cost, censorship-resistant, and **user-owned economics**.
- **Specialist routing / Agentic MoE (ADR-013):** Instead of hopping layers *per token*, a router dispatches a whole question **once** to 1–2 complete small specialist LLMs (coding, legal, math, domain fine-tunes) — **1–2 hops per question**, clean receipts per specialist, and one user fee split across contributors.
- **Layer partitioning** stays available for oversized models that exceed one machine's RAM, with its latency cost measured honestly.
- **Private prompts stay local** until confidential hardware (TEEs) is ready.

---

## Live Verified Results (All Real, Zero Simulations)

### 1 -> 2 -> 3 -> 4 Physical Host Scaling (`qwen3:4b`, `local_simulation: false`)

| Cluster | Exact Tokens | Median 12-Req Batch | Throughput | Speedup vs. Penelope | Work Split |
| --- | ---: | ---: | ---: | ---: | --- |
| **1 host** — Penelope alone | 48 / 48 | 8.50 s | 5.65 tok/s | 1.00x | P: 48 |
| **2 hosts** — Penelope + Chuck | 48 / 48 | 6.21 s | 7.71 tok/s | **1.33x** *(98.5% eff.)* | P: 36 · C: 12 |
| **3 hosts** — **Penelope + Chuck + Terry** | **48 / 48** | **5.64 s** | **8.52 tok/s** | **1.50x** | **P: 24 · C: 12 · T: 12** |
| **4 hosts** — **+ Sparkle (naive queue)** | 48 / 48 | 6.51 s | 7.37 tok/s | 1.31x *(straggler lesson)* | P: 22 · T: 10 · C: 8 · S: 8 |
| **4 hosts** — **+ Sparkle (tail-aware)** | **48 / 48** | **4.79 s** | **10.04 tok/s** | **`1.76x` (+36% vs. naive!)** | **P: 26 · T: 12 · C: 6 · S: 4** |

- **Earlier local burst (Penelope):** 4 complete replicas hit **14.23 tok/s** (**2.52x** vs. single worker, **192/192** exact matches).
- **Earlier 2-host layer split (Penelope + Terry):** 12 stages matched **byte-for-byte** (Terry peak **175.2 MiB**) at **~19.4% slower** serial decode — empirical proof of why **replication beats splitting** for throughput.
- **Heterogeneous hardware honesty:** Sparkle (`i7-2600`, `libggml-cpu-sandybridge.so`, no AVX2) matched **48/48 output tokens** while honestly differing on float score digests vs. Haswell AVX2 (`score_digests_equal=False`).
- **Straggler lesson:** On a tiny 12-job queue, a slower late worker holds batch completion open (`6.51 s` vs. `5.64 s`), motivating **tail-aware scheduling** in `architecture/policy.py`.

### Live On-Chain `TestWired` Evidence (`REALDEAL_TEST`)

| Milestone | Network | Proof |
| --- | --- | --- |
| **M1 — Report anchor** | Cardano Preprod | TX `5b87172c0533ea2ec6890a5b9be5262015931564338944bcfa943a32a6c36d4b` · block **`5,553,865`** · label `16777` · read-back **`MATCHED`** · 1-byte flip **`MISMATCH`** |
| **M2 — Bounded grant contract** | Midnight Preprod | Contract **`4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6`** · Compact `0.37.0` / Midnight.js `6.0.0` · `6/6` ledger checks `true` · **`7/7` negative checks rejected** |
| **Paired dual-Preprod anchor** | **Cardano + Midnight Preprod** | Shared commitment `8f927d1c...5739` · Cardano block **`5,554,112`** (`e16959c1...b538`) + Midnight block **`3,926,627`** (`00cc89a0...06c5`) -> **`policy.paired_status() = MATCHED`** |
| **5-way batched settlement** | Cardano Preprod | TX `f1bdf2dbaceb1e19b032432d6ef57539882a4570097eca97cc232c23bef0465b` · block **`5,554,391`** · **6 outputs** (`43.20 tADA` paid from Sparkle's audit sheet, fee `183,741` lovelace) |
| **Independent observer & auditor** | **Sparkle (`Desktop-Dad-1`)** | Independently verified Koios Preprod anchors, caught 1-byte tampering, and reconciled **`4,800` units** (`4,320` charged + `480` refunded) |

---

## Verify Everything Locally

```bash
python3 -B scripts/full_testwired_showcase.py          # Full TestWired scorecard (zero venv needed)
python3 -B experiments/qwen/verify.py
python3 -B experiments/qwen/burst.py --verify experiments/evidence/penelope-burst.json
python3 -B -m unittest discover -s experiments/qwen -v # 19/19
python3 -B -m unittest discover -s architecture -v     # 18/18
python3 -B -m unittest discover -s anchors -v          # 7/7
(cd contracts && npm test)                             # 6/6 (Compact 0.29 / runtime 0.22.0)
```

---

## Documentation

| Topic | Guide |
| --- | --- |
| Full scientific report, hypotheses, stats & threats to validity | [Scientific report](docs/SCIENTIFIC_REPORT.md) |
| Five future breakthrough concepts (`CONCEPT / FUTURE`: LoRAs, paid data, local PII sanitizer) | [Breakthrough ideas](docs/BREAKTHROUGH_IDEAS.md) |
| Architecture decisions (ADR-001..013), support matrix & resolved D-1..D-4 | [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md) |
| Parallel Track A/B plan & TestWired definition of done | [TestWired plan](docs/TESTWIRED_PLAN.md) |
| Self-hosted Midnight Preprod indexer feasibility study (parked for POC) | [Indexer feasibility](docs/INDEXER_FEASIBILITY.md) |
| Node roles, auto-balancing, failover & event log | [Initial node architecture](docs/NODE_ARCHITECTURE.md) |
| Compute-first burst baseline & funding rule | [Compute-first demonstration](docs/COMPUTE_FIRST.md) |
| Model roles, harness options & permission boundaries | [Ember V_1](docs/EMBER_V_1.md) |
| Twelve-node plan & acceptance tests | [Distributed compute plan](docs/TWELVE_NODE_COMPUTE.md) |
| Exact measurements & laboratory reproduction | [Laboratory instructions](experiments/qwen/README.md) |
| Ten local models & Ollama benchmark | [Compute guide](docs/COMPUTE.md) |
| Terry's storage, proof priority & guest lifecycle | [Hosting plan](docs/TERRY_COMPUTE_PLAN.md) |
| Storage, throughput, memory & Cardano Archive analysis | [Compute and asset gaps](docs/COMPUTE_AND_ASSET_GAPS.md) |
| Real-world asset protocol screening | [199 project records](docs/RWA_PROTOCOL_SCREEN.md) |
| Data access, authority & memory evidence | [Gateway](docs/PUBLIC_GATEWAY_CONTRACT.md) · [Authority](docs/AGENT_AUTHORITY_INTEGRATION.md) · [Agent memory](docs/REALDEAL_AGENT_MEMORY_EVIDENCE.md) · [Vectors](docs/REALDEAL_VECTOR_EVIDENCE.md) |

---

## Scope & Hygiene

No model weights, personal conversations, service credentials, or signing keys belong in Git. All blockchain results above are on **free test networks (`TestWired`)** with synthetic workloads. Review each model's upstream license before redistribution or paid service.
