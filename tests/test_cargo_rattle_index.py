# Copyright 2026 Zdgsd
# SPDX-License-Identifier: Apache-2.0
"""Step 2 of #405: `add NAME[@VERSION]`, `update` and `audit` resolve against
an index folder, in the format of rfcs/0000-package-index.md (the vectors'
valid index). The archives are real zips, so the sha256 and size checks are
exercised, not stubbed."""

import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / "cargo-rattle"
LOADER = importlib.machinery.SourceFileLoader("cargo_rattle", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
crm = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(crm)


def make_archive(folder, name, version, requires=None):
    """Write a real package archive the way `cargo rattle pack` does: the one top
    folder Bazel expects, with Rattle.json at its root. Returns
    (sha256, size)."""
    top = folder / ("%s-%s" % (name, version))
    (top / "src").mkdir(parents=True, exist_ok=True)
    manifest = {"name": name, "version": version,
                "crates": {name: {"path": "."}},
                "requires": requires or {}}
    (top / "Rattle.json").write_text(json.dumps(manifest) + "\n")
    (top / "src" / (name + ".rat")).write_text(
        "// %s %s\nlibrary %s\n" % (name, version, name))
    out = folder / ("%s-%s.zip" % (name, version))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(top / "Rattle.json", top.name + "/Rattle.json")
        z.write(top / "src" / (name + ".rat"), top.name + "/src/" + name + ".rat")
    import hashlib
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    return digest, out.stat().st_size


def write_index(root, packages):
    """packages: {name: [(version, sha, size, requires)]}. Returns the index
    folder path."""
    index = root / "index"
    (index / "packages").mkdir(parents=True)
    (index / "config.json").write_text(json.dumps({"schema": 1}) + "\n")
    for name, versions in packages.items():
        lines = [{"t": "owners", "github": [{"id": 1, "login": "someone"}]}]
        for version, sha, size, requires in versions:
            lines.append({"t": "version", "vers": version,
                          "url": "file://" + str(root / ("%s-%s.zip" % (name, version))),
                          "sha256": sha, "size": size, "crates": [name],
                          "requires": requires or {}})
        if len(versions) > 1:
            # Yank the oldest version, the way the vectors yank http 0.1.0.
            lines.append({"t": "yank", "vers": versions[0][0],
                          "reason": "fixed in a later release"})
        sub = index / "packages" / name[:2]
        sub.mkdir(parents=True, exist_ok=True)
        (sub / (name + ".json")).write_text(
            "\n".join(json.dumps(l) for l in lines) + "\n")
    return index


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cwd = Path.cwd()
        import os
        os.chdir(self.root)

    def tearDown(self):
        import os
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def build(self):
        """ascii 0.2.0; http 0.1.0 (yanked) + 0.1.1 requiring ascii 0.2.0."""
        s1, z1 = make_archive(self.root, "ascii", "0.2.0")
        s2, z2 = make_archive(self.root, "http", "0.1.0", {"ascii": "0.2.0"})
        s3, z3 = make_archive(self.root, "http", "0.1.1", {"ascii": "0.2.0"})
        self.index = write_index(self.root, {
            "ascii": [("0.2.0", s1, z1, {})],
            "http": [("0.1.0", s2, z2, {"ascii": "0.2.0"}),
                     ("0.1.1", s3, z3, {"ascii": "0.2.0"})]})

    def test_cargo_forwards_the_subcommand_name(self):
        self.build()
        subprocess.run([sys.executable, str(SCRIPT), "rattle", "add", "http",
                        "--index", str(self.index)], check=True, capture_output=True)
        lock = json.loads((self.root / "Rattle.json").read_text())
        self.assertEqual(lock["packages"]["http"]["version"], "0.1.1")

    def test_add_name_picks_highest_live_version_and_pulls_requires(self):
        self.build()
        subprocess.run([sys.executable, str(SCRIPT), "add", "http",
                        "--index", str(self.index)], check=True,
                       capture_output=True)
        lock = json.loads((self.root / "Rattle.json").read_text())
        self.assertEqual(lock["packages"]["http"]["version"], "0.1.1")
        self.assertIn("ascii", lock["packages"])
        self.assertEqual(lock["packages"]["ascii"]["version"], "0.2.0")

    def test_add_name_refuses_yanked_version(self):
        self.build()
        proc = subprocess.run([sys.executable, str(SCRIPT), "add", "http@0.1.0",
                               "--index", str(self.index)], capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"yanked", proc.stderr)

    def test_add_name_explicit_version(self):
        self.build()
        subprocess.run([sys.executable, str(SCRIPT), "add", "http@0.1.1",
                        "--index", str(self.index)], check=True,
                       capture_output=True)
        lock = json.loads((self.root / "Rattle.json").read_text())
        self.assertEqual(lock["packages"]["http"]["version"], "0.1.1")

    def test_add_unknown_package_refused(self):
        self.build()
        proc = subprocess.run([sys.executable, str(SCRIPT), "add", "nosuch",
                               "--index", str(self.index)], capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"nosuch", proc.stderr)

    def test_audit_flags_yanked_lock(self):
        self.build()
        (self.root / "Rattle.json").write_text(json.dumps(
            {"packages": {"http": {"version": "0.1.0", "url": "file://x",
                                   "sha256": "y"}}}) + "\n")
        proc = subprocess.run([sys.executable, str(SCRIPT), "audit",
                               "--index", str(self.index)], capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"yanked", proc.stdout + proc.stderr)

    def test_audit_passes_live_lock(self):
        self.build()
        s3, z3 = make_archive(self.root, "http", "0.1.1", {"ascii": "0.2.0"})
        (self.root / "Rattle.json").write_text(json.dumps(
            {"packages": {"http": {"version": "0.1.1", "url": "file://x",
                                   "sha256": s3}}}) + "\n")
        proc = subprocess.run([sys.executable, str(SCRIPT), "audit",
                               "--index", str(self.index)], capture_output=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn(b"live, hash matches", proc.stdout)

    def test_update_check_reports_stale(self):
        self.build()
        (self.root / "Rattle.json").write_text(json.dumps(
            {"packages": {"http": {"version": "0.1.0", "url": "file://x",
                                   "sha256": "y"}}}) + "\n")
        proc = subprocess.run([sys.executable, str(SCRIPT), "update", "--check",
                               "--index", str(self.index)], capture_output=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"stale", proc.stdout)

    def test_update_moves_lock_forward(self):
        self.build()
        (self.root / "Rattle.json").write_text(json.dumps(
            {"packages": {"http": {"version": "0.1.0", "url": "file://x",
                                   "sha256": "y"}}}) + "\n")
        subprocess.run([sys.executable, str(SCRIPT), "update",
                        "--index", str(self.index)], check=True,
                       capture_output=True)
        lock = json.loads((self.root / "Rattle.json").read_text())
        self.assertEqual(lock["packages"]["http"]["version"], "0.1.1")

    def test_add_and_update_prefer_release_over_its_prerelease(self):
        versions = []
        # write_index yanks the first entry; keep both 1.0.0 candidates live.
        for version in ("0.9.0", "1.0.0-rc.1", "1.0.0"):
            sha, size = make_archive(self.root, "http", version)
            versions.append((version, sha, size, {}))
        index = write_index(self.root, {"http": versions})

        def run(*args):
            subprocess.run([sys.executable, str(SCRIPT), *args, "--index", str(index)],
                           check=True, capture_output=True)
            lock = json.loads((self.root / "Rattle.json").read_text())
            return lock["packages"]["http"]["version"]

        self.assertEqual(run("add", "http"), "1.0.0")
        self.assertEqual(run("update", "--check"), "1.0.0")
        self.assertEqual(run("add", "http@1.0.0-rc.1"), "1.0.0-rc.1")
        self.assertEqual(run("update"), "1.0.0")

    def test_prerelease_ordering(self):
        key = crm.version_key
        versions = ["0.9.9", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta",
                    "1.0.0-rc.2", "1.0.0-rc.10", "1.0.0"]
        for lower, higher in zip(versions, versions[1:]):
            self.assertLess(key(lower), key(higher), (lower, higher))
        self.assertEqual(key("1.0.0+build.3"), key("1.0.0"))

    def test_version_ordering_is_numeric(self):
        self.assertEqual(crm.version_key("0.10.0") > crm.version_key("0.9.0"), True)
        self.assertEqual(crm.version_key("0.1.10") > crm.version_key("0.1.9"), True)


if __name__ == "__main__":
    unittest.main()
