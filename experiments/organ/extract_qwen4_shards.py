#!/usr/bin/env python3
"""
Extract Qwen4-35B-A3B (qwen4exp) into 3 physics-optimal physical shards:
  - qwen4-ngram.bin   : per_layer_token_embd.weight ONLY (~13.11 GiB, zero matmul!)
  - qwen4-shard-0.bin : token_embd + layers [0, 14)       (~7.1 GiB)
  - qwen4-shard-1.bin : layers [14, 41) + output + hc     (~13.4 GiB)

Pure streaming byte copy — uses almost zero RAM and never alters Terry's Ollama blob.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

OLLAMA_ROOT = Path("/media/j5i/j5i-media/HelixCTW/ollama/models")
OUT_DIR = Path("/media/j5i/j5i-media/HelixCTW/organ-qwen4")
SPLIT_LAYER = 14
ALIGNMENT = 32

BINFO = {0: (1, 4), 1: (1, 2), 6: (32, 22), 12: (256, 144), 14: (256, 210), 30: (1, 2)}
SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


def read_str(f) -> str:
    return f.read(struct.unpack("<Q", f.read(8))[0]).decode("utf-8", "replace")


def skip_val(f, t: int) -> None:
    if t == 8:
        f.seek(struct.unpack("<Q", f.read(8))[0], 1)
    elif t == 9:
        et, cnt = struct.unpack("<IQ", f.read(12))
        if et in SIZES:
            f.seek(SIZES[et] * cnt, 1)
        else:
            for _ in range(cnt):
                skip_val(f, et)
    else:
        f.seek(SIZES[t], 1)


def tensor_nbytes(dims: tuple[int, ...], dt: int) -> int:
    ne = 1
    for d in dims:
        ne *= d
    bs, bb = BINFO[dt]
    if ne % bs != 0:
        raise ValueError(f"Unaligned element count {ne} for dtype {dt}")
    return (ne // bs) * bb


def target_shard(name: str) -> str:
    if name == "per_layer_token_embd.weight":
        return "qwen4-ngram"
    if name == "token_embd.weight":
        return "qwen4-shard-0"
    if name.startswith("blk."):
        layer = int(name.split(".")[1])
        return "qwen4-shard-0" if layer < SPLIT_LAYER else "qwen4-shard-1"
    return "qwen4-shard-1"


def main() -> int:
    man_path = OLLAMA_ROOT / "manifests/registry.ollama.ai/library/qwen4/latest"
    man = json.loads(man_path.read_text())
    model_layer = [l for l in man["layers"] if l["mediaType"].endswith(".model")][0]
    blob = OLLAMA_ROOT / "blobs" / model_layer["digest"].replace(":", "-")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    tensors = []
    with blob.open("rb") as f:
        magic, ver, n_tensors, n_kv = struct.unpack("<4sIQQ", f.read(24))
        if magic != b"GGUF":
            raise ValueError(f"Bad GGUF magic: {magic!r}")
        for _ in range(n_kv):
            read_str(f)
            skip_val(f, struct.unpack("<I", f.read(4))[0])
        for _ in range(n_tensors):
            name = read_str(f)
            nd = struct.unpack("<I", f.read(4))[0]
            dims = struct.unpack(f"<{nd}Q", f.read(8 * nd))
            dt, off = struct.unpack("<IQ", f.read(12))
            tensors.append((name, dims, dt, off, tensor_nbytes(dims, dt)))
        data_start = (f.tell() + ALIGNMENT - 1) // ALIGNMENT * ALIGNMENT

    groups: dict[str, list] = {"qwen4-ngram": [], "qwen4-shard-0": [], "qwen4-shard-1": []}
    for rec in tensors:
        groups[target_shard(rec[0])].append(rec)

    chunk = 16 * 1024 * 1024
    summary = {"model": "qwen4:latest", "architecture": "qwen4exp", "split_layer": SPLIT_LAYER, "shards": {}}
    with blob.open("rb") as src:
        for shard_name, items in groups.items():
            bin_path = OUT_DIR / f"{shard_name}.bin"
            hdr_path = OUT_DIR / f"{shard_name}.bin.hdr"
            index = []
            cursor = 0
            with bin_path.open("wb") as dst:
                for name, dims, dt, rel_off, nbytes in items:
                    src.seek(data_start + rel_off)
                    rem = nbytes
                    while rem > 0:
                        buf = src.read(min(chunk, rem))
                        if not buf:
                            raise RuntimeError(f"Short read on {name}")
                        dst.write(buf)
                        rem -= len(buf)
                    index.append({"name": name, "dims": list(dims), "dtype": dt, "offset": cursor, "bytes": nbytes})
                    cursor += nbytes
            hdr_path.write_text(json.dumps({"shard": shard_name, "total_bytes": cursor, "tensors": index}, indent=2) + "\n")
            summary["shards"][shard_name] = {"tensor_count": len(index), "size_bytes": cursor, "size_gib": round(cursor / 1024**3, 3)}
            print(f"WROTE {shard_name}.bin: {cursor / 1024**3:.3f} GiB ({len(index)} tensors)", flush=True)

    (OUT_DIR / "manifest.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("ALL_3_QWEN4_SHARDS_EXTRACTED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
