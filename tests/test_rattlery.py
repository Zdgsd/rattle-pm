# SPDX-License-Identifier: Apache-2.0
"""The Rattlery source, against a recording of one real version (github.com/rattlery/hex
0.3.3, log entry 1007) served on localhost, so the pinned keys are the real ones."""

import base64
import gzip
import hashlib
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import tomllib
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "rattle-pm"
RECORDED = Path(__file__).parent / "fixtures" / "rattlery"
ARCHIVE = gzip.decompress((RECORDED / "archive.tar.gz").read_bytes())
ENTRY = (RECORDED / "entry").read_bytes()
SHA = json.loads(ENTRY.split(b"\n")[0])["sha256"]
URL = "https://github.com/rattlery/hex"
INDEX = "/index/github.com/rattlery/hex"
PROOF = "/v0/log/proof/1007?size=1078"
CHECKPOINT = "/log/checkpoint.witnessed"


def load_script():
    loader = importlib.machinery.SourceFileLoader("rattle_pm", str(SCRIPT))
    pm = importlib.util.module_from_spec(importlib.util.spec_from_loader("rattle_pm", loader))
    loader.exec_module(pm)
    return pm


class RattleryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.served = {
            INDEX: json.dumps({"index": 1007, "sha256": SHA, "vers": "0.3.3"}).encode(),
            CHECKPOINT: (RECORDED / "checkpoint").read_bytes(),
            "/log/entries/1007": ENTRY,
            PROOF: (RECORDED / "proof").read_bytes(),
            "/a/" + SHA: ARCHIVE,
        }
        served = self.served

        class Hub(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = served.get(self.path)
                status = body if isinstance(body, int) else 404 if body is None else 200
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body if status == 200 else b"")

            def log_message(self, *args):
                pass

        self.hub = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hub)
        threading.Thread(target=self.hub.serve_forever, daemon=True).start()
        self.addCleanup(self.hub.server_close)
        self.addCleanup(self.hub.shutdown)

        # https://github.com/ is rewritten to local repositories, so git stays offline.
        config = self.root / "gitconfig"
        config.write_text('[url "%s/"]\n\tinsteadOf = https://github.com/\n'
                          % (self.root / "remotes").as_uri())
        self.env = dict(
            os.environ, GIT_CONFIG_GLOBAL=str(config), GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file", NO_PROXY="127.0.0.1",
            RATTLE_PM_RATTLERY="http://127.0.0.1:%d" % self.hub.server_port,
        )
        self.env.pop("RATTLE_PM_STORE", None)
        (self.root / "remotes" / "rattlery").mkdir(parents=True)
        self.pm(self.root / "remotes" / "rattlery", "new", "hex", "--lib")
        self.pm(self.root, "new", "greeter", "--lib")
        self.project = self.root / "greeter"
        self.lock = self.project / "rattle.lock"

    def pm(self, cwd, *args, expected=0):
        result = subprocess.run(
            [sys.executable, SCRIPT, *args], cwd=cwd, env=self.env,
            encoding="utf-8", errors="replace", capture_output=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def tag(self, name):
        subprocess.check_call(["git", "tag", name], env=self.env,
                              cwd=self.root / "remotes" / "rattlery" / "hex")

    def entry(self):
        return tomllib.loads(self.lock.read_text())["package"][0]

    def clone_project(self):
        fresh = self.root / "fresh"
        fresh.mkdir()
        shutil.copy(self.project / "rattle.toml", fresh)
        shutil.copy(self.lock, fresh)
        return fresh

    def test_add_locks_the_logged_archive_and_frozen_reproduces_it(self):
        self.pm(self.project, "add", URL + "@v0.3.3")
        self.assertEqual(self.entry()["source"],
                         "rattlery+github.com/rattlery/hex?version=0.3.3&log=1007")
        self.assertEqual(self.entry()["rev"], SHA)
        store = self.project / self.pm(self.project, "path", "hex").stdout.strip()
        self.assertTrue((store / "src" / "lib.rt").is_file())

        del self.served[INDEX]  # a locked source does not depend on the unsigned index
        fresh = self.clone_project()
        self.pm(fresh, "install", "--frozen")
        self.pm(fresh, "install")
        self.assertEqual((fresh / "rattle.lock").read_bytes(), self.lock.read_bytes())

        self.hub.shutdown()
        self.hub.server_close()
        self.pm(fresh, "install", "--frozen")  # already in the store: no hub needed
        shutil.rmtree(fresh / ".rattle")
        result = self.pm(fresh, "install", "--frozen", expected=1)
        self.assertIn("cannot reach Rattlery", result.stderr)
        manifest = fresh / "rattle.toml"  # a row locked to Rattlery never falls back to git
        manifest.write_text(manifest.read_text().replace("v0.3.3", "v0.3.4"))
        self.assertIn("cannot reach", self.pm(fresh, "install", expected=1).stderr)

    def assert_refused(self, path, body, message):
        original = self.served[path]
        self.served[path] = body
        manifest = (self.project / "rattle.toml").read_bytes()
        result = self.pm(self.project, "add", URL + "@v0.3.3", expected=1)
        self.assertIn(message, result.stderr)
        self.assertFalse(self.lock.exists())
        self.assertEqual((self.project / "rattle.toml").read_bytes(), manifest)
        self.assertEqual(list(self.project.glob(".rattle/store/*")), [])
        self.served[path] = original

    def test_a_failed_check_stops_without_falling_back_to_git(self):
        # The git tag exists, so only the failed check can stop these.
        self.tag("v0.3.3")
        self.assert_refused("/a/" + SHA, ARCHIVE[:-1] + b"x", "does not match the hash")
        other = hashlib.sha256(ARCHIVE[:-1] + b"x").hexdigest()  # a hub that swaps both
        self.served["/a/" + other] = ARCHIVE[:-1] + b"x"
        self.assert_refused(INDEX, self.served[INDEX].replace(SHA.encode(), other.encode()),
                            "does not publish this archive")
        self.assert_refused("/log/entries/1007", ENTRY.replace(b"0.3.3", b"0.3.4"),
                            "inclusion proof failed")
        proof = json.loads(self.served[PROOF])
        proof["proof"][0] = base64.b64encode(bytes(32)).decode()
        self.assert_refused(PROOF, json.dumps(proof).encode(), "inclusion proof failed")
        point = self.served[CHECKPOINT]
        self.assert_refused(CHECKPOINT, point.replace(b"\n1078\n", b"\n1079\n"),
                            "not signed by both")
        unwitnessed = b"\n".join(line for line in point.split(b"\n")
                                 if b"witness.rattlery.dev" not in line)
        self.assert_refused(CHECKPOINT, unwitnessed, "not signed by both")
        hubless = point.replace(b"\n\xe2\x80\x94 rattlery.dev/log ", b"\n\xe2\x80\x94 other ")
        self.assertNotEqual(hubless, point)
        self.assert_refused(CHECKPOINT, hubless, "not signed by both")
        for signer in (b"rattlery.dev/log ", b"witness.rattlery.dev "):
            head, _, rest = point.partition(b"\xe2\x80\x94 " + signer)
            encoded, _, tail = rest.partition(b"\n")
            raw = base64.b64decode(encoded)
            bad = base64.b64encode(raw[:-2] + bytes([raw[-2] ^ 1, raw[-1]]))
            self.assert_refused(CHECKPOINT, head + b"\xe2\x80\x94 " + signer + bad + b"\n" + tail,
                                "not signed by both")
        self.assert_refused(CHECKPOINT, 503, "answered 503")
        self.served["/index/github.com/rattlery/other"] = self.served[INDEX]
        result = self.pm(self.project, "add", "https://github.com/rattlery/other@v0.3.3", expected=1)
        self.assertIn("does not publish this archive", result.stderr)
        self.served[INDEX] = self.served[INDEX].replace(b"0.3.3", b"0.3.2")
        result = self.pm(self.project, "add", URL + "@v0.3.2", expected=1)
        self.assertIn("does not publish this archive", result.stderr)
        self.served[INDEX] = self.served[INDEX].replace(b"0.3.2", b"0.3.3")
        self.assert_refused(INDEX, self.served[INDEX].replace(b"1007", b"1006"),
                            "does not serve")

    def test_without_an_entry_the_git_tag_resolves(self):
        del self.served[INDEX]
        self.pm(self.project, "add", URL + "@v0.1.0")
        self.assertEqual(self.entry()["source"], "git+%s?tag=v0.1.0" % URL)

        # Publishing on Rattlery later must not move an existing lock.
        self.served[INDEX] = json.dumps({"index": 1007, "sha256": SHA, "vers": "0.1.0"}).encode()
        before = self.lock.read_bytes()
        self.pm(self.project, "install", "--frozen")
        self.pm(self.project, "install")
        self.assertEqual(self.lock.read_bytes(), before)

    def test_a_yanked_version_warns(self):
        self.served[INDEX] = self.served[INDEX].replace(b"}", b', "yanked": true}')
        result = self.pm(self.project, "add", URL + "@v0.3.3")
        self.assertIn("warning: hex: github.com/rattlery/hex@0.3.3 is yanked", result.stdout)

    def test_an_unreachable_hub_gives_a_new_dependency_its_git_tag(self):
        for status in (403, 503):
            self.served[INDEX] = status
            result = self.pm(self.project, "add", URL + "@v0.1.0")
            self.assertIn("warning: Rattlery answered %d" % status, result.stdout)
            self.lock.unlink()
        self.hub.shutdown()
        self.hub.server_close()
        result = self.pm(self.project, "add", URL + "@v0.1.0")
        self.assertIn("warning: cannot reach Rattlery", result.stdout)
        self.assertTrue(self.entry()["source"].startswith("git+"))

    def test_add_stays_right_about_the_source(self):
        self.tag("v0.3.2")
        self.pm(self.project, "add", URL + "@v0.3.2")
        self.tag("v0.3.3")
        manifest = self.project / "rattle.toml"
        manifest.write_text(manifest.read_text().replace("v0.3.2", "v0.3.3"))
        self.pm(self.project, "install")
        self.assertEqual(self.entry()["source"], "git+%s?tag=v0.3.3" % URL)
        manifest.write_text(manifest.read_text().replace(', tag = "v0.3.3"', ""))
        self.lock.write_text(self.lock.read_text().replace("v0.3.3", "v0.3.2"))
        self.pm(self.project, "install")
        self.assertTrue(self.entry()["source"].startswith("git+"))
        output = self.pm(self.project, "add", URL).stdout  # untagged: the newest tag
        self.assertTrue(self.entry()["source"].startswith("rattlery+"))
        self.assertIn("https://rattlery.dev/packages/github.com/rattlery/hex\n", output)

    def test_an_unreadable_lock_says_how_to_resolve_again(self):
        self.pm(self.project, "add", URL + "@v0.3.3")
        self.lock.write_bytes(self.lock.read_bytes().replace(b"\xe2\x80\x94", b"\x97"))
        self.pm(self.project, "install")  # a lock as Windows writes it
        for text in (b"\xff", b'[[package]]\nname = "hex"\nsource = 3\n'):
            self.lock.write_bytes(text)
            result = self.pm(self.project, "install", expected=1)
            self.assertIn("Delete it to resolve everything again", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


class Ed25519Tests(unittest.TestCase):
    def test_rfc_8032_vector_1(self):
        pm = load_script()
        key = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        signature = bytes.fromhex(
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
        self.assertTrue(pm.ed25519_verify(key, b"", signature))
        self.assertFalse(pm.ed25519_verify(key, b"x", signature))


class ImportWarningTests(unittest.TestCase):
    def test_warns_only_when_the_signed_entry_names_an_import(self):
        pm = load_script()
        row = json.dumps({"index": 0, "sha256": SHA, "vers": "0.1.0"}).encode()
        for publisher, warned in (("import:github:1", True), ("acme", False)):
            served = {
                "/index/github.com/acme/geo": row,
                "/log/checkpoint.witnessed": b"",
                "/log/entries/0": json.dumps({
                    "kind": "publish", "name": "github.com/acme/geo", "version": "0.1.0",
                    "sha256": SHA, "size": 1, "publisher": {"github": publisher}}).encode(),
                "/v0/log/proof/0?size=1": b'{"proof": []}',
            }
            with tempfile.TemporaryDirectory() as temp, \
                    mock.patch.dict(os.environ, {"RATTLE_PM_RATTLERY": ""}), \
                    mock.patch.object(pm, "STORE", Path(temp)), \
                    mock.patch.object(pm, "open_checkpoint", return_value=(1, b"")), \
                    mock.patch.object(pm, "check_inclusion", return_value=True), \
                    mock.patch.object(pm, "rattlery_get",
                                      lambda host, path, *a, **k: served[path]):
                pm.store_dir("geo", SHA).mkdir()
                warn = pm.from_rattlery("geo", "https://github.com/acme/geo", "v0.1.0", {})[3]
                self.assertEqual("operator imported" in (warn or ""), warned, warn)


class ExtractTests(unittest.TestCase):
    def test_refuses_links_and_paths_outside_the_folder(self):
        pm = load_script()
        link = tarfile.TarInfo("link")
        link.type, link.linkname = tarfile.SYMTYPE, "target"
        for member in (tarfile.TarInfo("../out"), tarfile.TarInfo("/out"),
                       tarfile.TarInfo("a\\..\\out"), tarfile.TarInfo(".git/config"), link):
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w") as tar:
                tar.addfile(member)
            with tempfile.TemporaryDirectory() as temp:
                with self.assertRaises(SystemExit, msg=member.name):
                    pm.extract(data.getvalue(), Path(temp) / "tree")
                self.assertEqual(list(Path(temp).rglob("*")), [])


if __name__ == "__main__":
    unittest.main()
