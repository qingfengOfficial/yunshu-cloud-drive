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
        for kw in ['v2.2.0 主题工坊版', 'E145', '四套独立设计语言', '纸本档案', '液态玻璃', '印刷粗野']:
            ok(kw in zh, 'README.md 当前版本叙事含: ' + kw)
        for kw in ['v2.2.0 Theme Studio Edition', 'E145', 'four independent design languages', 'Paper Ledger', 'Liquid Glass', 'Print Brutal']:
            ok(kw.lower() in en.lower(), 'README.en.md current-version narrative contains: ' + kw)
        # 仓库只保留当前版本摘要，不再堆放 E 阶段更新日志
        for raw, name in [(zh, 'README.md'), (en, 'README.en.md'), (ch, 'CHANGELOG.md'), (chen, 'CHANGELOG.en.md')]:
            ecodes = set(re.findall(r'\bE\d{2,3}\b', raw))
            ok(ecodes <= {'E88', 'E145'}, f'{name} 只保留当前版本基线编号，不堆叠历史 E 记录: {sorted(ecodes)}')
        for raw, name in [(zh, 'README.md'), (en, 'README.en.md')]:
            ok(len(raw.splitlines()) < 260, f'{name} 保持精简: {len(raw.splitlines())} 行')

    def t_selftest_labels():
        ok('## 项目自测与验证边界' in zh, 'README.md 使用「项目自测与验证边界」标题')
        ok('## 已验证' not in zh, 'README.md 不再使用「## 已验证」标题')
        for kw in ['不是第三方复现', '独立安全审计', '生产压力测试', '完整真机兼容性认证', '不能推导出所有并发']:
            ok(kw in zh, 'README.md 自测免责声明含: ' + kw)
        ok('## Self-tests and verification boundaries' in en, 'README.en.md 使用 Self-tests and verification boundaries 标题')
        ok('## Verified' not in en, 'README.en.md 不再使用 ## Verified 标题')
        for kw in ['not third-party reproduction', 'independent security audit', 'production load testing', 'full real-device compatibility certification']:
            ok(kw.lower() in en.lower(), 'README.en.md 自测免责声明含: ' + kw)
        ok('20/20' in zh and '11/11' in zh and '4/4' in zh, 'README.md 自测节保留当前版本核心套件摘要')
        ok('20/20' in en and '11/11' in en and '4/4' in en, 'README.en.md 自测节保留当前版本核心套件摘要')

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
        for kw in ['常见搜索与适用场景', '关键词（按场景分类）', '仅用于检索和说明已实现的功能范围', '不代表与任何竞品等价']:
            ok(kw in zh, 'README.md 保留关键词段/声明: ' + kw)
        ok('English keywords (by category)' not in zh, '中文 README 不再包含英文关键词段')
        ok('中文关键词（按场景分类）' not in zh, '中文 README 不再使用中英混排关键词标题')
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
        ok('docs/云枢网盘-v2.0.0-最终版发布说明.pdf' in zh and 'docs/云枢网盘-v2.0.0-最终版发布说明.pdf' in en, '中英文 README 保留历史最终版 PDF 链接')

    def t_changelog():
        for kw in ['v2.2.0 主题工坊版', 'E145', '四套独立设计语言', '项目自测', '非第三方审计', '兼容与边界']:
            ok(kw in ch, 'CHANGELOG.md 含: ' + kw)
        for kw in ['v2.2.0 Theme Studio Edition', 'E145', 'four independent design languages', 'author-run self-tests', 'Compatibility and boundaries']:
            ok(kw.lower() in chen.lower(), 'CHANGELOG.en.md contains: ' + kw)
        ok(len(ch.splitlines()) < 80 and len(chen.splitlines()) < 80, 'CHANGELOG 中英文保持当前版本摘要（不堆历史 E 记录）')
        ok('E146' not in ch and 'E148' not in ch and 'E146' not in chen and 'E148' not in chen, 'CHANGELOG 不再列 E146–E148 逐阶段更新')

    test('README 中英文当前版本叙事：v2.2.0 主题工坊 + 精简仓库文档', t_version_narrative)
    test('README 中英文自测标题与免责声明', t_selftest_labels)
    test('README 中英文能力成熟度边界且无虚假第三方结论', t_capability_boundaries)
    test('搜索关键词保留且补充非等价声明，本地链接全部可达', t_keywords_and_links)
    test('CHANGELOG 中英文仅保留当前版本摘要', t_changelog)
    print(f'\nE96 结果：{passed}/5 通过')
    return 0 if passed == 5 else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except AssertionError as e:
        print('E96 失败:', e)
        sys.exit(1)