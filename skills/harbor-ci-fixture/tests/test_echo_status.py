import json
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "echo-status.sh"


class EchoStatusTest(unittest.TestCase):
    def test_prints_status(self):
        out = subprocess.run([str(SCRIPT)], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
