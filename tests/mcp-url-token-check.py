#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP URL 直连带令牌验收：POST /mcp?token= 无需请求头，loopback 工具调用可用，错误提示清晰。"""
import importlib.util, json, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)

results = []
def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
        import traceback; traceback.print_exc(limit=8)

def url_rpc(base, token_param, method, params=None, rid=1, key='token'):
    url = base + '/mcp' + ('?' + key + '=' + urllib.parse.quote(token_param) if token_param is not None else '')
    msg = {'jsonrpc': '2.0', 'id': rid, 'method': method}
    if params is not None: msg['params'] = params
    req = urllib.request.Request(url, data=json.dumps(msg).encode('utf-8'), headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(); return r.status, json.loads(raw.decode('utf-8') or 'null')
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: body = json.loads(raw.decode('utf-8'))
        except Exception: body = raw.decode('utf-8', 'replace')
        return e.code, body

def tool_from_url(base, token, name, args, rid=1):
    st, j = url_rpc(base, token, 'tools/call', {'name': name, 'arguments': args}, rid)
    e80.eq(st, 200, f'URL tools/call {name} HTTP {st}: {j}')
    res = j['result']
    e80.ok(not res.get('isError'), f'tool error: {res}')
    if res.get('structuredContent') is not None: return res['structuredContent']
    return json.loads(res['content'][0]['text'])

srv = e80.Server(prefix='mcpurl', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
try:
    def t_url_token_basic():
        st, j = url_rpc(srv.base, srv.token, 'tools/list', {}, 1)
        e80.eq(st, 200, f'POST /mcp?token= tools/list {st} {j}')
        names = [t['name'] for t in j['result']['tools']]
        e80.ok('yunshu_tree' in names and len(names) == 34, f'tools {len(names)}')
        st, j = url_rpc(srv.base, srv.token, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'url-token-test', 'version': '1'}}, 2)
        e80.eq(st, 200); e80.ok('Mcp-Session-Id' in {k.lower().title(): v for k, v in []} or 'result' in j, 'init')
    test('POST /mcp?token= 无 Authorization 头可列出 34 个工具', t_url_token_basic)

    def t_url_token_tool_roundtrip():
        w = tool_from_url(srv.base, srv.token, 'yunshu_write_file', {'path': '/URL直连/测试.md', 'content': '# URL token works\n正文', 'create_parents': True}, 10)
        e80.eq(w['item']['path'], '/URL直连/测试.md'); e80.eq(w['uploadedBytes'], len('# URL token works\n正文'.encode()))
        l = tool_from_url(srv.base, srv.token, 'yunshu_list_files', {'path': '/URL直连'}, 11)
        e80.eq([x['name'] for x in l['items']], ['测试.md'])
        g = tool_from_url(srv.base, srv.token, 'yunshu_get_file', {'path': '/URL直连/测试.md'}, 12)
        e80.eq(g['path'], '/URL直连/测试.md')
        s = tool_from_url(srv.base, srv.token, 'yunshu_search_files', {'path': '/URL直连', 'kind': 'doc', 'query': 'token'}, 13)
        e80.ok(s['total'] >= 1, f"search {s}")
        st, j = url_rpc(srv.base, srv.token, 'resources/list', {}, 14)
        e80.eq(st, 200); e80.ok(isinstance(j['result']['resources'], list), 'resources list')
    test('URL 令牌下写文件/列目录/搜索/资源读取全链路可用（loopback 鉴权正确）', t_url_token_tool_roundtrip)

    def t_url_key_and_encoded():
        st, j = url_rpc(srv.base, srv.token, 'tools/list', {}, 20, key='key')
        e80.eq(st, 200, '?key= also works')
        st, j = url_rpc(srv.base, srv.token, 'ping', {}, 21)
        e80.eq(st, 200); e80.eq(j['result'], {})
    test('?key= 别名与 URL 编码令牌可用', t_url_key_and_encoded)

    def t_unauth_hint_and_rate():
        st, j = url_rpc(srv.base, 'bad-token', 'tools/list', {}, 30)
        e80.eq(st, 401, f'bad token {st} {j}')
        e80.eq(j.get('error'), 'unauthorized'); e80.ok('?token=' in j.get('hint', ''), f"hint {j}")
        # 旧实现 8 次即 429，会卡住反复重试的 AI 客户端；/mcp 阈值已放宽到 120
        for i in range(10):
            st, j = url_rpc(srv.base, 'bad-token', 'ping', {}, 31 + i)
            if st == 429: raise AssertionError(f'hit 429 at attempt {i + 1}: {j}')
            e80.eq(st, 401, f'attempt {i + 1}')
    test('未带令牌返回 401 + 直连地址提示，/mcp 不再 8 次即限流', t_unauth_hint_and_rate)

    def t_info_access_token():
        st, j, h = e80.japi(srv, 'GET', '/mcp/info', tok=srv.token)
        e80.eq(st, 200)
        e80.eq(j.get('accessToken'), srv.token, 'admin /mcp/info includes accessToken for copy button')
        e80.ok('?token=' in (j.get('auth') or ''), f"auth text {j.get('auth')}")
        # 账号模式下页面用登录会话调用 /mcp/info，也必须拿到可复制的令牌
        cookie = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        st, j2, h2 = e80.japi(srv, 'GET', '/mcp/info', cookie=cookie)
        e80.eq(st, 200, f'session /mcp/info {st} {j2}')
        e80.eq(j2.get('accessToken'), srv.token, 'session /mcp/info includes accessToken')
    test('/mcp/info 为管理员会话提供可复制 accessToken 与 URL 鉴权说明', t_info_access_token)

    def t_get_still_405():
        url = srv.base + '/mcp?token=' + urllib.parse.quote(srv.token)
        try:
            urllib.request.urlopen(urllib.request.Request(url), timeout=5); raise AssertionError('GET /mcp should 405')
        except urllib.error.HTTPError as e:
            e80.eq(e.code, 405, f'GET /mcp?token= {e.code}')
    test('GET /mcp?token= 仍保持 405（不破坏 Streamable HTTP 语义）', t_get_still_405)
finally:
    srv.stop()

passed = sum(1 for _, ok, _ in results if ok)
print(f'\n{passed}/{len(results)} passed')
sys.exit(0 if passed == len(results) else 1)