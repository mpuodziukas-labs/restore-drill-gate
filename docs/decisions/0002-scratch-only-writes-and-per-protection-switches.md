# 0002 Write only inside the scratch directory, and give each protection its own switch

## Context

The drill copies a backup set and reads it back. A manifest is input from an untrusted set, so a crafted path could write outside the scratch directory, and a drill that damages the set would defeat its purpose. Separately, a test suite is only worth trusting if each protection is shown to matter.

## Choice

The drill refuses a scratch directory that overlaps the set or is not empty (`SCRATCH_UNSAFE`, nothing written) and refuses manifest paths that are absolute, hold `..` or resolve outside the set or scratch (`UNSAFE_PATH`). `tests/test_requirements.py::test_R11_nothing_written_outside_scratch` snapshots every file outside scratch before and after. Seven protections (`PROTECTIONS` in `drill.py`: sha, count, chain, mtime, zero, scratch, stale) can each be disabled. `mutants.py` disables each against a set only that protection catches and requires the verdict to change, with a control that must not change (`mutants killed 7/7`).

## Option turned down

Restoring in place or into a temporary directory the drill picks itself. Both are simpler to call, but a hostile manifest or a name clash could then touch the set or the host. The missing, extra and manifest checks have no switch and so have no mutant.

## Cost

The caller must supply an empty scratch directory outside the set. The seven switches are test hooks that sit in the production code path (the `disable` argument). A protection without a switch is not mutation-checked.
