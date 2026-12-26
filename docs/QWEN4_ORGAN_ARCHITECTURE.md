# Qwen4-35B-A3B (`qwen4exp`) — Physical Organ Architecture

**Date:** 2026-12-26
**Status:** **VERIFIED LIVE (`605e379`)** — **`"The capital of France is Paris. The capital of France is not London."`** across `Terry + Penelope + Chuck` in **`5.7 GiB` total RAM** (`5.0 MiB` + `1.86 GiB` + `3.79 GiB`), **`1.49–2.55 s/token`**!
**Proof or Bluff (`9.0.0`):** `status: "ok"` before and after.

## Verified GGUF Facts (from Terry's `sha256-daea797ee6a0...` blob)
- **Total tensor bytes:** `33.59 GiB` (`912` tensors, `41` layers, `GGUF v3`)
- **Architecture:** `qwen4exp` — hybrid **linear SSM (3/4 layers)** + **full GQA attention (`16/2` heads, every 4th layer)**
- **Sparse MoE:** `256` experts per layer, **`8` active per token** (+ 1 shared expert, `expert_ffn = 512`)
- **Hyper-Connections:** `8192`-wide residual stream (`4 × 2048`)
- **Vocab:** `248,320` · **Context:** `1,048,576` (1M tokens) · **Hidden width:** `2048` (`8 KB`/hop — `4×` smaller than `Llama 3.3 70B`!)
- **Quantization dtypes:** `F32 (0)`, `F16 (1)`, `Q5_0 (6)`, `Q4_K (12)`, `Q6_K (14)`, `BF16 (30)`

## Physics-Optimal 3-Shard Split (Verified Extracted!)

**Design principle — separate the dictionary from the thinking:** `qwen4exp` stores `39%` of its total size (`13.113 GiB`) as a pure n-gram lookup table with **zero matrix math**. Isolating that lookup vault lets an older or lower-CPU machine (**Terry** or **Sparkle**, no AVX2 needed!) carry nearly two-fifths of the model at almost zero compute cost, while keeping the thinking layers in just **2 fat stages** with tiny **`8 KB` hops** (`4×` smaller than `Llama 3.3 70B`'s `32 KB`!).

| Shard | Contents | Verified Size | Tensors | Compute Profile | Ideal Host |
| --- | --- | ---: | ---: | --- | --- |
| `qwen4-ngram.bin` | `per_layer_token_embd.weight` (`Q5_0`, 160M rows) | **`13.113 GiB`** | `1` | **Pure lookup (zero matmul!)** — `39%` of model! | **Terry** or **Sparkle** *(no AVX2 needed)* |
| `qwen4-shard-0.bin` | `token_embd` + layers `[0, 14)` | **`7.101 GiB`** | `310` | Hybrid SSM + MoE (`8/256` experts active) | **Penelope** |
| `qwen4-shard-1.bin` | layers `[14, 41)` + `output` + `hc` | **`13.376 GiB`** | `601` | Hybrid SSM + MoE (`8/256` experts active) | **Chuck** |
| **Total** | Full `qwen4:latest` (`qwen4exp`) | **`33.590 GiB`** | **`912`** | Zero machine holds the whole model | 3 physical hosts |

## Verified Root-Cause Fixes (against `llama.cpp`)
1. **PLE residual (`qwen4exp.cpp:1876`):** returns `hidden + gated_value + silu(conv_out)` (previously added raw `conv_out`).
2. **SSM head mapping (`ggml-cpu/ops.cpp` `gated_delta_net`):** `qwen4exp` does NOT repeat-interleave K/Q heads; kernel maps value head `v` → key head **`v % 16`** (not `v / 2`).
3. **RoPE:** `IMROPE` uses NeoX split-half rotation (original implementation was correct).

## Next Steps
1. Byte-level logit parity check against `llama.cpp` (`llama-eval-callback`, already compiled on Chuck).
2. Add multi-slot shared-weight `Qwen4` worker + interactive CLI / `HelixLLM-interface` wiring.
3. Confirm with John before retiring `llama3.3:70b` weights/shards (preserving all `experiments/evidence/phase-70b-*.json` receipts forever).
