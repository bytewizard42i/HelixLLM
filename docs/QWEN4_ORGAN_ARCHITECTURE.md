# Qwen4-35B-A3B (`qwen4exp`) — Physical Organ Architecture

**Date:** 2026-12-26
**Status:** Downloaded onto Terry (`33.59 GiB`, `Apache 2.0`), GGUF inspected, 3-shard extractor written.
**Proof or Bluff (`9.0.0`):** `status: "ok"` (untouched).

## Verified GGUF Facts (from Terry's `sha256-daea797ee6a0...` blob)
- **Total tensor bytes:** `33.59 GiB` (`912` tensors, `41` layers, `GGUF v3`)
- **Architecture:** `qwen4exp` — hybrid **linear SSM (3/4 layers)** + **full GQA attention (`16/2` heads, every 4th layer)**
- **Sparse MoE:** `256` experts per layer, **`8` active per token** (+ 1 shared expert, `expert_ffn = 512`)
- **Hyper-Connections:** `8192`-wide residual stream (`4 × 2048`)
- **Vocab:** `248,320` · **Context:** `1,048,576` (1M tokens) · **Hidden width:** `2048` (`8 KB`/hop — `4×` smaller than `Llama 3.3 70B`!)
- **Quantization dtypes:** `F32 (0)`, `F16 (1)`, `Q5_0 (6)`, `Q4_K (12)`, `Q6_K (14)`, `BF16 (30)`

## Physics-Optimal 3-Shard Split

| Shard | Contents | Approx. Size | Compute Profile | Ideal Host |
| --- | --- | ---: | --- | --- |
| `qwen4-ngram.bin` | `per_layer_token_embd.weight` (`Q5_0`, 160M rows) | **`13.11 GiB`** | **Pure lookup (zero matmul!)** — `39%` of model! | **Terry** or **Sparkle** *(no AVX2 needed)* |
| `qwen4-shard-0.bin` | `token_embd` + layers `[0, 14)` | **`~7.0 GiB`** | Hybrid SSM + MoE (`8/256` experts active) | **Penelope** |
| `qwen4-shard-1.bin` | layers `[14, 41)` + `output` + `hc` | **`~13.5 GiB`** | Hybrid SSM + MoE (`8/256` experts active) | **Chuck** |

## Next Steps
1. Run `experiments/organ/extract_qwen4_shards.py` on Terry to produce the 3 physical shards + `manifest.json`.
2. Build the `qwen4exp` C++ shard worker supporting SSM (`ssm_conv1d`, `ssm_beta_alpha`, `ssm_out`), 256/8 MoE routing, Hyper-Connections, and `Q5_0` n-gram row lookups (`BF16` + `F16` + `Q4_K` + `Q6_K`).
3. Stage `qwen4-shard-0.bin` on Penelope and `qwen4-shard-1.bin` on Chuck once Chuck wakes up; verify exact output matching and multi-user throughput.
4. Once `qwen4` is verified live, confirm with John before removing `llama3.3:70b` weights/shards (preserving all `experiments/evidence/phase-70b-*.json` receipts forever).
