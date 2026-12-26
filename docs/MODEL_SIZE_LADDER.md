# HelixLLM (HLLM) — Local LLM Size Ladder & Cluster Capacity Chart

**Date:** 2026-12-23
**Status:** Capacity planning reference (grounded in measured 4-host cluster RAM + verified Terry model catalog)
**Related:** [One Perfect Organ](ONE_PERFECT_ORGAN.md) · [Hosting plan (Terry)](TERRY_COMPUTE_PLAN.md) · [Local model catalog](COMPUTE.md)

---

## Current Cluster Memory Budget (Measured)

| Host | Raw Total RAM | Safe Organ Budget | Notes |
| --- | ---: | ---: | --- |
| **Penelope** (WSL2) | 32 GiB | **~24 GiB** *(when optional proof server is stopped)* | `0 MiB` safe while `ember-proof-server:9.0.2` holds 14 GiB + 4 GiB OS reserve |
| **Chuck** (native Ubuntu) | 31 GiB | **~27 GiB** | Largest single-machine safe ceiling today |
| **Terry** (native Ubuntu) | 19 GiB | **~1.3 GiB** *(PoB active)* / **~15 GiB** *(idle)* | Preserves 14 GiB Proof or Bluff `9.0.0` reserve by default |
| **Sparkle** (`Desktop-Dad-1`, WSL2) | 15 GiB | **~11.6 GiB** | Sandy Bridge (`avx`, no `avx2`); requires `worker-sandybridge` build |
| **Combined 4-Host Total** | **~97 GiB** | **~64–70 GiB safe** *(~78 GiB if Terry idle)* | Percentages below use **`70 GiB` safe pooled baseline** |

---

## Local LLM Size Ladder (Q4 Quantized, Modest KV Cache)

