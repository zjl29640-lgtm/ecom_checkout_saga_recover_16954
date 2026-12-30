#!/usr/bin/env python3
"""Run every milestone checkpoint script and record the trace.

Each checkpoint runs in its own isolated copy of the tree. The trace
row records the wall clock start, the measured elapsed time and the
byte counts of the checkpoint script and its captured output.
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text())
    rows = []
    for node in dag["nodes"]:
        milestone_id = node["id"]
        checkpoint_dir = ROOT / "milestones" / node["checkpoint_dir"]
        script = checkpoint_dir / "check.sh"
        started = datetime.now(timezone.utc)
        tick = time.monotonic()
        proc = subprocess.run(
            ["bash", str(script)], cwd=ROOT, capture_output=True,
            text=True, timeout=300)
        elapsed_ms = max(1, int(round((time.monotonic() - tick) * 1000)))
        output = proc.stdout + proc.stderr
        print("%s exit_code=%d wait_ms=%d" % (
            milestone_id, proc.returncode, elapsed_ms))
        if proc.returncode != 0:
            print(output[-4000:])
            return 1
        rows.append({
            "timestamp": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "wait_ms": elapsed_ms,
            "input_tokens": len(script.read_bytes()),
            "output_tokens": len(output.encode()),
            "milestone_id": milestone_id,
            "exit_code": proc.returncode,
        })
    trace_path = ROOT / "milestones" / "trace.jsonl"
    trace_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows))
    print("trace_rows=%d" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
