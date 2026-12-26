#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E138 后端：MCP 调用预设 CRUD、校验/权限/上限、保留与持久化、搜索、调用历史预设标注；导出不携带预设。"""
import importlib.util, json, sys, threading, time
from urllib.parse import quote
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

    srv = e80.Server(prefix='e138', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), e133.FakeMcpE133)
    fport = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    state = {}
    try:
        def t_setup():
            admin_cookie = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
            state['viewer'] = e80.create_member(srv, admin_cookie, 'preset-viewer@example.test', 'viewer', 'ViewerPass123!')
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'name': 'e138-alpha', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'timeoutMs': 12000, 'allowedTools': ['echo'],
            }, tok=srv.token)
            e80.eq(st, 200, f'create alpha {st} {j}'); state['alpha'] = j['server']['id']
            e80.eq(j['server'].get('toolPresets'), [], 'new server toolPresets empty')
            e80.eq(j['server'].get('toolPresetCount'), 0, 'new server toolPresetCount 0')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{state["alpha"]}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f'test alpha {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/presets', tok=srv.token)
            e80.eq(st, 200, f'list presets {st} {j}'); e80.eq(j.get('presets'), [], 'initial presets []')
            e80.eq(j.get('count'), 0, 'initial count 0'); e80.eq(j['server'].get('toolPresets'), [], 'list includes server view')
            state['p1'] = None
        test('准备：创建只允许 echo 的外部服务器并连接成功，初始预设为空', t_setup)

        def t_auth_and_validation():
            url = f'/mcp-servers/{state["alpha"]}/presets'
            st, j, h = e80.japi(srv, 'GET', url); e80.eq(st, 401, f'unauth GET {st}')
            st, j, h = e80.japi(srv, 'POST', url, {'name': 'noauth', 'tool': 'echo', 'args': {}}); e80.eq(st, 401, f'unauth POST {st}')
            st, j, h = e80.japi(srv, 'POST', url, {'name': 'viewer', 'tool': 'echo', 'args': {}}, cookie=state['viewer'])
            e80.eq(st, 403, f'viewer POST forbidden {st} {j}')
            st, j, h = e80.japi(srv, 'GET', url, cookie=state['viewer']); e80.eq(st, 403, f'viewer GET forbidden {st}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers/nope-e138/presets', tok=srv.token)
            e80.eq(st, 404, f'missing server GET {st}'); e80.eq(j.get('code'), 'MCP_SERVER_NOT_FOUND')
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/nope-e138/presets', {'name': 'x', 'tool': 'echo', 'args': {}}, tok=srv.token)
            e80.eq(st, 404, f'missing server POST {st}'); e80.eq(j.get('code'), 'MCP_SERVER_NOT_FOUND')
            bad = [
                ({'name': '', 'tool': 'echo', 'args': {}}, 'MCP_PRESET_INVALID'),
                ({'name': '   ', 'tool': 'echo', 'args': {}}, 'MCP_PRESET_INVALID'),
                ({'name': 'x' * 61, 'tool': 'echo', 'args': {}}, 'MCP_PRESET_INVALID'),
                ({'name': 'ok', 'tool': '', 'args': {}}, 'MCP_PRESET_INVALID'),
                ({'name': 'ok', 'tool': 'echo', 'args': [1, 2]}, 'MCP_PRESET_INVALID'),
                ({'name': 'ok', 'tool': 'echo', 'args': 'oops'}, 'MCP_PRESET_INVALID'),
                ({'name': 'ok', 'tool': 'echo', 'args': {'text': 'x' * 70000}}, 'MCP_PRESET_INVALID'),
            ]
            for body, code in bad:
                st, j, h = e80.japi(srv, 'POST', url, body, tok=srv.token)
                e80.eq(st, 400, f'invalid {str(body)[:40]} -> {st} {j}'); e80.eq(j.get('code'), code, f'invalid code {j}')
            st, j, h = e80.japi(srv, 'POST', url, {'name': 'blocked', 'tool': 'add', 'args': {'a': 1}}, tok=srv.token)
            e80.eq(st, 403, f'disallowed tool save {st} {j}'); e80.eq(j.get('code'), 'MCP_TOOL_NOT_ALLOWED')
            st, j, h = e80.japi(srv, 'GET', url, tok=srv.token); e80.eq(j.get('count'), 0, 'no invalid preset stored')
        test('权限与校验：未认证 401 / 普通成员 403 / 缺服务器 404 / 非法名与 args 400 / 白名单外工具 403', t_auth_and_validation)

        def t_crud():
            url = f'/mcp-servers/{state["alpha"]}/presets'
            st, j, h = e80.japi(srv, 'POST', url, {'name': '  E138   每日摘要  ', 'tool': 'echo', 'args': {'text': '每日摘要 E138'}}, tok=srv.token)
            e80.eq(st, 200, f'create p1 {st} {j}'); e80.eq(j.get('ok'), True); e80.eq(j.get('created'), True)
            p1 = j.get('preset') or {}; state['p1'] = p1.get('id')
            e80.ok(str(p1.get('id', '')).startswith('mcp_p_'), f'id prefix {p1.get("id")}')
            e80.eq(p1.get('name'), 'E138 每日摘要', 'name whitespace normalized'); e80.eq(p1.get('tool'), 'echo')
            e80.eq(p1.get('args'), {'text': '每日摘要 E138'}, 'args stored'); e80.ok(p1.get('createdAt') and p1.get('updatedAt'), 'timestamps')
            e80.eq(j.get('count'), 1, 'count 1'); e80.eq(j.get('presets')[0].get('id'), state['p1'])
            e80.eq(j['server'].get('toolPresetCount'), 1, 'server view count 1')
            # 第二个
            time.sleep(0.02)
            st, j, h = e80.japi(srv, 'POST', url, {'name': 'Echo 备用', 'tool': 'echo', 'args': {'text': '备用'}}, tok=srv.token)
            e80.eq(st, 200, f'create p2 {st} {j}'); e80.eq(j.get('created'), True); state['p2'] = j['preset']['id']
            e80.eq(j.get('count'), 2, 'count 2')
            # 重名（不区分大小写、忽略两侧空白）
            st, j, h = e80.japi(srv, 'POST', url, {'name': 'e138 每日摘要', 'tool': 'echo', 'args': {}}, tok=srv.token)
            e80.eq(st, 409, f'duplicate name {st} {j}'); e80.eq(j.get('code'), 'MCP_PRESET_NAME_TAKEN')
            # 按 id 更新（保留 id/createdAt，替换 name/tool/args）
            time.sleep(0.02)
            st, j, h = e80.japi(srv, 'POST', url, {'id': state['p1'], 'name': 'E138 唯一预设', 'tool': 'echo', 'args': {'text': 'updated E138'}}, tok=srv.token)
            e80.eq(st, 200, f'update p1 {st} {j}'); e80.eq(j.get('created'), False, 'update created=false')
            up = j.get('preset') or {}; e80.eq(up.get('id'), state['p1'], 'update keeps id'); e80.eq(up.get('name'), 'E138 唯一预设')
            e80.eq(up.get('args'), {'text': 'updated E138'}); e80.eq(up.get('createdAt'), p1.get('createdAt'), 'createdAt kept')
            e80.ok(up.get('updatedAt', '') >= p1.get('updatedAt', ''), 'updatedAt moved'); e80.eq(j.get('count'), 2, 'update does not add')
            # 更新不存在 id
            st, j, h = e80.japi(srv, 'POST', url, {'id': 'mcp_p_nope', 'name': 'nope', 'tool': 'echo', 'args': {}}, tok=srv.token)
            e80.eq(st, 404, f'update missing id {st} {j}'); e80.eq(j.get('code'), 'MCP_PRESET_NOT_FOUND')
            # GET 列表顺序与字段
            st, j, h = e80.japi(srv, 'GET', url, tok=srv.token)
            e80.eq(st, 200); e80.eq(j.get('count'), 2); e80.eq([x['id'] for x in j['presets']], [state['p1'], state['p2']], 'presets stable order')
            e80.eq(j.get('server', {}).get('toolPresets', [])[0].get('name'), 'E138 唯一预设', 'server view carries presets')
        test('CRUD：创建规范化名称/参数、同名 409、按 id 更新保留 createdAt、未知 id 404、列表与服务器视图一致', t_crud)

        def t_preserve_persist_export():
            # 停用/启用不丢预设
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{state["alpha"]}', {'enabled': False}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['server'].get('toolPresetCount'), 2, 'toggle preserves presets')
            st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{state["alpha"]}', {'enabled': True}, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['server'].get('toolPresetCount'), 2, 're-enable preserves presets')
            # 编辑服务器配置（POST 带 id）不丢预设，但工具缓存重置
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {
                'id': state['alpha'], 'name': 'e138-alpha', 'transport': 'http', 'url': f'http://127.0.0.1:{fport}/mcp',
                'timeoutMs': 15000, 'allowedTools': ['echo', 'add'],
            }, tok=srv.token)
            e80.eq(st, 200, f'edit alpha {st} {j}'); e80.eq(j['server'].get('toolPresetCount'), 2, 'edit server preserves presets')
            e80.eq([x['name'] for x in j['server'].get('toolPresets', [])], ['E138 唯一预设', 'Echo 备用'], 'edit server preset content kept')
            e80.eq(j['server'].get('timeoutMs'), 15000, 'edit applied')
            # 重新连接让工具缓存可用于后续调用
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{state["alpha"]}/test', {}, tok=srv.token)
            e80.eq(st, 200); e80.ok(j.get('ok'), f're-test after edit {j}')
            # 持久化：直接读临时数据目录 db.json
            db = json.loads((srv.data / 'db.json').read_text(encoding='utf-8'))
            recs = (((db.get('mcpServers') or {}).get('admin')) or [])
            rec = [x for x in recs if x.get('id') == state['alpha']]
            e80.eq(len(rec), 1, 'server persisted in db.json'); e80.eq(len(rec[0].get('toolPresets') or []), 2, 'presets persisted in db.json')
            # 导出配置不携带预设（保持可被外部客户端直接使用的 mcpServers 结构）
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers/export', tok=srv.token)
            e80.eq(st, 200, f'export {st} {j}'); a = j['mcpServers']['e138-alpha']
            e80.ok('toolPresets' not in a and 'presets' not in a, f'export excludes presets keys: {list(a)}')
            # 从导出再导入（改名前缀）得到的新服务器预设为空
            exp = {'mcpServers': {'re-e138-alpha': a}}
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers/import', exp, tok=srv.token)
            e80.eq(st, 200, f'reimport {st} {j}')
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=re-e138-alpha', tok=srv.token)
            got = [x for x in j['servers'] if x['name'] == 're-e138-alpha'][0]
            e80.eq(got.get('toolPresetCount'), 0, 'imported server starts without presets'); state['reimport'] = got['id']
        test('保留与持久化：停用/启用与编辑服务器保留预设并写盘；导出配置不含预设、再导入预设为空', t_preserve_persist_export)

        def t_search_and_calls():
            # 搜索：预设名命中服务器
            st, j, h = e80.japi(srv, 'GET', '/mcp-servers?q=' + quote('唯一预设'), tok=srv.token)
            e80.eq(st, 200); ids = [x['id'] for x in j['servers']]
            e80.ok(state['alpha'] in ids and len(ids) == 1, f'search preset name matches alpha only: {ids}')
            # 调用：携带 presetId 且参数匹配（由后端只按 presetId + tool 匹配；参数一致性由前端决定）
            payload = {'tool': 'echo', 'arguments': {'text': 'updated E138'}, 'presetId': state['p1']}
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{state["alpha"]}/call', payload, tok=srv.token)
            e80.eq(st, 200, f'call with preset {st} {j}'); e80.ok(j.get('ok'), f'call ok {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls', tok=srv.token)
            e80.eq(st, 200); calls = j.get('calls') or []
            e80.ok(len(calls) >= 1, 'call recorded'); e80.eq(calls[0].get('preset'), 'E138 唯一预设', f'history preset label {calls[0]}')
            e80.eq(calls[0].get('tool'), 'echo')
            # 历史搜索 q 可命中预设名
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls?q=' + quote('唯一预设'), tok=srv.token)
            e80.eq(st, 200, f'calls search {st} {j}'); e80.eq(j.get('matched'), 1, f'calls matched preset {j}')
            e80.eq((j['calls'][0].get('preset')), 'E138 唯一预设')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls?q=' + quote('不存在-e138'), tok=srv.token)
            e80.eq(j.get('matched'), 0, 'calls search no match')
            # 历史状态筛选仍按 ok 生效
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls?status=ok', tok=srv.token)
            e80.ok(j.get('matched', 0) >= 1, 'status=ok keeps labeled call')
            # presetId 与工具不匹配或不存在：不写 preset 字段
            payload2 = {'tool': 'echo', 'arguments': {'text': 'other'}, 'presetId': state['p2']}
            # p2 也是 echo；换成不存在的 id 验证
            payload2['presetId'] = 'mcp_p_missing'
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{state["alpha"]}/call', payload2, tok=srv.token)
            e80.eq(st, 200, f'call unknown presetId {st} {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["alpha"]}/calls', tok=srv.token)
            e80.eq((j['calls'][0].get('preset') or ''), '', 'unknown presetId adds no preset label')
            # 清理后预设仍在
            st, j, h = e80.japi(srv, 'DELETE', f'/mcp-servers/{state["alpha"]}/calls', None, tok=srv.token)
            e80.eq(st, 200); e80.eq(j['server'].get('toolPresetCount'), 2, 'clear calls keeps presets')
        test('搜索与调用历史：q 命中预设；调用携带 presetId 写入 preset 标签；历史 q/status 可筛；未知 presetId 不标注；清空调用保留预设', t_search_and_calls)

        def t_delete_and_limit():
            url = f'/mcp-servers/{state["alpha"]}/presets'
            st, j, h = e80.japi(srv, 'DELETE', f'{url}/nope-e138', None, tok=srv.token)
            e80.eq(st, 404, f'delete missing preset {st} {j}'); e80.eq(j.get('code'), 'MCP_PRESET_NOT_FOUND')
            st, j, h = e80.japi(srv, 'DELETE', f'{url}/{state["p2"]}', None, tok=srv.token)
            e80.eq(st, 200, f'delete p2 {st} {j}'); e80.eq(j.get('deleted'), state['p2']); e80.eq(j.get('count'), 1)
            e80.eq([x['id'] for x in j['presets']], [state['p1']], 'remaining p1')
            e80.eq(j['server'].get('toolPresetCount'), 1, 'server view count after delete')
            st, j, h = e80.japi(srv, 'DELETE', f'{url}/{state["p2"]}', None, tok=srv.token)
            e80.eq(st, 404, f'delete twice {st}'); e80.eq(j.get('code'), 'MCP_PRESET_NOT_FOUND')
            st, j, h = e80.japi(srv, 'DELETE', '/mcp-servers/nope-e138/presets/mcp_p_x', None, tok=srv.token)
            e80.eq(st, 404, 'delete preset missing server 404'); e80.eq(j.get('code'), 'MCP_SERVER_NOT_FOUND')
            # 上限：最多 30 个（当前 1 个）
            for i in range(29):
                st, j, h = e80.japi(srv, 'POST', url, {'name': '批量预设 %02d' % i, 'tool': 'echo', 'args': {'text': 'p' + str(i)}}, tok=srv.token)
                e80.eq(st, 200, f'bulk create {i} {st} {j}')
            st, j, h = e80.japi(srv, 'GET', url, tok=srv.token); e80.eq(j.get('count'), 30, '30 presets stored')
            st, j, h = e80.japi(srv, 'POST', url, {'name': '第 31 个', 'tool': 'echo', 'args': {}}, tok=srv.token)
            e80.eq(st, 409, f'limit reached {st} {j}'); e80.eq(j.get('code'), 'MCP_PRESET_LIMIT')
            # 删除服务器后预设接口 404（数据随服务器移除）
            st, j, h = e80.japi(srv, 'DELETE', f'/mcp-servers/{state["reimport"]}', None, tok=srv.token)
            e80.eq(st, 200, f'delete reimport {st} {j}')
            st, j, h = e80.japi(srv, 'GET', f'/mcp-servers/{state["reimport"]}/presets', tok=srv.token)
            e80.eq(st, 404, 'presets gone with server')
        test('删除与上限：删除预设 200/重复 404/缺服务器 404；每台最多 30 个；删除服务器后预设接口 404', t_delete_and_limit)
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