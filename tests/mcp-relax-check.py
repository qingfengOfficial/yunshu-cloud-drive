#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安全放宽验收：MCP 鉴权头/Content-Type/SSE 协商、未认证独立限流、应用密码覆盖分享/AI/存储概览。"""
import importlib.util, json, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
eq, ok, japi = e80.eq, e80.ok, e80.japi

results = []
def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
        import traceback; traceback.print_exc(limit=8)

def raw_post(base, msg, headers=None, query=''):
    data = json.dumps(msg).encode('utf-8')
    req = urllib.request.Request(base + '/mcp' + query, data=data, headers=headers or {}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read(), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read(), {k.lower(): v for k, v in e.headers.items()}

def rpc_json(base, msg, headers=None, query=''):
    st, raw, h = raw_post(base, msg, headers, query)
    try: body = json.loads(raw.decode('utf-8') or 'null')
    except Exception: body = raw.decode('utf-8', 'replace')
    return st, body, h

def ping(base, headers=None, query=''):
    return rpc_json(base, {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, headers, query)

def tool_url(base, token, name, args, rid=1):
    st, j, _ = rpc_json(base, {'jsonrpc': '2.0', 'id': rid, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}},
                        {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}, '?token=' + urllib.parse.quote(token))
    eq(st, 200, f'tool {name} HTTP {st}: {j}')
    res = j['result']
    if res.get('structuredContent') is not None: return res
    return res

def create_token(srv, name, scopes):
    st, j, _ = japi(srv, 'POST', '/tokens', {'name': name, 'scopes': scopes, 'expiresDays': 7}, tok=srv.token)
    eq(st, 201, f'create token {name}: {st} {j}')
    return j['token']

srv = e80.Server(prefix='mcprelax', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
try:
    def t_header_variants():
        variants = [
            ('小写 bearer + 双空格', {'Authorization': 'bearer  ' + srv.token + '  '}),
            ('大写 BEARER', {'Authorization': 'BEARER ' + srv.token}),
            ('裸令牌 Authorization', {'Authorization': srv.token}),
            ('X-API-Key', {'X-API-Key': srv.token}),
            ('X-Yunshu-Token', {'X-Yunshu-Token': srv.token}),
        ]
        for label, h in variants:
            st, j, _ = ping(srv.base, h)
            eq(st, 200, f'{label} ping {st} {j}')
            eq((j or {}).get('result'), {}, f'{label} result')
        # X-API-Key 还必须让 MCP loopback 工具调用带上身份
        st, j, _ = rpc_json(srv.base, {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call',
            'params': {'name': 'yunshu_storage_overview', 'arguments': {}}}, {'X-API-Key': srv.token, 'Content-Type': 'application/json'})
        eq(st, 200, f'X-API-Key tool {st} {j}')
        ok(not j['result'].get('isError'), f'X-API-Key tool error {j}')
    test('鉴权头兼容：Bearer 大小写/多空格、裸令牌、X-API-Key、X-Yunshu-Token', t_header_variants)

    def t_content_type_lenient():
        st, j, _ = ping(srv.base, {}, '?token=' + urllib.parse.quote(srv.token))
        eq(st, 200, f'缺 Content-Type {st} {j}'); eq((j or {}).get('result'), {}, 'no content-type result')
        st, j, _ = rpc_json(srv.base, {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'},
                            {'Content-Type': 'text/plain', 'Authorization': 'Bearer ' + srv.token})
        eq(st, 200, f'text/plain {st} {j}'); eq((j or {}).get('result'), {}, 'text/plain result')
    test('POST /mcp 不强制 Content-Type（缺失或 text/plain 均可）', t_content_type_lenient)

    def t_sse_negotiation():
        init = {'jsonrpc': '2.0', 'id': 5, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'sse-test', 'version': '1'}}}
        st, raw, h = raw_post(srv.base, init, {'Authorization': 'Bearer ' + srv.token, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
        eq(st, 200, f'SSE-only {st}')
        ok(h.get('content-type', '').startswith('text/event-stream'), f'SSE content-type {h.get("content-type")}')
        ok('mcp-session-id' in h, 'SSE initialize 带 Mcp-Session-Id')
        txt = raw.decode('utf-8')
        ok(txt.startswith('event: message\ndata: ') and txt.endswith('\n\n'), f'SSE 格式: {txt[:80]!r}')
        j = json.loads(txt.split('data: ', 1)[1].strip())
        eq(j['result']['serverInfo']['name'], 'yunshu-drive', 'SSE initialize 结果')
        # 同时声明 application/json 时仍返回 JSON，保持普通客户端零变化
        st, raw, h = raw_post(srv.base, {'jsonrpc': '2.0', 'id': 6, 'method': 'ping'},
                              {'Authorization': 'Bearer ' + srv.token, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'})
        eq(st, 200); ok(h.get('content-type', '').startswith('application/json'), f'混合 Accept 返回 JSON: {h.get("content-type")}')
        eq(json.loads(raw)['result'], {}, 'JSON result')
    test('仅 Accept: text/event-stream 时返回 SSE；混合 Accept 保持 JSON', t_sse_negotiation)

    def t_unauth_mcp_rate_limit():
        # 旧阈值 120 次/分钟；连续 140 次未认证请求不应再触发 429
        for i in range(140):
            st, j, _ = ping(srv.base, {'Authorization': 'Bearer definitely-wrong-' + str(i)})
            if st != 401:
                raise AssertionError(f'第 {i+1} 次未认证返回 {st} {j}')
        st, j, _ = rpc_json(srv.base, {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, {'Authorization': 'Bearer wrong'})
        eq(st, 401, '仍为 401')
        ok('X-API-Key' in str(j.get('hint', '')) and '?token=' in str(j.get('hint', '')), f'401 提示头/查询参数: {j}')
    test('未认证 /mcp 独立限流 600/分钟（140 次不再 429），401 提示兼容方式', t_unauth_mcp_rate_limit)

    def t_app_token_scopes_rest():
        rtok = create_token(srv, 'relax-read', ['read'])
        for path in ('/shares', '/storage/overview'):
            st, j, _ = japi(srv, 'GET', path, tok=rtok); eq(st, 200, f'read GET {path}: {st} {j}')
        st, j, _ = japi(srv, 'POST', '/ai/search', {'query': 'hello', 'limit': 3}, tok=rtok)
        eq(st, 200, f'read POST /ai/search {st} {j}')
        st, j, _ = japi(srv, 'POST', '/ai/ask', {'question': 'hello'}, tok=rtok)
        eq(st, 200, f'read POST /ai/ask {st} {j}')
        # 只读令牌仍不能写分享
        st, j, _ = japi(srv, 'POST', '/shares', {'ids': ['x']}, tok=rtok)
        eq(st, 403, f'read POST /shares {st} {j}'); eq(j.get('code'), 'TOKEN_SCOPE_READ_ONLY', 'read share code')
        # 管理与外部 MCP 仍不可访问
        for path in ('/admin/stats', '/tokens', '/export', '/activity', '/mcp-servers'):
            st, j, _ = japi(srv, 'GET', path, tok=rtok); eq(st, 403, f'app blocked {path}'); eq(j.get('code'), 'TOKEN_SCOPE_FORBIDDEN', f'app code {path}')
    test('REST：只读应用密码可分享列表/存储概览/AI 检索问答，写入与后台/外部 MCP 仍被拦', t_app_token_scopes_rest)

    def t_app_token_mcp_tools():
        rtok = create_token(srv, 'mcp-relax-read', ['read'])
        wtok = create_token(srv, 'mcp-relax-write', ['read', 'write'])
        r = tool_url(srv.base, rtok, 'yunshu_storage_overview', {})
        ok(not r.get('isError'), f'read storage_overview {r}')
        r = tool_url(srv.base, rtok, 'yunshu_list_shares', {})
        ok(not r.get('isError'), f'read list_shares {r}')
        r = tool_url(srv.base, rtok, 'yunshu_write_file', {'path': '/relax-nope.md', 'content': 'x'})
        ok(r.get('isError'), f'read token write_file 应报错: {r}')
        # 读写应用密码：写文件 -> 创建分享 -> 列表可见 -> AI 搜索
        r = tool_url(srv.base, wtok, 'yunshu_write_file', {'path': '/安全放宽/说明.md', 'content': '# 放宽\nAI 检索关键词 relax-keyword', 'create_parents': True})
        ok(not r.get('isError'), f'write token write_file {r}')
        r = tool_url(srv.base, wtok, 'yunshu_create_share', {'paths': ['/安全放宽/说明.md'], 'perm': 'download', 'expiry_days': 1})
        ok(not r.get('isError'), f'write token create_share {r}')
        sh = r.get('structuredContent') or json.loads(r['content'][0]['text'])
        ok(sh.get('slug') or (sh.get('share') or {}).get('slug'), f'create_share 返回 slug: {sh}')
        r = tool_url(srv.base, wtok, 'yunshu_list_shares', {})
        ok(not r.get('isError'), f'write token list_shares {r}')
        r = tool_url(srv.base, wtok, 'yunshu_ai_search', {'query': 'relax-keyword', 'limit': 3})
        ok(not r.get('isError'), f'write token ai_search {r}')
        # 外部 MCP 工具仍要求管理员令牌：应用密码经 MCP 调用应报错而非执行
        r = tool_url(srv.base, wtok, 'yunshu_list_external_tools', {})
        ok(r.get('isError'), f'write token external tools 应 403: {r}')
    test('MCP：应用密码可调用存储概览/列表分享/写文件/建分享/AI 搜索，外部 MCP 仍拒绝', t_app_token_mcp_tools)

    def t_doc_ui_refs():
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        ok('X-API-Key' in html and '仅可访问文件 API' not in html, '前端 authNote 已更新且无旧“仅可访问文件 API”文案')
        ok('X-Yunshu-Token' in html, '前端 authNote 列出 X-Yunshu-Token')
        for pth in ('docs/MCP支持.md', 'docs/Agent操作配置指南.md'):
            ok((ROOT / pth).exists(), f'文档存在 {pth}')
    test('前端与文档入口存在性检查', t_doc_ui_refs)
finally:
    srv.stop()

passed = sum(1 for _, ok_, _ in results if ok_); failed = len(results) - passed
print(f'MCP 放宽验收：{passed}/{len(results)} 通过，{failed} 失败')
sys.exit(1 if failed else 0)
