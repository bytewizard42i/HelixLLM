# Where to work on HelixCTW

**Start in [HelixCTW](https://github.com/bytewizard42i/HelixCTW).** It owns the common data and compute design. Start a feature in the shared implementation, test it locally, and port it to a deployment edition only when needed.

[Run local compute](COMPUTE.md) · [Review design gaps](COMPUTE_AND_ASSET_GAPS.md) · [Check the implementation record](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/IMPLEMENTATION_STATUS.md)

## Suggested order and GitHub descriptions

| Order | Current project | Suggested description | Proposed name if links are migrated |
| --- | --- | --- | --- |
| 1 | [HelixCTW](https://github.com/bytewizard42i/HelixCTW) (private) | Shared registry, agent memory and local inference for DIDzMonolith. Includes the compute marketplace design. | Keep `HelixCTW` |
| 2 | [MidnightHelixCTW](https://github.com/bytewizard42i/MidnightHelixCTW) (public) | Standalone agent memory demo using CockroachDB, synthetic records and Amazon Web Services. Includes a Midnight integration plan. | `HelixCTW-Agent-Memory-Demo` |
| 3 | [HelixCTW-Cloudflare](https://github.com/bytewizard42i/HelixCTW-Cloudflare) (private) | Cloudflare deployment edition with Workers, R2 and an Anthropic client. | Keep `HelixCTW-Cloudflare` |
| 4 | [HelixCTW-Google-Cloud-Platform](https://github.com/bytewizard42i/HelixCTW-Google-Cloud-Platform) (public) | Google Cloud deployment edition with Cloud Run, object storage and a synthetic memory demonstration. | `HelixCTW-Google-Cloud` |
| 5 | [spicedb_for-HelixCTW](https://github.com/bytewizard42i/spicedb_for-HelixCTW) (public) | Fork of [SpiceDB](https://github.com/authzed/spicedb) for evaluating relationship-based permissions. | `HelixCTW-SpiceDB-Fork` |

These labels are proposals. Preserve visibility and attribution. The editions have diverged. For example, compare the [core provider](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/bedrock.ts) with the [Cloudflare provider](https://github.com/bytewizard42i/HelixCTW-Cloudflare/blob/main/hackathon/app/src/bedrock.ts) despite the same filename. The [standalone memory evidence](https://github.com/bytewizard42i/MidnightHelixCTW/blob/main/docs/archive/cockroachdb/2026-08-17-live-memory-proof.md) documents actual storage and retrieval with synthetic vectors. The [Google deployment](https://github.com/bytewizard42i/HelixCTW-Google-Cloud-Platform/blob/main/service/src/synthetic-embedding.js) also contains a synthetic generator.

## How to organize without disrupting the builds

1. Use this page as the ordered index. Make the shared project the starting point for internal work. The [compute module](https://github.com/bytewizard42i/HelixCTW/tree/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/compute) belongs here for now. Promote it to a shared package inside this repository if a second client needs it.
2. Prioritize the memory demonstration for a future rename. Its current name can make it sound like the canonical Midnight implementation. Retain historical hackathon references. Shortening the Google project name is optional.
3. All five repositories are [DIDzMonolith submodules](https://github.com/bytewizard42i/DIDzMonolith/blob/main/.gitmodules). Current paths also appear in the [submission manifest](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/docs/SUBMISSION_COMPONENT_MANIFEST.md), [gateway contract](PUBLIC_GATEWAY_CONTRACT.md), storage plans and other project notes. Changing a GitHub name, a local folder and a parent pointer are separate operations.
4. Before any rename, inventory case variants and proposed names across checkouts, imports, package names and locks, scripts, tests, workspace files, workflows, permission grants and cloud build roots. Check domains, service hooks and published links. Keep existing folder names and compatible entry points during migration. Verify a fresh recursive checkout, builds and deployed routes before retiring compatibility. Keep a mapping for old links and record any unverified external service. No external settings were changed or certified in this review.

A shared feature should have one implementation and provider-specific adapters. Keep stage names in test configurations, evidence and labels. Avoid tying long-lived repository names to DemoLand, TestWired or RealDeal.
