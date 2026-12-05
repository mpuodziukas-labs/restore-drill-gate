"""Seeded synthetic backup sets. Nothing here is real data.

A set is a directory holding manifest.json plus the artifact files it lists.
Every mtime is pinned to CREATED so no test depends on the wall clock.
"""
import hashlib
import json
import os
import random
from pathlib import Path

NOW = 1_800_000_000
CREATED = NOW - 3600
DAY = 86400

# kind -> cause code the drill must report
EXPECT = {
    "truncate": "TRUNCATED",
    "flip": "BYTE_MISMATCH",
    "missing": "MISSING",
    "extra": "EXTRA_ARTIFACT",
    "chain_unlisted": "CHAIN_BROKEN",
    "chain_hash": "CHAIN_BROKEN",
    "count": "COUNT_MISMATCH",
    "future_artifact": "FUTURE_MTIME",
    "future_receipt": "FUTURE_MTIME",
    "empty": "EMPTY_SET",
    "stale": "STALE_RECEIPT",
    "traversal": "UNSAFE_PATH",
    "scratch_inside": "SCRATCH_UNSAFE",
}


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def load_manifest(root):
    return json.loads((Path(root) / "manifest.json").read_text(encoding="utf-8"))


def save_manifest(root, manifest):
    (Path(root) / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=1), encoding="utf-8")


def stamp(root, when=CREATED):
    for p in Path(root).iterdir():
        if p.is_file():
            os.utime(p, (when, when))


def build_set(root, seed, n_full=2, n_delta=2):
    """Write a good set: n_full full artifacts, then a delta chain on the first one."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    arts = []

    def put(name, size, base=None):
        data = rng.randbytes(size)
        (root / name).write_bytes(data)
        entry = {"path": name, "sha256": _digest(data), "size": size}
        if base is not None:
            entry["base"] = base["path"]
            entry["base_sha256"] = base["sha256"]
        arts.append(entry)
        return entry

    fulls = [put(f"full{i}.bin", rng.randint(200, 2000)) for i in range(n_full)]
    base = fulls[0] if fulls else None
    for i in range(n_delta if base else 0):
        base = put(f"delta{i}.bin", rng.randint(50, 500), base)
    save_manifest(root, {"created": CREATED, "written": len(arts), "artifacts": arts})
    stamp(root)
    return load_manifest(root)


def break_set(root, kind):
    """Apply exactly one defect of the named kind to a good set (n_full>=2, n_delta>=2)."""
    root = Path(root)
    m = load_manifest(root)
    if kind == "truncate":
        p = root / "full0.bin"
        data = p.read_bytes()
        p.write_bytes(data[: len(data) // 2])
    elif kind == "flip":
        p = root / "full0.bin"
        data = bytearray(p.read_bytes())
        data[0] ^= 0x01
        p.write_bytes(bytes(data))
    elif kind == "missing":
        (root / "full1.bin").rename(root.parent / "moved_full1.bin")
    elif kind == "extra":
        (root / "extra.bin").write_bytes(b"unlisted")
    elif kind == "chain_unlisted":
        for a in m["artifacts"]:
            if a["path"] == "delta1.bin":
                a["base"] = "ghost.bin"
        save_manifest(root, m)
    elif kind == "chain_hash":
        for a in m["artifacts"]:
            if a["path"] == "delta1.bin":
                a["base_sha256"] = "0" * 64
        save_manifest(root, m)
    elif kind == "count":
        m["written"] += 1
        save_manifest(root, m)
    elif kind == "future_artifact":
        os.utime(root / "full1.bin", (NOW + DAY, NOW + DAY))
        return
    elif kind == "future_receipt":
        m["created"] = NOW + DAY
        save_manifest(root, m)
        os.utime(root / "manifest.json", (NOW + DAY, NOW + DAY))
        return
    elif kind == "traversal":
        data = b"escape payload"
        (root.parent / "escape.bin").write_bytes(data)
        m["artifacts"].append({"path": "../escape.bin", "sha256": _digest(data), "size": len(data)})
        m["written"] += 1
        save_manifest(root, m)
    elif kind in ("stale", "scratch_inside"):
        return
    else:
        raise ValueError(kind)
    stamp(root)


def make_case(kind, tmp, seed):
    """Return (set_dir, scratch, now) for one case inside tmp. kind 'good' is a clean set."""
    tmp = Path(tmp)
    set_dir = tmp / "a" / "set"
    scratch = tmp / "b" / "scratch"
    if kind == "empty":
        build_set(set_dir, seed, n_full=0, n_delta=0)
    else:
        build_set(set_dir, seed, n_full=2 + seed % 3, n_delta=2 + seed % 2)
        if kind != "good":
            break_set(set_dir, kind)
    now = NOW + 30 * DAY if kind == "stale" else NOW
    if kind == "scratch_inside":
        scratch = set_dir / "inside"
    return set_dir, scratch, now
