<p align="center">
  <a href="docs/assets/ember-v1-reveal.png">
    <img src="docs/assets/ember-v1-reveal.png" width="400" alt="HelixLLM, Ember V_1 language model prototype. Two points of light on Earth form a blue helix among the stars. The world working together to support language models. Everything could change.">
  </a>
</p>

<h1 align="center">HelixLLM · Ember V_1</h1>

<p align="center">
  <strong>One perfect Organ — copy that format a million times.</strong>
</p>

<p align="center">
  <a href="docs/ONE_PERFECT_ORGAN.md">One Perfect Organ</a> ·
  <a href="docs/BRAVE_NEW_WORLD_II.md">Thesis (Brave New World II)</a> ·
  <a href="#phase-1-true-disk-sharded-organ">Phase 1 proof</a> ·
  <a href="#earlier-baseline-replicated-full-models">Replicated baseline</a> ·
  <a href="#post-mvp-prototypes-built--parked">Post-MVP proofs</a> ·
  <a href="#run-the-checks">Run the checks</a> ·
  <a href="#reading-guide">Reading guide</a>
</p>

**HelixLLM** takes the idea of an AI datacenter and splits it across shared, ordinary computers. Our founding thesis is [**Brave New World II**](docs/BRAVE_NEW_WORLD_II.md): *do not make every node carry everything — spread the weight RAID-array style.*

> **Free-range LLMs:** *Decentralization is freedom — no overlords to take, censor, or limit models that belong to the network.*
>
> **POC MVP ethos (Big Red Commerce Bank principle):** *"We don't want to make a million perfect checks — we want to make **one** perfect check and copy that format a million times."*
>
> **Current focus (`2026-12-26`):** **No payments. No privacy yet.** All **4/4 One Perfect Organ POC MVP phases** are verified live on `qwen3:4b`, **`Llama 3.3 70B` (`39.60 GiB`)** runs live across 3 physical hosts (including **3 concurrent users** for just **`+12.1 MiB`** extra RAM!), and **`Qwen4-35B-A3B` (`33.590 GiB` hybrid SSM + MoE + n-gram)** is **VERIFIED LIVE** across 3 hosts — saying **`"The capital of France is Paris."`** at **`1.49–2.55 s/token`** in only **`5.7 GiB` total RAM**! Companion node-operator UI lives in the private `HelixLLM-interface` repo. Read [**`docs/ONE_PERFECT_ORGAN.md`**](docs/ONE_PERFECT_ORGAN.md).

> **TestWired** · Ember V_1 uses synthetic public workloads and free test networks. No Mainnet deployment or real customer payments.

---

## How an Organ works

A datacenter doesn't dedicate a whole rack to one user — **model weights are shared across everyone**, and only each user's short-term attention memory (KV cache) is unique. An **Organ** reproduces that pooled memory across nearby, ordinary computers:

1. **Shard the model.** Split a model's layers into **separate physical shard files** (`shard-0.bin`, `shard-1.bin`, `shard-2.bin`). No single worker opens or maps the full model.
2. **Pass hidden vectors stage-to-stage.** Each node runs [`shard_worker.cpp`](experiments/organ/shard_worker.cpp) on only its own shard and forwards the intermediate vector to the next stage.
3. **Verify exactness.** Every output token and full 151,936-element score vector is checked byte-for-byte against the single-process reference.
4. **Copy the blueprint.** Once one Organ is rock solid (and profiled over 7–30 days for real headroom & latency), stamp that exact format across many machines worldwide.

---

## Phase 1: True Disk-Sharded Organ

**Status: Verified live (`2026-12-22`)** — **`any_worker_holds_full_model: false`**, **12/12 exact tokens & 12/12 exact full score-vector digests** ([`experiments/evidence/phase1-true-sharded-organ.json`](experiments/evidence/phase1-true-sharded-organ.json)).

