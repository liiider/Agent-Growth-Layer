<p align="center"><img src="docs/agl.svg" width="64" height="64" alt="AGL Studio"></p>
<h1 align="center">Agent Growth Layer</h1>
<p align="center"><strong>Sync each source once. Share its history across Agents with per-member access.</strong></p>
<p align="center">
  English · <a href="README_CN.md">简体中文</a> &nbsp; | &nbsp;
  <a href="https://liiider.github.io/Agent-Growth-Layer/"><strong>Live demo</strong></a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a7">V0.8 Preview</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer">Docker</a> ·
  <a href="docs/deployment.en.md">Deployment</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml/badge.svg?branch=main"></a>
</p>

**AGL Studio** connects existing knowledge bases, memories, conversations and traces to an [OpenViking](https://github.com/volcengine/OpenViking) workspace. Register a source once, follow its revisions and let people browse the original by source or Agent.

Say a returns policy changes from 21 to 28 days. Support and after-sales staff can open the same updated document and see when it changed. A customer's contact preference stays with support. Linking another Agent reuses the existing sync job and history. Each reader still needs permission.

[![AGL Studio sample workspace with a shared handbook and private customer preferences](docs/demo.png)](https://liiider.github.io/Agent-Growth-Layer/)

*Click the screenshot to explore the demo or see [source management](docs/studio.png). The Studio interface is in Simplified Chinese.*

## Try the sample workspace

**[Open the live demo](https://liiider.github.io/Agent-Growth-Layer/)** or [download a single HTML file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-demo.html) and open it offline. No account, server or installation required. The sample uses fictional data, and changes disappear on reload.

1. As Alice, select **发布新版手册** to change the return policy from 21 to 28 days.
2. Switch to Bob in the top bar. Open **退换货手册** to see the same revision. Customer preferences stay with support.
3. Switch back to Alice. Choose **练习首次接入** to connect a sample dataset from an empty workspace. Choose **部署自己的工作区** to generate the two startup files locally without entering any keys.

Prefer Docker? Run the sample on [127.0.0.1:8766](http://127.0.0.1:8766) with one command.

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a7 agl demo --host 0.0.0.0
```

## Start with Docker

If you generated `compose.yaml` and `studio.env` in the demo, save both in a new directory and go to step 3 after checking the prerequisites.

Use Docker with Linux containers and a version of Compose that supports `up --wait`. Your container needs HTTPS access to an existing OpenViking instance with API key authentication, directory ACLs and a restricted shared directory. The [deployment guide](docs/deployment.en.md) covers prerequisites, networking and upgrades.

**1. Download [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/studio.env.example)** to a new directory. At startup, Compose pulls `ghcr.io/liiider/agent-growth-layer:0.8.0a7` for your platform. No registry account is required.

If you cannot reach the registry, extract one of these bundles into a new directory instead. Each ZIP contains both files and the Docker image.

| Host | Bundle with image · 0.8.0a7 |
| --- | --- |
| Intel or AMD computers and servers | [Download Linux AMD64](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-0.8.0a7-linux-amd64.zip) |
| Apple silicon and ARM64 servers | [Download Linux ARM64](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agl-studio-0.8.0a7-linux-arm64.zip) |

**2. Copy `studio.env.example` to `studio.env`** and replace the three values below. Use the ID of an ordinary OpenViking user as the Studio administrator. Enter the personal key only on the sign-in page.

```dotenv
AGL_OV_URL=https://openviking.example.org
AGL_ACCOUNT=company
AGL_ADMIN_USER=alice-ov
```

If the shared directory differs from `viking://resources/support`, set `AGL_DIRECTORY` before the first start.

**3. Start Studio** in the directory containing `compose.yaml`. If you downloaded a ZIP, run `docker load -i agl-studio.tar` first.

```sh
docker compose up -d --wait
```

Open [127.0.0.1:8765](http://127.0.0.1:8765) and sign in. A new workspace shows the connected directory and guides you through [adding your first source](docs/deployment.en.md#connect-a-source). No source credentials are needed for this first sign-in.

Prefer Python? The [wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a7/agent_growth_layer-0.8.0a7-py3-none-any.whl) includes Studio and the CLI. See [installation and startup](docs/deployment.en.md#run-the-python-package).

## How sharing works

```mermaid
flowchart LR
    H["RAGFlow · handbook"] -->|read only| S["AGL Studio"]
    M["Mem0 · preferences"] -->|read only| S
    S <-->|versions and progress| O["OpenViking"]
    S -->|handbook + preferences| C["Support view"]
    S -->|handbook| A["After-sales view"]
```

- **Operators** register trusted service endpoints and credentials on the host. Each source has its own sync state. Choose references or permitted copies.
- **Administrators** link sources to Agents, grant access and control syncing from the browser. Unlinking a source removes it from that view. Revoke a member's grant to remove their source access.
- **Members** browse authorized records, revisions and original links. Studio checks current workspace and source access on each read. It never sends content to an Agent automatically.

## What the preview covers

| Source | Material | Evidence |
| --- | --- | --- |
| RAGFlow | Documents, originals and revisions by document ID | Local integration with v1.1.0. Multiple files per document can produce duplicate IDs and an incomplete scan. |
| Mem0 OSS | Current memories and available revision history for a user | Local integration. The source may truncate results at 1,000 memories. |
| Dify | Conversation history for one app and user | Simulated API responses |
| Langfuse | Observations and scores linked by trace ID | Simulated API responses |

One process serves one workspace. The local integration used fictional data and separate user identities. Independent enterprise deployment and operational savings remain open questions.

[Release notes and checksums](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a7) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

Further reading in Chinese includes the [roadmap](PRD.md), [architecture](docs/architecture/README.md), [integration results](docs/prd-coverage.md) and [upstream contributions](docs/upstream.md). The [V0.6 handoff tool](archive/v0.7/starter/README.md) and [V0.7 PR review project](archive/v0.7/README.md) remain available in the archive. Install them in separate environments.
