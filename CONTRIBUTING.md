# Contributing to HelixLLM

Welcome! This is a private collaborative repository. To protect `main` and keep all evidence, models, and credentials clean:

## Workflow (required)

1. **Fork** `bytewizard42i/HelixLLM` to your own GitHub account (collaborators have `read` access on the main repo).
2. **Create your own branch** inside your fork for your work (`git checkout -b yourname/topic`).
3. **Push freely to your own fork/branch.**
4. **Open a Pull Request** into `bytewizard42i/HelixLLM:main`. Only `@bytewizard42i` merges into `main`.

## Rules before opening a PR or sharing data

- **Ask before adding new data:** Do not upload datasets, large binary files, or new benchmark captures into the main repo without checking with John (`@bytewizard42i`) first.
- **Never commit secrets or weights:** No `.env` files (other than `*.example`), API keys, wallet seeds, private keys, personal conversations, or model weight files (`*.gguf`, `*.bin`, `*.safetensors`, `*.onnx`).
- **Keep evidence honest:** Label experiments accurately (`TestWired`, `local_simulation: true/false`, hardware used) and never overwrite existing archived evidence files.
- **Run the checks before submitting a PR:**
  ```bash
  python3 -B -m unittest discover -s experiments/qwen -v
  python3 -B -m unittest discover -s architecture -v
  python3 -B -m unittest discover -s anchors -v
  ```
