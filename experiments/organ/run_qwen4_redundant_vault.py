#!/usr/bin/env python3
"""
4-Host Qwen4-35B-A3B Redundant N-gram Vault Experiments:
  A. Sparkle (Intel i7-2600 Sandy Bridge, NO AVX2) serves qwen4-ngram.bin (13.113 GiB)
     with Penelope ([0,14)) + Chuck ([14,40)) — verifies byte-for-byte exact match vs Terry!
  B. Live zero-downtime failover: start generation using Terry's n-gram vault, SIGKILL
     Terry's qwen4_ngram_worker mid-sentence, fail over transparently to Sparkle's vault
     without restarting Penelope or Chuck or losing a single token!
"""

from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import struct
import subprocess
import sys
import time
from pathlib import Path
import numpy as np

sys.path.insert(0, "/home/js/HelixLLM/experiments/organ")
import run_qwen4_organ as rq

SPARKLE_DIR = "/home/js/.cache/helixctw-compute/organ-qwen4"
EVIDENCE_PATH = Path("/home/js/HelixLLM/experiments/evidence/phase-qwen4-four-host-redundant-vault.json")


def start_ngram(stack: ExitStack, host: str):
    if host == "terry":
        cmd = ["ssh", "-i", str(rq.TERRY_KEY), "-o", "BatchMode=yes", rq.TERRY_HOST,
               f"{rq.TERRY_DIR}/qwen4_ngram_worker {rq.TERRY_DIR}/qwen4-ngram.bin"]
    elif host == "sparkle":
        cmd = ["ssh", "-o", "BatchMode=yes", "sparkle",
               f"{SPARKLE_DIR}/qwen4_ngram_worker {SPARKLE_DIR}/qwen4-ngram.bin"]
    else:
        raise ValueError(host)
    return stack.enter_context(rq.start_proc(cmd))


def start_thinkers(stack: ExitStack):
    s0 = stack.enter_context(rq.start_proc([
        str(rq.PEN_DIR / "qwen4_shard_worker"),
        str(rq.PEN_DIR / "qwen4-shard-0.bin"),
        str(rq.PEN_DIR / "qwen4-shard-0.bin.hdr"),
        "0", str(rq.SPLIT_LAYER),
    ]))
    s1 = stack.enter_context(rq.start_proc([
        "ssh", "-o", "BatchMode=yes", "chuck",
        f"{rq.CHUCK_DIR}/qwen4_shard_worker {rq.CHUCK_DIR}/qwen4-shard-1.bin {rq.CHUCK_DIR}/qwen4-shard-1.bin.hdr {rq.SPLIT_LAYER} {rq.N_TRUNK}",
    ]))
    return s0, s1


