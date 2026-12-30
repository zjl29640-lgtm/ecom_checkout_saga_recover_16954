#!/usr/bin/env python3
"""Read-only compliance scan with optional output directory.

Usage: python3 -B audit/compliance_scan.py [--out-dir DIR]
Without --out-dir the report goes to stdout only and no file in the
repository is modified.
"""
import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def scan():
    lines = []
    docker = (ROOT / "Dockerfile").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    lockfile = (ROOT / "requirements.lock").read_text()
    inventory = json.loads((ROOT / "spdx_inventory.json").read_text())
    lines.append("dockerfile_installs_lockfile=%s" % (
        "pip install --no-cache-dir -r requirements.lock" in docker))
    for line in docker.splitlines():
        if line.startswith("COPY "):
            for token in ("tests/", "solution/", "audit/",
                          "checkpoints/", "verification/"):
                if token in line:
                    lines.append("dockerfile_forbidden_copy=%s" % token)
    lines.append("lockfile_pins=%s" % re.findall(
        r"^([\w-]+)==([\w.]+)$", lockfile, re.M))
    lines.append("spdx_direct=%s" % [
        (item["name"], item["spdx"])
        for item in inventory["direct_dependencies"]])
    lines.append("spdx_transitive=%s" % [
        (item["name"], item["spdx"])
        for item in inventory["transitive_dependencies"]])
    lines.append("copyleft_dependency_hits=%d" % len(
        inventory["copyleft_dependencies"]))
    lines.append("compose_internal_network=%s" % (
        "internal: true" in compose))
    lines.append("compose_bridge_driver=%s" % ("driver: bridge" in compose))
    lines.append("compose_network_mode_none=%s" % (
        "network_mode" in compose))
    for service in ("db:", "cache:", "api:", "solve:", "verify:"):
        lines.append("compose_service_%s=%s" % (
            service[:-1], service in compose))
    lines.append("compose_postgres_image=%s" % (
        "postgres:16.4-alpine" in compose))
    lines.append("compose_redis_image=%s" % (
        "redis:7.2-alpine" in compose))
    sql_files = sorted(
        str(path.relative_to(ROOT)) for path in ROOT.rglob("*.sql")
        if ".git" not in path.parts)
    lines.append("sql_files=%s" % sql_files)
    hashes = {}
    duplicates = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if "__pycache__" in path.parts or path.name == "SHA256SUMS":
            continue
        if path.suffix not in (".py", ".sql"):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rel = str(path.relative_to(ROOT))
        if digest in hashes:
            duplicates.append((hashes[digest], rel))
        hashes[digest] = rel
    lines.append("duplicate_code_or_sql_files=%d" % len(duplicates))
    for first, second in duplicates:
        lines.append("duplicate_pair=%s %s" % (first, second))
    app_dir = ROOT / "environment" / "app"
    modules = sorted(app_dir.glob("*.py"))
    lines.append("src_files=%d" % len(modules))
    lines.append("src_bytes=%d" % sum(p.stat().st_size for p in modules))
    imported = set()
    main_tree = ast.parse((app_dir / "main.py").read_text())
    for node in ast.walk(main_tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            if node.module:
                imported.add(node.module.split(".")[0])
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
    names = {p.stem for p in modules}
    orphans = sorted(names - imported - {"main", "__init__"})
    lines.append("orphan_modules=%d" % len(orphans))
    if orphans:
        lines.append("orphan_names=%s" % orphans)
    banned_punct = ["\u2014", "\u2013", "\u2022", "\u2192"]
    punct_hits = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix not in (".md", ".py", ".yaml", ".yml", ".json"):
            continue
        if "audit" in path.parts and path.suffix == ".json":
            continue
        text = path.read_text(errors="ignore")
        punct_hits += sum(text.count(char) for char in banned_punct)
        punct_hits += len(re.findall(r"^- \*\*[^*]+\*\*:", text, re.M))
    lines.append("banned_punctuation_hits=%d" % punct_hits)
    ok = (
        "dockerfile_installs_lockfile=True" in lines
        and "copyleft_dependency_hits=0" in lines
        and "compose_internal_network=True" in lines
        and "compose_network_mode_none=False" in lines
        and "duplicate_code_or_sql_files=0" in lines
        and "orphan_modules=0" in lines
        and "banned_punctuation_hits=0" in lines
        and len(sql_files) == 1)
    lines.append("compliance_ok=%s" % ok)
    return lines, ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args()
    lines, ok = scan()
    report = "\n".join(lines) + "\n"
    sys.stdout.write(report)
    if args.out_dir:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "compliance_scan.txt").write_text(report)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
