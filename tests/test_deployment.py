"""Exercise the same entry points a new operator or agent will use."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_clean_checkout(tmp_path):
    target = tmp_path / "研究 workspace"
    for folder in ("scripts", "state", "data", "output"):
        shutil.copytree(ROOT / folder, target / folder, ignore=shutil.ignore_patterns("__pycache__", "snapshots"))

    def run(name, *args, success=True):
        p = subprocess.run([sys.executable, "-B", str(target / "scripts" / (name + ".py")), *args],
                           cwd=tmp_path, text=True, capture_output=True,
                           env={"PATH": os.environ["PATH"], "PYTHONUTF8": "1"})
        assert (p.returncode == 0) == success, (p.stdout, p.stderr)
        return json.loads(p.stdout)

    def snapshot():
        return {p: p.read_bytes() for p in target.rglob("*") if p.is_file()}

    before = snapshot()
    check = run("verify_system")
    assert check["integrity"] == "PASS" and check["case_count"] == 2
    assert run("research_tick", "--compact")["status"] == "analyzed"
    result = run("research_cycle", "--brief")
    assert result["input_hash"] == check["input_hash"]
    load, power = result["results"]
    assert load["analysis"]["target"]["base"] == 9600
    assert load["analysis"]["verdict"] == "assumption_sensitive"
    assert 83 < load["analysis"]["sensitivity"][0]["break_even"] < 84
    assert power.get("analysis") is None and power["evidence_assessment"]
    assert run("watch_due")["due"]
    assert run("forecast_review")["total"] == 0
    assert snapshot() == before
    assert run("research_cycle", "--apply")["changed"]
    assert (target / "output/research-current.md").is_file()
    assert not run("research_cycle", "--apply")["changed"]
    assert len(run("research_cycle", "--review")["results"]) == 2
    (target / "data/demo/site.json").write_text("{}")
    assert run("verify_system", success=False)["integrity"] == "FAIL"
    assert run("research_cycle", "--brief", success=False)["status"] == "blocked_evidence"
