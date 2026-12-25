#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E130：云枢 MCP 支持验收（服务端 HTTP/stdio + 外部 MCP 客户端 HTTP/stdio + 鉴权边界）。"""
import importlib.util, json, os, socket, subprocess, sys, threading, time, urllib.error, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)

def mcp_rpc(base, token, method, params=None, rid=1, extra_headers=None, raise_http=False):
    msg = {'jsonrpc': '2.0', 'id': rid, 'method': method}
    if params is not None: msg['params'] = params
    headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
    if extra_headers: headers.update(extra_headers)
    req = urllib.request.Request(base + '/mcp', data=json.dumps(msg).encode('utf-8'), headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(); return r.status, dict(r.headers), json.loads(raw.decode('utf-8') or 'null')
    except urllib.error.HTTPError as e:
        raw = e.read()
        try: body = json.loads(raw.decode('utf-8'))
        except Exception: body = raw.decode('utf-8', 'replace')
        if raise_http: raise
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

class FakeHttpMcp(BaseHTTPRequestHandler):
    calls = []
    def log_message(self, *a): pass
    def _send(self, code, obj=None, sid=None):
        raw = b'' if obj is None else json.dumps(obj).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(raw)))
        if sid: self.send_header('Mcp-Session-Id', sid)
        self.end_headers()
        if raw: self.wfile.write(raw)
    def do_DELETE(self): self._send(204)
    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); raw = self.rfile.read(n) or b'{}'
        try: m = json.loads(raw)
        except Exception: return self._send(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'bad json'}})
        method = m.get('method'); mid = m.get('id')
        if method == 'initialize':
            e80.ok('fake-mcp' in self.path, f'http fake path {self.path}')
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'fake-http-mcp', 'version': '1.0'}}}, sid='fake-session-1')
        if method == 'notifications/initialized':
            e80.eq(self.headers.get('Mcp-Session-Id'), 'fake-session-1', 'initialize 后的 session 头应回传')
            return self._send(202, None)
        if method == 'tools/list':
            e80.eq(self.headers.get('Mcp-Session-Id'), 'fake-session-1', 'tools/list 应携带 session 头')
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': [{'name': 'echo', 'description': 'Echo text', 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string'}}}}, {'name': 'add', 'description': 'Add two numbers', 'inputSchema': {'type': 'object', 'properties': {'a': {'type': 'number'}, 'b': {'type': 'number'}}}}]}})
        if method == 'tools/call':
            params = m.get('params') or {}; name = params.get('name'); args = params.get('arguments') or {}
            FakeHttpMcp.calls.append((name, args, self.headers.get('X-Test-Header')))
            if name == 'echo': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'ECHO:' + str(args.get('text', ''))}]}})
            if name == 'add': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': str((args.get('a') or 0) + (args.get('b') or 0))}]}})
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'unknown tool'}], 'isError': True}})
        if mid is None: return self._send(202, None)
        return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'not found'}})

STDIO_FAKE = r'''
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line: continue
    m = json.loads(line)
    mid = m.get('id'); method = m.get('method')
    if mid is None: continue
    if method == 'initialize':
        out = {'protocolVersion':'2025-06-18','capabilities':{'tools':{}},'serverInfo':{'name':'fake-stdio-mcp','version':'1.0'}}
    elif method == 'tools/list':
        out = {'tools':[{'name':'shout','description':'Uppercase text','inputSchema':{'type':'object','properties':{'text':{'type':'string'}}}}]}
    elif method == 'tools/call':
        p = m.get('params') or {}; a = p.get('arguments') or {}
        out = {'content':[{'type':'text','text':('SHOUT:' + str(a.get('text','')).upper())}]}
    else:
        sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':mid,'error':{'code':-32601,'message':'not found'}})+'\n'); sys.stdout.flush(); continue
    sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':mid,'result':out})+'\n'); sys.stdout.flush()
'''

def run_stdio_bridge(base, token, requests):
    script = ROOT / 'mcp.js'
    env = dict(os.environ, YUNSHU_URL=base, YUNSHU_TOKEN=token)
    p = subprocess.Popen(['node', str(script), '--url', base, '--token', token], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(ROOT), env=env)
    payload = ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in requests)
    out, err = p.communicate(payload.encode('utf-8'), timeout=30)
    lines = [json.loads(x) for x in out.decode('utf-8').splitlines() if x.strip()]
    return p.returncode, lines, err.decode('utf-8', 'replace')

