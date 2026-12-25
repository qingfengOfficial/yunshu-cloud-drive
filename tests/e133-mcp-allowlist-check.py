#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E133：外部 MCP 资源/提示词白名单、资源模板与提示词参数补全验收。"""
import importlib.util, sys, threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(e80)
_spec2 = importlib.util.spec_from_file_location('e131mod', str(ROOT / 'tests' / 'e131-mcp-enhance-check.py'))
e131 = importlib.util.module_from_spec(_spec2); _spec2.loader.exec_module(e131)


class FakeMcpE133(e131.FakeMcpE131):
    resources_list = [
        {'uri': 'fake://doc/1', 'name': 'Doc One', 'title': 'Doc One', 'description': 'A fake doc', 'mimeType': 'text/plain'},
        {'uri': 'fake://secret/2', 'name': 'Secret Two', 'title': 'Secret Two', 'description': 'Hidden doc', 'mimeType': 'text/plain'},
    ]
    prompts_list = [
        {'name': 'greet', 'description': 'Greet user', 'arguments': [{'name': 'who', 'description': 'who', 'required': True}]},
        {'name': 'secret_prompt', 'description': 'Hidden prompt', 'arguments': [{'name': 'who', 'description': 'who', 'required': False}]},
    ]
    resources_templates = [
        {'uriTemplate': 'fake://doc/{id}', 'name': 'Doc template', 'description': 'Fake doc template', 'mimeType': 'text/plain'},
        {'uriTemplate': 'fake://secret/{id}', 'name': 'Secret template', 'description': 'Hidden template', 'mimeType': 'text/plain'},
    ]


