# HelixLLM TestWired Plan (Dual-Preprod)

**Date:** 2026-12-20
**Status:** Planned — no chain transactions submitted yet
**Stage target:** **Full TestWired** (`REALDEAL_TEST` evidence on **both** Midnight Preprod and Cardano Preprod)
**Related:** [Architecture decisions](ARCHITECTURE_DECISIONS.md) · [Node architecture](NODE_ARCHITECTURE.md) · [Twelve-node experiment](TWELVE_NODE_COMPUTE.md) · [Terry hosting plan](TERRY_COMPUTE_PLAN.md)

---

## Strategy: two parallel tracks, one combined exit

Full testing on Preprod is **full TestWired** and follows local validation of the control plane on Terry's disposable VMs. Because the Midnight Preprod setup has the longest lead time and zero dependency on the scheduler, run **Track A** and **Track B** in parallel rather than strictly in series.

| Track | Where it runs | Purpose | Exit gate |
| --- | --- | --- | --- |
| **A. Control-plane lab** | 12 cold-start guests on Terry (**no models**, ~384–768 MiB each, ~4.5 GiB total) | Prove the distributed-systems rules before adding chain latency | All 6 local criteria below pass |
| **B. Chain plumbing** | Penelope (+ Terry's existing proof server when idle) | Make both Preprod networks reachable so TestWired is not blocked on setup | Funded Preprod wallets on both chains; 1 throwaway tx on each, independently read back |

> Track B's throwaway transactions are **plumbing checks only**, not TestWired evidence. TestWired begins when a commitment from a **real run** lands on both chains.

---

## Track A — Local control-plane exit criteria (Terry VMs)

Keep the Proof or Bluff proof server prioritized (recorded peak **13.69 GiB** / 14 GiB cap of ~19 GiB usable RAM). Cold-start guests power off cleanly after each trial (no paused VMs retaining RAM).

1. **Enrollment & fenced leases:** Expiring leases carry monotonically increasing fencing tokens; a stale coordinator cannot authorize new work.
2. **Coordinator loss & recovery:** Losing the coordinator pauses dispatch with no split-brain; log replay reconstructs state matching an independent replica's checkpoint.
3. **3-of-N supernode quorum (etcd):** Minority partition cannot issue new leases.
4. **Safe drain & rebalance:** Jobs drain at a stage boundary with no silent prompt replay.
5. **Idempotency & late results:** Duplicate stage receipt or late worker result results in at most one acceptance, with an explicit rejection reason.
6. **Admission rules (`architecture/policy.py`):** `eligible()` and `choose()` hold under conflicting, stale, unauthorized, or proof-busy capacity reports.

---

## Track B — Chain plumbing prerequisites (verified 2026-12-20)

### Cardano Preprod
- Dedicated test wallet on **Cardano Preprod (network magic 1)**, funded via the official testnet faucet (tADA).
- Transaction builder (Mesh / Evolution / PyCardano) + a **separate** read-back client (Blockfrost or Koios).
- Metadata format: if using proposed **`CIP-0190` label `309`**, encode a structured, deterministic record in ordered byte chunks of **1–64 bytes** (not a bare digest).

### Midnight Preprod
- Upgrade Penelope's Compact compiler: **`compact update 0.37.0`** (language `0.29.0`; Midnight.js `6.0.0` only accepts 0.37.0-compiled contracts; Penelope currently has `0.36.1`).
- Dedicated Preprod wallet (Lace or `@midnightntwrk/wallet-sdk` `2.0.1`):
  1. Request **tNIGHT** from the Preprod faucet.
  2. **Register tNIGHT for tDUST** ("Generate tDUST" in Lace). Without DUST, balancing fails with `Wallet.InsufficientFunds`.
- **Blockfrost Midnight Preprod project token** (`BLOCKFROST_PROJECT_ID`) in a git-ignored `.env.preprod` (never committed, logged, or put in receipts):
  - Node RPC: `https://rpc.midnight-preprod.blockfrost.io`
  - Indexer HTTP: `https://midnight-preprod.blockfrost.io/api/v0`
  - Indexer WS: `wss://midnight-preprod.blockfrost.io/api/v0/ws`
- **Local proof server `9.0.2` on port `6300`** (**Docker required** — never expose witness data to a remote proof server). Check health with `curl http://localhost:6300/health`.
- Explorers for independent read-back: `preprod.midnightexplorer.com` and `midnight-preprod.subscan.io`.
- Note: first Preprod wallet sync walks chain history and is slow — do it once and retain the wallet.

---

## Sequence to Full TestWired

1. **M1 — Cardano Preprod anchor (smoke + report digest):**
   - Publish a frozen public report / model-manifest digest (current off-chain report SHA-256: `d0b76a71538ebe2fa5db0920cccfeb936b1da5ef1bd34cdbe38995d47a01a7e7`).
   - Read back via a **second** independent reader; verify flipping one byte fails verification.
2. **M2 — Midnight Preprod authorization contract:**
   - Minimal Compact contract (`pragma` pinned to `0.29` / toolchain `0.37.0`): operator proves membership via private witness, discloses only `jobCommitment`, and spends `H(challenge)` into a nullifier set.
   - Run on local devnet first, then switch configuration to `setNetworkId('preprod')`.
   - Test happy path, **replay** (must reject), and **expired grant** (must reject) on the real network.
3. **M3 — Re-measure topology choices:**
   - Compare full replicas at concurrency 1/4/12 vs 2–4 fat stages vs the existing 12-stage split. Publish all three results (including regressions).
4. **M4 — Independent physical host / observer:**
   - Add Chuck (Haswell CPU works with `worker.cpp` / `libggml-cpu-haswell.so`, though not zkir) as a third physical host and independent replay observer; optionally add 1–2 VPS hosts later for distinct network/power failure domains.
5. **M5 — Paired TestWired evidence bundle:**
   - Fresh synthetic challenge -> grant -> lease -> split/replicated run -> signed stage receipts -> single versioned commitment -> **both** Preprod chains -> two independent readers -> `paired_status()` in `architecture/policy.py`.

---

## Definition of done for Full TestWired (`REALDEAL_TEST`)

- [ ] Track A's six control-plane exit criteria passed on Terry's cold-start guests.
- [ ] Real run across **>=3 physical hosts** (Penelope, Terry, Chuck) with signed stage receipts and single-stage re-execution check.
- [ ] **Midnight Preprod:** deployed contract address, real authorization proof + nullifier receipt, plus confirmed on-chain rejection of replay and expired grant.
- [ ] **Cardano Preprod:** confirmed structured metadata commitment, independent reader verification, plus one-byte-flip negative test.
- [ ] **Reconciliation:** `paired_status()` driven by two independent readers reaching `MATCHED`, plus an induced `RECONCILE` (mismatched commitment) and `PENDING` test.
- [ ] **Evidence bundle archived:** exact report bytes, tx hashes, contract address, block refs, network IDs, confirmation policy, and reproducible verifier command.

### Honest caveats required in every TestWired report
- Single operator (and single site for Penelope + Terry) unless independent operator nodes participate.
- Chain records prove **commitment inclusion and encoded authorization constraints** — **not** physical machine count, accurate clocks, prompt confidentiality, or truthful neural computation.
- Preprod uses tNIGHT/tDUST; Mainnet cNIGHT wallets do not automatically hold native NIGHT on Midnight.
- Cardano Archive is Mainnet-only and stays outside TestWired.
