#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E131 UI：MCP 接入增强（白名单、能力计数、编辑、停用/启用、调用下拉过滤、移动端）。"""
import importlib.util, sys, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e131mod', str(ROOT / 'tests' / 'e131-mcp-enhance-check.py'))
e131 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e131)
SHOT_DIR = ROOT / '.tasks' / 'e131-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise
    srv = e80.Server(prefix='e131ui', extra_cfg={'quotaGB': 0.05}); srv.start()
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
            page.wait_for_function("() => /^E13[12345678]$/.test(window.__E130.version || '')", timeout=10000)

            def t_add_allowlist():
                page.fill('#e130Name', 'ui-e131')
                page.fill('#e130Url', f'http://127.0.0.1:{fp}/mcp')
                page.fill('#e130Allowed', 'echo')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-e131' && s.lastStatus === 'ok' && s.toolCount === 2)", timeout=20000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-e131'][0]
                e80.eq(sorted(rec['tools']), ['add', 'echo'], 'pagination merged')
                e80.eq(rec['allowedTools'], ['echo'], 'allowedTools')
                e80.eq(rec['resourceCount'], 1, 'resourceCount'); e80.eq(rec['promptCount'], 1, 'promptCount')
                txt = page.inner_text(f'article[data-e130server="{rec["id"]}"]')
                e80.ok('白名单 1' in txt and '资源 1' in txt and '提示词 1' in txt, f'card capability text: {txt}')
                # call box only shows allowed tool
                page.click(f'article[data-e130server="{rec["id"]}"] [data-e130callopen]')
                page.wait_for_selector('#e130CallBox', timeout=5000)
                opts = page.eval_on_selector_all('#e130CallTool option', 'els => els.map(e => e.value)')
                e80.eq(opts, ['echo'], f'call dropdown filtered {opts}')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e131-desktop.png'))
            check('添加服务器：白名单、能力计数（工具/资源/提示词）与调用下拉过滤', t_add_allowlist)

            def t_edit():
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-e131'][0]
                sid = rec['id']
                page.click(f'article[data-e130server="{sid}"] [data-e130edit]')
                page.wait_for_function("() => window.__E130.state().editing", timeout=5000)
                e80.eq(page.input_value('#e130Name'), 'ui-e131', 'edit prefill name')
                e80.eq(page.input_value('#e130Url'), f'http://127.0.0.1:{fp}/mcp', 'edit prefill url')
                e80.eq(page.input_value('#e130Allowed'), 'echo', 'edit prefill allowlist')
                e80.ok('编辑' in page.inner_text('#e130ServerForm h3'), 'edit title')
                page.fill('#e130Name', 'ui-e131-edited')
                page.fill('#e130Allowed', '')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-e131-edited' && s.lastStatus === 'ok' && s.toolCount === 2)", timeout=20000)
                st = page.evaluate("() => window.__E130.state()")
                matches = [s for s in st['servers'] if s['id'] == sid]
                e80.eq(len(matches), 1, 'edit does not duplicate')
                e80.eq(matches[0]['allowedTools'], [], 'allowlist cleared')
                e80.eq(st['editing'], '', 'editing reset')
                # now call add via dropdown (allowlist empty = all); call box stayed open across edit
                page.wait_for_selector('#e130CallBox', timeout=5000)
                e80.eq(sorted(page.eval_on_selector_all('#e130CallTool option', 'els => els.map(e => e.value)')), ['add', 'echo'], 'all tools selectable after clear')
                page.select_option('#e130CallTool', 'add')
                page.fill('#e130CallArgs', '{"a":4,"b":6}')
                page.click(f'#e130CallBox [data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c = window.__E130.state().call; return c && c.result && !c.error; }", timeout=15000)
                st = page.evaluate("() => window.__E130.state()")
                e80.ok('10' in st['call']['result'], f"add call result {st['call']}")
            check('编辑服务器：回填表单、改名清空白名单、不重复并自动重测', t_edit)

            def t_toggle():
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-e131-edited'][0]; sid = rec['id']
                page.click(f'article[data-e130server="{sid}"] [data-e130toggle]')
                page.wait_for_function(f"() => window.__E130.state().servers.some(s => s.id === '{sid}' && s.enabled === false)", timeout=10000)
                txt = page.inner_text(f'article[data-e130server="{sid}"]')
                e80.ok('已停用' in txt and '启用' in txt, f'disabled badge/button {txt}')
                e80.ok(page.is_disabled(f'article[data-e130server="{sid}"] [data-e130callopen]'), 'call disabled when server disabled')
                page.click(f'article[data-e130server="{sid}"] [data-e130toggle]')
                page.wait_for_function(f"() => window.__E130.state().servers.some(s => s.id === '{sid}' && s.enabled === true)", timeout=10000)
                e80.ok('停用' in page.inner_text(f'article[data-e130server="{sid}"]'), 'toggle back label')
            check('停用/启用服务器：徽标、按钮状态与恢复', t_toggle)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.3)
                box = page.eval_on_selector('#e130Mcp .e130-card', "el => { const r = el.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; }")
                e80.ok(box['w'] <= 391 and box['y'] >= 0 and box['h'] <= 845, f'mobile card {box}')
                ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                e80.ok(ov['sw'] <= ov['cw'] + 1, f'overflow {ov}')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e131-mobile.png'))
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