| Shard | Host | Layers | Physical size on disk | Share of full model | Peak worker RAM |
| --- | --- | --- | ---: | ---: | ---: |
| `shard-0.bin` | Penelope | `[0, 12)` + input embd | **`995.47 MiB`** | `41.8%` | `698.5 MiB` |
| `shard-1.bin` | **Chuck** | **`[12, 24)` ONLY** | **`676.36 MiB`** | **`28.4%`** | **`682.5 MiB`** |
| `shard-2.bin` | **Terry** | `[24, 36)` + norm + embd | **`1,008.37 MiB`** | `42.3%` | `1,015.2 MiB` |

- **France:** `tokens_equal=True`, `score_digests_equal=True`, `first=0.61 s`, `decode=6.00 tok/s`
- **Germany:** `tokens_equal=True`, `score_digests_equal=True`, `first=0.62 s`, `decode=5.95 tok/s`
- **Italy:** `tokens_equal=True`, `score_digests_equal=True`, `first=0.62 s`, `decode=6.23 tok/s`
- **Terry Proof or Bluff (`9.0.0`):** verified `status: "ok"` before and after (capped `MemoryMax=4G`, `Nice=15`).
- **Phase 2 (Async Micro-Batch Pipeline, verified live!):** Overlapping 3 users inside ONE loaded shard (`pipe_worker.cpp`, shared weights + separate KV-cache slots) jumped **true sharded Organ throughput** from **`2.63 -> 5.83 tok/s` (`2.22×`)** on LAN and **`2.50 -> 5.75 tok/s` (`2.30×`)** with `+30 ms`/hop simulated WAN delay — **48/48 exact tokens & full score digests**, WAN delay cost only **`1.4%`** throughput! ([`phase2-microbatch-pipeline.json`](experiments/evidence/phase2-microbatch-pipeline.json)).
- **Phase 4 — Operation "Oh Shit" (Chaos, Recovery & Blueprint, verified live!):** Killed Chuck's `shard-1.bin` with `SIGKILL` mid-flight during `Germany` → loud visible failure (`BrokenPipeError`, `silent_fallback: false`) → restarted **only** Chuck → `Germany (1.54 s)` & `Italy (1.50 s)` recovered **byte-for-byte exact**! *(Sparkle offline during this check.)* Blueprint ready to copy: [`one-perfect-organ-blueprint.json`](experiments/evidence/one-perfect-organ-blueprint.json) · Evidence: [`phase4-oh-shit-chaos.json`](experiments/evidence/phase4-oh-shit-chaos.json).
- **Phase 3 (Passive Node Profiler & Auto-Organ Builder, verified live!):** Pure-stdlib [`helix_profile.py`](experiments/organ/helix_profile.py) + [`organ_builder.py`](experiments/organ/organ_builder.py) ran live across `Penelope + Terry + Sparkle`, auto-clustered one low-RTT Organ (`3.24–7.31 ms` pairwise RTT), automatically detected & protected BOTH proof servers (port `6300`), placed `shard-2.bin` on Terry with `251 MiB` margin, and assigned Sandy Bridge Sparkle as a dedicated observer ([`phase3-organ-topology.json`](experiments/evidence/phase3-organ-topology.json)). Ready for **Mauricio** with zero installs!
- **Full 3-physical-host True Sharded Organ verified (`2026-12-23`):** **`Penelope (shard-0) + Chuck (shard-1) + Terry (shard-2)`** — **`any_worker_holds_full_model: false`**, **12/12 exact tokens & 12/12 full score digests**, `2.84–4.42 tok/s` decode, Terry PoB `9.0.0` `status: "ok"` ([`phase1-three-host-true-sharded-organ.json`](experiments/evidence/phase1-three-host-true-sharded-organ.json)).

---

## First `70B` Model on 3 Physical Hosts (`llama3.3:70b`, `39.60 GiB`)

**No single computer in the house can hold or run `llama3.3:70b` alone.** On `2026-12-23`, we split all **80 layers (724 tensors, `F32`/`Q4_K`/`Q5_K`/`Q6_K`)** into **3 physics-optimal fat shards** with only **2 network hops per token (`32 KB`/hop)** and ran it live across `Penelope + Chuck + Terry` ([`phase-70b-three-host-organ.json`](experiments/evidence/phase-70b-three-host-organ.json)):

