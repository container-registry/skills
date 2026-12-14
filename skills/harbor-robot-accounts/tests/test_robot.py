"""Offline tests for scripts/robot.sh.

A local HTTP server stands in for Harbor, so no network and no real
credentials are needed. Run from the repository root:

    python3 -I -m unittest discover -s skills/harbor-robot-accounts/tests -p 'test_*.py'
"""

import base64
import json
import os
import stat
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "robot.sh"
USER = "admin"
PASSWORD = 'fake-"quoted"\\pass'
SECRET = "FakeRobotSecret0000000000000000A"


class FakeHarbor(BaseHTTPRequestHandler):
    seen = []
    robots = {}
    system_robot_count = 3

    def log_message(self, *args):
        pass

    def reply(self, code, body=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-Id", "req-1")
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode() if length else ""
        body = json.loads(raw) if raw else None
        FakeHarbor.seen.append({"method": self.command, "path": url.path, "query": query, "body": body})
        expected = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        if self.headers.get("Authorization") != expected:
            return self.reply(401, {"errors": [{"code": "UNAUTHORIZED", "message": "unauthorized"}]})
        path, method = url.path.removeprefix("/api/v2.0"), self.command

        if path == "/permissions":
            return self.reply(200, {"system": [], "project": [{"resource": "repository", "action": "pull"}]})
        if path == "/projects/team-a":
            return self.reply(200, {"project_id": 7, "name": "team-a"})
        if path.startswith("/projects/"):
            return self.reply(404, {"errors": [{"code": "NOT_FOUND", "message": "project not found"}]})
        if path == "/robots" and method == "POST":
            if body["name"] == "taken":
                return self.reply(409, {"errors": [{"code": "CONFLICT", "message": "already exists"}]})
            if body["name"] == "nosecret":
                return self.reply(201, {"id": 5, "name": "robot$nosecret"})
            return self.reply(201, {"id": 4, "name": "robot$" + body["name"], "secret": SECRET, "expires_at": -1})
        if path == "/robots" and method == "GET":
            if "q" in query:
                return self.reply(200, [{"id": 9, "name": "robot$team-a+ci", "level": "project", "secret": ""}])
            page = int(query["page"][0])
            total = FakeHarbor.system_robot_count
            start = (page - 1) * 100
            rows = [{"id": i, "name": f"robot$r{i}", "level": "system"} for i in range(start, min(start + 100, total))]
            return self.reply(200, rows)
        if path.startswith("/robots/"):
            robot_id = int(path.rsplit("/", 1)[1])
            if robot_id not in FakeHarbor.robots:
                return self.reply(404, {"errors": [{"code": "NOT_FOUND", "message": "robot not found"}]})
            if method == "GET":
                return self.reply(200, FakeHarbor.robots[robot_id])
            if method == "PUT":
                FakeHarbor.robots[robot_id] = body
                return self.reply(200)
            if method == "PATCH":
                return self.reply(200, {"secret": SECRET})
            if method == "DELETE":
                del FakeHarbor.robots[robot_id]
                return self.reply(200)
        return self.reply(404, {"errors": [{"code": "NOT_FOUND", "message": "nope"}]})

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = handle_any


class RobotScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHarbor)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeHarbor.seen.clear()
        FakeHarbor.system_robot_count = 3
        FakeHarbor.robots = {
            4: {
                "id": 4,
                "name": "robot$ci",
                "level": "system",
                "description": "keep me",
                "disable": False,
                "duration": 30,
                "secret": "",
                "permissions": [{"kind": "project", "namespace": "team-a", "access": [{"resource": "repository", "action": "pull"}]}],
            }
        }
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.secret_file = Path(self.tmp.name) / "secret"

    def run_script(self, *args, env=None):
        base = {"PATH": os.environ["PATH"], "HARBOR_URL": self.url, "HARBOR_ALLOW_HTTP": "1",
                "HARBOR_USER": USER, "HARBOR_PASS": PASSWORD}
        base.update(env or {})
        base = {k: v for k, v in base.items() if v is not None}
        return subprocess.run(["bash", str(SCRIPT), *args], env=base, capture_output=True, text=True, timeout=60)

    def create_args(self, *extra):
        return ["create", "--name", "ci", "--level", "project", "--project", "team-a",
                "--access", "repository:pull,repository:push", "--duration", "30", *extra]

    def test_create_writes_secret_to_file_and_not_to_output(self):
        proc = self.run_script(*self.create_args("--secret-file", str(self.secret_file), "--description", "ci job"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["robot"]["name"], "robot$ci")
        self.assertEqual(out["secret_file"], str(self.secret_file))
        self.assertNotIn(SECRET, proc.stdout + proc.stderr)
        self.assertNotIn(PASSWORD, proc.stdout + proc.stderr)
        self.assertEqual(self.secret_file.read_text().strip(), SECRET)
        self.assertEqual(stat.S_IMODE(self.secret_file.stat().st_mode), 0o600)
        self.assertEqual(
            FakeHarbor.seen[0]["body"],
            {
                "name": "ci",
                "level": "project",
                "duration": 30,
                "description": "ci job",
                "permissions": [
                    {
                        "kind": "project",
                        "namespace": "team-a",
                        "access": [
                            {"resource": "repository", "action": "pull"},
                            {"resource": "repository", "action": "push"},
                        ],
                    }
                ],
            },
        )

    def test_create_print_secret(self):
        proc = self.run_script(*self.create_args("--print-secret"))
        self.assertEqual(json.loads(proc.stdout)["secret"], SECRET)

    def test_create_needs_a_place_for_the_secret(self):
        proc = self.run_script(*self.create_args())
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["status"], "usage_error")
        self.assertEqual(FakeHarbor.seen, [])

    def test_create_refuses_existing_secret_file(self):
        self.secret_file.write_text("old")
        proc = self.run_script(*self.create_args("--secret-file", str(self.secret_file)))
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(self.secret_file.read_text(), "old")
        self.assertEqual(FakeHarbor.seen, [])

    def test_create_requires_duration(self):
        for bad in (None, "0", "soon"):
            args = ["create", "--name", "ci", "--level", "project", "--project", "team-a",
                    "--access", "repository:pull", "--print-secret"]
            if bad is not None:
                args += ["--duration", bad]
            proc = self.run_script(*args)
            self.assertEqual(proc.returncode, 2, bad)
        self.assertEqual(FakeHarbor.seen, [])

    def test_create_rejects_bad_shapes_before_sending(self):
        cases = [
            ["create", "--name", "x", "--level", "project", "--project", "a", "--project", "b", "--access", "repository:pull", "--duration", "1", "--print-secret"],
            ["create", "--name", "x", "--level", "project", "--project", "*", "--access", "repository:pull", "--duration", "1", "--print-secret"],
            ["create", "--name", "x", "--level", "project", "--project", "a", "--access", "repository:pull", "--system-access", "catalog:read", "--duration", "1", "--print-secret"],
            ["create", "--name", "x", "--level", "system", "--duration", "1", "--print-secret"],
            ["create", "--name", "x", "--level", "system", "--project", "a", "--access", "repository", "--duration", "1", "--print-secret"],
            ["create", "--name", "x", "--level", "galaxy", "--project", "a", "--access", "repository:pull", "--duration", "1", "--print-secret"],
        ]
        for args in cases:
            proc = self.run_script(*args)
            self.assertEqual(proc.returncode, 2, args)
            self.assertEqual(json.loads(proc.stdout)["status"], "usage_error", args)
        self.assertEqual(FakeHarbor.seen, [])

    def test_system_robot_scopes(self):
        proc = self.run_script("create", "--name", "wide", "--level", "system", "--project", "*",
                               "--access", "repository:pull", "--system-access", "catalog:read",
                               "--duration", "-1", "--print-secret")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        body = FakeHarbor.seen[0]["body"]
        self.assertEqual(body["duration"], -1)
        self.assertEqual(
            body["permissions"],
            [
                {"kind": "project", "namespace": "*", "access": [{"resource": "repository", "action": "pull"}]},
                {"kind": "system", "namespace": "/", "access": [{"resource": "catalog", "action": "read"}]},
            ],
        )

    def test_http_error_is_reported(self):
        proc = self.run_script("create", "--name", "taken", "--level", "system", "--project", "team-a",
                               "--access", "repository:pull", "--duration", "1", "--secret-file", str(self.secret_file))
        self.assertEqual(proc.returncode, 1)
        out = json.loads(proc.stdout)
        self.assertEqual((out["status"], out["http_status"]), ("http_error", 409))
        self.assertEqual(out["errors"][0]["code"], "CONFLICT")
        self.assertFalse(self.secret_file.exists())

    def test_missing_secret_in_response(self):
        proc = self.run_script("create", "--name", "nosecret", "--level", "system", "--project", "team-a",
                               "--access", "repository:pull", "--duration", "1", "--secret-file", str(self.secret_file))
        self.assertEqual(proc.returncode, 4)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "secret_error")
        self.assertEqual(out["robot"], {"id": 5})

    def test_unwritable_secret_file_reports_robot_id(self):
        target = Path(self.tmp.name) / "readonly"
        target.mkdir()
        target.chmod(0o500)
        self.addCleanup(target.chmod, 0o700)
        proc = self.run_script("refresh", "4", "--secret-file", str(target / "secret"))
        if os.geteuid() == 0:
            self.skipTest("root can write anywhere")
        self.assertEqual(proc.returncode, 4)
        out = json.loads(proc.stdout)
        self.assertEqual((out["status"], out["robot"]), ("secret_error", {"id": 4}))
        self.assertNotIn(SECRET, proc.stdout + proc.stderr)

    def test_plain_http_needs_opt_in(self):
        proc = self.run_script("list", env={"HARBOR_ALLOW_HTTP": None})
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["status"], "config_error")
        self.assertEqual(FakeHarbor.seen, [])

    def test_positional_arguments_are_rejected_where_unused(self):
        for args in (["list", "4"], ["permissions", "x"], self.create_args("--print-secret", "stray")):
            proc = self.run_script(*args)
            self.assertEqual(proc.returncode, 2, args)
            self.assertEqual(json.loads(proc.stdout)["status"], "usage_error", args)
        self.assertEqual(FakeHarbor.seen, [])

    def test_list_has_no_page_cap(self):
        FakeHarbor.system_robot_count = 10150
        out = json.loads(self.run_script("list").stdout)
        self.assertEqual(out["count"], 10150)

    def test_refresh(self):
        proc = self.run_script("refresh", "4", "--secret-file", str(self.secret_file))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["robot"], {"id": 4})
        self.assertEqual(self.secret_file.read_text().strip(), SECRET)
        self.assertNotIn(SECRET, proc.stdout)
        self.assertEqual(FakeHarbor.seen[0]["method"], "PATCH")
        self.assertEqual(FakeHarbor.seen[0]["body"], {"secret": ""})

    def test_disable_and_enable_send_the_whole_robot(self):
        proc = self.run_script("disable", "4")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        put = [r for r in FakeHarbor.seen if r["method"] == "PUT"][0]["body"]
        self.assertTrue(put["disable"])
        self.assertEqual(put["description"], "keep me")
        self.assertEqual(put["duration"], 30)
        self.assertNotIn("secret", put)
        self.assertTrue(json.loads(proc.stdout)["robot"]["disable"])
        proc = self.run_script("enable", "4")
        self.assertFalse(json.loads(proc.stdout)["robot"]["disable"])

    def test_delete_needs_yes(self):
        proc = self.run_script("delete", "4")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(FakeHarbor.seen, [])
        proc = self.run_script("delete", "4", "--yes")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(4, FakeHarbor.robots)

    def test_get_unknown_robot(self):
        proc = self.run_script("get", "99")
        self.assertEqual(json.loads(proc.stdout)["http_status"], 404)

    def test_id_must_be_numeric(self):
        proc = self.run_script("get", "robot$ci")
        self.assertEqual(proc.returncode, 2)

    def test_list_system_robots_follows_pages(self):
        FakeHarbor.system_robot_count = 230
        proc = self.run_script("list")
        out = json.loads(proc.stdout)
        self.assertEqual(out["count"], 230)
        self.assertEqual(len(FakeHarbor.seen), 3)

    def test_list_project_robots_resolves_project_id(self):
        proc = self.run_script("list", "--project", "team-a")
        out = json.loads(proc.stdout)
        self.assertEqual(out["robots"], [{"id": 9, "name": "robot$team-a+ci", "level": "project"}])
        self.assertEqual(FakeHarbor.seen[1]["query"]["q"], ["Level=project,ProjectID=7"])

    def test_list_unknown_project(self):
        proc = self.run_script("list", "--project", "nope")
        self.assertEqual(json.loads(proc.stdout)["http_status"], 404)

    def test_permissions(self):
        proc = self.run_script("permissions")
        self.assertIn("project", json.loads(proc.stdout)["permissions"])

    def test_missing_environment(self):
        for name in ("HARBOR_URL", "HARBOR_USER", "HARBOR_PASS"):
            proc = self.run_script("list", env={name: None})
            self.assertEqual(proc.returncode, 2, name)
            self.assertEqual(json.loads(proc.stdout)["status"], "config_error", name)
        self.assertEqual(FakeHarbor.seen, [])

    def test_network_error(self):
        proc = self.run_script("list", env={"HARBOR_URL": "http://127.0.0.1:1"})
        self.assertEqual(proc.returncode, 3)

    def test_help(self):
        proc = self.run_script("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("robot.sh create", proc.stdout)
        self.assertIn("secret_error", proc.stdout)


if __name__ == "__main__":
    unittest.main()
