# HelixLLM Contracts (`TestWired`)

**Stage:** `TestWired` (Preview / Preprod only — no Mainnet deployment planned)
**Current evidence label:** `SOURCE_ONLY` (compiled with full ZK keys + 6/6 simulator tests passing)

## Contract

- `job-auth.compact` (`pragma language_version 0.29;`, compiled with `compact compile +0.37.0`)
  - Domain-separated `persistentHash` commitments (`operatorCommitment`, `adminCommitment`, `challengeNullifier`, `grantCommitment`, `receiptDigest`). Raw secrets never hit the public ledger; operator commitments in `operators` are linkable across enrollments/revocations.
  - Admin-gated `enrollOperator`, `revokeOperator`, and `issueGrant` via sealed `adminKeyHash` + `adminSecret()` witness (never `ownPublicKey()`).
  - Bounded single-use grant authorization: `authorizeJob(grantId, jobCommitment, modelId, scope, expiresAt)` binds `grantId`, sealed `networkId`, `opHash`, `jobCommitment`, `modelId`, `scope`, `challengeNullifier`, and `expiresAt`, consuming both the grant and challenge nullifier exactly once.

## Verify locally (no wallet or Docker needed)

```bash
cd contracts
npm install
npm run compile   # requires compact toolchain 0.37.0
npm test          # runs 6/6 Vitest tests on @midnight-ntwrk/compact-runtime 0.22.0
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
