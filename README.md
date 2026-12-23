<p align="center">
  <a href="docs/assets/ember-v1-reveal.png">
    <img src="docs/assets/ember-v1-reveal.png" width="400" alt="HelixLLM, Ember V_1 language model prototype. Two points of light on Earth form a blue helix among the stars. The world working together to support language models. Everything could change.">
  </a>
</p>

<h1 align="center">HelixLLM · Ember V_1</h1>

<p align="center">
  <strong>One perfect Organ — copy that format a million times.</strong>
</p>

<p align="center">
  <a href="docs/ONE_PERFECT_ORGAN.md">One Perfect Organ</a> ·
  <a href="docs/BRAVE_NEW_WORLD_II.md">Thesis (Brave New World II)</a> ·
  <a href="#the-fourth-computer">Earlier baseline</a> ·
  <a href="#follow-the-receipt">Post-MVP proofs</a> ·
  <a href="#run-the-checks">Run the checks</a> ·
  <a href="#reading-guide">Reading guide</a>
</p>

**HelixLLM** takes the idea of an AI datacenter and splits it across shared, ordinary computers. Our founding thesis is [**Brave New World II**](docs/BRAVE_NEW_WORLD_II.md): *do not make every node carry everything — spread the weight RAID-array style.*

> **POC MVP ethos (Big Red Commerce Bank principle):** *"We don't want to make a million perfect checks — we want to make **one** perfect check and copy that format a million times."*
>
> **Current focus (`2026-12-22`):** **No payments. No privacy yet.** First build **one perfect Organ** — a reproducible, self-profiling, truly disk-sharded multi-computer LLM module where **no single worker holds the whole model on disk** — then hide latency with micro-batching, form regional low-RTT Organs, add an external node (**Mauricio**), and finally re-attach our already-prototyped Midnight privacy and DIDz/Cardano micropayments. Read [**`docs/ONE_PERFECT_ORGAN.md`**](docs/ONE_PERFECT_ORGAN.md).

**What's already proven below:** On our 4 live machines (`Penelope`, `Chuck`, `Terry`, `Sparkle`), replicated full models hit **4.79 s median for 12 requests (`1.76×`)**, and our Post-MVP Midnight + Cardano `TestWired` prototypes already recorded a shared `MATCHED` receipt fingerprint and a 5-way batched test payout.

> **TestWired** · Ember V_1 is our first assistant prototype. Everything uses synthetic requests and test funds. No Mainnet deployment or real customer payments.

## How it works

Imagine a university lab with 12 questions waiting and four computers free. Can it put all four to work, cap what its Ai assistant spends, and explain a disputed charge six months later?

1. **Grant permission.** A [single-use Midnight grant](contracts/job-auth.compact) specifies who can run which job, with which model, for what purpose and until when. [Accounting](architecture/accounting.py) enforces the spending limit separately.
2. **Assign a question.** A worker runs the whole model. The [model manifest](manifests/qwen3-4b-ember-v1.json) identifies the files, software and settings used in the test.
3. **Sign the result.** Each worker [signs a receipt](architecture/receipts.py) for its contribution. A reviewer can check the signature and spot later changes.
4. **Divide the fee.** Workers, the coordinator and the auditor share one charge. The [accounting tests](architecture/test_accounting.py) confirm duplicate receipts earn nothing extra and unused units go back to the requester.

**Private prompts stay on trusted local machines.** The distributed experiments use public or synthetic inputs.

## The fourth computer

**Adding a fourth computer slowed us down.** Three computers finished 12 requests in a median of 5.64 seconds. When the fourth joined, a slower machine could pick up the last job and leave the others waiting. The median rose to 6.51 seconds.

<p align="center">
  <a href="docs/assets/ember-v1-batch-time.svg">
    <img src="docs/assets/ember-v1-batch-time.svg" width="700" alt="Median seconds for 12 requests. One computer took 8.42, two took 6.21, three took 5.64, and four took 6.51 with the first available worker or 4.79 with the improved schedule.">
  </a>
</p>

We [reserved the last few jobs for faster workers](experiments/qwen/run_four_host_tail_aware.py). Slower machines still helped early. This approach, called *tail-aware scheduling*, cut the median to **4.79 seconds** and produced **36% more tokens per second** than the first four-computer run.

In each configuration, **48 out of 48 answers** matched the reference. We repeated three short prompts in four batches of 12. Each answer contained four tokens, or pieces of text. This measures how fast Qwen3 clears a queue. Answer quality and long conversations need separate tests.

