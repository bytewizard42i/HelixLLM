# A stackable Raspberry Pi Organ for local inference

**Ember V_1 hardware proposal, 30 December 2026.** The recorded TestWired runs below used Penelope, Chuck and Terry. Raspberry Pi performance and Hailo support for individual HelixLLM stages remain unverified.

**Start with one board.** Give one Raspberry Pi 5 the middle portion of `qwen3:4b` and keep the two outside stages on existing hosts. In a [HelixLLM Organ](ONE_PERFECT_ORGAN.md), several machines generate one answer together. Each holds only its assigned part of the model.

## What would stack?

Each removable module would have a Pi, local storage, cooling, power and a wired connection to a shared switch. An optional accelerator would belong to that module. The controller would assign work according to measured capacity. The stack would distribute work in software and would not appear as a single graphics card. Adding a board would require either redistributing the model or assigning more independent requests.

```text
Proposed first run, in model execution order

Penelope              Raspberry Pi 5           Terry
layers 0 to 11   ->   layers 12 to 23    ->    layers 24 to 35
input                 middle calculations      output scores

All three hosts connect to a wired Ethernet switch.
```

The arrows show the order of calculation. The controller can relay the data. At each handoff the next worker receives an **activation**, a list of intermediate numbers calculated by the previous worker. The model weights stay local. For a single request, each stage must wait for the preceding result. Extra boards can make a larger model fit while increasing the time to generate each token (a piece of text).

## What the existing runs tell us

The [three-host Qwen report](../experiments/evidence/phase1-three-host-true-sharded-organ.json) records matching tokens and full score digests across all three prompts. A digest is a fingerprint of the numbers the model assigns to possible next tokens. Chuck's middle shard, the file containing its assigned layers, is 709,214,208 bytes. It needs neither the input embedding nor the output layer, making it a useful first port.

The [Llama 3.3 70B report](../experiments/evidence/phase-70b-three-host-organ.json) records a larger split. Layer numbers start at zero and both endpoints below are included.

| Host | Layers | Count | Shard size in gibibytes |
| --- | --- | ---: | ---: |
| Penelope | 0 to 11 | 12 | 6.52 |
| Chuck | 12 to 55 | 44 | 20.63 |
| Terry | 56 to 79 | 24 | 12.45 |
| **Total** | **0 to 79** | **80** | **39.60** |

That run generated 16 tokens. The report confirms that the first three score digests matched the single-threaded reference. It records two 32,768-byte activation handoffs per token. The [runner](../experiments/organ/run_70b_organ.py) also relays messages and reads final scores. Measure actual network traffic separately. Chuck's shard alone exceeds the largest Pi 5's advertised system memory, so the same placement would need revision for an all-Pi stack.

## Three hardware options

| Option | Work to try | Evidence needed |
| --- | --- | --- |
| Raspberry Pi 5 alone | Run a range of layers on the Arm processor. | Build a native worker and reproduce the reference results. |
| Raspberry Pi 5 with Raspberry Pi AI HAT+ 2 | Run a supported small model locally. Route separate requests to independent modules. | For a shared model, demonstrate that the accelerator can load a specific layer range, accept an activation, preserve per-request state and return the next activation. |
| Custom FPGA (Field-Programmable Gate Array) module | Configure the chip's logic to accelerate one measured bottleneck, such as multiplying a matrix by a vector. | Include data transfer time and energy when comparing the result with the Pi alone. |

The [Raspberry Pi comparison](https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html) lists the original AI HAT+ for vision workloads. The AI HAT+ 2 adds the Hailo-10H and supports selected language models up to roughly six billion parameters. The [documented software](https://www.raspberrypi.com/documentation/computers/ai.html) uses `hailo-ollama` with supported models. A successful chat demonstrates whole-model inference. A [Hailo community reply from June 2026](https://community.hailo.ai/t/is-there-a-documented-flow-for-compiling-a-custom-fine-tuned-llm-to-the-hailo-10h-llm-pipeline/19497) describes limits on compiling custom language models. Recheck that capability before buying hardware for a split model.

## What eight modules would buy

This sizing example assumes eight [16-gigabyte Raspberry Pi 5 boards](https://www.raspberrypi.com/products/raspberry-pi-5/) and one [AI HAT+ 2](https://www.raspberrypi.com/products/ai-hat-plus-2/) per board. Figures use manufacturer ratings and the listed accelerator price on the proposal date.

| Resource | One module | Eight modules |
| --- | ---: | ---: |
| General-purpose cores | 4 | 32 |
| System memory | 16 gigabytes | 128 gigabytes |
| Dedicated accelerator memory | 8 gigabytes | 64 gigabytes |
| Peak four-bit integer operations per second | 40 trillion | 320 trillion |
| Accelerator cost alone | $200 | $1,600 |

The 192 gigabytes of installed memory sit in 16 separate pools. No worker can directly allocate that total. The sum of peak operations does not predict tokens per second. A complete budget also needs the computers, storage, switch, cabling, enclosure, power and cooling.

## How to decide whether to expand

1. **Reproduce the control.** Pin the model, prompts, decoding settings and software versions. Repeat the three-host Qwen test with Chuck. Keep new measurements separate from the archived reports. Use synthetic inputs on a trusted local network.
2. **Replace one worker.** The [worker](../experiments/organ/shard_worker.cpp) targets `x86-64` and the [launcher](../experiments/organ/split_and_run_organ.py) copies a Haswell-specific library. Build the worker and matching numerical libraries for 64-bit Arm. Change only the middle host and its runtime. Verify it opens only its assigned shard.
3. **Check correctness first.** Compare every output token and full score digest with the control. Record the first mismatch, even if the displayed text agrees. Disconnect the Pi mid-request and verify the job fails visibly. Restore it and repeat the comparison.
4. **Measure the trade-off.** Record time to first token, subsequent tokens per second, peak memory per worker, network bytes, temperature, sustained clock speed and energy per answer at the wall. Compare the same workload with one and three simultaneous users. Report per-user latency and total throughput separately.
5. **Expand only for a measured benefit.** If the Pi reproduces the control, compare installed cost and energy per correct answer against existing hosts. Add a second Pi to test a larger split. Evaluate one accelerator independently before budgeting for eight. Pursue custom hardware only after profiling shows which calculation limits the system.
