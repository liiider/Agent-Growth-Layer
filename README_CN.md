<p align="center"><img src="docs/agl.svg" width="64" height="64" alt="AGL Studio"></p>
<h1 align="center">Agent Growth Layer</h1>
<p align="center"><strong>每个来源只接入一次，多个 Agent 共用版本历史，每位成员按自己的权限查阅。</strong></p>
<p align="center">
  <a href="README.md">English</a> · 简体中文 &nbsp; | &nbsp;
  <a href="https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try"><strong>用自己的资料试试</strong></a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a16">V0.8 预览版</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer">Docker 镜像</a> ·
  <a href="docs/deployment.md">部署指南</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml"><img alt="持续集成" src="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml/badge.svg?branch=main"></a>
</p>

**AGL Studio** 让团队在同一个工作区查阅知识库、记忆、会话和执行记录。手册更新后，客服和售后看到同一版。客户偏好只对获授权的客服开放。

| 你想做什么 | 从这里开始 |
| --- | --- |
| [用自己的资料试试](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try) | 拖入 Word（.docx）、可选中文字的 PDF、CSV、Markdown、TXT，或粘贴文字。免注册、免安装，资料在本机处理。 |
| [看看团队如何交接](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN) | 在示例商店发布新版手册，切换同事身份，试试撤回读取权。 |
| [在本机共享自己的资料](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip) | 没有 OpenViking 也能用。在装好 Docker 的电脑上解压，双击 Start，发布一份资料，邀请另一位读者独立登录。 |
| [连接已有 OpenViking](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#deploy) | 填写地址、账号和管理员 ID，下载启动包。首次登录就能打开有权读取的共享文件。 |

**先完成一件小事。** 放入一份手册，点「交给 Agent」，写下“请按这份手册生成交班清单”。核对标题、版本和正文后，把内容复制到常用的 Agent。想看看同事收到哪一版，点「演练团队交接」，用同一份资料试着更新和收回权限。

**下次接着用。** 在个人设备上点「在此浏览器记住」，或点「保存到电脑」，下次打开 `.agl.json`。两种方式都保留明文历史和按 Agent 记录的交接进度，请只使用获准的非敏感资料。也可以[下载单文件体验版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html)，双击 HTML 离线使用。

[![个人工作区中按 Agent 筛选资料，定位新版手册中的取件码说明](docs/try-cn.png)](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)

**遇到问题时**，点「反馈体验」写一句话，复制或分享给邀请你的人，无需 GitHub 账号。

[收到邀请或准备和同事试用？](docs/first-share.md) · [个人工作区使用说明](docs/deployment.md#用自己的资料试用) · [公开反馈](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md) · [来源管理界面](docs/studio.png)

## 在本机共享自己的资料

1. 安装并完成 [Docker Desktop](https://docs.docker.com/get-docker/) 首次设置，使用 Linux 容器。[下载本机共享包](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip)，完整解压到新目录。
2. Windows 双击 `Start.cmd`，macOS 双击 `Start.command`，Linux 运行 `sh Start.command`。如有需要会尝试启动 Docker Desktop，首次联网下载 Studio 和 OpenViking。浏览器会自动以负责人身份打开，无需填写地址或密钥。
3. 拖入文件或粘贴文字，也可[从个人工作区选一份](docs/deployment.md#从个人工作区共享)。核对预览后点「发布到共享目录」。从回执点「邀请读者查阅」，为对方指定用户名，复制邀请说明和链接，私发给对方。
4. 读者在本机另一个浏览器或隐私窗口打开链接，15 分钟内接受邀请，即可直达这份文件。读者的独立 OpenViking 账号可以读取**整个目录和后续新增的资料**。[在其他设备打开](docs/deployment.md#在其他设备查阅)需负责人提供受控的 HTTPS 地址。

**再次交接。** 给已登录的读者复制文件链接。链接含文件名，不带登录凭据。旧链接也会打开新版，读者点「交给 Agent」可预览并复制正文、版本和出处。[查看操作](docs/deployment.md#直达文件和交接)

**下次使用。** 读者可在个人设备选择记住 7 天，收藏登录后的页面。负责人打开文件点「编辑正文」发布新版，或点「管理读者」取消邀请、收回权限。只共享预览中的文字。使用 Stop 停止，资料保留在可信电脑的 Docker 卷。[升级和启动帮助](docs/deployment.md#本机共享)

**让资料自动更新。** 在同一工作区点「连接已有来源」，[配置一次授权连接](docs/deployment.md#在本机接入来源)，把来源分配给多个 Agent。原有文件和读者保留，来源读取权单独授予。

## 先试试示例工作区

[打开晴川商店](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN)，无需账号、密钥或外部服务。示例使用虚构资料，刷新后恢复初始状态。

1. 用客服 Alice 的身份选择「发布新版手册」，把退货期限从 21 天改为 28 天。
2. 在右上角切换为售后 Bob，打开「退换货手册」。两人看到同一份新版手册，顾客偏好仅对客服开放。
3. 切回 Alice，选择「练习首次接入」，从空工作区接入示例数据集。示例和个人资料都不会自动带入正式工作区。

也可以用一条 Docker 命令启动体验版，打开 [127.0.0.1:8766](http://127.0.0.1:8766) 即可。

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a16 agl demo --host 0.0.0.0
```

## 用 Docker 连接已有 OpenViking

[在线生成启动包](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#deploy)时无需填写密钥。把 `agl-studio-start.zip` 解压到新目录，查看 `START.txt`。如果选了附加来源，先在服务器补齐 `studio.env` 中的三个密钥。确认满足以下前提后直接进行第 3 步。

准备支持 Linux 容器的 Docker 和支持 `up --wait` 的 Compose。请使用容器能通过 HTTPS 访问的 OpenViking 实例，启用个人 API 密钥和目录 ACL，并准备一个受限共享目录。详见[部署前准备](docs/deployment.md#准备已有服务)。

**1. 下载 [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/compose.yaml) 和 [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/studio.env.example)**，放在同一个新目录里。启动时 Compose 会自动拉取适合当前设备的 `ghcr.io/liiider/agent-growth-layer:0.8.0a16`，无需登录镜像仓库。

如果无法访问镜像仓库，直接下载下表中的一个 ZIP，解压到新目录即可。压缩包内已包含这两个文件和 Docker 镜像。

| 设备 | 含镜像的安装包 · 0.8.0a16 |
| --- | --- |
| Intel 或 AMD 电脑与服务器 | [下载 Linux AMD64 版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-amd64.zip) |
| Apple 芯片 Mac 与 ARM64 服务器 | [下载 Linux ARM64 版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-arm64.zip) |

**2. 将 `studio.env.example` 复制为 `studio.env`**，按实际情况填写以下三项。管理员使用 OpenViking 普通用户 ID。个人密钥只在登录页输入。

```dotenv
AGL_OV_URL=https://openviking.example.org
AGL_ACCOUNT=company
AGL_ADMIN_USER=alice-ov
```

共享目录默认是 `viking://resources/support`。使用其他目录时，在首次启动前设置 `AGL_DIRECTORY`。

**3. 在 `compose.yaml` 所在目录启动 Studio。** 仅当安装包内有 `agl-studio.tar` 时，先运行 `docker load -i agl-studio.tar`。

```sh
docker compose up -d --wait
```

打开 [Studio](http://127.0.0.1:8765/?lang=zh-CN)，用个人密钥登录。选择「打开共享目录」即可查阅 [OpenViking](https://github.com/volcengine/OpenViking) 中已有的文件，无需同步账号。需要持续接收其他系统的变化时，再[接入第一个来源](docs/deployment.md#接入第一个来源)。

已有 Python 环境也可以下载[内置界面的 wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agent_growth_layer-0.8.0a16-py3-none-any.whl)，按[安装与启动说明](docs/deployment.md#从-wheel-启动或沿用旧工作区)运行。

## 如何共享资料

```mermaid
flowchart LR
    H["RAGFlow · 手册"] -->|只读| S["AGL Studio"]
    M["Mem0 · 客户偏好"] -->|只读| S
    S <-->|版本和同步进度| O["OpenViking"]
    S -->|手册和偏好| C["客服视图"]
    S -->|手册| A["售后视图"]
```

- **运维人员**在服务端登记可信地址与凭据。每个来源独立同步，可只存引用或封存获准复制的内容。
- **管理员**在浏览器关联 Agent、分配读取权限、暂停或停用接收。解除关联只会从相应视图移除资料。撤回某人的读取权需单独操作。
- **成员**按文档名或编号找到资料，点「复制资料链接」发给获授权的同事。对方以自己的身份打开当前版，版本变化会有提示。点「交给 Agent」可核对出处和内容后复制或下载，不会自动外发。

## 预览版覆盖范围

| 来源 | 可管理的资料 | 当前进度 |
| --- | --- | --- |
| RAGFlow | 文档原件与同一编号下的修订 | 已实连 v1.1.0。同一文档关联多个文件时只显示一篇，[实测 3 条关联对应 2 篇文档](docs/prd-coverage.md#p2-双源实连) |
| Mem0 OSS | 指定用户的有效记忆及可获取的修订历史 | 已实连。达到 1,000 条接口上限时历史可能不全 |
| Dify | 指定应用和用户的会话与消息 | 仅测试模拟响应 |
| Langfuse | 按运行编号关联的观察和评分 | 仅测试模拟响应 |

当前一个进程管理一个工作区。[双身份实连](docs/prd-coverage.md#p4-管理界面与部署)使用本机隔离服务和虚构资料。企业管理员独立部署、实际采用情况及维护成本将在试用中记录。

[命令行指南](docs/cli.md) · [来源配置](docs/intake.md) · [产品路线](PRD.md) · [架构](docs/architecture/README.md) · [上游贡献](docs/upstream.md) · [参与开发](CONTRIBUTING.md) · [MIT 许可](LICENSE)

[V0.6 工单交接](archive/v0.7/starter/README.md)和 [V0.7 PR 复核](archive/v0.7/README.md)均保存在历史归档中。使用旧版时请单独创建 Python 环境。
