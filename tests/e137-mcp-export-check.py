#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E137 后端：MCP 服务器配置导出、最近调用清空、搜索字段扩展（资源/提示词白名单、serverInfo 名）。"""
import importlib.util, sys, threading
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
            import traceback; traceback.print_exc(limit=6)

    srv = e80.Server(prefix='e137', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), e133.FakeMcpE133)
    fport = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    state = {}
    try:
        def t_setup():
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'name': 'e137-alpha', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'headers': {'X-Test-Token': 'abc-123'}, 'timeoutMs': 12000,
                'allowedTools': ['echo'], 'allowedResources': ['fake://doc/*'], 'allowedPrompts': ['greet'],
            }, tok=srv.token)
            e80.eq(st, 200, f'create alpha {st} {j}'); state['alpha'] = j['server']['id']
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{state["alpha"]}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f'test alpha {j}')
            e80.eq(j['server']['serverInfo']['name'], 'fake-e131-mcp', 'serverInfo cached')
            for nm, url in [('e137-dup-a', 'http://127.0.0.1:1/mcp'), ('e137-dup-b', 'http://127.0.0.1:1/mcp2')]:
                st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': nm, 'transport': 'http', 'url': url}, tok=srv.token)
                e80.eq(st, 200, f'create dup {st} {j}')
                state.setdefault('dups', []).append(j['server']['id'])
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'e137-disabled', 'transport': 'stdio', 'command': 'node', 'args': ['mcp.js', '--x'], 'env': {'A': 'b'}}, tok=srv.token)
            e80.eq(st, 200, f'create stdio {st} {j}'); state['disabled'] = j['server']['id']
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{state["disabled"]}', {'enabled': False}, tok=srv.token); e80.eq(st, 200)
        test('准备：带白名单/请求头/超时的 HTTP 服务器、两台 HTTP 服务器、停用的 stdio 服务器', t_setup)

        def t_search_fields():
            for q, want in [('fake-e131-mcp', state['alpha']), ('fake://doc/*', state['alpha']), ('greet', state['alpha'])]:
                st, j, h = e80.japi(srv, 'GET', f'/mcp-servers?q={q}', tok=srv.token)
                e80.eq(st, 200, f'search {q} {st} {j}')
                ids = [x['id'] for x in j['servers']]
                e80.ok(want in ids, f'search {q!r} should match alpha, got {j.get("matched")}')
                e80.eq(len(ids), 1, f'search {q!r} should match exactly alpha, got {[x["name"] for x in j["servers"]]}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=no-such-thing-xyz', tok=srv.token); e80.eq(st, 200); e80.eq(j['matched'], 0, f'unmatched {j}')
        test('搜索扩展：按 serverInfo 名、资源白名单、提示词白名单命中，未命中为 0', t_search_fields)

        def t_calls_clear():
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{state["alpha"]}/call', {'tool': 'echo', 'arguments': {'text': 'hi-e137'}}, tok=srv.token)
            e80.eq(st, 200, f'call {st} {j}'); e80.ok(j.get('ok'), f'call ok {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls', tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('total', 0) >= 1, f'calls recorded {j}')
            st, j, h = e80.japi(srv, 'DELETE', f'/mcp-servers/{state["alpha"]}/calls', None, tok=srv.token)
            e80.eq(st, 200, f'clear {st} {j}'); e80.eq(j.get('ok'), True); e80.ok(j.get('cleared', 0) >= 1, f'cleared count {j}')
            e80.eq(j['server']['recentCalls'], [], 'server view recentCalls empty')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('calls'), [], 'GET calls empty'); e80.eq(j.get('total'), 0, 'total 0 after clear')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            rec = [x for x in j['servers'] if x['id'] == state['alpha']][0]; e80.eq(rec['recentCalls'], [], 'listed recentCalls empty')
            # 再次清空 = cleared 0，仍 200
            st, j, h = e80.japi(srv, 'DELETE', f'/mcp-servers/{state["alpha"]}/calls', None, tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('cleared'), 0, 'second clear 0')
            # 缺失服务器 404
            st, j, h = e80.japi(srv, 'DELETE', '/mcp-servers/nope-e137/calls', None, tok=srv.token)
            e80.eq(st, 404, f'missing clear {st} {j}'); e80.eq(j.get('code'), 'MCP_SERVER_NOT_FOUND')
            # 未认证 401
            st, j, h = e80.japi(srv, 'DELETE', f'/mcp-servers/{state["alpha"]}/calls')
            e80.eq(st, 401, f'unauth clear {st}')
        test('清空最近调用：DELETE /mcp-servers/:id/calls 清空并返回 cleared/服务器视图，404 与 401 边界', t_calls_clear)

        def t_export():
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers/export')
            e80.eq(st, 401, f'unauth export {st}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers/export', tok=srv.token)
            e80.eq(st, 200, f'export {st} {j}')
            e80.eq(j.get('ok'), True); e80.eq(j.get('version'), 1); e80.eq(j.get('count'), 4, f'count {j.get("count")}')
            ms = j.get('mcpServers') or {}
            e80.eq(sorted(ms.keys()), sorted(['e137-alpha', 'e137-dup-a', 'e137-dup-b', 'e137-disabled']), f'export keys {list(ms)}')
            a = ms['e137-alpha']
            e80.eq(a.get('transport'), 'http'); e80.eq(a.get('enabled'), True); e80.eq(a.get('timeoutMs'), 12000)
            e80.eq(a.get('url'), f'http://127.0.0.1:{fport}/mcp'); e80.eq(a.get('headers'), {'X-Test-Token': 'abc-123'})
            e80.eq(a.get('allowedTools'), ['echo']); e80.eq(a.get('allowedResources'), ['fake://doc/*']); e80.eq(a.get('allowedPrompts'), ['greet'])
            e80.ok('command' not in a and 'args' not in a and 'env' not in a, 'http entry has no stdio fields')
            d = ms['e137-disabled']
            e80.eq(d.get('transport'), 'stdio'); e80.eq(d.get('enabled'), False); e80.eq(d.get('command'), 'node'); e80.eq(d.get('args'), ['mcp.js', '--x']); e80.eq(d.get('env'), {'A': 'b'})
            e80.ok('url' not in d and 'headers' not in d, 'stdio entry has no http fields')
            e80.eq(ms['e137-dup-a']['url'], 'http://127.0.0.1:1/mcp', 'dup-a url'); e80.eq(ms['e137-dup-b']['url'], 'http://127.0.0.1:1/mcp2', 'dup-b url')
            state['export'] = j
        test('导出配置：GET /mcp-servers/export 输出 mcpServers 结构、保留白名单/请求头/超时/停用态、未认证 401', t_export)

        def t_roundtrip_import():
            exp = state['export']
            payload = {'mcpServers': {('re-' + k): v for k, v in exp['mcpServers'].items()}}
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', payload, tok=srv.token)
            e80.eq(st, 200, f'reimport {st} {j}')
            e80.eq(sorted(j.get('added') or []), sorted(payload['mcpServers'].keys()), f'import added {j.get("added")}')
            e80.eq(j.get('errors') or [], [], f'import errors {j.get("errors")}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=re-e137', tok=srv.token)
            e80.eq(st, 200); got = {x['name']: x for x in j['servers']}
            e80.eq(sorted(got.keys()), sorted(payload['mcpServers'].keys()), f'reimported names {list(got)}')
            ra = got['re-e137-alpha']
            e80.eq(ra['url'], f'http://127.0.0.1:{fport}/mcp'); e80.eq(ra['headers'], {'X-Test-Token': 'abc-123'}); e80.eq(ra['timeoutMs'], 12000)
            e80.eq(ra['allowedTools'], ['echo']); e80.eq(ra['allowedResources'], ['fake://doc/*']); e80.eq(ra['allowedPrompts'], ['greet'])
            rd = got['re-e137-disabled']
            e80.eq(rd['transport'], 'stdio'); e80.eq(rd['command'], 'node'); e80.eq(rd['args'], ['mcp.js', '--x']); e80.eq(rd['env'], {'A': 'b'})
            # 再导入同一份：全部同名跳过
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', payload, tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('added') or [], [], 'second import adds none'); e80.eq(len(j.get('skipped') or []), 4, f'skipped 4 {j.get("skipped")}')
        test('往返导入：导出文件改名前缀后再次导入，字段完整还原；重复导入全部跳过', t_roundtrip_import)
    finally:
        try: fake.shutdown(); fake.server_close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
    failed = [r for r in results if not r[1]]
    print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
    if failed: sys.exit(1)


if __name__ == '__main__':
    main()