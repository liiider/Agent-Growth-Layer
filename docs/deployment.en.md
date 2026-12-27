# Deploy AGL Studio

[简体中文](deployment.md) · [V0.8 Preview downloads](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a7) · [Source configuration examples](../workspace.sync.example.json)

AGL Studio serves the web interface and runs periodic sync in one process. You can sign in before adding a business data source. Bring an existing OpenViking instance. The Docker bundle contains AGL and its UI.

## Try the sample first

[Open the demo](https://liiider.github.io/Agent-Growth-Layer/) or [download the offline HTML file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-demo.html). With Docker, run the same sample on [127.0.0.1:8766](http://127.0.0.1:8766).

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a7 agl demo --host 0.0.0.0
```

With Compose, download [demo.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/demo.yaml) and run `docker compose -f demo.yaml up -d --wait`. No environment file is needed. Run `docker compose -f demo.yaml stop` to stop the sample.

- As Alice, click **发布新版手册**. Switch to Bob and open **退换货手册**. Both see the 28-day revision. Only Alice can read customer preferences.
- Switch back to Alice. Under **成员权限**, select Bob's `handbook` grant, set his reader to **未授权** and save. Switch to Bob again. His access ends. **重置示例** restores the initial example.
- **练习首次接入** starts a separate empty workspace. Choose `handbook`, dataset `policies`, sealed copies, Agent `support` and Alice's own reader. Confirm to receive three example documents. **返回示例** returns to the original scenario.

The sample simulates users and sync in one browser tab. Reloading resets the fictional data. Keep real documents and keys out of the demo. **部署自己的工作区** generates `compose.yaml` and `studio.env` locally without contacting your service. Save them in a new directory. Once the prerequisites below are in place, skip to the Compose start command.

## Prepare OpenViking

1. Use API key authentication and enable directory ACLs. The local integration used OpenViking 0.6.0 and the official Python SDK 0.1.26. See the [account API](https://github.com/volcengine/OpenViking/blob/v0.6.0/docs/en/reference/api/admin.md) and [directory ACLs](https://github.com/volcengine/OpenViking/blob/v0.6.0/docs/en/reference/api/acl.md).
2. Prepare a restricted shared directory such as `viking://resources/support`. Allow indexing to complete and check its effective grants. Give each intended reader access under their own ordinary user ID in the same account. Pick one ordinary user to administer Studio. Keep root credentials out of Studio.
3. Make sure the container can reach an HTTPS origin for OpenViking. Inside Docker, `127.0.0.1` refers to the container itself. If your service only accepts loopback HTTP, [run the wheel](#run-the-python-package) on that same host.

## Start with Docker Compose

Use Docker with Linux containers and a version of Compose that supports `up --wait`. Choose a new directory that only operators can write to.

- **Online** — Save [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/studio.env.example) in that directory. Compose pulls the [public image](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) `ghcr.io/liiider/agent-growth-layer:0.8.0a7` for AMD64 or ARM64.
- **Bundled image** — Download the [AMD64 ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-0.8.0a7-linux-amd64.zip) or [ARM64 ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-0.8.0a7-linux-arm64.zip). Extract the ZIP into that directory.

Compare the downloaded files with [SHA256SUMS](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/SHA256SUMS) using `sha256sum` or PowerShell's `Get-FileHash`.

Copy `studio.env.example` to `studio.env`. Replace the three example values with your own.

```dotenv
AGL_OV_URL=https://openviking.example.org
AGL_ACCOUNT=company
AGL_ADMIN_USER=alice-ov
```

The workspace defaults to `support`. The directory defaults to `viking://resources/support`. Set `AGL_WORKSPACE_NAME` or `AGL_DIRECTORY` before the first start if needed. The service persists the initial account, endpoint, workspace and directory in a Docker volume.

Start Studio in the directory containing `compose.yaml`. If you chose the bundled image, run `docker load -i agl-studio.tar` first.

```sh
docker compose up -d --wait
```

Open [Studio](http://127.0.0.1:8765) and enter the designated user's personal OpenViking key in **个人密钥**. Click **进入工作区**. A fresh workspace displays the connected directory and first-source instructions. Use `docker compose logs --tail 30 studio` to identify missing settings. The health endpoint checks the process. Signing in checks the identity and directory.

**Build from source.** Run `docker build -t agl-studio:local .` at the repository root, set `AGL_IMAGE=agl-studio:local` in the calling shell and run `docker compose -f deploy/compose.yaml up -d --wait`. The source tree uses `deploy/studio.env`.

## Connect a source

Create a dedicated ordinary OpenViking user, `agl-collector`, to hold private sync progress and any approved copies. Keep that identity separate from workspace members. It does not need write access to the shared directory. Use a separate read-only identity for syncing the source and a distinct read credential for each authorized member.

For a RAGFlow dataset, uncomment and complete the following entries in `studio.env`. Substitute the actual service origin and fill the empty values. Omit the last line if there is only one reader. Set `AGL_COLLECTOR` if you chose another collector ID.

```dotenv
AGL_COLLECTOR_KEY=
AGL_LINK_HANDBOOK=ragflow https://ragflow.example.org
AGL_HANDBOOK_SYNC=
AGL_HANDBOOK_READ_ALICE=
AGL_HANDBOOK_ADMIN_READER=AGL_HANDBOOK_READ_ALICE
AGL_HANDBOOK_READ_BOB=
```

The optional `AGL_HANDBOOK_ADMIN_READER` names the administrator’s own read credential variable on the same connection. Alice is the administrator in this example. This enables the paginated RAGFlow dataset picker, which returns names and IDs only. Reserve that reader for the administrator and use separate sync credentials. Without this setting, enter the dataset ID manually. The sync identity must independently have access to the selected scope.

Restrict access to the file. Keep keys out of Git, browser forms for managing sources, logs and shared terminals. Use single quotes for literal `$` characters in Compose values. A secret manager can inject the same variables. Apply changes with `docker compose up -d --wait --force-recreate`, then sign in again.

| Studio control | What to do |
| --- | --- |
| 成员权限 · Members | Map each colleague to their ordinary OpenViking user ID. They also need access to the shared directory. |
| 来源管理 → 接入来源 · Add source | Confirm the workspace and choose `handbook`. Enter an alias and select or enter a RAGFlow dataset ID. Use references unless copies are explicitly permitted. |
| Agent 关联 · Agent views | Associate the handbook with `support` and `after-sales`. Select each reader’s own credential reference. Review the scope and click **接入并同步** to save. Studio reports sync progress and received records. |
| 上下文目录 · Catalog | After the first successful sync, open the current record, original link and revision history. The original service still requires its own authorization. |
| 来源管理 · Source controls | Check the last successful scan, coverage and any action required. Sync now, pause, resume or disable one source at a time. |

**Access and views are separate.** Unlinking a view leaves access by source intact. Revoke a reader's grant under 成员权限 or at the original service. Removing a member ends their Studio sessions. Pausing or disabling a source closes its catalog entries and blocks new source requests. In-flight requests may finish and material already delivered to a browser cannot be recalled.

Each authorization scope needs its own set of variables. For a second connection, use a new uppercase alphanumeric slot, for example `AGL_LINK_MEMORY=mem0 https://memory.example.org`, `AGL_MEMORY_SYNC` and `AGL_MEMORY_READ_ALICE`. Recreate the container after changing operator settings. Keep existing slot names bound to their original endpoint and scope. Dify and Langfuse have only been exercised with simulated responses.

## Run the Python package

Install the [wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agent_growth_layer-0.8.0a7-py3-none-any.whl) in a Python 3.11+ environment. It bundles the web UI. The native process reads environment variables supplied by the shell or service manager. In a POSIX shell, replace the sample settings and run the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ./agent_growth_layer-0.8.0a7-py3-none-any.whl
export AGL_WORKSPACE="$PWD/workspace.json"
export AGL_OV_URL=https://openviking.example.org
export AGL_ACCOUNT=company
export AGL_ADMIN_USER=alice-ov
.venv/bin/agl serve
```

[Windows PowerShell instructions](deployment.md#从-wheel-启动或沿用旧工作区) are also available. To use an existing CLI workspace, back it up, stop any `agl sync watch` for the same scope, and point `AGL_WORKSPACE` to its absolute path. Set `AGL_ADMIN_USER` to an existing member's user ID. Preserve the original collector credential references and identity. Run one process per workspace.

## Operate and upgrade

- Compose binds to loopback. For a team, use a dedicated HTTPS site behind a reverse proxy that preserves the original `Host` and `Origin`. Set `AGL_ORIGIN` to the exact public origin, without a path. Apply request size, network and rate limits at the proxy. Exclude credentials, request bodies, cookies and sensitive query strings from logs. Studio limits sign-ins to 30 per minute per connecting address, which may be shared behind a proxy.
- To change the host port, set `AGL_PORT` in the shell running Compose and update `AGL_ORIGIN` to match the browser. That shell also accepts `AGL_IMAGE` and `AGL_ENV_FILE` to override the image and environment file. The default scan interval is 300 seconds. Set `AGL_INTERVAL_SECONDS` before adding the first source.
- Restarting clears in-memory sessions. The configuration lives in the `workspace` volume or the file named by `AGL_WORKSPACE`. OpenViking holds the collector's progress and stored history. Back up both locations and protect the corresponding credentials.
- To upgrade, keep the same Compose project name, configuration volume, identity and `studio.env`. Load the new image, use the new Compose file and start the service with `docker compose up -d --wait`. Use `docker compose stop` to stop without discarding configuration.
- If sign-in fails, check the exact URL, identity, account and directory ACL. If the catalog is empty, check the reader mapping and sync status. RAGFlow may return a repeated document ID for one document with multiple files. AGL flags such scans as incomplete.
