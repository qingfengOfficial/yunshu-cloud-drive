#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E135：MCP 检索与筛选 API 验收（服务器/工具/资源/提示词/模板/最近调用）。"""
import importlib.util, threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(e80)
_spec2 = importlib.util.spec_from_file_location('e133mod', str(ROOT / 'tests' / 'e133-mcp-allowlist-check.py'))
e133 = importlib.util.module_from_spec(_spec2); _spec2.loader.exec_module(e133)
e131 = e133.e131


def main():
    results = []
    def test(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
            import traceback; traceback.print_exc(limit=8)

    srv = e80.Server(prefix='e135', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), e133.FakeMcpE133)
    fport = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    stt = {}
    try:
        def t_setup():
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'name': 'Alpha Search HTTP', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'allowedResources': ['fake://doc/*'], 'allowedPrompts': ['greet'],
            }, tok=srv.token)
            e80.eq(st, 200, f'create A {st} {j}'); sidA = j['server']['id']; stt['A'] = sidA
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sidA}/test', {}, tok=srv.token)
            e80.ok(j.get('ok'), f'test A {j}')
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'name': 'Beta Broken Bridge', 'transport': 'stdio', 'command': 'definitely-not-a-command-e135', 'args': ['--search'],
            }, tok=srv.token)
            e80.eq(st, 200); sidB = j['server']['id']; stt['B'] = sidB
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sidB}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(not j.get('ok'), 'bad stdio should fail test')
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'name': 'Gamma Idle', 'transport': 'stdio', 'command': 'node', 'args': ['echo-server.js'],
            }, tok=srv.token)
            e80.eq(st, 200); sidC = j['server']['id']; stt['C'] = sidC
        test('准备：已连接 A、连接失败 B、未测试 C', t_setup)

        def t_server_filters():
            sidA, sidB, sidC = stt['A'], stt['B'], stt['C']
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?status=connected', tok=srv.token)
            e80.eq(st, 200); e80.eq([x['id'] for x in j['servers']], [sidA], f'connected {j}'); e80.eq(j.get('status'), 'connected'); e80.eq(j.get('total'), 3)
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?status=error', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [sidB], f'error {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?status=idle', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [sidC], f'idle {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=ALPHA', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [sidA], f'q name case-insensitive {j}'); e80.eq(j.get('query'), 'alpha')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=add', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [sidA], f'q matches cached tool name {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=echo', tok=srv.token)
            e80.eq(sorted(x['id'] for x in j['servers']), sorted([sidA, sidC]), 'q matches cached tool name and stdio arg echo-server.js')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=definitely-not-a-command', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [sidB], f'q matches stdio command {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=nomatch-xyz', tok=srv.token)
            e80.eq(j['servers'], [], 'no match'); e80.eq(j.get('matched'), 0)
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=gamma&status=connected', tok=srv.token)
            e80.eq(j['servers'], [], 'combined q+status')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?status=bogus', tok=srv.token)
            e80.eq(st, 400, 'invalid status 400'); e80.eq(j.get('code'), 'MCP_FILTER_INVALID')
            # disable C -> status=disabled
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sidC}', {'enabled': False}, tok=srv.token); e80.eq(st, 200)
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?status=disabled', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [sidC], f'disabled filter {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?status=enabled', tok=srv.token)
            e80.eq(sorted(x['id'] for x in j['servers']), sorted([sidA, sidB]), 'enabled excludes disabled')
        test('服务器列表：q 匹配名称/URL/命令/工具，status 过滤 connected/error/idle/disabled/enabled，非法 status 400', t_server_filters)

        def t_tools_query():
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('totalTools'), 2, f'all tools {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools?q=echo', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('totalTools'), 1, f'echo filter {j}'); e80.eq(j.get('unfilteredTools'), 2)
            sv = [x for x in j['servers'] if x['id'] == stt['A']][0]
            e80.eq([t['name'] for t in sv['tools']], ['echo'], 'tool list narrowed')
            e80.eq(sv.get('unfilteredTools'), 2, 'per-server unfiltered')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools?q=add', tok=srv.token)
            e80.eq([t['name'] for t in j['servers'][0]['tools']], ['add'], 'q description Add two numbers or name add')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools?q=zzz-nope', tok=srv.token)
            e80.eq(j.get('totalTools'), 0, 'no tools match'); e80.eq(j.get('unfilteredTools'), 2)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-tools?server_id={stt["B"]}', tok=srv.token)
            e80.eq([x['id'] for x in j['servers']], [stt['B']], 'server_id isolates failing server'); e80.eq(j.get('totalTools'), 0)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-tools?server_id={stt["A"]}&q=echo', tok=srv.token)
            e80.eq(j.get('totalTools'), 1); e80.eq(j.get('serverId'), stt['A'])
        test('聚合工具：q 过滤工具名/描述、server_id 隔离、返回 unfilteredTools 计数', t_tools_query)

        def t_resource_prompt_templates_query():
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources', tok=srv.token)
            e80.eq(j.get('totalResources'), 1, f'allowlist baseline {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources?q=doc', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('totalResources'), 1); e80.eq(j.get('unfilteredResources'), 1); e80.eq(j.get('query'), 'doc')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources?q=doc%20one', tok=srv.token)
            e80.eq(j.get('totalResources'), 1, 'resource title match')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources?q=secret', tok=srv.token)
            e80.eq(j.get('totalResources'), 0, 'blocked resource never leaks via q')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/prompts?q=greet', tok=srv.token)
            e80.eq(j.get('totalPrompts'), 1, f'prompt q {j}'); e80.eq(j.get('unfilteredPrompts'), 1)
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/prompts?q=who', tok=srv.token)
            e80.eq(j.get('totalPrompts'), 1, 'prompt argument name match')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/prompts?q=secret', tok=srv.token)
            e80.eq(j.get('totalPrompts'), 0, 'blocked prompt never leaks via q')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resource-templates?q=secret', tok=srv.token)
            e80.eq(j.get('totalResourceTemplates'), 1, f'template q {j}'); e80.eq(j.get('unfilteredResourceTemplates'), 2)
            e80.eq(j['servers'][0]['resourceTemplates'][0]['name'], 'Secret template')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resource-templates?q=doc', tok=srv.token)
            e80.eq(j.get('totalResourceTemplates'), 1)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-tools/resource-templates?server_id={stt["A"]}&q=nomatch', tok=srv.token)
            e80.eq(j.get('totalResourceTemplates'), 0)
        test('聚合资源/提示词/模板：q 过滤名称/URI/描述/参数，白名单先于检索（不泄露被拦项）', t_resource_prompt_templates_query)

        def t_calls_query():
            sid = stt['A']
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': 'E135'}}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f'echo ok {j}')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'no_such_tool_e135', 'arguments': {}}, tok=srv.token)
            e80.ok(j.get('ok') is False, f'unknown tool isError {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('total'), 2, f'all calls {j}'); e80.eq(j.get('matched'), 2)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?status=ok', tok=srv.token)
            e80.eq([c['tool'] for c in j['calls']], ['echo'], f'ok calls {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?status=failed', tok=srv.token)
            e80.eq([c['tool'] for c in j['calls']], ['no_such_tool_e135'], f'failed calls {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?q=ECHO', tok=srv.token)
            e80.eq([c['tool'] for c in j['calls']], ['echo'], 'q matches tool name case-insensitive')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?q=MCP_TOOL_ERROR', tok=srv.token)
            e80.eq(len(j['calls']), 1, f'q matches error code {j}'); e80.eq(j['calls'][0]['tool'], 'no_such_tool_e135')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?q=isError', tok=srv.token)
            e80.eq(len(j['calls']), 1, f'q matches error summary {j}'); e80.eq(j['calls'][0]['tool'], 'no_such_tool_e135')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?q=nomatch', tok=srv.token)
            e80.eq(j['calls'], [], 'no matching calls'); e80.eq(j.get('matched'), 0); e80.eq(j.get('total'), 2)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/calls?status=bogus', tok=srv.token)
            e80.eq(st, 400); e80.eq(j.get('code'), 'MCP_FILTER_INVALID')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers/mcp_missing/calls', tok=srv.token)
            e80.eq(st, 404, 'missing server 404'); e80.eq(j.get('code'), 'MCP_SERVER_NOT_FOUND')
        test('最近调用：q 匹配工具名/错误摘要，status 过滤 ok/failed，非法 400，缺失服务器 404', t_calls_query)

        def t_perm():
            tok = srv.mint_token if hasattr(srv, 'mint_token') else None
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=alpha', tok='bad-token-xyz')
            e80.eq(st, 401, f'bad token 401 {st}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{stt["A"]}/calls?q=echo', tok='bad-token-xyz')
            e80.eq(st, 401, f'bad token calls 401 {st}')
        test('鉴权：错误令牌访问新增检索端点返回 401', t_perm)
    finally:
        try: srv.stop()
        except Exception: pass
        try: fake.shutdown(); fake.server_close()
        except Exception: pass
    ok = sum(1 for _, p, _ in results if p)
    print(f'E135 API 结果：{ok}/{len(results)} 通过')
    if ok != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()