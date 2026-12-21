# HelixLLM

<p align="center">
  <a href="docs/assets/ember-v1-reveal.png">
    <img src="docs/assets/ember-v1-reveal.png" width="480" alt="HelixLLM, Ember V_1 language model prototype. Two points of light on Earth form a blue helix among the stars. The world working together to support language models. Everything could change.">
  </a>
</p>

**Ember V_1** is the first assistant in the Helix Large Language Model project. Our goal is to run the same model locally and across twelve independently operated computers, compare the results and performance, and verify the evidence on **Midnight Preprod and Cardano Preprod**.

[Start with the node architecture](docs/NODE_ARCHITECTURE.md) · [Read the experiment](docs/TWELVE_NODE_COMPUTE.md) · [Reproduce the checks](experiments/qwen/README.md) · [Meet Ember V_1](docs/EMBER_V_1.md)

## What worked

**Compute first.** The intended incentive comes from the usage fee paid by the person requesting an answer. Participants who supply the accepted compute earn from that fee. Operators cover the cost of this pilot. Payments are deferred. The [192-request comparison and funding model](docs/COMPUTE_FIRST.md) explain the evidence and the limits.

Penelope and Terry executed one Qwen3 model across twelve worker processes on two computers. All twelve measured output tokens and all twelve complete score vectors matched the single-process reference. The temporary worker on Terry processed three layers and exited. A separate, disposable Linux guest also booted and powered off successfully.

| Placement | Median first token | Median generation speed |
| --- | ---: | ---: |
| One local worker | 418 milliseconds | 10.68 tokens per second |
| Twelve local workers | 451 milliseconds | 9.96 tokens per second |
| Twelve workers on two computers | 530 milliseconds | 8.61 tokens per second |

The split reduced peak memory per worker and cost about 19.4% in generation speed across two machines. These are three short public prompts per configuration. The results establish a limited comparison, with one coordinator and one operator. Independent decentralization, sustained multi-user throughput, replicated consensus and on-chain confirmation remain open.

## Verify locally

Run these commands from the repository root with Python 3.11 or 3.12. They require no model downloads, credentials or chain access.

```bash
python3 -B experiments/qwen/verify.py
python3 -B -m unittest discover -s experiments/qwen -v
python3 -B -m unittest discover -s architecture -v
```

The [recorded report](experiments/qwen/two-host-report.json) is an unsigned off-chain observation. The [policy examples](architecture/policy.py) are offline fixtures. **TestWired is the next target.** Require successful, independently read transactions on both Preprod networks before describing the pair as confirmed.

## Documentation

| Topic | Guide |
| --- | --- |
| Node roles, automatic balancing, failover and a complete Helix event ledger | [Initial node architecture](docs/NODE_ARCHITECTURE.md) |
| Scientific experiment & verified results report (M1, M2, paired `MATCHED`) | [Scientific report](docs/SCIENTIFIC_REPORT.md) |
| Self-hosted Midnight Preprod indexer feasibility study (parked for POC) | [Indexer feasibility](docs/INDEXER_FEASIBILITY.md) |
| Architecture decisions, toolchain matrix (0.37.0 / ledger 9) and open ADRs | [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md) |
| Parallel Track A/B plan, exit criteria and TestWired definition of done | [TestWired plan](docs/TESTWIRED_PLAN.md) |
| Model roles, harness options and permission boundaries | [Ember V_1](docs/EMBER_V_1.md) |
| TestTown, twelve physical computers and acceptance tests | [Distributed compute plan](docs/TWELVE_NODE_COMPUTE.md) |
| Exact measurements, model fingerprints and reruns | [Laboratory instructions](experiments/qwen/README.md) and [report](experiments/qwen/two-host-report.json) |
| Ten models, local Ollama and the original accelerated benchmark | [Compute guide](docs/COMPUTE.md) |
| Terry's storage, proof priority, guest lifecycle and current limitations | [Hosting plan and installation update](docs/TERRY_COMPUTE_PLAN.md) |
| Cardano document archiving, storage choices and remaining protocol questions | [Compute and asset research](docs/COMPUTE_AND_ASSET_GAPS.md) |
| Real-world asset protocols | [199 project records](docs/RWA_PROTOCOL_SCREEN.md) |
| Data access, authority and evidence | [Gateway](docs/PUBLIC_GATEWAY_CONTRACT.md), [agent authority](docs/AGENT_AUTHORITY_INTEGRATION.md), [agent memory](docs/REALDEAL_AGENT_MEMORY_EVIDENCE.md) and [vectors](docs/REALDEAL_VECTOR_EVIDENCE.md) |
| Long-term storage | [Lumera Cascade integration study](docs/LUMERA_CASCADE_INTEGRATION.md) |
| Earlier repository roles | [Helix repository map](docs/REPOSITORY_MAP.md) and the [archived field guide](docs/archive/HelixCTW-Guide.html) |

## Scope and provenance

The architecture in this repository takes precedence for the next experiment. The earlier guides, original field guide and [HelixCTW source milestone](https://github.com/bytewizard42i/HelixCTW/tree/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b) preserve the reasoning and original plans. Guides for the HelixCTW application still run in that repository. The comparison code, report and verifier here run independently. The original snapshot was imported on 20 December 2026 with cross-repository links adapted.

No model weights, personal conversations, service credentials or signing material belong in Git. Review each publisher's license before distributing model files. Use synthetic fixtures for this phase.
