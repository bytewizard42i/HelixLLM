# Ember V_1

John selected **Ember V_1** for the first local assistant. HelixLLM (Helix Large Language Model) is the project, HelixCTW is the data orchestration layer, and Ollama runs local models. Ember can change models while keeping the same user-facing name. The existing test uses published Qwen3 weights. It does not constitute a new trained model or a released chat application.

## Which model and harness?

A harness supplies the instructions, tool permissions and execution loop around a language model. Keep the initial interface narrow. Answer short public questions, show the model version and execution location, and return a separate content-free usage receipt. Require explicit approval for actions. Keep signing keys and operational credentials out of the model process.

| Option | Proposed role | Reason |
| --- | --- | --- |
| [HelixCTW Compute](COMPUTE.md) | First local text interface | A small, inspectable loopback client with version checks, no automatic network routing and no tool execution |
| [Oh My Pi](https://github.com/can1357/oh-my-pi/blob/main/docs/providers.md) | Optional coding trial on Penelope | Supports local Ollama discovery. Test in an isolated project with harmless fixtures and limited permissions. |
| [T3 Code](https://t3.codes/docs/faq) | Optional interface to installed coding agents | Useful once more than one development agent needs a common interface |
| [Orca](https://orca.dev/docs) | Optional coordination of separate development tasks | Additional coordination does not solve partitioning or inference speed. |

Start small. `granite3.3:2b` passed an arithmetic check on Terry, but returned no structured calls on two fictional tool-selection attempts. No real tool was run. Keep tools disabled until the selection, argument checks, permission gates and failure handling pass a larger evaluation. Direct Ollama calls bypass the supervised command. No new external harness was installed in this experiment.

## Three distinct jobs

- **Assistant on Terry.** Use the [supervised local command](TERRY_COMPUTE_PLAN.md) with a small context and restore proof capacity immediately. Ten model files on disk do not imply ten simultaneous inference slots.
- **Model comparison.** Use [Qwen3 across twelve worker processes](TWELVE_NODE_COMPUTE.md). Freeze the exact input, model bytes, numerical libraries, output policy and comparison workload before changing the placement. Use independent observers for later claims.
- **Family coordination.** The separate [PixyPi Family Bridge](https://github.com/bytewizard42i/PixyPi/blob/b54105f397ac00ece8b494839c0a2715f62a5ea3/family_bridge/README.md) handles approved messages between Penny and Clara. It is independent of the inference pipeline. Do not give Ember access to family conversations, machine bindings, repository secrets or unattended command execution.

## V_1 acceptance targets

1. Reproduce the reference and record differences for each approved model version.
2. Report actual first-token latency, sustained generation rate, memory and error rate separately for each route. Let the operator see when capacity is unavailable.
3. Test one synthetic task on both Preprod networks following the [initial architecture](NODE_ARCHITECTURE.md). Label partial evidence clearly.
4. Fail closed on missing authority, capacity, proof priority, model version, network identity or agreement between receipts.
5. Keep user memory opt-in and partitioned by purpose. Test revocation and expiry before using private documents. Treat shared machine memory, the attention cache and durable personal memory as separate resources.
