#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E147 剩余业务模块四套设计语言补齐验收：
静态契约 + 拂晓/液态玻璃/印刷粗野三皮肤在 智能查阅 / 团队空间 / 远程下载 / 私人保险箱 /
系统自检 / 存储清理助手 / 在线编辑器 + 导出菜单 上的 computed style，
390 手机卡片宽度与玻璃/粗野圆角、存储抽屉全宽、0 console/page error。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOT = ROOT / '.tasks' / 'e147-remaining' / 'shots'; SHOT.mkdir(parents=True, exist_ok=True)
SKINS = ['fluent', 'glass', 'brutal']

STYLE_JS = """(sel) => {
  const e = document.querySelector(sel); if (!e) return null;
  const c = getComputedStyle(e); const r = e.getBoundingClientRect();
  return {
    r: c.borderTopLeftRadius, bw: c.borderTopWidth, blw: c.borderLeftWidth, btw: c.borderTopWidth,
    bbw: c.borderBottomWidth, bs: c.boxShadow, bg: c.backgroundColor, bf: c.backdropFilter || c.webkitBackdropFilter || 'none',
    fw: c.fontWeight, ff: c.fontFamily, color: c.color, w: r.width, h: r.height
  };
}"""
OVERFLOW_JS = """() => {
  const vw = document.documentElement.clientWidth; const bad = [];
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
  return bad.slice(0, 5);
}"""


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True)); print('✓ ' + name)
        except Exception as e:
            results.append((name, False)); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e147', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    e80.create_file(srv, '季度纪要.docx', kind='doc', parent='root', cookie=admin, mime='application/msword')
    e80.upload_bytes(srv, '设计规范.md', '# 设计规范\n\n云枢网盘界面规范与交互原则说明。本文件用于验证在线编辑器。\n', cookie=admin, mime='text/markdown')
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

            def js(sel): return page.evaluate(STYLE_JS, sel)

            def collect(skin):
                page.evaluate("(t) => window.__E145.setTheme(t)", skin); page.wait_for_timeout(380)
                out = metrics[skin]
                for mod, opener, panel_sel, close_js, wait_sel in [
                    ('e72', "window.__E72.open()", '#e72Ai .e72-card', "window.__E72.close()", '#e72Ai:not([hidden])'),
                    ('e70', "window.__E70.open()", '#e70Team .e70-card', "window.__E70.close()", '#e70Team:not([hidden])'),
                    ('e75', "window.__E75.open()", '#e75Remote .e75-card', "window.__E75.close()", '#e75Remote:not([hidden])'),
                    ('e76', "window.__E76.open()", '#e76Vault .e76-card', "window.__E76.close()", '#e76Vault:not([hidden])'),
                    ('e67', "window.__E67.open()", '#e67Diag .e67-card', "window.__E67.close()", '#e67Diag:not([hidden])'),
                    ('e62st', "window.__E62.openStorage()", '#e62Storage .e62-storage-panel', "document.querySelector('[data-e62-st-close]').click()", '#e62Storage:not([hidden])'),
                ]:
                    page.evaluate(opener); page.wait_for_selector(wait_sel, timeout=8000); page.wait_for_timeout(520)
                    if mod == 'e72':
                        out['e72_card'] = js(panel_sel); out['e72_btn'] = js('#e72Ai .e72-btn'); out['e72_input'] = js('#e72Ai .e72-input')
                        out['e72_overview'] = js('#e72Ai .e72-overview'); out['e72_term'] = js('#e72Ai .e72-term'); out['e72_primary'] = js('#e72Ai .e72-btn.primary')
                    elif mod == 'e70':
                        out['e70_card'] = js(panel_sel); out['e70_close'] = js('#e70Team .e70-close'); out['e70_btn'] = js('#e70Team .e70-btn')
                        out['e70_primary'] = js('#e70Team .e70-btn.primary'); out['e70_tab'] = js('#e70Team .e70-tabs button.is-on')
                    elif mod == 'e75':
                        out['e75_card'] = js(panel_sel); out['e75_input'] = js('#e75Remote .e75-input'); out['e75_note'] = js('#e75Remote .e75-note')
                        out['e75_empty'] = js('#e75Remote .e75-empty'); out['e75_primary'] = js('#e75Remote .e75-btn.primary')
                    elif mod == 'e76':
                        out['e76_card'] = js(panel_sel); out['e76_box'] = js('#e76Vault .e76-box'); out['e76_input'] = js('#e76Vault .e76-input')
                        out['e76_status'] = js('#e76Vault .e76-status'); out['e76_primary'] = js('#e76Vault .e76-btn.primary')
                    elif mod == 'e67':
                        out['e67_card'] = js(panel_sel); out['e67_stat'] = js('#e67Diag .e67-stat'); out['e67_check'] = js('#e67Diag .e67-check')
                        out['e67_btn'] = js('#e67Diag .e67-btn')
                    elif mod == 'e62st':
                        out['st_panel'] = js(panel_sel); out['st_card'] = js('#e62Storage .e62-st-card'); out['st_sec'] = js('#e62Storage .e62-st-sec')
                    page.screenshot(path=str(SHOT / f'e147-{skin}-{mod}.png'))
                    page.evaluate(close_js); page.wait_for_timeout(340)
                # 在线编辑器 + 导出菜单
                page.locator('#list .row').filter(has_text='设计规范.md').click(); page.wait_for_timeout(620)
                page.click('#drawerEdit'); page.wait_for_selector('#e64Editor:not([hidden]) .e64-card', timeout=8000); page.wait_for_timeout(620)
                out['e64_card'] = js('#e64Editor .e64-card'); out['e64_btn'] = js('#e64Editor .e64-btn')
                out['e64_primary'] = js('#e64Editor .e64-btn.is-primary'); out['e64_state'] = js('#e64Editor .e64-state')
                out['e64_name'] = js('#e64Editor .e64-name-input'); out['e64_foot'] = js('#e64Editor .e64-foot')
                if page.locator('#e65ExportBtn').is_visible():
                    page.click('#e65ExportBtn'); page.wait_for_timeout(260)
                    out['e65_menu'] = js('#e64Editor .e65-menu'); out['e65_item'] = js('#e64Editor .e65-menu-item')
                page.screenshot(path=str(SHOT / f'e147-{skin}-e64.png'))
                if page.locator('#e64Cancel').is_visible(): page.click('#e64Cancel'); page.wait_for_timeout(320)
                if page.locator('#drawerClose').is_visible(): page.click('#drawerClose'); page.wait_for_timeout(300)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                i = html.index('<style id="e147-remaining-style">'); j = html.index('</style>', i); css = html[i:j]
                e80.eq(html.count('<style id="e147-remaining-style">'), 1, 'E147 style once')
                e80.ok(html.index('<style id="e147-remaining-style">') < html.index('</head>'), 'E147 inside real head')
                e80.ok(html.index('<style id="e147-remaining-style">') > html.index('<style id="e146-panels-style">'), 'E147 after E146')
                e80.eq(html.count('<script'), 59, 'scripts remain 59')
                e80.ok('transition:all' not in css.replace(' ', '') and 'will-change' not in css, 'no transition:all / will-change')
                comp = css.replace(' ', '')
                for tok in ['.e70-card', '.e72-card', '.e75-card', '.e76-card', '.e67-card', '.e64-card', '.e66-se-card', '.e56-cfb-card',
                            '.e62-storage-panel', '.e65-menu', '.e70-tabs', '.e72-input', '.e75-input', '.e76-input', '.e67-stat', '.e64-btn',
                            'backdrop-filter:blur(30px)', '7px7px0', '3px3px0']:
                    e80.ok(tok in comp, 'missing E147 css token ' + tok)
                e80.ok('.67-' not in css, 'no typo .67- selector')
                for bad_tok in ['e70-panel', 'e72-panel', 'e75-panel']:
                    e80.ok(bad_tok not in css, 'no wrong selector ' + bad_tok)
            check('静态契约：E147 样式单例、真实 head 且晚于 E146、59 段脚本、无 transition:all / will-change、10 个模块选择器与三皮肤关键形态', t_static)

            def t_desktop():
                collect('fluent'); collect('glass'); collect('brutal')
                # —— 拂晓 ——
                f = metrics['fluent']
                e80.eq(f['e72_card']['r'], '8px', 'fluent e72 card 8px'); e80.eq(f['e72_card']['bw'], '1px', 'fluent e72 border 1px')
                e80.eq(f['e72_overview']['r'], '4px', 'fluent e72 overview 4px'); e80.eq(f['e72_input']['r'], '4px', 'fluent e72 input 4px')
                e80.eq(f['e72_btn']['r'], '4px', 'fluent e72 btn 4px'); e80.eq(f['e72_term']['r'], '4px', 'fluent e72 term 4px')
                e80.eq(f['e70_card']['r'], '8px', 'fluent e70 card 8px'); e80.eq(f['e70_close']['r'], '4px', 'fluent e70 close 4px')
                e80.eq(f['e70_btn']['r'], '4px', 'fluent e70 btn 4px'); e80.eq(f['e70_tab']['r'], '0px', 'fluent e70 tab square')
                e80.eq(f['e70_tab']['bbw'], '2px', 'fluent e70 tab underline')
                e80.eq(f['e75_card']['r'], '8px', 'fluent e75 card 8px'); e80.eq(f['e75_input']['r'], '4px', 'fluent e75 input 4px')
                e80.eq(f['e75_note']['r'], '4px', 'fluent e75 note 4px'); e80.eq(f['e75_empty']['r'], '4px', 'fluent e75 empty 4px')
                e80.eq(f['e76_card']['r'], '8px', 'fluent e76 card 8px'); e80.eq(f['e76_box']['r'], '4px', 'fluent e76 box 4px')
                e80.eq(f['e76_input']['r'], '4px', 'fluent e76 input 4px'); e80.eq(f['e76_status']['r'], '4px', 'fluent e76 status 4px')
                e80.eq(f['e67_card']['r'], '8px', 'fluent e67 card 8px'); e80.eq(f['e67_stat']['r'], '4px', 'fluent e67 stat 4px')
                e80.eq(f['e67_check']['r'], '4px', 'fluent e67 check 4px'); e80.eq(f['e67_btn']['r'], '4px', 'fluent e67 btn 4px')
                e80.eq(f['st_panel']['blw'], '1px', 'fluent storage panel 1px rule'); e80.eq(f['st_card']['r'], '4px', 'fluent storage card 4px')
                e80.eq(f['e64_card']['r'], '8px', 'fluent editor card 8px'); e80.eq(f['e64_btn']['r'], '4px', 'fluent editor btn 4px')
                e80.eq(f['e64_state']['r'], '4px', 'fluent editor state 4px'); e80.eq(f['e65_menu']['r'], '8px', 'fluent export menu 8px')
                e80.eq(f['e65_item']['r'], '4px', 'fluent export item 4px')
                # —— 液态玻璃 ——
                g = metrics['glass']
                e80.eq(g['e72_card']['r'], '26px', 'glass e72 26px'); e80.ok('blur' in g['e72_card']['bf'], 'glass e72 blur')
                e80.eq(g['e72_overview']['r'], '18px', 'glass e72 overview 18px'); e80.eq(g['e72_input']['r'], '14px', 'glass e72 input 14px')
                e80.eq(g['e72_btn']['r'], '999px', 'glass e72 btn pill'); e80.eq(g['e72_term']['r'], '999px', 'glass e72 term pill')
                e80.eq(g['e70_card']['r'], '26px', 'glass e70 26px'); e80.eq(g['e70_close']['r'], '999px', 'glass e70 close circle')
                e80.eq(g['e70_btn']['r'], '999px', 'glass e70 btn pill'); e80.eq(g['e70_tab']['r'], '999px', 'glass e70 tab pill')
                e80.eq(g['e75_card']['r'], '26px', 'glass e75 26px'); e80.eq(g['e75_input']['r'], '14px', 'glass e75 input 14px')
                e80.eq(g['e75_note']['r'], '999px', 'glass e75 note pill'); e80.eq(g['e75_empty']['r'], '18px', 'glass e75 empty 18px')
                e80.eq(g['e76_card']['r'], '26px', 'glass e76 26px'); e80.eq(g['e76_box']['r'], '18px', 'glass e76 box 18px')
                e80.eq(g['e76_input']['r'], '14px', 'glass e76 input 14px'); e80.eq(g['e76_status']['r'], '999px', 'glass e76 status pill')
                e80.eq(g['e67_card']['r'], '26px', 'glass e67 26px'); e80.eq(g['e67_stat']['r'], '18px', 'glass e67 stat 18px')
                e80.eq(g['e67_check']['r'], '18px', 'glass e67 check 18px'); e80.eq(g['e67_btn']['r'], '999px', 'glass e67 btn pill')
                e80.eq(g['st_panel']['r'], '26px', 'glass storage panel top-left 26px'); e80.ok('blur' in g['st_panel']['bf'], 'glass storage blur')
                e80.eq(g['st_card']['r'], '18px', 'glass storage card 18px')
                e80.eq(g['e64_card']['r'], '26px', 'glass editor 26px'); e80.eq(g['e64_btn']['r'], '999px', 'glass editor btn pill')
                e80.eq(g['e64_state']['r'], '999px', 'glass editor state pill'); e80.eq(g['e65_menu']['r'], '22px', 'glass export menu 22px')
                e80.eq(g['e65_item']['r'], '999px', 'glass export item pill')
                # —— 印刷粗野 ——
                b = metrics['brutal']
                e80.eq(b['e72_card']['r'], '0px', 'brutal e72 square'); e80.ok(float(b['e72_card']['bw'].replace('px', '')) >= 2, 'brutal e72 hard border')
                e80.ok('7px 7px 0px' in b['e72_card']['bs'], 'brutal e72 hard shadow')
                e80.eq(b['e72_overview']['r'], '0px', 'brutal e72 overview square'); e80.ok('3px 3px 0px' in b['e72_overview']['bs'], 'brutal e72 overview shadow')
                e80.eq(b['e72_input']['r'], '0px', 'brutal e72 input square'); e80.eq(b['e72_input']['bw'], '2px', 'brutal e72 input border 2px')
                e80.eq(b['e72_btn']['r'], '0px', 'brutal e72 btn square'); e80.eq(b['e72_btn']['bw'], '2px', 'brutal e72 btn border 2px')
                e80.eq(b['e72_term']['r'], '0px', 'brutal e72 term square'); e80.eq(b['e72_term']['fw'], '700', 'brutal e72 term mono weight')
                e80.eq(b['e70_card']['r'], '0px', 'brutal e70 square'); e80.ok('7px 7px 0px' in b['e70_card']['bs'], 'brutal e70 shadow')
                e80.eq(b['e70_close']['r'], '0px', 'brutal e70 close square'); e80.eq(b['e70_btn']['r'], '0px', 'brutal e70 btn square')
                e80.eq(b['e70_tab']['r'], '0px', 'brutal e70 tab square'); e80.eq(b['e70_tab']['fw'], '800', 'brutal e70 active tab weight 800')
                e80.eq(b['e75_card']['r'], '0px', 'brutal e75 square'); e80.eq(b['e75_input']['r'], '0px', 'brutal e75 input square')
                e80.eq(b['e75_note']['r'], '0px', 'brutal e75 note square'); e80.eq(b['e75_empty']['r'], '0px', 'brutal e75 empty square')
                e80.eq(b['e76_card']['r'], '0px', 'brutal e76 square'); e80.eq(b['e76_box']['r'], '0px', 'brutal e76 box square')
                e80.eq(b['e76_input']['r'], '0px', 'brutal e76 input square'); e80.eq(b['e76_status']['r'], '0px', 'brutal e76 status square')
                e80.eq(b['e67_card']['r'], '0px', 'brutal e67 square'); e80.eq(b['e67_stat']['r'], '0px', 'brutal e67 stat square')
                e80.eq(b['e67_check']['r'], '0px', 'brutal e67 check square'); e80.eq(b['e67_btn']['r'], '0px', 'brutal e67 btn square')
                e80.eq(b['st_panel']['r'], '0px', 'brutal storage square'); e80.ok(float(b['st_panel']['blw'].replace('px', '')) >= 2, 'brutal storage hard border')
                e80.ok('-7px' in b['st_panel']['bs'], 'brutal storage hard shadow'); e80.eq(b['st_card']['r'], '0px', 'brutal storage card square')
                e80.eq(b['e64_card']['r'], '0px', 'brutal editor square'); e80.ok('7px 7px 0px' in b['e64_card']['bs'], 'brutal editor shadow')
                e80.eq(b['e64_btn']['r'], '0px', 'brutal editor btn square'); e80.eq(b['e64_state']['r'], '0px', 'brutal editor state square')
                e80.eq(b['e65_menu']['r'], '0px', 'brutal export menu square'); e80.ok('3px 3px 0px' in b['e65_menu']['bs'], 'brutal export menu shadow')
                e80.eq(b['e65_item']['r'], '0px', 'brutal export item square')
            check('桌面 1440×900 三皮肤：E72/E70/E75/E76/E67/E62 存储抽屉/E64 编辑器/E65 导出菜单结构与组件形态', t_desktop)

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
                    mp.evaluate("(t) => window.__E145.setTheme(t)", skin); mp.wait_for_timeout(360)
                    mp.evaluate("window.__E70.open()"); mp.wait_for_selector('#e70Team:not([hidden])', timeout=8000); mp.wait_for_timeout(420)
                    r = mp.evaluate("() => { const e = document.querySelector('#e70Team .e70-card'); const c = getComputedStyle(e); const r = e.getBoundingClientRect(); return { r: c.borderTopLeftRadius, w: r.width, right: r.right, vw: innerWidth }; }")
                    e80.eq(r['r'], radius, f'mobile {skin} e70 radius'); e80.ok(r['right'] <= r['vw'] + 1 and r['w'] <= 380, f'mobile {skin} e70 fits width')
                    if skin in ('glass', 'brutal'): mp.screenshot(path=str(SHOT / f'e147-mobile-{skin}-e70.png'))
                    mp.evaluate("window.__E70.close()"); mp.wait_for_timeout(320)
                    mp.evaluate("window.__E62.openStorage()"); mp.wait_for_selector('#e62Storage:not([hidden])', timeout=8000); mp.wait_for_timeout(480)
                    st = mp.evaluate("() => { const e = document.querySelector('#e62Storage .e62-storage-panel'); const r = e.getBoundingClientRect(); return { w: r.width, vw: innerWidth, right: r.right }; }")
                    e80.ok(abs(st['w'] - st['vw']) <= 1 and st['right'] <= st['vw'] + 1, f'mobile {skin} storage full width')
                    if skin == 'brutal': mp.screenshot(path=str(SHOT / 'e147-mobile-brutal-e62st.png'))
                    mp.evaluate("document.querySelector('[data-e62-st-close]').click()"); mp.wait_for_timeout(300)
                    ov = mp.evaluate(OVERFLOW_JS); e80.eq(ov, [], f'mobile {skin} no horizontal overflow')
                mctx.close()
            check('手机 390×844：团队空间皮肤圆角与宽度适配、存储清理抽屉全宽、无横向溢出', t_mobile)

            def t_errors():
                e80.eq(page_errors, [], 'no page errors'); e80.eq(console_errors, [], 'no console errors')
            check('0 console / page error', t_errors)
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        try: srv.stop()
        except Exception: pass
    passed = sum(1 for _, ok in results if ok)
    print(f'E147 剩余模块结果：{passed}/{len(results)} 通过；截图 {SHOT}')
    if passed != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()