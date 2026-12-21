import argparse
import hashlib
import re
import stat
from pathlib import Path, PurePosixPath

from mcp.server.fastmcp import FastMCP


def digest_file(root, path):
    if (
        not isinstance(path, str)
        or not path
        or "\\" in path
        or ":" in path
        or path.startswith("/")
        or any(x in ("", ".", "..") for x in path.split("/"))
    ):
        raise ValueError("relative path required")
    root = Path(root).resolve(strict=True)
    cur = root
    for part in PurePosixPath(path).parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError("symlink rejected")
    if not cur.resolve(strict=True).is_relative_to(root):
        raise ValueError("outside root")
    s = cur.stat()
    if not stat.S_ISREG(s.st_mode) or s.st_size > 8 * 1024 * 1024:
        raise ValueError("not regular file or size limit")
    with cur.open("rb") as f:
        data = f.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("size limit")
    return {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def server(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("root directory required")
    m = FastMCP("BoundedArtifactMCP")

    @m.tool()
    def artifact_digest(path: str) -> dict:
        """Return byte length and SHA256 for one authorized relative file."""
        return digest_file(root, path)

    @m.tool()
    def verify_digest(path: str, expected_sha256: str) -> dict:
        """Compare a supplied SHA256 against an authorized relative file."""
        if not re.fullmatch("[0-9a-fA-F]{64}", expected_sha256):
            raise ValueError("digest must be 64 hex digits")
        result = digest_file(root, path)
        result["matches"] = result["sha256"] == expected_sha256.lower()
        return result

    return m


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--root", type=Path, required=True)
    ns = a.parse_args(argv)
    server(ns.root).run(transport="stdio")


if __name__ == "__main__":
    main()
