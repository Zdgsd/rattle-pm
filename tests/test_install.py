# SPDX-License-Identifier: Apache-2.0

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "rattle-pm"


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "greeter"
        self.lock = self.project / "rattle.lock"
        self.env = dict(
            os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
            GIT_ALLOW_PROTOCOL="file",
        )
        self.env.pop("RATTLE_PM_STORE", None)
        self.pm(self.root, "new", "greeter", "--lib")
        self.pm(self.root, "new", "rattle-json", "--lib")
        self.dep = self.root / "rattle-json"
        self.pm(self.project, "add", self.dep.as_uri() + "@v0.1.0")

    def pm(self, cwd, *args, expected=0):
        result = subprocess.run(
            [sys.executable, SCRIPT, *args], cwd=cwd, env=self.env,
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def git(self, cwd, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@localhost", *args],
            cwd=cwd, env=self.env, text=True,
        ).strip()

    def publish_new_tag(self):
        with (self.dep / "src/lib.rt").open("a", encoding="utf-8") as src:
            src.write("\npub fn extra() -> u32 { 43 }\n")
        self.git(self.dep, "commit", "-qam", "Add function")
        self.git(self.dep, "tag", "-a", "v0.2.0", "-m", "New release")

    def test_fresh_clone_reproduces_both_tagged_dependencies(self):
        other = self.root / "util"
        self.pm(self.root, "new", "util", "--lib")
        self.pm(self.project, "add", other.as_uri() + "@v0.1.0")
        original = self.lock.read_bytes()
        entries = tomllib.loads(original.decode())["package"]
        self.assertCountEqual([e["name"] for e in entries], ["rattle-json", "util"])

        # A fresh install must still check out v0.1.0, not the new default HEAD.
        self.publish_new_tag()
        self.git(self.project, "add", "rattle.toml", "rattle.lock")
        self.git(self.project, "commit", "-qm", "Lock dependencies")
        fresh = self.root / "fresh"
        self.git(self.root, "clone", "-q", self.project, fresh)
        self.assertFalse((fresh / ".rattle").exists())
        self.pm(fresh, "install", "--frozen")
        for entry in entries:
            name = entry["name"]
            rev = self.git(self.root / name, "rev-parse", "v0.1.0^{commit}")
            self.assertEqual(entry["rev"], rev)
            checkout = fresh / self.pm(fresh, "path", name).stdout.strip()
            self.assertEqual(self.git(checkout, "rev-parse", "HEAD"), rev)
            self.assertTrue((checkout / "src/lib.rt").is_file())
        self.pm(fresh, "install")
        self.assertEqual((fresh / "rattle.lock").read_bytes(), original)

    def assert_stale(self):
        before = self.lock.read_bytes()
        result = self.pm(self.project, "install", "--frozen", expected=1)
        self.assertIn("rattle.lock is stale", result.stderr)
        self.assertEqual(self.lock.read_bytes(), before)

    def test_frozen_rejects_changed_tag_then_install_updates_lock(self):
        self.publish_new_tag()
        original = tomllib.loads(self.lock.read_text())["package"][0]
        manifest = self.project / "rattle.toml"
        manifest.write_text(manifest.read_text().replace("v0.1.0", "v0.2.0"))
        self.assert_stale()
        self.pm(self.project, "install")
        entry = tomllib.loads(self.lock.read_text())["package"][0]
        self.assertNotEqual(entry["hash"], original["hash"])
        self.assertEqual(entry["rev"], self.git(self.dep, "rev-parse", "HEAD"))
        self.pm(self.project, "install", "--frozen")

    def test_frozen_rejects_changed_hash_without_repairing_it(self):
        original = self.lock.read_bytes()
        entry = tomllib.loads(original.decode())["package"][0]
        self.lock.write_bytes(original.replace(entry["hash"].encode(), b"sha256:" + b"0" * 64))
        self.assert_stale()
        self.pm(self.project, "install")
        self.assertEqual(self.lock.read_bytes(), original)