<details>
<summary><strong>Compare the five runs</strong> · timings, output rates and source data</summary>

| Computers and scheduling | Median batch | Tokens per second | Speedup¹ |
| --- | ---: | ---: | ---: |
| [One · Penelope](experiments/evidence/four-host-tail-aware.json) | 8.42 s | 5.70 | 1.00x |
| [Two · add Chuck](experiments/evidence/penelope-chuck-burst.json) | 6.21 s | 7.71 | 1.33x |
| [Three · add Terry](experiments/evidence/three-host-burst.json) | 5.64 s | 8.52 | 1.50x |
| [Four · add Sparkle](experiments/evidence/four-host-burst.json) | 6.51 s | 7.37 | 1.31x |
| **[Four · tail-aware scheduling](experiments/evidence/four-host-tail-aware.json)** | **4.79 s** | **10.04** | **1.76x** |

¹ Each speedup compares total output per second with Penelope alone **in the same experiment**. The first row shows the baseline for the last row.

</details>

<details>
<summary><strong>See who did the work</strong> · requests per computer and hardware differences</summary>

| Run | Penelope | Chuck | Terry | Sparkle | Penelope alone |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two computers | 36 | 12 | | | 5.78 tokens per second |
| Three computers | 24 | 12 | 12 | | 5.69 tokens per second |
| Four, first available | 22 | 8 | 10 | 8 | 5.65 tokens per second |
| Four, tail-aware | 26 | 6 | 12 | 4 | 5.70 tokens per second |

- The two-computer run reached 98.4% of the combined individual rates, calculated as `7.7083 / (5.7840 + 2.0503)`. The original four-computer test measured Penelope alone at 8.50 seconds per batch.
- Sparkle's older Intel i7-2600 produced the same output tokens. Its internal numerical scores differed from the other machines. See the `score_digests_equal` field in the [recorded jobs](experiments/evidence/four-host-tail-aware.json).
- During the last four jobs, the scheduler stops assigning work to a computer whose estimated time per job exceeds 1.45 times the fastest estimate.

</details>

<details>
<summary><strong>Why give a worker the whole question?</strong> · speed and memory trade-offs</summary>

A full copy of a model can answer a question without sending intermediate calculations across the network for every token. HelixLLM targets models with **4 to 32 billion parameters**. The measurements here use **`qwen3:4b`**, at the small end of that range.

- **For a queue of questions**, [four copies on Penelope](experiments/evidence/penelope-burst.json) reached **14.23 tokens per second**, 2.52x the single-worker rate. All 192 answers across four layouts matched. This was the fastest local result.
- **When memory is tight**, [splitting one model into 12 stages on two computers](experiments/qwen/two-host-report.json) let Terry's worker peak at 175.2 mebibytes. All 12 tokens and their complete score vectors matched. Generating one token after another was 19.4% slower than on one worker.

The [architecture decisions](docs/ARCHITECTURE_DECISIONS.md) explain the trade-off. A future router could send a whole question to one or two specialists, such as a coding model and a math model, and divide one fee between them.

</details>

## Follow the receipt

### Could someone use the same permission twice?

[Midnight Preprod](contracts/m2-preprod-evidence.json) recorded one accepted job. All six ledger checks passed. The contract rejected [seven invalid attempts](contracts/m2-preprod-negative-checks.json), including a replay and a new challenge using the spent grant. Those checks ran against live test network state before broadcast.

### Would a changed report pass inspection?

Changing one byte was enough for the [Cardano Preprod report check](anchors/m1-preprod-evidence.json) to flag the file. In a separate test, [Midnight and Cardano recorded the same receipt fingerprint](anchors/paired-preprod-evidence.json). The comparison returned `MATCHED`.

> A signature identifies the signing key. A ledger entry timestamps a fingerprint. Machine count, timing and the accuracy of the computation still need independent checks.

### Who shared the fee?

