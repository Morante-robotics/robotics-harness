"""scripts/usage_report.py finds a project's sessions by where they worked, not by where they were opened."""
import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "usage_report.py"
spec = importlib.util.spec_from_file_location("usage_report", SCRIPT)
usage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage)


def test_a_session_opened_in_a_parent_folder_counts_and_a_namesake_does_not(tmp_path):
    def transcript(name, *folders):
        f = tmp_path / name
        f.write_text("".join(json.dumps({"type": "user", "cwd": c}, separators=(",", ":")) + "\n" for c in folders))
        return str(f)
    assert usage.worked_in(transcript("parent.jsonl", "/repos", "/repos/spider"), "/repos/spider")
    assert usage.worked_in(transcript("below.jsonl", "/repos/spider/cad/robot"), "/repos/spider")
    assert not usage.worked_in(transcript("other.jsonl", "/repos", "/repos/spider-two"), "/repos/spider")
