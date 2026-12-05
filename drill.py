"""Restore drill: read a backup set back into a scratch dir and prove it restores.

Verdicts: PASS, RED, STALE. Standard library only, offline.
"""
import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

SKEW = 60                 # seconds of clock skew tolerated before a mtime counts as future
MAX_AGE = 7 * 86400       # default max receipt age in seconds
PROTECTIONS = ("sha", "count", "chain", "mtime", "zero", "scratch", "stale")
HEX = set("0123456789abcdef")


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _valid(m):
    """Return an error string for a malformed manifest, else None."""
    if not isinstance(m, dict) or not _num(m.get("created")):
        return "manifest is not an object with a numeric created"
    w = m.get("written")
    if not isinstance(w, int) or isinstance(w, bool) or w < 0:
        return "written is not a non-negative integer"
    arts = m.get("artifacts")
    if not isinstance(arts, list):
        return "artifacts is not a list"
    seen = set()
    for a in arts:
        if not isinstance(a, dict) or not isinstance(a.get("path"), str) or not a["path"]:
            return "artifact without a non-empty string path"
        s = a.get("sha256")
        if not isinstance(s, str) or len(s) != 64 or set(s) - HEX:
            return f"{a['path']}: sha256 is not 64 lowercase hex"
        if not isinstance(a.get("size"), int) or isinstance(a["size"], bool) or a["size"] < 0:
            return f"{a['path']}: size is not a non-negative integer"
        if "base" in a and (not isinstance(a["base"], str) or not isinstance(a.get("base_sha256"), str)):
            return f"{a['path']}: base needs a string base and base_sha256"
        if a["path"] in seen:
            return f"duplicate path {a['path']}"
        seen.add(a["path"])
    return None


def _safe(rel, set_dir, scratch):
    """True when rel stays inside the set (source) and inside scratch (destination)."""
    p = Path(rel)
    if p.is_absolute() or any(part in ("", "..", ".") for part in rel.split("/")):
        return False
    try:
        src_ok = (set_dir / p).resolve().is_relative_to(set_dir.resolve())
        dst_ok = (scratch / p).resolve().is_relative_to(scratch.resolve())
    except (OSError, ValueError):
        return False
    return src_ok and dst_ok


def drill(set_dir, scratch, now=None, max_age=None, disable=()):
    now = time.time() if now is None else now
    max_age = MAX_AGE if max_age is None else max_age
    set_dir, scratch = Path(set_dir), Path(scratch)
    on = lambda k: k not in disable
    causes = []

    def add(code, artifact, detail):
        causes.append({"code": code, "artifact": artifact, "detail": detail})

    def out(verdict, written=0, read=0):
        return {"verdict": verdict, "files_written": written, "files_read": read, "causes": causes}

    try:
        m = json.loads((set_dir / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        add("MANIFEST_INVALID", "manifest.json", f"unreadable: {type(e).__name__}")
        return out("RED")
    err = _valid(m)
    if err:
        add("MANIFEST_INVALID", "manifest.json", err)
        return out("RED")
    arts, written = m["artifacts"], m["written"]

    if on("scratch"):
        s, d = scratch.resolve(), set_dir.resolve()
        if s == d or d in s.parents or s in d.parents:
            add("SCRATCH_UNSAFE", str(scratch.name), "scratch overlaps the backup set")
            return out("RED", written)
        if scratch.exists() and (not scratch.is_dir() or any(scratch.iterdir())):
            add("SCRATCH_UNSAFE", str(scratch.name), "scratch exists and is not an empty directory")
            return out("RED", written)

    if on("zero") and (written == 0 or not arts):
        add("EMPTY_SET", "manifest.json", "zero artifacts: zero is not proof")
        return out("RED", written)

    if on("mtime") and (m["created"] > now + SKEW or (set_dir / "manifest.json").stat().st_mtime > now + SKEW):
        add("FUTURE_MTIME", "manifest.json", "receipt is dated in the future (clock or tamper)")

    read = unexplained = 0
    restored = set()
    for a in arts:
        rel = a["path"]
        if on("scratch") and not _safe(rel, set_dir, scratch):
            add("UNSAFE_PATH", rel, "path escapes the set or scratch dir; not restored")
            unexplained += 1
            continue
        src, dst = set_dir / rel, scratch / rel
        if not src.is_file():
            add("MISSING", rel, "listed in the manifest but not in the set")
            unexplained += 1
            continue
        if on("mtime") and src.stat().st_mtime > now + SKEW:
            add("FUTURE_MTIME", rel, "artifact mtime is in the future (clock or tamper)")
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                for block in iter(lambda: fi.read(65536), b""):
                    fo.write(block)
            got = _sha(dst)
            size = dst.stat().st_size
        except OSError as e:
            add("UNREADABLE", rel, f"restore failed: {type(e).__name__}")
            unexplained += 1
            continue
        read += 1
        restored.add(rel)
        if on("sha") and got != a["sha256"]:
            if size < a["size"]:
                add("TRUNCATED", rel, f"read back {size} bytes, manifest says {a['size']}")
            else:
                add("BYTE_MISMATCH", rel, "read-back sha256 differs from the manifest")

    listed = {a["path"] for a in arts}
    for dirpath, _, names in os.walk(set_dir):
        for n in sorted(names):
            rel = (Path(dirpath) / n).relative_to(set_dir).as_posix()
            if rel != "manifest.json" and rel not in listed:
                add("EXTRA_ARTIFACT", rel, "present in the set but not in the manifest")

    if on("chain"):
        by, seen = {a["path"]: a for a in arts}, set()
        for a in arts:
            cur, path = a, [a["path"]]
            while "base" in cur:
                link = (cur["path"], cur["base"])
                if link in seen:
                    break
                seen.add(link)
                base = by.get(cur["base"])
                label = f"{link[0]} -> {link[1]}"
                if base is None:
                    add("CHAIN_BROKEN", cur["path"], f"{label}: base is not in the manifest")
                elif cur["base_sha256"] != base["sha256"]:
                    add("CHAIN_BROKEN", cur["path"], f"{label}: base hash does not match the base entry")
                elif base["path"] not in restored:
                    add("CHAIN_BROKEN", cur["path"], f"{label}: base was not restored")
                elif base["path"] in path:
                    add("CHAIN_BROKEN", cur["path"], f"{label}: chain loops back")
                else:
                    path.append(base["path"])
                    cur = base
                    continue
                break

    if on("count") and written != read + unexplained:
        add("COUNT_MISMATCH", "manifest.json", f"written {written}, read {read}")

    if causes:
        return out("RED", written, read)
    if on("stale") and now - m["created"] > max_age:
        add("STALE_RECEIPT", "manifest.json", f"receipt is {int(now - m['created'])} s old, max {int(max_age)} s")
        return out("STALE", written, read)
    return out("PASS", written, read)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Restore a backup set into a scratch dir and verify it.")
    ap.add_argument("set_dir")
    ap.add_argument("scratch", help="new or empty directory; the only place the drill writes")
    ap.add_argument("--max-age", type=float, default=None, help="receipt max age in seconds")
    ap.add_argument("--now", type=float, default=None, help="epoch seconds (tests pin the clock)")
    a = ap.parse_args(argv)
    v = drill(a.set_dir, a.scratch, now=a.now, max_age=a.max_age)
    print(json.dumps(v, indent=1, sort_keys=True))
    return {"PASS": 0, "RED": 1, "STALE": 2}[v["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
