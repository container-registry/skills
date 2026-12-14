"""Offline tests for scripts/wif-token.sh.

curl is replaced by a stub on PATH that serves fixture files, so nothing
touches the network. Run from the repository root:

    python3 -I -m unittest discover -s skills/harbor-workload-identity-federation/tests -p 'test_*.py'
"""

import base64
import json
import os
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "wif-token.sh"

CURL_STUB = """#!/usr/bin/env bash
# Serves $FIXTURES/<name>.json for the URL in the last argument. The config
# read from stdin and the arguments are kept for the tests to inspect.
cat > "$FIXTURES/curl-config"
echo "$*" >> "$FIXTURES/curl-args"
if [ -f "$FIXTURES/tls-failure" ]; then
  echo "curl: (60) SSL certificate problem: unable to get local issuer certificate" >&2
  exit 60
fi
url="${!#}"
case "$url" in
  *"/trusted-issuers?q="*) name=project-issuers ;;
  *"/trusted-issuers?"*) name=issuers ;;
  */trusted-issuers/*/claims) name=claims ;;
  */robots/*) name=robot ;;
  *) exit 7 ;;
esac
[ -f "$FIXTURES/$name.json" ] || exit 7
cat "$FIXTURES/$name.json"
"""

ISSUER = "https://issuer.example.test"


