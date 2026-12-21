"""Compare identical Qwen weights in one process, twelve processes and optionally two hosts."""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shlex
import statistics
import struct
import subprocess
import time

MODEL = "3e4cb14174460404e7a233e531675303b2fbf7749c02f91864fe311ab6344e4f"
LIBRARIES = {
    "libggml-cpu-haswell.so": "0d380ce6ab6290efe47bd8dcf292f66312d2d531a4d14f29236ee33ef56f9ecf",
    "libggml-base.so.1": "9afe8f6478eb97ab612de182762c4b30754be05c8d413a56b5eeca39d1427732",
}
ORDER = ("attn_norm", "attn_q", "attn_k", "attn_v", "attn_q_norm", "attn_k_norm",
         "attn_output", "ffn_norm", "ffn_gate", "ffn_up", "ffn_down")
PROMPTS = {"France": (9625, 12095), "Germany": (9856, 19846), "Italy": (15344, 21718)}
STEPS = 4
HIDDEN_BYTES = 2560 * 4
SCORES_BYTES = 151936 * 4
HERE = Path(__file__).resolve().parent


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def partitions(count):
    check(count in (1, 12), "Choose one worker or twelve.")
    size = 36 // count
    return [(start, start + size) for start in range(0, 36, size)]


def layout(tensors, begin, end):
    names = [f"blk.{number}.{part}.weight" for number in range(begin, end) for part in ORDER]
    names += ["output_norm.weight", "token_embd.weight"]
    info = [begin, end]
    for name in names:
        tensor = tensors[name]
        bits = {"F32": 32, "Q4_K": 4, "Q6_K": 6}[tensor.tensor_type.name]
        info.extend([int(tensor.data_offset), bits])
    return struct.pack(f"<{len(info)}I", *info)


def shard_description(tensors, model, begin, end):
    # Only the assigned transformer tensors count. The first and last stages
    # additionally use the same tied embedding/output table.
    items = [tensors[f"blk.{i}.{part}.weight"] for i in range(begin, end) for part in ORDER]
    intervals = sorted((int(t.data_offset), int(t.n_bytes)) for t in items)
    start = cursor = intervals[0][0]
    for offset, size in intervals:
        check(cursor == offset, "Pinned shard must be contiguous.")
        cursor += size
    result = hashlib.sha256()
    with model.open("rb") as source:
        source.seek(start)
        for chunk in range(start, cursor, 2**20):
            result.update(source.read(min(2**20, cursor - chunk)))
    return dict(begin=begin, end=end, offset=start, bytes=cursor-start, digest=result.hexdigest())


def read_exact(pipe, length):
    collected = bytearray()
    deadline = time.monotonic() + 45
    while len(collected) < length:
        remaining = deadline - time.monotonic()
        check(remaining > 0 and select.select([pipe], [], [], remaining)[0], "Worker timeout.")
        piece = os.read(pipe.fileno(), length - len(collected))
        check(piece, "Worker stopped. No fallback or replay.")
        collected.extend(piece)
    return bytes(collected)


def remote_command(options, description):
    check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.@-]*", options.peer), "Invalid peer.")
    check(options.identity and options.identity.is_file(), "Supply your trusted private key path.")
    arguments = ["systemd-run", "--user", "--pipe", "--wait", "--quiet", "--collect",
                 "--unit=helix-qwen-trial", "-p", "RuntimeMaxSec=180s", "-p", "MemoryMax=768M",
                 "-p", "MemorySwapMax=0", "-p", "CPUQuota=100%", "-p", "Nice=15",
                 "-p", "NoNewPrivileges=yes", "-p", "TasksMax=16",
                 "/usr/bin/python3", "-c", (HERE / "peer.py").read_text(),
                 json.dumps(description), digest(options.worker), json.dumps(LIBRARIES), MODEL]
    return ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "UpdateHostKeys=no", "-o", "IdentitiesOnly=yes", "-o", "ForwardAgent=no",
            "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=8",
            "-i", str(options.identity), options.peer, shlex.join(arguments)]


@contextmanager
def start_worker(options, model, tensors, begin, end, peer):
    command = remote_command(options, peer) if peer else [str(options.worker), str(model)]
    environment = os.environ.copy()
    if not peer:
        environment["LD_LIBRARY_PATH"] = str(options.runtime / "lib/ollama")
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               env=environment, bufsize=0)
    try:
        if peer:
            binary = options.worker.read_bytes()
            write_all(process.stdin, struct.pack("<I", len(binary)) + binary)
            check(read_exact(process.stdout, 2) == b"GO", "Peer failed admission.")
        write_all(process.stdin, layout(tensors, begin, end))
        check(read_exact(process.stdout, 2) == b"OK", "Worker did not initialize.")
        yield process
        process.stdin.close()
        check(process.wait(timeout=12) == 0, "Worker did not exit cleanly.")
    finally:
        process.stdin.close()
        if process.poll() is None:
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        process.stdout.close()


def write_all(pipe, payload):
    view = memoryview(payload)
    while view:
        sent = os.write(pipe.fileno(), view)
        check(sent > 0, "Short write.")
        view = view[sent:]


