"""Offline tests for scripts/build-config-keys.py.

    python3 -I -m unittest discover -s skills/harbor-configure/tests -p 'test_*.py'
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "build-config-keys.py"

SPEC = {
    "swagger": "2.0",
    "definitions": {
        "Configurations": {
            "properties": {
                "read_only": {"type": "boolean", "description": "Read\nonly | mode"},
                "oidc_client_secret": {"type": "string", "description": "The secret"},
                "auth_mode": {"type": "string", "description": "The auth mode"},
            }
        },
        "ConfigurationsResponse": {
            "properties": {
                "read_only": {},
                "auth_mode": {},
                "scan_all_policy": {},
            }
        },
    },
}


class BuildConfigKeys(unittest.TestCase):
    def run_script(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_table_marks_write_only_keys(self):
        proc = self.run_script("-", "--source", "unit test", stdin=json.dumps(SPEC))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [line for line in proc.stdout.splitlines() if line.startswith("| `")]
        self.assertEqual(
            rows,
            [
                "| `auth_mode` | string |  | The auth mode |",
                "| `oidc_client_secret` | string | yes | The secret |",
                "| `read_only` | boolean |  | Read only \\| mode |",
            ],
        )
        self.assertIn("Source: unit test", proc.stdout)
        self.assertIn("`scan_all_policy`", proc.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "swagger.json"
            spec.write_text(json.dumps(SPEC), encoding="utf-8")
            table = Path(tmp) / "config-keys.md"
            table.write_text(self.run_script(str(spec)).stdout, encoding="utf-8")
            self.assertEqual(self.run_script(str(spec), "--check", str(table)).returncode, 0)
            table.write_text("edited\n", encoding="utf-8")
            self.assertEqual(self.run_script(str(spec), "--check", str(table)).returncode, 1)

    def test_check_ignores_the_source_label_unless_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "swagger.json"
            spec.write_text(json.dumps(SPEC), encoding="utf-8")
            table = Path(tmp) / "config-keys.md"
            table.write_text(self.run_script(str(spec), "--source", "label A").stdout, encoding="utf-8")
            self.assertEqual(self.run_script(str(spec), "--check", str(table)).returncode, 0)
            self.assertEqual(self.run_script(str(spec), "--source", "label B", "--check", str(table)).returncode, 1)

    def test_bad_input_exits_2(self):
        proc = self.run_script("-", stdin="{}")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Configurations", proc.stderr)
        only_put = {"definitions": {"Configurations": SPEC["definitions"]["Configurations"]}}
        proc = self.run_script("-", stdin=json.dumps(only_put))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("ConfigurationsResponse", proc.stderr)
        proc = self.run_script("/nonexistent/swagger.json")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
