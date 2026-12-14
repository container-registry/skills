"""Offline tests for preflight.sh and verify-install.sh.

helm, kubectl and curl are replaced by stubs on PATH, so no network, cluster
or registry is needed. jq and bash must be installed.

Run from the repository root:
    python3 -I -m unittest discover -s skills/harbor-deploy-helm/tests -p 'test_*.py'
"""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

HELM_STUB = r"""#!/usr/bin/env bash
echo "helm $*" >>"$STUB_LOG"
case "$1" in
  pull)
    dir=""
    while [ "$#" -gt 0 ]; do
      if [ "$1" = "--untardir" ]; then dir="$2"; fi
      shift
    done
    mkdir -p "$dir/harbor"
    printf 'name: harbor\nversion: 9.9.9\nappVersion: "v9.9.9"\nkubeVersion: ">=1.28.0-0"\n' >"$dir/harbor/Chart.yaml"
    ;;
  template)
    if [ "${STUB_TEMPLATE_FAIL:-0}" = "1" ]; then
      echo "Error: values don't meet the specifications of the schema(s)" >&2
      echo "- at '/externalURL': 'x' does not match pattern '^https?://.*\$'" >&2
      exit 1
    fi
    printf 'kind: Deployment\n---\nkind: Service\n'
    ;;
  lint)
    echo "1 chart(s) linted, 0 chart(s) failed"
    ;;
esac
"""

KUBECTL_STUB = r"""#!/usr/bin/env bash
echo "kubectl $*" >>"$STUB_LOG"
args="$*"
case "$args" in
  *"config current-context"*) echo "stub-context" ;;
  *"version -o json"*) echo '{"serverVersion":{"gitVersion":"v1.30.1"}}' ;;
  *"get namespace"*)
    case "${STUB_NO_NAMESPACE:-0}" in
      1) echo 'Error from server (NotFound): namespaces "harbor" not found' >&2; exit 1 ;;
      forbidden) echo 'Error from server (Forbidden): namespaces "harbor" is forbidden' >&2; exit 1 ;;
    esac
    echo "namespace/harbor"
    ;;
  *"get secret present"*) echo "secret/present" ;;
  *"get secret"*) exit 1 ;;
  *"get deployments,statefulsets"*)
    if [ "${STUB_NO_WORKLOADS:-0}" != "1" ]; then
      printf 'deployment.apps/harbor-core\nstatefulset.apps/postgresql\n'
    fi
    ;;
  *"rollout status"*)
    case "$args" in
      *"${STUB_ROLLOUT_FAIL:-none}"*) echo "error: timed out waiting for the condition"; exit 1 ;;
    esac
    echo "successfully rolled out"
    ;;
esac
"""

CURL_STUB = r"""#!/usr/bin/env bash
echo "curl $*" >>"$STUB_LOG"
out=""
url=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift ;;
    -w | --max-time) shift ;;
    http*) url="$1" ;;
  esac
  shift
done
case "$url" in
  */health)
    if [ -n "${STUB_HEALTH:-}" ]; then
      printf '%s' "$STUB_HEALTH" >"$out"
    else
      printf '%s' '{"status":"healthy","components":[{"name":"core","status":"healthy"}]}' >"$out"
    fi
    ;;
  */systeminfo) printf '{"auth_mode":"db_auth"}' >"$out" ;;
esac
printf '%s' "${STUB_HTTP_CODE:-200}"
"""


