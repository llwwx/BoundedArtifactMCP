<h1 align="center">BoundedArtifactMCP</h1>

<p align="center"><strong>只向智能体提供工件摘要，而非任意文件读取权限。</strong></p>

<p align="center">
  <a href="https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB">
  <a href="LICENSE"><img alt="License: 0BSD" src="https://img.shields.io/badge/License-0BSD-27A07D"></a>
</p>

<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong> · <a href="examples/">示例</a> · <a href="tests/">测试</a></p>

<p align="center"><img src="assets/demo.svg" alt="真实本地验证结果" width="850"></p>

## 安装

需要 Python 3.11+；从源码安装：

```bash
git clone https://github.com/llwwx/BoundedArtifactMCP.git
cd BoundedArtifactMCP
python -m pip install .
```

## 功能定位

当智能体只需要确认生成工件是否与参考摘要一致时，开放任意文件读取能力是不必要的风险。BoundedArtifactMCP 通过模型上下文协议（MCP）提供两个范围明确的工具。

| 工具 | 输入 | 输出 |
| --- | --- | --- |
| `artifact_digest` | 相对路径 | 路径、字节数、SHA-256 摘要 |
| `verify_digest` | 相对路径与预期 SHA-256 | 同样的元数据及布尔值 `matches` |

不返回文件内容，不提供写入工具；拒绝超过 8 MiB 的文件。

## 快速开始

启动服务，授权范围限定到独立共享目录：

```bash
boundedartifactmcp --root /path/to/share
```

这是 **MCP stdio** 服务，通过标准输入输出与客户端通信；它不会开启网络端口或网页。手动运行时可用 Ctrl+C 停止。

在兼容的 MCP 客户端中配置以下条目，将路径替换为实际授权目录的绝对路径：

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

若客户端无法找到命令，填写可执行文件的绝对路径（Windows 必要时包含 `.exe`），JSON 中的反斜杠需要转义。

### 调用示例

在授权目录创建文件 `a.txt`，内容恰好为三个字节 `abc`，末尾不加换行。调用 `artifact_digest`，输入：

```json
{"path": "a.txt"}
```

实际摘要结果：

```json
{
  "path": "a.txt",
  "bytes": 3,
  "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
}
```

再把该路径和摘要（作为 `expected_sha256`）传给 `verify_digest`，会返回 `"matches": true`。摘要不同则返回 false；路径或文件无效则返回工具错误。

源码安装后可运行 `python tools/check_release.py` 进行端到端验证：真实 MCP SDK 从临时目录连接已安装的服务，核对摘要正确性与越界路径拒绝行为。参见[实际集成记录](examples/integration-receipt.json)。

## 安全设计与适用边界

- 仅接受授权根目录下的 POSIX 风格相对路径；拒绝绝对路径、路径穿越和非法路径。
- 仅支持普通文件，每次最多处理 8 MiB；流式计算摘要，并检测常见的读取期间文件变化。
- 在支持相关接口的 POSIX 平台上，采用基于目录文件描述符的路径解析及 no-follow 标志；Windows 采用稳定文件系统下的回退方案，拒绝符号链接和重解析点。
- 工具错误信息不包含服务端绝对根路径。

应使用专用的、来源可信的只读共享目录。工具**不是完整文件系统沙箱**，不能保证应对恶意的并发路径替换、硬链接或错误配置的根目录。不要将个人主目录、密钥目录直接共享。SHA-256 相等意味着字节一致，不代表文档来源可信或其中的陈述真实。

## 开发与验证

```bash
python -m unittest discover -s tests -v
python -m pip install build
python -m build
```

[GitHub Actions](https://github.com/llwwx/BoundedArtifactMCP/actions/workflows/ci.yml) 验证 Linux、Windows、macOS 上的构建与测试。查看[贡献指南](CONTRIBUTING.md)、[更新记录](CHANGELOG.md)及[开源许可证](LICENSE)。

欢迎提交可独立复现的缺陷与最小测试样例；请勿附带私有数据、密钥或敏感工件。
