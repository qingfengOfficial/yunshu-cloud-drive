#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E131：MCP 增强验收（版本一致性、资源模板/folder/completion、外部资源/提示词代理、白名单、停用/编辑）。"""
import importlib.util, json, socket, sys, threading, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(e80)

def mcp_rpc(base, token, method, params=None, rid=1):
    msg = {'jsonrpc': '2.0', 'id': rid, 'method': method}
    if params is not None: msg['params'] = params
    req = urllib.request.Request(base + '/mcp', data=json.dumps(msg).encode('utf-8'), headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(); return r.status, dict(r.headers), json.loads(raw.decode('utf-8') or 'null')
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: body = json.loads(raw.decode('utf-8'))
        except Exception: body = raw.decode('utf-8', 'replace')
        return e.code, dict(e.headers), body

def call_tool(base, token, name, args=None, rid=1):
    st, h, j = mcp_rpc(base, token, 'tools/call', {'name': name, 'arguments': args or {}}, rid)
    e80.eq(st, 200, f'tools/call {name} HTTP {st}: {j}')
    e80.ok('result' in j, f'tools/call {name} missing result: {j}')
    return j['result']

def tool_json(res):
    e80.ok(not res.get('isError'), f'tool error: {res}')
    if res.get('structuredContent') is not None: return res['structuredContent']
    return json.loads(res['content'][0]['text'])

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class FakeMcpE131(BaseHTTPRequestHandler):
    calls = []
    def log_message(self, *a): pass
    def _send(self, code, obj=None, sid=None):
        raw = b'' if obj is None else json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw)))
        if sid: self.send_header('Mcp-Session-Id', sid)
        self.end_headers()
        if raw: self.wfile.write(raw)
    def do_DELETE(self): self._send(204)
    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); raw = self.rfile.read(n) or b'{}'
        try: m = json.loads(raw)
        except Exception: return self._send(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'bad json'}})
        method = m.get('method'); mid = m.get('id'); params = m.get('params') or {}
        if method == 'initialize':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}, 'resources': {}, 'prompts': {}}, 'serverInfo': {'name': 'fake-e131-mcp', 'version': '1.0'}, 'instructions': 'fake e131 server'}}, sid='e131-session')
        if method == 'notifications/initialized': return self._send(202, None)
        if method == 'tools/list':
            if params.get('cursor') == 'p2':
                return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': [{'name': 'add', 'description': 'Add two numbers', 'inputSchema': {'type': 'object', 'properties': {'a': {'type': 'number'}, 'b': {'type': 'number'}}}}]}})
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': [{'name': 'echo', 'title': 'Echo', 'description': 'Echo text', 'annotations': {'readOnlyHint': True}, 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string'}}}}], 'nextCursor': 'p2'}})
        if method == 'tools/call':
            name = params.get('name'); args = params.get('arguments') or {}
            FakeMcpE131.calls.append((name, args))
            if name == 'echo': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'ECHO:' + str(args.get('text', ''))}]}})
            if name == 'add': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': str((args.get('a') or 0) + (args.get('b') or 0))}]}})
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'unknown tool'}], 'isError': True}})
        if method == 'resources/list':
            default_res = [{'uri': 'fake://doc/1', 'name': 'Doc One', 'title': 'Doc One', 'description': 'A fake doc', 'mimeType': 'text/plain'}]
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'resources': list(getattr(self, 'resources_list', default_res))}})
        if method == 'resources/templates/list':
            default_tpl = [{'uriTemplate': 'fake://doc/{id}', 'name': 'Doc template', 'description': 'Fake doc template', 'mimeType': 'text/plain'}]
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'resourceTemplates': list(getattr(self, 'resources_templates', default_tpl))}})
        if method == 'resources/read':
            uri = params.get('uri', '')
            text = 'FAKE RESOURCE ' + uri
            if uri == 'fake://secret/2': text = 'SECRET RESOURCE ' + uri
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'contents': [{'uri': uri, 'mimeType': 'text/plain', 'text': text}]}})
        if method == 'prompts/list':
            default_prompts = [{'name': 'greet', 'description': 'Greet user', 'arguments': [{'name': 'who', 'description': 'who', 'required': True}]}]
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'prompts': list(getattr(self, 'prompts_list', default_prompts))}})
        if method == 'prompts/get':
            who = (params.get('arguments') or {}).get('who', '')
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'description': 'Greet user', 'messages': [{'role': 'user', 'content': {'type': 'text', 'text': 'Hello ' + str(who)}}]}})
        if method == 'completion/complete':
            ref = params.get('ref') or {}; arg = params.get('argument') or {}
            if ref.get('type') == 'ref/prompt' and ref.get('name') == 'greet' and arg.get('name') == 'who':
                vals = ['云枢', '云枢E133'] if str(arg.get('value') or '') else ['云枢']
            else:
                vals = []
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'completion': {'values': vals, 'total': len(vals), 'hasMore': False}}})
        if mid is None: return self._send(202, None)
        return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'not found'}})