def _write_stub(directory: Path, name: str, body: str) -> None:
    path = directory / name
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class ScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Fail instead of skipping: a run without these tools tests nothing.
        for tool in ("bash", "jq"):
            if not shutil.which(tool):
                raise RuntimeError(f"{tool} is required to run these tests")

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        _write_stub(self.bin, "helm", HELM_STUB)
        _write_stub(self.bin, "kubectl", KUBECTL_STUB)
        _write_stub(self.bin, "curl", CURL_STUB)
        self.log = self.tmp / "calls.log"
        self.log.write_text("")
        self.values = self.tmp / "values.yaml"
        self.values.write_text("externalURL: https://harbor.example.com\n")

    def run_script(self, name: str, *args: str, **env: str):
        full_env = dict(os.environ)
        full_env["PATH"] = f"{self.bin}{os.pathsep}{full_env['PATH']}"
        full_env["STUB_LOG"] = str(self.log)
        full_env.update(env)
        proc = subprocess.run(
            ["bash", str(SCRIPTS / name), *args],
            capture_output=True, text=True, env=full_env, check=False,
        )
        return proc, json.loads(proc.stdout)

    def calls(self) -> str:
        return self.log.read_text()

    def checks(self, result: dict) -> dict:
        return {c["name"]: c["status"] for c in result["checks"]}

    # preflight.sh

    def test_preflight_offline_ok(self) -> None:
        proc, out = self.run_script("preflight.sh", "--values", str(self.values), "--offline")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["chart"]["version"], "9.9.9")
        self.assertEqual(out["chart"]["appVersion"], "v9.9.9")
        self.assertEqual(out["chart"]["kubeVersion"], ">=1.28.0-0")
        self.assertEqual(self.checks(out)["cluster"], "skip")
        self.assertNotIn("kubectl", self.calls())

    def test_preflight_passes_version_and_values(self) -> None:
        self.run_script("preflight.sh", "--values", str(self.values), "--offline", "--version", "1.2.3")
        self.assertIn("--version 1.2.3", self.calls())
        self.assertIn(f"-f {self.values}", self.calls())

    def test_preflight_render_failure(self) -> None:
        proc, out = self.run_script(
            "preflight.sh", "--values", str(self.values), "--offline", STUB_TEMPLATE_FAIL="1")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(self.checks(out)["render"], "fail")
        detail = next(c["detail"] for c in out["checks"] if c["name"] == "render")
        self.assertIn("does not match pattern", detail)

    def test_preflight_cluster_and_secrets(self) -> None:
        proc, out = self.run_script(
            "preflight.sh", "--values", str(self.values), "--context", "ctx-a",
            "--secret", "present", "--secret", "absent")
        self.assertEqual(proc.returncode, 1)
        checks = self.checks(out)
        self.assertEqual(checks["cluster"], "pass")
        self.assertEqual(checks["secret present"], "pass")
        self.assertEqual(checks["secret absent"], "fail")
        self.assertEqual(out["cluster"], {"context": "ctx-a", "serverVersion": "v1.30.1"})
        self.assertIn("--kube-version 1.30.1", self.calls())
        for line in self.calls().splitlines():
            if line.startswith("kubectl"):
                self.assertIn("--context ctx-a", line)

    def test_preflight_only_reads_the_cluster(self) -> None:
        self.run_script("preflight.sh", "--values", str(self.values), "--secret", "present")
        for line in self.calls().splitlines():
            if line.startswith("kubectl"):
                self.assertRegex(line, r" (get|version|config) ")
            if line.startswith("helm"):
                self.assertRegex(line, r"^helm (pull|template|lint) ")

    def test_preflight_missing_namespace_is_not_a_failure(self) -> None:
        proc, out = self.run_script(
            "preflight.sh", "--values", str(self.values), "--secret", "present",
            STUB_NO_NAMESPACE="1")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(self.checks(out)["namespace"], "skip")

    def test_preflight_namespace_lookup_error_fails(self) -> None:
        proc, out = self.run_script(
            "preflight.sh", "--values", str(self.values), "--secret", "present",
            STUB_NO_NAMESPACE="forbidden")
        self.assertEqual(proc.returncode, 1)
        checks = self.checks(out)
        self.assertEqual(checks["namespace"], "fail")
        self.assertNotIn("secret present", checks)

    def test_preflight_offline_kube_version(self) -> None:
        self.run_script(
            "preflight.sh", "--values", str(self.values), "--offline", "--kube-version", "v1.31.0")
        self.assertIn("--kube-version 1.31.0", self.calls())

    def test_preflight_usage_error(self) -> None:
        proc, out = self.run_script("preflight.sh")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(out["status"], "error")

    # verify-install.sh

    def test_verify_ok(self) -> None:
        proc, out = self.run_script(
            "verify-install.sh", "--release", "harbor", "--url", "https://harbor.example.com/")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["health"], "healthy")
        self.assertEqual(out["authMode"], "db_auth")
        self.assertIn("https://harbor.example.com/api/v2.0/health", self.calls())
        self.assertIn("app.kubernetes.io/instance=harbor", self.calls())

    def test_verify_rollout_failure(self) -> None:
        proc, out = self.run_script(
            "verify-install.sh", "--release", "harbor", STUB_ROLLOUT_FAIL="harbor-core")
        self.assertEqual(proc.returncode, 1)
        checks = self.checks(out)
        self.assertEqual(checks["rollout deployment.apps/harbor-core"], "fail")
        self.assertEqual(checks["rollout statefulset.apps/postgresql"], "pass")

    def test_verify_no_workloads(self) -> None:
        proc, out = self.run_script(
            "verify-install.sh", "--release", "harbor", STUB_NO_WORKLOADS="1")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.checks(out)["rollout"], "fail")

    def test_verify_unhealthy_component(self) -> None:
        health = json.dumps({"status": "unhealthy", "components": [
            {"name": "core", "status": "healthy"}, {"name": "redis", "status": "unhealthy"}]})
        proc, out = self.run_script(
            "verify-install.sh", "--skip-rollout", "--url", "http://h", STUB_HEALTH=health)
        self.assertEqual(proc.returncode, 1)
        detail = next(c["detail"] for c in out["checks"] if c["name"] == "health")
        self.assertIn("redis", detail)
        self.assertNotIn("kubectl", self.calls())

    def test_verify_health_without_components_fails(self) -> None:
        for body in ('{"status":"healthy"}', '{"status":"healthy","components":[]}',
                     '{"status":"healthy","components":"x"}',
                     '{"status":"healthy","components":["bad"]}',
                     '{"status":"healthy","components":[{"status":"healthy"}]}'):
            proc, out = self.run_script(
                "verify-install.sh", "--skip-rollout", "--url", "http://h", STUB_HEALTH=body)
            self.assertEqual(proc.returncode, 1, body)
            self.assertEqual(self.checks(out)["health"], "fail", body)

    def test_verify_http_error(self) -> None:
        proc, out = self.run_script(
            "verify-install.sh", "--skip-rollout", "--url", "http://h", STUB_HTTP_CODE="502")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.checks(out)["health"], "fail")

    def test_verify_insecure_flag(self) -> None:
        self.run_script("verify-install.sh", "--skip-rollout", "--url", "https://h", "--insecure")
        self.assertIn(" -k ", self.calls())

    def test_verify_only_reads(self) -> None:
        self.run_script("verify-install.sh", "--release", "harbor", "--url", "http://h")
        for line in self.calls().splitlines():
            if line.startswith("kubectl"):
                self.assertRegex(line, r" (get|rollout status|config) ")
            if line.startswith("curl"):
                self.assertNotRegex(
                    line,
                    r" (?:-X|--request|-d|--data(?:-[a-z-]+)?|-F|--form(?:-string)?"
                    r"|-T|--upload-file|-u|--user)(?:[ =]|$)",
                )
                self.assertTrue(line.startswith("curl -q "), line)

    def test_verify_usage_error(self) -> None:
        proc, out = self.run_script("verify-install.sh", "--skip-rollout")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(out["status"], "error")


if __name__ == "__main__":
    unittest.main()
