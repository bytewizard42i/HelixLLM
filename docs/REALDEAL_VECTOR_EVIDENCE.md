# RealDeal Vector Evidence

**Verified:** July 22, 2026

**Evidence label:** `REALDEAL_TEST_DETERMINISTIC_VECTOR_MECHANICS`

## What is real

A fresh local CockroachDB v26.2.3 reconstruction successfully stored and
queried:

| Vector projection | Count |
| --- | ---: |
| RWA public descriptions | 3,000 |
| Human and animal public or coarse identity descriptions | 910 |
| **Total** | **3,910** |

The schema uses `VECTOR(1536)` columns and cosine operator-class indexes that
match the application's `<=>` distance queries. Model-scoped unique indexes
allow one source object to have different provider vectors while preventing a
rerun of the same model from creating duplicates. Retrieval always filters by
the active model identifier, so it never ranks vectors from unrelated spaces
together.

The immediate second embedding run found no candidates, inserted no rows, and
attempted no provider calls.

## Privacy boundary

Vector text is built through narrow input contracts:

- RWA vectors use only the synthetic public description, object type,
  jurisdiction, valuation bucket, and optional coarse location.
- Entity vectors use only entity type, public display hint, coarse region, and
  synthetic animal-profile category.

Raw names, addresses, account numbers, policy numbers, identity-document
numbers, health conditions, medication data, credential claims, private-record
contents, and secrets are not accepted by these description builders. This is
important because an embedding cannot later redact one sensitive source field.

## What the deterministic provider proves

The local provider deterministically expands SHA-256 output to 1,536 finite
values. For one stored public description, the verifier regenerated the same
vector and queried CockroachDB with cosine distance. It returned an equivalent
description with distance `0`.

This proves:

- vector serialization and persistence;
- matching model selection;
- cosine query execution;
- exact-text deterministic recall;
- idempotent reruns;
- zero cloud and Amazon Bedrock calls.

## What it does not prove

The deterministic hash provider is not a semantic model. It cannot honestly
support claims such as understanding that “home” resembles “residential
property” or that two differently worded descriptions mean the same thing.
Semantic quality remains unverified until a separately acknowledged, tightly
bounded Amazon Titan subset is embedded and evaluated with explicit relevance
expectations.

The chat tool and command output therefore identify local results as
`DETERMINISTIC_VECTOR_MECHANICS_NOT_SEMANTIC`. They use
`SEMANTIC_PROVIDER_VECTOR_SEARCH` only when the validated live provider is
active.

## Reproduce locally

After the database setup and fixture load in
[`REALDEAL_TEST_MODE.md`](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/REALDEAL_TEST_MODE.md), run:

```bash
cd /home/js/DIDzMonolith/HelixCTW/hackathon/app
npm run embed
npm run realdeal:verify-vectors
npm run embed
```

The final command should report zero newly embedded rows and zero provider
calls. A partial batch is resumable. Any candidate failure now causes a failing
process exit instead of printing a misleading success summary.

## Next semantic-quality gate

Before a public claim or judge demonstration:

1. Choose a curated synthetic subset of 250 to 1,000 descriptions.
2. Define expected relevant results before calling Titan.
3. Enable `demo-live` plus the separate paid embedding acknowledgement and an
   explicit maximum-call cap.
4. Store Titan vectors under their own model identifier.
5. Measure retrieval relevance, latency, Request Units (RUs), vector-index
   storage, and Bedrock cost.
6. Keep the deterministic suite as the free Continuous Integration (CI) path.
