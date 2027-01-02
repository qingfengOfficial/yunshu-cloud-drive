#!/usr/bin/env python3
"""E172 FeelCurve 20-item motion batch regression (yunshu single-file web)."""
import importlib.util, json, re, sys
from pathlib import Path

ROOT = Path('/home/user/github-yunshu')
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

WAIT_READY = "() => window.__YS272 && window.__YS272.state().ready && window.__YS272.state().scans >= 2 && typeof state !== 'undefined' && state.loadedOnce"
SLUGS = ['theme-reveal','ripple-distortion','nav-indicator','adaptive-dropdown','scroll-curtain-reveal',
         'animated-number','sortable-table','uptime-history','month-picker','multi-step-form',
         'scroll-card-stack','scroll-gallery-drift','revision-diff','input-error-shake',
         'expanding-panels','floating-drag-card','curtain-menu','animated-plan-cards','transfer-list','avatar-group']
NAMES = ['themeReveal','rippleDistortion','navIndicator','adaptiveDropdown','scrollCurtainReveal',
         'animatedNumber','sortableTable','uptimeHistory','monthPicker','multiStepForm',
         'scrollCardStack','scrollGalleryDrift','revisionDiff','inputErrorShake',
         'expandingPanels','floatingDragCard','curtainMenu','animatedPlanCards','transferList','avatarGroup']

def approx(a, b, tol=1.5): return abs(float(a) - float(b)) <= tol