| Stage | Physical Host | Layers (80 total) | Shard Size | Peak Worker RAM (`VmHWM`) |
| --- | --- | --- | ---: | ---: |
| `shard-0.bin` | **Penelope** | `[0, 12)` + `rope_freqs` + `token_embd` | **`6.52 GiB`** | `5.97 GiB` |
| `shard-1.bin` | **Chuck** | **`[12, 56)` + `rope_freqs`** *(44 layers!)* | **`20.63 GiB`** | `20.64 GiB` |
| `shard-2.bin` | **Terry** | `[56, 80)` + `rope_freqs` + `output_norm` + `output` | **`12.45 GiB`** | `12.45 GiB` |

- **Prompt:** `"<|begin_of_text|>The capital of France is"` (`[128000, 791, 6864, 315, 9822, 374]`)
- **Live OpenMP output (16 tokens):** **`"The capital of France is a city that is steeped in history, art, fashion, and culture."`**
- **Warm decode speed:** **`1.78–1.96 s/token` (`~0.56 tok/s`, `2.2×` faster than single-threaded `3.87 s/token`)** · first 3 full 128,256-element score-vector SHA-256 digests matched single-threaded **byte-for-byte** · setup **`1.24 s`** · cold first prefill **`106.67 s`**.
- **Interactive CLI (`ask70b.py`) verified live:** `"The capital of Japan is a city like no other, a fascinating blend of traditional and"`
- **3-user concurrent shared-weight `70B` verified live (`llama70b_pipe_worker.cpp`, [`phase-70b-multi-user.json`](experiments/evidence/phase-70b-multi-user.json)):**
  - `SLOT 0:` *"The capital of France is a city that is steeped in history"* (**`FRANCE_BYTE_EXACT_MATCH: True`** — zero KV-cache bleed!)
  - `SLOT 1:` *"The capital of Japan is a city like no other, a fascinating"*
  - `SLOT 2:` *"The capital of Germany is Berlin. Berlin is a city with a"*
  - **Extra RAM for 2 additional concurrent users:** **`+1.9 MiB` Penelope · `+6.5 MiB` Chuck · `+3.7 MiB` Terry** (`+12.1 MiB` total across the whole 39.60 GiB model!) · **`76.2 s` total** (`1.95 s`/pass).
- **Terry Proof or Bluff (`9.0.0`):** verified **`status: "ok"`** before and after.

---

## Next-Gen Hybrid MoE: `Qwen4-35B-A3B` (`qwen4exp`, `33.590 GiB`) — VERIFIED LIVE!

On `2026-12-26`, we extracted and ran **`qwen4:latest`** (`912` tensors, `40` trunk layers: `30` linear Gated DeltaNet SSM + `10` full GQA attention, **`256/8` sparse MoE**, Hyper-Connections, `1M` context, `Apache 2.0`) by **separating the dictionary from the thinking** ([`docs/QWEN4_ORGAN_ARCHITECTURE.md`](docs/QWEN4_ORGAN_ARCHITECTURE.md)):

| Shard | Physical Host | Contents | Verified Size | Live Peak RAM (`VmHWM`) |
| --- | --- | --- | ---: | ---: |
| `qwen4-ngram.bin` | **Terry** *(or Sparkle)* | `per_layer_token_embd.weight` (`Q5_0`, **pure lookup — zero matmul!**) | **`13.113 GiB`** (`39%`) | **`5.0 MiB`** |
| `qwen4-shard-0.bin` | **Penelope** | `token_embd` + layers `[0, 14)` + PLE layer 1 | **`7.101 GiB`** | **`1.86 GiB`** |
| `qwen4-shard-1.bin` | **Chuck** | layers `[14, 40)` + `output` + `hc` | **`13.376 GiB`** | **`3.79 GiB`** |

