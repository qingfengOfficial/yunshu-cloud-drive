# 云枢网盘文档索引

| 文档 | 内容 |
|---|---|
| [配置指南](配置指南.md) | **配置项总表**、配置文件位置、双版本推荐配置、环境变量覆盖、反向代理/Passkey/邮件注意事项 |
| [部署指南](部署指南.md) | 源码包目录速览、本机启动、systemd/supervisor、Nginx HTTPS、备份与排障 |
| [MCP 支持指南](MCP支持.md)（[English](en/MCP.md)） | E130 + E131 + E132 + E133 + E134 + E135 + E136 + E137 + E138 / v2.1.0 星桥版：云枢作为 MCP 服务端（HTTP `/mcp`、stdio 桥接、33 个工具 + 资源模板/folder/completion + Prompts）与 MCP 客户端（「MCP 接入」面板、`/mcp-servers`、HTTP/stdio 外部服务器、工具/资源/提示词白名单、停用/编辑、外部资源模板/提示词代理与浏览、提示词参数补全、最近 20 次调用历史、E134 面板视觉与交互增强、E135 服务器/调用检索筛选与聚合 API 查询参数、E136 工具调用 Schema 模板/校验/结果视图、E137 配置导出/清空调用/测试全部/提示词补全与动效打磨、E138 调用预设/历史预设标注/搜索）的配置、权限边界与排障 |
| [Configuration Guide (English)](en/CONFIGURATION.md) | English configuration reference |
| [Deployment Guide (English)](en/DEPLOYMENT.md) | English deployment guide |
| [部署样例（docs/deploy）](deploy/README.md) | Nginx、systemd、supervisor 占位示例 |
| [双版本说明](../双版本说明.md)（[English](../双版本说明.en.md)） | 账户空间版与公共投递版的边界、启动与数据守护 |
| [双版本部署（README-双版本）](../README-双版本.md)（[English](../README-双版本.en.md)） | 双版本部署与功能差异 |
| [邮件验证码配置](../邮件验证码配置.md)（[English](../邮件验证码配置.en.md)） | Resend、Turnstile 与管理员后台配置说明 |
| [v2.1.0 星桥版发布说明](RELEASE_v2.1.0.md) | E130 新版本 + E131/E132/E133/E134/E135/E136/E137/E138 增强：MCP 双向支持、资源模板/completion、外部资源/提示词、工具/资源/提示词白名单、停用/编辑、资源/提示词/模板浏览、参数补全、最近调用历史、E134 面板 UI 设计增强、E135 检索筛选与聚合 API 查询参数、E136 工具调用辅助（Schema 模板/本地校验/结果视图与复制）、E137 配置导出/清空调用/测试全部/提示词补全/嵌套 Schema 与动效打磨、E138 调用预设/历史预设标注/搜索（已重新打包并更新 GitHub Release）、版本元数据、验收范围与升级说明 |
| [v2.0.0 最终版发布说明](RELEASE_v2.0.0.md)（[English](en/RELEASE_v2.0.0.md)） | 最终版范围、验收边界 |
| [最终版发布说明 PDF](云枢网盘-v2.0.0-最终版发布说明.pdf) | 可直接分发的发布说明 |
| [结构治理评估](REFACTOR_ASSESSMENT.md) | 架构与治理评估 |
| [动效审计计划](../animation-plans/README.md) | E124–E126、E137 动效/手势审计与审查记录（开发参考；E138 沿用其降级规范） |
| [项目自测目录](../tests/) | 验收与回归脚本（部署可忽略；测试数字为项目自测，非第三方审计） |

源码包首次运行：把根目录 `config.example.account.json` 复制为 `config.json`、`config.example.public.json` 复制为 `config.public.json`，然后运行 `start-account.sh` / `start-public.sh`；详见 [部署指南](部署指南.md) 与 [配置指南](配置指南.md)。