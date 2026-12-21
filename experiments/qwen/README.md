# Repeat the Qwen3 comparison

This is a single-model laboratory for Ubuntu on x86-64. The public [twelve-node experiment plan](../../docs/TWELVE_NODE_COMPUTE.md) explains the scope and results. All paths below are relative to the HelixCTW repository root unless stated otherwise.

## Verify the evidence without running inference

Use Python 3.11 or 3.12. No models, network, wallet or extra packages are needed for these commands.

```bash
cd experiments/qwen
python3 -B verify.py
python3 -B -m unittest -v
```

The verifier checks the exact [report](two-host-report.json) bytes against the recorded fingerprint. It recomputes coverage, token equality, score digest equality and timing arithmetic. A separately supplied report has no pinned fingerprint and gets consistency checks only. A person who can change both the report and the verifier can change the expected fingerprint. Compare against an independently obtained commitment before relying on either.

## Run locally

Start in the repository root in a fresh shell. Use the existing isolated Linux Ollama 0.40.25 distribution and the pinned [Qwen3 model](../../docs/COMPUTE.md). The model and numerical libraries are never downloaded by the runner. Linux on both machines must support the Haswell instruction set. This test uses internal numerical library functions with a fixed binary interface. Use only the checked release. A different release requires review, new reference results and new pins. Keep executable and model directories under the operator's control.

```bash
cd experiments/qwen
runtime="$HOME/.cache/helixctw-compute/ollama-v0.40.25"
lab="$(mktemp -d)"
python3 -m venv "$lab/venv"
"$lab/venv/bin/python" -m pip install 'gguf==0.19.0' 'numpy==2.4.5'
g++ -std=c++17 -O3 -ffp-contract=off -Wall -Wextra -Werror worker.cpp \
  -L"$runtime/lib/ollama" -l:libggml-cpu-haswell.so -l:libggml-base.so.1 -o "$lab/worker"
export OPENBLAS_NUM_THREADS=1
"$lab/venv/bin/python" -B compare.py --runtime "$runtime" --worker "$lab/worker" \
  --report "$lab/local.json"
python3 -B verify.py "$lab/local.json"
```

The worker implements sequential Qwen3 decoding using the original quantized weights and the numerical kernels shipped with Ollama. It uses per-head normalization, rotary position encoding, grouped attention, a local key and value cache and the tied embedding table. Frames have a maximum of 32 positions. The program is specific to three raw, synthetic completions. There is no chat template, sampling, training, model conversion or external prompt input. Never use it as a service for untrusted requests.

The baseline reads the same file as the split run. Every worker maps the model file read-only. Only its assigned layers are traversed. The first worker reads input embedding rows, and the final worker also scores the vocabulary with that table. The remote host already has a full copy of the model. A memory map is not a confidentiality boundary or evidence of sharded storage.

## Repeat the two-host trial by explicit arrangement

Use the variables from the local run. This command reruns both local cases before opening a remote connection. Set `HELIX_PEER` and `HELIX_IDENTITY` to the existing authorized login and private key path in the local shell. Never put keys in Git. A verified host entry must already exist. Confirm an idle proving window with the operator first. The client is specific to the supervised Terry installation, its proof container, mounted model directory, user service manager and local request lock.

```bash
"$lab/venv/bin/python" -B compare.py --runtime "$runtime" --worker "$lab/worker" \
  --report "$lab/paired.json" --peer "${HELIX_PEER:?set authorized login}" \
  --identity "${HELIX_IDENTITY:?set key path}"
python3 -B verify.py "$lab/paired.json"
```

The client runs [peer.py](peer.py) through SSH (Secure Shell) with host verification enabled. The remote account must trust the reviewed code and sender. The temporary compiled program is authenticated by the connection and compared with the sender's digest. This provides transfer integrity, without independent certification of the program. The peer reads its own copies of layers 18, 19 and 20, verifies their bytes, then returns intermediate values. Each frame to an intermediate stage carries position and a scoring flag (token IDs go only to stage zero). Intermediate activations can still reveal inputs. Restrict this to public fixtures.

The transient unit caps processor time at one core, memory at 768 mebibytes, swap at zero and runtime at 180 seconds. The adapter checks the service and the installed proof container before and after the run, samples load while the worker runs and shares the supervised inference lock. It cannot predict a new proof request. No job is replayed automatically. After a failure, check both the proof service and `systemctl --user show helix-qwen-trial.service -p ActiveState` before rescheduling. A lost connection may leave a short-lived unit until the deadline. Keep the standalone Ollama service on loopback.

## Boot a disposable guest for an isolation check

This is a separate test on Terry. It has no network, disk, model, identity keys or application data. It exercises a single cold boot and a clean shutdown. The previous test bundle has been removed. If repeating, use a trusted, operator-reviewed Ubuntu package source and a fresh private temporary folder. The exact kernel from the recorded trial may age out. Review any replacement before use.

On Ubuntu 24.04 with hardware virtualization, a writable `/dev/kvm`, static BusyBox and `cpio`, run from a reviewed copy of this experiment directory. The commands unpack packages locally and do not install a service. Verify available package versions and the launcher prerequisites before starting.

```bash
source_dir="$PWD"
scratch="$(mktemp -d)"
cd "$scratch"
mkdir extracted
apt-get download qemu-system-x86 qemu-system-data seabios linux-image-6.8.0-155-generic \
  libaio1t64 libdaxctl1 libndctl6 libpmem1 librdmacm1t64 libslirp0 liburing2 libfdt1
for package in ./*.deb; do dpkg-deb -x "$package" extracted || exit 1; done
root="$scratch/extracted"
kernel="$root/boot/vmlinuz-6.8.0-155-generic"
LD_LIBRARY_PATH="$root/usr/lib/x86_64-linux-gnu" "$root/usr/bin/qemu-system-x86_64" --version
python3 -B "$source_dir/guest.py" --bundle "$root" --kernel "$kernel"
```

With approval to boot **one** guest and a quiet proof service, use the same shell.

```bash
systemd-run --user --pipe --wait --quiet --collect --unit=helix-guest-trial.service \
  -p RuntimeMaxSec=60s -p MemoryMax=768M -p MemorySwapMax=0 -p CPUQuota=100% \
  -p Nice=15 -p NoNewPrivileges=yes -p TasksMax=24 \
  /usr/bin/python3 -B "$source_dir/guest.py" --bundle "$root" --kernel "$kernel" --boot
systemctl --user show helix-guest-trial.service -p ActiveState -p LoadState -p Result
cd "$source_dir"
printf 'Review the temporary package directory before cleanup: %s\n' "$scratch"
```

Check for both guest markers, power down, a zero exit and an inactive unit. A timeout is a failure. The guest boot archive is temporary. The caller owns the extracted packages and should remove only the verified trial directory after confirming shutdown. No machine autostart setting is needed. This example provides no long-lived background monitor.

References include [QEMU invocation](https://www.qemu.org/docs/master/system/invocation.html), [transient services](https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html), [virtualization lifecycle](https://www.libvirt.org/manpages/virsh.html), the [Qwen3 implementation](https://github.com/huggingface/transformers/blob/main/src/transformers/models/qwen3/modeling_qwen3.py) and the [numerical kernel interfaces](https://github.com/ggml-org/llama.cpp/blob/master/ggml/src/ggml-cpu/quants.h).
