#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E140 工具区重构（Mochi 参考库）：类型 ChipGroup / 排序与视图分段 / 标签裸行 / 手机两行工具轨 / 选中托盘。
运行：python3 tests/e140-toolbar-check.py
"""
import importlib.util, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOTS = ROOT / '.tasks' / 'e140-toolbar' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
SEEDS = [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf'),
         ('产品界面截图.png', 'image', 'image/png'), ('设计规范.md', 'text', 'text/markdown'),
         ('会议录音.m4a', 'audio', 'audio/mp4'), ('演示视频.mp4', 'video', 'video/mp4'),
         ('需求评审纪要-终稿.docx', 'doc', 'application/msword'), ('数据备份.zip', 'archive', 'application/zip'),
         ('README.md', 'text', 'text/markdown'), ('用户调研照片.png', 'image', 'image/png')]
THEMES = ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood']

COLOR_JS = r"""() => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const ctx = cv.getContext('2d', { willReadFrequently: true });
  const rgb = v => { ctx.clearRect(0,0,1,1); ctx.fillStyle = '#000'; ctx.fillStyle = v; ctx.fillRect(0,0,1,1); const d = ctx.getImageData(0,0,1,1).data; return [d[0],d[1],d[2]]; };
  const lum = c => { const a = c.map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126*a[0] + 0.7152*a[1] + 0.0722*a[2]; };
  const cr = (a, b) => { const l1 = lum(rgb(a)), l2 = lum(rgb(b)); return (Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05); };
  const on = document.querySelector('.toolbar .chip.is-on');
  const os = on ? getComputedStyle(on) : null;
  const sorts = document.querySelector('.sorts'), view = document.querySelector('.viewtoggle');
  const ss = sorts ? getComputedStyle(sorts) : null;
  const vs = view ? getComputedStyle(view) : null;
  const tx = el => { if (!el) return null; const t = getComputedStyle(el, '::before').transform; if (!t || t === 'none') return 0; try { return new DOMMatrix(t).m41; } catch(e) { return null; } };
  return {
    chipCR: on ? Math.round(cr(os.backgroundColor, os.color) * 100) / 100 : 0,
    chipBG: on ? os.backgroundColor : '',
    chipColor: on ? os.color : '',
    chipRadius: on ? os.borderRadius : '',
    chipBorder: on ? os.borderTopWidth : '',
    sortTrack: ss ? ss.backgroundColor : '',
    sortThumb: sorts ? getComputedStyle(sorts, '::before').backgroundColor : '',
    sortTX: tx(sorts), viewTX: tx(view),
    viewThumbW: view ? getComputedStyle(view, '::before').width : '',
    viewW: view ? view.getBoundingClientRect().width : 0,
  };
}"""

LAYOUT_JS = r"""() => {
  const R = el => { if (!el) return null; const b = el.getBoundingClientRect(); return {x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height), right: Math.round(b.right)}; };
  const cs = (el, p) => el ? getComputedStyle(el)[p] : null;
  const q = s => document.querySelector(s);
  const chips = q('#chips'), sorts = q('#sorts'), tag = q('#e62TagBar'), tc = q('#e62TagFilterChips'), bar = q('#selectionBar');
  const tb = q('#toolbar');
  return {
    vw: innerWidth, vh: innerHeight, docSW: document.documentElement.scrollWidth,
    toolbar: {rect: R(tb), bg: cs(tb, 'backgroundColor'), border: cs(tb, 'borderBottomWidth'), h: Math.round(tb.getBoundingClientRect().height)},
    chips: {rect: R(chips), sw: chips.scrollWidth, cw: chips.clientWidth, wrap: cs(chips, 'flexWrap'), overflowX: cs(chips, 'overflowX'), cls: chips.className},
    chipOn: {rect: R(q('.toolbar .chip.is-on')), bg: cs(q('.toolbar .chip.is-on'), 'backgroundColor'), h: cs(q('.toolbar .chip.is-on'), 'height')},
    sorts: {rect: R(sorts), display: cs(sorts, 'display'), radius: cs(sorts, 'borderRadius'), h: cs(sorts, 'height'), overflow: cs(sorts, 'overflowX'), aria: sorts.getAttribute('aria-label'), role: sorts.getAttribute('role')},
    sortBtns: [...document.querySelectorAll('#sorts .sort-btn')].map(b => ({sort: b.dataset.sort, display: cs(b, 'display'), rect: R(b), on: b.classList.contains('is-on')})),
    density: {rect: R(q('#densityBtn')), bg: cs(q('#densityBtn'), 'backgroundColor'), radius: cs(q('#densityBtn'), 'borderRadius'), display: cs(q('#densityBtn'), 'display')},
    view: {rect: R(q('.viewtoggle')), border: cs(q('.viewtoggle'), 'borderTopWidth'), radius: cs(q('.viewtoggle'), 'borderRadius'), bg: cs(q('.viewtoggle'), 'backgroundColor'), beforeW: getComputedStyle(q('.viewtoggle'), '::before').width},
    tag: tag ? {rect: R(tag), bg: cs(tag, 'backgroundColor'), border: cs(tag, 'borderTopWidth'), wrap: cs(tag, 'flexWrap'), h: Math.round(tag.getBoundingClientRect().height)} : null,
    tagChips: tc ? {rect: R(tc), sw: tc.scrollWidth, cw: tc.clientWidth, wrap: cs(tc, 'flexWrap'), cls: tc.className} : null,
    tagActions: R(q('.e62-tb-actions')),
    tagChip: (() => { const c = q('.e62-tb-chip'); return c ? {h: cs(c, 'height'), bg: cs(c, 'backgroundColor'), border: cs(c, 'borderTopWidth'), radius: cs(c, 'borderRadius')} : null; })(),
    sel: {hidden: bar.hidden, rect: R(bar), bg: cs(bar, 'backgroundColor'), pos: cs(bar, 'position'), radius: cs(bar, 'borderRadius'), minH: cs(bar, 'minHeight'), h: Math.round(bar.getBoundingClientRect().height)},
    normalDisplay: cs(q('#normalTools'), 'display'),
    chipsAria: chips.getAttribute('aria-label'), chipsRole: chips.getAttribute('role'),
    activeEls: [...document.querySelectorAll('.sort-btn.is-on')].map(x => x.dataset.sort),
    viewOn: [...document.querySelectorAll('.viewtoggle button.is-on')].map(x => x.id),
  };
}"""


def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)); raise

    srv = e80.Server(prefix='e140', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for name, kind, mime in SEEDS:
        e80.create_file(srv, name, kind=kind, parent='root', cookie=admin, mime=mime)
    errors = []
    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        pg.on('console', lambda m: errors.append(tag + ' console: ' + m.text) if m.type == 'error' else None)

    def wait_app(pg):
        pg.wait_for_function("() => window.__E140 && window.__E140.version === 'E140' && window.__E139 && window.__E139.version === 'E139' && (window.YUNSHU_ME || window.E10)", timeout=20000)
        pg.wait_for_timeout(750)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])

            def new_ctx(w=1440, h=900, mobile=False, en=False, reduced=False):
                opts = {'viewport': {'width': w, 'height': h}}
                if mobile:
                    opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
                ctx = browser.new_context(**opts)
                e80.add_cookie(ctx, srv.base, admin)
                return ctx

            # ── 1. 静态 ───────────────────────────────────────────────
            ctx = new_ctx(); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.ok('<style id="e140-toolbar-style">' in html and '<script id="e140-toolbar-script">' in html, 'E140 style/script present')
                i = html.index('<style id="e140-toolbar-style">'); j = html.index('</style>', i); css = html[i:j]
                nospace = css.replace(' ', '')
                e80.ok('transition:all' not in nospace and 'will-change' not in css, 'E140 css has no transition:all / will-change')
                for tok in ['--e140-track', '--e140-thumb', 'MochiChipGroup', 'MochiSegmentedControl', '.toolbar::before{ content: none; }', '.sorts::before', '.viewtoggle::before', 'is-fade-end', 'is-scrollable', '@media (max-width: 760px)', '@media (max-width: 360px)', 'prefers-reduced-motion', ':root[data-anim="off"]', 'body.has-selection:not(:has(.is-dragging)) .toolbar', 'body.has-selection:not(:has(.is-dragging)) .toolbar #normalTools', '.viewtoggle:has(#viewGrid.is-on)::before', '.sorts:has(.sort-btn[data-sort="name"].is-on)::before', '.sorts:has(.sort-btn[data-sort="size"].is-on)::before']:
                    e80.ok(tok in css, 'missing E140 css token: ' + tok)
                e80.ok('.toolbar .sorts .sort-btn[data-sort]{ display: inline-flex; }' in css, 'restores hidden size sort button')
                e80.eq(html.count('<script'), 58, 'inline script count 58')
                e80.ok('window.__E140' in html and 'ResizeObserver' in html, 'E140 script hooks present')
            check('静态：E140 样式/脚本在位、无 transition:all/will-change、Mochi 分段与渐隐 token 齐全', t_static)

            # ── 2. 桌面布局 ───────────────────────────────────────────
            def t_desktop_layout():
                L = page.evaluate(LAYOUT_JS)
                e80.eq(L['docSW'], 1440, 'desktop no document h-overflow')
                e80.ok(L['toolbar']['h'] <= 58, f"toolbar compact ≤58px (got {L['toolbar']['h']})")
                e80.eq(L['toolbar']['border'], '0px', 'toolbar no decorative bottom border')
                e80.ok(L['chips']['wrap'] == 'nowrap', 'chips single line (nowrap)')
                e80.eq(L['chips']['sw'], L['chips']['cw'], 'desktop 1440 all six chips fit without scroll')
                e80.eq(L['chipOn']['h'], '34px', 'chip height 34px (MochiChip)')
                e80.eq(L['sorts']['display'], 'grid', 'sort is a segmented grid')
                e80.eq(L['sorts']['radius'], '999px', 'sort track is a full pill')
                e80.eq(len(L['sortBtns']), 3, 'three sort segments')
                e80.ok(all(b['display'] != 'none' for b in L['sortBtns']), 'all three sort segments visible')
                e80.ok(all(b['rect']['x'] >= L['sorts']['rect']['x'] - 1 and b['rect']['right'] <= L['sorts']['rect']['right'] + 1 for b in L['sortBtns']), 'sort buttons inside track')
                e80.ok(L['density']['radius'] == '999px' and L['density']['rect']['w'] == 36 and L['density']['rect']['h'] == 36, 'density is a 36px circular tonal button')
                e80.eq(L['view']['border'], '0px', 'viewtoggle has no decorative border')
                e80.eq(L['view']['radius'], '999px', 'viewtoggle is a pill segmented')
                e80.ok(abs(float(str(L['view']['beforeW']).replace('px','')) - (L['view']['rect']['w'] - 6) / 2) <= 1.1, f"view thumb half width ok ({L['view']['beforeW']} / {L['view']['rect']['w']})")
                e80.ok(L['tag']['bg'] == 'rgba(0, 0, 0, 0)' and L['tag']['border'] == '0px', 'tag bar is no longer a bordered card')
                e80.eq(L['tag']['wrap'], 'nowrap', 'tag bar single line')
                e80.ok(L['tag']['h'] <= 50, f"tag bar compact ≤50px (got {L['tag']['h']})")
                e80.eq(L['tagChips']['sw'], L['tagChips']['cw'], 'all tags fit on desktop 1440')
                e80.eq(L['tagChip']['h'], '30px', 'tag chips 30px')
                e80.ok(L['tagActions']['right'] <= 1440 - 24, 'tag actions inside viewport')
                C = page.evaluate(COLOR_JS)
                e80.ok(C['chipCR'] >= 4.5, f"selected chip text contrast ≥4.5 ({C['chipCR']})")
                e80.eq(C['chipRadius'], '999px', 'chip pill radius')
                e80.eq(C['chipBorder'], '0px', 'selected chip has no outline border')
                e80.ok(C['sortTrack'] != C['sortThumb'], 'sort track and thumb differ')
                page.screenshot(path=str(SHOTS / 'e140-desktop-1440.png'))
            check('桌面 1440：工具轨 54px、六枚 Chip 单行、排序/视图胶囊分段、标签裸行、对比度达标', t_desktop_layout)

            # ── 3. 桌面交互：排序/视图滑块 ─────────────────────────────
            def t_desktop_motion():
                col = (page.evaluate(LAYOUT_JS)['sorts']['rect']['w'] - 6) / 3
                c0 = page.evaluate(COLOR_JS)
                e80.ok(abs(c0['sortTX']) <= 0.6, f"sort thumb starts at 0 (got {c0['sortTX']})")
                page.locator('#sorts .sort-btn[data-sort="name"]').click(); page.wait_for_timeout(420)
                c1 = page.evaluate(COLOR_JS); L1 = page.evaluate(LAYOUT_JS)
                e80.eq(L1['activeEls'], ['name'], 'name sort active')
                col1 = (L1['sorts']['rect']['w'] - 6) / 3
                e80.ok(abs(c1['sortTX'] - col1) <= 1.5, f"sort thumb slides 1 column ({c1['sortTX']} vs {col1})")
                page.locator('#sorts .sort-btn[data-sort="size"]').click(); page.wait_for_timeout(420)
                c2 = page.evaluate(COLOR_JS); L2 = page.evaluate(LAYOUT_JS)
                e80.eq(L2['activeEls'], ['size'], 'size sort active')
                col2 = (L2['sorts']['rect']['w'] - 6) / 3
                e80.ok(abs(c2['sortTX'] - 2 * col2) <= 1.5, f"sort thumb slides 2 columns ({c2['sortTX']} vs {2*col2})")
                e80.eq(page.evaluate("() => window.__E140.state().sort"), 'size', '__E140.state.sort')
                page.locator('#sorts .sort-btn[data-sort="modified"]').click(); page.wait_for_timeout(360)
                page.locator('#viewGrid').click(); page.wait_for_timeout(380)
                c3 = page.evaluate(COLOR_JS); L3 = page.evaluate(LAYOUT_JS)
                e80.eq(L3['viewOn'], ['viewGrid'], 'grid view active')
                e80.ok(c3['viewTX'] > 5, f"view thumb translated on grid ({c3['viewTX']})")
                e80.eq(page.evaluate("() => window.__E140.state().view"), 'viewGrid', '__E140.state.view')
                page.locator('#viewList').click(); page.wait_for_timeout(380)
                e80.ok(abs(page.evaluate(COLOR_JS)['viewTX']) <= 0.6, 'view thumb returns to list')
            check('桌面交互：排序滑块 0→1→2 列、视图滑块来回、__E140.state 同步', t_desktop_motion)

            # ── 4. 桌面选中托盘 ───────────────────────────────────────
            def t_desktop_selection():
                page.locator('#list [data-check]').first.click()
                page.wait_for_selector('#selectionBar', state='visible'); page.wait_for_timeout(360)
                L = page.evaluate(LAYOUT_JS)
                e80.ok(not L['sel']['hidden'], 'selection bar visible')
                e80.ok(L['sel']['bg'] not in ('rgba(0, 0, 0, 0)', 'transparent'), 'selection bar has tonal fill')
                e80.ok(abs(float(L['sel']['radius'].replace('px', '')) - 14) <= 0.6, 'selection bar radius 14px')
                e80.ok(L['sel']['rect']['h'] <= 56, f"selection tray compact ({L['sel']['h']})")
                info = page.evaluate("""() => { const b = document.querySelector('#selectionBar .mini-btn'); const s = getComputedStyle(b); const r = b.getBoundingClientRect(); return {h: r.height, radius: s.borderRadius}; }""")
                e80.ok(abs(info['h'] - 34) <= 0.6 and info['radius'] == '999px', f'mini actions are 34px pills ({info})')
                page.screenshot(path=str(SHOTS / 'e140-desktop-1440-selection.png'))
                page.locator('#selectionBar [data-act="clear"]').click(); page.wait_for_timeout(360)
                L2 = page.evaluate(LAYOUT_JS)
                e80.ok(L2['sel']['hidden'], 'selection bar hidden after clear')
                e80.ok(L2['sortBtns'][0]['rect']['w'] > 0, 'normal tools restored after clear')
            check('桌面选中态：内联托盘圆角 14px、34px 胶囊操作、清除后恢复工具轨', t_desktop_selection)
            ctx.close()

            # ── 5. 1024 平板：Chip 渐隐 ───────────────────────────────
            ctx = new_ctx(1024, 768); page = ctx.new_page(); wire(page, '1024')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_tablet_fade():
                L = page.evaluate(LAYOUT_JS)
                e80.ok(L['docSW'] <= 1024, '1024 no h-overflow')
                e80.ok(L['chips']['sw'] > L['chips']['cw'], f"1024 six chips scroll instead of wrapping ({L['chips']['sw']}>{L['chips']['cw']})")
                e80.ok('is-scrollable' in L['chips']['cls'] and 'is-fade-end' in L['chips']['cls'] and 'is-fade-start' not in L['chips']['cls'], 'right fade only at start: ' + L['chips']['cls'])
                mask = page.evaluate("() => getComputedStyle(document.getElementById('chips')).maskImage || getComputedStyle(document.getElementById('chips')).webkitMaskImage")
                e80.ok('gradient' in (mask or ''), 'fade mask applied: ' + str(mask)[:60])
                page.evaluate("() => { const c = document.getElementById('chips'); c.scrollLeft = c.scrollWidth; }"); page.wait_for_timeout(260)
                L2 = page.evaluate(LAYOUT_JS)
                e80.ok('is-fade-start' in L2['chips']['cls'] and 'is-fade-end' not in L2['chips']['cls'], 'left fade at end: ' + L2['chips']['cls'])
                page.screenshot(path=str(SHOTS / 'e140-1024-chips-fade.png'))
            check('1024：类型 Chip 单行横滑 + 越界渐隐（只在实际可滑的一侧出现）', t_tablet_fade)
            ctx.close()

            # ── 6. 手机 390：两行工具轨 + 标签一行 ─────────────────────
            ctx = new_ctx(390, 844, mobile=True); page = ctx.new_page(); wire(page, 'mobile390')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_mobile_layout():
                L = page.evaluate(LAYOUT_JS)
                e80.eq(L['docSW'], 390, 'mobile 390 no doc overflow')
                e80.ok(L['toolbar']['h'] <= 106, f"mobile toolbar 2 rows ≤106px (got {L['toolbar']['h']})")
                e80.ok(all(b['display'] != 'none' for b in L['sortBtns']) and L['sorts']['rect']['w'] > 150, 'mobile sort segmented visible with 3 options')
                e80.ok(L['sorts']['rect']['y'] > L['chips']['rect']['y'] + L['chips']['rect']['h'] - 2, 'sort row sits below type chips row')
                e80.ok(L['density']['display'] != 'none' and L['density']['rect']['w'] == 40 and L['density']['rect']['h'] == 40, 'density 40px round on mobile')
                e80.eq(L['view']['rect']['h'], 40, 'view segmented 40px high on mobile')
                e80.ok(L['chips']['sw'] <= L['chips']['cw'] + 2, f"390 six chips fit exactly ({L['chips']['sw']}/{L['chips']['cw']})")
                e80.ok(L['chipOn']['rect']['h'] == 34, 'mobile chip 34px touch-friendly pill')
                e80.ok(L['tag']['h'] <= 52, f"mobile tag bar single-line ≤52px (got {L['tag']['h']})")
                e80.eq(L['tag']['wrap'], 'nowrap', 'mobile tag bar nowrap')
                e80.ok(L['tagChips']['sw'] > L['tagChips']['cw'], 'mobile tag chips scroll horizontally')
                e80.ok('is-scrollable' in L['tagChips']['cls'] and 'is-fade-end' in L['tagChips']['cls'], 'tag chips right fade active: ' + L['tagChips']['cls'])
                e80.ok(L['tagChips']['rect']['right'] <= L['tagActions']['x'] + 1, f"tag chips do not overlap actions ({L['tagChips']['rect']['right']} <= {L['tagActions']['x']})")
                e80.ok(L['tagActions']['right'] <= 390 - 8, 'tag actions inside viewport')
                page.evaluate("() => { const t = document.getElementById('e62TagFilterChips'); t.scrollLeft = t.scrollWidth; }"); page.wait_for_timeout(260)
                C = page.evaluate("() => document.getElementById('e62TagFilterChips').className")
                e80.ok('is-fade-start' in C and 'is-fade-end' not in C, 'tag chips fade-start after scrolling to end: ' + C)
                page.screenshot(path=str(SHOTS / 'e140-mobile-390.png'))
            check('手机 390：工具轨两行（类型一行 + 排序/密度/视图一行）、标签筛选压成一行横滑', t_mobile_layout)

            # ── 7. 手机选中托盘 ───────────────────────────────────────
            def t_mobile_selection():
                page.locator('#list [data-check]').first.click()
                page.wait_for_selector('#selectionBar', state='visible'); page.wait_for_timeout(400)
                M = page.evaluate("""() => { const bar = document.getElementById('selectionBar'); const a = bar.querySelector('.acts'), l = bar.querySelector('.lead');
                  const br = bar.getBoundingClientRect(), ar = a.getBoundingClientRect(), lr = l.getBoundingClientRect();
                  const L = document.getElementById('normalTools'); const tb = document.getElementById('toolbar');
                  return {bar: {x: br.x, y: br.y, w: br.width, h: br.height, bottom: br.bottom}, x0: ar.x, right: ar.right, w: ar.width, sw: a.scrollWidth, cw: a.clientWidth,
                          leadBottom: lr.bottom, actsTop: ar.top, docSW: document.documentElement.scrollWidth, vh: innerHeight,
                          normalDisp: getComputedStyle(L).display, tbH: tb.getBoundingClientRect().height, pos: getComputedStyle(bar).position, radius: getComputedStyle(bar).borderRadius}; }""")
                e80.eq(M['docSW'], 390, 'mobile selection no doc overflow')
                e80.eq(M['normalDisp'], 'none', 'normal tools hidden while selecting')
                e80.ok(M['tbH'] <= 1, f"toolbar collapses while selecting (h={M['tbH']})")
                e80.eq(M['pos'], 'fixed', 'selection tray fixed at bottom')
                e80.ok(abs(M['bar']['x'] - 8) <= 1 and abs(M['bar']['w'] - 374) <= 1, f"floating tray inset 8px ({M['bar']})")
                e80.ok(abs(M['bar']['bottom'] - (M['vh'] - 8)) <= 1.5, f"tray bottom gap 8px ({M['bar']['bottom']} vs {M['vh'] - 8})")
                e80.ok(0 <= M['x0'] <= 16 and M['right'] <= 390 - 8, f"acts aligned & inside ({M['x0']}..{M['right']})")
                e80.ok(M['w'] >= 390 - 32, f"acts fill available width ({M['w']})")
                e80.ok(M['actsTop'] >= M['leadBottom'] - 1, 'acts below lead, no overlap')
                e80.ok(M['sw'] > M['cw'], f"acts scrollable ({M['sw']}>{M['cw']})")
                page.evaluate("() => { const a = document.querySelector('#selectionBar .acts'); a.scrollLeft = a.scrollWidth; }"); page.wait_for_timeout(120)
                last = page.evaluate("() => { const bs = [...document.querySelectorAll('#selectionBar .acts button')]; const r = bs[bs.length - 1].getBoundingClientRect(); return {l: r.left, r: r.right}; }")
                e80.ok(last['l'] >= 0 and last['r'] <= 390 - 8, f"last action fully reachable ({last})")
                page.screenshot(path=str(SHOTS / 'e140-mobile-390-selection.png'))
            check('手机 390 选中态：顶部工具轨收起、底部浮动托盘 8px 内缩、操作横滑可达', t_mobile_selection)
            ctx.close()

            # ── 8. 手机 320：三段排序齐全 ─────────────────────────────
            ctx = new_ctx(320, 568, mobile=True); page = ctx.new_page(); wire(page, 'mobile320')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_mobile_320():
                L = page.evaluate(LAYOUT_JS)
                e80.ok(L['docSW'] <= 321, f"320 no doc overflow ({L['docSW']})")
                e80.ok(all(b['display'] != 'none' and b['rect']['w'] > 24 for b in L['sortBtns']), '320 all three sort options visible: ' + str([(b['sort'], b['display'], b['rect']['w']) for b in L['sortBtns']]))
                e80.eq(L['density']['display'], 'none', '320 density hidden to give room')
                e80.ok(L['view']['rect']['right'] <= 320 - 8, '320 view segmented inside viewport')
                e80.ok(L['chips']['sw'] > L['chips']['cw'] and 'is-fade-end' in L['chips']['cls'], '320 chips scroll with right fade')
                page.screenshot(path=str(SHOTS / 'e140-mobile-320.png'))
            check('手机 320：排序三段齐全（修复小屏隐藏「大小」）、密度让位、Chip 横滑渐隐', t_mobile_320)
            ctx.close()

            # ── 9. 多主题对比度 ───────────────────────────────────────
            ctx = new_ctx(); page = ctx.new_page(); wire(page, 'themes')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_themes():
                for tid in THEMES:
                    page.evaluate("id => window.__E139.setTheme(id)", tid); page.wait_for_timeout(520)
                    C = page.evaluate(COLOR_JS)
                    e80.ok(C['chipCR'] >= 4.5, f"{tid}: selected chip contrast {C['chipCR']}")
                    e80.ok(C['sortTrack'] != C['sortThumb'], f"{tid}: sort thumb distinct from track")
                    e80.ok(C['chipBG'] != C['chipColor'], f"{tid}: chip bg/foreground distinct")
                    if tid == 'dark':
                        page.screenshot(path=str(SHOTS / 'e140-desktop-dark.png'))
                    if tid == 'celadon':
                        page.screenshot(path=str(SHOTS / 'e140-desktop-celadon.png'))
                page.evaluate("() => window.__E139.setTheme('light')"); page.wait_for_timeout(200)
            check('六套主题：选中 Chip 对比度 ≥4.5、分段滑块与轨道可辨（附夜读/青瓷截图）', t_themes)
            ctx.close()

            # ── 10. EN 无障碍分组名 + 减弱动效 ────────────────────────
            ctx = new_ctx(en=True); page = ctx.new_page(); wire(page, 'en')
            page.goto(srv.base + '/?lang=en', wait_until='domcontentloaded'); wait_app(page)
            def t_i18n():
                page.wait_for_function("() => window.YunshuI18n && window.YunshuI18n.lang === 'en'", timeout=8000); page.wait_for_timeout(300)
                L = page.evaluate(LAYOUT_JS)
                e80.eq(L['chipsRole'], 'group', 'chips role=group')
                e80.eq(L['chipsAria'], 'Filter by file type', 'chips EN aria-label')
                e80.eq(L['sorts']['aria'], 'Sort order', 'sorts EN aria-label')
                e80.ok('Tag filters' in (page.get_attribute('#e62TagBar', 'aria-label') or ''), 'tag bar EN aria-label')
                page.screenshot(path=str(SHOTS / 'e140-desktop-en.png'))
            check('EN 模式：工具区无障碍分组名切换英文，原有界面语言保持', t_i18n)
            ctx.close()

            ctx = new_ctx(); page = ctx.new_page(); wire(page, 'reduced')
            page.emulate_media(reduced_motion='reduce')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_reduced():
                d = page.evaluate("() => ({sort: getComputedStyle(document.querySelector('.sorts'), '::before').transitionDuration, view: getComputedStyle(document.querySelector('.viewtoggle'), '::before').transitionDuration, chip: getComputedStyle(document.querySelector('.toolbar .chip')).transitionDuration})")
                e80.ok(d['sort'] in ('0s', '0ms') and d['view'] in ('0s', '0ms'), f"sliding thumbs stop animating under reduced motion ({d})")
                e80.ok(d['chip'] in ('0s', '0ms'), f"chip transition off under reduced motion ({d['chip']})")
            check('减弱动效：滑块与 Chip 过渡停止，滑块状态仍然瞬切', t_reduced)
            ctx.close()

            check('全程零 pageerror / console error', lambda: e80.eq(errors, [], 'errors: ' + '; '.join(errors[:4])))
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nE140 结果：{passed}/{len(results)} 组通过")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == '__main__':
    main()