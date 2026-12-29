**[用自己的资料试试](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try) · [Try your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) · [Download offline HTML](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html) · [中文指南](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a16/docs/deployment.md) · [English guide](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a16/docs/deployment.en.md)**

### V0.8 Preview · 0.8.0a16

**[下载本机共享包 / Download local sharing ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip)**

**本版新增**

- 在原本机工作区点「连接已有来源」。把 `sources.env` 放到 Start 旁并填写各自的只读凭据，重新启动，已有文件和读者保留。需要 Docker Compose 2.24 或更新版本。
- 按文档名找手册，点「复制资料链接」直接交给有权限的同事。重开时能看到当前版和变化提示。点「交给 Agent」可预览、复制或下载带出处的交接稿。
- RAGFlow 多条文件关联按文档编号合并。目录刷新沿用当前筛选范围。

**New in this preview**

- Choose **Connect a source** in the local workspace. Put `sources.env` beside Start, set separate read-only credentials and start again. Existing files and readers stay in place. Use Docker Compose 2.24 or later.
- Search by document name. **Copy record link** opens the current version for an authorized colleague and highlights changes. Preview, copy or download a handoff with the source and version.
- RAGFlow file associations are grouped by document ID. Refreshing the catalog keeps your filters.

### 本机共享 / Local sharing

- 完成 [Docker](https://docs.docker.com/get-docker/) 首次设置。完整解压后运行 Windows 的 `Start.cmd`、macOS 的 `Start.command`，Linux 用 `sh Start.command`。启动器会尝试唤起已安装的 Docker Desktop，只使用本机 Docker 连接。首次联网拉取 Studio 和 OpenViking。用自己的文件或文字发布第一份资料，邀请读者在本机或通过[可信 HTTPS 入口](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a16/docs/deployment.md#在其他设备查阅)在其他设备接受邀请。链接只能使用一次，15 分钟有效，授权范围包括整个目录和后续资料。
- **从个人工作区继续。** 将在线或离线版保存的 `.agl.json` 拖进本机共享目录，按标题选一份资料。预览并发布最新正文，不上传整份存档、旧版和 Agent 关联。
- 复制邀请说明和链接，读者接受后直达文件。已授权的读者可用不含登录凭据的文件链接重开，旧链接会提示更新。点「交给 Agent」可预览和复制所见正文、版本与出处，或下载 Markdown。不会自动发送给模型。
- 读者可在自己的浏览器选择记住 7 天。负责人能编辑正文、用同名文件更新、取消邀请、收回权限或关闭外部入口。升级请先 Stop，保留数据卷，在同一台 Docker 主机用相同项目名启动新版。
- Complete [Docker](https://docs.docker.com/get-docker/) setup. Extract the ZIP and open `Start.cmd` on Windows or `Start.command` on macOS. On Linux run `sh Start.command`. The launcher can start Docker Desktop and requires a local Docker connection. First launch downloads Studio and OpenViking. Publish text, then invite a reader locally or through [your trusted HTTPS address](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a16/docs/deployment.en.md#read-on-another-device). The 15-minute single-use link grants read access to the whole folder and future additions.
- **Continue from a personal workspace.** Drop a saved `.agl.json` into local sharing. Pick one document, review the latest text and publish it. The full workspace, older versions and Agent links stay private.
- Copy an invitation that opens a specific file. Signed-in readers can reuse a file link with no login credentials. Old links flag new revisions. **Prepare for an Agent** previews the opened text, version and source. Copy or download Markdown when ready. No model is called.
- Readers can opt in to seven days on a personal browser. Owners can edit text, update a file in place, cancel invitations, revoke access or disable the reader address. To upgrade, stop the previous version, keep both Docker volumes and start the new version on the same host with the same project name.

- [个人工作区](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)免安装、免登录。直接拖入 Word（.docx）、带文字层的 PDF、UTF-8 CSV、Markdown 或 TXT，也可粘贴文字，点「交给 Agent」，预览后复制或下载 Markdown。支持按 Agent 选取更新的资料。
- 新格式完全在本机读取。Word 取正文和表格，PDF 最多 200 页，暂不识别扫描件。文件夹跟随仍只读 Markdown 和 TXT。
- 点「演练团队交接」体验共享、修订和收回权限，关闭后丢弃演练稿。可自愿在个人浏览器记住工作区，或下载明文 `.agl.json`。请使用获准的非敏感资料。
- [示例商店](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN)支持发布手册、切换身份和撤权。[在线生成启动包](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#deploy)后，正式版登录即可打开有权访问的共享目录。进入来源向导时可用管理员自己的 RAGFlow 读取身份选择数据集。
- 支持简体中文和英文。选择「反馈体验」写一句话发给邀请人，无需 GitHub 账号。也可[公开反馈](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md)。请勿在公开反馈中附上私有资料与密钥。

### Start in a browser

[Drop in your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) or paste a note. Open Word (.docx) text and tables, PDFs with selectable text (up to 200 pages), UTF-8 CSV, Markdown and TXT directly on your device. Folder access is limited to Markdown and TXT.

Prepare a task and selected revisions for your Agent, copy or download the Markdown, or rehearse a handoff on a temporary copy. Keep history and per-Agent progress by opting into browser storage or saving a plain-text `.agl.json` file. Use approved, non-sensitive material.

[Try a team handoff](https://liiider.github.io/Agent-Growth-Layer/?lang=en) with sample data, or [generate a startup ZIP](https://liiider.github.io/Agent-Growth-Layer/?lang=en#deploy) to connect your own OpenViking instance. The interface supports English and Simplified Chinese. Copy or share feedback with your host, or [file a public issue](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md) without including private data or keys.

### Docker · Linux AMD64 / ARM64

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a16 agl demo --host 0.0.0.0
```

[Local demo](http://127.0.0.1:8766) · [Demo Compose file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/demo.yaml) · [Public image](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) · [Checksums](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/SHA256SUMS)

### Connect an existing OpenViking workspace

Enable API key authentication and directory ACLs in OpenViking. Extract the browser-generated startup ZIP or download [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/studio.env.example) and fill in `studio.env`. If you included a source, complete its credentials on the server. Run `docker compose up -d --wait`, sign in at [127.0.0.1:8765](http://127.0.0.1:8765) and choose **Open shared files**. Browsing the shared directory requires only your own access. Add a source for ongoing sync.

For hosts without registry access, extract the ZIP for your CPU and follow `START.md`. The Python 3.11+ wheel includes both `agl demo` and `agl serve`. Each Studio process serves one workspace. Local integration covers RAGFlow and Mem0 OSS with sample data. Dify and Langfuse have simulated coverage only.
