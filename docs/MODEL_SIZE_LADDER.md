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
| **70B** *(e.g., `llama3.3:70b` Q4)* | No | ~42 GB | **~48 GiB** | **Max 27 GiB (none fit alone!)** | **~70 GiB** | **69%** | **REQUIRES our sharded Organ** (~22 GiB spare) |
| **123B** *(e.g., `Mistral Large` Q4)* | No | ~72 GB | **~80 GiB** | Max 27 GiB | **~70 GiB** | **114%** | **Need +10 GiB** *(1 friend's 16–32 GB PC unlocks it!)* |
| **235B MoE** *(e.g., `Qwen3-235B-A22B` Q4)* | No | ~140 GB | **~152 GiB** | Max 27 GiB | **~70 GiB** | **217%** | **Need +82 GiB** *(~2× our cluster)* |
| **405B** *(e.g., `Llama 3.1 405B` Q4)* | No | ~240 GB | **~256 GiB** | Max 27 GiB | **~70 GiB** | **366%** | **Need +186 GiB** *(~4× our cluster)* |
| **671B** *(e.g., `DeepSeek-V3/R1` Q4)* | No | ~404 GB | **~430 GiB** | Max 27 GiB | **~70 GiB** | **614%** | **Need +360 GiB** *(~6–7× our cluster)* |
| **1.6T MoE** *(`DeepSeek-V4-Pro`, 49B active, Q4 est.)* | No | ~960 GB | **~1,020 GiB** | Max 27 GiB | **~70 GiB** | **1,457%** | **Need +950 GiB** *(~15× our cluster; only 3.1% active/tok!)* |
| **2.45T MoE** *(`Qwen3.8-2.4T-A95B`, 95B active, Q4 est.)* | No | ~1.47 TB | **~1,560 GiB** | Max 27 GiB | **~70 GiB** | **2,229%** | **Need +1,490 GiB** *(~22× our cluster; only 3.9% active/tok!)* |
| **2.78T MoE** *(`Kimi K3.1 Pro`, 104B active, 896 exp.)* | No | ~1.56 TB | **~1,670 GiB** | Max 27 GiB | **~70 GiB** | **2,386%** | **Need +1,600 GiB** *(~24× our cluster; only 3.7% active/tok!)* |

---

## Key Takeaways

- **70B is the killer demo target:** Literally impossible on any single computer in the cluster (Chuck's safe ceiling is `~27 GiB`), yet fits comfortably at **~69%** of our pooled **One Perfect Organ**.
- **123B is one collaborator away:** Adding a single 16–32 GB machine (e.g., **Mauricio**) crosses the ~80 GiB threshold.
- **Caveats:** Sizes above `7B` are Q4 planning estimates; exact RAM depends on quantization and KV-cache context length. The 10 models on Terry are verified on disk (~30.2 GB total).
