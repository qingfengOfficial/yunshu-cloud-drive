#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E133 UI：外部 MCP 资源/提示词白名单表单、资源模板浏览与编辑回填。"""
import importlib.util, sys, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e133mod', str(ROOT / 'tests' / 'e133-mcp-allowlist-check.py'))
e133 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e133)
SHOT_DIR = ROOT / '.tasks' / 'e133-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise
    srv = e80.Server(prefix='e133ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e133.e131.free_port()), e133.FakeMcpE133)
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
            page.wait_for_function("() => ['E133', 'E134', 'E135', 'E136', 'E137', 'E138'].includes(window.__E130.version)", timeout=10000)

            state = {}
            def t_add_with_allowlists():
                page.fill('#e130Name', 'ui-e133')
                page.fill('#e130Url', f'http://127.0.0.1:{fp}/mcp')
                e80.ok(page.is_visible('#e130AllowedResources') and page.is_visible('#e130AllowedPrompts'), 'allowlist inputs visible')
                page.fill('#e130AllowedResources', 'fake://doc/*')
                page.fill('#e130AllowedPrompts', 'greet')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-e133' && s.lastStatus === 'ok' && s.resourceTemplateCount === 2)", timeout=20000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-e133'][0]; sid = rec['id']; state['sid'] = sid
                e80.eq(rec['allowedResources'], ['fake://doc/*'], 'allowedResources state')
                e80.eq(rec['allowedPrompts'], ['greet'], 'allowedPrompts state')
                e80.eq(rec['resourceCount'], 2, 'cached resourceCount'); e80.eq(rec['promptCount'], 2, 'cached promptCount')
                e80.eq(rec['resourceTemplateCount'], 2, 'resourceTemplateCount')
                txt = page.inner_text(f'article[data-e130server="{sid}"]')
                e80.ok('资源 2' in txt and '提示词 2' in txt and '资源白名单 1' in txt and '提示词白名单 1' in txt, f'card text {txt}')
            check('添加服务器：资源/提示词白名单与模板计数显示', t_add_with_allowlists)

            def t_browse_filtered_and_templates():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="resources"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'resources' && !i.busy && i.items === 1 && i.templates === 2; }", timeout=15000)
                txt = page.inner_text('#e132InspectBox')
                e80.ok('资源模板' in txt and 'Doc template' in txt and 'fake://doc/{id}' in txt, f'templates rendered: {txt}')
                e80.ok('Doc One' in txt and 'Secret Two' not in txt and 'fake://secret/2' not in txt, f'resource filtered: {txt}')
                page.click('#e132InspectBox [data-e132read="0"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.result && i.result.indexOf('FAKE RESOURCE fake://doc/1') >= 0; }", timeout=15000)
                e80.ok('FAKE RESOURCE fake://doc/1' in page.inner_text('#e132InspectResult'), 'resource content')
                page.eval_on_selector('#e132InspectResult', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.2)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e133-desktop.png'))
            check('资源浏览：显示资源模板，资源列表按白名单过滤并可读取', t_browse_filtered_and_templates)

            def t_prompts_filtered():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="prompts"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'prompts' && !i.busy && i.items === 1; }", timeout=15000)
                txt = page.inner_text('#e132InspectBox')
                e80.ok('greet' in txt and 'secret_prompt' not in txt, f'prompt filtered: {txt}')
                page.fill('#e132PromptArgs', '{"who":"云枢E133"}')
                page.click('#e132InspectBox [data-e132promptget="0"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.result && i.result.indexOf('Hello 云枢E133') >= 0; }", timeout=15000)
                e80.ok('Hello 云枢E133' in page.inner_text('#e132InspectResult'), 'prompt message')
            check('提示词浏览：列表按白名单过滤并可带参获取', t_prompts_filtered)

            def t_edit_prefill_and_switch():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e130edit]')
                page.wait_for_function("() => window.__E130.state().editing", timeout=5000)
                e80.eq(page.input_value('#e130AllowedResources'), 'fake://doc/*', 'edit prefill allowedResources')
                e80.eq(page.input_value('#e130AllowedPrompts'), 'greet', 'edit prefill allowedPrompts')
                page.fill('#e130AllowedResources', 'fake://secret/2')
                page.fill('#e130AllowedPrompts', 'secret_prompt')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function(f"() => window.__E130.state().servers.some(s => s.id === '{sid}' && s.lastStatus === 'ok' && s.resourceTemplateCount === 2 && (s.allowedResources || [])[0] === 'fake://secret/2')", timeout=20000)
                # resources now reveal Secret Two only
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="resources"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'resources' && !i.busy && i.items === 1 && i.templates === 2; }", timeout=15000)
                txt = page.inner_text('#e132InspectBox')
                e80.ok('Secret Two' in txt and 'Doc One' not in txt, f'edited resource allowlist: {txt}')
                page.click('#e132InspectBox [data-e132read="0"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.result && i.result.indexOf('SECRET RESOURCE fake://secret/2') >= 0; }", timeout=15000)
                e80.ok('SECRET RESOURCE fake://secret/2' in page.inner_text('#e132InspectResult'), 'read after edit')
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="prompts"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'prompts' && !i.busy && i.items === 1; }", timeout=15000)
                ptxt = page.inner_text('#e132InspectBox')
                e80.ok('secret_prompt' in ptxt and 'greet' not in ptxt, f'edited prompt allowlist: {ptxt}')
            check('编辑服务器：回填资源/提示词白名单，保存重测后过滤结果同步切换', t_edit_prefill_and_switch)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.3)
                box = page.eval_on_selector('#e130Mcp .e130-card', "el => { const r = el.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; }")
                e80.ok(box['w'] <= 391 and box['y'] >= 0 and box['h'] <= 845, f'mobile card {box}')
                ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                e80.ok(ov['sw'] <= ov['cw'] + 1, f'overflow {ov}')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e133-mobile.png'))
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
