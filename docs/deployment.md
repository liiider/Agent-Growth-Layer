# 部署 AGL Studio

一个 AGL 服务同时提供工作区界面和来源同步。管理员在浏览器接入来源、关联 Agent、分配读取权限并管理同步。成员用自己的 OpenViking 身份登录，按来源或 Agent 查当前版本和原件。

## 准备已有服务

1. 准备启用 `api_key` 和目录 ACL 的 OpenViking。已实连的基线为服务 0.6.0、官方 Python SDK 0.1.26。创建受限共享子目录，如 `viking://resources/support`，确认管理员和成员在同一个账号下都有实际读取权限。见[目录配置](../README.md#管理员配置一次)。
2. 给工作区管理员和每名成员各准备一个 OpenViking 普通用户。管理员由运维在 `AGL_ADMIN_USER` 中指定**实际用户 ID**。另建专用普通用户 `agl-collector` 保存进度和获准的副本。它不需要共享目录写权限，也不应加入工作区成员。
3. 为首个来源准备服务地址、范围编号、同步只读凭据和各获授权成员自己的只读凭据。使用现有 RAGFlow 数据集时，范围编号是数据集 ID。详见[来源要求](intake.md#接入已有-ragflow-数据集)。

## 用 Docker Compose 部署

使用包含 `Dockerfile` 的 V0.8 源码目录或解开的源码包。以下命令从根目录执行。已有配置时保留原文件。

```powershell
Copy-Item deploy/studio.env.example deploy/studio.env
```

编辑仅运维可读的 `deploy/studio.env`。首次部署需要设置下列内容。

| 设置 | 填写方式 |
| --- | --- |
| `AGL_ORIGIN` | 浏览器实际打开的站点根地址，含协议和非默认端口。默认 `http://127.0.0.1:8765` |
| `AGL_OV_URL`、`AGL_ACCOUNT` | 服务可访问的 OpenViking 地址和账号 ID。容器内的回环地址指向容器自身。跨主机和跨容器连接使用 HTTPS |
| `AGL_WORKSPACE_NAME`、`AGL_DIRECTORY` | 工作区代号和受限共享子目录，首次创建时使用 |
| `AGL_ADMIN_USER` | 工作区管理员的 OpenViking 普通用户 ID。首次创建时也用作成员代号 |
| `AGL_COLLECTOR`、`AGL_COLLECTOR_KEY` | 独立同步用户 ID 和它的 OpenViking 密钥 |
| `AGL_INTERVAL_SECONDS` | 每次扫描结束到下一轮的等待秒数，默认 300，首次接入来源时写入工作区 |
| `AGL_LINK_HANDBOOK` | `ragflow https://ragflow.example.org`，替换为实际连接器类型和服务根地址，中间用空格分隔 |
| `AGL_HANDBOOK_SYNC` | 该范围的同步只读凭据 |
| `AGL_HANDBOOK_READ_ALICE`、`AGL_HANDBOOK_READ_BOB` | 分别填写获授权成员的来源只读凭据。不填的凭据不会出现在选择框里 |

不把根密钥、同步密钥或其他成员的密钥交给用户。登录使用本人的 OpenViking 个人密钥。不要上传配置文件。生产环境可由企业密钥服务向进程注入相同名称的变量。

```sh
docker compose -f deploy/compose.yaml up -d --build
docker compose -f deploy/compose.yaml ps
```

打开 [本地工作区](http://127.0.0.1:8765)。`GET /health` 只表示进程已启动。成功登录会核对个人身份和共享目录，来源列表的“上次成功”显示最近一次完整接收的时间。

Compose 将端口绑定在宿主机回环地址。对团队开放时，通过企业反向代理提供独立的 HTTPS 站点，保留原始 `Host` 和浏览器 `Origin`，将 `AGL_ORIGIN` 调整为该站点的根地址，例如 `https://context.example.org`。不要把域名改写成容器名，不使用子路径。代理应限制登录速率、请求大小和网络访问范围，并关闭请求正文、Cookie 与敏感查询参数日志。服务自身按连接地址限制每分钟 30 次登录，代理后的用户共享该地址限额。

## 管理员第一次接入

1. 登录后，在“成员权限”添加已有用户，填写成员代号和 OpenViking 用户 ID。此操作只建立映射，原系统授权由原系统管理。
2. 在“来源管理”选择“接入来源”。选择预先登记的连接，填写稳定的来源代号和范围编号。核对历史覆盖、同步方式和保留策略。默认只登记引用。仅在允许复制时选择封存副本。
3. 给手册关联 `support` 和 `after-sales`。分别选择每个人自己的读取凭据引用。确认后开始第一次接收。另一处记忆库可只关联 `support`，只分配给客服成员。
4. 在“上下文目录”核对记录、原件位置和修订历史。成员用自己的浏览器登录，只看到自己有权访问的资料。原件链接需要原系统的独立授权。
5. 选择来源查看范围、最近成功时间、覆盖限制和错误处理建议。可以立即同步、暂停、恢复或停用。暂停或停用都会阻止新请求并关闭该来源的查阅入口，已在途的请求不会被取消。

**关联与授权分开管理。** 在“Agent 关联”中解除售后关联，只会移除售后视图里的手册。要撤回某位成员的读取权，在“成员权限”中将该来源的凭据改为“未授权”，或在原系统撤权。移除工作区成员还会结束其会话。已经交付给浏览器的内容无法远程收回。

## 再接入一个来源

每个授权范围使用一组独立变量，连接代号用大写字母或数字。例如 `AGL_LINK_MEMORY=mem0 https://memory.example.org` 配合 `AGL_MEMORY_SYNC` 和 `AGL_MEMORY_READ_ALICE`。支持的类型为 `ragflow`、`mem0`、`dify`、`langfuse`。后两种目前只验证了模拟响应。为新连接预置变量或轮换密钥后，用 `docker compose -f deploy/compose.yaml up -d --force-recreate` 重新加载环境。已有连接的成员、关联、启停都可以在界面调整。

每组变量只绑定一个来源。不要把已使用的变量名改绑到另一个实例或租户。范围或地址变更时先停用原来源，使用新代号和一组独立的变量。成员只读凭据应与实际授权一致，项目级密钥不等同于个人权限。

## 从 wheel 启动或沿用旧工作区

从[通过的 CI](https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml)下载 `agl-studio` 产物，解压后在 Python 3.11+ 的独立环境中安装。wheel 已包含界面，不需要另外安装 Node.js。让服务管理器注入与上表相同的变量。原生进程不会自动加载 Compose 的环境文件。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install .\dist\agent_growth_layer-0.8.0a5-py3-none-any.whl
$env:AGL_WORKSPACE = Join-Path $PWD 'workspace.json'
.\.venv\Scripts\agl serve
```

已有 CLI 配置可直接将 `AGL_WORKSPACE` 指向其绝对路径。先备份配置并停止同一范围的 `agl sync watch`。已有配置优先，`AGL_ADMIN_USER` 必须匹配其中一名成员的 `user`。服务沿用原有目录、同步用户和凭据引用。旧的 `agent` 字段可读，界面保存时统一为 `agents`。已有读取映射可直接使用，新分配的引用需在同一连接下预置。请勿在运行时手工改写工作区文件。

## 运维与升级

- 每个工作区仅运行一个服务进程。配置位于 Compose 的 `workspace` 卷或 `AGL_WORKSPACE` 指定的文件。进度、状态和历史保存在 OpenViking 同步账号的私有目录。备份两者和凭据引用对应的密钥。
- 进程重启会结束内存会话，成员需重新登录。服务按已有进度继续，已停用的范围保持停用。浏览器不存储密钥，使用最长 8 小时的 HttpOnly 会话 Cookie。
- 升级时保留相同的 Compose 项目名、配置卷和工作区身份，换用新源码后重新执行构建启动命令。使用 `docker compose -f deploy/compose.yaml stop` 停止本服务并保留配置。
- 若登录失败，先核对网址、普通用户身份、账号和目录 ACL。若目录为空，再核对成员映射、来源状态以及读取凭据。RAGFlow 多文件关联同一文档可能返回重复编号，扫描会标记为不完整。见[覆盖与限制](prd-coverage.md#p2-双源实连)。
