**[用自己的资料试试](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try) · [Try your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) · [Download offline HTML](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a11/agl-studio-demo.html) · [中文指南](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a11/docs/deployment.md) · [English guide](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a11/docs/deployment.en.md)**

### V0.8 Preview · 0.8.0a11

**[下载本机共享包 / Download local sharing ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a11/agl-local.zip)**

- 无需自备 OpenViking。启动 Docker，解压，运行 `Start.cmd` 或 `Start.command`。Linux 使用 `sh Start.command`。首次联网拉取镜像。预览并发布自己的正文，邀请读者在同一台电脑的另一个浏览器中用独立身份登录。一次性邀请 15 分钟有效，可阅读整个目录和后续资料。用 Stop 停止并保留数据。
- Start Docker, extract the ZIP and open `Start.cmd` on Windows or `Start.command` on macOS. On Linux run `sh Start.command`. First launch downloads OpenViking and Studio. Preview and publish your text, then invite a reader to sign in with their own identity in another browser on the same computer. The one-use link lasts 15 minutes. It grants read access to the entire folder and future additions. Stop keeps your data.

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
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a11 agl demo --host 0.0.0.0
```

[Local demo](http://127.0.0.1:8766) · [Demo Compose file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a11/demo.yaml) · [Public image](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) · [Checksums](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a11/SHA256SUMS)

### Connect an existing OpenViking workspace

Enable API key authentication and directory ACLs in OpenViking. Extract the browser-generated startup ZIP or download [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a11/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a11/studio.env.example) and fill in `studio.env`. If you included a source, complete its credentials on the server. Run `docker compose up -d --wait`, sign in at [127.0.0.1:8765](http://127.0.0.1:8765) and choose **Open shared files**. Browsing the shared directory requires only your own access. Add a source for ongoing sync.

For hosts without registry access, extract the ZIP for your CPU and follow `START.md`. The Python 3.11+ wheel includes both `agl demo` and `agl serve`. Each Studio process serves one workspace. Local integration covers RAGFlow and Mem0 OSS with sample data. Dify and Langfuse have simulated coverage only.
