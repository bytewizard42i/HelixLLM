"""Supervised Terry adapter. Started through a pinned SSH login inside a transient unit."""
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def command(*args):
    return subprocess.check_output(args, text=True, timeout=5).strip()


def counter(path, key):
    for line in path.read_text().splitlines():
        if line.split()[0] == key:
            return int(line.split()[1])
    raise RuntimeError("Missing admission counter.")


def health():
    with urllib.request.urlopen("http://127.0.0.1:6300/ready", timeout=4) as response:
        check(response.status == 200, "Proof service is unavailable.")
    with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=4) as response:
        check(not json.load(response)["models"], "Local inference is in use.")


def service_group():
    pid = command("docker", "inspect", "--format", "{{.State.Pid}}", "pob-terry-proof-server-1")
    check(int(pid) > 1, "Proof service offline.")
    path = Path(f"/proc/{pid}/cgroup").read_text().strip().split("::")[-1]
    return pid, Path("/sys/fs/cgroup" + path)


def quiet(group, previous, elapsed):
    current = counter(group / "cpu.stat", "usage_usec")
    check(0 <= current - previous < max(20000, 75000 * elapsed), "Proof service busy.")
    check(int((group / "memory.current").read_text()) < 4 * 2**30, "Proof memory rising.")
    check(counter(Path("/proc/meminfo"), "MemAvailable:") > 12 * 2**20, "Insufficient headroom.")
    return current


def validate_peer(model, assignment, libraries, location):
    check((assignment["begin"], assignment["end"]) == (18, 21), "Unexpected layer assignment.")
    check("avx2" in Path("/proc/cpuinfo").read_text(), "Incompatible processor.")
    check(model.resolve() == model and model.is_file(), "Expected an existing model file.")
    check(command("findmnt", "-nr", "-T", str(model), "-o", "TARGET") == str(model.parents[4]),
          "Model volume is absent.")
    for name, expected in libraries.items():
        with (location / name).open("rb") as source:
            check(hashlib.file_digest(source, "sha256").hexdigest() == expected,
                  "Numerical library mismatch.")
    with model.open("rb") as source:
        source.seek(assignment["offset"])
        remaining = assignment["bytes"]
        fingerprint = hashlib.sha256()
        while remaining:
            block = source.read(min(2**20, remaining))
            check(block, "Incomplete shard.")
            fingerprint.update(block)
            remaining -= len(block)
        check(fingerprint.hexdigest() == assignment["digest"], "Terry shard mismatch.")


def main():
    assignment, worker_pin, libraries, weight_pin = sys.argv[1:]
    user = getpass.getuser()
    model = (Path("/media") / user / (user + "-media") / "HelixCTW/ollama/models/blobs"
             / ("sha256-" + weight_pin))
    location = Path("/opt/helix-ollama-0.40.25/lib/ollama")
    client = Path.home() / ".local/share/helixctw-compute/d7e4f52"
    # Share the supervised client's lock. A direct Ollama request can still race.
    lock = (client / "request.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    health()
    pid, group = service_group()
    group_file = Path("/proc/self/cgroup").read_text().strip().split("::")[-1]
    limits = Path("/sys/fs/cgroup" + group_file)
    check(int((limits / "memory.max").read_text()) <= 768 * 2**20, "Memory limit absent.")
    quota, period = (limits / "cpu.max").read_text().split()
    check(int(quota) <= int(period), "Processor quota absent.")
    check((limits / "memory.swap.max").read_text().strip() == "0", "Swap allowed.")
    before = counter(group / "cpu.stat", "usage_usec")
    time.sleep(2)
    quiet(group, before, 2)
    validate_peer(model, json.loads(assignment), json.loads(libraries), location)
    size, = struct.unpack("<I", sys.stdin.buffer.read(4))
    check(0 < size < 2**20, "Unexpected worker size.")
    binary = sys.stdin.buffer.read(size)
    check(hashlib.sha256(binary).hexdigest() == worker_pin, "Transfer mismatch.")
    # No persistent installation, network listener or model download.
    with tempfile.TemporaryDirectory(prefix="helix-qwen-") as scratch:
        executable = Path(scratch) / "worker"
        executable.write_bytes(binary)
        executable.chmod(0o700)
        previous = counter(group / "cpu.stat", "usage_usec")
        updated = time.monotonic()
        with subprocess.Popen([str(executable), str(model)],
                              env={"LD_LIBRARY_PATH": str(location)}) as child:
            try:
                sys.stdout.buffer.write(b"GO")
                sys.stdout.buffer.flush()
                while child.poll() is None:
                    time.sleep(0.4)
                    now = time.monotonic()
                    previous = quiet(group, previous, now - updated)
                    updated = now
                    check(Path(f"/proc/{pid}").exists(), "Proof process stopped.")
            finally:
                if child.poll() is None:
                    child.terminate()
            check(child.wait(timeout=3) == 0, "Peer execution stopped.")
    check(service_group()[0] == pid, "Proof process changed.")
    health()


if __name__ == "__main__":
    main()
