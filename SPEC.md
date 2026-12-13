# SPEC: restore-drill-gate

Problem, in one sentence: a backup that was never read back is a hope, not a control, so the drill restores a set into a scratch directory and fails closed on each way a real set goes wrong.

Audience: an engineer or reviewer who wants a backup check they can run offline and attack.

## Requirements (each is binary: pass or fail)

Verdict vocabulary: PASS, RED, STALE. Cause codes appear in the JSON `causes` list.

- R1 Every artifact is copied into the scratch dir, read back, and its sha256 compared with the manifest. All match and nothing else is wrong: PASS.
- R2 An artifact shorter than the manifest size with a different hash: RED, code TRUNCATED.
- R3 An artifact not shorter than its manifest size (same size or longer) whose sha256 differs: RED, code BYTE_MISMATCH.
- R4 An artifact listed in the manifest but absent from the set: RED, code MISSING.
- R5 A file in the set that the manifest does not list: RED, code EXTRA_ARTIFACT.
- R6 A delta whose base is not in the manifest, whose recorded base hash differs from the base entry, whose base was not restored, or whose chain loops: RED, code CHAIN_BROKEN, and the detail names the link as `delta -> base`.
- R7 Files written (manifest `written`) differs from files read back, with the gap not already explained by another cause: RED, code COUNT_MISMATCH, and the detail holds both counts.
- R8 A receipt (manifest `created` or its file mtime) or an artifact mtime more than 60 s after the drill clock: RED, code FUTURE_MTIME.
- R9 An empty set or a written count of zero is never PASS: RED, code EMPTY_SET. A PASS always has files_read of at least 1.
- R10 A receipt older than the max age (default 7 days) with nothing else wrong: STALE, code STALE_RECEIPT, never PASS. Any RED cause outranks STALE.
- R11 The drill writes only inside the scratch dir. A scratch dir that overlaps the set or is not empty: RED, code SCRATCH_UNSAFE, nothing written. A manifest path that is absolute, holds `..`, or resolves outside the set or scratch dir: RED, code UNSAFE_PATH, not restored. A test snapshots every file outside scratch before and after, for every case, and asserts no change.
- R12 `drill.py` prints a JSON object with keys verdict, files_written, files_read, causes. Each failure adds one cause object with keys code, artifact, detail. Exit code 0 PASS, 1 RED, 2 STALE. A malformed manifest (not JSON, wrong types, duplicate path, bad hash) is RED with MANIFEST_INVALID, never an exception.

## Out of scope

- Reading real storage, tape, object stores or networks. Applying a delta to its base. Encrypted sets. Repairing a set. Compression formats.

## Threat table

| Threat | Requirement |
|---|---|
| Silent corruption or partial write | `R2, R3` |
| Lost or unlisted files | `R4, R5` |
| Delta restore with no usable base | `R6` |
| Job claims more files than exist | `R7` |
| Clock skew or a doctored receipt | `R8, R10` |
| A job that backed up nothing and exited 0 | `R9` |
| A drill that damages the set or the host | `R11` |
| A manifest crafted to escape the scratch dir | `R11, R12` |

## Test and tooling map

- `tests/test_requirements.py`: at least one test per R, the number in the test name, plus hostile inputs (empty, wrong type, wrong encoding, repeated run, out of order manifest, directory in place of a file).
- `tests/test_mutants.py`: every protection switch changes the verdict on its own case, and does not change it on any other case.
- `tests/test_readme.py`: README Results equals the output of `evaluate.py`.
- `mutants.py`: prints `mutants killed K/K` and a control line.
- `evaluate.py`: prints the results table.

## RED record (tests written before any implementation, drill.py a stub that raises)

Last line of `python3 -m pytest -q` against the stub:

```
54 failed in 0.35s
```

## Steelman: the strongest case that this proves nothing

- Everything is synthetic and tiny, so a pass says the logic is right, not that any real backup system restores.
- The manifest is the root of trust, and whoever can rewrite the manifest and the files together passes every hash check.
- Checking bytes does not show the restored data is usable by the application that needs it.

## Pre-mortem: how this fails in front of a screener

- A reviewer asks what happens when the manifest is forged, and the answer is only the mtime and age checks, which are a narrow defense. The limitations section says so up front.
- A reviewer reads the mutant list and asks why a protection has no mutant. The missing, extra and manifest checks are always on and have no switch; every protection that has a switch has a mutant, and the cross check proves a switch only matters on its own case.
- A reviewer runs it on a platform where file times behave differently and the future-mtime cases flake. The tests set times explicitly and pin the drill clock, so they do not read the wall clock.

## Commands

| step | command | what it proves |
|---|---|---|
| oracle | `python3 evaluate.py` | the evaluator output matches the README results |
| tests | `make test` | the steps in the Makefile test target pass; it prints `need: pip install pytest` and exits 1 when pytest is missing |
| mutants | `make mutants` | exit 1 if any mutant survives or if fewer than 3 are defined |
| regen | `make regen` | nothing is generated, a cold clone stays clean |
| check | `make check` | every tracked python file compiles and SPEC.md exists |
