# HelixCTW Compute

**Update, 20 December 2026.** The [Ember V_1 experiment](TWELVE_NODE_COMPUTE.md) tests model partitioning in a separate, supervised runner. This older guide describes the standalone Ollama client. Its loopback-only constraints still apply.

See the [Terry hosting plan](TERRY_COMPUTE_PLAN.md) for the proposed model library and proof-service safeguards. The local results and cache commands below apply to Penelope.

This pilot answers two questions independently. Which of 100 synthetic offers meets a budget? Can one trusted computer answer a question using an approved local model and return a content-free usage receipt?

**Boundary**. DemoLand simulates selection and prices. Local inference sends text to one loopback Ollama process. Neither path spends funds, uploads data, runs database tools, records conversational memory, or proves the identity of a remote machine. The marketplace and both blockchain integrations remain planned.

## Try it in Ubuntu

Use two Ubuntu terminals for a live test. Keep the first terminal open while using the second. The simulation only needs the second. Use Node.js 20 with the locked dependencies installed in `hackathon/app`. For a fresh checkout, run `npm ci` there first.

**Terminal one** runs the model server. For the isolated user cache prepared on the development computer, run

```bash
cd "$HOME/.cache/helixctw-compute/ollama-v0.40.25"
HOME="$PWD" OLLAMA_HOST=127.0.0.1:11439 OLLAMA_NO_CLOUD=1 OLLAMA_MODELS="$PWD/models" OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 ./bin/ollama serve
```

For a separate [standard installation](https://docs.ollama.com/linux), start an unused local port with `OLLAMA_HOST=127.0.0.1:11439 OLLAMA_NO_CLOUD=1 ollama serve` instead. A fresh model store requires `OLLAMA_HOST=127.0.0.1:11439 ollama pull qwen3:4b` in the second terminal. Model downloads contact the registry. The client never downloads anything on its own.

**Terminal two** uses the local-only server at `http://127.0.0.1:11439`.

```bash
cd /home/js/DIDzMonolith/HelixCTW/hackathon/app
export HELIX_OLLAMA_PORTS=11439
npm run --silent compute -- models
npm run --silent compute -- demo
npm run --silent compute -- status
printf '%s\n' 'What is 21 plus 21? Answer with just the number.' | npm run --silent compute -- ask qwen3:4b
npm run --silent compute -- benchmark qwen3:4b
```

Use synthetic material only. A prompt typed as a shell command can remain in shell history. The program reads standard input and prints the answer separately from a metadata-only receipt. Stop the server with Ctrl+C in terminal one. Closing a session does not remove the downloaded model.

## Ten local candidates

Sizes are approximate downloads in gigabytes. Working memory also depends on the conversation length, runtime and concurrent requests. Follow each model link to review the license before redistribution or paid service. The last column suggests a trial.

| Exact model tag | Download | Trial |
| --- | ---: | --- |
| [`qwen3:4b`](https://ollama.com/library/qwen3:4b) | 2.5 | General questions and reasoning |
| [`llama3.2:3b`](https://ollama.com/library/llama3.2:3b) | 2.0 | Short summaries |
| [`gemma3:4b`](https://ollama.com/library/gemma3:4b) | 3.4 | Document descriptions (text only here) |
| [`phi4-mini:3.8b`](https://ollama.com/library/phi4-mini:3.8b) | 2.5 | Math and multilingual instructions |
| [`qwen2.5-coder:7b`](https://ollama.com/library/qwen2.5-coder:7b) | 4.7 | Programming and code review |
| [`deepseek-r1:7b`](https://ollama.com/library/deepseek-r1:7b) | 4.7 | Multi-step reasoning |
| [`mistral:7b`](https://ollama.com/library/mistral:7b) | 4.4 | General writing |
| [`granite3.3:2b`](https://ollama.com/library/granite3.3:2b) | 1.5 | Structured extraction |
| [`smollm2:1.7b`](https://ollama.com/library/smollm2:1.7b) | 1.8 | Small, quick classification tasks |
| [`nemotron-mini:4b`](https://ollama.com/library/nemotron-mini:4b) | 2.7 | Questions over supplied context |

The [model catalog](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/compute/catalog.ts) pins ten manifest digests from `https://registry.ollama.ai/v2/library/{name}/manifests/{tag}` on 2026-12-20. If a tag changes, review the release before changing its pin. All ten entries were checked against the library and manifests. Only Qwen3 was executed.

## Local test evidence, 2026-12-20

Ollama 0.40.25 in Ubuntu, GeForce RTX 4060 Laptop graphics with 8 gigabytes, one loaded model and one active request. Ollama reported the entire model on the graphics card, 3.2 gigabytes loaded and a 4,096-token context. A token is a unit of model input or generation.

| Same short synthetic request | Input tokens | Generated tokens | Generation tokens per second | Chat call, seconds | Finish |
| --- | ---: | ---: | ---: | ---: | --- |
| First | 25 | 386 | 74.2 | 10.116 | stop |
| Second | 25 | 704 | 73.9 | 9.615 | stop |
| Third | 25 | 704 | 73.1 | 9.768 | stop |

The median generation rate was 73.9 tokens per second. This includes hidden reasoning tokens, so it overstates visible answer throughput. Chat timing includes model loading when needed and excludes discovery. Initial cold loading in an earlier run took much longer. Three repeated inputs cannot establish concurrent capacity, network latency, quality or operating costs. A separate final-answer assertion verified exactly `42`.

The pinned Qwen tag currently resolves to the [thinking build](https://ollama.com/library/qwen3:4b-thinking-2507-q4_K_M). An initial run with thinking disabled exposed reasoning in the content and two replies hit 512 tokens. The client now requests [separate thinking output](https://docs.ollama.com/capabilities/thinking), discards it, rejects inline thinking markers and limits generation to 1,024 tokens. Check `completion` for truncation.

## Failure behavior and trust

- Without the optional port list, the client checks port 11434. Set up to eight distinct comma-separated loopback ports. Discovery checks them concurrently and uses the first eligible one in configured order. The simulated market never selects live targets.
- An unavailable server, missing `/api/status` cloud-disable flag, [model digest](https://docs.ollama.com/api/tags) mismatch or remote model marker prevents selection. Enable [local-only mode](https://docs.ollama.com/faq) and restart the server. The status route is version-sensitive. Redirects are rejected. No prompt is replayed after dispatch.
- Keep the [unauthenticated local service](https://docs.ollama.com/api/authentication) on loopback. A local service can misreport any field. Digest matching protects against accidental drift. It cannot attest which bytes ran or establish a bill. Receipts are unsigned and carry no prompt, answer or prompt hash. Usage and timings still reveal metadata.
- This text-only [adapter](https://github.com/bytewizard42i/HelixCTW/blob/09a3de6dd8abdfbcf3a16cf93a48f85fb6a7206b/hackathon/app/src/compute/ollama.ts) fits the existing `AgentModelInvoker` hook. The standalone command does not change the existing mock and Bedrock runtime choices. It ignores tool definitions and rejects tool calls. There is no user-facing network listener.
- [Ollama chat fields](https://docs.ollama.com/api/chat) supply the counts and duration. A missing generation duration produces a null rate. Invalid counts reject the result. The response size limit is 512 kibibytes and the chat timeout is 120 seconds.
- Run `npm test` and `npm run typecheck` from the app directory. The automated tests use an injected transport and require no installed models.
