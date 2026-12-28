**[用自己的资料试试](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try) · [Try your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) · [Download offline HTML](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a8/agl-studio-demo.html) · [中文指南](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a8/docs/deployment.md) · [English guide](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a8/docs/deployment.en.md)**

### V0.8 Preview · 0.8.0a8

- [个人工作区](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)免安装、免登录。拖入 Markdown、TXT 或粘贴文字，查找内容、记录新版、关联 Agent、复制正文或导出筛选后的最新版。支持的浏览器还可只读连接一个本机文件夹。
- 资料只在当前页面处理。关闭前保存为明文 `.agl.json`，下次就能继续。请使用获准的非敏感资料。
- [示例商店](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN)支持发布手册、切换身份和撤权。[在线生成启动包](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#deploy)后，正式版登录即可打开有权访问的共享目录。进入来源向导时可用管理员自己的 RAGFlow 读取身份选择数据集。
- 支持简体中文和英文。在任意步骤选择「反馈体验」生成草稿，或[直接反馈](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md)。请勿在公开反馈中附上私有资料与密钥。

### Start in a browser

[Drop in your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) or paste a note. Search the text, link Agents, review revisions, copy the selected version or export the latest matches. Desktop browsers with a directory picker can follow one local folder read-only. Save your workspace before closing the tab. The `.agl.json` file includes every version in plain text. Use approved, non-sensitive material.

[Try a team handoff](https://liiider.github.io/Agent-Growth-Layer/?lang=en) with sample data, or [generate a startup ZIP](https://liiider.github.io/Agent-Growth-Layer/?lang=en#deploy) to connect your own OpenViking instance. The interface supports English and Simplified Chinese. [Send feedback](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md) without including private data or keys.

### Docker · Linux AMD64 / ARM64

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a8 agl demo --host 0.0.0.0
```

[Local demo](http://127.0.0.1:8766) · [Demo Compose file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a8/demo.yaml) · [Public image](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) · [Checksums](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a8/SHA256SUMS)

### Connect an existing OpenViking workspace

Enable API key authentication and directory ACLs in OpenViking. Extract the browser-generated startup ZIP or download [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a8/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a8/studio.env.example) and fill in `studio.env`. If you included a source, complete its credentials on the server. Run `docker compose up -d --wait`, sign in at [127.0.0.1:8765](http://127.0.0.1:8765) and choose **Open shared files**. Browsing the shared directory requires only your own access. Add a source for ongoing sync.

For hosts without registry access, extract the ZIP for your CPU and follow `START.md`. The Python 3.11+ wheel includes both `agl demo` and `agl serve`. Each Studio process serves one workspace. Local integration covers RAGFlow and Mem0 OSS with sample data. Dify and Langfuse have simulated coverage only.