| Model | On Terry now | Est. Disk (Q4) | What We Would Need (RAM) | What We Have per Node (Safe) | What We Have as Cluster (Safe) | % of `70 GiB` Pool | Fit / Gap |
| --- | :---: | ---: | ---: | --- | ---: | ---: | --- |
| `granite3.3:2b` | Yes | 1.5 GB | ~2.0 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **3%** | Fits on 1 node easily |
| `smollm2:1.7b` | Yes | 1.8 GB | ~2.2 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **3%** | Fits on 1 node easily |
| `llama3.2:3b` | Yes | 2.0 GB | ~2.6 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **4%** | Fits on 1 node easily |
| `phi4-mini:3.8b` | Yes | 2.5 GB | ~3.2 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **5%** | Fits on 1 node easily |
| **`qwen3:4b`** *(sharded today!)* | Yes | 2.5 GB | ~3.2 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **5%** | **Verified 3-host True Sharded Organ** |
| `nemotron-mini:4b` | Yes | 2.7 GB | ~3.4 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **5%** | Fits on 1 node easily |
| `gemma3:4b` | Yes | 3.4 GB | ~4.2 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **6%** | Fits on 1 node easily |
| `mistral:7b` | Yes | 4.4 GB | ~5.5 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **8%** | Fits on 1 node easily |
| `qwen2.5-coder:7b` | Yes | 4.7 GB | ~5.9 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **8%** | Fits on 1 node easily |
| `deepseek-r1:7b` | Yes | 4.7 GB | ~5.9 GiB | 1.3–27 GiB *(3/4 hosts fit alone)* | ~70 GiB | **8%** | Fits on 1 node easily |
| **14B** *(e.g., `qwen2.5:14b`, `phi-4`)* | No | ~9 GB | ~11 GiB | 1.3–27 GiB *(P, C, S fit alone)* | ~70 GiB | **16%** | Fits on 1 node (or sharded) |
| **32B** *(e.g., `qwen2.5-coder:32b`, `r1:32b`)* | No | ~20 GB | ~24 GiB | 1.3–27 GiB *(P, C barely fit alone)* | ~70 GiB | **34%** | Tight on 1 node; great 3-host Organ |
| **`qwen4`** *(`Qwen4-35B-A3B` MoE + 20B n-gram table)* | Pulling | **36.98 GB** | **~40 GiB** | **Max 27 GiB (none fit alone!)** | **~70 GiB** | **57%** | **NEXT TARGET** *(only ~3B active/token!)* |
| **`qwen3-next:80b`** *(`80B-A3B` MoE)* | No | ~48–50 GB | **~54 GiB** | **Max 27 GiB (none fit alone!)** | **~70 GiB** | **77%** | Fits our Organ *(only ~3B active/token!)* |
| **`llama3.3:70b`** *(dense Q4)* | **Yes** | 42.5 GB (`39.60 GiB`) | **~48 GiB** | **Max 27 GiB (none fit alone!)** | **~70 GiB** | **69%** | **Verified 3-host Organ** (`a680faf`, 3 users @ `+12.1 MiB`!) |
| **123B** *(e.g., `Mistral Large` Q4)* | No | ~72 GB | **~80 GiB** | Max 27 GiB | **~70 GiB** | **114%** | **Need +10 GiB** *(1 friend's 16–32 GB PC unlocks it!)* |
| **`DeepSeek-V4-Flash`** *(284B-A13B MoE, MIT)* | No | 82.5 GB (1b) / **103 GB (3b)** / 155 GB (Q4) | **~88–162 GiB** | Max 27 GiB | **~70 GiB** | **126–231%** | **1–2 more 32 GB friends unlock 3-bit!** *(only 4.6% active/tok; ~3.7 GB KV @ 1M!)* |
| **235B MoE** *(e.g., `Qwen3-235B-A22B` Q4)* | No | ~140 GB | **~152 GiB** | Max 27 GiB | **~70 GiB** | **217%** | **Need +82 GiB** *(~2× our cluster)* |
| **405B** *(e.g., `Llama 3.1 405B` Q4)* | No | ~240 GB | **~256 GiB** | Max 27 GiB | **~70 GiB** | **366%** | **Need +186 GiB** *(~4× our cluster)* |
| **671B** *(e.g., `DeepSeek-V3/R1` Q4)* | No | ~404 GB | **~430 GiB** | Max 27 GiB | **~70 GiB** | **614%** | **Need +360 GiB** *(~6–7× our cluster)* |
| **1.6T MoE** *(`DeepSeek-V4-Pro`, 49B active, Q4 est.)* | No | ~960 GB | **~1,020 GiB** | Max 27 GiB | **~70 GiB** | **1,457%** | **Need +950 GiB** *(~15× our cluster; only 3.1% active/tok!)* |
| **2.45T MoE** *(`Qwen3.8-2.4T-A95B`, 95B active, Q4 est.)* | No | ~1.47 TB | **~1,560 GiB** | Max 27 GiB | **~70 GiB** | **2,229%** | **Need +1,490 GiB** *(~22× our cluster; only 3.9% active/tok!)* |
| **2.78T MoE** *(`Kimi K3.1 Pro`, 104B active, 896 exp.)* | No | ~1.56 TB | **~1,670 GiB** | Max 27 GiB | **~70 GiB** | **2,386%** | **Need +1,600 GiB** *(~24× our cluster; only 3.7% active/tok!)* |

---

## Key Takeaways

- **Dense `70B` proved the hard case (`a680faf`):** `llama3.3:70b` (`39.60 GiB`) runs across `Penelope + Chuck + Terry` (2 hops/token, `32 KB`/hop, `1.78–1.96 s/token`, **3 concurrent users** for just **`+12.1 MiB`** extra RAM).
- **Sparse MoE is where HelixLLM flies:** **Buy capacity, spend it on sparsity.** **`qwen4`** (`36.98 GB`, `~3B` active/token) and **`qwen3-next:80b`** (`~50 GB`, `~3B` active/token) fit inside our current Organ while doing **~10–20× less work per token** than dense `70B`.
- **`DeepSeek-V4-Flash` (284B-A13B, MIT):** Only **`13B` active (4.6%)** with a tiny **`3.7 GB` KV cache at 1M context**. 3-bit (`103 GB`) unlocks with **1–2 more 32 GB friends**; lossless Q8 (`161.9 GB`) is only `+7 GB` larger than Q4 (`155.1 GB`).
- **Terminology & honesty notes (Esco's Space):**
  - Say **distributed** (3 separate physical PCs, 1 operator/house/LAN) today — **decentralized** once independent operators/sites (e.g., Mauricio) join.
  - Don't claim home PCs match an **8× H100 server** (~$250–400k, ~10.2 kW, 50–100+ tok/s) on speed; prove **memory pooling without a warehouse or API**.
  - **"Abliterated" models** (weight-level refusal removal) are just GGUF weights architecturally; HelixLLM keeps public POC benchmarks on standard mainstream open weights (`qwen3`, `qwen4`, `llama3.3`).
- **Caveats:** Sizes above `7B` are planning estimates except verified pulls (`llama3.3:70b` = `39.60 GiB`, `qwen4` = `36.98 GB` pulling). The original 10 models on Terry are verified on disk (~30.2 GB total).
