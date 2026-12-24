# Joining HelixLLM — Collaborator Onboarding (Mauricio & External Nodes)

Welcome! We just ran **`Llama 3.3 70B` (`39.60 GiB`)** live across 3 ordinary home computers (`Penelope + Chuck + Terry`) — **no single machine in the house can load it alone.** Adding **one more 16–32 GB computer** pushes our pooled cluster past **`~80 GiB` safe RAM**, unlocking **`123B` models**!

## Step 1 — Run the zero-install node profiler (~5 seconds)

Pure Python stdlib — **no sudo, no installs, no model downloads, no secrets read**:

```bash
curl -sO https://raw.githubusercontent.com/bytewizard42i/HelixLLM/main/experiments/organ/helix_profile.py
python3 -B helix_profile.py --node-id mauricio --output mauricio-profile.json
```

*(If `HelixLLM` is private for your account, grab `experiments/organ/helix_profile.py` directly from your clone.)*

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
