#!/usr/bin/env python3
"""Real 4-physical-host full-model burst benchmark: Penelope + Chuck + Terry + Sparkle.

Sparkle (Intel i7-2600, Sandy Bridge, no AVX2) runs worker-sandybridge linked
against libggml-cpu-sandybridge.so. Terry runs capped (MemoryMax=4G, Nice=15)
with Proof or Bluff proof server (9.0.0) verified healthy before and after.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import queue
import statistics
import subprocess
import sys
import threading
import time

from gguf import GGUFReader

import burst
import compare

PENELOPE_RUNTIME = Path.home() / ".cache/helixctw-compute/ollama-v0.40.25"
PENELOPE_WORKER = Path.home() / ".cache/helixctw-compute/ember-lab/worker"
PENELOPE_MODEL = PENELOPE_RUNTIME / "models/blobs" / ("sha256-" + compare.MODEL)
TERRY_KEY = Path.home() / ".ssh/terry_ed25519"
TERRY_TARGET = "j5i@192.168.1.71"
TERRY_MODEL = f"/media/j5i/j5i-media/HelixCTW/ollama/models/blobs/sha256-{compare.MODEL}"
SPARKLE_KEY = Path.home() / ".ssh/sparkle_ed25519"
SPARKLE_TARGET = "johnm@192.168.1.160"
OUTPUT = Path(__file__).resolve().parent.parent / "evidence/four-host-burst.json"


@contextmanager
def _managed(cmd, env, tensors, label, wait_s=15):
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, bufsize=0)
    try:
        compare.write_all(proc.stdin, compare.layout(tensors, 0, 36))
        compare.check(compare.read_exact(proc.stdout, 2) == b"OK", f"{label} init failed.")
        yield proc
        proc.stdin.close()
        compare.check(proc.wait(timeout=wait_s) == 0, f"{label} non-zero exit.")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill(); proc.wait()
        if proc.stdout:
            proc.stdout.close()


def start_penelope(tensors):
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = str(PENELOPE_RUNTIME / "lib/ollama")
    env["OPENBLAS_NUM_THREADS"] = "1"
    return _managed([str(PENELOPE_WORKER), str(PENELOPE_MODEL)], env, tensors, "Penelope")


def start_chuck(tensors):
    base = "$HOME/.cache/helixctw-compute/ember-lab"
    cmd = [
        "ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", "chuck",
        f'LD_LIBRARY_PATH="{base}/lib" OPENBLAS_NUM_THREADS=1 '
        f'"{base}/worker" "{base}/models/sha256-{compare.MODEL}"',
    ]
    return _managed(cmd, None, tensors, "Chuck")


def start_terry(tensors):
    base = "/home/j5i/.cache/helixctw-compute/ember-lab"
    cmd = [
        "ssh", "-T", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", TERRY_TARGET,
        f"systemd-run --user --pipe --wait --quiet --collect --unit=helix-ember-4host "
        f"-p RuntimeMaxSec=300s -p MemoryMax=4G -p MemorySwapMax=0 -p Nice=15 "
        f"-E LD_LIBRARY_PATH={base}/lib -E OPENBLAS_NUM_THREADS=1 "
        f"{base}/worker {TERRY_MODEL}",
    ]
    return _managed(cmd, None, tensors, "Terry")


def start_sparkle(tensors):
    cmd = [
        "ssh", "-T", "-i", str(SPARKLE_KEY), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", "ForwardAgent=no", "-o", "ClearAllForwardings=yes", SPARKLE_TARGET,
        f"wsl.exe -e env LD_LIBRARY_PATH=/home/js/ember-lab/lib OPENBLAS_NUM_THREADS=1 "
        f"/home/js/ember-lab/worker-sandybridge /home/js/ember-lab/models/sha256-{compare.MODEL}",
    ]
    return _managed(cmd, None, tensors, "Sparkle", wait_s=20)


def check_terry_proof_health():
    out = subprocess.check_output(
        ["ssh", "-i", str(TERRY_KEY), "-o", "BatchMode=yes", TERRY_TARGET,
         "curl -sS --max-time 5 http://127.0.0.1:6300/ready"],
        text=True, timeout=15,
    ).strip()
    compare.check('"status":"ok"' in out or '"status": "ok"' in out, f"Terry proof unhealthy: {out}")
    return out


def run_round(active, layout, round_no, expected, ref_tokens):
    fixtures = burst.work(round_no)
    waiting = queue.SimpleQueue()
    for job_id, fixture in enumerate(fixtures):
        waiting.put((job_id, fixture))
    start_ns = []
    barrier = threading.Barrier(len(active), action=lambda: start_ns.append(time.perf_counter_ns()), timeout=30)

    def serve(label, worker):
        done = []
        peak = [0]
        barrier.wait()
        while True:
            try:
                job_id, fixture = waiting.get_nowait()
            except queue.Empty:
                return done
            trial = compare.generate([worker], peak, compare.PROMPTS[fixture][0])
            digest = burst.answer_digest(trial)
            tok_eq = trial["tokens"] == ref_tokens[fixture]
            dig_eq = digest == expected[fixture]
            compare.check(tok_eq, f"Token mismatch on {label} job {job_id}")
            if label != "sparkle":
                compare.check(dig_eq, f"Score digest mismatch on Haswell host {label} job {job_id}")
            done.append({
                "job": job_id, "host": label, "fixture": fixture,
                "answer": digest, "tokens_equal": tok_eq, "score_digests_equal": dig_eq,
                "completed_ns": time.perf_counter_ns() - start_ns[0],
                "peak_kib": peak[0],
            })

    with ThreadPoolExecutor(max_workers=len(active)) as pool:
        jobs = [j for f in [pool.submit(serve, l, w) for l, w in active] for j in f.result()]
    jobs.sort(key=lambda x: x["job"])
    return {"layout": layout, "round": round_no, "jobs": jobs}


def main() -> int:
    compare.check(not OUTPUT.exists(), f"Refusing to overwrite {OUTPUT}")
    expected = burst.reference()
    ref_raw = json.loads((Path(__file__).resolve().parent / "two-host-report.json").read_text())["runs"]["single"]["trials"]
    ref_tokens = {country: trial["tokens"] for country, trial in ref_raw.items()}
    print("TERRY_PROOF_BEFORE:", check_terry_proof_health(), flush=True)

    reader = GGUFReader(PENELOPE_MODEL)
    tensors = {t.name: t for t in reader.tensors}
    rounds = []
    with ExitStack() as stack:
        penelope = stack.enter_context(start_penelope(tensors))
        chuck = stack.enter_context(start_chuck(tensors))
        terry = stack.enter_context(start_terry(tensors))
        sparkle = stack.enter_context(start_sparkle(tensors))
        print("ALL_4_WORKERS_ONLINE", flush=True)
        for name, w in (("penelope", penelope), ("chuck", chuck), ("terry", terry), ("sparkle", sparkle)):
            trial = compare.generate([w], [0], compare.PROMPTS["France"][0])
            tok_eq = trial["tokens"] == ref_tokens["France"]
            dig_eq = burst.answer_digest(trial) == expected["France"]
            compare.check(tok_eq, f"Warmup token mismatch on {name}")
            if name != "sparkle":
                compare.check(dig_eq, f"Warmup digest mismatch on {name}")
            print(f"WARMUP_OK: {name} tokens_equal={tok_eq} score_digests_equal={dig_eq}", flush=True)

        for r in range(burst.ROUNDS):
            order = ("penelope_alone", "quad") if r % 2 == 0 else ("quad", "penelope_alone")
            for layout in order:
                active = [("penelope", penelope)] if layout == "penelope_alone" else [
                    ("penelope", penelope), ("chuck", chuck), ("terry", terry), ("sparkle", sparkle),
                ]
                rec = run_round(active, layout, r, expected, ref_tokens)
                rounds.append(rec)
                wall = max(j["completed_ns"] for j in rec["jobs"]) / 1e9
                counts = {}
                for j in rec["jobs"]:
                    counts[j["host"]] = counts.get(j["host"], 0) + 1
                print(f"round={r} layout={layout} wall={wall:.2f}s work={counts}", flush=True)

    print("TERRY_PROOF_AFTER:", check_terry_proof_health(), flush=True)

    summary = {}
    for layout in ("penelope_alone", "quad"):
        items = [r for r in rounds if r["layout"] == layout]
        walls = [max(j["completed_ns"] for j in r["jobs"]) / 1e9 for r in items]
        total_jobs = sum(len(r["jobs"]) for r in items)
        total_wall = sum(walls)
        work = {}
        for r in items:
            for j in r["jobs"]:
                work[j["host"]] = work.get(j["host"], 0) + 1
        summary[layout] = {
            "accepted": total_jobs,
            "median_batch_seconds": round(statistics.median(walls), 4),
            "tokens_per_second": round((total_jobs * compare.STEPS) / total_wall, 4),
            "work_by_host": work,
        }
    summary["quad_vs_penelope"] = round(
        summary["quad"]["tokens_per_second"] / summary["penelope_alone"]["tokens_per_second"], 4
    )

    report = {
        "model": "qwen3:4b",
        "weights": compare.MODEL,
        "hosts": [
            "Penelope (WSL2, Haswell AVX2)",
            "Chuck (native Ubuntu, Haswell AVX2, 31 GiB)",
            "Terry (native Ubuntu, Haswell AVX2, 19 GiB, 4G cap)",
            "Sparkle (Desktop-Dad-1, WSL2, i7-2600 Sandy Bridge AVX, 15 GiB)",
        ],
        "local_simulation": False,
        "rounds": rounds,
        "summary": summary,
    }
    with OUTPUT.open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("SUMMARY:", json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
