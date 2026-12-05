"""Seeded corpus of good and broken synthetic sets. Prints N/N per group."""
import tempfile

import make_fixtures as mf
from drill import drill

SEEDS = range(10)
GOOD_SEEDS = range(20)


def _case(kind, seed):
    with tempfile.TemporaryDirectory() as tmp:
        set_dir, scratch, now = mf.make_case(kind, tmp, seed)
        return drill(set_dir, scratch, now=now)


def groups():
    rows = []
    ok = 0
    for s in GOOD_SEEDS:
        v = _case("good", s)
        ok += v["verdict"] == "PASS" and not v["causes"] and v["files_read"] > 0
    rows.append(("good sets pass", ok, len(GOOD_SEEDS)))
    for kind, code in mf.EXPECT.items():
        want = "STALE" if kind == "stale" else "RED"
        n = 0
        for s in SEEDS:
            v = _case(kind, s)
            n += v["verdict"] == want and [c["code"] for c in v["causes"]] == [code]
        rows.append((f"{kind} reported as {code}", n, len(SEEDS)))
    return rows


def results():
    lines = ["| group | result |", "|---|---|"]
    lines += [f"| {g} | {c}/{t} |" for g, c, t in groups()]
    return "\n".join(lines)


if __name__ == "__main__":
    print(results())
