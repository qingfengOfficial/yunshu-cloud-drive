**简体中文** | [English](README.en.md)

![云枢网盘 · v1.1.0 官网宣传页](docs/assets/yunshu-promo-real.png)

# 云枢网盘 · Yunshu Drive

**Yunshu Drive** is an open-source, zero-dependency, self-hosted private cloud drive and personal cloud storage server written in Node.js. It ships two editions — an account workspace edition and a public dropbox / delivery edition — with WebDAV, file sharing, full-text search, clipboard upload, an activity ledger, a command palette, a responsive landing page, and one-click deployment for Linux, macOS, Windows, NAS, homelab, and Android Termux.

一个开箱即用的双版本私有云盘：同一套 Node.js 后端和单页前端，拆成「账户空间版」与「公共投递版」。可用于自建私有云盘、个人网盘、家庭 NAS 文件服务器或小团队文件投递站。

- **账户空间版**：必须登录；管理员 / 成员独立空间、配额、回收站、分享、WebDAV、审计。
- **公共投递版**：匿名上传 / 下载的公共空间；不开放后台、导出和 WebDAV。
- **零依赖**：只需要 Node.js ≥ 18，不需要数据库和 Redis。
- **一键部署**：生成管理员令牌、写配置、启动双版本、健康检查、打印登录信息。
- **官网宣传页**：两版公开托管单文件 `landing.html`，纸本档案美学、零外链、桌面与手机适配。

当前版本：**v1.1.0**（Apache-2.0 许可证；功能基线为 E57 最终验收，覆盖 E53–E57 的账号页、官网宣传页、剪贴板 2.0、访客分享页 2.0、流转账本与调阅台）。

## 功能

- **账号页「档案馆入口」**：未登录双栏设计（深色品牌栏 + 纸本登录卡）；密码显示/隐藏切换、四模式登录标签滑动底座、提交加载态与错误淡入；手机单列品牌标题；适配暗色与减弱动效。
- **官网宣传页**：顶栏阅读进度条与吸顶态、首屏精细指针 3D 视差、工作流错峰入场、能力卡指针光斑与图标轻旋转、FAQ 答案淡入；`/landing.html`、`/landing`、`/site` 三路由公开托管（gzip/brotli、ETag/304、安全头，不注入令牌）。
- **剪贴板 2.0**：文件视图 `Ctrl/Cmd+V` 支持内部剪贴板与系统剪贴板；系统文件/截图上传到当前文件夹，纯文本生成 `.txt`；内部剪贴板持久化并跨标签同步；复制失败降级与手动复制面板；输入框与分享页不拦截正常粘贴。
- **流转账本**：按账户隔离的操作流水（文件、分享、留言、版本等元数据），`GET/DELETE /activity`、分类/搜索/分页/按项目查看；详情抽屉真实时间线；公共版不记录、不暴露账本。
- **访客分享页 2.0**：文件分享、投递链接、访问上限、提取码；≥5 项时提供检索与类型筛选、整包 ZIP 流式下载（`GET /s/:slug/zip`）；失败加载可重试；浏览器直达 `/s/:slug` 跳转分享页并保留 `code`。
- **调阅台与动效**：`⌘/Ctrl+K` 纸本浮层，本地档案即时检索、指令过滤、键盘导航与焦点归还；手机贴底抽屉；Toast 悬停暂停与倒计时进度线；主题切换 ViewTransition 圆形揭示与回到顶部滚动进度环。
- **搜索与文件**：名称 / 路径 / 正文统一检索、作用域跟随视图、内容摘要与分页；上传队列暂停 / 继续 / 取消、刷新恢复、断点续传与 Range 下载；ZIP 在线预览、照片灯箱、版本历史。
- **卷宗与个人主界面**：根目录卷首摘要、文件夹卷宗、视图卷宗与移动端卷宗签条；空态纸本开卷；个人档案卡与个人中心。
- **后台与安全**：成员、空间分配、回收站保留期与立即清理、只读空间完整性检查、分享总览与强制下线、邮件验证码与 Turnstile 配置、安全会话；WebDAV 仅账户版开放。

