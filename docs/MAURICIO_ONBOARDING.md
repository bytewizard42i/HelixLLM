# Joining HelixLLM — Collaborator Onboarding (Mauricio & External Nodes)

Welcome! **`HelixLLM` is now public under Apache License 2.0.** We just ran both **`Llama 3.3 70B` (`39.60 GiB`)** *and* **`Qwen4-35B-A3B` (`33.590 GiB`, hybrid SSM + `256/8` sparse MoE + `13.113 GiB` n-gram lookup vault — using only `5.7 GiB` total RAM!)** live across 3 ordinary home computers (`Penelope + Chuck + Terry`). Adding **your 16–32 GB computer** moves us from *distributed* (1 house) to truly ***decentralized*** — and pushes our cluster toward **`123B`** and **`DeepSeek-V4-Flash` (3-bit, `103 GB`)**!

## Step 1 — Run the zero-install node profiler (~5 seconds)

Pure Python stdlib — **no sudo, no installs, no model downloads, no secrets read**:

```bash
curl -sO https://raw.githubusercontent.com/bytewizard42i/HelixLLM/main/experiments/organ/helix_profile.py
python3 -B helix_profile.py --node-id mauricio --output mauricio-profile.json
```

Send back **`mauricio-profile.json`** — it shows:
- CPU model, thread count, and SIMD (`avx2` / `avx` / `sse4_2`)
- Total RAM, available RAM, and **safe Organ budget** (after reserving OS margin and any local port-`6300` proof server)
- Free disk space, uptime, and load average

## Step 2 — Zero port-forwarding worker connection

External nodes connect **outbound only** using [`architecture/pull_worker.py`](../architecture/pull_worker.py) — you never have to open router ports or expose SSH to the internet.

## Step 3 — Privacy & repo rules

- Use synthetic/public workloads only during POC MVP (no personal or customer data).
- Never commit `.env` files, keys, seeds, or model weights (`*.gguf`, `*.bin`).
- Work on your own branch/fork and open a PR into `main` (see [`CONTRIBUTING.md`](../CONTRIBUTING.md)).