def main():
    results = []
    def test(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
            import traceback; traceback.print_exc(limit=6)

    srv = e80.Server(prefix='e130', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
    fake_http = ThreadingHTTPServer(('127.0.0.1', free_port()), FakeHttpMcp)
    fake_port = fake_http.server_address[1]
    th = threading.Thread(target=fake_http.serve_forever, daemon=True); th.start()
    state = {}
    try:
        def t_info():
            st, j, h = e80.japi(srv, 'GET', '/mcp/info', tok=srv.token)
            e80.eq(st, 200, f'/mcp/info {st} {j}')
            e80.eq(j.get('endpoint'), '/mcp'); e80.eq(j.get('transport'), 'streamable-http')
            e80.ok(j.get('toolCount', 0) >= 25, f'toolCount {j.get("toolCount")}')
            names = [x['name'] for x in j.get('tools', [])]
            for need in ['yunshu_list_files', 'yunshu_read_file', 'yunshu_write_file', 'yunshu_create_share', 'yunshu_admin_audit', 'yunshu_call_external_tool', 'yunshu_api_request']:
                e80.ok(need in names, f'missing tool {need}')
            rec = [x for x in j['tools'] if x['name'] == 'yunshu_read_file'][0]
            e80.ok('name' in rec['inputSchema']['properties'], 'read_file 支持 name')
        test('MCP /info 暴露端点、协议与完整工具清单', t_info)

        def t_init_tools():
            st, h, j = mcp_rpc(srv.base, srv.token, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'e130-test', 'version': '1'}}, 1)
            e80.eq(st, 200, f'initialize {st} {j}')
            r = j['result']; e80.eq(r['protocolVersion'], '2025-06-18'); e80.eq(r['serverInfo']['name'], 'yunshu-drive')
            e80.ok(r['capabilities']['tools'] and r['capabilities']['resources'], 'capabilities')
            e80.ok(h.get('Mcp-Session-Id'), 'initialize 应返回 Mcp-Session-Id')
            # notification → 202 and empty body
            req = urllib.request.Request(srv.base + '/mcp', data=json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}).encode(), headers={'Authorization': 'Bearer ' + srv.token, 'Content-Type': 'application/json'}, method='POST')
            with urllib.request.urlopen(req, timeout=10) as rr: e80.eq(rr.status, 202, 'notification 应 202'); e80.eq(rr.read(), b'', 'notification body empty')
            st, h, j = mcp_rpc(srv.base, srv.token, 'tools/list', {}, 2)
            e80.eq(st, 200); tools = j['result']['tools']; e80.ok(len(tools) == len(set(t['name'] for t in tools)), '工具名去重')
            e80.ok(all('inputSchema' in t and t['inputSchema'].get('type') == 'object' for t in tools), 'inputSchema object')
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/list', {}, 3)
            e80.eq(st, 200); e80.ok(isinstance(j['result']['resources'], list), 'resources list')
            st, h, j = mcp_rpc(srv.base, srv.token, 'prompts/list', {}, 4)
            e80.eq(st, 200); e80.ok(any(p['name'] == 'summarize_file' for p in j['result']['prompts']), 'prompts')
            st, h, j = mcp_rpc(srv.base, srv.token, 'ping', {}, 5); e80.eq(st, 200); e80.eq(j['result'], {})
            st, h, j = mcp_rpc(srv.base, srv.token, 'no/such', {}, 6); e80.eq(j['error']['code'], -32601)
            st, h, j = mcp_rpc(srv.base, srv.token, 'tools/call', {'name': 'nope', 'arguments': {}}, 7); e80.eq(j['error']['code'], -32602)
            # GET /mcp 405, DELETE 204
            try:
                urllib.request.urlopen(urllib.request.Request(srv.base + '/mcp', headers={'Authorization': 'Bearer ' + srv.token}), timeout=5); raise AssertionError('GET /mcp 应 405')
            except urllib.error.HTTPError as e: e80.eq(e.code, 405, 'GET /mcp')
            req = urllib.request.Request(srv.base + '/mcp', headers={'Authorization': 'Bearer ' + srv.token}, method='DELETE')
            with urllib.request.urlopen(req, timeout=5) as rr: e80.eq(rr.status, 204, 'DELETE /mcp')
            # parse error
            req = urllib.request.Request(srv.base + '/mcp', data=b'{bad', headers={'Authorization': 'Bearer ' + srv.token, 'Content-Type': 'application/json'}, method='POST')
            try: urllib.request.urlopen(req, timeout=5); raise AssertionError('parse error 应 400')
            except urllib.error.HTTPError as e:
                e80.eq(e.code, 400); jb = json.loads(e.read()); e80.eq(jb['error']['code'], -32700)
        test('MCP initialize / tools / resources / prompts / 错误码', t_init_tools)

        def t_file_roundtrip():
            w = tool_json(call_tool(srv.base, srv.token, 'yunshu_write_file', {'name': 'mcp-note.md', 'content': '# 云枢 MCP\n中文正文 line2\n'}, 10))
            fid = w['item']['id']; state['fid'] = fid
            e80.eq(w['uploadedBytes'], len('# 云枢 MCP\n中文正文 line2\n'.encode()), 'uploadedBytes')
            r = call_tool(srv.base, srv.token, 'yunshu_read_file', {'id': fid}, 11)
            e80.ok(not r.get('isError')); e80.eq(r['content'][0]['text'], '# 云枢 MCP\n中文正文 line2\n', 'read content by id')
            r2 = call_tool(srv.base, srv.token, 'yunshu_read_file', {'name': 'mcp-note.md'}, 12)
            e80.eq(r2['content'][0]['text'], '# 云枢 MCP\n中文正文 line2\n', 'read content by name')
            r3 = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_files', {}, 13))
            e80.ok(any(x['id'] == fid for x in r3['items']), 'list contains file')
            r4 = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_file', {'id': fid}, 14)); e80.eq(r4['name'], 'mcp-note.md')
            # overwrite by id
            w2 = tool_json(call_tool(srv.base, srv.token, 'yunshu_write_file', {'id': fid, 'content': 'v2 body'}, 15))
            e80.eq(w2['uploadedBytes'], 7); e80.eq(w2['item']['size'], 7)
            r5 = call_tool(srv.base, srv.token, 'yunshu_read_file', {'id': fid}, 16); e80.eq(r5['content'][0]['text'], 'v2 body')
            # binary base64 roundtrip
            import base64
            raw = bytes(range(256)) * 4
            wb = tool_json(call_tool(srv.base, srv.token, 'yunshu_write_file', {'name': 'mcp-bin.dat', 'content': base64.b64encode(raw).decode(), 'encoding': 'base64', 'mime': 'application/octet-stream'}, 17))
            state['binid'] = wb['item']['id']
            rb = tool_json(call_tool(srv.base, srv.token, 'yunshu_read_file', {'id': state['binid'], 'encoding': 'base64'}, 18))
            e80.eq(base64.b64decode(rb['content']), raw, 'binary roundtrip')
            e80.eq(rb['encoding'], 'base64'); e80.ok(rb['size'] == len(raw), 'binary size')
            # resources read
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/list', {}, 19)
            uris = [x['uri'] for x in j['result']['resources']]
            e80.ok(('yunshu://file/' + fid) in uris, '资源列表包含新文件')
            st, h, j = mcp_rpc(srv.base, srv.token, 'resources/read', {'uri': 'yunshu://file/' + fid}, 20)
            e80.eq(st, 200); e80.eq(j['result']['contents'][0]['text'], 'v2 body', 'resources/read text')
            # versions after overwrite
            ver = tool_json(call_tool(srv.base, srv.token, 'yunshu_file_versions', {'id': fid}, 21))
            e80.ok(isinstance(ver.get('versions'), list) and len(ver['versions']) >= 1, f'versions {ver}')
            # search + ai + storage
            sr = tool_json(call_tool(srv.base, srv.token, 'yunshu_search_files', {'query': 'v2'}, 22))
            e80.ok('results' in sr, f'search {sr}')
            ov = tool_json(call_tool(srv.base, srv.token, 'yunshu_storage_overview', {}, 23)); e80.ok('overview' in ov and 'me' in ov, 'storage overview')
        test('MCP 文件写入/读取/覆盖/二进制/版本/资源/搜索', t_file_roundtrip)

        def t_folder_batch_share():
            fid = state['fid']
            folder = tool_json(call_tool(srv.base, srv.token, 'yunshu_create_folder', {'name': 'MCP 文件夹'}, 30)); state['folder'] = folder['id']
            mv = tool_json(call_tool(srv.base, srv.token, 'yunshu_move_items', {'ids': [fid], 'parent': folder['id']}, 31))
            e80.ok(mv is not None, 'move result')
            gf = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_file', {'id': fid}, 32)); e80.eq(gf['parent'], folder['id'], 'moved parent')
            rn = tool_json(call_tool(srv.base, srv.token, 'yunshu_rename_item', {'id': fid, 'name': 'renamed-note.md'}, 33))
            e80.ok(rn is not None, 'rename result')
            gf2 = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_file', {'id': fid}, 34)); e80.eq(gf2['name'], 'renamed-note.md')
            tool_json(call_tool(srv.base, srv.token, 'yunshu_star_items', {'ids': [fid], 'star': True}, 35))
            gf3 = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_file', {'id': fid}, 36)); e80.ok(gf3.get('star') is True, 'starred')
            # share
            sh = tool_json(call_tool(srv.base, srv.token, 'yunshu_create_share', {'ids': [fid], 'perm': 'download', 'expiry_days': 3, 'code': 'MCP1'}, 37))
            slug = sh['share']['slug']; state['share'] = slug
            e80.ok(slug and sh['path'].startswith('/s/' + slug), f'share path {sh}')
            e80.eq(sh['share']['code'], 'MCP1')
            sl = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_shares', {}, 38)); e80.ok(any(x['slug'] == slug for x in sl), 'share listed')
            sg = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_share', {'slug': slug}, 39)); e80.eq(sg['share']['slug'], slug)
            # public share works with code
            st, j, h = e80.japi(srv, 'GET', f'/s/{slug}?code=MCP1', base=srv.base)
            e80.eq(st, 200, f'public share {st} {j}')
            # trash / restore / permanent delete confirmation
            tool_json(call_tool(srv.base, srv.token, 'yunshu_trash_items', {'ids': [state['binid']]}, 40))
            gf4 = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_file', {'id': state['binid']}, 41)); e80.ok(gf4.get('trashed') is True, 'trashed')
            tool_json(call_tool(srv.base, srv.token, 'yunshu_restore_items', {'ids': [state['binid']]}, 42))
            gf5 = tool_json(call_tool(srv.base, srv.token, 'yunshu_get_file', {'id': state['binid']}, 43)); e80.ok(not gf5.get('trashed'), 'restored')
            bad = call_tool(srv.base, srv.token, 'yunshu_delete_items', {'ids': [state['binid']], 'confirm': False}, 44)
            e80.ok(bad.get('isError') is True and 'confirm' in bad['content'][0]['text'], 'confirm required')
            okd = tool_json(call_tool(srv.base, srv.token, 'yunshu_delete_items', {'ids': [state['binid']], 'confirm': True}, 45)); e80.ok(okd is not None, 'deleted')
            badsh = call_tool(srv.base, srv.token, 'yunshu_delete_share', {'slug': slug}, 46); e80.ok(not badsh.get('isError'), 'delete share')
            sl2 = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_shares', {}, 47)); e80.ok(not any(x['slug'] == slug for x in sl2), 'share gone')
        test('MCP 文件夹/移动/重命名/收藏/分享/回收站/永久删除', t_folder_batch_share)

        def t_admin_and_generic():
            st = tool_json(call_tool(srv.base, srv.token, 'yunshu_admin_stats', {}, 50)); e80.ok(isinstance(st, dict), 'admin stats')
            us = tool_json(call_tool(srv.base, srv.token, 'yunshu_admin_users', {}, 51)); e80.ok(isinstance(us.get('users'), list) and us.get('roles') == ['admin', 'editor', 'viewer'], f'admin users {us}')
            au = tool_json(call_tool(srv.base, srv.token, 'yunshu_admin_audit', {'limit': 10}, 52)); e80.ok('entries' in au, 'audit entries')
            dl = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_downloads', {}, 53)); e80.ok(isinstance(dl, (dict, list)), 'downloads')
            gp = tool_json(call_tool(srv.base, srv.token, 'yunshu_api_request', {'method': 'GET', 'path': '/admin/spaces'}, 54)); e80.eq(gp['status'], 200); e80.ok('spaces' in gp['data'], 'api_request spaces')
            blocked = call_tool(srv.base, srv.token, 'yunshu_api_request', {'method': 'GET', 'path': '/mcp/info'}, 55); e80.ok(blocked.get('isError') is True, 'blocked /mcp recursion')
            blocked2 = call_tool(srv.base, srv.token, 'yunshu_api_request', {'method': 'POST', 'path': '/auth/login', 'body': {}}, 56); e80.ok(blocked2.get('isError') is True, 'blocked /auth')
        test('MCP 管理员工具与通用 API 逃生舱边界', t_admin_and_generic)

        def t_session_and_token_scope():
            cookie = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
            # session cookie with same-origin Origin
            st, j, h = e80.japi(srv, 'POST', '/mcp', {'jsonrpc': '2.0', 'id': 60, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'cookie-test', 'version': '1'}}}, cookie=cookie)
            e80.eq(st, 200, f'cookie initialize {st} {j}')
            e80.eq(j['result']['serverInfo']['name'], 'yunshu-drive')
            st, j, h = e80.japi(srv, 'POST', '/mcp', {'jsonrpc': '2.0', 'id': 61, 'method': 'tools/call', 'params': {'name': 'yunshu_list_files', 'arguments': {}}}, cookie=cookie)
            e80.eq(st, 200); e80.ok(not j['result'].get('isError'), f'cookie list files {j}')
            # without Origin cookie should hit CSRF and be rejected
            st, j, h = e80.japi(srv, 'POST', '/mcp', {'jsonrpc': '2.0', 'id': 62, 'method': 'ping'}, cookie=cookie, origin='')
            e80.eq(st, 403, f'cookie no origin should 403: {st} {j}')
            # create read-only app token
            st, j, h = e80.japi(srv, 'POST', '/tokens', {'name': 'mcp-ro', 'scopes': ['read']}, cookie=cookie)
            e80.eq(st, 201, f'token create {st} {j}')
            secret = j.get('secret') or j.get('token')
            e80.ok(secret, f'secret missing {j}')
            st, h, jj = mcp_rpc(srv.base, secret, 'tools/call', {'name': 'yunshu_list_files', 'arguments': {}}, 63)
            e80.eq(st, 200, f'app token read mcp {st} {jj}'); e80.ok(not jj['result'].get('isError'), f'read tool allowed for read token: {jj}')
            st, h, jj = mcp_rpc(srv.base, secret, 'tools/call', {'name': 'yunshu_write_file', 'arguments': {'name': 'ro.txt', 'content': 'no'}}, 64)
            e80.eq(st, 200); e80.ok(jj['result'].get('isError') is True, f'write should fail for read token: {jj}')
            st, h, jj = mcp_rpc(srv.base, secret, 'tools/call', {'name': 'yunshu_admin_users', 'arguments': {}}, 65)
            e80.eq(st, 200); e80.ok(jj['result'].get('isError') is True, 'admin tool should fail for app token')
            state['ro_token'] = secret
        test('MCP 登录会话 CSRF 与只读应用令牌边界', t_session_and_token_scope)

        def t_stdio_bridge():
            reqs = [
                {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'stdio-test', 'version': '1'}}},
                {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}},
                {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'yunshu_read_file', 'arguments': {'name': 'renamed-note.md'}}},
                {'jsonrpc': '2.0', 'id': 4, 'method': 'tools/call', 'params': {'name': 'yunshu_write_file', 'arguments': {'name': 'stdio.txt', 'content': 'from stdio bridge'}}},
            ]
            rc, lines, err = run_stdio_bridge(srv.base, srv.token, reqs)
            e80.eq(rc, 0, f'stdio exit {rc} {err}')
            by = {x.get('id'): x for x in lines if isinstance(x, dict)}
            e80.ok(by[1]['result']['serverInfo']['name'] == 'yunshu-drive', f'stdio init {by.get(1)}')
            e80.ok(len(by[2]['result']['tools']) >= 25, 'stdio tools')
            e80.eq(by[3]['result']['content'][0]['text'], 'v2 body', 'stdio read')
            e80.ok(not by[4]['result'].get('isError'), f'stdio write {by.get(4)}')
            # missing token exits non-zero with helpful stderr
            p = subprocess.run(['node', str(ROOT / 'mcp.js'), '--url', srv.base], input=b'', capture_output=True, timeout=10, env={k: v for k, v in os.environ.items() if k not in ('YUNSHU_TOKEN', 'YUNSHU_URL')})
            e80.ok(p.returncode != 0 and '令牌' in p.stderr.decode('utf-8', 'replace'), f'missing token stderr {p.returncode} {p.stderr!r}')
        test('stdio MCP 服务端桥接（node mcp.js）', t_stdio_bridge)

        def t_client_http():
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'fake-http', 'transport': 'http', 'url': f'http://127.0.0.1:{fake_port}/fake-mcp', 'headers': {'X-Test-Header': 'hello-mcp'}}, tok=srv.token)
            e80.eq(st, 200, f'create mcp server {st} {j}'); sid = j['server']['id']; state['fake_http_id'] = sid
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token); e80.ok(any(x['id'] == sid for x in j['servers']), 'server listed')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok') is True, f'test fail {j}'); e80.eq(j['serverInfo']['name'], 'fake-http-mcp'); e80.eq(j['protocolVersion'], '2025-06-18')
            e80.eq(sorted(t['name'] for t in j['tools']), ['add', 'echo']); e80.eq(j['server']['lastStatus'], 'ok'); e80.eq(j['server']['toolCount'], 2)
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{sid}/tools', tok=srv.token)
            e80.eq(st, 200); e80.eq(sorted(t['name'] for t in j['tools']), ['add', 'echo'])
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'echo', 'arguments': {'text': '云枢'}}, tok=srv.token)
            e80.eq(st, 200, f'call fail {st} {j}'); e80.ok(j.get('ok') is True, f'call ok {j}')
            e80.eq(j['result']['content'][0]['text'], 'ECHO:云枢')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'add', 'arguments': {'a': 2, 'b': 5}}, tok=srv.token)
            e80.eq(j['result']['content'][0]['text'], '7')
            e80.ok(any(c[0] == 'echo' and c[2] == 'hello-mcp' for c in FakeHttpMcp.calls), f'header forwarded {FakeHttpMcp.calls}')
            # aggregate
            st, j, h = e80.japi(srv, 'GET', '/mcp-tools', tok=srv.token); e80.eq(st, 200); e80.ok(j['totalTools'] >= 2, f'mcp-tools {j}')
            # MCP server can list / call external tool through tools/call
            ext = tool_json(call_tool(srv.base, srv.token, 'yunshu_list_external_tools', {}, 70)); e80.ok(any(s['id'] == sid and s['ok'] for s in ext['servers']), 'external tools via MCP')
            extc = tool_json(call_tool(srv.base, srv.token, 'yunshu_call_external_tool', {'server_id': sid, 'tool': 'echo', 'arguments': {'text': 'via-mcp'}}, 71))
            e80.eq(extc['ok'], True); e80.eq(extc['result']['content'][0]['text'], 'ECHO:via-mcp')
            # error case unreachable server
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'bad-http', 'transport': 'http', 'url': f'http://127.0.0.1:{free_port()}/x'}, tok=srv.token)
            e80.eq(st, 200); bid = j['server']['id']
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{bid}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok') is False and j.get('error'), f'bad server test {j}'); e80.eq(j['server']['lastStatus'], 'error'); e80.ok(j['server']['lastError'])
            # import claude style
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', {'mcpServers': {'imported-http': {'url': f'http://127.0.0.1:{fake_port}/fake-mcp'}}}, tok=srv.token)
            e80.eq(st, 200); e80.ok('imported-http' in j['added'], f'import {j}')
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', {'mcpServers': {'imported-http': {'url': f'http://127.0.0.1:{fake_port}/fake-mcp'}}}, tok=srv.token)
            e80.ok('imported-http' in j['skipped'], 'import duplicate skipped')
        test('外部 MCP 客户端（HTTP 传输、会话头、导入、聚合、工具调用）', t_client_http)

        def t_client_stdio():
            fake = srv.tmp / 'fake_stdio_mcp.py'; fake.parent.mkdir(parents=True, exist_ok=True); fake.write_text(STDIO_FAKE, encoding='utf-8')
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'fake-stdio', 'transport': 'stdio', 'command': sys.executable, 'args': [str(fake)], 'env': {'FAKE_MODE': '1'}}, tok=srv.token)
            e80.eq(st, 200, f'create stdio {st} {j}'); sid = j['server']['id']
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok') is True, f'stdio test fail {j}'); e80.eq(j['serverInfo']['name'], 'fake-stdio-mcp'); e80.eq([t['name'] for t in j['tools']], ['shout'])
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/call', {'tool': 'shout', 'arguments': {'text': 'yunshu mcp'}}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['result']['content'][0]['text'], 'SHOUT:YUNSHU MCP')
            st, j, h = e80.japi(srv, 'DELETE', f'/mcp-servers/{sid}', tok=srv.token); e80.eq(st, 200); e80.ok(j.get('ok'))
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers', tok=srv.token); e80.ok(not any(x['id'] == sid for x in j['servers']), 'deleted')
        test('外部 MCP 客户端（stdio 子进程、工具调用、删除）', t_client_stdio)

        def t_auth_errors():
            # unauthenticated
            req = urllib.request.Request(srv.base + '/mcp', data=b'{}', headers={'Content-Type': 'application/json'}, method='POST')
            try: urllib.request.urlopen(req, timeout=5); raise AssertionError('unauth should 401')
            except urllib.error.HTTPError as e: e80.eq(e.code, 401)
            # non-admin member cannot manage mcp servers; viewer cannot read via mcp
            cookie = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
            st, j, h = e80.japi(srv, 'POST', '/admin/users', {'email': 'viewer@example.test', 'username': 'viewer1', 'password': 'ViewerPass123!', 'role': 'viewer'}, cookie=cookie)
            e80.eq(st, 201, f'create viewer {st} {j}')
            vcookie = e80.login_cookie(srv, {'email': 'viewer@example.test', 'password': 'ViewerPass123!'})
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers', cookie=vcookie); e80.eq(st, 403, 'viewer manage mcp servers forbidden')
            st, j, h = e80.japi(srv, 'POST', '/mcp', {'jsonrpc': '2.0', 'id': 80, 'method': 'tools/call', 'params': {'name': 'yunshu_list_files', 'arguments': {}}}, cookie=vcookie)
            e80.eq(st, 200, f'viewer read via mcp {st} {j}'); e80.ok(not j['result'].get('isError'), f'viewer read allowed {j}')  # POST /mcp 豁免只读角色，内部 GET 读取允许
            st, j, h = e80.japi(srv, 'POST', '/mcp', {'jsonrpc': '2.0', 'id': 81, 'method': 'tools/call', 'params': {'name': 'yunshu_create_folder', 'arguments': {'name': 'should-not'}}}, cookie=vcookie)
            e80.eq(st, 200); e80.ok(j['result'].get('isError') is True, f'viewer write should fail {j}')
            # app token cannot manage mcp-servers
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers', tok=state['ro_token']); e80.eq(st, 403, 'app token manage forbidden')
            # public mode not exposed
        test('MCP 鉴权：未登录 401、普通成员只读、viewer 写失败、应用令牌不能管理', t_auth_errors)

    finally:
        try: fake_http.shutdown(); fake_http.server_close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
    failed = [r for r in results if not r[1]]
    print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
    if failed:
        for n, _, e in failed: print('FAILED:', n, '::', e)
        sys.exit(1)

if __name__ == '__main__':
    main()