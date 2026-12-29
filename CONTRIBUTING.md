# 开发与验证

后端位于 `src/agl/`，管理界面位于 `web-studio/`。使用独立的 Python 3.11+ 环境和 Node.js 24，从仓库根目录先构建界面，再打包 Python 服务。

```sh
npm --prefix web-studio ci --ignore-scripts
npm --prefix web-studio run lint
npm --prefix web-studio run build
python -m pip install ".[dev]"
python -m build
python -m mypy
python -m ruff check src tests
python -m ruff format --check src tests
python -m coverage run -m pytest
python -m coverage report -m
```

Python 代码遵循 [OpenViking 代码风格](https://github.com/volcengine/OpenViking/blob/c5223ededa274ec73caa443c0628e4b1ba3411e4/docs/repository/CONTRIBUTING_CN.md#代码风格)。行宽 100 字符，使用 Ruff 和 mypy。公开接口写简短的文档字符串，优先在现有测试中覆盖使用者可观察的行为。AGL 另保留针对 Python 3.11+ 的语法升级检查。

管理界面沿用 OpenViking Studio 的 React、TypeScript 和 Vite 组织方式。`src/app` 负责应用框架，`src/features` 组织业务功能，`src/shared` 放共享接口与组件。构建时先执行类型检查，再将页面写入 `src/agl/server/static/`。[体验版入口](web-studio/src/demo/main.tsx)复用工作区组件，`npm run build:demo` 单独生成 `src/agl/server/sample/index.html`。两个目录随安装包发布，不纳入 Git。可以直接在浏览器中打开示例文件或运行 `agl demo`。真实请求实现与内存示例保持分离，示例不读取服务端配置或个人凭据。

```sh
cd web-studio
npx playwright install chromium
npm test
cd ..
```

Windows 上有 Edge 时也可使用 `$env:AGL_BROWSER = "msedge"` 运行 `npm test`，无需另装 Chromium。[浏览器用例](web-studio/e2e/workspace.spec.ts)启动[本机测试工作区](tests/studio_fixture.py)，使用模拟来源和虚构身份。截图在 `data/studio-browser-*`。

默认测试经官方 SDK 使用模拟 HTTP 响应。实连测试单独运行，不读取正式工作区。仅在一次性、仅监听回环地址的 OpenViking 0.6.0 测试实例中执行。服务使用 `api_key` 模式，需要能完成目录索引的嵌入服务。通过环境变量 `AGL_TEST_PORT` 和 `AGL_TEST_ROOT` 提供端口和测试实例的根密钥。测试创建随机账号和虚构用户，在该账号内撤销读者授权。测试数据留在隔离环境供人工核对，产品命令不接收根密钥。

```sh
python tests/live_openviking.py
python tests/live_intake.py
```

首个脚本检查工作区浏览、手工保存与权限。第二个脚本启动本机模拟 RAGFlow 接口，在同一持续接收进程中修改手册，随后从新进程读取。它还检查成员无法绕过 AGL 直接读私有副本，并检查停用后不再请求来源。两者均从仓库根目录运行。

需要实连 Mem0 OSS 时，另在回环地址准备一次性服务。在 `customer` 下准备一条有效记忆，保留至少两条修订事件。设置 `AGL_TEST_MEM_PORT` 和两个不同的 `AGL_TEST_MEM_SYNC`、`AGL_TEST_MEM_READ` 密钥，然后运行第二个脚本。若已有独立测试发布者，可从 Python 调用 `live_intake.smoke(server, change_preference=...)`，让发布者在首轮完成后更新一次虚构偏好，脚本会核对第二版和来源历史。AGL 连接器本身只读。

## 本机首次共享实连

使用单独的测试项目，要求 Docker 和 Compose、宿主机 8767 端口空闲。以下示例会在测试卷中创建独立 OpenViking 账号，发布一份公开 README 并检查续读、同名更新、邀请、撤权和重新授权。停止后保留测试卷。启动入口和企业版共用构建产物，发布流程对两个架构分别运行。

```sh
export AGL_TEST_PROJECT=agltrialdev
export COMPOSE_PROJECT_NAME="$AGL_TEST_PROJECT"
export AGL_LOCAL_USER=studio-owner
export AGL_IMAGE=agl-studio:local-dev
docker build -t "$AGL_IMAGE" .
docker compose -f deploy/local/compose.yaml up -d --wait --wait-timeout 180
python tests/live_local.py
sh deploy/local/Stop.command
```

## 双源实连

[live_sources.py](tests/live_sources.py) 直接调用 RAGFlow 和 Mem0 OSS。只在一次性的本机环境中执行，使用虚构资料和独立测试凭据。先安装本次构建的 wheel，沿用上面的 OpenViking 设置。脚本会创建新账号，用独立的成员进程打开接收结果，缺少服务或凭据时无法通过。

| 由宿主设置的环境变量 | 一次性测试数据 |
| --- | --- |
| `AGL_TEST_PORT`、`AGL_TEST_ROOT` | 可创建账号、配置目录 ACL 的本机 OpenViking 0.6.0 |
| `AGL_TEST_MEM_PORT`、`AGL_TEST_MEM_SYNC`、`AGL_TEST_MEM_READ` | 本机 Mem0 OSS 的端口和两把不同的密钥。`user_id=customer` 下只有一条有效记忆 `Send SMS` |
| `AGL_TEST_RAGFLOW_PORT`、`AGL_TEST_RAGFLOW_DATASET` | 本机 RAGFlow API 的端口、团队数据集 ID。仅含一份可下载的 UTF-8 文档，正文包含 `Return within 7 days` |
| `AGL_TEST_RAGFLOW_SYNC`、`AGL_TEST_RAGFLOW_READ`、`AGL_TEST_RAGFLOW_DENIED` | 三个不同测试身份的密钥。前两者能读取该数据集和文档，第三个身份能登录但无权读取该数据集 |
| `AGL_TEST_INTERVAL` | 可选，默认 90 秒。留出发布两处修订和 RAGFlow 完成自身同步的时间，手动操作可预先调长 |

从仓库根目录运行 `python tests/live_sources.py`。出现 `First pair received. Publish both revisions now.` 后，由独立发布者把同一条记忆改成 `Send voice message`，同一份文档改为 `Return within 14 days`。保留两个源对象的 ID。第二轮会核对新进程看到的版本、历史和原件链接，并检查未映射成员与无权访问数据集的身份。

脚本还比较客服与售后两个视图的手册原件、版本和历史，确认售后视图不能打开客户偏好。最后只从测试工作区配置中解除售后关联，确认客服仍能打开第二版手册。若沿用已有的测试手册，可以从 Python 调用 `live_sources.run(first_days=14, revised_days=21)` 指定两次期望的天数。

本次由 RAGFlow 自带的 PostgreSQL 连接器维护稳定文档 ID。在测试表 `policies` 中保留一行，主键 `id=returns`，正文列 `article`，时间戳列 `modified_at`。将三列分别映射为 `id_column`、`content_columns` 和 `timestamp_column`，输出为 txt，每分钟同步，关闭自动解析。发布者同时更新正文和时间戳。AGL 只连接 RAGFlow 的文档接口，无需数据库凭据。正式接入沿用[已有数据集](docs/intake.md#接入已有-ragflow-数据集)即可。

## 工作区界面实连

使用上面的隔离服务和虚构资料。按[部署指南](docs/deployment.md)安装本次构建的 wheel，为客服、售后分别准备 OpenViking 普通用户和对应的 RAGFlow 读取身份。两人都应能读共享目录。只给客服准备 Mem0 读取凭据。同步账号单独设置。

1. 从空工作区启动 `agl serve`。客服作为管理员登录，在界面添加售后成员，接入手册与客户偏好。手册关联 `support` 和 `after-sales`，偏好只关联 `support`。使用两个独立浏览器会话登录，记下两人所见手册的原件链接和版本。
2. 停止 AGL，让独立发布者修改两个源对象，等 RAGFlow 完成自身同步。重启同一工作区，分别重新登录。两人都应看到同一手册的第 2 版和原件，只有客服能打开修订后的偏好。
3. 仅解除售后关联，售后成员仍能按来源打开手册。再撤回该成员的读取凭据，刷新后仅客服可以打开手册。对应[本机实连结果](docs/prd-coverage.md#p4-管理界面与部署)。

## 发布预览版

1. 在 `pyproject.toml`、`deploy/compose.yaml`、`deploy/demo.yaml`、`deploy/local/compose.yaml`、[中英文首页](README.md)、部署文档与[发布说明](docs/preview.md)中使用同一版本。请勿复用已发布的版本号。
2. 合入 `main` 并等该提交的 CI 通过后，维护者在 Actions 手动运行 [Publish Studio preview](.github/workflows/preview.yml)，选择 `main`。工作流复用这次 CI 的 Python 产物，在两种架构上构建镜像，验证已有服务接入和独立本机共享，上传 Docker 包并推送 GHCR 镜像。
3. 在 GitHub 的预发布草稿核对目标提交、镜像版本、单文件示例、本机共享包、两个含镜像的 ZIP、wheel、源码包和校验文件。确认 GHCR 镜像可以匿名拉取，在草稿中补充本次的多架构镜像摘要，再发布预览版。
4. 从公开入口取回本机共享包与对应架构的 ZIP 核对摘要，在独立目录按 [START.md](deploy/START.md) 加载并启动。确认 [Pages](https://liiider.github.io/Agent-Growth-Layer/) 和 Release 中的 HTML 来自同一次 CI。版本发布后保留旧标签、归档和已有部署配置。

## 维护与贡献

旧版的源码、说明和验证入口都在 [archive/v0.7](archive/v0.7/README.md)。维护旧版时切到该目录并使用另一套虚拟环境。

上游贡献遵守 [OpenViking 贡献指南](https://github.com/volcengine/OpenViking/blob/main/docs/repository/CONTRIBUTING_CN.md)。提交之前查重，保留最小复现、变更范围和实际验证结果。工作区策略留在这里。收到评审或采用新版 SDK 时更新[上游贡献记录](docs/upstream.md)，其中包含可独立运行的示例和移除兼容配置的条件。
