# Agent Authority Integration

## AgenticDID, TaskFence Ai, and HelixCTW

**Status:** Canonical relationship, verified local LegacyKey enforcement, and
planned external service boundary
**Last updated:** July 22, 2026

## Canonical relationship

DIDzM is the modular reference architecture. DIDz identifies accountable
principals and supplies trusted claims. AgenticDID binds an Ai agent to a
principal and defines portable, bounded, revocable authority through scoped
grants. TaskFence Ai operationalizes that grant model at the execution boundary.
It compiles a user's task into an enforceable Fence, evaluates every proposed
action, reserves bounded capacity, controls provider execution and returned
data, and records auditable receipts.

RWAz supplies stable object identity, ownership, encumbrance, provenance, and
governed transfer. HelixCTW is designed to supply reconstructible private data,
query, retrieval, and agent-memory services. The current proof of concept
implements only part of that target. The repositories remain independently
deployable and connect through versioned provider interfaces.

TaskFence Ai is therefore a practical build-out of the AgenticDID grants
concept. It does not replace AgenticDID. AgenticDID defines portable authority;
TaskFence makes that authority enforceable at ordinary software and provider
boundaries.

## Located source evidence

- AgenticDID's
  [`dynamic-intent-scoped-permissions.md`](https://github.com/bytewizard42i/AgenticDID_io_me/blob/a2b41807d8992e6912817ac850763786dacecc74/docs/dynamic-intent-scoped-permissions.md)
  defines the intent-to-scoped-grant flow and its bounded permission model.
- TaskFence Ai's
  [`DIDZM_SAFEGUARDS_INTEGRATION.md`](https://github.com/bytewizard42i/TaskFence_Ai/blob/f4b36237ea282f16591625bf9085c229c7e4f162/docs/DIDZM_SAFEGUARDS_INTEGRATION.md)
  explicitly identifies that dynamic-intent model as TaskFence's protocol
  provenance and maps DIDz, AgenticDID, RWAz, and HelixCTW into enforcement.
- The shared local primitive is
  `/home/js/DIDzMonolith/midnight-modules/modules/scoped-grant/README.md`.
  It remains a reference until a versioned proof adapter is implemented and
  tested in HelixCTW.

## Ownership boundaries

| Component | Owns | Does not own |
| --- | --- | --- |
| DIDz | Principal identity, trusted claims, controller and lifecycle semantics | Agent execution policy or asset state |
| AgenticDID | Agent identity, delegation lineage, scoped authority, attenuation, revocation, proof semantics | Provider execution or Helix data storage |
| TaskFence Ai | Deterministic action evaluation, reservations, provider mediation, output gating, receipts | Root identity, object ownership, or private data indexing |
| RWAz | Stable object identity, ownership, encumbrance, provenance, governed transfer | Agent policy or general data retrieval |
| HelixCTW | Authorized data location, indexing, retrieval, verification, agent memory, and audit composition | Root identity, grant semantics, or asset-law semantics |

## Current truth boundary

- The RealDeal fixture stores synthetic rows shaped like AgenticDID grants.
- The LegacyKey transaction enforces grant actor, estate resource, scope,
  status, expiry, source, policy, per-action cap, and cumulative cap.
- [`taskfence-local.ts`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/taskfence-local.ts) produces an
  explicit deterministic allow or deny decision for the exact action. Grant
  reservation and protected inheritance changes occur in the same retryable
  CockroachDB transaction.
- The chat model is offered only three coarse public RWA reads. Raw SQL,
  mutations, and every private read are blocked by default.
- A local continuity request uses an injected synthetic credential verifier to
  bind actor, session, and scope before memory access. It is an integration seam,
  not production authentication or the final public privacy boundary.
- HelixAgent does not currently call the external TaskFence Ai service.
- TaskFence Ai does not currently require AgenticDID or Midnight at runtime.
- DIDz, AgenticDID proof verification, RWAz chain state, and Midnight anchors are
  planned adapters unless [`IMPLEMENTATION_STATUS.md`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/IMPLEMENTATION_STATUS.md)
  explicitly identifies and tests a live path.

The central engineering rule is simple:

> Storing a grant is not enforcement. Every non-public operation must cross one
> deterministic authority gate before execution.

## Versioned integration seams

HelixCTW must keep portable grant evidence separate from execution enforcement.
It should not reach into TaskFence or AgenticDID storage directly.

- A `GrantEvidenceProvider` resolves DIDz or temporary principals and supplies
  AgenticDID or synthetic scoped-grant evidence. It does not execute tools.
- An `ActionEnforcementProvider` evaluates the exact action, reserves bounded
  capacity, mediates execution and output, and produces decision evidence.
  TaskFence Ai is the intended real provider for this seam.

The local RealDeal test implementation supplies deterministic substitutes for
both seams. In a later live path, AgenticDID or Midnight proof evidence becomes
an input to TaskFence enforcement, not an alternative that bypasses it.

```ts
interface GrantEvidenceV1 {
  schemaVersion: "1.0";
  grantEvidenceId: string;
  actorCommitment: string;
  agentCommitment: string;
  allowedScopes: string[];
  expiresAt: string;
  evidenceLabel: "LOCAL_TEST_GRANT" | "AGENTICDID_PROOF" | "MIDNIGHT_PROOF";
  proofReference?: string;
}

interface AuthorizationRequestV1 {
  schemaVersion: "1.0";
  requestId: string;
  actionId: string;
  taskId: string;
  fenceReference: string;
  grantEvidenceReference?: string;
  idempotencyKey: string;
  contextNonce: string;
  actorCommitment: string;
  agentCommitment: string;
  action: string;
  providerId: string;
  resourceType: string;
  resourceReference: string;
  requestedAmountMinorUnits?: string;
  currency?: string;
  counterpartyCommitment?: string;
  purpose: string;
  requestedAt: string;
  createsExternalEffect: boolean;
  destructive: boolean;
}

interface AuthorizationDecisionV1 {
  schemaVersion: "1.0";
  decisionId: string;
  requestId: string;
  actionId: string;
  requestHash: string;
  actionHash: string;
  outcome: "allow" | "deny" | "ask-human";
  reasonCodes: string[];
  authorityReference?: string;
  reservationReference?: string;
  enforcementProviderId: string;
  policyVersion: string;
  evidenceLabel: "LOCAL_TEST_FENCE" | "TASKFENCE_SERVICE";
  decidedAt: string;
  expiresAt?: string;
  signingKeyId?: string;
  signatureAlgorithm?: string;
  signature?: string;
}
```

This is a Helix adapter contract, not a competing TaskFence protocol. The
TaskFence adapter maps it to the canonical TaskFence `Fence`, `ActionEnvelope`,
`Decision`, and reservation schemas. A decision is usable only when its request
identifier, request hash, action hash, and provider identity match the
normalized action. Metered or external-effect actions require a reservation
before provider execution. External TaskFence decisions also require a
recognized signing-key identifier, algorithm, signature, and decision time;
local deterministic test decisions retain an explicit local evidence label.

No Helix operation may infer permission from the presence of a grant row or a
proof alone. It must receive an explicit allow decision for the exact action and
resource from the execution-enforcement seam.

## Execution flow

```text
user intent
  -> DIDz or temporary actor identity
  -> AgenticDID grant-evidence provider
       -> local synthetic grant in REALDEAL_TEST
       -> AgenticDID or Midnight proof evidence later
  -> proposed bounded action
  -> TaskFence action-enforcement provider
       -> local deterministic Fence in REALDEAL_TEST
       -> versioned TaskFence service adapter next
  -> allow, deny, or ask-human decision
  -> HelixCTW query or transaction
  -> RWAz object-state verification when available
  -> gated output
  -> CockroachDB audit event and receipt reference
```

## First integration slice

**Local status:** transaction and failure evidence complete; public interface
pending

The first slice is intentionally narrow:

1. A mock user selects one RWAz-style asset.
2. The user activates a Fence allowing one agent to request one defined action.
3. A disallowed action is denied before any database mutation.
4. An allowed action reserves authority atomically.
5. HelixCTW performs the transaction and appends ownership and audit evidence.
6. The future public interface shows the decision, database evidence, and
   receipt.

Steps 1 through 5 are verified with local synthetic providers. A selected
LegacyKey estate committed 5 ownership transfers, 1 stewardship transfer, 10
record-access grants, and 9 retained credentials. The forced-failure verifier
proved complete rollback, and an identical replay after success was denied
without mutation. See
[`REALDEAL_DATABASE_AND_LEGACYKEY.md`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/REALDEAL_DATABASE_AND_LEGACYKEY.md).

Replacing the local enforcement provider with TaskFence, and supplying
AgenticDID proof evidence to it, must not require changing the Helix business
operation.

## Required safeguards

- Fail closed when either required grant-evidence or action-enforcement provider
  is unavailable.
- Bind decisions to actor, agent, action, resource, purpose, amount,
  counterparty, provider, task, time, idempotency key, context nonce, and
  one-time request identifier.
- Reserve limited capacity before provider execution and settle or release it
  afterward.
- Enforce parent revocation and attenuation for delegated authority.
- Gate returned data, not only outgoing provider requests.
- Store reason codes, hashes, and outcomes without storing raw prompts, secrets,
  or unrestricted results.
- Keep TaskFence, AgenticDID, RWAz, and HelixCTW independently deployable.