def b64(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def make_token(**claims):
    payload = {
        "iss": ISSUER,
        "aud": ["harbor.example.test"],
        "sub": "system:serviceaccount:apps:puller",
        "exp": int(time.time()) + 600,
        "kubernetes.io": {"namespace": "apps", "serviceaccount": {"name": "puller"}},
        "groups": ["dev", "ops"],
        "project_id": 12345678,
    }
    payload.update(claims)
    return f'{b64({"alg": "RS256", "kid": "k1"})}.{b64(payload)}.c2ln'


class WifTokenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.fixtures = root / "fixtures"
        self.fixtures.mkdir()
        bindir = root / "bin"
        bindir.mkdir()
        stub = bindir / "curl"
        stub.write_text(CURL_STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.env = {
            "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
            "FIXTURES": str(self.fixtures),
            "HARBOR_URL": "https://harbor.example.test",
            "HARBOR_USER": "tester",
            "HARBOR_PASS": "not-a-real-password",
        }
        self.fixture("issuers", [
            {"id": 3, "name": "cluster", "issuer": ISSUER, "audience": "harbor.example.test"},
            {"id": 4, "name": "other-aud", "issuer": ISSUER, "audience": "elsewhere"},
        ])
        self.fixture("robot", {"id": 7, "name": "robot$puller", "level": "system",
                               "disable": False, "expires_at": -1})

    def fixture(self, name, data):
        (self.fixtures / f"{name}.json").write_text(json.dumps(data))

    def run_script(self, command, token, env=None):
        proc = subprocess.run(
            ["bash", str(SCRIPT), command], input=token, text=True,
            capture_output=True, env=env or self.env, check=False,
        )
        return proc

    def diagnose(self, token):
        proc = self.run_script("diagnose", token)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_decode(self):
        proc = self.run_script("decode", make_token())
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "decoded")
        self.assertEqual(out["header"]["kid"], "k1")
        self.assertEqual(out["payload"]["sub"], "system:serviceaccount:apps:puller")

    def test_decode_malformed(self):
        out = json.loads(self.run_script("decode", "not-a-token").stdout)
        self.assertEqual(out["status"], "token_malformed")

    def test_token_never_printed(self):
        token = make_token()
        proc = self.run_script("diagnose", token)
        self.assertNotIn(token, proc.stdout + proc.stderr)
        self.assertNotIn("not-a-real-password", proc.stdout + proc.stderr)

    def test_robot_match_with_nested_and_array_rules(self):
        self.fixture("claims", [
            {"claim_path": "sub", "value": "system:serviceaccount:apps:puller", "robot_id": 7},
            {"claim_path": "kubernetes.io.namespace", "value": "apps", "robot_id": 7},
            {"claim_path": "groups", "value": "ops", "robot_id": 7},
            {"claim_path": "project_id", "value": "12345678", "robot_id": 7},
        ])
        out = self.diagnose(make_token())
        self.assertEqual(out["status"], "robot_match")
        self.assertEqual(out["robot"]["name"], "robot$puller")
        self.assertEqual(out["trusted_issuer"]["id"], 3)

    def test_most_rules_wins_then_lowest_id(self):
        self.fixture("claims", [
            {"claim_path": "sub", "value": "system:serviceaccount:apps:puller", "robot_id": 5},
            {"claim_path": "sub", "value": "system:serviceaccount:apps:puller", "robot_id": 9},
            {"claim_path": "kubernetes.io.namespace", "value": "apps", "robot_id": 9},
            {"claim_path": "kubernetes.io.namespace", "value": "apps", "robot_id": 6},
        ])
        self.fixture("robot", {"errors": [{"message": "forbidden"}]})
        out = self.diagnose(make_token())
        self.assertEqual(out["status"], "robot_match")
        self.assertEqual(out["robot"], {"id": 9})
        self.assertEqual(out["other_matching_robots"], [5, 6])

    def test_no_robot_match_reports_failed_rule(self):
        self.fixture("claims", [
            {"claim_path": "sub", "value": "system:serviceaccount:apps:*", "robot_id": 7},
        ])
        out = self.diagnose(make_token())
        self.assertEqual(out["status"], "no_robot_match")
        failed = out["robots"][0]["failed"][0]
        self.assertEqual(failed["claim_path"], "sub")
        self.assertEqual(failed["token_has"], ["system:serviceaccount:apps:puller"])

    def test_issuer_rule_without_robot_id_blocks(self):
        self.fixture("claims", [
            {"claim_path": "sub", "value": "system:serviceaccount:apps:puller", "robot_id": 7},
            {"claim_path": "kubernetes.io.namespace", "value": "prod", "robot_id": None},
        ])
        out = self.diagnose(make_token())
        self.assertEqual(out["status"], "issuer_rule_mismatch")
        self.assertEqual(out["failed_issuer_rules"][0]["value"], "prod")

    def test_no_trusted_issuer_lists_other_audiences(self):
        out = self.diagnose(make_token(aud="harbor.example.test:443"))
        self.assertEqual(out["status"], "no_trusted_issuer")
        self.assertEqual(sorted(i["id"] for i in out["same_issuer_other_audience"]), [3, 4])

    def test_trailing_slash_issuer_does_not_match(self):
        out = self.diagnose(make_token(iss=ISSUER + "/"))
        self.assertEqual(out["status"], "no_trusted_issuer")
        self.assertEqual(out["same_issuer_other_audience"], [])

    def test_missing_exp_is_malformed_not_expired(self):
        token = make_token()
        head, payload, sig = token.split(".")
        claims = {"iss": ISSUER, "aud": "harbor.example.test", "sub": "s"}
        out = self.diagnose(f"{head}.{b64(claims)}.{sig}")
        self.assertEqual(out["status"], "token_malformed")
        self.assertIn("exp", out["detail"])

    def test_missing_kid_is_malformed(self):
        _, payload, sig = make_token().split(".")
        out = self.diagnose(f'{b64({"alg": "RS256"})}.{payload}.{sig}')
        self.assertEqual(out["status"], "token_malformed")
        self.assertIn("kid", out["detail"])

    def test_password_is_escaped_for_curl_config(self):
        env = dict(self.env, HARBOR_PASS='pa"ss\\word')
        self.fixture("claims", [])
        self.run_script("diagnose", make_token(), env=env)
        config = (self.fixtures / "curl-config").read_text()
        self.assertEqual(config, 'user = "tester:pa\\"ss\\\\word"\n')

    def test_curl_ignores_curlrc_and_only_reads(self):
        self.fixture("claims", [
            {"claim_path": "sub", "value": "system:serviceaccount:apps:puller", "robot_id": 7},
        ])
        self.diagnose(make_token())
        for line in (self.fixtures / "curl-args").read_text().splitlines():
            self.assertTrue(line.startswith("-q "), line)
            self.assertNotIn("-X", line.split())
            self.assertNotIn("--data-binary", line.split())

    def test_expired(self):
        out = self.diagnose(make_token(exp=int(time.time()) - 3600))
        self.assertEqual(out["status"], "token_expired")

    def test_api_error_carries_harbor_message(self):
        self.fixture("issuers", {"errors": [{"code": "UNAUTHORIZED", "message": "unauthorized"}]})
        out = self.diagnose(make_token())
        self.assertEqual(out["status"], "api_error")
        self.assertEqual(out["detail"], "unauthorized")

    def test_curl_failure_reason_is_reported(self):
        (self.fixtures / "tls-failure").write_text("")
        out = self.diagnose(make_token())
        self.assertEqual(out["status"], "api_error")
        self.assertIn("SSL certificate problem", out["detail"])
        self.assertNotIn("not-a-real-password", json.dumps(out))

    def test_project_issuer_found(self):
        self.fixture("issuers", [])
        self.fixture("project-issuers", [
            {"id": 8, "name": "proj", "issuer": ISSUER, "audience": "harbor.example.test",
             "project_id": 2},
        ])
        self.fixture("claims", [
            {"claim_path": "sub", "value": "system:serviceaccount:apps:puller", "robot_id": 7},
        ])
        env = dict(self.env, HARBOR_PROJECT_ID="2")
        proc = self.run_script("diagnose", make_token(), env=env)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "robot_match")
        self.assertEqual(out["trusted_issuer"]["id"], 8)

    def test_missing_env_is_usage_error(self):
        env = dict(self.env)
        del env["HARBOR_PASS"]
        proc = self.run_script("diagnose", make_token(), env=env)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")

    def test_help(self):
        proc = subprocess.run(["bash", str(SCRIPT), "--help"], text=True,
                              capture_output=True, check=False)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("robot_match", proc.stdout)


if __name__ == "__main__":
    unittest.main()
