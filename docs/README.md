# 云枢网盘文档索引

| 文档 | 内容 |
|---|---|
| [配置指南](配置指南.md) | **配置项总表**、配置文件位置、双版本推荐配置、环境变量覆盖、反向代理/Passkey/邮件注意事项 |
| [部署指南](部署指南.md) | 源码包目录速览、本机启动、systemd/supervisor、Nginx HTTPS、备份与排障 |
| [MCP 支持指南](MCP支持.md)（[English](en/MCP.md)） | E130 + E131 + E132 + E133 + E134 + E135 + E136 + E137 + E138 / v2.2.0 主题工坊版（MCP 能力自 E130 起）：云枢作为 MCP 服务端（HTTP `/mcp`、stdio 桥接、33 个工具 + 资源模板/folder/completion + Prompts）与 MCP 客户端（「MCP 接入」面板、`/mcp-servers`、HTTP/stdio 外部服务器、工具/资源/提示词白名单、停用/编辑、外部资源模板/提示词代理与浏览、提示词参数补全、最近 20 次调用历史、E134 面板视觉与交互增强、E135 服务器/调用检索筛选与聚合 API 查询参数、E136 工具调用 Schema 模板/校验/结果视图、E137 配置导出/清空调用/测试全部/提示词补全与动效打磨、E138 调用预设/历史预设标注/搜索）的配置、权限边界与排障 |
| [Configuration Guide (English)](en/CONFIGURATION.md) | English configuration reference |
| [Deployment Guide (English)](en/DEPLOYMENT.md) | English deployment guide |
| [部署样例（docs/deploy）](deploy/README.md) | Nginx、systemd、supervisor 占位示例 |
| [双版本说明](../双版本说明.md)（[English](../双版本说明.en.md)） | 账户空间版与公共投递版的边界、启动与数据守护 |
| [双版本部署（README-双版本）](../README-双版本.md)（[English](../README-双版本.en.md)） | 双版本部署与功能差异 |
| [邮件验证码配置](../邮件验证码配置.md)（[English](../邮件验证码配置.en.md)） | Resend、Turnstile 与管理员后台配置说明 |
| [v2.2.0 主题工坊版发布说明](RELEASE_v2.2.0.md) | E145 新版本：主题升级为四套独立设计语言（纸本档案 / 拂晓 Fluent / 液态玻璃 / 印刷粗野，不是换配色）、纸本 8 套纸色（含月白 / 松烟）+ 跟随系统、980px 居中「主题工坊」模态（手机底部单栏弹层）、4 张布局预览皮肤卡 + 8 纸色 + 跟随系统、悬停/聚焦只预览点击才应用、设置抽屉与调阅台同源、11 主题对比度实测；MCP 双向支持与 E139–E143 维护延续；含升级兼容、验收范围与边界（项目自测 20/20，非第三方审计）。 |
| E148 维护增强（v2.2.0 同版本重打包发布） | 动效与过渡增强层：四皮肤节奏 token、主题切换材质形变、E67 / E62 缺失入场、E146/E147 按压缩放回弹、reduced-motion / data-anim=off 降级；新增 `tests/e148-motion-check.py` 11/11；详见 [CHANGELOG](../CHANGELOG.md) E148 节。 |
| E146 维护增强（v2.2.0 同版本重打包发布） | 四套设计语言覆盖分享管理 / 审批 / 回收站 / 通知 / 投递收集 / 传输中心 / MCP / 后台 / 详情抽屉 / 右键菜单等全部次级面板与弹层；修正 E145 两处选择器误写；新增 `tests/e146-secondary-panels-check.py` 4/4；详见 [CHANGELOG](../CHANGELOG.md) E146 节。 |
| E147 维护增强（v2.2.0 同版本重打包发布） | 补齐团队空间 / 智能查阅 / 远程下载 / 私人保险箱 / 系统自检 / 在线编辑器 + 导出菜单 / 分享在线编辑 / 复制兜底 / 存储清理助手的四套设计语言覆盖；新增 `tests/e147-remaining-modules-check.py` 4/4；详见 [CHANGELOG](../CHANGELOG.md) E147 节。 |
| [v2.1.0 星桥版发布说明](RELEASE_v2.1.0.md) | E130 新版本 + E131/E132/E133/E134/E135/E136/E137/E138 增强 + E139 多主题装帧（六套纸色 + 跟随系统）+ E140 工具区重构（Mochi 分段筛选/排序/视图、标签裸行、手机两行工具轨）+ E141 导航壳重构（按 UI Moments + Mochi 重做 44px 胶囊侧栏/悬浮抽屉、62px 桌面顶栏与手机两行网格顶栏、48×28 底栏指示块；E139–E141 已同步双版本、尚未重新打包）：MCP 双向支持、资源模板/completion、外部资源/提示词、工具/资源/提示词白名单、停用/编辑、资源/提示词/模板浏览、参数补全、最近调用历史、E134 面板 UI 设计增强、E135 检索筛选与聚合 API 查询参数、E136 工具调用辅助（Schema 模板/本地校验/结果视图与复制）、E137 配置导出/清空调用/测试全部/提示词补全/嵌套 Schema 与动效打磨、E138 调用预设/历史预设标注/搜索（已重新打包并更新 GitHub Release）、E139 主题装帧（纸本/夜读/青瓷/蓝晒/秋藏/紫檀 + 跟随系统，顶栏样本册与设置主题网格）、E140 工具区重构、E141 导航壳重构（UI Moments + Mochi：侧栏/顶栏/底栏）、版本元数据、验收范围与升级说明 + E142 新建文件夹闭环（应用内对话框 / 重名校验 / 任意视图定位，替代原生 prompt） + E143 官网做主页与登录浮层（未登录 / 以官网整屏铺底、门禁变中央弹窗/底部抽屉、返回官网浏览与 CTA 再唤起、语言双向同步、手机顶栏入口胶囊、Toast 宽度修复；项目自测 11/11） |
| [v2.0.0 最终版发布说明](RELEASE_v2.0.0.md)（[English](en/RELEASE_v2.0.0.md)） | 最终版范围、验收边界 |
| [最终版发布说明 PDF](云枢网盘-v2.0.0-最终版发布说明.pdf) | 可直接分发的发布说明 |
| [结构治理评估](REFACTOR_ASSESSMENT.md) | 架构与治理评估 |
| [动效审计计划](../animation-plans/README.md) | E124–E126、E137 动效/手势审计与审查记录（开发参考；E138 沿用其降级规范） |
| [项目自测目录](../tests/) | 验收与回归脚本（部署可忽略；测试数字为项目自测，非第三方审计） |

源码包首次运行：把根目录 `config.example.account.json` 复制为 `config.json`、`config.example.public.json` 复制为 `config.public.json`，然后运行 `start-account.sh` / `start-public.sh`；详见 [部署指南](部署指南.md) 与 [配置指南](配置指南.md)。