[Sparkle's offline audit](experiments/evidence/sparkle-telemetry-audit.json) tracked 48 jobs at 100 units each. The audit allocated **4,320 units** to contributors. The remaining **480 units** went back to the requester.

<p align="center">
  <a href="docs/assets/ember-v1-test-budget.svg">
    <img src="docs/assets/ember-v1-test-budget.svg" width="700" alt="Offline accounting for 4,800 test units. Compute received 3,684 units, coordination 444 and auditing 192. The requester received a refund of 480 units.">
  </a>
</p>

A separate [Cardano Preprod transaction](anchors/batched-settlement-evidence.json) split **43.20 test ada** among the three workers, coordinator and auditor. The sixth output returned change.

<details>
<summary><strong>Inspect the records</strong> · transactions, contract and shared fingerprint</summary>

- **Cardano report (M1)** · Block `5,553,865`, metadata label `16777`. The [observer check](scripts/observer_check.py) uses Koios, the same provider used for submission. A second data provider would give a stronger independent check.
  - `5b87172c0533ea2ec6890a5b9be5262015931564338944bcfa943a32a6c36d4b`
- **Midnight grant (M2)** · Compact compiler `0.37.0`, language `0.29.0`, runtime `0.22.0`, Midnight.js `6.0.0`.
  - `4ca571a59896f6678ab2d85b6dd3c9f26ee669181f88b15a1e23b163b0e27ea6`
- **Paired receipt** · Cardano block `5,554,112` and Midnight block `3,926,627`. [The comparison](architecture/policy.py) checks the shared fingerprint.
  - `8f927d1c09dd37b25686645c1deaf9fb0bff116716e061c20009d7800f765739`
- **Cardano settlement** · Block `5,554,391`, transaction fee of 183,741 lovelace.
  - `f1bdf2dbaceb1e19b032432d6ef57539882a4570097eca97cc232c23bef0465b`

</details>

## Open questions

- **Will it scale?** One operator ran these trials. The next test is to try longer requests on independently operated machines over the public internet.
- **What happens if a machine drops out?** In the [three-machine vote](experiments/evidence/live-quorum-proof.json), two votes approved work. One vote alone fell short. The [twelve-node plan](docs/TWELVE_NODE_COMPUTE.md) extends the failure tests.
- **Can contributors cover their costs?** Compare [one user fee](docs/COMPUTE_FIRST.md) with the cost of electricity, bandwidth, failed runs and verification. Operating margins remain unknown.
- **Could a worker learn private details?** Test whether intermediate calculations expose sensitive inputs. [Future concepts](docs/BREAKTHROUGH_IDEAS.md) include local filtering, specialist models and compensation for domain expertise.

## Run the checks

Use Python 3.11 or newer from the repository root on Linux.

### Check the saved experiment offline

No wallet, model download or network connection is needed.

```bash
python3 -B experiments/qwen/verify.py
```

Look for `Verified internal consistency`. This checks the saved report without running the model again.

### Run the TestWired scorecard

The [scorecard script](scripts/full_testwired_showcase.py) needs the `cryptography` Python package and internet access to Koios.

```bash
python3 -B scripts/full_testwired_showcase.py
```

Look for `"paired_status": "MATCHED"` and `"all_checks_passed": true`. The script reads Cardano Preprod live, uses saved Midnight and three-computer results, and tests signatures, accounting and recovery locally. It sends no transactions.

<details>
<summary><strong>Run the test suites</strong> · saved experiments, accounting and contract simulator</summary>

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

## Reading guide

| Start here | Explore further |
| --- | --- |
| [**One Perfect Organ (POC MVP goal & theory)**](docs/ONE_PERFECT_ORGAN.md) | [**Brave New World II (founding thesis)**](docs/BRAVE_NEW_WORLD_II.md) · [Breakthrough ideas](docs/BREAKTHROUGH_IDEAS.md) |
| [Meet Ember](docs/EMBER_V_1.md) | [Model comparison](docs/COMPUTE.md) · [Hosting plan](docs/TERRY_COMPUTE_PLAN.md) |
| [Scientific report](docs/SCIENTIFIC_REPORT.md) | [Lab instructions](experiments/qwen/README.md) · [Compute first](docs/COMPUTE_FIRST.md) |
| [Architecture decisions (ADR-001..014)](docs/ARCHITECTURE_DECISIONS.md) | [TestWired plan](docs/TESTWIRED_PLAN.md) · [Indexer feasibility](docs/INDEXER_FEASIBILITY.md) |
| [Pre-Organ archive](docs/archive/pre-organ-era/README.md) | Older HelixCTW-era planning, 12-node proposal, RWA screen, gateway & memory docs |

---

**Contributing** · Keep model weights, personal conversations, credentials and signing keys out of Git. Review each model's license before redistribution or paid use.
