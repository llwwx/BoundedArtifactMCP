"""End-to-end CLI checks and edge cases for boundedartifactmcp."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from boundedartifactmcp import digest_file, main, server

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def cli(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(ROOT / "boundedartifactmcp.py"), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


class TestCLI(unittest.TestCase):
    def test_version_and_module_entry(self):
        direct = cli("--version")
        module = subprocess.run(
            [sys.executable, "-m", "boundedartifactmcp", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=60,
        )
        for result in (direct, module):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "boundedartifactmcp 0.1.0")

    def test_usage_error(self):
        result = cli("--invalid-option")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr.lower())

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_exact_digest_and_empty_file(self):
        (self.root / "empty").write_bytes(b"")
        self.assertEqual(
            digest_file(self.root, "empty"),
            dict(path="empty", bytes=0, sha256=hashlib.sha256(b"").hexdigest()),
        )
        expected = {"path": "a.txt", "bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--root", str(EXAMPLES), "--digest", "a.txt"]), 0)
        self.assertEqual(json.loads(out.getvalue()), expected)

    def test_invalid_segments_and_types(self):
        for name in (
            None,
            False,
            "",
            "/a",
            "./a",
            "a/../b",
            "a//b",
            "a\\b",
            "a:stream",
            "a\0b",
            "a/",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "relative"):
                digest_file(self.root, name)

    def test_cli_errors_do_not_disclose_absolute_paths(self):
        for args in (["--digest", "../outside"], ["--digest", "absent"], []):
            with redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(["--root", str(self.root / "missing"), *args]), 2)
            self.assertNotIn(str(self.root), error.getvalue())

    def test_server_root_must_be_directory(self):
        with self.assertRaisesRegex(ValueError, "directory"):
            server(EXAMPLES / "a.txt")

    def test_stdio_remains_the_default(self):
        with patch("boundedartifactmcp.server") as factory:
            self.assertEqual(main(["--root", str(EXAMPLES)]), 0)
        factory.return_value.run.assert_called_once_with(transport="stdio")

    def test_descriptor_closed_if_read_fails(self):
        with (
            patch("boundedartifactmcp.os.read", side_effect=OSError("failed")),
            patch("boundedartifactmcp.os.close", wraps=os.close) as close,
        ):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                digest_file(EXAMPLES, "a.txt")
        close.assert_called()

    def test_read_bound_when_file_size_changes(self):
        item = self.root / "small"
        item.write_bytes(b"ab")
        with (
            patch("boundedartifactmcp.LIMIT", 2),
            patch("boundedartifactmcp.os.read", return_value=b"abc"),
            self.assertRaisesRegex(ValueError, "size"),
        ):
            digest_file(self.root, "small")
        with (
            patch("boundedartifactmcp.os.read", return_value=b""),
            self.assertRaisesRegex(ValueError, "changed"),
        ):
            digest_file(self.root, "small")

    def test_digest_tools_reject_bad_hex_and_compare_case_insensitively(self):
        tools = {}

        class Registry:
            def tool(self):
                def register(fn):
                    tools[fn.__name__] = fn
                    return fn

                return register

        with patch("boundedartifactmcp.FastMCP", return_value=Registry()):
            server(EXAMPLES)
        obj = tools["artifact_digest"]("a.txt")
        self.assertEqual(set(obj), {"path", "bytes", "sha256"})
        verify = tools["verify_digest"]
        self.assertTrue(verify("a.txt", obj["sha256"].upper())["matches"])
        self.assertFalse(verify("a.txt", "0" * 64)["matches"])
        for invalid in ("", "abc", "z" * 64):
            with self.assertRaisesRegex(ValueError, "64 hex"):
                verify("a.txt", invalid)

    def test_nested_paths_and_directory_inputs(self):
        sub = self.root / "nested"
        sub.mkdir()
        (sub / "ok").write_bytes(b"ok")
        self.assertEqual(digest_file(self.root, "nested/ok")["bytes"], 2)
        with self.assertRaises(ValueError):
            digest_file(self.root, "nested")

    def test_root_link_rejection_before_canonicalization(self):
        import stat
        from types import SimpleNamespace

        with patch(
            "boundedartifactmcp.Path.lstat", return_value=SimpleNamespace(st_mode=stat.S_IFLNK)
        ):
            with self.assertRaisesRegex(ValueError, "symlink"):
                server(self.root)
