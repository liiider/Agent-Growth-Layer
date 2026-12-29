# AGL Studio · 本机共享 / Local sharing

## 第一次使用

1. 启动支持 Linux 容器的 Docker Desktop，或使用 Docker Engine 和 Compose。建议使用 Docker 28 或更新版本，详见[本机端口说明](https://docs.docker.com/engine/network/port-publishing/)。将整个 ZIP 解压到自己控制的新目录，保留所有文件。
2. Windows 双击 `Start.cmd`，macOS 双击 `Start.command`，Linux 在本目录执行 `sh Start.command`。首次需要联网拉取 Studio 和 OpenViking 官方镜像。无需填写服务器地址、模型密钥或管理员密钥。
3. 浏览器以负责人身份打开。拖入获准分享的文件或粘贴文字，检查正文，再发布到共享目录。点击「邀请读者」，给接收人分配单独的用户名。请只将链接私下交给该成员。
4. 读者在**这台电脑的另一个浏览器或隐私窗口**打开链接并接受邀请，即可查阅目录里的全部资料和后续更新。邀请只能用一次，15 分钟内有效。不要把登录链接发到公开渠道。

用 `Stop.cmd` 或 `sh Stop.command` 停止服务，数据保存在本机 Docker 卷。再次运行 Start 即可继续。浏览器未自动打开时，在本目录运行 `Start.cmd --print-url` 或 `sh Start.command --print-url`，私下打开末行的两分钟登录链接。

本机版默认只在 127.0.0.1 的 8767 端口提供服务，在同一个 Docker 主机上共用一个 `agl-local` 项目。第一次使用时尝试用系统用户名创建 OpenViking 普通用户，不兼容时分配独立编号。可控制 Docker 的人能以负责人登录并读取数据。仅在可信电脑上使用。目录保存文字，不含原文件、图片或 OCR。目录索引用本机字符对，未启用大模型和语义搜索。

遇到问题请确认 Docker 正在运行，能访问 ghcr.io，端口 8767 空闲。如果脚本无法执行，先检查文件来源，再按组织的系统安全策略操作。[详细说明](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md)

## First launch

1. Start Docker Desktop for Linux containers or Docker Engine with Compose. Use a current Docker release (28+ recommended for [localhost port binding](https://docs.docker.com/engine/network/port-publishing/)). Extract the whole ZIP to a new folder you control.
2. Open `Start.cmd` on Windows, open `Start.command` on macOS or run `sh Start.command` on Linux. The first start pulls Studio and OpenViking from ghcr.io. No server URL or model key is needed.
3. As the owner, drop a document or paste text, check the preview and publish. Invite a reader with a separate username. Give the one-use, 15-minute link only to that person.
4. Open the link in **another browser or private window on this computer**. After accepting, the reader can see the whole folder including future updates.

Stop with `Stop.cmd` or `sh Stop.command`. Docker volumes keep your data across starts. Run Start again to sign in. If a browser does not open, run `Start.cmd --print-url` or `sh Start.command --print-url` in the extracted directory. Keep the two-minute sign-in link private.

The local app listens on 127.0.0.1 port 8767. One Docker host uses one `agl-local` project. The first start creates an ordinary OpenViking user based on your system username or a generated identifier. Anyone with Docker control can read the volumes and sign in as owner. Use a trusted computer. Only document text is shared. There is no OCR, generative model or semantic search. Directory metadata uses local character bigrams.

Check that Docker is running, ghcr.io is reachable and port 8767 is free. Follow your organization's security policy if a downloaded launcher cannot run. [Deployment guide](https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.en.md)
