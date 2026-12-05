import pathlib
import sys

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import evaluate  # noqa: E402


def test_readme_results_match_evaluate_output_exactly():
    readme = (ROOT / "README.md").read_text()
    assert evaluate.results() in readme, "README results drifted from evaluate.py"


def test_evaluate_every_group_is_all_caught():
    for group, caught, total in evaluate.groups():
        assert total > 0, group
        assert caught == total, group
