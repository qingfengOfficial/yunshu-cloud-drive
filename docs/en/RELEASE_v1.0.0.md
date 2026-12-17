[简体中文](../RELEASE_v1.0.0.md) | **English**

# Yunshu Drive v1.0.0

First public release, based on E44.

## What's Included

- Account-space edition: separate spaces for admins and members, quotas, login, WebDAV, sharing, recycle bin, and admin panel.
- Public drop edition: anonymous upload/download; admin panel, export, and WebDAV are disabled.
- Share access limits, drop links, admin share overview, and forced sign-out.
- Upload pause/resume/cancel, recovery after refresh, and server-confirmed transfer rates.
- Dedicated `trashedAt` field for the recycle bin, admin preview and immediate cleanup, and automatic cleanup on startup.
- One-click deployment script: token generation, config writing, startup, health checks, and status/restart/stop.

## Verification

E44 22/22, E43 24/24, E42 21/21, E41 28/28, E40 22/22, E39 24/24.

## Boundaries

Real Resend email delivery, ChmlFrp external tunnels, physical disk tenant isolation, and long-running stability tests that actually wait 1 hour for the hourly backend timer were not verified within the release package. Use an HTTPS reverse proxy for public deployment.
