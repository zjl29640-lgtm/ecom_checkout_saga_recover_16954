#!/usr/bin/env python3
"""Check the M1-M4 DAG is acyclic and replay each checkpoint: applying the
reference files named by a checkpoint to a fresh copy of the faulty
baseline must make that milestone's verifier tests pass."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def acyclic(nodes, edges):
    graph = {n: [] for n in nodes}
    for a, b in edges:
        graph[a].append(b)
    state = {}

    def visit(node):
        state[node] = 1
        for nxt in graph[node]:
            if state.get(nxt) == 1:
                return False
            if state.get(nxt, 0) == 0 and not visit(nxt):
                return False
        state[node] = 2
        return True

    return all(state.get(n, 0) != 0 or visit(n) for n in nodes)


def replay(checkpoint):
    with tempfile.TemporaryDirectory(prefix="ckpt16954_") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "audit"))
        for name in checkpoint["reference_files"]:
            shutil.copy(work / "solution" / "reference" / "app" / name,
                        work / "environment" / "app" / name)
        tests = checkpoint["tests"]
        if tests == ["ALL"]:
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
        elif tests == ["NOP_FAILS"]:
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
        else:
            cmd = [sys.executable, "-m", "unittest"] + [
                "tests.test_outputs.TestCheckoutSagaRecovery." + t
                for t in tests]
        proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True,
                              timeout=120)
        ok = proc.returncode != 0 if tests == ["NOP_FAILS"] \
            else proc.returncode == 0
        return {"milestone": checkpoint["milestone"], "replay_ok": ok,
                "exit_code": proc.returncode, "tests": tests}


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text())
    nodes = [n["id"] for n in dag["nodes"]]
    edges = [tuple(e) for e in dag["edges"]]
    trace = [json.loads(line) for line in
             (ROOT / "milestones" / "trace.jsonl").read_text().splitlines()
             if line.strip()]
    checkpoints = []
    for mid in ["m1", "m2", "m3", "m4"]:
        cp = json.loads((ROOT / "milestones" / "checkpoints" / mid
                         / "checkpoint.json").read_text())
        checkpoints.append(replay(cp))
    report = {
        "dag_nodes": nodes, "dag_edges": edges,
        "dag_acyclic": acyclic(nodes, edges),
        "trace_rows": len(trace),
        "trace_has_wait_and_tokens": all(
            "wait_ms" in r and "tokens" in r and "ts" in r for r in trace),
        "checkpoints": checkpoints,
    }
    report["all_ok"] = (report["dag_acyclic"]
                        and report["trace_has_wait_and_tokens"]
                        and all(c["replay_ok"] for c in checkpoints))
    (ROOT / "audit" / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n")
    print("dag_acyclic=%s checkpoints=%s all_ok=%s"
          % (report["dag_acyclic"],
             [(c["milestone"], c["replay_ok"]) for c in checkpoints],
             report["all_ok"]))
    return 0 if report["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
