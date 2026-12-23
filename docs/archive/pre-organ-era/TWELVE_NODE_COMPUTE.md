# One model across twelve computers

**Goal.** Demonstrate that roughly a dozen independently operated computers can share the computation and working memory of one language model, reproduce its local results, and measure how much useful work the network delivers. Publish independently checkable evidence on Cardano, Midnight or both. The experiment must also reveal where a local computer performs better.

**Ember V_1** is the name John chose for the first assistant. The private [HelixLLM](https://github.com/bytewizard42i/HelixLLM) (Helix Large Language Model) project houses its documentation and reproducible experiments. HelixCTW provides data orchestration. Qwen3 supplies the weights for this trial. The project can evaluate other models under the same protocol.

[Observed results](../experiments/qwen/two-host-report.json) | [Run or verify the experiment](../experiments/qwen/README.md) | [Local model catalog](COMPUTE.md) | [Terry operating plan](TERRY_COMPUTE_PLAN.md)

## First result, 20 December 2026

**DemoLand for decentralized coordination. Real offline computations on two physical hosts. On-chain evidence is PLANNED.** The operator controls both machines. The experiment uses public, synthetic inputs and has no payments. Twelve worker processes ran in the split tests. The second split included eleven processes on Penelope and one on Terry. No public network, identity registry or TestTown population service participated in these runs.

Each configuration used the same quantized `qwen3:4b` weights, the same small processor-based runner and the same greedy next-token rule. The 36 decoder layers divide into twelve contiguous groups of three. Penelope coordinates the sequence. After layer 17 it sends an intermediate vector to Terry. Terry performs layers 18 through 20 from its own verified copy and returns the vector for layer 21. These layer numbers start at zero.

| Configuration | Physical hosts | Workers | First token, median | Generation, median tokens/s | Whole request, tokens/s | Largest worker peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Local reference | 1 | 1 | 418 ms | 10.68 | 5.74 | 2,384 mebibytes |
| Local split | 1 | 12 | 451 ms | 9.96 | 5.28 | 493 mebibytes |
| Penelope and Terry | 2 | 12 | 530 ms | 8.61 | 4.44 | 493 mebibytes |

Terry's individual peak was **175.2 mebibytes**. Its assigned tensor range used 177,472,512 bytes. The largest split worker includes the output projection. Peaks are per-process resident high-water marks from Linux, excluding the coordinator and other processes. Peaks occur at different times and include mapped pages. They cannot be added to infer simultaneous memory use or total savings.

**Correctness.** Both splits matched all twelve reference tokens and all twelve complete next-token score vectors byte for byte. The runner compares a digest of each 151,936-element vector of 32-bit numbers. Each prompt begins with `The capital of`, then France, Germany or Italy, then ` is`. The four-token completions were ` Paris, and the`, ` Berlin, and the` and ` Rome, and the`. Penelope's original Ollama runtime independently returned those same three strings with raw completions, a four-token limit, temperature zero and repeat penalty one. That separate check compared text only.

**Performance.** The two-host case generated about 19.4% fewer tokens per second than the single-worker reference. Moving a stage off the local machine lowered the memory needed by any one worker. It added communication and synchronization to a sequential path. These observations do not isolate network cost. A useful follow-up is to compare independent requests on replicated workers with several requests moving through a partitioned model at once.

**Method and limits.** Each configuration ran one unmeasured warm-up and three measured requests in fixed order. Each request uses five input and four generated tokens. First-token time includes processing the prompt. Generation speed counts the three intervals after the first output. Whole-request throughput divides twelve generated tokens by total measured request time. Setup took about 3.32 seconds for the two-host configuration and is excluded from both rates. The earlier [accelerated Ollama benchmark](COMPUTE.md#local-test-evidence-2026-12-20) used different hardware paths and longer chat responses. Use the single-worker row above as the comparison baseline. These tiny samples establish neither a production speed nor universal model equivalence.

## What is shared

| Resource | Measured now | Still to demonstrate |
| --- | --- | --- |
| Compute | Different machines executed successive layers of the same token. | Twelve independently operated machines, authenticated scheduling, revocation and recovery. |
| Working memory | Each stage uses its own weights and attention history. A 10,240-byte hidden vector crosses each stage boundary per input step. | Verified per-machine budgets under load, longer contexts, partition-only storage and recovery after loss. |
| Throughput | Serial request timing, decoding rate and worker setup time. | Requests per second at matched concurrency, queueing time, tail latency, bandwidth and retained accuracy under failure. |
| Durable memory | Existing HelixCTW storage and retrieval are separate from this test. | Encrypted, authorized retrieval and expiry of long-lived records. Keep private conversations out of benchmarks. |

Each worker can map the full model file, and both hosts have a full disk copy. This is layer partitioning with separate working sets. It demonstrates neither a single shared address space nor the ability to hold a model larger than every participant's disk. Prove that stronger claim later with signed, independently loadable shard files and a worker that cannot access the other shards. Special-case the shared input and output embedding table when measuring storage.

## TestTown, Terry and test networks

1. **TestTown supplies roles and test cases.** The [TestTownDIDz project](https://github.com/bytewizard42i/TestTownDIDz) supplies a synthetic population, registries and adverse scenarios. Propose twelve device records linked to synthetic operators. Map slot 1 through 12 to layer groups 0 through 11. Record an operator, physical host, process and failure domain separately. Test missing authority, duplicate identities, expired permission and false capacity. Use DIDz for identity, AgenticDID for scoped permission and RWAz for an equipment claim where relevant. HelixCTW handles routing, data access and evidence. This mapping is planned. No private roster or real credentials are required.
2. **Terry hosts bounded experiments.** Start with one guest or one temporary worker at a time. The processor has four physical cores and eight threads. The observed 19.2 gibibytes of usable memory included 15.1 available at the inventory check. The existing proof service can use 14 gibibytes and six logical processors. Even twelve guests at 384 mebibytes each would reserve 4.5 gibibytes before overhead. Keep proof capacity first. Twelve colocated guests would also disappear together on a host outage.
3. **Add independent machines in stages.** Repeat on three, six and twelve distinct computers. Use separate operator credentials, fault domains and independent observers. Bring remote computers only when the local pool is insufficient. Add authenticated transport, expiring leases, admission checks, a replacement coordinator and duplicate-work checks before accepting untrusted participants. No public Ollama ports. Intermediate values and token numbers can leak inputs.
4. **Use test networks for evidence.** Run the workers on real computers. Use [Cardano Pre-production](https://docs.cardano.org/cardano-testnets/environments) first for a minimal record. Add Midnight where privacy or authorization checks justify a contract. TestWired requires verified test infrastructure and receipts. RealDeal requires separate production evidence.

## Disposable guest result

A separate offline guest on Terry used hardware virtualization, one virtual processor, 384 mebibytes of guest memory, no network, no writable disk and a temporary boot archive. It ran Linux `6.8.0-155-generic` with a tiny BusyBox initializer, printed both markers and powered down normally. One boot through exit took **0.483 seconds**. The transient group peaked at 190,468,096 bytes. This measures a minimal guest, with no model load, package extraction, admission wait or desktop.

The [guest launcher](../experiments/qwen/guest.py) uses a 40-second guest deadline inside a 60-second transient service. Both the guest test and the separate inference worker had a one-processor cap, a 768-mebibyte memory ceiling and zero swap allowance. Both exited. Their units became inactive and were unloaded. The temporary files were removed. No virtualization package or background service was installed. The proof server answered its readiness check with zero restarts after both trials. No concurrent heavy proof was tested.

A [paused guest retains memory](https://www.libvirt.org/manpages/virsh.html). Use a cold start and full power-off for this lab. Keep only reviewed images and sanitized results if reuse is needed. On timeout terminate the experiment, flag it incomplete, check the process and unit are gone, and confirm proof health. Prohibit unattended runs until the scheduler can reserve proof capacity and block competing requests. A live load sample cannot promise future availability.

## What a ledger can establish

Run `python3 -B experiments/qwen/verify.py` from the repository root. The recorded file's SHA-256 (Secure Hash Algorithm, 256-bit) digest is

```text
d0b76a71538ebe2fa5db0920cccfeb936b1da5ef1bd34cdbe38995d47a01a7e7
```

- **Cardano first.** Freeze exact report bytes, publish the digest and schema version under a reviewed [transaction metadata label](https://developers.cardano.org/docs/transaction-metadata/), then independently read the confirmed transaction, network, block and digest. Keep the report available separately. Verify the publisher's signing authority. A matching digest shows that the publisher committed to those bytes by inclusion time. It cannot certify truthful measurements.
- **Midnight second.** Design a private witness for authorized operator membership and a unique job receipt. Verify the defined constraints, disclose the minimal approved result and reject replay. See [private data](https://docs.midnight.network/concepts/how-midnight-works/keeping-data-private), [witnesses](https://docs.midnight.network/guides/private-state-witnesses) and the [current compatibility matrix](https://docs.midnight.network/relnotes/support-matrix). Do not infer machine independence, timing or correct numerical execution from an authorization proof.
- **Independent evidence.** Bind a fresh challenge, model fingerprint, input fixture, decoding policy, assigned layers, preceding receipt, result commitment and expiry to each signed response. Have independent observers time the request, cross-check sampled outputs and replay selected stages. Keep sensitive prompts, activations, identifiers, addresses and secrets off both ledgers. A physical-machine claim still requires independent enrollment or hardware evidence. A signed claim alone does not establish it.

The included report is unsigned and off-chain. Its digest supports a future anchor. No transaction was submitted, and no proof of arbitrary model execution was generated.

## Next acceptance tests

- Pre-register the model, reference outputs, workload, precision policy and success thresholds before collecting results. For matching kernels require identical score digests. Report any differences for other hardware with maximum error, top-token agreement and the original exact comparison.
- Run at least 100 measured requests per configuration after warm-up across short and long inputs, with concurrency 1, 4 and 12. Repeat with randomized ordering. Report median and 95th-percentile latency, cold start, sustained useful tokens and completed requests per second, peak memory, network bytes, power when available, errors and failed jobs. Count only correct outputs.
- Compare one worker, full replicas, layer splitting and concurrent pipelining with matched total resources. Declare a throughput improvement only where the measurements support it. Keep per-worker memory relief distinct from aggregate savings.
- Disconnect a stage, withdraw an operator grant, duplicate a receipt, corrupt a shard and lose the coordinator. Require a visible failure or verified recovery with no silent fallback, prompt replay or duplicate settlement. Publish both failures and successes.
