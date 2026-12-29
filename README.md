<p align="center"><img src="docs/agl.svg" width="64" height="64" alt="AGL Studio"></p>
<h1 align="center">Agent Growth Layer</h1>
<p align="center"><strong>Sync each source once. Share its history across Agents with per-member access.</strong></p>
<p align="center">
  English · <a href="README_CN.md">简体中文</a> &nbsp; | &nbsp;
  <a href="https://liiider.github.io/Agent-Growth-Layer/?lang=en#try"><strong>Try your own files</strong></a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a16">V0.8 Preview</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer">Docker</a> ·
  <a href="docs/deployment.en.md">Deployment</a> ·
  <a href="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/liiider/Agent-Growth-Layer/actions/workflows/ci.yml/badge.svg?branch=main"></a>
</p>

**AGL Studio** brings knowledge bases, memories, conversations and traces into one workspace. When a handbook changes, support and after-sales see the same revision. Customer preferences stay with authorized support staff.

| What would you like to do? | Get started |
| --- | --- |
| [Try your own files](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) | Drop in Word (.docx), PDF with selectable text, CSV, Markdown or TXT. You can also paste text. No sign-up or installation. Files stay on your device. |
| [Explore a team handoff](https://liiider.github.io/Agent-Growth-Layer/?lang=en) | Publish a new policy in the sample store, switch users and revoke access. |
| [Share files locally](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip) | On a computer with Docker, unzip and run Start. Publish your first file and invite a reader with their own identity. No existing OpenViking server required. |
| [Connect OpenViking](https://liiider.github.io/Agent-Growth-Layer/?lang=en#deploy) | Enter an endpoint, account and administrator ID. Download the startup ZIP and browse shared files at first sign-in. |

**Start with a real task.** Add a handbook and choose **Prepare for an Agent**. Try “Make a shift checklist from this handbook.” Review the title, revision and text, then paste the result into your usual Agent. Choose **Practice team handoff** to see how a colleague would experience a revision or a change in access.

**Pick up where you left off.** On a personal device, choose **Remember in this browser** or **Save workspace** to reopen a downloaded `.agl.json` later. Both keep history and per-Agent handoff progress in plain text. Use approved, non-sensitive material. To work offline, [download the single HTML file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html) and open it in a browser.

[![Personal workspace with files filtered by Agent and a pickup code highlighted in the latest handbook](docs/try-en.png)](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try)

**Got stuck?** Open **Feedback**, write a short note and copy or share it with the person who invited you. No GitHub account required.

[First share with a colleague](docs/first-share.en.md) · [Personal workspace guide](docs/deployment.en.md#try-your-own-files) · [Public feedback](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md) · [Source management screenshot](docs/studio.png)

## Share files locally

1. Install [Docker Desktop](https://docs.docker.com/get-docker/) and finish setup with Linux containers. [Download the local workspace](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip) and extract everything to a new folder.
2. Open `Start.cmd` on Windows, open `Start.command` on macOS or run `sh Start.command` on Linux. The launcher can start Docker Desktop. First launch downloads Studio and OpenViking. Your browser signs you in as the owner. No server address or model key required.
3. Drop a file, paste text or [choose one from your personal workspace](docs/deployment.en.md#share-from-a-personal-workspace). Review and publish. Choose **Invite a reader**, assign a username, then copy the invitation and link to send privately.
4. Readers have 15 minutes to accept in another browser or private window on this computer. They land on the file. Their OpenViking account can read the **entire folder, including future additions**. [Other devices](docs/deployment.en.md#read-on-another-device) need a trusted HTTPS address supplied by the owner.

**Share an update.** Send a signed-in reader the file link. It includes the filename and carries no credentials. Old links open the latest version. Readers can choose **Prepare for an Agent** to copy the text, version and source. [See how](docs/deployment.en.md#direct-links-and-agent-handoffs)

**Coming back.** Readers can opt in to seven days on a personal browser and bookmark the page after signing in. Owners can open a file to edit the shared text, cancel invitations or revoke access under **Manage readers**. Stop keeps data in Docker volumes on your trusted computer. [Upgrades and startup help](docs/deployment.en.md#local-sharing)

**Keep sources up to date.** Choose **Connect a source** and [set up an approved connection once](docs/deployment.en.md#connect-a-source-locally). Link it to multiple Agents. Existing files and readers stay in place. Assign source access separately.

## Try the sample workspace

[Open Clearbrook Store](https://liiider.github.io/Agent-Growth-Layer/?lang=en) without an account, API keys or a server. The store uses fictional data and resets on reload.

1. As Alice, select **Publish revision** to extend the return window from 21 to 28 days.
2. Switch to Bob in the top bar. Open **Returns handbook** to see the same revision. Customer preferences stay with support.
3. Switch back to Alice. Choose **Practice setup** to connect a sample dataset from an empty workspace. Sample and personal files stay separate from the deployed workspace.

Prefer Docker? Run the sample on [127.0.0.1:8766](http://127.0.0.1:8766) with one command.

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a16 agl demo --host 0.0.0.0
```

## Connect an existing OpenViking server with Docker

[Generate a startup ZIP](https://liiider.github.io/Agent-Growth-Layer/?lang=en#deploy) without entering keys. Extract `agl-studio-start.zip` into a new directory and read `START.txt`. If you selected an additional source, complete the three blank keys in `studio.env` on the server. Check the prerequisites below, then skip to step 3.

Use Docker with Linux containers and a version of Compose that supports `up --wait`. Your container needs HTTPS access to an existing OpenViking instance with API key authentication, directory ACLs and a restricted shared directory. The [deployment guide](docs/deployment.en.md) covers prerequisites, networking and upgrades.

**1. Download [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/studio.env.example)** to a new directory. At startup, Compose pulls `ghcr.io/liiider/agent-growth-layer:0.8.0a16` for your platform. No registry account is required.

If you cannot reach the registry, extract one of these bundles into a new directory instead. Each ZIP contains both files and the Docker image.

| Host | Bundle with image · 0.8.0a16 |
| --- | --- |
| Intel or AMD computers and servers | [Download Linux AMD64](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-amd64.zip) |
| Apple silicon and ARM64 servers | [Download Linux ARM64](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-arm64.zip) |

**2. Copy `studio.env.example` to `studio.env`** and replace the three values below. Use the ID of an ordinary OpenViking user as the Studio administrator. Enter the personal key only on the sign-in page.

```dotenv
AGL_OV_URL=https://openviking.example.org
AGL_ACCOUNT=company
AGL_ADMIN_USER=alice-ov
```

If the shared directory differs from `viking://resources/support`, set `AGL_DIRECTORY` before the first start.

**3. Start Studio** in the directory containing `compose.yaml`. Only bundles containing `agl-studio.tar` require `docker load -i agl-studio.tar` first.

```sh
docker compose up -d --wait
```

Open [Studio](http://127.0.0.1:8765/?lang=en) and sign in with your personal key. Choose **Open shared files** to read existing [OpenViking](https://github.com/volcengine/OpenViking) files without a sync account. When you want to sync another system, [connect a source](docs/deployment.en.md#connect-a-source).

Prefer Python? The [wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agent_growth_layer-0.8.0a16-py3-none-any.whl) includes Studio and the CLI. See [installation and startup](docs/deployment.en.md#run-the-python-package).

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
- **Members** can find a document by name or ID and choose **Copy record link**. Authorized colleagues open the current version with their own account and see when it has changed. Preview the source and content before copying or downloading a handoff. Studio never sends it automatically.

## What the preview covers

| Source | Material | Evidence |
| --- | --- | --- |
| RAGFlow | Documents, originals and revisions by document ID | Tested locally on v1.1.0. [Three file associations produced two distinct documents](docs/prd-coverage.md#p2-双源实连). |
| Mem0 OSS | Current memories and available revision history for a user | Local integration. The source may truncate results at 1,000 memories. |
| Dify | Conversation history for one app and user | Simulated API responses |
| Langfuse | Observations and scores linked by trace ID | Simulated API responses |

One process serves one workspace. The local integration used fictional data and separate user identities. Independent enterprise deployment and operational savings remain open questions.

[Release notes and checksums](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a16) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

Further reading in Chinese includes the [roadmap](PRD.md), [architecture](docs/architecture/README.md), [integration results](docs/prd-coverage.md) and [upstream contributions](docs/upstream.md). The [V0.6 handoff tool](archive/v0.7/starter/README.md) and [V0.7 PR review project](archive/v0.7/README.md) remain available in the archive. Install them in separate environments.
