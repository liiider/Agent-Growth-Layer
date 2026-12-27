**[打开在线 Demo](https://liiider.github.io/Agent-Growth-Layer/) · [Download offline HTML](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-demo.html) · [中文指南](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a7/docs/deployment.md) · [English guide](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a7/docs/deployment.en.md)**

### V0.8 Preview · 0.8.0a7

无需注册或准备 OpenViking。打开在线 Demo，或下载 `agl-studio-demo.html` 后双击打开。

1. 以客服 Alice 的身份发布新版退换货手册。切换到售后 Bob，查看更新后的 28 天政策。
2. 切回 Alice，通过成员权限撤回 Bob 对手册的读取权，或选择「练习首次接入」从空白示例开始。
3. 「部署自己的工作区」可在浏览器本地生成启动文件。登录自己的 Studio 后，按向导选择连接、范围和读取成员，确认后查看接收进度。RAGFlow 可用管理员本人专用的只读身份列出数据集。

示例仅使用虚构资料，刷新后重置。正式部署需要启用 API 密钥和目录 ACL 的 OpenViking。来源凭据保留在服务端。当前界面为简体中文。

### Docker · Linux AMD64 / ARM64

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a7 agl demo --host 0.0.0.0
```

[Local demo](http://127.0.0.1:8766) · [Demo Compose file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/demo.yaml) · [Public image](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) · [Checksums](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/SHA256SUMS)

### Try it or deploy it

**Try it** in a browser without a server or credentials. The online demo, offline HTML file and Docker demo share the same sample workspace. Publish a policy revision, switch between Alice and Bob, revoke access or practice connecting a dataset. Reload to reset. The sample runs entirely in memory.

**Deploy it** with the two files generated in **部署自己的工作区**, or download [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/studio.env.example) and configure `studio.env` using the guide. Run `docker compose up -d --wait` and sign in at [127.0.0.1:8765](http://127.0.0.1:8765). Use an existing OpenViking instance with API key authentication and directory ACLs. The new wizard supports a read-only RAGFlow dataset picker and shows the first sync result.

For hosts without registry access, extract the ZIP for your CPU and follow `START.md`. The Python 3.11+ wheel includes both `agl demo` and `agl serve`. Studio currently uses Simplified Chinese and serves one workspace per process. Local integration covers RAGFlow and Mem0 OSS with sample data. Dify and Langfuse have simulated coverage only.
