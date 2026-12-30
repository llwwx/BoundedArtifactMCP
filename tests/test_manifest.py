import asyncio
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from boundedartifactmcp import LIMIT, digest_file, main, verify_manifest


class Manifest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "a").write_bytes(b"abc")
        self.entry = digest_file(self.root, "a")

    def test_empty_files_uppercase_and_multiple_mismatches(self):
        (self.root / "zero").write_bytes(b"")
        other = digest_file(self.root, "zero")
        self.entry["sha256"] = self.entry["sha256"].upper()
        self.assertTrue(verify_manifest(self.root, [self.entry, other])["matches"])
        other["bytes"] = 1
        self.entry["sha256"] = "0" * 64
        self.assertEqual(
            verify_manifest(self.root, [other, self.entry])["mismatches"],
            [
                dict(path="zero", bytes_match=False, sha256_match=True),
                dict(path="a", bytes_match=True, sha256_match=False),
            ],
        )

    def test_validation_before_io(self):
        with patch("boundedartifactmcp.digest_file") as read:
            for change in (
                {"path": "../outside"},
                {"path": "a"},
                {"bytes": True},
                {"bytes": -1},
                {"bytes": LIMIT + 1},
                {"sha256": "X" * 64},
                {"extra": 1},
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    verify_manifest(self.root, [self.entry, {**self.entry, "path": "b", **change}])
            for value in (None, [], [self.entry] * 17, [False]):
                with self.assertRaises(ValueError):
                    verify_manifest(self.root, value)
            read.assert_not_called()

    def test_sixteen_files_and_unavailable(self):
        entries = []
        for i in range(16):
            (self.root / str(i)).write_bytes(b"abc")
            entries.append(dict(self.entry, path=str(i)))
        self.assertEqual(verify_manifest(self.root, entries)["checked"], 16)
        with self.assertRaisesRegex(ValueError, "unavailable") as e:
            verify_manifest(self.root, [dict(self.entry, path="missing")])
        self.assertNotIn(str(self.root), str(e.exception))

    def test_cli_mismatch_and_malformed_manifest(self):
        p = self.root / "manifest.json"
        args = ["--root", str(self.root), "--verify-manifest", str(p)]
        with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()):
            p.write_text(json.dumps([dict(self.entry, bytes=1)]), encoding="utf8")
            self.assertEqual(main(args), 1)
            self.assertFalse(json.loads(output.getvalue())["matches"])
            for payload in ('[{"x":1,"x":2}]', "[NaN]", " " * 65537, "[", "[]"):
                p.write_text(payload, encoding="utf8")
                self.assertEqual(main(args), 2)

    def test_opt_in_stdio_roundtrip(self):
        async def exercise():
            script = Path(__file__).resolve().parents[1] / "boundedartifactmcp.py"
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(script), "--root", str(self.root), "--enable-manifest"],
            )
            async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
                await session.initialize()
                result = await session.call_tool("verify_manifest", {"entries": [self.entry]})
                self.assertFalse(result.isError)
                self.assertTrue(json.loads(result.content[0].text)["matches"])
                bad = await session.call_tool(
                    "verify_manifest", {"entries": [dict(self.entry, path="../outside")]}
                )
                self.assertTrue(bad.isError)

        asyncio.run(asyncio.wait_for(exercise(), timeout=30))
