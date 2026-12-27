#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP 支持指南与 Agent 操作配置指南的静态文档检查。
运行：python3 tests/e149-mcp-agent-docs-check.py
只读取仓库内文件，CI checkout 环境可独立运行。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
passed = 0
results = []


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)


def read(rel):
    return (ROOT / rel).read_text(encoding='utf-8')


def check(name, fn):
    global passed
    try:
        fn()
        results.append((name, True, ''))
        passed += 1
        print('  ✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e)))
        print('  ✗ ' + name + ' — ' + str(e))


def local_links(text):
    out = []
    for tgt in re.findall(r'\]\(([^)]+)\)', text):
        tgt = tgt.strip()
        if not tgt or tgt.startswith('#') or re.match(r'^[a-z]+://', tgt) or tgt.startswith('mailto:'):
            continue
        out.append(tgt.split('#')[0])
    return out


def check_links(rel):
    p = ROOT / rel
    text = p.read_text(encoding='utf-8')
    for tgt in local_links(text):
        ok(tgt, rel + ' 含空链接')
        target = (p.parent / tgt).resolve()
        ok(target.exists(), f'{rel} 本地链接不可达: {tgt}')


def json_blocks(text):
    blocks = re.findall(r'```json\s*\n(.*?)```', text, re.S)
    for i, b in enumerate(blocks):
        try:
            json.loads(b)
        except Exception as e:
            raise AssertionError(f'JSON 代码块 #{i + 1} 非法: {e}')
    return len(blocks)


def main():
    docs = ['docs/MCP支持.md', 'docs/en/MCP.md', 'docs/Agent操作配置指南.md', 'docs/en/Agent-Setup.md']

    def t_files_and_clean():
        for rel in docs:
            p = ROOT / rel
            ok(p.exists(), '缺少文档: ' + rel)
            text = p.read_text(encoding='utf-8')
            ok(len(text) > 4500, f'{rel} 内容过短: {len(text)}')
            codes = set(re.findall(r'\bE\d{2,3}\b', text))
            ok(not codes, f'{rel} 不应堆叠内部阶段编号: {sorted(codes)}')
            for stale in ['window.__E130', 'v2.1.0', '已重新打包并推送', '已重新打包并推送 GitHub']:
                ok(stale not in text, f'{rel} 仍含过时发版说明: {stale}')
            for kw in ['yunshu-drive', '33', 'Authorization', 'Bearer']:
                ok(kw in text, f'{rel} 缺少关键说明: {kw}')
            ok('yml' not in text and '## ' in text, rel + ' 缺少章节标题')

    def t_mcp_doc():
        zh = read('docs/MCP支持.md')
        en = read('docs/en/MCP.md')
        for kw in ['两种方向', '使用前检查', '流式 HTTP 接入', 'stdio 桥接', '工具清单（33 个）', '资源、提示词与参数补全', '接口（REST API）',
                   '权限与安全边界', '限制与说明', '云枢作为 MCP 客户端', '常见问题', '自测']:
            ok(kw in zh, 'MCP支持.md 缺少章节/关键词: ' + kw)
        ok('HTTP Streamable MCP' not in zh, '中文 MCP 指南不出现英文标题/整句')
        for kw in ['Two directions', 'Before you start', 'HTTP Streamable MCP', 'stdio bridge', 'Tools (33)',
                   'Resources, prompts, and completions', 'Permissions and security boundaries', 'Limits and notes',
                   'Yunshu as an MCP client', 'FAQ', 'Self-tests']:
            ok(kw in en, 'en/MCP.md 缺少章节/关键词: ' + kw)
        for kw in ['allowedTools', 'allowedResources', 'allowedPrompts', 'toolPresets', 'recentCalls',
                   'MCP_TOOL_NOT_ALLOWED', 'MCP_RESOURCE_NOT_ALLOWED', 'MCP_PROMPT_NOT_ALLOWED', 'MCP_SERVER_DISABLED',
                   'Mcp-Session-Id', '24 MiB', '16 MiB', '2025-06-18', '公共投递版']:
            ok(kw in zh, 'MCP支持.md 缺少协议/边界说明: ' + kw)
        for kw in ['allowedTools', 'allowedResources', 'allowedPrompts', 'toolPresets', 'recentCalls',
                   'MCP_TOOL_NOT_ALLOWED', 'Mcp-Session-Id', '24 MiB', '16 MiB', '2025-06-18', 'Public Delivery']:
            ok(kw in en, 'en/MCP.md 缺少协议/边界说明: ' + kw)
        ok(zh.count('```') % 2 == 0 and en.count('```') % 2 == 0, 'MCP 文档代码块未闭合')
        json_blocks(zh)
        json_blocks(en)
        ok('mcpServers' in zh and 'mcpServers' in en, 'MCP 文档缺少 mcpServers 配置示例')
        ok('Agent操作配置指南.md' in zh and 'Agent-Setup.md' in en, 'MCP 文档未链接 Agent 指南')
        check_links('docs/MCP支持.md')
        check_links('docs/en/MCP.md')

    def t_agent_doc():
        zh = read('docs/Agent操作配置指南.md')
        en = read('docs/en/Agent-Setup.md')
        for kw in ['接入方式怎么选', '配置前准备', '应用专用密码', '复制即用的接入模板', '常见客户端配置位置',
                   '系统提示词模板', '常用工具调用格式', '典型操作流程', '权限与最小授权', '排障清单', '验证清单']:
            ok(kw in zh, 'Agent操作配置指南.md 缺少章节/关键词: ' + kw)
        for kw in ['Choose an integration path', 'Before you configure', 'App-specific password', 'Copy-ready templates',
                   'Common client config locations', 'System prompt template for agents', 'Common tool call formats',
                   'Typical workflows', 'Permissions and least privilege', 'Troubleshooting', 'Verification checklist']:
            ok(kw in en, 'en/Agent-Setup.md 缺少章节/关键词: ' + kw)
        for kw in ['YUNSHU_URL', 'YUNSHU_TOKEN', 'YUNSHU_CONFIG', 'claude_desktop_config.json', 'Cursor', 'Cherry Studio',
                   'Cline', 'Claude Code', 'Codex CLI', 'yunshu_list_files', 'yunshu_write_file', 'yunshu_create_share',
                   'yunshu_delete_items', 'confirm:true', 'truncated', '401', '403', 'injectToken']:
            ok(kw in zh, 'Agent操作配置指南.md 缺少操作说明: ' + kw)
        for kw in ['YUNSHU_URL', 'YUNSHU_TOKEN', 'claude_desktop_config.json', 'Cursor', 'Cherry Studio', 'Cline',
                   'Claude Code', 'Codex CLI', 'yunshu_list_files', 'yunshu_write_file', 'yunshu_create_share',
                   'yunshu_delete_items', 'confirm:true', 'truncated', '401', '403', 'injectToken']:
            ok(kw in en, 'en/Agent-Setup.md 缺少操作说明: ' + kw)
        ok(zh.count('```') % 2 == 0 and en.count('```') % 2 == 0, 'Agent 文档代码块未闭合')
        ok(json_blocks(zh) >= 2 and json_blocks(en) >= 2, 'Agent 文档缺少可解析的 JSON 模板')
        check_links('docs/Agent操作配置指南.md')
        check_links('docs/en/Agent-Setup.md')
        cjk = re.compile(r'[\u4e00-\u9fff]')
        ratio = len(cjk.findall(en)) / max(1, len(en))
        ok(ratio < 0.02, f'en/Agent-Setup.md 英文纯度异常: {ratio:.3f}')
        for hcount_zh, hcount_en in [(len(re.findall(r'^#{1,4} ', zh, re.M)), len(re.findall(r'^#{1,4} ', en, re.M)))]:
            ok(hcount_en >= hcount_zh - 3, f'英文 Agent 指南标题结构丢失: {hcount_en} vs {hcount_zh}')

    def t_indexes():
        rzh = read('README.md')
        ren = read('README.en.md')
        idx = read('docs/README.md')
        ok('docs/Agent操作配置指南.md' in rzh, 'README.md 未链接 Agent 指南')
        ok('docs/en/Agent-Setup.md' in ren, 'README.en.md 未链接 Agent 指南')
        ok('Agent操作配置指南.md' in idx and 'en/Agent-Setup.md' in idx, 'docs/README.md 未收录 Agent 指南')
        ok((ROOT / 'docs' / 'Agent操作配置指南.md').exists(), 'Agent 中文指南不存在')
        ok((ROOT / 'docs' / 'en' / 'Agent-Setup.md').exists(), 'Agent 英文指南不存在')
        check_links('README.md')
        check_links('README.en.md')
        check_links('docs/README.md')

    def t_tool_coverage():
        zh = read('docs/MCP支持.md')
        src = (ROOT / 'mcp.js').read_text(encoding='utf-8')
        names = set(re.findall(r"name: '(yunshu_[a-z_]+)'", src))
        ok(len(names) == 33, f'mcp.js 工具数应为 33，实际 {len(names)}')
        missing = sorted(n for n in names if n not in zh)
        ok(not missing, 'MCP 支持指南漏写工具: ' + ', '.join(missing))
        en = read('docs/en/MCP.md')
        missing_en = sorted(n for n in names if n not in en)
        ok(not missing_en, 'en/MCP.md 漏写工具: ' + ', '.join(missing_en))

    check('文件与去历史编号检查', t_files_and_clean)
    check('MCP 支持指南（中英）章节、协议边界、JSON 与链接', t_mcp_doc)
    check('Agent 操作配置指南（中英）章节、模板、提示词与链接', t_agent_doc)
    check('README / docs 索引收录新指南', t_indexes)
    check('33 个工具全部在 MCP 指南中列出', t_tool_coverage)

    print(f'\nMCP/Agent 文档检查结果：{passed}/{len(results)} 通过')
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())