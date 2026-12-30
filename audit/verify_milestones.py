#!/usr/bin/env python3
"""Validate the milestone DAG and trace, then replay each checkpoint.

Checkpoint scripts each build an isolated copy of the tree, so the
replay exercised here is the same one recorded in the trace file.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def acyclic(nodes, edges):
    graph = {node: [] for node in nodes}
    for source, target in edges:
        graph[source].append(target)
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

    return all(state.get(node, 0) != 0 or visit(node) for node in nodes)


def trace_ok(rows, node_ids):
    if {row.get("milestone_id") for row in rows} != set(node_ids):
        return False
    for row in rows:
        if not isinstance(row.get("timestamp"), str):
            return False
        if not row["timestamp"].endswith("Z"):
            return False
        if not isinstance(row.get("wait_ms"), (int, float)):
            return False
        if row["wait_ms"] <= 0:
            return False
        for field in ("input_tokens", "output_tokens"):
            if not isinstance(row.get(field), int) or row[field] < 0:
                return False
    return True


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text())
    nodes = [node["id"] for node in dag["nodes"]]
    edges = [tuple(edge) for edge in dag["edges"]]
    trace = [json.loads(line) for line in
             (ROOT / "milestones" / "trace.jsonl").read_text().splitlines()
             if line.strip()]
    checkpoints = []
    for node in dag["nodes"]:
        checkpoint_dir = ROOT / "milestones" / node["checkpoint_dir"]
        script = checkpoint_dir / "check.sh"
        executable = os.access(script, os.X_OK)
        shebang = script.read_text().splitlines()[0].startswith("#!")
        proc = subprocess.run(
            ["bash", str(script)], cwd=ROOT, capture_output=True,
            text=True, timeout=300)
        checkpoints.append({
            "milestone": node["id"],
            "checkpoint_dir": node["checkpoint_dir"],
            "script_executable": executable,
            "script_shebang": shebang,
            "replay_ok": proc.returncode == 0 and executable and shebang,
            "exit_code": proc.returncode,
        })
    report = {
        "dag_nodes": nodes,
        "dag_edges": [list(edge) for edge in edges],
        "dag_acyclic": acyclic(nodes, edges),
        "trace_rows": len(trace),
        "trace_fields_ok": trace_ok(trace, nodes),
        "checkpoints": checkpoints,
    }
    report["all_ok"] = (
        report["dag_acyclic"] and report["trace_fields_ok"]
        and all(item["replay_ok"] for item in checkpoints))
    (ROOT / "audit" / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n")
    print("dag_acyclic=%s trace_fields_ok=%s checkpoints=%s all_ok=%s" % (
        report["dag_acyclic"], report["trace_fields_ok"],
        [(item["milestone"], item["replay_ok"]) for item in checkpoints],
        report["all_ok"]))
    return 0 if report["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
