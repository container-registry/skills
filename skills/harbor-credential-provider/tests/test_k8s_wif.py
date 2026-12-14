"""Offline tests for scripts/k8s-wif.sh.

kubectl is replaced by a stub on PATH that serves fixture files, so nothing
touches a cluster. Run from the repository root:

    python3 -I -m unittest discover -s skills/harbor-credential-provider/tests -p 'test_*.py'
"""

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "k8s-wif.sh"

KUBECTL_STUB = """#!/usr/bin/env bash
# Serves fixtures by subcommand. Every call is appended to $FIXTURES/calls.
echo "$*" >> "$FIXTURES/calls"
serve() { [ -f "$FIXTURES/$1" ] || { echo "error: $1 unavailable" >&2; exit 1; }; cat "$FIXTURES/$1"; }
case "$1 $2" in
  "version -o") serve version.json ;;
  "get --raw")
    case "$3" in
      /.well-known/openid-configuration) serve discovery.json ;;
      *) serve jwks.json ;;
    esac ;;
  "get nodes") serve nodes.json ;;
  "get daemonset") serve daemonsets.json ;;
  "auth can-i")
    echo "Warning: resource 'x' is not namespace scoped" >&2
    node=""
    for arg in "$@"; do case "$arg" in --as=system:node:*) node="${arg#--as=system:node:}" ;; esac; done
    if grep -qx "$node" "$FIXTURES/denied" 2>/dev/null; then echo no; exit 1; fi
    echo yes ;;
  *) echo "error: unexpected call: $*" >&2; exit 1 ;;
esac
"""

ISSUER = "https://kubernetes.default.svc.cluster.local"


class K8sWifTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.fixtures = root / "fixtures"
        self.fixtures.mkdir()
        bindir = root / "bin"
        bindir.mkdir()
        stub = bindir / "kubectl"
        stub.write_text(KUBECTL_STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
        self.env = {
            "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
            "FIXTURES": str(self.fixtures),
        }
        self.fixture("version.json", {"serverVersion": {
            "major": "1", "minor": "35+", "gitVersion": "v1.35.2-eks"}})
        self.fixture("discovery.json", {
            "issuer": ISSUER, "jwks_uri": "https://10.0.0.1:6443/openid/v1/jwks"})
        self.fixture("jwks.json", {"keys": [
            {"kty": "RSA", "kid": "k1", "use": "sig", "alg": "RS256", "n": "abc", "e": "AQAB"}]})
        self.fixture("nodes.json", {"items": [
            {"metadata": {"name": "node-a"}}, {"metadata": {"name": "node-b"}}]})
        self.fixture("daemonsets.json", {"items": [{
            "metadata": {"name": "harbor-credential-provider"},
            "status": {"desiredNumberScheduled": 2, "numberReady": 2,
                       "updatedNumberScheduled": 2}}]})

    def fixture(self, name, data):
        (self.fixtures / name).write_text(json.dumps(data))

    def run_script(self, *args, **extra_env):
        return subprocess.run(
            ["bash", str(SCRIPT), *args], text=True, capture_output=True,
            env=dict(self.env, **extra_env), check=False,
        )

    def check(self, **extra_env):
        proc = self.run_script("check", **extra_env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def calls(self):
        return (self.fixtures / "calls").read_text().splitlines()

    def test_ready(self):
        out = self.check(AUDIENCE="harbor.example.test")
        self.assertEqual(out["status"], "ready")
        self.assertTrue(out["kubernetes"]["supported"])
        self.assertEqual(out["issuer"], ISSUER)
        self.assertEqual([n["may_request_audience"] for n in out["nodes"]], ["yes", "yes"])
        self.assertIn("live kubelet flags", out["not_checked"])

    def test_can_i_runs_as_the_node(self):
        self.check(AUDIENCE="harbor.example.test")
        call = next(c for c in self.calls() if c.startswith("auth can-i") and "node-b" in c)
        self.assertIn("request-serviceaccounts-token-audience harbor.example.test", call)
        self.assertIn("--as=system:node:node-b", call)
        self.assertIn("--as-group=system:nodes", call)

    def test_audience_denied_on_one_node(self):
        (self.fixtures / "denied").write_text("node-b\n")
        out = self.check(AUDIENCE="harbor.example.test")
        self.assertEqual(out["status"], "audience_denied")
        self.assertEqual(out["nodes"][1], {"name": "node-b", "may_request_audience": "no"})

    def test_without_audience_skips_rbac_test(self):
        out = self.check()
        self.assertEqual(out["status"], "ready")
        self.assertFalse(out["audience_checked"])
        self.assertIsNone(out["audience"])
        self.assertFalse(any(c.startswith("auth can-i") for c in self.calls()))

    def test_not_installed(self):
        self.fixture("daemonsets.json", {"items": []})
        self.assertEqual(self.check(AUDIENCE="a")["status"], "not_installed")

    def test_rollout_incomplete(self):
        self.fixture("daemonsets.json", {"items": [{
            "metadata": {"name": "harbor-credential-provider"},
            "status": {"desiredNumberScheduled": 2, "numberReady": 1,
                       "updatedNumberScheduled": 2}}]})
        self.assertEqual(self.check(AUDIENCE="a")["status"], "rollout_incomplete")

    def test_unsupported_version(self):
        self.fixture("version.json", {"serverVersion": {
            "major": "1", "minor": "33", "gitVersion": "v1.33.4"}})
        out = self.check()
        self.assertEqual(out["status"], "unsupported_version")
        self.assertFalse(out["kubernetes"]["supported"])

    def test_kubectl_error_carries_reason(self):
        (self.fixtures / "version.json").unlink()
        out = self.check()
        self.assertEqual(out["status"], "kubectl_error")
        self.assertIn("unavailable", out["detail"])

    def test_namespace_and_context_are_passed(self):
        self.check(NAMESPACE="plugins", KUBE_CONTEXT="prod")
        self.assertTrue(all(c.startswith("--context prod ") for c in self.calls()))

    def test_issuer(self):
        out = json.loads(self.run_script("issuer").stdout)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["jwks"]["keys"][0]["kid"], "k1")
        self.assertIn("get --raw /openid/v1/jwks", self.calls())

    def test_issuer_body(self):
        proc = self.run_script("issuer-body", AUDIENCE="harbor.example.test",
                               ISSUER_NAME="my-cluster")
        body = json.loads(proc.stdout)
        self.assertEqual(body, {
            "name": "my-cluster", "issuer": ISSUER, "offline_validation": True,
            "audience": "harbor.example.test",
            "jwks_keys": json.loads((self.fixtures / "jwks.json").read_text()),
        })

    def test_issuer_body_refuses_private_key_material(self):
        self.fixture("jwks.json", {"keys": [{"kty": "RSA", "kid": "k1", "n": "a", "e": "b",
                                             "d": "SECRETVALUE"}]})
        proc = self.run_script("issuer-body", AUDIENCE="a", ISSUER_NAME="n")
        self.assertNotIn("SECRETVALUE", proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["status"], "kubectl_error")

    def test_issuer_body_needs_audience(self):
        proc = self.run_script("issuer-body", ISSUER_NAME="n")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")

    def test_help(self):
        proc = self.run_script("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("audience_denied", proc.stdout)


if __name__ == "__main__":
    unittest.main()
