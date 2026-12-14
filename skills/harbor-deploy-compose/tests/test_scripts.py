"""Offline tests for init-compose.sh and verify.sh.

openssl, curl and docker are replaced by stubs on PATH, so no network, daemon
or registry is needed. jq and bash must be installed.

Run from the repository root:
    python3 -I -m unittest discover -s skills/harbor-deploy-compose/tests -p 'test_*.py'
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

FAKE_PASSWORD = "not-a-real-password-used-only-in-this-test"

ENV_EXAMPLE = """COMPOSE_PROJECT_NAME=harbor
IMAGE_REPO=8gears.container-registry.com/8gcr/
HARBOR_TAG=latest
EXT_ENDPOINT=https://registry.example.com
HARBOR_ADMIN_PASSWORD=
CORE_SECRET=
JOBSERVICE_SECRET=
DB_PASSWORD=
# PORT_HTTPS=443
TLS_CERT=/nonexistent/fullchain.pem
TLS_KEY=/nonexistent/privkey.pem
"""

OPENSSL_STUB = r"""#!/usr/bin/env bash
echo "openssl $*" >>"$STUB_LOG"
case "$1" in
  genpkey) echo "fake-pkcs8-key" ;;
  rsa)
    cat >/dev/null
    out=""
    while [ "$#" -gt 0 ]; do
      if [ "$1" = "-out" ]; then out="$2"; fi
      shift
    done
    printf -- '-----BEGIN RSA PRIVATE KEY-----\nfake\n' >"$out"
    ;;
  rand)
    if [ "$2" = "-hex" ]; then
      printf '%064d\n' 0 | tr '0' 'a'
    else
      echo "QUJD+REVG/R0hJSktMTU5PUFFSU1RVVldYWVo="
    fi
    ;;
esac
"""

DOCKER_STUB = r"""#!/usr/bin/env bash
if [ "$1" = "login" ]; then
  stdin="$(cat)"
  echo "docker $* stdin-bytes=${#stdin}" >>"$STUB_LOG"
  [ "${STUB_LOGIN_FAIL:-0}" = "1" ] && exit 1
  exit 0
fi
echo "docker $*" >>"$STUB_LOG"
case "$*" in
  "--version") echo "Docker version 99" ;;
  *" ps")
    echo "NAME STATUS"
    if [ "${STUB_PS_EMPTY:-0}" != "1" ]; then
      echo "harbor-core-1 Up (${STUB_PS_HEALTH:-healthy})"
      echo "harbor-portal-1 Up (healthy)"
    fi
    ;;
  push*) [ "${STUB_PUSH_FAIL:-0}" = "1" ] && { echo "denied"; exit 1; } ;;