## 功能展示

| 账号页「档案馆入口」 | 官网宣传页 |
|:---:|:---:|
| ![账号页：双栏品牌栏与纸本登录卡](docs/assets/showcase-account.png) | ![官网宣传页：首屏与界面演示](docs/assets/showcase-landing.png) |
| 深色品牌栏、档案叠页插画、纸本登录卡与四模式滑动标签。 | 纸本档案美学、阅读进度条、指针视差与工作流标签。 |

| 剪贴板 2.0 | 调阅台 ⌘K |
|:---:|:---:|
| ![剪贴板：粘贴文本自动生成 txt 文件](docs/assets/showcase-clipboard.png) | ![调阅台：本地档案与指令即时检索](docs/assets/showcase-palette.png) |
| 系统文件/截图/文本粘贴上传，内部剪贴板持久化与跨标签同步。 | 调阅台本地档案检索、指令过滤、键盘导航与手机贴底抽屉。 |

| 手机账号页 | 手机官网与调阅台 |
|:---:|:---:|
| ![手机账号页：单列品牌标题与登录卡](docs/assets/showcase-account-mobile.png) | ![手机官网与调阅台](docs/assets/showcase-mobile-palette.png) |
| 390×844 单列布局、触控目标达标、无横向溢出。 | 手机端品牌官网与贴底调阅台，减弱动效自动降级。 |

### 公共投递版

无需账号即可上传、下载和整理公共空间；不开放后台、导出和 WebDAV。

![公共投递版：匿名上传、下载与公共空间](docs/assets/showcase-public.png)

## 双版本

| 能力 | 账户空间版 | 公共投递版 |
|---|---|---|
| 登录 | 必须登录 | 匿名，无需账号 |
| 空间 | 管理员 / 成员独立空间 | 单一公共空间 |
| 后台 / 导出 / WebDAV | 支持 | 不开放 |
| 官网宣传页 | `/landing.html`、`/landing`、`/site` | 同左 |
| 默认端口 | 8088 | 8089 |
| 默认数据目录 | `./data` | `./data-public` |

两个版本必须使用不同的 `dataDir`。

## 快速开始

### 方式一：下载 Release 一键部署（推荐）

从 GitHub Release 下载资产 `yunshu-drive-v1.1.0.zip`，解压后运行：

```bash
unzip yunshu-drive-v1.1.0.zip
cd 云枢网盘-双版本
bash 一键部署.sh
```

默认端口：

- 账户空间版：`http://127.0.0.1:8088/`（官网 `/landing.html`）
- 公共投递版：`http://127.0.0.1:8089/`（官网 `/landing.html`）

管理员账号 `admin`，令牌会自动生成并打印，同时写入 `运行信息.txt`（权限 0600）。首次登录后可在后台修改邮件/人机验证等配置。

端口被占用时：

```bash
bash 一键部署.sh --account-port 8098 --public-port 8099
```

root + systemd 环境可安装为开机自启：

```bash
sudo bash 一键部署.sh --systemd
```

日常管理：

```bash
bash 一键部署.sh status
bash 一键部署.sh restart
bash 一键部署.sh stop
bash 一键部署.sh token
```

### 方式二：从仓库根目录直接运行

```bash
# 账户空间版（默认 8088，配置文件 config.json，数据目录 ./data）
bash start-account.sh

# 公共投递版（默认 8089，配置文件 config.public.json，数据目录 ./data-public）
bash start-public.sh

# 同时启动两版
bash start-both.sh
```

也可以进入 `账户空间版/` 或 `公共投递版/` 分别 `bash start.sh`。

## 不同设备端

