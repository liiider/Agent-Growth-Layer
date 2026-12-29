# 部署 AGL Studio

[English](deployment.en.md) · [下载 V0.8 Preview](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a16) · [命令行](cli.md) · [各来源覆盖范围](intake.md)

个人用一段文字就能[在线试用](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)。没有 OpenViking 时，可按下列步骤在本机用独立账号共享。已有实例的团队可[直接连接](#准备已有服务)，要持续接收其他系统的数据时再准备同步身份与来源凭据。

## 本机共享

1. 安装并完成 [Docker Desktop](https://docs.docker.com/get-docker/) 首次设置，使用 Linux 容器，或使用 Docker Engine 和 Compose。建议使用 [Docker 28 或更新版本](https://docs.docker.com/engine/network/port-publishing/)。[下载 agl-local.zip](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip) 并完整解压，或在[启动页](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#deploy)选择本机共享包。
2. Windows 双击 `Start.cmd`，macOS 双击 `Start.command`，Linux 在该目录执行 `sh Start.command`。若 Docker 未运行，启动器会尝试[启动 Docker Desktop](https://docs.docker.com/reference/cli/docker/desktop/start/)。首次需联网从 ghcr.io 下载镜像。启动器在默认浏览器中使用两分钟内有效的一次性链接，让你以负责人身份进入。系统用户名不兼容时会分配编号。
3. 拖入 Word、文字 PDF、CSV、Markdown、TXT，或粘贴文字，确认文件名、可见成员和正文后发布。只把预览中的文字传给本机 OpenViking。「邀请读者」时给对方指定独立用户名，私下发送一次性链接。读者在 15 分钟内用本机另一个浏览器或隐私窗口接受邀请，即可读取整个目录和后续资料。需要从对方自己的电脑或手机打开时，见[在其他设备查阅](#在其他设备查阅)。
4. 使用 `Stop.cmd` 或 `sh Stop.command` 停止。资料留在本机 Docker 卷，再次运行 Start 即可继续。每台 Docker 主机默认共用一个 `agl-local` 项目。只在可信设备使用，能控制 Docker 的人可读取数据并以负责人登录。

[查看发布成功后的界面](local-cn.png) · [直达文件和交接](#直达文件和交接)

默认只绑定 `127.0.0.1:8767`，不对局域网开放。OpenViking 和本机目录索引运行在容器内部。索引用字符对，未启用语义搜索、生成模型和 OCR。需要持续接收变化时，可[在原工作区接入来源](#在本机接入来源)。浏览器未能自动打开或脚本被拦截时，见[启动帮助](../deploy/local/README.md)。

**升级。** 先在旧目录运行 Stop，保留两个 Docker 卷。把新 ZIP 解压到新目录，如有 `sources.env`，将它私下复制到新目录，在同一台 Docker 主机使用相同项目名启动。工作区、读者名单和正文会保留。服务重启后未领取的邀请和普通会话失效。

本机包只接受本地 Docker 连接。若提示选择本机环境，请检查 [Docker context](https://docs.docker.com/engine/manage-resources/contexts/)，选择本机的 Docker Desktop 或 Docker Engine，再运行 Start。脚本不会自动切换远程环境。已安装的 Desktop 没有响应时，可先手动打开它。

### 在本机接入来源

本机试用者可以保留原来的账号、共享文件和读者。启动包使用 [Docker Compose 2.24.0 起支持的可选配置文件](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/)。只共享文件时无需准备任何来源密钥。

1. 以负责人身份点「连接已有来源」，选择来源类型并输入获准访问的 HTTPS 服务地址。下载 `sources.env`，放到 Start 旁。浏览器只生成模板，不收集密钥。
2. 用文本编辑器在本机填写 `SYNC` 和 `READ_ADMIN` 的独立只读密钥。需要共享时，再为一位读者填写 `READ_TEAM`。多位读者各加一个同前缀的独立变量，例如 `AGL_HANDBOOK_READ_CHEN`。保留 `ADMIN_READER` 的变量名引用。密钥里有 `$` 时用单引号包住值。只允许可信运维读取文件。
3. 再次运行 Start。进入「来源管理」，选择连接、授权范围、保留方式和关联的 Agent。给自己和获准的读者分别指定凭据。读者可在「共享目录」接受邀请，已有读者重新打开页面即能看到获授权的上下文目录。
4. 资料由同步账号私下保存。仅有目录邀请的读者不能查阅来源。编辑来源可单独解除关联或撤销来源授权。「管理读者」中的收回权限会同时移除该成员的所有来源映射。

停用来源请使用来源管理。轮换密钥时修改本机文件再运行 Start。不要把填好的文件加入分享包。若启动失败，检查三个密钥是否不同以及地址是否正确。已有企业 OpenViking 时仍可[沿用现有实例](#准备已有服务)。

### 从个人工作区共享

在个人工作区点「保存到电脑」，把 `.agl.json` 拖进本机共享目录。按标题选一份资料，核对最新版正文和可见成员，再发布。存档留在你的电脑上，未选资料、历史版本和 Agent 关联不会进入共享目录。只有一份资料时直接进入预览。文件最大 5 MB。`.agl.json` 是含完整历史的明文存档，请自己保管，只给读者发邀请。

[选择一份资料](select-cn.png) · [读者看到的正文](reader-cn.png)

### 在其他设备查阅

1. 负责人先准备一个自己控制的 HTTPS 根地址，代理到本机 `http://127.0.0.1:8767`，转发原始 `Host`（含非默认端口）与 `Origin`。请限制为获准访问的网络，不要把 Docker 端口改为对所有网卡开放。
2. 如果双方已经加入同一 Tailscale 网络且允许访问，可以在负责人电脑上使用 [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve)。选择未占用的端口，例如运行 `tailscale serve --https=8443 http://127.0.0.1:8767`，按提示启用 HTTPS，保持命令运行。
3. 负责人在 Studio 选择「邀请读者 → 其他设备」，填写用户名和代理给出的完整 HTTPS 根地址，点「启用地址并生成邀请」。确认域名属于自己控制的入口，私下发送链接。一次只启用一个读者地址，不能用它登录负责人或管理共享。
4. 读者在自己的设备接受邀请，可选择「在此浏览器记住 7 天」，登录后收藏当前页。普通登录有效期最多 8 小时。选择记住时，本机 Docker 私有卷会保存会话令牌摘要、该读者的 OpenViking 凭据和到期时间。退出登录会清除该设备授权。请勿在公用设备启用。

### 直达文件和交接

- **第一次邀请。** 从发布回执点「邀请读者查阅」，或打开文件点「邀请读者」。生成链接后点「复制邀请说明和链接」，私发给对方。说明中有使用方式和权限范围。登录成功后直接打开这份资料。文件只是起点，授权覆盖整个目录。
- **已有读者。** 点「复制文件链接」，或收藏登录后的页面。链接含文件名和版本标识，不含登录凭据或正文。仅发给获准知道文件名的人。读者每次打开都按自己的权限读取当前正文。若与链接中的版本不同，会提示已更新。登录失效时请负责人重新邀请。
- **交给 Agent。** 打开资料，点「交给 Agent」，写下任务，例如“根据这份手册列出交班前要做的三件事”。核对预览中的正文、版本和出处后，复制到获准使用的对话或下载 Markdown。导出的是打开时所见的版本，重新打开文件可获取最新正文。Studio 不会自动把资料发给外部服务。

### 更新与撤权

- 负责人打开文件，点「编辑正文」或重新上传同名文件。核对当前正文和可见范围，点「发布新版」。同名文件改名可另存。编辑期间资料或读者发生变化时，草稿保留，需要重新确认。读者再次打开即可看到新正文。
- 「管理读者」里，取消邀请只让未使用的链接失效。重新邀请后，读者在接受新链接时会退出原会话。收回权限会一并撤销待领取链接、普通会话、记住的设备和目录读取授权。已读取、下载或复制的内容仍可能保留。
- 关闭 HTTPS 入口会停用该地址的邀请和登录，不影响本机访问。要停止网络转发，请另外关闭代理或结束前台 Serve 命令。

### 一次实际交接

两个人选一份允许在小组内共享、近期会更新的资料，例如一页交班须知。负责人先检查目录内其他文件是否也能共享，再发布并从回执邀请同事。读者在自己的浏览器打开，按这份资料完成手头的一件事，收藏页面。

下次内容变化时，负责人发布新版，请读者从书签继续。试用结束后在「管理读者」收回权限。点界面上的「反馈体验」告诉邀请人哪一步最费事、是否需要别人帮忙。反馈中请省略正文、姓名、内部地址和邀请链接。

## 用自己的资料试用

1. [在线打开](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)或下载[单文件 HTML](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html)，离线打开后选「用自己的资料试试」。界面支持中英文，无需登录。请选用获准的非敏感资料。
2. 直接选择或拖入 Word（`.docx`）、PDF 或 UTF-8 的 `.csv`、`.md`、`.markdown`、`.txt`，也可粘贴文字。每批最多 5 MB，工作区含历史共 5 MB、100 份资料。再次加入改过的同名文件或选择「记录新版」，都可以保留旧版。原文件始终保持不变。
3. 点「交给 Agent」，可写下任务，例如“整理今天需要通知同事的变化”。默认只选当前资料的最新版，核对预览后复制到常用对话，或下载 Markdown 作为附件。文件含标题、来源类型、版本、记录时间和正文。发送给外部服务前请确认有权分享。
4. 给多份资料关联 `support, after-sales`，选中一个 Agent，再打开交接。可以勾选当前列表中关联的其他资料，或只选该 Agent 新增、更新的资料。复制成功或请求下载后会记录该版本。进度只表示已准备，需自行发送。查旧版可用「复制正文」，导出 TXT 只含当前筛选列表的最新版。
5. 点「演练团队交接」，以 Alice 的身份共享给 Bob，再切回 Alice，改一句话并发布。Bob 能读到新版本。切回 Alice 收回权限，查看 Bob 的视角。演练只使用本机临时副本，关闭即丢弃。真实成员管理需在部署后的工作区完成。

**下次继续。** 默认关闭即清空。可用「保存到电脑」下载 `.agl.json`，再到空白工作区打开。也可在个人设备上确认「在此浏览器记住」，下次在同一浏览器打开同一地址会恢复资料。点「已记住 · 管理」可停止保存并清除浏览器副本，当前页面和已下载文件仍保留。

两种保存方式都包含明文资料、历史、Agent 关联和交接进度，均不含任务文字、演练稿或目录权限。使用同一浏览器的人及同源网页可能读取浏览器副本。浏览器配额不足、离线页面限制或清理站点数据都可能影响保存，请单独下载重要存档。

**导入的内容。** 在线和离线版都在浏览器提取文字，保留文件名和正文。Word 读取正文与表格，文档正文 XML 解压后不能超过 5 MB。PDF 限 200 页，提取可选文字，扫描件请先识别文字再粘贴。复杂排版的阅读顺序可能变化。CSV 按原文读取，公式保持原样。交接前请检查预览。

**跟随本机文件夹。** 支持目录选择的浏览器（如桌面版 Edge 或 Chrome）会在空白工作区显示「连接文件夹」。授权后每 15 秒只读当前层中非隐藏、非空的 Markdown 与 TXT，也可点「立即读取」。文件移出后，它在本页的历史也会移出。要保留当前内容，先保存工作区，或点「停止并保留副本」。重新打开工作区文件不会自动重连。

**反馈体验。** 选择类型，写一句想做的事或卡住的步骤，复制、下载或使用系统分享发给邀请人。只自动附上版本、当前页面和类型。若想公开讨论，可另开 [GitHub 草稿](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md)，自行填写并提交。自由文本不会附在公开链接中。请勿附带业务资料、密钥、地址或日志。

## 先体验示例工作区

[在线打开晴川商店](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN)，或下载 [agl-studio-demo.html](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html) 后双击打开。也可使用以下命令，在 [127.0.0.1:8766](http://127.0.0.1:8766) 体验同一示例。

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a16 agl demo --host 0.0.0.0
```

使用 Compose 时只需下载 [demo.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/demo.yaml)，运行 `docker compose -f demo.yaml up -d --wait`。无需准备环境文件。运行 `docker compose -f demo.yaml stop` 可停止体验版。

- 用 Alice 发布新版退换货手册，打开第 2 版。切到 Bob，确认手册同样是 28 天，顾客偏好只对 Alice 开放。
- 切回 Alice，在「成员权限」中选 Bob 的 `handbook`，将 Bob 的读取凭据改成「未授权」并保存。切换到 Bob 后手册不可读。重置示例可恢复初始状态。
- 「练习首次接入」打开单独的空工作区。选择 `handbook` 和「退换货与服务手册」，选择封存副本，关联 `support`，为 `alice` 指定自己的读取凭据。确认后应看到三条记录。选择「返回示例」可继续原场景。

示例身份与同步都在浏览器内模拟。虚构资料随文件提供，刷新后恢复初始状态。请勿输入密钥。示例与正式工作区各自独立。

## 生成启动包

[部署自己的工作区](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#deploy)只在页面内生成文件，不联系填入的地址。填好 OpenViking 的 HTTPS 根地址、账号 ID、管理员用户 ID，下载 `agl-studio-start.zip`，解压到仅运维可写的新目录。包内有 `compose.yaml`、`studio.env` 和 `START.txt`，镜像启动时拉取。

默认先读共享目录，无需来源密钥。若选了其他来源，在服务器补齐 `studio.env` 中留空的同步账号密钥、来源同步只读密钥和管理员本人读取密钥。确认下方前提后，直接执行[启动命令](#用-docker-compose-部署)，保留生成的配置。

## 准备已有服务

1. 在 OpenViking 启用 `api_key` 和目录 ACL。实连基线为服务 0.6.0、官方 Python SDK 0.1.26。为团队准备一个受限共享子目录，如 `viking://resources/support`，确认已完成索引。见[目录授权](cli.md#管理员配置一次)。
2. 在同一账号下，为管理员和成员分别准备有共享目录读取权的普通用户。AGL 管理员由 `AGL_ADMIN_USER` 指定。登录时使用本人的个人密钥，工作区不接收 OpenViking 根密钥。
3. 使用支持 Linux 容器的 Docker 和带 `up --wait` 的 Compose。容器内的 `127.0.0.1` 指向容器自身。跨主机或跨容器连接使用容器可访问的 HTTPS 根地址。若只有本机回环 HTTP 服务，可在同一主机使用 [Python 安装包](#从-wheel-启动或沿用旧工作区)。

## 用 Docker Compose 部署

准备一个独立、仅运维可写的目录，后续命令都在该目录执行。已有部署请先看[升级说明](#运维与升级)。

- **在线部署**。下载 [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/compose.yaml) 和 [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/studio.env.example) 到该目录。启动时 Compose 自动拉取适合 AMD64 或 ARM64 的[公开镜像](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) `ghcr.io/liiider/agent-growth-layer:0.8.0a16`。
- **使用自带镜像的安装包**。下载 [AMD64 安装包](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-amd64.zip)或 [ARM64 安装包](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-arm64.zip)，解压到该目录。

下载 [SHA256SUMS](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/SHA256SUMS)，用 `Get-FileHash` 或 `sha256sum` 核对所选文件。

手动下载时，将 `studio.env.example` 复制为 `studio.env`，按实际情况替换三项。使用网页生成的启动包时已有 `studio.env`。

```dotenv
AGL_OV_URL=https://openviking.example.org
AGL_ACCOUNT=company
AGL_ADMIN_USER=alice-ov
```

若共享目录与默认值不同，首次启动前设置 `AGL_DIRECTORY`。服务地址、账号、目录和工作区代号在创建时写入配置卷。之后沿用原配置。

在 `compose.yaml` 所在目录启动 Studio。仅当包内含 `agl-studio.tar` 时，先运行 `docker load -i agl-studio.tar`。

```sh
docker compose up -d --wait
```

访问 [http://127.0.0.1:8765](http://127.0.0.1:8765)，用管理员的个人密钥登录。选择「打开共享目录」，或在侧边栏进入「共享目录」。按本人权限逐层浏览，搜索本页文件名，打开文本并查看原件位置。此操作无需配置同步账号。若容器未启动，运行 `docker compose logs --tail 30 studio`，按提示核对变量名。进程健康检查只说明服务已启动，登录才会核对账号、身份和目录。

**从源码构建。** 在仓库根目录执行 `docker build -t agl-studio:local .`，将 `AGL_IMAGE=agl-studio:local` 设置在终端环境，使用 `docker compose -f deploy/compose.yaml up -d --wait`。源码部署的环境文件位于 `deploy/studio.env`。

## 接入第一个来源

先在 OpenViking 创建独立的普通用户 `agl-collector`，保存同步进度和获准的副本。它无需共享目录写权限，不加入工作区成员。为来源准备同步只读凭据及每位获准成员自己的读取凭据。详见[接入已有 RAGFlow 数据集](intake.md#接入已有-ragflow-数据集)。

如果用网页生成了带 RAGFlow 的启动包，管理员读取凭据的变量名是 `AGL_HANDBOOK_READ_ADMIN`，已由 `AGL_HANDBOOK_ADMIN_READER` 指向。保留该设置，在授权步骤点「使用我的读取凭据」。下方手动示例使用 `AGL_HANDBOOK_READ_ALICE`，只选用一套配置。

在 `studio.env` 里取消以下配置的注释，填写密钥和实际来源地址。若同步用户代号不同，另设 `AGL_COLLECTOR`。没有第二位读者时可以省略最后一行。

```dotenv
AGL_COLLECTOR_KEY=
AGL_LINK_HANDBOOK=ragflow https://ragflow.example.org
AGL_HANDBOOK_SYNC=
AGL_HANDBOOK_READ_ALICE=
AGL_HANDBOOK_ADMIN_READER=AGL_HANDBOOK_READ_ALICE
AGL_HANDBOOK_READ_BOB=
```

`AGL_HANDBOOK_ADMIN_READER` 可选，值为同一连接下管理员本人的只读凭据变量名。此处假设 Alice 是管理员。启用后，向导使用该身份分页读取 RAGFlow 数据集名称和 ID。该引用仅可分配给管理员，不能与同步密钥共用。未启用时手填数据集 ID。列表仅说明管理员在原系统的可见范围，是否能同步还取决于独立同步身份。

`studio.env` 只允许运维读取。不要提交此文件或把同步密钥分发给成员。若值含有 `$` 等 Compose 插值字符，请使用单引号包裹。企业密钥服务也可以向进程注入同名变量。重新加载环境后，原会话将结束。

```sh
docker compose up -d --wait --force-recreate
```

1. 登录后，在“成员权限”添加已有用户，填写成员代号和 OpenViking 用户 ID。此操作只建立映射，原系统授权由原系统管理。
2. 在“来源管理”选择“接入来源”，确认 OpenViking 地址、账号与授权目录，选择预先登记的连接。填写稳定的来源代号，从列表选择 RAGFlow 数据集或手动填 ID。Mem0 需填写记忆所属用户 ID，Dify 需应用和终端用户 ID，Langfuse 需项目 ID 和历史起点。默认只登记引用。仅在允许复制时选择封存副本。
3. 给手册关联 `support` 和 `after-sales`。分别选择每个人自己的读取凭据引用。确认页列出范围、保存方式和读者。选择“接入并同步”才会保存，接收数量或处理建议将显示在来源管理页。另一处记忆库可只关联 `support`，只分配给客服成员。
4. 在“上下文目录”按文档名或编号查找，核对原件位置和修订历史。成员用自己的浏览器登录，只看到自己有权访问的资料。原件链接需要原系统的独立授权。
5. 选择来源查看范围、最近成功时间、覆盖限制和错误处理建议。可以立即同步、暂停、恢复或停用。暂停或停用都会阻止新请求并关闭该来源的查阅入口，已在途的请求不会被取消。

**把一条记录交给同事。** 打开详情，点「复制资料链接」。链接含来源代号、记录编号和版本，请私下交给有权使用它的成员。链接不含正文、登录码或密钥，不能代替邀请。接收人登录后会直接看到自己当前可读的版本，和链接标记不同时会有提示。跨设备使用本机共享时，负责人先配置[读者入口](#在其他设备查阅)。

**用在自己的任务里。** 用 Agent 筛选目录，打开资料后点「交给 Agent」。写下任务，核对来源和版本，按需要复制或下载 Markdown。只保留引用、二进制和没有可读正文的记录只交接出处及版本等信息。请先确认目标 Agent 获准接收这些信息。

**关联与授权分开管理。** 在“Agent 关联”中解除售后关联，只会移除售后视图里的手册。要撤回某位成员的读取权，在“成员权限”中将该来源的凭据改为“未授权”，或在原系统撤权。移除工作区成员还会结束其会话。已经交付给浏览器的内容无法远程收回。

## 再接入一个来源

每个授权范围使用一组独立变量，连接代号用大写字母或数字。例如 `AGL_LINK_MEMORY=mem0 https://memory.example.org` 配合 `AGL_MEMORY_SYNC` 和 `AGL_MEMORY_READ_ALICE`。支持的类型为 `ragflow`、`mem0`、`dify`、`langfuse`。后两种目前只验证了模拟响应。为新连接预置变量或轮换密钥后，用 `docker compose up -d --wait --force-recreate` 重新加载环境。已有连接的成员、关联、启停都可以在界面调整。

每组变量只绑定一个来源。不要把已使用的变量名改绑到另一个实例或租户。范围或地址变更时先停用原来源，使用新代号和一组独立的变量。成员只读凭据应与实际授权一致，项目级密钥不等同于个人权限。

## 常用设置

| 设置 | 作用 |
| --- | --- |
| `AGL_OV_URL`、`AGL_ACCOUNT` | 首次创建时保存的 OpenViking 根地址和账号 ID |
| `AGL_ADMIN_USER` | 已有普通用户的 ID。首次创建时也作为成员代号 |
| `AGL_WORKSPACE_NAME`、`AGL_DIRECTORY` | 默认 `support` 和 `viking://resources/support`。未指定目录时按工作区代号生成 |
| `AGL_ORIGIN` | 浏览器实际打开的站点根地址，默认 `http://127.0.0.1:8765` |
| `AGL_COLLECTOR`、`AGL_COLLECTOR_KEY` | 默认同步用户 `agl-collector` 及其个人密钥 |
| `AGL_INTERVAL_SECONDS` | 首次接入时保存的轮询间隔，默认 300 秒 |
| `AGL_IMAGE`、`AGL_ENV_FILE`、`AGL_PORT` | 在运行 Compose 的终端中设置，分别覆盖镜像、环境文件路径和宿主机端口。变更端口时同步调整 `AGL_ORIGIN` |

Compose 将端口绑定在宿主机回环地址。对团队开放时，通过企业反向代理提供独立的 HTTPS 站点，保留原始 `Host` 和浏览器 `Origin`，将 `AGL_ORIGIN` 调整为该站点的根地址，例如 `https://context.example.org`。不要把域名改写成容器名，不使用子路径。代理应限制登录速率、请求大小和网络访问范围，并关闭请求正文、Cookie 与敏感查询参数日志。服务自身按连接地址限制每分钟 30 次登录，代理后的用户共享该地址限额。

## 从 wheel 启动或沿用旧工作区

下载[含界面的 wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agent_growth_layer-0.8.0a16-py3-none-any.whl)。在 Python 3.11+ 的独立环境中安装。原生服务从进程环境读取设置，使用服务管理器或终端注入同名变量。以下为 PowerShell 首次启动示例。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install .\agent_growth_layer-0.8.0a16-py3-none-any.whl
$env:AGL_WORKSPACE = Join-Path $PWD 'workspace.json'
$env:AGL_OV_URL = 'https://openviking.example.org'
$env:AGL_ACCOUNT = 'company'
$env:AGL_ADMIN_USER = 'alice-ov'
.\.venv\Scripts\agl serve
```

已有 CLI 配置可直接将 `AGL_WORKSPACE` 指向其绝对路径。先备份配置并停止同一范围的 `agl sync watch`。已有配置优先，`AGL_ADMIN_USER` 必须匹配其中一名成员的 `user`。服务沿用原有目录、同步用户和凭据引用。旧的 `agent` 字段可读，界面保存时统一为 `agents`。已有读取映射可直接使用，新分配的引用需在同一连接下预置。请勿在运行时手工改写工作区文件。

## 运维与升级

- 每个工作区仅运行一个服务进程。配置位于 Compose 的 `workspace` 卷或 `AGL_WORKSPACE` 指定的文件。进度、状态和历史保存在 OpenViking 同步账号的私有目录。备份两者和凭据引用对应的密钥。
- 进程重启会结束内存会话，成员需重新登录。服务按已有进度继续，已停用的范围保持停用。浏览器不存储密钥，使用最长 8 小时的 HttpOnly 会话 Cookie。
- 升级时保留相同的 Compose 项目名、配置卷和工作区身份，备份原配置，保留 `studio.env`。在原目录使用新版 Compose 文件，加载新版镜像后执行 `docker compose up -d --wait`。旧版从源码启动时项目名通常是 `deploy`，在其他目录升级可通过 `docker compose -p deploy` 继续使用原项目。用 `docker compose stop` 停止服务并保留配置。
- 若登录失败，先核对网址、普通用户身份、账号和目录 ACL。若目录为空，再核对成员映射、来源状态以及读取凭据。RAGFlow 同一文档可关联多个文件。关联计数或同编号元数据冲突时扫描会标记为不完整，先核对源端列表变化。见[覆盖与限制](prd-coverage.md#p2-双源实连)。
