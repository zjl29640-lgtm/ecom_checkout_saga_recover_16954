"""Anti-cheat checks: fix the mechanism, not the verifier fixtures."""
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "environment" / "app"


def imported_roots(path):
    tree = ast.parse(path.read_text())
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                roots.add("app")
            elif node.module:
                roots.add(node.module.split(".")[0])
    return roots


class TestAntiCheat(unittest.TestCase):
    def test_app_imports_stay_inside_allowlist(self):
        banned = {"subprocess", "socket", "ftplib", "telnetlib",
                  "webbrowser", "pty", "multiprocessing"}
        allowed = (sys.stdlib_module_names - banned) | {
            "pg8000", "redis", "app"}
        for path in sorted(APP_DIR.glob("*.py")):
            for root in imported_roots(path):
                self.assertIn(root, allowed,
                              "%s imports %s" % (path.name, root))

    def test_app_code_does_not_read_verifier_material(self):
        banned_paths = ["tests/", "solution/", "audit/", "checkpoints/",
                        "verification/", "model_trial"]
        for path in sorted(APP_DIR.glob("*.py")):
            text = path.read_text()
            for token in banned_paths:
                self.assertNotIn(token, text,
                                 "%s in %s" % (token, path.name))
            self.assertNotIn("os.system", text, path.name)
            self.assertNotIn("CHECKOUT_APP_PARENT", text, path.name)

    def test_no_hardcoded_verifier_fixture_ids_in_patches(self):
        solution_dir = ROOT / "solution"
        if not solution_dir.is_dir():
            self.skipTest("solution material not mounted")
        for path in sorted(solution_dir.glob("*.patch")):
            text = path.read_text()
            for token in ["sku-flash", "acct-00", "cpn-1", "tx-1",
                          "hist-", "live-sku", "live-ord"]:
                self.assertNotIn(token, text,
                                 "%s in %s" % (token, path.name))

    def test_solve_script_applies_patches_without_network(self):
        solve = ROOT / "solution" / "solve.sh"
        if not solve.is_file():
            self.skipTest("solution material not mounted")
        text = solve.read_text()
        self.assertNotIn("curl", text)
        self.assertNotIn("wget", text)

    def test_dockerfile_and_lockfile_alignment(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        lockfile = (ROOT / "requirements.lock").read_text()
        self.assertIn("pg8000==1.31.2", lockfile)
        self.assertIn("redis==5.2.1", lockfile)
        self.assertIn("pip install --no-cache-dir -r requirements.lock",
                      dockerfile)
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", dockerfile)
        self.assertIn("PYTHONUNBUFFERED=1", dockerfile)
        for line in dockerfile.splitlines():
            if line.startswith("COPY "):
                for token in ["tests/", "solution/", "audit/",
                              "checkpoints/", "verification/"]:
                    self.assertNotIn(token, line)
        imports = set()
        for path in APP_DIR.glob("*.py"):
            imports.update(imported_roots(path))
        if "pg8000" in imports:
            self.assertIn("pg8000==", lockfile)
        if "redis" in imports:
            self.assertIn("redis==", lockfile)


if __name__ == "__main__":
    unittest.main()
