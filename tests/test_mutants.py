import pathlib
import sys

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import mutants  # noqa: E402


def test_every_protection_mutant_is_killed_and_control_survives():
    killed, total, control_ok, _ = mutants.run()
    assert total == len(mutants.MUTANTS) > 0
    assert killed == total
    assert control_ok


def test_mutant_check_is_not_vacuous_each_switch_only_matters_on_its_own_case():
    # disabling a protection that is not the one under test must leave the verdict alone
    assert mutants.cross_check() == []


def test_mutant_check_detects_a_dead_switch():
    # a mutant list pointing at a case the protection does not govern must report a survivor
    killed, total, _, _ = mutants.run(table={"sha": "count"})
    assert killed == 0 and total == 1
