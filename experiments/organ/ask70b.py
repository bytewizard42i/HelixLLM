#!/usr/bin/env python3
"""Interactive CLI for your 3-physical-host Llama 3.3 70B Organ!

Usage:
  python3 -B experiments/organ/ask70b.py "The capital of Japan is" --tokens 12
"""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "qwen"))
import compare  # noqa: E402
import run_70b_organ as r70  # noqa: E402

PIPE_BIN = r70.ORGAN_70B / "llama70b_pipe_worker"
TERRY_PIPE_BIN = "/home/j5i/.cache/helixctw-compute/organ-70b/llama70b_pipe_worker"
CHUCK_PIPE_BIN = "/home/js/.cache/helixctw-compute/organ-70b/llama70b_pipe_worker"


def load_vocab_on_terry() -> list[str]:
    script = r'''
import json, struct
p = "/media/j5i/j5i-media/HelixCTW/ollama/models/blobs/sha256-4824460d29f2058aaf6e1118a63a7a197a09bed509f0e7d4e2efb1ee273b447d"
with open(p, "rb") as f:
    _, _, _, n_kv = struct.unpack("<4sIQQ", f.read(24))
    def rs(): (n,) = struct.unpack("<Q", f.read(8)); return f.read(n).decode("utf-8", errors="replace")
    def rv(t):
        if t in (0,1,7): return struct.unpack("<B", f.read(1))[0]
        if t in (2,3): return struct.unpack("<H", f.read(2))[0]
        if t in (4,5,6): return struct.unpack("<I", f.read(4))[0] if t!=6 else struct.unpack("<f", f.read(4))[0]
        if t in (10,11,12): return struct.unpack("<Q", f.read(8))[0] if t!=12 else struct.unpack("<d", f.read(8))[0]
        if t==8: return rs()
        if t==9:
            et, n = struct.unpack("<IQ", f.read(12))
            return [rv(et) for _ in range(n)]
    for _ in range(n_kv):
        k = rs(); (t,) = struct.unpack("<I", f.read(4)); v = rv(t)
        if k == "tokenizer.ggml.tokens":
            print(json.dumps(v))
            break
'''
    out = subprocess.check_output(
        ["ssh", "-i", str(r70.TERRY_KEY), "-o", "BatchMode=yes", r70.TERRY_TARGET, "python3 -"],
        input=script, text=True, timeout=45,
    )
    return json.loads(out)


def encode_greedy(prompt: str, vocab: list[str]) -> list[int]:
    """Simple greedy longest-match encoder over Llama 3.x vocab for interactive tests."""
    lookup = {tok: i for i, tok in enumerate(vocab)}
    text = prompt.replace(" ", "Ġ")
    tokens = [128000]  # <|begin_of_text|>
    i = 0
    while i < len(text):
        best_tok = None
        best_len = 0
        for length in range(min(24, len(text) - i), 0, -1):
            piece = text[i:i + length]
            if piece in lookup:
                best_tok = lookup[piece]
                best_len = length
                break
        if best_tok is None:
            raise ValueError(f"Cannot encode character at pos {i}: {text[i]!r}")
        tokens.append(best_tok)
        i += best_len
    return tokens


@contextmanager
def start_pipe(host: str, hdr: bytes):
    if host == "penelope":
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = str(r70.RUNTIME / "lib/ollama")
        env["OPENBLAS_NUM_THREADS"] = "1"
        cmd = [str(PIPE_BIN), str(r70.SHARDS_DIR / "shard-0.bin")]
    elif host == "chuck":
        env = None
        cmd = ["ssh", "-T", "-o", "BatchMode=yes", "chuck",
               f'LD_LIBRARY_PATH="{r70.CHUCK_LIB}" OPENBLAS_NUM_THREADS=1 "{CHUCK_PIPE_BIN}" "{r70.CHUCK_SHARD}"']
    else:
        env = None
        cmd = ["ssh", "-T", "-i", str(r70.TERRY_KEY), "-o", "BatchMode=yes", r70.TERRY_TARGET,
               f'LD_LIBRARY_PATH="{r70.TERRY_LIB}" OPENBLAS_NUM_THREADS=1 nice -n 15 "{TERRY_PIPE_BIN}" "{r70.TERRY_SHARD}"']
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, bufsize=0)
    try:
        compare.write_all(proc.stdin, hdr)
        compare.check(r70.read_exact_long(proc.stdout, 2, 120.0) == b"OK", f"{host} 70B pipe init failed.")
        yield proc
        proc.stdin.close()
        proc.wait(timeout=30)
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", help="Plain prompt text to complete on your 3-host 70B Organ")
    parser.add_argument("--tokens", type=int, default=12)
    args = parser.parse_args()

    print("Loading Llama 3.3 tokenizer from Terry...", flush=True)
    vocab = load_vocab_on_terry()
    prompt_tokens = encode_greedy(args.prompt, vocab)
    hdrs = [(r70.SHARDS_DIR / f"shard-{i}.bin.hdr").read_bytes() for i in range(3)]

    print(f"Booting 3-host 70B Organ (Penelope + Chuck + Terry)...", flush=True)
    with ExitStack() as stack:
        workers = [
            stack.enter_context(start_pipe("penelope", hdrs[0])),
            stack.enter_context(start_pipe("chuck", hdrs[1])),
            stack.enter_context(start_pipe("terry", hdrs[2])),
        ]
        print(f"\n> {args.prompt}", end="", flush=True)
        selected = []
        for pos in range(len(prompt_tokens) + args.tokens - 1):
            tok = prompt_tokens[pos] if pos < len(prompt_tokens) else selected[-1]
            emit = int(pos >= len(prompt_tokens) - 1)
            hidden = b""
            for idx, w in enumerate(workers):
                header = struct.pack("<IIII", 0, pos, emit, tok) if idx == 0 else struct.pack("<III", 0, pos, emit)
                compare.write_all(w.stdin, header + hidden)
                final = idx == 2 and emit
                frame = r70.read_exact_long(w.stdout, 4 + (r70.SCORES_BYTES if final else r70.HIDDEN_BYTES), 300.0)
                hidden = frame[4:]
            if emit:
                logits = np.frombuffer(hidden, dtype="<f4")
                top = int(np.argmax(logits))
                selected.append(top)
                print(vocab[top].replace("Ġ", " ").replace("Ċ", "\n"), end="", flush=True)
        print("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
