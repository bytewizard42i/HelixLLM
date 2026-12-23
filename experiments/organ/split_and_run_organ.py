#!/usr/bin/env python3
"""Phase 1: True Disk-Sharded Organ (Penelope + Chuck + Terry).

Extracts THREE physically separate shard files from qwen3:4b:
  - shard-0.bin (Penelope): layers 0..11 + token_embd.weight
  - shard-1.bin (Chuck):    layers 12..23 ONLY (no embedding, no output_norm!)
  - shard-2.bin (Terry):    layers 24..35 + output_norm.weight + token_embd.weight

No single worker ever opens or maps the full 2.50 GB model file. Every output
token and every 151,936-element score-vector SHA-256 digest is verified
byte-for-byte against the single-process reference.
"""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

from gguf import GGUFReader

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "qwen"))
import compare  # noqa: E402

RUNTIME = Path.home() / ".cache/helixctw-compute/ollama-v0.40.25"
FULL_MODEL = RUNTIME / "models/blobs" / ("sha256-" + compare.MODEL)
ORGAN_DIR = Path.home() / ".cache/helixctw-compute/organ-phase1"
LOCAL_BIN = ORGAN_DIR / "shard_worker"
SHARDS_DIR = ORGAN_DIR / "shards"

TERRY_KEY = Path.home() / ".ssh/terry_ed25519"
TERRY_TARGET = "j5i@192.168.1.71"
TERRY_BASE = "/home/j5i/.cache/helixctw-compute/organ-phase1"
CHUCK_BASE = "/home/js/.cache/helixctw-compute/organ-phase1"

STAGES = [
    ("penelope", 0, 12, "shard-0.bin"),
    ("chuck", 12, 24, "shard-1.bin"),
    ("terry", 24, 36, "shard-2.bin"),
]
EVIDENCE_PATH = Path(__file__).resolve().parent.parent / "evidence/phase1-true-sharded-organ.json"


def build_shard_file(tensors: dict, model_path: Path, begin: int, end: int, out_path: Path) -> tuple[bytes, dict]:
    """Pack ONLY the tensors required for [begin, end) into a standalone 4-byte-aligned shard."""
    names = [f"blk.{n}.{part}.weight" for n in range(begin, end) for part in compare.ORDER]
    if end == 36:
        names.append("output_norm.weight")
    if begin == 0 or end == 36:
        names.append("token_embd.weight")

    header = bytearray(struct.pack("<II", begin, end))
    cursor = 0
    sha = hashlib.sha256()

    with model_path.open("rb") as src, out_path.open("wb") as dst:
        for name in names:
            t = tensors[name]
            bits = {"F32": 32, "Q4_K": 4, "Q6_K": 6}[t.tensor_type.name]
            # 4-byte alignment required by shard_worker.cpp
            pad_len = (4 - (cursor % 4)) % 4
            if pad_len:
                zeros = b"\x00" * pad_len
                dst.write(zeros)
                sha.update(zeros)
                cursor += pad_len
            header.extend(struct.pack("<QI", cursor, bits))
            src.seek(int(t.data_offset))
            remaining = int(t.n_bytes)
            while remaining:
                chunk = src.read(min(1024 * 1024, remaining))
                compare.check(bool(chunk), f"Short read on {name}")
                dst.write(chunk)
                sha.update(chunk)
                remaining -= len(chunk)
            cursor += int(t.n_bytes)

    meta = {
        "layers": [begin, end],
        "file": out_path.name,
        "bytes": cursor,
        "mib": round(cursor / (1024 * 1024), 2),
        "percent_of_full_model": round((cursor / FULL_MODEL.stat().st_size) * 100, 1),
        "sha256": sha.hexdigest(),
        "tensors": len(names),
    }
    return bytes(header), meta


