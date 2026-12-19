# Copyright 2026 Zdgsd
# SPDX-License-Identifier: Apache-2.0

import hashlib
import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "rattle-pm"
LOADER = importlib.machinery.SourceFileLoader("rattle_pm", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
rattle_pm = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(rattle_pm)


class ContentHashTests(unittest.TestCase):
    def test_full_sha256_and_canonical_framing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "nested").mkdir()
            (root / "nested" / "item.txt").write_bytes(b"hello")

            path = b"nested/item.txt"
            data = b"hello"
            expected = hashlib.sha256(
                len(path).to_bytes(8, "big")
                + path
                + len(data).to_bytes(8, "big")
                + data
            ).hexdigest()

            actual = rattle_pm.content_hash(root)
            self.assertEqual(actual, "sha256:" + expected)
            self.assertEqual(len(actual), len("sha256:") + 64)

    def test_same_tree_in_different_roots_has_same_hash(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            for root in (Path(first), Path(second)):
                (root / "src").mkdir()
                (root / "src" / "lib.rt").write_text("pub fn answer() -> u32 { 42 }\n", encoding="utf-8")

            self.assertEqual(rattle_pm.content_hash(first), rattle_pm.content_hash(second))

    def test_git_metadata_is_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "src" / "lib.rt").write_text("answer\n", encoding="utf-8")
            before = rattle_pm.content_hash(root)

            (root / ".git").mkdir()
            (root / ".git" / "config").write_text("remote = changed\n", encoding="utf-8")

            self.assertEqual(before, rattle_pm.content_hash(root))

    def test_path_and_content_changes_change_the_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.txt").write_bytes(b"one")
            original = rattle_pm.content_hash(root)

            (root / "a.txt").write_bytes(b"two")
            changed_content = rattle_pm.content_hash(root)
            self.assertNotEqual(original, changed_content)

            (root / "a.txt").rename(root / "b.txt")
            changed_path = rattle_pm.content_hash(root)
            self.assertNotEqual(changed_content, changed_path)


if __name__ == "__main__":
    unittest.main()
