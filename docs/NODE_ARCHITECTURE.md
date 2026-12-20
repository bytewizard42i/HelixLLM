# Ember V_1 node architecture

**Decision proposal, 20 December 2026.** Start TestWired with **both Midnight Preprod and Cardano Preprod**. Use one synthetic job, one independently verifiable report and one commitment shared by both networks. This decision supersedes the earlier Cardano-first suggestion in the [experiment record](TWELVE_NODE_COMPUTE.md). The [observed baseline](../experiments/qwen/two-host-report.json) remains off-chain. Neither network has received a transaction from this project.

## Initial deployment

| Role | First placement | Responsibilities and limits |
| --- | --- | --- |
| Requester and verifier | Penelope | Select the exact model and decoding settings, generate a fresh public challenge, measure elapsed time, check returned results and retain the signed run record. Initially one operator controls both hosts. |
| Coordinator | Terry | Maintain a durable sequence of assignments, reserve capacity and issue expiring leases. Give the existing proof service first claim on resources. Stop new jobs if authority, proof load or assignment state is uncertain. |
| Worker | Penelope | Run the reference model or assigned layer ranges. Report usable capacity after reservations. Keep Ollama on loopback for independent requests. |
| Temporary worker | Terry | Admit one supervised stage during an idle window. The measured trial used layers 18 through 20. Release the process after the experiment. |
| Observer and replacement coordinator candidate | Third independently operated computer, to be enrolled | Replay the log, check independently timed results and reconcile both networks. Add a separate failure domain before claiming automatic failover. |
| Midnight adapter | Separate restricted process | Verify admission and scope, submit a minimal job record and read back the successful contract state. Keep proving and signing authority outside the workers. |
| Cardano adapter | Separate restricted process | Publish a compact checkpoint and verify transaction inclusion, network, signer, metadata and confirmation depth. Never delegate spending credentials to a worker. |

One computer can host several roles. Count machines, independent operators, sites, processes and identities separately. The first design has a single writer. If Terry stops, stop issuing leases until reconciliation. Do not elect Penelope automatically from a pair during a network split.

```mermaid
flowchart LR
    A[Requester and verifier] -->|Authorized job| B[Coordinator]
    B -->|Reserve a route| L[(Helix event ledger)]
    B -->|Expiring lease| P[Penelope worker]
    B -->|Expiring lease| T[Terry temporary worker]
    P <-->|Intermediate vectors| T
    P -->|Stage receipt| L
    T -->|Stage receipt| L
    L --> V[Independent verifier]
    V -->|One checkpoint| M[Midnight Preprod]
    V -->|Same checkpoint| C[Cardano Preprod]
    M --> R[Reconciliation]
    C --> R
    R --> L
```

The drawing shows intended responsibilities. The existing numerical runner sends intermediate values through the Penelope coordinator using an authenticated connection. It does not implement enrollment, leases, signed receipts, consensus or chain submission.

## The first paired Preprod run

