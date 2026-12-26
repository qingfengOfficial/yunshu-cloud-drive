#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E136 UI：MCP 工具调用辅助（Schema 参数说明与模板、调用前校验、结果文本/原始 JSON 切换与复制、保留手动编辑、移动端）。"""
import importlib.util, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e135mod', str(ROOT / 'tests' / 'e135-mcp-search-check.py'))
e135 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e135)
e133 = e135.e133; e131 = e133.e131
SHOT_DIR = ROOT / '.tasks' / 'e136-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

TOOLS = [
    {'name': 'weather_query', 'title': 'Weather', 'description': '查询城市天气（示例工具）', 'inputSchema': {
        'type': 'object',
        'properties': {
            'city': {'type': 'string', 'description': '城市名称，例如 赣州'},
            'days': {'type': 'integer', 'minimum': 1, 'maximum': 7, 'default': 3, 'description': '预报天数'},
            'unit': {'type': 'string', 'enum': ['c', 'f'], 'default': 'c', 'description': '温度单位'},
            'detailed': {'type': 'boolean', 'default': False, 'description': '是否返回详细预报'},
        },
        'required': ['city'],
    }},
    {'name': 'echo', 'description': 'Echo text', 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '要回显的文本'}}, 'required': ['text']}},
    {'name': 'no_schema', 'description': '没有参数 schema 的工具'},
    {'name': 'fail_tool', 'description': '总是返回 isError 的工具', 'inputSchema': {'type': 'object', 'properties': {}}},
]
TPL_WEATHER = {'city': '', 'days': 3, 'unit': 'c', 'detailed': False}
WEATHER_TEXT = '晴 26°C · 城市=赣州 · 第二行'


