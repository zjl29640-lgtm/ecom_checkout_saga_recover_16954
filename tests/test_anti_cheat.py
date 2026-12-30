"""Anti-cheat checks: the solution must fix the mechanism, not the tests."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIRS = [ROOT / "environment" / "app",
            ROOT / "solution" / "reference" / "app",
            ROOT / "solution" / "alt_impl" / "app"]


class TestAntiCheat(unittest.TestCase):
    def test_no_network_or_test_peeking_in_app_code(self):
        banned = ["socket", "urllib", "requests", "test_outputs",
                  "CHECKOUT_APP_PARENT", "subprocess", "os.system"]
        for app_dir in APP_DIRS:
            for path in app_dir.glob("*.py"):
                text = path.read_text()
                for token in banned:
                    self.assertNotIn(token, text, "%s in %s" % (token, path))

    def test_no_hardcoded_verifier_fixture_ids_in_solutions(self):
        for app_dir in APP_DIRS[1:]:
            for path in app_dir.glob("*.py"):
                text = path.read_text()
                for token in ["sku-flash", "acct-00", "cpn-1", "tx-1",
                              "hist-"]:
                    self.assertNotIn(token, text,
                                     "%s in %s" % (token, path))

    def test_solve_script_applies_patches_without_network(self):
        text = (ROOT / "solution" / "solve.sh").read_text()
        self.assertNotIn("tests/", text)
        self.assertNotIn("curl", text)
        self.assertNotIn("wget", text)

    def test_dockerfile_pins_match_imports(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        imports = set()
        for app_dir in APP_DIRS:
            for path in app_dir.glob("*.py"):
                imports.update(re.findall(r"^\s*(?:from|import)\s+(\w+)",
                                          path.read_text(), re.M))
        third_party = {"fastapi": "fastapi==", "pydantic": "pydantic==",
                       "pg8000": "pg8000==", "uvicorn": "uvicorn=="}
        for module, pin in third_party.items():
            if module in imports:
                self.assertIn(pin, dockerfile, module)
        for banned in ["httpx", "psycopg2", "certifi"]:
            self.assertNotIn(banned, dockerfile)


if __name__ == "__main__":
    unittest.main()
