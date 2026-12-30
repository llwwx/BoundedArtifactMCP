<h1 align="center">BoundedArtifactMCP</h1>

<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> · <a href="examples/">Examples</a> · <a href="tests/">Tests</a></p>

<p align="center"><img src="assets/banner.svg" alt="The three bytes abc in a.txt match the manifest inside examples." width="960"></p>

<p align="center"><strong>Check an artifact against a trusted manifest without exposing the rest of the filesystem.</strong></p>

<p align="center"><img src="assets/badges.svg" alt="Python 3.11+ · Dependencies 1 · Version 0.1.0 · Ruff 0.17.8 · License 0BSD" width="635"></p>

**One-minute receipt check** · Install the MCP SDK and point the CLI at `examples`. Verify the three bytes `abc` in `examples/a.txt` against the [local manifest](examples/manifest.json).

```bash
python boundedartifactmcp.py --root examples --verify-manifest examples/manifest.json
```

```text
{"checked": 1, "matches": true, "mismatches": []}
```

Each request checks 1–16 regular files of at most 8 MiB each. A digest is useful only when the expected receipt comes from a trusted source.

[Quick start](#quick-start) · [Integration](#integration) · [Data contract](#data-contract) · [CLI reference](#cli-reference) · [Scope and limits](#scope-and-limits) · [Development and verification](#development-and-verification)

## Why BoundedArtifactMCP?

An agent needs to confirm that `a.txt` contains the expected three bytes. A client can ask for its digest or supply a reference digest and receive a match flag. The response omits the file contents.

- A repeated filename hides a changed artifact.
- A workflow shares the contents of a private export when only a digest was needed.
- A malformed relative path points outside the designated share.

![The server compares a.txt by size and SHA-256, while ../outside is rejected before reading.](assets/concept.svg)

## Quick start

From the repository root, use Python 3.11+ · `mcp>=1.20,<2`.

The second call in the demonstration intentionally goes outside the share and exits `2`. The SDK test uses an isolated directory containing the same bytes.

```bash
python -m pip install .
boundedartifactmcp --root examples --digest a.txt
python tools/check_release.py
```

![The manifest matches, a parent path fails and the installed stdio server passes its checks.](assets/demo.svg)

See the [integration receipt](examples/integration-receipt.json) for the original example.

## Integration

`digest_file` streams one regular file in blocks of at most 64 KiB. It compares the descriptor metadata before and after hashing. `artifact_digest` returns path, bytes and SHA-256. `verify_digest` adds a Boolean `matches` for a supplied digest.

```python
from boundedartifactmcp import digest_file
from hashlib import sha256

result = digest_file("examples", "a.txt")
assert result["bytes"] == 3
assert result["sha256"] == sha256(b"abc").hexdigest()
```

### MCP client
Install the command first. Replace the path below with an authorized directory. Use the full executable path if the client has a different PATH. Escape backslashes on Windows.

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

Call `artifact_digest` with `{"path":"a.txt"}` or add `expected_sha256` to call `verify_digest`. To start the server directly, use `python boundedartifactmcp.py --root examples`. It waits for an MCP client. Use Ctrl+C to stop it.

After installation, add this step to your workflow.

```yaml
- name: Verify the installed MCP server
  run: python tools/check_release.py
```

### Verify a delivery

```python
from boundedartifactmcp import verify_manifest
import json
from pathlib import Path

entries = json.loads(Path("examples/manifest.json").read_text(encoding="utf-8"))
assert verify_manifest("examples", entries)["matches"]
```

Each entry uses exactly the fields returned by `artifact_digest`. Validate the entire list before opening any artifact. The local JSON file is limited to 64 KiB. Duplicate fields or repeated path strings fail validation. Each mismatched entry gives `path`, `bytes_match` and `sha256_match`. Unavailable files abort the request. Checks are sequential and do not provide a single atomic snapshot.

To expose the third MCP tool, start the server with `--enable-manifest` and call `verify_manifest` with `{"entries":[...]}`. MCP accepts the entries themselves, never a client-supplied manifest filename. The standard server keeps its two original tools.

## Data contract

| Field | Contract |
|---|---|
| `--root` | Authorize a dedicated read-only folder with trusted ancestry. Use an absolute path in the client. |
| `path` | POSIX-style relative file path below the root. Empty components, backslashes, colons, dots and parent segments are rejected. |
| `expected_sha256` | Exactly 64 hex digits in either case. A valid unequal digest returns `matches: false`. |
| `bytes, sha256` | At most 8 MiB per regular file. An unavailable or unsafe file yields a tool error. |

```json
{
  "path": "a.txt",
  "bytes": 3,
  "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
}
```

## CLI reference

| Argument | Behavior |
|---|---|
| `--root DIR` | Required. With no other options the process serves MCP over stdio until the client disconnects. |
| `--digest PATH` | One-shot local check returning JSON for a relative artifact path. |
| `--verify-manifest JSON` | Check the local receipt list once. The manifest filename is relative to the working directory. |
| `--enable-manifest` | Enable the additional stdio tool. Mutually exclusive with both one-shot modes. |
| `--version` | Show the release version. |
| `-h, --help` | List options and usage. |

| Exit | Meaning |
|---|---|
| `0` | Digest returned, or normal server shutdown. |
| `1` | One or more artifact receipts disagree. |
| `2` | Bad arguments, unavailable artifact or invalid root for a CLI call. MCP tool errors travel in the protocol. |

## Scope and limits

On supported POSIX systems, traversal uses directory descriptors and no-follow flags. Windows rejects symlinks and reparse points and requires a stable filesystem. Use a dedicated share, away from home folders and secrets. Hard links and hostile concurrent changes require stronger isolation. A matching digest alone cannot authenticate a publisher.

## Development and verification

Use a fresh environment and a clean `dist/` directory. [CI](.github/workflows/ci.yml) covers Python 3.11 and 3.12 on Linux, Windows and macOS.

```bash
python -m pip install build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m build
python -m pip install dist/*.whl
python -m unittest discover -s tests -v
python tools/check_release.py
```

The wheel wildcard above uses Bash. In PowerShell pass the full path to the built wheel.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [GitHub Actions](https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml)

## License

[0BSD](LICENSE)