- **Live 16-token output:** **`"The capital of France is Paris. The capital of France is not London. In the context of formal"`**
- **Speed:** **`1.49–2.55 s/token`** with tiny **`8 KB`/hop** transfers (**`4×` smaller** than `Llama 3.3 70B`!).
- **Total resident RAM:** only **`5.7 GiB`** across all 3 PCs (`~7×` less than dense `70B`!).
- **Root-cause fixes verified against `llama.cpp` source:** PLE residual returns `hidden + gated_value + silu(conv_out)` (`qwen4exp.cpp:1876`), and `gated_delta_net` maps value head `v` to key head **`v % 16`** (not `v / 2`).
- **Terry Proof or Bluff (`9.0.0`):** verified **`status: "ok"`** before and after. Evidence: [`phase-qwen4-three-host-organ.json`](experiments/evidence/phase-qwen4-three-host-organ.json).
- **Operation "Oh Shit" (`SIGKILL` chaos & recovery, verified live, [`phase-qwen4-chaos-recovery.json`](experiments/evidence/phase-qwen4-chaos-recovery.json)):** Killed Chuck mid-flight → loud `BrokenPipeError` (`silent_fallback: false`) → restart recovered **`EXACT_MATCH: True`** (all 4 tokens + all 4 full `248,320`-element score digests).
- **3-user concurrent shared-weight `Qwen4` verified live (`qwen4_pipe_worker.cpp`, [`phase-qwen4-multi-user.json`](experiments/evidence/phase-qwen4-multi-user.json)):**
  - `SLOT 0:` *"The capital of France is Paris. The capital of France is not"* (**`FRANCE_BYTE_EXACT_MATCH: True`** — zero SSM/KV/PLE bleed!)
  - `SLOT 1:` *"The capital of Japan is... A. Tokyo B. Seoul"*
  - `SLOT 2:` *"The capital of Germany is Berlin."*
  - **Total resident RAM for 3 concurrent users:** **`7.27 GiB`** (`4.9 MiB` Terry · `2.46 GiB` Penelope · `4.80 GiB` Chuck) · **`86.76 s` total** · PoB **`ok -> ok`**.

---

## Earlier baseline: Replicated full models

Before pivoting to **One Perfect Organ** (Strategy A: true sharding), we benchmarked **Strategy B** (full weights on every machine, splitting concurrent requests across 1 -> 2 -> 3 -> 4 physical hosts). On a 12-request queue, adding a slower fourth machine (`Sparkle`) initially slowed the batch from `5.64 s` to `6.51 s` (straggler effect); **tail-aware scheduling** cut it to **`4.79 s` (`10.04 tok/s`, `1.76×`)**.

<p align="center">
  <a href="docs/assets/ember-v1-batch-time.svg">
    <img src="docs/assets/ember-v1-batch-time.svg" width="700" alt="Median seconds for 12 requests. One computer took 8.42, two took 6.21, three took 5.64, and four took 6.51 with the first available worker or 4.79 with the improved schedule.">
  </a>
</p>

<details>
<summary><strong>Compare the five replicated runs</strong> · timings, output rates and source data</summary>

| Computers and scheduling | Median batch | Tokens per second | Speedup¹ |
| --- | ---: | ---: | ---: |
| [One · Penelope](experiments/evidence/four-host-tail-aware.json) | 8.42 s | 5.70 | 1.00x |
| [Two · add Chuck](experiments/evidence/penelope-chuck-burst.json) | 6.21 s | 7.71 | 1.33x |
| [Three · add Terry](experiments/evidence/three-host-burst.json) | 5.64 s | 8.52 | 1.50x |
| [Four · add Sparkle](experiments/evidence/four-host-burst.json) | 6.51 s | 7.37 | 1.31x |
| **[Four · tail-aware scheduling](experiments/evidence/four-host-tail-aware.json)** | **4.79 s** | **10.04** | **1.76x** |

¹ Each speedup compares total output per second with Penelope alone in the same experiment. Sparkle's older Intel i7-2600 (Sandy Bridge, no AVX2) matched all 48/48 output tokens with expected floating-point score differences vs. Haswell AVX2 (`score_digests_equal=False`).

</details>

---

## Post-MVP prototypes (built & parked)

