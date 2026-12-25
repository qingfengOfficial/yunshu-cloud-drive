#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E132：外部 MCP 资源/提示词代理 + 最近调用历史（recentCalls）验收。"""
import importlib.util, json, sys, threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(e80)
_spec2 = importlib.util.spec_from_file_location('e131mod', str(ROOT / 'tests' / 'e131-mcp-enhance-check.py'))
e131 = importlib.util.module_from_spec(_spec2); _spec2.loader.exec_module(e131)


def main():
    results = []
    def test(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
            import traceback; traceback.print_exc(limit=6)

    srv = e80.Server(prefix='e132', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), e131.FakeMcpE131)
    fport = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    state = {}
    try:
        def t_setup():
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'e132-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp', 'allowedTools': ['echo']}, tok=srv.token)
            e80.eq(st, 200, f'create server {st} {j}'); sid = j['server']['id']; state['sid'] = sid
            e80.eq(j['server'].get('recentCalls'), [], 'initial recentCalls empty')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f'test failed {j}')
            e80.eq(len(j.get('resources') or []), 1, 'resources cached'); e80.eq(len(j.get('prompts') or []), 1, 'prompts cached')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/resources', tok=srv.token)
            e80.eq(st, 200); e80.eq([r['uri'] for r in j['resources']], ['fake://doc/1'], 'live resources')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://doc/1'}, tok=srv.token)
            e80.eq(st, 200, f'res read {st} {j}')
            e80.ok(j['result']['contents'][0]['text'] == 'FAKE RESOURCE fake://doc/1', f'resource read content {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/prompts', tok=srv.token)
            e80.eq(st, 200); e80.eq([p['name'] for p in j['prompts']], ['greet'], 'live prompts')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/prompts/get', {'name': 'greet', 'arguments': {'who': 'E132'}}, tok=srv.token)
            e80.eq(st, 200, f'prompt get {st} {j}')
            e80.eq(j['result']['messages'][0]['content']['text'], 'Hello E132', f'prompt message {j}')
        test('资源/提示词代理仍可用：列表、读取、带参获取', t_setup)

        def t_calls_history():
            sid = state['sid']
            # ok call
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': 'hi'}}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f'echo {j}')
            st, lst, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            e80.eq(st, 200)
            rec = [x for x in lst['servers'] if x['id'] == sid][0]
            calls = rec.get('recentCalls') or []
            e80.eq(len(calls), 1, f'recentCalls len {calls}')
            e80.eq(calls[0]['tool'], 'echo'); e80.eq(calls[0]['ok'], True); e80.ok(isinstance(calls[0].get('ms'), int) and calls[0]['at'], f'recent entry {calls[0]}')
            # tool isError -> ok false with code
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': 'again'}}, tok=srv.token)
            e80.eq(st, 200)
            # disallowed -> 403 + recorded
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'add', 'arguments': {}}, tok=srv.token)
            e80.eq(st, 403); e80.eq(j.get('code'), 'MCP_TOOL_NOT_ALLOWED')
            st, lst, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            rec = [x for x in lst['servers'] if x['id'] == sid][0]
            e80.eq(len(rec['recentCalls']), 3, f'3 calls {rec["recentCalls"]}')
            e80.eq(rec['recentCalls'][0]['code'], 'MCP_TOOL_NOT_ALLOWED'); e80.eq(rec['recentCalls'][0]['ok'], False)
            # disabled -> 409 + recorded
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': False}, tok=srv.token)
            e80.eq(st, 200, f'disable {st} {j}')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {}}, tok=srv.token)
            e80.eq(st, 409); e80.eq(j.get('code'), 'MCP_SERVER_DISABLED')
            st, lst, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            rec = [x for x in lst['servers'] if x['id'] == sid][0]
            e80.eq(len(rec['recentCalls']), 4, f'4 calls {rec["recentCalls"]}')
            e80.eq(rec['recentCalls'][0]['code'], 'MCP_SERVER_DISABLED'); e80.eq(rec['recentCalls'][0]['tool'], 'echo')
            # upstream isError call through allowed tool 'add': re-enable, allow all
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': True}, tok=srv.token); e80.eq(st, 200)
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'id': sid, 'name': 'e132-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp', 'allowedTools': []}, tok=srv.token)
            e80.eq(st, 200, f'edit {st} {j}')
            e80.eq(len(j['server']['recentCalls']), 4, 'edit preserves recentCalls')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token); e80.eq(st, 200); e80.ok(j.get('ok'))
            # Fake tool 'echo' with text works; trigger tool-level error via unknown tool? unknown tool forbidden? allowlist empty so use tool 'nope'
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'nope', 'arguments': {}}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('ok'), False)
            st, lst, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            rec = [x for x in lst['servers'] if x['id'] == sid][0]
            e80.eq(rec['recentCalls'][0]['tool'], 'nope'); e80.eq(rec['recentCalls'][0]['ok'], False); e80.eq(rec['recentCalls'][0]['code'], 'MCP_TOOL_ERROR')
            e80.ok('isError' in rec['recentCalls'][0]['error'], f'tool error entry {rec["recentCalls"][0]}')
        test('调用记录：成功/工具错误/白名单拦截/停用拦截，编辑保留', t_calls_history)

        def t_cap_and_order():
            sid = state['sid']
            for i in range(23):
                st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': 'x' + str(i)}}, tok=srv.token)
                e80.eq(st, 200, f'loop call {i} {st} {j}')
            st, lst, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            rec = [x for x in lst['servers'] if x['id'] == sid][0]
            calls = rec['recentCalls']
            e80.eq(len(calls), 20, f'cap at 20, got {len(calls)}')
            e80.eq(calls[0]['tool'], 'echo'); e80.ok(calls[0]['ok'])
            # newest first: last call corresponds to text x22; verify by invoking a failing call now and checking front
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'nope', 'arguments': {}}, tok=srv.token)
            e80.eq(st, 200)
            st, lst, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            rec = [x for x in lst['servers'] if x['id'] == sid][0]
            e80.eq(len(rec['recentCalls']), 20); e80.eq(rec['recentCalls'][0]['tool'], 'nope')
        test('调用记录上限 20 条且最新在前', t_cap_and_order)

        def t_public_off():
            # 公共投递版不开放 MCP，此断言由 E88/部署检查覆盖；这里确认账户版 features.mcp 为 true
            st, j, h = e80.japi(srv, 'GET', '/health')
            e80.eq(st, 200); e80.eq(j['features'].get('mcp'), True, 'mcp feature flag')
        test('health 标记 features.mcp=true', t_public_off)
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