- **Windows**：Git Bash 一键部署；或 PowerShell 手动 `node server.js`。
- **macOS**：Homebrew 安装 Node 22，运行 `bash 一键部署.sh`。
- **Linux**：Node ≥ 18，一键部署；root + systemd 可开机自启。
- **NAS / Docker**：Node 22 镜像分别挂载账户版 / 公共版目录。
- **Android**：Termux 可实验性作为服务端；运行 `bash 一键部署-手机.sh`，需要 Node ≥ 18，手机休眠可能中断服务。
- **iPhone / iPad**：不能运行 Node 服务端，只能作为浏览器 / WebDAV 客户端。
- **手机 / 平板客户端**：浏览器访问，或添加到主屏幕；账户版可用 WebDAV 客户端。

> 手机不是“下载一个 App 就能部署”的平台。Android 需 Termux；iOS 只能访问已有服务端。完整步骤见 **[设备端配置教程](docs/设备端配置教程.md)**。

## 已验证

- E57 账号页：**7/7**（桌面双栏/键盘顺序、密码可见切换、错误提示与加载态复位、管理员登录、手机 390×844、暗色、reduced-motion、四标签与手机四标签、零 pageerror）
- E57 官网动效：**6/6**（滚动进度条/吸顶态、指针视差双向倾斜与归零、工作流错峰入场、能力卡光斑/图标、FAQ 淡入、手机、reduced-motion、零外部请求/4xx/错误）
- E56 剪贴板界面：**9/9**；E56 官网托管：**12/12**
- E55 调阅台/动效：**10/10**；E54 分享页 2.0：**10/10**；E53 访客链路：**9/9**；E52 卷宗与空态：**9/9**
- E49 后端：**12/12**；E49 UI：**8/8**；E48 动效：**15/15**；E47：**20/20**
- 内联脚本 25 段可编译；`node tools/e42-data-guard.js verify ./data` 返回 `issues: []`
- 一键部署已从 release 压缩包解压实测：启动、健康检查、`status`、`stop` 通过。

## 边界

- 对外发布请放在 HTTPS 反向代理之后；不要直接裸奔。
- 公共投递版是匿名的：拿到地址的人可以上传、重命名、删除公共空间文件，不要放敏感资料。
- 真实 Resend 发信、线上 Turnstile、ChmlFrp 隧道速度、物理磁盘租户隔离尚未在发布包中验证；E57 测试以本地 stub 验证人机验证脚本挂载。
- 应用层空间隔离不等于磁盘加密；管理员仍拥有服务器文件系统权限。
- 剪贴板仅在用户主动粘贴事件中读取系统剪贴板内容，不后台读取；纯文本粘贴生成 `.txt` 不做扩展名解析。

## 文档

- [双版本部署](README-双版本.md)
- [功能介绍](docs/功能介绍.md)
- [不同设备端配置教程](docs/设备端配置教程.md)
- [v1.1.0 发布说明](docs/RELEASE_v1.1.0.md)
- [E57 账号页与官网动效](docs/releases/E57账号页与官网动效.md)
- [E57 最终验收](docs/validation/E57_FINAL_VALIDATION.txt)
- [v1.0.3 发布说明](docs/RELEASE_v1.0.3.md)

## 关键词 / Search keywords

私有云盘、自托管网盘、开源网盘、个人网盘、家庭 NAS 文件服务器、Node.js 网盘、WebDAV 网盘、双版本网盘、零依赖、一键部署私有云、文件分享、剪贴板粘贴上传、全文搜索、流转账本、调阅台、官网宣传页。

self-hosted cloud drive, private cloud storage, personal cloud server, Node.js file server, WebDAV file server, open-source cloud storage, file sharing, file manager, NAS alternative, homelab file storage, zero-dependency, one-click deploy, clipboard upload, single-page web app.

## 开源协议

本项目使用 [Apache License 2.0](LICENSE)。版权声明见 [NOTICE](NOTICE)。
