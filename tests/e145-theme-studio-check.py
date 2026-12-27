#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E145 主题工坊：四套独立设计语言（纸本档案 / 拂晓 / 液态玻璃 / 印刷粗野）+ 纸本 8 纸色与跟随系统。
验收：静态契约、四皮肤结构性 computed style、8 纸色 token 与对比度、布局预览式主题卡、
悬停预览、点击应用、跟随系统、设置同步、键盘/关闭、持久化、调阅台、英文、1024、移动 390/320、降级、0 报错。
"""
import importlib.util, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOT_DIR = ROOT / '.tasks' / 'e145-theme-studio' / 'shots'; SHOT_DIR.mkdir(parents=True, exist_ok=True)

SKINS = ['paper', 'fluent', 'glass', 'brutal']
TONES = ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood', 'moonwhite', 'pinecoal']
ALL = TONES + ['fluent', 'glass', 'brutal']
SKIN_NAMES = {'paper': '纸本档案', 'fluent': '拂晓', 'glass': '液态玻璃', 'brutal': '印刷粗野'}
SKIN_EN = {'paper': 'Paper Ledger', 'fluent': 'Fluent', 'glass': 'Liquid Glass', 'brutal': 'Print Brutal'}
METAS = {'light': '#faf9f5', 'dark': '#11151b', 'celadon': '#eff9f2', 'cyanotype': '#001c32', 'autumn': '#fcf4e3',
         'rosewood': '#24140f', 'moonwhite': '#eff6fb', 'pinecoal': '#0f1411',
         'fluent': '#fcfcfc', 'glass': '#080d1e', 'brutal': '#f4efdb'}
SCHEMES = {'light': 'light', 'dark': 'dark', 'celadon': 'light', 'cyanotype': 'dark', 'autumn': 'light',
           'rosewood': 'dark', 'moonwhite': 'light', 'pinecoal': 'dark', 'fluent': 'light', 'glass': 'dark', 'brutal': 'light'}
PAPER_TONES = {'light': None, 'dark': None, 'celadon': 'oklch(97.2% 0.013 155)', 'cyanotype': 'oklch(22.0% 0.055 245)',
               'autumn': 'oklch(96.8% 0.024 84)', 'rosewood': 'oklch(21.0% 0.028 35)',
               'moonwhite': 'oklch(97.0% 0.010 240)', 'pinecoal': 'oklch(18.5% 0.010 160)'}

STATE_JS = """() => ({
  theme: document.documentElement.dataset.theme || '',
  skin: document.documentElement.dataset.skin || '',
  scheme: document.documentElement.dataset.scheme || '',
  pref: document.documentElement.dataset.themePref || '',
  meta: (document.getElementById('themeColorMeta') || {}).content || '',
  colorScheme: getComputedStyle(document.documentElement).colorScheme || '',
  open: !!(window.__E145 && window.__E145.isOpen()),
  e139Open: !!(window.__E139 && window.__E139.isOpen()),
  title: (document.getElementById('themePickerBtn') || {}).title || '',
  aria: (document.getElementById('themePickerBtn') || {}).getAttribute ? document.getElementById('themePickerBtn').getAttribute('aria-label') : '',
  checked: [...document.querySelectorAll('#themePop [data-es-opt][aria-checked="true"]')].map(x => x.dataset.esKind + ':' + x.dataset.esValue),
  themeBtnDisplay: getComputedStyle(document.getElementById('themeBtn') || document.body).display,
  paperTone: (() => { try { const d = JSON.parse(localStorage.getItem('yunshu.drive.v1') || '{}'); return (d.prefs || {}).paperTone || ''; } catch (e) { return ''; } })()
})"""

MAIN_JS = """() => {
  const g = s => { const e = document.querySelector(s); if (!e) return null; const c = getComputedStyle(e);
    return { w: c.width, h: c.height, r: c.borderTopLeftRadius, bl: c.borderBottomLeftRadius, br: c.borderBottomRightRadius, ml: c.marginLeft, bw: c.borderBottomWidth, brw: c.borderRightWidth,
             bt: c.borderTopWidth, bg: c.backgroundColor, bgi: c.backgroundImage, bf: c.backdropFilter || c.webkitBackdropFilter || 'none',
             sh: c.boxShadow, ff: c.fontFamily, tr: c.transform }; };
  return { theme: document.documentElement.dataset.theme, skin: document.documentElement.dataset.skin,
    bodyFont: getComputedStyle(document.body).fontFamily, sidebar: g('#sidebar'), topbar: g('.topbar'),
    navActive: g('#sidebar .nav-item.is-active'), upload: g('#uploadBtn'), search: g('.search'),
    chipOn: g('.toolbar .chip.is-on'), row: g('.row'), thead: g('#thead'), sorts: g('.sorts'),
    pickerBtn: g('#themePickerBtn'), notif: g('#e66NotifBtn'), langBtn: g('#langBtn'),
    pop: g('#themePop'), storage: g('.storage'), themeBtnDisplay: getComputedStyle(document.getElementById('themeBtn') || document.body).display };
}"""

OPEN_JS = """() => {
  const p = document.getElementById('themePop'), r = p.getBoundingClientRect(), sc = document.getElementById('thScrim');
  const right = document.querySelector('#thBody .es-right');
  return { x: r.x, y: r.y, w: r.width, h: r.height, l: r.left, rt: r.right, t: r.top, b: r.bottom, cx: (r.left + r.right) / 2,
    inside: r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight,
    cls: p.className, radius: parseFloat(getComputedStyle(p).borderTopLeftRadius),
    scrimDisplay: getComputedStyle(sc).display, scrimOp: parseFloat(getComputedStyle(sc).opacity),
    skins: document.querySelectorAll('#thBody .es-skin').length, tones: document.querySelectorAll('#thBody .es-tone').length,
    sys: document.querySelectorAll('#thBody .es-system').length, thumbs: [...document.querySelectorAll('#thBody .es-thumb')].map(x => x.dataset.thumb),
    traits: document.querySelectorAll('#esPvTraits .es-trait').length, pv: !!document.getElementById('esPv'),
    pvRows: document.querySelectorAll('#esPv .es-pv-row').length, pvSkin: (document.getElementById('esPv') || { dataset: {} }).dataset.pvSkin,
    pvName: (document.getElementById('esPvName') || {}).textContent || '', pvEn: (document.getElementById('esPvEn') || {}).textContent || '',
    noteTitle: (document.getElementById('esNoteTitle') || {}).textContent || '', noteDesc: (document.getElementById('esNoteDesc') || {}).textContent || '',
    hint: (document.getElementById('esPaperHint') || {}).textContent || '',
    rightSH: right ? right.scrollHeight : 0, rightCH: right ? right.clientHeight : 0,
    scrollH: p.scrollHeight, clientH: p.clientHeight, overflowY: getComputedStyle(p).overflowY,
    colCount: getComputedStyle(p).gridTemplateColumns ? 0 : 0,
    skinsCols: getComputedStyle(document.querySelector('#thBody .es-skins')).gridTemplateColumns.split(' ').length,
    focusKind: document.activeElement && document.activeElement.dataset ? (document.activeElement.dataset.esKind || '') : '',
    focusVal: document.activeElement && document.activeElement.dataset ? (document.activeElement.dataset.esValue || '') : '',
    title: (document.querySelector('#themePop .th-title') || {}).textContent || '',
    lead: (document.querySelector('#themePop .th-lead') || {}).textContent || '',
    kicker: (document.querySelector('#themePop .th-kicker') || {}).textContent || '',
    footCur: (document.getElementById('thCurrent') || {}).textContent || '',
    skinNames: [...document.querySelectorAll('#thBody .es-skin-title b')].map(x => x.textContent),
    skinEns: [...document.querySelectorAll('#thBody .es-skin-title em')].map(x => x.textContent),
    toneLabels: [...document.querySelectorAll('#thBody .es-tone-label')].map(x => x.textContent),
    kws: [...document.querySelectorAll('#thBody .es-skin-kw')].map(el => ({ t: el.textContent.trim(), clipped: el.scrollWidth > el.clientWidth + 1 })) };
}"""

CONTRAST_JS = r"""
async () => {
  const ids = ['light','dark','celadon','cyanotype','autumn','rosewood','moonwhite','pinecoal','fluent','glass','brutal'];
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
    window.__E145.setTheme(id);
    await new Promise(r => setTimeout(r, 70));
    const cs = getComputedStyle(document.documentElement); const v = {};
    vars.forEach(k => v[k] = cs.getPropertyValue('--' + k).trim());
    const round = n => Math.round(n * 100) / 100;
    out[id] = {
      theme: document.documentElement.dataset.theme, skin: document.documentElement.dataset.skin,
      scheme: document.documentElement.dataset.scheme, meta: (document.getElementById('themeColorMeta') || {}).content || '',
      colorScheme: getComputedStyle(document.documentElement).colorScheme || '', paper: v.paper,
      ink_paper: round(cr(v.ink, v.paper)), ink2_paper: round(cr(v['ink-2'], v.paper)),
      ink3_paper: round(cr(v['ink-3'], v.paper)), sealtext_paper: round(cr(v['seal-text'], v.paper)),
      btnfg_seal: round(cr(v['btn-fg'], v.seal)), toast: round(cr(v['toast-fg'], v['toast-bg'])),
      toastlink: round(cr(v['toast-link'], v['toast-bg'])), ink_paper2: round(cr(v.ink, v['paper-2'])),
      ink2_paper2: round(cr(v['ink-2'], v['paper-2'])), ink3_paper2: round(cr(v['ink-3'], v['paper-2']))
    };
  }
  window.__E145.setTheme('system');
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

    srv = e80.Server(prefix='e145', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for name, kind, mime in [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf'),
                             ('产品界面截图.png', 'image', 'image/png'), ('设计规范.md', 'text', 'text/markdown'),
                             ('会议录音.m4a', 'audio', 'audio/mp4'), ('演示视频.mp4', 'video', 'video/mp4')]:
        e80.create_file(srv, name, kind=kind, parent='root', cookie=admin, mime=mime)
    browser = None; page_errors = []; console_errors = []; m_errors = []; contrast = {}; metrics_log = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            e80.add_cookie(ctx, srv.base, admin)
            page = ctx.new_page()
            page.on('pageerror', lambda e: page_errors.append('desktop: ' + str(e)))
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.goto(srv.base, wait_until='domcontentloaded')
            page.wait_for_function("() => (window.YUNSHU_ME || window.E10) && window.__E139 && window.__E145 && window.__E145.version === 'E145'", timeout=20000)
            page.wait_for_timeout(850)

            def st(): return page.evaluate(STATE_JS)
            def metrics(): return page.evaluate(MAIN_JS)
            def wait_ready():
                page.wait_for_function("() => window.__E139 && window.__E145 && window.__E145.version === 'E145' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                page.wait_for_timeout(700)
            def open_picker():
                page.click('#themePickerBtn')
                page.wait_for_function("() => window.__E145.isOpen()", timeout=3000)
                page.wait_for_timeout(480)
            def close_picker():
                if page.evaluate("() => window.__E145.isOpen()"):
                    page.keyboard.press('Escape'); page.wait_for_timeout(360)
            def clear_toasts():
                page.evaluate("() => { const t = document.getElementById('toasts'); if (t) t.innerHTML = ''; }")
            def set_theme(t):
                page.evaluate("(t) => window.__E145.setTheme(t)", t); page.wait_for_timeout(380)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                i = html.index('<style id="e145-theme-studio-style">'); j = html.index('</style>', i); css = html[i:j]
                ji = html.index('<script id="e145-theme-studio-script">'); js = html[ji:html.index('</script>', ji)]
                e80.eq(html.count('<style id="e145-theme-studio-style">'), 1, 'E145 style once')
                e80.eq(html.count('<script id="e145-theme-studio-script">'), 1, 'E145 script once')
                e80.ok(html.index('<script id="e145-theme-studio-script">') > html.index('<script id="e143-home-script">'), 'E145 script after E143')
                e80.ok(html.index('<script id="e145-theme-studio-script">') < html.rfind('</body>'), 'E145 script inside body')
                e80.ok(html.index('<style id="e145-theme-studio-style">') < html.index('</head>'), 'E145 style inside real head')
                e80.eq(html.count('<script'), 59, 'inline script count 59')
                e80.ok('e144-theme-gallery' not in html and '__E144' not in html and '.th-choice-ind' not in css, 'no E144 gallery remnants')
                c = css.replace(' ', '')
                e80.ok('transition:all' not in c and 'will-change' not in css, 'no transition:all / will-change in E145 css')
                for tok in [':root[data-theme="moonwhite"]', ':root[data-theme="pinecoal"]', ':root[data-theme="fluent"]',
                            ':root[data-theme="glass"]', ':root[data-theme="brutal"]', '.es-skin', '.es-thumb[data-thumb="brutal"]',
                            '.es-tone', '.es-system', '.es-stage-tray', 'e145-sheet', '.es-settings', 'prefers-reduced-motion', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E145 css token: ' + tok)
                for tok in ['window.__E145', 'ysThemeCardsHTML = settingsHTML', "version: 'E145'", 'data-es-opt', 'e145-studio', 'e145-sheet']:
                    e80.ok(tok in js, 'missing E145 js token: ' + tok)
                for tok in ["id:'fluent'", "id:'glass'", "id:'brutal'", "skin:'paper'", "id:'moonwhite'", "id:'pinecoal'"]:
                    e80.ok(tok in html, 'missing theme table token: ' + tok)
                e80.ok('主题工坊：换一种设计语言' in html and '纸本档案 / 拂晓 / 液态玻璃 / 印刷粗野' in html, 'palette zh copy updated')
                e80.ok('Theme studio: switch the design language' in html and 'four independent design languages' in html, 'palette en copy updated')
                e80.ok('theme-binding 主题工坊' in html and 'fluent glass brutal' in html, 'palette keywords include skins')
                e80.eq(html.count('id="thNoteDesc"'), 0, 'old E144 note template removed')
            check('静态契约：E145 样式/脚本各一、59 段脚本、四皮肤 + 8 纸色 token、无 E144 残留、调阅台中英文案', t_static)

            def t_default():
                s = st()
                e80.eq(s['theme'], 'light', 'default resolved light'); e80.eq(s['skin'], 'paper', 'default skin paper')
                e80.eq(s['pref'], 'system', 'default pref system'); e80.eq(s['meta'], METAS['light'], 'default meta')
                e80.eq(s['title'], '主题工坊 · 当前：跟随系统 · 纸本', 'picker title'); e80.eq(s['aria'], '主题工坊', 'picker aria')
                e80.eq(page.evaluate("() => window.__E145.version"), 'E145', '__E145.version')
                e80.eq(page.evaluate("() => window.__E145.skins"), SKINS, '__E145.skins 4')
                e80.eq(page.evaluate("() => window.__E145.skinIds"), SKINS, '__E145.skinIds')
                e80.eq(page.evaluate("() => window.__E145.tones"), TONES, '__E145.tones 8')
                e80.eq(page.evaluate("() => window.__E145.meta().skins.map(s => s.id)"), SKINS, '__E145.meta skins')
                e80.eq(page.evaluate("() => window.__E145.meta().tones.map(t => t.id)"), TONES, '__E145.meta tones')
                e80.ok(page.evaluate("() => !!(window.__E139 && window.__E139.open)"), '__E139 state machine kept')
                e80.ok(page.locator('#list .row').count() >= 6, 'seeded files rendered')
                e80.eq(s['themeBtnDisplay'] != 'none', True, 'paper shows quick theme toggle')
            check('默认态：system→纸本/纸本档案、标题/aria、__E145 四皮肤 8 纸色 API、E139 状态机保留、文件行已渲染', t_default)

            def t_contrast():
                nonlocal contrast
                contrast = page.evaluate(CONTRAST_JS); page.wait_for_timeout(260)
                for tid in ALL:
                    r = contrast[tid]
                    e80.eq(r['theme'], tid, f'{tid} dataset.theme'); e80.eq(r['skin'], 'paper' if tid in TONES else tid, f'{tid} skin')
                    e80.eq(r['scheme'], SCHEMES[tid], f'{tid} scheme'); e80.eq(r['meta'], METAS[tid], f'{tid} meta')
                    if SCHEMES[tid] == 'dark': e80.eq(r['colorScheme'], 'dark', f'{tid} computed color-scheme')
                    else: e80.ok(r['colorScheme'] in ('light', 'normal', ''), f'{tid} computed color-scheme light: {r["colorScheme"]}')
                    e80.ok(r['ink_paper'] >= 10.0, f'{tid} ink/paper {r["ink_paper"]}')
                    for k in ['ink2_paper', 'ink3_paper', 'sealtext_paper', 'btnfg_seal', 'toast', 'toastlink', 'ink_paper2', 'ink2_paper2', 'ink3_paper2']:
                        e80.ok(r[k] >= 4.5, f'{tid} contrast {k}={r[k]} < 4.5')
                for tid, expect in PAPER_TONES.items():
                    if expect: e80.eq(contrast[tid]['paper'], expect, f'{tid} paper token restored')
                e80.ok(contrast['moonwhite']['paper'] != contrast['light']['paper'], 'moonwhite differs from light paper token')
                e80.ok(contrast['pinecoal']['paper'] != contrast['dark']['paper'], 'pinecoal differs from dark paper token')
                s = st(); e80.eq(s['pref'], 'system', 'contrast loop resets system'); e80.eq(s['theme'], 'light', 'contrast loop resolves light')
            check('11 套主题对比度与元数据：月白/松烟 token 已补回且与纸本/夜读不同，正文 ≥10、其余 ≥4.5，meta/明暗正确', t_contrast)

            def t_open_desktop():
                open_picker()
                g = page.evaluate(OPEN_JS)
                e80.ok(st()['open'], 'picker open'); e80.ok('e145-studio' in g['cls'] and 'e145-sheet' not in g['cls'], 'desktop studio class: ' + g['cls'])
                e80.ok(abs(g['cx'] - 720) <= 2, f'desktop studio centered cx={g["cx"]}')
                e80.ok(g['w'] >= 960 and g['w'] <= 984, f'studio width {g["w"]}')
                e80.ok(g['inside'], f'studio inside viewport {g}')
                e80.ok(g['scrimDisplay'] != 'none' and g['scrimOp'] >= 0.9, f'scrim visible on desktop {g["scrimDisplay"]}/{g["scrimOp"]}')
                e80.ok(g['radius'] >= 24, f'studio radius {g["radius"]}')
                e80.eq(g['skins'], 4, '4 layout-preview skin cards'); e80.eq(g['tones'], 8, '8 tone buttons'); e80.eq(g['sys'], 1, '1 system row')
                e80.eq(g['thumbs'], SKINS, 'four thumbnail structures in skin order')
                e80.eq(g['pvRows'], 4, 'preview has 4 file rows'); e80.eq(g['traits'], 4, '4 trait pills for active paper')
                e80.ok(g['kicker'] == 'E145 · THEME STUDIO', 'kicker: ' + g['kicker'])
                e80.eq(g['title'], '换一种设计语言', 'zh title'); e80.ok('不是换色' in g['lead'], 'lead says not a recolour')
                e80.eq(g['skinNames'], ['纸本档案', '拂晓', '液态玻璃', '印刷粗野'], 'zh skin card names')
                e80.eq(g['toneLabels'], ['纸本', '夜读', '青瓷', '蓝晒', '秋藏', '紫檀', '月白', '松烟'], '8 zh tone labels')
                e80.ok('设计手记' in g['noteTitle'] or '纸本色手记' in g['noteTitle'], 'note title: ' + g['noteTitle'])
                e80.ok(g['focusVal'] in ('paper', 'light', 'system') and g['focusKind'] in ('skin', 'tone', 'system'), 'initial focus on checked option: ' + g['focusKind'] + ':' + g['focusVal'])
                e80.ok(g['rightSH'] <= g['rightCH'] + 1, f'right column fits at 1440 without scroll: {g["rightSH"]}/{g["rightCH"]}')
                e80.ok(g['footCur'] and '纸本' in g['footCur'], 'footer current label: ' + g['footCur'])
                page.screenshot(path=str(SHOT_DIR / 'final-desktop-picker-paper.png'))
            check('桌面主题工坊：980 居中模态 + 遮罩、左实时预览/右 4 张布局缩略图皮肤卡 + 8 纸色 + 跟随系统、初始焦点与页脚', t_open_desktop)

            def t_hover_preview():
                base = st(); e80.eq(base['theme'], 'light', 'base light before hover')
                pv0 = page.evaluate("() => ({ bg: getComputedStyle(document.getElementById('esPv')).backgroundColor, skin: document.getElementById('esPv').dataset.pvSkin })")
                page.hover('#thBody .es-skin[data-es-value="fluent"]'); page.wait_for_timeout(360)
                h1 = page.evaluate(OPEN_JS)
                e80.eq(h1['pvSkin'], 'fluent', 'hover fluent changes preview skin'); e80.eq(h1['pvName'], '拂晓', 'preview name 拂晓')
                e80.eq(h1['pvEn'], 'FLUENT', 'preview en FLUENT'); e80.ok('Segoe' in h1['noteDesc'] and 'Fluent 2' in h1['noteDesc'], 'fluent note desc: ' + h1['noteDesc'][:60])
                e80.ok('46px' in ' '.join(page.locator('#esPvTraits .es-trait').all_inner_texts()), 'fluent trait pills mention 46px')
                e80.eq(page.evaluate("() => window.__E145.currentPreview()"), {'theme': 'fluent', 'skin': 'fluent', 'system': False}, 'currentPreview fluent')
                s = st(); e80.eq(s['theme'], 'light', 'hover does not apply theme'); e80.eq(s['pref'], 'system', 'hover does not change pref')
                e80.eq(s['skin'], 'paper', 'hover does not change root skin')
                page.hover('#thBody .es-skin[data-es-value="glass"]'); page.wait_for_timeout(360)
                h2 = page.evaluate(OPEN_JS); pv1 = page.evaluate("() => ({ bg: getComputedStyle(document.getElementById('esPv')).backgroundColor, skin: document.getElementById('esPv').dataset.pvSkin })")
                e80.eq(h2['pvSkin'], 'glass', 'hover glass previews glass'); e80.ok('af' in h2['pvName'] or h2['pvName'] == '液态玻璃', 'glass preview name')
                e80.ok(pv1['bg'] != pv0['bg'] or pv1['skin'] != pv0['skin'], 'preview appearance differs from paper')
                e80.eq(st()['theme'], 'light', 'glass hover does not apply')
                page.mouse.move(20, 20); page.wait_for_timeout(380)
                b = page.evaluate(OPEN_JS); e80.eq(b['pvSkin'], 'paper', 'pointer leave reverts preview to current paper')
                page.focus('#thBody .es-skin[data-es-value="brutal"]'); page.wait_for_timeout(360)
                h3 = page.evaluate(OPEN_JS); e80.eq(h3['pvSkin'], 'brutal', 'focus brutal previews brutal'); e80.eq(st()['theme'], 'light', 'focus does not apply')
                e80.ok('2px' in ' '.join(page.locator('#esPvTraits .es-trait').all_inner_texts()), 'brutal trait pills mention 2px')
                page.evaluate("() => document.activeElement && document.activeElement.blur()"); page.wait_for_timeout(260)
                page.evaluate("() => window.__E145.previewActive()"); page.wait_for_timeout(200)
            check('悬停/聚焦只预览：预览皮肤、名称、特征胶囊、设计手记即时跟随，移出回到当前主题，不应用不改偏好', t_hover_preview)

            def t_fluent():
                page.click('#thBody .es-skin[data-es-value="fluent"]'); page.wait_for_timeout(480)
                s = st(); e80.eq(s['theme'], 'fluent', 'fluent applied'); e80.eq(s['skin'], 'fluent', 'root skin fluent'); e80.eq(s['pref'], 'fluent', 'pref fluent')
                e80.eq(s['scheme'], 'light', 'fluent light'); e80.eq(s['meta'], METAS['fluent'], 'fluent meta')
                e80.ok(s['open'], 'picker stays open after apply'); e80.eq(s['checked'], ['skin:fluent'], 'checked fluent card only')
                e80.ok('拂晓' in s['title'], 'title updates fluent: ' + s['title'])
                m = metrics(); metrics_log['fluent'] = m
                e80.ok('Segoe' in m['bodyFont'], 'fluent body font Segoe: ' + m['bodyFont'][:60])
                e80.eq(m['sidebar']['w'], '252px', 'fluent sidebar 252'); e80.eq(m['sidebar']['brw'], '1px', 'fluent sidebar right hairline')
                e80.eq(m['topbar']['bw'], '1px', 'fluent topbar bottom hairline')
                e80.eq(m['navActive']['r'], '4px', 'fluent nav radius 4px'); e80.ok('inset' in m['navActive']['sh'], 'fluent nav inset blue bar: ' + m['navActive']['sh'][:80])
                e80.eq(m['upload']['r'], '4px', 'fluent upload radius 4'); e80.eq(m['upload']['h'], '32px', 'fluent upload 32px')
                e80.eq(m['search']['r'], '4px', 'fluent search radius 4'); e80.ok('inset' in m['search']['sh'], 'fluent search inner bottom line')
                e80.eq(m['chipOn']['r'], '4px', 'fluent chip top radius 4px: ' + m['chipOn']['r']); e80.eq(m['chipOn']['bl'], '0px', 'fluent chip square bottom (underline tab): ' + m['chipOn']['bl'])
                e80.eq(m['row']['h'], '46px', 'fluent row 46px'); e80.eq(m['pickerBtn']['r'], '4px', 'fluent picker btn 4px')
                e80.eq(m['pickerBtn']['w'], '32px', 'fluent picker btn 32px'); e80.eq(m['notif']['r'], '4px', 'fluent notif id btn 4px')
                e80.eq(m['langBtn']['r'], '4px', 'fluent lang btn 4px')
                e80.eq(m['pop']['r'], '8px', 'fluent studio radius 8px in fluent')
                e80.eq(s['themeBtnDisplay'], 'none', 'fluent hides quick light/dark toggle')
                page.screenshot(path=str(SHOT_DIR / 'final-desktop-picker-fluent.png'))
                close_picker(); page.screenshot(path=str(SHOT_DIR / 'final-main-fluent.png'))
            check('拂晓 Fluent：Segoe 字栈、白/灰层次、4px 小圆角、1px 细线、下划线页签、46px 紧凑行、32px 方角按钮、隐藏明暗切换', t_fluent)

            def t_glass():
                open_picker(); page.click('#thBody .es-skin[data-es-value="glass"]'); page.wait_for_timeout(500)
                s = st(); e80.eq(s['theme'], 'glass', 'glass applied'); e80.eq(s['skin'], 'glass', 'root skin glass'); e80.eq(s['scheme'], 'dark', 'glass dark')
                e80.eq(s['meta'], METAS['glass'], 'glass meta'); e80.eq(s['checked'], ['skin:glass'], 'checked glass only')
                m = metrics(); metrics_log['glass'] = m
                e80.ok(('SF Pro' in m['bodyFont']) or ('Avenir' in m['bodyFont']) or ('-apple-system' in m['bodyFont']), 'glass body font stack: ' + m['bodyFont'][:70])
                e80.eq(m['sidebar']['w'], '236px', 'glass sidebar 236'); e80.eq(m['sidebar']['r'], '28px', 'glass sidebar 28px radius')
                e80.eq(m['sidebar']['ml'], '12px', 'glass sidebar floating margin'); e80.ok('blur' in m['sidebar']['bf'], 'glass sidebar backdrop blur: ' + m['sidebar']['bf'])
                e80.eq(m['topbar']['h'], '58px', 'glass topbar 58px'); e80.eq(m['topbar']['r'], '24px', 'glass topbar 24px'); e80.ok('blur' in m['topbar']['bf'], 'glass topbar blur')
                e80.eq(m['navActive']['r'], '999px', 'glass nav capsule'); e80.eq(m['upload']['r'], '999px', 'glass upload capsule')
                e80.ok('gradient' in m['upload']['bgi'], 'glass upload gradient bg: ' + m['upload']['bgi'][:60])
                e80.eq(m['search']['r'], '999px', 'glass search pill'); e80.eq(m['row']['h'], '54px', 'glass row 54px')
                e80.eq(m['row']['r'], '18px', 'glass row 18px glass card'); e80.ok((' / ' in m['row']['bg']) or ('rgba' in m['row']['bg']), 'glass row translucent bg: ' + m['row']['bg']); e80.ok('inset' in m['row']['sh'], 'glass row inset highlight: ' + m['row']['sh'][:70])
                e80.eq(m['pop']['r'], '30px', 'glass studio 30px glass'); e80.ok('blur' in m['pop']['bf'], 'glass studio blur')
                e80.eq(m['pickerBtn']['r'], '999px', 'glass picker btn pill'); e80.eq(m['pickerBtn']['w'], '36px', 'glass picker btn 36px')
                e80.eq(m['storage']['bg'] != 'rgba(0, 0, 0, 0)', True, 'glass storage has opaque-ish bg')
                e80.ok(m['storage']['bg'].startswith('oklch') or 'rgba' in m['storage']['bg'], 'glass storage bg readable: ' + m['storage']['bg'])
                e80.eq(s['themeBtnDisplay'], 'none', 'glass hides quick toggle')
                page.screenshot(path=str(SHOT_DIR / 'final-desktop-picker-glass.png'))
                close_picker(); page.screenshot(path=str(SHOT_DIR / 'final-main-glass.png'))
            check('液态玻璃 Liquid Glass：深空极光、浮动胶囊侧栏/顶栏、backdrop blur、18–30px 大圆角、54px 玻璃卡行、渐变胶囊按钮', t_glass)

            def t_brutal():
                open_picker(); page.click('#thBody .es-skin[data-es-value="brutal"]'); page.wait_for_timeout(500)
                s = st(); e80.eq(s['theme'], 'brutal', 'brutal applied'); e80.eq(s['skin'], 'brutal', 'root skin brutal'); e80.eq(s['checked'], ['skin:brutal'], 'checked brutal only')
                m = metrics(); metrics_log['brutal'] = m
                e80.ok('Archivo' in m['bodyFont'], 'brutal body font Archivo: ' + m['bodyFont'][:70])
                e80.eq(m['sidebar']['brw'], '2px', 'brutal sidebar 2px border'); e80.eq(m['sidebar']['r'], '0px', 'brutal sidebar square')
                e80.eq(m['topbar']['h'], '64px', 'brutal topbar 64px'); e80.eq(m['topbar']['bw'], '2px', 'brutal topbar 2px rule')
                e80.eq(m['navActive']['r'], '0px', 'brutal nav square'); e80.ok('3px 3px 0px 0px' in m['navActive']['sh'], 'brutal nav hard shadow: ' + m['navActive']['sh'])
                e80.ok(m['navActive']['bg'].startswith('oklch') and '0.87' in m['navActive']['bg'], 'brutal nav acid yellow bg: ' + m['navActive']['bg'])
                e80.eq(m['upload']['r'], '0px', 'brutal upload square'); e80.eq(m['upload']['bt'], '2px', 'brutal upload 2px border')
                e80.ok('2px 2px 0px 0px' in m['upload']['sh'], 'brutal upload hard shadow: ' + m['upload']['sh'])
                e80.eq(m['search']['r'], '0px', 'brutal search square'); e80.eq(m['search']['r'], '0px', 'brutal search square'); e80.eq(m['upload']['h'], '34px', 'brutal top buttons 34px')
                e80.eq(m['chipOn']['r'], '0px', 'brutal chips square'); e80.ok('IBM Plex Mono' in m['chipOn']['ff'] or 'monospace' in m['chipOn']['ff'], 'brutal mono chip font: ' + m['chipOn']['ff'][:60])
                e80.eq(m['row']['h'], '56px', 'brutal row 56px'); e80.eq(m['thead']['bw'], '2px', 'brutal thead 2px rule')
                e80.eq(m['pop']['r'], '0px', 'brutal studio square'); e80.ok(m['pop']['bt'] in ('2px', '2.5px'), 'brutal studio thick border: ' + m['pop']['bt'])
                e80.ok('8px 8px 0px 0px' in m['pop']['sh'], 'brutal studio hard shadow: ' + m['pop']['sh'])
                e80.eq(m['pickerBtn']['r'], '0px', 'brutal picker btn square'); e80.eq(m['pickerBtn']['w'], '34px', 'brutal picker btn 34px')
                e80.eq(m['notif']['r'], '0px', 'brutal notif btn square'); e80.eq(m['langBtn']['r'], '0px', 'brutal lang btn square')
                e80.eq(s['themeBtnDisplay'], 'none', 'brutal hides quick toggle')
                page.screenshot(path=str(SHOT_DIR / 'final-desktop-picker-brutal.png'))
                # 纸本 8 色记忆：从粗野点纸本卡回到上次纸本色
                page.click('#thBody .es-skin[data-es-value="paper"]'); page.wait_for_timeout(460)
                s = st(); e80.eq(s['skin'], 'paper', 'paper card returns to paper skin')
                e80.eq(s['theme'], s['paperTone'], 'paper card returns remembered paperTone: ' + str(s['paperTone']))
                e80.ok(s['theme'] in TONES, 'remembered paperTone is a paper tone: ' + s['theme'])
                # 逐一切 8 纸色，验证 token 生效
                for tid in ['dark', 'celadon', 'cyanotype', 'autumn', 'rosewood', 'moonwhite', 'pinecoal']:
                    page.click(f'#thBody .es-tone[data-es-value="{tid}"]'); page.wait_for_timeout(300)
                    s = st(); e80.eq(s['theme'], tid, f'tone {tid} applied'); e80.eq(s['skin'], 'paper', f'tone {tid} keeps paper skin')
                    if PAPER_TONES[tid]:
                        pv = page.evaluate("() => getComputedStyle(document.documentElement).getPropertyValue('--paper').trim()")
                        e80.eq(pv, PAPER_TONES[tid], f'tone {tid} --paper token')
                s = st(); e80.eq(s['checked'], ['skin:paper', 'tone:pinecoal'], 'checked paper skin + pinecoal tone'); e80.ok('松烟' in s['title'], 'title pinecoal')
                page.screenshot(path=str(SHOT_DIR / 'final-desktop-picker-paper-pinecoal.png'))
                close_picker(); page.screenshot(path=str(SHOT_DIR / 'final-main-paper-pinecoal.png'))
            check('印刷粗野 Print Brutal：Archivo 字体、2px 硬框、3px/2px 硬偏移阴影、直角、酸黄/橙、等宽标签、56px 行；纸本卡回上次纸色并验证 8 色 token', t_brutal)

            def t_paper_memory():
                # 当前 paper/pinecoal。切玻璃后点纸本卡应回到 pinecoal
                open_picker(); page.click('#thBody .es-skin[data-es-value="glass"]'); page.wait_for_timeout(420)
                e80.eq(st()['theme'], 'glass', 'glass via picker')
                page.click('#thBody .es-skin[data-es-value="paper"]'); page.wait_for_timeout(420)
                s = st(); e80.eq(s['theme'], 'pinecoal', 'paper card remembers pinecoal'); e80.eq(s['skin'], 'paper', 'paper skin restored')
                e80.eq(s['paperTone'], 'pinecoal', 'localStorage prefs.paperTone pinecoal')
                # 点月白 → 纸本色区为选中态，再从 fluent 回来记忆月白
                page.click('#thBody .es-tone[data-es-value="moonwhite"]'); page.wait_for_timeout(360)
                e80.eq(st()['theme'], 'moonwhite', 'moonwhite applied')
                p = page.evaluate("() => ({ a: getComputedStyle(document.documentElement).getPropertyValue('--paper').trim(), ph: document.getElementById('esPaperHint').textContent, block: document.getElementById('esPaperBlock').classList.contains('is-paper-active') })")
                e80.eq(p['a'], PAPER_TONES['moonwhite'], 'moonwhite token distinct'); e80.ok(p['block'], 'paper block active in paper skin'); e80.ok('纸本专属' in p['ph'] or '8 色' in p['ph'], 'paper hint active: ' + p['ph'])
                page.click('#thBody .es-skin[data-es-value="fluent"]'); page.wait_for_timeout(380)
                e80.eq(page.evaluate("() => document.getElementById('esPaperHint').textContent").strip() != '', True, 'hint visible in fluent')
                close_picker(); set_theme('light'); clear_toasts()
            check('纸本色变体与记忆：8 纸色 token 实际生效、纸本卡回上次纸色、prefs.paperTone 持久、纸本色块在纸本态高亮', t_paper_memory)

            def t_system_follow():
                set_theme('system'); open_picker()
                page.click('#thBody .es-system'); page.wait_for_timeout(420)
                s = st(); e80.eq(s['pref'], 'system', 'system applied'); e80.eq(s['checked'], ['system:system'], 'system row checked')
                e80.eq(page.evaluate("() => document.querySelector('#thBody .es-tone[data-es-value=\"light\"]').classList.contains('is-resolved')"), True, 'light tone marked resolved for system')
                e80.ok('跟随系统' in s['title'], 'title follow system: ' + s['title'])
                e80.eq(page.evaluate("() => window.__E145.currentPreview().system"), True, 'preview marked system')
                page.emulate_media(color_scheme='dark'); page.wait_for_timeout(480)
                sd = st(); e80.eq(sd['theme'], 'dark', 'system + OS dark resolves dark'); e80.eq(sd['scheme'], 'dark', 'system OS dark scheme'); e80.eq(sd['pref'], 'system', 'pref still system')
                page.emulate_media(color_scheme='light'); page.wait_for_timeout(480)
                e80.eq(st()['theme'], 'light', 'system + OS light resolves light')
                close_picker(); set_theme('light')
            check('跟随系统：选 system 后随 OS 明暗在纸本/夜读间实时解析，system 行与 light 纸色 is-resolved 同步', t_system_follow)

            def t_settings():
                set_theme('moonwhite')
                page.click('#pfCard'); page.wait_for_timeout(340)
                page.click('[data-pf-act="settings"]'); page.wait_for_timeout(560)
                info = page.evaluate("""() => { const d = document.getElementById('drawer');
                  return { has: !!d.querySelector('.es-settings'), skins: d.querySelectorAll('.es-set-skin').length,
                    tones: d.querySelectorAll('.es-set-tone').length, sys: d.querySelectorAll('.es-set-system').length,
                    icos: [...d.querySelectorAll('.es-set-ico')].map(x => x.textContent.trim()),
                    label: (d.querySelector('.th-field .field-label') || {}).textContent || '',
                    checked: [...d.querySelectorAll('.es-settings [aria-checked="true"]')].map(x => x.dataset.esKind + ':' + x.dataset.esValue) }; }""")
                e80.ok(info['has'], 'settings has .es-settings'); e80.eq(info['skins'], 4, 'settings 4 skin cards'); e80.eq(info['tones'], 8, 'settings 8 tones'); e80.eq(info['sys'], 1, 'settings 1 system row')
                e80.eq(info['icos'], ['P', 'F', 'G', 'B'], 'settings skin glyphs P/F/G/B')
                e80.eq(info['label'], '外观主题', 'settings field label'); e80.eq(info['checked'], ['skin:paper', 'tone:moonwhite'], 'settings active paper + moonwhite')
                page.screenshot(path=str(SHOT_DIR / 'final-settings-paper.png'))
                page.click('#drawer .es-set-skin[data-es-value="fluent"]'); page.wait_for_timeout(460)
                s = st(); e80.eq(s['theme'], 'fluent', 'settings fluent applied'); e80.eq(s['skin'], 'fluent', 'settings skin fluent')
                chk = page.evaluate("() => [...document.querySelectorAll('#drawer .es-settings [aria-checked=\"true\"]')].map(x => x.dataset.esKind + ':' + x.dataset.esValue)")
                e80.eq(chk, ['skin:fluent'], 'settings checked fluent'); e80.ok('已切换到「拂晓」主题' in page.locator('#toasts').inner_text(), 'settings fluent toast')
                page.screenshot(path=str(SHOT_DIR / 'final-settings-fluent.png'))
                page.click('#drawer .es-set-tone[data-es-value="pinecoal"]'); page.wait_for_timeout(460)
                s = st(); e80.eq(s['theme'], 'pinecoal', 'settings tone pinecoal applied'); e80.eq(s['skin'], 'paper', 'settings tone returns paper')
                e80.ok('松烟' in page.locator('#toasts').inner_text(), 'settings pinecoal toast')
                page.click('#drawer .es-set-system'); page.wait_for_timeout(420)
                e80.eq(st()['pref'], 'system', 'settings system applied')
                page.click('#drawerClose'); page.wait_for_timeout(400); set_theme('light'); clear_toasts()
            check('设置抽屉「外观主题」：4 张皮肤卡(P/F/G/B) + 8 纸色 + 跟随系统，同步选中、点击即换肤并 toast、抽屉保持', t_settings)

            def t_keyboard():
                open_picker(); page.focus('#thBody .es-skin[data-es-value="fluent"]'); page.wait_for_timeout(180)
                page.keyboard.press('ArrowDown'); page.wait_for_timeout(200)
                f = page.evaluate("() => ({ kind: document.activeElement.dataset.esKind, val: document.activeElement.dataset.esValue, pv: document.getElementById('esPv').dataset.pvSkin })")
                e80.eq(f['val'], 'glass', 'ArrowDown focus fluent→glass'); e80.eq(f['pv'], 'glass', 'ArrowDown previews glass')
                page.keyboard.press('Enter'); page.wait_for_timeout(420)
                e80.eq(st()['theme'], 'glass', 'Enter applies focused glass')
                page.keyboard.press('Home'); page.wait_for_timeout(220)
                h = page.evaluate("() => ({ val: document.activeElement.dataset.esValue, pv: document.getElementById('esPv').dataset.pvSkin })")
                e80.eq(h['val'], 'paper', 'Home jumps to first option (paper card)'); e80.eq(h['pv'], 'paper', 'Home previews paper')
                page.keyboard.press('End'); page.wait_for_timeout(220)
                en = page.evaluate("() => ({ kind: document.activeElement.dataset.esKind, val: document.activeElement.dataset.esValue, pv: document.getElementById('esPv').dataset.pvSkin })")
                e80.eq(en['val'], 'system', 'End jumps to system row'); e80.eq(en['pv'], 'paper', 'system preview resolves paper at light OS')
                page.keyboard.press('ArrowDown'); page.wait_for_timeout(180)
                e80.eq(page.evaluate("() => document.activeElement.dataset.esKind + ':' + document.activeElement.dataset.esValue"), 'skin:paper', 'ArrowDown wraps system→first skin card')
                for _ in range(8):
                    page.keyboard.press('Tab'); page.wait_for_timeout(35)
                    e80.ok(page.evaluate("() => document.getElementById('themePop').contains(document.activeElement)"), 'Tab stays inside picker')
                page.keyboard.press('Escape'); page.wait_for_timeout(380)
                s = st(); e80.ok(not s['open'] and not s['e139Open'], 'Esc closes picker'); e80.eq(page.evaluate("() => document.activeElement.id"), 'themePickerBtn', 'Esc restores focus to trigger')
                # 悬停预览只限 picker；点击遮罩关闭并拦截穿透
                open_picker()
                page.evaluate("() => { window.__e145Outside = 0; const el = document.querySelector('.brand') || document.querySelector('#sidebar'); el.addEventListener('click', () => window.__e145Outside++, { once: true }); }")
                page.mouse.click(20, round(page.evaluate("() => innerHeight / 2"))); page.wait_for_timeout(420)
                e80.ok(not st()['open'], 'scrim click closes picker'); e80.eq(page.evaluate("() => window.__e145Outside"), 0, 'scrim blocks click-through')
                e80.eq(page.evaluate("() => document.activeElement.id"), 'themePickerBtn', 'focus restored after scrim close')
                open_picker(); page.click('#thClose'); page.wait_for_timeout(380); e80.ok(not st()['open'], '#thClose closes picker')
                # 可打断：开合中途快速 Esc / 连点
                page.click('#themePickerBtn'); page.wait_for_timeout(35); page.keyboard.press('Escape'); page.wait_for_timeout(35)
                page.click('#themePickerBtn'); page.wait_for_timeout(70); e80.ok(st()['open'], 'reopen immediately after Esc works')
                page.keyboard.press('Escape'); page.wait_for_timeout(320); clear_toasts()
            check('键盘与关闭：方向键/Home/End 循环并同步预览、Enter 应用、Tab 圈内、Esc/遮罩/× 关闭并归还焦点、遮罩拦截穿透、可打断', t_keyboard)

            def t_persist():
                set_theme('glass'); page.reload(wait_until='domcontentloaded'); wait_ready()
                s = st(); e80.eq(s['theme'], 'glass', 'glass persisted'); e80.eq(s['skin'], 'glass', 'glass skin persisted'); e80.eq(s['pref'], 'glass', 'pref glass persisted')
                e80.ok('液态玻璃' in s['title'], 'title glass after reload: ' + s['title'])
                open_picker(); e80.eq(page.evaluate("() => [...document.querySelectorAll('#themePop [aria-checked=\"true\"]')].map(x => x.dataset.esKind + ':' + x.dataset.esValue)"), ['skin:glass'], 'picker checked glass after reload')
                close_picker()
                set_theme('moonwhite'); page.reload(wait_until='domcontentloaded'); wait_ready()
                s = st(); e80.eq(s['theme'], 'moonwhite', 'moonwhite persisted'); e80.eq(s['skin'], 'paper', 'moonwhite skin paper'); e80.eq(s['pref'], 'moonwhite', 'pref moonwhite')
                e80.ok('月白' in s['title'], 'title moonwhite after reload: ' + s['title'])
                set_theme('fluent'); set_theme('moonwhite'); set_theme('glass'); page.reload(wait_until='domcontentloaded'); wait_ready()
                e80.eq(st()['paperTone'], 'moonwhite', 'paperTone moonwhite persisted across glass reload')
                open_picker(); page.click('#thBody .es-skin[data-es-value="paper"]'); page.wait_for_timeout(420)
                e80.eq(st()['theme'], 'moonwhite', 'clicking paper card after reload returns to moonwhite')
                close_picker(); set_theme('light')
            check('持久化：玻璃、月白刷新后恢复；切到玻璃再刷新仍记住 paperTone=月白，点纸本卡回月白', t_persist)

            def t_topbar_copy():
                set_theme('moonwhite'); s = st()
                e80.eq(s['title'], '主题工坊 · 当前：月白', 'paper title'); e80.eq(s['aria'], '主题工坊', 'aria 主题工坊'); e80.ok(s['themeBtnDisplay'] != 'none', 'paper quick toggle visible')
                set_theme('brutal'); s = st()
                e80.eq(s['title'], '主题工坊 · 当前：印刷粗野', 'brutal title'); e80.eq(s['themeBtnDisplay'], 'none', 'brutal quick toggle hidden')
                set_theme('glass'); s = st(); e80.eq(s['title'], '主题工坊 · 当前：液态玻璃', 'glass title')
                set_theme('light')
            check('顶栏文案：纸本/三维皮肤下 title 显示「主题工坊 · 当前：…」，非纸本隐藏明暗快捷按钮', t_topbar_copy)

            def t_palette():
                set_theme('light'); page.click('#cmdBtn'); page.wait_for_timeout(480)
                page.locator('#e55CmdInput').fill('拂晓'); page.wait_for_timeout(440)
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                e80.ok(labels and labels[0] == '主题工坊：换一种设计语言', 'palette 拂晓 ranks theme studio first: ' + str(labels[:3]))
                page.keyboard.press('Enter'); page.wait_for_timeout(560)
                s = st(); e80.eq(s['theme'], 'fluent', 'palette applies fluent'); e80.eq(s['pref'], 'fluent', 'palette pref fluent')
                e80.ok('已切换到「拂晓」主题' in page.locator('#toasts').inner_text(), 'palette fluent toast')
                page.click('#cmdBtn'); page.wait_for_timeout(480)
                page.locator('#e55CmdInput').fill('主题工坊'); page.wait_for_timeout(440)
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                e80.ok(labels and labels[0] == '主题工坊：换一种设计语言', 'palette 主题工坊 first: ' + str(labels[:3]))
                e80.ok('四套独立设计语言' in page.locator('.e55-cmd-row').first.inner_text(), 'palette desc four design languages')
                page.keyboard.press('Enter'); page.wait_for_timeout(560)
                e80.ok(st()['open'], 'palette command opens theme studio')
                close_picker(); set_theme('light'); clear_toasts()
            check('调阅台指令：输入「拂晓」直接应用并 toast，「主题工坊」打开 E145 工坊，描述为四套独立设计语言', t_palette)

            def t_lang():
                page.click('#langBtn'); page.wait_for_timeout(620)
                e80.eq(page.evaluate("() => document.documentElement.dataset.ysLang || ''"), 'en', 'language en')
                set_theme('moonwhite'); open_picker()
                d = page.evaluate(OPEN_JS)
                e80.eq(d['kicker'], 'E145 · THEME STUDIO', 'EN kicker'); e80.eq(d['title'], 'Switch the design language', 'EN title')
                e80.ok('not a recolour' in d['lead'], 'EN lead: ' + d['lead'][:80])
                e80.eq(d['skinNames'], ['Paper Ledger', 'Fluent', 'Liquid Glass', 'Print Brutal'], 'EN skin names')
                e80.eq(d['skinEns'], ['PAPER LEDGER', 'FLUENT', 'LIQUID GLASS', 'PRINT BRUTAL'], 'EN skin labels')
                e80.eq(d['toneLabels'], ['PAPER', 'NIGHT', 'CELADON', 'CYANOTYPE', 'AUTUMN', 'ROSEWOOD', 'MOON WHITE', 'PINE SOOT'], 'EN tone labels')
                e80.ok(any(x.startswith('Follow system') for x in page.locator('#thBody .es-sys-copy b').all_inner_texts()), 'EN system label')
                e80.eq(d['pvName'], 'MOON WHITE', 'EN preview shows theme EN name')
                clipped = [k['t'] for k in d['kws'] if k['clipped']]
                e80.eq(clipped, [], 'EN skin keywords not clipped: ' + str(clipped))
                page.hover('#thBody .es-skin[data-es-value="fluent"]'); page.wait_for_timeout(380)
                nd = page.evaluate("() => ({ name: document.getElementById('esPvName').textContent, desc: document.getElementById('esNoteDesc').textContent, note: document.getElementById('esNoteTitle').textContent })")
                e80.eq(nd['name'], 'Fluent', 'EN hover fluent name'); e80.ok('Fluent 2 in daylight' in nd['desc'], 'EN fluent desc: ' + nd['desc'][:80]); e80.eq(nd['note'], 'DESIGN NOTE', 'EN note title')
                e80.ok('Theme studio' in page.evaluate("() => document.getElementById('themePickerBtn').title"), 'EN picker title: ' + page.evaluate("() => document.getElementById('themePickerBtn').title"))
                page.mouse.move(20, 20); page.wait_for_timeout(300)
                page.wait_for_timeout(160); page.screenshot(path=str(SHOT_DIR / 'final-desktop-picker-en.png'))
                close_picker(); page.click('#langBtn'); page.wait_for_timeout(620)
                e80.ok(page.evaluate("() => document.documentElement.dataset.ysLang || ''") != 'en', 'back to zh')
                open_picker(); zh = page.evaluate(OPEN_JS)
                e80.eq(zh['title'], '换一种设计语言', 'zh title restored'); e80.eq(zh['skinNames'][0], '纸本档案', 'zh skin names restored')
                close_picker(); clear_toasts()
            check('英文模式：标题/引导/4 张皮肤卡/8 纸色标签/系统行/设计手记/关键词不截断，切回中文恢复', t_lang)

            def t_1024():
                page.set_viewport_size({'width': 1024, 'height': 768}); page.wait_for_timeout(460)
                set_theme('light')
                m = page.evaluate("""() => { const tb = document.querySelector('.topbar');
                  return { doc: document.documentElement.scrollWidth - document.documentElement.clientWidth, tb: tb.scrollWidth - tb.clientWidth }; }""")
                e80.ok(m['doc'] <= 1, '1024 no horizontal overflow: ' + str(m))
                open_picker(); g = page.evaluate(OPEN_JS)
                e80.ok(g['inside'], '1024 studio inside viewport: ' + str(g))
                e80.ok(not ('e145-sheet' in g['cls']), '1024 keeps desktop studio (not sheet)')
                e80.ok(g['w'] >= 960, '1024 studio keeps width: ' + str(g['w']))
                e80.ok(g['rightSH'] <= g['rightCH'] + 2, f'1024 right column fits without scroll: {g["rightSH"]}/{g["rightCH"]}')
                e80.ok(g['skinsCols'] == 2, '1024 skin cards 2 cols: ' + str(g['skinsCols']))
                page.screenshot(path=str(SHOT_DIR / 'final-desktop-1024.png'))
                close_picker(); page.set_viewport_size({'width': 1440, 'height': 900}); page.wait_for_timeout(420)
                e80.eq(page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0, 'back to 1440 no overflow')
            check('1024×768：主题工坊仍为居中双栏且完整入视口、右栏无需滚动、2 列皮肤卡、无横向溢出', t_1024)

            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
                e80.add_cookie(mctx, srv.base, admin)
                mp = mctx.new_page()
                mp.on('pageerror', lambda e: m_errors.append('mobile pageerror: ' + str(e)))
                mp.on('console', lambda m: m_errors.append('mobile console: ' + m.text) if m.type == 'error' else None)
                mp.goto(srv.base, wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E145 && window.__E145.version === 'E145' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                mp.wait_for_timeout(850)
                e80.ok(mp.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1, '390 no horizontal overflow')
                mp.tap('#themePickerBtn'); mp.wait_for_timeout(560)
                e80.ok(mp.evaluate("() => window.__E145.isOpen()"), 'mobile picker open')
                g = mp.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect();
                  const sk = document.querySelector('#thBody .es-skins');
                  return { l: r.left, rt: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height, iw: innerWidth, ih: innerHeight,
                    cls: p.className, radius: parseFloat(getComputedStyle(p).borderTopLeftRadius),
                    scrimDisplay: getComputedStyle(document.getElementById('thScrim')).display, scrimOp: parseFloat(getComputedStyle(document.getElementById('thScrim')).opacity),
                    skins: document.querySelectorAll('#thBody .es-skin').length, tones: document.querySelectorAll('#thBody .es-tone').length,
                    skinsCols: getComputedStyle(sk).gridTemplateColumns.split(' ').length,
                    rows: document.querySelectorAll('#esPv .es-pv-row').length, pvH: document.getElementById('esPv').getBoundingClientRect().height,
                    sh: p.scrollHeight, ch: p.clientHeight, oy: getComputedStyle(p).overflowY,
                    noteDisplay: getComputedStyle(document.querySelector('#themePop .es-note')).display }; }""")
                e80.ok('e145-sheet' in g['cls'], '390 mobile sheet class: ' + g['cls'])
                e80.ok(abs(g['b'] - (g['ih'] - 10)) <= 2, f'390 sheet bottom anchored 10px: {g}')
                e80.ok(g['l'] >= 9 and g['rt'] <= g['iw'] - 9, f'390 sheet side margins: {g}')
                e80.ok(g['radius'] >= 20, f'390 sheet radius {g["radius"]}')
                e80.ok(g['scrimDisplay'] != 'none' and g['scrimOp'] >= 0.9, '390 scrim visible')
                e80.eq(g['skins'], 4, '390 4 skin cards'); e80.eq(g['tones'], 8, '390 8 tones'); e80.eq(g['skinsCols'], 2, '390 skin cards 2 cols')
                e80.eq(g['rows'], 4, '390 preview 4 rows'); e80.ok(g['pvH'] >= 150, '390 preview height usable: ' + str(g['pvH']))
                e80.ok(g['sh'] >= g['ch'] and g['oy'] in ('auto', 'scroll'), f'390 sheet scrolls internally: {g["sh"]}/{g["ch"]}')
                e80.eq(g['noteDisplay'], 'none', '390 hides design note to stay compact')
                e80.ok(mp.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1, '390 picker no horizontal overflow')
                mp.wait_for_timeout(200); mp.screenshot(path=str(SHOT_DIR / 'final-mobile-390-top.png'))
                mp.evaluate("() => { const p = document.getElementById('themePop'); p.scrollTop = p.scrollHeight; }"); mp.wait_for_timeout(360)
                reach = mp.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect();
                  const sys = document.querySelector('#thBody .es-system').getBoundingClientRect(), foot = document.querySelector('#themePop .th-foot').getBoundingClientRect();
                  return { sysIn: sys.top >= r.top && sys.bottom <= r.bottom, footIn: foot.top >= r.top && foot.bottom <= r.bottom + 2,
                           cur: document.getElementById('thCurrent').textContent }; }""")
                e80.ok(reach['sysIn'] and reach['footIn'], '390 scroll reaches system row and footer: ' + str(reach))
                mp.wait_for_timeout(200); mp.screenshot(path=str(SHOT_DIR / 'final-mobile-390-bottom.png'))
                mp.evaluate("() => { document.getElementById('themePop').scrollTop = 0; }"); mp.wait_for_timeout(260)
                mp.tap('#thBody .es-skin[data-es-value="fluent"]'); mp.wait_for_timeout(520)
                ms = mp.evaluate(STATE_JS); e80.eq(ms['theme'], 'fluent', '390 tap fluent applies'); e80.eq(ms['skin'], 'fluent', '390 skin fluent'); e80.ok(ms['open'], '390 tap keeps sheet open')
                mp.wait_for_timeout(200); mp.screenshot(path=str(SHOT_DIR / 'final-mobile-390-fluent.png'))
                mp.touchscreen.tap(195, 30); mp.wait_for_timeout(420)
                e80.ok(not mp.evaluate("() => window.__E145.isOpen()"), '390 tap scrim above sheet closes')
                # 320×568 短视口
                mp.set_viewport_size({'width': 320, 'height': 568}); mp.wait_for_timeout(420)
                mp.tap('#themePickerBtn'); mp.wait_for_timeout(520)
                g3 = mp.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect();
                  const sk = document.querySelector('#thBody .es-skins');
                  return { inside: r.left >= 8 && r.right <= innerWidth - 7 && r.top >= 0 && r.bottom <= innerHeight - 8,
                    x: r.x, w: r.width, b: r.bottom, ih: innerHeight,
                    docOv: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                    skinsCols: getComputedStyle(sk).gridTemplateColumns.split(' ').length,
                    sh: p.scrollHeight, ch: p.clientHeight, oy: getComputedStyle(p).overflowY }; }""")
                e80.ok(g3['inside'], '320×568 sheet inside viewport: ' + str(g3))
                e80.ok(g3['docOv'] <= 1, '320×568 no horizontal overflow: ' + str(g3))
                e80.eq(g3['skinsCols'], 1, '320×568 skin cards single column')
                e80.ok(g3['sh'] >= g3['ch'] and g3['oy'] in ('auto', 'scroll'), '320×568 sheet scrollable')
                mp.evaluate("() => { const p = document.getElementById('themePop'); p.scrollTop = p.scrollHeight; }"); mp.wait_for_timeout(360)
                e80.ok(mp.evaluate("""() => { const p = document.getElementById('themePop'), r = p.getBoundingClientRect();
                    const sys = document.querySelector('#thBody .es-system').getBoundingClientRect(); return sys.top >= r.top && sys.bottom <= r.bottom; }"""), '320×568 scroll reaches system row')
                mp.wait_for_timeout(200); mp.screenshot(path=str(SHOT_DIR / 'final-mobile-320-bottom.png'))
                mp.tap('#thClose'); mp.wait_for_timeout(380)
                e80.ok(not mp.evaluate("() => window.__E145.isOpen()"), '320×568 close button closes')
                mctx.close()
            check('移动端 390×844 / 320×568：底部单栏弹层、2 列→1 列皮肤卡、预览 4 行、隐藏手记、内部滚动可达系统行与页脚、点卡不关闭、遮罩/× 关闭', t_mobile)

            def t_reduced():
                rctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                e80.add_cookie(rctx, srv.base, admin)
                rp = rctx.new_page()
                rp.goto(srv.base, wait_until='domcontentloaded')
                rp.wait_for_function("() => window.__E145 && window.__E145.version === 'E145' && (window.YUNSHU_ME || window.E10)", timeout=20000)
                rp.wait_for_timeout(720)
                rp.click('#themePickerBtn'); rp.wait_for_timeout(380)
                d = rp.evaluate("""() => { const dur = el => getComputedStyle(el).transitionDuration; const q = s => document.querySelector(s);
                  return { pop: dur(q('#themePop')), skin: dur(q('#thBody .es-skin')), tone: dur(q('#thBody .es-tone')),
                           pv: dur(q('#esPv')), row: dur(q('#esPv .es-pv-row')), thumb: dur(q('#thBody .es-thumb')),
                           tr: getComputedStyle(q('#themePop')).transform }; }""")
                for k in ('pop', 'skin', 'tone', 'pv', 'row', 'thumb'):
                    e80.ok(all(x.strip() in ('0s', '0ms', '0') for x in d[k].split(',')), f'reduced motion {k} duration {d[k]}')
                e80.ok(d['tr'] != 'none', 'reduced motion keeps desktop centering transform')
                rp.keyboard.press('Escape'); rp.wait_for_timeout(260)
                rp.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                rp.click('#themePickerBtn'); rp.wait_for_timeout(280)
                d2 = rp.evaluate("() => { const dur = el => getComputedStyle(el).transitionDuration; const q = s => document.querySelector(s); return { pop: dur(q('#themePop')), skin: dur(q('#thBody .es-skin')), tone: dur(q('#thBody .es-tone')), pv: dur(q('#esPv')) }; }")
                for k, v in d2.items():
                    e80.ok(all(x.strip() in ('0s', '0ms', '0') for x in v.split(',')), f'data-anim=off {k} duration {v}')
                rp.keyboard.press('Escape'); rp.wait_for_timeout(260); rctx.close()
            check('prefers-reduced-motion 与 data-anim=off：工坊/皮肤卡/纸色/预览/行的过渡全部关闭，桌面居中保持', t_reduced)

            def t_errors():
                e80.eq(page_errors, [], 'desktop page errors'); e80.eq(console_errors, [], 'desktop console errors'); e80.eq(m_errors, [], 'mobile page/console errors')
            check('全程 0 page error / 0 console error（桌面 + 移动）', t_errors)
            ctx.close()
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        try: srv.stop()
        except Exception:
            pass
    passed = sum(1 for _, p, _ in results if p)
    print(f'E145 主题工坊结果：{passed}/{len(results)} 通过；截图 {SHOT_DIR}')
    print('对比度实测（11 套主题）：')
    for tid in ALL:
        r = contrast.get(tid)
        if r: print(' ', tid, {k: r[k] for k in ('paper', 'ink_paper', 'ink2_paper', 'ink3_paper', 'sealtext_paper', 'btnfg_seal', 'toast', 'toastlink', 'ink3_paper2')})
    if passed != len(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()