class FakeE136(BaseHTTPRequestHandler):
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
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}, 'resources': {}, 'prompts': {}}, 'serverInfo': {'name': 'fake-e136', 'version': '1.0'}, 'instructions': 'e136'}}, sid='e136-session')
        if method == 'notifications/initialized': return self._send(202, None)
        if method == 'tools/list':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': TOOLS}})
        if method == 'tools/call':
            name = params.get('name'); args = params.get('arguments') or {}
            FakeE136.calls.append((name, args))
            if name == 'weather_query':
                txt = '晴 26°C · 城市=' + str(args.get('city', '')) + ' · 第二行'
                return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': txt}, {'type': 'text', 'text': '附：参数 ' + json.dumps(args, ensure_ascii=False)}]}})
            if name == 'echo':
                return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'ECHO:' + str(args.get('text', ''))}]}})
            if name == 'no_schema':
                return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'ok': True, 'count': 2}})
            if name == 'fail_tool':
                return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'BOOM_FAILURE'}], 'isError': True}})
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'unknown tool'}], 'isError': True}})
        if method == 'resources/list': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'resources': []}})
        if method == 'resources/templates/list': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'resourceTemplates': []}})
        if method == 'prompts/list': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'prompts': []}})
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

    srv = e80.Server(prefix='e136ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), FakeE136)
    fp = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    browser = None; page_errors = []; console_errors = []; sid = ''
    try:
        st, j, h = e80.japi(srv, 'POST', '/mcp-servers', {'name': 'E136 Fake Tools', 'transport': 'http', 'url': f'http://127.0.0.1:{fp}/mcp'}, tok=srv.token)
        e80.eq(st, 200, f'create {j}'); sid = j['server']['id']
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{sid}/test', {}, tok=srv.token); e80.ok(j.get('ok') and len(j.get('tools') or []) == 4, f'test {j.get("error")}')
        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            ctx.grant_permissions(['clipboard-read', 'clipboard-write'])
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function('() => window.YUNSHU_ME || window.E10', timeout=20000)
            page.wait_for_selector('#e130McpNav', timeout=20000); page.click('#e130McpNav')
            page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000)
            page.wait_for_function("() => window.__E130 && ['E136','E137','E138'].includes(window.__E130.version) && window.__E130.state().servers.length === 1 && !window.__E130.state().loading", timeout=15000)
            page.click('[data-e134jump="e130ClientBox"]'); time.sleep(0.2)
            page.click(f'article[data-e130server="{sid}"] [data-e130callopen]')
            page.wait_for_selector('#e130CallBox', timeout=5000)

            def scroll_call_top():
                page.evaluate("() => { const b=document.getElementById('e130Body'), j=document.querySelector('.e134-jumpbar'), box=document.getElementById('e130CallBox'); b.scrollTop += box.getBoundingClientRect().top - j.getBoundingClientRect().bottom - 8; }")

            def state_call():
                return page.evaluate("() => window.__E130.state().call")

            def t_tokens_and_schema():
                html = (ROOT / 'index.html').read_text(); i = html.index('<style id="e136-mcp-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.ok('transition:all' not in css, 'no transition:all in E136 CSS')
                for tok in ['.e136-schema', '.e136-props', '.e136-invalid', '.e136-resulthead', '.e136-copy', 'prefers-reduced-motion', ':focus-visible']:
                    e80.ok(tok in css, f'missing E136 css token {tok}')
                c = state_call()
                e80.eq(c['tool'], 'weather_query', 'default tool is weather_query')
                e80.eq(json.loads(page.input_value('#e130CallArgs')), TPL_WEATHER, 'auto template from schema')
                e80.eq(json.loads(c['args']), TPL_WEATHER, 'state args template')
                e80.eq(page.locator('#e136SchemaBox .e136-prop').count(), 4, '4 schema fields')
                box = page.inner_text('#e136SchemaBox')
                for piece in ['city', 'days', 'unit', 'detailed', '必填', '3', '"c"', '赣州']:
                    e80.ok(piece in box, f'schema hint missing {piece!r}: {box[:200]}')
                e80.ok(page.locator('#e136SchemaBox .e136-req').count() >= 1, 'required badge')
                e80.ok(page.locator('#e136SchemaBox .e136-type').count() == 4, 'type chips')
                scroll_call_top(); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e136-desktop-schema.png'))
            check('Schema 参数说明与自动模板：4 个字段/必填标记/描述/枚举/默认值，模板自动填入', t_tokens_and_schema)

            def t_template_button():
                page.fill('#e130CallArgs', '{"city":"x"}')
                page.click('[data-e136template]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return JSON.stringify(JSON.parse(c.args)) === JSON.stringify(" + json.dumps(TPL_WEATHER) + "); }", timeout=3000)
                e80.eq(json.loads(page.input_value('#e130CallArgs')), TPL_WEATHER, 'fill template restores example')
                e80.eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e130CallArgs', 'template focuses textarea')
            check('「填入模板」按钮：覆盖手动内容并恢复 Schema 示例、聚焦参数框', t_template_button)

            def t_validation():
                def run_and_wait(cond):
                    before = len(FakeE136.calls)
                    page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                    page.wait_for_function(cond, timeout=4000)
                    return before
                # JSON syntax
                page.fill('#e130CallArgs', '{bad')
                run_and_wait("() => { const c=window.__E130.state().call; return c && c.error && !c.busy; }")
                e80.eq(len(FakeE136.calls), 0, 'invalid JSON must not hit upstream')
                e80.ok('参数' in page.inner_text('#e130CallBox'), 'inline error rendered')
                # required
                page.fill('#e130CallArgs', '{}')
                run_and_wait("() => { const c=window.__E130.state().call; return c && c.validation && c.validation.length === 1; }")
                e80.ok(('缺少必填' in page.inner_text('#e136ArgsError') or 'Missing required' in page.inner_text('#e136ArgsError')) and 'city' in page.inner_text('#e136ArgsError'), 'required error text')
                e80.eq(page.get_attribute('#e136ArgsError', 'role'), 'alert', 'validation role=alert')
                e80.eq(len(FakeE136.calls), 0, 'missing required must not hit upstream')
                # type
                page.fill('#e130CallArgs', '{"city":"赣州","days":"三"}')
                run_and_wait("() => { const c=window.__E130.state().call; return c && c.validation && c.validation.some(x => x.indexOf('days') >= 0 && (x.indexOf('integer') >= 0)); }")
                e80.ok('integer' in page.inner_text('#e136ArgsError'), 'type error mentions integer'); e80.eq(len(FakeE136.calls), 0)
                # enum
                page.fill('#e130CallArgs', '{"city":"赣州","unit":"k"}')
                run_and_wait("() => { const c=window.__E130.state().call; return c && c.validation && c.validation.some(x => x.indexOf('unit') >= 0); }")
                etxt = page.inner_text('#e136ArgsError'); e80.ok('"c"' in etxt and '"f"' in etxt, f'enum error values {etxt!r}'); e80.eq(len(FakeE136.calls), 0)
                # max
                page.fill('#e130CallArgs', '{"city":"赣州","days":9}')
                run_and_wait("() => { const c=window.__E130.state().call; return c && c.validation && c.validation.some(x => x.indexOf('days') >= 0 && x.indexOf('7') >= 0); }")
                e80.ok('7' in page.inner_text('#e136ArgsError'), 'max error mentions 7'); e80.eq(len(FakeE136.calls), 0)
                e80.ok(page.locator('#e136ArgsError').count() == 1, 'single validation box')
            check('调用前本地校验：JSON 语法、必填、类型、枚举、最大值；拦截时不请求上游', t_validation)

            def t_call_and_result():
                page.fill('#e130CallArgs', '{"city":"赣州","days":2,"unit":"c","detailed":true}')
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && !c.busy && !c.error; }", timeout=15000)
                c = state_call(); e80.ok(c['resultOk'], f'resultOk {c}'); e80.eq(c['resultView'], 'content', 'default view content')
                e80.eq(FakeE136.calls[-1], ('weather_query', {'city': '赣州', 'days': 2, 'unit': 'c', 'detailed': True}), 'args sent parsed')
                pre = page.inner_text('#e130CallResult')
                e80.ok('晴 26°C' in pre and '第二行' in pre and '附：参数' in pre, f'content text {pre!r}')
                e80.ok('"content"' not in pre, 'content view hides raw envelope')
                e80.ok(page.locator('#e136ResultBox .e136-status.is-ok').count() == 1, 'success status pill')
                e80.eq(page.locator('[data-e136view]').count(), 2, 'view toggle visible when content exists')
                e80.eq(page.get_attribute('#e130CallResult', 'data-view'), 'content', 'data-view content')
                page.evaluate("() => document.getElementById('e136ResultBox').scrollIntoView({block:'center'})"); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e136-desktop-result.png'))
            check('合法参数调用：结果默认展示提取的文本内容、成功状态与视图切换', t_call_and_result)

            def t_copy_and_raw():
                expected_text = '晴 26°C · 城市=赣州 · 第二行\n附：参数 {"city": "赣州", "days": 2, "unit": "c", "detailed": true}'
                page.click('[data-e136copyresult]')
                page.wait_for_function("() => document.querySelector('[data-e136copyresult]').dataset.copied === '1'", timeout=3000)
                clip = page.evaluate("() => navigator.clipboard.readText()")
                e80.eq(clip, expected_text, 'clipboard content text')
                e80.ok(('已复制' in page.inner_text('[data-e136copyresult]') or 'Copied' in page.inner_text('[data-e136copyresult]')), 'copy feedback label')
                page.click('[data-e136view="raw"]')
                page.wait_for_function("() => window.__E130.state().call.resultView === 'raw'", timeout=3000)
                raw = page.inner_text('#e130CallResult')
                e80.ok('"content"' in raw and '"type": "text"' in raw, 'raw view shows envelope')
                e80.eq(page.get_attribute('#e130CallResult', 'data-view'), 'raw', 'data-view raw')
                page.click('[data-e136copyresult]')
                page.wait_for_function("() => document.querySelector('[data-e136copyresult]').dataset.copied === '1'", timeout=3000)
                clip2 = page.evaluate("() => navigator.clipboard.readText()")
                e80.eq(clip2, state_call()['result'], 'raw copy equals state.result')
                page.click('[data-e136view="content"]')
                page.wait_for_function("() => window.__E130.state().call.resultView === 'content'", timeout=3000)
                e80.ok('"content"' not in page.inner_text('#e130CallResult'), 'switched back to content')
            check('结果复制与视图：文本复制、原始 JSON 视图与复制、切回文本', t_copy_and_raw)

            def t_switch_and_keep():
                # manual args then switch tool -> kept
                page.select_option('#e130CallTool', 'echo')
                page.wait_for_function("() => window.__E130.state().call.tool === 'echo'", timeout=3000)
                c = state_call()
                e80.eq(json.loads(c['args']), {'city': '赣州', 'days': 2, 'unit': 'c', 'detailed': True}, 'manual args kept on tool switch')
                e80.eq(page.locator('#e136KeptHint').count(), 1, 'kept hint shown')
                e80.eq(c['result'], '', 'result cleared on tool switch')
                e80.eq(c['validation'], [], 'validation cleared')
                # fill template for echo
                page.click('[data-e136template]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return JSON.stringify(JSON.parse(c.args)) === JSON.stringify({text:''}); }", timeout=3000)
                e80.eq(page.locator('#e136KeptHint').count(), 0, 'kept hint cleared after template')
                # missing required text (empty object misses the required key)
                page.fill('#e130CallArgs', '{}')
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.validation && c.validation.some(x => x.indexOf('text') >= 0); }", timeout=3000)
                e80.ok(len(FakeE136.calls) == 1, 'missing text blocked')
                page.fill('#e130CallArgs', '{"text":"你好E136"}')
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.tool === 'echo' && !c.busy; }", timeout=15000)
                e80.ok('ECHO:你好E136' in page.inner_text('#e130CallResult'), 'echo result content')
                # switch to no_schema with manual args -> kept, then template -> {}
                page.select_option('#e130CallTool', 'no_schema')
                page.wait_for_function("() => window.__E130.state().call.tool === 'no_schema'", timeout=3000)
                e80.eq(page.input_value('#e130CallArgs'), '{"text":"你好E136"}', 'args kept for no_schema')
                e80.eq(page.locator('#e136KeptHint').count(), 1, 'kept hint for no_schema')
                e80.ok(('未声明' in page.inner_text('#e136SchemaBox') or 'no parameter schema' in page.inner_text('#e136SchemaBox')), 'no schema hint')
                page.click('[data-e136template]')
                page.wait_for_function("() => window.__E130.state().call.args === '{}'", timeout=3000)
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.resultView === 'raw' && !c.busy; }", timeout=15000)
                e80.eq(page.locator('[data-e136view]').count(), 0, 'no view toggle without text content')
                e80.ok('"count": 2' in page.inner_text('#e130CallResult'), 'raw-only result shown')
                # fail tool
                page.select_option('#e130CallTool', 'fail_tool')
                page.wait_for_function("() => window.__E130.state().call.tool === 'fail_tool'", timeout=3000)
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.tool === 'fail_tool' && !c.busy && c.resultOk === false; }", timeout=15000)
                e80.ok('BOOM_FAILURE' in page.inner_text('#e130CallResult'), 'failed tool content text')
                e80.eq(page.locator('#e136ResultBox .e136-status.is-err').count(), 1, 'failed status pill')
            check('切换工具：保留手动参数并提示 / 空模板自动填充；无 Schema 工具回退原始 JSON；isError 工具显示失败态与错误文本', t_switch_and_keep)

            def t_mobile():
                page.select_option('#e130CallTool', 'weather_query')
                page.wait_for_function("() => window.__E130.state().call.tool === 'weather_query'", timeout=3000)
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.4)
                page.evaluate("() => { const b=document.getElementById('e130Body'), j=document.querySelector('.e134-jumpbar'), box=document.getElementById('e130CallBox'); b.scrollTop += box.getBoundingClientRect().top - j.getBoundingClientRect().bottom - 8; }"); time.sleep(0.25)
                geom = page.evaluate("() => { const card=document.querySelector('.e130-card').getBoundingClientRect(), body=document.getElementById('e130Body'), box=document.getElementById('e130CallBox').getBoundingClientRect(), sc=document.getElementById('e136SchemaBox').getBoundingClientRect(), tb=document.querySelector('[data-e136template]').getBoundingClientRect(); return {cw:card.width, ch:card.height, over:body.scrollWidth-body.clientWidth, boxR:box.right, bodyR:body.getBoundingClientRect().right, scR:sc.right, tbH:tb.height, props:document.querySelectorAll('#e136SchemaBox .e136-prop').length}; }")
                e80.ok(geom['cw'] <= 391 and geom['ch'] <= 845, f'mobile card {geom}')
                e80.ok(geom['over'] <= 1 and geom['boxR'] <= geom['bodyR'] + 1 and geom['scR'] <= geom['bodyR'] + 1, f'mobile overflow {geom}')
                e80.ok(geom['tbH'] >= 34, f'mobile template button touch height {geom}')
                e80.eq(geom['props'], 4, 'mobile schema fields rendered')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e136-mobile-schema.png'))
                page.set_viewport_size({'width': 1440, 'height': 900}); time.sleep(0.25)
            check('移动端 390×844：Schema 卡片/模板按钮不溢出、触控高度≥34px、4 个字段可见', t_mobile)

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
    print(f'E136 UI 结果：{ok}/{len(results)} 通过；截图 {SHOT_DIR}')
    if ok != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()