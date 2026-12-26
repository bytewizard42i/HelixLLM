#!/usr/bin/env python3
"""
Live 3-host Qwen4-35B-A3B (qwen4exp) Organ runner:
  - Terry   : qwen4-ngram.bin   (13.113 GiB, pure lookup @ ~12 MiB RAM!)
  - Penelope: qwen4-shard-0.bin ( 7.101 GiB, token_embd + layers [0, 14) + PLE layer 1)
  - Chuck   : qwen4-shard-1.bin (13.376 GiB, layers [14, 40) + output head)

No single machine holds the full 33.590 GiB model.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
import hashlib
import json
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
import numpy as np

N_VOCAB = 248320
HC_DIM = 8192
PLE_DIM = 2048
SPLIT_LAYER = 14
N_TRUNK = 40
TERRY_KEY = Path.home() / ".ssh/terry_ed25519"
TERRY_HOST = "j5i@192.168.1.71"
PEN_DIR = Path.home() / ".cache/helixctw-compute/organ-qwen4"
CHUCK_DIR = "/home/js/.cache/helixctw-compute/organ-qwen4"
TERRY_DIR = "/media/j5i/j5i-media/HelixCTW/organ-qwen4"
EVIDENCE_PATH = Path("/home/js/HelixLLM/experiments/evidence/phase-qwen4-three-host-organ.json")


def check_terry_proof() -> dict:
    cmd = ["ssh", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", TERRY_HOST,
           "curl -sS --max-time 5 http://127.0.0.1:6300/ready"]
    return json.loads(subprocess.check_output(cmd, text=True).strip())


def read_exact(stream, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            raise EOFError(f"short read: got {len(buf)}/{n}")
        buf.extend(chunk)
    return bytes(buf)


def load_qwen4_vocab_from_terry() -> list[str]:
    code = r"""
import json, struct
from pathlib import Path
root = Path('/media/j5i/j5i-media/HelixCTW/ollama/models')
man = json.loads((root / 'manifests/registry.ollama.ai/library/qwen4/latest').read_text())
layer = [l for l in man['layers'] if l['mediaType'].endswith('.model')][0]
blob = root / 'blobs' / layer['digest'].replace(':', '-')
SIZES = {0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:1,10:8,11:8,12:8}
def rs(f): return f.read(struct.unpack('<Q', f.read(8))[0]).decode('utf-8','replace')
def skip(f,t):
    if t==8: f.seek(struct.unpack('<Q',f.read(8))[0],1)
    elif t==9:
        et,c = struct.unpack('<IQ',f.read(12))
        if et in SIZES: f.seek(SIZES[et]*c,1)
        else:
            for _ in range(c): skip(f,et)
    else: f.seek(SIZES[t],1)
with blob.open('rb') as f:
    _, _, _, n_kv = struct.unpack('<4sIQQ', f.read(24))
    for _ in range(n_kv):
        k = rs(f); t = struct.unpack('<I', f.read(4))[0]
        if k == 'tokenizer.ggml.tokens':
            et, c = struct.unpack('<IQ', f.read(12))
            print(json.dumps([rs(f) for _ in range(c)]))
            break
        skip(f, t)
