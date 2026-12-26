# 开发与验证

新入口位于 `src/agl/`。在独立 Python 3.11+ 环境中从仓库根目录运行。

```sh
python -m pip install ".[dev]"
python -m build
python -m mypy
python -m ruff check src tests
python -m coverage run -m pytest
python -m coverage report -m
```

默认测试经官方 SDK 使用模拟 HTTP 响应。实连测试单独运行，不读取正式工作区。仅在一次性、仅监听回环地址的 OpenViking 0.6.0 测试实例中执行。服务使用 `api_key` 模式，需要能完成目录索引的嵌入服务。通过环境变量 `AGL_TEST_PORT` 和 `AGL_TEST_ROOT` 提供端口和测试实例的根密钥。测试创建随机账号和虚构用户，在该账号内撤销读者授权。测试数据留在隔离环境供人工核对，产品命令不接收根密钥。

```sh
python tests/live_openviking.py
python tests/live_intake.py
```

首个脚本检查工作区浏览、手工保存与权限。第二个脚本启动本机模拟 RAGFlow 接口，在同一持续接收进程中修改手册，随后从新进程读取。它还检查成员无法绕过 AGL 直接读私有副本，并检查停用后不再请求来源。两者均从仓库根目录运行。

需要实连 Mem0 OSS 时，另在回环地址准备一次性服务。在 `customer` 下准备一条有效记忆，保留至少两条修订事件。设置 `AGL_TEST_MEM_PORT` 和两个不同的 `AGL_TEST_MEM_SYNC`、`AGL_TEST_MEM_READ` 密钥，然后运行第二个脚本。若已有独立测试发布者，可从 Python 调用 `live_intake.smoke(server, change_preference=...)`，让发布者在首轮完成后更新一次虚构偏好，脚本会核对第二版和来源历史。AGL 连接器本身只读。

旧版的源码、说明和验证入口都在 [archive/v0.7](archive/v0.7/README.md)。维护旧版时切到该目录并使用另一套虚拟环境。

上游贡献遵守 [OpenViking 贡献指南](https://github.com/volcengine/OpenViking/blob/main/docs/repository/CONTRIBUTING_CN.md)。提交之前查重，保留最小复现、变更范围和实际验证结果。工作区策略留在这里。收到评审或采用新版 SDK 时更新[上游贡献记录](docs/upstream.md)，其中包含可独立运行的示例和移除兼容配置的条件。
