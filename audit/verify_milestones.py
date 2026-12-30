#!/usr/bin/env python3
"""Validate the milestone DAG and replay each checkpoint script.

Usage: python3 -B audit/verify_milestones.py [--out-dir DIR]
The report is written to the output directory when given, otherwise
to audit/milestones_report.json.
"""
import argparse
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text())
    nodes = [node["id"] for node in dag["nodes"]]
    edges = [tuple(edge) for edge in dag["edges"]]
    checkpoints = []
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for node in dag["nodes"]:
        checkpoint_dir = ROOT / "milestones" / node["checkpoint_dir"]
        script = checkpoint_dir / "verify.sh"
        executable = os.access(script, os.X_OK)
        text = script.read_text()
        shebang = text.splitlines()[0] == "#!/bin/sh"
        no_pipe_tail = "| tail" not in text
        proc = subprocess.run(
            ["sh", str(script)], cwd=ROOT, capture_output=True,
            text=True, timeout=300, env=env)
        checkpoints.append({
            "milestone": node["id"],
            "checkpoint_dir": node["checkpoint_dir"],
            "script_executable": executable,
            "script_shebang": shebang,
            "no_pipe_tail": no_pipe_tail,
            "replay_ok": (proc.returncode == 0 and executable
                          and shebang and no_pipe_tail),
            "exit_code": proc.returncode,
        })
        if proc.returncode != 0:
            print(proc.stdout[-3000:])
            print(proc.stderr[-3000:])
    report = {
        "dag_nodes": nodes,
        "dag_edges": [list(edge) for edge in edges],
        "dag_acyclic": acyclic(nodes, edges),
        "checkpoints": checkpoints,
    }
    report["all_ok"] = (
        report["dag_acyclic"]
        and all(item["replay_ok"] for item in checkpoints))
    out_dir = Path(args.out_dir) if args.out_dir else ROOT / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n")
    print("dag_acyclic=%s checkpoints=%s all_ok=%s" % (
        report["dag_acyclic"],
        [(item["milestone"], item["replay_ok"]) for item in checkpoints],
        report["all_ok"]))
    return 0 if report["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
