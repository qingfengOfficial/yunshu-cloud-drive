# 部署样例说明

本目录只包含脱敏的占位示例，**不包含**任何真实域名、证书、令牌、内网路径或隧道二进制文件。

- `nginx-yunshu.conf.example`：账户版 8088 / 公共版 8089 的 HTTPS 反向代理样例。
- `systemd/yunshu-account.service.example`、`systemd/yunshu-public.service.example`：Linux systemd 托管样例。
- `supervisor-yunshu.conf.example`：supervisor 托管样例。

使用前请把 `/opt/yunshu`、`drive.example.com`、`share.example.com`、证书路径、运行用户和 Node 路径替换为你的实际值，并按照 [`../配置指南.md`](../配置指南.md) 设置 `host`、`origin`、`trustedOrigins`、`webauthnRpId`/`webauthnOrigins` 等字段。

部署步骤与排障见 [`../部署指南.md`](../部署指南.md)。