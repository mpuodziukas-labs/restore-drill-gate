"""Mutation check: switch each protection off and assert the verdict changes.

Each protection is paired with one broken set it alone governs. A control (a good
set with each switch off in turn) must NOT change, so a vacuous comparison cannot pass.
"""
import sys
import tempfile

import make_fixtures as mf
from drill import PROTECTIONS, drill

MUTANTS = {
    "sha": "flip",
    "count": "count",
    "chain": "chain_hash",
    "mtime": "future_artifact",
    "zero": "empty",
    "scratch": "traversal",
    "stale": "stale",
}


def outcome(kind, disable=()):
    with tempfile.TemporaryDirectory() as tmp:
        set_dir, scratch, now = mf.make_case(kind, tmp, 1)
        v = drill(set_dir, scratch, now=now, disable=disable)
    return v["verdict"], [c["code"] for c in v["causes"]]


def run(table=None):
    table = MUTANTS if table is None else table
    lines, killed = [], 0
    for prot, kind in table.items():
        base, mutated = outcome(kind), outcome(kind, (prot,))
        dead = base[0] != "PASS" and base != mutated
        killed += dead
        lines.append(f"{'killed  ' if dead else 'SURVIVED'} {prot:8} on {kind:16} {base[0]} -> {mutated[0]}")
    control_ok = all(outcome("good", (p,)) == outcome("good") == ("PASS", []) for p in PROTECTIONS)
    lines.append(f"control (good set, each switch off in turn) survived: {'yes' if control_ok else 'NO'}")
    return killed, len(table), control_ok, lines


def cross_check():
    """Switches other than the one under test must leave that case's verdict alone."""
    bad = []
    for prot, kind in MUTANTS.items():
        base = outcome(kind)
        bad += [(prot, other) for other in PROTECTIONS if other != prot and outcome(kind, (other,)) != base]
    return bad


def main():
    killed, total, control_ok, lines = run()
    print("\n".join(lines))
    print(f"mutants killed {killed}/{total}")
    return 0 if killed == total and control_ok else 1


if __name__ == "__main__":
    sys.exit(main())