def generate(workers, peaks, country_token):
    import numpy as np
    # Raw completion of "The capital of <country> is". No chat template,
    # sampling, hidden prompt text or user-supplied data enters this fixture.
    prompt = [785, 6722, 315, country_token, 374]
    selected, scores, durations = [], [], []
    started = time.perf_counter()
    for position in range(len(prompt) + STEPS - 1):
        token = prompt[position] if position < len(prompt) else selected[-1]
        emit = position >= len(prompt)-1
        hidden = b""
        for number, worker in enumerate(workers):
            # Only the first stage (begin == 0) needs the token ID to look up embeddings.
            header = struct.pack("<III", position, emit, token) if number == 0 else struct.pack("<II", position, emit)
            write_all(worker.stdin, header + hidden)
            final = number == len(workers)-1 and emit
            frame = read_exact(worker.stdout, 4 + (SCORES_BYTES if final else HIDDEN_BYTES))
            peaks[number] = max(peaks[number], struct.unpack_from("<I", frame)[0])
            hidden = frame[4:]
        if emit:
            logits = np.frombuffer(hidden, dtype="<f4")
            check(np.isfinite(logits).all(), "Invalid logits.")
            selected.append(int(np.argmax(logits)))
            scores.append(hashlib.sha256(hidden).hexdigest())
            durations.append(time.perf_counter() - started)
    return dict(tokens=selected, score_digests=scores, first_seconds=round(durations[0], 6),
                elapsed_seconds=round(durations[-1], 6),
                decode_tokens_per_second=round((STEPS-1)/(durations[-1]-durations[0]), 4))


def benchmark(options, model, tensors, count, remote=None):
    starting = time.perf_counter()
    with ExitStack() as stack:
        workers = [stack.enter_context(start_worker(options, model, tensors, begin, end,
                    remote if begin == 18 else None)) for begin, end in partitions(count)]
        setup = time.perf_counter() - starting
        peaks = [0] * count
        generate(workers, peaks, PROMPTS["France"][0])  # One unmeasured warm-up.
        trials = {country: generate(workers, peaks, token)
                  for country, (token, _) in PROMPTS.items()}
    for country, trial in trials.items():
        check(trial["tokens"][0] == PROMPTS[country][1], f"Wrong first token for {country}.")
    return dict(workers=count, hosts=2 if remote else 1, remote_layers=[18, 19, 20] if remote else [],
                setup_seconds=round(setup, 4), trials=trials, peak_kibibytes=peaks,
                median_first_seconds=statistics.median(t["first_seconds"] for t in trials.values()),
                median_decode_tokens_per_second=statistics.median(
                    t["decode_tokens_per_second"] for t in trials.values()),
                end_to_end_tokens_per_second=round(len(trials)*STEPS /
                    sum(t["elapsed_seconds"] for t in trials.values()), 4))


def compare(reference, candidate):
    expected, actual = reference["trials"], candidate["trials"]
    check(set(expected) == set(actual) == set(PROMPTS), "Incomplete comparison.")
    for record in [*expected.values(), *actual.values()]:
        check(len(record["tokens"]) == len(record["score_digests"]) == STEPS,
              "Missing generation step.")
    return {field+"_equal": all(expected[key][field] == actual[key][field] for key in expected)
            for field in ("tokens", "score_digests")}


def main():
    from gguf import GGUFReader
    import numpy as np
    from importlib.metadata import version
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime", "worker", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--peer", help="Optional preverified Terry login, no default.")
    parser.add_argument("--identity", type=Path)
    args = parser.parse_args()
    check(not args.report.exists(), "Choose a new report path.")
    check("avx2" in Path("/proc/cpuinfo").read_text(), "Requires a Haswell-compatible processor.")
    model = args.runtime / "models/blobs" / ("sha256-" + MODEL)
    check(digest(model) == MODEL, "Unrecognized Qwen file.")
    for name, pin in LIBRARIES.items():
        check(digest(args.runtime / "lib/ollama" / name) == pin, "Unrecognized numerical library.")
    reader = GGUFReader(model)
    tensors = {t.name: t for t in reader.tensors}
    shards = [shard_description(tensors, model, *part) for part in partitions(12)]
    evidence = dict(stage="DemoLand", chain="PLANNED", model="qwen3:4b", weights=MODEL,
                    worker=digest(args.worker), libraries=LIBRARIES, gguf=version("gguf"),
                    numpy=np.__version__, shards=shards, runs={})
    for label, count, remote in [("single", 1, None), ("local_split", 12, None),
                                  ("two_hosts", 12, shards[6])]:
        if remote and not args.peer:
            break
        run = benchmark(args, model, tensors, count, remote)
        evidence["runs"][label] = run
        if label != "single":
            run.update(compare(evidence["runs"]["single"], run))
        print(label, run["median_first_seconds"], run["median_decode_tokens_per_second"],
              run.get("tokens_equal"), run.get("score_digests_equal"), flush=True)
        if label == "local_split":
            check(run["tokens_equal"] and run["score_digests_equal"], "Local split failed.")
    with args.report.open("x") as stream:
        json.dump(evidence, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print("Report digest", digest(args.report))
    check(all(r.get("tokens_equal", True) and r.get("score_digests_equal", True)
              for r in evidence["runs"].values()), "Mismatch. Inspect the saved report.")


if __name__ == "__main__":
    main()
