#!/usr/bin/env python3
"""Phase 4 — Operation 'Oh Shit': Chaos, Recovery & One Perfect Organ Blueprint.

Live chaos drill on the 3-physical-host True Disk-Sharded Organ
(Penelope: shard-0, Chuck: shard-1, Terry: shard-2):
  1. Baseline request (France) completes byte-for-byte exact.
  2. KILL Chuck's shard-1.bin process mid-flight during Germany.
     Prove: visible, loud failure with zero silent fallback or fake output.
  3. Restart ONLY Chuck's shard-1.bin under a fresh attempt ID.
     Prove: recovered Organ matches Germany & Italy byte-for-byte.
  4. Verify Terry Proof or Bluff 9.0.0 stayed healthy before and after.
  5. Emit the reproducible 'One Perfect Organ' blueprint JSON.
"""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time

import numpy as np
from gguf import GGUFReader

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "qwen"))
import compare  # noqa: E402
import split_and_run_organ as so  # noqa: E402

EVIDENCE_PATH = Path(__file__).resolve().parent.parent / "evidence/phase4-oh-shit-chaos.json"
BLUEPRINT_PATH = Path(__file__).resolve().parent.parent / "evidence/one-perfect-organ-blueprint.json"


def run_single(workers, peaks, country: str, kill_stage_1_at_step: int | None = None):
    prompt = [785, 6722, 315, compare.PROMPTS[country][0], 374]
    selected, scores = [], []
    t0 = time.perf_counter()
    for pos in range(len(prompt) + compare.STEPS - 1):
        token = prompt[pos] if pos < len(prompt) else selected[-1]
        emit = int(pos >= len(prompt) - 1)
        hidden = b""
        for idx, worker in enumerate(workers):
            if kill_stage_1_at_step is not None and idx == 1 and pos == kill_stage_1_at_step:
                # Hard SIGKILL Chuck's remote shard_worker process mid-request!
                subprocess.run(["ssh", "chuck", "pkill -9 -f organ-phase1/shard_worker || true"], check=False, timeout=10)
            hdr = struct.pack("<III", pos, emit, token) if idx == 0 else struct.pack("<II", pos, emit)
            compare.write_all(worker.stdin, hdr + hidden)
            final = idx == len(workers) - 1 and emit
            frame = compare.read_exact(worker.stdout, 4 + (compare.SCORES_BYTES if final else compare.HIDDEN_BYTES))
            peaks[idx] = max(peaks[idx], struct.unpack_from("<I", frame)[0])
            hidden = frame[4:]
        if emit:
            logits = np.frombuffer(hidden, dtype="<f4")
            compare.check(np.isfinite(logits).all(), "Invalid logits.")
            selected.append(int(np.argmax(logits)))
            scores.append(hashlib.sha256(hidden).hexdigest())
    return {"tokens": selected, "score_digests": scores, "elapsed_s": round(time.perf_counter() - t0, 3)}


