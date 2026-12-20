#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E96 README/CHANGELOG 可信度与版本叙事静态检查。
运行：python3 tests/e96-readme-credibility-check.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
passed = 0


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print('  ✓', msg)


def test(name, fn):
    global passed
    print('▶', name)
    fn()
    passed += 1


def main():
    zh = read('README.md')
    en = read('README.en.md')
    ch = read('CHANGELOG.md')
    chen = read('CHANGELOG.en.md')

    def t_version_narrative():
        for kw, label in [
            ('v2.0.0 最终版', 'README.md 保留 E88 发布名 v2.0.0 最终版'),
            ('E88 发布打包名', 'README.md 标明 v2.0.0 最终版是 E88 发布打包名'),
            ('不代表功能冻结', 'README.md 说明不代表功能冻结'),
            ('E92–E95', 'README.md 标明后续维护到 E92–E95'),
            ('当前源码已包含 E92–E95 维护修复', 'README.md 明示当前源码已含 E92–E95 修复'),
        ]:
            ok(kw in zh, label)
        for kw, label in [
            ('v2.0.0 Final', 'README.en.md 保留 E88 release name v2.0.0 Final'),
            ('E88 release-package name', 'README.en.md 标明 v2.0.0 Final 是 E88 release-package name'),
            ('not a feature freeze', 'README.en.md 说明 not a feature freeze'),
            ('E92–E95', 'README.en.md 标明后续维护到 E92–E95'),
            ('current source includes E92–E95 fixes', 'README.en.md 明示当前源码已含 E92–E95 修复'),
        ]:
            ok(kw.lower() in en.lower(), label)

    def t_selftest_labels():
        ok('## 项目自测与验证边界' in zh, 'README.md 使用「项目自测与验证边界」标题')
        ok('## 已验证' not in zh, 'README.md 不再使用「## 已验证」标题')
        for kw in ['不是第三方复现', '独立安全审计', '生产压力测试', '完整真机兼容性认证', '不能推导出所有并发']:
            ok(kw in zh, 'README.md 自测免责声明含: ' + kw)
        ok('## Self-tests and verification boundaries' in en, 'README.en.md 使用 Self-tests and verification boundaries 标题')
        ok('## Verified' not in en, 'README.en.md 不再使用 ## Verified 标题')
        for kw in ['not third-party reproduction', 'independent security audit', 'production load testing', 'full real-device compatibility certification']:
            ok(kw.lower() in en.lower(), 'README.en.md 自测免责声明含: ' + kw)
        ok('E95' in zh and '5/5' in zh and 'E94' in zh and '8/8' in zh, 'README.md 自测节同步 E94/E95 维护结果')
        ok('E95' in en and '5/5' in en and 'E94' in en and '8/8' in en, 'README.en.md 自测节同步 E94/E95 维护结果')

    def t_capability_boundaries():
        for kw in ['未经第三方安全审计、渗透测试、长稳压测', '协同编辑是轻量在线协作提醒', 'CRDT/OT', 'Passkey / TOTP / Resend / Turnstile', '本地测试使用 stub']:
            ok(kw in zh, 'README.md 能力边界含: ' + kw)
        for kw in ['third-party security audit, penetration test', 'collaboration editing is lightweight', 'CRDT/OT', 'Passkey / TOTP / Resend / Turnstile', 'local tests use stubs']:
            ok(kw.lower() in en.lower(), 'README.en.md 能力边界含: ' + kw)
        # 未引入虚假第三方结论
        for raw, lang in [(zh, 'README.md'), (en, 'README.en.md'), (ch, 'CHANGELOG.md'), (chen, 'CHANGELOG.en.md')]:
            for bad in ['通过第三方安全审计', 'third-party security audit passed', '经第三方复现通过']:
                ok(bad not in raw, f'{lang} 不含虚假第三方结论: {bad}')

    def t_keywords_and_links():
        for kw in ['常见搜索与适用场景', '中文关键词（按场景分类）', 'English keywords (by category)', '仅用于检索和说明已实现的功能范围', '不代表与任何竞品等价']:
            ok(kw in zh, 'README.md 保留关键词段/声明: ' + kw)
        for kw in ['Common searches and use cases', 'English keywords (by category)', 'Chinese search keywords (中文)', 'only for discoverability', 'not a claim of equivalence']:
            ok(kw.lower() in en.lower(), 'README.en.md 保留关键词段/声明: ' + kw)
        for kw in ['Nextcloud 轻量替代', 'Seafile 替代', 'Cloudreve 替代', 'WebDAV 文件服务器', '大文件传输', '访客上传', '文件审批', '审计中心', '回收站', '版本历史', '离线 PWA', '中英文切换']:
            ok(kw in zh, 'README.md 保留检索词: ' + kw)
        for kw in ['Nextcloud alternative', 'Seafile alternative', 'Cloudreve alternative', 'WebDAV server', 'large file transfer', 'guest upload', 'file approvals', 'audit center', 'trash center', 'version history', 'offline PWA', 'Chinese interface']:
            ok(kw.lower() in en.lower(), 'README.en.md 保留检索词: ' + kw)
        # README 中英文本地链接/图片均真实存在
        for raw, name in [(zh, 'README.md'), (en, 'README.en.md')]:
            for tgt in re.findall(r'\]\(([^)]+)\)', raw):
                if tgt.startswith('http') or tgt.startswith('#'):
                    continue
                ok((ROOT / tgt.split('#')[0]).exists(), f'{name} 本地链接可达: {tgt}')
        ok('GitHub Release v2.0.0' in zh and 'GitHub Release v2.0.0' in en, '中英文 README 保留 GitHub Release v2.0.0 说明')
        ok('docs/云枢网盘-v2.0.0-最终版发布说明.pdf' in zh and 'docs/云枢网盘-v2.0.0-最终版发布说明.pdf' in en, '中英文 README 保留 E88 最终版 PDF 链接')

    def t_changelog():
        for kw in ['E20–E95', 'E89–E95', '并不意味着功能冻结', 'E95：', 'E94：', 'E92–E93：', '项目自测', '非第三方审计', '## E88 · v2.0.0 最终版发布']:
            ok(kw in ch, 'CHANGELOG.md 含: ' + kw)
        for kw in ['E20–E95', 'E89–E95', 'does **not** mean a feature freeze', 'E95:', 'E94:', 'E92–E93:', 'author-run self-tests', '## E88 · v2.0.0 Final release']:
            ok(kw in chen, 'CHANGELOG.en.md 含: ' + kw)
        ok(ch.index('## E89–E95') < ch.index('## E88 ·'), 'CHANGELOG.md 维护记录置于 E88 之前（顶部最新）')
        ok(chen.index('## E89–E95') < chen.index('## E88 ·'), 'CHANGELOG.en.md 维护记录置于 E88 之前（顶部最新）')
        ok('E88' in ch and '2.0.0' in ch and 'E88' in chen and '2.0.0' in chen, 'CHANGELOG 中英文保留 E88/v2.0.0 历史记录')

    test('README 中英文版本叙事：E88 发布名 + E92–E95 维护 + 非功能冻结', t_version_narrative)
    test('README 中英文自测标题与免责声明', t_selftest_labels)
    test('README 中英文能力成熟度边界且无虚假第三方结论', t_capability_boundaries)
    test('搜索关键词保留且补充非等价声明，本地链接全部可达', t_keywords_and_links)
    test('CHANGELOG 中英文顶部补 E89–E95 维护记录且保留 E88 历史', t_changelog)
    print(f'\nE96 结果：{passed}/5 通过')
    return 0 if passed == 5 else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except AssertionError as e:
        print('E96 失败:', e)
        sys.exit(1)