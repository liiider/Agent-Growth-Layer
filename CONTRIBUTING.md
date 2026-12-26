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

默认测试经官方 SDK 使用模拟 HTTP 响应。实连测试单独运行，不读取正式工作区。仅在一次性、仅监听回环地址的 OpenViking 0.6.0 测试实例中执行。服务使用 `api_key` 模式，需要能完成目录索引的嵌入服务。通过环境变量 `AGL_TEST_PORT` 和 `AGL_TEST_ROOT` 提供端口和测试实例的根密钥。测试创建一个随机账号、三个用户、示例文件与会话，并在该账号内撤销读者授权。保留测试数据供人工核对。产品命令只收到一个普通用户的密钥。

```sh
python tests/live_openviking.py
```

旧版的源码、说明和验证入口都在 [archive/v0.7](archive/v0.7/README.md)。维护旧版时切到该目录并使用另一套虚拟环境。

上游贡献遵守 [OpenViking 贡献指南](https://github.com/volcengine/OpenViking/blob/main/docs/repository/CONTRIBUTING_CN.md)。提交之前查重，保留最小复现、变更范围和实际验证结果。工作区策略留在这里。
