import json
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import make_fixtures as mf  # noqa: E402
from drill import drill  # noqa: E402


def run(kind, tmp_path, seed=1, **kw):
    set_dir, scratch, now = mf.make_case(kind, tmp_path, seed)
    return set_dir, scratch, drill(set_dir, scratch, now=now, **kw)


def codes(v):
    return [c["code"] for c in v["causes"]]


def snapshot(base, skip):
    """path -> (size, mtime_ns, content) for every file under base except under skip."""
    out = {}
    for dirpath, _, names in os.walk(base):
        for n in names:
            p = pathlib.Path(dirpath) / n
            if skip in p.parents:
                continue
            out[str(p)] = (p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes())
    return out


def test_R1_manifest_hash_readback_match_is_pass(tmp_path):
    _, _, v = run("good", tmp_path)
    assert v["verdict"] == "PASS" and v["causes"] == []
    assert v["files_written"] == v["files_read"] > 0


def test_R2_truncated_artifact_is_red(tmp_path):
    _, _, v = run("truncate", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["TRUNCATED"]
    assert v["causes"][0]["artifact"] == "full0.bin"


def test_R3_flipped_byte_is_red(tmp_path):
    _, _, v = run("flip", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["BYTE_MISMATCH"]
    assert v["causes"][0]["artifact"] == "full0.bin"


def test_R3_longer_artifact_is_red(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 1)
    p = pathlib.Path(set_dir) / "full0.bin"
    st = p.stat()
    p.write_bytes(p.read_bytes() + b"\x00")
    os.utime(p, (st.st_atime, st.st_mtime))
    v = drill(set_dir, scratch, now=now)
    assert v["verdict"] == "RED" and codes(v) == ["BYTE_MISMATCH"]
    assert v["causes"][0]["artifact"] == "full0.bin"


def test_R4_missing_artifact_is_red(tmp_path):
    _, _, v = run("missing", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["MISSING"]
    assert v["causes"][0]["artifact"] == "full1.bin"


def test_R5_extra_unlisted_artifact_is_red(tmp_path):
    _, _, v = run("extra", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["EXTRA_ARTIFACT"]
    assert v["causes"][0]["artifact"] == "extra.bin"


@pytest.mark.parametrize("kind", ["chain_unlisted", "chain_hash"])
def test_R6_broken_delta_chain_is_red_and_names_the_link(kind, tmp_path):
    _, _, v = run(kind, tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["CHAIN_BROKEN"]
    assert "delta1.bin -> " in v["causes"][0]["detail"]


def test_R6_chain_out_of_order_manifest_still_passes(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 3)
    m = mf.load_manifest(set_dir)
    m["artifacts"].reverse()
    mf.save_manifest(set_dir, m)
    mf.stamp(set_dir)
    assert drill(set_dir, scratch, now=now)["verdict"] == "PASS"


def test_R6_chain_cycle_is_red(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 1)
    m = mf.load_manifest(set_dir)
    by = {a["path"]: a for a in m["artifacts"]}
    by["delta0.bin"]["base"] = "delta1.bin"
    by["delta0.bin"]["base_sha256"] = by["delta1.bin"]["sha256"]
    mf.save_manifest(set_dir, m)
    mf.stamp(set_dir)
    v = drill(set_dir, scratch, now=now)
    assert v["verdict"] == "RED" and "CHAIN_BROKEN" in codes(v)


def test_R7_written_not_equal_read_is_red_with_both_counts(tmp_path):
    _, _, v = run("count", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["COUNT_MISMATCH"]
    assert v["files_written"] == v["files_read"] + 1
    assert f"written {v['files_written']}" in v["causes"][0]["detail"]
    assert f"read {v['files_read']}" in v["causes"][0]["detail"]


@pytest.mark.parametrize("kind", ["future_artifact", "future_receipt"])
def test_R8_future_mtime_is_red(kind, tmp_path):
    _, _, v = run(kind, tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["FUTURE_MTIME"]


def test_R8_mtime_within_skew_is_not_red(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 1)
    os.utime(set_dir / "full1.bin", (now + 30, now + 30))
    assert drill(set_dir, scratch, now=now)["verdict"] == "PASS"


def test_R9_empty_set_is_never_pass(tmp_path):
    _, _, v = run("empty", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["EMPTY_SET"]
    assert v["files_read"] == 0


def test_R9_every_pass_read_at_least_one_file(tmp_path):
    for seed in range(5):
        _, _, v = run("good", tmp_path / str(seed), seed)
        assert v["verdict"] == "PASS" and v["files_read"] >= 1


def test_R10_old_receipt_is_stale_not_green(tmp_path):
    _, _, v = run("stale", tmp_path)
    assert v["verdict"] == "STALE" and codes(v) == ["STALE_RECEIPT"]


def test_R10_age_boundary(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 1)
    age = now - mf.CREATED
    assert drill(set_dir, scratch, now=now, max_age=age)["verdict"] == "PASS"
    s2 = tmp_path / "again"
    assert drill(set_dir, s2, now=now, max_age=age - 1)["verdict"] == "STALE"


def test_R10_red_outranks_stale(tmp_path):
    set_dir, scratch, now = mf.make_case("flip", tmp_path, 1)
    v = drill(set_dir, scratch, now=now + 30 * mf.DAY)
    assert v["verdict"] == "RED" and codes(v) == ["BYTE_MISMATCH"]


@pytest.mark.parametrize("kind", ["good"] + sorted(mf.EXPECT))
def test_R11_nothing_written_outside_scratch(kind, tmp_path):
    set_dir, scratch, now = mf.make_case(kind, tmp_path, 2)
    before = snapshot(tmp_path, scratch)
    drill(set_dir, scratch, now=now)
    assert snapshot(tmp_path, scratch) == before
    if kind == "scratch_inside":
        assert not scratch.exists()


def test_R11_traversal_path_is_refused_and_escape_file_untouched(tmp_path):
    set_dir, scratch, v = run("traversal", tmp_path)
    assert codes(v) == ["UNSAFE_PATH"]
    assert not (scratch.parent / "escape.bin").exists()


def test_R11_nonempty_scratch_is_refused(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 1)
    assert drill(set_dir, scratch, now=now)["verdict"] == "PASS"
    v = drill(set_dir, scratch, now=now)
    assert v["verdict"] == "RED" and codes(v) == ["SCRATCH_UNSAFE"]


def test_R11_scratch_inside_set_is_refused(tmp_path):
    _, _, v = run("scratch_inside", tmp_path)
    assert v["verdict"] == "RED" and codes(v) == ["SCRATCH_UNSAFE"]


@pytest.mark.parametrize("bad", [
    "not json", "[]", "null", '{"created": 1}', '{"created": true, "written": 1, "artifacts": []}',
    '{"created": 1, "written": -1, "artifacts": [{"path": "a", "sha256": "x", "size": 1}]}',
    '{"created": 1, "written": 1, "artifacts": [{"path": "/etc/hosts", "sha256": "' + "0" * 64 + '", "size": 1}]}',
    '{"created": 1, "written": 2, "artifacts": [{"path": "a", "sha256": "' + "0" * 64 + '", "size": 1},'
    ' {"path": "a", "sha256": "' + "0" * 64 + '", "size": 1}]}',
    '{"created": 1, "written": 1, "artifacts": [{"path": "", "sha256": "' + "0" * 64 + '", "size": 1}]}',
    '{"created": 1, "written": 1, "artifacts": [{"path": 7, "sha256": "' + "0" * 64 + '", "size": 1}]}',
])
def test_R12_hostile_manifest_is_red_never_a_crash(bad, tmp_path):
    set_dir = tmp_path / "set"
    set_dir.mkdir()
    (set_dir / "manifest.json").write_text(bad, encoding="utf-8")
    v = drill(set_dir, tmp_path / "scratch", now=mf.NOW)
    assert v["verdict"] == "RED" and v["causes"]


def test_R12_manifest_not_utf8_and_missing_manifest_are_red(tmp_path):
    set_dir = tmp_path / "set"
    set_dir.mkdir()
    assert drill(set_dir, tmp_path / "s1", now=mf.NOW)["verdict"] == "RED"
    (set_dir / "manifest.json").write_bytes(b"\xff\xfe\x00bad")
    assert drill(set_dir, tmp_path / "s2", now=mf.NOW)["verdict"] == "RED"


def test_R12_artifact_that_is_a_directory_is_missing_not_a_crash(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path, 1)
    (set_dir / "full1.bin").rename(set_dir.parent / "moved_full1.bin")
    (set_dir / "full1.bin").mkdir()
    v = drill(set_dir, scratch, now=now)
    assert v["verdict"] == "RED" and "MISSING" in codes(v)


def cli(set_dir, scratch, now, *extra):
    p = subprocess.run([sys.executable, str(ROOT / "drill.py"), str(set_dir), str(scratch), "--now", str(now), *extra],
                       capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


def test_R12_cli_json_verdict_and_exit_codes(tmp_path):
    set_dir, scratch, now = mf.make_case("good", tmp_path / "g", 1)
    rc, out = cli(set_dir, scratch, now)
    assert rc == 0 and out["verdict"] == "PASS" and set(out) == {"verdict", "files_written", "files_read", "causes"}
    set_dir, scratch, now = mf.make_case("flip", tmp_path / "f", 1)
    rc, out = cli(set_dir, scratch, now)
    assert rc == 1 and out["verdict"] == "RED" and len(out["causes"]) == 1
    assert set(out["causes"][0]) == {"code", "artifact", "detail"}
    set_dir, scratch, now = mf.make_case("stale", tmp_path / "s", 1)
    rc, out = cli(set_dir, scratch, now)
    assert rc == 2 and out["verdict"] == "STALE"


def test_R12_one_cause_per_failure_for_every_single_defect(tmp_path):
    for i, kind in enumerate(sorted(mf.EXPECT)):
        _, _, v = run(kind, tmp_path / str(i), 1)
        assert codes(v) == [mf.EXPECT[kind]], kind
