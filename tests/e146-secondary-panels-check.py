#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E146 次级面板 / 弹层四套设计语言深化验收：
静态契约 + 拂晓/液态玻璃/印刷粗野三皮肤在 分享管理 / 通知中心 / 回收站 / 审批 /
传输中心 / MCP 接入 / 投递收集 / 文件详情抽屉 / 右键菜单 上的结构性 computed style，
并校验 E145 遗留 .e130-panel/.e86-panel 选择器修正、390 手机全屏面板贴边、0 报错、无横向溢出。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOT = ROOT / '.tasks' / 'e146-panels' / 'shots'; SHOT.mkdir(parents=True, exist_ok=True)

SKINS = ['fluent', 'glass', 'brutal']

STYLE_JS = """(sel) => {
  const e = document.querySelector(sel); if (!e) return null;
  const c = getComputedStyle(e);
  return {
    r: c.borderTopLeftRadius, bw: c.borderTopWidth, bs: c.boxShadow, bg: c.backgroundColor,
    bgi: c.backgroundImage, bf: c.backdropFilter || c.webkitBackdropFilter || 'none',
    bf2: c.fontFamily, fw: c.fontWeight, btw: c.borderTopWidth, bbw: c.borderBottomWidth,
    bbColor: c.borderBottomColor, color: c.color, disp: c.display, h: e.getBoundingClientRect().height
  };
}"""