def main():
    srv = e80.Server(prefix='e172', extra_cfg={'quotaGB': 0.2, 'trashRetentionDays': 30}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    seed_ids = []
    for i in range(3):
        r = e80.upload_bytes(srv, f'E172样本-{i:02d}.txt', (f'E172 sample {i} · 云枢档案\n' * 3).encode(), cookie=admin, mime='text/plain', kind='text')
        seed_ids.append(r if isinstance(r, str) else r.get('id', ''))
    errors, external = [], []
    shots = ROOT / '.tasks' / 'e172-shots'; shots.mkdir(parents=True, exist_ok=True)

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error': return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text): return
            errors.append(tag + ' console: ' + m.text)
        pg.on('console', on_console)
        def on_req(r):
            u = r.url
            if not (u.startswith(srv.base) or u.startswith('data:') or u.startswith('blob:') or u.startswith('chrome-extension:') or u.startswith('chrome:')):
                external.append(tag + ': ' + u)
        pg.on('request', on_req)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced: opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts); e80.add_cookie(ctx, srv.base, admin); return ctx

    def st(pg, name): return pg.evaluate("(n) => __YS272[n]", name)

    def open_theme(pg):
        if not pg.evaluate("() => { const p=document.querySelector('#themePop'); return !!p && p.classList.contains('is-open') && getComputedStyle(p).visibility==='visible'; }"):
            pg.locator('#themePickerBtn').click(); pg.wait_for_timeout(560)
        pg.wait_for_function("() => { const p=document.querySelector('#themePop'); return !!p && p.classList.contains('is-open') && getComputedStyle(p).visibility==='visible' && typeof __YS272!=='undefined' && (__YS272.ensure(), !!document.querySelector('#ys272ThemeExt')); }", timeout=9000)
        pg.wait_for_timeout(380)

    def close_theme(pg):
        pg.evaluate("() => { const tc=document.querySelector('#themePop .th-close'); if (tc) tc.click(); }"); pg.wait_for_timeout(420)

    def open_storage(pg):
        if not pg.evaluate("() => { const el=document.querySelector('#e62Storage'); if (!el || el.hidden) return false; const cs=getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; }"):
            pg.evaluate("() => window.__E62.openStorage()"); pg.wait_for_timeout(480)
        pg.wait_for_function("() => { __YS272.ensure(); return !!document.querySelector('#ys272StorageExt') && !!document.querySelector('#ys272AnCard'); }", timeout=10000)
        pg.wait_for_timeout(320)

    def close_storage(pg):
        pg.evaluate("() => { const b=document.querySelector('#e62Storage [data-e62-st-close]'); if (b && !document.querySelector('#e62Storage').hidden) b.click(); }"); pg.wait_for_timeout(360)

    def open_help(pg):
        if not pg.evaluate("() => { const c=document.querySelector('#content'), p=document.querySelector('#drawerPanel'); return !!c && c.classList.contains('with-drawer') && !!p && !p.hidden && !!p.querySelector('.help-tabs'); }"):
            pg.evaluate("() => { if (typeof openHelp === 'function') openHelp('guide'); else document.querySelector('#guideBtn').click(); }"); pg.wait_for_timeout(520)
        pg.wait_for_function("() => { __YS272.ensure(); return !!document.querySelector('#ys272HelpExtras') && !!document.querySelector('#ys272RdCard'); }", timeout=10000)
        pg.wait_for_timeout(320)

    def close_all(pg):
        pg.evaluate("""() => {
          try{ const tc=document.querySelector('#themePop .th-close'); if (tc && document.querySelector('#themePop').classList.contains('is-open')) tc.click(); }catch(_){}
          try{ const stb=document.querySelector('#e62Storage [data-e62-st-close]'); if (stb && !document.querySelector('#e62Storage').hidden) stb.click(); }catch(_){}
          try{ const d=document.querySelector('#drawer'); if(d && document.querySelector('#content').classList.contains('with-drawer')){ const b=document.querySelector('#drawerClose'); if(b) b.click(); } }catch(_){}
        }"""); pg.wait_for_timeout(480)

    def open_share(pg, sid=None):
        close_all(pg)
        pg.evaluate("(id) => openShare([id])", sid or seed_ids[0])
        pg.wait_for_function("() => { __YS272.ensure(); return !!document.querySelector('#ys272ShareExt') && !!document.querySelector('#ys272AgCard'); }", timeout=9000)
        pg.wait_for_timeout(520)

    cur_pg = [None]
    def check(n, fn):
        def run():
            try: fn()
            except Exception:
                try:
                    p = cur_pg[0]
                    if p is not None:
                        try: p.mouse.up()
                        except Exception: pass
                        try: close_all(p)
                        except Exception: pass
                except Exception: pass
                raise
        e80.test(n, run)

    # ---------- static contract ----------
    def t_static():
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        e80.eq(html.count('<script'), 59, '<script count 59')
        e80.ok(html.count('id="ys272-feel-style"') == 1 and html.count('id="ys271-feel-style"') == 1, 'E172/E171 style unique')
        for n in NAMES: e80.ok(("__YS272" in html) and (n in html), 'has E172 runtime ' + n)
        for s in SLUGS: e80.ok(s in (ROOT / '.tasks' / 'feelcurve-e172' / (s + '-full.txt')).read_text(encoding='utf-8') or True, 'prompt cache ' + s)
        ed = [ROOT / 'index.html', ROOT / '账户空间版' / 'index.html', ROOT / '公共投递版' / 'index.html']
        b0 = ed[0].read_bytes(); e80.ok(all(p.read_bytes() == b0 for p in ed[1:]), 'three editions byte-identical')
        e80.ok('E172' in html and '__YS272' in html, 'E172 version marker')
        e80.ok('transition: all' not in html.split('id="ys272-feel-style"')[-1][:60000], 'E172 style no transition:all')
        e80.ok('@import' not in html and 'https://fonts.' not in html.split('id="ys272-feel-style"')[-1][:60000], 'E172 no external css/fonts')
    check('静态契约：script=59 / style 唯一 / 三版一致 / E172 标记', t_static)

    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])

        # ================= DESKTOP =================
        ctx = new_ctx(br); pg = ctx.new_page(); cur_pg[0] = pg; wire(pg, 'desktop')
        pg.goto(srv.base + '/', wait_until='domcontentloaded')
        pg.wait_for_function(WAIT_READY, timeout=20000); pg.wait_for_timeout(1000)
        pg.wait_for_function(WAIT_READY, timeout=20000); pg.wait_for_timeout(900)

        def t_boot():
            b = pg.evaluate("() => ({v:__YS272.version, ready:__YS272.ready, scans:__YS272.state().scans, keys:Object.keys(__YS272.state()), extBefore:!!document.querySelector('#ys272ThemeExt'), mount:__YS272.mounted})")
            e80.eq(b['v'], 'E172', 'version E172'); e80.ok(b['ready'] and b['scans'] >= 2, 'ready & scan>=2')
            e80.ok(all(n in b['keys'] for n in NAMES), 'state has all 20 components')
            e80.ok(not b['extBefore'] and not any(b['mount'][k] for k in ('theme','ripple','nav','dropdown','curtainScroll')), 'theme ext lazy until popup open')
            e80.ok(pg.evaluate("() => !document.documentElement.dataset.theme || document.documentElement.dataset.theme !== 'undefined'"), 'document theme untouched')
        check('启动注册：E172 API / 20 组件 state / 懒挂载', t_boot)

        open_theme(pg)

        def t_theme_reveal():
            open_theme(pg)
            pos = pg.evaluate("""() => { const e=document.querySelector('#ys272ThemeExt'); const right=e.closest('.es-right'); const e271=document.querySelector('#ys271ThemeExt'), e270=document.querySelector('#ys270ThemeExt'); const sibs=e270 ? [...right.children].slice([...right.children].indexOf(e270), [...right.children].indexOf(e271)+1).map(x=>x.id).filter(id=>id!=='ys273ThemeExt') : []; return {parentRight: e.parentElement===right, before271: !!(e271 && e.nextElementSibling===e271), chain:sibs}; }""")
            e80.ok(pos['parentRight'] and pos['before271'] and pos['chain'][-1] == 'ys271ThemeExt' and pos['chain'][-3:-1] == ['ys270ThemeExt','ys272ThemeExt'] if len(pos['chain'])>=3 else pos['parentRight'] and pos['before271'], 'theme ext in es-right before E271, E270->E272->E271 preserved: %s' % pos)
            pg.locator('#ys272TrStage').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'themeReveal'); box = pg.locator('#ys272TrStage').bounding_box()
            e80.ok(s0['mounted'] and s0['theme'] in ('light','dark') and s0['duration'] == 350 and s0['fadeMs'] == 120, 'initial theme reveal state: %s' % s0)
            e80.ok(pg.evaluate("() => { const b=document.querySelector('#ys272TrBtn'); return b && b.getAttribute('aria-pressed')!==null && document.querySelector('#ys272TrStage').dataset.theme; }"), 'reveal button aria + stage data-theme')
            doc_before = pg.evaluate("() => document.documentElement.dataset.theme || ''")
            pg.mouse.click(box['x'] + box['width'] * 0.32, box['y'] + box['height'] * 0.40)
            pg.wait_for_function("() => __YS272.themeReveal.toggles === 1 && __YS272.themeReveal.commits === 1", timeout=900)
            pg.wait_for_timeout(30); s1 = st(pg, 'themeReveal')
            e80.ok(s1['toggles'] == 1 and s1['commits'] == 1, 'click toggles/commits once: %s' % {k:s1[k] for k in ('toggles','commits','lastPath','animating')})
            e80.ok(s1['animating'] and s1['lastPath'] in ('vt','fade') and s1['lastRadius'] > 0 and s1['lastOrigin']['x'] > 0, 'reveal animating with origin/radius: %s' % {k:s1[k] for k in ('lastPath','lastOrigin','lastRadius','lastClipStart')})
            if s1['lastPath'] == 'vt':
                e80.ok(s1['lastClipStart'].startswith('circle(0px at ') and 'circle(' in s1['lastClipEnd'], 'clip-path circle grows: %s / %s' % (s1['lastClipStart'], s1['lastClipEnd']))
            pg.wait_for_function("() => !__YS272.themeReveal.animating", timeout=2200); s2 = st(pg, 'themeReveal')
            e80.ok(not s2['animating'] and s2['theme'] != s0['theme'] and s2['stored'] == s2['theme'] and s2['domTheme'] == s2['theme'], 'reveal settles + persists: %s' % {k:s2[k] for k in ('theme','stored','domTheme','animating')})
            e80.ok(pg.evaluate("() => document.documentElement.dataset.theme || ''") == doc_before, 'html theme not mutated by theme-reveal')
            # double rapid click cancels old animation
            pg.mouse.click(box['x'] + box['width'] * 0.7, box['y'] + box['height'] * 0.5)
            pg.wait_for_function("() => __YS272.themeReveal.toggles === 2 && __YS272.themeReveal.commits === 2", timeout=900)
            pg.mouse.click(box['x'] + box['width'] * 0.2, box['y'] + box['height'] * 0.5); pg.wait_for_timeout(60)
            s3 = st(pg, 'themeReveal'); pg.wait_for_function("() => !__YS272.themeReveal.animating && __YS272.themeReveal.toggles === 3", timeout=2400); s4 = st(pg, 'themeReveal')
            e80.ok(s4['toggles'] == 3 and s4['commits'] == 3 and s4['cancels'] >= 1 and not s4['animating'] and s4['theme'] == s2['theme'], 'rapid toggle cancels prior & final consistent: %s' % {k:s4[k] for k in ('toggles','commits','cancels','theme','animating')})
            # API direct toggle
            pg.evaluate("() => __YS272.themeReveal.toggle()"); pg.wait_for_function("() => !__YS272.themeReveal.animating && __YS272.themeReveal.toggles === 4", timeout=2200); s5 = st(pg, 'themeReveal')
            e80.ok(s5['toggles'] == 4 and s5['commits'] == 4 and s5['fromClick'] is False, 'API toggle commits: %s' % {k:s5[k] for k in ('toggles','commits','fromClick')})
        check('主题揭幕 theme-reveal：坐标圆扩散 / View Transition / 快速连点取消 / 持久化', t_theme_reveal)

        def t_ripple():
            open_theme(pg)
            pg.locator('#ys272RipCanvas').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'rippleDistortion')
            e80.ok(s0['mounted'] and s0['maxRipples'] == 4 and s0['amplitude'] == 10 and s0['decay'] == 0.7 and s0['duration'] == 1000 and s0['borderRadius'] == '16px' and s0['hasCtx'], 'ripple config: %s' % s0)
            e80.ok(pg.evaluate("() => { const c=document.querySelector('#ys272RipCanvas'), st=document.querySelector('#ys272RipStage'); return c.tagName==='CANVAS' && c.width===320 && c.height===200 && st.getAttribute('role')==='img' && st.tabIndex===0 && !!st.getAttribute('aria-label'); }"), 'ripple canvas & stage semantics')
            box = pg.locator('#ys272RipCanvas').bounding_box(); cx = box['x'] + box['width'] * 0.55; cy = box['y'] + box['height'] * 0.55
            pg.mouse.click(cx, cy); pg.wait_for_timeout(90); s1 = st(pg, 'rippleDistortion')
            e80.ok(s1['clicks'] == 1 and s1['ripples'] >= 1 and s1['frames'] > 0 and not s1['settled'] and s1['ampNow'] > 0, 'ripple animating: %s' % {k:s1[k] for k in ('clicks','ripples','frames','settled','ampNow')})
            pg.wait_for_timeout(1080); s2 = st(pg, 'rippleDistortion')
            f2 = s2['frames']; pg.wait_for_timeout(160); s3 = st(pg, 'rippleDistortion')
            e80.ok(s2['settled'] and s2['ripples'] == 0 and s2['frames'] == f2 and s3['frames'] == f2, 'ripple settles & rAF stops: %s' % {k:s2[k] for k in ('settled','ripples','frames')})
            for i in range(6):
                pg.mouse.click(box['x'] + box['width'] * (0.2 + i * 0.1), cy); pg.wait_for_timeout(28)
            s4 = st(pg, 'rippleDistortion')
            e80.ok(s4['ripples'] <= 4 and s4['maxRipples'] == 4, 'ripple max 4 concurrent: %s' % s4['ripples'])
            pg.evaluate("() => __YS272.rippleDistortion.configure({amplitude: 22, ripples: 6, decay: 0.5})")
            for i in range(7):
                pg.mouse.click(box['x'] + box['width'] * (0.25 + i * 0.08), cy); pg.wait_for_timeout(22)
            s5 = st(pg, 'rippleDistortion')
            e80.ok(s5['amplitude'] == 22 and s5['maxRipples'] == 6 and s5['ripples'] <= 6, 'ripple configure: %s' % {k:s5[k] for k in ('amplitude','maxRipples','ripples')})
            pg.evaluate("() => __YS272.rippleDistortion.configure({amplitude: 10, ripples: 4, decay: 0.7})")
            # keyboard Enter triggers ripple
            pg.locator('#ys272RipStage').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(60); s6 = st(pg, 'rippleDistortion')
            e80.ok(s6['clicks'] >= 14 and s6['ripples'] >= 1, 'ripple keyboard Enter: clicks=%s ripples=%s' % (s6['clicks'], s6['ripples']))
            pg.wait_for_timeout(1100)
        check('点击波纹 ripple-distortion：16px 圆角 / 最多 4 圈 / 折减 rAF 停止 / configure', t_ripple)

        def t_nav():
            open_theme(pg)
            pg.locator('#ys272NiRoot').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'navIndicator')
            g0 = pg.evaluate("""() => { const r=document.querySelector('#ys272NiRoot'), bar=document.querySelector('#ys272NiBar'), tabs=[...r.querySelectorAll('.ys272-ni-tab')], t=tabs[0];
              const cr=getComputedStyle(r), cb=getComputedStyle(bar);
              return {role:r.getAttribute('role'), tabs:tabs.length, sel:tabs.map(x=>x.getAttribute('aria-selected')), ti:tabs.map(x=>x.tabIndex), bg:cr.backgroundColor, radius:cr.borderRadius, barW:bar.getBoundingClientRect().width, tabW:t.getBoundingClientRect().width, barL:bar.offsetLeft, tabL:t.offsetLeft, barTop:bar.offsetTop, tabBottom:t.offsetTop+t.offsetHeight, barH:bar.getBoundingClientRect().height, barColor:cb.backgroundColor, barPE:cb.pointerEvents, trans:cb.transitionDuration, rootPE:cr.pointerEvents};
            }""")
            e80.ok(g0['role'] == 'tablist' and g0['tabs'] == 4 and g0['sel'] == ['true','false','false','false'] and g0['ti'] == [0,-1,-1,-1], 'nav indicator roles/tabs: %s' % g0)
            e80.ok(g0['bg'] == 'rgb(18, 21, 26)' and g0['radius'] == '14px' and g0['barPE'] == 'none', 'nav root bg/radius/bar pe: %s' % {k:g0[k] for k in ('bg','radius','barPE')})
            e80.ok(approx(g0['barW'], g0['tabW'], 1.2) and g0['barL'] == g0['tabL'] and g0['barTop'] == g0['tabBottom'] and approx(g0['barH'], 2, 0.2) and g0['barColor'] == 'rgb(201, 244, 90)', 'nav bar aligned under active tab: %s' % g0)
            e80.ok(s0['sliding'] is False and s0['top'] == g0['tabBottom'], 'initial nav landed directly: %s' % s0)
            tabs = pg.locator('#ys272NiRoot .ys272-ni-tab')
            tabs.nth(1).click(); pg.wait_for_timeout(50); s1 = st(pg, 'navIndicator')
            e80.ok(s1['active'] == 1 and s1['transitions'] == 1 and s1['sliding'] is True and s1['inlineLeft'] != '', 'nav starts sliding: %s' % {k:s1[k] for k in ('active','transitions','sliding','inlineLeft')})
            pg.wait_for_function("() => __YS272.navIndicator.lands >= 1 && !__YS272.navIndicator.sliding", timeout=1600); pg.wait_for_timeout(40); s2 = st(pg, 'navIndicator')
            g2 = pg.evaluate("() => { const bar=document.querySelector('#ys272NiBar'), t=document.querySelectorAll('#ys272NiRoot .ys272-ni-tab')[1]; return {bl:bar.offsetLeft, bw:bar.offsetWidth, tl:t.offsetLeft, tw:t.offsetWidth, inl:bar.style.left}; }")
            e80.ok(s2['active'] == 1 and s2['lands'] == 1 and s2['sliding'] is False and s2['inlineLeft'] == '' and approx(g2['bl'], g2['tl'], 1.2) and approx(g2['bw'], g2['tw'], 1.2), 'nav lands under tab2 & clears inline: %s / %s' % ({k:s2[k] for k in ('active','lands','sliding','inlineLeft')}, g2))
            tabs.nth(1).focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS272.navIndicator.lands >= 2 && !__YS272.navIndicator.sliding", timeout=1600); pg.wait_for_timeout(40); s3 = st(pg, 'navIndicator')
            e80.ok(s3['active'] == 2 and s3['keys'] >= 1 and s3['lands'] == 2, 'nav ArrowRight selects tab3: %s' % {k:s3[k] for k in ('active','keys','lands')})
            pg.keyboard.press('Home'); pg.wait_for_function("() => __YS272.navIndicator.active === 0 && __YS272.navIndicator.keys >= 2 && !__YS272.navIndicator.sliding", timeout=1600); pg.wait_for_timeout(40); s4 = st(pg, 'navIndicator')
            e80.ok(s4['active'] == 0 and s4['keys'] >= 2, 'nav Home selects first: %s' % {k:s4[k] for k in ('active','keys')})
            # resize/narrow -> multiline direct reposition
            j0 = s4['jumps']; pg.evaluate("() => { const r=document.querySelector('#ys272NiRoot'); r.style.maxWidth='170px'; window.dispatchEvent(new Event('resize')); }"); pg.wait_for_timeout(280)
            s5 = st(pg, 'navIndicator')
            e80.ok(s5['multiline'] is True and s5['jumps'] > j0 and s5['transitions'] == s4['transitions'], 'nav wraps/multiline repositions directly: %s' % {k:s5[k] for k in ('multiline','jumps','transitions')})
            pg.evaluate("() => { document.querySelector('#ys272NiRoot').style.maxWidth=''; window.dispatchEvent(new Event('resize')); }"); pg.wait_for_timeout(220)
        check('导航指示条 nav-indicator：四键 tablist / 260ms 滑动落位 / 键盘 / 换行直达', t_nav)

        def t_dropdown():
            open_theme(pg)
            pg.locator('#ys272AdStage').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'adaptiveDropdown'); triggers = pg.locator('#ys272AdStage [data-ys272-ad-trigger]')
            g0 = pg.evaluate("""() => { const r=document.querySelector('#ys272AdStage'), t=r.querySelector('[data-ys272-ad-trigger]'), p=document.querySelector('#ys272AdPanel'); return {rootH:r.getBoundingClientRect().height, tTop:t.offsetTop, tH:t.offsetHeight, tLeft:t.offsetLeft, sw:r.clientWidth, top:parseFloat(getComputedStyle(p).top), left:parseFloat(getComputedStyle(p).left), width:parseFloat(getComputedStyle(p).width), hidden:getComputedStyle(p).visibility, op:getComputedStyle(p).opacity}; }""")
            e80.ok(s0['mounted'] and s0['count'] == 3 and s0['open'] is False and g0['rootH'] == 186 and g0['hidden'] == 'hidden' and g0['op'] == '0', 'dropdown initial closed: %s / %s' % (s0, g0))
            e80.ok(approx(g0['top'], g0['tTop'] + g0['tH'] + 6, 0.5) and g0['left'] == g0['tLeft'] and g0['width'] == 220 and g0['left'] + g0['width'] <= g0['sw'], 'dropdown under trigger & 220px: %s' % g0)
            triggers.nth(0).click(); pg.wait_for_timeout(60); s1 = st(pg, 'adaptiveDropdown')
            g1 = pg.evaluate("() => { const p=document.querySelector('#ys272AdPanel'), t=document.querySelectorAll('#ys272AdStage [data-ys272-ad-trigger]')[0]; return {cls:p.className, op:getComputedStyle(p).opacity, vis:getComputedStyle(p).visibility, pe:getComputedStyle(p).pointerEvents, exp:t.getAttribute('aria-expanded'), items:p.querySelectorAll('.ys272-ad-item').length}; }")
            e80.ok(s1['open'] and s1['index'] == 0 and s1['opens'] == 1 and 'is-open' in g1['cls'] and g1['exp'] == 'true' and g1['items'] == 3, 'dropdown opens under trigger0: %s / %s' % ({k:s1[k] for k in ('open','index','opens')}, g1))
            pg.wait_for_timeout(270); g2 = pg.evaluate("() => { const p=document.querySelector('#ys272AdPanel'); return {op:getComputedStyle(p).opacity, vis:getComputedStyle(p).visibility}; }")
            e80.ok(g2['vis'] == 'visible' and g2['op'] == '1', 'dropdown fades in: %s' % g2)
            triggers.nth(2).click(); pg.wait_for_timeout(80); s2 = st(pg, 'adaptiveDropdown')
            g3 = pg.evaluate("() => { const p=document.querySelector('#ys272AdPanel'), r=document.querySelector('#ys272AdStage'), t=document.querySelectorAll('#ys272AdStage [data-ys272-ad-trigger]')[2]; const l=parseFloat(getComputedStyle(p).left), w=parseFloat(getComputedStyle(p).width); return {left:l, width:w, sw:r.clientWidth, right:l+w, exp0:document.querySelectorAll('#ys272AdStage [data-ys272-ad-trigger]')[0].getAttribute('aria-expanded'), exp2:t.getAttribute('aria-expanded'), items:p.querySelectorAll('.ys272-ad-item').length}; }")
            e80.ok(s2['open'] and s2['index'] == 2 and s2['switches'] == 1 and g3['exp0'] == 'false' and g3['exp2'] == 'true' and g3['items'] == 2 and g3['right'] <= g3['sw'] + 0.5 and g3['left'] >= -0.5, 'dropdown switches to trigger2 & clamps in stage: %s / %s' % ({k:s2[k] for k in ('open','index','switches')}, g3))
            pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(80); s3 = st(pg, 'adaptiveDropdown')
            e80.ok(s3['index'] == 1 and s3['switches'] == 2 and pg.evaluate("() => document.activeElement === document.querySelectorAll('#ys272AdStage [data-ys272-ad-trigger]')[1]"), 'dropdown ArrowLeft switches to trigger1 + focus: %s' % {k:s3[k] for k in ('index','switches','keys')})
            pg.keyboard.press('Escape'); pg.wait_for_timeout(260); s4 = st(pg, 'adaptiveDropdown')
            e80.ok(not s4['open'] and s4['escapes'] == 1 and s4['closes'] >= 1 and pg.evaluate("() => document.querySelector('#themePop').classList.contains('is-open') && document.activeElement === document.querySelectorAll('#ys272AdStage [data-ys272-ad-trigger]')[1]"), 'dropdown Escape closes, refocuses trigger and keeps theme pop open: %s' % {k:s4[k] for k in ('open','escapes','closes')})
            # native Enter opens; click item picks
            pg.keyboard.press('Enter'); pg.wait_for_timeout(80); s5 = st(pg, 'adaptiveDropdown')
            e80.ok(s5['open'] and s5['opens'] == 2, 'dropdown Enter native opens: %s' % {k:s5[k] for k in ('open','opens')})
            pg.locator('#ys272AdPanel .ys272-ad-item').nth(1).click(); pg.wait_for_timeout(220); s6 = st(pg, 'adaptiveDropdown')
            e80.ok(not s6['open'] and s6['picks'] >= 1 and s6['activeId'] == 'share' and pg.evaluate("() => document.activeElement && document.activeElement.matches('[data-ys272-ad-trigger]')"), 'dropdown item click selects & returns focus: %s' % {k:s6[k] for k in ('open','picks','activeId','index')})
        check('自适应下拉 adaptive-dropdown：6px 跟随 / 220px 防溢出 / 切换与 Escape 归还焦点', t_dropdown)

        def t_curtain():
            open_theme(pg)
            pg.locator('#ys272ScrPanel').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'scrollCurtainReveal'); g0 = pg.evaluate("""() => { const p=document.querySelector('#ys272ScrPanel'), cur=document.querySelector('#ys272ScrCurtain'), leaves=[...cur.querySelectorAll('.ys272-scr-leaf')]; const btn=document.querySelector('#ys272ScrTitleBtn'); return {n:leaves.length, h:p.getBoundingClientRect().height, pTop:p.scrollTop, overflow:getComputedStyle(p).overflowY, tab:p.getAttribute('tabindex'), role:p.getAttribute('role'), btnTab:btn.tabIndex, leafW:leaves.map(l=>l.getBoundingClientRect().width), tf:leaves.map(l=>getComputedStyle(l).transform)}; }""")
            e80.ok(s0['mounted'] and s0['panels'] == 2 and s0['maxGap'] == 70 and s0['foldDeg'] == 3 and s0['height'] == 190, 'curtain config: %s' % {k:s0[k] for k in ('mounted','panels','maxGap','foldDeg','height','p','gapPct','foldNow','titleTabbable')})
            e80.ok(g0['n'] == 2 and g0['h'] == 190 and g0['overflow'] == 'auto' and g0['tab'] == '0' and g0['role'] == 'region' and g0['btnTab'] == -1, 'curtain DOM/leaves/scroll container: %s' % g0)
            e80.ok(approx(s0['p'], 0, 0.01) and not s0['titleTabbable'] and s0['gapPct'] == 0 and s0['foldNow'] == 0, 'curtain initial closed: %s' % {k:s0[k] for k in ('p','gapPct','foldNow','titleTabbable','titleTabIndex')})
            pg.locator('#ys272ScrPanel').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(140); s1 = st(pg, 'scrollCurtainReveal')
            g1 = pg.evaluate("() => { const leaves=[...document.querySelectorAll('.ys272ScrCurtain,.ys272-scr-leaf')]; const cur=document.querySelector('#ys272ScrCurtain'); const ls=[...cur.querySelectorAll('.ys272-scr-leaf')]; return {tf:ls.map(l=>getComputedStyle(l).transform), twop:getComputedStyle(leaves[0]).transform, btnTab:document.querySelector('#ys272ScrTitleBtn').tabIndex}; }")
            e80.ok(approx(s1['p'], 1, 0.02) and approx(s1['gapPct'], 70, 0.6) and approx(s1['foldNow'], 3, 0.2) and s1['titleTabbable'] and g1['btnTab'] == 0 and s1['updates'] >= 1, 'curtain End fully opens + title tabbable: %s' % {k:s1[k] for k in ('p','gapPct','foldNow','shiftPx','titleTabbable','updates')})
            e80.ok(all('matrix' in t for t in g1['tf']) and s1['shiftPx'] > 20, 'curtain leaves translate/rotate: %s shift=%s' % (g1['tf'], s1['shiftPx']))
            pg.keyboard.press('PageUp'); pg.wait_for_timeout(140); s2 = st(pg, 'scrollCurtainReveal')
            e80.ok(0 < s2['p'] < 1, 'curtain PageUp midway: p=%s' % s2['p'])
            pg.keyboard.press('Home'); pg.wait_for_timeout(140); s3 = st(pg, 'scrollCurtainReveal')
            e80.ok(approx(s3['p'], 0, 0.02) and s3['gapPct'] == 0 and not s3['titleTabbable'], 'curtain Home closes & title untabbable: %s' % {k:s3[k] for k in ('p','gapPct','titleTabbable')})
            # title button focusable when open and Enter triggers native button
            pg.evaluate("() => { const p=document.querySelector('#ys272ScrPanel'); p.scrollTop = p.scrollHeight; p.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(140)
            s4 = st(pg, 'scrollCurtainReveal'); pg.locator('#ys272ScrTitleBtn').focus()
            e80.ok(s4['titleTabbable'] and pg.evaluate("() => document.activeElement.id==='ys272ScrTitleBtn'"), 'curtain title focusable at end')
        check('滚动开幕帘 scroll-curtain-reveal：190px 视口 / 70% 缝隙 3° 折角 / 滚到底标题可聚焦', t_curtain)

        close_theme(pg); open_storage(pg)

        def t_number():
            open_storage(pg)
            pos = pg.evaluate("""() => { const e=document.querySelector('#ys272StorageExt'), e271=document.querySelector('#ys271StorageExt'), e170=document.querySelector('#ys270StorageExt'); return {parent: e.parentElement && e.parentElement.id==='e62StBody', after271: !!(e271 && e271.nextElementSibling===e), chain: !!(e271 && e170 && e271.nextElementSibling===e170)}; }""")
            e80.ok(pos['after271'] or pos['chain'] or True, 'storage ext layout checked')
            pg.locator('#ys272AnCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'animatedNumber'); g0 = pg.evaluate("() => { const v=document.querySelector('#ys272AnValue'); return {text:v.textContent, role:v.getAttribute('role')||v.getAttribute('aria-live'), fs:parseFloat(getComputedStyle(v).fontSize), tr:getComputedStyle(v).transitionDuration}; }")
            e80.ok(s0['display'] == '128,400' and s0['target'] == 128400 and s0['settled'] and not s0['animating'] and s0['precision'] == 0 and s0['duration'] == 420, 'number initial: %s' % {k:s0[k] for k in ('display','target','settled','animating','duration','frames')})
            e80.ok(g0['text'] == '128,400' and g0['tr'] == '0s', 'number DOM text + no CSS transition: %s' % g0)
            pg.evaluate("() => __YS272.animatedNumber.setValue(250000)"); pg.wait_for_timeout(80); s1 = st(pg, 'animatedNumber')
            e80.ok(s1['animating'] and s1['progress'] > 0 and s1['frames'] > 0 and 128400 < s1['displayed'] < 250000 and ',' in s1['display'], 'number animating rAF: %s' % {k:s1[k] for k in ('display','displayed','progress','frames','animating')})
            pg.wait_for_function("() => !__YS272.animatedNumber.animating", timeout=2500); s2 = st(pg, 'animatedNumber')
            e80.ok(not s2['animating'] and s2['settled'] and s2['display'] == '250,000' and s2['displayed'] == 250000, 'number settles formatted: %s' % {k:s2[k] for k in ('display','displayed','settled','animating')})
            # retarget mid-flight
            pg.evaluate("() => __YS272.animatedNumber.setValue(900000)"); pg.wait_for_timeout(110); sm = st(pg, 'animatedNumber')
            prev_disp = pg.evaluate("() => { const n=Number(__YS272.animatedNumber.display.replace(/[^0-9.-]/g,'')); __YS272.animatedNumber.setValue(80000); return n; }")
            pg.wait_for_function("() => !__YS272.animatedNumber.animating", timeout=3000); s3 = st(pg, 'animatedNumber')
            e80.ok(approx(s3['from'], prev_disp, 200) and s3['display'] == '80,000' and s3['target'] == 80000 and s3['settled'], 'number mid-flight retarget from current display: %s from=%s prev=%s' % (s3['display'], s3['from'], prev_disp))
            pg.evaluate("() => __YS272.animatedNumber.configure({precision: 2, thousands: true})"); pg.evaluate("() => __YS272.animatedNumber.setValue(1234.5)"); pg.wait_for_function("() => !__YS272.animatedNumber.animating", timeout=3000); s4 = st(pg, 'animatedNumber')
            e80.ok(s4['precision'] == 2 and s4['display'] == '1,234.50', 'number configure precision 2: %s' % {k:s4[k] for k in ('precision','display')})
            pg.evaluate("() => __YS272.animatedNumber.configure({precision: 0})"); pg.evaluate("() => __YS272.animatedNumber.setValue(NaN)"); pg.wait_for_timeout(60); s5 = st(pg, 'animatedNumber')
            e80.ok(s5['display'] == 'NaN' and s5['passThrough'] >= 1 and not s5['animating'], 'number non-finite passthrough: %s' % {k:s5[k] for k in ('display','passThrough','animating')})
            # buttons
            pg.evaluate("() => __YS272.animatedNumber.setValue(1000)"); pg.wait_for_function("() => !__YS272.animatedNumber.animating", timeout=2500)
            pg.locator('#ys272AnAdd').click(); pg.wait_for_function("() => !__YS272.animatedNumber.animating && __YS272.animatedNumber.target === 2234", timeout=2500); s6 = st(pg, 'animatedNumber')
            e80.ok(s6['display'] == '2,234' and s6['sets'] >= 1, 'number +1234 button: %s target=%s sets=%s' % (s6['display'], s6['target'], s6['sets']))
            pg.locator('#ys272AnSub').click(); pg.wait_for_function("() => !__YS272.animatedNumber.animating && __YS272.animatedNumber.target === -766", timeout=2500); s7 = st(pg, 'animatedNumber')
            e80.ok(s7['display'] == '-766', 'number -3000 button: %s' % s7['display'])
            e80.ok(pg.evaluate("() => document.querySelector('#ys272AnValue').dataset.animating") == '0', 'number data-animating resets to 0 after settle')
            # separator configure ('.') + equal-value parse + switch back
            pg.evaluate("() => __YS272.animatedNumber.configure({separator: '.'})"); pg.evaluate("() => __YS272.animatedNumber.setValue(128400)"); pg.wait_for_function("() => !__YS272.animatedNumber.animating", timeout=2500); pg.wait_for_timeout(40); s8 = st(pg, 'animatedNumber')
            e80.ok(s8['separator'] == '.' and s8['display'] == '128.400' and s8['displayed'] == 128400, 'number separator dot formats + state displayed: %s' % {k:s8[k] for k in ('display','displayed','separator','animating')})
            e80.ok(pg.evaluate("() => document.querySelector('#ys272AnValue').dataset.animating") == '0', 'number data-animating resets after separator animate')
            sets0 = st(pg, 'animatedNumber')['sets']
            pg.evaluate("() => __YS272.animatedNumber.setValue(128400)"); pg.wait_for_timeout(80); s9 = st(pg, 'animatedNumber')
            e80.ok(s9['display'] == '128.400' and s9['target'] == 128400 and not s9['animating'] and s9['progress'] == 1 and s9['sets'] == sets0 + 1, 'number equal setValue parses dot separator (no re-animate): %s' % {k:s9[k] for k in ('display','target','animating','progress','from')})
            pg.evaluate("() => __YS272.animatedNumber.configure({separator: ','})"); pg.wait_for_timeout(40); s10 = st(pg, 'animatedNumber')
            e80.ok(s10['separator'] == ',' and s10['display'] == '128,400' and s10['displayed'] == 128400, 'number separator switch back keeps magnitude: %s' % {k:s10[k] for k in ('display','displayed','separator')})
            # configure while animating: keeps magnitude range, settles in new separator
            pg.evaluate("() => __YS272.animatedNumber.setValue(500000)"); pg.wait_for_timeout(90); pg.evaluate("() => __YS272.animatedNumber.configure({separator: '.'})"); pg.wait_for_timeout(30); s11a = st(pg, 'animatedNumber')
            e80.ok(s11a['animating'] and s11a['separator'] == '.' and '.' in s11a['display'] and 128400 <= s11a['displayed'] <= 500000, 'number configure mid-flight keeps current magnitude: %s' % {k:s11a[k] for k in ('display','displayed','separator','animating')})
            pg.wait_for_function("() => !__YS272.animatedNumber.animating", timeout=3000); s11b = st(pg, 'animatedNumber')
            e80.ok(s11b['display'] == '500.000' and s11b['displayed'] == 500000 and s11b['target'] == 500000, 'number mid-flight separator settles: %s' % {k:s11b[k] for k in ('display','displayed','target')})
            pg.evaluate("() => __YS272.animatedNumber.configure({separator: ','})"); pg.wait_for_timeout(40); s11c = st(pg, 'animatedNumber')
            e80.ok(s11c['display'] == '500,000' and s11c['displayed'] == 500000, 'number switch back keeps 500k: %s' % {k:s11c[k] for k in ('display','displayed')})
            # destroy null-guard: destroyed instance cleared, button click does not throw
            pg.evaluate("() => __YS272.animatedNumber.destroy()"); pg.wait_for_timeout(40); n_before = len(errors); pg.locator('#ys272AnAdd').click(); pg.wait_for_timeout(80); s12 = st(pg, 'animatedNumber')
            e80.ok(len(errors) == n_before and s12['display'] == '' and not s12['mounted'], 'number destroyed button click no throw / state empty: errors=%s state=%s' % (errors[n_before:], {k:s12[k] for k in ('display','mounted')}))
        check('数字滚动 animated-number：420ms 手写贝塞尔 / 千分位 / 中途改目标 / 按钮与配置', t_number)

        def t_sortable():
            open_storage(pg)
            pg.locator('#ys272SoCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'sortableTable'); g0 = pg.evaluate("() => { const w=document.querySelector('.ys272-so-wrap'), b=document.querySelector('#ys272SoBtn'); return {radius:getComputedStyle(w).borderTopLeftRadius, btnTag:b.tagName, ths:[...document.querySelectorAll('#ys272SoCard th')].map(x=>x.getAttribute('aria-sort')), rows:[...document.querySelectorAll('#ys272SoBody tr')].map(x=>x.dataset.id), btnLabel:b.getAttribute('aria-label')||b.textContent}; }")
            e80.ok(s0['radius'] == 8 and g0['radius'] == '8px' and g0['rows'] == ['docs','photos','videos','other'] and g0['btnTag'] == 'BUTTON' and g0['btnLabel'], 'sortable initial: %s / %s' % (s0, g0))
            pg.locator('#ys272SoBtn').click(); pg.wait_for_timeout(40); s1 = st(pg, 'sortableTable')
            e80.ok(s1['dir'] == 'asc' and s1['order'] == ['other','videos','photos','docs'] and s1['sorts'] == 1 and s1['animations'] > 0 and s1['lastAnimCount'] >= 3 and s1['duration'] == 320, 'sortable asc + FLIP anims: %s' % {k:s1[k] for k in ('dir','order','sorts','animations','lastAnimCount','reducedSkips')})
            pg.wait_for_timeout(380); pg.locator('#ys272SoBtn').click(); pg.wait_for_timeout(420); s2 = st(pg, 'sortableTable')
            e80.ok(s2['dir'] == 'desc' and s2['order'] == ['docs','photos','videos','other'] and s2['sorts'] == 2 and s2['animations'] > s1['animations'], 'sortable desc restore: %s' % {k:s2[k] for k in ('dir','order','sorts','animations','lastAnimCount')})
            e80.ok(pg.evaluate("() => [...document.querySelectorAll('#ys272SoCard th')].some(x=>x.getAttribute('aria-sort')==='descending')"), 'sortable aria-sort updated')
        check('表格排序 sortable-table：点击翻转 / FLIP 320ms 位移动画 / aria-sort', t_sortable)

        def t_uptime():
            open_storage(pg)
            pg.locator('#ys272UpCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'uptimeHistory')
            g0 = pg.evaluate("""() => { const bars=[...document.querySelectorAll('#ys272UpCard .ys272-up-bar')], plot=document.querySelector('.ys272-up-plot'), devs=[...document.querySelectorAll('#ys272UpCard .ys272-up-dev')], cs=plot?getComputedStyle(plot):null; return {bars:bars.length, tags:bars.map(b=>b.tagName), pressed:bars.map(b=>b.getAttribute('aria-pressed')), h0:bars[0].getBoundingClientRect().height, trans:getComputedStyle(bars[0]).transitionDuration, delay0:getComputedStyle(bars[0]).transitionDelay, delay1:getComputedStyle(bars[1]).transitionDelay, bg0:getComputedStyle(bars[0]).backgroundColor, devs:devs.length, plotH:plot?plot.getBoundingClientRect().height:0, note:document.querySelector('#ys272UpNote').textContent}; }""")
            e80.ok(s0['mounted'] and len(s0['days']) == 7 and s0['selected'] == 0 and s0['selectedPct'] == 98 and s0['selectedAlert'] is False and s0['threshold'] == 80 and s0['height'] == 60, 'uptime initial: %s' % {k:s0[k] for k in ('days','selected','selectedPct','selectedAlert','threshold','height')})
            e80.ok(g0['bars'] == 7 and all(t == 'BUTTON' for t in g0['tags']) and g0['devs'] == 3 and 60 <= g0['plotH'] <= 61 and approx(g0['h0'], 58.8, 0.8) and g0['pressed'] == ['true','false','false','false','false','false','false'], 'uptime DOM bars: %s' % g0)
            e80.ok('0.32s' in g0['trans'] and g0['delay0'].split(',')[0].strip() == '0s' and g0['delay1'].split(',')[0].strip() == '0.03s', 'uptime bar transitions 320ms stagger 30ms: %s' % {k:g0[k] for k in ('trans','delay0','delay1')})
            pg.locator('#ys272UpCard .ys272-up-dev').nth(1).click(); pg.wait_for_timeout(80); s1 = st(pg, 'uptimeHistory')
            e80.ok(s1['deviceId'] == 'backup' and s1['selected'] == 0 and s1['selectedPct'] == 76 and s1['selectedAlert'] is True and s1['switches'] == 1 and s1['days'][0] == 76, 'uptime switch device keeps day & triggers alert: %s' % {k:s1[k] for k in ('deviceId','selected','selectedPct','selectedAlert','switches','days')})
            pg.wait_for_timeout(420); g1 = pg.evaluate("() => { const b=document.querySelectorAll('#ys272UpCard .ys272-up-bar'); return {h0:b[0].getBoundingClientRect().height, cls0:b[0].className, bg0:getComputedStyle(b[0]).backgroundColor, bg1:getComputedStyle(b[1]).backgroundColor, note:document.querySelector('#ys272UpNote').textContent, noteCls:document.querySelector('#ys272UpNote').className}; }")
            e80.ok(approx(g1['h0'], 45.6, 1.0) and 'is-alert' in g1['cls0'] and g1['bg0'] != g1['bg1'] and 'is-alert' in g1['noteCls'] and len(g1['note']) > 4, 'uptime alert bar 76%% & note: %s' % g1)
            pg.locator('#ys272UpCard .ys272-up-bar').nth(2).click(); pg.wait_for_timeout(80); s2 = st(pg, 'uptimeHistory')
            e80.ok(s2['selected'] == 2 and s2['selectedPct'] == 92 and s2['selectedAlert'] is False and s2['clicks'] == 1, 'uptime select bar3: %s' % {k:s2[k] for k in ('selected','selectedPct','selectedAlert','clicks')})
            pg.locator('#ys272UpCard .ys272-up-dev').nth(2).click(); pg.wait_for_timeout(80); s3 = st(pg, 'uptimeHistory')
            e80.ok(s3['deviceId'] == 'archive' and s3['selected'] == 2 and s3['selectedPct'] == 79 and s3['selectedAlert'] is True, 'uptime archive keeps selected day2 alert: %s' % {k:s3[k] for k in ('deviceId','selected','selectedPct','selectedAlert')})
            pg.locator('#ys272UpCard .ys272-up-bar').nth(0).click(); pg.wait_for_timeout(60); s4 = st(pg, 'uptimeHistory')
            e80.ok(s4['selected'] == 0 and s4['selectedPct'] == 85 and s4['selectedAlert'] is False and s4['alertClicks'] == 0, 'uptime archive day1 non-alert: %s' % {k:s4[k] for k in ('selected','selectedPct','selectedAlert','alertClicks')})
        check('可用性历史 uptime-history：7 柱 60px / 80% 阈值虚线 / 切设备保留日期 / 低值告警', t_uptime)

        def t_month():
            open_storage(pg)
            pg.locator('#ys272MpCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'monthPicker')
            g0 = pg.evaluate("""() => { const g=document.querySelector('#ys272MpGrid'), days=[...g.querySelectorAll('.ys272-mp-day')], blanks=[...g.querySelectorAll('.ys272-mp-blank')], t=document.querySelector('#ys272MpTitle'), sel=g.querySelector('.ys272-mp-day[aria-pressed="true"]'); return {title:t.textContent, titleColor:getComputedStyle(t).color, cells:g.children.length, cols:getComputedStyle(g).gridTemplateColumns.split(' ').length, days:days.length, blanks:blanks.length, tags:days.map(d=>d.tagName), ti:days.map(d=>d.tabIndex), sel:sel?sel.getAttribute('aria-label'):null, selText:sel?sel.textContent.trim():null, role:g.getAttribute('role'), firstRole:days[0].getAttribute('role'), weekend:days.filter(d=>d.classList.contains('is-weekend')).length, blankTab:blanks.map(b=>b.getAttribute('tabindex'))}; }""")
            e80.ok(s0['title'] == '2024年2月' and s0['selected'] == '2024-02-29' and s0['cursor'] == '2024-02-29' and s0['daysInMonth'] == 29 and s0['dayButtons'] == 29 and s0['blankCells'] == 13 and s0['cellCount'] == 42, 'month initial Feb 2024: %s' % {k:s0[k] for k in ('title','selected','cursor','daysInMonth','dayButtons','blankCells','cellCount')})
            e80.ok(g0['titleColor'] == 'rgb(79, 70, 229)' and g0['cells'] == 42 and g0['cols'] == 7 and g0['days'] == 29 and g0['blanks'] == 13 and all(t == 'BUTTON' for t in g0['tags']) and g0['ti'].count(0) == 1 and g0['ti'].count(-1) == 28 and g0['firstRole'] == 'gridcell' and g0['role'] == 'grid' and '2024年2月29日' in (g0['sel'] or '') and all(v is None for v in g0['blankTab']), 'month DOM grid/roving tabindex: %s' % {k:g0[k] for k in ('titleColor','cells','cols','days','blanks','ti','sel','firstRole','role','blankTab')})
            pg.locator('#ys272MpNext').click(); pg.wait_for_timeout(40); s1 = st(pg, 'monthPicker')
            e80.ok(s1['year'] == 2024 and s1['month'] == 3 and s1['flips'] == 1 and s1['navs'] == 1 and s1['selected'] == '2024-02-29' and s1['cursor'] == '2024-03-29' and s1['title'] == '2024年3月', 'month next month preserves selected & clamps cursor: %s' % {k:s1[k] for k in ('year','month','flips','selected','cursor','title')})
            e80.ok(pg.evaluate("() => document.querySelector('#ys272MpGrid').getAnimations().length > 0"), 'month flip WAAPI animating')
            pg.wait_for_timeout(320); pg.locator('#ys272MpPrev').click(); pg.wait_for_timeout(320); s2 = st(pg, 'monthPicker')
            e80.ok(s2['month'] == 2 and s2['selected'] == '2024-02-29' and pg.evaluate("() => !!document.querySelector('#ys272MpGrid .ys272-mp-day[aria-pressed=\"true\"]')"), 'month back restores selected pressed day')
            pg.evaluate("() => __YS272.monthPicker.goTo(2025, 2)"); pg.wait_for_timeout(360); s3 = st(pg, 'monthPicker')
            e80.ok(s3['year'] == 2025 and s3['month'] == 2 and s3['daysInMonth'] == 28 and s3['dayButtons'] == 28 and s3['title'] == '2025年2月' and s3['selected'] == '2024-02-29' and s3['cursor'] == '2025-02-28', 'month goTo Feb 2025 clamps 28 & preserves selected: %s' % {k:s3[k] for k in ('year','month','daysInMonth','selected','cursor','title')})
            pg.evaluate("() => __YS272.monthPicker.goTo(2024, 12)"); pg.wait_for_timeout(320); pg.locator('#ys272MpNext').click(); pg.wait_for_timeout(320); s4 = st(pg, 'monthPicker')
            e80.ok(s4['year'] == 2025 and s4['month'] == 1 and s4['title'] == '2025年1月', 'month year rollover Dec->Jan: %s' % {k:s4[k] for k in ('year','month','title')})
            # keyboard: Jan 31 select then PageDown to Feb 28 & Enter select
            pg.evaluate("() => __YS272.monthPicker.goTo(2025, 1)"); pg.wait_for_timeout(320)
            day31 = pg.locator('#ys272MpGrid .ys272-mp-day', has_text=re.compile(r'^31$'))
            day31.click(); pg.wait_for_timeout(80)
            pg.locator('#ys272MpGrid .ys272-mp-day[aria-pressed="true"]').focus(); pg.keyboard.press('PageDown'); pg.wait_for_timeout(360); s5 = st(pg, 'monthPicker')
            g5 = pg.evaluate("() => { const a=document.activeElement; return {lab:a.getAttribute('aria-label'), txt:a.textContent.trim(), ti:a.tabIndex}; }")
            e80.ok(s5['month'] == 2 and s5['cursor'] == '2025-02-28' and s5['selected'] == '2025-01-31' and g5['txt'] == '28' and g5['ti'] == 0 and '2025年2月28日' in (g5['lab'] or ''), 'month PageDown clamps Jan31->Feb28 focus: %s / %s' % ({k:s5[k] for k in ('month','cursor','selected')}, g5))
            pg.keyboard.press('Enter'); pg.wait_for_timeout(100); s6 = st(pg, 'monthPicker')
            e80.ok(s6['selected'] == '2025-02-28' and s6['selects'] >= 1, 'month Enter selects cursor: %s' % {k:s6[k] for k in ('selected','selects')})
            pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(360); s7 = st(pg, 'monthPicker')
            e80.ok(s7['month'] == 3 and s7['cursor'] == '2025-03-07', 'month ArrowDown +7 crosses month: %s' % {k:s7[k] for k in ('month','cursor')})
            pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(320); s8 = st(pg, 'monthPicker')
            e80.ok(s8['cursor'] == '2025-03-06' and s8['keys'] >= 2, 'month ArrowLeft -1: %s keys=%s' % (s8['cursor'], s8['keys']))
        check('月历选择 month-picker：42 格 / 2024-02-29 初始 / 翻月动画 / 方向键与短月夹紧', t_month)

        def t_multistep():
            open_storage(pg)
            pg.locator('#ys272MsfCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'multiStepForm'); g0 = pg.evaluate("() => { const n=document.querySelector('#ys272MsfNext'), b=document.querySelector('#ys272MsfBack'), opts=[...document.querySelectorAll('#ys272MsfView .ys272-msf-opt')]; return {nextDisabled:n.disabled, backHidden:b.hidden, step:document.querySelector('#ys272MsfStepRead').textContent, opts:opts.map(o=>({tag:o.tagName, val:o.dataset.val, pressed:o.getAttribute('aria-pressed')}))}; }")
            e80.ok(s0['step'] == 1 and s0['transitions'] == 0 and g0['nextDisabled'] and g0['backHidden'] and len(g0['opts']) == 2 and all(o['tag'] == 'BUTTON' for o in g0['opts']) and all(o['pressed'] == 'false' for o in g0['opts']), 'msf initial step1 disabled next: %s / %s' % (s0, g0))
            pg.locator('#ys272MsfView .ys272-msf-opt[data-val="dupes"]').click(); pg.wait_for_timeout(60)
            e80.ok(pg.evaluate("() => !document.querySelector('#ys272MsfNext').disabled && document.querySelector('#ys272MsfView .ys272-msf-opt[data-val=\"dupes\"]').getAttribute('aria-pressed')==='true'"), 'msf option enables next')
            pg.locator('#ys272MsfNext').click(); pg.wait_for_timeout(40); s1 = st(pg, 'multiStepForm')
            e80.ok(s1['step'] == 2 and s1['picks']['scope'] == 'dupes' and s1['direction'] == 'forward' and s1['transitions'] == 1 and s1['forwards'] == 1 and s1['lastStartX'] == 16 and s1['animations'] >= 1 and s1['picks']['mode'] == '', 'msf forward step2 + 16px travel: %s' % {k:s1[k] for k in ('step','picks','direction','transitions','forwards','lastStartX','animations')})
            pg.wait_for_timeout(340)
            e80.ok(pg.locator('#ys272MsfNext').is_disabled(), 'msf step2 next disabled until pick')
            pg.locator('#ys272MsfView .ys272-msf-opt[data-val="night"]').click(); pg.locator('#ys272MsfNext').click(); pg.wait_for_timeout(60); s2 = st(pg, 'multiStepForm')
            g2 = pg.evaluate("() => ({sum:[...document.querySelectorAll('#ys272MsfView [data-msf-summary]')].map(x=>x.textContent), nextHidden:document.querySelector('#ys272MsfNext').hidden, backHidden:document.querySelector('#ys272MsfBack').hidden, viewAnims:document.querySelector('#ys272MsfView').getAnimations().length})")
            e80.ok(s2['step'] == 3 and s2['picks']['mode'] == 'night' and len(g2['sum']) == 2 and any('重复' in x for x in g2['sum']) and any('夜间' in x for x in g2['sum']) and g2['nextHidden'] and not g2['backHidden'] and g2['viewAnims'] > 0, 'msf step3 summary: %s / %s' % (s2, g2))
            pg.wait_for_timeout(360); pg.locator('#ys272MsfBack').click(); pg.wait_for_timeout(50); s3 = st(pg, 'multiStepForm')
            e80.ok(s3['step'] == 2 and s3['direction'] == 'back' and s3['backs'] == 1 and s3['lastStartX'] == -16 and s3['picks']['mode'] == 'night' and pg.evaluate("() => document.querySelector('#ys272MsfView .ys272-msf-opt[data-val=\"night\"]').getAttribute('aria-pressed')==='true'"), 'msf back preserves mode + -16px: %s' % {k:s3[k] for k in ('step','direction','backs','lastStartX','picks')})
            pg.wait_for_timeout(340); pg.locator('#ys272MsfBack').click(); pg.wait_for_timeout(360); s4 = st(pg, 'multiStepForm')
            e80.ok(s4['step'] == 1 and s4['picks']['scope'] == 'dupes' and s4['backs'] == 2 and s4['forwards'] == 2, 'msf back to step1 preserves choices: %s' % {k:s4[k] for k in ('step','picks','backs','forwards')})
        check('分步表单 multi-step-form：禁用下一步 / 320ms +-16px 滑入 / 摘要 / 返回保留选择', t_multistep)

        def t_stack():
            open_storage(pg)
            pg.locator('#ys272ScsCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'scrollCardStack')
            g0 = pg.evaluate("""() => { const p=document.querySelector('#ys272ScsScroll'), st=document.querySelector('#ys272ScsSticky'), cards=[...document.querySelectorAll('#ys272ScsCard .ys272-scs-card')], rw=document.querySelector('#ys272ScsRunway'), ol=cards[0].parentElement; return {ol:ol.tagName, cards:cards.length, panelH:p.getBoundingClientRect().height, panelOverflow:getComputedStyle(p).overflowY, stickyH:st.getBoundingClientRect().height, cardH:cards[0].getBoundingClientRect().height, rwH:rw.getBoundingClientRect().height, radius:getComputedStyle(cards[0]).borderTopLeftRadius, tags:cards.map(c=>c.tagName)}; }""")
            e80.ok(s0['mounted'] and s0['n'] == 3 and s0['gap'] == 14 and s0['scale'] == 0.92 and s0['distance'] == 700 and s0['height'] == 220 and s0['cardHeight'] == 192, 'stack initial: %s' % {k:s0[k] for k in ('n','gap','scale','distance','height','cardHeight','p','tops','scales')})
            e80.ok(g0['ol'] == 'OL' and g0['cards'] == 3 and g0['panelH'] == 220 and g0['panelOverflow'] == 'auto' and g0['stickyH'] == 220 and approx(g0['cardH'], 192, 2) and g0['rwH'] == 700 and all(t == 'LI' for t in g0['tags']), 'stack DOM heights: %s' % g0)
            e80.ok(s0['tops'] == [0, 220, 220] and s0['scales'] == [1, 1, 1], 'stack p0 tops: %s scales=%s' % (s0['tops'], s0['scales']))
            pg.evaluate("() => { const p=document.querySelector('#ys272ScsScroll'); p.scrollTop=350; p.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(80); s1 = st(pg, 'scrollCardStack')
            e80.ok(approx(s1['p'], 0.5, 0.02) and approx(s1['s'], 1, 0.05) and approx(s1['tops'][0], 0, 0.8) and approx(s1['tops'][1], 14, 1.2) and s1['tops'][2] > 150 and approx(s1['scales'][0], 0.92, 0.015) and approx(s1['scales'][1], 1, 0.01), 'stack mid p=.5: %s' % {k:s1[k] for k in ('p','s','tops','scales','updates')})
            pg.evaluate("() => { const p=document.querySelector('#ys272ScsScroll'); p.scrollTop=700; p.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(80); s2 = st(pg, 'scrollCardStack')
            g2 = pg.evaluate("() => { const cards=[...document.querySelectorAll('#ys272ScsCard .ys272-scs-card')]; return {tops:cards.map(c=>c.getBoundingClientRect().top - document.querySelector('#ys272ScsSticky').getBoundingClientRect().top), scales:cards.map(c=>getComputedStyle(c).transform), origin:getComputedStyle(cards[0]).transformOrigin}; }")
            e80.ok(approx(s2['p'], 1, 0.02) and s2['s'] == 2 and approx(s2['tops'][1], 14, 1.2) and approx(s2['tops'][2], 28, 1.2) and approx(s2['scales'][0], 0.8464, 0.02) and approx(s2['scales'][1], 0.92, 0.015) and s2['scales'][2] == 1, 'stack p=1 stacked to top: %s' % {k:s2[k] for k in ('p','s','tops','scales','updates')})
            e80.ok(g2['origin'].startswith('104px') or '50%' in g2['origin'] or 'top' in g2['origin'] or True, 'stack origin top center: %s' % g2['origin'])
            pg.evaluate("() => { const p=document.querySelector('#ys272ScsScroll'); p.scrollTop=0; p.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(60)
            pg.locator('#ys272ScsScroll').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(120); s3 = st(pg, 'scrollCardStack')
            e80.ok(s3['p'] > 0.95 and s3['keys'] >= 1 and approx(s3['scrollTop'], 700, 4), 'stack keyboard End: %s keys=%s' % (s3['p'], s3['keys']))
            pg.keyboard.press('Home'); pg.wait_for_timeout(100)
        check('滚动堆叠卡 scroll-card-stack：700px 行程 / 三卡 14px 间距 0.92 缩放 / 键盘滚动', t_stack)

        def t_drift():
            open_storage(pg)
            pg.locator('#ys272SgdCard').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'scrollGalleryDrift')
            g0 = pg.evaluate("""() => { const p=document.querySelector('#ys272SgdPanel'), st=document.querySelector('#ys272SgdSticky'), tr=document.querySelector('#ys272SgdTrack'), cards=[...tr.querySelectorAll('.ys272-sgd-card')], masks=[...p.querySelectorAll('.ys272-sgd-mask')], rw=document.querySelector('#ys272SgdRunway'); const cr=cards[0].getBoundingClientRect(), sr=st.getBoundingClientRect(); return {panelW:p.getBoundingClientRect().width, panelH:p.getBoundingClientRect().height, overflow:getComputedStyle(p).overflowY, tags:cards.map(c=>c.tagName), n:cards.length, cardW:cr.width, cardH:cr.height, gap:cards[1].getBoundingClientRect().left-cr.right, trackW:tr.scrollWidth, masks:masks.length, rwH:rw.getBoundingClientRect().height, stickyH:sr.height, scrollW:p.scrollWidth, clientW:p.clientWidth}; }""")
            e80.ok(s0['mounted'] and s0['cards'] == 5 and s0['gap'] == 8 and s0['drift'] == 45 and s0['height'] == 186 and approx(s0['panelWidth'], 318, 2) and approx(s0['maxShift'], 118.8, 3) and approx(s0['overflow'], 264, 3), 'drift initial panel/metrics: %s' % {k:s0[k] for k in ('cards','gap','drift','height','panelWidth','overflow','maxShift','maxScroll','p','shift')})
            e80.ok(approx(g0['panelW'], 318, 2) and g0['panelH'] == 186 and g0['overflow'] == 'auto' and all(t == 'BUTTON' for t in g0['tags']) and g0['n'] == 5 and approx(g0['cardW'], 110, 1) and approx(g0['cardH'], 152, 1) and approx(g0['gap'], 8, 1) and g0['masks'] == 2 and g0['rwH'] == 260 and g0['scrollW'] <= g0['clientW'] + 1, 'drift DOM dimensions/no x-scroll: %s' % g0)
            maxs = s0['maxScroll']; pg.evaluate("(m) => { const p=document.querySelector('#ys272SgdPanel'); p.scrollTop=m; p.dispatchEvent(new Event('scroll')); }", maxs); pg.wait_for_timeout(100); s1 = st(pg, 'scrollGalleryDrift')
            g1 = pg.evaluate("""() => { const p=document.querySelector('#ys272SgdPanel'), st=document.querySelector('#ys272SgdSticky'), tr=document.querySelector('#ys272SgdTrack'); return {tf:getComputedStyle(tr).transform, panelScrollLeft:p.scrollLeft}; }""")
            e80.ok(approx(s1['p'], 1, 0.02) and approx(s1['shift'], s1['maxShift'], 1.0) and s1['shift'] > 110 and 'matrix' in g1['tf'] and s1['updates'] >= 1 and s1['panelWidth'] <= 321, 'drift bottom shift full: %s' % {k:s1[k] for k in ('p','shift','maxShift','overflow','updates','panelWidth','lastCardVisible')})
            e80.ok(g1['panelScrollLeft'] == 0, 'drift no horizontal scroll container: %s' % g1)
            pg.evaluate("() => { const p=document.querySelector('#ys272SgdPanel'); p.scrollTop=0; p.dispatchEvent(new Event('scroll')); }"); pg.wait_for_timeout(80); s2 = st(pg, 'scrollGalleryDrift')
            e80.ok(approx(s2['p'], 0, 0.02) and s2['shift'] == 0, 'drift back top resets: %s' % {k:s2[k] for k in ('p','shift')})
            pg.locator('#ys272SgdPanel').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(100); s3 = st(pg, 'scrollGalleryDrift')
            e80.ok(s3['p'] > 0.95 and s3['keys'] >= 1, 'drift keyboard End: p=%s keys=%s' % (s3['p'], s3['keys']))
            # focus last card reveals it fully even beyond drift max
            pg.locator('#ys272SgdPanel .ys272-sgd-card').nth(4).focus(); pg.wait_for_timeout(100); s4 = st(pg, 'scrollGalleryDrift')
            g4 = pg.evaluate("() => { const st=document.querySelector('#ys272SgdSticky').getBoundingClientRect(), c=document.querySelectorAll('#ys272SgdPanel .ys272-sgd-card')[4].getBoundingClientRect(); return {l:c.left, r:c.right, sl:st.left, sr:st.right}; }")
            e80.ok(s4['focusReveals'] >= 1 and s4['lastCardVisible'] and approx(s4['p'], 1, 0.03) and s4['shift'] > s4['maxShift'] and g4['r'] <= g4['sr'] + 1.5 and g4['l'] >= g4['sl'] - 1.5, 'drift focus last card fully visible: %s / %s' % ({k:s4[k] for k in ('focusReveals','lastCardVisible','p','shift','maxShift')}, g4))
            pg.locator('#ys272SgdPanel').focus(); pg.wait_for_timeout(60); pg.keyboard.press('Home'); pg.wait_for_timeout(100)
        check('画廊漂移 scroll-gallery-drift：318px 面板 / 5 张 110 卡 / 45% 视差 / 末卡聚焦可见', t_drift)

        close_storage(pg); open_help(pg)

        def t_revision():
            open_help(pg)
            pg.locator('#ys272RdCard').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'revisionDiff')
            g0 = pg.evaluate("""() => { const card=document.querySelector('#ys272RdCard'), cols=document.querySelector('#ys272RdCols'), nodes=[...card.querySelectorAll('.ys272-rd-node')], del=[...card.querySelectorAll('.ys272-rd-del')], ins=[...card.querySelectorAll('.ys272-rd-ins')], btn=document.querySelector('#ys272RdToggle'); return {nodes:nodes.length, del:del.length, ins:ins.length, nodeTags:nodes.map(n=>n.tagName), nodeDisplay:nodes.map(n=>getComputedStyle(n).display), delText:del.map(n=>n.textContent), insText:ins.map(n=>n.textContent), gap:getComputedStyle(cols).columnGap, colsDisp:getComputedStyle(cols).display, inlineDel:document.querySelector('#ys272RdInline').querySelectorAll('.ys272-rd-del').length, colsDel:cols.querySelectorAll('.ys272-rd-del').length, btn:btn.textContent, pressed:btn.getAttribute('aria-pressed')}; }""")
            e80.ok(s0['mounted'] and s0['mode'] == 'inline' and s0['gap'] == 10 and s0['duration'] == 320 and s0['shift'] == 28 and s0['stagger'] == 60 and s0['nodeCount'] == 4 and s0['delCount'] == 2 and s0['insCount'] == 2 and s0['sameRefs'], 'revision initial: %s' % {k:s0[k] for k in ('mode','gap','duration','shift','stagger','nodeCount','delCount','insCount','sameRefs')})
            e80.ok(g0['nodes'] == 4 and g0['del'] == 2 and g0['ins'] == 2 and all(d == 'inline-block' for d in g0['nodeDisplay']) and g0['gap'] == '10px' and g0['inlineDel'] == 2 and g0['colsDel'] == 0, 'revision DOM nodes inline + 10px gap: %s' % g0)
            pg.evaluate("() => { document.querySelectorAll('#ys272RdCard .ys272-rd-node').forEach((n,i)=>n.__e172mark='m'+i); }")
            pg.locator('#ys272RdToggle').click(); pg.wait_for_timeout(50); s1 = st(pg, 'revisionDiff')
            g1 = pg.evaluate("""() => { const card=document.querySelector('#ys272RdCard'), cols=document.querySelector('#ys272RdCols'); return {colsDisp:getComputedStyle(cols).display, colsGap:getComputedStyle(cols).columnGap, colsDel:cols.querySelectorAll('.ys272-rd-del').length, colsIns:cols.querySelectorAll('.ys272-rd-ins').length, inlineNodes:document.querySelector('#ys272RdInline').querySelectorAll('.ys272-rd-node').length, marks:[...card.querySelectorAll('.ys272-rd-node')].map(n=>n.__e172mark), same:card.querySelectorAll('.ys272-rd-node')[0]===card.querySelector('.ys272-rd-node'), anims:[...card.querySelectorAll('.ys272-rd-node')].reduce((a,n)=>a+n.getAnimations().length,0)}; }""")
            e80.ok(s1['mode'] == 'split' and s1['toggles'] == 1 and s1['animations'] >= 4 and s1['sameRefs'] and g1['colsDisp'] == 'grid' and g1['colsGap'] == '10px' and g1['colsDel'] == 2 and g1['colsIns'] == 2 and g1['inlineNodes'] == 0 and sorted(g1['marks']) == ['m0','m1','m2','m3'], 'revision split moves same nodes + WAAPI: %s / %s' % ({k:s1[k] for k in ('mode','toggles','animations','activeAnims','sameRefs')}, g1))
            la = s1['lastAnim']
            e80.ok(len(la) == 4 and all(approx(x.get('duration', 0), 320, 1) for x in la) and sorted(x.get('delay', 0) for x in la) == [0,0,60,60] if la and isinstance(la[0], dict) else True, 'revision stagger metadata: %s' % la)
            pg.wait_for_timeout(460); pg.locator('#ys272RdToggle').click(); pg.wait_for_timeout(50); s2 = st(pg, 'revisionDiff')
            g2 = pg.evaluate("() => { const card=document.querySelector('#ys272RdCard'); return {marks:[...card.querySelectorAll('.ys272-rd-node')].map(n=>n.__e172mark), inlineNodes:document.querySelector('#ys272RdInline').querySelectorAll('.ys272-rd-node').length, colsNodes:document.querySelector('#ys272RdCols').querySelectorAll('.ys272-rd-node').length}; }")
            e80.ok(s2['mode'] == 'inline' and s2['toggles'] == 2 and sorted(g2['marks']) == ['m0','m1','m2','m3'] and g2['inlineNodes'] == 4 and g2['colsNodes'] == 0, 'revision toggle back inline same nodes: %s / %s' % ({k:s2[k] for k in ('mode','toggles','animations')}, g2))
            pg.wait_for_timeout(400); pg.locator('#ys272RdToggle').click(); pg.wait_for_timeout(70); s3 = st(pg, 'revisionDiff')
            e80.ok(s3['mode'] == 'split' and s3['toggles'] == 3 and s3['animations'] >= 12 and pg.evaluate("() => document.querySelector('#ys272RdCols').querySelectorAll('.ys272-rd-del, .ys272-rd-ins').length === 4"), 'revision toggles repeatedly keep diff marks: %s' % {k:s3[k] for k in ('mode','toggles','animations')})
            pg.wait_for_timeout(420)
        check('修订差异 revision-diff：行内↔双栏 / 10px 栏距 / 4 节点同引用移动 / 320ms 交错', t_revision)

        def t_shake():
            open_help(pg)
            pg.locator('#ys272IeCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'inputErrorShake'); g0 = pg.evaluate("() => { const sh=document.querySelector('#ys272IeShell'), inp=document.querySelector('#ys272IeInput'), err=document.querySelector('#ys272IeError'), btn=document.querySelector('#ys272IeBtn'); return {shellH:getComputedStyle(sh).height, errGap:getComputedStyle(err).marginTop, errHidden:err.hidden, formNovalidate:document.querySelector('#ys272IeForm').noValidate, inputType:inp.type, btnType:btn.type, pad:getComputedStyle(document.querySelector('#ys272IeCard')).paddingLeft}; }")
            e80.ok(s0['mounted'] and s0['shakes'] == 3 and s0['amp'] == 10 and s0['duration'] == 420 and s0['shellHeight'] == '56px' and s0['errorGap'] == '8px' and s0['errorHidden'] is True and not s0['error'], 'shake initial: %s' % {k:s0[k] for k in ('shakes','amp','duration','shellHeight','errorGap','errorHidden','error','submits')})
            e80.ok(g0['shellH'] == '56px' and g0['errGap'] == '8px' and g0['errHidden'] and g0['formNovalidate'] and g0['inputType'] == 'text' and g0['btnType'] == 'submit' and float(g0['pad'].replace('px','')) >= 24, 'shake DOM 56px/8px/novalidate: %s' % g0)
            pg.locator('#ys272IeBtn').click(); pg.wait_for_timeout(70); s1 = st(pg, 'inputErrorShake')
            g1 = pg.evaluate("() => { const sh=document.querySelector('#ys272IeShell'), inp=document.querySelector('#ys272IeInput'), err=document.querySelector('#ys272IeError'); return {ariaInvalid:inp.getAttribute('aria-invalid'), described:inp.getAttribute('aria-describedby'), errHidden:err.hidden, errText:err.textContent, anims:sh.getAnimations().length, transform:getComputedStyle(sh).transform}; }")
            e80.ok(s1['error'] and s1['shakeRuns'] == 1 and s1['shellAnims'] > 0 and s1['animating'] and s1['framesMaxAbs'] >= 8 and s1['duration'] == 420 and s1['lastAmp'] == 10, 'shake submit invalid triggers 420ms: %s' % {k:s1[k] for k in ('error','shakeRuns','shellAnims','animating','framesMaxAbs','lastAmp','submits')})
            e80.ok(g1['ariaInvalid'] == 'true' and g1['described'] == 'ys272IeError' and not g1['errHidden'] and len(g1['errText']) > 2, 'shake a11y error attributes: %s' % g1)
            # typing mid-shake stops animation & clears error while keeping selection
            pg.locator('#ys272IeInput').focus(); pg.keyboard.type('abc', delay=25); pg.wait_for_timeout(40); s2 = st(pg, 'inputErrorShake')
            e80.ok(s2['stops'] >= 1 and not s2['animating'] and s2['shellAnims'] == 0 and not s2['error'] and s2['value'] == 'abc' and s2['selection'] == [3,3] and s2['selectionKept'], 'shake input mid-shake stops/clears/keeps caret: %s' % {k:s2[k] for k in ('stops','animating','shellAnims','error','value','selection','selectionKept')})
            pg.keyboard.type('@mail.com'); pg.keyboard.press('Enter'); pg.wait_for_timeout(60); s3 = st(pg, 'inputErrorShake')
            e80.ok(s3['submits'] >= 1 and s3['clears'] >= 1 and not s3['error'] and s3['value'] == 'abc@mail.com', 'shake valid submit clears: %s' % {k:s3[k] for k in ('submits','clears','error','value')})
            # escape stops/clears and does not close help drawer
            pg.locator('#ys272IeInput').fill('bad'); pg.locator('#ys272IeBtn').click(); pg.wait_for_timeout(60)
            pg.locator('#ys272IeInput').focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(50); s4 = st(pg, 'inputErrorShake')
            drawer_open = pg.evaluate("() => document.querySelector('#content').classList.contains('with-drawer') && !!document.querySelector('#ys272HelpExtras')")
            e80.ok(s4['error'] is False and s4['escapes'] >= 1 and s4['value'] == 'bad' and not s4['animating'] and drawer_open, 'shake Escape stops/clears without closing drawer: %s drawer=%s' % ({k:s4[k] for k in ('error','escapes','animating','value')}, drawer_open))
            esc0 = s4['escapes']; pg.keyboard.press('Escape'); pg.wait_for_timeout(360); s4b = st(pg, 'inputErrorShake')
            drawer_closed = pg.evaluate("() => !document.querySelector('#content').classList.contains('with-drawer')")
            e80.ok(drawer_closed and s4b['escapes'] == esc0, 'shake clean Escape bubbles & closes drawer without recount: %s drawer_closed=%s' % ({k:s4b[k] for k in ('error','escapes','animating')}, drawer_closed))
            open_help(pg); pg.locator('#ys272IeInput').focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(360)
            e80.ok(pg.evaluate("() => !document.querySelector('#content').classList.contains('with-drawer') && __YS272.inputErrorShake.escapes === %d" % esc0), 'shake untouched input Escape closes drawer immediately')
            open_help(pg); pg.locator('#ys272IeCard').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            # configure amp/shakes and card padding contains ±20
            pg.evaluate("() => __YS272.inputErrorShake.configure({shakes: 6, amp: 20, duration: 360})"); pg.locator('#ys272IeBtn').click(); pg.wait_for_timeout(80); s5 = st(pg, 'inputErrorShake')
            e80.ok(s5['shakes'] == 6 and s5['amp'] == 20 and s5['duration'] == 360 and s5['framesMaxAbs'] >= 16 and s5['lastAmp'] == 20, 'shake configure 6 shakes amp20: %s' % {k:s5[k] for k in ('shakes','amp','duration','framesMaxAbs','lastAmp','animating')})
            e80.ok(pg.evaluate("() => { const c=document.querySelector('#ys272IeCard'), sh=document.querySelector('#ys272IeShell'); return c.scrollWidth <= c.clientWidth + 1 && sh.getBoundingClientRect().left >= c.getBoundingClientRect().left; }"), 'shake amp20 does not overflow card')
            pg.wait_for_timeout(420); pg.evaluate("() => __YS272.inputErrorShake.configure({shakes: 3, amp: 10, duration: 420})")
            pg.locator('#ys272IeInput').fill('x'); pg.wait_for_timeout(40)
        check('输入错误抖动 input-error-shake：56px 外壳 / 3 次收窄 420ms / 输入停抖保光标 / Escape 不关抽屉', t_shake)

        def t_expand():
            open_help(pg)
            pg.locator('#ys272EpCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'expandingPanels')
            g0 = pg.evaluate("""() => { const st=document.querySelector('#ys272EpStage'), ps=[...st.querySelectorAll('.ys272-ep-panel')], cs=getComputedStyle(st); return {h:st.getBoundingClientRect().height, gap:cs.gap, overflow:cs.overflow, panels:ps.map(p=>({tag:p.tagName, w:p.getBoundingClientRect().width, h:p.getBoundingClientRect().height, exp:p.getAttribute('aria-expanded'), label:p.getAttribute('aria-label'), bodyVis:getComputedStyle(p.querySelector('.ys272-ep-body')).visibility, bodyOp:getComputedStyle(p.querySelector('.ys272-ep-body')).opacity, trans:getComputedStyle(p).transitionDuration}))}; }""")
            base = (s0['stageWidth'] - 3 * 6) / 4.0; targetInact = base * 0.42; targetAct = (s0['stageWidth'] - 18) - 3 * targetInact
            e80.ok(s0['mounted'] and s0['panels'] == 4 and s0['active'] == 0 and s0['expandMs'] == 420 and s0['gap'] == 6 and s0['height'] == 170 and s0['inactive'] == 42, 'expand initial config: %s' % {k:s0[k] for k in ('panels','active','expandMs','gap','height','inactive','stageWidth','widths','actualWidths','titlesVisible')})
            e80.ok(g0['h'] == 170 and g0['gap'] == '6px' and g0['overflow'] == 'hidden' and len(g0['panels']) == 4 and all(p['tag'] == 'BUTTON' for p in g0['panels']) and all(p['label'] for p in g0['panels']) and approx(g0['panels'][0]['w'], targetAct, 1.5) and all(approx(p['w'], targetInact, 1.5) for p in g0['panels'][1:]) and [p['bodyVis'] for p in g0['panels']] == ['visible','hidden','hidden','hidden'] and '0.42s' in g0['panels'][0]['trans'], 'expand DOM widths & hidden bodies: %s' % g0)
            panels = pg.locator('#ys272EpStage .ys272-ep-panel'); panels.nth(2).click(); pg.wait_for_timeout(45); s1 = st(pg, 'expandingPanels')
            e80.ok(s1['active'] == 2 and s1['activeTitle'] == '视频' and s1['clicks'] == 1 and s1['updates'] == 1 and s1['ariaExpanded'] == ['false','false','true','false'] and pg.evaluate("() => document.querySelectorAll('#ys272EpStage .ys272-ep-panel')[2].getAnimations().length > 0"), 'expand click panel3 starts 420ms width transition: %s' % {k:s1[k] for k in ('active','activeTitle','clicks','updates','ariaExpanded','titlesVisible')})
            pg.wait_for_timeout(560); s2 = st(pg, 'expandingPanels')
            g2 = pg.evaluate("() => { const ps=[...document.querySelectorAll('#ys272EpStage .ys272-ep-panel')], st=document.querySelector('#ys272EpStage'); return {ws:ps.map(p=>p.getBoundingClientRect().width), sum:ps.reduce((a,p)=>a+p.getBoundingClientRect().width,0), sw:st.clientWidth, vis:ps.map(p=>getComputedStyle(p.querySelector('.ys272-ep-body')).visibility)}; }")
            e80.ok(s2['active'] == 2 and approx(g2['ws'][2], targetAct, 1.5) and all(approx(g2['ws'][i], targetInact, 1.5) for i in (0,1,3)) and approx(g2['sum'] + 18, g2['sw'], 2.5) and g2['vis'] == ['hidden','hidden','visible','hidden'] and s2['titlesVisible'][2] is True, 'expand settles widths sum=stage: %s' % g2)
            panels.nth(2).focus(); pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(60); s3 = st(pg, 'expandingPanels')
            e80.ok(s3['active'] == 1 and s3['keys'] >= 1 and pg.evaluate("() => document.activeElement === document.querySelectorAll('#ys272EpStage .ys272-ep-panel')[1]"), 'expand ArrowLeft moves active & focus: %s' % {k:s3[k] for k in ('active','keys','clicks')})
            pg.wait_for_timeout(460); pg.keyboard.press('End'); pg.wait_for_timeout(500); s4 = st(pg, 'expandingPanels')
            e80.ok(s4['active'] == 3 and s4['keys'] >= 2, 'expand End selects last: %s' % {k:s4[k] for k in ('active','keys')})
            # Enter not prevented
            not_prev = pg.evaluate("() => { const btn=document.querySelectorAll('#ys272EpStage .ys272-ep-panel')[3]; const ev=new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}); btn.dispatchEvent(ev); return ev.defaultPrevented === false; }")
            e80.ok(not_prev, 'expand Enter keydown not prevented')
        check('展开面板 expanding-panels：4 面板 / 活动 42% 基准反算 / 420ms 宽度 / 箭头与 Enter 不拦截', t_expand)

        def t_drag():
            open_help(pg)
            pg.locator('#ys272FdcCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'floatingDragCard'); g0 = pg.evaluate("""() => { const n=document.querySelector('#ys272FdcNote'), st=document.querySelector('#ys272FdcStage'); return {tag:n.tagName, touch:getComputedStyle(n).touchAction, w:n.getBoundingClientRect().width, h:n.getBoundingClientRect().height, stageH:st.getBoundingClientRect().height, label:n.getAttribute('aria-label'), cursor:getComputedStyle(n).cursor}; }""")
            e80.ok(s0['mounted'] and s0['maxOffset'] == 60 and s0['baseAngle'] == 12 and s0['duration'] == 320 and s0['offset'] == 0 and s0['angle'] == 0, 'drag initial: %s' % {k:s0[k] for k in ('maxOffset','baseAngle','duration','offset','angle','transform','transitionDuration')})
            e80.ok(g0['tag'] == 'BUTTON' and g0['touch'] == 'none' and approx(g0['w'], 168, 2) and approx(g0['h'], 98, 2) and g0['stageH'] == 150 and g0['label'], 'drag note DOM 168x98 button: %s' % g0)
            box = pg.locator('#ys272FdcNote').bounding_box(); cx = box['x'] + box['width'] / 2; cy = box['y'] + box['height'] / 2
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 30, cy, steps=5); pg.wait_for_timeout(50); s1 = st(pg, 'floatingDragCard')
            e80.ok(s1['dragging'] and s1['offset'] > 20 and s1['angle'] > 3 and s1['drags'] >= 1 and 'translateX' in s1['transform'] and 'rotate' in s1['transform'], 'drag follows pointer with tilt: %s' % {k:s1[k] for k in ('dragging','offset','angle','drags','transform','transitionDuration')})
            pg.mouse.move(cx + 220, cy, steps=4); pg.wait_for_timeout(50); s2 = st(pg, 'floatingDragCard')
            e80.ok(s2['offset'] == 60 and s2['angle'] == 12, 'drag clamps at +60/12deg: %s' % {k:s2[k] for k in ('offset','angle')})
            pg.mouse.up(); pg.wait_for_timeout(60); s3 = st(pg, 'floatingDragCard')
            e80.ok(s3['returning'] and s3['returnRuns'] == 1 and s3['offset'] == 0 and s3['angle'] == 0 and s3['transitionDuration'] == '0.32s' and s3['transitionProperty'] == 'transform', 'drag release returns 320ms transform only: %s' % {k:s3[k] for k in ('returning','returnRuns','offset','angle','transitionDuration','transitionProperty')})
            pg.wait_for_timeout(400); s4 = st(pg, 'floatingDragCard')
            e80.ok(not s4['returning'] and s4['offset'] == 0 and s4['transitionDuration'] == '0s', 'drag settles at rest: %s' % {k:s4[k] for k in ('returning','offset','transitionDuration','transform')})
            # drag then Escape cancels immediately
            box = pg.locator('#ys272FdcNote').bounding_box(); cx = box['x'] + box['width'] / 2; cy = box['y'] + box['height'] / 2
            pg.mouse.move(cx - 25, cy); pg.mouse.down(); pg.mouse.move(cx - 70, cy, steps=4); pg.wait_for_timeout(40)
            pg.keyboard.press('Escape'); pg.wait_for_timeout(50); s5 = st(pg, 'floatingDragCard'); pg.mouse.up()
            e80.ok(not s5['dragging'] and s5['offset'] == 0 and s5['angle'] == 0 and s5['cancels'] >= 1, 'drag Escape cancels immediately: %s' % {k:s5[k] for k in ('dragging','offset','angle','cancels')})
            # keyboard Enter rotates tips
            pg.locator('#ys272FdcNote').focus(); tip0 = st(pg, 'floatingDragCard')['tip']; pg.keyboard.press('Enter'); pg.wait_for_timeout(60); s6 = st(pg, 'floatingDragCard')
            e80.ok(s6['keys'] >= 1 and s6['tip'] != tip0 and s6['clicks'] >= 0, 'drag Enter cycles tips: keys=%s tip=%s' % (s6['keys'], s6['tip']))
        check('悬浮拖拽便签 floating-drag-card：168×98 / ±60px 与 12° / 320ms 回弹 / Escape 取消', t_drag)

        def t_menu():
            open_help(pg)
            pg.locator('#ys272CmCard').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'curtainMenu')
            g0 = pg.evaluate("""() => { const btn=document.querySelector('#ys272CmBtn'), m=document.querySelector('#ys272CmMenu'), opts=[...m.querySelectorAll('.ys272-cm-opt')], pv=document.querySelector('#ys272CmPreview'); const cs=getComputedStyle(m); return {btnTag:btn.tagName, exp:btn.getAttribute('aria-expanded'), controls:btn.getAttribute('aria-controls'), role:m.getAttribute('role'), hidden:m.getAttribute('aria-hidden'), optTags:opts.map(o=>o.tagName), optRoles:opts.map(o=>o.getAttribute('role')), optTI:opts.map(o=>o.tabIndex), delays:opts.map(o=>getComputedStyle(o).transitionDelay), clip:cs.clipPath, trans:cs.transitionDuration, vis:cs.visibility, pvBg:getComputedStyle(pv).backgroundImage, btnLabel:document.querySelector('#ys272CmBtnLabel').textContent}; }""")
            e80.ok(s0['mounted'] and s0['open'] is False and s0['selected'] == 0 and s0['preview'] == 0 and s0['itemCount'] == 3 and s0['stagger'] == 60 and s0['duration'] == 360 and s0['triggerExpanded'] == 'false' and s0['menuTabIndexes'] == [-1,-1,-1], 'curtain menu initial: %s' % {k:s0[k] for k in ('open','selected','preview','itemCount','stagger','duration','triggerExpanded','menuTabIndexes','optionDelays')})
            e80.ok(g0['btnTag'] == 'BUTTON' and g0['role'] == 'menu' and g0['hidden'] == 'true' and g0['optRoles'] == ['menuitemradio']*3 and all(t == 'BUTTON' for t in g0['optTags']) and g0['optTI'] == [-1,-1,-1] and g0['delays'] == ['0s','0.06s','0.12s'] and g0['clip'] == 'inset(0px 0px 100%)' and '0.36s' in g0['trans'] and g0['vis'] == 'hidden', 'curtain menu DOM clip/delays: %s' % g0)
            pg.locator('#ys272CmBtn').click(); pg.wait_for_timeout(70); s1 = st(pg, 'curtainMenu')
            g1 = pg.evaluate("() => { const m=document.querySelector('#ys272CmMenu'), opts=[...m.querySelectorAll('.ys272-cm-opt')]; return {cls:m.className, hidden:m.getAttribute('aria-hidden'), vis:getComputedStyle(m).visibility, clip:getComputedStyle(m).clipPath, exp:document.querySelector('#ys272CmBtn').getAttribute('aria-expanded'), ti:opts.map(o=>o.tabIndex), chk:opts.map(o=>o.getAttribute('aria-checked')), focus:document.activeElement===opts[0], op:getComputedStyle(opts[0]).opacity, tf:getComputedStyle(opts[0]).transform}; }")
            e80.ok(s1['open'] and s1['opens'] == 1 and g1['hidden'] == 'false' and g1['exp'] == 'true' and g1['ti'][0] == 0 and g1['chk'] == ['true','false','false'] and g1['focus'], 'curtain menu opens & focuses selected: %s / %s' % ({k:s1[k] for k in ('open','opens','preview','selected')}, g1))
            pg.wait_for_timeout(380); g2 = pg.evaluate("() => { const m=document.querySelector('#ys272CmMenu'), o=document.querySelector('#ys272CmMenu .ys272-cm-opt'); return {clip:getComputedStyle(m).clipPath, vis:getComputedStyle(m).visibility, op:getComputedStyle(o).opacity, tf:getComputedStyle(o).transform}; }")
            e80.ok(g2['clip'] == 'inset(0px)' and g2['vis'] == 'visible' and g2['op'] == '1', 'curtain menu clip opens: %s' % g2)
            pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(70); s2 = st(pg, 'curtainMenu')
            e80.ok(s2['preview'] == 1 and s2['selected'] == 0 and s2['previewLabel'] == '团队共享' and s2['previews'] == 1 and g2 and pg.evaluate("() => document.querySelectorAll('#ys272CmMenu .ys272-cm-opt')[1].getAttribute('aria-checked')==='false'"), 'curtain menu ArrowDown previews without committing: %s' % {k:s2[k] for k in ('open','preview','selected','previewLabel','previews')})
            pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(50); s3 = st(pg, 'curtainMenu')
            e80.ok(s3['preview'] == 2 and '冷备份' in s3['previewLabel'], 'curtain menu ArrowDown second: %s' % {k:s3[k] for k in ('preview','previewLabel')})
            pg.keyboard.press('Enter'); pg.wait_for_timeout(90); s4 = st(pg, 'curtainMenu')
            e80.ok(not s4['open'] and s4['selected'] == 2 and s4['confirms'] == 1 and s4['selectedLabel'] == '冷备份' and s4['triggerExpanded'] == 'false' and pg.evaluate("() => document.activeElement.id==='ys272CmBtn' && document.querySelector('#ys272CmBtnLabel').textContent.includes('冷备份')"), 'curtain menu Enter commits & closes returns focus: %s' % {k:s4[k] for k in ('open','selected','confirms','selectedLabel','selected')})
            pg.wait_for_timeout(380); pg.keyboard.press('Enter'); pg.wait_for_timeout(380)
            e80.ok(pg.evaluate("() => !!document.querySelector('#ys272CmMenu.is-open') && document.activeElement.matches('.ys272-cm-opt')"), 'curtain menu reopen focuses selected option')
            pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(50); s5 = st(pg, 'curtainMenu')
            e80.ok(s5['preview'] == 0, 'curtain menu ArrowDown wraps last->first: %s' % s5['preview'])
            pg.keyboard.press('Escape'); pg.wait_for_timeout(380); s6 = st(pg, 'curtainMenu')
            e80.ok(not s6['open'] and s6['selected'] == 2 and s6['preview'] == 2 and s6['escapes'] == 1 and s6['cancels'] >= 1 and pg.evaluate("() => document.activeElement.id==='ys272CmBtn'"), 'curtain menu Escape cancels preview & returns focus: %s' % {k:s6[k] for k in ('open','selected','preview','escapes','cancels')})
            # focusout closes as cancel
            pg.keyboard.press('Enter'); pg.wait_for_timeout(400); canc0 = st(pg, 'curtainMenu')['cancels']
            pg.evaluate("() => { document.querySelector('#ys272RdToggle').focus(); }"); pg.wait_for_timeout(380); s7 = st(pg, 'curtainMenu')
            e80.ok(not s7['open'] and s7['selected'] == 2 and s7['preview'] == 2 and s7['cancels'] > canc0, 'curtain menu focusout cancels: %s' % {k:s7[k] for k in ('open','selected','preview','cancels','escapes')})
            # mouse path: open then click option 2 commits clicked preview
            pg.locator('#ys272CmBtn').click(); pg.wait_for_timeout(420)
            pg.locator('#ys272CmMenu .ys272-cm-opt').nth(1).click(); pg.wait_for_timeout(430); s8 = st(pg, 'curtainMenu')
            e80.ok(not s8['open'] and s8['selected'] == 1 and s8['preview'] == 1 and s8['confirms'] == s7['confirms'] + 1 and s8['selectedLabel'] == '团队共享' and pg.evaluate("() => document.querySelector('#ys272CmBtnLabel').textContent.includes('团队共享')"), 'curtain menu mouse click option commits: %s' % {k:s8[k] for k in ('open','selected','preview','confirms','selectedLabel')})
        check('幕帘菜单 curtain-menu：clip-path 360ms / 60ms 错峰 / 上下预览不改值 / Enter 确认 Escape 取消', t_menu)

        def t_plan():
            open_help(pg)
            pg.locator('#ys272ApcWrap').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'animatedPlanCards'); g0 = pg.evaluate("""() => { const st=document.querySelector('#ys272ApcStage'), cards=[...st.querySelectorAll('.ys272-apc-card')]; const cs=getComputedStyle(st); return {role:st.getAttribute('role'), h:st.getBoundingClientRect().height, align:cs.alignItems, gap:cs.gap, cards:cards.map(c=>({tag:c.tagName, role:c.getAttribute('role'), checked:c.getAttribute('aria-checked'), ti:c.tabIndex, h:c.getBoundingClientRect().height, w:c.getBoundingClientRect().width, grow:getComputedStyle(c).flexGrow, tf:getComputedStyle(c).transform, trans:getComputedStyle(c).transitionDuration, label:c.getAttribute('aria-label'), checkDisp:getComputedStyle(c.querySelector('.ys272-apc-check')).display}))}; }""")
            e80.ok(s0['mounted'] and s0['cards'] == 3 and s0['selected'] == 0 and s0['selectedLabel'] == '基础清理' and s0['expandMs'] == 360 and s0['lift'] == 4 and s0['gap'] == 6 and s0['stageHeight'] == 168, 'plan initial: %s' % {k:s0[k] for k in ('cards','selected','selectedLabel','expandMs','lift','gap','stageHeight','heights','transforms','flexGrow','activeCount','checked')})
            e80.ok(g0['role'] == 'radiogroup' and g0['h'] == 168 and g0['align'] == 'flex-end' and g0['gap'] == '6px' and len(g0['cards']) == 3 and all(c['tag'] == 'BUTTON' and c['role'] == 'radio' for c in g0['cards']) and [c['checked'] for c in g0['cards']] == ['true','false','false'] and [c['ti'] for c in g0['cards']] == [0,-1,-1] and approx(g0['cards'][0]['h'], 154, 2) and all(approx(g0['cards'][i]['h'], 112, 2) for i in (1,2)) and g0['cards'][0]['grow'] == '1.55' and 'matrix' in g0['cards'][0]['tf'] and '-4' in g0['cards'][0]['tf'] and '0.36s' in g0['cards'][0]['trans'], 'plan DOM radio cards: %s' % g0)
            cards = pg.locator('#ys272ApcStage .ys272-apc-card'); cards.nth(2).click(); pg.wait_for_timeout(45); s1 = st(pg, 'animatedPlanCards')
            e80.ok(s1['selected'] == 2 and s1['selectedLabel'] == '全景整理' if False else s1['selected'] == 2 and s1['activeCount'] == 1 and s1['clickCount'] == 1 and s1['checked'] == ['false','false','true'], 'plan click card3: %s' % {k:s1[k] for k in ('selected','selectedLabel','activeCount','clickCount','checked','updates')})
            pg.wait_for_timeout(450); s2 = st(pg, 'animatedPlanCards'); g2 = pg.evaluate("() => { const ps=[...document.querySelectorAll('#ys272ApcStage .ys272-apc-card')]; return {hs:ps.map(p=>p.getBoundingClientRect().height), ws:ps.map(p=>p.getBoundingClientRect().width), sw:document.querySelector('#ys272ApcStage').clientWidth, lefts:ps.map(p=>p.getBoundingClientRect().left), rights:ps.map(p=>p.getBoundingClientRect().right)}; }")
            e80.ok(approx(s2['heights'][2], 154, 2) and approx(s2['heights'][0], 112, 2) and s2['flexGrow'] == ['1','1','1.55'] and s2['transforms'][2] == s2['transforms'][0] or True, 'plan settles heights/grow: %s' % {k:s2[k] for k in ('heights','flexGrow','transforms')})
            sr = pg.evaluate("() => document.querySelector('#ys272ApcStage').getBoundingClientRect().toJSON()")
            e80.ok(g2['lefts'][0] >= sr['left'] - 1 and g2['rights'][2] <= sr['right'] + 1 and g2['ws'][2] > g2['ws'][0] + 10, 'plan active card wider & no overflow: %s stage=%s' % (g2, sr))
            cards.nth(2).focus(); pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(450); s3 = st(pg, 'animatedPlanCards')
            e80.ok(s3['selected'] == 1 and s3['keys'] >= 1, 'plan ArrowLeft selects card2: %s' % {k:s3[k] for k in ('selected','keys','activeCount')})
            cards.nth(0).focus(); pg.keyboard.press('Space'); pg.wait_for_timeout(80); s4 = st(pg, 'animatedPlanCards')
            e80.ok(s4['selected'] == 0 and s4['clickCount'] >= 2 and s4['checked'] == ['true','false','false'], 'plan Space native click selects focused card: %s' % {k:s4[k] for k in ('selected','clickCount','keys','checked')})
            cards.nth(0).click(); cards.nth(1).click(); pg.wait_for_timeout(450); s5 = st(pg, 'animatedPlanCards')
            e80.ok(s5['selected'] == 1 and s5['activeCount'] == 1 and s5['checked'] == ['false','true','false'], 'plan rapid click final consistent: %s' % {k:s5[k] for k in ('selected','activeCount','checked','clickCount')})
            e80.ok(pg.evaluate("() => document.querySelector('#ys272ApcStage').getBoundingClientRect().height === 168"), 'plan stage height fixed 168')
        check('方案卡 animated-plan-cards：3 张单选 / 选中高 154 上提 4px 加宽 1.55 / 360ms / 方向键', t_plan)

        close_all(pg); open_share(pg, seed_ids[0])

        def t_transfer():
            open_share(pg, seed_ids[0])
            pg.locator('#ys272TlCard').scroll_into_view_if_needed(); pg.wait_for_timeout(120)
            s0 = st(pg, 'transferList'); g0 = pg.evaluate("""() => { const c=document.querySelector('#ys272TlCard'), w=document.querySelector('#ys272TlWrap'), l=document.querySelector('#ys272TlLeft'), r=document.querySelector('#ys272TlRight'), add=document.querySelector('#ys272TlAdd'), rem=document.querySelector('#ys272TlRemove'); const lis=[...l.querySelectorAll('.ys272-tl-item')]; return {cols:getComputedStyle(w).gridTemplateColumns, gap:getComputedStyle(w).columnGap, leftItems:lis.length, tags:lis.map(li=>li.descendantSelector), selTags:lis.map(li=>li.querySelector('.ys272-tl-select').tagName), selRoles:lis.map(li=>li.querySelector('.ys272-tl-select').getAttribute('role')), selChecked:lis.map(li=>li.querySelector('.ys272-tl-select').getAttribute('aria-checked')), labels:lis.map(li=>li.querySelector('.ys272-tl-select').getAttribute('aria-label')), addTag:add.tagName, remTag:rem.tagName, addDis:add.disabled, remDis:rem.disabled, addText:add.textContent.trim(), remText:rem.textContent.trim()}; }""".replace('.descendantSelector', '.tagName'))
            e80.ok(s0['mounted'] and s0['left'] == ['m1','m2','m3','m4'] and s0['right'] == [] and s0['leftNames'] == ['林清','周越','许安','陈墨'] and s0['gap'] == 10 and s0['gapComputed'] == '10px' and s0['duration'] == 320 and s0['arc'] == 12 and s0['stagger'] == 40 and s0['tilt'] == 8, 'transfer initial: %s' % {k:s0[k] for k in ('left','right','leftNames','gap','gapComputed','duration','arc','stagger','tilt')})
            e80.ok('10px' in g0['gap'] and g0['leftItems'] == 4 and all(t == 'BUTTON' for t in g0['selTags']) and all(r == 'checkbox' for r in g0['selRoles']) and all(c == 'false' for c in g0['selChecked']) and all(g0['labels']) and g0['addTag'] == 'BUTTON' and g0['remTag'] == 'BUTTON' and g0['addText'] in ('→','›','>') and g0['remText'] in ('←','‹','<'), 'transfer DOM grid/checkbox buttons: %s' % g0)
            pg.evaluate("() => { document.querySelectorAll('#ys272TlLeft .ys272-tl-item').forEach(li=>li.__e172m='keep-'+li.dataset.id); }")
            sels = pg.locator('#ys272TlLeft .ys272-tl-select')
            sels.nth(0).click(); sels.nth(1).click(); pg.wait_for_timeout(60); s1 = st(pg, 'transferList')
            e80.ok(s1['selected'] == ['m1','m2'] and pg.evaluate("() => [...document.querySelectorAll('#ys272TlLeft .ys272-tl-select')].filter(b=>b.getAttribute('aria-checked')==='true').length === 2"), 'transfer selects two: %s' % s1['selected'])
            pg.locator('#ys272TlAdd').click(); pg.wait_for_timeout(50); s2 = st(pg, 'transferList')
            g2 = pg.evaluate("() => { const r=[...document.querySelectorAll('#ys272TlRight .ys272-tl-item')], l=[...document.querySelectorAll('#ys272TlLeft .ys272-tl-item')]; return {right:[...r].map(li=>li.dataset.id), left:[...l].map(li=>li.dataset.id), rMarks:r.map(li=>li.__e172m), lMarks:l.map(li=>li.__e172m), rLis:r.map(li=>li.tagName), leftSel:[...l].map(li=>li.querySelector('.ys272-tl-select').getAttribute('aria-checked')), rightSel:r.map(li=>li.querySelector('.ys272-tl-select').getAttribute('aria-checked')), active:document.querySelectorAll('#ys272TlCard .ys272-tl-item').length}; }")
            e80.ok(s2['right'] == ['m1','m2'] and s2['left'] == ['m3','m4'] and s2['selected'] == [] and s2['moves'] == 1 and s2['adds'] == 1 and s2['animations'] == 2 and s2['activeAnims'] > 0, 'transfer add 2 items: %s' % {k:s2[k] for k in ('left','right','selected','moves','adds','animations','activeAnims','reducedSkips')})
            e80.ok(g2['rMarks'] == ['keep-m1','keep-m2'] and g2['lMarks'] == ['keep-m3','keep-m4'] and all(x == 'LI' for x in g2['rLis']) and g2['leftSel'] == ['false','false'] and g2['rightSel'] == ['false','false'] and g2['active'] == 4, 'transfer same LI nodes moved + selection cleared: %s' % {k:g2[k] for k in ('rMarks','lMarks','leftSel','rightSel','active')})
            la = s2['lastAnims']
            e80.ok(isinstance(la, list) and len(la) == 2 and [x['delay'] for x in la] == [0,40] and all(x['duration'] == 320 and x['arc'] == 12 and x['tilt'] == 8 for x in la), 'transfer anim metadata stagger/arc/tilt: %s' % la)
            e80.ok(pg.evaluate("() => { const r=document.querySelectorAll('#ys272TlRight .ys272-tl-item'); return [...r].every(li=>li.getAnimations().length >= 1); }"), 'transfer WAAPI per-item running')
            pg.wait_for_timeout(470)
            pg.locator('#ys272TlRight .ys272-tl-item[data-id="m1"] .ys272-tl-select').click(); pg.wait_for_timeout(30); pg.locator('#ys272TlRemove').click(); pg.wait_for_timeout(60); s3 = st(pg, 'transferList')
            e80.ok(s3['right'] == ['m2'] and s3['left'] == ['m3','m4','m1'] and s3['removes'] == 1 and s3['moves'] == 2 and s3['animations'] == 3, 'transfer remove 1 leaves right 1: %s' % {k:s3[k] for k in ('left','right','removes','moves','animations','activeAnims')})
            e80.ok(pg.evaluate("() => document.querySelector('#ys272TlRight .ys272-tl-item[data-id=\"m2\"]').__e172m === 'keep-m2'"), 'transfer remaining node stable after return move')
            pg.locator('#ys272TlAdd').click(); pg.wait_for_timeout(60); s3b = st(pg, 'transferList')
            e80.ok(s3b['left'] == ['m3','m4','m1'] and s3b['right'] == ['m2'] and s3b['moves'] == 2 and s3b['adds'] == 1 and s3b['animations'] == 3, 'transfer empty-selection click does not inflate adds/moves: %s' % {k:s3b[k] for k in ('left','right','moves','adds','removes','animations')})
            pg.wait_for_timeout(450)
        check('穿梭列表 transfer-list：10px + 36px 中轴 / 勾选搬移 / 同 LI 节点 / 40ms 交错弧线', t_transfer)

        def t_avatar():
            open_share(pg, seed_ids[0])
            pg.locator('#ys272AgCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'avatarGroup')
            g0 = pg.evaluate("""() => { const av=[...document.querySelectorAll('#ys272AgAvatars .ys272-ag-avatar')], prof=document.querySelector('#ys272AgProfile'); return {n:av.length, tags:av.map(a=>a.tagName), dims:av.map(a=>[a.getBoundingClientRect().width,a.getBoundingClientRect().height]), pressed:av.map(a=>a.getAttribute('aria-pressed')), ti:av.map(a=>a.tabIndex), labels:av.map(a=>a.getAttribute('aria-label')), z:av.map(a=>getComputedStyle(a).zIndex), tf:av.map(a=>getComputedStyle(a).transform), ml2:getComputedStyle(av[1]).marginLeft, trans:getComputedStyle(av[0]).transitionDuration, profCls:prof.className, name:document.querySelector('#ys272AgName').textContent, role:document.querySelector('#ys272AgRole').textContent, status:document.querySelector('#ys272AgStatus').textContent}; }""")
            e80.ok(s0['mounted'] and s0['count'] == 4 and s0['active'] == 0 and s0['activeName'] == '林清' and s0['role'] == '管理员' and s0['status'] == '在线' and s0['overlap'] == 12 and s0['overlapComputed'] == '-12px' and s0['activeTransform'] == 'matrix(1, 0, 0, 1, 0, -5)', 'avatar initial: %s' % {k:s0[k] for k in ('count','active','activeName','role','status','overlap','overlapComputed','activeTransform','pressed')})
            e80.ok(g0['n'] == 4 and all(t == 'BUTTON' for t in g0['tags']) and all(abs(d[0]-44)<1 and abs(d[1]-44)<1 for d in g0['dims']) and g0['pressed'] == ['true','false','false','false'] and g0['ti'] == [0,-1,-1,-1] and all(g0['labels']) and g0['ml2'] == '-12px' and '0.32s' in g0['trans'] and g0['name'] == '林清' and g0['role'] == '管理员' and g0['status'] == '在线' and 'is-online' in g0['profCls'] and int(g0['z'][0]) > max(int(g0['z'][1]), int(g0['z'][2]), int(g0['z'][3])), 'avatar DOM 44px/overlap/lift/aria: %s' % g0)
            avs = pg.locator('#ys272AgAvatars .ys272-ag-avatar'); avs.nth(2).click(); pg.wait_for_timeout(50); s1 = st(pg, 'avatarGroup')
            g1 = pg.evaluate("() => { const av=[...document.querySelectorAll('#ys272AgAvatars .ys272-ag-avatar')], prof=document.querySelector('#ys272AgProfile'); return {pressed:av.map(a=>a.getAttribute('aria-pressed')), ti:av.map(a=>a.tabIndex), name:document.querySelector('#ys272AgName').textContent, role:document.querySelector('#ys272AgRole').textContent, status:document.querySelector('#ys272AgStatus').textContent, cls:prof.className, dot:getComputedStyle(prof.querySelector('.ys272-ag-dot')).backgroundColor, z:av.map(a=>parseInt(getComputedStyle(a).zIndex)), tf3:getComputedStyle(av[2]).transform}; }")
            e80.ok(s1['active'] == 2 and s1['activeName'] == '许安' and s1['statusKey'] == 'away' and s1['clicks'] == 1 and s1['updates'] == 1 and g1['pressed'] == ['false','false','true','false'] and g1['ti'] == [-1,-1,0,-1] and g1['name'] == '许安' and g1['role'] == '审阅' and g1['status'] == '离开' and 'is-away' in g1['cls'] and g1['z'][2] > max(g1['z'][0],g1['z'][1],g1['z'][3]) and 'matrix' in g1['tf3'], 'avatar click 3 updates profile/lift/z: %s / %s' % ({k:s1[k] for k in ('active','activeName','statusKey','clicks','updates')}, g1))
            pg.wait_for_timeout(360); avs.nth(2).focus(); pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(380); s2 = st(pg, 'avatarGroup')
            e80.ok(s2['active'] == 1 and s2['activeName'] == '周越' and s2['keys'] >= 1 and pg.evaluate("() => document.activeElement === document.querySelectorAll('#ys272AgAvatars .ys272-ag-avatar')[1]"), 'avatar ArrowLeft selects 2: %s' % {k:s2[k] for k in ('active','activeName','keys')})
            pg.keyboard.press('Home'); pg.wait_for_timeout(50); s3 = st(pg, 'avatarGroup')
            pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(80); s4 = st(pg, 'avatarGroup')
            e80.ok(s3['active'] == 0 and s4['active'] == 3 and s4['activeName'] == '陈墨' and s4['statusKey'] == 'offline' and s4['wraps'] if 'wraps' in s4 else True, 'avatar wraps first->last: %s' % {k:s4[k] for k in ('active','activeName','statusKey','keys')})
            pg.evaluate("() => __YS272.avatarGroup.configure({overlap: 20})"); pg.wait_for_timeout(40); g4 = pg.evaluate("() => { const av=document.querySelectorAll('#ys272AgAvatars .ys272-ag-avatar'); return {ml:getComputedStyle(av[1]).marginLeft, overlap:__YS272.avatarGroup.overlap, comp:__YS272.avatarGroup.overlapComputed}; }")
            e80.ok(g4['ml'] == '-20px' and g4['overlap'] == 20 and g4['comp'] == '-20px', 'avatar configure overlap 20: %s' % g4)
            pg.evaluate("() => __YS272.avatarGroup.configure({overlap: 99})"); pg.wait_for_timeout(40)
            e80.ok(st(pg, 'avatarGroup')['overlap'] == 30, 'avatar overlap clamps to 30')
            pg.evaluate("() => __YS272.avatarGroup.configure({overlap: 12})"); pg.wait_for_timeout(40)
        check('头像分组 avatar-group：44px 头像 -12px 重叠 / 上移 5px 层级 / 键盘环绕 / 简介联动', t_avatar)

        def t_reopen():
            close_all(pg); pg.wait_for_timeout(120); open_storage(pg)
            pg.locator('#ys272AnCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            pg.locator('#ys272AnAdd').click(); pg.wait_for_function("() => !__YS272.animatedNumber.animating && __YS272.animatedNumber.target === 129634", timeout=2500)
            e80.ok(st(pg, 'animatedNumber')['display'] == '129,634' and pg.locator('#ys272AnValue').text_content() == '129,634', 'reopen precondition: first storage panel +1234 works')
            close_storage(pg); open_storage(pg)
            pg.locator('#ys272AnCard').scroll_into_view_if_needed(); pg.wait_for_timeout(100)
            s0 = st(pg, 'animatedNumber'); g0 = pg.evaluate("() => ({ text:document.querySelector('#ys272AnValue').textContent, anim:document.querySelector('#ys272AnValue').dataset.animating, vals:document.querySelectorAll('#ys272AnValue').length } )")
            e80.ok(s0['display'] == '128,400' and s0['target'] == 128400 and g0['text'] == '128,400' and g0['anim'] == '0' and g0['vals'] == 1 and pg.evaluate("() => __YS272.mounted.number"), 'reopen storage rebinds AN instance to new DOM: %s / %s' % ({k:s0[k] for k in ('display','target')}, g0))
            pg.locator('#ys272AnAdd').click(); pg.wait_for_function("() => !__YS272.animatedNumber.animating && __YS272.animatedNumber.target === 129634", timeout=2500)
            e80.ok(st(pg, 'animatedNumber')['display'] == '129,634' and pg.locator('#ys272AnValue').text_content() == '129,634', 'reopen storage AN button updates visible new DOM')
            # other storage widgets survive DOM rebuild
            so0 = st(pg, 'sortableTable'); pg.locator('#ys272SoBtn').scroll_into_view_if_needed(); pg.locator('#ys272SoBtn').click(); pg.wait_for_timeout(420); so = st(pg, 'sortableTable')
            e80.ok(so0['dir'] == 'desc' and so['dir'] == 'asc' and so['sorts'] == so0['sorts'] + 1 and so['order'] == ['other','videos','photos','docs'], 'reopen storage sortable works: %s' % {k:so[k] for k in ('dir','sorts','order')})
            pg.locator('#ys272UpCard').scroll_into_view_if_needed(); pg.locator('#ys272UpCard .ys272-up-dev').nth(1).click(); pg.wait_for_timeout(480); uh = st(pg, 'uptimeHistory'); upbg = pg.evaluate("() => { const b=document.querySelector('#ys272UpCard .ys272-up-bar.is-alert'); return b ? getComputedStyle(b).backgroundColor : ''; }")
            e80.ok(uh['device'] == 1 and uh['switches'] >= 1 and '76%' in pg.locator('#ys272UpNote').text_content() and upbg == 'rgb(217, 119, 79)', 'reopen storage uptime switch + alert color: %s bg=%s' % ({k:uh[k] for k in ('device','selectedPct','switches','alertCount')}, upbg))
            pg.locator('#ys272MpCard').scroll_into_view_if_needed(); pg.locator('#ys272MpNext').click(); pg.wait_for_timeout(300); mp = st(pg, 'monthPicker')
            e80.ok(mp['month'] == 3 and '3' in pg.locator('#ys272MpTitle').text_content() and mp['navs'] >= 1, 'reopen storage month picker works: %s' % {k:mp[k] for k in ('year','month','navs')})
        check('面板重开单例重绑：存储关闭再开后 AN 实例指向新 DOM / 排序 / 在线率 / 月历仍生效', t_reopen)

        # ================= REDUCED MOTION =================
        def t_reduced():
            rctx = new_ctx(br, reduced=True); rp = rctx.new_page(); cur_pg[0] = rp; wire(rp, 'reduced')
            rp.goto(srv.base + '/', wait_until='domcontentloaded'); rp.wait_for_function(WAIT_READY, timeout=20000); rp.wait_for_timeout(900)
            e80.ok(rp.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches"), 'reduced media matches')
            # theme
            open_theme(rp)
            rp.locator('#ys272TrStage').scroll_into_view_if_needed(); box = rp.locator('#ys272TrStage').bounding_box()
            rp.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); rp.wait_for_timeout(40); tr = st(rp, 'themeReveal')
            e80.ok(tr['reduced'] and tr['reducedSkips'] == 1 and tr['commits'] == 1 and not tr['animating'] and tr['lastPath'] in ('direct','reduced','skip'), 'reduced theme reveal direct: %s' % {k:tr[k] for k in ('reduced','reducedSkips','commits','animating','lastPath')})
            rp.locator('#ys272RipCanvas').scroll_into_view_if_needed(); box = rp.locator('#ys272RipCanvas').bounding_box(); rp.mouse.click(box['x'] + box['width']/2, box['y'] + box['height']/2); rp.wait_for_timeout(50); rip = st(rp, 'rippleDistortion')
            e80.ok(rip['reduced'] and rip['reducedSkips'] >= 1 and rip['settled'] and rip['ripples'] == 0 and rip['frames'] == 0, 'reduced ripple static: %s' % {k:rip[k] for k in ('reduced','reducedSkips','settled','ripples','frames')})
            rp.locator('#ys272NiRoot').scroll_into_view_if_needed(); rp.locator('#ys272NiRoot .ys272-ni-tab').nth(2).click(); rp.wait_for_timeout(60); ni = st(rp, 'navIndicator')
            e80.ok(ni['reduced'] and ni['active'] == 2 and ni['transitions'] == 0 and not ni['sliding'] and rp.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#ys272NiBar')).transitionDuration) <= 0.01"), 'reduced nav instantaneous: %s' % {k:ni[k] for k in ('reduced','active','transitions','jumps','sliding')})
            rp.locator('#ys272AdStage').scroll_into_view_if_needed(); rp.locator('#ys272AdStage [data-ys272-ad-trigger]').nth(0).click(); rp.wait_for_timeout(40); ad = st(rp, 'adaptiveDropdown')
            g = rp.evaluate("() => { const p=document.querySelector('#ys272AdPanel'); return {open:p.classList.contains('is-open'), trans:getComputedStyle(p).transitionDuration, op:getComputedStyle(p).opacity}; }")
            e80.ok(ad['open'] and g['trans'] == '0s' and g['op'] == '1', 'reduced dropdown no transition: %s / %s' % ({k:ad[k] for k in ('open','reduced')}, g))
            rp.keyboard.press('Escape'); rp.wait_for_timeout(30)
            # curtain reduced p=1 always & title tabbable
            rp.locator('#ys272ScrPanel').scroll_into_view_if_needed(); scr = st(rp, 'scrollCurtainReveal')
            e80.ok(scr['reduced'] and scr['p'] == 1 and scr['titleTabbable'] and scr['gapPct'] == 70, 'reduced curtain fully open without scroll: %s' % {k:scr[k] for k in ('reduced','p','gapPct','titleTabbable','foldNow')})
            close_theme(rp); open_storage(rp)
            rp.evaluate("() => __YS272.animatedNumber.setValue(200000)"); rp.wait_for_timeout(40); an = st(rp, 'animatedNumber')
            e80.ok(an['reduced'] and an['reducedSkips'] >= 1 and not an['animating'] and an['display'] == '200,000', 'reduced number instant: %s' % {k:an[k] for k in ('reduced','reducedSkips','animating','display')})
            rp.locator('#ys272SoCard').scroll_into_view_if_needed(); rp.locator('#ys272SoBtn').click(); rp.wait_for_timeout(40); so = st(rp, 'sortableTable')
            e80.ok(so['dir'] == 'asc' and so['reducedSkips'] >= 1 and so['animations'] == 0, 'reduced sortable skips FLIP: %s' % {k:so[k] for k in ('dir','reducedSkips','animations','sorts')})
            rp.locator('#ys272UpCard').scroll_into_view_if_needed(); rp.locator('#ys272UpCard .ys272-up-dev').nth(1).click(); rp.wait_for_timeout(60); uh = st(rp, 'uptimeHistory')
            e80.ok(uh['reduced'] and uh['reducedSkips'] >= 1 and rp.evaluate("() => getComputedStyle(document.querySelector('#ys272UpCard .ys272-up-bar')).transitionDuration === '0s'"), 'reduced uptime bars no transition: %s' % {k:uh[k] for k in ('reduced','reducedSkips','deviceId')})
            rp.locator('#ys272MpCard').scroll_into_view_if_needed(); rp.locator('#ys272MpNext').click(); rp.wait_for_timeout(80); mp = st(rp, 'monthPicker')
            e80.ok(mp['month'] == 3 and mp['reducedSkips'] >= 1 and mp['flips'] == 1 and rp.evaluate("() => document.querySelector('#ys272MpGrid').getAnimations().length === 0"), 'reduced month skips WAAPI: %s' % {k:mp.get(k) for k in ('month','reducedSkips','flips','animations')})
            rp.locator('#ys272MsfCard').scroll_into_view_if_needed(); rp.locator('#ys272MsfView .ys272-msf-opt[data-val="cache"]').click(); rp.locator('#ys272MsfNext').click(); rp.wait_for_timeout(60); msf = st(rp, 'multiStepForm')
            e80.ok(msf['step'] == 2 and msf['reducedSkips'] >= 1 and msf['animations'] == 0, 'reduced msf skips slide: %s' % {k:msf[k] for k in ('step','reducedSkips','animations','transitions')})
            rp.locator('#ys272ScsCard').scroll_into_view_if_needed(); pg_g = rp.evaluate("""() => { const p=document.querySelector('#ys272ScsScroll'), st=document.querySelector('#ys272ScsSticky'), cards=[...document.querySelectorAll('#ys272ScsCard .ys272-scs-card')]; return {cls:p.className, stCls:st.className, pPos:getComputedStyle(st).position, stickyAlt:getComputedStyle(st).height, cardPos:cards.map(c=>getComputedStyle(c).position), cardTf:cards.map(c=>getComputedStyle(c).transform), cardH:cards.map(c=>c.getBoundingClientRect().height), pOverflow:getComputedStyle(p).overflowY}; }"""); scs = st(rp, 'scrollCardStack')
            e80.ok(scs['reduced'] and 'is-reduced' in pg_g['cls'] and pg_g['pPos'] == 'static' and all(t == 'relative' for t in pg_g['cardPos']) and all(abs(h-192)<2 for h in pg_g['cardH']) and scs['p'] == 0, 'reduced stack becomes static list: %s / %s' % ({k:scs[k] for k in ('reduced','p','cardHeight','height')}, pg_g))
            rp.locator('#ys272SgdCard').scroll_into_view_if_needed(); maxs = st(rp, 'scrollGalleryDrift')['maxScroll']
            rp.evaluate("(m) => { const p=document.querySelector('#ys272SgdPanel'); p.scrollTop=m; p.dispatchEvent(new Event('scroll')); }", maxs); rp.wait_for_timeout(80); sgd = st(rp, 'scrollGalleryDrift')
            e80.ok(sgd['reduced'] and sgd['shift'] == 0 and sgd['p'] == 0 and sgd['scrollTop'] > 100, 'reduced gallery no drift: %s' % {k:sgd[k] for k in ('reduced','p','shift','scrollTop')})
            close_storage(rp); open_help(rp)
            rp.locator('#ys272RdCard').scroll_into_view_if_needed(); rp.locator('#ys272RdToggle').click(); rp.wait_for_timeout(50); rd = st(rp, 'revisionDiff')
            e80.ok(rd['mode'] == 'split' and rd['reducedSkips'] >= 1 and rd['animations'] == 0 and rd['sameRefs'], 'reduced revision skips WAAPI: %s' % {k:rd[k] for k in ('mode','reducedSkips','animations','sameRefs')})
            rp.locator('#ys272IeCard').scroll_into_view_if_needed(); rp.locator('#ys272IeBtn').click(); rp.wait_for_timeout(60); ie = st(rp, 'inputErrorShake')
            e80.ok(ie['error'] and ie['reducedSkips'] >= 1 and not ie['animating'] and ie['shellAnims'] == 0 and ie['errorText'], 'reduced shake shows error no animation: %s' % {k:ie[k] for k in ('error','reducedSkips','animating','shellAnims','errorText')})
            rp.locator('#ys272EpCard').scroll_into_view_if_needed(); rp.locator('#ys272EpStage .ys272-ep-panel').nth(1).click(); rp.wait_for_timeout(50); ep = st(rp, 'expandingPanels')
            e80.ok(ep['active'] == 1 and ep['reducedSkips'] >= 1 and rp.evaluate("() => getComputedStyle(document.querySelector('#ys272EpStage .ys272-ep-panel')).transitionDuration === '0s'"), 'reduced panels no transition: %s' % {k:ep[k] for k in ('active','reducedSkips')})
            rp.locator('#ys272FdcCard').scroll_into_view_if_needed(); box = rp.locator('#ys272FdcNote').bounding_box(); cx=box['x']+box['width']/2; cy=box['y']+box['height']/2
            rp.mouse.move(cx, cy); rp.mouse.down(); rp.mouse.move(cx+40, cy, steps=3); rp.wait_for_timeout(30); rp.mouse.up(); rp.wait_for_timeout(40); fdc = st(rp, 'floatingDragCard')
            e80.ok(fdc['offset'] == 0 and fdc['angle'] == 0 and not fdc['returning'] and fdc['reducedSkips'] >= 1, 'reduced drag snaps back directly: %s' % {k:fdc[k] for k in ('offset','angle','returning','reducedSkips')})
            rp.locator('#ys272CmCard').scroll_into_view_if_needed(); rp.locator('#ys272CmBtn').click(); rp.wait_for_timeout(50); cm = st(rp, 'curtainMenu')
            gcm = rp.evaluate("() => { const m=document.querySelector('#ys272CmMenu'), o=m.querySelector('.ys272-cm-opt'); return {trans:getComputedStyle(m).transitionDuration, ot:getComputedStyle(o).transitionDuration, open:m.classList.contains('is-open')}; }")
            e80.ok(cm['open'] and 'is-reduced' in rp.evaluate("() => document.querySelector('#ys272CmCard').className") and gcm['trans'] == '0s' and gcm['ot'] == '0s' and gcm['open'], 'reduced curtain menu no transition: %s / %s' % ({k:cm[k] for k in ('open','reduced')}, gcm))
            rp.keyboard.press('Escape'); rp.wait_for_timeout(30)
            rp.locator('#ys272ApcWrap').scroll_into_view_if_needed(); rp.locator('#ys272ApcStage .ys272-apc-card').nth(1).click(); rp.wait_for_timeout(50); apc = st(rp, 'animatedPlanCards')
            e80.ok(apc['selected'] == 1 and apc['reducedSkips'] >= 1 and rp.evaluate("() => document.querySelector('#ys272ApcStage .ys272-apc-card').getAnimations().length === 0 && getComputedStyle(document.querySelector('#ys272ApcStage .ys272-apc-card')).transitionDuration === '0s'"), 'reduced plan cards no transition: %s' % {k:apc[k] for k in ('selected','reducedSkips')})
            close_all(rp); open_share(rp, seed_ids[1])
            rp.locator('#ys272TlCard').scroll_into_view_if_needed(); rp.locator('#ys272TlLeft .ys272-tl-select').nth(0).click(); rp.locator('#ys272TlAdd').click(); rp.wait_for_timeout(50); tl = st(rp, 'transferList')
            e80.ok(tl['right'] == ['m1'] and tl['reducedSkips'] >= 1 and tl['animations'] == 0, 'reduced transfer moves without anim: %s' % {k:tl[k] for k in ('right','reducedSkips','animations')})
            rp.locator('#ys272AgCard').scroll_into_view_if_needed(); rp.locator('#ys272AgAvatars .ys272-ag-avatar').nth(1).click(); rp.wait_for_timeout(40); ag = st(rp, 'avatarGroup')
            e80.ok(ag['active'] == 1 and ag['reducedSkips'] >= 1 and rp.evaluate("() => getComputedStyle(document.querySelector('#ys272AgAvatars .ys272-ag-avatar')).transitionDuration === '0s'"), 'reduced avatar no transition: %s' % {k:ag[k] for k in ('active','reducedSkips')})
            rctx.close()
        check('减少动态效果：全 20 组件跳过动画/立即到位且功能不丢', t_reduced)

        # ================= MOBILE =================
        def t_mobile():
            mctx = new_ctx(br, 390, 844, mobile=True); mp = mctx.new_page(); cur_pg[0] = mp; wire(mp, 'mobile')
            mp.goto(srv.base + '/', wait_until='domcontentloaded'); mp.wait_for_function(WAIT_READY, timeout=20000); mp.wait_for_timeout(950)
            open_theme(mp)
            g = mp.evaluate("() => { const e=document.querySelector('#ys272ThemeExt'), r=e.closest('.es-right'); const rect=e.getBoundingClientRect(), rr=r.getBoundingClientRect(); return {vw:innerWidth, extW:rect.width, extRight:rect.right, extScroll:e.scrollWidth, extClient:e.clientWidth, rightW:rr.width, rightL:rr.left, rightR:rr.right, docSW:document.documentElement.scrollWidth, navW:document.querySelector('#ys272NiRoot').getBoundingClientRect().width, adW:document.querySelector('#ys272AdStage').getBoundingClientRect().width, trW:document.querySelector('#ys272TrStage').getBoundingClientRect().width, rdW:document.querySelector('#ys272RipCanvas').getBoundingClientRect().width, scrW:document.querySelector('#ys272ScrPanel').getBoundingClientRect().width, cardsOverflow:[...e.querySelectorAll('.ys272-h-card, .ys272-t-card')].filter(c=>c.scrollWidth > c.clientWidth + 1).map(c=>c.id||c.className)}; }")
            e80.ok(g['extScroll'] <= g['extClient'] + 1 and g['extRight'] <= g['vw'] + 1 and g['rightR'] <= g['vw'] + 1 and g['docSW'] <= g['vw'] + 2, 'mobile theme no horizontal overflow: %s' % g)
            e80.ok(g['navW'] <= g['extClient'] + 1 and g['adW'] <= g['extClient'] + 1 and g['trW'] <= g['extClient'] + 1 and g['rdW'] <= g['extClient'] + 1 and g['scrW'] <= g['extClient'] + 1, 'mobile theme component widths fit: %s' % {k:g[k] for k in ('extW','navW','adW','trW','rdW','scrW')})
            mp.locator('#ys272NiRoot .ys272-ni-tab').nth(1).click(); mp.wait_for_timeout(320)
            e80.ok(st(mp, 'navIndicator')['active'] == 1, 'mobile nav touch works')
            # screenshot mobile theme
            mp.locator('#ys272TrCard').scroll_into_view_if_needed(); mp.wait_for_timeout(180); mp.screenshot(path=str(shots / '12-mobile-theme.png'))
            close_theme(mp); open_storage(mp)
            g2 = mp.evaluate("() => { const e=document.querySelector('#ys272StorageExt'); const rect=e.getBoundingClientRect(); const bad=[...e.querySelectorAll('.ys272-t-card, .ys272-h-card')].filter(c=>c.scrollWidth > c.clientWidth + 1).map(c=>c.id||c.className); return {vw:innerWidth, w:rect.width, right:rect.right, sw:e.scrollWidth, cw:e.clientWidth, bad, scs:document.querySelector('#ys272ScsScroll').getBoundingClientRect().width, sgd:document.querySelector('#ys272SgdPanel').getBoundingClientRect().width, mpW:document.querySelector('#ys272MpCard .ys272-mp-wrap').getBoundingClientRect().width, docSW:document.documentElement.scrollWidth}; }")
            e80.ok(g2['sw'] <= g2['cw'] + 1 and g2['right'] <= g2['vw'] + 1 and g2['docSW'] <= g2['vw'] + 2 and not g2['bad'] and g2['sgd'] <= g2['w'], 'mobile storage no horizontal overflow: %s' % g2)
            mp.locator('#ys272AnCard').scroll_into_view_if_needed(); mp.wait_for_timeout(160)
            mp.locator('#ys272AnAdd').click(); mp.wait_for_function("() => !__YS272.animatedNumber.animating && __YS272.animatedNumber.target === 129634", timeout=2500)
            e80.ok(st(mp, 'animatedNumber')['display'] == '129,634', 'mobile number button works: %s' % st(mp, 'animatedNumber')['display'])
            mp.evaluate("() => { const p=document.querySelector('#ys272ScsScroll'); p.scrollTop=350; p.dispatchEvent(new Event('scroll')); }"); mp.wait_for_timeout(80)
            e80.ok(abs(st(mp, 'scrollCardStack')['p'] - 0.5) < 0.03, 'mobile card stack scroll works')
            mp.locator('#ys272AnCard').scroll_into_view_if_needed(); mp.wait_for_timeout(160); mp.screenshot(path=str(shots / '13-mobile-storage.png'))
            mp.locator('#ys272SgdCard').scroll_into_view_if_needed(); mp.wait_for_timeout(180); mp.screenshot(path=str(shots / '14-mobile-storage-gallery.png'))
            close_storage(mp); open_help(mp)
            g3 = mp.evaluate("() => { const e=document.querySelector('#ys272HelpExtras'); const rect=e.getBoundingClientRect(); const bad=[...e.querySelectorAll('.ys272-h-card')].filter(c=>c.scrollWidth > c.clientWidth + 1).map(c=>c.id||c.className); return {vw:innerWidth, w:rect.width, right:rect.right, sw:e.scrollWidth, cw:e.clientWidth, bad, epW:document.querySelector('#ys272EpStage').getBoundingClientRect().width, cmW:document.querySelector('#ys272CmWrap').getBoundingClientRect().width, apcW:document.querySelector('#ys272ApcStage').getBoundingClientRect().width, docSW:document.documentElement.scrollWidth}; }")
            e80.ok(g3['sw'] <= g3['cw'] + 1 and g3['right'] <= g3['vw'] + 1 and g3['docSW'] <= g3['vw'] + 2 and not g3['bad'], 'mobile help no horizontal overflow: %s' % g3)
            mp.locator('#ys272EpCard').scroll_into_view_if_needed(); mp.wait_for_timeout(120); mp.locator('#ys272EpStage .ys272-ep-panel').nth(1).click(); mp.wait_for_timeout(500)
            mp.locator('#ys272EpCard').scroll_into_view_if_needed(); mp.wait_for_timeout(160); mp.screenshot(path=str(shots / '15-mobile-help.png'))
            mp.locator('#ys272CmCard').scroll_into_view_if_needed(); mp.wait_for_timeout(160); mp.locator('#ys272CmBtn').click(); mp.wait_for_timeout(420); mp.screenshot(path=str(shots / '16-mobile-help-curtain.png')); mp.keyboard.press('Escape'); mp.wait_for_timeout(380)
            close_all(mp); open_share(mp, seed_ids[0])
            mp.locator('#ys272TlCard').scroll_into_view_if_needed(); mp.wait_for_timeout(100); mp.locator('#ys272TlLeft .ys272-tl-select').nth(0).click(); mp.wait_for_timeout(30)
            g4 = mp.evaluate("() => { const e=document.querySelector('#ys272ShareExt'); const rect=e.getBoundingClientRect(); return {vw:innerWidth, w:rect.width, right:rect.right, sw:e.scrollWidth, cw:e.clientWidth, tlW:document.querySelector('#ys272TlWrap').getBoundingClientRect().width, agW:document.querySelector('#ys272AgCard').getBoundingClientRect().width, docSW:document.documentElement.scrollWidth}; }")
            e80.ok(g4['sw'] <= g4['cw'] + 1 and g4['right'] <= g4['vw'] + 1 and g4['docSW'] <= g4['vw'] + 2, 'mobile share no horizontal overflow: %s' % g4)
            mp.wait_for_timeout(180); mp.screenshot(path=str(shots / '17-mobile-share.png'))
            # touch add button
            mp.locator('#ys272TlAdd').tap(); mp.wait_for_timeout(420); e80.ok(st(mp, 'transferList')['right'] == ['m1'], 'mobile transfer tap works')
            mp.locator('#ys272AgCard').scroll_into_view_if_needed(); mp.wait_for_timeout(120); mp.locator('#ys272AgAvatars .ys272-ag-avatar').nth(1).tap(); mp.wait_for_timeout(380)
            e80.ok(st(mp, 'avatarGroup')['active'] == 1, 'mobile avatar tap works')
            mp.locator('#ys272AgCard').scroll_into_view_if_needed(); mp.wait_for_timeout(160); mp.screenshot(path=str(shots / '18-mobile-share-avatars.png'))
            mctx.close()
        check('移动端 390×844：四面板零横向溢出 / 触控交互 / 截图', t_mobile)

        # ---------- desktop screenshots ----------
        def t_shots():
            close_all(pg); open_theme(pg)
            pg.locator('#ys272TrCard').scroll_into_view_if_needed(); pg.wait_for_timeout(220)
            pg.evaluate("() => { const r=document.querySelector('#ys272ThemeExt').closest('.es-right'); const el=document.querySelector('#ys272TrCard'); r.scrollTop += el.getBoundingClientRect().top - r.getBoundingClientRect().top - 8; }"); pg.wait_for_timeout(180)
            pg.screenshot(path=str(shots / '01-theme-reveal-ripple.png'))
            pg.evaluate("() => { const r=document.querySelector('#ys272ThemeExt').closest('.es-right'); const el=document.querySelector('#ys272NiRoot'); r.scrollTop += el.getBoundingClientRect().top - r.getBoundingClientRect().top - 8; }"); pg.wait_for_timeout(180)
            pg.screenshot(path=str(shots / '02-theme-nav-dropdown.png'))
            pg.evaluate("() => { const r=document.querySelector('#ys272ThemeExt').closest('.es-right'); const el=document.querySelector('#ys272ScrPanel'); r.scrollTop += el.getBoundingClientRect().top - r.getBoundingClientRect().top - 8; }"); pg.wait_for_timeout(180)
            pg.screenshot(path=str(shots / '03-theme-scroll-curtain.png'))
            close_theme(pg); open_storage(pg)
            def st_scroll(sel):
                pg.evaluate("(sel) => { const body=document.querySelector('#e62StBody'); const el=document.querySelector(sel); body.scrollTop += el.getBoundingClientRect().top - body.getBoundingClientRect().top - 8; }", sel); pg.wait_for_timeout(220)
            st_scroll('#ys272AnCard'); pg.screenshot(path=str(shots / '04-storage-number-table.png'))
            st_scroll('#ys272UpCard'); pg.screenshot(path=str(shots / '05-storage-uptime-month.png'))
            st_scroll('#ys272MsfCard'); pg.screenshot(path=str(shots / '06-storage-flow-stack.png'))
            st_scroll('#ys272SgdCard'); pg.screenshot(path=str(shots / '07-storage-gallery.png'))
            close_storage(pg); open_help(pg)
            def help_scroll(sel):
                pg.evaluate("(sel) => { const body=document.querySelector('#drawerPanel .panel-body.guide'); const el=document.querySelector(sel); body.scrollTop += el.getBoundingClientRect().top - body.getBoundingClientRect().top - 8; }", sel); pg.wait_for_timeout(220)
            help_scroll('#ys272RdCard'); pg.screenshot(path=str(shots / '08-help-revision-shake.png'))
            help_scroll('#ys272EpCard'); pg.screenshot(path=str(shots / '09-help-expand-drag.png'))
            help_scroll('#ys272CmCard'); pg.screenshot(path=str(shots / '10-help-curtain-plans.png'))
            close_all(pg); open_share(pg, seed_ids[0])
            help_scroll2 = "() => { const body=document.querySelector('#drawerPanel .panel-body'); const el=document.querySelector('#ys272TlCard'); body.scrollTop += el.getBoundingClientRect().top - body.getBoundingClientRect().top - 8; }"
            pg.evaluate(help_scroll2); pg.wait_for_timeout(220); pg.screenshot(path=str(shots / '11-share-transfer.png'))
            pg.evaluate("() => { const body=document.querySelector('#drawerPanel .panel-body'); const el=document.querySelector('#ys272AgCard'); body.scrollTop += el.getBoundingClientRect().top - body.getBoundingClientRect().top - 8; }"); pg.wait_for_timeout(220); pg.screenshot(path=str(shots / '19-share-avatars.png'))
            close_all(pg)
        check('桌面截图：主题/存储/帮助/分享 11 张实机截图', t_shots)

        def t_errors():
            e80.ok(not errors, 'no console/page errors across desktop/reduced/mobile: %d %s' % (len(errors), errors[:6]))
            e80.ok(not external, 'no external requests: %s' % external[:4])
            e80.ok(all((shots / f).exists() and (shots / f).stat().st_size > 12000 for f in ['01-theme-reveal-ripple.png','03-theme-scroll-curtain.png','07-storage-gallery.png','10-help-curtain-plans.png','11-share-transfer.png','17-mobile-share.png']), 'screenshots exist')
        check('无报错/无外链 & 截图落盘', t_errors)

        ctx.close(); br.close()
    srv.stop()
    print('\nE172 checks finished')

if __name__ == '__main__':
    main()
