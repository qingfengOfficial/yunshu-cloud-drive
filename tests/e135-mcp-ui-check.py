#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E135 UI：MCP 面板检索与筛选（服务器搜索、状态筛选、/ 聚焦、最近调用搜索与状态筛选、空态清除、移动端）。"""
import importlib.util, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e135mod', str(ROOT / 'tests' / 'e135-mcp-search-check.py'))
e135 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e135)
e133 = e135.e133
SHOT_DIR = ROOT / '.tasks' / 'e135-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e135ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e133.e131.free_port()), e133.FakeMcpE133)
    fp = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    browser = None; page_errors = []; console_errors = []; ids = {}
    try:
        def mk(name, body):
            st, j, h = e80.japi(srv, 'POST', '/mcp-servers', body, tok=srv.token); e80.eq(st, 200, f'create {name} {st} {j}'); return j['server']['id']
        ids['A'] = mk('Alpha Search HTTP', {'name': 'Alpha Search HTTP', 'transport': 'http', 'url': f'http://127.0.0.1:{fp}/mcp', 'allowedResources': ['fake://doc/*'], 'allowedPrompts': ['greet']})
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["A"]}/test', {}, tok=srv.token); e80.ok(j.get('ok'), f'A test {j}')
        ids['B'] = mk('Beta Broken Bridge', {'name': 'Beta Broken Bridge', 'transport': 'stdio', 'command': 'definitely-not-a-command-e135', 'args': ['--search']})
        st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["B"]}/test', {}, tok=srv.token); e80.ok(not j.get('ok'), 'B failed test')
        ids['C'] = mk('Gamma Idle', {'name': 'Gamma Idle', 'transport': 'stdio', 'command': 'node', 'args': ['echo-server.js']})
        ids['D'] = mk('Delta Disabled', {'name': 'Delta Disabled', 'transport': 'http', 'url': 'http://127.0.0.1:9/mcp'})
        st, j, h = e80.japi(srv, 'PATCH', f'/mcp-servers/{ids["D"]}', {'enabled': False}, tok=srv.token); e80.eq(st, 200)

        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function('() => window.YUNSHU_ME || window.E10', timeout=20000)
            page.wait_for_selector('#e130McpNav', timeout=20000)
            page.click('#e130McpNav')
            page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000)
            page.wait_for_function("() => window.__E130 && ['E135','E136','E137','E138'].includes(window.__E130.version) && window.__E130.state().info && !window.__E130.state().loading", timeout=15000)
            page.wait_for_function("() => window.__E130.state().servers.length === 4", timeout=10000)

            def card_ids():
                return page.evaluate("() => Array.from(document.querySelectorAll('#e130ClientBox article.e130-server')).map(x => x.dataset.e130server)")
            def goto_toolbar():
                page.click('[data-e134jump="e130ClientBox"]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), c=document.querySelector('#e130ClientBox .e135-toolbar').getBoundingClientRect(); return c.top >= r.top - 1 && c.top - r.top <= 170; }", timeout=4000)

            def t_toolbar():
                html = (ROOT / 'index.html').read_text()
                for tok in ['<style id="e135-mcp-style">', '.e135-search input:focus', '.e135-fbtn:active', '@media (prefers-reduced-motion: reduce)', '.e135-empty']:
                    e80.ok(tok in html, f'missing E135 token: {tok}')
                goto_toolbar()
                e80.eq(page.locator('#e135ServerSearch').count(), 1, 'server search input')
                e80.eq(page.locator('#e130ClientBox .e135-filters .e135-fbtn').count(), 5, '5 status filters')
                labels = page.evaluate("() => Array.from(document.querySelectorAll('#e130ClientBox .e135-fbtn')).map(b => b.innerText.replace(/\\s+/g,' ').trim())")
                e80.ok(any(('全部' in x or 'All' in x) and '4' in x for x in labels), f'all count 4: {labels}')
                e80.ok(any('已连接' in x or 'Connected' in x for x in labels), f'connected label: {labels}')
                e80.eq(page.get_attribute('#e135ServerCount', 'role'), 'status', 'count is role=status')
                cnt = page.inner_text('#e135ServerCount')
                e80.ok(('显示 4' in cnt or 'Showing 4' in cnt) and '4' in cnt, f'count text {cnt!r}')
                e80.eq(len(card_ids()), 4, '4 cards rendered')
                e80.eq(page.get_attribute('[data-e135status="all"]', 'aria-pressed'), 'true', 'all active')
                ph = page.get_attribute('#e135ServerSearch', 'placeholder') or ''
                e80.ok('服务器' in ph or 'server' in ph.lower(), f'placeholder {ph!r}')
                time.sleep(0.25); page.screenshot(path=str(SHOT_DIR / 'mcp-e135-desktop-toolbar.png'))
            check('工具栏：搜索框、5 个状态筛选（带计数）、role=status 计数、4 张服务器卡片', t_toolbar)

            def t_search_and_clear():
                page.fill('#e135ServerSearch', 'alpha')
                page.wait_for_function(f"() => window.__E130.state().serverQuery === 'alpha' && window.__E130.state().visibleServers.length === 1", timeout=4000)
                e80.eq(card_ids(), [ids['A']], 'alpha narrows to A')
                e80.ok('显示 1' in page.inner_text('#e135ServerCount') or 'Showing 1' in page.inner_text('#e135ServerCount'), 'count 1/4')
                e80.eq(page.locator('#e135ServerSearch ~ .e135-clear, .e135-search .e135-clear').count(), 1, 'clear button in search')
                e80.eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e135ServerSearch', 'focus kept in search after rerender')
                # search by tool name in cached tools
                page.fill('#e135ServerSearch', 'add')
                page.wait_for_function("() => window.__E130.state().serverQuery === 'add' && window.__E130.state().visibleServers.length === 1", timeout=4000)
                e80.eq(card_ids(), [ids['A']], 'search by tool name add -> A')
                # search by command
                page.fill('#e135ServerSearch', 'echo-server')
                page.wait_for_function("() => window.__E130.state().visibleServers.length === 1 && window.__E130.state().visibleServers[0] === '" + ids['C'] + "'", timeout=4000)
                e80.eq(card_ids(), [ids['C']], 'search by stdio args -> C')
                time.sleep(0.15); page.screenshot(path=str(SHOT_DIR / 'mcp-e135-desktop-search.png'))
                page.click('#e130ClientBox .e135-search .e135-clear')
                page.wait_for_function("() => window.__E130.state().serverQuery === '' && window.__E130.state().visibleServers.length === 4", timeout=4000)
                e80.eq(page.input_value('#e135ServerSearch'), '', 'search cleared')
                e80.eq(len(card_ids()), 4, 'all cards back')
            check('实时搜索：名称/缓存工具名/stdio 参数匹配、清除按钮、重渲染后焦点保留', t_search_and_clear)

            def t_status_filters():
                for key, expected in [('connected', [ids['A']]), ('error', [ids['B']]), ('idle', [ids['C']]), ('disabled', [ids['D']])]:
                    page.click(f'[data-e135status="{key}"]')
                    page.wait_for_function("() => window.__E130.state().serverStatus === '" + key + "'", timeout=3000)
                    e80.eq(card_ids(), expected, f'{key} filter cards')
                    e80.eq(page.get_attribute(f'[data-e135status="{key}"]', 'aria-pressed'), 'true', f'{key} aria-pressed')
                    e80.eq(page.get_attribute('[data-e135status="all"]', 'aria-pressed'), 'false', 'all only exclusive')
                # combined empty state
                page.fill('#e135ServerSearch', 'beta')
                page.wait_for_function("() => window.__E130.state().serverQuery === 'beta' && window.__E130.state().serverStatus === 'disabled' && window.__E130.state().visibleServers.length === 0", timeout=4000)
                e80.eq(page.locator('#e135ServerEmpty').count(), 1, 'empty state shown')
                e80.eq(len(card_ids()), 0, 'no cards in empty state')
                txt = page.inner_text('#e135ServerEmpty')
                e80.ok('没有匹配' in txt or 'No matching' in txt, f'empty text {txt!r}')
                e80.ok('清除' in txt or 'Clear' in txt, f'empty clear action {txt!r}')
                time.sleep(0.15); page.screenshot(path=str(SHOT_DIR / 'mcp-e135-desktop-empty.png'))
                page.click('#e135ServerEmpty button[data-e135clear]')
                page.wait_for_function("() => window.__E130.state().serverQuery === '' && window.__E130.state().serverStatus === 'all' && window.__E130.state().visibleServers.length === 4", timeout=4000)
                e80.eq(len(card_ids()), 4, 'empty clear restores all')
                e80.eq(page.input_value('#e135ServerSearch'), '', 'input cleared by empty action')
            check('状态筛选：已连接/失败/未测试/已停用互斥，组合无结果空态与一键清除', t_status_filters)

            def t_slash_shortcut():
                page.click('#e130Title')
                page.keyboard.press('/')
                page.wait_for_function("() => document.activeElement && document.activeElement.id === 'e135ServerSearch'", timeout=3000)
                page.keyboard.type('gamma')
                page.wait_for_function("() => window.__E130.state().serverQuery === 'gamma' && window.__E130.state().visibleServers.length === 1", timeout=4000)
                e80.eq(card_ids(), [ids['C']], 'typed after / shortcut narrows to C')
                page.click('#e130Title')
                page.keyboard.press('Escape')
                page.wait_for_function("() => !window.__E130.state().open", timeout=3000)
                page.click('#e130McpNav')
                page.wait_for_selector('#e130Mcp:not([hidden])', timeout=5000)
                page.wait_for_function("() => window.__E130.state().servers.length === 4 && !window.__E130.state().loading", timeout=10000)
                e80.eq(page.input_value('#e135ServerSearch'), '', 'reopen resets search')
                e80.eq(page.evaluate("() => window.__E130.state().serverQuery + '/' + window.__E130.state().serverStatus"), '/all', 'reopen resets filter state')
            check('快捷键与重置：/ 聚焦搜索、Esc 关闭、重新打开清空筛选', t_slash_shortcut)

            # create two calls (one ok, one isError) after server filter checks
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["A"]}/call', {'tool': 'echo', 'arguments': {'text': 'E135'}}, tok=srv.token); e80.ok(j.get('ok'), f'echo call {j}')
            st, j, h = e80.japi(srv, 'POST', f'/mcp-servers/{ids["A"]}/call', {'tool': 'no_such_tool_e135', 'arguments': {}}, tok=srv.token); e80.ok(j.get('ok') is False, 'failing call ok=false')
            page.evaluate("() => window.__E130.loadData(false)")
            page.wait_for_function(f"() => {{ const s = window.__E130.state().servers.find(x => x.id === '{ids['A']}'); return s && (s.recentCalls || []).length === 2; }}", timeout=10000)

            def t_calls_filter():
                page.click('[data-e134jump="e130ClientBox"]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), c=document.getElementById('e130ClientBox').getBoundingClientRect(); return c.top >= r.top - 1 && c.top - r.top <= 170; }", timeout=4000)
                page.click(f'article[data-e130server="{ids["A"]}"] [data-e132inspect="calls"]')
                page.wait_for_selector('#e132InspectBox[data-kind="calls"]', timeout=5000)
                time.sleep(0.25)
                page.eval_on_selector('#e132InspectBox', "el => el.scrollIntoView({block:'center'})")
                e80.eq(page.locator('#e135CallSearch').count(), 1, 'call search input')
                e80.eq(page.locator('#e132InspectBox .e135-fbtn').count(), 3, '3 call status filters')
                e80.eq(page.locator('#e132InspectBox tbody tr').count(), 2, '2 call rows initially')
                ctext = page.inner_text('#e135CallCount')
                e80.ok(('显示 2' in ctext or 'Showing 2' in ctext) and '2' in ctext, f'call count {ctext!r}')
                page.click('[data-e135callstatus="ok"]')
                page.wait_for_function("() => window.__E130.state().callStatus === 'ok'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox tbody tr').count(), 1, 'one ok row')
                e80.ok('echo' in page.inner_text('#e132InspectBox tbody'), 'ok row is echo')
                page.click('[data-e135callstatus="failed"]')
                page.wait_for_function("() => window.__E130.state().callStatus === 'failed'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox tbody tr').count(), 1, 'one failed row')
                ftxt = page.inner_text('#e132InspectBox tbody')
                e80.ok('no_such_tool_e135' in ftxt, f'failed row {ftxt!r}')
                e80.ok(('失败' in ftxt or 'failed' in ftxt.lower()), 'failed label in row')
                page.click('[data-e135callstatus="all"]')
                page.wait_for_function("() => window.__E130.state().callStatus === 'all'", timeout=3000)
                page.fill('#e135CallSearch', 'echo')
                page.wait_for_function("() => window.__E130.state().callQuery === 'echo'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox tbody tr').count(), 1, 'q=echo one row')
                e80.eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e135CallSearch', 'call search focus retained')
                time.sleep(0.2); page.screenshot(path=str(SHOT_DIR / 'mcp-e135-desktop-calls.png'))
                page.fill('#e135CallSearch', 'MCP_TOOL_ERROR')
                page.wait_for_function("() => window.__E130.state().callQuery === 'MCP_TOOL_ERROR'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox tbody tr').count(), 1, 'q error code one row')
                page.fill('#e135CallSearch', 'nomatch-e135')
                page.wait_for_function("() => window.__E130.state().callQuery === 'nomatch-e135'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox tr.e135-noresult').count(), 1, 'no-result row')
                e80.ok(('没有匹配' in page.inner_text('#e132InspectBox tbody') or 'No matching' in page.inner_text('#e132InspectBox tbody')), 'no matching calls text')
                page.click('#e132InspectBox [data-e135clearcalls]')
                page.wait_for_function("() => window.__E130.state().callQuery === '' && window.__E130.state().callStatus === 'all'", timeout=3000)
                e80.eq(page.locator('#e132InspectBox tbody tr').count(), 2, 'clear restores 2 rows')
                page.click('#e132InspectBox [data-e132inspectclose]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=3000)
            check('最近调用：成功/失败筛选、工具名与错误码搜索、空态清除、输入焦点保留', t_calls_filter)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.4)
                page.click('[data-e134jump="e130ClientBox"]')
                page.wait_for_function("() => { const t=document.querySelector('#e130ClientBox .e135-toolbar'); if(!t) return false; const r=document.getElementById('e130Body').getBoundingClientRect(), c=t.getBoundingClientRect(); return c.top >= r.top - 1 && c.top - r.top <= 190; }", timeout=4000)
                geom = page.evaluate("() => { const card=document.querySelector('.e130-card').getBoundingClientRect(); const body=document.getElementById('e130Body'); const tb=document.querySelector('#e130ClientBox .e135-toolbar').getBoundingClientRect(); const btns=Array.from(document.querySelectorAll('#e130ClientBox .e135-fbtn')).map(b=>b.getBoundingClientRect()); return { cw:card.width, ch:card.height, over: body.scrollWidth - body.clientWidth, tw:tb.width, br: Math.max(...btns.map(b=>b.right)), bodyRight: body.getBoundingClientRect().right }; }")
                e80.ok(geom['cw'] <= 391 and geom['ch'] <= 845, f'mobile card size {geom}')
                e80.ok(geom['over'] <= 1, f'no horizontal overflow {geom}')
                e80.ok(geom['br'] <= geom['bodyRight'] + 1, f'filter buttons stay inside body {geom}')
                page.fill('#e135ServerSearch', 'alpha')
                page.wait_for_function("() => window.__E130.state().visibleServers.length === 1", timeout=4000)
                # keep toolbar + input fully visible under the sticky jumpbar for a clean mobile view
                page.evaluate("() => { const b=document.getElementById('e130Body'), j=document.querySelector('.e134-jumpbar'), t=document.querySelector('#e130ClientBox .e135-toolbar'); b.scrollTop += t.getBoundingClientRect().top - j.getBoundingClientRect().bottom - 8; }")
                time.sleep(0.25)
                mg = page.evaluate("() => { const j=document.querySelector('.e134-jumpbar').getBoundingClientRect(), i=document.getElementById('e135ServerSearch').getBoundingClientRect(), b=document.getElementById('e130Body').getBoundingClientRect(); return {it:i.top, ib:i.bottom, jb:j.bottom, bt:b.top, bb:b.bottom}; }")
                e80.ok(mg['it'] >= mg['jb'] - 1 and mg['ib'] <= mg['bb'], f'mobile search input visible under jumpbar {mg}')
                e80.eq(page.locator('#e130ClientBox .e135-search .e135-clear').count(), 1, 'single clear button')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e135-mobile-search.png'))
                page.click('#e130ClientBox .e135-search .e135-clear')
                page.wait_for_function("() => window.__E130.state().visibleServers.length === 4", timeout=4000)
                page.set_viewport_size({'width': 1440, 'height': 900}); time.sleep(0.3)
            check('移动端 390×844：工具栏与筛选按钮不溢出、搜索后清空恢复、0 console/page error', t_mobile)

            def t_errors():
                e80.eq(page_errors, [], 'page errors')
                e80.eq(console_errors, [], 'console errors')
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
    print(f'E135 UI 结果：{ok}/{len(results)} 通过；截图 {SHOT_DIR}')
    if ok != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()