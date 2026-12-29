# 用一份资料开始交接

[English](first-share.en.md) · [先自己试用](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try) · [下载本机共享包](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip)

## 我收到了邀请

**读者只需要浏览器。** 核对邀请人和用户名，在链接生成后 15 分钟内打开，点「接受邀请并登录」。链接只能使用一次，请勿转发。

- 链接中的主机是 `127.0.0.1` 时，在运行 AGL 的那台电脑上用另一个浏览器或隐私窗口打开。要在自己的手机或电脑上读，请邀请人提供[可访问的 HTTPS 邀请](deployment.md#在其他设备查阅)。
- 从文件发出的邀请会[直接打开正文](reader-cn.png)。你可以查阅整个共享目录和后续新增的资料，不能修改文件。在自己的设备上可以选择记住 7 天，登录后收藏文件页。
- 下次从书签打开就能看到当前正文。需要给 Agent 用时，先确认资料获准外发，再点「交给 Agent」，核对版本和出处后复制或下载。只想自己阅读时直接使用正文即可。

## 我要邀请同事

1. 选一份两个人都可以用的资料，例如下一班要用的交班须知。确认整个目录适合对方阅读。
2. 负责人完成 [Docker 安装和首次设置](https://docs.docker.com/get-docker/)，完整解压[本机共享包](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a16/agl-local.zip)。Windows 双击 `Start.cmd`，macOS 双击 `Start.command`，Linux 在解压目录运行 `sh Start.command`。首次需要联网下载镜像。
3. 浏览器打开后拖入文件或粘贴文字。用过[个人工作区](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)也可以拖入自己保存的 `.agl.json`，[只选一份](select-cn.png)。核对正文和可见成员，再发布。
4. 点「邀请读者查阅」，给对方指定独立用户名，选好设备后生成邀请。点「复制邀请说明和链接」，私发给对方。跨设备先[配置 HTTPS 入口](deployment.md#在其他设备查阅)。查阅时保持这台电脑和服务运行。

下次规则有变，打开文件点「编辑正文」，发布新版。已登录的同事可用原书签或普通文件链接回来。普通链接含文件名，不授予访问权。结束共享时，在「管理读者」收回权限。**Stop 只会停止服务**，本机资料保留，已保存的副本无法收回。

## 我们有自己的企业来源

已经在本机共享过文件时，点「连接已有来源」，[用原工作区继续](deployment.md#在本机接入来源)。已有读者无需重新注册。

已有 OpenViking 时，请管理员按[部署指南](deployment.md#准备已有服务)启动 Studio，[接入一项批准的来源](deployment.md#接入第一个来源)，给两人分别分配读取权限。

1. 交班人用文档名找到这次要用的手册，点「复制资料链接」，把链接和需要处理的事一起私发给接班人。
2. 接班人用自己的账号打开当前版。需要 Agent 协助时，点「交给 Agent」检查内容和出处，再决定是否复制。普通资料链接不授予权限。
3. 等原件确有变动，沿同一链接查看当前版和变化提示。结束一人的试用时撤销其来源权限，另一人仍可继续工作。

## 留一句反馈

点「反馈体验」，复制或分享给邀请人即可，无需 GitHub 账号。

> 我想做 ______，在 ______ 这一步需要别人帮忙。我原本希望 ______。

也欢迎说哪一步最省事。请省略资料、用户名、内部地址和邀请链接。[在 GitHub 反馈](https://github.com/liiider/Agent-Growth-Layer/issues/new?template=first-use.md)的内容会公开。
