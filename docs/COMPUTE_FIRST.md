# Ember V_1 compute demonstration

**The people requesting inference will fund the people supplying it.** A participant may be a customer for one job and a provider for another. During development, participating operators supply the equipment and cover their own costs. The prototype makes no payments.

## Where the incentive comes from

In the intended service a customer accepts a price or spending limit for an answer. The resulting usage fee funds the contributors whose work the service accepts. Any compensation for verification or coordination must fit within the same disclosed fee. A user who supplies spare capacity could earn from other people's requests and use those earnings for their own future requests.

A single request split across twelve workers still produces **one** billable answer. Record each contributor's work separately. A replay, failed attempt or duplicated receipt cannot create another customer charge. Audit work and recovery costs need an explicit allocation rule before real settlement. Do not promise income for connecting an idle machine.

For example, if one request has a hypothetical budget of 100 units, all provider awards, service costs and unused budget together must reconcile to those 100 units. The example defines an accounting constraint only. No percentages, exchange rates, tokens, payout method or settlement chain are selected.

**First milestone.** Show that several computers can produce the same answer as a local reference, then measure how many correct answers they can return under load. Customer-funded compensation is the business model. Payment implementation comes later. The compute tests require no credits, wallets, transactions or deposits.

## Which claim has evidence?

| Question | Evidence | Remaining limit |
| --- | --- | --- |
| Can separate computers execute parts of the same model? | [Penelope and Terry](TWELVE_NODE_COMPUTE.md) matched the local reference at all twelve measured generation steps. | Two hosts, one operator. Serial decoding was 19.4% slower than the reference. |
| Can smaller workers take a portion of the working set? | Terry handled three of 36 layers at a measured peak of 175.2 mebibytes. | Both computers still held the complete model on disk. |
| Can several workers finish more independent requests per second? | The one-machine queue test below compares four layouts against the same frozen reference. | A local throughput result cannot establish network scaling. |
| Do payments or settlement work? | Deferred. | There is no payment claim in this milestone. |

## One machine, twelve queued requests

The [local benchmark](../experiments/qwen/burst.py) uses the same Qwen3 model and compiled worker as the earlier [two-host comparison](../experiments/qwen/two-host-report.json). All work in this new test ran on Penelope. The runner opened no network connections. Only the earlier trial used Terry.

| Layout | Correct answers | Median time for all 12 | 95th percentile request time | Output tokens per second | Largest worker peak (mebibytes) |
| --- | ---: | ---: | ---: | ---: | ---: |
| One complete model | 48 of 48 | 8.38 s | 8.35 s | 5.65 | 2,384 |
| Four complete replicas | 48 of 48 | 3.33 s | 3.69 s | 14.23 | 2,384 |
| Four sequential stages | 48 of 48 | 8.53 s | 8.53 s | 5.61 | 846 |
| Twelve sequential stages | 48 of 48 | 8.95 s | 8.89 s | 5.36 | 493 |

**All 192 answers matched.** Four full replicas delivered 2.52 times the single-worker aggregate throughput. Twelve stages reduced the largest individual worker peak from 2,384 to 493 mebibytes at a small throughput cost. For a queue of independent requests, try full replicas first. For tight per-worker memory limits, measure splitting separately.

Each layout handled four batches of twelve simultaneously available requests. Each batch repeats the same three small synthetic prompts four times in a seeded order. The layout order changes each round so every layout runs once in each position. Each route receives a warm-up before measurement. Full replicas serve independent requests concurrently. A split route runs one complete sequence at a time. These splits do not overlap different requests across stages.

Every answer must match the four selected tokens and four score-vector digests from the single-worker reference. A wrong answer, missing job, worker failure or duplicate job identifier fails the benchmark. A job counts once. Each job has five input tokens and four generated tokens. A token is a unit of text processed by the model.

- Batch time starts when the queue opens and ends at the last completion. Request latency includes queueing. The 95th percentile uses the nearest rank among the 48 completion times per layout.
- Throughput divides accepted output tokens by the sum of all four batch times. It includes prompt processing, handoffs and output fingerprinting. This differs from the single-request decoding speed measured in the earlier trial.
- Memory is the largest individual worker's resident high-water mark including warm-up. File-backed weight pages may be shared across processes. Do not add per-worker peaks or infer overall memory savings from them.
- The comparison uses the same physical host. The replica configuration can use more processor cores at once. It does not measure equal processor time, power, hardware cost, private inference, sustained production throughput or improved speed for a single prompt.

## Reproduce or check

From the project root, verify the [recorded batch data](../experiments/evidence/penelope-burst.json) without loading a model.

```bash
python3 -B experiments/qwen/burst.py --verify experiments/evidence/penelope-burst.json
python3 -B -m unittest discover -s experiments/qwen -v
```

To repeat the run, complete the [local build](../experiments/qwen/README.md#run-locally) first. Keep that Ubuntu shell in `experiments/qwen` with `runtime`, `lab` and the single-thread numerical library setting from that guide. Use a fresh report filename for every trial.

```bash
"$lab/venv/bin/python" -B burst.py --runtime "$runtime" --worker "$lab/worker" --report "$lab/burst.json"
python3 -B burst.py --verify "$lab/burst.json"
```

The supplied observations are unsigned. Verification checks internal consistency, request coverage, and output fingerprints against the earlier reference. It cannot certify the machine, operator or elapsed times.

## Next experiment

Run the same public workload on two physically separate full-model workers with measured headroom. Compare each alone with the pair, using the same total requests, concurrency and model. Record network traffic, queue time, memory, failures and accepted completions per host. Remove one worker mid-batch and require a visible failure or a reconciled replacement without double counting. Preserve Terry's proof capacity. The current clearance for a three-layer test does not establish capacity for a full model replica.

Keep private prompts local. The [dual-Preprod plan](TESTWIRED_PLAN.md) remains a separate milestone for independently verifiable evidence. Neither network belongs in the token-generation loop.
