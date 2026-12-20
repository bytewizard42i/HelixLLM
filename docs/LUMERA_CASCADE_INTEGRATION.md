# Lumera Cascade integration candidate — cold-strand storage

**Date:** October 12, 2026 · **Status:** `PLANNED` — no code, no dependency, no
live uploads
**Companion:** `DIDzMonolith-docs/DEEP_DIVE_Lumera_Protocol_2026-10-12.md`,
`MidnightHelixCTW/docs/PENNY_LUMERA_BRAID_NOTES_2026-10-12.md`,
`MidnightHelixCTW/docs/FILECOIN_INTEGRATION.md` (the existing cold-strand
contract this document mirrors)

---

## 1. Purpose and scope

This document specifies how **Lumera Cascade** would fit the HelixCTW braided
mesh as a cold-strand storage provider, behind the *same* internal adapter
contract already defined for Filecoin. It does not replace the Filecoin lane;
it adds a second candidate whose pay-once permanence model removes the
deal-renewal lifecycle entirely. Nothing here changes `IMPLEMENTATION_STATUS.md`
or promotes any capability. Cascade integration remains `PLANNED` until the
spike evidence in §8 exists.

## 2. Where Cascade sits in the braid

Each strand keeps exactly one kind of truth. The mapping is unchanged — only
the cold-strand implementation differs:

| Strand | Kind of truth | Cascade's relationship to it |
| --- | --- | --- |
| Midnight | Policy and commitments (the court) | Governs storage policy; receives only bounded receipt commitments (`action_id`, state, BLAKE3 `data_hash`). Never performs uploads. |
| CockroachDB | Operational memory + manifest (the hot index) | The searchable map TO Cascade: `action_id`, `data_hash`, action states, task receipts, retention class, retry state. Never the decryption keys. |
| **Lumera Cascade** | Immutable encrypted evidence capsules (the cold vault) | Client-encrypted bytes only. `action_id` is the content reference; Everlight funds ongoing retention. Never plaintext, keys, or mutable authorization state. |
| Archival worker (the weave) | Movement and verification | Canonicalize → encrypt → register → upload → retrieve-verify → receipt. The only genuinely new software, same as the Filecoin lane. |

## 3. Adapter contract mapping

The existing three-method contract maps cleanly onto
`@lumera-protocol/sdk-js` (Node path through SN-API):

| Our adapter method | Cascade call | Return we persist (sanitized) |
| --- | --- | --- |
| `uploadEncryptedArtifact(ciphertext, manifest)` | `uploader.prepareFile(bytes)` → `uploader.registerAction(prepared, {isPublic:false, expirationTime})` → `uploader.sendFileToSupernodes(actionId, authSignature, bytes)` | `action_id`, BLAKE3 `data_hash`, final action `state` (`DONE`), fee paid, task receipt. **Check final state is `DONE`** — a submitted upload is not stored data, exactly the Filecoin `complete === true` rule. |
| `retrieveEncryptedArtifact(actionId, expectedDigest)` | `downloader.downloadPrivate(actionId)` (worker signer produces the ADR-036 signature) | Streamed ciphertext; we re-verify BLAKE3/SHA-256 digest and the manifest commitment before any plaintext projection. Serve-or-refuse stays ours. |
| `readStorageProofStatus(actionId)` | `Blockchain.Action.getAction(actionId)` → state + `Blockchain.Action.getActionFee` for audit | Action state (`PENDING/PROCESSING/DONE/FAILED/EXPIRED`) plus storage-challenge recency, the evidence our public status surface needs to distinguish upload / distribution / retention-proven. |

Boundary rules carried over verbatim: wrap the SDK behind the internal
interface; never leak `@lumera-protocol` types across HelixCTW; explicit
network configuration; bounded sizes/timeouts/retries; idempotency keys;
allowlist of expected endpoints (`snapi.testnet.lumera.io` first).

## 4. Lifecycle state machine

Adapted from the Filecoin lane — the atom stays the CockroachDB transaction:

```text
AUTHORIZED -> UPLOAD_PENDING -> ACTION_REGISTERED -> CASCADE_COMMITTED
           -> RETRIEVAL_VERIFIED -> ARCHIVE_CONFIRMED
```