def stage_remote_files():
    # Chuck
    subprocess.check_call(["ssh", "chuck", f"mkdir -p {CHUCK_BASE}/lib {CHUCK_BASE}/shards"])
    subprocess.check_call(["scp", "-q", str(LOCAL_BIN), f"chuck:{CHUCK_BASE}/shard_worker"])
    subprocess.check_call(["ssh", "chuck", f"chmod +x {CHUCK_BASE}/shard_worker"])
    subprocess.check_call([
        "scp", "-q",
        str(RUNTIME / "lib/ollama/libggml-cpu-haswell.so"),
        str(RUNTIME / "lib/ollama/libggml-base.so.1"),
        f"chuck:{CHUCK_BASE}/lib/",
    ])
    subprocess.check_call(["scp", "-q", str(SHARDS_DIR / "shard-1.bin"), f"chuck:{CHUCK_BASE}/shards/shard-1.bin"])

    # Terry
    t_ssh = ["ssh", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", TERRY_TARGET]
    t_scp = ["scp", "-q", "-i", str(TERRY_KEY), "-o", "BatchMode=yes"]
    subprocess.check_call([*t_ssh, f"mkdir -p {TERRY_BASE}/lib {TERRY_BASE}/shards"])
    subprocess.check_call([*t_scp, str(LOCAL_BIN), f"{TERRY_TARGET}:{TERRY_BASE}/shard_worker"])
    subprocess.check_call([*t_ssh, f"chmod +x {TERRY_BASE}/shard_worker"])
    subprocess.check_call([
        *t_scp,
        str(RUNTIME / "lib/ollama/libggml-cpu-haswell.so"),
        str(RUNTIME / "lib/ollama/libggml-base.so.1"),
        f"{TERRY_TARGET}:{TERRY_BASE}/lib/",
    ])
    subprocess.check_call([*t_scp, str(SHARDS_DIR / "shard-2.bin"), f"{TERRY_TARGET}:{TERRY_BASE}/shards/shard-2.bin"])


def check_terry_proof() -> str:
    out = subprocess.check_output(
        ["ssh", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", TERRY_TARGET,
         "curl -sS --max-time 5 http://127.0.0.1:6300/ready"],
        text=True, timeout=15,
    ).strip()
    compare.check('"status":"ok"' in out or '"status": "ok"' in out, f"Terry proof unhealthy: {out}")
    return out


@contextmanager
def start_stage(host: str, header: bytes, filename: str):
    if host == "penelope":
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = str(RUNTIME / "lib/ollama")
        env["OPENBLAS_NUM_THREADS"] = "1"
        cmd = [str(LOCAL_BIN), str(SHARDS_DIR / filename)]
    elif host == "chuck":
        env = None
        cmd = [
            "ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "chuck",
            f'LD_LIBRARY_PATH="{CHUCK_BASE}/lib" OPENBLAS_NUM_THREADS=1 '
            f'"{CHUCK_BASE}/shard_worker" "{CHUCK_BASE}/shards/{filename}"',
        ]
    else:
        env = None
        cmd = [
            "ssh", "-T", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            TERRY_TARGET,
            f"systemd-run --user --pipe --wait --quiet --collect --unit=helix-organ-p1 "
            f"-p RuntimeMaxSec=180s -p MemoryMax=4G -p MemorySwapMax=0 -p Nice=15 "
            f"-E LD_LIBRARY_PATH={TERRY_BASE}/lib -E OPENBLAS_NUM_THREADS=1 "
            f"{TERRY_BASE}/shard_worker {TERRY_BASE}/shards/{filename}",
        ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, bufsize=0)
    try:
        compare.write_all(proc.stdin, header)
        compare.check(compare.read_exact(proc.stdout, 2) == b"OK", f"{host} shard worker failed init.")
        yield proc
        proc.stdin.close()
        compare.check(proc.wait(timeout=15) == 0, f"{host} shard worker non-zero exit.")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()


def main() -> int:
    compare.check(not EVIDENCE_PATH.exists(), f"Refusing to overwrite {EVIDENCE_PATH}")
    SHARDS_DIR.mkdir(parents=True, exist_ok=True)
    ref_raw = json.loads((Path(__file__).resolve().parent.parent / "qwen/two-host-report.json").read_text())["runs"]["single"]["trials"]

    print("1. Checking Terry proof server before Phase 1...", flush=True)
    proof_before = check_terry_proof()

    print("2. Extracting 3 physically separate shard files from qwen3:4b...", flush=True)
    reader = GGUFReader(FULL_MODEL)
    tensors = {t.name: t for t in reader.tensors}
    headers = {}
    shard_meta = []
    for host, begin, end, fname in STAGES:
        hdr, meta = build_shard_file(tensors, FULL_MODEL, begin, end, SHARDS_DIR / fname)
        meta["host"] = host
        headers[host] = hdr
        shard_meta.append(meta)
        print(f"   {host}: {fname} layers=[{begin},{end}) {meta['mib']} MiB ({meta['percent_of_full_model']}% of full model)", flush=True)

    print("3. Shipping shard-1.bin -> Chuck and shard-2.bin -> Terry...", flush=True)
    stage_remote_files()

    print("4. Running live 3-host True Sharded Organ (zero worker holds full model)...", flush=True)
    t_setup = time.perf_counter()
    with ExitStack() as stack:
        workers = [stack.enter_context(start_stage(host, headers[host], fname)) for host, _, _, fname in STAGES]
        setup_s = time.perf_counter() - t_setup
        peaks = [0, 0, 0]
        # Warm-up
        compare.generate(workers, peaks, compare.PROMPTS["France"][0])
        trials = {}
        for country, (tok, _) in compare.PROMPTS.items():
            res = compare.generate(workers, peaks, tok)
            tok_eq = res["tokens"] == ref_raw[country]["tokens"]
            dig_eq = res["score_digests"] == ref_raw[country]["score_digests"]
            compare.check(tok_eq and dig_eq, f"Mismatch on {country}: tok_eq={tok_eq} dig_eq={dig_eq}")
            res["tokens_equal"] = tok_eq
            res["score_digests_equal"] = dig_eq
            trials[country] = res
            print(f"   {country}: tokens_equal={tok_eq} score_digests_equal={dig_eq} first={res['first_seconds']:.2f}s decode={res['decode_tokens_per_second']:.2f} tok/s", flush=True)

    proof_after = check_terry_proof()
    for i, meta in enumerate(shard_meta):
        meta["peak_rss_mib"] = round(peaks[i] / 1024, 1)

    evidence = {
        "phase": "Phase 1 — True Disk-Sharded Organ",
        "model": "qwen3:4b",
        "full_model_bytes": FULL_MODEL.stat().st_size,
        "full_model_sha256": compare.MODEL,
        "any_worker_holds_full_model": False,
        "setup_seconds": round(setup_s, 3),
        "shards": shard_meta,
        "trials": trials,
        "all_tokens_exact": True,
        "all_score_digests_exact": True,
        "terry_proof_before": proof_before,
        "terry_proof_after": proof_after,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with EVIDENCE_PATH.open("x") as fh:
        json.dump(evidence, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("PHASE_1_TRUE_SHARDED_ORGAN_EXACT_MATCH!")
    print(json.dumps({
        "any_worker_holds_full_model": False,
        "shards": [{k: m[k] for k in ("host", "file", "layers", "mib", "percent_of_full_model", "peak_rss_mib")} for m in shard_meta],
        "all_tokens_exact": True,
        "all_score_digests_exact": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
