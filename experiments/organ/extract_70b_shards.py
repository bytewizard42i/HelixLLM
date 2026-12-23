#!/usr/bin/env python3
"""Extract 3 physics-optimal fat shards from llama3.3:70b GGUF (pure stdlib).

Runs directly on Terry (where the 42 GB blob lives on Crucial X9).
Produces standalone 4-byte-aligned shard files + binary layout headers:
  - shard-0.bin (Penelope): layers [0, 12)  + rope_freqs + token_embd  (~6.4 GiB)
  - shard-1.bin (Chuck):    layers [12, 56) + rope_freqs               (~21.6 GiB)
  - shard-2.bin (Terry):    layers [56, 80) + rope_freqs + output_norm + output (~12.6 GiB)
"""
import hashlib
import json
from pathlib import Path
import struct
import sys

BLOB = Path("/media/j5i/j5i-media/HelixCTW/ollama/models/blobs/sha256-4824460d29f2058aaf6e1118a63a7a197a09bed509f0e7d4e2efb1ee273b447d")
OUT_DIR = Path("/media/j5i/j5i-media/HelixCTW/organ-70b-shards")
ORDER = ("attn_norm", "attn_q", "attn_k", "attn_v", "attn_output", "ffn_norm", "ffn_gate", "ffn_up", "ffn_down")
GGML_BITS = {0: 32, 12: 4, 13: 5, 14: 6}  # F32, Q4_K, Q5_K, Q6_K
BLOCK_BYTES = {0: 4, 12: 144, 13: 176, 14: 210}
BLOCK_ELEMS = {0: 1, 12: 256, 13: 256, 14: 256}

STAGES = [
    ("penelope", 0, 12, "shard-0.bin"),
    ("chuck", 12, 56, "shard-1.bin"),
    ("terry", 56, 80, "shard-2.bin"),
]


def parse_gguf_tensors(path: Path) -> tuple[int, dict[str, tuple[int, int, int]]]:
    """Return (data_offset_base, {name: (abs_offset, n_bytes, bits)})."""
    with path.open("rb") as f:
        magic, ver, n_tensors, n_kv = struct.unpack("<4sIQQ", f.read(24))
        assert magic == b"GGUF" and ver == 3

        def read_str():
            (n,) = struct.unpack("<Q", f.read(8))
            return f.read(n).decode("utf-8")

        def skip_val(t):
            if t in (0, 1, 7): f.read(1)
            elif t in (2, 3): f.read(2)
            elif t in (4, 5, 6): f.read(4)
            elif t in (10, 11, 12): f.read(8)
            elif t == 8:
                (n,) = struct.unpack("<Q", f.read(8)); f.read(n)
            elif t == 9:
                et, n = struct.unpack("<IQ", f.read(12))
                for _ in range(n): skip_val(et)
            else:
                raise ValueError(f"Unknown GGUF kv type {t}")

        for _ in range(n_kv):
            read_str()
            (t,) = struct.unpack("<I", f.read(4))
            skip_val(t)

        raw = {}
        for _ in range(n_tensors):
            name = read_str()
            (nd,) = struct.unpack("<I", f.read(4))
            dims = struct.unpack(f"<{nd}Q", f.read(8 * nd))
            ttype, off = struct.unpack("<IQ", f.read(12))
            if ttype in GGML_BITS:
                n_elems = 1
                for d in dims: n_elems *= d
                n_bytes = (n_elems // BLOCK_ELEMS[ttype]) * BLOCK_BYTES[ttype]
                raw[name] = (off, n_bytes, GGML_BITS[ttype])
        pos = f.tell()
        # GGUF default alignment is 32 bytes.
        data_base = ((pos + 31) // 32) * 32
    return data_base, {k: (data_base + off, nb, bits) for k, (off, nb, bits) in raw.items()}


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data_base, tensors = parse_gguf_tensors(BLOB)
    print(f"Parsed {len(tensors)} tensors (data_base={data_base})", flush=True)

    metas = []
    for host, begin, end, fname in STAGES:
        names = ["rope_freqs.weight"]
        names += [f"blk.{n}.{part}.weight" for n in range(begin, end) for part in ORDER]
        if begin == 0:
            names.append("token_embd.weight")
        if end == 80:
            names += ["output_norm.weight", "output.weight"]

        out_path = OUT_DIR / fname
        hdr_path = OUT_DIR / f"{fname}.hdr"
        header = bytearray(struct.pack("<II", begin, end))
        cursor = 0
        sha = hashlib.sha256()

        with BLOB.open("rb") as src, out_path.open("wb") as dst:
            for name in names:
                off, n_bytes, bits = tensors[name]
                pad = (4 - (cursor % 4)) % 4
                if pad:
                    z = b"\x00" * pad
                    dst.write(z); sha.update(z); cursor += pad
                header.extend(struct.pack("<QI", cursor, bits))
                src.seek(off)
                rem = n_bytes
                while rem:
                    chunk = src.read(min(8 * 1024 * 1024, rem))
                    assert chunk, f"Short read on {name}"
                    dst.write(chunk); sha.update(chunk); rem -= len(chunk)
                cursor += n_bytes

        hdr_path.write_bytes(header)
        meta = {
            "host": host, "file": fname, "layers": [begin, end],
            "bytes": cursor, "gib": round(cursor / (1024**3), 2),
            "sha256": sha.hexdigest(), "tensors": len(names),
        }
        metas.append(meta)
        print(f"WROTE {fname} ({host}): layers=[{begin},{end}) {meta['gib']} GiB sha256={meta['sha256'][:16]}...", flush=True)

    (OUT_DIR / "manifest.json").write_text(json.dumps(metas, indent=2) + "\n")
    print("ALL_3_70B_SHARDS_EXTRACTED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
