<h1 align="center">BoundedArtifactMCP</h1>

<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong> · <a href="examples/">示例</a> · <a href="tests/">测试</a></p>

<p align="center"><img src="assets/banner.zh-CN.svg" alt="examples 内 a.txt 的三个字节 abc 与清单一致。" width="960"></p>

<p align="center"><strong>限定可读目录，按可信清单核对交付文件。</strong></p>

<p align="center"><img src="assets/badges.zh-CN.svg" alt="Python 3.11+ · 运行依赖 1 · 版本 0.1.0 · Ruff 0.17.8 · 许可 0BSD" width="531"></p>

**一分钟核对交付清单** · 安装 MCP SDK 后，将可读目录设为 `examples`。用[本地清单](examples/manifest.json)核验 `examples/a.txt` 中的三个字节 `abc`。

```bash
python boundedartifactmcp.py --root examples --verify-manifest examples/manifest.json
```

```text
{"checked": 1, "matches": true, "mismatches": []}
```

每次检查 1 至 16 个普通文件，每个文件不超过 8 MiB。预期摘要应来自可信来源。

[快速开始](#快速开始) · [集成方式](#集成方式) · [输入与输出](#输入与输出) · [命令行参考](#命令行参考) · [适用范围与限制](#适用范围与限制) · [开发与验证](#开发与验证)

## 为什么使用 BoundedArtifactMCP

智能体需要确认 `a.txt` 的三个字节是否与预期一致。客户端可以请求摘要，也可以提供预期摘要并取得比对结果。响应里不包含文件内容。

- 同名文件被替换，单看文件名无法察觉。
- 工作流只需要摘要，却把整个私有导出文件发给了客户端。
- 相对路径写错，指向了授权共享目录之外。

![服务按大小和 SHA-256 核对 a.txt，读取前拒绝路径 ../outside。](assets/concept.zh-CN.svg)

## 快速开始

在仓库根目录运行，使用 Python 3.11+ · `mcp>=1.20,<2`。

图中的第二个调用故意使用越界路径，预期退出码为 `2`。SDK 测试会在独立目录中写入相同的字节。

```bash
python -m pip install .
boundedartifactmcp --root examples --digest a.txt
python tools/check_release.py
```

![清单比对通过，父目录路径被拒，已安装的 stdio 服务通过自检。](assets/demo.zh-CN.svg)

原始示例见[集成记录](examples/integration-receipt.json)。

## 集成方式

`digest_file` 每次最多读取 64 KiB，计算摘要前后都会核对文件描述符对应的元数据。`artifact_digest` 返回相对路径、字节数和 SHA-256。`verify_digest` 另返回布尔值 `matches`。

```python
from boundedartifactmcp import digest_file
from hashlib import sha256

result = digest_file("examples", "a.txt")
assert result["bytes"] == 3
assert result["sha256"] == sha256(b"abc").hexdigest()
```

### MCP 客户端
先安装命令，把以下路径替换为已授权的目录。若客户端的 PATH 不同，可使用可执行文件完整路径。Windows 路径中的反斜杠需要转义。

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

以 `{"path":"a.txt"}` 调用 `artifact_digest`，或增加 `expected_sha256` 调用 `verify_digest`。也可用 `python boundedartifactmcp.py --root examples` 直接启动服务。进程会等待 MCP 客户端连接，按 Ctrl+C 停止。

安装完成后，可在工作流中加入这一步。

```yaml
- name: Verify the installed MCP server
  run: python tools/check_release.py
```

### 检查一批交付文件

```python
from boundedartifactmcp import verify_manifest
import json
from pathlib import Path

entries = json.loads(Path("examples/manifest.json").read_text(encoding="utf-8"))
assert verify_manifest("examples", entries)["matches"]
```

每项字段须与 `artifact_digest` 的返回值完全一致。工具会先验证整份清单，再读取文件。本地 JSON 上限为 64 KiB，拒绝重复字段与重复路径字符串。每个不匹配项会给出 `path`、`bytes_match` 和 `sha256_match`。文件不可用时终止本次检查。各项依次核验，无法保证它们来自同一时刻的原子快照。

若需要第三个 MCP 工具，请加 `--enable-manifest` 启动服务，并用 `{"entries":[...]}` 调用 `verify_manifest`。客户端直接提供清单内容，不能指定服务端的清单文件路径。默认服务仍保留原来的两个工具。

## 输入与输出

| 字段 | 约束与含义 |
|---|---|
| `--root` | 仅指定专用只读目录，并确认上级路径可信。客户端中请使用绝对路径。 |
| `path` | 根目录下的 POSIX 风格相对文件路径。拒绝空段、反斜杠、冒号、单点及上级目录段。 |
| `expected_sha256` | 必须是 64 位十六进制字符串，大小写均可。格式正确但不同会返回 `matches: false`。 |
| `bytes, sha256` | 常规文件最多 8 MiB。文件不可用或路径不安全时返回工具错误。 |

```json
{
  "path": "a.txt",
  "bytes": 3,
  "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
}
```

## 命令行参考

| 参数 | 作用 |
|---|---|
| `--root DIR` | 必选。单独提供时启动 MCP 标准输入输出服务，直到客户端断开。 |
| `--digest PATH` | 一次性检查相对路径，输出 JSON。 |
| `--verify-manifest JSON` | 一次性核验本地清单，清单路径相对当前工作目录。 |
| `--enable-manifest` | 启用第三个 stdio 工具，与两种一次性检查模式互斥。 |
| `--version` | 显示版本号。 |
| `-h, --help` | 查看参数和用法。 |

| 退出码 | 含义 |
|---|---|
| `0` | 已返回摘要或服务正常结束。 |
| `1` | 至少一个文件与清单不符。 |
| `2` | 命令参数无效、制品不可用或根目录有误。MCP 工具错误通过协议返回。 |

## 适用范围与限制

支持的 POSIX 系统使用目录描述符并禁止跟随链接。Windows 拒绝符号链接和重解析点，需要稳定的文件系统。应使用专用共享目录，避开主目录和密钥。硬链接和恶意并发改动需要更强的隔离。摘要相同无法单独证明发布者身份。

## 开发与验证

请在独立环境中运行，并确保 `dist/` 为空。[CI](.github/workflows/ci.yml) 覆盖 Linux、Windows 和 macOS 上的 Python 3.11、3.12。

```bash
python -m pip install build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m build
python -m pip install dist/*.whl
python -m unittest discover -s tests -v
python tools/check_release.py
```

上面的 wheel 通配符适用于 Bash。在 PowerShell 中请填写生成的 wheel 文件完整路径。

[贡献说明](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [GitHub Actions](https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml)

## 许可证

[0BSD](LICENSE)