Both **privacy/authorization** and **micropayments/settlement** are **intentionally parked** while we perfect the Organ — their working Preprod prototypes stay preserved here:

- **Midnight Preprod bounded grant (`job-auth.compact`):** Single-use, expiring grant bound to `(grantId, networkId, opHash, jobCommitment, modelId, scope, challengeNullifier, expiresAt)`. Contract `4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6`, `6/6` ledger checks `true`, [`7/7` negative checks rejected](contracts/m2-preprod-negative-checks.json).
- **Cardano Preprod anchor & paired `MATCHED` receipt:** Shared commitment `8f927d1c...5739` confirmed on Cardano block `5,554,112` and Midnight block `3,926,627` ([`paired-preprod-evidence.json`](anchors/paired-preprod-evidence.json)). M1 report anchor at block `5,553,865` ([`m1-preprod-evidence.json`](anchors/m1-preprod-evidence.json)); 1-byte flip caught as `MISMATCH`.
- **Sparkle offline accounting audit & 5-way batched settlement:** Reconciled `4,800` test units (`4,320` contributors + `480` refunded) and executed one batched Cardano Preprod tx paying `43.20 tADA` across 5 role outputs + change at block `5,554,391` ([`batched-settlement-evidence.json`](anchors/batched-settlement-evidence.json)).
- **Live `2-of-3` quorum (`Penelope + Chuck + Sparkle`):** Proved `3/3 -> 2/3 -> 1/3` ([`live-quorum-proof.json`](experiments/evidence/live-quorum-proof.json)).

<p align="center">
  <a href="docs/assets/ember-v1-test-budget.svg">
    <img src="docs/assets/ember-v1-test-budget.svg" width="700" alt="Offline accounting for 4,800 test units. Compute received 3,684 units, coordination 444 and auditing 192. The requester received a refund of 480 units.">
  </a>
</p>

> A signature identifies the signing key. A ledger entry timestamps a fingerprint. Machine count, timing and computation accuracy still require independent checks.

---

## The Constellation Model (future vision)

