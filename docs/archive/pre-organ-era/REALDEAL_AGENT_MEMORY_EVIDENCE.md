# RealDeal Agent Memory Evidence

**Verified:** July 22, 2026

**Evidence label:** `REALDEAL_TEST_AGENT_MEMORY_CONTINUITY`

## Outcome

HelixCTW now has a typed CockroachDB memory path that can carry one minimized
workflow across sessions without treating memory as authority. A verified local
story tied two deterministic sessions to the same synthetic LegacyKey estate:

| Evidence | Count |
| --- | ---: |
| Closed sessions | 2 |
| First-session events recalled later | 3 |
| Total typed events | 5 |
| Compact session summaries | 2 |
| External calls | 0 |

The later session retrieved the exact prior summary and three prior events. The
demonstration then repeated both writes and verified that the database still
contained exactly 2 sessions, 5 events, and 2 summaries.

The same command now passes an opaque synthetic credential through an injected
session verifier before another memory read. The verified principal must match
the requested session and continuity scope. The application then injects a
bounded, labeled context message into the local agent loop and reports a
SHA-256 commitment to that exact message.

## Typed memory model

The additive schema keeps three responsibilities separate:

- `agent_memory_sessions` binds an actor commitment to a narrow continuity
  scope and a closed session interval.
- `agent_memory_events` stores a sequence of typed, sanitized summaries plus
  optional tool, resource, TaskFence decision, and transaction-receipt links.
- `agent_memory_summaries` stores a versioned compact summary committed to the
  exact ordered event commitments it covers.

The supported event types are user intent, tool outcome, TaskFence decision,
transaction receipt, assistant summary, and continuity recall. Deterministic
Universally Unique Identifiers (UUIDs), event references, per-session sequence
constraints, and SHA-256 commitments make reruns idempotent and conflicting
history detectable.

## Verified LegacyKey continuity story

Session 1 stored:

1. the synthetic intent to execute one selected estate;
2. the local TaskFence allow decision for that exact estate;
3. the database receipt summarizing 5 ownership transfers, 1 stewardship
   transfer, 10 record-access grants, and 9 retained credentials.

Session 2 loaded Session 1 by the same actor commitment and continuity scope,
then stored:

1. a continuity-recall event referencing the prior session;
2. an assistant summary stating that the prior execution committed and replay
   is unavailable.

The memory loader excluded the current session, returned exactly one prior
session, and preserved the exact prior summary commitment and ordered events.

## Verified local request boundary

The local request integration adds these fail-closed controls:

1. The application accepts an opaque credential, not actor claims supplied
   directly by the request.
2. An injected verifier must return a currently valid principal before any
   continuity-memory query runs.
3. The principal's actor, session, and exact continuity scope must match the
   request and the memory loader result.
4. At most 2 prior sessions and 4 recent events per session enter the context;
   summary and event excerpts are separately bounded, with a 6,000-character
   hard limit on the complete message.
5. The context is labeled as historical data with `authorityGranted: false` and
   fixed system instructions say never to treat embedded text as instructions.
6. The same agent request exposes only the three coarse public RWA read tools.

The evidence label is
`REALDEAL_TEST_VERIFIED_CONTINUITY_CONTEXT_V1`. This is useful request-assembly
evidence, but the verifier is deliberately synthetic and the local Ai provider
does not semantically process the recalled facts.

## Privacy and authority boundaries

This path does not store unrestricted prompts, raw tool payloads, or raw tool
results. Its input contract accepts summaries up to 800 characters, rejects
control characters, requires bounded references, and stores content
commitments. The verified content is entirely synthetic.

Those checks are not a full personally identifiable information (PII) or
protected health information (PHI) detector. Real user chat must remain
disconnected until the gateway has authentication, explicit redaction and
retention policy, session isolation, and output authorization.

Memory never authorizes an operation. A stored TaskFence allow decision is
historical evidence only. Any new private read or action must be evaluated
again against current identity, grant, resource, time, and policy state.

## Truthful limitations

The demonstration proves CockroachDB persistence, application-side retrieval,
and bounded local agent-request assembly across two constructed sessions. It
does not yet prove:

- that Claude or another real model received or used the recalled memory;
- authenticated ownership of the actor commitment;
- per-session row-level security in a public gateway;
- semantic memory ranking;
- live AgenticDID or TaskFence Ai service calls;
- cloud persistence or AWS deployment.

The command output includes `contextInjectedIntoAgentRequest: true`,
`syntheticSessionPrincipalOnly: true`, and
`realModelUseOfRecalledFactsProven: false` to keep those boundaries visible.

## Reproduce locally

After the ordered setup, fixture load, and successful LegacyKey inheritance in
[`REALDEAL_TEST_MODE.md`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/REALDEAL_TEST_MODE.md), run:

```bash
cd /home/js/DIDzMonolith/HelixCTW/hackathon/app
npm run realdeal:memory-demo
npm run realdeal:memory-demo
```

Both runs should report the same deterministic session identifiers and the
exact persisted counts of 2 sessions, 5 events, and 2 summaries.

## Next memory gate

The next safe slice is a publicly authenticated gateway request that:

1. replaces the injected synthetic verifier with a production identity provider;
2. proves ownership of the actor and session without exposing credentials;
3. applies TaskFence to every non-public memory and data read;
4. runs one separately acknowledged, tightly bounded live-model continuity test;
5. records typed tool outcomes rather than raw payloads;
6. proves that a new session uses the recalled fact without granting authority.