def main() -> int:
    vocab = rq.load_qwen4_vocab_from_terry()
    prompt = "The capital of France is"
    toks = rq.encode_greedy(prompt, vocab)
    gen_steps = 8
    ref = json.loads(rq.EVIDENCE_PATH.read_text())

    # Experiment A: Sparkle as sole n-gram vault (Sandy Bridge, no AVX2!)
    t0 = time.perf_counter()
    with ExitStack() as st:
        ng = start_ngram(st, "sparkle")
        s0, s1 = start_thinkers(st)
        peaks_a = {"sparkle_ngram": 0, "penelope": 0, "chuck": 0}
        hist, gen_a, dig_a, steps_a = [], [], [], []
        for pos in range(len(toks) + gen_steps - 1):
            ts = time.perf_counter()
            tok = toks[pos] if pos < len(toks) else gen_a[-1]
            emit = int(pos >= len(toks) - 1)
            p1 = hist[-1] if len(hist) >= 1 else -1
            p2 = hist[-2] if len(hist) >= 2 else -1
            hist.append(tok)
            ng.stdin.write(struct.pack("<iii", tok, p1, p2)); ng.stdin.flush()
            ngf = rq.read_exact(ng.stdout, 4 + rq.PLE_DIM * 4)
            peaks_a["sparkle_ngram"] = max(peaks_a["sparkle_ngram"], struct.unpack_from("<I", ngf)[0])
            s0.stdin.write(struct.pack("<III", pos, emit, tok) + ngf[4:]); s0.stdin.flush()
            f0 = rq.read_exact(s0.stdout, 4 + rq.HC_DIM * 4)
            peaks_a["penelope"] = max(peaks_a["penelope"], struct.unpack_from("<I", f0)[0])
            s1.stdin.write(struct.pack("<II", pos, emit) + f0[4:]); s1.stdin.flush()
            f1 = rq.read_exact(s1.stdout, 4 + (rq.N_VOCAB * 4 if emit else 0))
            peaks_a["chuck"] = max(peaks_a["chuck"], struct.unpack_from("<I", f1)[0])
            if emit:
                gen_a.append(int(np.argmax(np.frombuffer(f1[4:], dtype="<f4"))))
                dig_a.append(hashlib.sha256(f1[4:]).hexdigest())
                steps_a.append(round(time.perf_counter() - ts, 3))
    text_a = prompt + "".join(vocab[t] for t in gen_a).replace("Ġ", " ").replace("Ċ", "\n")
    match_a = (gen_a == ref["generated_tokens"][:gen_steps]) and (dig_a == ref["score_digests"][:gen_steps])
    print(f"EXP_A_SPARKLE_VAULT: {text_a!r} | EXACT_VS_TERRY={match_a} | PEAK_RSS_MIB={ {k: round(v/1024,1) for k,v in peaks_a.items()} }", flush=True)
    assert match_a, "Sparkle vault did not match Terry byte-for-byte!"

    # Experiment B: Live zero-downtime vault failover (Terry -> SIGKILL -> Sparkle)
    failover_at = len(toks) + 1  # mid-generation!
    failover_event = None
    with ExitStack() as st:
        ng_active = start_ngram(st, "terry")
        ng_backup = start_ngram(st, "sparkle")
        s0, s1 = start_thinkers(st)
        hist, gen_b, dig_b = [], [], []
        active_name = "terry"
        for pos in range(len(toks) + gen_steps - 1):
            tok = toks[pos] if pos < len(toks) else gen_b[-1]
            emit = int(pos >= len(toks) - 1)
            p1 = hist[-1] if len(hist) >= 1 else -1
            p2 = hist[-2] if len(hist) >= 2 else -1
            hist.append(tok)
            if pos == failover_at and active_name == "terry":
                subprocess.run(["ssh", "-i", str(rq.TERRY_KEY), "-o", "BatchMode=yes", rq.TERRY_HOST,
                                "pkill -9 -x qwen4_ngram_worker"], check=False)
                time.sleep(0.15)
            req = struct.pack("<iii", tok, p1, p2)
            try:
                ng_active.stdin.write(req); ng_active.stdin.flush()
                ngf = rq.read_exact(ng_active.stdout, 4 + rq.PLE_DIM * 4)
            except Exception as exc:
                failover_event = {"pos": pos, "from": active_name, "to": "sparkle", "error": f"{type(exc).__name__}: {exc}"}
                active_name = "sparkle"
                ng_active = ng_backup
                ng_active.stdin.write(req); ng_active.stdin.flush()
                ngf = rq.read_exact(ng_active.stdout, 4 + rq.PLE_DIM * 4)
            s0.stdin.write(struct.pack("<III", pos, emit, tok) + ngf[4:]); s0.stdin.flush()
            f0 = rq.read_exact(s0.stdout, 4 + rq.HC_DIM * 4)
            s1.stdin.write(struct.pack("<II", pos, emit) + f0[4:]); s1.stdin.flush()
            f1 = rq.read_exact(s1.stdout, 4 + (rq.N_VOCAB * 4 if emit else 0))
            if emit:
                gen_b.append(int(np.argmax(np.frombuffer(f1[4:], dtype="<f4"))))
                dig_b.append(hashlib.sha256(f1[4:]).hexdigest())
    text_b = prompt + "".join(vocab[t] for t in gen_b).replace("Ġ", " ").replace("Ċ", "\n")
    match_b = (gen_b == ref["generated_tokens"][:gen_steps]) and (dig_b == ref["score_digests"][:gen_steps])
    print(f"EXP_B_FAILOVER: {text_b!r} | EXACT_MATCH={match_b} | EVENT={failover_event}", flush=True)
    assert failover_event is not None and match_b, "Failover did not trigger or did not match!"

    ev = {
        "milestone": "QWEN4_FOUR_HOST_REDUNDANT_VAULT",
        "model": "qwen4:latest",
        "hosts": ["sparkle (i7-2600 Sandy Bridge, no AVX2)", "terry", "penelope", "chuck"],
        "exp_a_sparkle_sole_vault": {
            "text": text_a,
            "exact_match_vs_terry": match_a,
            "peak_rss_mib": {k: round(v / 1024, 1) for k, v in peaks_a.items()},
            "gen_step_seconds": steps_a,
        },
        "exp_b_zero_downtime_failover": {
            "text": text_b,
            "exact_match_vs_baseline": match_b,
            "failover_event": failover_event,
            "penelope_restarted": False,
            "chuck_restarted": False,
            "tokens_lost": 0,
        },
        "total_elapsed_seconds": round(time.perf_counter() - t0, 2),
    }
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2) + "\n")
    print("ALL_4_HOST_EXPERIMENTS_PASSED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
