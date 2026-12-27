[English guide](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a6/docs/deployment.en.md) · [中文部署指南](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a6/docs/deployment.md) · [Source management screenshot](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a6/docs/studio.png)

AGL Studio brings source management, Agent views, member permissions and revision history into a single OpenViking workspace. This is the first V0.8 preview on `main`. The Studio interface is in Simplified Chinese.

### [Docker · Linux AMD64 / ARM64](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer)

```sh
docker pull ghcr.io/liiider/agent-growth-layer:0.8.0a6
```

[Compose file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a6/compose.yaml) · [Configuration template](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a6/studio.env.example) · [Checksums](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a6/SHA256SUMS)

For online deployment, put the Compose file and template together in a new directory, configure `studio.env` as described below, then run `docker compose up -d --wait`.

### Bundled installation

**Choose one Docker ZIP** for Linux AMD64 (Intel and AMD) or Linux ARM64 (Apple silicon and ARM servers). It includes a ready-to-load image, Compose file, configuration template and bilingual instructions. You can download the ZIP without a container registry account. See `SHA256SUMS` for checksums.

Extract it to a new directory. Copy `studio.env.example` to `studio.env` and set `AGL_OV_URL`, `AGL_ACCOUNT` and `AGL_ADMIN_USER`. Use an existing OpenViking instance with API key authentication and ACLs. Set `AGL_DIRECTORY` if your restricted directory differs from `viking://resources/support`.

```sh
docker load -i agl-studio.tar
docker compose up -d --wait
```

Open [Studio](http://127.0.0.1:8765) and sign in with a personal key. For Python 3.11+, use the wheel with the bundled UI. One process manages one workspace. RAGFlow and Mem0 OSS were tested against local services with sample data. Dify and Langfuse have simulated coverage only.

---

**V0.8 预览版**将来源同步、Agent 关联、成员授权和版本追溯带入同一工作区。在线部署可直接下载上面的 Compose 文件和配置模板，填好同目录的 `studio.env` 后运行 `docker compose up -d --wait`。也可以下载一个与设备架构匹配的 ZIP，解压后按 `START.md` 操作即可。压缩包内含完整的 Docker 镜像，首次启动无需从容器仓库拉取镜像。

使用已有的 OpenViking 服务，启用个人密钥和目录 ACL。填写服务地址、账号与管理员 ID，按需指定受限目录。运行上面两条命令后访问[本地工作区](http://127.0.0.1:8765)。已有 Python 3.11+ 环境也可以直接安装 wheel。

当前为单工作区、单进程预览版。RAGFlow 和 Mem0 OSS 已使用本机服务和虚构资料实连，Dify 和 Langfuse 目前只覆盖模拟响应。[旧版工程与文档](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a6/archive/v0.7/README.md)完整保留。