esac
exit 0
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
        _write_stub(self.bin, "openssl", OPENSSL_STUB)
        _write_stub(self.bin, "docker", DOCKER_STUB)
        _write_stub(self.bin, "curl", CURL_STUB)
        self.log = self.tmp / "calls.log"
        self.log.write_text("")
        self.dir = self.tmp / "compose"
        self.dir.mkdir()
        (self.dir / "docker-compose.yaml").write_text("services: {}\n")
        (self.dir / ".env.example").write_text(ENV_EXAMPLE)

    def run_script(self, name: str, *args: str, **env: str):
        full_env = dict(os.environ)
        full_env.pop("HARBOR_PASSWORD", None)
        full_env.pop("HARBOR_USERNAME", None)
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

    def mode(self, relative: str) -> int:
        return stat.S_IMODE((self.dir / relative).stat().st_mode)

    # init-compose.sh

    def test_init_creates_files(self) -> None:
        proc, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["status"], "needs_input")
        self.assertEqual(set(out["files"].values()), {"created"})
        self.assertEqual(self.mode(".env"), 0o600)
        self.assertEqual(self.mode("config/secret_key"), 0o644)
        self.assertEqual(self.mode("config/token_service_key.pem"), 0o644)
        self.assertEqual(len((self.dir / "config/secret_key").read_bytes()), 16)
        self.assertTrue((self.dir / "config/secret_key").read_text().isalnum())
        self.assertIn("RSA PRIVATE KEY", (self.dir / "config/token_service_key.pem").read_text())
        self.assertIn("openssl rsa -traditional", self.calls())
        self.assertEqual(out["harborTag"], "latest")

    def test_init_lists_what_is_missing(self) -> None:
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        todo = " | ".join(out["todo"])
        for key in ("HARBOR_ADMIN_PASSWORD", "CORE_SECRET", "JOBSERVICE_SECRET", "DB_PASSWORD"):
            self.assertIn(f"{key} is empty", todo)
        self.assertIn("EXT_ENDPOINT still has the example host", todo)
        self.assertIn("TLS_CERT points at a file that does not exist", todo)

    def test_init_never_replaces_existing_files(self) -> None:
        config = self.dir / "config"
        config.mkdir()
        (config / "secret_key").write_text("ABCDEFGHIJKLMNOP")
        (config / "token_service_key.pem").write_text("existing key")
        (self.dir / ".env").write_text("HARBOR_TAG=v0.0.0\nEXT_ENDPOINT=https://h.test\n")
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir), "--fill-secrets")
        self.assertEqual(set(out["files"].values()), {"kept"})
        self.assertEqual((config / "secret_key").read_text(), "ABCDEFGHIJKLMNOP")
        self.assertEqual((config / "token_service_key.pem").read_text(), "existing key")
        self.assertIn("HARBOR_TAG=v0.0.0", (self.dir / ".env").read_text())
        self.assertEqual(out["secretsFilled"], [])
        self.assertEqual(out["harborTag"], "v0.0.0")

    def test_init_flags_a_secret_key_of_the_wrong_length(self) -> None:
        config = self.dir / "config"
        config.mkdir()
        (config / "secret_key").write_text("short")
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        self.assertEqual(out["files"]["config/secret_key"], "invalid")
        self.assertEqual((config / "secret_key").read_text(), "short")
        self.assertIn("Do not replace it", " | ".join(out["todo"]))

    def test_init_fill_secrets_does_not_print_them(self) -> None:
        proc, out = self.run_script("init-compose.sh", "--dir", str(self.dir), "--fill-secrets")
        self.assertEqual(len(out["secretsFilled"]), 4)
        generated = "a" * 64
        env_text = (self.dir / ".env").read_text()
        self.assertEqual(env_text.count(generated), 4)
        self.assertNotIn(generated, proc.stdout)
        self.assertNotIn(generated, proc.stderr)
        self.assertNotIn("is empty", " | ".join(out["todo"]))
        self.assertEqual(self.mode(".env"), 0o600)

    def test_init_ready_when_nothing_is_open(self) -> None:
        (self.dir / ".env").write_text(
            "IMAGE_REPO=8gears.container-registry.com/8gcr/\nHARBOR_TAG=v0.0.0\n"
            "EXT_ENDPOINT=http://localhost\nHARBOR_ADMIN_PASSWORD=x\nCORE_SECRET=x\n"
            "JOBSERVICE_SECRET=x\nDB_PASSWORD=x\nTLS_CERT=/dev/null\nTLS_KEY=/dev/null\n")
        proc, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["status"], "ready")
        self.assertEqual(out["todo"], [])

    def test_init_quoted_empty_secrets_are_empty(self) -> None:
        (self.dir / ".env").write_text(
            "HARBOR_TAG=v0.0.0\nEXT_ENDPOINT=http://localhost\nTLS_CERT=/dev/null\nTLS_KEY=/dev/null\n"
            'HARBOR_ADMIN_PASSWORD=""\nCORE_SECRET=\'\'\nJOBSERVICE_SECRET=\nDB_PASSWORD="kept"\n')
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        self.assertEqual(out["status"], "needs_input")
        todo = " | ".join(out["todo"])
        for key in ("HARBOR_ADMIN_PASSWORD", "CORE_SECRET", "JOBSERVICE_SECRET"):
            self.assertIn(f"{key} is empty", todo)
        self.assertNotIn("DB_PASSWORD", todo)
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir), "--fill-secrets")
        self.assertEqual(
            out["secretsFilled"], ["HARBOR_ADMIN_PASSWORD", "CORE_SECRET", "JOBSERVICE_SECRET"])
        self.assertEqual(out["status"], "ready")
        self.assertIn('DB_PASSWORD="kept"', (self.dir / ".env").read_text())

    def test_init_tls_path_must_be_a_file(self) -> None:
        (self.dir / "certs").mkdir()
        (self.dir / ".env").write_text(f"HARBOR_TAG=v0.0.0\nTLS_CERT={self.dir / 'certs'}\n")
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        self.assertIn("TLS_CERT points at a file that does not exist", out["todo"])

    def test_init_image_repo_needs_trailing_slash(self) -> None:
        (self.dir / ".env").write_text("IMAGE_REPO=registry.test/8gcr\nHARBOR_TAG=v0.0.0\n")
        _, out = self.run_script("init-compose.sh", "--dir", str(self.dir))
        self.assertIn("IMAGE_REPO must end with /", out["todo"])

    def test_init_usage_errors(self) -> None:
        proc, out = self.run_script("init-compose.sh")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(out["status"], "error")
        proc, out = self.run_script("init-compose.sh", "--dir", str(self.tmp / "missing"))
        self.assertEqual(proc.returncode, 2)

    # verify.sh

    def test_verify_read_only_by_default(self) -> None:
        proc, out = self.run_script(
            "verify.sh", "--url", "https://h.test/", "--dir", str(self.dir))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["status"], "ok")
        checks = self.checks(out)
        self.assertEqual(checks["compose ps"], "pass")
        self.assertEqual(checks["health"], "pass")
        self.assertEqual(checks["push test"], "skip")
        self.assertIn("https://h.test/api/v2.0/health", self.calls())
        for line in self.calls().splitlines():
            self.assertNotRegex(line, r"^docker (login|push|tag|pull)")
            if line.startswith("curl"):
                self.assertTrue(line.startswith("curl -q "), line)
                self.assertNotRegex(
                    line,
                    r" (?:-X|--request|-d|--data(?:-[a-z-]+)?|-F|--form(?:-string)?"
                    r"|-T|--upload-file|-u|--user)(?:[ =]|$)",
                )

    def test_verify_relative_dir(self) -> None:
        full_env = dict(os.environ)
        full_env["PATH"] = f"{self.bin}{os.pathsep}{full_env['PATH']}"
        full_env["STUB_LOG"] = str(self.log)
        proc = subprocess.run(
            ["bash", str(SCRIPTS / "verify.sh"), "--url", "http://h", "--dir", "compose"],
            capture_output=True, text=True, env=full_env, cwd=self.tmp, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"-f {self.dir}/docker-compose.yaml ps", self.calls())

    def test_verify_unhealthy_container(self) -> None:
        proc, out = self.run_script(
            "verify.sh", "--url", "http://h", "--dir", str(self.dir), STUB_PS_HEALTH="unhealthy")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.checks(out)["compose ps"], "fail")

    def test_verify_no_containers(self) -> None:
        proc, out = self.run_script(
            "verify.sh", "--url", "http://h", "--dir", str(self.dir), STUB_PS_EMPTY="1")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.checks(out)["compose ps"], "fail")

    def test_verify_unhealthy_component(self) -> None:
        health = json.dumps({"status": "unhealthy", "components": [
            {"name": "database", "status": "unhealthy"}]})
        proc, out = self.run_script("verify.sh", "--url", "http://h", STUB_HEALTH=health)
        self.assertEqual(proc.returncode, 1)
        detail = next(c["detail"] for c in out["checks"] if c["name"] == "health")
        self.assertIn("database", detail)

    def test_verify_health_without_components_fails(self) -> None:
        for body in ('{"status":"healthy"}', '{"status":"healthy","components":[]}',
                     '{"status":"healthy","components":"x"}',
                     '{"status":"healthy","components":["bad"]}',
                     '{"status":"healthy","components":[{"status":"healthy"}]}'):
            proc, out = self.run_script("verify.sh", "--url", "http://h", STUB_HEALTH=body)
            self.assertEqual(proc.returncode, 1, body)
            self.assertEqual(self.checks(out)["health"], "fail", body)

    def test_verify_compose_command_and_env_file(self) -> None:
        _write_stub(self.bin, "podman", DOCKER_STUB.replace("docker ", "podman "))
        self.run_script(
            "verify.sh", "--url", "http://h", "--dir", str(self.dir),
            "--compose-cmd", "podman compose", "--env-file", "example/local/.env.example")
        self.assertIn("podman compose -f", self.calls())
        self.assertIn("--env-file example/local/.env.example ps", self.calls())

    def test_verify_push_test(self) -> None:
        proc, out = self.run_script(
            "verify.sh", "--url", "http://localhost:80", "--push-test", "--image", "alpine:test",
            HARBOR_PASSWORD=FAKE_PASSWORD)
        self.assertEqual(proc.returncode, 0)
        checks = self.checks(out)
        self.assertEqual((checks["login"], checks["push"], checks["pull"]), ("pass",) * 3)
        self.assertTrue(out["pushed"].startswith("localhost:80/library/skl-verify:"))
        calls = self.calls()
        self.assertIn("login -u admin --password-stdin localhost:80", calls)
        self.assertIn(f"stdin-bytes={len(FAKE_PASSWORD)}", calls)
        self.assertIn("docker logout localhost:80", calls)
        for text in (calls, proc.stdout, proc.stderr):
            self.assertNotIn(FAKE_PASSWORD, text)

    def test_verify_push_test_login_rejected(self) -> None:
        proc, out = self.run_script(
            "verify.sh", "--url", "http://h", "--push-test", "--image", "alpine:test",
            HARBOR_PASSWORD=FAKE_PASSWORD, STUB_LOGIN_FAIL="1")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.checks(out)["login"], "fail")
        self.assertNotIn("docker push", self.calls())
        self.assertNotIn(FAKE_PASSWORD, proc.stdout + proc.stderr)

    def test_verify_push_test_needs_password_and_image(self) -> None:
        proc, out = self.run_script("verify.sh", "--url", "http://h", "--push-test", "--image", "a")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("HARBOR_PASSWORD", out["message"])
        proc, out = self.run_script(
            "verify.sh", "--url", "http://h", "--push-test", HARBOR_PASSWORD=FAKE_PASSWORD)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("docker", self.calls())

    def test_verify_usage_error(self) -> None:
        proc, out = self.run_script("verify.sh")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(out["status"], "error")


if __name__ == "__main__":
    unittest.main()