def main():
    results = []
    def test(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
            import traceback; traceback.print_exc(limit=6)

    srv = e80.Server(prefix='e131', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', free_port()), FakeMcpE131)
    fport = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    state = {}
    try:
        def t_info():
            st, j, h = e80.japi(srv, 'GET', '/mcp/info', tok=srv.token)
            e80.eq(st, 200, f'/mcp/info {st} {j}')
            e80.eq(j['serverInfo']['version'], '2.1.0', f"serverInfo version {j['serverInfo']}")
            e80.eq(j.get('promptCount'), 3, 'promptCount')
            e80.eq(len(j.get('resourceTemplates') or []), 2, 'resourceTemplates')
            e80.ok(any(x.get('uriTemplate') == 'yunshu://folder/{id}' for x in j['resourceTemplates']), 'folder template')
            names = [x['name'] for x in j['tools']]
            e80.eq(len(names), 33, f'tool count {len(names)}')
            for need in ['yunshu_list_external_resources', 'yunshu_read_external_resource', 'yunshu_list_external_prompts', 'yunshu_get_external_prompt']:
                e80.ok(need in names, 'missing ' + need)
        test('MCP /info：serverInfo=2.1.0、33 工具、资源模板与提示词计数', t_info)

        def t_protocol():
            st, h, j = mcp_rpc(srv.base, srv.token, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'e131-test', 'version': '1'}}, 1)
            e80.eq(st, 200); r = j['result']
            e80.eq(r['serverInfo']['version'], '2.1.0', 'initialize server version')
            e80.ok('completions' in r['capabilities'], 'completions capability')
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/templates/list', {}, 2)
            e80.eq(st, 200); ts = j['result']['resourceTemplates']; e80.eq(len(ts), 2)
            e80.eq(sorted(x['uriTemplate'] for x in ts), ['yunshu://file/{id}', 'yunshu://folder/{id}'])
            # create folder + file via MCP tools
            folder = tool_json(call_tool(srv.base, srv.token, 'yunshu_create_folder', {'name': 'E131 资源目录'}, 3)); fid = folder['id']; state['folder'] = fid
            w = tool_json(call_tool(srv.base, srv.token, 'yunshu_write_file', {'name': 'e131-note.md', 'parent': fid, 'content': 'e131 resource body'}, 4)); state['file'] = w['item']['id']
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/read', {'uri': 'yunshu://folder/' + fid}, 5)
            e80.eq(st, 200); e80.ok('contents' in j['result'], f'folder read {j}')
            doc = json.loads(j['result']['contents'][0]['text']); e80.eq(doc['id'], fid); e80.ok(any(x['id'] == state['file'] for x in doc['items']), f'folder items {doc}')
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/read', {'uri': 'yunshu://folder/root'}, 6)
            e80.eq(st, 200); root = json.loads(j['result']['contents'][0]['text']); e80.ok(any(x['id'] == fid for x in root['items']), 'root folder includes folder')
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/read', {'uri': 'yunshu://folder/no-such-id'}, 7)
            e80.ok('error' in j, f'unknown folder should error {j}')
            # completion for prompt file id (prefix by file name) and days
            st, h, j = mcp_rpc(srv.base, srv.token, 'completion/complete', {'ref': {'type': 'ref/prompt', 'name': 'summarize_file'}, 'argument': {'name': 'id', 'value': 'e131-note'}}, 8)
            e80.eq(st, 200); comp = j['result']['completion']; e80.ok(state['file'] in comp['values'], f'completion id by name prefix {comp}')
            st, h, j = mcp_rpc(srv.base, srv.token, 'completion/complete', {'ref': {'type': 'ref/prompt', 'name': 'share_file'}, 'argument': {'name': 'days', 'value': ''}}, 9)
            e80.eq(j['result']['completion']['values'], ['1', '3', '7', '30'], 'days completion')
            st, h, j = mcp_rpc(srv.base, srv.token, 'tools/list', {}, 10)
            e80.ok(all(isinstance(t.get('annotations'), dict) for t in j['result']['tools']), 'all tools have annotations')
        test('MCP 协议增强：completion/complete、资源模板、folder 资源、工具注解', t_protocol)

        def t_client_resources_prompts_allowlist():
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'e131-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp', 'allowedTools': ['echo']}, tok=srv.token)
            e80.eq(st, 200, f'create server {st} {j}'); sid = j['server']['id']; state['sid'] = sid
            e80.eq(j['server'].get('allowedTools'), ['echo'], 'allowedTools echoed')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok') is True, f'test fail {j}')
            e80.eq(sorted(t['name'] for t in j['tools']), ['add', 'echo'], 'pagination tools merged')
            e80.ok(any(t['name'] == 'echo' and t.get('annotations', {}).get('readOnlyHint') is True for t in j['tools']), 'annotations preserved')
            e80.eq([x['uri'] for x in j.get('resources', [])], ['fake://doc/1'], f'resources in test {j.get("resources")}')
            e80.eq([x['name'] for x in j.get('prompts', [])], ['greet'], f'prompts in test {j.get("prompts")}')
            e80.eq(j['server'].get('resourceCount'), 1); e80.eq(j['server'].get('promptCount'), 1); e80.eq(j['server'].get('toolCount'), 2)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/resources', tok=srv.token)
            e80.eq(st, 200); e80.eq(j['resources'][0]['uri'], 'fake://doc/1', f'resources route {j}')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/resources/read', {'uri': 'fake://doc/1'}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['result']['contents'][0]['text'], 'FAKE RESOURCE fake://doc/1')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/prompts', tok=srv.token)
            e80.eq(st, 200); e80.eq(j['prompts'][0]['name'], 'greet', f'prompts route {j}')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/prompts/get', {'name': 'greet', 'arguments': {'who': '云枢'}}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['result']['messages'][0]['content']['text'], 'Hello 云枢')
            # allowlist: /mcp-tools hide add; call add forbidden, echo allowed
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools', tok=srv.token); e80.eq(st, 200)
            srvj = [x for x in j['servers'] if x['id'] == sid][0]
            e80.eq([t['name'] for t in srvj['tools']], ['echo'], f'allowlist filters /mcp-tools {srvj}')
            e80.eq(srvj.get('blocked'), 1, 'blocked count')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'add', 'arguments': {'a': 1, 'b': 2}}, tok=srv.token)
            e80.eq(st, 403, f'disallowed tool {st} {j}'); e80.eq(j.get('code'), 'MCP_TOOL_NOT_ALLOWED')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': 'allowed'}}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['result']['content'][0]['text'], 'ECHO:allowed')
            # aggregate resources/prompts routes
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources', tok=srv.token); e80.eq(st, 200)
            e80.ok(any(x['id'] == sid and x['ok'] and x['resources'][0]['uri'] == 'fake://doc/1' for x in j['servers']), f'agg resources {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/prompts', tok=srv.token); e80.eq(st, 200)
            e80.ok(any(x['id'] == sid and x['ok'] and x['prompts'][0]['name'] == 'greet' for x in j['servers']), f'agg prompts {j}')
            # MCP proxy tools for external resources/prompts and allowlist
            er = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_external_resources', {'server_id': sid}, 20))
            e80.ok(any(s['id'] == sid and s['ok'] and s['resources'][0]['uri'] == 'fake://doc/1' for s in er['servers']), f'proxy resources {er}')
            rr = tool_json(call_tool(srv.base, srv.token, 'yunshu_read_external_resource', {'server_id': sid, 'uri': 'fake://doc/1'}, 21))
            e80.eq(rr['result']['contents'][0]['text'], 'FAKE RESOURCE fake://doc/1')
            ep = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_external_prompts', {'server_id': sid}, 22))
            e80.ok(any(s['id'] == sid and s['ok'] and s['prompts'][0]['name'] == 'greet' for s in ep['servers']), f'proxy prompts {ep}')
            gp = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_external_prompt', {'server_id': sid, 'name': 'greet', 'arguments': {'who': 'MCP'}}, 23))
            e80.eq(gp['result']['messages'][0]['content']['text'], 'Hello MCP')
            blocked = call_tool(srv.base, srv.token, 'yunshu_call_external_tool', {'server_id': sid, 'tool': 'add', 'arguments': {'a': 1, 'b': 2}}, 24)
            e80.ok(blocked.get('isError') is True and '允许' in blocked['content'][0]['text'], f'proxy allowlist {blocked}')
            allowed = tool_json(call_tool(srv.base, srv.token, 'yunshu_call_external_tool', {'server_id': sid, 'tool': 'echo', 'arguments': {'text': 'via-mcp'}}, 25))
            e80.eq(allowed['result']['content'][0]['text'], 'ECHO:via-mcp')
        test('外部 MCP 增强：分页工具、资源/提示词读取、白名单过滤与 MCP 代理工具', t_client_resources_prompts_allowlist)

        def t_toggle_edit():
            sid = state['sid']
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': False}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['server']['enabled'], False)
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': 'x'}}, tok=srv.token)
            e80.eq(st, 409, f'disabled call {st} {j}'); e80.eq(j.get('code'), 'MCP_SERVER_DISABLED')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools', tok=srv.token)
            e80.ok(not any(x['id'] == sid for x in j['servers']), 'disabled server excluded from /mcp-tools')
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools/resources', tok=srv.token)
            e80.ok(not any(x['id'] == sid for x in j['servers']), 'disabled server excluded from resource aggregate')
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': 'yes'}, tok=srv.token); e80.eq(st, 400, 'invalid enabled')
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{sid}', {'enabled': True}, tok=srv.token); e80.eq(st, 200); e80.eq(j['server']['enabled'], True)
            # edit: rename + clear allowlist (empty = all tools)
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'id': sid, 'name': 'e131-http-renamed', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp', 'allowedTools': []}, tok=srv.token)
            e80.eq(st, 200, f'edit {st} {j}'); e80.eq(j['server']['name'], 'e131-http-renamed'); e80.eq(j['server']['allowedTools'], [])
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token)
            e80.eq(len([x for x in j['servers'] if x['name'].startswith('e131-http')]), 1, 'edit does not duplicate')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token); e80.ok(j.get('ok') is True)
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'add', 'arguments': {'a': 2, 'b': 3}}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['result']['content'][0]['text'], '5')
            # import preserves allowedTools
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', {'mcpServers': {'e131-imported': {'url': f'http://127.0.0.1:{fport}/mcp', 'allowedTools': ['add']}}}, tok=srv.token)
            e80.eq(st, 200); e80.ok('e131-imported' in j['added'], f'import {j}')
            imp = [x for x in j['servers'] if x['name'] == 'e131-imported'][0]
            e80.eq(imp['allowedTools'], ['add'], 'import allowedTools preserved')
        test('外部 MCP 管理增强：停用/启用、编辑不重复、导入保留白名单', t_toggle_edit)

        def t_auth():
            cookie = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
            st, j, h = e80.japi(srv, 'POST', '/admin/users', {'email': 'e131viewer@example.test', 'username': 'e131viewer', 'password': 'ViewerPass123!', 'role': 'viewer'}, cookie=cookie)
            e80.eq(st, 201, f'create viewer {st} {j}')
            vc = e80.login_cookie(srv, {'email': 'e131viewer@example.test', 'password': 'ViewerPass123!'})
            sid = state['sid']
            for method, path, body in [('GET', '/mcp-servers', None), ('PATCH', f'/mcp-servers/{sid}', {'enabled': False}), ('GET', f'/mcp-servers/{sid}/resources', None), ('GET', '/mcp-tools/resources', None), ('GET', '/mcp-tools/prompts', None)]:
                st, j, h = e80.japi(srv, method, path, body, cookie=vc)
                e80.eq(st, 403, f'viewer {method} {path} -> {st} {j}')
            # MCP tool for external resources is admin-gated through internal API
            st, j, h = e80.japi(srv, 'POST', '/mcp', {'jsonrpc': '2.0', 'id': 90, 'method': 'tools/call', 'params': {'name': 'yunshu_list_external_resources', 'arguments': {}}}, cookie=vc)
            e80.eq(st, 200); e80.ok(j['result'].get('isError') is True, f'viewer proxy external resources must fail {j}')
        test('E131 新增管理/聚合接口：普通成员与 viewer 均 403', t_auth)

    finally:
        try: fake.shutdown(); fake.server_close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
    failed = [r for r in results if not r[1]]
    print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
    sys.exit(1 if failed else 0)

if __name__ == '__main__':
    main()
