#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E141 导航壳重构（ui-moments + mochi-compose 参考）：
侧栏 44px 胶囊项 / 悬浮圆角抽屉 / 62px 桌面顶栏 / 手机两行网格顶栏 / 底栏 48×28 胶囊指示块。
运行：python3 tests/e141-nav-shell-check.py
"""
import importlib.util, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOTS = ROOT / '.tasks' / 'e141-nav-shell' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
SEEDS = [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf'),
         ('产品界面截图.png', 'image', 'image/png'), ('设计规范.md', 'text', 'text/markdown'),
         ('会议录音.m4a', 'audio', 'audio/mp4'), ('演示视频.mp4', 'video', 'video/mp4'),
         ('需求评审纪要-终稿.docx', 'doc', 'application/msword'), ('数据备份.zip', 'archive', 'application/zip'),
         ('README.md', 'text', 'text/markdown'), ('用户调研照片.png', 'image', 'image/png')]
THEMES = ['light', 'dark', 'celadon', 'cyanotype', 'autumn', 'rosewood']

SHELL_JS = r"""() => {
  const R = el => { if (!el) return null; const b = el.getBoundingClientRect(); return {x: +b.x.toFixed(1), y: +b.y.toFixed(1), w: +b.width.toFixed(1), h: +b.height.toFixed(1), right: +b.right.toFixed(1), bottom: +b.bottom.toFixed(1)}; };
  const cs = (el, p) => el ? getComputedStyle(el)[p] : null;
  const ps = (el, p) => el ? getComputedStyle(el, '::before')[p] : null;
  const q = s => document.querySelector(s);
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  const alpha = v => { if (!v) return 0; cx.clearRect(0,0,1,1); cx.fillStyle = '#000'; cx.fillStyle = v; cx.fillRect(0,0,1,1); return +(cx.getImageData(0,0,1,1).data[3] / 255).toFixed(3); };
  const rgb = v => { if (!v) return [0,0,0]; cx.clearRect(0,0,1,1); cx.fillStyle = '#000'; cx.fillStyle = v; cx.fillRect(0,0,1,1); const d = cx.getImageData(0,0,1,1).data; return [d[0],d[1],d[2]]; };
  const lum = c => { const a = c.map(v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126*a[0] + 0.7152*a[1] + 0.0722*a[2]; };
  const cr = (a, b) => { const l1 = lum(rgb(a)), l2 = lum(rgb(b)); return +(Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05); };
  const tb = q('.topbar'), side = q('#sidebar'), nav = q('#sidebar .nav-item.is-active'), storage = q('.storage');
  const tab = q('.tabbar'), tabOn = q('.tabbar button.is-on');
  const visibleKids = [...tb.children].filter(el => { const s = getComputedStyle(el); return s.display !== 'none' && s.visibility !== 'hidden' && el.getBoundingClientRect().width > 0; });
  const kids = visibleKids.map(el => ({id: el.id || (el.classList.contains('search') ? 'search' : el.classList.contains('avatar') ? 'avatar' : el.className.split(' ')[0]), r: R(el), centerY: +(el.getBoundingClientRect().y + el.getBoundingClientRect().height/2).toFixed(1), radius: cs(el,'borderRadius'), bg: cs(el,'backgroundColor'), bgA: alpha(cs(el,'backgroundColor')), h: cs(el,'height'), minH: cs(el,'minHeight'), disp: cs(el,'display')}));
  const overlaps = [];
  for (let i=0;i<kids.length;i++) for (let j=i+1;j<kids.length;j++){
    const a=kids[i].r,b=kids[j].r; const ix=Math.min(a.right,b.right)-Math.max(a.x,b.x), iy=Math.min(a.bottom,b.bottom)-Math.max(a.y,b.y);
    if (ix > 1 && iy > 1) overlaps.push([kids[i].id, kids[j].id, +ix.toFixed(1), +iy.toFixed(1)]);
  }
  const outOfBounds = kids.filter(k => k.r.x < -0.5 || k.r.right > innerWidth + 0.5 || k.r.bottom > tb.getBoundingClientRect().bottom + 0.5 || k.r.y < -0.5).map(k => k.id);
  const sb = side.getBoundingClientRect();
  const navSide = document.querySelector('#sidebar .nav-item[data-view="files"]');
  return {
    vw: innerWidth, vh: innerHeight, docSW: document.documentElement.scrollWidth,
    topbar: {r: R(tb), h: Math.round(tb.getBoundingClientRect().height), display: cs(tb,'display'), rows: cs(tb,'gridTemplateRows'), cols: cs(tb,'gridTemplateColumns'), areas: cs(tb,'gridTemplateAreas'), pad: cs(tb,'padding'), border: cs(tb,'borderBottomWidth'), sw: tb.scrollWidth, cw: tb.clientWidth, bg: cs(tb,'backgroundColor')},
    kids, overlaps, outOfBounds,
    crumbs: {r: R(q('#crumbs')), before: getComputedStyle(q('#crumbs'), '::before').content, beforeDisplay: getComputedStyle(q('#crumbs'), '::before').display, text: q('#crumbs .current') ? q('#crumbs .current').textContent.trim() : '', cur: (()=>{ const c=q('#crumbs .current'); return c ? {sw: c.scrollWidth, cw: c.clientWidth, w: Math.round(c.getBoundingClientRect().width)} : null; })()},
    search: {r: R(q('.search')), radius: cs(q('.search'),'borderRadius'), bg: cs(q('.search'),'backgroundColor'), bgA: alpha(cs(q('.search'),'backgroundColor')), h: cs(q('.search'),'height'), inputBorder: cs(q('#search'),'borderBottomWidth'), inputPadL: cs(q('#search'),'paddingLeft')},
    btns: Object.fromEntries(['newFolderBtn','newDocBtn','uploadFolderBtn','uploadBtn','langBtn','themeBtn','themePickerBtn','helpBtn','e66NotifBtn','activityTopBtn','cmdBtn','avatar','railBtn','menuBtn'].map(id => { const el=(id==='avatar'?q('.topbar .avatar'):q('#'+id)); if(!el) return [id,null]; const s=getComputedStyle(el); const lbl=el.querySelector('.label'); return [id,{r:R(el), display:s.display, vis:s.display!=='none' && s.visibility!=='hidden', radius:s.borderRadius, bg:s.backgroundColor, alpha:alpha(s.backgroundColor), h:R(el).h, w:R(el).w, labelDisplay: lbl ? getComputedStyle(lbl).display : null, color:s.color}]; })),
    sidebar: {r: R(side), sw: side.scrollWidth, cw: side.clientWidth, pad: cs(side,'padding'), borderRight: cs(side,'borderRightWidth'), radius: cs(side,'borderRadius'), pos: cs(side,'position'), shadow: cs(side,'boxShadow'), transform: cs(side,'transform'), bg: cs(side,'backgroundColor'), overflowX: cs(side,'overflowX')},
    brand: {r: R(q('.brand')), pad: cs(q('.brand'),'padding'), borderBottom: cs(q('.brand'),'borderBottomWidth'), mb: cs(q('.brand'),'marginBottom'), seal: R(q('.brand .seal')), sealRadius: cs(q('.brand .seal'),'borderRadius')},
    nav: nav ? {r: R(nav), h: cs(nav,'height'), minH: cs(nav,'minHeight'), radius: cs(nav,'borderRadius'), bg: cs(nav,'backgroundColor'), bgA: alpha(cs(nav,'backgroundColor')), color: cs(nav,'color'), before: getComputedStyle(nav,'::before').content, pad: cs(nav,'padding'), ml: cs(nav,'marginLeft'), mr: cs(nav,'marginRight'), fw: cs(nav,'fontWeight'), iconColor: cs(nav.querySelector('svg'),'color'), aria: nav.getAttribute('aria-current')} : null,
    navTitle: {pad: cs(q('.nav-title'),'padding'), fs: cs(q('.nav-title'),'fontSize'), fw: cs(q('.nav-title'),'fontWeight')},
    storage: storage ? {r: R(storage), bg: cs(storage,'backgroundColor'), borderTop: cs(storage,'borderTopWidth'), radius: cs(storage,'borderRadius'), pos: cs(storage,'position'), bottom: cs(storage,'bottom')} : null,
    ariaSide: [...document.querySelectorAll('#sidebar .nav-item[aria-current="page"]')].map(x => x.dataset.view || x.dataset.tag || x.textContent.trim().slice(0,6)),
    sidebarOverflow: (()=>{ const sr=side.getBoundingClientRect(); return [...side.querySelectorAll('*')].filter(e=>{const b=e.getBoundingClientRect(); return b.width>0 && (b.right>sr.right+0.5 || b.left<sr.left-0.5);}).slice(0,5).map(e=>e.tagName+'.'+(e.className||'').toString().split(' ')[0]); })(),
    tabbar: tab ? {r: R(tab), display: cs(tab,'display'), h: Math.round(tab.getBoundingClientRect().height), borderTop: cs(tab,'borderTopWidth'), bg: cs(tab,'backgroundColor'), bgA: alpha(cs(tab,'backgroundColor')), shadow: cs(tab,'boxShadow'), pad: cs(tab,'padding'), onCount: document.querySelectorAll('.tabbar button.is-on').length} : null,
    tabOn: tabOn ? {tab: tabOn.dataset.tab, r: R(tabOn), bg: cs(tabOn,'backgroundColor'), bgA: alpha(cs(tabOn,'backgroundColor')), radius: cs(tabOn,'borderRadius'), h: cs(tabOn,'minHeight'), fw: cs(tabOn,'fontWeight'), color: cs(tabOn,'color'), beforeContent: ps(tabOn,'content'), beforeBg: ps(tabOn,'backgroundColor'), beforeA: alpha(ps(tabOn,'backgroundColor')), beforeW: ps(tabOn,'width'), beforeH: ps(tabOn,'height'), beforeRadius: ps(tabOn,'borderRadius'), beforeTop: ps(tabOn,'top'), beforeLeft: ps(tabOn,'left'), beforeTranslate: ps(tabOn,'translate'), iconColor: cs(tabOn.querySelector('svg'),'color'), aria: tabOn.getAttribute('aria-current')} : null,
    tabBeforeInactive: (()=>{ const b=document.querySelector('.tabbar button:not(.is-on)'); return b ? {a: alpha(ps(b,'backgroundColor'))} : null; })(),
    e141: window.__E141 ? {version: window.__E141.version, state: window.__E141.state()} : null,
    color: {navBg: cs(nav,'backgroundColor'), sideBg: cs(side,'backgroundColor'), navColor: cs(nav,'color')}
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

    srv = e80.Server(prefix='e141', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for name, kind, mime in SEEDS:
        e80.create_file(srv, name, kind=kind, parent='root', cookie=admin, mime=mime)
    errors = []
    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        pg.on('console', lambda m: errors.append(tag + ' console: ' + m.text) if m.type == 'error' else None)

    def wait_app(pg):
        pg.wait_for_function("() => window.__E141 && window.__E141.version === 'E141' && window.__E139 && window.__E139.version === 'E139' && (window.YUNSHU_ME || window.E10)", timeout=20000)
        pg.wait_for_timeout(760)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            def new_ctx(w=1440, h=900, mobile=False, reduced=False):
                opts = {'viewport': {'width': w, 'height': h}}
                if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
                if reduced: opts['reduced_motion'] = 'reduce'
                ctx = browser.new_context(**opts); e80.add_cookie(ctx, srv.base, admin); return ctx

            # ── 1. 静态契约 ───────────────────────────────────────────
            ctx = new_ctx(); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_static():
                html = (ROOT / 'index.html').read_text(encoding='utf-8')
                e80.ok('<style id="e141-nav-shell-style">' in html and '<script id="e141-nav-shell-script">' in html, 'E141 style/script present')
                i = html.index('<style id="e141-nav-shell-style">'); j = html.index('</style>', i); css = html[i:j]
                nospace = css.replace(' ', '')
                e80.ok('transition:all' not in nospace and 'will-change' not in css, 'E141 css has no transition:all / will-change')
                e80.ok('@keyframes' not in css, 'E141 css uses transitions only (no keyframes)')
                for tok in ['ui-moments', 'MochiSidebar', 'MochiTabBar', 'MochiSearchBar', 'MochiTitleBar', '--e141-tonal', '--e141-selected', 'grid-template-areas', '"menu crumbs nf nd up avatar"', '"search search search lang notif picker"', 'min-height: 44px', 'border-radius: 999px', 'width: 48px; height: 28px', 'border-radius: 24px', 'inset: 8px auto 8px 8px', '@media (max-width: 940px)', '@media (max-width: 760px)', '@media (max-width: 350px)', 'prefers-reduced-motion', ':root[data-anim="off"]', '.nav-item.is-active::before{ content: none; }', '.tabbar button::before', '.storage']:
                    e80.ok(tok in css, 'missing E141 css token: ' + tok)
                e80.ok('.storage' in css and 'position: sticky' in css, 'storage card is sticky bottom')
                e80.eq(html.count('<script'), 59, 'inline script count 59')
                e80.ok('window.__E141' in html and 'aria-current' in html, 'E141 script hooks present')
                e80.ok('data-e141' not in html, 'no stray data-e141 marker')
            check('静态：E141 样式/脚本在位、59 段内联脚本、无 transition:all/will-change/keyframes、参考 token 与降级齐全', t_static)

            # ── 2. 桌面 1440：顶栏 62px + 胶囊搜索 + 胶囊按钮 ─────────
            def t_desktop_1440():
                S = page.evaluate(SHELL_JS)
                e80.eq(S['docSW'], 1440, 'desktop no doc overflow')
                e80.eq(S['topbar']['h'], 62, 'desktop topbar 62px')
                e80.eq(S['topbar']['border'], '0px', 'topbar no bottom border')
                e80.eq(S['topbar']['sw'], S['topbar']['cw'], 'topbar no h-overflow')
                e80.ok(S['topbar']['h'] < 81, 'topbar shorter than E140 (81px)')
                e80.ok(S['overlaps'] == [] and S['outOfBounds'] == [], f"topbar children no overlap/oob ({S['overlaps']} / {S['outOfBounds']})")
                e80.ok('ARCHIVE INDEX' in S['crumbs']['before'], 'desktop eyebrow ARCHIVE INDEX present: ' + S['crumbs']['before'])
                e80.ok(S['crumbs']['cur']['sw'] <= S['crumbs']['cur']['cw'] + 1, 'crumbs title not clipped')
                e80.eq(S['search']['h'], '36px', 'search height 36px')
                e80.eq(S['search']['radius'], '999px', 'search pill radius')
                e80.ok(0.03 < S['search']['bgA'] < 0.12, f"search tonal bg alpha ({S['search']['bgA']})")
                e80.eq(S['search']['inputBorder'], '0px', 'search input borderless')
                e80.ok(S['search']['r']['w'] >= 180, f"search width >= 180 at 1440 ({S['search']['r']['w']})")
                for k in ['newFolderBtn', 'newDocBtn', 'uploadFolderBtn', 'uploadBtn']:
                    b = S['btns'][k]
                    e80.ok(b and b['vis'], f'{k} visible at 1440')
                    e80.eq(b['radius'], '999px', f'{k} pill radius')
                    e80.eq(b['h'], 36, f'{k} height 36')
                    e80.ok(b['labelDisplay'] != 'none' and b['w'] > 60, f'{k} label visible at 1440 ({b["w"]})')
                e80.ok(S['btns']['uploadBtn']['alpha'] > 0.9, 'upload primary is solid fill')
                e80.ok(0.03 < S['btns']['newFolderBtn']['alpha'] < 0.12, f"new folder is tonal ({S['btns']['newFolderBtn']['alpha']})")
                for k in ['langBtn', 'themeBtn', 'themePickerBtn', 'helpBtn', 'e66NotifBtn', 'activityTopBtn', 'cmdBtn', 'railBtn', 'avatar']:
                    b = S['btns'][k]
                    e80.ok(b and b['vis'], f'{k} visible at 1440')
                e80.eq(S['btns']['themeBtn']['h'], 36, 'icon button 36px high')
                e80.eq(S['btns']['themeBtn']['w'], 36, 'icon button 36px round')
                e80.eq(S['btns']['themeBtn']['radius'], '999px', 'icon button circular')
                e80.eq(S['btns']['avatar']['w'], 34, 'avatar 34px')
                page.screenshot(path=str(SHOTS / 'e141-desktop-1440.png'))
            check('桌面 1440：62px 顶栏、胶囊搜索 36px/全圆角、tonal 胶囊按钮、主按钮实底、标题眉标完整、无重叠溢出', t_desktop_1440)

            # ── 3. 桌面侧栏：胶囊项 + aria-current 同步 ─────────────────
            def t_desktop_sidebar():
                S = page.evaluate(SHELL_JS)
                e80.eq(S['sidebar']['r']['w'], 252, 'sidebar 252px')
                e80.eq(S['sidebar']['borderRight'], '0px', 'sidebar no right border')
                e80.eq(S['sidebar']['sw'], S['sidebar']['cw'], 'sidebar no h-overflow')
                e80.ok(S['sidebarOverflow'] == [], f"no sidebar child beyond edges ({S['sidebarOverflow']})")
                e80.eq(S['brand']['borderBottom'], '0px', 'brand no bottom rule')
                e80.eq(S['brand']['sealRadius'], '11px', 'brand seal 11px radius')
                e80.eq(S['nav']['h'], '44px', 'nav pill 44px')
                e80.eq(S['nav']['radius'], '999px', 'nav pill full radius')
                e80.ok(0.06 < S['nav']['bgA'] < 0.11, f"selected nav ink 8% tonal alpha ({S['nav']['bgA']})")
                e80.eq(S['nav']['before'], 'none', 'selected nav no left bar pseudo')
                e80.eq(S['nav']['ml'], '10px', 'nav left inset 10px')
                e80.eq(S['nav']['mr'], '10px', 'nav right inset 10px')
                e80.ok(abs(S['nav']['r']['x'] - S['sidebar']['r']['x'] - 10) <= 0.6, 'nav starts 10px from sidebar edge')
                e80.ok(abs(S['nav']['r']['right'] - (S['sidebar']['r']['right'] - 10)) <= 0.6, 'nav ends 10px from sidebar edge')
                e80.ok(S['nav']['fw'] == '600', 'selected nav semibold')
                e80.eq(S['nav']['aria'], 'page', 'active nav aria-current=page')
                e80.eq(S['ariaSide'], ['files'], 'single sidebar aria-current')
                e80.ok('24px' in S['navTitle']['pad'], 'nav group title inset 24px: ' + S['navTitle']['pad'])
                e80.ok(S['storage']['borderTop'] == '0px' and S['storage']['radius'].startswith('20px 20px'), f"storage card rounded no border ({S['storage']['radius']})")
                e80.eq(S['storage']['pos'], 'sticky', 'storage sticky')
                e80.ok(abs(S['storage']['r']['bottom'] - 900) <= 1, f"storage flush bottom ({S['storage']['r']['bottom']})")
                e80.ok(S['storage']['bg'] not in ('rgba(0, 0, 0, 0)', 'transparent'), 'storage has opaque tonal fill')
                e80.ok(S['e141']['state']['nav']['current'] == 'page', '__E141.state.nav.current=page')
                page.screenshot(path=str(SHOTS / 'e141-desktop-1440-sidebar.png'))
                # 切换视图：aria-current 跟随
                page.locator('#sidebar .nav-item[data-view="recent"]').click(); page.wait_for_timeout(520)
                S2 = page.evaluate(SHELL_JS)
                e80.eq(S2['ariaSide'], ['recent'], 'aria-current follows view switch to recent')
                e80.eq(S2['nav']['aria'], 'page', 'recent nav active aria-current')
                e80.eq(S2['nav']['h'], '44px', 'recent nav still 44px pill')
                page.screenshot(path=str(SHOTS / 'e141-desktop-1440-recent.png'))
                page.locator('#sidebar .nav-item[data-view="files"]').click(); page.wait_for_timeout(520)
                e80.eq(page.evaluate(SHELL_JS)['ariaSide'], ['files'], 'aria-current back to files')
            check('桌面侧栏：252px 无右边框、44px 全圆胶囊 + 10px 内缩 + ink 8% 选中、无左红条、底部用量卡贴底、切视图 aria-current 同步', t_desktop_sidebar)
            ctx.close()

            # ── 4. 桌面 1024：紧凑不溢出 ───────────────────────────────
            ctx = new_ctx(1024, 768); page = ctx.new_page(); wire(page, '1024')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_tablet_1024():
                S = page.evaluate(SHELL_JS)
                e80.eq(S['docSW'], 1024, '1024 no doc overflow')
                e80.eq(S['topbar']['h'], 62, '1024 topbar still 62px')
                e80.eq(S['topbar']['sw'], S['topbar']['cw'], '1024 topbar fits')
                e80.ok(S['overlaps'] == [] and S['outOfBounds'] == [], f"1024 no overlap/oob ({S['overlaps']}/{S['outOfBounds']})")
                for k in ['newFolderBtn', 'newDocBtn', 'uploadFolderBtn']:
                    b = S['btns'][k]
                    e80.ok(b['vis'] and b['labelDisplay'] == 'none' and b['w'] == 36 and b['h'] == 36 and b['radius'] == '999px', f'1024 {k} collapses to 36px circle ({b["w"]}x{b["h"]})')
                e80.ok(S['btns']['uploadBtn']['vis'] and S['btns']['uploadBtn']['radius'] == '999px', '1024 upload button pill')
                e80.ok(S['btns']['helpBtn']['display'] == 'none', '1024 help hidden')
                e80.ok(S['search']['r']['w'] >= 128 and S['search']['h'] == '36px' and S['search']['radius'] == '999px', f"1024 search fits ({S['search']['r']['w']})")
                e80.ok(S['crumbs']['r']['w'] >= 56, '1024 crumbs retains width')
                e80.ok('ARCHIVE INDEX' in S['crumbs']['before'], '1024 eyebrow present')
                page.screenshot(path=str(SHOTS / 'e141-desktop-1024.png'))
            check('桌面 1024：顶栏 62px、三个新建/上传按钮收成 36px 圆钮、帮助收入、搜索 ≥128px 胶囊、无重叠溢出', t_tablet_1024)
            ctx.close()

            # ── 5. 手机 390：两行网格顶栏 ──────────────────────────────
            ctx = new_ctx(390, 844, mobile=True); page = ctx.new_page(); wire(page, 'mobile390')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_mobile_390():
                S = page.evaluate(SHELL_JS)
                e80.eq(S['docSW'], 390, 'mobile 390 no doc overflow')
                e80.ok(S['topbar']['h'] <= 114, f"mobile 390 topbar compact ≤114px (got {S['topbar']['h']})")
                e80.ok(S['topbar']['h'] < 120, 'mobile topbar shorter than 120px')
                e80.eq(S['topbar']['display'], 'grid', 'mobile topbar grid')
                e80.eq(S['topbar']['rows'], '44px 44px', 'mobile topbar two 44px rows')
                e80.eq(S['topbar']['sw'], S['topbar']['cw'], 'mobile topbar no h-overflow')
                e80.ok(S['overlaps'] == [] and S['outOfBounds'] == [], f"mobile topbar no overlap/oob ({S['overlaps']}/{S['outOfBounds']})")
                # 两行对齐
                kids = {k['id']: k for k in S['kids']}
                row1 = [kids[x] for x in ['menuBtn', 'crumbs', 'newFolderBtn', 'newDocBtn', 'uploadBtn', 'avatar'] if x in kids]
                row2 = [kids[x] for x in ['search', 'langBtn', 'e66NotifBtn', 'themePickerBtn'] if x in kids]
                e80.ok(len(row1) == 6, 'row1 has 6 visible items')
                e80.eq(len(row2), 4, 'row2 has 4 visible items (theme picker replaces legacy theme toggle)')
                e80.ok(not S['btns']['themeBtn']['vis'], 'legacy themeBtn hidden on mobile (theme picker is primary)')
                e80.ok(max(k['centerY'] for k in row1) - min(k['centerY'] for k in row1) <= 3, f"row1 vertically aligned ({[k['centerY'] for k in row1]})")
                e80.ok(max(k['centerY'] for k in row2) - min(k['centerY'] for k in row2) <= 3, f"row2 vertically aligned ({[k['centerY'] for k in row2]})")
                e80.ok(min(k['r']['y'] for k in row1) + row1[0]['r']['h'] < min(k['r']['y'] for k in row2), 'row2 sits below row1')
                for x in ['newFolderBtn', 'newDocBtn', 'uploadBtn']:
                    b = S['btns'][x]
                    e80.ok(b['vis'] and b['w'] == 44 and b['h'] == 44 and b['radius'] == '999px', f'mobile {x} 44px circle ({b["w"]}x{b["h"]})')
                for x in ['langBtn', 'themePickerBtn', 'e66NotifBtn']:
                    b = S['btns'][x]
                    e80.ok(b['vis'] and b['w'] == 44 and b['h'] == 44 and b['radius'] == '999px', f'mobile {x} 44px circle ({b["w"]}x{b["h"]})')
                    e80.ok(0.03 < b['alpha'] < 0.12, f'mobile {x} tonal circle ({b["alpha"]})')
                e80.eq(S['btns']['avatar']['w'], 44, 'mobile avatar 44px')
                e80.ok(S['search']['r']['w'] >= 120 and S['search']['h'] == '44px' and S['search']['radius'] == '999px', f"mobile search pill ≥120px ({S['search']['r']['w']}x{S['search']['h']})")
                e80.eq(S['search']['inputBorder'], '0px', 'mobile search input borderless')
                e80.ok(S['crumbs']['before'] == 'none', 'mobile eyebrow none')
                e80.ok(S['crumbs']['cur']['sw'] <= S['crumbs']['cur']['cw'] + 1 and S['crumbs']['cur']['w'] >= 40, 'mobile title fully visible ≥40px')
                # 顶栏下方工具区不重叠
                ty = page.evaluate("() => Math.round(document.querySelector('#toolbar').getBoundingClientRect().top)")
                e80.ok(ty >= S['topbar']['r']['bottom'] - 1, f'content starts below topbar ({ty} >= {S["topbar"]["r"]["bottom"]})')
                page.screenshot(path=str(SHOTS / 'e141-mobile-390.png'))
            check('手机 390：两行 44px 网格顶栏、总高 ≤114px、六项/四项逐行对齐、44px 圆钮、搜索胶囊、无重叠溢出、标题完整', t_mobile_390)

            # ── 6. 手机 390 英文：My files 不裁切 ──────────────────────
            def t_mobile_en():
                page.locator('#langBtn').click(); page.wait_for_timeout(560)
                S = page.evaluate(SHELL_JS)
                e80.eq(S['crumbs']['text'], 'My files', 'EN title My files')
                e80.ok(S['crumbs']['before'] == 'none', 'EN mobile eyebrow none')
                e80.ok(S['crumbs']['cur']['sw'] <= S['crumbs']['cur']['cw'] + 1 and S['crumbs']['cur']['w'] >= 40, f"EN title not clipped ({S['crumbs']['cur']})")
                e80.eq(S['topbar']['sw'], S['topbar']['cw'], 'EN topbar fits')
                e80.eq(S['topbar']['display'], 'grid', 'EN topbar still grid')
                e80.ok(S['overlaps'] == [] and S['outOfBounds'] == [], 'EN no overlap/oob')
                page.screenshot(path=str(SHOTS / 'e141-mobile-390-en.png'))
                page.locator('#langBtn').click(); page.wait_for_timeout(560)
                e80.eq(page.evaluate(SHELL_JS)['crumbs']['text'], '我的文件', 'back to zh')
            check('手机 390 英文：My files 完整不裁切、顶栏两行网格无溢出、切回中文', t_mobile_en)
            ctx.close()

            # ── 7. 手机 360 / 320：三档都不溢出，320 恢复新建按钮 ───────
            for w, h in [(360, 700), (320, 568)]:
                ctx = new_ctx(w, h, mobile=True); page = ctx.new_page(); wire(page, f'mobile{w}')
                page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
                def t_mobile_w(w=w):
                    S = page.evaluate(SHELL_JS)
                    e80.eq(S['docSW'], w, f'{w} no doc overflow')
                    e80.ok(S['topbar']['h'] <= 116, f'{w} topbar ≤116px ({S["topbar"]["h"]})')
                    e80.eq(S['topbar']['rows'], '44px 44px', f'{w} two 44px rows')
                    e80.eq(S['topbar']['sw'], S['topbar']['cw'], f'{w} topbar fits')
                    e80.ok(S['overlaps'] == [] and S['outOfBounds'] == [], f"{w} no overlap/oob ({S['overlaps']}/{S['outOfBounds']})")
                    e80.ok(S['btns']['newFolderBtn']['vis'] and S['btns']['newFolderBtn']['w'] == 44, f'{w} newFolderBtn visible 44px')
                    e80.ok(S['search']['r']['w'] >= 120, f'{w} search ≥120px ({S["search"]["r"]["w"]})')
                    e80.ok(S['crumbs']['cur']['sw'] <= S['crumbs']['cur']['cw'] + 1 and S['crumbs']['cur']['w'] >= 40, f'{w} title not clipped')
                    e80.ok(S['btns']['avatar']['r']['right'] <= w - 8, f'{w} avatar inside safe right')
                    if w == 320: page.screenshot(path=str(SHOTS / 'e141-mobile-320.png'))
                check(f'手机 {w}：两行 44px 顶栏 ≤116px、新建/文档/上传/头像 44px 齐全、搜索 ≥120px、无重叠溢出', t_mobile_w)
                ctx.close()

            # ── 8. 手机抽屉：悬浮圆角抽屉 + 胶囊导航 ───────────────────
            ctx = new_ctx(390, 844, mobile=True); page = ctx.new_page(); wire(page, 'drawer')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_drawer():
                page.locator('#menuBtn').click(); page.wait_for_timeout(560)
                S = page.evaluate(SHELL_JS)
                sb = S['sidebar']; e80.ok(nb := page.evaluate("() => document.body.classList.contains('nav-open')"), 'drawer open')
                e80.ok(abs(sb['r']['x'] - 8) <= 0.6 and abs(sb['r']['y'] - 8) <= 0.6, f"drawer inset 8px ({sb['r']})")
                e80.ok(abs(sb['r']['w'] - 320) <= 0.6 and abs(sb['r']['h'] - 828) <= 0.6, f"drawer 320x828 ({sb['r']})")
                e80.eq(sb['radius'], '24px', 'drawer radius 24px')
                e80.ok(sb['shadow'] not in ('none', ''), 'drawer floating shadow')
                e80.eq(sb['sw'], sb['cw'], 'drawer no h-overflow')
                e80.ok(S['sidebarOverflow'] == [], f"drawer no child overflow ({S['sidebarOverflow']})")
                e80.eq(S['nav']['h'], '44px', 'drawer nav 44px pill')
                e80.eq(S['nav']['radius'], '999px', 'drawer nav full-radius pill')
                e80.ok(S['nav']['r']['x'] >= sb['r']['x'] + 9 and S['nav']['r']['right'] <= sb['r']['right'] - 9, 'drawer nav 10px inset')
                e80.eq(S['storage']['pos'], 'static', 'drawer storage scrolls with nav (not sticky)')
                e80.ok(S['storage']['r']['y'] >= sb['r']['bottom'] - 1, f"drawer storage does not cover nav at open ({S['storage']['r']['y']} >= {sb['r']['bottom']})")
                page.evaluate("() => { const sb = document.getElementById('sidebar'); sb.scrollTop = sb.scrollHeight; }")
                page.wait_for_timeout(200)
                S_bottom = page.evaluate(SHELL_JS)
                e80.ok(abs(S_bottom['storage']['r']['bottom'] - sb['r']['bottom']) <= 1.5, f"storage flush drawer bottom after scroll ({S_bottom['storage']['r']['bottom']} vs {sb['r']['bottom']})")
                e80.ok(abs(S_bottom['storage']['r']['right'] - sb['r']['right']) <= 1.5, 'storage card spans drawer width')
                e80.ok(S['nav']['aria'] == 'page', 'drawer active nav aria-current')
                page.screenshot(path=str(SHOTS / 'e141-mobile-390-drawer.png'))
                # 点最近使用：抽屉关闭、aria 跟随
                page.locator('#sidebar .nav-item[data-view="recent"]').click(); page.wait_for_timeout(620)
                e80.ok(not page.evaluate("() => document.body.classList.contains('nav-open')"), 'drawer closes after nav click')
                S2 = page.evaluate(SHELL_JS)
                e80.eq(S2['ariaSide'], ['recent'], 'recent aria-current after drawer nav')
                e80.ok(S2['sidebar']['r']['x'] < -200, f"closed drawer fully offscreen ({S2['sidebar']['r']['x']})")
                e80.ok('ARIA' not in S2['sidebar']['transform'] and S2['sidebar']['transform'] != 'none', 'closed drawer translated')
                # 320 抽屉宽度 264
                ctx2 = new_ctx(320, 568, mobile=True); p2 = ctx2.new_page(); wire(p2, 'drawer320')
                p2.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(p2)
                p2.locator('#menuBtn').click(); p2.wait_for_timeout(560)
                S3 = p2.evaluate(SHELL_JS); sb3 = S3['sidebar']
                e80.ok(abs(sb3['r']['w'] - 264) <= 0.6, f"320 drawer width 264 ({sb3['r']['w']})")
                e80.eq(sb3['radius'], '24px', '320 drawer radius 24')
                e80.eq(sb3['sw'], sb3['cw'], '320 drawer no h-overflow')
                e80.ok(S3['nav']['r']['right'] <= sb3['r']['right'] - 9, '320 drawer nav inset')
                p2.screenshot(path=str(SHOTS / 'e141-mobile-320-drawer.png'))
                ctx2.close()
            check('手机抽屉：inset 8px / 320px 宽 / 24px 圆角浮层 / 阴影、44px 胶囊项 10px 内缩、用量卡贴抽屉底、点导航收起并同步 aria-current、320 宽 264px 不溢出', t_drawer)

            # ── 9. 手机底栏：胶囊选中块 48×28 ──────────────────────────
            def t_tabbar():
                S = page.evaluate(SHELL_JS)
                t = S['tabbar']; on = S['tabOn']
                e80.ok(t is not None and t['display'] != 'none', 'tabbar visible')
                e80.ok(t['h'] <= 64, f"tabbar compact ≤64px ({t['h']})")
                e80.eq(t['borderTop'], '0px', 'tabbar no border-top')
                e80.ok(t['shadow'] not in ('none', ''), 'tabbar top shadow')
                e80.ok(0 < t['bgA'] < 1, f"tabbar translucent bg ({t['bgA']})")
                e80.ok(abs(t['r']['bottom'] - 844) <= 0.6 and t['r']['w'] == 390, 'tabbar pinned bottom full width')
                e80.eq(t['onCount'], 1, 'single active tab')
                e80.eq(on['tab'], 'recent', 'recent tab active after drawer nav')
                e80.eq(on['bgA'], 0, 'active tab no block background')
                e80.eq(on['radius'], '16px', 'tab button radius 16px')
                e80.eq(on['h'], '52px', 'tab button 52px min-height')
                e80.eq(on['fw'], '600', 'active tab semibold')
                e80.ok(on['beforeContent'] == '""', 'tab indicator present')
                e80.eq(on['beforeW'], '48px', 'tab indicator 48px wide')
                e80.eq(on['beforeH'], '28px', 'tab indicator 28px high')
                e80.eq(on['beforeRadius'], '999px', 'tab indicator pill')
                e80.ok(0.06 < on['beforeA'] < 0.11, f"tab indicator ink 8% alpha ({on['beforeA']})")
                e80.ok(on['beforeTop'] == '5px', 'tab indicator top 5px')
                e80.ok(abs(float(str(on['beforeLeft']).replace('px','')) - on['r']['w'] / 2) <= 1.0 and str(on['beforeTranslate']).startswith('-50%'), f"indicator left 50% + translate -50% ({on['beforeLeft']} / {on['beforeTranslate']} / btn {on['r']['w']})")
                cx = on['r']['x'] + on['r']['w'] / 2; ic = page.evaluate("() => { const b=document.querySelector('.tabbar button.is-on svg').getBoundingClientRect(); return b.x + b.width/2; }")
                e80.ok(abs(cx - ic) <= 1.2, f"indicator centered on icon ({cx} vs {ic})")
                e80.ok(S['tabBeforeInactive']['a'] == 0, 'inactive tab has no indicator fill')
                e80.ok(on['aria'] == 'page', 'active tab aria-current=page')
                e80.ok(on['color'] != on['iconColor'], 'active icon uses seal-text accent')
                page.screenshot(path=str(SHOTS / 'e141-mobile-390-tabbar-recent.png'))
                page.locator('#tabbar [data-tab="files"]').click(); page.wait_for_timeout(560)
                S2 = page.evaluate(SHELL_JS)
                e80.eq(S2['tabOn']['tab'], 'files', 'files tab active after click')
                e80.eq(S2['tabOn']['beforeW'], '48px', 'new active tab pill 48px')
                e80.ok(S2['tabOn']['beforeA'] > 0.06, 'new active tab pill filled')
                e80.eq(S2['ariaSide'], ['files'], 'sidebar aria-current synced to files')
            check('手机底栏：无边框细顶影、无整块选中底、48×28px 圆角胶囊指示块居中图标、仅选中项填充、切页指示块与 aria-current 跟随', t_tabbar)
            ctx.close()

            # ── 10. 六主题回归 ────────────────────────────────────────
            ctx = new_ctx(1440, 900); page = ctx.new_page(); wire(page, 'themes')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_themes():
                for th in THEMES:
                    page.evaluate("t => window.__E139.setTheme(t)", th); page.wait_for_timeout(560)
                    S = page.evaluate(SHELL_JS)
                    e80.eq(S['nav']['radius'], '999px', f'{th} nav pill radius')
                    e80.ok(0.06 < S['nav']['bgA'] < 0.11, f"{th} selected nav ink 8% alpha ({S['nav']['bgA']})")
                    e80.ok(0.03 < S['search']['bgA'] < 0.12, f"{th} search tonal alpha ({S['search']['bgA']})")
                    e80.ok(S['btns']['uploadBtn']['alpha'] > 0.9 and S['btns']['newFolderBtn']['bg'] != S['btns']['uploadBtn']['bg'], f'{th} upload solid vs ghost tonal differ')
                    e80.ok(S['topbar']['sw'] == S['topbar']['cw'], f'{th} topbar fits')
                    if th == 'dark':
                        page.screenshot(path=str(SHOTS / 'e141-desktop-1440-dark.png'))
                page.evaluate("() => window.__E139.setTheme('light')"); page.wait_for_timeout(560)
                e80.ok(not any('console' in e or 'pageerror' in e for e in errors), 'no runtime errors in themes')
            check('六主题（light/dark/celadon/cyanotype/autumn/rosewood）：侧栏胶囊、8% 选中、搜索 tonal、上传实底/新建 tonal 均保持、无报错', t_themes)

            # ── 11. 降级动效 ──────────────────────────────────────────
            def t_reduced():
                page.evaluate("() => { document.documentElement.dataset.anim = 'off'; }"); page.wait_for_timeout(60)
                d = page.evaluate("""() => { const n=document.querySelector('#sidebar .nav-item.is-active'); return {navTd:getComputedStyle(n).transitionDuration, navScale:getComputedStyle(n).scale}; }""")
                e80.ok(d['navTd'] == '0s', f"anim off: nav transition none ({d['navTd']})")
                page.evaluate("() => { delete document.documentElement.dataset.anim; }")
            check('降级：data-anim=off 时导航胶囊过渡关闭', t_reduced)
            ctx.close()

            ctx = new_ctx(390, 844, mobile=True, reduced=True); page = ctx.new_page(); wire(page, 'reduced')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)
            def t_reduced_mobile():
                d = page.evaluate("""() => { const n=document.querySelector('#sidebar .nav-item.is-active'); const t=document.querySelector('.tabbar button::before'); const b=document.querySelector('.tabbar button.is-on'); return {navTd:getComputedStyle(n).transitionDuration, tabTd:getComputedStyle(b,'::before').transitionDuration, tabR:getComputedStyle(b,'::before').borderRadius}; }""")
                e80.eq(d['navTd'], '0s', 'reduced-motion: nav transition off')
                e80.eq(d['tabTd'], '0s', 'reduced-motion: tab indicator transition off')
                e80.eq(d['tabR'], '999px', 'reduced-motion: static indicator still pill')
            check('降级：prefers-reduced-motion 下导航与底栏指示块不做过渡，静态胶囊保留', t_reduced_mobile)
            ctx.close()

            # ── 12. 0 runtime error ────────────────────────────────────
            def t_errors():
                e80.ok(errors == [], 'runtime errors: ' + str(errors[:5]))
            check('全程 0 pageerror / 0 console error', t_errors)

    finally:
        srv.stop()
    passed = sum(1 for _, ok, _ in results if ok)
    print('\nE141 导航壳验收：%d/%d 通过' % (passed, len(results)))
    if passed != len(results):
        raise SystemExit(1)

if __name__ == '__main__':
    main()
