# BoundedArtifactMCP · 只读受限路径 MCP 服务

![实际验证结果](assets/demo.svg)

只读受限路径 MCP 服务。Python 3.11+，先在仓库目录执行 `python -m pip install .`。接入和运行方式见[英文完整说明](README.md)。附带测试、源码和 0BSD 许可证。

使用 `boundedartifactmcp --root /path/to/share` 启动 MCP stdio 服务。仅暴露指定目录内文件的字节数与 SHA256 摘要（上限 8 MiB），不返回内容，不提供写入工具。客户端配置例子见英文 README。请使用专用只读目录；Windows 上仍依赖稳定文件系统。
