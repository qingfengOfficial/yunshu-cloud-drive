#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E138 UI：MCP 调用预设（列表/保存当前/参数 JSON 校验/同名错误/应用/删除确认/白名单拦截/历史预设标签/搜索/移动端 390×844/减弱动效）。"""
import importlib.util, json, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e133mod', str(ROOT / 'tests' / 'e133-mcp-allowlist-check.py'))
e133 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e133)
e131 = e133.e131
SHOT_DIR = ROOT / '.tasks' / 'e138-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

TOOLS_E138 = [
    {'name': 'echo', 'title': 'Echo', 'description': 'Echo text', 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '要回显的文本'}}, 'required': ['text']}},
    {'name': 'add', 'description': 'Add two numbers', 'inputSchema': {'type': 'object', 'properties': {'a': {'type': 'number'}, 'b': {'type': 'number'}}}},
]


class FakeE138(e131.FakeMcpE131):
    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); raw = self.rfile.read(n) or b'{}'
        try: m = json.loads(raw)
        except Exception: return self._send(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'bad json'}})
        method = m.get('method'); mid = m.get('id'); params = m.get('params') or {}
        if method == 'initialize':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}, 'resources': {}, 'prompts': {}}, 'serverInfo': {'name': 'fake-e138-mcp', 'version': '1.0'}, 'instructions': 'e138'}}, sid='e138-session')
        if method == 'notifications/initialized': return self._send(202, None)
        if method == 'tools/list':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': TOOLS_E138}})
        if method == 'tools/call':
            name = params.get('name'); args = params.get('arguments') or {}
            if name == 'echo': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'ECHO:' + str(args.get('text', ''))}]}})
            if name == 'add': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': str((args.get('a') or 0) + (args.get('b') or 0))}]}})
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'unknown tool'}], 'isError': True}})
        if mid is None: return self._send(202, None)
        return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'not found'}})


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e138ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), FakeE138)
    fp = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    browser = None; page_errors = []; console_errors = []; ids = {}
    try:
        def create(name, extra=None):
            body = {'name': name, 'transport': 'http', 'url': f'http://127.0.0.1:{fp}/mcp'}
            if extra: body.update(extra)
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', body, tok=srv.token)
            e80.eq(st, 200, f'create {name} {st} {j}'); return j['server']['id']
        ids['alpha'] = create('e138-alpha', {'allowedTools': ['echo', 'add']})
        ids['beta'] = create('e138-beta')
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["alpha"]}/test', {}, tok=srv.token); e80.ok(j.get('ok'), 'alpha test ok')
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["beta"]}/test', {}, tok=srv.token); e80.ok(j.get('ok'), 'beta test ok')
        # 预置两个预设：一个 echo、一个 add（后面用于白名单拦截）
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["alpha"]}/presets', {'name': 'E138 每日摘要', 'tool': 'echo', 'args': {'text': '预置回显 E138'}}, tok=srv.token)
        e80.eq(st, 200, f'seed p1 {st} {j}'); ids['p_daily'] = j['preset']['id']
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["alpha"]}/presets', {'name': '备用加法', 'tool': 'add', 'args': {'a': 2, 'b': 3}}, tok=srv.token)
        e80.eq(st, 200, f'seed p2 {st} {j}'); ids['p_add'] = j['preset']['id']
        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' and '409 (Conflict)' not in m.text else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function('() => window.YUNSHU_ME || window.E10', timeout=20000)
            page.wait_for_selector('#e130McpNav', timeout=20000)
            page.click('#e130McpNav')
            page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000)
            page.wait_for_function("() => window.__E130 && window.__E130.version === 'E138' && window.__E130.state().servers.length === 2 && !window.__E130.state().loading", timeout=15000)

            def st():
                return page.evaluate("() => window.__E130.state()")
            def art(k, sel=''):
                return f'article[data-e130server="{ids[k]}"]{sel}'
            def open_call(k='alpha'):
                page.click(art(k, ' [data-e130callopen]'))
                page.wait_for_function(f"() => {{ const c=window.__E130.state().call; return c && c.serverId === '{ids[k]}'; }}", timeout=5000)
            def alpha_presets():
                return next(x for x in st()['servers'] if x['id'] == ids['alpha'])['toolPresets']

            def t_tokens():
                html = (ROOT / 'index.html').read_text()
                i = html.index('<style id="e138-mcp-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.ok('transition:all' not in css and 'will-change' not in css, 'E138 CSS must not use transition:all / will-change')
                for tok in ['.e138-presetbar', '.e138-presetselect', '.e138-savebox', '.e138-apply', '.e138-del', '.e138-histpreset', '@starting-style', 'prefers-reduced-motion', 'prefers-reduced-transparency', 'prefers-contrast: more', ':root[data-anim="off"]', ':focus-visible', 'cubic-bezier(.23,1,.32,1)']:
                    e80.ok(tok in css, f'missing E138 css token {tok}')
                for tok in ['<style id="e138-mcp-style">', "version:'E138'", 'data-e138apply', 'data-e138saveopen', 'data-e138savesubmit', 'data-e138presetdel', 'e138PresetSelect', 'e138PresetName', 'e138-histpreset', 'function savePreset', 'function applyPreset', 'function deletePreset', 'sameJsonObject', 'toolPresets']:
                    e80.ok(tok in html, f'missing E138 token {tok}')
                e80.eq(html.count('<script'), 53, 'inline script count stays 53 (E138 adds no script tag)')
            check('E138 样式/脚本 token：预设条、保存框、历史标签、无障碍降级齐备；无 transition:all/will-change；仍 53 段内联脚本', t_tokens)

            def t_presets_present():
                s = st(); a = next(x for x in s['servers'] if x['id'] == ids['alpha'])
                e80.eq(a['toolPresetCount'], 2, 'alpha toolPresetCount 2'); e80.eq(len(a['toolPresets']), 2, 'alpha toolPresets 2')
                card = page.inner_text(art('alpha'))
                e80.ok(('预设 2' in card or 'Presets 2' in card), f'card stats show preset count: {card[:250]}')
                e80.ok('预置回显 E138' not in card, 'card does not leak preset args')
                open_call('alpha')
                e80.eq(page.locator('#e138PresetBox').count(), 1, 'preset bar visible in call panel')
                e80.eq(page.locator('#e138PresetSelect option').count(), 3, 'placeholder + 2 presets')
                e80.eq(page.input_value('#e138PresetSelect'), ids['p_daily'], 'first preset preselected')
                e80.eq(page.locator('#e130CallTool').input_value(), 'echo', 'call tool starts at echo (not applied yet)')
                e80.ok(page.locator('#e138PresetSaveBox').count() == 0, 'save box hidden initially')
                e80.eq(page.locator('#e138PresetBox [data-e138apply]').count(), 1, 'apply button'); e80.eq(page.locator('#e138PresetBox [data-e138presetdel]').count(), 1, 'delete button')
            check('预设条首开：卡片统计显示预设 2、调用面板下拉含 2 个预设并默认选中第一个、保存框未展开', t_presets_present)

            def t_save_flow():
                page.click('#e138PresetBox [data-e138saveopen]')
                page.wait_for_selector('#e138PresetSaveBox', timeout=3000)
                e80.eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e138PresetName', 'name input auto-focused')
                # 空名错误
                page.click('#e138PresetBox [data-e138savesubmit]')
                page.wait_for_selector('#e138PresetErr', timeout=3000)
                err = page.inner_text('#e138PresetErr')
                e80.ok('请填写预设名称' in err or 'Enter a preset name' in err, f'empty name error: {err}')
                e80.eq(len(alpha_presets()), 2, 'empty name did not create preset')
                # 非法 JSON 错误
                page.fill('#e138PresetName', 'E138 快速回显')
                page.fill('#e130CallArgs', '{oops')
                page.click('#e138PresetBox [data-e138savesubmit]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.presetErr && (c.presetErr.indexOf('JSON') >= 0 || c.presetErr.toLowerCase().indexOf('json') >= 0); }", timeout=3000)
                e80.ok('JSON' in page.inner_text('#e138PresetErr'), 'invalid JSON error shown inline')
                e80.eq(len(alpha_presets()), 2, 'invalid JSON did not create preset')
                # 合法保存
                page.fill('#e130CallArgs', '{"text":"UI 保存 E138"}')
                page.click('#e138PresetBox [data-e138savesubmit]')
                page.wait_for_function("() => { const c=window.__E130.state().call; const s=window.__E130.state(); const a=s.servers.find(x=>x.id===%r); return a && a.toolPresets.length === 3 && !c.presetBusy && !c.presetSaving && c.presetId && s.notice.indexOf('已保存预设') >= 0; }" % ids['alpha'], timeout=10000)
                ps = alpha_presets(); newp = ps[2]
                e80.eq(newp['name'], 'E138 快速回显', 'new preset name'); e80.eq(newp['tool'], 'echo', 'new preset tool')
                e80.eq(newp['args'], {'text': 'UI 保存 E138'}, 'new preset args')
                e80.eq(page.input_value('#e138PresetSelect'), newp['id'], 'new preset selected after save')
                e80.eq(page.locator('#e138PresetSaveBox').count(), 0, 'save box closed after save')
                e80.ok(page.locator('#e138PresetSelect option').count() == 4, 'options now 3 presets + placeholder')
                ids['p_ui'] = newp['id']
                # 后端校验：GET 确认
                stt, jj, hh = e80.japi(srv, 'GET', f'/mcp-servers/{ids["alpha"]}/presets', tok=srv.token)
                e80.eq(jj.get('count'), 3, 'backend confirms 3 presets')
                # 重名错误（保存框保持打开、错误内联）
                page.click('#e138PresetBox [data-e138saveopen]')
                page.wait_for_selector('#e138PresetSaveBox', timeout=3000)
                page.fill('#e138PresetName', 'E138 快速回显')
                page.fill('#e130CallArgs', '{"text":"重名测试"}')
                page.click('#e138PresetBox [data-e138savesubmit]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && !c.presetBusy && c.presetSaving && c.presetErr && (c.presetErr.indexOf('同名') >= 0 || c.presetErr.toLowerCase().indexOf('exists') >= 0); }", timeout=8000)
                e80.ok(page.locator('#e138PresetSaveBox').count() == 1, 'save box stays open on duplicate name error')
                e80.ok(('同名预设' in page.inner_text('#e138PresetErr') or 'already exists' in page.inner_text('#e138PresetErr')), 'duplicate name error inline')
                e80.eq(len(alpha_presets()), 3, 'duplicate name did not add preset')
                # 取消关闭
                page.click('#e138PresetBox [data-e138savecancel]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && !c.presetSaving && !c.presetErr; }", timeout=3000)
                e80.eq(page.locator('#e138PresetSaveBox').count(), 0, 'save box closed on cancel')
                # 恢复合法参数用于后续
                page.fill('#e130CallArgs', '{"text":""}')
            check('保存当前：自动聚焦→空名/非法 JSON 拦截→保存成功并选中新预设→同名 409 内联错误保持表单→取消清除', t_save_flow)

            def t_apply_and_history():
                # 应用「备用加法」预设：切换工具与参数
                page.select_option('#e138PresetSelect', ids['p_add'])
                page.wait_for_function("() => window.__E130.state().call.presetId === %r" % ids['p_add'], timeout=3000)
                page.click('#e138PresetBox [data-e138apply]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.tool === 'add' && c.presetId === %r && !c.result && c.validation.length === 0; }" % ids['p_add'], timeout=5000)
                e80.eq(page.input_value('#e130CallTool'), 'add', 'tool select switched to add')
                e80.eq(json.loads(page.input_value('#e130CallArgs')), {'a': 2, 'b': 3}, 'args replaced by preset args')
                e80.ok(('已应用预设' in page.inner_text('#e130Notice') or 'Preset applied' in page.inner_text('#e130Notice')), 'applied notice')
                sch = page.inner_text('#e136SchemaBox'); e80.ok('a' in sch and 'b' in sch, 'schema refreshed to add tool')
                # 运行并检查调用历史预设标签
                page.click(art('alpha', ' [data-e130callrun]'))
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.result.indexOf('5') >= 0 && !c.busy; }", timeout=15000)
                page.wait_for_function(f"() => {{ const s=window.__E130.state(); const a=s.servers.find(x=>x.id==='{ids['alpha']}'); return a && a.recentCalls.length === 1 && a.recentCalls[0].preset === '备用加法'; }}", timeout=10000)
                page.click(art('alpha', ' [data-e132inspect="calls"]'))
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'calls'; }", timeout=5000)
                e80.eq(page.locator('#e132InspectBox .e138-histpreset').count(), 1, 'history row shows preset chip')
                e80.eq(page.inner_text('#e132InspectBox .e138-histpreset'), '备用加法', 'history chip text')
                # 历史筛选可搜预设名
                page.fill('#e135CallSearch', '备用')
                page.wait_for_function("() => window.__E130.state().callQuery === '备用'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox .e138-histpreset').count(), 1, 'call search matches preset name')
                page.fill('#e135CallSearch', 'zzz')
                page.wait_for_function("() => window.__E130.state().callQuery === 'zzz'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox .e135-noresult').count(), 1, 'call search no match hides row')
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
                # 手动修改参数后运行：不应再写 preset 标签
                page.fill('#e130CallArgs', '{"a":10,"b":20}')
                page.click(art('alpha', ' [data-e130callrun]'))
                page.wait_for_function(f"() => {{ const s=window.__E130.state(); const a=s.servers.find(x=>x.id==='{ids['alpha']}'); return a && a.recentCalls.length === 2 && a.recentCalls[0].preset === '' && a.recentCalls[0].ok; }}", timeout=15000)
                # 服务器搜索：预设名命中 alpha 并隐藏 beta
                page.fill('#e135ServerSearch', '备用加法')
                page.wait_for_function("() => window.__E130.state().serverQuery === '备用加法'", timeout=3000)
                vs = st()['visibleServers']; e80.eq(vs, [ids['alpha']], f'local server search by preset name {vs}')
                page.click('[data-e135clear]')
                page.wait_for_function("() => window.__E130.state().serverQuery === ''", timeout=3000)
                # 取桌面截图：应用「每日摘要」并运行，展示预设条 + 结果 + 历史标签
                page.select_option('#e138PresetSelect', ids['p_daily'])
                page.wait_for_function("() => window.__E130.state().call.presetId === %r" % ids['p_daily'], timeout=3000)
                page.click('#e138PresetBox [data-e138apply]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.tool === 'echo' && c.args.indexOf('预置回显 E138') >= 0; }", timeout=5000)
                page.click(art('alpha', ' [data-e130callrun]'))
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.result.indexOf('ECHO:预置回显 E138') >= 0 && !c.busy; }", timeout=15000)
                page.wait_for_function(f"() => {{ const s=window.__E130.state(); const a=s.servers.find(x=>x.id==='{ids['alpha']}'); return a && a.recentCalls[0] && a.recentCalls[0].preset === 'E138 每日摘要'; }}", timeout=10000)
                page.click(art('alpha', ' [data-e132inspect="calls"]'))
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'calls'; }", timeout=5000)
                page.evaluate("""() => { const b=document.getElementById('e130Body'); const c=document.getElementById('e130CallBox'); const jb=document.querySelector('.e134-jumpbar'); const off=(jb?jb.getBoundingClientRect().height:0)+12; if(b&&c) b.scrollTop += c.getBoundingClientRect().top - b.getBoundingClientRect().top - off; }""")
                time.sleep(2.9)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e138-desktop-presets.png'))
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
            check('应用与历史：切工具/参数与 Schema；调用成功写 preset 标签并显示 chip；历史/服务器搜索可搜预设名；手动改参数不再标注', t_apply_and_history)

            def t_blocked_apply():
                # 通过 API 把 alpha 白名单收紧为只允许 echo（工具缓存重拉），预设仍在但 add 预设不可应用
                stt, jj, hh = e80.japi(srv, 'POST', '/mcp-servers', {'id': ids['alpha'], 'name': 'e138-alpha', 'transport': 'http', 'url': f'http://127.0.0.1:{fp}/mcp', 'allowedTools': ['echo']}, tok=srv.token)
                e80.eq(stt, 200, f'tighten allowlist {stt} {jj}'); e80.eq(jj['server'].get('toolPresetCount'), 3, 'presets kept after allowlist edit')
                stt, jj, hh = e80.japi(srv, 'POST', f'/mcp-servers/{ids["alpha"]}/test', {}, tok=srv.token); e80.ok(jj.get('ok'), 'retest alpha')
                page.click('#e130Refresh')
                page.wait_for_function("() => !window.__E130.state().loading && window.__E130.state().servers.find(x=>x.id===%r).allowedTools.length === 1" % ids['alpha'], timeout=10000)
                page.wait_for_function("() => window.__E130.state().call && window.__E130.state().call.serverId === %r" % ids['alpha'], timeout=5000)
                e80.eq(page.locator('#e130CallTool option').count(), 1, 'tool dropdown now only echo')
                before_tool = st()['call']['tool']
                page.select_option('#e138PresetSelect', ids['p_add'])
                page.wait_for_function("() => window.__E130.state().call.presetId === %r" % ids['p_add'], timeout=3000)
                page.click('#e138PresetBox [data-e138apply]')
                page.wait_for_function("() => { const n=window.__E130.state().notice || ''; return n.indexOf('允许列表') >= 0 || n.indexOf('allowlist') >= 0; }", timeout=5000)
                e80.ok('add' in page.inner_text('#e130Notice'), 'blocked notice names the tool')
                e80.eq(st()['call']['tool'], before_tool, 'blocked preset did not switch tool')
                e80.eq(page.locator('#e130CallTool').input_value(), 'echo', 'tool select still echo')
            check('白名单拦截：收紧 allowedTools 后保留预设；应用指向被禁工具的旧预设时提示且不切换工具', t_blocked_apply)

            def t_delete_flow():
                # 取消确认 → 不删除
                page.select_option('#e138PresetSelect', ids['p_ui'])
                page.wait_for_function("() => window.__E130.state().call.presetId === %r" % ids['p_ui'], timeout=3000)
                page.once('dialog', lambda d: d.dismiss())
                page.click('#e138PresetBox [data-e138presetdel]')
                time.sleep(0.3)
                e80.eq(len(alpha_presets()), 3, 'dismiss delete keeps 3 presets')
                # 接受确认 → 删除并自动选中下一项
                page.once('dialog', lambda d: d.accept())
                page.click('#e138PresetBox [data-e138presetdel]')
                page.wait_for_function(f"() => {{ const s=window.__E130.state(); const a=s.servers.find(x=>x.id==='{ids['alpha']}'); return a && a.toolPresets.length === 2 && !s.call.presetBusy && s.notice && s.notice.indexOf('已删除预设') >= 0; }}", timeout=10000)
                ps = alpha_presets(); e80.eq([p['name'] for p in ps], ['E138 每日摘要', '备用加法'], 'p_ui removed, remaining 2')
                e80.eq(page.input_value('#e138PresetSelect'), ps[0]['id'], 'selection falls back to first remaining')
                e80.eq(st()['call']['presetId'], ps[0]['id'], 'state presetId updated')
                e80.eq(page.locator('#e138PresetSelect option').count(), 3, 'options back to 2 + placeholder')
                e80.ok(('已删除预设' in page.inner_text('#e130Notice') or 'Preset deleted' in page.inner_text('#e130Notice')), 'deleted notice')
                stt, jj, hh = e80.japi(srv, 'GET', f'/mcp-servers/{ids["alpha"]}/presets', tok=srv.token)
                e80.eq(jj.get('count'), 2, 'backend confirms 2 presets after delete')
            check('删除预设：取消确认不删除；确认后删除、自动回退选中首项、后端同步移除并提示', t_delete_flow)

            def t_save_screenshot_and_mobile():
                # 桌面临时展开保存框并填名截图（不提交，然后取消）
                page.click('#e138PresetBox [data-e138saveopen]')
                page.wait_for_selector('#e138PresetSaveBox', timeout=3000)
                page.fill('#e138PresetName', 'E138 快速回显')
                page.evaluate("""() => { const b=document.getElementById('e130Body'); const c=document.getElementById('e130CallBox'); const jb=document.querySelector('.e134-jumpbar'); const off=(jb?jb.getBoundingClientRect().height:0)+12; if(b&&c) b.scrollTop += c.getBoundingClientRect().top - b.getBoundingClientRect().top - off; }"""); time.sleep(0.3)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e138-desktop-save.png'))
                page.click('#e138PresetBox [data-e138savecancel]')
                page.wait_for_function("() => !window.__E130.state().call.presetSaving", timeout=3000)
                # 移动端 390×844
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.4)
                page.wait_for_selector('#e130Mcp.is-open:not([hidden])', timeout=3000)
                geom = page.evaluate("""() => { const card=document.querySelector('#e130Mcp .e130-card').getBoundingClientRect(); const body=document.getElementById('e130Body'); const sel=document.querySelector('#e138PresetSelect').getBoundingClientRect(); const ap=document.querySelector('[data-e138apply]').getBoundingClientRect(); const so=document.querySelector('[data-e138saveopen]').getBoundingClientRect(); const dl=document.querySelector('[data-e138presetdel]').getBoundingClientRect(); const pr=document.getElementById('e138PresetBox').getBoundingClientRect(); return {cw:card.width, ch:card.height, cy:card.y, over:body.scrollWidth-body.clientWidth, dw:document.documentElement.scrollWidth, dc:document.documentElement.clientWidth, selH:sel.height, apH:ap.height, soH:so.height, dlH:dl.height, prR:pr.right, bodyR:body.getBoundingClientRect().right}; }""")
                e80.ok(geom['cw'] <= 391 and geom['ch'] <= 845 and geom['cy'] >= 0, f'mobile sheet geom {geom}')
                e80.ok(geom['over'] <= 1 and geom['dw'] <= geom['dc'] + 1, f'mobile overflow {geom}')
                e80.ok(geom['selH'] >= 36 and geom['apH'] >= 34 and geom['soH'] >= 34 and geom['dlH'] >= 34, f'mobile preset touch heights {geom}')
                e80.ok(geom['prR'] <= geom['bodyR'] + 1, f'preset bar within body width {geom}')
                # 展开保存框：单列、无溢出、输入与按钮 36px
                page.click('#e138PresetBox [data-e138saveopen]')
                page.wait_for_selector('#e138PresetSaveBox', timeout=3000)
                page.fill('#e138PresetName', 'E138 移动端保存')
                mg = page.evaluate("""() => { const box=document.getElementById('e138PresetSaveBox'); const body=document.getElementById('e130Body'); const r=box.getBoundingClientRect(); const inp=document.getElementById('e138PresetName').getBoundingClientRect(); const sb=document.querySelector('[data-e138savesubmit]').getBoundingClientRect(); const ca=document.querySelector('[data-e138savecancel]').getBoundingClientRect(); const col=getComputedStyle(box).gridTemplateColumns; return {boxR:r.right, bodyR:body.getBoundingClientRect().right, inpH:inp.height, sbH:sb.height, caH:ca.height, cols:col.split(' ').length, over:body.scrollWidth-body.clientWidth}; }""")
                e80.ok(mg['boxR'] <= mg['bodyR'] + 1 and mg['over'] <= 1, f'mobile savebox overflow {mg}')
                e80.eq(mg['cols'], 1, 'mobile savebox single column')
                e80.ok(mg['inpH'] >= 36 and mg['sbH'] >= 36 and mg['caH'] >= 36, f'mobile savebox touch heights {mg}')
                page.eval_on_selector('#e138PresetBox', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.3)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e138-mobile-presets.png'))
                page.click('#e138PresetBox [data-e138savecancel]')
                page.wait_for_function("() => !window.__E130.state().call.presetSaving", timeout=3000)
                page.set_viewport_size({'width': 1440, 'height': 900}); time.sleep(0.2)
            check('移动端 390×844：预设条换行不溢出、下拉/按钮触控≥34px、保存框单列且输入/按钮 36px；桌面保存框截图', t_save_screenshot_and_mobile)

            def t_reduced_motion():
                ctx2 = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                e80.add_cookie(ctx2, srv.base, admin)
                p2 = ctx2.new_page()
                p2.on('pageerror', lambda e: page_errors.append('reduced: ' + str(e)))
                p2.goto(srv.base, wait_until='domcontentloaded')
                p2.wait_for_selector('#e130McpNav', timeout=20000)
                p2.click('#e130McpNav')
                p2.wait_for_function("() => window.__E130 && window.__E130.state().servers.length === 2 && !window.__E130.state().loading", timeout=15000)
                p2.click(f'article[data-e130server="{ids["alpha"]}"] [data-e130callopen]')
                p2.wait_for_selector('#e138PresetBox', timeout=5000)
                p2.click('#e138PresetBox [data-e138saveopen]')
                p2.wait_for_selector('#e138PresetSaveBox', timeout=3000)
                r = p2.evaluate("() => { const s=document.getElementById('e138PresetSaveBox'), a=document.querySelector('[data-e138apply]'), o=document.querySelector('[data-e138saveopen]'); const dur=el=>getComputedStyle(el).transitionDuration; return {box:dur(s), apply:dur(a), open:dur(o)}; }")
                for k, v in r.items():
                    e80.ok(v == '0s' or all(x.strip() in ('0s', '0ms', '0', '1e-05s') for x in v.split(',')), f'reduced motion {k} transition {v}')
                p2.close(); ctx2.close()
            check('prefers-reduced-motion：预设条按钮与保存框过渡关闭', t_reduced_motion)

            def t_errors():
                e80.eq(page_errors, [], 'page errors'); e80.eq(console_errors, [], 'console errors')
            check('全程 0 console error / 0 page error', t_errors)
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
        try: fake.shutdown(); fake.server_close()
        except Exception: pass
    ok = sum(1 for _, p, _ in results if p)
    print(f'E138 UI 结果：{ok}/{len(results)} 通过；截图 {SHOT_DIR}')
    if ok != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()