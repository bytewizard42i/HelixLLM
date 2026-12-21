# HelixLLM Contracts (`TestWired`)

**Stage:** `TestWired` (Preview / Preprod only — no Mainnet deployment planned)
**Current evidence label:** `SOURCE_ONLY` (compiled with full ZK keys + 5/5 simulator tests passing)

## Contract

- `job-auth.compact` (`pragma language_version 0.29;`, compiled with `compact compile +0.37.0`)
  - Domain-separated `persistentHash` commitments (`operatorCommitment`, `adminCommitment`, `challengeNullifier`, `receiptDigest`). Raw secrets never hit the public ledger.
  - Admin-gated `enrollOperator` / `revokeOperator` via sealed `adminKeyHash` + `adminSecret()` witness (never `ownPublicKey()`).
  - Expiry-checked, replay-protected `authorizeJob(jobCommitment, modelId, expiresAt)`.

## Verify locally (no wallet or Docker needed)

```bash
cd contracts
npm install
npm run compile   # requires compact toolchain 0.37.0
npm test          # runs 5/5 Vitest tests on @midnight-ntwrk/compact-runtime 0.22.0
```

## Check Midnight Preview + local proof server (`9.0.2`)

Zero Blockfrost token required on Preview. Ensure the local proof server container (`ember-proof-server` on `http://127.0.0.1:6300`) is running, then:

```bash
node contracts/check-preview.mjs
```

Copy `contracts/.env.preview.example` to `contracts/.env.preview` (git-ignored) and fund a Preview wallet via <https://midnight-tmnight-preview.nethermind.dev/> (request tNIGHT and register it for tDUST) before running live Preview transactions.

## Cardano Preprod anchor (free Koios read-back)

```bash
python3 -B anchors/cardano_anchor.py encode experiments/qwen/two-host-report.json --run-id ember-v1-two-host-baseline
python3 -B -m unittest discover -s anchors -v
```
