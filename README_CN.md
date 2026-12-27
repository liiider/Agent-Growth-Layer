<p align="center"><img src="docs/agl.svg" width="64" height="64" alt="AGL Studio"></p>
<h1 align="center">Agent Growth Layer</h1>
<p align="center"><strong>每个来源只接入一次，多个 Agent 共用版本历史，每位成员按自己的权限查阅。</strong></p>
<p align="center">
  <a href="README.md">English</a> · 简体中文 &nbsp; | &nbsp;
  <a href="https://liiider.github.io/Agent-Growth-Layer/"><strong>在线体验</strong></a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a7">V0.8 预览版</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer">Docker 镜像</a> ·
  <a href="docs/deployment.md">部署指南</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml"><img alt="持续集成" src="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml/badge.svg?branch=main"></a>
</p>

**AGL Studio** 将团队已有的知识库、记忆库、会话和执行记录接入 [OpenViking](https://github.com/volcengine/OpenViking) 工作区。管理员登记来源后，AGL 持续接收变化，成员可以按来源或 Agent 查阅原件与修订记录。

假设退货期限从 21 天改为 28 天。客服和售后都能查到同一份新版手册，看到它何时变更。客户的联络偏好仍只对获授权的客服开放。再关联一个 Agent，原有同步进度和历史都能沿用。

[![晴川商店示例工作区，客服与售后共用手册，客户偏好只关联客服](docs/demo.png)](https://liiider.github.io/Agent-Growth-Layer/)

*点击截图在线体验，也可以查看[来源管理界面](docs/studio.png)。*

## 先试试示例工作区

**[打开在线 Demo](https://liiider.github.io/Agent-Growth-Layer/)**，也可以[下载单文件体验版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-demo.html)，双击 HTML 离线使用。无需账号、密钥或外部服务。示例使用虚构资料，刷新后恢复初始状态。

1. 用客服 Alice 的身份选择「发布新版手册」，把退货期限从 21 天改为 28 天。
2. 在右上角切换为售后 Bob，打开「退换货手册」。两人看到同一份新版手册，顾客偏好仅对客服开放。
3. 切回 Alice，选择「练习首次接入」，从空工作区接入示例数据集。准备使用自己的系统时，选择「部署自己的工作区」，在本地生成两份启动文件，无需填写密钥。

也可以用一条 Docker 命令启动体验版，打开 [127.0.0.1:8766](http://127.0.0.1:8766) 即可。

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a7 agl demo --host 0.0.0.0
```

## 用 Docker 启动

如果已通过体验版生成 `compose.yaml` 和 `studio.env`，把两个文件放在同一个新目录，确认满足以下前提后直接进行第 3 步。

准备支持 Linux 容器的 Docker 和支持 `up --wait` 的 Compose。请使用容器能通过 HTTPS 访问的 OpenViking 实例，启用个人 API 密钥和目录 ACL，并准备一个受限共享目录。详见[部署前准备](docs/deployment.md#准备已有服务)。

**1. 下载 [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/compose.yaml) 和 [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/studio.env.example)**，放在同一个新目录里。启动时 Compose 会自动拉取适合当前设备的 `ghcr.io/liiider/agent-growth-layer:0.8.0a7`，无需登录镜像仓库。

如果无法访问镜像仓库，直接下载下表中的一个 ZIP，解压到新目录即可。压缩包内已包含这两个文件和 Docker 镜像。

| 设备 | 含镜像的安装包 · 0.8.0a7 |
| --- | --- |
| Intel 或 AMD 电脑与服务器 | [下载 Linux AMD64 版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-0.8.0a7-linux-amd64.zip) |
| Apple 芯片 Mac 与 ARM64 服务器 | [下载 Linux ARM64 版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-0.8.0a7-linux-arm64.zip) |

**2. 将 `studio.env.example` 复制为 `studio.env`**，按实际情况填写以下三项。管理员使用 OpenViking 普通用户 ID。个人密钥只在登录页输入。

```dotenv
AGL_OV_URL=https://openviking.example.org
AGL_ACCOUNT=company
AGL_ADMIN_USER=alice-ov
```

共享目录默认是 `viking://resources/support`。使用其他目录时，在首次启动前设置 `AGL_DIRECTORY`。

**3. 在 `compose.yaml` 所在目录启动 Studio。** 如果使用 ZIP 包，请先运行 `docker load -i agl-studio.tar`。

```sh
docker compose up -d --wait
```

打开 [127.0.0.1:8765](http://127.0.0.1:8765)，用个人密钥登录。首次登录无需来源密钥，页面会显示已连接的目录和[接入第一个来源](docs/deployment.md#接入第一个来源)的步骤。

已有 Python 环境也可以下载[内置界面的 wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agent_growth_layer-0.8.0a7-py3-none-any.whl)，按[安装与启动说明](docs/deployment.md#从-wheel-启动或沿用旧工作区)运行。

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
- **成员**查阅当前有权访问的记录、修订历史和原件链接。每次读取都会核对工作区与来源授权。AGL 不会自动把正文发送给 Agent。

## 预览版覆盖范围

| 来源 | 可管理的资料 | 当前进度 |
| --- | --- | --- |
| RAGFlow | 文档原件与同一编号下的修订 | 已实连 v1.1.0。一篇文档关联多个文件时可能返回重复编号，扫描会提示不完整 |
| Mem0 OSS | 指定用户的有效记忆及可获取的修订历史 | 已实连。达到 1,000 条接口上限时历史可能不全 |
| Dify | 指定应用和用户的会话与消息 | 仅测试模拟响应 |
| Langfuse | 按运行编号关联的观察和评分 | 仅测试模拟响应 |

当前一个进程管理一个工作区。[双身份实连](docs/prd-coverage.md#p4-管理界面与部署)使用本机隔离服务和虚构资料。企业管理员独立部署、实际采用情况及维护成本将在试用中记录。

[命令行指南](docs/cli.md) · [来源配置](docs/intake.md) · [产品路线](PRD.md) · [架构](docs/architecture/README.md) · [上游贡献](docs/upstream.md) · [参与开发](CONTRIBUTING.md) · [MIT 许可](LICENSE)

[V0.6 工单交接](archive/v0.7/starter/README.md)和 [V0.7 PR 复核](archive/v0.7/README.md)均保存在历史归档中。使用旧版时请单独创建 Python 环境。
