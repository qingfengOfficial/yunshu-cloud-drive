## 改动说明

- 改了什么：
- 为什么改：
- 关联 Issue（如有）：

## 验证方式与结果

请粘贴真实执行过的命令与结果摘要（不要只写"已测试"）：

```bash
node --check server.js
node tools/editions.js --check
node tests/ci-smoke.js
python3 tests/e98-security-check.py
```

其他相关回归（如 Passkey/远程下载/界面/发布包）：

- 

## 边界与风险

- 没做什么 / 未覆盖的场景：
- 是否涉及数据迁移、配置变更或兼容性影响：
- 是否已同步 `账户空间版/` 与 `公共投递版/` 核心副本（运行了 `node tools/editions.js --sync`）：

## 自查清单

- [ ] 只编辑根目录规范源，并用 `node tools/editions.js --sync` 同步了版本副本
- [ ] 未提交真实令牌、`config.json`、`data/`、日志、备份或他人数据
- [ ] 新增/修改行为已补充或更新对应自测/文档
- [ ] 没有把项目自测描述为第三方审计或生产认证
- [ ] 未改动 `.github/workflows/release-v1.yml` 或历史 Release 资产（除非本 PR 专门处理发布流程）