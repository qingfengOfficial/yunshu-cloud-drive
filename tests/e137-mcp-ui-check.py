#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E137 UI：MCP 面板收尾增强（导出配置下载、测试全部、清空调用记录、提示词参数补全、嵌套 Schema 提示、表单草稿/滚动保留、重开重置、可打断弹层、错峰入场、下拉关闭手势、焦点陷阱、减弱动效、移动端 390×844）。"""
import importlib.util, json, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e133mod', str(ROOT / 'tests' / 'e133-mcp-allowlist-check.py'))
e133 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e133)
e131 = e133.e131
SHOT_DIR = ROOT / '.tasks' / 'e137-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

TOOLS_E137 = [
    {'name': 'echo', 'title': 'Echo', 'description': 'Echo text', 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '要回显的文本'}}, 'required': ['text']}},
    {'name': 'add', 'description': 'Add two numbers', 'inputSchema': {'type': 'object', 'properties': {'a': {'type': 'number'}, 'b': {'type': 'number'}}}},
    {'name': 'nested_tool', 'description': '嵌套参数示例', 'inputSchema': {'type': 'object', 'properties': {
        'tags': {'type': 'array', 'items': {'type': 'string'}, 'description': '标签列表'},
        'meta': {'type': 'object', 'properties': {'author': {'type': 'string'}, 'level': {'type': 'integer'}}, 'description': '元信息'},
        'city': {'type': 'string', 'description': '城市'},
    }, 'required': ['city']}},
    {'name': 'big_tool', 'description': '返回超长文本结果', 'inputSchema': {'type': 'object', 'properties': {}}},
]
BIG_TEXT = 'BIG_START_' + ('x' * 7000) + '_BIG_END'