- `ACTION_REGISTERED` = `action_id` emitted on chain, fee escrowed. **Not
  durable yet** — this is the state Lumera's own Agent Memory spec calls
  *anchored-pending*, and we treat it the same way.
- `CASCADE_COMMITTED` = action reached `DONE` (RaptorQ distribution +
  `MsgFinalizeAction` finalized, LEP-5 possession proofs verified on chain).
- `RETRIEVAL_VERIFIED` = our worker performed an actual download and digest
  check. An action in `DONE` without a verified retrieval still does not reach
  `ARCHIVE_CONFIRMED`.
- `FAILED`/`EXPIRED` actions refund the escrowed fee automatically — the worker
  records the refund evidence and the outbox job goes visibly `DEAD`, never
  silently retried forever.
- If the Lumera network or SN-API is down, memory stays valid and the job
  stays pending. No mock fallback; fail closed.

## 5. Encryption and key custody

The Filecoin rules apply unchanged (encrypt before bytes leave the trusted
runtime; envelope encryption; keys outside both the store and CockroachDB;
root wallet offline; short-lived worker session key; deny decryption until
authorization proof accepted). Cascade-specific notes:

- **`isPublic` is a transport gate, not confidentiality.** Lumera's own docs
  upload encrypted files as `isPublic: true` precisely because encryption is
  the real boundary. Default our lane to `isPublic: false` (defense in depth —
  owner-signature-gated downloads *and* ciphertext), with `isPublic: true`
  reserved for deliberately shareable artifacts.
- **The ADR-036 signer is plumbing, not identity.** The worker's Lumera key
  exists to satisfy the download gate; DIDzM authorization remains the only
  authority over who sees plaintext. Possession of `action_id` is never
  authorization.
- **Wallet-derived keys are available but optional.** Lumera documents deriving
  a key from a wallet signature (fixed-message ADR-036 → BLAKE2b → wallet key).
  Holder-custody lanes may adopt this later; the first lane uses our reviewed
  KMS/service-key pattern.
- **Metadata disclosure surface:** `action_id`s, sizes, timing, and worker
  wallet activity live on a public chain. Privacy review treats this as its
  own surface — same rule as PieceCIDs.

## 6. Retention — where Cascade differs most

- **No renewal lifecycle.** One payment at registration; Everlight pays
  SuperNodes ongoing. The Filecoin lane's renewal-monitor machinery is simply
  absent. That removes a whole failure class from the lifecycle — and is the
  strongest argument for Cascade as the *permanent evidence* strand.
- **No deletion, period.** Not even deal expiry. Crypto-shredding (key
  destruction) is the only erasure semantic, and physical-copy erasure must
  never be claimed. Classify retention **before** upload; anything with
  unreviewed deletion-law obligations does not ride this strand.
- **Proof of retention is a protocol feature.** LEP-5 possession proofs at
  finalization plus ongoing storage challenges give us *third-party* retention
  evidence — materially stronger than a provider's self-report, and it drops
  straight into our status/promotion-evidence requirements.

## 7. Networks

First integration on **`lumera-testnet-2`** only: free faucet LUME, testnet
fee schedule (10,000 `ulume` base + 10/KB), synthetic TestTown-class artifacts
only. Mainnet configuration must fail closed unless a reviewed production
release enables it — same rule as Calibration vs. Filecoin mainnet. Endpoints:
SN-API `https://snapi.testnet.lumera.io`, gRPC `grpc.testnet.lumera.io:443`,
chain ID `lumera-testnet-2`, gas `0.025ulume`.

## 8. Suggested sequencing (after current priorities)

1. **Spike (3–5 eng-hrs):** testnet wallet + faucet; one
   `registerAction → sendFileToSupernodes → downloadPrivate` round trip of a
   synthetic encrypted capsule; record sanitized `action_id`, state
   transitions, BLAKE3 evidence, and observed timings.
2. **Adapter + outbox (7–12 eng-hrs):** new migration for Cascade references
   (`action_id`, `data_hash`, states — append-only, bounded, idempotency keys,
   same house style as `001_testwired_memory_core.sql`); async worker; the
   three-method adapter; deterministic negatives: tampered ciphertext, network
   outage, unsigned private retrieval, `FAILED`/`EXPIRED` refund path.