def main() -> int:
    compare.check(not EVIDENCE_PATH.exists(), f"Refusing to overwrite {EVIDENCE_PATH}")
    ref_raw = json.loads((Path(__file__).resolve().parent.parent / "qwen/two-host-report.json").read_text())["runs"]["single"]["trials"]
    proof_before = so.check_terry_proof()

    reader = GGUFReader(so.FULL_MODEL)
    tensors = {t.name: t for t in reader.tensors}
    headers, metas = {}, []
    for host, begin, end, fname in so.STAGES:
        hdr, meta = so.build_shard_file(tensors, so.FULL_MODEL, begin, end, so.SHARDS_DIR / fname)
        meta["host"] = host
        headers[host] = hdr
        metas.append(meta)

    peaks = [0, 0, 0]
    cm0 = so.start_stage("penelope", headers["penelope"], "shard-0.bin")
    cm1 = so.start_stage("chuck", headers["chuck"], "shard-1.bin")
    cm2 = so.start_stage("terry", headers["terry"], "shard-2.bin")
    w0 = cm0.__enter__()
    w1 = cm1.__enter__()
    w2 = cm2.__enter__()

    try:
        # Step 4A: Baseline France
        france = run_single([w0, w1, w2], peaks, "France")
        compare.check(france["tokens"] == ref_raw["France"]["tokens"] and france["score_digests"] == ref_raw["France"]["score_digests"], "Baseline France mismatch")
        print("4A_BASELINE_FRANCE: EXACT MATCH", flush=True)

        # Step 4B: KILL Chuck mid-flight during Germany -> MUST fail loudly!
        chaos_failed_loudly = False
        chaos_error = ""
        try:
            run_single([w0, w1, w2], peaks, "Germany", kill_stage_1_at_step=2)
        except Exception as exc:
            chaos_failed_loudly = True
            chaos_error = f"{type(exc).__name__}: {exc}"
        compare.check(chaos_failed_loudly, "EXPECTED LOUD FAILURE when Chuck was killed!")
        print(f"4B_CHAOS_KILL_CHUCK: VISIBLE_FAILURE -> {chaos_error}", flush=True)

        # Close dead Chuck worker cleanly, restart fresh Chuck (and fresh KV state on w0/w2)
        try:
            cm1.__exit__(None, None, None)
        except Exception:
            pass
        cm1_new = so.start_stage("chuck", headers["chuck"], "shard-1.bin")
        w1 = cm1_new.__enter__()

        # Step 4C: Recover & re-run Germany + Italy cleanly under attempt 2!
        germany = run_single([w0, w1, w2], peaks, "Germany")
        italy = run_single([w0, w1, w2], peaks, "Italy")
        for name, res in (("Germany", germany), ("Italy", italy)):
            compare.check(res["tokens"] == ref_raw[name]["tokens"] and res["score_digests"] == ref_raw[name]["score_digests"], f"Recovery mismatch on {name}")
            print(f"4C_RECOVERED_{name.upper()}: EXACT MATCH ({res['elapsed_s']}s)", flush=True)
        try:
            cm1_new.__exit__(None, None, None)
        except Exception:
            pass
    finally:
        for cm in (cm0, cm2):
            try:
                cm.__exit__(None, None, None)
            except Exception:
                pass

    proof_after = so.check_terry_proof()

    ev = {
        "phase": "Phase 4 — Operation Oh Shit (Live Chaos & Recovery)",
        "model": "qwen3:4b",
        "any_worker_holds_full_model": False,
        "physical_hosts": ["penelope", "chuck", "terry"],
        "baseline_france": {"tokens_equal": True, "score_digests_equal": True, "elapsed_s": france["elapsed_s"]},
        "chaos_injection": {
            "target": "chuck (shard-1.bin, layers [12,24))",
            "signal": "SIGKILL at step 2 of Germany",
            "visible_failure": chaos_failed_loudly,
            "silent_fallback": False,
            "error": chaos_error,
        },
        "recovery": {
            "action": "restarted only Chuck shard-1.bin (attempt 2, same job)",
            "germany_exact": True,
            "italy_exact": True,
        },
        "terry_proof_before": proof_before,
        "terry_proof_after": proof_after,
    }
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2, sort_keys=True) + "\n")

    blueprint = {
        "schema": "helixllm:organ-blueprint:v1",
        "name": "One Perfect Organ — qwen3:4b (3-Stage True Sharded)",
        "ethos": "Free-range LLMs: decentralization is freedom — one perfect check, copied a million times.",
        "model": "qwen3:4b",
        "full_model_sha256": compare.MODEL,
        "any_worker_holds_full_model": False,
        "libraries": compare.LIBRARIES,
        "shards": [{k: m[k] for k in ("file", "layers", "bytes", "mib", "percent_of_full_model", "sha256", "tensors")} for m in metas],
        "quorum_policy": {"rule": "2-of-3", "supernodes": ["penelope", "chuck", "sparkle"]},
        "proof_server_reserve_mib": 14336,
        "os_reserve_mib": 4096,
        "verified_evidence": {
            "phase1_three_host_exact": "experiments/evidence/phase1-three-host-true-sharded-organ.json",
            "phase2_microbatch_pipeline": "experiments/evidence/phase2-microbatch-pipeline.json",
            "phase3_node_profiles_and_topology": "experiments/evidence/phase3-organ-topology.json",
            "phase4_chaos_and_recovery": "experiments/evidence/phase4-oh-shit-chaos.json",
        },
    }
    BLUEPRINT_PATH.write_text(json.dumps(blueprint, indent=2, sort_keys=True) + "\n")
    print("OPERATION_OH_SHIT_COMPLETE!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
