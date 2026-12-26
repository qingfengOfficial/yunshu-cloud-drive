#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E134 UI：MCP 接入面板设计增强（品牌头、分区跳转、服务器卡片层级、可见标签表单、检查/调用内嵌面板、按压与减弱动效、移动端底部弹层）。"""
import importlib.util, json, sys, threading, time
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e134mod', str(ROOT / 'tests' / 'e133-mcp-allowlist-check.py'))
e133 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e133)
SHOT_DIR = ROOT / '.tasks' / 'e134-mcp'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise
    srv = e80.Server(prefix='e134ui', extra_cfg={'quotaGB': 0.05}); srv.start()
    fake = ThreadingHTTPServer(('127.0.0.1', e133.e131.free_port()), e133.FakeMcpE133)
    fp = fake.server_address[1]
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    browser = None; page_errors = []; console_errors = []
    try:
        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, permissions=['clipboard-read', 'clipboard-write'])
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
            page.wait_for_function("() => ['E134', 'E135', 'E136', 'E137', 'E138'].includes(window.__E130.version)", timeout=10000)
            state = {}

            def t_design_tokens():
                html = (ROOT / 'index.html').read_text()
                for tok in ['<style id="e134-mcp-style">', '.e130-btn:active:not(:disabled){ transform:scale(.97); }',
                            '@media (hover:hover) and (pointer:fine)', '@media (prefers-reduced-motion: reduce)',
                            'cubic-bezier(.23,1,.32,1)', '.e134-jumpbar{ position:sticky', ':focus-visible']:
                    e80.ok(tok in html, f'missing design token: {tok}')
                e80.ok('transition:all' not in html[html.index('<style id="e134-mcp-style">'):html.index('<script id="e130-mcp-script">')], 'no transition:all in E134 CSS')
                e80.ok(page.evaluate("() => window.__E130.version") in ('E134','E135','E136','E137','E138'), 'version')
            check('设计 Token：按压反馈、hover 媒体查询、减弱动效、focus-visible、无 transition:all', t_design_tokens)

            def t_shell_and_jump():
                e80.eq(page.locator('.e134-brandmark svg').count(), 1, 'brand mark svg')
                e80.eq(page.locator('#e130Refresh svg').count(), 1, 'refresh icon')
                e80.eq(page.locator('#e130Close svg').count(), 1, 'close icon')
                jumps = page.locator('.e134-jump')
                e80.eq(jumps.count(), 2, 'jump tabs')
                e80.ok('on' in (jumps.nth(0).get_attribute('class') or ''), 'server jump active')
                e80.eq(jumps.nth(0).get_attribute('aria-pressed'), 'true', 'server aria-pressed')
                e80.ok('position: sticky' in page.eval_on_selector('.e134-jumpbar', "el => { const c=getComputedStyle(el); return 'position: '+c.position; }"), 'sticky jumpbar')
                page.wait_for_function("() => document.activeElement && document.activeElement.id === 'e130Close'", timeout=3000)
                page.keyboard.press('Tab')
                kb = page.evaluate("() => ({cls: document.activeElement.className || '', jump: document.activeElement.dataset ? document.activeElement.dataset.e134jump : ''})")
                e80.ok('e134-jump' in kb['cls'], f'keyboard enters jump tabs: {kb}')
                page.click('[data-e134jump="e130ClientBox"]')
                page.wait_for_function("() => window.__E130.state().jump === 'e130ClientBox'", timeout=3000)
                e80.eq(jumps.nth(1).get_attribute('aria-pressed'), 'true', 'client aria-pressed')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), c=document.getElementById('e130ClientBox').getBoundingClientRect(); return el.scrollTop > 40 && c.top >= r.top - 1 && c.top - r.top <= 120; }", timeout=4000)
                page.click('[data-e134jump="e130ServerBox"]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), s=document.getElementById('e130ServerBox').getBoundingClientRect(); return window.__E130.state().jump === 'e130ServerBox' && s.top - r.top >= 48 && s.top - r.top <= 80; }", timeout=4000)
                time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e134-desktop-top.png'))
            check('弹窗骨架与分区跳转：品牌头、粘性跳转条、键盘顺序、平滑定位', t_shell_and_jump)

            def t_add_form():
                for fid in ['e130Name', 'e130Url', 'e130Headers', 'e130Allowed', 'e130AllowedResources', 'e130AllowedPrompts', 'e130Timeout']:
                    lab = page.locator(f'#e130ServerForm label.e134-field:has(#{fid}) > span').inner_text()
                    e80.ok(lab.strip() != '', f'visible label for {fid}: {lab!r}')
                e80.ok('权限白名单' in page.inner_text('.e134-allowgrid') or 'Optional allowlists' in page.inner_text('.e134-allowgrid'), 'allowlist group caption')
                page.fill('#e130Name', 'ui-e134')
                page.fill('#e130Url', f'http://127.0.0.1:{fp}/mcp')
                page.fill('#e130Allowed', 'echo')
                page.fill('#e130AllowedResources', 'fake://doc/*')
                page.fill('#e130AllowedPrompts', 'greet')
                page.click('#e130ServerForm button[type="submit"]')
                page.wait_for_function("() => window.__E130.state().servers.some(s => s.name === 'ui-e134' && s.lastStatus === 'ok' && s.toolCount === 2)", timeout=20000)
                st = page.evaluate("() => window.__E130.state()")
                rec = [s for s in st['servers'] if s['name'] == 'ui-e134'][0]; sid = rec['id']; state['sid'] = sid
                txt = page.inner_text(f'article[data-e130server="{sid}"]')
                e80.ok('白名单 1' in txt and '资源白名单 1' in txt and '提示词白名单 1' in txt, f'stat chips text: {txt}')
                e80.eq(page.locator(f'article[data-e130server="{sid}"] .e134-stat').count(), 4, 'stat chips')
                e80.eq(page.inner_text(f'article[data-e130server="{sid}"] .e134-avatar').strip(), 'U', 'avatar initial')
                e80.eq(page.get_attribute(f'article[data-e130server="{sid}"] .e134-actions-main .primary', 'data-e130callopen'), sid, 'primary action is call')
                e80.ok(page.locator(f'article[data-e130server="{sid}"] .e134-inspectbtn').count() >= 2, 'inspect buttons')
                e80.ok(page.locator(f'article[data-e130server="{sid}"] .e134-actions-inspect .e134-actionlabel').count() == 1, 'inspect group label')
                page.eval_on_selector(f'article[data-e130server="{sid}"]', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.3)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e134-desktop-card.png'))
                page.click('[data-e134jump="e130ServerBox"]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), s=document.getElementById('e130ServerBox').getBoundingClientRect(); return s.top - r.top >= 48 && s.top - r.top <= 80; }", timeout=4000)
                page.click('[data-e134jump="e130ClientBox"]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), c=document.getElementById('e130ClientBox').getBoundingClientRect(); return el.scrollTop > 100 && c.top >= r.top - 1 && c.top - r.top <= 120; }", timeout=4000)
                page.click('[data-e134jump="e130ServerBox"]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), s=document.getElementById('e130ServerBox').getBoundingClientRect(); return s.top - r.top >= 48 && s.top - r.top <= 80; }", timeout=4000)
                page.click('[data-e134add]')
                page.wait_for_function("() => { const el=document.getElementById('e130Body'), r=el.getBoundingClientRect(), f=document.getElementById('e130ServerForm').getBoundingClientRect(); return f.top - r.top >= 48 && f.top - r.top <= 110 && document.activeElement && document.activeElement.id === 'e130Name'; }", timeout=4000)
                e80.ok(page.input_value('#e130Name') == '', 'add button focuses empty name input')
            check('服务器卡片：可见标签表单、统计胶囊、头像、主操作与查看分组', t_add_form)

            def t_inspect_ui():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="resources"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'resources' && !i.busy && i.items === 1 && i.templates === 2; }", timeout=15000)
                btn = f'article[data-e130server="{sid}"] [data-e132inspect="resources"]'
                e80.ok('on' in (page.get_attribute(btn, 'class') or '') and page.get_attribute(btn, 'aria-expanded') == 'true', 'active inspect button')
                style = page.eval_on_selector('#e132InspectBox', "el => { const c=getComputedStyle(el); return {r:c.borderTopLeftRadius, b:c.borderTopWidth}; }")
                e80.ok(style['r'].startswith('11px') and style['b'] != '0px', f'inspect inset style {style}')
                page.click('#e132InspectBox [data-e132read="0"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.result && i.result.indexOf('FAKE RESOURCE fake://doc/1') >= 0; }", timeout=15000)
                e80.ok('FAKE RESOURCE fake://doc/1' in page.inner_text('#e132InspectResult'), 'resource result')
                page.eval_on_selector('#e132InspectResult', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e134-desktop-inspect.png'))
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="prompts"]')
                page.wait_for_function("() => { const i = window.__E130.state().inspect; return i && i.kind === 'prompts' && !i.busy && i.items === 1; }", timeout=15000)
                lab = page.locator('#e132InspectBox label.e134-field:has(#e132PromptArgs) > span').inner_text()
                e80.ok('提示词参数' in lab or 'Prompt arguments' in lab, f'prompt args label {lab!r}')
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
            check('检查面板：资源模板结果内嵌卡片、激活态、提示词参数可见标签', t_inspect_ui)

            def t_call_ui():
                sid = state['sid']
                page.click(f'article[data-e130server="{sid}"] [data-e130callopen]')
                page.wait_for_selector('#e130CallBox', timeout=5000)
                lab = page.locator('#e130CallBox label.e134-field:has(#e130CallArgs) > span').inner_text()
                e80.ok('参数 JSON' in lab or 'Arguments JSON' in lab, f'call args label {lab!r}')
                page.fill('#e130CallArgs', '{"text":"E134 call"}')
                page.click(f'[data-e130callrun="{sid}"]')
                page.wait_for_function("() => { const c=window.__E130.state().call; return c && c.result && c.result.indexOf('ECHO:E134 call') >= 0; }", timeout=15000)
                page.wait_for_function(f"() => window.__E130.state().servers.some(s => s.id === '{sid}' && (s.recentCalls || []).length === 1)", timeout=10000)
                bt = page.eval_on_selector(f'article[data-e130server="{sid}"] [data-e130callopen]', "el => { const c=getComputedStyle(el); return {r:c.borderTopLeftRadius, tp:c.transitionProperty, h:el.getBoundingClientRect().height}; }")
                e80.ok(bt['r'].startswith('9px') and 'transform' in bt['tp'] and bt['h'] >= 30, f'button style {bt}')
                page.click(f'article[data-e130server="{sid}"] [data-e132inspect="calls"]')
                page.wait_for_function("() => { const i=window.__E130.state().inspect; return i && i.kind === 'calls'; }", timeout=5000)
                e80.ok(page.locator('#e132InspectBox .e134-tablewrap').count() == 1, 'calls table wrapper')
                ctxt = page.inner_text('#e132InspectBox')
                e80.ok('echo' in ctxt and ('详情' in ctxt or 'Details' in ctxt), f'calls table {ctxt}')
                page.eval_on_selector('#e132InspectBox', "el => el.scrollIntoView({block:'center'})"); time.sleep(0.25)
                page.screenshot(path=str(SHOT_DIR / 'mcp-e134-desktop-call.png'))
                page.click('#e132InspectBox [data-e132inspectclose="1"]')
                page.wait_for_function("() => window.__E130.state().inspect === null", timeout=5000)
                page.click(f'article[data-e130server="{sid}"] [data-e130callopen]')
                page.wait_for_function("() => window.__E130.state().call === null", timeout=5000)
            check('调用面板与历史：可见参数标签、按钮样式、调用历史表格包装', t_call_ui)

            def t_reduced_motion():
                ctx2 = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                e80.add_cookie(ctx2, srv.base, admin)
                p2 = ctx2.new_page()
                p2.on('pageerror', lambda e: page_errors.append('reduced: ' + str(e)))
                p2.goto(srv.base, wait_until='domcontentloaded')
                p2.wait_for_selector('#e130McpNav', timeout=20000)
                p2.click('#e130McpNav')
                p2.wait_for_function("() => window.__E130 && window.__E130.state().info", timeout=15000)
                r = p2.evaluate("() => { const card=getComputedStyle(document.querySelector('#e130Mcp .e130-card')); const btn=getComputedStyle(document.querySelector('#e130ServerBox .e130-btn')); return {anim:card.animationName, td:btn.transitionDuration, tp:btn.transitionProperty}; }")
                e80.eq(r['anim'], 'none', f'reduced motion card animation {r}')
                e80.ok(r['tp'] == 'none' or r['td'] == '0s', f'reduced motion button transition {r}')
                p2.close(); ctx2.close()
            check('prefers-reduced-motion：关闭弹窗动画与按钮过渡', t_reduced_motion)

            def t_mobile():
                page.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.35)
                page.evaluate("() => { const b=document.getElementById('e130Body'); if (b) b.scrollTop = 0; }"); time.sleep(0.2)
                box = page.eval_on_selector('#e130Mcp .e130-card', "el => { const r = el.getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height}; }")
                e80.ok(box['w'] <= 391 and box['y'] >= 0 and box['h'] <= 845, f'mobile card {box}')
                ov = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, bw: document.getElementById('e130Body').scrollWidth, bc: document.getElementById('e130Body').clientWidth})")
                e80.ok(ov['sw'] <= ov['cw'] + 1 and ov['bw'] <= ov['bc'] + 1, f'overflow {ov}')
                jh = page.eval_on_selector('.e134-jump', "el => el.getBoundingClientRect().height")
                e80.ok(jh >= 34, f'mobile jump height {jh}')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e134-mobile-top.png'))
                sid = state['sid']
                page.eval_on_selector(f'article[data-e130server="{sid}"]', "el => el.scrollIntoView({block:'start'})"); time.sleep(0.3)
                bh = page.eval_on_selector(f'article[data-e130server="{sid}"] [data-e130callopen]', "el => el.getBoundingClientRect().height")
                e80.ok(bh >= 34, f'mobile primary button height {bh}')
                ov2 = page.evaluate("() => ({bw: document.getElementById('e130Body').scrollWidth, bc: document.getElementById('e130Body').clientWidth})")
                e80.ok(ov2['bw'] <= ov2['bc'] + 1, f'mobile card overflow {ov2}')
                page.screenshot(path=str(SHOT_DIR / 'mcp-e134-mobile-card.png'))
                page.click('#e130Close'); page.wait_for_selector('#e130Mcp[hidden]', timeout=5000, state='attached')
            check('移动端 390×844：底部弹层、跳转条全宽、触控高度、无横向溢出', t_mobile)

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