Today we take existing monolithic models and split them across **one Organ** — where each computer acts as a specialized organ/cell carrying the role it fits best (e.g., **Terry** serving `Qwen4`'s `13.113 GiB` lookup dictionary at `5.0 MiB` RAM while **Penelope** and **Chuck** run the thinking layers). At a vastly larger scale, **LLMs can be designed from the ground up for distributed and decentralized systems**, where **Organs are organized by abilities and traits** and called upon dynamically in a **Constellation** format for a particular purpose, effect, or result:

- **Different Organs, different strengths:** One Organ holds a **giant lookup dictionary** (low-CPU / older hardware welcome!), another runs **fast sparse MoE reasoning**, another handles **coding, math, vision, or domain knowledge**, and another serves **local memory or verification**.
- **Right hardware for each role:** High-bandwidth nodes take heavy compute; high-RAM nodes hold large sparse experts; older or edge devices serve pure lookups, auditing, or lightweight routing.
- **No single point of control or failure:** Individual Organs can be upgraded, swapped, replicated, or chosen for their best attributes without retraining or moving one giant monolith — **free-range LLMs, built for the network instead of squeezed onto it.**
- **Progress already proved:** True disk sharding, dictionary-vs-thinking separation (`Qwen4`), passive trait profiling (`helix_profile.py` + `organ_builder.py`), latency hiding (`pipe_worker.cpp`), and loud `SIGKILL` recovery (`Phase 4`).
- **Known hurdles at massive scale (parked — not blocking the POC):**
  1. **Inter-Organ latency:** Coarse per-task routing works over WAN; tight per-token layer hops must stay inside low-RTT local Organs.
  2. **Trust & privacy:** Open networks need bounded authorization, auditing/verification, and privacy boundaries (Post-MVP Midnight + TEEs).
  3. **Churn:** Nodes go offline constantly — requires redundant Organs, health checks, and fast failover.
  4. **Economics & abuse prevention:** Fair contributor payouts without a central overlord (Post-MVP batched vouchers).

---

## Current roadmap (next milestones)

- **Done:** All **4/4 One Perfect Organ POC MVP phases** on `qwen3:4b`, **live 3-host `Llama 3.3 70B`** (single-user + 3 concurrent users for `+12.1 MiB` extra RAM), and **live 3-host `Qwen4-35B-A3B`** (`"The capital of France is Paris."`, `5.7 GiB` total RAM, `1.49–2.55 s/token`).
1. **Byte-level logit parity vs. `llama.cpp` (`llama-eval-callback`)** on Chuck — gold-standard check before optionally retiring `llama3.3:70b` weights/shards (keeping all `phase-70b-*.json` receipts).
2. **Onboard an external independent operator (Mauricio):** Use [`docs/MAURICIO_ONBOARDING.md`](docs/MAURICIO_ONBOARDING.md) + outbound-only [`pull_worker.py`](architecture/pull_worker.py) to move from *distributed* (1 house/operator) to truly *decentralized* and unlock **`123B`** / **`DeepSeek-V4-Flash` (3-bit, `103 GB`)**.
3. **Node operator UI (`HelixLLM-interface`):** Evolve the local-only dashboard (capacity profiler, share limits, peer probe, `Ask My Organ`) before re-attaching Post-MVP **Midnight privacy** and **batched Cardano micropayments** (ADR-012 / ADR-014).

---

## Run the checks

Use Python 3.11+ from the repository root on Linux.

```bash
python3 -B experiments/qwen/verify.py                                          # offline consistency check
python3 -B experiments/qwen/burst.py --verify experiments/evidence/penelope-burst.json
python3 -B experiments/qwen/two_host_burst.py verify experiments/evidence/penelope-chuck-burst.json
python3 -B -m unittest discover -s experiments/qwen -v                         # 19/19
python3 -B -m unittest discover -s experiments/organ -v                        # organ_builder tests
python3 -B -m unittest discover -s architecture -v                             # 19/19
python3 -B -m unittest discover -s anchors -v                                  # 7/7
(cd contracts && npm test)                                                     # 6/6 (Compact 0.29 / runtime 0.22.0)
python3 -B scripts/full_testwired_showcase.py                                  # live Koios + TestWired scorecard
```

*(Note: `architecture` tests and `full_testwired_showcase.py` use the `cryptography` package. The showcase sends no transactions.)*

---

## Reading guide

| Start here | Explore further |
| --- | --- |
| [**One Perfect Organ (POC MVP goal & theory)**](docs/ONE_PERFECT_ORGAN.md) | [**Brave New World II (founding thesis)**](docs/BRAVE_NEW_WORLD_II.md) · [Model size ladder](docs/MODEL_SIZE_LADDER.md) · [Breakthrough ideas](docs/BREAKTHROUGH_IDEAS.md) |
| [Meet Ember](docs/EMBER_V_1.md) | [Qwen4 Organ architecture](docs/QWEN4_ORGAN_ARCHITECTURE.md) · [Mauricio onboarding](docs/MAURICIO_ONBOARDING.md) · [Model comparison](docs/COMPUTE.md) · [Terry hosting plan](docs/TERRY_COMPUTE_PLAN.md) |
| [Stackable Raspberry Pi Organ](docs/RASPBERRY_PI_ORGAN.md) | Hardware proposal for local inference, accelerator options and a one-board trial |
| [Scientific report](docs/SCIENTIFIC_REPORT.md) | [Lab instructions](experiments/qwen/README.md) · [Compute first](docs/COMPUTE_FIRST.md) |
| [Architecture decisions (ADR-001..014)](docs/ARCHITECTURE_DECISIONS.md) | [TestWired plan](docs/TESTWIRED_PLAN.md) · [Indexer feasibility](docs/INDEXER_FEASIBILITY.md) |
| [Pre-Organ archive](docs/archive/pre-organ-era/README.md) | Older HelixCTW-era planning, 12-node proposal, RWA screen, gateway & memory docs |

---

**Contributing** · Keep model weights, personal conversations, credentials and signing keys out of Git. Review each model's license before redistribution or paid use.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
