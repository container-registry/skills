"""Offline tests for scripts/build-endpoint-index.py.

    python3 -I -m unittest discover -s skills/harbor-api/tests -p 'test_*.py'
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "build-endpoint-index.py"

SPEC = {
    "swagger": "2.0",
    "basePath": "/api/v2.0",
    "paths": {
        "/projects": {
            "parameters": [{"name": "X-Request-Id", "in": "header"}],
            "post": {"tags": ["project"], "summary": "Create a | project", "operationId": "createProject"},
            "get": {"tags": ["project"], "summary": "List projects", "operationId": "listProjects"},
        },
        "/health": {"get": {"tags": ["health"], "summary": "Check\nhealth", "operationId": "getHealth"}},
        "/bare": {"get": {"summary": "No tag"}},
    },
}


class BuildEndpointIndex(unittest.TestCase):
    def run_script(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_builds_sorted_table_from_json_on_stdin(self):
        proc = self.run_script("-", "--source", "unit test", stdin=json.dumps(SPEC))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [line for line in proc.stdout.splitlines() if line.startswith("| ") and "`/" in line]
        self.assertEqual(
            rows,
            [
                "| health | GET | `/health` | Check health | `getHealth` |",
                "| project | GET | `/projects` | List projects | `listProjects` |",
                "| project | POST | `/projects` | Create a \\| project | `createProject` |",
                "| untagged | GET | `/bare` | No tag | `` |",
            ],
        )
        self.assertIn("Source: unit test", proc.stdout)
        self.assertIn("4 operations on 3 paths", proc.stdout)

    def test_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "swagger.json"
            spec.write_text(json.dumps(SPEC), encoding="utf-8")
            index = Path(tmp) / "endpoints.md"
            index.write_text(self.run_script(str(spec)).stdout, encoding="utf-8")
            self.assertEqual(self.run_script(str(spec), "--check", str(index)).returncode, 0)
            index.write_text(index.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
            self.assertEqual(self.run_script(str(spec), "--check", str(index)).returncode, 1)

    def test_check_ignores_the_source_label_unless_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = Path(tmp) / "swagger.json"
            spec.write_text(json.dumps(SPEC), encoding="utf-8")
            index = Path(tmp) / "endpoints.md"
            index.write_text(self.run_script(str(spec), "--source", "label A").stdout, encoding="utf-8")
            self.assertEqual(self.run_script(str(spec), "--check", str(index)).returncode, 0)
            self.assertEqual(self.run_script(str(spec), "--source", "label B", "--check", str(index)).returncode, 1)

    def test_bad_input_exits_2(self):
        proc = self.run_script("-", stdin="{}")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("paths", proc.stderr)
        proc = self.run_script("/nonexistent/swagger.json")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        proc = self.run_script("-", "--check", "/nonexistent/endpoints.md", stdin=json.dumps(SPEC))
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
