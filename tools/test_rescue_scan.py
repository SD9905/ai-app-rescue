import json
import os
import shutil
import subprocess
import sys
import unittest
import uuid
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
SCANNER = TOOLS_DIR / "rescue_scan.py"


class ScannerTests(unittest.TestCase):
    def _make_repo(self) -> Path:
        # Let constrained environments point tests at a writable workspace dir.
        # We create the directory ourselves: tempfile's restrictive ACLs can be
        # unwritable inside Windows sandboxes.
        test_tmp = os.environ.get("RESCUE_SCAN_TEST_TMP")
        if test_tmp:
            Path(test_tmp).mkdir(parents=True, exist_ok=True)
            parent = Path(test_tmp)
        else:
            parent = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".")
        root = parent / f"rescue-scan-test-{uuid.uuid4().hex[:10]}"
        root.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / "src").mkdir()
        (root / "tests").mkdir()
        (root / ".github" / "workflows").mkdir(parents=True)
        (root / "package.json").write_text(
            json.dumps(
                {
                    "name": "demo",
                    "scripts": {"test": "node --test", "build": "vite build"},
                    "dependencies": {"react": "^19.0.0", "vite": "^7.0.0"},
                }
            ),
            encoding="utf-8",
        )
        (root / "package-lock.json").write_text("{}", encoding="utf-8")
        (root / "src" / "app.js").write_text("export const x = 1;\n// TODO: remove me\n", encoding="utf-8")
        (root / "tests" / "app.test.js").write_text("// test\n", encoding="utf-8")
        (root / ".github" / "workflows" / "ci.yml").write_text(
            "name: CI\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - uses: actions/checkout@v4\n      - run: npm install\n      - run: npm test\n",
            encoding="utf-8",
        )
        (root / "README.md").write_text("# Demo\n", encoding="utf-8")
        (root / ".gitignore").write_text(".env\nnode_modules/\n", encoding="utf-8")
        return root

    def test_clean_fixture_has_expected_signals(self):
        root = self._make_repo()
        proc = subprocess.run(
            [sys.executable, str(SCANNER), str(root)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertIn("# Rescue Triage —", out)
        self.assertIn("No high-priority signals found", out)
        self.assertIn("`npm install`", out)
        self.assertIn("`package.json`", out)
        self.assertIn("test file(s) detected", out)

    def test_json_and_redaction(self):
        root = self._make_repo()
        secret = "sk-" + "A" * 40
        (root / "src" / "leak.js").write_text(f'export const key = "{secret}";\n', encoding="utf-8")
        (root / ".env").write_text("OPENAI_API_KEY=" + secret + "\n", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(SCANNER), str(root), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(secret, proc.stdout)
        data = json.loads(proc.stdout)
        self.assertGreaterEqual(data["counts"]["high"], 1)
        messages = " ".join(f["message"] for f in data["findings"])
        self.assertIn("value redacted", messages)

    def test_missing_test_script_and_no_lockfile(self):
        root = self._make_repo()
        (root / "package.json").write_text(json.dumps({"name": "demo", "scripts": {}}), encoding="utf-8")
        (root / "package-lock.json").unlink()
        proc = subprocess.run(
            [sys.executable, str(SCANNER), str(root), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        messages = " ".join(f["message"] for f in data["findings"] if f["severity"] == "warn")
        self.assertIn("no `test` script", messages)
        self.assertIn("no JavaScript lockfile", messages)

    def test_bad_target_returns_2(self):
        proc = subprocess.run(
            [sys.executable, str(SCANNER), "/definitely/not/here"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
