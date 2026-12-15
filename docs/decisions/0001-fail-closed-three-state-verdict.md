# 0001 Three verdicts, and anything doubtful is never PASS

## Context

A backup job that exits 0 only says a copy was attempted. The drill has to say whether the set can be read back, and a reader will act on the exit code.

## Choice

`drill.py` returns PASS, RED or STALE with exit codes 0, 1 and 2, and a list of cause objects. Doubt resolves away from PASS: an empty set or a written count of zero is RED (`EMPTY_SET`), a malformed manifest is RED (`MANIFEST_INVALID`) and not an exception, and an old receipt with nothing else wrong is STALE, not PASS. Any RED cause outranks STALE. Tests: `tests/test_requirements.py::test_R9_empty_set_is_never_pass`, `test_R10_old_receipt_is_stale_not_green` and `test_R10_red_outranks_stale`.

## Option turned down

A two-state PASS or FAIL. A stale receipt would have to be one or the other, and calling it PASS is the failure the drill exists to catch, while calling it FAIL hides that the data may be fine and the proof is old.

## Cost

Callers must handle a third exit code. The 7-day default age and the 60 s clock skew (`MAX_AGE` and `SKEW` in `drill.py`) are chosen values, not measured ones, and the mtime and age checks rely on the clock of the machine running the drill.
