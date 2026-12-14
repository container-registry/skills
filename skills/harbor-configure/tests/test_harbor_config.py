"""Offline tests for scripts/harbor-config.sh.

A local HTTP server stands in for Harbor, so no network and no real
credentials are needed. Run from the repository root:

    python3 -I -m unittest discover -s skills/harbor-configure/tests -p 'test_*.py'
"""

import base64
import copy
import json
import os
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "harbor-config.sh"
USER = "admin"
PASSWORD = 'fake-"quoted"\\pass'
CLIENT_SECRET = "fake-oidc-client-secret"

CONFIG = {
    "auth_mode": {"value": "db_auth", "editable": True},
    "read_only": {"value": False, "editable": True},
    "token_expiration": {"value": 30, "editable": True},
    "oidc_name": {"value": "", "editable": True},
    "default_project_name": {"value": "library", "editable": False},
    "uaa_client_secret": {"value": "fake-stored-uaa-secret", "editable": True},
}
FEATURES = [
    {"key": "enable_model_sync", "section": "optional", "enabled": False, "editable": True},
    {"key": "enable_locked", "section": "optional", "enabled": True, "editable": False, "locked_by": "HARBOR_ENABLE_LOCKED"},
]


class FakeHarbor(BaseHTTPRequestHandler):
    seen = []
    config = {}
    features = []
    ignore_writes = False
    has_features_api = True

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

    def error(self, code, name, message):
        self.reply(code, {"errors": [{"code": name, "message": message}]})

    def handle_any(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode() if length else ""
        body = json.loads(raw) if raw else None
        cls = FakeHarbor
        cls.seen.append({"method": self.command, "path": self.path, "body": body})
        expected = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        if self.headers.get("Authorization") != expected:
            return self.error(401, "UNAUTHORIZED", "unauthorized")
        path, method = self.path.removeprefix("/api/v2.0"), self.command

        if path == "/configurations" and method == "GET":
            return self.reply(200, cls.config)
        if path == "/configurations" and method == "PUT":
            for key in body:
                if key.startswith("enable_"):
                    return self.error(400, "BAD_REQUEST", f"{key} is a feature toggle")
            if not cls.ignore_writes:
                for key, value in body.items():
                    if key in cls.config:  # unknown keys answer 200 and store nothing
                        cls.config[key]["value"] = value
            return self.reply(200)
        if path == "/features" and method == "GET":
            if not cls.has_features_api:
                return self.error(404, "NOT_FOUND", "path not found")
            return self.reply(200, {"sections": [{"id": "optional"}], "features": cls.features})
        if path.startswith("/features/") and method == "PUT":
            key = path.rsplit("/", 1)[1]
            for feature in cls.features:
                if feature["key"] == key:
                    if not cls.ignore_writes:
                        feature["enabled"] = body["enabled"]
                    return self.reply(200)
            return self.error(404, "NOT_FOUND", f"feature {key} not found")
        if path == "/system/oidc/ping":
            if body["url"].startswith("https://good"):
                return self.reply(200)
            return self.error(400, "BAD_REQUEST", "failed to verify connection")
        if path == "/ldap/ping":
            if body is None:
                return self.reply(500)
            return self.reply(200, {"success": True, "message": ""})
        return self.error(404, "NOT_FOUND", "nope")

    do_GET = do_POST = do_PUT = handle_any


class HarborConfigScript(unittest.TestCase):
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
        FakeHarbor.config = copy.deepcopy(CONFIG)
        FakeHarbor.features = copy.deepcopy(FEATURES)
        FakeHarbor.ignore_writes = False
        FakeHarbor.has_features_api = True
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def run_script(self, *args, env=None):
        base = {"PATH": os.environ["PATH"], "HARBOR_URL": self.url, "HARBOR_ALLOW_HTTP": "1",
                "HARBOR_USER": USER, "HARBOR_PASS": PASSWORD}
        base.update(env or {})
        base = {k: v for k, v in base.items() if v is not None}
        proc = subprocess.run(["bash", str(SCRIPT), *args], env=base, capture_output=True, text=True, timeout=60)
        for text in (proc.stdout, proc.stderr):
            self.assertNotIn(PASSWORD, text)
            # stdout is JSON, where the quote and backslash of PASSWORD are escaped
            self.assertNotIn(json.dumps(PASSWORD)[1:-1], text)
        return proc

    def writes(self):
        return [r for r in FakeHarbor.seen if r["method"] != "GET"]

    def test_get_all_and_selected(self):
        out = json.loads(self.run_script("get").stdout)
        self.assertEqual(out["settings"]["token_expiration"], 30)
        self.assertEqual(out["locked"], ["default_project_name"])
        out = json.loads(self.run_script("get", "read_only", "oidc_client_secret").stdout)
        self.assertEqual(out["settings"], {"read_only": False})
        self.assertEqual(out["not_returned"], ["oidc_client_secret"])

    def test_diff(self):
        wanted = self.dir / "want.json"
        wanted.write_text(json.dumps({"read_only": True, "token_expiration": "30", "auth_mode": "db_auth", "nope": 1}))
        out = json.loads(self.run_script("diff", str(wanted)).stdout)
        self.assertEqual([d["key"] for d in out["differences"]], ["read_only"])
        self.assertEqual(sorted(out["same"]), ["auth_mode", "token_expiration"])
        self.assertEqual(out["missing"], ["nope"])
        self.assertEqual(self.writes(), [])

    def test_set_without_apply_sends_nothing(self):
        proc = self.run_script("set", "read_only=true", "token_expiration=45", "auth_mode=db_auth")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "planned")
        self.assertEqual(
            out["changes"],
            [{"key": "read_only", "from": False, "to": True}, {"key": "token_expiration", "from": 30, "to": 45}],
        )
        self.assertEqual(out["unchanged"], ["auth_mode"])
        self.assertEqual(self.writes(), [])

    def test_set_apply_sends_typed_values_and_verifies(self):
        proc = self.run_script("set", "read_only=true", "token_expiration=45", "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "applied")
        self.assertEqual(sorted(out["verified"]), ["read_only", "token_expiration"])
        self.assertEqual(self.writes()[0]["body"], {"read_only": True, "token_expiration": 45})

    def test_set_apply_with_nothing_to_change_sends_nothing(self):
        out = json.loads(self.run_script("set", "read_only=false", "--apply").stdout)
        self.assertEqual(out["status"], "planned")
        self.assertEqual(self.writes(), [])

    def test_set_reports_unverified_when_value_did_not_stick(self):
        FakeHarbor.ignore_writes = True
        proc = self.run_script("set", "read_only=true", "--apply")
        self.assertEqual(proc.returncode, 5)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "unverified")
        self.assertEqual(out["unverified"], ["read_only"])

    def test_set_refuses_unknown_key(self):
        proc = self.run_script("set", "raed_only=true", "--apply")
        self.assertEqual(proc.returncode, 2)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["missing"], ["raed_only"])
        self.assertEqual(self.writes(), [])

    def test_set_refuses_locked_key(self):
        proc = self.run_script("set", "default_project_name=other", "--apply")
        self.assertEqual(proc.returncode, 2)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["locked"], ["default_project_name"])
        self.assertEqual(self.writes(), [])

    def test_set_rejects_wrong_type(self):
        for pair in ("read_only=maybe", "token_expiration=soon"):
            proc = self.run_script("set", pair, "--apply")
            self.assertEqual(proc.returncode, 2, pair)
            self.assertEqual(json.loads(proc.stdout)["status"], "usage_error", pair)
        self.assertEqual(self.writes(), [])

    def test_secret_from_file_is_sent_and_hidden(self):
        secret = self.dir / "secret"
        secret.write_text(CLIENT_SECRET + "\n")
        args = ["set", "oidc_name=main", f"oidc_client_secret=@{secret}", "--allow-missing"]
        proc = self.run_script(*args)
        self.assertNotIn(CLIENT_SECRET, proc.stdout + proc.stderr)
        self.assertIn({"key": "oidc_client_secret", "from": "(hidden)", "to": "(hidden)"}, json.loads(proc.stdout)["changes"])
        proc = self.run_script(*args, "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(CLIENT_SECRET, proc.stdout + proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["status"], "applied")
        self.assertEqual(out["not_readable"], ["oidc_client_secret"])
        self.assertEqual(self.writes()[0]["body"], {"oidc_name": "main", "oidc_client_secret": CLIENT_SECRET})

    def test_secret_like_keys_are_hidden_everywhere(self):
        stored = "fake-stored-uaa-secret"
        proc = self.run_script("get")
        self.assertNotIn(stored, proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["settings"]["uaa_client_secret"], "(hidden)")
        wanted = self.dir / "want.json"
        wanted.write_text(json.dumps({"uaa_client_secret": "fake-new-uaa-secret"}))
        proc = self.run_script("diff", str(wanted))
        self.assertNotIn("fake-", proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["differences"][0]["wanted"], "(hidden)")
        proc = self.run_script("set", "uaa_client_secret=fake-new-uaa-secret", "--apply")
        self.assertNotIn("fake-", proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "applied")
        self.assertEqual(self.writes()[0]["body"], {"uaa_client_secret": "fake-new-uaa-secret"})

    def test_set_from_file_merges_with_arguments(self):
        wanted = self.dir / "want.json"
        wanted.write_text(json.dumps({"read_only": True, "token_expiration": 10}))
        self.run_script("set", "--file", str(wanted), "token_expiration=20", "--apply")
        self.assertEqual(self.writes()[0]["body"], {"read_only": True, "token_expiration": 20})

    def test_feature_key_through_set_is_http_error_with_hint(self):
        FakeHarbor.config["enable_model_sync"] = {"value": False, "editable": True}
        proc = self.run_script("set", "enable_model_sync=true", "--apply")
        self.assertEqual(proc.returncode, 1)
        out = json.loads(proc.stdout)
        self.assertEqual(out["http_status"], 400)
        self.assertIn("feature-set", out["hint"])

    def test_features_list(self):
        out = json.loads(self.run_script("features").stdout)
        self.assertEqual([f["key"] for f in out["features"]], ["enable_model_sync", "enable_locked"])

    def test_features_missing_api(self):
        FakeHarbor.has_features_api = False
        proc = self.run_script("features")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(json.loads(proc.stdout)["http_status"], 404)

    def test_feature_set_plan_then_apply(self):
        out = json.loads(self.run_script("feature-set", "enable_model_sync", "true").stdout)
        self.assertEqual((out["status"], out["from"], out["to"]), ("planned", False, True))
        self.assertEqual(self.writes(), [])
        out = json.loads(self.run_script("feature-set", "enable_model_sync", "true", "--apply").stdout)
        self.assertEqual(out["status"], "applied")
        self.assertEqual(self.writes()[0]["path"], "/api/v2.0/features/enable_model_sync")
        self.assertEqual(self.writes()[0]["body"], {"enabled": True})

    def test_feature_set_refuses_locked_and_unknown(self):
        proc = self.run_script("feature-set", "enable_locked", "false", "--apply")
        out = json.loads(proc.stdout)
        self.assertEqual((proc.returncode, out["status"], out["locked_by"]), (2, "refused", "HARBOR_ENABLE_LOCKED"))
        proc = self.run_script("feature-set", "enable_nope", "true", "--apply")
        self.assertEqual((proc.returncode, json.loads(proc.stdout)["status"]), (2, "refused"))
        self.assertEqual(self.writes(), [])

    def test_feature_set_unverified(self):
        FakeHarbor.ignore_writes = True
        proc = self.run_script("feature-set", "enable_model_sync", "true", "--apply")
        self.assertEqual((proc.returncode, json.loads(proc.stdout)["status"]), (5, "unverified"))

    def test_feature_set_needs_boolean(self):
        proc = self.run_script("feature-set", "enable_model_sync", "on")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(FakeHarbor.seen, [])

    def test_ping_oidc(self):
        proc = self.run_script("ping-oidc", "https://good.example.com")
        self.assertEqual(json.loads(proc.stdout)["status"], "ok")
        self.assertEqual(FakeHarbor.seen[0]["body"], {"url": "https://good.example.com", "verify_cert": True})
        proc = self.run_script("ping-oidc", "https://bad.example.com", "--skip-verify-cert")
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(FakeHarbor.seen[1]["body"]["verify_cert"])

    def test_ping_ldap(self):
        proc = self.run_script("ping-ldap")
        self.assertEqual((proc.returncode, json.loads(proc.stdout)["http_status"]), (1, 500))
        conf = self.dir / "ldap.json"
        conf.write_text(json.dumps({"ldap_url": "ldaps://ldap.example.com"}))
        out = json.loads(self.run_script("ping-ldap", "--file", str(conf)).stdout)
        self.assertTrue(out["result"]["success"])

    def test_wrong_password(self):
        proc = self.run_script("get", env={"HARBOR_PASS": "wrong"})
        self.assertEqual(json.loads(proc.stdout)["http_status"], 401)

    def test_missing_environment(self):
        for name in ("HARBOR_URL", "HARBOR_USER", "HARBOR_PASS"):
            proc = self.run_script("get", env={name: None})
            self.assertEqual(proc.returncode, 2, name)
            self.assertEqual(json.loads(proc.stdout)["status"], "config_error", name)
        self.assertEqual(FakeHarbor.seen, [])

    def test_plain_http_needs_opt_in(self):
        proc = self.run_script("get", env={"HARBOR_ALLOW_HTTP": None})
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)["status"], "config_error")
        self.assertEqual(FakeHarbor.seen, [])

    def test_features_takes_no_argument(self):
        proc = self.run_script("features", "enable_model_sync")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(FakeHarbor.seen, [])

    def test_network_error(self):
        proc = self.run_script("get", env={"HARBOR_URL": "http://127.0.0.1:1"})
        self.assertEqual(proc.returncode, 3)

    def test_help(self):
        proc = self.run_script("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("harbor-config.sh set", proc.stdout)
        self.assertIn("network_error", proc.stdout)


if __name__ == "__main__":
    unittest.main()
