"""Boot one disposable, networkless Linux guest on Terry, then verify its exit."""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from peer import check, command, health, quiet, service_group

UNIT = "helix-guest-trial.service"
BOOTED = "HELIX_GUEST_READY"
FINISHED = "HELIX_GUEST_POWERING_OFF"

# BusyBox is a static host binary copied into the guest's ephemeral boot archive.
# These commands execute in the guest only. No host drive is attached.
INIT = """#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo HELIX_GUEST_READY
/bin/busybox uname -r
echo HELIX_GUEST_POWERING_OFF
/bin/busybox poweroff -f
"""


def build_archive(scratch):
    (scratch / "bin").mkdir()
    (scratch / "dev").mkdir()
    busybox = scratch / "bin/busybox"
    busybox.write_bytes(Path("/usr/bin/busybox").read_bytes())
    busybox.chmod(0o755)
    init = scratch / "init"
    init.write_text(INIT)
    init.chmod(0o755)
    archive = scratch / "initramfs.cpio"
    with archive.open("xb") as stream:
        subprocess.run(["cpio", "--quiet", "-o", "-H", "newc", "--owner=0:0"],
                       cwd=scratch, input=b"bin\nbin/busybox\ndev\ninit\n",
                       stdout=stream, check=True, timeout=10)
    return archive


def guest_command(bundle, kernel, archive):
    share = bundle / "usr/share"
    return [str(bundle / "usr/bin/qemu-system-x86_64"),
            "-L", str(share / "qemu"), "-bios", str(share / "seabios/bios-256k.bin"),
            "-machine", "pc,accel=kvm", "-cpu", "host", "-smp", "1", "-m", "384M",
            "-no-user-config", "-nodefaults", "-no-reboot", "-display", "none",
            "-nic", "none", "-monitor", "none", "-serial", "stdio",
            "-kernel", str(kernel), "-initrd", str(archive),
            "-append", "console=ttyS0 quiet panic=-1 rdinit=/init"]


def boot(bundle, kernel):
    # The caller must start this script in a bounded, short-lived user unit.
    group_path = Path("/proc/self/cgroup").read_text().strip().split("::")[-1]
    limits = Path("/sys/fs/cgroup" + group_path)
    check(limits.name == UNIT, "Use the documented transient unit.")
    check(int((limits / "memory.max").read_text()) <= 768 * 2**20, "Missing memory cap.")
    check((limits / "memory.swap.max").read_text().strip() == "0", "Disable swap.")
    quota, period = (limits / "cpu.max").read_text().split()
    check(int(quota) <= int(period), "Missing processor cap.")
    check(os.access("/dev/kvm", os.R_OK | os.W_OK), "No virtualization access.")
    lock = (Path.home()/".local/share/helixctw-compute/d7e4f52/request.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    health()
    pid, group = service_group()
    from peer import counter
    before = counter(group / "cpu.stat", "usage_usec")
    time.sleep(2)
    previous = quiet(group, before, 2)

    with tempfile.TemporaryDirectory(prefix="helix-init-") as folder:
        archive = build_archive(Path(folder))
        environment = {"LD_LIBRARY_PATH": str(bundle / "usr/lib/x86_64-linux-gnu"),
                       "HOME": folder, "PATH": "/usr/bin:/bin"}
        start = updated = time.monotonic()
        with subprocess.Popen(guest_command(bundle, kernel, archive), env=environment,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace") as child:
            try:
                while True:
                    try:
                        output, _ = child.communicate(timeout=0.4)
                        break
                    except subprocess.TimeoutExpired:
                        now = time.monotonic()
                        check(now-start < 40, "Guest exceeded its deadline.")
                        previous = quiet(group, previous, now-updated)
                        updated = now
                        check(Path(f"/proc/{pid}").exists(), "Proof process stopped.")
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
            print(ascii(output[-700:]))
            check(child.returncode == 0 and BOOTED in output and FINISHED in output
                  and output.index(BOOTED) < output.index(FINISHED) and "Kernel panic" not in output,
                  "No clean guest completion.")
        print("Guest boot to exit in seconds", round(time.monotonic()-start, 3))
        print("Transient group peak bytes", (limits / "memory.peak").read_text().strip())
    check(not Path(folder).exists(), "Boot archive remains.")
    check(service_group()[0] == pid, "Proof process changed.")
    health()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--kernel", required=True, type=Path)
    parser.add_argument("--boot", action="store_true")
    options = parser.parse_args()
    bundle = options.bundle.resolve(strict=True)
    kernel = options.kernel.resolve(strict=True)
    check(kernel.parent == bundle / "boot" and kernel.is_file(), "Use the reviewed guest kernel.")
    check((bundle / "usr/bin/qemu-system-x86_64").is_file(), "Missing launcher.")
    print("Guest kernel digest", hashlib.sha256(kernel.read_bytes()).hexdigest(), flush=True)
    if options.boot:
        boot(bundle, kernel)


if __name__ == "__main__":
    main()
