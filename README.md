# BoundedArtifactMCP

[![CI](https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml)

> Expose bounded artifact metadata and hash verification via MCP stdio.

![Actual verification receipt](assets/demo.svg)

[中文说明](README.zh-CN.md) · [Tests](tests/) · [License](LICENSE)

## Install

Python 3.11+.

```sh
python -m pip install .
```

## Use

Run `boundedartifactmcp --root /path/to/dedicated/share`. Example MCP client configuration (replace the root and use the absolute executable path if not on the client's PATH):

```json
{
  "mcpServers": {
    "artifact-metadata": {
      "command": "boundedartifactmcp",
      "args": ["--root", "/path/to/dedicated/share"]
    }
  }
}
``` It exposes artifact_digest(path) and verify_digest(path,expected_sha256); only regular files inside the configured directory are accepted.

## Scope and limits

Only expose a dedicated directory you authorize. No file content or write tools, maximum 8 MiB per file, reject symlink paths, traversal and device files. On supported POSIX systems, descriptor-relative traversal with no-follow flags protects against symlink substitution and file reads are bounded and checked for common concurrent edits. Windows uses a stable-filesystem fallback that rejects reparse points. On every platform, use a dedicated read-only share; root ancestry, hardlinks and hostile concurrent filesystem modifications are not a full sandbox boundary.

## Verification

```sh
python -m unittest discover -s tests -v
python -m pip install build
python -m build
```



License: 0BSD.

See [actual local integration receipt](examples/integration-receipt.json).