"""
    raw = subprocess.check_output(
        ["ssh", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", TERRY_HOST, "python3", "-"],
        input=code, text=True,
    )
    return json.loads(raw)


def encode_greedy(text: str, vocab: list[str]) -> list[int]:
    lookup = {tok: i for i, tok in enumerate(vocab)}
    bpe = text.replace(" ", "Ġ").replace("\n", "Ċ")
    out, i = [], 0
    while i < len(bpe):
        hit = None
        for j in range(min(len(bpe), i + 24), i, -1):
            if bpe[i:j] in lookup:
                hit = (lookup[bpe[i:j]], j)
                break
        if hit is None:
            raise ValueError(f"cannot encode at {bpe[i:i+8]!r}")
        out.append(hit[0])
        i = hit[1]
    return out


@contextmanager
def start_proc(cmd: list[str]):
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    try:
        yield p
    finally:
        try:
            p.stdin.close()
        except Exception:
            pass
        try:
            p.terminate()
            p.wait(timeout=5)
        except Exception:
            p.kill()


def main() -> int:
    prompt = sys.argv[1] if len(sys.argv) > 1 else "The capital of France is"
    gen_steps = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    proof_before = check_terry_proof()
    vocab = load_qwen4_vocab_from_terry()
    prompt_toks = encode_greedy(prompt, vocab)
    print(f"PROMPT: {prompt!r} -> {len(prompt_toks)} tokens: {prompt_toks}", flush=True)

    t0 = time.perf_counter()
    with ExitStack() as stack:
        ngram = stack.enter_context(start_proc([
            "ssh", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", TERRY_HOST,
            f"{TERRY_DIR}/qwen4_ngram_worker {TERRY_DIR}/qwen4-ngram.bin",
        ]))
        s0 = stack.enter_context(start_proc([
            str(PEN_DIR / "qwen4_shard_worker"),
            str(PEN_DIR / "qwen4-shard-0.bin"),
            str(PEN_DIR / "qwen4-shard-0.bin.hdr"),
            "0", str(SPLIT_LAYER),
        ]))
        s1 = stack.enter_context(start_proc([
            "ssh", "-o", "BatchMode=yes", "chuck",
            f"{CHUCK_DIR}/qwen4_shard_worker {CHUCK_DIR}/qwen4-shard-1.bin {CHUCK_DIR}/qwen4-shard-1.bin.hdr {SPLIT_LAYER} {N_TRUNK}",
        ]))
        peaks = {"terry_ngram": 0, "penelope": 0, "chuck": 0}
        history_toks: list[int] = []
        generated: list[int] = []
        digests: list[str] = []
        step_times: list[float] = []

        print(f"\n> {prompt}", end="", flush=True)
        for pos in range(len(prompt_toks) + gen_steps - 1):
            ts = time.perf_counter()
            tok = prompt_toks[pos] if pos < len(prompt_toks) else generated[-1]
            emit = int(pos >= len(prompt_toks) - 1)
            prev1 = history_toks[-1] if len(history_toks) >= 1 else -1
            prev2 = history_toks[-2] if len(history_toks) >= 2 else -1
            history_toks.append(tok)

            ngram.stdin.write(struct.pack("<iii", tok, prev1, prev2))
            ngram.stdin.flush()
            ng_frame = read_exact(ngram.stdout, 4 + PLE_DIM * 4)
            peaks["terry_ngram"] = max(peaks["terry_ngram"], struct.unpack_from("<I", ng_frame)[0])
            ple_bytes = ng_frame[4:]

            s0.stdin.write(struct.pack("<III", pos, emit, tok) + ple_bytes)
            s0.stdin.flush()
            f0 = read_exact(s0.stdout, 4 + HC_DIM * 4)
            peaks["penelope"] = max(peaks["penelope"], struct.unpack_from("<I", f0)[0])

            s1.stdin.write(struct.pack("<II", pos, emit) + f0[4:])
            s1.stdin.flush()
            f1 = read_exact(s1.stdout, 4 + (N_VOCAB * 4 if emit else 0))
            peaks["chuck"] = max(peaks["chuck"], struct.unpack_from("<I", f1)[0])

            if emit:
                logits = np.frombuffer(f1[4:], dtype="<f4")
                if not np.isfinite(logits).all():
                    raise RuntimeError("Non-finite Qwen4 logits!")
                nxt = int(np.argmax(logits))
                generated.append(nxt)
                digests.append(hashlib.sha256(f1[4:]).hexdigest())
                step_times.append(round(time.perf_counter() - ts, 3))
                piece = vocab[nxt].replace("Ġ", " ").replace("Ċ", "\n")
                print(piece, end="", flush=True)
    print("\n", flush=True)
    proof_after = check_terry_proof()
    decoded = prompt + "".join(vocab[t] for t in generated).replace("Ġ", " ").replace("Ċ", "\n")
    ev = {
        "milestone": "QWEN4_THREE_HOST_ORGAN",
        "model": "qwen4:latest",
        "architecture": "qwen4exp",
        "total_shards_gib": 33.59,
        "prompt": prompt,
        "generated_tokens": generated,
        "decoded_text": decoded,
        "score_digests": digests,
        "gen_step_seconds": step_times,
        "total_seconds": round(time.perf_counter() - t0, 2),
        "peak_rss_mib": {k: round(v / 1024, 1) for k, v in peaks.items()},
        "terry_proof_before": proof_before,
        "terry_proof_after": proof_after,
    }
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2) + "\n")
    print("PEAK_RSS_MIB:", ev["peak_rss_mib"])
    print("GEN_STEP_S:", step_times)
    print("EVIDENCE:", EVIDENCE_PATH)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
