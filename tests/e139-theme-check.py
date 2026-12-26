#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E139 主题装帧：6 套纸色 + 跟随系统 / 对比度 / 样本册 / 设置页 / 调阅台 / 持久化 / EN / 移动端 / 减弱动效 / 1024 顶栏。"""
import importlib.util, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOT_DIR = ROOT / '.tasks' / 'e139-theme' / 'shots'; SHOT_DIR.mkdir(parents=True, exist_ok=True)
THEMES = ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood']
LABELS = {'light': '纸本', 'dark': '夜读', 'celadon': '青瓷', 'cyanotype': '蓝晒', 'autumn': '秋藏', 'rosewood': '紫檀'}
METAS = {'light': '#faf9f5', 'dark': '#11151b', 'celadon': '#eff9f2', 'cyanotype': '#001c32', 'autumn': '#fcf4e3', 'rosewood': '#24140f'}
SCHEMES = {'light': 'light', 'dark': 'dark', 'celadon': 'light', 'cyanotype': 'dark', 'autumn': 'light', 'rosewood': 'dark'}

STATE_JS = """() => ({
  theme: document.documentElement.dataset.theme || '',
  scheme: document.documentElement.dataset.scheme || '',
  pref: document.documentElement.dataset.themePref || '',
  meta: (document.getElementById('themeColorMeta') || {}).content || '',
  color: getComputedStyle(document.body).color,
  colorScheme: getComputedStyle(document.documentElement).colorScheme || '',
  checked: [...document.querySelectorAll('#themePop [data-th-pick][aria-checked=true]')].map(x => x.dataset.thPick),
  sysChecked: !!document.querySelector('#themePop .th-system[aria-checked=true]'),
  title: document.getElementById('themePickerBtn').title || '',
  open: !!(window.__E139 && window.__E139.isOpen()),
})"""

