# 云枢网盘文档索引

| 文档 | 内容 |
|---|---|
| [配置指南](配置指南.md) | 配置项总表、配置文件位置、双版本推荐配置、环境变量覆盖、反向代理 / Passkey / 邮件注意事项 |
| [部署指南](部署指南.md) | 源码包目录速览、本机启动、systemd / supervisor、Nginx HTTPS、备份与排障 |
| [源码包文件与配置说明](源码包文件与配置说明.md)（[英文版](en/PACKAGE-FILES-AND-CONFIG.md)） | 源码包目录与文件清单、运行必需/可选文件、`package.json` 与启动方式、`config.json` 全部字段、双版本配置、托管平台（含 WorkBuddy）Node 运行要求与排错 |
| [MCP 支持指南](MCP支持.md)（[英文版](en/MCP.md)） | 云枢作为 MCP 服务端（HTTP `/mcp`、stdio 桥接、34 个工具、资源 / 提示词）与 MCP 客户端（外部服务器、白名单、调用历史与预设）的配置、权限边界与排障 |
| [Agent 操作配置指南](Agent操作配置指南.md)（[英文版](en/Agent-Setup.md)） | 把外部 AI Agent 接入云枢：接入方式选择、令牌与最小授权、常见客户端配置位置、复制即用模板、系统提示词模板、常用工具调用、典型流程与排障清单 |
| [配置指南（英文版）](en/CONFIGURATION.md) | 英文版配置参考 |
| [部署指南（英文版）](en/DEPLOYMENT.md) | 英文版部署说明 |
| [部署样例（docs/deploy）](deploy/README.md) | Nginx、systemd、supervisor 占位示例 |
| [双版本说明](../双版本说明.md)（[英文版](../双版本说明.en.md)） | 账户空间版与公共投递版的边界、启动与数据守护 |
| [双版本部署（README-双版本）](../README-双版本.md)（[英文版](../README-双版本.en.md)） | 双版本部署与功能差异 |
| [邮件验证码配置](../邮件验证码配置.md)（[英文版](../邮件验证码配置.en.md)） | Resend、Turnstile 与管理员后台配置说明 |
| [v2.6.0 灵犀版发布说明](RELEASE_v2.6.0.md) | FeelCurve 多批交互与动效增强（主题 / 存储 / 帮助 / 分享四个实验室）、全面交互审计与缺陷修复、双版本同步、升级兼容、验收范围与边界 |
| [v2.0.0 最终版发布说明（历史 PDF）](云枢网盘-v2.0.0-最终版发布说明.pdf) | 历史版本发布说明存档 |
| [结构治理评估](REFACTOR_ASSESSMENT.md) | 架构与治理评估 |
| [项目自测目录](../tests/) | 验收与回归脚本（部署可忽略；测试数字为项目自测，非第三方审计） |

源码包首次运行：把根目录 `config.example.account.json` 复制为 `config.json`、`config.example.public.json` 复制为 `config.public.json`，然后运行 `start-account.sh` / `start-public.sh`；详见 [部署指南](部署指南.md) 与 [配置指南](配置指南.md)。
