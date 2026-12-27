#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E144 主题展厅 → E145 主题工坊 迁移守卫。
E144「八套纸色展厅」方案已被用户否决并由 E145 四套设计语言取代；
本脚本确认 E144 层无残留、E145 接管，并验证 8 纸色（含月白/松烟）在工坊内仍可选。
完整验收见 tests/e145-theme-studio-check.py。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    def t_static():
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        for token in ['e144-theme-gallery-style', 'e144-theme-gallery-script', 'window.__E144', '.th-choice-ind', '.th-gallery', 'th-e144-sheet']:
            e80.ok(token not in html, 'E144 remnant: ' + token)
        e80.eq(html.count('<script id="e145-theme-studio-script">'), 1, 'E145 script once')
        e80.eq(html.count('<style id="e145-theme-studio-style">'), 1, 'E145 style once')
        e80.eq(html.count('<script'), 59, 'inline script count 59')
    check('静态迁移守卫：E144 style/script/__E144/展厅选择器全部移除，E145 层各一份，59 段脚本', t_static)

    srv = e80.Server(prefix='e144g'); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    e80.create_file(srv, '迁移守卫.md', kind='text', parent='root', cookie=admin, mime='text/markdown')
    browser = None; errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: errors.append('pageerror: ' + str(e)))
            page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E145 && window.__E145.version === 'E145'", timeout=20000)
            page.wait_for_timeout(760)

            def t_runtime():
                r = page.evaluate("""() => ({ e144: typeof window.__E144, e145: window.__E145 && window.__E145.version,
                  oldNodes: document.querySelectorAll('.th-gallery, .th-choice-ind, .th-swatch, .th-row').length,
                  e145Style: !!document.getElementById('e145-theme-studio-style') })""")
                e80.eq(r['e144'], 'undefined', '__E144 undefined'); e80.eq(r['e145'], 'E145', '__E145 E145')
                e80.eq(r['oldNodes'], 0, 'no E144 DOM classes'); e80.ok(r['e145Style'], 'E145 style in DOM')
            check('运行时守卫：__E144 不存在、__E145=E145、无 E144 DOM 节点、E145 样式已加载', t_runtime)

            def t_picker():
                page.click('#themePickerBtn'); page.wait_for_function("() => window.__E145.isOpen()", timeout=3000); page.wait_for_timeout(460)
                g = page.evaluate("""() => ({ skins: document.querySelectorAll('#thBody .es-skin').length,
                  thumbs: [...document.querySelectorAll('#thBody .es-thumb')].map(x => x.dataset.thumb),
                  tones: [...document.querySelectorAll('#thBody .es-tone')].map(x => x.dataset.esValue),
                  title: document.querySelector('#themePop .th-title').textContent })""")
                e80.eq(g['skins'], 4, '4 design-language cards'); e80.eq(g['thumbs'], ['paper', 'fluent', 'glass', 'brutal'], 'layout thumbnails')
                e80.eq(g['tones'], ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood', 'moonwhite', 'pinecoal'], '8 paper tones incl. moonwhite/pinecoal')
                e80.eq(g['title'], '换一种设计语言', 'E145 studio title')
                page.hover('#thBody .es-tone[data-es-value="moonwhite"]'); page.wait_for_timeout(360)
                pv = page.evaluate("() => ({ name: document.getElementById('esPvName').textContent, skin: document.getElementById('esPv').dataset.pvSkin, bg: getComputedStyle(document.getElementById('esPv')).backgroundColor })")
                e80.eq(pv['name'], '月白', 'hover moonwhite preview'); e80.eq(pv['skin'], 'paper', 'moonwhite preview stays paper skin')
                e80.eq(page.evaluate("() => document.documentElement.dataset.theme"), 'light', 'hover does not apply')
                page.mouse.move(20, 20); page.wait_for_timeout(300)
                page.keyboard.press('Escape'); page.wait_for_timeout(360)
            check('工坊接管：4 张布局缩略图皮肤卡 + 8 纸色（月白/松烟），悬停月白只预览不改主题，Esc 关闭', t_picker)

            def t_errors():
                e80.eq(errors, [], 'runtime errors')
            check('全程 0 page error / 0 console error', t_errors)
            ctx.close()
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        try: srv.stop()
        except Exception: pass
    passed = sum(1 for _, p, _ in results if p)
    print(f'E144→E145 迁移守卫结果：{passed}/{len(results)} 通过')
    if passed != len(results): raise SystemExit(1)


if __name__ == '__main__':
    main()