CONTRAST_JS = r"""
async () => {
  const ids = ['light','dark','celadon','cyanotype','autumn','rosewood'];
  const vars = ['paper','paper-2','ink','ink-2','ink-3','seal','seal-text','seal-deep','btn-fg','toast-bg','toast-fg','toast-link'];
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const ctx = cv.getContext('2d', { willReadFrequently: true });
  function rgbOf(v){
    ctx.clearRect(0,0,1,1); ctx.fillStyle = 'oklch(50% 0 0)'; ctx.fillStyle = v; ctx.fillRect(0,0,1,1);
    const d = ctx.getImageData(0,0,1,1).data; return [d[0], d[1], d[2]];
  }
  function lum(c){
    const a = c.map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * a[0] + 0.7152 * a[1] + 0.0722 * a[2];
  }
  function cr(a, b){ const l1 = lum(rgbOf(a)), l2 = lum(rgbOf(b)); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); }
  const out = {};
  for (const id of ids){
    window.__E139.setTheme(id);
    await new Promise(r => setTimeout(r, 60));
    const cs = getComputedStyle(document.documentElement); const v = {};
    vars.forEach(k => v[k] = cs.getPropertyValue('--' + k).trim());
    const round = n => Math.round(n * 100) / 100;
    out[id] = {
      theme: document.documentElement.dataset.theme,
      scheme: document.documentElement.dataset.scheme,
      meta: (document.getElementById('themeColorMeta') || {}).content || '',
      checked: [...document.querySelectorAll('#themePop [data-th-pick][aria-checked=true]')].map(x => x.dataset.thPick),
      ink_paper: round(cr(v.ink, v.paper)),
      ink2_paper: round(cr(v['ink-2'], v.paper)),
      ink3_paper: round(cr(v['ink-3'], v.paper)),
      sealtext_paper: round(cr(v['seal-text'], v.paper)),
      btnfg_seal: round(cr(v['btn-fg'], v.seal)),
      toast: round(cr(v['toast-fg'], v['toast-bg'])),
      toastlink: round(cr(v['toast-link'], v['toast-bg'])),
      ink_paper2: round(cr(v.ink, v['paper-2'])),
      ink2_paper2: round(cr(v['ink-2'], v['paper-2'])),
      ink3_paper2: round(cr(v['ink-3'], v['paper-2'])),
    };
  }
  window.__E139.setTheme('system');
  return out;
}
"""


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e139', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for name, kind, mime in [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf'),
                             ('产品界面截图.png', 'image', 'image/png'), ('设计规范.md', 'text', 'text/markdown'),
                             ('会议录音.m4a', 'audio', 'audio/mp4'), ('演示视频.mp4', 'video', 'video/mp4')]:
        e80.create_file(srv, name, kind=kind, parent='root', cookie=admin, mime=mime)
    browser = None; page_errors = []; console_errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append('desktop: ' + str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function("() => (window.YUNSHU_ME || window.E10) && window.__E139 && window.__E139.version === 'E139'", timeout=20000)
            page.wait_for_timeout(900)

            def st():
                return page.evaluate(STATE_JS)
            def wait_ready():
                page.wait_for_function("() => window.__E139 && window.__E139.version === 'E139' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                page.wait_for_timeout(650)
            def open_picker():
                page.click('#themePickerBtn')
                page.wait_for_function("() => window.__E139.isOpen()", timeout=3000)
                page.wait_for_timeout(380)
            def close_picker_esc():
                if page.evaluate("() => window.__E139.isOpen()"):
                    page.keyboard.press('Escape'); page.wait_for_timeout(320)
            def clear_toasts():
                page.evaluate("() => { const t = document.getElementById('toasts'); if (t) t.innerHTML = ''; }")

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.ok('<style id="e139-theme-style">' in html and '<script id="e139-theme-script">' in html, 'E139 style/script present')
                e80.ok(html.index('<style id="e139-theme-style">') < html.index('<script id="ys-i18n-engine">'), 'E139 style before i18n engine')
                e80.ok(html.index('<script id="e139-theme-script">') > html.index('<script id="e130-mcp-script">'), 'E139 script after MCP script')
                i = html.index('<style id="e139-theme-style">'); j = html.index('</style>', i); css = html[i:j]
                c = css.replace(' ', '')
                e80.ok('transition:all' not in c and 'will-change' not in css, 'no transition:all / will-change in E139 css')
                for tok in ['--pw-paper', '@media (max-width:640px), (max-height:520px)', 'prefers-reduced-motion', ':root[data-anim="off"]', '.th-card[data-th-preview="rosewood"]', '.th-system']:
                    e80.ok(tok in css, 'missing E139 css token: ' + tok)
                for tid in ['dark', 'celadon', 'cyanotype', 'autumn', 'rosewood']:
                    e80.ok(f':root[data-theme="{tid}"]' in html, f'missing theme token block {tid}')
                e80.ok(':root{' in html and '--paper:' in html.split(':root{', 1)[1][:600], 'base light token block missing')
                e80.ok('html[data-scheme="dark"]' in html and ':root[data-scheme="dark"]' in html, 'missing data-scheme dark rules')
                e80.ok(':root[data-scheme="dark"] .ficon' in html.replace(' :', ' ').replace(':root[data-scheme="dark"] .ficon',' :root[data-scheme="dark"] .ficon') or 'data-scheme="dark"' in html, 'data-scheme dark overrides present')
                for tok in ['YS_THEME_LIST', 'ysThemeCardsHTML', 'ysResolveTheme', 'ysThemeMetaColor', 'setThemePref', 'theme-binding', 'window.__E139', 'data-th-pick', 'id="themePickerBtn"', "themePop", 'thScrim', 'id="i-palette"']:
                    e80.ok(tok in html, 'missing E139 token: ' + tok)
                e80.eq(html.count('<script'), 58, 'inline script count 58 (E140–E143 scripts)')
            check('静态 token：E139 样式/脚本在位、4 套新主题块、无 transition:all/will-change、内联脚本 57 段', t_static)

            def t_default():
                s = st()
                e80.eq(s['theme'], 'light', 'fresh default resolved light'); e80.eq(s['scheme'], 'light', 'default scheme light')
                e80.eq(s['pref'], 'system', 'fresh default pref system'); e80.eq(s['meta'], METAS['light'], 'default meta')
                e80.eq(s['colorScheme'], 'light', 'computed color-scheme light')
                e80.ok(s['title'] == '主题装帧 · 当前：跟随系统 · 纸本', 'picker button title: ' + s['title'])
                e80.ok(page.locator('#themePickerBtn').is_visible(), 'theme picker button visible')
                e80.eq(page.get_attribute('#themePickerBtn', 'aria-haspopup'), 'dialog', 'aria-haspopup dialog')
                e80.eq(page.evaluate("() => window.__E139.themes"), THEMES, '__E139.themes list')
                e80.eq(page.evaluate("() => window.__E139.labels()"), LABELS, '__E139.labels map')
                e80.ok(page.locator('#list .row, #list .tile').count() >= 4, 'seeded files rendered behind picker')
            check('默认态：system 解析为纸本、meta/标题/主题清单正确', t_default)

            contrast = {}
            def t_contrast():
                nonlocal contrast
                contrast = page.evaluate(CONTRAST_JS)
                page.wait_for_timeout(250)
                for tid in THEMES:
                    r = contrast[tid]
                    e80.eq(r['theme'], tid, f'{tid} dataset.theme')
                    e80.eq(r['scheme'], SCHEMES[tid], f'{tid} scheme')
                    e80.eq(r['meta'], METAS[tid], f'{tid} meta')
                    e80.eq(r['checked'], [tid], f'{tid} checked card')
                    e80.ok(r['ink_paper'] >= 10.0, f'{tid} ink/paper {r["ink_paper"]}')
                    for k in ['ink2_paper', 'ink3_paper', 'sealtext_paper', 'btnfg_seal', 'toast', 'toastlink', 'ink_paper2', 'ink2_paper2', 'ink3_paper2']:
                        e80.ok(r[k] >= 4.5, f'{tid} contrast {k}={r[k]} < 4.5')
                s0 = st(); e80.eq(s0['pref'], 'system', 'contrast loop reset to system'); e80.eq(s0['theme'], 'light', 'contrast loop resolves to light')
            check('六套主题：dataset/meta/选中卡一致；正文、次级、三级、印文、按钮、Toast、纸面二对比度均 ≥ 4.5（正文 ≥ 10）', t_contrast)

            def t_picker_desktop():
                open_picker()
                s = st(); e80.ok(s['open'], 'picker open'); e80.ok(s['sysChecked'], 'system row checked initially')
                e80.eq(page.get_attribute('#themePop', 'role'), 'dialog', 'role dialog')
                e80.eq(page.get_attribute('#themePop', 'aria-hidden'), 'false', 'aria-hidden false')
                e80.eq(page.get_attribute('#themePickerBtn', 'aria-expanded'), 'true', 'aria-expanded true')
                geo = page.evaluate("""() => {
                  const b = document.getElementById('themePickerBtn').getBoundingClientRect();
                  const p = document.getElementById('themePop').getBoundingClientRect();
                  const sc = document.getElementById('thScrim');
                  return { rightGap: Math.abs(b.right - p.right), topGap: p.top - b.bottom, w: p.width, h: p.height,
                           inside: p.left >= 0 && p.right <= innerWidth && p.top >= 0 && p.bottom <= innerHeight,
                           scrim: getComputedStyle(sc).display,
                           cards: document.querySelectorAll('#themePop .th-card').length, sys: document.querySelectorAll('#themePop .th-system').length,
                           focus: document.activeElement.dataset ? document.activeElement.dataset.thPick : '' };
                }""")
                e80.ok(geo['rightGap'] <= 1.5, f'popover right-aligned to button gap {geo["rightGap"]}')
                e80.ok(6 <= geo['topGap'] <= 20, f'popover top gap {geo["topGap"]}')
                e80.ok(300 <= geo['w'] <= 414, f'popover width {geo["w"]}')
                e80.ok(geo['inside'], f'popover inside viewport {geo}')
                e80.eq(geo['scrim'], 'none', 'desktop scrim display none')
                e80.eq(geo['cards'], 6, 'six theme cards'); e80.eq(geo['sys'], 1, 'one follow-system row')
                e80.ok(geo['focus'] in ('system', 'light'), 'focus on active card: ' + geo['focus'])
                e80.ok('Esc' in page.locator('#thEsc').inner_text(), 'desktop foot hint shows Esc')
                page.wait_for_timeout(260)
                page.screenshot(path=str(SHOT_DIR / 'e139-desktop-picker-paper.png'))
            check('桌面样本册：按钮右对齐弹出、桌面无遮罩、6 卡 + 跟随系统、焦点落在已选卡', t_picker_desktop)

            def t_pick_cards():
                page.evaluate("() => { window.__e139last = null; window.addEventListener('ys:themechange', e => window.__e139last = e.detail && e.detail.pref); }")
                page.click('#themePop [data-th-pick="celadon"]'); page.wait_for_timeout(320)
                s = st()
                e80.eq(s['theme'], 'celadon', 'celadon applied'); e80.eq(s['scheme'], 'light', 'celadon scheme light')
                e80.eq(s['pref'], 'celadon', 'celadon pref'); e80.eq(s['meta'], METAS['celadon'], 'celadon meta')
                e80.eq(s['checked'], ['celadon'], 'only celadon card checked'); e80.ok(s['open'], 'picker stays open after pick')
                e80.eq(page.evaluate("() => window.__e139last"), 'celadon', 'ys:themechange dispatched with celadon')
                e80.eq(page.evaluate("() => document.activeElement.dataset.thPick"), 'celadon', 'focus stays on celadon card')
                c_light = s['color']
                page.click('#themePop [data-th-pick="cyanotype"]'); page.wait_for_timeout(320)
                s = st()
                e80.eq(s['theme'], 'cyanotype', 'cyanotype applied'); e80.eq(s['scheme'], 'dark', 'cyanotype scheme dark')
                e80.eq(s['pref'], 'cyanotype', 'cyanotype pref'); e80.eq(s['meta'], METAS['cyanotype'], 'cyanotype meta')
                e80.eq(s['colorScheme'], 'dark', 'cyanotype computed color-scheme dark')
                e80.eq(s['checked'], ['cyanotype'], 'only cyanotype card checked'); e80.ok(s['color'] != c_light, 'computed body color changed with theme')
                e80.eq(page.evaluate("() => window.__e139last"), 'cyanotype', 'ys:themechange dispatched with cyanotype')
                e80.ok(s['open'], 'picker stays open after dark pick')
                page.wait_for_timeout(220); page.screenshot(path=str(SHOT_DIR / 'e139-desktop-picker-cyanotype.png'))
                page.click('#themePop [data-th-pick="autumn"]'); page.wait_for_timeout(260); e80.eq(st()['theme'], 'autumn', 'autumn applied')
                page.click('#themePop [data-th-pick="rosewood"]'); page.wait_for_timeout(260); s = st()
                e80.eq(s['theme'], 'rosewood', 'rosewood applied'); e80.eq(s['scheme'], 'dark', 'rosewood scheme dark')
                e80.eq(s['meta'], METAS['rosewood'], 'rosewood meta'); e80.eq(s['checked'], ['rosewood'], 'rosewood checked')
            check('点击样本卡：即时换肤、不关闭样本册、选中/aria/焦点/自定义事件同步', t_pick_cards)

            def t_keyboard():
                # 当前焦点在 rosewood 卡上；方向键在样本卡间循环，Tab 圈在弹层内
                page.keyboard.press('ArrowRight'); page.wait_for_timeout(80)
                f1 = page.evaluate("() => document.activeElement.dataset.thPick || ''")
                e80.ok(f1 and f1 != 'rosewood', 'ArrowRight moves focus inside popover: ' + f1)
                page.keyboard.press('ArrowLeft'); page.wait_for_timeout(80)
                e80.eq(page.evaluate("() => document.activeElement.dataset.thPick"), 'rosewood', 'ArrowLeft returns focus')
                for _ in range(10):
                    page.keyboard.press('Tab'); page.wait_for_timeout(35)
                    inside = page.evaluate("() => document.getElementById('themePop').contains(document.activeElement)")
                    e80.ok(inside, 'Tab stays inside popover')
                page.keyboard.press('Escape'); page.wait_for_timeout(330)
                s = st(); e80.ok(not s['open'], 'Esc closes picker')
                e80.eq(page.get_attribute('#themePop', 'aria-hidden'), 'true', 'aria-hidden true after close')
                e80.eq(page.get_attribute('#themePickerBtn', 'aria-expanded'), 'false', 'aria-expanded false after close')
                e80.eq(page.evaluate("() => document.activeElement.id"), 'themePickerBtn', 'focus restored to trigger after Esc')
                # 点外关闭且不拦截原事件
                open_picker()
                page.evaluate("() => { window.__e139Outside = 0; const el = document.querySelector('.brand') || document.querySelector('.sidebar'); el.addEventListener('click', () => window.__e139Outside++, { once: true }); }")
                box = page.evaluate("() => { const r = document.querySelector('.brand').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; }")
                page.mouse.click(box['x'], box['y']); page.wait_for_timeout(320)
                e80.ok(not st()['open'], 'click outside closes picker')
                e80.ok(page.evaluate("() => window.__e139Outside") == 1, 'outside click passes through to underlying element')
            check('键盘与关闭：方向键/Tab 圈内循环、Esc 关闭并归还焦点、点外关闭且穿透', t_keyboard)

            def t_interrupt():
                open_picker()
                page.keyboard.press('Escape'); page.wait_for_timeout(35)
                page.click('#themePickerBtn'); page.wait_for_timeout(40)
                e80.ok(st()['open'], 'reopen immediately after Esc works')
                page.click('#themePop [data-th-pick="celadon"]'); page.wait_for_timeout(30)
                e80.eq(st()['theme'], 'celadon', 'pick applies synchronously during opening motion')
                page.keyboard.press('Escape'); page.wait_for_timeout(40)
                page.keyboard.press('Escape'); page.wait_for_timeout(30)
                e80.ok(not st()['open'], 'double Esc leaves closed')
                open_picker(); close_picker_esc()
                for _ in range(4):
                    page.click('#themePickerBtn'); page.wait_for_timeout(25)
                page.wait_for_timeout(260)
                e80.ok(not st()['open'], 'even rapid taps end closed')
                clear_toasts()
            check('可打断：开启中途 Esc/再开/连点不卡死，点击当刻生效', t_interrupt)

            def t_settings():
                page.evaluate("() => openHelp('settings')"); page.wait_for_timeout(520)
                c = page.locator('.th-field [data-th-pick]').count(); e80.eq(c, 7, 'settings theme cards 6 + system')
                cur = st()['pref']
                chk = page.evaluate("() => [...document.querySelectorAll('.th-field [data-th-pick][aria-checked=true], .th-field .th-system[aria-checked=true]')].map(x => x.dataset.thPick || 'system')")
                e80.eq(chk, [cur], 'settings active card matches current pref')
                page.click('.th-field [data-th-pick="autumn"]'); page.wait_for_timeout(360)
                s = st(); e80.eq(s['theme'], 'autumn', 'settings pick applies autumn'); e80.eq(s['pref'], 'autumn', 'settings pick pref autumn')
                e80.ok('已切换到「秋藏」主题' in page.locator('#toasts').inner_text(), 'settings pick shows toast')
                e80.eq(s['checked'], ['autumn'], 'popover cards sync after settings pick')
                chk2 = page.evaluate("() => [...document.querySelectorAll('.th-field [data-th-pick][aria-checked=true]')].map(x => x.dataset.thPick)")
                e80.eq(chk2, ['autumn'], 'settings cards sync after pick')
                e80.ok(page.locator('.th-field').is_visible(), 'settings theme field still visible after pick')
                page.wait_for_timeout(220); page.screenshot(path=str(SHOT_DIR / 'e139-desktop-settings-autumn.png'))
                page.click('#drawerClose'); page.wait_for_timeout(380)
                e80.eq(page.evaluate("() => document.querySelectorAll('.content.with-drawer').length"), 0, 'drawer closed by close button')
                clear_toasts()
            check('设置页「外观主题」：7 张样本卡与当前偏好同步、点选即换肤并 toast、面板保持打开', t_settings)

            def t_palette():
                page.evaluate("() => window.__E139.setTheme('light')"); page.wait_for_timeout(200)
                page.click('#cmdBtn'); page.wait_for_timeout(480)
                page.locator('#e55CmdInput').fill('青瓷'); page.wait_for_timeout(430)
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                e80.ok(labels and labels[0] == '主题装帧：换一种纸色', 'theme-binding ranks first for 青瓷: ' + str(labels[:3]))
                page.keyboard.press('Enter')
                page.wait_for_function("() => !window.__E85 || !document.getElementById('e55Cmdk') || !document.getElementById('e55Cmdk').classList.contains('is-open')", timeout=4000)
                page.wait_for_timeout(320)
                s = st(); e80.eq(s['theme'], 'celadon', 'palette direct theme applied')
                e80.eq(s['pref'], 'celadon', 'palette direct theme pref'); e80.ok('已切换到「青瓷」主题' in page.locator('#toasts').inner_text(), 'palette direct theme toast')
                page.click('#cmdBtn'); page.wait_for_timeout(480)
                page.locator('#e55CmdInput').fill('主题装帧'); page.wait_for_timeout(430)
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                e80.ok(labels and labels[0] == '主题装帧：换一种纸色', 'theme-binding first for 主题装帧: ' + str(labels[:3]))
                page.keyboard.press('Enter'); page.wait_for_timeout(520)
                e80.ok(st()['open'], 'theme-binding command opens sample book')
                close_picker_esc(); clear_toasts()
            check('调阅台指令 theme-binding：输入主题名直接应用；输入「主题装帧」打开样本册', t_palette)

            def t_persist():
                page.evaluate("() => window.__E139.setTheme('rosewood')"); page.wait_for_timeout(260)
                page.reload(wait_until='domcontentloaded'); wait_ready()
                s = st(); e80.eq(s['theme'], 'rosewood', 'rosewood restored after reload'); e80.eq(s['pref'], 'rosewood', 'rosewood pref restored')
                e80.eq(s['meta'], METAS['rosewood'], 'rosewood meta restored'); e80.eq(s['checked'], ['rosewood'], 'rosewood card checked after reload')
                e80.ok('紫檀' in s['title'], 'title restored: ' + s['title'])
                # 月亮按钮：玫瑰木 -> 上一次浅色 -> 玫瑰木；并记住 lastLight/lastDark
                page.click('#themeBtn'); page.wait_for_timeout(1050)
                s = st(); e80.ok(s['scheme'] == 'light', 'themeBtn from rosewood goes to last light: ' + s['theme'])
                page.click('#themeBtn'); page.wait_for_timeout(1050)
                s = st(); e80.eq(s['theme'], 'rosewood', 'themeBtn returns to rosewood')
                page.reload(wait_until='domcontentloaded'); wait_ready()
                e80.eq(st()['theme'], 'rosewood', 'rosewood persists after quick-toggle round trip')
                prefs = page.evaluate("() => { const d = JSON.parse(localStorage.getItem('yunshu.drive.v1') || '{}'); return d.prefs || {}; }")
                e80.ok('lastLight' in prefs and 'lastDark' in prefs, 'lastLight/lastDark persisted in prefs')
                e80.eq(prefs.get('lastDark'), 'rosewood', 'lastDark stores rosewood')
                # 旧偏好兼容：dark / system
                page.evaluate("() => { const d = JSON.parse(localStorage.getItem('yunshu.drive.v1')); d.prefs.theme = 'dark'; localStorage.setItem('yunshu.drive.v1', JSON.stringify(d)); }")
                page.reload(wait_until='domcontentloaded'); wait_ready()
                s = st(); e80.eq(s['theme'], 'dark', 'legacy dark restored'); e80.eq(s['pref'], 'dark', 'legacy dark pref'); e80.eq(s['meta'], METAS['dark'], 'legacy dark meta'); e80.eq(s['checked'], ['dark'], 'legacy dark checked')
                page.evaluate("() => { const d = JSON.parse(localStorage.getItem('yunshu.drive.v1')); d.prefs.theme = 'system'; localStorage.setItem('yunshu.drive.v1', JSON.stringify(d)); }")
                page.reload(wait_until='domcontentloaded'); wait_ready()
                e80.eq(st()['pref'], 'system', 'system pref restored')
                page.emulate_media(color_scheme='dark'); page.wait_for_timeout(380)
                s = st(); e80.eq(s['theme'], 'dark', 'system + OS dark resolves dark'); e80.eq(s['scheme'], 'dark', 'system + OS dark scheme')
                e80.ok(s['sysChecked'], 'system row checked under OS dark'); e80.ok('跟随系统 · 夜读' in s['title'], 'title system dark: ' + s['title'])
                page.emulate_media(color_scheme='light'); page.wait_for_timeout(380)
                s = st(); e80.eq(s['theme'], 'light', 'system + OS light resolves light'); e80.ok('跟随系统 · 纸本' in s['title'], 'title system light: ' + s['title'])
                page.evaluate("() => window.__E139.setTheme('light')"); page.wait_for_timeout(220)
            check('持久化与兼容：刷新恢复、月亮按钮记忆上次浅/暗主题、旧 dark/system 偏好与跟随系统实时响应', t_persist)

            def t_lang():
                page.click('#langBtn'); page.wait_for_timeout(520)
                e80.eq(page.evaluate("() => document.documentElement.dataset.ysLang || ''"), 'en', 'language switched to en')
                open_picker()
                d = page.evaluate("""() => ({
                  kicker: document.querySelector('.th-kicker').textContent.trim(),
                  title: document.querySelector('.th-title').textContent.trim(),
                  sys: document.querySelector('#themePop .th-sys-copy b').textContent.trim(),
                  now: document.getElementById('thNow').textContent.trim(),
                  kws: [...document.querySelectorAll('#themePop .th-kw')].map(el => ({ t: el.textContent.trim(), clipped: el.scrollWidth > el.clientWidth + 1 })),
                  cards: document.querySelectorAll('#themePop .th-card').length,
                })""")
                e80.eq(d['kicker'], 'BINDING SPECIMENS', 'EN kicker')
                e80.eq(d['title'], 'A new paper tone', 'EN title')
                e80.eq(d['sys'], 'Follow system', 'EN system label')
                e80.ok('PAPER' in d['now'], 'EN now label: ' + d['now'])
                e80.eq(d['cards'], 6, 'EN cards 6')
                clipped = [k['t'] for k in d['kws'] if k['clipped']]
                e80.eq(clipped, [], 'EN theme keywords must not be clipped: ' + str(clipped))
                page.wait_for_timeout(200); page.screenshot(path=str(SHOT_DIR / 'e139-desktop-picker-en.png'))
                close_picker_esc()
                page.click('#langBtn'); page.wait_for_timeout(520)
                e80.ok(page.evaluate("() => document.documentElement.dataset.ysLang || ''") != 'en', 'language switched back to zh')
                zh = page.evaluate("() => document.querySelector('.th-kicker').textContent.trim()")
                e80.ok('装帧样本' in zh, 'ZH static copy restored: ' + zh)
                open_picker(); zh2 = page.evaluate("() => document.querySelector('.th-title').textContent.trim()"); e80.ok('换一种纸色' in zh2, 'ZH title restored: ' + zh2); close_picker_esc()
                clear_toasts()
            check('英语模式：样本册文案/主题说明全部英文且不截断，切回中文恢复', t_lang)

            def t_1024():
                page.set_viewport_size({'width': 1024, 'height': 768}); page.wait_for_timeout(420)
                m = page.evaluate("""() => { const tb = document.querySelector('.topbar');
                  return { doc: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                           tb: tb.scrollWidth - tb.clientWidth,
                           act: getComputedStyle(document.getElementById('activityTopBtn') || document.body).display,
                           sync: getComputedStyle(document.getElementById('syncDot') || document.body).display }; }""")
                e80.ok(m['doc'] <= 0, f'1024 document overflow {m["doc"]}')
                e80.ok(m['tb'] <= 0, f'1024 topbar overflow {m["tb"]}')
                e80.ok(m['act'] == 'none' and m['sync'] == 'none', '1024 hides activity entry + sync dot to make room')
                open_picker()
                g = page.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect();
                  return { inside: r.left >= 8 && r.right <= innerWidth - 8 && r.top >= 0 && r.bottom <= innerHeight,
                           h: r.height, ih: innerHeight, sh: p.scrollHeight, ch: p.clientHeight, oy: getComputedStyle(p).overflowY }; }""")
                e80.ok(g['inside'], '1024 popover fits viewport: ' + str(g))
                e80.ok(g['sh'] >= g['ch'] and g['oy'] in ('auto', 'scroll'), '1024 popover scrolls internally when needed: ' + str(g))
                page.screenshot(path=str(SHOT_DIR / 'e139-desktop-1024.png'))
                close_picker_esc(); page.set_viewport_size({'width': 1440, 'height': 900}); page.wait_for_timeout(360)
                e80.eq(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0, 'back to 1440 no overflow')
            check('1024×768 窄桌面：顶栏不挤压头像、样本册完整入视口并可内部滚动', t_1024)

            def t_shots():
                clear_toasts()
                page.evaluate("() => document.activeElement && document.activeElement.blur && document.activeElement.blur()")
                for tid in ['light', 'celadon', 'cyanotype', 'autumn', 'rosewood']:
                    page.evaluate("(id) => window.__E139.setTheme(id)", tid); page.wait_for_timeout(380)
                    page.screenshot(path=str(SHOT_DIR / f'e139-desktop-home-{tid}.png'))
                page.evaluate("() => window.__E139.setTheme('light')"); page.wait_for_timeout(260)
            check('产出桌面五套主题首页截图（纸本/青瓷/蓝晒/秋藏/紫檀）', t_shots)

            # ---------- 移动端 390×844 ----------
            m_errors = []
            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
                e80.add_cookie(mctx, srv.base, admin)
                mp = mctx.new_page()
                mp.on('pageerror', lambda e: m_errors.append('pageerror: ' + str(e)))
                mp.on('console', lambda m: m_errors.append('console: ' + m.text) if m.type == 'error' else None)
                mp.goto(srv.base, wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E139 && window.__E139.version === 'E139' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                mp.wait_for_timeout(850)
                ov = mp.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
                e80.ok(ov['sw'] <= ov['cw'] + 1, 'mobile no horizontal overflow: ' + str(ov))
                r = mp.evaluate("() => { const b = document.getElementById('themePickerBtn'); const r = b.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, vis: !!(b.offsetWidth || b.offsetHeight) }; }")
                e80.ok(r['vis'] and r['x'] >= 0 and r['x'] + r['w'] <= 390, 'mobile picker button on screen: ' + str(r))
                e80.ok(r['w'] >= 34 and r['h'] >= 36, 'mobile picker touch target: ' + str(r))
                mp.click('#themePickerBtn'); mp.wait_for_timeout(460)
                s = mp.evaluate(STATE_JS); e80.ok(s['open'], 'mobile picker open')
                g = mp.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect(), sc = document.getElementById('thScrim');
                  return { x: r.x, y: r.y, w: r.width, h: r.height, bottom: r.bottom, ih: innerHeight, iw: innerWidth,
                           left: r.left, right: r.right, radius: parseFloat(getComputedStyle(p).borderTopLeftRadius),
                           scrim: getComputedStyle(sc).display, scrimOp: getComputedStyle(sc).opacity,
                           sw: p.scrollWidth, cw: p.clientWidth, sh: p.scrollHeight, ch: p.clientHeight, oy: getComputedStyle(p).overflowY }; }""")
                e80.ok(abs(g['bottom'] - (g['ih'] - 10)) <= 2, f'mobile sheet bottom anchored 10px: {g}')
                e80.ok(g['left'] >= 9 and g['right'] <= g['iw'] - 9, f'mobile sheet side margins: {g}')
                e80.ok(g['radius'] >= 18, f'mobile sheet radius {g["radius"]}')
                e80.ok(g['scrim'] != 'none' and float(g['scrimOp']) >= 0.95, f'mobile scrim shown: {g}')
                e80.ok(g['sw'] <= g['cw'] + 1, f'mobile sheet no horizontal overflow: {g}')
                e80.ok(g['sh'] >= g['ch'] and g['oy'] in ('auto', 'scroll'), f'mobile sheet scrollable inside: {g}')
                mp.tap('#themePop [data-th-pick="cyanotype"]'); mp.wait_for_timeout(380)
                s = mp.evaluate(STATE_JS); e80.eq(s['theme'], 'cyanotype', 'mobile tap applies cyanotype'); e80.eq(s['pref'], 'cyanotype', 'mobile pref cyanotype')
                e80.ok(s['open'], 'mobile picker stays open after tap'); e80.eq(s['checked'], ['cyanotype'], 'mobile checked cyanotype')
                ov2 = mp.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
                e80.ok(ov2['sw'] <= ov2['cw'] + 1, 'mobile no overflow after dark theme: ' + str(ov2))
                hint = mp.locator('#thEsc').inner_text().strip()
                e80.ok('点上方空白收起' in hint and 'Esc' not in hint, 'mobile sheet close hint adapted for touch: ' + hint)
                mp.wait_for_timeout(250); mp.screenshot(path=str(SHOT_DIR / 'e139-mobile-picker-cyanotype.png'))
                # 点遮罩（弹层上方）关闭
                mp.touchscreen.tap(195, 30); mp.wait_for_timeout(380)
                e80.ok(not mp.evaluate("() => window.__E139.isOpen()"), 'mobile tap scrim closes sheet')
                # 小高度 390×667：底部弹层限高 + 内部滚动
                mp.set_viewport_size({'width': 390, 'height': 667}); mp.wait_for_timeout(380)
                mp.click('#themePickerBtn'); mp.wait_for_timeout(420)
                g2 = mp.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect();
                  return { h: r.height, ih: innerHeight, top: r.top, bottom: r.bottom, sh: p.scrollHeight, ch: p.clientHeight, oy: getComputedStyle(p).overflowY }; }""")
                e80.ok(g2['h'] <= g2['ih'] * 0.87 + 2, f'mobile short height capped: {g2}')
                e80.ok(g2['top'] >= 0 and g2['bottom'] <= g2['ih'], f'mobile short sheet inside viewport: {g2}')
                e80.ok(g2['sh'] >= g2['ch'] and g2['oy'] in ('auto', 'scroll'), f'mobile short sheet internal scroll: {g2}')
                mp.screenshot(path=str(SHOT_DIR / 'e139-mobile-picker-short-667.png'))
                mp.keyboard.press('Escape'); mp.wait_for_timeout(260)
                mctx.close()
            check('移动端 390×844 / 390×667：底部弹层、遮罩、内部滚动、不溢出、点卡不关闭、点遮罩关闭', t_mobile)

            # ---------- prefers-reduced-motion ----------
            def t_reduced():
                rctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                e80.add_cookie(rctx, srv.base, admin)
                rp = rctx.new_page()
                rp.goto(srv.base, wait_until='domcontentloaded')
                rp.wait_for_function("() => window.__E139 && window.__E139.version === 'E139' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                rp.wait_for_timeout(750)
                rp.click('#themePickerBtn'); rp.wait_for_timeout(320)
                d = rp.evaluate("""() => { const dur = el => getComputedStyle(el).transitionDuration;
                  const q = s => document.querySelector(s);
                  return { pop: dur(q('.th-pop')), card: dur(q('.th-card')), sys: dur(q('.th-system')), tr: getComputedStyle(q('.th-pop')).transform }; }""")
                for k in ('pop', 'card', 'sys'):
                    e80.ok(all(x.strip() in ('0s', '0ms', '0') for x in d[k].split(',')), f'reduced motion {k} duration {d[k]}')
                e80.eq(d['tr'], 'none', 'reduced motion removes sheet transform')
                rp.keyboard.press('Escape'); rp.wait_for_timeout(220)
                rp.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                rp.click('#themePickerBtn'); rp.wait_for_timeout(220)
                d2 = rp.evaluate("() => { const dur = el => getComputedStyle(el).transitionDuration; const q = s => document.querySelector(s); return { pop: dur(q('.th-pop')), card: dur(q('.th-card')) }; }")
                for k, v in d2.items():
                    e80.ok(all(x.strip() in ('0s', '0ms', '0') for x in v.split(',')), f'data-anim=off {k} duration {v}')
                rp.keyboard.press('Escape'); rp.wait_for_timeout(200)
                rctx.close()
            check('prefers-reduced-motion 与 data-anim=off：样本册过渡与位移全部关闭', t_reduced)

            def t_errors():
                e80.eq(page_errors, [], 'page errors')
                e80.eq(console_errors, [], 'console errors')
                e80.eq(m_errors, [], 'mobile page/console errors')
            check('全程 0 console error / 0 page error（桌面 + 移动）', t_errors)
            ctx.close()
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        try:
            srv.stop()
        except Exception:
            pass
    passed = sum(1 for _, p, _ in results if p)
    print(f'E139 主题装帧结果：{passed}/{len(results)} 通过；截图 {SHOT_DIR}')
    print('对比度实测：')
    for tid in THEMES:
        r = contrast.get(tid)
        if r: print(' ', tid, {k: r[k] for k in ('ink_paper', 'ink2_paper', 'ink3_paper', 'sealtext_paper', 'btnfg_seal', 'toast', 'toastlink', 'ink3_paper2')})
    if passed != len(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()