# Deploy AGL Studio

[简体中文](deployment.md) · [V0.8 Preview downloads](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a16) · [Source configuration examples](../workspace.sync.example.json)

[Try a note in your browser](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) or start a shared folder with separate accounts below. If your team [already runs OpenViking](#prepare-openviking), sign in before setting up any sync credentials.

## Local sharing

1. Install [Docker Desktop](https://docs.docker.com/get-docker/) and finish setup with Linux containers, or use Docker Engine with Compose. [Docker 28 or newer](https://docs.docker.com/engine/network/port-publishing/) is recommended. Download [agl-local.zip](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip) or choose the local package on the [startup page](https://liiider.github.io/Agent-Growth-Layer/?lang=en#deploy). Extract everything to a new folder.
2. Open `Start.cmd` on Windows, open `Start.command` on macOS or run `sh Start.command` on Linux. If the engine is offline, the launcher tries to [start Docker Desktop](https://docs.docker.com/reference/cli/docker/desktop/start/). First launch downloads images from ghcr.io and signs you in with a private, two-minute link. Your owner identity uses your system username if compatible, or a generated identifier.
3. Drop in a Word document, text PDF, CSV, Markdown or TXT, or paste text. Review the filename, audience and text before publishing. Only the text goes to your local OpenViking server. Invite a reader with their own username. Send the one-use link privately. They have 15 minutes to accept in another browser or private window on this computer and can read the entire folder and future additions. To share with a colleague on their own computer or phone, see [Read on another device](#read-on-another-device).
4. Run `Stop.cmd` or `sh Stop.command` to stop. Run Start again to continue. Docker volumes keep your data in one `agl-local` project per Docker host by default. Use a trusted machine. Anyone with Docker control can read the data and sign in as the owner.

[See the owner’s screen after publishing](local-en.png) · [Open a specific document and prepare a handoff](#direct-links-and-agent-handoffs)

Studio listens on `127.0.0.1:8767` by default. OpenViking and the directory index stay inside the containers. The index uses local character bigrams. Semantic search, generative models and OCR are off. You can [connect sources here](#connect-a-source-locally). See [startup help](../deploy/local/README.md#first-launch) if your browser doesn't open.

**Upgrades.** Run Stop from the previous folder. Keep both Docker volumes. Extract the new ZIP elsewhere, privately copy over your optional `sources.env` and run Start on the same Docker host with the same Compose project name. Files and readers remain. Unused invitations and ordinary sessions expire on restart.

The launchers require a local socket or named pipe. If prompted, check your [Docker context](https://docs.docker.com/engine/manage-resources/contexts/), select your local Docker Desktop or Engine and try again. The launchers do not change a remote context. If Desktop does not start, open it manually first.

### Connect a source locally

Keep your existing users, folder and documents. The launcher uses [optional environment files in Docker Compose 2.24.0 or later](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/). Sharing files alone requires no source keys.

1. As owner, choose **Connect a source** and enter the approved HTTPS origin. Save the generated `sources.env` beside Start. The browser generates a blank template and never asks for source keys.
2. In a local text editor, fill in separate read-only keys for `SYNC` and `READ_ADMIN`. Optionally fill `READ_TEAM` with one reader's key. Add a separate variable for each additional reader, for example `AGL_HANDBOOK_READ_CHEN`. Keep the variable reference in `ADMIN_READER`. Single-quote values containing `$`. Restrict the file to trusted operators.
3. Run Start again. In Sources, choose the connection, scope, retention and Agents. Assign each approved user their own credential. Invite new readers from the shared folder. Existing readers can reopen Studio to see their authorized catalog.
4. The collector has private storage. A folder invitation alone gives no source access. Edit source access to remove a grant or Agent link separately. Revoking a reader in **Manage readers** also removes all their source mappings.

Disable a source from Sources. Rotate credentials by editing the local file and running Start again. Keep the filled file out of any shared ZIP. If startup fails, check the address and use distinct keys. Teams with an existing server can [use their own OpenViking instance](#prepare-openviking).

### Share from a personal workspace

Choose **Save workspace** in the personal workspace. Drop its `.agl.json` file into your local shared folder. Pick one document by title, then review its latest text and the list of readers before publishing. The archive stays on your computer. Other documents, older versions and Agent links stay private. Single-document workspaces go straight to review. The file limit is 5 MB. Keep the plain-text archive private as it contains your history. Send only the invitation to your reader.

### Read on another device

1. Use an HTTPS root address that you control. Forward it to `http://127.0.0.1:8767`, preserving the original `Host` (including any non-default port) and `Origin`. Restrict access to an approved network and keep Docker bound to loopback.
2. If both devices already use the same permitted Tailscale network, [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) is one option. On the owner's machine, pick an unused port and run `tailscale serve --https=8443 http://127.0.0.1:8767`. Follow any HTTPS setup prompts and keep the command running.
3. Choose **Invite reader → Another device**. Enter a username and the full HTTPS root address from your proxy. Enable the address, check the domain and privately share the invitation. Studio accepts one reader address at a time. Owner sign-in and management stay local.
4. Accept within 15 minutes. On a personal device, choose **Remember this browser for 7 days** and bookmark the page after signing in. Ordinary sessions last up to eight hours. Opting in saves the token digest, reader's OpenViking credential and expiration in the private Docker volume. Sign out to forget the device. Avoid this option on shared devices.

### Direct links and Agent handoffs

- **New reader.** Use **Invite a reader** after publishing or **Invite reader** in a file. Choose **Copy invitation and link** and send it privately. The message explains how to sign in and what the invitation grants. The reader lands on that file and has access to the entire folder.
- **Returning reader.** Choose **Copy file link** or bookmark the page after signing in. Links include a filename and version identifier. They contain no text or credentials. Share only with people allowed to know the filename. Opening a link loads the current text with the reader’s permissions and flags changes since the link was created. If the session expires, ask for a new invitation.
- **Prepare for an Agent.** Open a file, choose **Prepare for an Agent** and optionally enter a task like “List three things to check before changing shifts.” Check the text, version and source, then paste into an approved chat or download Markdown. This exports the version you opened. Reopen for the latest text. Studio sends nothing to an external model.

### Edit and revoke access

- Owners can open **Edit text** or upload a file with the same name. Review the current text and readers, then publish a new version. Rename the draft to keep both. If the file or readers change during editing, review your draft again before publishing. Readers see the latest text when they reopen the file.
- In **Manage readers**, cancelling an unused invitation leaves existing access in place. Accepting a replacement link ends the previous session. Revoking access cancels invitations and sessions, forgets the browser and withdraws the folder grant. It cannot recall previously displayed or saved copies.
- Disable the HTTPS address to end sessions and invitations for that site. Local access stays available. Stop forwarding separately by closing the proxy or ending the foreground Serve command.

### Try one real handoff

Pick a document two people can share and expect to update, such as a closing checklist. Check that the entire folder is appropriate for both people. Publish the text and invite a colleague from the confirmation. The reader can open it in a separate browser, use it for a real task and bookmark the page.

When something changes, publish the new version and ask the reader to reopen the bookmark. Revoke access under **Manage readers** when the trial ends. Use **Feedback** to tell the host which step took the most effort or needed help. Leave out document text, names, internal addresses and invitations.

## Try your own files

1. [Open the personal workspace](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) or [download the offline HTML file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html), open it and choose **Try your own files**. Switch between English and Chinese at any time. Use approved, non-sensitive material.
2. Choose or drop in Word (`.docx`), PDF, or UTF-8 `.csv`, `.md`, `.markdown` and `.txt` files. You can also paste text. Each import accepts up to 5 MB. The workspace holds up to 100 documents and 5 MB including history. Add an updated file with the same name or choose **Add revision** to keep both versions. Original files are unchanged.
3. Choose **Prepare for an Agent**. Enter an optional task such as “List the changes my team should know about today.” The latest revision of the selected document is included by default. Review the title, source type, revision, timestamp and text. Copy the packet into your usual chat or download the Markdown attachment. Check you have permission to share it first.
4. Link several documents to `support, after-sales` and filter by Agent. Include other linked documents from the current list, or only new and updated documents for that Agent. A successful copy or a download request marks a revision as prepared. You send it yourself. **Copy text** copies the version in view, including older versions. TXT export includes the latest version of each matching document.
5. In **Practice team handoff**, share the document with Bob. Switch back to Alice, edit a line and publish it. Check Bob’s view, then revoke his access as Alice. Closing the rehearsal discards its local copy. Managing real members requires a deployed workspace.

**Continue later.** By default, closing the page discards your work. Choose **Save workspace** and reopen the downloaded `.agl.json` in an empty workspace. On a personal device you can also confirm **Remember in this browser**. Revisit the same address with the same browser to resume. Choose **Saved · Manage** to turn it off and clear the browser copy. This tab and your downloads stay intact.

Both options keep documents, revisions, Agent links and handoff progress in plain text. Task text, practice edits and folder permissions are excluded. Other pages on the same origin and people using the same browser may read the browser copy. Quotas, offline file restrictions and clearing site data can affect storage. Download a separate backup of anything important.

**What gets imported.** Both the online and offline versions extract text in your browser and keep the file name and text. Word imports the document body and tables, up to 5 MB of uncompressed document XML. PDFs need selectable text and can have up to 200 pages. For scanned documents, use text recognition first and paste the result. Complex layouts can change reading order. CSV retains the original rows and formulas as plain text. Review the preview before sharing.

**Follow a local folder.** Browsers with a directory picker, such as desktop Edge and Chrome, offer **Connect folder** in an empty workspace. With permission, Studio reads nonempty, non-hidden Markdown and TXT files at the top level every 15 seconds. **Read now** refreshes immediately. Moving a file out also removes its history from the page. To keep a snapshot, save your workspace or stop reading and keep the copies. Reopening the saved workspace does not reconnect the folder.

**Give feedback.** Pick a topic and write a short note. Copy, download or share it with the person who invited you. The app adds the version, screen and topic. To report an issue publicly, open a [GitHub draft](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md), fill it in and submit it yourself. Your note is excluded from public links. Leave out documents, credentials, addresses and logs.

## Try the sample first

[Open the demo](https://liiider.github.io/Agent-Growth-Layer/?lang=en) or [download the offline HTML file](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-demo.html). With Docker, run the same sample on [127.0.0.1:8766](http://127.0.0.1:8766).

```sh
docker run -p 127.0.0.1:8766:8765 ghcr.io/liiider/agent-growth-layer:0.8.0a16 agl demo --host 0.0.0.0
```

With Compose, download [demo.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/demo.yaml) and run `docker compose -f demo.yaml up -d --wait`. No environment file is needed. Run `docker compose -f demo.yaml stop` to stop the sample.

- As Alice, click **Publish revision**. Switch to Bob and open **Returns handbook**. Both see the 28-day revision. Only Alice can read customer preferences.
- Switch back to Alice. Under **Members**, select Bob's `handbook` grant, set his reader to **No access** and save. Switch to Bob again. His access ends. **Reset sample** restores the initial state.
- **Practice setup** opens a separate empty workspace. Choose `handbook`, dataset `policies`, sealed copies, Agent `support` and Alice's own reader. Confirm to receive three example documents. **Back to sample** returns to the original scenario.

The sample simulates users and sync in one browser tab. Reloading resets the fictional data. Keep credentials out of the sample. Your deployment starts with a separate workspace.

## Generate a startup ZIP

[Deploy your workspace](https://liiider.github.io/Agent-Growth-Layer/?lang=en#deploy) generates startup files in your browser without contacting your services. Supply the OpenViking HTTPS origin, account ID and administrator user ID. Download `agl-studio-start.zip` and extract it into a new directory writable only by the operator. It contains `compose.yaml`, `studio.env` and `START.txt`. Compose pulls the image at startup.

The default setup browses shared files without any source keys. If you included a source, complete the three empty keys in `studio.env` on the host for the collector, read-only source sync and the administrator’s own reader. Check the prerequisites below and skip to the [Compose startup command](#start-with-docker-compose) with your generated settings.

## Prepare OpenViking

1. Use API key authentication and enable directory ACLs. The local integration used OpenViking 0.6.0 and the official Python SDK 0.1.26. See the [account API](https://github.com/volcengine/OpenViking/blob/v0.6.0/docs/en/reference/api/admin.md) and [directory ACLs](https://github.com/volcengine/OpenViking/blob/v0.6.0/docs/en/reference/api/acl.md).
2. Prepare a restricted shared directory such as `viking://resources/support`. Allow indexing to complete and check its effective grants. Give each intended reader access under their own ordinary user ID in the same account. Pick one ordinary user to administer Studio. Keep root credentials out of Studio.
3. Make sure the container can reach an HTTPS origin for OpenViking. Inside Docker, `127.0.0.1` refers to the container itself. If your service only accepts loopback HTTP, [run the wheel](#run-the-python-package) on that same host.

## Start with Docker Compose

Use Docker with Linux containers and a version of Compose that supports `up --wait`. Choose a new directory that only operators can write to.

- **Online** — Save [compose.yaml](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/compose.yaml) and [studio.env.example](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/studio.env.example) in that directory. Compose pulls the [public image](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer) `ghcr.io/liiider/agent-growth-layer:0.8.0a16` for AMD64 or ARM64.
- **Bundled image** — Download the [AMD64 ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-amd64.zip) or [ARM64 ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-studio-0.8.0a16-linux-arm64.zip). Extract the ZIP into that directory.

Compare the downloaded files with [SHA256SUMS](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/SHA256SUMS) using `sha256sum` or PowerShell's `Get-FileHash`.

For manual setup, copy `studio.env.example` to `studio.env` and replace the three values. The browser-generated ZIP already includes `studio.env`.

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

Open [Studio](http://127.0.0.1:8765/?lang=en), enter the designated user’s **Personal key** and click **Open workspace**. Choose **Open shared files** or select **Shared files** in the sidebar. Browse folders, search names on the current page and open text with your own permissions. No collector account is required. If startup fails, use `docker compose logs --tail 30 studio` to identify missing settings. The health endpoint checks the process. Signing in checks the identity and directory.

**Build from source.** Run `docker build -t agl-studio:local .` at the repository root, set `AGL_IMAGE=agl-studio:local` in the calling shell and run `docker compose -f deploy/compose.yaml up -d --wait`. The source tree uses `deploy/studio.env`.

## Connect a source

Create a dedicated ordinary OpenViking user, `agl-collector`, to hold private sync progress and any approved copies. Keep that identity separate from workspace members. It does not need write access to the shared directory. Use a separate read-only identity for syncing the source and a distinct read credential for each authorized member.

If you generated a ZIP with RAGFlow, keep `AGL_HANDBOOK_READ_ADMIN` and the `AGL_HANDBOOK_ADMIN_READER` setting pointing to it. Choose **Use my reader** in the access step. The manual example below uses `AGL_HANDBOOK_READ_ALICE` for the same purpose. Use one configuration.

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
| Members | Map each colleague to their ordinary OpenViking user ID. They also need access to the shared directory. |
| Sources → Connect source | Confirm the workspace and choose `handbook`. Enter an alias and select or enter a RAGFlow dataset ID. Use references unless copies are explicitly permitted. |
| Agent links | Associate the handbook with `support` and `after-sales`. Select each reader’s own credential reference. Review the scope and click **Connect and sync** to save. Studio reports sync progress and received records. |
| Catalog | After the first successful sync, open the current record, original link and revision history. The original service still requires its own authorization. |
| Sources | Check the last successful scan, coverage and any action required. Sync now, pause, resume or disable one source at a time. |

**Send a colleague a record.** Search by document name or ID and choose **Copy record link**. Share it privately with an authorized colleague. The link contains the source alias, record ID and version. It carries no text, login code or key and cannot grant access. After signing in, the recipient sees their current authorized version and a notice if it differs. Local owners sharing across devices should [set up a reader address](#read-on-another-device) first.

**Use it in a task.** Filter by Agent and open the record to prepare a handoff. Write the task, check the version and source, then copy the preview or download Markdown. References, binary files and records without readable text include only identifying information, version and provenance. Check the recipient's access before exporting.

**Access and views are separate.** Unlinking a view leaves access by source intact. Revoke a reader's grant under Members or at the original service. Removing a member ends their Studio sessions. Pausing or disabling a source closes its catalog entries and blocks new source requests. In-flight requests may finish and material already delivered to a browser cannot be recalled.

Each authorization scope needs its own set of variables. For a second connection, use a new uppercase alphanumeric slot, for example `AGL_LINK_MEMORY=mem0 https://memory.example.org`, `AGL_MEMORY_SYNC` and `AGL_MEMORY_READ_ALICE`. Recreate the container after changing operator settings. Keep existing slot names bound to their original endpoint and scope. Dify and Langfuse have only been exercised with simulated responses.

## Run the Python package

Install the [wheel](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agent_growth_layer-0.8.0a16-py3-none-any.whl) in a Python 3.11+ environment. It bundles the web UI. The native process reads environment variables supplied by the shell or service manager. In a POSIX shell, replace the sample settings and run the following commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install ./agent_growth_layer-0.8.0a16-py3-none-any.whl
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
- If sign-in fails, check the exact URL, identity, account and directory ACL. If the catalog is empty, check the reader mapping and sync status. AGL groups multiple RAGFlow file links by document ID. Conflicting metadata or counts mark a scan incomplete. Check for concurrent changes in RAGFlow.
