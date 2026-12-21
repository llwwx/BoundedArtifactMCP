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
