#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E130 UI：MCP 接入面板（服务端信息 + 外部 MCP 服务器添加/测试/调用/导入/删除/移动端布局）。"""
import importlib.util, json, sys, threading, time, urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e130mod', str(ROOT / 'tests' / 'e130-mcp-check.py'))
e130 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e130)

SHOT_DIR = ROOT / '.tasks' / 'e130-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise
    srv = e80.Server(prefix='e130ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e130.free_port()), e130.FakeHttpMcp)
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

            def t_open():
                page.click('#e130McpNav')
                page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000)
                page.wait_for_function("() => window.__E130 && window.__E130.state().info && !window.__E130.state().loading", timeout=15000)
                st = page.evaluate("() => window.__E130.state()")
                e80.eq(st['info']['endpoint'], '/mcp', 'endpoint')
                e80.ok(st['info']['toolCount'] >= 25, f"toolCount {st['info']}")
                e80.eq(page.inner_text('#e130Endpoint'), srv.base + '/mcp', 'endpoint text')
                e80.ok('查看' in page.inner_text('#e130ServerBox details summary') or 'View' in page.inner_text('#e130ServerBox details summary'), 'tool details summary')
                e80.ok(page.locator('#e130Body .e130-tool').count() >= 25, 'tool grid rendered')
                # copy endpoint
                page.click('[data-e130copy="endpoint"]')
                page.wait_for_function("() => window.__E130.state().notice && /复制|Copied/.test(window.__E130.state().notice)", timeout=5000)
                val = page.evaluate("() => navigator.clipboard.readText()")
                e80.eq(val, srv.base + '/mcp', 'clipboard endpoint')
                # copy direct URL with token for single-URL AI clients
                page.click('[data-e130copy="url"]')
                page.wait_for_function("() => window.__E130.state().notice && /复制|Copied/.test(window.__E130.state().notice)", timeout=5000)
                val2 = page.evaluate("() => navigator.clipboard.readText()")
                e80.eq(val2, srv.base + '/mcp?token=' + urllib.parse.quote(srv.token, safe=''), 'clipboard direct url with token')
            check('入口与弹窗：端点和工具清单渲染、复制端点与直连地址', t_open)

            def t_add_test():
                page.fill('#e130Name', 'ui-fake')
                page.fill('#e130Url', f'http://127.0.0.1:{fp}/fake-mcp')
                page.fill('#e130Headers', '{"X-Test-Header":"hello-mcp"}')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-fake' && s.lastStatus === 'ok' && s.toolCount === 2)", timeout=20000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-fake'][0]
                e80.eq(sorted(rec['tools']), ['add', 'echo'], 'tools cached')
                e80.ok('连接正常' in page.inner_text(f'article[data-e130server="{rec["id"]}"]'), 'status badge')
                page.screenshot(path=str(SHOT_DIR / 'mcp-desktop.png'))
            check('添加外部 HTTP MCP 服务器并自动测试、刷新工具', t_add_test)

            def t_call():
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-fake'][0]
                page.click(f'article[data-e130server="{rec["id"]}"] [data-e130callopen]')
                page.wait_for_selector('#e130CallBox', timeout=5000)
                page.select_option('#e130CallTool', 'echo')
                page.fill('#e130CallArgs', '{"text":"页面调用"}')
                page.click(f'#e130CallBox [data-e130callrun="{rec["id"]}"]')
                page.wait_for_function("() => { const c = window.__E130.state().call; return c && c.result && !c.error; }", timeout=15000)
                st = page.evaluate("() => window.__E130.state()")
                e80.ok('ECHO:页面调用' in st['call']['result'], f"call result {st['call']}")
                e80.eq(st['call']['resultOk'], True)
                e80.ok(any(c[0] == 'echo' and c[1].get('text') == '页面调用' and c[2] == 'hello-mcp' for c in e130.FakeHttpMcp.calls), 'headers passed in UI call')
                # invalid JSON args yields inline error, no network crash
                page.fill('#e130CallArgs', '{bad')
                page.click(f'#e130CallBox [data-e130callrun="{rec["id"]}"]')
                page.wait_for_function("() => { const c = window.__E130.state().call; return c && c.error; }", timeout=5000)
            check('弹窗内调用外部 MCP 工具（echo + 非法 JSON 校验）', t_call)

            def t_import_delete():
                # 展开导入 details 并导入
                page.evaluate("() => { const el = document.querySelector('#e130ServerForm details'); if (el) el.open = true; }")
                page.fill('#e130Import', json.dumps({'mcpServers': {'ui-imported': {'url': f'http://127.0.0.1:{fp}/fake-mcp'}}}))
                page.click('[data-e130import]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-imported')", timeout=10000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-imported'][0]
                page.once('dialog', lambda d: d.accept())
                page.click(f'article[data-e130server="{rec["id"]}"] [data-e130del]')
                page.wait_for_function("() => !window.__E130.state().servers.some(s => s.name === 'ui-imported')", timeout=10000)
            check('导入 mcpServers JSON 与确认删除', t_import_delete)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844})
                time.sleep(0.3)
                box = page.eval_on_selector('#e130Mcp .e130-card', "el => { const r = el.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; }")
                e80.ok(box['w'] <= 391, f"mobile card width {box}")
                e80.ok(box['y'] >= 0 and box['h'] <= 845, f"mobile card height {box}")
                ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
                e80.ok(ov['sw'] <= ov['cw'] + 1, f"horizontal overflow {ov}")
                page.screenshot(path=str(SHOT_DIR / 'mcp-mobile.png'))
                page.click('#e130Close')
                page.wait_for_selector('#e130Mcp[hidden]', timeout=5000, state='attached')
            check('移动端 390×844 底部弹层与无横向溢出', t_mobile)

            def t_no_errors():
                e80.eq(page_errors, [], 'page errors')
                # 排除外部字体/静态资源噪声，只允许非 JS 资源告警；本测试中应无 console error
                e80.eq(console_errors, [], 'console errors')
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
    if failed:
        for n, _, e in failed: print('FAILED:', n, '::', str(e))
        sys.exit(1)

if __name__ == '__main__':
    main()