# restore-drill-gate

Shows: a backup set is read back into a scratch directory. Every artifact is checked by sha256. A delta chain is walked from its base. The number of files read must equal the number written. It fails closed on each way a restore breaks. Run it in 60 seconds: `python3 evaluate.py`

<!-- if-then:begin sha=b92b6e2f -->
Fails a restore drill when a restored file does not match its manifest.

| if | then | expect |
|---|---|---|
| you want to see a planted truncated backup turn the drill RED with exit 1 | run `bash scripts/planted-demo.sh` | exit 1, last lines below |

```text
 ],
 "files_read": 6,
 "files_written": 6,
 "verdict": "RED"
}
```

| caught | limit |
|---|---|
| verdict RED; cause TRUNCATED on full0.bin; read back size is short of the manifest size; files_read 6 and files_written 6 | Checks a directory only; a forger who rewrites the manifest and the files together passes the hash check. |

Exit 1 here is the gate holding this repo's own planted cases. It does not grade any other result.
<!-- if-then:end -->

## Problem

A backup job that exits 0 tells you a copy was attempted. It does not tell you the copy can be read or that it is the same bytes. It does not tell you the delta chain has its base, or that anything was copied at all. A team that trusts the exit code finds out on the day of the restore.

## Quickstart

```sh
make test
```

`make selftest` runs the planted-bug check: each planted bug must make the tests fail.

## Run it (60 seconds)

```
python3 -m pip install --require-hashes -r requirements-dev.txt
python3 evaluate.py
python3 mutants.py
python3 -m pytest -q
python3 drill.py <set-dir> <new-empty-scratch-dir>
```

`drill.py` prints a JSON verdict with one cause per failure and exits 0 for PASS, 1 for RED, 2 for STALE. It writes only inside the scratch directory you name. The standard library is all it needs.

## What a set looks like

A set is a directory holding `manifest.json` and the artifact files it lists. The manifest records `created` and `written` (how many files the backup claims to have written). Per artifact it records `path`, `sha256`, `size`, and for a delta `base` and `base_sha256`. Specification: `SPEC.md`.

## Results

| group | result |
|---|---|
| good sets pass | 20/20 |
| truncate reported as TRUNCATED | 10/10 |
| flip reported as BYTE_MISMATCH | 10/10 |
| missing reported as MISSING | 10/10 |
| extra reported as EXTRA_ARTIFACT | 10/10 |
| chain_unlisted reported as CHAIN_BROKEN | 10/10 |
| chain_hash reported as CHAIN_BROKEN | 10/10 |
| count reported as COUNT_MISMATCH | 10/10 |
| future_artifact reported as FUTURE_MTIME | 10/10 |
| future_receipt reported as FUTURE_MTIME | 10/10 |
| empty reported as EMPTY_SET | 10/10 |
| stale reported as STALE_RECEIPT | 10/10 |
| traversal reported as UNSAFE_PATH | 10/10 |
| scratch_inside reported as SCRATCH_UNSAFE | 10/10 |

That table is the exact output of `python3 evaluate.py`. A test fails when this README and the program disagree. Each broken group holds one defect per set. It passes only when the verdict is RED (STALE for the stale group) with exactly one cause, the expected one.

## Mutation check

`python3 mutants.py` switches off each protection in turn (sha check, count check, chain check, mtime check, zero guard, scratch guard, stale check) . Each time it uses a set that only that protection catches, and asserts the verdict changes. A control run with a good set must not change. The last line it prints is `mutants killed 7/7`. The test suite (`python3 -m pytest -q`) reports 54 passed.

## Design risks and failure modes

`SPEC.md`.

## Prior art

- restic `check --read-data`: reads back repository data and verifies it against stored hashes.
- BorgBackup `borg check`: verifies repository and archive consistency, with an optional full data check.
- Veeam SureBackup: boots backed-up virtual machines in an isolated lab to confirm they restore.

What this adds: a small offline drill that restores a set into a scratch directory. It returns PASS, RED or STALE with a named cause for each failure, including empty sets, broken delta chains and a count mismatch.

## Failure modes

Limits first: this checks a directory of synthetic files, not real storage. A forger who rewrites the manifest and the files together passes the hash check.

| How this breaks | How the repo notices | What it does not catch |
|---|---|---|
| An artifact is truncated or has a flipped byte | `tests/test_requirements.py::test_R2_truncated_artifact_is_red` and `test_R3_flipped_byte_is_red`; the sha mutant in `make mutants` | A manifest rewritten together with the files |
| The job backed up nothing and exited 0 | `tests/test_requirements.py::test_R9_empty_set_is_never_pass` | Real storage state, which the drill never reads |
| A delta has no usable base | `tests/test_requirements.py::test_R6_broken_delta_chain_is_red_and_names_the_link` and `test_R6_chain_cycle_is_red` | Whether the delta applies to its base: deltas are opaque bytes |
| The receipt is old or dated in the future | `tests/test_requirements.py::test_R10_old_receipt_is_stale_not_green` and `test_R8_future_mtime_is_red` | A wrong clock on the machine running the drill |
| A manifest path points outside the scratch directory | `tests/test_requirements.py::test_R11_traversal_path_is_refused_and_escape_file_untouched` | Anything beyond the path checks in `_safe` |

## Honesty Statement

All data is synthetic, generated by `make_fixtures.py` from fixed seeds. Nothing here is a real backup, a real system or client data. The drill is a small reference implementation of the checks, not a backup product, and it does not read any real storage. Every number in the Results table is printed by `evaluate.py`.

## Limitations

- It checks a directory that holds the set. It does not talk to tape, object storage or a cloud service.
- sha256 shows the bytes match the manifest. It cannot prove the manifest itself was honest; a forger who rewrites both passes the hash check. The future-dated mtime and receipt age checks narrow that, they do not close it.
- A passing restore of the files is not proof that the application can start from them.
- The mtime check relies on the clock of the machine running the drill.
- Delta artifacts are treated as opaque bytes with a declared base. The drill does not apply a delta to its base.
- Not a substitute for a restore test of the real system on a schedule.

## Related controls (mapping, not certification)

| Framework | Reference | What this repo exercises |
|---|---|---|
| ISO/IEC 27001:2022 | A.8.13 Information backup | A backup is tested by restoring it, not by trusting the job exit code |
| NIST CSF 2.0 | RC.RP Recovery plan execution | A restore is executed and judged by a pass or fail verdict |
| NIST CSF 2.0 | PR.DS Data security | Integrity of stored data is checked by hash, and tampering signals are refused |

This is a mapping of one check to the headings above. It is not an audit, an attestation or a claim of compliance.

## License

MIT, see `LICENSE`.

Requirements: Python 3, pytest
