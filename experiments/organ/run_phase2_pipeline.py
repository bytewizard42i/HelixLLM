#!/usr/bin/env python3
"""Phase 2: Async Micro-Batch Pipeline inside the True Disk-Sharded Organ.

Runs a 12-request queue through our 3-stage standalone shard Organ
(Penelope: shard-0 + shard-1, Terry: shard-2; zero full-model file access)
across four conditions:
  1. lan_serial      (concurrency=1, 0ms added hop delay)
  2. lan_pipelined   (concurrency=3, 0ms added hop delay)
  3. wan30_serial    (concurrency=1, +30ms simulated delay per stage hop)
  4. wan30_pipelined (concurrency=3, +30ms simulated delay per stage hop)

Proves that overlapping multiple users inside ONE loaded shard pipeline hides
inter-stage latency and keeps aggregate throughput alive — matching the exact
physics of datacenter weight sharing.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import queue
import struct
import subprocess
import sys
import threading
import time

import numpy as np
from gguf import GGUFReader

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "qwen"))
import compare  # noqa: E402
import split_and_run_organ as so  # noqa: E402

PIPE_BIN = so.ORGAN_DIR / "pipe_worker"
EVIDENCE_PATH = Path(__file__).resolve().parent.parent / "evidence/phase2-microbatch-pipeline.json"
COUNTRIES = ["France", "Germany", "Italy"] * 4  # 12 requests per condition


def ship_pipe_worker_to_terry():
    t_ssh = ["ssh", "-i", str(so.TERRY_KEY), "-o", "BatchMode=yes", so.TERRY_TARGET]
    t_scp = ["scp", "-q", "-i", str(so.TERRY_KEY), "-o", "BatchMode=yes"]
    subprocess.check_call([*t_scp, str(PIPE_BIN), f"{so.TERRY_TARGET}:{so.TERRY_BASE}/pipe_worker"])
    subprocess.check_call([*t_ssh, f"chmod +x {so.TERRY_BASE}/pipe_worker"])


@contextmanager
def start_pipe_stage(host: str, header: bytes, filename: str):
    if host == "penelope":
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = str(so.RUNTIME / "lib/ollama")
        env["OPENBLAS_NUM_THREADS"] = "1"
        cmd = [str(PIPE_BIN), str(so.SHARDS_DIR / filename)]
    else:
        env = None
        cmd = [
            "ssh", "-T", "-i", str(so.TERRY_KEY), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            so.TERRY_TARGET,
            f"systemd-run --user --pipe --wait --quiet --collect --unit=helix-organ-p2 "
            f"-p RuntimeMaxSec=300s -p MemoryMax=4G -p MemorySwapMax=0 -p Nice=15 "
            f"-E LD_LIBRARY_PATH={so.TERRY_BASE}/lib -E OPENBLAS_NUM_THREADS=1 "
            f"{so.TERRY_BASE}/pipe_worker {so.TERRY_BASE}/shards/{filename}",
        ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, bufsize=0)
    try:
        compare.write_all(proc.stdin, header)
        compare.check(compare.read_exact(proc.stdout, 2) == b"OK", f"{host} pipe_worker init failed.")
        yield proc
        proc.stdin.close()
        compare.check(proc.wait(timeout=15) == 0, f"{host} pipe_worker non-zero exit.")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()


def run_condition(workers, stage_locks, peaks, ref_raw, concurrency: int, hop_delay_s: float):
    q = queue.SimpleQueue()
    for idx, country in enumerate(COUNTRIES):
        q.put((idx, country))

    latencies: list[float] = []
    lat_lock = threading.Lock()
    t_batch = time.perf_counter()

    def slot_worker(slot: int):
        while True:
            try:
                job_idx, country = q.get_nowait()
            except queue.Empty:
                return
            t_req = time.perf_counter()
            prompt = [785, 6722, 315, compare.PROMPTS[country][0], 374]
            selected, scores = [], []
            for position in range(len(prompt) + compare.STEPS - 1):
                token = prompt[position] if position < len(prompt) else selected[-1]
                emit = int(position >= len(prompt) - 1)
                hidden = b""
                for stage_idx, (worker, slock) in enumerate(zip(workers, stage_locks)):
                    if stage_idx > 0 and hop_delay_s > 0:
                        time.sleep(hop_delay_s)
                    hdr = struct.pack("<IIII", slot, position, emit, token) if stage_idx == 0 else struct.pack("<III", slot, position, emit)
                    final = stage_idx == len(workers) - 1 and emit
                    with slock:
                        compare.write_all(worker.stdin, hdr + hidden)
                        frame = compare.read_exact(worker.stdout, 4 + (compare.SCORES_BYTES if final else compare.HIDDEN_BYTES))
                    peaks[stage_idx] = max(peaks[stage_idx], struct.unpack_from("<I", frame)[0])
                    hidden = frame[4:]
                if emit:
                    logits = np.frombuffer(hidden, dtype="<f4")
                    compare.check(np.isfinite(logits).all(), "Non-finite logits.")
                    selected.append(int(np.argmax(logits)))
                    scores.append(hashlib.sha256(hidden).hexdigest())
            compare.check(selected == ref_raw[country]["tokens"], f"Token mismatch job {job_idx}")
            compare.check(scores == ref_raw[country]["score_digests"], f"Digest mismatch job {job_idx}")
            with lat_lock:
                latencies.append(time.perf_counter() - t_req)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futs = [pool.submit(slot_worker, slot) for slot in range(concurrency)]
        for f in futs:
            f.result()

    wall = time.perf_counter() - t_batch
    total_tokens = len(COUNTRIES) * compare.STEPS
    latencies.sort()
    return {
        "requests": len(COUNTRIES),
        "concurrency": concurrency,
        "hop_delay_ms": int(hop_delay_s * 1000),
        "batch_seconds": round(wall, 3),
        "tokens_per_second": round(total_tokens / wall, 3),
        "median_request_seconds": round(latencies[len(latencies) // 2], 3),
        "all_tokens_exact": True,
        "all_score_digests_exact": True,
    }


def main() -> int:
    compare.check(not EVIDENCE_PATH.exists(), f"Refusing to overwrite {EVIDENCE_PATH}")
    ref_raw = json.loads((Path(__file__).resolve().parent.parent / "qwen/two-host-report.json").read_text())["runs"]["single"]["trials"]
    proof_before = so.check_terry_proof()
    ship_pipe_worker_to_terry()

    reader = GGUFReader(so.FULL_MODEL)
    tensors = {t.name: t for t in reader.tensors}
    headers = {}
    for _, begin, end, fname in [("penelope", 0, 12, "shard-0.bin"), ("penelope", 12, 24, "shard-1.bin"), ("terry", 24, 36, "shard-2.bin")]:
        hdr, _ = so.build_shard_file(tensors, so.FULL_MODEL, begin, end, so.SHARDS_DIR / fname)
        headers[fname] = hdr

    results = {}
    peaks = [0, 0, 0]
    with ExitStack() as stack:
        w0 = stack.enter_context(start_pipe_stage("penelope", headers["shard-0.bin"], "shard-0.bin"))
        w1 = stack.enter_context(start_pipe_stage("penelope", headers["shard-1.bin"], "shard-1.bin"))
        w2 = stack.enter_context(start_pipe_stage("terry", headers["shard-2.bin"], "shard-2.bin"))
        workers = [w0, w1, w2]
        stage_locks = [threading.Lock(), threading.Lock(), threading.Lock()]

        for name, conc, delay in [
            ("lan_serial", 1, 0.0),
            ("lan_pipelined", 3, 0.0),
            ("wan30_serial", 1, 0.030),
            ("wan30_pipelined", 3, 0.030),
        ]:
            res = run_condition(workers, stage_locks, peaks, ref_raw, conc, delay)
            results[name] = res
            print(f"{name:16s}: wall={res['batch_seconds']:6.2f}s  tok/s={res['tokens_per_second']:5.2f}  med_req={res['median_request_seconds']:5.2f}s  EXACT=True", flush=True)

    proof_after = so.check_terry_proof()
    results["speedup_lan_pipe_vs_serial"] = round(results["lan_pipelined"]["tokens_per_second"] / results["lan_serial"]["tokens_per_second"], 3)
    results["speedup_wan30_pipe_vs_serial"] = round(results["wan30_pipelined"]["tokens_per_second"] / results["wan30_serial"]["tokens_per_second"], 3)

    ev = {
        "phase": "Phase 2 — Async Micro-Batch Pipeline (True Disk-Sharded Organ)",
        "model": "qwen3:4b",
        "any_worker_holds_full_model": False,
        "hosts": {"shard-0": "penelope", "shard-1": "penelope", "shard-2": "terry"},
        "peak_rss_mib": {"shard-0": round(peaks[0] / 1024, 1), "shard-1": round(peaks[1] / 1024, 1), "shard-2": round(peaks[2] / 1024, 1)},
        "results": results,
        "terry_proof_before": proof_before,
        "terry_proof_after": proof_after,
    }
    with EVIDENCE_PATH.open("x") as fh:
        json.dump(ev, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("PHASE_2_COMPLETE:", json.dumps(ev["results"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
