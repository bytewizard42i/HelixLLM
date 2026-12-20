# HelixCTW Compute on Terry

## Installation and experiment update, 20 December 2026

The installed Crucial X9 has **two terabytes** of nominal storage. All ten manifests matched the catalog on the mounted drive. Their distinct files occupied 30,160,985,371 bytes. About 1.97 terabytes remained free on that drive and 1.74 terabytes internally at the capacity check. The earlier one-terabyte estimate below is retained as the original proposal.

Ollama 0.40.25 is enabled at startup with a volume check, loopback binding, cloud features disabled, a single loaded model and a single active request. It unloads after use. The supervised command allows only `granite3.3:2b` for ordinary questions. Its resource controls include a 2.5-gibibyte memory ceiling and no swap. Restarting the new service retained the ten-model catalog. No full-machine reboot was performed. The supervised arithmetic test returned 42 and unloaded the model. Two fictional tool-selection trials produced no structured call. Keep action tools disabled. Other downloads do not imply individual runtime clearance.

In a Terry login shell, use synthetic questions only.

```bash
helix-compute status
printf '%s\n' 'Compute 21 plus 21. Reply with the answer as digits only.' | helix-compute ask
```

The [separate two-host trial](TWELVE_NODE_COMPUTE.md) used one short-lived Qwen3 stage with its own limits. It also describes a separate guest lifecycle check. Neither enables unattended remote inference. The original plan's proof-priority and resilience criteria remain open.

## Original proposal

**Decision record, 20 December 2026.** John plans to add a one-terabyte SSD (solid-state drive) to Terry. Installation and usable capacity await confirmation. No hardware, server, model or routing change on Terry is recorded by this plan.

**Recommendation.** Make Terry the always-on coordinator and local model library. Keep Penelope as an accelerated worker. Let Terry answer small requests only after a capacity test demonstrates that the existing Midnight proof service remains healthy. Until then, an unavailable worker means a queued or declined job.

[Local pilot and model catalog](COMPUTE.md) | [Storage and settlement design](COMPUTE_AND_ASSET_GAPS.md) | [Repository map](REPOSITORY_MAP.md) | [Asset protocol review](RWA_PROTOCOL_SCREEN.md)

## What we know

