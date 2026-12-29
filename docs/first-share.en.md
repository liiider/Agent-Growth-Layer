# Share one document with a colleague

[简体中文](first-share.md) · [Try it on your own](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try) · [Get the local ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip)

## I received an invitation

**All you need is a browser.** Check the sender and username, open the link within 15 minutes of creation and choose **Accept and sign in**. This link works once. Keep it private.

- If the host is `127.0.0.1`, open a different browser or private window on the computer running AGL. For your own phone or laptop, ask the owner for [an HTTPS invitation](deployment.en.md#read-on-another-device).
- An invitation sent from a file opens that document first. You can read the entire folder, including future additions. On a personal device you can choose **Remember this browser for 7 days**. Bookmark the file page after signing in.
- Reopen the bookmark for the current text. If you have permission to give it to an Agent, choose **Prepare for an Agent**, review the version and source, then copy or download. You can also just read the document here.

## I want to invite a colleague

1. Pick something both of you can use, such as a shift checklist. Make sure the whole folder is suitable for the reader.
2. The owner needs [Docker](https://docs.docker.com/get-docker/) with Linux containers. Finish setup, then extract the [local ZIP](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip). Open `Start.cmd` on Windows or `Start.command` on macOS. On Linux run `sh Start.command` in the extracted folder. First launch needs internet access to download the images.
3. Drop a document into the browser or paste text. If you saved your [personal workspace](https://liiider.github.io/Agent-Growth-Layer/?lang=en#try), drop its `.agl.json` file here and choose one document. Review the text and audience before publishing.
4. Choose **Invite a reader**, assign a username and pick a device. For another device, [set up HTTPS first](deployment.en.md#read-on-another-device). Choose **Copy invitation and link** and send the message privately. Keep the host and services running while your colleague reads.

Next time something changes, choose **Edit text** and publish the new version. Signed-in readers can return through a bookmark or file link. A file link includes the name and grants no access. To end sharing, revoke access in **Manage readers**. **Stop pauses the services** and keeps your data. You cannot recall saved copies.

## Our team already has a source

If you started with local sharing, choose **Connect a source** to [keep the same workspace](deployment.en.md#connect-a-source-locally). Existing readers keep their accounts.

If you already use OpenViking, ask your administrator to [deploy Studio](deployment.en.md#prepare-openviking), [connect an approved source](deployment.en.md#connect-a-source) and grant each person access separately.

1. Find the handbook by name. Choose **Copy record link** and send it privately with the task your colleague needs to complete.
2. Your colleague opens the current version with their own account. If they need an Agent, they can review the content and its source before copying it. The link grants no access.
3. When the original changes, reopen the same link to see the current version and the change notice. When a colleague leaves, revoke their grant. Others should retain their access.

## Share a quick note

Choose **Feedback** and copy or share a note with your host. You do not need a GitHub account.

> I wanted to ______. I needed help at ______. I expected ______.

Something that saved you time is useful too. Omit documents, usernames, internal addresses and invitations. [Feedback on GitHub](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md) is public.
