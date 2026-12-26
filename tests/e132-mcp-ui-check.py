#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E132 UI：外部 MCP 资源/提示词浏览（读取、带参获取）与最近调用历史。"""
import importlib.util, sys, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e131mod', str(ROOT / 'tests' / 'e131-mcp-enhance-check.py'))
e131 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e131)
SHOT_DIR = ROOT / '.tasks' / 'e132-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise
    srv = e80.Server(prefix='e132ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e131.free_port()), e131.FakeMcpE131)
    fp = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    browser = None; page_errors = []; console_errors = []
    try:
        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1360, 'height': 900}, permissions=['clipboard-read', 'clipboard-write'])
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function('() => window.YUNSHU_ME || window.E10', timeout=20000)
            page.wait_for_selector('#e130McpNav', timeout=20000)
            page.click('#e130McpNav')
            page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000)
            page.wait_for_function("() => window.__E130 && window.__E130.state().info && !window.__E130.state().loading", timeout=15000)
            page.wait_for_function("() => ['E132', 'E133', 'E134', 'E135', 'E136', 'E137', 'E138'].includes(window.__E130.version)", timeout=10000)

            state = {}
            def t_add_and_call():
                page.fill('#e130Name', 'ui-e132')
                page.fill('#e130Url', f'http://127.0.0.1:{fp}/mcp')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-e132' && s.lastStatus === 'ok' && s.toolCount === 2)", timeout=20000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-e132'][0]; sid = rec['id']; state['sid'] = sid
                e80.eq(rec['resourceCount'], 1, 'resourceCount'); e80.eq(rec['promptCount'], 1, 'promptCount')
                e80.eq(rec['recentCalls'], [], 'no calls initially')
                # run a real tool call to populate history
                page.click(f'article[data-e130server="{sid}"] [data-e130callopen]')
                page.wait_for_selector('#e130CallBox', timeout=5000)
                page.select_option('#e130CallTool', 'echo')
                page.fill('#e130CallArgs', '{"text":"E132 call"}')
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c = window.__E130.state().call; return c && c.result && !c.error && c.result.indexOf('ECHO:E132 call') >= 0; }", timeout=15000)
                page.wait_for_function(f"() => window.__E130.state().servers.some(s => s.id === '{sid}' && (s.recentCalls || []).length === 1)", timeout=10000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['id'] == sid][0]
                e80.eq(rec['recentCalls'][0]['tool'], 'echo'); e80.eq(rec['recentCalls'][0]['ok'], True)
                txt = page.inner_text(f'article[data-e130server="{sid}"]')
                e80.ok('最近调用 1' in txt, f'card recent calls button: {txt}')
            check('添加服务器并调用一次工具：卡片出现「最近调用 1」', t_add_and_call)

            def t_resources():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="resources"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'resources' && !i.busy && i.items === 1; }", timeout=15000)
                box_txt = page.inner_text('#e132InspectBox')
                e80.ok('Doc One' in box_txt and 'fake://doc/1' in box_txt, f'resource item rendered: {box_txt}')
                page.click('#e132InspectBox [data-e132read="0"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.result && i.result.indexOf('FAKE RESOURCE fake://doc/1') >= 0; }", timeout=15000)
                res_txt = page.inner_text('#e132InspectResult')
                e80.ok('FAKE RESOURCE fake://doc/1' in res_txt, f'resource content rendered: {res_txt}')
            check('浏览外部资源并读取内容', t_resources)

            def t_prompts():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="prompts"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'prompts' && !i.busy && i.items === 1; }", timeout=15000)
                txt = page.inner_text('#e132InspectBox')
                e80.ok('greet' in txt and 'who*' in txt, f'prompt item rendered: {txt}')
                page.fill('#e132PromptArgs', '{"who":"云枢E132"}')
                page.click('#e132InspectBox [data-e132promptget="0"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.result && i.result.indexOf('Hello 云枢E132') >= 0; }", timeout=15000)
                res_txt = page.inner_text('#e132InspectResult')
                e80.ok('Hello 云枢E132' in res_txt, f'prompt result rendered: {res_txt}')
                page.eval_on_selector('#e132InspectResult', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.2)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e132-desktop.png'))
            check('浏览外部提示词并带 JSON 参数获取消息', t_prompts)

            def t_calls_view():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="calls"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'calls'; }", timeout=10000)
                txt = page.inner_text('#e132InspectBox')
                e80.ok('最近工具调用' in txt and 'echo' in txt and '成功' in txt, f'calls view: {txt}')
                page.click('#e132InspectBox [data-e132inspectclose]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
            check('查看最近调用历史并收起', t_calls_view)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.3)
                box = page.eval_on_selector('#e130Mcp .e130-card', "el => { const r = el.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; }")
                e80.ok(box['w'] <= 391 and box['y'] >= 0 and box['h'] <= 845, f'mobile card {box}')
                ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                e80.ok(ov['sw'] <= ov['cw'] + 1, f'overflow {ov}')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e132-mobile.png'))
                page.click('#e130Close'); page.wait_for_selector('#e130Mcp[hidden]', timeout=5000, state='attached')
            check('移动端 390×844 布局与关闭', t_mobile)

            def t_no_errors():
                e80.eq(page_errors, [], 'page errors'); e80.eq(console_errors, [], 'console errors')
            check('控制台无 JS 报错', t_no_errors)
    finally:
        try: fake.shutdown(); fake.server_close()
        except Exception: pass
        try:
            if browser: browser.close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
    failed = [r for r in results if not r[1]]
    print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
    if failed: sys.exit(1)

if __name__ == '__main__':
    main()