| Machine | Evidence | Proposed role |
| --- | --- | --- |
| Terry | John reports continuous availability. The [Proof or Bluff deployment record](https://github.com/bytewizard42i/ProofOrBluff/blob/a9a54f410039c613719dde49d5783517e0781f37/DEPLOYMENT.md#L273-L304) describes native Ubuntu, an Intel i5-1135G7 with four cores and eight threads, and 19 gibibytes of usable system memory. Graphics acceleration and current free resources need a live check. | Keep the service directory, approved model versions and work queue available. Protect the proof service first. |
| Penelope | Under Ubuntu, Qwen3 4B ran on a GeForce RTX 4060 Laptop graphics card with 8 gigabytes of graphics memory. Ollama reported 3.2 gigabytes loaded and full graphics offload. | Keep a verified local copy of each model it serves. Handle larger or latency-sensitive jobs when available. |
| Chuck | No HelixCTW benchmark or eligibility check yet. | Candidate for a later worker trial. |

The [three Penelope trials](COMPUTE.md#local-test-evidence-2026-12-20) had a median generation rate of **73.9 tokens per second**, including internal reasoning. A separate check returned exactly `42`. The portable runtime and Qwen model remain in Penelope's Ubuntu cache. The test server was stopped. These results say nothing about Terry's speed or the response time of a distributed service.

An always-on machine can still fail. A single Terry coordinator would be a single point of failure. Keep a recoverable catalog and an independent backup of durable job state. Rehearse loss of the host before promising availability.

## How much storage does the library need?

The [ten catalog entries](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/compute/catalog.ts) identify specific model versions. The [model guide](COMPUTE.md#ten-local-candidates) links to the publishers' listings and suggested trials. These approximate downloads use decimal gigabytes.

| Model tag | Gigabytes | Model tag | Gigabytes |
| --- | ---: | --- | ---: |
| `qwen3:4b` | 2.5 | `deepseek-r1:7b` | 4.7 |
| `llama3.2:3b` | 2.0 | `mistral:7b` | 4.4 |
| `gemma3:4b` | 3.4 | `granite3.3:2b` | 1.5 |
| `phi4-mini:3.8b` | 2.5 | `smollm2:1.7b` | 1.8 |
| `qwen2.5-coder:7b` | 4.7 | `nemotron-mini:4b` | 2.7 |

The packages total **30.2 gigabytes**, about **3.02%** of a nominal 1,000-gigabyte drive. Allow extra space for the runtime, filesystem, temporary downloads, rollback versions and logs. A drive can hold all ten models while only one is loaded. No ten-model installation or simultaneous run has been tested. Only Qwen3 4B has run through this pilot, on Penelope.

Use the new volume for a replaceable model cache first. Confirm the mount and available space, give the service account access to its own directory and make startup fail if the volume is missing. Otherwise an absent mount can silently fill the operating system drive. Keep proof parameters, private documents, recovery keys and long-lived agent memory separate from model files. A model download cannot restore a user's history.

## Protect Midnight proof generation

The [recorded container settings](https://github.com/bytewizard42i/ProofOrBluff/blob/a9a54f410039c613719dde49d5783517e0781f37/ops/compose.terry.yaml#L18-L20) allow six logical processors, 14 gibibytes of memory and a combined memory and swap ceiling of 16 gibibytes. A previous proof failed at a 12-gibibyte cap. A later successful run reached **13.69 gibibytes** in sampled container memory.

That leaves **19 minus 13.69 = 5.31 gibibytes** before Ubuntu, other processes and safety margin. This subtraction is only a planning estimate. It cannot establish how much memory is currently free. The next proof could peak higher. Storage space and swap cannot guarantee timely inference or proving.

1. Begin with coordination only. Keep the existing proof service limits and configuration intact.
2. Measure the idle baseline and a representative proof alone. Record available system memory, swap activity, duration, service health and restarts. Avoid recording request contents.
3. With no proof pending, test one small model such as `granite3.3:2b`. Measure loading, generation, peak memory and unloading. Confirm memory returns to the measured baseline before allowing another job.
4. Before unattended use, implement a gate that blocks new local inference when proving is pending, active or of unknown status. Drain or cancel inference, unload the model and verify headroom. If the gate cannot coordinate both services reliably, keep Terry in coordinator-only mode.
5. If tests show sustained contention, first route more work to Penelope. Consider 32 gigabytes of system memory, or 64 for measured concurrency needs, only after verifying the exact machine's supported memory, slots and upgrade options. Rebenchmark after any upgrade.

## How a request should travel

```text
Client -> Terry checks permission, model version, deadline and capacity
       -> One eligible worker receives the authorized request
       -> Worker calls its own loopback Ollama service
       -> Client gets the answer and a separate usage receipt
```

The [current client](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/compute/ollama.ts) checks loopback ports on **one computer**. It cannot reach Penelope from Terry or route jobs across the network today. The [100-provider demonstration](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/compute/market.ts) uses simulated prices and queues.

For a future two-machine TestWired experiment, Penelope should initiate an authenticated, encrypted worker connection. Use short-lived grants, heartbeats, model digest checks, a job identifier and an expiring reservation. Keep Ollama bound to the worker's own machine. Its [local interface requires no authentication](https://docs.ollama.com/api/authentication). Never expose it directly to the internet.

| Condition | Proposed behavior |
| --- | --- |
| Penelope online and authorized | Send one synthetic job to its warm, approved model. Keep weights on that worker between requests. |
| Penelope offline | Run locally only when Terry passes the proof and capacity checks. Otherwise queue until the deadline or report unavailability. |
| Consent missing, version mismatch or cloud mode enabled | Reject before sending any prompt. Do not substitute a different model or provider. |
| Worker disappears after dispatch | Record the outcome as unknown and reconcile the job identifier before retrying. Avoid duplicate disclosure or billing. |
| Terry restarts | Verify the mount, recover pending jobs, expire stale leases and reconcile in-flight work before admitting new jobs. |

### Proposed Ollama settings for a supervised Terry trial

These [Ollama configuration options](https://docs.ollama.com/faq) are planning values. No service configuration has been applied.

| Setting | Initial value | Reason |
| --- | --- | --- |
| `OLLAMA_MODELS` | Verified model directory on the new volume | Select only after confirming the actual mount and permissions. |
| `OLLAMA_HOST` | `127.0.0.1:11434` if free | Use the default loopback address. The Penelope experiment used port 11439. |
| `OLLAMA_NO_CLOUD` | `1` | Require local-only inference and verify server status before use. |
| `OLLAMA_MAX_LOADED_MODELS` | `1` | Limit resident models. |
| `OLLAMA_NUM_PARALLEL` | `1` | Limit simultaneous requests to the loaded model. |
| `OLLAMA_KEEP_ALIVE` | `0` | Request immediate unloading after each job during initial testing. Verify actual release. |

These settings do not enforce proof priority on their own. A client can override the keep-alive setting. The gate and capacity measurements remain necessary.

## Acceptance checklist after John's confirmation

- [ ] Verify the installed drive identity, usable space, filesystem, persistent mount and boot behavior. Preserve existing data. Record the actual path before configuring a model store.
- [ ] Check Terry's current processor, memory, graphics support, running workloads and proof baseline. Treat the historical figures above as reference points.
- [ ] Test one approved small model with synthetic text. Verify the exact digest, cloud disablement, unloading and a clean proof run afterward.
- [ ] Test each additional model individually. Record pass, fail or deferred, generation rate, response latency, peak memory and effect on proof health. Keep unrunnable models available for eligible workers only.
- [ ] Exercise Penelope disconnect, timeout, revocation, restart and a missing drive. Confirm there is no unexpected cloud call, prompt replay, duplicate charge or proof-service restart.
- [ ] Before any private or paid job, demonstrate access revocation, operator isolation, signed metering, dispute resolution and independent settlement evidence. Follow the [broader acceptance plan](COMPUTE_AND_ASSET_GAPS.md#suggested-delivery-order).

Stop local inference on memory pressure, sustained swapping, a proof failure, a missed service target or an unexpected restart. Leave proving available, retain only sanitized diagnostics and revert to coordinator-only routing until the cause is understood.
