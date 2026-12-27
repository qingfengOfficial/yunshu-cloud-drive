# 云枢网盘 v2.2.0 主题工坊版发布说明（2026-12-27）

> 本版以 **E145** 为功能基线，把主题从「换配色」升级为 **四套独立设计语言**，并补齐次级面板、独立业务模块与动效层。仅前端 `index.html`、`landing.html`、元数据 / 文档、测试与发布包变更；不改任何后端接口、数据格式或权限语义。文中测试数字均为项目自测，**不是第三方审计或生产级保证**。

## 一、版本概览

- **版本**：v2.2.0 Theme Studio Edition（主题工坊版）
- **功能基线**：E145；版本元数据为 `2.2.0 / E145 / 主题工坊 / 2026-12-27`
- **许可证**：Apache License 2.0
- **运行要求**：Node.js ≥ 18，无需 npm install / 数据库 / Redis
- **运行形态**：账户空间版（8088）与公共投递版（8089），各用独立配置与数据目录

## 二、主题工坊与设计语言

- **四套独立设计语言**：纸本档案 / 拂晓（Fluent 2）/ 液态玻璃 / 印刷粗野。版式、字体、圆角、边框、阴影、密度与动效一起切换，不是换配色。
- **纸本档案**：8 套纸色 + 跟随系统；宋体、发丝线与印章红，保留档案装帧气质。
- **主题工坊**：980px 居中模态（手机底部单栏），4 张布局预览式皮肤卡 + 8 张纸色卡；悬停 / 聚焦只预览，点击才应用，方向键 / Home / End 循环；设置抽屉与调阅台同源。
- **全界面覆盖**：主界面外壳、全部次级面板与弹层（分享管理、审批、回收站、通知、投递收集、传输中心、MCP 接入、后台、版本记录、详情抽屉、右键菜单、个人菜单、命令面板等）以及团队空间、智能查阅、远程下载、私人保险箱、系统自检、在线文档编辑器与导出菜单、分享在线编辑、复制兜底、存储清理助手等独立业务模块均纳入四套设计语言。

## 三、动效与过渡

- 四皮肤节奏 token（按压、回弹、快慢过渡、弹层、抽屉、主题切换）与主题切换材质形变（底色 / 文字 / 边框 / 圆角 / 阴影）。
- 既有弹层保留动画名并采用皮肤节奏；补齐缺失入场与遮罩淡入；按压缩放 / 释放回弹统一反馈。
- `prefers-reduced-motion: reduce` 与 `:root[data-anim="off"]` 下关闭入场、按压与材质形变过渡，内容立即可见。
- 仅使用 `transform` / `opacity` / `scale` / 颜色 / 圆角 / 阴影，不使用 `transition: all` 或 `will-change`。

## 四、升级兼容

- 不升版本号、不改 `server.js` 接口与数据格式、不改配额 / 权限 / 审计语义；内联脚本仍 59 段。
- 既有账户、共享、MCP 配置与前端本地偏好可直接沿用；升级后无需数据迁移。
- 三版 `index.html`（根目录、`账户空间版/`、`公共投递版/`）逐字节一致；`landing.html` 同步 v2.2 主题工坊版叙事。

## 五、验收范围与边界

- 本项目自测覆盖主题工坊、次级面板、剩余业务模块、动效降级、MCP 双向支持、双版本边界、三版一致性与源码包逐文件哈希对版；测试为作者本地自测，不是第三方复现、独立安全审计或生产级保证。
- 视觉效果以 Chromium 桌面 1440×900 与手机 390×844 实测为准；未在真实微信 / 企业微信 WebView 完整矩阵实测 `@starting-style`、`dvh`、`backdrop-filter`。
- 动效层只覆盖视觉表现，不改任何业务逻辑、权限、配额或接口；完整边界见 [README](../README.md)。

## 六、文档

- [MCP 支持指南](https://github.com/qingfengOfficial/yunshu-cloud-drive/blob/main/docs/MCP支持.md)（[English](https://github.com/qingfengOfficial/yunshu-cloud-drive/blob/main/docs/en/MCP.md)）：HTTP / stdio 接入、33 个工具、资源与提示词、外部 MCP 白名单 / 调用历史 / 预设、权限边界与排障。
- [Agent 操作配置指南](https://github.com/qingfengOfficial/yunshu-cloud-drive/blob/main/docs/Agent操作配置指南.md)（[English](https://github.com/qingfengOfficial/yunshu-cloud-drive/blob/main/docs/en/Agent-Setup.md)）：接入方式选择、令牌与最小授权、常见客户端配置位置、复制即用模板、系统提示词模板、常用工具调用与典型流程。
- 完整文档索引见 [docs/README.md](https://github.com/qingfengOfficial/yunshu-cloud-drive/blob/main/docs/README.md)。