def main():
    results = []
    def test(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
            import traceback; traceback.print_exc(limit=6)

    srv = e80.Server(prefix='e133', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), FakeMcpE133)
    fport = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    state = {}
    try:
        def t_setup_and_test():
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'name': 'e133-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'allowedResources': ['fake://doc/*'], 'allowedPrompts': ['greet'],
            }, tok=srv.token)
            e80.eq(st, 200, f'create server {st} {j}'); rec = j['server']; sid = rec['id']; state['sid'] = sid
            e80.eq(rec['allowedResources'], ['fake://doc/*'], 'allowedResources echoed')
            e80.eq(rec['allowedPrompts'], ['greet'], 'allowedPrompts echoed')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f'test failed {j}')
            e80.eq(len(j.get('resources') or []), 2, 'full resources cached')
            e80.eq(len(j.get('prompts') or []), 2, 'full prompts cached')
            e80.eq(len(j.get('resourceTemplates') or []), 2, 'resourceTemplates cached')
            e80.eq(j['server']['resourceTemplateCount'], 2, 'resourceTemplateCount')
            e80.eq(j['server']['allowedResources'], ['fake://doc/*'], 'view allowedResources')
            e80.eq(j['server']['allowedPrompts'], ['greet'], 'view allowedPrompts')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/resource-templates', tok=srv.token)
            e80.eq(st, 200); e80.eq([x['uriTemplate'] for x in j['resourceTemplates']], ['fake://doc/{id}', 'fake://secret/{id}'], 'live templates')
        test('测试缓存资源模板，服务器视图返回资源/提示词白名单与模板计数', t_setup_and_test)

        def t_filter_and_enforce():
            sid = state['sid']
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/resources', tok=srv.token)
            e80.eq(st, 200); e80.eq([x['uri'] for x in j['resources']], ['fake://doc/1'], f'filtered resources {j}'); e80.eq(j.get('blocked'), 1, 'resource blocked count')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/prompts', tok=srv.token)
            e80.eq(st, 200); e80.eq([x['name'] for x in j['prompts']], ['greet'], f'filtered prompts {j}'); e80.eq(j.get('blocked'), 1, 'prompt blocked count')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://doc/1'}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j['result']['contents'][0]['text'] == 'FAKE RESOURCE fake://doc/1', f'allowed resource read {j}')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://secret/2'}, tok=srv.token)
            e80.eq(st, 403, f'blocked resource read {st} {j}'); e80.eq(j.get('code'), 'MCP_RESOURCE_NOT_ALLOWED')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/prompts/get', {'name': 'greet', 'arguments': {'who': 'E133'}}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['result']['messages'][0]['content']['text'], 'Hello E133')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/prompts/get', {'name': 'secret_prompt', 'arguments': {'who': 'x'}}, tok=srv.token)
            e80.eq(st, 403, f'blocked prompt get {st} {j}'); e80.eq(j.get('code'), 'MCP_PROMPT_NOT_ALLOWED')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/completion', {'name': 'greet', 'argument': 'who', 'value': 'E'}, tok=srv.token)
            e80.eq(st, 200, f'completion {st} {j}'); e80.eq(j['completion']['values'], ['云枢', '云枢E133'], f'completion values {j}'); e80.eq(j['completion']['hasMore'], False)
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/completion', {'name': 'secret_prompt', 'argument': 'who', 'value': ''}, tok=srv.token)
            e80.eq(st, 403, f'blocked completion {st} {j}'); e80.eq(j.get('code'), 'MCP_PROMPT_NOT_ALLOWED')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/completion', {'name': 'greet'}, tok=srv.token)
            e80.eq(st, 400, 'completion missing argument -> 400')
        test('资源/提示词列表过滤与读取/获取/补全白名单 403', t_filter_and_enforce)

        def t_aggregate():
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('totalResources'), 1, f'agg resources {j}')
            sv = j['servers'][0]; e80.eq(sv.get('blocked'), 1, 'agg resource blocked')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/prompts', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('totalPrompts'), 1, f'agg prompts {j}')
            e80.eq(j['servers'][0].get('blocked'), 1, 'agg prompt blocked')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resource-templates', tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('totalResourceTemplates'), 2, f'agg templates {j}')
            e80.eq([x['uriTemplate'] for x in j['servers'][0]['resourceTemplates']], ['fake://doc/{id}', 'fake://secret/{id}'])
        test('聚合接口：资源/提示词按白名单过滤并返回 blocked，模板聚合', t_aggregate)

        def t_edit_and_import():
            sid = state['sid']
            # exact URI allowlist via comma string + dedupe
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'id': sid, 'name': 'e133-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'allowedResources': 'fake://doc/1, fake://doc/1', 'allowedPrompts': 'greet, greet',
            }, tok=srv.token)
            e80.eq(st, 200, f'edit {st} {j}')
            e80.eq(j['server']['allowedResources'], ['fake://doc/1'], 'dedupe allowedResources')
            e80.eq(j['server']['allowedPrompts'], ['greet'], 'dedupe allowedPrompts')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://doc/1'}, tok=srv.token); e80.eq(st, 200)
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://doc/2'}, tok=srv.token)
            e80.eq(st, 403, f'exact allowlist blocks fake://doc/2 {st} {j}')
            # switch to prefix wildcard restricted to "nope"
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'id': sid, 'name': 'e133-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'allowedResources': ['fake://nope/*'], 'allowedPrompts': ['nobody'],
            }, tok=srv.token); e80.eq(st, 200)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/resources', tok=srv.token)
            e80.eq(j['resources'], [], f'all resources filtered {j}'); e80.eq(j.get('blocked'), 2, 'both blocked')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token); e80.ok(j.get('ok'))
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/prompts', tok=srv.token)
            e80.eq(j['prompts'], [], f'all prompts filtered {j}'); e80.eq(j.get('blocked'), 2, 'both prompts blocked')
            # import preserves allowlists
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', {'mcpServers': {'e133-import': {
                'url': f'http://127.0.0.1:{fport}/mcp', 'allowedResources': 'fake://doc/*', 'allowedPrompts': ['greet'],
            }}}, tok=srv.token)
            e80.eq(st, 200, f'import {st} {j}'); e80.ok('e133-import' in j.get('added', []), f'import added {j}')
            imp = [x for x in j['servers'] if x['name'] == 'e133-import'][0]
            e80.eq(imp['allowedResources'], ['fake://doc/*'], 'import allowedResources')
            e80.eq(imp['allowedPrompts'], ['greet'], 'import allowedPrompts')
        test('编辑与导入：逗号字符串规范化去重、精确/通配白名单、导入保留资源/提示词白名单', t_edit_and_import)

        def t_disabled_gates():
            sid = state['sid']
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': False}, tok=srv.token); e80.eq(st, 200)
            for method, path, body in [
                ('GET', f'/mcp-servers/{sid}/resources', None),
                ('GET', f'/mcp-servers/{sid}/resource-templates', None),
                ('GET', f'/mcp-servers/{sid}/prompts', None),
                ('POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://doc/1'}),
                ('POST', f'/mcp-servers/{sid}/prompts/get', {'name': 'greet'}),
                ('POST', f'/mcp-servers/{sid}/completion', {'name': 'greet', 'argument': 'who', 'value': ''}),
            ]:
                st, j, h = e80.japi(srv, method, path, body, tok=srv.token)
                e80.eq(st, 409, f'disabled {method} {path} -> {st} {j}')
                e80.eq(j.get('code'), 'MCP_SERVER_DISABLED', f'disabled code {path}')
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': True}, tok=srv.token); e80.eq(st, 200)
        test('停用服务器：资源/模板/提示词/补全接口统一 409 MCP_SERVER_DISABLED', t_disabled_gates)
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
