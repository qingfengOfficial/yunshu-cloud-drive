# 贡献指南 / Contributing

感谢愿意改进云枢网盘。这个项目刻意保持**零 npm 运行时依赖**与单文件部署体验，提交前请先读本指南。

## 开发环境

- Node.js ≥ 18（CI 使用 Node 22），Python 3（仅用于部分 `tests/*.py` 自测）；
- 不需要 `npm install`；`server.js`、`index.html`、`landing.html`、`sw.js` 均可直接运行/托管；
- 不要提交生产 `config.json`、`data/`、`data-public/`、日志、备份、令牌或任何真实用户数据。

## 快速自检（提交 PR 前至少运行）

```bash
node --check server.js
node tools/editions.js --check
node tests/ci-smoke.js
python3 tests/e98-security-check.py
```

如果修改了 `index.html`、`landing.html`、`server.js` 等核心文件，请同时运行你改动相关的既有 `tests/` 脚本（例如 Passkey/远程下载改动可跑 `tests/e79-passkey-check.py`、`tests/e79-remote2-check.py`，如本机具备 Playwright/Chromium 环境）。

## 核心源码副本规则（重要）

GitHub 仓库同时包含：

- 根目录 `server.js`、`index.html`、`landing.html`、`sw.js` —— **唯一规范源（canonical）**；
- `账户空间版/` 与 `公共投递版/` 下的同名文件 —— 必须与根目录**逐字节一致**。

请只编辑根目录文件，然后同步副本：

```bash
node tools/editions.js --sync   # 将根目录核心文件复制到两个版本目录
node tools/editions.js --check  # 校验三份副本哈希一致（CI 会跑）
```

不要只改某一个版本目录，也不要在 PR 中引入三份内容不一致的副本。

## 安全相关改动

- 新增/修复安全问题时，请在 `tests/` 中补充**自包含、无外部依赖**的回归测试，优先复用 `tests/ci-smoke.js` / `tests/e98-security-check.py` 的启动与 HTTP 调用方式。
- 不要在测试或日志中写入真实密钥、令牌、Cookie 或本机绝对路径。
- 安全漏洞请走私密渠道，见 [`SECURITY.md`](SECURITY.md)，不要先开公开 Issue。
- 修复说明请如实写明覆盖范围，不要把项目自测描述为第三方审计或生产认证。

## 分支与提交

- 从 `main` 拉分支，保持一个 PR 聚焦一类改动，避免顺手格式化无关文件。
- 提交信息沿用阶段编号风格，例如 `E99: 修复 xxx`、`docs: 补充 xxx`；说明改了什么、怎么验证、没做什么/边界。
- PR 模板会要求填写验证命令与结果，请附上真实输出摘要。

## 文档与发布包

- 行为或配置变化同步更新 `README.md` / `README.en.md` 与 `CHANGELOG.md` / `CHANGELOG.en.md`；
- 发布源码包由维护者在本地通过 `build_release.py` 构建并核对逐文件 SHA-256，不要在 PR 中手改 `docs/releases/` 下的 zip 资产；
- 默认不要改动旧的 `.github/workflows/release-v1.yml`（历史 v1.0.1 发布流程）；日常 CI 在 `.github/workflows/ci.yml`。

## 报告问题

使用 `.github/ISSUE_TEMPLATE/` 中的 Bug / 功能建议表单，写清版本、部署方式（是否反代/HTTPS）、复现步骤、期望与实际结果；请先搜索是否已有相同 Issue。涉及安全漏洞请改走私密 Advisory。

---

## English summary

- Zero runtime npm dependencies; Node.js ≥ 18, no `npm install` required.
- Edit only canonical root files (`server.js`, `index.html`, `landing.html`, `sw.js`), then run `node tools/editions.js --sync` and `node tools/editions.js --check`.
- Before opening a PR run: `node --check server.js`, `node tools/editions.js --check`, `node tests/ci-smoke.js`, `python3 tests/e98-security-check.py`.
- Never commit real tokens, `config.json`, `data/`, logs, or user data. Report vulnerabilities privately via GitHub Security Advisories (see `SECURITY.md`).
- Self-tests are author-run checks, not third-party audits or production certification; describe coverage honestly.