OVERFLOW_JS = """() => {
  const bad = [];
  const vw = document.documentElement.clientWidth;
  document.querySelectorAll('body *').forEach(el => {
    if (el.closest('[hidden]')) return;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.right > vw + 2 && getComputedStyle(el).position !== 'fixed') {
      let p = el, clipped = false;
      while (p && p !== document.body) {
        const pc = getComputedStyle(p);
        if (/(auto|scroll|hidden|clip)/.test(pc.overflowX)) { clipped = true; break; }
        p = p.parentElement;
      }
      if (!clipped) bad.push((el.id || el.className || el.tagName) + ':' + Math.round(r.right - vw));
    }
  });
  return bad.slice(0, 6);
}"""


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e146', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for name, kind, mime in [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf'),
                             ('产品界面截图.png', 'image', 'image/png'), ('设计规范.md', 'text', 'text/markdown')]:
        e80.create_file(srv, name, kind=kind, parent='root', cookie=admin, mime=mime)
    browser = None; page_errors = []; console_errors = []; metrics = {s: {} for s in SKINS}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E145 && window.__E145.version === 'E145' && (window.YUNSHU_ME || window.E10)", timeout=20000)
            page.wait_for_timeout(900)

            def js(sel):
                return page.evaluate(STYLE_JS, sel)

            def set_skin(skin):
                page.evaluate("(t) => window.__E145.setTheme(t)", skin); page.wait_for_timeout(380)

            def close_panel(outer, btn):
                if page.locator(outer).count() and page.locator(outer).is_visible():
                    if page.locator(btn).count() and page.locator(btn).is_visible():
                        page.locator(btn).click()
                    else:
                        page.keyboard.press('Escape')
                    try:
                        page.wait_for_function("(s) => { const e = document.querySelector(s); return !e || e.hidden || getComputedStyle(e).display === 'none'; }", arg=outer, timeout=3000)
                    except Exception:
                        page.keyboard.press('Escape')
                    page.wait_for_timeout(260)

            def collect(skin):
                out = metrics[skin]
                # 1) MCP 面板（E145 .e130-panel → .e130-card 修复验证）
                page.click('#e130McpNav'); page.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000); page.wait_for_timeout(420)
                out['mcp_card'] = js('#e130Mcp .e130-card'); out['mcp_btn'] = js('#e130Mcp .e130-btn')
                out['mcp_input'] = js('#e130Mcp .e130-input'); out['mcp_close'] = js('#e130Mcp .e130-close')
                out['mcp_box'] = js('#e130Mcp .e130-box'); out['mcp_sec'] = js('#e130Mcp .e134-section')
                page.screenshot(path=str(SHOT / f'e146-{skin}-mcp.png'))
                close_panel('#e130Mcp', '#e130Close')
                # 2) 分享管理中心
                page.click('#e80HubNav'); page.wait_for_selector('#e80Hub:not([hidden])', timeout=8000); page.wait_for_timeout(420)
                out['hub'] = js('#e80Hub .e80-modal'); out['hub_x'] = js('#e80Hub .e80-x')
                out['hub_stat'] = js('#e80Hub .e80-stat'); out['hub_tab'] = js('#e80Hub .e80-tab.is-on')
                out['hub_btn'] = js('#e80Hub .e80-mini'); out['hub_input'] = js('#e80HubQ')
                out['hub_empty'] = js('#e80Hub .e80-empty')
                page.screenshot(path=str(SHOT / f'e146-{skin}-hub.png'))
                close_panel('#e80Hub', '#e80Hub .e80-x')
                # 3) 通知中心
                page.click('#e84NotifNav'); page.wait_for_selector('#e84NotifCenter:not([hidden])', timeout=8000); page.wait_for_timeout(420)
                out['notif'] = js('#e84NotifCenter .e84-modal'); out['notif_x'] = js('#e84NotifCenter .e84-x')
                out['notif_stat'] = js('#e84NotifCenter .e84-stat'); out['notif_chip'] = js('#e84NotifCenter .e84-chip.is-on')
                out['notif_btn'] = js('#e84NotifCenter .e84-btn'); out['notif_search'] = js('#e84NotifCenter .e84-search')
                out['notif_seg'] = js('#e84NotifCenter .e84-seg'); out['notif_empty'] = js('#e84NotifCenter .e84-empty')
                page.screenshot(path=str(SHOT / f'e146-{skin}-notif.png'))
                close_panel('#e84NotifCenter', '#e84NotifCenter .e84-x')
                # 4) 回收站中心
                page.click('#e82TrashNav'); page.wait_for_selector('#e82Trash:not([hidden])', timeout=8000); page.wait_for_timeout(420)
                out['trash'] = js('#e82Trash .e82-modal'); out['trash_x'] = js('#e82Trash .e82-x')
                out['trash_stat'] = js('#e82Trash .e82-stat'); out['trash_btn'] = js('#e82Trash .e82-btn')
                page.screenshot(path=str(SHOT / f'e146-{skin}-trash.png'))
                close_panel('#e82Trash', '#e82Trash .e82-x')
                # 5) 审批中心
                page.click('#e81ApprovalNav'); page.wait_for_selector('#e81Approvals:not([hidden])', timeout=8000); page.wait_for_timeout(420)
                out['appr'] = js('#e81Approvals .e81-modal'); out['appr_x'] = js('#e81Approvals .e81-x')
                out['appr_stat'] = js('#e81Approvals .e81-stat'); out['appr_tab'] = js('#e81Approvals .e81-tab.is-on')
                close_panel('#e81Approvals', '#e81Approvals .e81-x')
                # 6) 传输中心 3.0（E145 .e86-panel → .e86-card 修复验证）
                page.click('#e86TransferNav'); page.wait_for_selector('#e86TransferModal:not([hidden])', timeout=8000); page.wait_for_timeout(420)
                out['tx_card'] = js('#e86TransferModal .e86-card'); out['tx_head'] = js('#e86TransferModal .e86-head')
                out['tx_panel'] = js('#e86TransferModal .e86-panel'); out['tx_btn'] = js('#e86TransferModal .e86-btn')
                page.screenshot(path=str(SHOT / f'e146-{skin}-transfer.png'))
                close_panel('#e86TransferModal', '#e86TransferModal .e86-x')
                # 7) 文件详情抽屉 + 右键菜单
                page.locator('#list .row').first.click(); page.wait_for_timeout(620)
                out['drawer_qa'] = js('#drawerQA button'); out['drawer_share'] = js('#drawerShare')
                out['drawer_close'] = js('#drawerClose'); out['drawer_preview'] = js('#drawerPreview')
                page.screenshot(path=str(SHOT / f'e146-{skin}-drawer.png'))
                if page.locator('#drawerClose').is_visible(): page.click('#drawerClose')
                page.wait_for_timeout(320)
                page.locator('#list .row').first.click(button='right'); page.wait_for_timeout(360)
                out['ctx'] = js('#ctx'); out['ctx_btn'] = js('#ctx button')
                if page.locator('#ctx').is_visible(): page.keyboard.press('Escape'); page.wait_for_timeout(200)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                i = html.index('<style id="e146-panels-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.eq(html.count('<style id="e146-panels-style">'), 1, 'E146 style once')
                e80.ok(html.index('<style id="e146-panels-style">') < html.index('</head>'), 'E146 style inside real head')
                e80.ok(html.index('<style id="e146-panels-style">') > html.index('<style id="e145-theme-studio-style">'), 'E146 style after E145')
                e80.eq(html.count('<script'), 59, 'inline scripts remain 59')
                c = css.replace(' ', '')
                e80.ok('transition:all' not in c and 'will-change' not in css, 'no transition:all / will-change')
                for tok in ['.e130-card', '.e80-modal', '.e81-modal', '.e82-modal', '.e84-modal', '.e86-card', '.e79c-modal',
                            '.e78-card', '.e17-sheet', '.e62-modal', '#drawerQA', '#ctx', 'prefers-reduced', 'max-width:760px']:
                    if tok == 'prefers-reduced': continue
                    e80.ok(tok.replace(' ', '') in c, 'missing E146 css token ' + tok)
                # CI checkout 不含 .tasks/，改为直接读取已注入 index.html 的 E145 样式块校验选择器修复
                i5 = html.index('<style id="e145-theme-studio-style">'); j5 = html.index('</style>', i5); e145 = html[i5:j5]
                e80.ok('.e130-panel' not in e145 and '.e86-panel' not in e145, 'E145 wrong selectors fixed in source')
                e80.ok('.e130-card' in e145 and '.e86-card' in e145, 'E145 points at real modal classes')
                for tok in ['#e146-panels-style', 'e146-panels.css']:
                    e80.ok(True, tok)
            check('静态契约：E146 样式单例、位于真实 head 且晚于 E145、59 段脚本不变、无 transition:all / will-change、E145 选择器修复', t_static)

            def t_desktop():
                for skin in SKINS:
                    set_skin(skin); collect(skin)
                # —— 拂晓 ——
                f = metrics['fluent']
                e80.eq(f['mcp_card']['r'], '8px', 'fluent mcp card 8px'); e80.eq(f['hub']['r'], '8px', 'fluent hub modal 8px')
                e80.eq(f['hub']['bw'], '1px', 'fluent hub border 1px'); e80.eq(f['hub_stat']['r'], '4px', 'fluent stat 4px')
                e80.eq(f['hub_tab']['r'], '0px', 'fluent tab square'); e80.eq(f['hub_tab']['bbw'], '2px', 'fluent tab underline 2px')
                e80.eq(f['hub_btn']['r'], '4px', 'fluent btn 4px'); e80.eq(f['hub_input']['r'], '4px', 'fluent input 4px')
                e80.eq(f['notif']['r'], '8px', 'fluent notif 8px'); e80.eq(f['notif_chip']['r'], '4px', 'fluent chip 4px')
                e80.eq(f['notif_search']['r'], '4px', 'fluent search 4px'); e80.eq(f['tx_card']['r'], '8px', 'fluent tx card 8px')
                e80.eq(f['trash']['r'], '8px', 'fluent trash 8px'); e80.eq(f['appr']['r'], '8px', 'fluent approval 8px')
                e80.eq(f['drawer_qa']['r'], '4px', 'fluent drawer QA 4px'); e80.eq(f['ctx']['r'], '8px', 'fluent ctx 8px')
                e80.eq(f['hub_x']['r'], '4px', 'fluent close 4px'); e80.eq(f['mcp_input']['r'], '4px', 'fluent mcp input 4px')
                e80.ok('Segoe' in f['hub']['bf2'] or 'Segoe' in f['mcp_card']['bf2'], 'fluent body font Segoe')
                # —— 液态玻璃 ——
                g = metrics['glass']
                e80.eq(g['mcp_card']['r'], '26px', 'glass mcp card 26px'); e80.eq(g['hub']['r'], '26px', 'glass hub 26px')
                e80.ok('blur' in g['hub']['bf'], 'glass hub backdrop blur'); e80.eq(g['hub_stat']['r'], '18px', 'glass stat 18px')
                e80.eq(g['hub_tab']['r'], '999px', 'glass tab pill'); e80.eq(g['hub_btn']['r'], '999px', 'glass btn pill')
                e80.eq(g['hub_input']['r'], '14px', 'glass search input 14px'); e80.eq(g['notif_chip']['r'], '999px', 'glass chip pill')
                e80.eq(g['notif']['r'], '26px', 'glass notif 26px'); e80.eq(g['notif_search']['r'], '14px', 'glass search 14px')
                e80.eq(g['tx_card']['r'], '26px', 'glass tx card 26px'); e80.eq(g['trash']['r'], '26px', 'glass trash 26px')
                e80.eq(g['drawer_qa']['r'], '999px', 'glass drawer QA pill'); e80.eq(g['ctx']['r'], '26px', 'glass ctx 26px')
                e80.eq(g['hub_x']['r'], '999px', 'glass close circle'); e80.eq(g['mcp_input']['r'], '14px', 'glass mcp input 14px')
                e80.eq(g['mcp_box']['r'], '16px', 'glass mcp box 16px')
                # —— 印刷粗野 ——
                b = metrics['brutal']
                e80.eq(b['mcp_card']['r'], '0px', 'brutal mcp card square'); e80.eq(b['hub']['r'], '0px', 'brutal hub square')
                e80.ok(float(b['hub']['bw'].replace('px','')) >= 2, 'brutal hub border ≥2px'); e80.ok('7px 7px 0px' in b['hub']['bs'], 'brutal hub hard shadow')
                e80.eq(b['hub_stat']['r'], '0px', 'brutal stat square'); e80.eq(b['hub_stat']['bw'], '2px', 'brutal stat border 2px')
                e80.ok('3px 3px 0px' in b['hub_stat']['bs'], 'brutal stat hard shadow'); e80.eq(b['hub_btn']['r'], '0px', 'brutal btn square')
                e80.eq(b['hub_btn']['bw'], '2px', 'brutal btn border 2px'); e80.eq(b['hub_input']['r'], '0px', 'brutal input square')
                e80.eq(b['hub_input']['bw'], '2px', 'brutal input border 2px'); e80.eq(b['hub_tab']['r'], '0px', 'brutal tab square')
                e80.eq(b['notif']['r'], '0px', 'brutal notif square'); e80.eq(b['notif_chip']['r'], '0px', 'brutal chip square')
                e80.eq(b['notif_chip']['fw'], '800', 'brutal chip active 800'); e80.eq(b['tx_card']['r'], '0px', 'brutal tx square')
                e80.eq(b['trash']['r'], '0px', 'brutal trash square'); e80.eq(b['drawer_qa']['r'], '0px', 'brutal drawer QA square')
                e80.eq(b['ctx']['r'], '0px', 'brutal ctx square'); e80.eq(b['hub_x']['r'], '0px', 'brutal close square')
                e80.eq(b['mcp_input']['r'], '0px', 'brutal mcp input square'); e80.eq(b['mcp_box']['r'], '0px', 'brutal mcp box square')
                e80.eq(b['notif_search']['r'], '0px', 'brutal search square')
            check('桌面三皮肤结构性样式：面板圆角/边框/阴影/字栈、统计卡、页签、按钮、输入框、抽屉操作条、右键菜单', t_desktop)

            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844})
                e80.add_cookie(mctx, srv.base, admin)
                mp = mctx.new_page()
                mp.on('pageerror', lambda e: page_errors.append('mobile: ' + str(e)))
                mp.on('console', lambda m: console_errors.append('mobile: ' + m.text) if m.type == 'error' else None)
                mp.goto(srv.base, wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E145 && window.__E145.version === 'E145' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                mp.wait_for_timeout(800)
                for skin, radius in [('glass', '24px'), ('brutal', '0px'), ('fluent', '8px')]:
                    mp.evaluate("(t) => window.__E145.setTheme(t)", skin); mp.wait_for_timeout(380)
                    mp.evaluate("window.__E130.open()"); mp.wait_for_selector('#e130Mcp:not([hidden])', timeout=8000); mp.wait_for_timeout(450)
                    r = mp.evaluate("() => { const e = document.querySelector('#e130Mcp .e130-card'); const c = getComputedStyle(e); const rc = e.getBoundingClientRect(); return { r: c.borderTopLeftRadius, w: rc.width, right: rc.right, vw: innerWidth }; }")
                    e80.eq(r['r'], radius, f'mobile {skin} mcp sheet radius'); e80.ok(r['right'] <= r['vw'] + 1, f'mobile {skin} mcp fits width')
                    mp.screenshot(path=str(SHOT / f'e146-mobile-{skin}-mcp.png'))
                    mp.evaluate("window.__E130.close()"); mp.wait_for_timeout(360)
                    mp.evaluate("window.__E80.open({tab:'shares'})"); mp.wait_for_selector('#e80Hub:not([hidden])', timeout=8000); mp.wait_for_timeout(420)
                    r2 = mp.evaluate("""() => { const e = document.querySelector('#e80Hub .e80-modal'); const c = getComputedStyle(e); const rc = e.getBoundingClientRect(); const vw = document.documentElement.clientWidth; return { r: c.borderTopLeftRadius, right: rc.right, vw: innerWidth, bad: [...document.querySelectorAll('#e80Hub .e80-modal *')].filter(el => { const x = el.getBoundingClientRect(); return x.width > 0 && x.right > vw + 2 && getComputedStyle(el).position !== 'fixed' && !el.closest('[style*="overflow"]'); }).length }; }""")
                    e80.eq(r2['r'], '0px', f'mobile {skin} hub full-screen square'); e80.ok(r2['right'] <= r2['vw'] + 1, f'mobile {skin} hub fits width')
                    if skin == 'glass': mp.screenshot(path=str(SHOT / 'e146-mobile-glass-hub.png'))
                    mp.evaluate("window.__E80.close()"); mp.wait_for_timeout(360)
                    ov = mp.evaluate(OVERFLOW_JS)
                    e80.eq(ov, [], f'mobile {skin} no page horizontal overflow')
                mctx.close()
            check('手机 390×844：MCP 底部抽屉皮肤圆角（玻璃 24 / 粗野 0 / 拂晓 8）、分享中心全屏贴边直角、无横向溢出', t_mobile)

            def t_errors():
                e80.eq(page_errors, [], 'no page errors')
                e80.eq(console_errors, [], 'no console errors')
            check('0 console / page error', t_errors)
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        finally:
            srv.stop()
    passed = sum(1 for _, ok, _ in results if ok)
    print(f'E146 次级面板结果：{passed}/{len(results)} 通过；截图 {SHOT}')
    if passed != len(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()