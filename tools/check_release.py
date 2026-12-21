"""Use the real MCP SDK against the installed server from a foreign cwd."""

import asyncio
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check():
    exe = shutil.which("boundedartifactmcp")
    if not exe:
        raise SystemExit("installed CLI not found")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "share"
        root.mkdir()
        (root / "a.txt").write_bytes(b"abc")
        server = StdioServerParameters(command=exe, args=["--root", str(root)], cwd=d)
        async with stdio_client(server) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()
                ok = await session.call_tool(
                    "verify_digest",
                    {"path": "a.txt", "expected_sha256": hashlib.sha256(b"abc").hexdigest()},
                )
                if ok.isError or not json.loads(ok.content[0].text)["matches"]:
                    raise SystemExit("valid artifact failed")
                bad = await session.call_tool("artifact_digest", {"path": "../outside"})
                if not bad.isError:
                    raise SystemExit("traversal accepted")


asyncio.run(asyncio.wait_for(check(), timeout=30))
print("Installed MCP stdio server: digest and traversal checks passed")