1. **Establish network identity.** Lock both adapters to Preprod. Use the [Midnight environment directory](https://docs.midnight.network/relnotes/network) and [compatibility matrix](https://docs.midnight.network/relnotes/support-matrix). Current public access uses a Midnight Preprod Blockfrost project, node base `https://rpc.midnight-preprod.blockfrost.io` and indexer base `https://midnight-preprod.blockfrost.io/api/v0`. Follow the provider's authentication instructions on the server. Redact request addresses carrying credentials. Use [Cardano Preprod network magic 1](https://docs.cardano.org/cardano-testnets/getting-started/). Verify the expected genesis or chain identifiers and current tips before signing. Reject Preview, Mainnet, a stale indexer and unknown configuration.
2. **Set up dedicated test accounts.** Confirm test funds, fee ceilings and both signing workflows. Use a separate test wallet for each network. Record public deployment references and policy versions. Keep keys, provider tokens and private witnesses outside the repository, logs and worker processes.
3. **Admit a synthetic task.** Map TestTown device and operator fixtures to explicitly authorized test identities. The grant identifies purpose, model fingerprint, allowed layers, expiry and challenge. Check freshness and revocation before starting and again before delivery. Demonstrate rejection of an expired grant. TestTown supplies the actors and scenarios. Enrolled computers supply the actual processing and memory.
4. **Run a fresh comparison.** Pin the model, code, numerical libraries and decoding policy. Run the local baseline and a split run with the same challenge. Collect actual per-stage receipts and an independent observation of timing. Compare token identifiers and full score digests. Save differences as failures. The three historical prompts are a regression set. Add unseen challenges to test generalization.
5. **Commit one exact payload.** Create the immutable report first. Use the digest of the exact file bytes as the content fingerprint. For a private run wrap that fingerprint in a versioned, randomly blinded commitment with an unambiguous encoding. Specify identical byte order, domain, length and field mapping for both adapters. Publish a test vector before deploying. Do not truncate 32 bytes into one field or assume different hash functions agree. Keep transaction references in a separate reconciliation record to avoid a circular digest.
6. **Midnight Preprod.** Start with a small contract that checks current operator authorization, binds the permitted model and job commitment, and prevents consuming the same challenge twice. Keep identifying details in private state. Verify contract success and the resulting public state through a separate reader. A proof covers the encoded constraints only. See [private witnesses](https://docs.midnight.network/guides/private-state-witnesses) and [private state and disclosure](https://docs.midnight.network/concepts/how-midnight-works/keeping-data-private).
7. **Cardano Preprod.** Put the matching commitment, schema version and a non-identifying checkpoint reference in [transaction metadata](https://developers.cardano.org/docs/transaction-metadata/). Agree on a label before sending. Verify inclusion, the expected publisher, the configured confirmation policy and the exact commitment with a second reader. A public checkpoint shows what was committed and when.
8. **Reconcile independently.** Treat the two transactions as separate operations. Keep a durable outbox keyed by network, run and purpose. After a timeout query the chain before any retry. A missing confirmation stays pending. A rollback, conflict, duplicate or changed commitment requires reconciliation. Release no reward based on a partial pair. A public digest and an authorization proof cannot establish machine count, accurate clocks or faithful neural computation.

The first successful TestWired evidence bundle must contain the exact report, a successful comparison, both transaction references, contract address, network identifiers, block references, observed confirmation policy, independent reads and a reproducible verifier. Run a negative trial with a mismatched commitment. Do not promote the historical off-chain report just because its fingerprint is available.

## Node records and the complete Helix ledger

The proposed **supernode** is an enrolled coordinator that retains the complete ordered history of Helix coordination events. Each replica must be able to replay that history to recover current membership, permissions, assignments, completed receipts and checkpoint state. Full Cardano and Midnight chain histories are separate infrastructure decisions.

| Record | Required information |
| --- | --- |
| Node enrollment | Rotatable public key, operator commitment, device claim, failure domain, capabilities, permitted model digests and expiry |
| Capacity report | Monotonic counter, observation time, free memory after reservations, compatible layers, queue, link measurements, proof status and drain flag |
| Job and lease | Unique challenge, exact model and policy, half-open layer range, reservation, deadline, coordinator term, attempt number and fencing token |
| Stage receipt | Job and attempt, prior receipt, input and output commitments, model and range, observed durations and counters, worker signature |
| Ledger entry | Sequence, term, event type, prior entry digest, payload commitment, authorized signer and schema version |
| Checkpoint | Sequence range, root, signing policy, both network references, independently observed status and rollback events |

Keep rapidly changing heartbeats in an expiring cache. Persist the accepted scheduling decisions and the relevant capacity evidence. Store raw prompts, intermediate vectors, attention caches, personal details and secrets outside the ledger. Separate archival retention from live database compaction. A snapshot accelerates restart. It does not replace the complete event history. Test restoration by replaying from genesis and comparing the resulting checkpoint with an independent replica.

## Auto-balancing rules to test

The [offline policy](../architecture/policy.py) illustrates an admission decision for a **new** job or stage. It does not grant authority. These are initial tuning values.

1. Advertise signed capacity every five seconds. Exclude reports aged 15 seconds or more. Reject duplicate advertisements, unknown proof load, invalid grants, inconsistent versions, missing layers, draining nodes, unsafe memory budgets or an impossible deadline.
2. Reserve the weights, expected context, workspace, transport buffers and host safety margin before assigning. Enforce the same check locally. Reserve the entire pipeline or release all tentative reservations. A single available slot cannot make an incomplete route runnable.
3. Estimate completion time by adding queue delay, cold load, processing and transfer time across adjacent stages. For a whole pipeline evaluate the sum for latency and the slowest stage for sustained throughput. A faster processor can lose to a slower one across a costly link.
4. Keep the preferred route unless a compatible challenger is at least 15% faster for three consecutive fresh reports. Reset the streak if the challenger, topology, workload class or leader changes. A hard safety failure removes a candidate immediately. Break ties deterministically. Queue with an expiry when no safe route exists.
5. Change new assignments first. Drain current work at a safe boundary. A replacement must reconstruct its attention history from an authorized checkpoint or restart the attempt with approval. Never silently replay a private prompt or accept a stale attempt twice.
6. Measure replica scheduling and pipelining separately. Full replicas handle independent requests. Layer splitting serves a different goal, fitting a model across smaller working sets. Rebalance stage boundaries based on measured cost rather than assuming identical layer counts mean identical loads.

## From two hosts to supernodes

| Phase | Placement | Failure rule |
| --- | --- | --- |
| First TestWired target | Two hosts, one sequencer, one independent log copy, two network readers | Pause dispatch on coordinator loss. Reconcile leases manually. |
| Three independent sites | Three voting supernodes with replicated event history and a tested consensus implementation such as [etcd](https://etcd.io/docs/v3.6/faq/) | Require two of three votes to commit. One voter can fail. A minority cannot issue new leases. |
| Twelve physical computers | Start with three supernodes among the twelve. Permit dual roles only with capacity reservations. Add independent observers and spare stage coverage. | Lose a worker, replace a leader, partition the network and verify that stale leases cannot finalize work. |
| Open operator network | Decide admission, incentives, dispute policy, independent attestation and malicious-node resilience after measurements | Crash-tolerant majority voting does not protect against dishonest operators. Review that threat model before opening enrollment. |

Use a monotonically increasing fencing token so a worker can reject a previously valid assignment after leadership changes. A stale coordinator must not authorize new work even if it retains a network connection. The scheduling service may use consensus for leases and indexes while signed, append-only event segments preserve history. Maintain separately verified backups. Keep chain latency outside the per-token execution path.

## Rehearse the policy offline

```bash
python3 -B -m unittest discover -s architecture -v
```

These fixtures exercise admission, hysteresis, quorum loss, conflicting observations and rollback handling. A fixture reporting `MATCHED` has no evidentiary value on either chain.
