"""Offline tests for scripts/harbor-api.sh.

A local HTTP server stands in for Harbor, so no network and no real
credentials are needed. Run from the repository root:

    python3 -I -m unittest discover -s skills/harbor-api/tests -p 'test_*.py'
"""

import base64
import json
import os
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "harbor-api.sh"
USER = "robot$ci"
PASSWORD = 'fake-"quoted"\\pass'
ITEMS = [{"id": i} for i in range(250)]


class FakeHarbor(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):
        pass

    def reply(self, code, body=None, headers=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-Id", "req-1")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def handle_any(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        auth = self.headers.get("Authorization", "")
        FakeHarbor.seen.append(
            {
                "method": self.command,
                "path": url.path,
                "query": query,
                "body": body,
                "auth": auth,
                "cookie": self.headers.get("Cookie"),
            }
        )
        expected = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        if url.path == "/api/v2.0/ping":
            return self.reply(200, "Pong")
        if auth != expected:
            return self.reply(401, {"errors": [{"code": "UNAUTHORIZED", "message": "unauthorized"}]})
        if url.path == "/api/v2.0/items":
            size = int(query.get("page_size", ["10"])[0])
            page = int(query.get("page", ["1"])[0])
            if size > 100:
                return self.reply(422, {"errors": [{"code": "UNPROCESSABLE_ENTITY", "message": "too big"}]})
            chunk = ITEMS[(page - 1) * size : page * size]
            return self.reply(200, chunk, {"X-Total-Count": str(len(ITEMS))})
        if url.path == "/api/v2.0/moved":
            return self.reply(302, None, {"Location": "/account/sign-in"})
        if url.path == "/api/v2.0/echo":
            return self.reply(200, {"query": query, "body": body})
        if url.path == "/api/v2.0/things" and self.command == "POST":
            return self.reply(201, None, {"Location": "/api/v2.0/things/7"})
        if url.path == "/api/v2.0/things/7" and self.command == "DELETE":
            return self.reply(200)
        if url.path == "/api/v2.0/things/7" and self.command == "HEAD":
            return self.reply(200)
        return self.reply(404, {"errors": [{"code": "NOT_FOUND", "message": "nope"}]})

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = handle_any


class HarborApiScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHarbor)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeHarbor.seen.clear()

    def run_script(self, *args, env=None, stdin=None):
        base = {
            "PATH": os.environ["PATH"],
            "HARBOR_URL": self.url,
            "HARBOR_ALLOW_HTTP": "1",
            "HARBOR_USER": USER,
            "HARBOR_PASS": PASSWORD,
        }
        if env is not None:
            base.update(env)
        base = {k: v for k, v in base.items() if v is not None}
        proc = subprocess.run(
            ["bash", str(SCRIPT), *args],
            env=base,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return proc

    def result(self, proc):
        return json.loads(proc.stdout)

    def test_get_wraps_body_in_envelope(self):
        proc = self.run_script("/echo")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = self.result(proc)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["http_status"], 200)
        self.assertEqual(out["method"], "GET")
        self.assertEqual(out["path"], "/echo")

    def test_credentials_are_sent_and_never_printed(self):
        proc = self.run_script("/echo")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(FakeHarbor.seen[0]["auth"].startswith("Basic "))
        self.assertNotIn(PASSWORD, proc.stdout)
        self.assertNotIn(PASSWORD, proc.stderr)

    def test_no_cookie_is_sent(self):
        self.run_script("/echo")
        self.assertIsNone(FakeHarbor.seen[0]["cookie"])

    def test_api_prefix_in_path_is_accepted(self):
        proc = self.run_script("/api/v2.0/echo")
        self.assertEqual(self.result(proc)["path"], "/echo")

    def test_params_are_url_encoded(self):
        proc = self.run_script("-p", "q=name={a b},tags=~v&x", "-p", "sort=-name", "/echo")
        out = self.result(proc)
        self.assertEqual(out["data"]["query"]["q"], ["name={a b},tags=~v&x"])
        self.assertEqual(out["data"]["query"]["sort"], ["-name"])

    def test_all_follows_pagination(self):
        proc = self.run_script("--all", "/items")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = self.result(proc)
        self.assertEqual(out["total"], 250)
        self.assertEqual(out["count"], 250)
        self.assertEqual(out["data"], ITEMS)
        self.assertEqual(len(FakeHarbor.seen), 3)

    def test_all_reports_incomplete_at_page_limit(self):
        proc = self.run_script("--all", "/items", env={"HARBOR_MAX_PAGES": "1"})
        self.assertEqual(proc.returncode, 4)
        out = self.result(proc)
        self.assertEqual(out["status"], "incomplete")
        self.assertEqual((out["count"], out["total"]), (100, 250))
        self.assertIn("HARBOR_MAX_PAGES", proc.stderr)

    def test_all_refuses_caller_page_parameters(self):
        for param in ("page=2", "page_size=5"):
            proc = self.run_script("--all", "-p", param, "/items")
            self.assertEqual(proc.returncode, 2, param)
            self.assertEqual(self.result(proc)["status"], "usage_error", param)
        self.assertEqual(FakeHarbor.seen, [])

    def test_redirect_is_an_error(self):
        proc = self.run_script("/moved")
        self.assertEqual(proc.returncode, 1)
        out = self.result(proc)
        self.assertEqual((out["status"], out["http_status"]), ("http_error", 302))

    def test_plain_http_needs_opt_in(self):
        proc = self.run_script("/echo", env={"HARBOR_ALLOW_HTTP": None})
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(self.result(proc)["status"], "config_error")
        self.assertEqual(FakeHarbor.seen, [])
        proc = self.run_script("--anonymous", "/ping", env={"HARBOR_ALLOW_HTTP": None})
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_all_rejects_non_array(self):
        proc = self.run_script("--all", "/echo")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(self.result(proc)["status"], "usage_error")

    def test_raw_prints_body_only(self):
        proc = self.run_script("--raw", "-p", "page_size=2", "/items")
        self.assertEqual(json.loads(proc.stdout), ITEMS[:2])

    def test_http_error_envelope(self):
        proc = self.run_script("-p", "page_size=101", "/items")
        self.assertEqual(proc.returncode, 1)
        out = self.result(proc)
        self.assertEqual(out["status"], "http_error")
        self.assertEqual(out["http_status"], 422)
        self.assertEqual(out["errors"][0]["code"], "UNPROCESSABLE_ENTITY")
        self.assertEqual(out["request_id"], "req-1")

    def test_wrong_password_is_http_error(self):
        proc = self.run_script("/echo", env={"HARBOR_PASS": "wrong"})
        self.assertEqual(self.result(proc)["http_status"], 401)

    def test_anonymous_sends_no_credentials(self):
        proc = self.run_script("--anonymous", "/ping", env={"HARBOR_USER": None, "HARBOR_PASS": None})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.result(proc)["data"], "Pong")
        self.assertEqual(FakeHarbor.seen[0]["auth"], "")

    def test_missing_environment(self):
        for name in ("HARBOR_URL", "HARBOR_USER", "HARBOR_PASS"):
            proc = self.run_script("/echo", env={name: None})
            self.assertEqual(proc.returncode, 2, name)
            self.assertEqual(self.result(proc)["status"], "config_error", name)
        self.assertEqual(FakeHarbor.seen, [])

    def test_post_body_from_argument_file_and_stdin(self):
        body = '{"name": "x"}'
        proc = self.run_script("-X", "POST", "-d", body, "/things")
        out = self.result(proc)
        self.assertEqual(out["http_status"], 201)
        self.assertEqual(out["location"], "/api/v2.0/things/7")
        self.assertIsNone(out["data"])
        self.run_script("-X", "POST", "-d", "@-", "/things", stdin=body)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "body.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body)
            self.run_script("-X", "POST", "-d", f"@{path}", "/things")
            missing = self.run_script("-X", "POST", "-d", f"@{path}.missing", "/things")
        self.assertEqual(missing.returncode, 2)
        self.assertEqual([r["body"] for r in FakeHarbor.seen], [body, body, body])

    def test_delete_needs_yes(self):
        proc = self.run_script("-X", "DELETE", "/things/7")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(self.result(proc)["status"], "usage_error")
        self.assertEqual(FakeHarbor.seen, [])
        proc = self.run_script("-X", "delete", "--yes", "/things/7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(FakeHarbor.seen[0]["method"], "DELETE")

    def test_head_has_no_body(self):
        proc = self.run_script("-X", "HEAD", "/things/7")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIsNone(self.result(proc)["data"])

    def test_query_in_path_is_refused(self):
        proc = self.run_script("/items?page=2")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(self.result(proc)["status"], "usage_error")

    def test_network_error(self):
        proc = self.run_script("/echo", env={"HARBOR_URL": "http://127.0.0.1:1"})
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(self.result(proc)["status"], "network_error")

    def test_help(self):
        proc = self.run_script("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Usage:", proc.stdout)
        self.assertIn("HARBOR_PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main()