3. **Status + Midnight binding (4–7 eng-hrs):** public status distinguishing
   registered / distributing / `DONE` / challenge-proven; bounded
   storage-receipt commitment accepted by the Midnight policy contract;
   promotion evidence recorded before any `LIVE` label.

## 9. What rides and what never does

Identical to the Filecoin lane — encrypted, versioned, minimized capsules:
credential-evidence attachments, provenance/compliance documents, signed
agent-action evidence bundles, memory snapshots that are NOT the live recall
index, versioned audit/reconstruction packages, intentionally public schemas
and manifests. Never: keys, seed phrases, plaintext identity/biometric data,
mutable authorization state, active sessions, unredacted logs, sole copies of
evidence an active service needs.

## 10. Open questions for review

- Worker signer custody: dedicated service key vs. per-holder Lumera addresses
  (deferred — see `DIDz-io/docs/LUMERA_STORAGE_EVALUATION.md` §3).
- Whether Cascade becomes a *second* cold strand (redundancy across two
  networks) or eventually primary for permanent evidence while Filecoin keeps
  churning/renegotiable data.
- SN-API as a managed gateway vs. direct-gRPC (Go SDK) if the gateway ever
  becomes a bottleneck or trust concern.

---

## 11. Addendum — November 4, 2026: priority flip to Lumera-first

**Decision (John, in session Nov 4):** for the Midnight-adjacent lanes, the
cold strand is **CockroachDB + Lumera Cascade first**, with Filecoin kept as
the pre-designed fallback behind this same three-method adapter. This
supersedes §1's "does not replace the Filecoin lane" framing *for priority
only* — the adapter contract, lifecycle, custody rules and §9 ride/never-ride
list are unchanged. Status stays `PLANNED` until §8 step 1 produces evidence.
Full reasoning and the live status table:
`DIDzMonolith-docs/DEEP_DIVE_Lumera_Protocol_2026-11-04_STATUS_AND_DECISION.md`.

**Why first:** no renewal lifecycle (an entire failure class we never write);
one SDK, three methods, free testnet; a Midnight-aligned partner (Caleb) and a
token/grant offer (Vincent) from the Build Club cohort-2 workshop; third-party
retention proofs on a public chain as promotion evidence; cohort-2's
one-lane discipline.

**Honest counterweights, verified Nov 4:** mainnet SuperNode registry shows
**28 registered, 14 ACTIVE** (9 postponed, 2 storage-full, 2 disabled,
1 stopped); mainnet `lumerad v1.12.0`, testnet `v1.20.2-rc1`; the mainnet EVM
upgrade slipped past its scheduled height and is TBA; node/SuperNode source
is private (releases only); SDK `0.3.0` last published Jul 14. Appropriate for
encrypted capsules on testnet → soak, not sole custody of anything
load-bearing yet.

**Workshop deltas that touch this document:**

- §3 upload mapping confirmed: the SDK hashes first, registers the hash and a
  signed **layout** (which SuperNode holds which symbols) on chain, and only
  then ships bytes. `ACTION_REGISTERED` really is anchored-pending.
- §4 lifecycle unchanged. Treat `STORAGE_FULL` SuperNodes (now a documented
  Everlight state) as a distribution-time concern, not a retention failure.
- §5 custody: Lumera's encrypted-storage guide is now published (libsodium;
  wallet key = BLAKE2b(ADR-036 signature over a fixed message); random
  per-document key wrapped by the wallet key; manifest JSON; collaborator
  sharing by re-wrapping the document key). The worker-custodied KMS pattern
  remains our first lane; the wallet-derived pattern is the documented
  holder-custody option.
- **New candidate lane — compute-first private-state backup.** Lumera's own
  Midnight guidance names two patterns: *storage-first* (immutable evidence,
  what §9 already covers) and *compute-first* (continuously back up encrypted
  mutable private state so a holder who loses a device can restore and keep
  proving). The second is holder-facing and belongs to DIDz; HelixCTW's role
  would be the `commitment ↔ action_id ↔ key-custody` index only. Recorded in
  `DIDz-io/docs/LUMERA_STORAGE_EVALUATION.md` §7.
- §8 step 1 funding: faucet LUME, or ask Vincent (Discord) for testnet tokens;
  a grant program for mainnet storage tokens is forming.
