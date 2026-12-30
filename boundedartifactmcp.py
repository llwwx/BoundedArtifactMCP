import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath

from mcp.server.fastmcp import FastMCP

LIMIT = 8 * 1024 * 1024


def _validate_path(path):
    if (
        not isinstance(path, str)
        or not path
        or "\\" in path
        or ":" in path
        or "\0" in path
        or path.startswith("/")
        or any(x in ("", ".", "..") for x in path.split("/"))
    ):
        raise ValueError("relative path required")
    return PurePosixPath(path).parts


def _open_posix(root, parts):
    # Traverse relative to directory handles, not an already checked string path.
    # O_NOFOLLOW on every segment closes the check/open symlink race; nonblocking
    # avoids hanging if an attacker replaces a regular file with a FIFO.
    flags = os.O_RDONLY | os.O_NOFOLLOW
    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            next_fd = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return os.open(parts[-1], flags | os.O_NONBLOCK, dir_fd=fd)
    finally:
        os.close(fd)


def _open_fallback(root, parts):
    # Windows has no equivalent stdlib descriptor-relative traversal.
    # Reject symlinks and all reparse points on this stable-filesystem path.
    def reject_alias(entry):
        attrs = entry.lstat()
        if stat.S_ISLNK(attrs.st_mode) or getattr(attrs, "st_file_attributes", 0) & getattr(
            stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0
        ):
            raise ValueError("symlink or reparse point rejected")

    # Compare canonical paths on both sides. Windows temporary directories
    # may be spelled with a DOS 8.3 alias; Path.absolute() does not expand
    # that alias while Path.resolve() does. Check the original root first
    # so canonicalization cannot silently accept a reparse-point root.
    reject_alias(root)
    root = root.resolve(strict=True)
    cur = root
    for part in parts:
        cur /= part
        reject_alias(cur)
    if not cur.resolve(strict=True).is_relative_to(root):
        raise ValueError("outside root")
    # Check regular mode before open as well, to avoid ordinary devices.
    if not stat.S_ISREG(cur.stat().st_mode):
        raise ValueError("not regular file")
    return os.open(cur, os.O_RDONLY | getattr(os, "O_BINARY", 0))


def _secure_open(root, parts):
    if (
        os.open in os.supports_dir_fd
        and hasattr(os, "O_NOFOLLOW")
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NONBLOCK")
    ):
        return _open_posix(root, parts)
    return _open_fallback(root, parts)


def _identity(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def digest_file(root, path):
    parts = _validate_path(path)
    try:
        root = Path(root).absolute()
        fd = _secure_open(root, parts)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_size > LIMIT:
                raise ValueError("not regular file or size limit")
            digest = hashlib.sha256()
            count = 0
            while count <= LIMIT:
                data = os.read(fd, min(64 * 1024, LIMIT + 1 - count))
                if not data:
                    break
                count += len(data)
                digest.update(data)
            if count > LIMIT:
                raise ValueError("size limit")
            if count != before.st_size or _identity(before) != _identity(os.fstat(fd)):
                raise ValueError("artifact changed during hashing")
        finally:
            os.close(fd)
    except OSError:
        # Do not expose the server's absolute filesystem paths in tool responses.
        raise ValueError("artifact unavailable or unsafe path") from None
    return {"path": path, "bytes": count, "sha256": digest.hexdigest()}


def verify_manifest(root, entries):
    """Check an ordered list of digest receipts without returning file contents."""
    if not isinstance(entries, list) or not 1 <= len(entries) <= 16:
        raise ValueError("manifest must contain 1..16 entries")
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"path", "bytes", "sha256"}:
            raise ValueError("each entry requires path, bytes and sha256")
        path = entry["path"]
        _validate_path(path)
        if path in seen:
            raise ValueError("duplicate artifact path")
        seen.add(path)
        if type(entry["bytes"]) is not int or not 0 <= entry["bytes"] <= LIMIT:
            raise ValueError("invalid byte count")
        if not isinstance(entry["sha256"], str) or not re.fullmatch(
            "[0-9a-fA-F]{64}", entry["sha256"]
        ):
            raise ValueError("digest must be 64 hex digits")
    mismatches = []
    for entry in entries:
        actual = digest_file(root, entry["path"])
        size = entry["bytes"] == actual["bytes"]
        digest = entry["sha256"].lower() == actual["sha256"]
        if not (size and digest):
            mismatches.append({"path": entry["path"], "bytes_match": size, "sha256_match": digest})
    return {"checked": len(entries), "matches": not mismatches, "mismatches": mismatches}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate manifest field")
        result[key] = value
    return result


def _load_manifest(path):
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("manifest exceeds 64 KiB")
    return json.loads(raw.decode("utf8"), object_pairs_hook=_unique)


def server(root, *, enable_manifest=False):
    root = Path(root).absolute()
    attrs = root.lstat()
    if stat.S_ISLNK(attrs.st_mode) or getattr(attrs, "st_file_attributes", 0) & getattr(
        stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0
    ):
        raise ValueError("symlink or reparse point root rejected")
    root = root.resolve(strict=True)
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

    if enable_manifest:

        @m.tool(name="verify_manifest")
        def verify_entries(entries: list[dict]) -> dict:
            """Check 1..16 path, bytes and sha256 receipts inside the authorized root."""
            return verify_manifest(root, entries)

    return m


def main(argv=None):
    a = argparse.ArgumentParser(
        description="Expose bounded artifact metadata and hash verification via MCP stdio."
    )
    a.add_argument("--version", action="version", version="boundedartifactmcp 0.1.0")
    a.add_argument("--root", type=Path, required=True)
    mode = a.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify-manifest",
        type=Path,
        metavar="JSON",
        help="Verify 1..16 expected receipts from a local JSON file",
    )
    mode.add_argument(
        "--enable-manifest",
        action="store_true",
        help="Add the verify_manifest tool to the stdio server",
    )
    mode.add_argument(
        "--digest",
        metavar="PATH",
        help="Print one artifact digest as JSON instead of starting the server",
    )
    ns = a.parse_args(argv)
    try:
        if ns.digest is not None:
            print(json.dumps(digest_file(ns.root, ns.digest), indent=2))
        elif ns.verify_manifest is not None:
            result = verify_manifest(ns.root, _load_manifest(ns.verify_manifest))
            print(json.dumps(result))
            return int(not result["matches"])
        else:
            server(ns.root, enable_manifest=ns.enable_manifest).run(transport="stdio")
    except (ValueError, OSError, RecursionError) as exc:
        import sys

        message = "root unavailable" if isinstance(exc, OSError) else str(exc)
        print("input error:", message, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
