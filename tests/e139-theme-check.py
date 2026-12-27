#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E139 多主题装帧 — E145 主题工坊时代回归（纸本档案契约）。
E139 的 #themePop / YS_THEME_LIST / setThemePref / applyTheme / __E139 状态机在 E145 中保留；
完整四皮肤验收见 tests/e145-theme-studio-check.py，本脚本只守纸本 8 纸色与旧入口不回退。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)

TONES = ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood', 'moonwhite', 'pinecoal']


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e139g'); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    e80.create_file(srv, '回归文档.md', kind='text', parent='root', cookie=admin, mime='text/markdown')
    browser = None; page_errors = []; console_errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append(str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E139 && window.__E145 && window.__E145.version === 'E145'", timeout=20000)
            page.wait_for_timeout(800)

            def st():
                return page.evaluate("""() => ({
                  theme: document.documentElement.dataset.theme, skin: document.documentElement.dataset.skin,
                  pref: document.documentElement.dataset.themePref, meta: (document.getElementById('themeColorMeta') || {}).content || '',
                  open: !!(window.__E139 && window.__E139.isOpen()),
                  themes: (window.__E139 && window.__E139.themes) || [],
                  checked: [...document.querySelectorAll('#themePop [data-es-opt][aria-checked="true"]')].map(x => x.dataset.esKind + ':' + x.dataset.esValue)
                })""")

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.eq(html.count('<script id="e139-theme-script">'), 1, 'E139 script kept once')
                e80.eq(html.count('<script'), 59, 'inline script count 59')
                e80.ok('e145-theme-studio-style' in html and 'e145-theme-studio-script' in html, 'E145 layer present')
                for tid in TONES:
                    e80.ok(f"id:'{tid}'" in html, f'paper tone {tid} in YS_THEME_LIST')
                e80.ok(':root[data-theme="moonwhite"]' in html and ':root[data-theme="pinecoal"]' in html, 'moonwhite/pinecoal tokens present')
                e80.ok('window.__E139' in html, '__E139 API exposed')
            check('静态契约：E139 状态机脚本与 __E139 保留、8 纸色在册且月白/松烟 token 存在、59 段脚本', t_static)

            def t_default_and_toggle():
                s = st(); e80.eq(s['theme'], 'light', 'default light'); e80.eq(s['skin'], 'paper', 'default paper skin'); e80.eq(s['pref'], 'system', 'default system')
                for tid in TONES: e80.ok(tid in s['themes'], f'__E139.themes includes {tid}')
                page.click('#themeBtn'); page.wait_for_timeout(620)
                s = st(); e80.eq(s['theme'], 'dark', 'themeBtn light→dark'); e80.eq(s['skin'], 'paper', 'dark is paper skin'); e80.eq(s['meta'], '#11151b', 'dark meta')
                page.click('#themeBtn'); page.wait_for_timeout(620)
                s = st(); e80.eq(s['theme'], 'light', 'themeBtn dark→light'); e80.eq(s['meta'], '#faf9f5', 'light meta')
            check('纸本明暗：默认 system→light/paper，顶栏 #themeBtn 在纸本皮肤下 light⇄dark 正常且 meta 跟随', t_default_and_toggle)

            def t_picker_paper():
                page.click('#themePickerBtn'); page.wait_for_function("() => window.__E139.isOpen()", timeout=3000); page.wait_for_timeout(460)
                g = page.evaluate("""() => ({ skins: document.querySelectorAll('#thBody .es-skin').length, tones: document.querySelectorAll('#thBody .es-tone').length,
                  sys: document.querySelectorAll('#thBody .es-system').length, pvSkin: document.getElementById('esPv').dataset.pvSkin })""")
                e80.eq(g['skins'], 4, '4 skin cards'); e80.eq(g['tones'], 8, '8 paper tones'); e80.eq(g['sys'], 1, 'system row'); e80.eq(g['pvSkin'], 'paper', 'paper preview')
                page.click('#thBody .es-tone[data-es-value="celadon"]'); page.wait_for_timeout(420)
                s = st(); e80.eq(s['theme'], 'celadon', 'celadon applied'); e80.eq(s['skin'], 'paper', 'celadon keeps paper skin'); e80.ok(s['open'], 'E139 picker stays open')
                e80.eq(s['checked'], ['skin:paper', 'tone:celadon'], 'checked paper + celadon')
                page.keyboard.press('Escape'); page.wait_for_timeout(380)
                e80.ok(not st()['open'], 'Esc closes E139 picker')
            check('旧入口：顶栏 #themePickerBtn 打开工坊，8 纸色可选（青瓷），点选不关闭，Esc 关闭', t_picker_paper)

            def t_settings_and_persist():
                page.click('#pfCard'); page.wait_for_timeout(320)
                page.click('[data-pf-act="settings"]'); page.wait_for_timeout(520)
                info = page.evaluate("""() => ({ skins: document.querySelectorAll('#drawer .es-set-skin').length, tones: document.querySelectorAll('#drawer .es-set-tone').length,
                  sys: document.querySelectorAll('#drawer .es-set-system').length,
                  checked: [...document.querySelectorAll('#drawer .es-settings [aria-checked="true"]')].map(x => x.dataset.esKind + ':' + x.dataset.esValue) })""")
                e80.eq(info['skins'], 4, 'settings 4 skins'); e80.eq(info['tones'], 8, 'settings 8 tones'); e80.eq(info['sys'], 1, 'settings system')
                e80.eq(info['checked'], ['skin:paper', 'tone:celadon'], 'settings sync celadon')
                page.click('#drawer .es-set-tone[data-es-value="rosewood"]'); page.wait_for_timeout(420)
                e80.eq(st()['theme'], 'rosewood', 'settings rosewood applied')
                page.click('#drawerClose'); page.wait_for_timeout(380)
                page.reload(wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E139 && window.__E145 && window.__E145.version === 'E145'", timeout=20000)
                page.wait_for_timeout(650)
                s = st(); e80.eq(s['theme'], 'rosewood', 'rosewood persisted'); e80.eq(s['pref'], 'rosewood', 'pref rosewood'); e80.eq(s['skin'], 'paper', 'rosewood skin paper')
                e80.eq(s['meta'], '#24140f', 'rosewood meta restored')
            check('设置页与持久化：设置抽屉 4 皮肤 + 8 纸色 + 跟随系统同步当前青瓷，点选紫檀并刷新后恢复', t_settings_and_persist)

            def t_errors():
                e80.eq(page_errors, [], 'page errors'); e80.eq(console_errors, [], 'console errors')
            check('全程 0 page error / 0 console error', t_errors)
            ctx.close()
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
    passed = sum(1 for _, p, _ in results if p)
    print(f'E139 回归（E145 时代）结果：{passed}/{len(results)} 通过')
    if passed != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()