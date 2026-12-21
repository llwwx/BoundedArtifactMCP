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

Run `boundedartifactmcp --root /path/to/dedicated/share`. Configure an MCP client with this command and root argument. It exposes artifact_digest(path) and verify_digest(path,expected_sha256); only regular files inside the configured directory are accepted.

## Scope and limits

Only expose a dedicated directory you authorize. No file content or write tools, maximum 8 MiB per file, reject symlink paths, traversal and device files. Assumes a trusted stable filesystem; not a security boundary against concurrent file substitution.

## Verification

```sh
python -m unittest discover -s tests -v
python -m pip install build
python -m build
```



License: 0BSD.

See [actual local integration receipt](examples/integration-receipt.json).
