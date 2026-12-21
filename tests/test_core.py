import asyncio
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from boundedartifactmcp import digest_file


class TestMCP(unittest.TestCase):
    def test_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "a").write_bytes(b"abc")
            self.assertEqual(digest_file(p, "a")["bytes"], 3)
            with self.assertRaises(ValueError):
                digest_file(p, "../outside")

    def test_real_stdio(self):
        async def check(root):
            module = Path(__file__).resolve().parents[1] / "boundedartifactmcp.py"
            params = StdioServerParameters(
                command=sys.executable, args=[str(module), "--root", str(root)]
            )
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    self.assertEqual(
                        {t.name for t in tools.tools}, {"artifact_digest", "verify_digest"}
                    )
                    result = await session.call_tool(
                        "verify_digest",
                        {"path": "a", "expected_sha256": hashlib.sha256(b"abc").hexdigest()},
                    )
                    self.assertFalse(result.isError)
                    obj = json.loads(result.content[0].text)
                    self.assertTrue(obj["matches"])
                    bad = await session.call_tool("artifact_digest", {"path": "../outside"})
                    self.assertTrue(bad.isError)

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "a").write_bytes(b"abc")
            asyncio.run(asyncio.wait_for(check(p), timeout=25))

    def test_oversized_and_missing_without_root_disclosure(self):
        from boundedartifactmcp import LIMIT

        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "exact").write_bytes(b"x" * LIMIT)
            self.assertEqual(digest_file(p, "exact")["bytes"], LIMIT)
            with (p / "large").open("wb") as dest:
                dest.truncate(LIMIT + 1)
            with self.assertRaisesRegex(ValueError, "size limit"):
                digest_file(p, "large")
            with self.assertRaises(ValueError) as exc:
                digest_file(p, "missing")
            self.assertNotIn(d, str(exc.exception))

    def test_symlink_file_and_directory_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "inside").mkdir()
            (p / "inside" / "a").write_text("test")
            try:
                (p / "linkfile").symlink_to(p / "inside" / "a")
                (p / "linkdir").symlink_to(p / "inside", target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            for path in ("linkfile", "linkdir/a"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    digest_file(p, path)

    def test_fd_identity_not_working_path(self):
        import os
        from unittest.mock import patch

        if os.name == "nt":
            self.skipTest("POSIX open descriptor replacement semantics")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "a").write_bytes(b"abc")
            read = os.read

            def mutate(fd, size):
                data = read(fd, size)
                if data:
                    with (p / "a").open("ab") as f:
                        f.write(b"extra")
                return data

            with patch("boundedartifactmcp.os.read", side_effect=mutate) as mocked:

                def once(fd, size):
                    data = mutate(fd, size)
                    mocked.side_effect = read
                    return data

                mocked.side_effect = once
                with self.assertRaisesRegex(ValueError, "changed during hashing"):
                    digest_file(p, "a")

    def test_fifo_does_not_block(self):
        import os

        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO unavailable")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            os.mkfifo(p / "pipe")
            with self.assertRaisesRegex(ValueError, "not regular"):
                digest_file(p, "pipe")

    def test_fallback_canonicalizes_root_and_file(self):
        from unittest.mock import patch

        from boundedartifactmcp import _open_fallback

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "sub").mkdir()
            (root / "a").write_bytes(b"abc")
            # Deterministically reproduce the lexical-vs-canonical mismatch
            # with a noncanonical root on every OS. Windows short path aliases
            # (e.g. RUNNER~1) produce the same mismatch.
            alias = root / "sub" / ".."
            with patch("boundedartifactmcp._secure_open", side_effect=_open_fallback):
                self.assertEqual(digest_file(alias, "a")["bytes"], 3)

    def test_fallback_still_rejects_root_and_child_symlinks(self):
        from unittest.mock import patch

        from boundedartifactmcp import _open_fallback

        with tempfile.TemporaryDirectory() as d:
            parent = Path(d)
            root = parent / "root"
            root.mkdir()
            (root / "a").write_bytes(b"abc")
            alias = parent / "root-alias"
            try:
                alias.symlink_to(root, target_is_directory=True)
                (root / "link").symlink_to(root / "a")
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with patch("boundedartifactmcp._secure_open", side_effect=_open_fallback):
                with self.assertRaisesRegex(ValueError, "symlink or reparse point"):
                    digest_file(alias, "a")
                with self.assertRaisesRegex(ValueError, "symlink or reparse point"):
                    digest_file(root, "link")
