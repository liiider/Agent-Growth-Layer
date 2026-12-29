# AGL Studio · 本机共享 / Local sharing

## 第一次使用

1. 安装并完成 [Docker Desktop](https://docs.docker.com/get-docker/) 首次设置，使用 Linux 容器，或使用 Docker Engine 和 Compose。建议使用 Docker 28 或更新版本，详见[本机端口说明](https://docs.docker.com/engine/network/port-publishing/)。将整个 ZIP 解压到自己控制的新目录，保留所有文件。
2. Windows 双击 `Start.cmd`，macOS 双击 `Start.command`，Linux 在本目录执行 `sh Start.command`。若 Docker 未运行，启动器会尝试打开 Docker Desktop。首次需要联网拉取 Studio 和 OpenViking 官方镜像。无需填写服务器地址、模型密钥或管理员密钥。
3. 浏览器以负责人身份打开。拖入获准分享的文件或粘贴文字，检查正文后发布。点「邀请读者查阅」，给接收人分配单独的用户名，复制邀请说明和链接，私发给对方。
4. 读者在本机另一个浏览器或隐私窗口打开链接。邀请只能用一次，15 分钟内有效，接受后直达这份资料，可查阅整个目录和后续更新。个人设备可勾选记住 7 天，登录后收藏页面。退出登录会清除记住的身份。
5. 给已获授权的读者使用「复制文件链接」。链接含文件名和版本，不含登录凭据，打开时读取最新正文。点「交给 Agent」可复制或下载所见版本和出处，不会自动发送。

**从个人工作区继续。** 在个人工作区点「保存到电脑」，把 `.agl.json` 拖进本机共享目录。按标题选一份资料，核对最新版正文和可见成员，再发布。存档留在你的电脑上，未选资料、历史版本和 Agent 关联不会进入共享目录。

**在其他设备查阅**需自备可信 HTTPS 入口。请先按[跨设备指南](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md#在其他设备查阅)配置转发，再到「邀请读者 → 其他设备」填写 HTTPS 根地址。只填写你控制的地址。只在本机使用时可跳过。

打开文件点「编辑正文」发布新版，重新上传同名文件时也能核对更新。在「管理读者」可取消邀请、收回现有权限或关闭外部入口。已保存到其他设备的副本无法收回。

用 `Stop.cmd` 或 `sh Stop.command` 停止服务，数据保存在本机 Docker 卷。再次运行 Start 即可继续。浏览器未自动打开时，在本目录运行 `Start.cmd --print-url` 或 `sh Start.command --print-url`，私下打开末行的两分钟登录链接。升级时先用原来的 Stop 停止，解压新版到新目录，在同一台 Docker 主机用相同项目名运行 Start。请保留原有数据卷。

本机版默认只在 127.0.0.1 的 8767 端口提供服务，在同一个 Docker 主机上共用一个 `agl-local` 项目。第一次使用时尝试用系统用户名创建 OpenViking 普通用户，不兼容时分配独立编号。可控制 Docker 的人能以负责人登录并读取数据。仅在可信电脑上使用。目录保存文字，不含原文件、图片或 OCR。目录索引用本机字符对，未启用大模型和语义搜索。

本机包只接受本地 Docker 连接。若提示选择本机环境，请检查 [Docker context](https://docs.docker.com/engine/manage-resources/contexts/)，选择本机的 Docker Desktop 或 Docker Engine，再运行 Start。脚本不会自动切换远程环境。已安装的 Desktop 没有响应时，可先手动打开它。

遇到问题请确认 Docker 正在运行，能访问 ghcr.io，端口 8767 空闲。如果脚本无法执行，先检查文件来源，再按组织的系统安全策略操作。[详细说明](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md)

**接入已有来源。** 使用 Docker Compose 2.24.0 或更新版本。点「连接已有来源」下载 `sources.env`，在本机填写独立只读密钥并放到启动文件旁。重新运行 Start，从「来源管理」授权。升级时单独保管并沿用此文件，切勿发给读者。[操作步骤](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md#在本机接入来源)

## First launch

1. Install [Docker Desktop](https://docs.docker.com/get-docker/) and finish setup with Linux containers, or use Docker Engine with Compose. Use a current Docker release (28+ recommended for [localhost port binding](https://docs.docker.com/engine/network/port-publishing/)). Extract the whole ZIP to a new folder you control.
2. Open `Start.cmd` on Windows, open `Start.command` on macOS or run `sh Start.command` on Linux. The launcher tries to start Docker Desktop if the engine is offline. The first start pulls Studio and OpenViking from ghcr.io. No server URL or model key is needed.
3. As the owner, drop a document or paste text, check the preview and publish. Choose **Invite a reader**, assign a username and privately send the one-use, 15-minute invitation to that person.
4. Open the link in another browser or private window on this computer. The reader lands on the shared file and can see the whole folder including future additions. On a personal device, opt in to seven days of access in this browser and bookmark the page after signing in. Signing out forgets that browser.
5. For signed-in readers choose **Copy file link**. It includes the filename and version, carries no credentials and opens the latest text. **Prepare for an Agent** lets you copy or download the opened version and source. Nothing is sent automatically.

**Bring a saved personal workspace.** Choose **Save workspace** in the personal workspace. Drop its `.agl.json` file into your local shared folder. Pick one document by title, then review its latest text and the list of readers before publishing. The archive stays on your computer. Other documents, older versions and Agent links stay private.

**For another device**, first configure a trusted HTTPS proxy using the [cross-device guide](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.en.md#read-on-another-device). In **Invite reader → Another device**, enter the HTTPS root address you control. Local use requires no proxy.

Open a file to edit its text or review a same-name upload. Use **Manage readers** to cancel invitations, revoke access or turn off the HTTPS reader site. Revocation cannot recall saved copies.

Stop with `Stop.cmd` or `sh Stop.command`. Docker volumes keep your data across starts. Run Start again to sign in. If a browser does not open, run `Start.cmd --print-url` or `sh Start.command --print-url` in the extracted directory. Keep the two-minute sign-in link private. To upgrade, stop the previous version, extract the new ZIP into another folder and run Start on the same host with the same Compose project name. Keep the original volumes.

The local app listens on 127.0.0.1 port 8767. One Docker host uses one `agl-local` project. The first start creates an ordinary OpenViking user based on your system username or a generated identifier. Anyone with Docker control can read the volumes and sign in as owner. Use a trusted computer. Only document text is shared. There is no OCR, generative model or semantic search. Directory metadata uses local character bigrams.

The launchers require a local socket or named pipe. If prompted, check your [Docker context](https://docs.docker.com/engine/manage-resources/contexts/), select your local Docker Desktop or Engine and try again. The launchers do not change a remote context. If Desktop does not start, open it manually first.

Check that Docker is running, ghcr.io is reachable and port 8767 is free. Follow your organization's security policy if a downloaded launcher cannot run. [Deployment guide](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.en.md)

**Connect a source.** Use Docker Compose 2.24.0 or later. Choose **Connect a source**, download `sources.env` and fill in separate read-only keys locally beside Start. Run Start again and assign access in Sources. Keep this file private during upgrades. [Instructions](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.en.md#connect-a-source-locally)
