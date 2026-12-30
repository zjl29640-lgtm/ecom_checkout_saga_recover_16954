#!/usr/bin/env python3
"""Summarise the isolated replay runs recorded by verify_all.sh."""
import difflib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    lines = []
    for label, name in (("nop", "nop_result.txt"),
                        ("oracle", "oracle_result.txt"),
                        ("alt", "alt_impl_result.txt")):
        text = (ROOT / "audit" / name).read_text().splitlines()
        ran = [line for line in text if line.startswith("Ran ")]
        tail = [line for line in text if line.startswith("exit_code=")]
        lines.append("%s %s %s" % (
            label, ran[-1] if ran else "ran unknown",
            tail[-1] if tail else "exit unknown"))
    reference = (ROOT / "solution" / "reference.patch").read_text()
    alternative = (ROOT / "solution" / "alt_impl.patch").read_text()
    lines.append("reference_patch_bytes=%d" % len(reference.encode()))
    lines.append("alt_patch_bytes=%d" % len(alternative.encode()))
    lines.append("patch_text_similarity=%.4f" % difflib.SequenceMatcher(
        None, reference, alternative).ratio())
    source = sorted((ROOT / "environment" / "app").glob("*.py"))
    lines.append("starting_source_files=%d" % len(source))
    lines.append("starting_source_bytes=%d"
                 % sum(path.stat().st_size for path in source))
    tests = sorted((ROOT / "tests").glob("*"))
    lines.append("test_bytes=%d" % sum(
        path.stat().st_size for path in tests if path.is_file()))
    lines.append(
        "isolated_replay=clean copies under temporary directories, "
        "starting tree, reference patch and alternative patch")
    (ROOT / "audit" / "replay_report.txt").write_text(
        "\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
