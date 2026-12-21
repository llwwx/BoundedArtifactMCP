<h1 align="center">BoundedArtifactMCP</h1>

<p align="center"><strong>Give agents artifact fingerprints—not arbitrary file access.</strong></p>

<p align="center">
  <a href="https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB">
  <a href="LICENSE"><img alt="License: 0BSD" src="https://img.shields.io/badge/License-0BSD-27A07D"></a>
</p>

<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> · <a href="examples/">Examples</a> · <a href="tests/">Tests</a></p>

<p align="center"><img src="assets/demo.svg" alt="Actual local verification results" width="850"></p>

## Install

Requires Python 3.11+. Install from source:

```bash
git clone https://github.com/llwwx/BoundedArtifactMCP.git
cd BoundedArtifactMCP
python -m pip install .
```

## What it does

An AI agent often only needs to know whether a generated artifact matches a reference digest. Giving it arbitrary file-reading tools exposes more than necessary. BoundedArtifactMCP exposes two narrowly scoped tools through the Model Context Protocol (MCP).

| Tool | Input | Output |
| --- | --- | --- |
| `artifact_digest` | Relative path | Path, byte count and SHA-256 |
| `verify_digest` | Relative path and expected SHA-256 | The same metadata and a Boolean `matches` |

No file contents are returned. There are no write tools, and files larger than 8 MiB are rejected.

## Quick start

Start the server on an explicitly authorized, dedicated folder:

```bash
boundedartifactmcp --root /path/to/share
```

The server speaks **MCP stdio**; it waits for an MCP client rather than serving a web UI or opening a network port. Use Ctrl+C to stop a manually launched process.

Add an entry like this to a compatible client's MCP configuration, replacing the directory with its absolute path:

```json
{
  "mcpServers": {
    "artifact-metadata": {
      "command": "boundedartifactmcp",
      "args": ["--root", "/path/to/share"]
    }
  }
}
```

If your client cannot find the executable, specify its full path (including `.exe` on Windows if needed). Escape Windows backslashes in JSON.

### Call a tool

Create a file named `a.txt` containing exactly the three bytes `abc` (no trailing newline) inside the authorized folder. Call `artifact_digest` with:

```json
{"path": "a.txt"}
```

Actual digest for these bytes:

```json
{
  "path": "a.txt",
  "bytes": 3,
  "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
}
```

Call `verify_digest` with that path and hash as `expected_sha256` to obtain `"matches": true`. A mismatched hash returns false, while an invalid path or unavailable file produces a tool error.

For an automated end-to-end example, run `python tools/check_release.py` after source installation. It connects to the installed executable using the actual MCP SDK from a temporary directory and verifies both permitted hashing and rejected traversal. See the [integration receipt](examples/integration-receipt.json).

## Path and resource boundaries

- Only relative POSIX-style paths inside the configured root are accepted; absolute paths, traversal components and malformed paths are rejected.
- Regular files only, at most 8 MiB per request. The streaming hash is checked for common concurrent modifications.
- On supported POSIX platforms, descriptor-relative traversal and no-follow flags resist symlink substitution. On Windows, a stable-filesystem fallback rejects symlinks and reparse points.
- Verification errors do not expose the absolute server root.

Use a dedicated read-only share whose ancestry you trust. This is **not a general filesystem sandbox** against hostile concurrent filesystem changes, hardlinks or maliciously configured root directories. Do not point it at your home directory or a private credentials store. SHA-256 equality proves matching bytes, not document authenticity or the truth of a claim.

## Development and verification

```bash
python -m unittest discover -s tests -v
python -m pip install build
python -m build
```

[GitHub Actions](https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml) checks builds and tests on Linux, Windows, and macOS. See [Contributing](CONTRIBUTING.md), [Changelog](CHANGELOG.md), and the [0BSD license](LICENSE).

Issues with reproducible counterexamples are welcome; please do not share private datasets, keys, or sensitive artifacts.
