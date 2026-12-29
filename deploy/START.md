# AGL Studio · V0.8 Preview

[English guide](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a12/docs/deployment.en.md) · [中文部署说明](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a12/docs/deployment.md) · [Release / 下载与校验](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a12)

[Try your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) · [用自己的资料试试](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try) · [Online Demo](https://liiider.github.io/Agent-Growth-Layer/) · [Offline HTML](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a12/agl-studio-demo.html)

Load the bundled image with `docker load -i agl-studio.tar`, run `docker compose -f demo.yaml up -d --wait` and open [the local sample](http://127.0.0.1:8766). Stop it with `docker compose -f demo.yaml stop`. No credentials or volume required.

运行 `docker load -i agl-studio.tar` 加载镜像，执行 `docker compose -f demo.yaml up -d --wait` 即可打开[本地示例](http://127.0.0.1:8766)。示例使用虚构资料。也可进入个人工作区，刷新前请将资料另存到本机。用 `docker compose -f demo.yaml stop` 停止。正式部署请按下文操作。

No OpenViking yet? [Download the separate local workspace](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a12/agl-local.zip) and run Start with Docker. 没有现成的 OpenViking 时，可使用[独立的本机共享包](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a12/agl-local.zip)。

## Start Studio

1. Install Docker with Linux containers and Compose. Use an OpenViking instance with API keys and directory ACLs enabled. Create a restricted shared directory and grant the designated ordinary user read access.
2. In a new directory, copy `studio.env.example` to `studio.env`. Fill in the HTTPS service origin reachable from Docker, the OpenViking account ID and the ordinary user ID of the Studio administrator. If you use a directory other than `viking://resources/support`, set `AGL_DIRECTORY` before starting.
3. Run both commands below from the directory containing `compose.yaml`. Open [Studio](http://127.0.0.1:8765) and enter your personal OpenViking key. Switch languages with the control in the top bar.

```sh
docker load -i agl-studio.tar
docker compose up -d --wait
```

Choose **Open shared files** after signing in to read existing files with your own permissions. [Connect a source](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a12/docs/deployment.en.md#connect-a-source) when you have separate sync and reader credentials. Keep `studio.env` private. Stop with `docker compose stop` to preserve the workspace.

## 首次启动

1. 准备 Linux 容器模式的 Docker 和 Compose。已有的 OpenViking 需要启用个人 API 密钥和目录 ACL，并为工作区管理员的普通用户授予受限共享目录的读取权。
2. 在新目录中将 `studio.env.example` 复制为 `studio.env`，填入容器可访问的 HTTPS 根地址、OpenViking 账号 ID 和管理员的普通用户 ID。共享目录默认是 `viking://resources/support`。使用其他目录时，首次启动前设置 `AGL_DIRECTORY`。
3. 在 `compose.yaml` 所在目录运行上面的两条命令，打开[工作区](http://127.0.0.1:8765)，用个人密钥登录。

登录后选择「打开共享目录」，即可按本人权限查阅现有资料。准备好独立的同步和读取凭据后，即可[接入第一个来源](https://github.com/liiider/Agent-Growth-Layer/blob/v0.8.0a12/docs/deployment.md#接入第一个来源)。请妥善保管 `studio.env`。用 `docker compose stop` 停止服务并保留配置。