class FakeE137(e131.FakeMcpE131):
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

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); raw = self.rfile.read(n) or b'{}'
        try: m = json.loads(raw)
        except Exception: return self._send(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'bad json'}})
        method = m.get('method'); mid = m.get('id'); params = m.get('params') or {}
        if method == 'initialize':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': '2025-06-18', 'capabilities': {'tools': {}, 'resources': {}, 'prompts': {}}, 'serverInfo': {'name': 'fake-e137-mcp', 'version': '1.0'}, 'instructions': 'e137'}}, sid='e137-session')
        if method == 'notifications/initialized': return self._send(202, None)
        if method == 'tools/list':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': TOOLS_E137}})
        if method == 'tools/call':
            name = params.get('name'); args = params.get('arguments') or {}
            if name == 'echo': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'ECHO:' + str(args.get('text', ''))}]}})
            if name == 'add': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': str((args.get('a') or 0) + (args.get('b') or 0))}]}})
            if name == 'nested_tool': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'NESTED_OK:' + str(args.get('city', ''))}]}})
            if name == 'big_tool': return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': BIG_TEXT}]}})
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'unknown tool'}], 'isError': True}})
        if method == 'resources/list':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'resources': list(self.resources_list)}})
        if method == 'resources/templates/list':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'resourceTemplates': list(self.resources_templates)}})
        if method == 'resources/read':
            uri = params.get('uri', '')
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'contents': [{'uri': uri, 'mimeType': 'text/plain', 'text': 'FAKE RESOURCE ' + uri}]}})
        if method == 'prompts/list':
            return self._send(200, {'jsonrpc': '2.0', 'id': mid, 'result': {'prompts': list(self.prompts_list)}})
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
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e137ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), FakeE137)
    fp = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    browser = None; page_errors = []; console_errors = []; ids = {}
    try:
        def create(name, url, extra=None):
            body = {'name': name, 'transport': 'http', 'url': url}
            if extra: body.update(extra)
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', body, tok=srv.token)
            e80.eq(st, 200, f'create {name} {st} {j}'); return j['server']['id']
        ids['alpha'] = create('e137-alpha', f'http://127.0.0.1:{fp}/mcp', {'allowedTools': ['echo'], 'allowedResources': ['fake://doc/*'], 'allowedPrompts': ['greet'], 'headers': {'X-Trace': 'e137'}})
        ids['beta'] = create('e137-beta', f'http://127.0.0.1:{fp}/mcp')
        ids['bad'] = create('e137-bad', 'http://127.0.0.1:1/mcp', {'timeoutMs': 2000})
        ids['off'] = create('e137-off', f'http://127.0.0.1:{fp}/mcp')
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["alpha"]}/test', {}, tok=srv.token); e80.ok(j.get('ok'), 'alpha test ok')
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["bad"]}/test', {}, tok=srv.token); e80.ok(st != 200 or not j.get('ok'), 'bad test fails')
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["off"]}/test', {}, tok=srv.token); e80.ok(j.get('ok'), 'off test ok')
        st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{ids["off"]}', {'enabled': False}, tok=srv.token); e80.eq(st, 200, 'disable off')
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
            page.wait_for_selector('#e130McpNav', timeout=20000)
            page.click('#e130McpNav')
            page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000)
            page.wait_for_function("() => window.__E130 && ['E137','E138'].includes(window.__E130.version) && window.__E130.state().servers.length === 4 && !window.__E130.state().loading", timeout=15000)

            def st():
                return page.evaluate("() => window.__E130.state()")
            def art(k, sel=''):
                return f'article[data-e130server="{ids[k]}"]{sel}'

            def t_tokens():
                html = (ROOT / 'index.html').read_text()
                i = html.index('<style id="e137-mcp-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.ok('transition:all' not in css, 'E137 CSS must not use transition:all')
                for tok in ['.e130-scrim.is-open', '.e130-scrim.is-closing', '.e130-scrim.is-dragging', '@starting-style', 'e137CardIn', '.e137-stagger', 'prefers-reduced-motion', 'prefers-reduced-transparency', 'prefers-contrast: more', 'cubic-bezier(.23,1,.32,1)', ':focus-visible', '.e137-chip', '.e137-complete', '.e137-clear']:
                    e80.ok(tok in css, f'missing E137 css token {tok}')
                for tok in ['data-e137export', 'data-e137testall', 'data-e137clearcalls', 'data-e137complete=', 'contentText', 'bindSheetDrag', 'snapshotFormDraft']:
                    e80.ok(tok in html, f'missing E137 script token {tok}')
            check('E137 动效/样式 token 与脚本能力在源码中存在，且 E137 CSS 无 transition:all', t_tokens)

            def t_open_and_cards():
                e80.eq(page.locator('[data-e137export]').count(), 1, 'export button present')
                e80.eq(page.locator('[data-e137testall]').count(), 1, 'test all button present')
                cls = lambda k: page.get_attribute(art(k), 'class') or ''
                e80.ok('is-connected' in cls('alpha'), f'alpha connected class {cls("alpha")}')
                e80.ok('is-error' in cls('bad'), f'bad error class {cls("bad")}')
                e80.ok('is-disabled' in cls('off') and 'is-off' in cls('off'), f'off disabled class {cls("off")}')
                e80.ok('is-idle' in cls('beta'), f'beta idle class {cls("beta")}')
                bars = page.evaluate("""(ids) => { const g = (id) => { const el=document.querySelector(`article[data-e130server="${id}"]`); return parseFloat(getComputedStyle(el, '::before').opacity) || 0; }; return {alpha:g(ids.a), bad:g(ids.b), off:g(ids.c), beta:g(ids.d)}; }""", {'a': ids['alpha'], 'b': ids['bad'], 'c': ids['off'], 'd': ids['beta']})
                e80.ok(bars['alpha'] >= 0.8 and bars['bad'] >= 0.8 and bars['off'] <= 0.5 and bars['beta'] <= 0.01, f'left status bars {bars}')
                e80.eq(page.locator('#e130ClientBox .e134-actions-inspect').count(), 2, 'inspect buttons group for tested servers with resources/prompts (alpha, off)')
            check('首开面板：导出/测试全部按钮、状态色条与卡片状态类（已连接/失败/停用/未测试）', t_open_and_cards)

            def t_close_interrupt_and_stagger():
                r = page.evaluate("() => { const m=document.getElementById('e130Mcp'); document.getElementById('e130Close').click(); return {cls:m.className, hid:m.hidden}; }")
                e80.ok('is-closing' in r['cls'] and r['hid'] is False, f'close enters is-closing without hiding instantly: {r}')
                page.wait_for_selector('#e130Mcp[hidden]', timeout=5000, state='attached')
                page.click('#e130McpNav')
                page.wait_for_selector('#e130Mcp.is-open:not([hidden])', timeout=3000)
                page.wait_for_function("() => document.querySelector('#e130ClientBox .e137-stagger') && document.querySelectorAll('#e130ClientBox .e137-stagger .e130-server').length === 4", timeout=5000)
                anim = page.evaluate("""() => Array.from(document.querySelectorAll('#e130ClientBox .e137-stagger .e130-server')).slice(0,3).map(el => { const c=getComputedStyle(el); return {name:c.animationName, delay:c.animationDelay, fill:c.animationFillMode}; })""")
                e80.eq(anim[0]['name'], 'e137CardIn', f'stagger animation name {anim}')
                e80.eq(anim[0]['delay'], '0s', 'card1 delay 0s'); e80.eq(anim[1]['delay'], '0.03s', 'card2 delay 30ms'); e80.eq(anim[2]['delay'], '0.055s', 'card3 delay 55ms')
                e80.eq(anim[0]['fill'], 'backwards', 'stagger fill backwards')
                # 关闭中途重开：取消关闭定时器，从当前状态反向回到打开
                mid = page.evaluate("() => { const m=document.getElementById('e130Mcp'); window.__E130.close(); const closing=m.classList.contains('is-closing'); window.__E130.open(); return {closing, open:m.classList.contains('is-open'), hid:m.hidden}; }")
                e80.ok(mid['closing'] and mid['open'] and mid['hid'] is False, f'interrupt reopen state {mid}')
                time.sleep(0.45)
                r2 = page.evaluate("() => { const m=document.getElementById('e130Mcp'); return {open:window.__E130.state().open, hid:m.hidden, cls:m.className}; }")
                e80.ok(r2['open'] is True and r2['hid'] is False and 'is-open' in r2['cls'] and 'is-closing' not in r2['cls'], f'reopen stays open after old timer window {r2}')
                page.wait_for_function("() => window.__E130.state().servers.length === 4 && !window.__E130.state().loading", timeout=10000)
            check('可打断弹层：关闭先 is-closing 延迟隐藏；关闭中途重开取消旧定时器并保持打开；重开首屏卡片非均匀错峰入场', t_close_interrupt_and_stagger)

            def t_focus_trap():
                info = page.evaluate("""() => { const m=document.getElementById('e130Mcp'); const f=Array.from(m.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])')).filter(el=>{ if (el.hidden) return false; if (el.checkVisibility && !el.checkVisibility({ checkVisibilityCSS:true, visibilityProperty:true })) return false; const r=el.getBoundingClientRect(); return r.width>0 && r.height>0; }); if (!f.length) return null; window.__e137First=f[0]; window.__e137Last=f[f.length-1]; window.__e137First.focus(); return {firstId:f[0].id, lastTag:window.__e137Last.tagName}; }""")
                e80.ok(info and info['firstId'] == 'e130Refresh', f'first focusable {info}')
                page.keyboard.press('Shift+Tab')
                e80.ok(page.evaluate("() => document.activeElement === window.__e137Last"), 'Shift+Tab on first wraps to last')
                page.keyboard.press('Tab')
                e80.ok(page.evaluate("() => document.activeElement === window.__e137First"), 'Tab on last wraps to first')
            check('焦点陷阱：弹层内首个可聚焦元素 Shift+Tab 回到末尾、末尾 Tab 回到开头', t_focus_trap)

            def t_form_draft_scroll():
                page.fill('#e130Name', '草稿保留测试')
                page.fill('#e130Url', 'https://example.invalid/mcp')
                page.fill('#e130Headers', '{"X-Draft":"1"}')
                before = page.evaluate("() => { const b=document.getElementById('e130Body'); return {top:b.scrollTop, max:b.scrollHeight-b.clientHeight}; }")
                e80.ok(before['top'] > 100, f'form area scrolled before copy {before}')
                page.evaluate("() => document.querySelector('[data-e130copy=\"endpoint\"]').click()")
                page.wait_for_function("() => window.__E130.state().notice && (window.__E130.state().notice.indexOf('已复制') >= 0 || window.__E130.state().notice.indexOf('Copied') >= 0)", timeout=5000)
                time.sleep(0.2)
                after = page.evaluate("() => { const b=document.getElementById('e130Body'); return {top:b.scrollTop, name:(document.getElementById('e130Name')||{}).value, url:(document.getElementById('e130Url')||{}).value, headers:(document.getElementById('e130Headers')||{}).value}; }")
                e80.eq(after['name'], '草稿保留测试', 'form name draft kept after re-render')
                e80.eq(after['url'], 'https://example.invalid/mcp', 'form url draft kept after re-render')
                e80.eq(after['headers'], '{"X-Draft":"1"}', 'form headers draft kept after re-render')
                e80.ok(abs(after['top'] - before['top']) <= 2, f'scroll position preserved across render: before={before["top"]} after={after["top"]}')
                # 编辑某服务器时切换 render 也保留草稿：点另一个服务器“查看”资源不会清空未保存草稿
                # 清理草稿，关闭编辑态（保持空表单）
                page.fill('#e130Name', ''); page.fill('#e130Url', ''); page.fill('#e130Headers', '')
                r = page.evaluate("() => { document.getElementById('e130Refresh').click(); return true; }")
                page.wait_for_function("() => window.__E130.state().notice === '' && !window.__E130.state().loading", timeout=10000)
            check('表单草稿与滚动保留：复制/刷新触发整页 render 后，未保存的名称/URL/请求头与滚动位置不丢', t_form_draft_scroll)

            def t_prompt_completion():
                page.click(art('alpha', ' [data-e132inspect="prompts"]'))
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'prompts' && !i.busy && i.items === 1; }", timeout=15000)
                e80.eq(page.locator('#e132InspectBox [data-e137complete="0"]').count(), 1, 'complete button on prompt with args')
                page.click('#e132InspectBox [data-e137complete="0"]')
                page.wait_for_selector('#e137CompleteBox', timeout=5000)
                e80.eq(page.input_value('#e137CompleteArg'), 'who', 'first argument preselected')
                page.fill('#e137CompleteValue', 'E')
                page.click('#e137CompleteBox [data-e137completionrun]')
                page.wait_for_function("() => { const c=window.__E130.state().inspect && window.__E130.state().inspect.complete; return c && c.ran && !c.busy && c.suggestions.length === 2; }", timeout=10000)
                chips = page.locator('#e137CompleteBox .e137-chip')
                e80.eq(chips.count(), 2, 'two completion chips')
                e80.eq(chips.nth(0).inner_text().strip(), '云枢', 'first suggestion'); e80.eq(chips.nth(1).inner_text().strip(), '云枢E133', 'second suggestion')
                page.eval_on_selector('#e137CompleteBox', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e137-desktop-complete.png'))
                page.click('#e137CompleteBox [data-e137suggestion="1"]')
                page.wait_for_function("() => { const i=window.__E130.state().inspect; if (!i) return false; try { return JSON.parse(i.args).who === '云枢E133'; } catch(e) { return false; } }", timeout=5000)
                e80.ok('云枢E133' in page.input_value('#e132PromptArgs'), 'suggestion filled into prompt args textarea')
                e80.ok(('已填入参数' in page.inner_text('#e130Notice') or 'Filled' in page.inner_text('#e130Notice')), 'filled notice shown')
                page.click('#e132InspectBox [data-e132promptget="0"]')
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.result && i.result.indexOf('Hello 云枢E133') >= 0 && !i.busy; }", timeout=15000)
                e80.ok('Hello 云枢E133' in page.inner_text('#e132InspectResult'), 'prompt result uses filled argument')
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
            check('提示词参数补全：补全按钮→选参数/填当前值→获取建议→点建议回填参数 JSON 并成功获取提示词', t_prompt_completion)

            def t_call_nested_big():
                # beta 首开未测试：先点单台「测试并拉取工具」，卡片变为已连接后才能打开调用面板
                page.click(art('beta', ' [data-e130test]'))
                page.wait_for_function(f"() => {{ const s=window.__E130.state(); return !s.testing && s.servers.some(x => x.id === '{ids['beta']}' && x.lastStatus === 'ok' && x.toolCount === 4); }}", timeout=20000)
                e80.ok('is-connected' in (page.get_attribute(art('beta'), 'class') or ''), 'beta card connected after single test')
                page.click(art('beta', ' [data-e130callopen]'))
                page.wait_for_function(f"() => {{ const c=window.__E130.state().call; return c && c.serverId === '{ids['beta']}'; }}", timeout=5000)
                e80.eq(page.locator('#e130CallTool option').count(), 4, 'beta exposes 4 tools (no allowlist)')
                page.select_option('#e130CallTool', 'nested_tool')
                page.wait_for_function("() => window.__E130.state().call.tool === 'nested_tool'", timeout=3000)
                sch = page.inner_text('#e136SchemaBox')
                e80.eq(page.locator('#e136SchemaBox .e136-prop').count(), 3, 'nested tool has 3 schema props')
                e80.ok(('数组项类型' in sch or 'items' in sch) and 'string' in sch, f'nested array items hint: {sch[:300]}')
                e80.ok(('对象字段' in sch or 'fields' in sch) and 'author' in sch and 'level' in sch, f'nested object fields hint: {sch[:300]}')
                tpl = json.loads(page.input_value('#e130CallArgs'))
                e80.eq(tpl.get('tags'), [], 'array template'); e80.eq(tpl.get('meta'), {'author': '', 'level': 0}, 'nested object template')
                page.fill('#e130CallArgs', '{"city":"赣州","tags":["a"],"meta":{"author":"qf","level":2}}')
                page.click(art('beta', ' [data-e130callrun]'))
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && !c.busy && c.resultView === 'content'; }", timeout=15000)
                e80.ok('NESTED_OK:赣州' in page.inner_text('#e130CallResult'), 'nested tool result content')
                page.eval_on_selector('#e130CallBox', "el => el.scrollIntoView({block:'start'})"); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e137-desktop-nested.png'))
                # 大结果：文本视图在客户端截断前保存，全文可读；原始 JSON 视图截断保留原始上限
                page.select_option('#e130CallTool', 'big_tool')
                page.wait_for_function("() => window.__E130.state().call.tool === 'big_tool'", timeout=3000)
                page.fill('#e130CallArgs', '{}')
                page.click(art('beta', ' [data-e130callrun]'))
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.tool === 'big_tool' && c.result && !c.busy && c.resultView === 'content'; }", timeout=15000)
                c = st()['call']
                e80.ok(len(c['result']) <= 6010 and '…' in c['result'], f'raw result capped ~6000: len={len(c["result"])}')
                e80.ok('_BIG_END' in c['contentText'] and len(c['contentText']) > 7000, f'contentText stored in full before truncation: len={len(c["contentText"])}')
                shown = page.inner_text('#e130CallResult')
                e80.ok('BIG_START_' in shown and '_BIG_END' in shown, 'content view shows full text beyond raw truncation')
                page.click('[data-e136view="raw"]')
                page.wait_for_function("() => window.__E130.state().call.resultView === 'raw'", timeout=3000)
                e80.ok('_BIG_END' not in page.inner_text('#e130CallResult'), 'raw view capped (no tail)')
                page.click('[data-e136view="content"]')
                page.wait_for_function("() => window.__E130.state().call.resultView === 'content'", timeout=3000)
            check('嵌套 Schema 提示（数组 items / 对象字段）与超长结果：文本视图保留完整内容，原始 JSON 仍按 6000 截断', t_call_nested_big)

            def t_calls_clear():
                page.click(art('alpha', ' [data-e130callopen]'))
                page.wait_for_function(f"() => {{ const c=window.__E130.state().call; return c && c.serverId === '{ids['alpha']}'; }}", timeout=5000)
                e80.eq(page.locator('#e130CallTool option').count(), 1, 'alpha allowlist limits to echo')
                page.fill('#e130CallArgs', '{"text":"E137-call"}')
                page.click(art('alpha', ' [data-e130callrun]'))
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.result.indexOf('ECHO:E137-call') >= 0 && !c.busy; }", timeout=15000)
                page.wait_for_function(f"() => window.__E130.state().servers.some(s => s.id === '{ids['alpha']}' && s.recentCalls.length === 1)", timeout=10000)
                page.click(art('alpha', ' [data-e132inspect="calls"]'))
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'calls'; }", timeout=5000)
                e80.eq(page.locator('#e132InspectBox [data-e137clearcalls]').count(), 1, 'clear calls button shown')
                page.fill('#e135CallSearch', 'zzz')
                page.wait_for_function("() => window.__E130.state().callQuery === 'zzz'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox .e135-noresult').count(), 1, 'call search filters out the row')
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
                page.click(art('alpha', ' [data-e132inspect="calls"]'))
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'calls'; }", timeout=5000)
                e80.eq(st()['callQuery'], '', 'reopening calls resets callQuery')
                e80.eq(page.input_value('#e135CallSearch'), '', 'call search input empty after reopen')
                page.once('dialog', lambda d: d.accept())
                page.click('#e132InspectBox [data-e137clearcalls]')
                page.wait_for_function(f"() => {{ const s=window.__E130.state(); return s.servers.some(x => x.id === '{ids['alpha']}' && x.recentCalls.length === 0) && s.inspect && s.inspect.kind === 'calls' && s.inspect.serverId === '{ids['alpha']}'; }}", timeout=10000)
                box = page.inner_text('#e132InspectBox')
                e80.ok(('还没有调用记录' in box or 'No calls yet' in box), f'empty calls state after clear: {box[:120]}')
                e80.ok(('已清空最近调用记录' in page.inner_text('#e130Notice') or 'cleared' in page.inner_text('#e130Notice').lower()), 'cleared notice')
                e80.eq(page.locator('#e132InspectBox [data-e137clearcalls]').count(), 0, 'clear button hidden once empty')
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
            check('清空调用记录：打开最近调用→确认清空→空态/提示/按钮消失；重开调用检查会重置搜索词', t_calls_clear)

            def t_test_all():
                page.click('[data-e137testall]')
                page.wait_for_function("() => { const s=window.__E130.state(); return s.testingAll === null && s.notice && (s.notice.indexOf('测试完成') >= 0 || s.notice.indexOf('Tests finished') >= 0); }", timeout=30000)
                s = st(); notice = s['notice']
                e80.ok('2' in notice and '1' in notice, f'test-all summary counts: {notice}')
                e80.ok(('2 个连接正常' in notice and '1 个失败' in notice and '1 个已停用' in notice) or '2 connected' in notice, f'test-all summary text: {notice}')
                byid = {x['id']: x for x in s['servers']}
                e80.eq(byid[ids['alpha']]['lastStatus'], 'ok', 'alpha ok'); e80.eq(byid[ids['beta']]['lastStatus'], 'ok', 'beta now ok')
                e80.eq(byid[ids['bad']]['lastStatus'], 'error', 'bad error'); e80.ok(byid[ids['off']]['lastStatus'] != 'error' and byid[ids['off']]['enabled'] is False, 'off untouched and still disabled')
                e80.ok('is-connected' in (page.get_attribute(art('beta'), 'class') or ''), 'beta card now connected')
                e80.ok('is-error' in (page.get_attribute(art('bad'), 'class') or ''), 'bad card error')
                btn = page.locator('[data-e137testall]')
                e80.ok(btn.is_enabled(), 'test-all button re-enabled')
                e80.ok(('测试全部' in btn.inner_text() or 'Test all' in btn.inner_text()), 'button label restored')
                e80.ok('e130-err' in (page.get_attribute('#e130Notice', 'class') or ''), 'notice uses error style when some fail')
                page.evaluate("() => { const b=document.getElementById('e130Body'); const c=document.getElementById('e130ClientBox'); const jb=document.querySelector('.e134-jumpbar'); const off=(jb?jb.getBoundingClientRect().height:0)+12; if(b&&c) b.scrollTop += c.getBoundingClientRect().top - b.getBoundingClientRect().top - off; else if(c) c.scrollIntoView({block:'start'}); }")
                time.sleep(2.7)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e137-desktop-card.png'))
            check('测试全部：逐个测试已启用服务器并汇总（2 正常 / 1 失败 / 1 停用跳过），卡片状态同步更新', t_test_all)

            def t_export_download():
                page.eval_on_selector('[data-e137export]', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.2)
                with page.expect_download(timeout=15000) as dl:
                    page.click('[data-e137export]')
                d = dl.value
                e80.eq(d.suggested_filename, 'yunshu-mcp-servers.json', 'download filename')
                path = SHOT_DIR / 'export-check.json'; d.save_as(str(path))
                j = json.loads(path.read_text())
                e80.eq(j.get('ok'), True); e80.eq(j.get('version'), 1); e80.eq(j.get('count'), 4, 'export count 4')
                names = sorted((j.get('mcpServers') or {}).keys())
                e80.eq(names, ['e137-alpha', 'e137-bad', 'e137-beta', 'e137-off'], f'export names {names}')
                a = j['mcpServers']['e137-alpha']
                e80.eq(a.get('headers'), {'X-Trace': 'e137'}, 'export headers'); e80.eq(a.get('allowedTools'), ['echo'], 'export allowedTools')
                e80.eq(a.get('allowedResources'), ['fake://doc/*'], 'export allowedResources'); e80.eq(a.get('allowedPrompts'), ['greet'], 'export allowedPrompts')
                e80.eq(j['mcpServers']['e137-off'].get('enabled'), False, 'export disabled flag')
                page.wait_for_function("() => { const n=window.__E130.state().notice || ''; return n.indexOf('已导出') >= 0 || n.indexOf('Exported') >= 0; }", timeout=5000)
                e80.ok('4' in page.inner_text('#e130Notice'), 'export notice mentions count')
            check('导出配置：点击后下载 yunshu-mcp-servers.json，内容含 4 台服务器及白名单/请求头/停用态', t_export_download)

            def t_reopen_resets():
                # 先制造残留状态：打开调用面板、填搜索、展开编辑
                page.click(art('beta', ' [data-e130callopen]'))
                page.wait_for_function(f"() => {{ const c=window.__E130.state().call; return c && c.serverId === '{ids['beta']}'; }}", timeout=5000)
                page.fill('#e135ServerSearch', 'beta')
                page.wait_for_function("() => window.__E130.state().serverQuery === 'beta'", timeout=3000)
                page.click(art('beta', ' [data-e130edit]'))
                page.wait_for_function(f"() => window.__E130.state().editing === '{ids['beta']}'", timeout=3000)
                page.fill('#e130Name', '临时编辑名字')
                page.evaluate("() => document.getElementById('e130Close').click()")
                page.wait_for_selector('#e130Mcp[hidden]', timeout=5000, state='attached')
                page.click('#e130McpNav')
                page.wait_for_selector('#e130Mcp.is-open:not([hidden])', timeout=3000)
                page.wait_for_function("() => window.__E130.state().servers.length === 4 && !window.__E130.state().loading", timeout=10000)
                s = st()
                e80.eq(s['notice'], '', 'notice cleared on reopen'); e80.eq(s['call'], None, 'call box closed on reopen')
                e80.eq(s['inspect'], None, 'inspect closed on reopen'); e80.eq(s['editing'], '', 'editing cleared on reopen')
                e80.eq(s['serverQuery'], '', 'server query cleared'); e80.eq(s['callQuery'], '', 'call query cleared'); e80.eq(s['serverStatus'], 'all', 'status filter reset')
                e80.eq(page.input_value('#e130Name'), '', 'form draft discarded on reopen (not restored from closed session)')
                e80.eq(page.locator('#e130CallBox').count(), 0, 'call box gone')
                e80.eq(page.locator('#e132InspectBox').count(), 0, 'inspect box gone')
                e80.eq(page.locator('#e135ServerSearch').input_value(), '', 'search input empty')
            check('重开重置：关闭再打开后 notice/调用面板/检查面板/编辑态/搜索筛选/草稿全部清空', t_reopen_resets)

            def t_reduced_motion():
                ctx2 = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                e80.add_cookie(ctx2, srv.base, admin)
                p2 = ctx2.new_page()
                p2.on('pageerror', lambda e: page_errors.append('reduced: ' + str(e)))
                p2.goto(srv.base, wait_until='domcontentloaded')
                p2.wait_for_selector('#e130McpNav', timeout=20000)
                p2.click('#e130McpNav')
                p2.wait_for_function("() => window.__E130 && window.__E130.state().servers.length === 4 && !window.__E130.state().loading", timeout=15000)
                r = p2.evaluate("() => { const card=document.querySelector('#e130Mcp .e130-card'); const scrim=document.querySelector('#e130Mcp'); const cc=getComputedStyle(card), cs=getComputedStyle(scrim); return {ctd:cc.transitionDuration, ctp:cc.transitionProperty, sAn:cs.animationName, sAnim:cc.animationName}; }")
                e80.ok(r['ctp'] == 'none' or all(x.strip() in ('0s', '0ms', '0', '1e-05s') for x in r['ctd'].split(',')), f'reduced motion card transition {r}')
                e80.ok(r['sAn'] == 'none' and r['sAnim'] == 'none', f'reduced motion animations off {r}')
                p2.evaluate("() => document.getElementById('e130Close').click()")
                p2.wait_for_selector('#e130Mcp[hidden]', timeout=1000, state='attached')
                p2.close(); ctx2.close()
            check('prefers-reduced-motion：滑入/淡入与错峰动画关闭，关闭弹层立即隐藏', t_reduced_motion)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.35)
                # 面板在 t_reopen_resets 后保持打开；移动端侧栏入口收起，直接按 390×844 视口校验底部弹层布局
                page.wait_for_selector('#e130Mcp.is-open:not([hidden])', timeout=3000)
                page.wait_for_function("() => window.__E130.state().servers.length === 4 && !window.__E130.state().loading", timeout=10000)
                time.sleep(0.4)
                geom = page.evaluate("""() => { const card=document.querySelector('#e130Mcp .e130-card').getBoundingClientRect(); const body=document.getElementById('e130Body'); const ex=document.querySelector('[data-e137export]').getBoundingClientRect(); const ta=document.querySelector('[data-e137testall]').getBoundingClientRect(); return {cw:card.width, ch:card.height, cy:card.y, over:body.scrollWidth-body.clientWidth, dw:document.documentElement.scrollWidth, dc:document.documentElement.clientWidth, exH:ex.height, taH:ta.height, exR:ex.right, taR:ta.right, bodyR:body.getBoundingClientRect().right}; }""")
                e80.ok(geom['cw'] <= 391 and geom['ch'] <= 845 and geom['cy'] >= 0, f'mobile sheet geom {geom}')
                e80.ok(geom['over'] <= 1 and geom['dw'] <= geom['dc'] + 1, f'mobile overflow {geom}')
                e80.ok(geom['exH'] >= 34 and geom['taH'] >= 34, f'mobile export/test-all touch heights {geom}')
                e80.ok(geom['exR'] <= geom['bodyR'] + 1 and geom['taR'] <= geom['bodyR'] + 1, f'mobile toolbar buttons within body width {geom}')
                # 移动端补全面板：单列布局、按钮/chip 触控 ≥34、不溢出
                page.click(art('alpha', ' [data-e132inspect="prompts"]'))
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'prompts' && !i.busy && i.items === 1; }", timeout=15000)
                page.click('#e132InspectBox [data-e137complete="0"]')
                page.wait_for_selector('#e137CompleteBox', timeout=5000)
                page.fill('#e137CompleteValue', 'E')
                page.click('#e137CompleteBox [data-e137completionrun]')
                page.wait_for_function("() => { const c=window.__E130.state().inspect && window.__E130.state().inspect.complete; return c && c.ran && !c.busy && c.suggestions.length === 2; }", timeout=10000)
                mg = page.evaluate("""() => { const box=document.getElementById('e137CompleteBox').getBoundingClientRect(); const body=document.getElementById('e130Body'); const chip=document.querySelector('#e137CompleteBox .e137-chip').getBoundingClientRect(); const run=document.querySelector('#e137CompleteBox [data-e137completionrun]').getBoundingClientRect(); const link=document.querySelector('#e137CompleteBox [data-e137completeclose]'); return {boxR:box.right, bodyR:body.getBoundingClientRect().right, chipH:chip.height, runH:run.height, linkH:link.getBoundingClientRect().height, over:body.scrollWidth-body.clientWidth}; }""")
                e80.ok(mg['boxR'] <= mg['bodyR'] + 1 and mg['over'] <= 1, f'mobile completion overflow {mg}')
                e80.ok(mg['chipH'] >= 34 and mg['runH'] >= 34 and mg['linkH'] >= 34, f'mobile completion touch targets {mg}')
                page.eval_on_selector('#e137CompleteBox', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e137-mobile-complete.png'))
                # 下拉关闭手势：小幅下拉回弹；大幅下拉关闭
                head = page.locator('#e130Mcp .e130-head').bounding_box()
                hx, hy = head['x'] + 34, head['y'] + head['height'] / 2
                # 小幅慢拖：显式分步 + 间隔，避免 CI 上瞬时 34px 位移被速度判定为快速下滑而关闭
                page.mouse.move(hx, hy); page.mouse.down()
                for step in range(1, 5):
                    page.mouse.move(hx, hy + step * 8.5)
                    time.sleep(0.05)
                mid = page.evaluate("() => { const m=document.getElementById('e130Mcp'), c=m.querySelector('.e130-card'); return {drag:m.classList.contains('is-dragging'), tf:c.style.transform}; }")
                e80.ok(mid['drag'] and 'translate3d' in mid['tf'], f'drag applies 1:1 transform {mid}')
                page.mouse.up(); time.sleep(0.4)
                rb = page.evaluate("() => { const m=document.getElementById('e130Mcp'), c=m.querySelector('.e130-card'); return {hid:m.hidden, drag:m.classList.contains('is-dragging'), tf:c.style.transform, open:m.classList.contains('is-open')}; }")
                e80.ok(rb['hid'] is False and rb['drag'] is False and rb['tf'] == '' and rb['open'] is True, f'small drag snaps back without closing {rb}')
                page.mouse.move(hx, hy); page.mouse.down(); page.mouse.move(hx, hy + 240, steps=10)
                big = page.evaluate("() => { const m=document.getElementById('e130Mcp'), c=m.querySelector('.e130-card'); return {drag:m.classList.contains('is-dragging'), tf:c.style.transform}; }")
                e80.ok(big['drag'] and 'translate3d' in big['tf'], f'big drag transform {big}')
                page.mouse.up()
                page.wait_for_selector('#e130Mcp[hidden]', timeout=3000, state='attached')
                closed = page.evaluate("() => { const m=document.getElementById('e130Mcp'), c=m.querySelector('.e130-card'); return {open:window.__E130.state().open, tf:c.style.transform, op:c.style.opacity, bg:m.style.backgroundColor, cls:m.className}; }")
                e80.ok(closed['open'] is False and closed['tf'] == '' and closed['op'] == '' and closed['bg'] == '' and 'is-closing' not in closed['cls'] and 'is-dragging' not in closed['cls'], f'cleanup after drag close {closed}')
                page.set_viewport_size({'width': 1440, 'height': 900}); time.sleep(0.2)
            check('移动端 390×844：底部弹层无溢出、导出/测试全部与补全控件触控≥34px、下拉 1:1 跟手、小幅回弹/大幅关闭并清理样式', t_mobile)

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
    print(f'E137 UI 结果：{ok}/{len(results)} 通过；截图 {SHOT_DIR}')
    if ok != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()