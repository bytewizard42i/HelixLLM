# HelixLLM · Ember V_1

> **What if your computer helped answer my question, and I paid you for the work?**

HelixLLM is a peer-to-peer network prototype for running language models on computers people already own. In the proposed service, you set **one budget per answer**. Contributors share the fee, and both sides get a receipt they can check.

**Ember V_1** is our first assistant prototype. In a Qwen3 test, four computers cut the median time for 12 requests from **8.42 to 4.79 seconds**. In a separate test, **Midnight and Cardano recorded the same receipt fingerprint**.

**TestWired** · Synthetic requests · Test networks only · No Mainnet deployment or real payments

[How it works](#how-it-works) · [Performance](#the-fourth-computer) · [Evidence](#follow-the-receipt) · [Run the checks](#run-the-checks) · [Reading guide](#reading-guide)

<p align="center">
  <a href="docs/assets/ember-v1-reveal.png">
    <img src="docs/assets/ember-v1-reveal.png" width="400" alt="HelixLLM, Ember V_1 language model prototype. Two points of light on Earth form a blue helix among the stars. The world working together to support language models. Everything could change.">
  </a>
</p>

## How it works

Imagine a university lab with a queue of questions and several idle computers. The lab wants to put them to work, limit what its Ai assistant can spend, and explain a disputed charge six months later.

| Step | What the lab can check |
| --- | --- |
| **1. Authorize** | A [single-use grant](contracts/job-auth.compact) on Midnight ties permission to an operator, job, model, scope and expiry. The [accounting rules](architecture/accounting.py) track the spending limit separately. |
| **2. Run** | A worker takes a whole question. The [model manifest](manifests/qwen3-4b-ember-v1.json) identifies the exact model files, software and settings used for comparison. |
| **3. Record** | Each worker [signs a receipt](architecture/receipts.py) for its part of the job. The reviewer can check the signature and detect later changes. |
| **4. Settle** | Compute, coordination and auditing share one fee. Unused funds go back to the requester. A duplicate receipt cannot create another charge in the [accounting tests](architecture/test_accounting.py). |

These are separate experiments. **Private prompts stay on trusted local machines.** The distributed experiments use public or synthetic inputs.

## The fourth computer

Adding a fourth computer **slowed the batch down**. Three computers finished 12 requests in a median of **5.64 seconds**. With all four taking the next available job, the median rose to **6.51 seconds**. A slower computer could pick up one of the last jobs and leave the others waiting.

We [reserved the last few jobs for faster workers](experiments/qwen/run_four_host_tail_aware.py) so slower machines could still help early. This *tail-aware* scheduling brought the median down to **4.79 seconds** and raised output by **36%** over the first four-computer run.

| Computers and scheduling | Median batch | Tokens per second | Speedup¹ |
| --- | ---: | ---: | ---: |
| [One · Penelope](experiments/evidence/four-host-tail-aware.json) | 8.42 s | 5.70 | 1.00x |
| [Two · add Chuck](experiments/evidence/penelope-chuck-burst.json) | 6.21 s | 7.71 | 1.33x |
| [Three · add Terry](experiments/evidence/three-host-burst.json) | 5.64 s | 8.52 | 1.50x |
| [Four · add Sparkle](experiments/evidence/four-host-burst.json) | 6.51 s | 7.37 | 1.31x |
| **[Four · tail-aware scheduling](experiments/evidence/four-host-tail-aware.json)** | **4.79 s** | **10.04** | **1.76x** |

¹ Each speedup compares total output per second with Penelope alone **in the same experiment**. The first row shows the baseline for the last row. A token is a piece of generated text.

**48 of 48 answers matched the reference in each configuration.** Each used four batches of 12 requests, repeating three short prompts with four output tokens each. This measures how fast the group clears a queue. It tells us little about long conversations or the quality of an answer.

<details>
<summary>Inspect the work split and single-computer baselines</summary>

| Run | Penelope | Chuck | Terry | Sparkle | Penelope alone |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two computers | 36 | 12 | | | 5.78 tokens/s |
| Three computers | 24 | 12 | 12 | | 5.69 tokens/s |
| Four, first available | 22 | 8 | 10 | 8 | 5.65 tokens/s |
| Four, tail-aware | 26 | 6 | 12 | 4 | 5.70 tokens/s |

- The two-computer run reached 98.4% of the combined individual rates, calculated as `7.7083 / (5.7840 + 2.0503)`. The original four-computer test measured Penelope alone at 8.50 seconds per batch.
- Sparkle's older Intel i7-2600 produced the same output tokens. Its internal numerical scores differed from the other machines. See the `score_digests_equal` field in the [recorded jobs](experiments/evidence/four-host-tail-aware.json).
- During the last four jobs, the scheduler stops assigning work to a computer whose estimated time per job exceeds 1.45 times the fastest estimate.

</details>

### Why give a worker the whole question?

A full copy of a model can answer a question without sending intermediate calculations across the network for every token. HelixLLM targets models with **4 to 32 billion parameters**. The measurements here use **`qwen3:4b`**, at the small end of that range.

- **For a queue of questions**, [four copies on Penelope](experiments/evidence/penelope-burst.json) reached **14.23 tokens per second**, 2.52x the single-worker rate. All 192 answers across four layouts matched. This was the fastest local result.
- **When memory is tight**, [splitting one model into 12 stages on two computers](experiments/qwen/two-host-report.json) let Terry's worker peak at 175.2 mebibytes. All 12 tokens and their complete score vectors matched. Generating one token after another was 19.4% slower than on one worker.

The [architecture decisions](docs/ARCHITECTURE_DECISIONS.md) explain the trade-off. A future router could send a whole question to one or two specialists, such as a coding model and a math model, and divide one fee between them.

## Follow the receipt

**Did the grant work a second time?** No. [Midnight Preprod](contracts/m2-preprod-evidence.json) recorded one accepted job. All six ledger checks passed. The contract also rejected [seven invalid attempts](contracts/m2-preprod-negative-checks.json), including a replay and a fresh challenge with the same grant. Those checks ran against live Preprod state before broadcast.

**How did we detect a changed report?** The [Cardano Preprod report check](anchors/m1-preprod-evidence.json) matched the original file and detected a one-byte change. In a separate test, [both networks recorded the same receipt fingerprint](anchors/paired-preprod-evidence.json). The comparison returned `MATCHED`.

**How was the test fee divided?** In [Sparkle's offline audit](experiments/evidence/sparkle-telemetry-audit.json), 48 accepted jobs had a budget of 100 units each. Of **4,800 units** budgeted, **4,320** went to contributors and **480** went back to the requester. A [Cardano Preprod transaction](anchors/batched-settlement-evidence.json) then split 43.20 test ada among five roles, including the coordinator and auditor. The sixth output was change.

> **The limit of a receipt.** A signature identifies the signing key. A ledger entry timestamps a fingerprint. The machine count, timing and accuracy of the computation still need independent checks.

<details>
<summary>Inspect the transaction and contract identifiers</summary>

- **Cardano report (M1)** · Block `5,553,865`, metadata label `16777`. The [observer check](scripts/observer_check.py) uses Koios, the same provider used for submission. A second data provider would give a stronger independent check.
  - `5b87172c0533ea2ec6890a5b9be5262015931564338944bcfa943a32a6c36d4b`
- **Midnight grant (M2)** · Compact compiler `0.37.0`, language `0.29.0`, runtime `0.22.0`, Midnight.js `6.0.0`.
  - `4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6`
- **Paired receipt** · Cardano block `5,554,112` and Midnight block `3,926,627`. [The comparison](architecture/policy.py) checks the shared fingerprint.
  - `8f927d1c09dd37b25686645c1deaf9fb0bff116716e061c20009d7800f765739`
- **Cardano settlement** · Block `5,554,391`, transaction fee of 183,741 lovelace.
  - `f1bdf2dbaceb1e19b032432d6ef57539882a4570097eca97cc232c23bef0465b`

</details>

## Run the checks

From the repository root on Linux, use Python 3.11 or newer. Start offline with the saved two-computer experiment. No wallet, model download or network connection is needed.

```bash
python3 -B experiments/qwen/verify.py
```

Look for `Verified internal consistency`. This checks the saved report without running the model again.

For the [TestWired scorecard](scripts/full_testwired_showcase.py), use a Python environment with `cryptography` installed and internet access to Koios.

```bash
python3 -B scripts/full_testwired_showcase.py
```

Look for `"paired_status": "MATCHED"` and `"all_checks_passed": true`. The script reads Cardano Preprod live, uses saved Midnight and three-computer results, and tests signatures, accounting and recovery locally. It sends no transactions.

<details>
<summary>Verify the other saved runs and run the test suites</summary>

```bash
python3 -B experiments/qwen/burst.py --verify experiments/evidence/penelope-burst.json
python3 -B experiments/qwen/two_host_burst.py verify experiments/evidence/penelope-chuck-burst.json
python3 -B -m unittest discover -s experiments/qwen -v
python3 -B -m unittest discover -s architecture -v
python3 -B -m unittest discover -s anchors -v
```

The architecture tests also use `cryptography`. For the contract simulator, first follow the [local contract setup](contracts/README.md) to install dependencies and compile the contract.

```bash
(cd contracts && npm test)
```

</details>

## Open questions

- **Scale.** Would longer requests still finish faster on machines run by independent operators over the public internet? One operator ran these trials. In a [three-machine vote](experiments/evidence/live-quorum-proof.json), two votes approved work and one vote failed. The [twelve-node plan](docs/TWELVE_NODE_COMPUTE.md) extends the failure tests.
- **Cost.** Would the fee cover electricity, bandwidth, failed runs and verification while leaving contributors a reason to participate? [The funding model](docs/COMPUTE_FIRST.md) sets out the accounting rule. Real operating margins remain open.
- **Privacy.** Could a worker learn sensitive details from intermediate calculations? Until that risk is addressed, keep private work local. [Future concepts](docs/BREAKTHROUGH_IDEAS.md) include local filtering, specialist models and compensation for domain expertise.

## Reading guide

| Start here | Go deeper |
| --- | --- |
| [Meet Ember V_1](docs/EMBER_V_1.md) | [Model comparison](docs/COMPUTE.md) · [Hosting plan](docs/TERRY_COMPUTE_PLAN.md) |
| [Scientific report](docs/SCIENTIFIC_REPORT.md) | [Laboratory instructions](experiments/qwen/README.md) · [Earlier hardware comparison](https://github.com/bytewizard42i/HelixLLM/blob/2e2f179d86da5d44553c9a6d855fad01be8e35f0/README.md#why-small-to-medium-models-win-decentralized) |
| [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md) | [Node roles and recovery](docs/NODE_ARCHITECTURE.md) · [TestWired plan](docs/TESTWIRED_PLAN.md) · [Indexer feasibility](docs/INDEXER_FEASIBILITY.md) |
| [Data access](docs/PUBLIC_GATEWAY_CONTRACT.md) | [Agent authority](docs/AGENT_AUTHORITY_INTEGRATION.md) · [Memory](docs/REALDEAL_AGENT_MEMORY_EVIDENCE.md) · [Vectors](docs/REALDEAL_VECTOR_EVIDENCE.md) |
| [Compute and asset gaps](docs/COMPUTE_AND_ASSET_GAPS.md) | [199 real-world asset projects](docs/RWA_PROTOCOL_SCREEN.md) |

Keep model weights, personal conversations, credentials and signing keys out of Git. Review each model's license before redistribution or paid use.
