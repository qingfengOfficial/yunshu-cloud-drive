#!/usr/bin/env python3
"""E173 FeelCurve 20-item motion batch regression (yunshu single-file web)."""
import importlib.util, json, sys
from pathlib import Path

ROOT = Path('/home/user/github-yunshu')
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

WAIT_READY = "() => window.__YS273 && window.__YS273.state().ready && window.__YS273.state().scans >= 2 && typeof state !== 'undefined' && state.loadedOnce"
SLUGS = ['disc-carousel','vinyl-player','waveform-seek','mute-memory','decibel-meter',
         'cart-updates','gantt-schedule','kanban-drag-drop','collapsible-sidebar','spring-rope',
         'scroll-refraction','scroll-image-zoom','scroll-path-drawing','scroll-story','ring-gallery',
         'verification-code-input','copy-confirmation','scissor-reveal','spotlight-card','elastic-tabs']
NAMES = ['discCarousel','vinylPlayer','waveformSeek','muteMemory','decibelMeter',
         'cartUpdates','ganttSchedule','kanbanDragDrop','collapsibleSidebar','springRope',
         'scrollRefraction','scrollImageZoom','scrollPathDrawing','scrollStory','ringGallery',
         'verificationCodeInput','copyConfirmation','scissorReveal','spotlightCard','elasticTabs']

def approx(a, b, tol=1.5): return abs(float(a) - float(b)) <= tol

def main():
    srv = e80.Server(prefix='e173', extra_cfg={'quotaGB': 0.2, 'trashRetentionDays': 30}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    r = e80.upload_bytes(srv, 'E173样本.txt', b'E173 sample for share panel\n', cookie=admin, mime='text/plain', kind='text')
    seed_id = r if isinstance(r, str) else r.get('id', '')
    errors, external = [], []
    shots = ROOT / '.tasks' / 'e173-shots'; shots.mkdir(parents=True, exist_ok=True)

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error': return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text): return
            errors.append(tag + ' console: ' + m.text)
        pg.on('console', on_console)
        def on_req(rq):
            u = rq.url
            if not (u.startswith(srv.base) or u.startswith('data:') or u.startswith('blob:') or u.startswith('chrome-extension:') or u.startswith('chrome:')):
                external.append(tag + ': ' + u)
        pg.on('request', on_req)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced: opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts); e80.add_cookie(ctx, srv.base, admin)
        try: ctx.grant_permissions(['clipboard-read', 'clipboard-write'], origin=srv.base)
        except Exception: pass
        return ctx

    def st(pg, name): return pg.evaluate("(n) => __YS273[n]", name)

    def scroll_card(pg, sel, cont):
        pg.evaluate("""([sel, cont]) => { const c=document.querySelector(cont), el=document.querySelector(sel); if (!c || !el) return; const r=el.getBoundingClientRect(), cr=c.getBoundingClientRect(); c.scrollTop += (r.top - cr.top) - 10; }""", [sel, cont])
        pg.wait_for_timeout(160)

    def overflow_of(pg, ext_sel):
        return pg.evaluate("""(sel) => {
          const ext=document.querySelector(sel); if(!ext) return {ok:false, why:'missing'};
          const winW=window.innerWidth;
          const cards=[...ext.querySelectorAll('.ys273-card')];
          const badCards=cards.filter(c=>{ const r=c.getBoundingClientRect(); return c.scrollWidth > c.clientWidth + 1 || r.right > winW + 2 || r.left < -2; }).map(c=>{ const r=c.getBoundingClientRect(); return {id:c.id||c.className, sw:c.scrollWidth, cw:c.clientWidth, l:Math.round(r.left), r:Math.round(r.right)}; });
          const er=ext.getBoundingClientRect();
          return {ok: ext.scrollWidth <= ext.clientWidth + 1 && badCards.length === 0 && er.right <= winW + 2 && er.left >= -2 && document.documentElement.scrollWidth <= winW + 1, ext:{sw:ext.scrollWidth, cw:ext.clientWidth, l:Math.round(er.left), r:Math.round(er.right)}, docSW:document.documentElement.scrollWidth, winW, badCards};
        }""", ext_sel)

    def open_theme(pg):
        if not pg.evaluate("() => { const p=document.querySelector('#themePop'); return !!p && p.classList.contains('is-open') && getComputedStyle(p).visibility==='visible'; }"):
            pg.locator('#themePickerBtn').click(); pg.wait_for_timeout(560)
        pg.wait_for_function("() => { const p=document.querySelector('#themePop'); if (!p || !p.classList.contains('is-open')) return false; __YS273.ensure(); return !!document.querySelector('#ys273ThemeExt') && __YS273.discCarousel.mounted && __YS273.decibelMeter.mounted; }", timeout=12000)
        pg.wait_for_timeout(360)

    def close_theme(pg):
        pg.evaluate("() => { const tc=document.querySelector('#themePop .th-close'); if (tc) tc.click(); }"); pg.wait_for_timeout(420)

    def open_storage(pg):
        if not pg.evaluate("() => { const el=document.querySelector('#e62Storage'); if (!el || el.hidden) return false; const cs=getComputedStyle(el); return cs.display !== 'none' && cs.visibility !== 'hidden' && el.getClientRects().length > 0; }"):
            pg.evaluate("() => window.__E62.openStorage()"); pg.wait_for_timeout(480)
        pg.wait_for_function("() => { __YS273.ensure(); return !!document.querySelector('#ys273StorageExt') && __YS273.cartUpdates.mounted && __YS273.springRope.mounted; }", timeout=12000)
        pg.wait_for_timeout(320)

    def close_storage(pg):
        pg.evaluate("() => { const b=document.querySelector('#e62Storage [data-e62-st-close]'); if (b && !document.querySelector('#e62Storage').hidden) b.click(); }"); pg.wait_for_timeout(360)

    def open_help(pg):
        if not pg.evaluate("() => { const c=document.querySelector('#content'), p=document.querySelector('#drawerPanel'); return !!c && c.classList.contains('with-drawer') && !!p && !p.hidden && !!p.querySelector('.help-tabs'); }"):
            pg.evaluate("() => { if (typeof openHelp === 'function') openHelp('guide'); else document.querySelector('#guideBtn').click(); }"); pg.wait_for_timeout(560)
        pg.wait_for_function("() => { __YS273.ensure(); return !!document.querySelector('#ys273HelpExtras') && __YS273.scrollRefraction.mounted && __YS273.ringGallery.mounted; }", timeout=12000)
        pg.wait_for_timeout(360)

    def close_all(pg):
        pg.evaluate("""() => {
          try{ const tc=document.querySelector('#themePop .th-close'); if (tc && document.querySelector('#themePop').classList.contains('is-open')) tc.click(); }catch(_){}
          try{ const stb=document.querySelector('#e62Storage [data-e62-st-close]'); if (stb && !document.querySelector('#e62Storage').hidden) stb.click(); }catch(_){}
          try{ const d=document.querySelector('#drawer'); if(d && document.querySelector('#content').classList.contains('with-drawer')){ const b=document.querySelector('#drawerClose'); if(b) b.click(); } }catch(_){}
        }"""); pg.wait_for_timeout(460)

    def open_share(pg, sid=None):
        close_all(pg)
        pg.evaluate("(id) => openShare([id])", sid or seed_id)
        pg.wait_for_function("() => { __YS273.ensure(); return !!document.querySelector('#ys273ShareExt') && __YS273.verificationCodeInput.mounted && __YS273.elasticTabs.mounted; }", timeout=12000)
        pg.wait_for_timeout(520)

    def press_escape_mid_drag(pg):
        pg.keyboard.press('Escape'); pg.wait_for_timeout(60)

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

    # ---------- static ----------
    def t_static():
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        e80.eq(html.count('<script'), 59, '<script count 59')
        e80.ok(html.count('id="ys273-feel-style"') == 1 and html.count('id="ys272-feel-style"') == 1, 'E173/E172 style unique')
        for n in NAMES: e80.ok(n in html, 'has E173 runtime ' + n)
        reused = {'copy-confirmation','spotlight-card','elastic-tabs'}
        for s in SLUGS:
            if s not in reused: e80.ok((ROOT / '.tasks' / 'feelcurve-e173' / (s + '-full.txt')).exists(), 'prompt cache ' + s)
        ed = [ROOT / 'index.html', ROOT / '账户空间版' / 'index.html', ROOT / '公共投递版' / 'index.html']
        b0 = ed[0].read_bytes(); e80.ok(all(p.read_bytes() == b0 for p in ed[1:]), 'three editions byte-identical')
        e80.ok('E173' in html and '__YS273' in html, 'E173 version marker')
        tail = html.split('id="ys273-feel-style"')[-1][:70000]
        e80.ok('transition: all' not in tail, 'E173 style no transition:all')
        e80.ok('@import' not in tail and 'https://fonts.' not in tail, 'E173 no external css/fonts')
        e80.ok("ys273ThemeExt .is-dragging" in html and "#ys273ThemeExt')) return;" in html, 'E173 theme keyboard guards wired')
    check('静态契约：script=59 / style 唯一 / 三版一致 / 20 prompt 缓存 / 守卫接线', t_static)

    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])

        # ================= DESKTOP =================
        ctx = new_ctx(br); pg = ctx.new_page(); cur_pg[0] = pg; wire(pg, 'desktop')
        pg.goto(srv.base + '/', wait_until='domcontentloaded')
        pg.wait_for_function(WAIT_READY, timeout=20000); pg.wait_for_timeout(800)

        def t_boot():
            b = pg.evaluate("() => ({v:__YS273.version, ready:__YS273.ready, scans:__YS273.state().scans, keys:Object.keys(__YS273.state()), mount:__YS273.mounted, extBefore:!!document.querySelector('#ys273ThemeExt')})")
            e80.eq(b['v'], 'E173', 'version E173'); e80.ok(b['ready'] and b['scans'] >= 2, 'ready & scan>=2')
            e80.ok(all(n in b['keys'] for n in NAMES), 'state has all 20 components')
            e80.ok(not b['extBefore'] and not any(b['mount'].values()), 'all panels lazy-mounted: %s' % b['mount'])
        check('启动注册：E173 API / 20 组件 state / 懒挂载', t_boot)

        # ---------- THEME (5) ----------
        open_theme(pg)

        def t_disc():
            scroll_card(pg, '#ys273DcCard', '#themePop .es-right'); pg.wait_for_timeout(120)
            s0 = st(pg, 'discCarousel')
            e80.ok(s0['mounted'] and s0['count'] == 5 and s0['index'] == 0 and s0['tilt'] == 48 and approx(s0['centerTilt'], 20.64) and s0['duration'] == 480 and s0['threshold'] == 36, 'disc initial: %s' % {k:s0[k] for k in ('count','index','tilt','centerTilt','duration','threshold')})
            info = pg.evaluate("""() => { const ds=[...document.querySelectorAll('#ys273DcStage .ys273-dc-disc')]; const c=ds.find(d=>d.classList.contains('is-center')); return {n:ds.length, cTilt:c.dataset.tilt, cOff:c.dataset.offset, offs:ds.map(d=>d.dataset.offset), tilts:ds.map(d=>d.dataset.tilt), cStyle:c.style.transform, rot:c.querySelector('.ys273-dc-rot').style.transform}; }""")
            e80.eq(info['n'], 5, '5 disc buttons'); e80.ok(info['cOff'] == '0' and approx(float(info['cTilt']), 20.64, 0.05), 'center offset/tilt: %s' % info)
            e80.ok('rotateY(20.64deg)' in info['cStyle'], 'center rotateY 43% of 48: ' + info['cStyle'])
            e80.ok(set(info['offs']) == {'-2','-1','0','1','2'}, 'offsets around center: %s' % info['offs'])
            e80.ok(sum(1 for t in info['tilts'] if approx(float(t), 48, 0.05)) == 4, 'side tilts 48: %s' % info['tilts'])
            box = pg.locator('#ys273DcStage').bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            # below threshold snaps back
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 20, cy, steps=5); pg.mouse.up()
            pg.wait_for_function("() => __YS273.discCarousel.snaps >= 1 && !__YS273.discCarousel.dragging", timeout=1500)
            pg.wait_for_timeout(540); s1 = st(pg, 'discCarousel')
            e80.ok(s1['index'] == 0 and s1['changes'] == 0 and s1['snaps'] >= 1 and not s1['animationOn'], 'sub-threshold drag snaps back: %s' % {k:s1[k] for k in ('index','changes','snaps','animationOn')})
            # threshold drag left only advances one disc
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 100, cy, steps=8)
            sd = st(pg, 'discCarousel'); e80.ok(sd['dragging'] and 0.2 < sd['pos'] < 2.2 and abs(sd['lastDelta'] + 100) <= 2, 'drag preview follows pointer: pos=%s delta=%s' % (sd['pos'], sd['lastDelta']))
            pg.mouse.up(); pg.wait_for_function("() => __YS273.discCarousel.changes === 1 && __YS273.discCarousel.animationOn", timeout=900)
            pg.wait_for_function("() => !__YS273.discCarousel.animationOn", timeout=1400); s2 = st(pg, 'discCarousel')
            e80.ok(s2['index'] == 1 and s2['pos'] == 1 and s2['changes'] == 1, 'one step per 100px drag: %s' % {k:s2[k] for k in ('index','pos','changes')})
            rot = pg.evaluate("() => { const ds=[...document.querySelectorAll('#ys273DcStage .ys273-dc-disc')]; const c=ds.find(d=>d.classList.contains('is-center')); return {i:c.dataset.i, rot:c.querySelector('.ys273-dc-rot').style.transform, tilt:c.dataset.tilt}; }")
            e80.eq(rot['i'], '1', 'center disc i=1'); e80.ok('-135deg' in rot['rot'], 'label spin 135° per step: ' + rot['rot'])
            # click left goes back, click center advances
            pg.locator('.ys273-dc-disc[data-i="0"]').click(); pg.wait_for_function("() => !__YS273.discCarousel.animationOn && __YS273.discCarousel.changes === 2", timeout=1400); s3 = st(pg, 'discCarousel')
            e80.eq(s3['index'], 0, 'click left disc -> prev')
            pg.locator('.ys273-dc-disc.is-center').click(); pg.wait_for_function("() => !__YS273.discCarousel.animationOn && __YS273.discCarousel.changes === 3", timeout=1400); s4 = st(pg, 'discCarousel')
            e80.eq(s4['index'], 1, 'click center disc -> next')
            # keyboard arrows
            pg.locator('#ys273DcStage').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.discCarousel.keys >= 1 && __YS273.discCarousel.changes === 4", timeout=900)
            pg.wait_for_function("() => !__YS273.discCarousel.animationOn", timeout=1400); e80.eq(st(pg, 'discCarousel')['index'], 2, 'ArrowRight advances')
            # configure updates tilt and snapshots
            pg.evaluate("() => __YS273.discCarousel.configure({tilt:52, duration:300})"); sc = st(pg, 'discCarousel')
            e80.ok(sc['tilt'] == 52 and approx(sc['centerTilt'], 22.36, 0.05) and sc['duration'] == 300, 'configure tilt/duration: %s' % {k:sc[k] for k in ('tilt','centerTilt','duration')})
            pg.evaluate("() => __YS273.discCarousel.configure({tilt:48, duration:480})")
            # Escape cancels drag and keeps theme popup open
            before_idx = st(pg, 'discCarousel')['index']; before_ch = st(pg, 'discCarousel')['changes']
            box = pg.locator('#ys273DcStage').bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 90, cy, steps=7); pg.keyboard.press('Escape'); pg.wait_for_timeout(80)
            se = st(pg, 'discCarousel')
            e80.ok(not se['dragging'] and se['cancels'] >= 1 and se['changes'] == before_ch, 'Escape cancels drag: %s' % {k:se[k] for k in ('dragging','cancels','changes')})
            e80.ok(pg.evaluate("() => document.querySelector('#themePop').classList.contains('is-open')"), 'theme popup stays open on Esc drag cancel')
            pg.mouse.up(); pg.wait_for_timeout(560); e80.eq(st(pg, 'discCarousel')['index'], before_idx, 'cancelled drag keeps index')
            # synthetic pointercancel is counted exactly once
            c0 = st(pg, 'discCarousel')['cancels']
            pg.evaluate("""() => { const s=document.querySelector('#ys273DcStage'); s.dispatchEvent(new PointerEvent('pointerdown', {bubbles:true, cancelable:true, pointerId:77, button:0, clientX:200, clientY:200, isPrimary:true, pointerType:'mouse'})); window.dispatchEvent(new PointerEvent('pointercancel', {bubbles:true, pointerId:77, pointerType:'mouse'})); }""")
            pg.wait_for_timeout(60); e80.eq(st(pg, 'discCarousel')['cancels'] - c0, 1, 'pointercancel increments cancels once')
        check('disc-carousel：五盘 37% 间距 / 48° 与 20.64° / 阈值 36px / 盘标 135° / 点击与键盘 / Esc 取消', t_disc)

        def t_vinyl():
            scroll_card(pg, '#ys273VpCard', '#themePop .es-right')
            pg.wait_for_function("() => __YS273.vinylPlayer.inView === true", timeout=2500); pg.wait_for_timeout(120)
            s0 = st(pg, 'vinylPlayer')
            e80.ok(s0['mounted'] and not s0['playing'] and s0['armAngle'] == 0 and s0['armMax'] == 24 and s0['period'] == 2600 and s0['rampMs'] == 500, 'vinyl initial: %s' % {k:s0[k] for k in ('playing','armAngle','armMax','period','rampMs','inView')})
            disc = pg.locator('#ys273VpDisc'); e80.eq(disc.get_attribute('aria-pressed'), 'false', 'initial aria-pressed false')
            disc.click(); pg.wait_for_function("() => __YS273.vinylPlayer.playing && __YS273.vinylPlayer.toggles === 1", timeout=1200)
            s1 = st(pg, 'vinylPlayer'); e80.ok(s1['armAngle'] == 24 and disc.get_attribute('aria-pressed') == 'true' and '暂停' in disc.get_attribute('aria-label'), 'arm 24° + pressed label: %s' % {k:s1[k] for k in ('armAngle','playing')})
            pg.wait_for_timeout(650); s2 = st(pg, 'vinylPlayer')
            e80.ok(s2['speed'] > 0.86 and s2['angle'] > 15 and s2['rafActive'], 'ramp reaches speed + angle advances: %s' % {k:s2[k] for k in ('speed','angle','rafActive')})
            a1 = s2['angle']; pg.wait_for_timeout(450); s3 = st(pg, 'vinylPlayer')
            e80.ok(s3['angle'] != a1 and s3['angle'] > a1 or (a1 > 300 and s3['angle'] < 60), 'angle keeps rotating: %s -> %s' % (a1, s3['angle']))
            # drag the disc around its rim: pause motor, accumulate angle, resume previous playing state
            box = disc.bounding_box(); cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2; rad = box['width'] * 0.34
            a_before = st(pg, 'vinylPlayer')['angle']
            pg.mouse.move(cx + rad, cy); pg.mouse.down(); pg.mouse.move(cx, cy + rad, steps=10); pg.wait_for_timeout(40)
            sd = st(pg, 'vinylPlayer'); e80.ok(sd['dragging'] and sd['playing'], 'drag pauses motor while keeping playing state: %s' % {k:sd[k] for k in ('dragging','playing')})
            pg.mouse.up(); pg.wait_for_function("() => !__YS273.vinylPlayer.dragging", timeout=1200); s4 = st(pg, 'vinylPlayer')
            e80.ok(s4['drags'] >= 1 and s4['playing'] and approx((s4['angle'] - a_before) % 360, 90, 16), 'drag rotates about 90° and resumes: %s' % {k:s4[k] for k in ('drags','playing','angle')})
            pg.wait_for_timeout(320); pg.wait_for_timeout(300)
            # pause -> arm returns, ramp down stops RAF
            disc.click(); pg.wait_for_function("() => !__YS273.vinylPlayer.playing && __YS273.vinylPlayer.armAngle === 0", timeout=1200)
            pg.wait_for_timeout(720); s5 = st(pg, 'vinylPlayer')
            e80.ok(s5['speed'] < 0.06 and not s5['rafActive'] and not s5['playing'], 'pause stops rotation and motor: %s' % {k:s5[k] for k in ('speed','rafActive','playing')})
            a_stop = s5['angle']; pg.wait_for_timeout(220); e80.ok(abs(st(pg, 'vinylPlayer')['angle'] - a_stop) < 0.3, 'angle stays fixed while paused')
            # keyboard quarter-turn
            disc.focus(); a_k = st(pg, 'vinylPlayer')['angle']; pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(80); s6 = st(pg, 'vinylPlayer')
            e80.ok(s6['keys'] >= 1 and approx((s6['angle'] - a_k) % 360, 90, 1), 'ArrowRight +90°: %s -> %s' % (a_k, s6['angle']))
            pg.evaluate("() => __YS273.vinylPlayer.configure({angle:30})"); e80.eq(st(pg, 'vinylPlayer')['armMax'], 30, 'configure arm angle'); pg.evaluate("() => __YS273.vinylPlayer.configure({angle:24})")
            # offscreen pauses timing; scrolling back resumes
            pg.evaluate("() => { const c=document.querySelector('#themePop .es-right'); c.scrollTop = c.scrollHeight; }"); pg.wait_for_function("() => __YS273.vinylPlayer.inView === false", timeout=2500)
            pg.evaluate("() => __YS273.vinylPlayer.toggle()"); pg.wait_for_function("() => __YS273.vinylPlayer.playing", timeout=900)
            pg.wait_for_timeout(120); a_off = st(pg, 'vinylPlayer')['angle']; pg.wait_for_timeout(260)
            e80.ok(abs(st(pg, 'vinylPlayer')['angle'] - a_off) < 0.3, 'offscreen vinyl timing paused')
            scroll_card(pg, '#ys273VpCard', '#themePop .es-right'); pg.wait_for_function("() => __YS273.vinylPlayer.inView === true", timeout=2500)
            pg.wait_for_timeout(420); e80.ok(st(pg, 'vinylPlayer')['angle'] != a_off, 'onscreen resumes rotation')
            # Escape cancels a drag and lets the motor resume
            db = disc.bounding_box(); dcx, dcy = db['x'] + db['width']/2, db['y'] + db['height']/2; rr = db['width'] * 0.42
            pg.mouse.move(dcx + rr, dcy); pg.mouse.down(); pg.mouse.move(dcx, dcy + rr, steps=6); pg.wait_for_timeout(40)
            a_cancel = st(pg, 'vinylPlayer')['angle']
            pg.keyboard.press('Escape'); pg.wait_for_timeout(80); svc = st(pg, 'vinylPlayer')
            e80.ok(not svc['dragging'] and svc['playing'] and svc['rafActive'] and svc['cancels'] >= 1, 'Esc cancels drag and motor resumes: %s' % {k:svc[k] for k in ('dragging','playing','rafActive','cancels')})
            pg.mouse.up(); pg.wait_for_timeout(320); sv2 = st(pg, 'vinylPlayer')
            e80.ok(sv2['playing'] and sv2['rafActive'] and abs(sv2['angle'] - a_cancel) > 0.5, 'vinyl keeps rotating after cancel: %s -> %s' % (a_cancel, sv2['angle']))
            pg.evaluate("() => __YS273.vinylPlayer.toggle()")
            pg.wait_for_timeout(600)
        check('vinyl-player：播放加速 500ms / 24° 唱臂 / 盘面拖动 90° / 2600ms 周速 / 离屏暂停 / 方向键四分之一圈', t_vinyl)

        def t_waveform():
            scroll_card(pg, '#ys273WsCard', '#themePop .es-right')
            pg.wait_for_function("() => __YS273.waveformSeek.inView === true", timeout=2500)
            s0 = st(pg, 'waveformSeek'); e80.ok(s0['mounted'] and s0['bars'] == 56 and s0['maxHeight'] == 60 and s0['period'] == 4200 and s0['progress'] == 0, 'waveform initial: %s' % {k:s0[k] for k in ('bars','maxHeight','period','progress')})
            e80.eq(pg.locator('#ys273WsBars .ys273-ws-bar').count(), 56, '56 rendered bars')
            e80.eq(pg.locator('#ys273WsWave').get_attribute('role'), 'slider', 'waveform slider role')
            pg.locator('#ys273WsPlay').click(); pg.wait_for_function("() => __YS273.waveformSeek.playing && __YS273.waveformSeek.rafActive", timeout=1200)
            pg.wait_for_timeout(560); s1 = st(pg, 'waveformSeek')
            e80.ok(0.08 < s1['progress'] < 0.28, 'auto progress ~4200ms period: %s' % s1['progress'])
            e80.ok(abs(int(pg.locator('#ys273WsWave').get_attribute('aria-valuenow')) - round(s1['progress'] * 100)) <= 2, 'aria-valuenow follows progress')
            pg.locator('#ys273WsPlay').click(); pg.wait_for_function("() => !__YS273.waveformSeek.playing && !__YS273.waveformSeek.rafActive", timeout=1000)
            p_pause = st(pg, 'waveformSeek')['progress']; pg.wait_for_timeout(260)
            e80.ok(abs(st(pg, 'waveformSeek')['progress'] - p_pause) < 0.002, 'paused progress holds')
            # drag while playing pauses timer, scales nearby bars, resumes on release
            pg.locator('#ys273WsPlay').click(); pg.wait_for_function("() => __YS273.waveformSeek.playing", timeout=900); pg.wait_for_timeout(180)
            wb = pg.locator('#ys273WsWave').bounding_box(); wy = wb['y'] + wb['height'] / 2
            pg.mouse.move(wb['x'] + wb['width'] * 0.25, wy); pg.mouse.down(); pg.mouse.move(wb['x'] + wb['width'] * 0.5, wy, steps=7); pg.wait_for_timeout(40)
            sd = st(pg, 'waveformSeek')
            e80.ok(sd['dragging'] and approx(sd['progress'], 0.5, 0.04) and sd['nearCount'] > 0 and sd['playing'], 'drag to 50%% + nearby bars enlarged: %s' % {k:sd[k] for k in ('progress','nearCount','dragging','playing')})
            p_drag = sd['progress']; pg.wait_for_timeout(300)
            e80.ok(abs(st(pg, 'waveformSeek')['progress'] - p_drag) < 0.004, 'drag pauses playback clock')
            pg.mouse.up(); pg.wait_for_timeout(320); s_after = st(pg, 'waveformSeek')
            e80.ok(not s_after['dragging'] and s_after['progress'] > p_drag + 0.02 and s_after['playing'], 'release resumes from dragged position: %s' % s_after['progress'])
            # Escape cancels drag and restores prior progress + resume state
            pg.mouse.move(wb['x'] + wb['width'] * 0.7, wy); pg.mouse.down(); pg.mouse.move(wb['x'] + wb['width'] * 0.88, wy, steps=5); pg.wait_for_timeout(30)
            prev_c = st(pg, 'waveformSeek'); e80.ok(prev_c['dragging'] and prev_c['progress'] > 0.8, 'drag near 88%')
            # capture progress just before drag? state before drag isn't exposed; cancel restores drag start; verify after Esc matches ~drag start value saved by checking < 0.8 and cancels++
            pg.keyboard.press('Escape'); pg.wait_for_timeout(50); sc = st(pg, 'waveformSeek')
            e80.ok(not sc['dragging'] and sc['cancels'] >= 1 and sc['progress'] < 0.8 and sc['playing'], 'Escape cancels drag & restores progress: %s' % {k:sc[k] for k in ('dragging','cancels','progress','playing')})
            e80.ok(pg.evaluate("() => document.querySelector('#themePop').classList.contains('is-open')"), 'theme popup stays open after waveform Esc')
            pg.mouse.up(); pg.wait_for_timeout(260); sw2 = st(pg, 'waveformSeek')
            e80.ok(sw2['playing'] and sw2['rafActive'] and sw2['progress'] > sc['progress'] + 0.01, 'Esc cancel resumes waveform clock: %s -> %s' % (sc['progress'], sw2['progress']))
            pg.locator('#ys273WsPlay').click(); pg.wait_for_function("() => !__YS273.waveformSeek.playing", timeout=900)
            # keyboard controls
            pg.locator('#ys273WsWave').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(50); e80.ok(st(pg, 'waveformSeek')['progress'] == 0, 'Home -> 0')
            pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(50); e80.ok(approx(st(pg, 'waveformSeek')['progress'], 0.05, 0.001), 'ArrowRight +5%')
            pg.keyboard.press('End'); pg.wait_for_timeout(50); e80.ok(st(pg, 'waveformSeek')['progress'] == 1, 'End -> 1')
            pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(50); e80.ok(approx(st(pg, 'waveformSeek')['progress'], 0.95, 0.001) and st(pg, 'waveformSeek')['keys'] >= 4, 'ArrowLeft -5% + keys counted')
            pg.evaluate("() => __YS273.waveformSeek.configure({period:3000})"); e80.eq(st(pg, 'waveformSeek')['period'], 3000, 'configure period'); pg.evaluate("() => __YS273.waveformSeek.configure({period:4200})")
            pg.keyboard.press('Home')
        check('waveform-seek：56 柱 / 4200ms / 拖动暂停放大游标 / 松手续播 / 取消恢复 / 键盘与减少动态点按', t_waveform)

        def t_mute():
            scroll_card(pg, '#ys273MmCard', '#themePop .es-right'); pg.wait_for_timeout(120)
            s0 = st(pg, 'muteMemory')
            e80.ok(s0['mounted'] and s0['volume'] == 60 and not s0['muted'] and s0['memory'] == 45 and s0['thickness'] == 3 and s0['amplitude'] == 24 and s0['stagger'] == 40 and s0['duration'] == 320, 'mute initial: %s' % {k:s0[k] for k in ('volume','muted','memory','thickness','amplitude','stagger','duration')})
            box = pg.locator('#ys273MmSlider').bounding_box(); sy = box['y'] + box['height'] / 2
            # drag to 60%
            pg.mouse.move(box['x'] + box['width'] * 0.2, sy); pg.mouse.down(); pg.mouse.move(box['x'] + box['width'] * 0.6, sy, steps=6); pg.mouse.up(); pg.wait_for_timeout(80)
            s1 = st(pg, 'muteMemory'); e80.ok(approx(s1['volume'], 60, 2.5) and s1['drags'] >= 1 and not s1['muted'], 'drag sets 60%%: %s' % {k:s1[k] for k in ('volume','drags','muted')})
            # mute; remember volume, keep track position & 45% brightness, show restore value
            pg.locator('#ys273MmBtn').click(); pg.wait_for_function("() => __YS273.muteMemory.muted && __YS273.muteMemory.toggles === 1", timeout=900)
            s2 = st(pg, 'muteMemory')
            e80.ok(s2['muted'] and s2['memoryVolume'] == s1['volume'] and s2['displayVolume'] == s1['volume'] and s2['fillPercent'] == s1['volume'], 'mute keeps memory/fill: %s' % {k:s2[k] for k in ('muted','memoryVolume','displayVolume','fillPercent')})
            read_txt = pg.locator('#ys273MmRead').inner_text(); e80.ok('恢复' in read_txt and str(s2['memoryVolume']) in read_txt, 'restore value displayed: ' + read_txt)
            e80.ok('已静音' in pg.locator('#ys273MmBtn').get_attribute('aria-label') or '取消静音' in pg.locator('#ys273MmBtn').get_attribute('aria-label'), 'mute button label updated')
            pg.wait_for_timeout(430)
            css = pg.evaluate("() => { const tr=document.querySelector('#ys273MmCard .ys273-mm-track'), fl=document.querySelector('#ys273MmCard .ys273-mm-fill'), w=document.querySelector('#ys273MmCard .ys273-mm-wave'); return {trackOp:getComputedStyle(tr).opacity, fillOp:getComputedStyle(fl).opacity, fillW:fl.getBoundingClientRect().width, trackW:tr.getBoundingClientRect().width, waveOp:getComputedStyle(w).opacity, waveTr:getComputedStyle(w).transform}; }")
            e80.ok(approx(float(css['trackOp']), 0.45, 0.03) and approx(float(css['fillOp']), 0.45, 0.03), 'muted track/fill brightness 45%%: %s' % css)
            e80.ok(approx(css['fillW'] / css['trackW'], 0.6, 0.06), 'muted fill keeps its position: %s' % (css['fillW'] / css['trackW']))
            e80.ok(float(css['waveOp']) < 0.25, 'waves collapse when muted: %s' % css['waveOp'])
            # drag unmutes and sets new value
            pg.mouse.move(box['x'] + box['width'] * 0.6, sy); pg.mouse.down(); pg.mouse.move(box['x'] + box['width'] * 0.35, sy, steps=5); pg.wait_for_timeout(50)
            sd = st(pg, 'muteMemory'); e80.ok(not sd['muted'] and approx(sd['volume'], 35, 3), 'drag while muted unmutes at new value: %s' % {k:sd[k] for k in ('muted','volume')})
            pg.mouse.up(); pg.wait_for_timeout(420)
            wave_after = pg.evaluate("() => getComputedStyle(document.querySelector('#ys273MmCard .ys273-mm-wave')).opacity")
            e80.ok(float(wave_after) > 0.85, 'waves expand after unmute: %s' % wave_after)
            # toggle restores remembered value
            val35 = st(pg, 'muteMemory')['volume']
            pg.locator('#ys273MmBtn').click(); pg.wait_for_timeout(80); pg.locator('#ys273MmBtn').click(); pg.wait_for_timeout(80)
            sr = st(pg, 'muteMemory'); e80.ok(not sr['muted'] and sr['volume'] == val35, 'unmute restores remembered volume: %s' % {k:sr[k] for k in ('muted','volume','memoryVolume')})
            # keyboard slider
            pg.locator('#ys273MmSlider').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(50); e80.eq(st(pg, 'muteMemory')['volume'], 100, 'End -> 100')
            pg.keyboard.press('Home'); pg.wait_for_timeout(50); e80.eq(st(pg, 'muteMemory')['volume'], 0, 'Home -> 0')
            pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(50); e80.eq(st(pg, 'muteMemory')['volume'], 5, 'ArrowRight +5')
            e80.ok(st(pg, 'muteMemory')['keys'] >= 3 and pg.locator('#ys273MmSlider').get_attribute('aria-valuenow') == '5', 'slider aria + key count')
            pg.evaluate("() => __YS273.muteMemory.configure({thickness:4, amplitude:28, stagger:60, duration:400, memory:50})"); sc = st(pg, 'muteMemory')
            e80.ok(sc['thickness'] == 4 and sc['amplitude'] == 28 and sc['stagger'] == 60 and sc['duration'] == 400 and sc['memory'] == 50, 'configure specs: %s' % {k:sc[k] for k in ('thickness','amplitude','stagger','duration','memory')})
            pg.evaluate("() => __YS273.muteMemory.configure({thickness:3, amplitude:24, stagger:40, duration:320, memory:45})")
            v_before = st(pg, 'muteMemory')['volume']
            pg.evaluate("() => { __YS273.muteMemory.setVolume('bad'); __YS273.muteMemory.setVolume(undefined); }")
            e80.eq(st(pg, 'muteMemory')['volume'], v_before, 'non-finite setVolume ignored')
            pg.evaluate("() => __YS273.muteMemory.setVolume(60)")
        check('mute-memory：音量滑杆 / 静音保留轨道位置与 45% 亮度 / 恢复值 / 拖动解除静音 / 键盘微调', t_mute)

        def t_decibel():
            scroll_card(pg, '#ys273DmCard', '#themePop .es-right'); pg.wait_for_timeout(140)
            s0 = st(pg, 'decibelMeter')
            e80.ok(s0['mounted'] and approx(s0['gainDb'], -18, 0.01) and not s0['lampOn'] and s0['arc'] == 120 and s0['duration'] == 320 and approx(s0['angle'], 16.36, 0.1) and approx(s0['redStartAngle'], 49.09, 0.1), 'decibel initial: %s' % {k:s0[k] for k in ('gainDb','lampOn','arc','duration','angle','redStartAngle')})
            vars = pg.evaluate("() => { const e=document.querySelector('#ys273DmCard'); return {arc:e.style.getPropertyValue('--dm-arc'), redFrom:e.style.getPropertyValue('--dm-red-from'), redLen:e.style.getPropertyValue('--dm-red-len'), lamp:document.querySelector('#ys273DmLamp').classList.contains('is-on')}; }")
            e80.ok(vars['arc'].strip() == '120deg' and approx(float(vars['redFrom'].replace('deg','')), 49.09, 0.1) and not vars['lamp'], 'arc/red vars: %s' % vars)
            # API boundary checks: 0 dB peak on, below off
            pg.evaluate("() => __YS273.decibelMeter.setGain(0)"); s1 = st(pg, 'decibelMeter')
            e80.ok(s1['lampOn'] and approx(s1['gainDb'], 0, 0.01) and approx(s1['angle'], 49.09, 0.1) and pg.locator('#ys273DmLamp').evaluate("el => el.classList.contains('is-on')"), '0 dB lights peak lamp at 49.09°: %s' % {k:s1[k] for k in ('gainDb','lampOn','angle')})
            pg.evaluate("() => __YS273.decibelMeter.setGain(-0.1)"); pg.wait_for_timeout(60); s2 = st(pg, 'decibelMeter')
            e80.ok(not s2['lampOn'] and not pg.locator('#ys273DmLamp').evaluate("el => el.classList.contains('is-on')"), '-0.1 dB turns lamp off')
            pg.evaluate("() => __YS273.decibelMeter.setGain(-60)"); e80.ok(approx(st(pg, 'decibelMeter')['angle'], -60, 0.1), '-60 dB -> -60°')
            pg.evaluate("() => __YS273.decibelMeter.setGain(6)"); e80.ok(approx(st(pg, 'decibelMeter')['angle'], 60, 0.1) and st(pg, 'decibelMeter')['lampOn'], '+6 dB -> +60° + lamp on')
            pg.locator('#ys273DmCard').evaluate("el => el.scrollIntoView({block:'center'})"); pg.wait_for_timeout(80)
            # keyboard
            pg.locator('#ys273DmSlider').focus(); pg.keyboard.press('Home'); pg.wait_for_timeout(40); e80.ok(st(pg, 'decibelMeter')['gainDb'] == -60 and not st(pg, 'decibelMeter')['lampOn'], 'Home -60')
            pg.keyboard.press('End'); pg.wait_for_timeout(40); s3 = st(pg, 'decibelMeter'); e80.ok(s3['gainDb'] == 6 and s3['lampOn'], 'End +6')
            pg.keyboard.press('PageDown'); pg.wait_for_timeout(40); s4 = st(pg, 'decibelMeter'); e80.ok(s4['gainDb'] == 0 and s4['lampOn'], 'PageDown -> 0 dB still peak')
            pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(40); s5 = st(pg, 'decibelMeter'); e80.ok(s5['gainDb'] == -1 and not s5['lampOn'], 'ArrowLeft -> -1 dB lamp off')
            pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(40); e80.ok(st(pg, 'decibelMeter')['gainDb'] == 0 and st(pg, 'decibelMeter')['keys'] >= 5, 'ArrowRight -> 0 dB + keys')
            e80.ok(pg.locator('#ys273DmSlider').get_attribute('aria-valuenow') == '0', 'aria-valuenow updated to 0')
            # pointer drag linear mapping
            box = pg.locator('#ys273DmSlider').bounding_box(); sy = box['y'] + box['height'] / 2
            pg.mouse.move(box['x'] + box['width'] * 0.2, sy); pg.mouse.down(); pg.mouse.move(box['x'] + box['width'] * 0.8, sy, steps=8); pg.wait_for_timeout(60)
            sd = st(pg, 'decibelMeter'); e80.ok(approx(sd['gainDb'], -7.2, 2.5) and not sd['lampOn'] and sd['drags'] >= 1, 'linear drag to 80%% ≈ -7.2 dB: %s' % sd['gainDb'])
            pg.mouse.move(box['x'] + box['width'] + 12, sy, steps=3); pg.mouse.up(); pg.wait_for_timeout(80); s6 = st(pg, 'decibelMeter')
            e80.ok(approx(s6['gainDb'], 6, 0.01) and s6['lampOn'] and s6['drags'] >= 1, 'drag beyond right clamps +6 dB & lamp on: %s' % {k:s6[k] for k in ('gainDb','lampOn','drags')})
            pg.evaluate("() => __YS273.decibelMeter.configure({arc:150})"); s7 = st(pg, 'decibelMeter')
            e80.ok(s7['arc'] == 150 and approx(s7['redStartAngle'], 61.36, 0.1), 'configure arc 150: %s' % {k:s7[k] for k in ('arc','redStartAngle')})
            pg.evaluate("() => __YS273.decibelMeter.configure({arc:120})")
            g_before = st(pg, 'decibelMeter')['gainDb']
            pg.evaluate("() => { __YS273.decibelMeter.setGain(undefined); __YS273.decibelMeter.setGain('bad'); }")
            e80.eq(st(pg, 'decibelMeter')['gainDb'], g_before, 'non-finite setGain ignored')
        check('decibel-meter：-60..+6 dB 线性 120° 弧 / 0 dB 峰值灯亮灭 / 拖动与键盘 / 红区角度', t_decibel)

        # ---------- STORAGE (5) ----------
        open_theme(pg); close_theme(pg); open_storage(pg)

        def t_cart():
            scroll_card(pg, '#ys273CuCard', '#e62StBody'); pg.wait_for_timeout(140)
            s0 = st(pg, 'cartUpdates')
            e80.ok(s0['mounted'] and s0['qty'] == [0,0] and s0['total'] == 0 and s0['prices'] == [12,8] and s0['duration'] == 240 and s0['collapseWidth'] == 40 and s0['expandWidth'] == 110 and s0['max'] == 9, 'cart initial: %s' % {k:s0[k] for k in ('qty','total','prices','duration','max')})
            e80.ok(all(approx(w, 40, 1) for w in s0['pillWidths']), 'zero pills are 40px: %s' % s0['pillWidths'])
            hidden = pg.evaluate("() => { const r=document.querySelector('#ys273CuCard .ys273-cu-row[data-row=\"0\"]'); return {minus:r.querySelector('.ys273-cu-minus').hidden, count:r.querySelector('.ys273-cu-count').hidden, plus:r.querySelector('.ys273-cu-plus').disabled}; }")
            e80.ok(hidden['minus'] and hidden['count'] and not hidden['plus'], 'qty 0 leaves only plus: %s' % hidden)
            plus0 = pg.locator('#ys273CuCard .ys273-cu-row[data-row="0"] .ys273-cu-plus')
            plus0.click(); pg.wait_for_function("() => __YS273.cartUpdates.qty[0] === 1", timeout=900)
            trspec = pg.evaluate("() => { const p=document.querySelector('#ys273CuCard .ys273-cu-row[data-row=\"0\"] .ys273-cu-pill'); const cs=getComputedStyle(p); return {dur:cs.transitionDuration, prop:cs.transitionProperty, anims:p.getAnimations().map(a=>({state:a.playState, dur:a.effect&&a.effect.getTiming&&a.effect.getTiming().duration}))}; }")
            e80.ok('0.24s' in trspec['dur'] and 'width' in trspec['prop'], 'pill width uses 240ms transition: %s' % trspec)
            pg.wait_for_function("() => __YS273.cartUpdates.pillWidths[0] >= 109.5", timeout=1400); s1 = st(pg, 'cartUpdates')
            e80.ok(s1['total'] == 12 and s1['adds'] == 1 and approx(s1['pillWidths'][0], 110, 1), 'one add -> total ¥12 & 110px: %s' % {k:s1[k] for k in ('total','adds','pillWidths')})
            # Enter on plus adds one
            plus0.focus(); pg.keyboard.press('Enter'); pg.wait_for_function("() => __YS273.cartUpdates.qty[0] === 2", timeout=900)
            e80.ok(st(pg, 'cartUpdates')['total'] == 24, 'Enter on plus adds one: total 24')
            # click to 9, plus disables
            for n in range(3, 10):
                plus0.click(); pg.wait_for_function("(n) => __YS273.cartUpdates.qty[0] === n", arg=n, timeout=900)
            s9 = st(pg, 'cartUpdates')
            e80.ok(s9['qty'] == [9,0] and s9['total'] == 108 and s9['plusDisabled'] == [True, False], 'max 9 disables plus: %s' % {k:s9[k] for k in ('qty','total','plusDisabled')})
            e80.eq(pg.locator('#ys273CuCard .ys273-cu-row[data-row="0"] .ys273-cu-count').inner_text(), '9', 'row 0 count 9')
            pg.evaluate("() => document.querySelector('#ys273CuCard .ys273-cu-row[data-row=\"0\"] .ys273-cu-plus').click()"); pg.wait_for_timeout(60)
            e80.eq(st(pg, 'cartUpdates')['qty'][0], 9, 'disabled plus does not add')
            # row 1 adds
            plus1 = pg.locator('#ys273CuCard .ys273-cu-row[data-row="1"] .ys273-cu-plus'); plus1.click(); plus1.click(); pg.wait_for_function("() => __YS273.cartUpdates.qty[1] === 2", timeout=900)
            e80.ok(st(pg, 'cartUpdates')['total'] == 124, 'row 1 ×2 -> total 124')
            # rapid bursts last input wins
            pg.evaluate("() => { const b=document.querySelector('#ys273CuCard .ys273-cu-row[data-row=\"1\"] .ys273-cu-plus'); for(let i=0;i<3;i++) b.click(); }")
            pg.wait_for_function("() => __YS273.cartUpdates.qty[1] === 5", timeout=900); e80.eq(st(pg, 'cartUpdates')['total'], 148, 'rapid 3 adds -> qty 5 total 148')
            # decrease row0 to 1 then to 0 -> collapse & focus jumps to same-row plus
            minus0 = pg.locator('#ys273CuCard .ys273-cu-row[data-row="0"] .ys273-cu-minus')
            for n in range(8, 0, -1):
                minus0.click(); pg.wait_for_function("(n) => __YS273.cartUpdates.qty[0] === n", arg=n, timeout=900)
            minus0.focus(); minus0.click(); pg.wait_for_function("() => __YS273.cartUpdates.qty[0] === 0", timeout=900); pg.wait_for_timeout(40)
            sz = st(pg, 'cartUpdates'); e80.ok(sz['zeros'] >= 1 and sz['focusedRowPlus'] == 0, 'zero collapse moves focus to same-row plus: %s' % {k:sz[k] for k in ('zeros','focusedRowPlus')})
            e80.eq(sz['total'], 40, 'total after row0 zero -> 5×8=40')
            pg.wait_for_function("() => __YS273.cartUpdates.pillWidths[0] <= 40.5", timeout=1200)
            pg.locator('#ys273CuCard .ys273-cu-row[data-row="0"] .ys273-cu-minus').evaluate("el => { if (el.hidden) el.click(); }")
            pg.wait_for_timeout(50); e80.eq(st(pg, 'cartUpdates')['qty'][0], 0, 'hidden minus cannot subtract')
            pg.evaluate("() => __YS273.cartUpdates.configure({duration:120})"); e80.eq(st(pg, 'cartUpdates')['duration'], 120, 'configure duration'); pg.evaluate("() => __YS273.cartUpdates.configure({duration:240})")
        check('cart-updates：单价 12/8 / 0 收成 40px 只留加号 / 110px 胶囊 240ms / 减到 0 焦点到同排加号 / 上限 9 / 快速连点', t_cart)

        def t_gantt():
            scroll_card(pg, '#ys273GsCard', '#e62StBody'); pg.wait_for_timeout(140)
            s0 = st(pg, 'ganttSchedule')
            exp = [(1,2,2,0,40),(2,4,3,20,60),(4,5,2,60,40)]
            e80.ok(s0['mounted'] and s0['days'] == 5 and s0['radius'] == 8 and s0['duration'] == 320 and s0['lift'] == 3 and s0['trailOpacity'] == 25, 'gantt initial config: %s' % {k:s0[k] for k in ('days','radius','duration','lift','trailOpacity')})
            for t, (a,b,sp,lp,wp) in zip(s0['tasks'], exp): e80.ok(t['start'] == a and t['end'] == b and t['span'] == sp and approx(t['leftPct'], lp, 0.01) and approx(t['widthPct'], wp, 0.01), 'initial task %s: %s' % (t['id'], t))
            e80.ok(not s0['trailVisible'] and s0['trail'] is None, 'no trail initially')
            dom = pg.evaluate("""() => { const bars=[...document.querySelectorAll('#ys273GsChart .ys273-gs-bar')]; return bars.map(b=>({task:b.dataset.task, start:b.dataset.start, end:b.dataset.end, left:b.style.left, width:b.style.width, radius:getComputedStyle(b).borderRadius, prev:b.querySelector('.ys273-gs-prev').disabled, next:b.querySelector('.ys273-gs-next').disabled})); }""")
            e80.ok(dom[0]['start'] == '1' and dom[0]['end'] == '2' and dom[0]['left'] == '0%' and dom[0]['width'] == '40%' and dom[1]['left'] == '20%' and dom[1]['width'] == '60%' and dom[2]['left'] == '60%', 'bar DOM geometry: %s' % dom)
            e80.ok(dom[0]['prev'] and dom[2]['next'], 'boundary arrow buttons disabled'); e80.ok(all(x['radius'] == '8px' for x in dom), 'radius 8px')
            bar = pg.locator('#ys273GsChart .ys273-gs-bar[data-task="archive"]')
            bar.focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.ganttSchedule.shifts === 1 && __YS273.ganttSchedule.tasks[1].start === 3", timeout=900)
            pg.wait_for_timeout(380); s1 = st(pg, 'ganttSchedule')
            e80.ok(s1['tasks'][1]['start'] == 3 and s1['tasks'][1]['end'] == 5 and s1['keys'] == 1 and s1['trail'] == {'task':1,'start':2} and s1['trailVisible'], 'ArrowRight moves archive 2-4 -> 3-5 & leaves trail: %s' % {k:s1[k] for k in ('tasks','trail','keys')})
            e80.ok(bar.evaluate("el => el.querySelector('.ys273-gs-next').disabled") and not bar.evaluate("el => el.querySelector('.ys273-gs-prev').disabled"), 'arrow buttons update at end')
            tr = pg.evaluate("() => { const row=document.querySelectorAll('#ys273GsChart .ys273-gs-row')[1]; const t=row.querySelector('.ys273-gs-trail'), b=row.querySelector('.ys273-gs-bar'); return {hidden:t.hidden, left:t.style.left, width:t.style.width, op:getComputedStyle(t).opacity, bl:b.style.left, bw:b.style.width}; }")
            e80.ok(not tr['hidden'] and tr['left'] == '20%' and tr['width'] == '60%' and approx(float(tr['op']), 0.25, 0.02) and tr['bl'] == '40%' and tr['bw'] == '60%', 'trail at old position & bar 40%%: %s' % tr)
            # keyboard left back; trail follows
            pg.keyboard.press('ArrowLeft'); pg.wait_for_function("() => __YS273.ganttSchedule.shifts === 2 && __YS273.ganttSchedule.tasks[1].start === 2 && __YS273.ganttSchedule.keys === 2", timeout=900)
            pg.wait_for_timeout(380); s2 = st(pg, 'ganttSchedule'); e80.ok(s2['trail'] == {'task':1,'start':3} and s2['tasks'][1]['end'] == 4, 'ArrowLeft returns 2-4 trail 3: %s' % s2['trail'])
            # arrow button moves task 0 right one day
            pg.locator('#ys273GsChart .ys273-gs-bar[data-task="index"] .ys273-gs-next').click()
            pg.wait_for_function("() => __YS273.ganttSchedule.shifts === 3 && __YS273.ganttSchedule.tasks[0].start === 2", timeout=900); pg.wait_for_timeout(360)
            s3 = st(pg, 'ganttSchedule'); e80.ok(s3['tasks'][0]['end'] == 3 and s3['trail'] == {'task':0,'start':1}, 'next arrow shifts task 0 to 2-3: %s' % s3['tasks'][0])
            # drag archive one column right with lift
            bar = pg.locator('#ys273GsChart .ys273-gs-bar[data-task="archive"]'); bar.scroll_into_view_if_needed(); pg.wait_for_timeout(80)
            chart_box = pg.locator('#ys273GsChart').bounding_box(); bar_box = bar.bounding_box(); cell = chart_box['width'] / 5
            x0, y0 = bar_box['x'] + bar_box['width'] / 2, bar_box['y'] + bar_box['height'] / 2
            pg.mouse.move(x0, y0); pg.mouse.down(); pg.mouse.move(x0 + cell, y0, steps=8); pg.wait_for_timeout(60)
            sd = st(pg, 'ganttSchedule'); e80.ok(sd['dragging'] and sd['tasks'][1]['start'] == 3 and sd['tasks'][1]['end'] == 5 and sd['trail'] == {'task':1,'start':2}, 'drag preview snaps whole day & trail at original: %s' % {k:sd[k] for k in ('dragging','trail')})
            pg.wait_for_timeout(40); dragging_cls = bar.evaluate("el => el.classList.contains('is-dragging') && el.closest('.ys273-gs-chart').classList.contains('is-dragging-any')")
            e80.ok(dragging_cls, 'dragging class disables transition'); e80.ok(pg.evaluate("() => document.querySelector('#ys273GsChart .ys273-gs-bar[data-task=\"archive\"]').classList.contains('is-dragging')"), 'bar has is-dragging')
            pg.mouse.up(); pg.wait_for_function("() => !__YS273.ganttSchedule.dragging && __YS273.ganttSchedule.shifts === 4", timeout=1200)
            pg.wait_for_timeout(380); s4 = st(pg, 'ganttSchedule')
            e80.ok(s4['tasks'][1]['start'] == 3 and s4['tasks'][1]['end'] == 5 and s4['trail'] == {'task':1,'start':2} and approx(s4['tasks'][1]['leftPct'], 40, 0.01), 'drag commit: %s' % s4['tasks'][1])
            # Esc cancels drag and restores task & previous trail
            bar = pg.locator('#ys273GsChart .ys273-gs-bar[data-task="archive"]'); bar_box = bar.bounding_box(); x0, y0 = bar_box['x'] + bar_box['width'] / 2, bar_box['y'] + bar_box['height'] / 2
            pg.mouse.move(x0, y0); pg.mouse.down(); pg.mouse.move(x0 - cell, y0, steps=7); pg.wait_for_timeout(50)
            e80.eq(st(pg, 'ganttSchedule')['tasks'][1]['start'], 2, 'drag left preview start 2')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(60); se = st(pg, 'ganttSchedule')
            e80.ok(not se['dragging'] and se['cancels'] >= 1 and se['tasks'][1]['start'] == 3 and se['tasks'][1]['end'] == 5, 'Esc cancels drag & restores: %s' % {k:se[k] for k in ('dragging','cancels','tasks')})
            e80.ok(pg.locator('#e62Storage').evaluate("el => !el.hidden"), 'storage panel stays open on Esc cancel')
            pg.mouse.up(); pg.wait_for_timeout(80)
            pg.evaluate("() => __YS273.ganttSchedule.configure({radius:12, lift:5, trailOpacity:40})"); sc = st(pg, 'ganttSchedule')
            e80.ok(sc['radius'] == 12 and sc['lift'] == 5 and sc['trailOpacity'] == 40, 'configure gantt specs: %s' % {k:sc[k] for k in ('radius','lift','trailOpacity')})
            e80.ok(pg.locator('#ys273GsChart .ys273-gs-bar[data-task="archive"]').evaluate("el => getComputedStyle(el).borderRadius") == '12px', 'radius applied')
            pg.evaluate("() => __YS273.ganttSchedule.configure({radius:8, lift:3, trailOpacity:25})")
        check('gantt-schedule：5 天等宽 / 初始 1-2·2-4·4-5 / 整天吸附与淡影 / 方向键与按钮 / Esc 取消 / 320ms·8px·3px', t_gantt)

        def t_kanban():
            scroll_card(pg, '#ys273KdCard', '#e62StBody'); pg.wait_for_timeout(140)
            s0 = st(pg, 'kanbanDragDrop')
            e80.ok(s0['mounted'] and s0['lift'] == 8 and s0['duration'] == 320 and s0['tasks'] == [{'id':'a','col':0},{'id':'b','col':0},{'id':'c','col':1}], 'kanban initial: %s' % s0['tasks'])
            counts = pg.evaluate("() => [...document.querySelectorAll('#ys273KdBoard .ys273-kd-count')].map(e=>e.textContent)")
            e80.eq(counts, ['2','1'], 'initial column counts'); e80.ok(pg.locator('#ys273KdBoard .ys273-kd-placeholder:not([hidden])').count() == 0, 'no placeholder initially')
            taskA = pg.locator('#ys273KdBoard .ys273-kd-task[data-task="a"]')
            taskA.focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.kanbanDragDrop.moves === 1 && __YS273.kanbanDragDrop.tasks[0].col === 1", timeout=900)
            s1 = st(pg, 'kanbanDragDrop'); e80.ok(s1['keyboardMoves'] == 1 and s1['tasks'][0]['col'] == 1, 'ArrowRight moves a to col1: %s' % s1['tasks'])
            e80.ok(pg.evaluate("() => document.activeElement && document.activeElement.dataset.task === 'a'"), 'keyboard move keeps focus on task node')
            e80.eq(pg.evaluate("() => [...document.querySelectorAll('#ys273KdBoard .ys273-kd-count')].map(e=>e.textContent)"), ['1','2'], 'counts after move')
            pg.wait_for_timeout(360); pg.keyboard.press('Enter'); pg.wait_for_function("() => __YS273.kanbanDragDrop.moves === 2 && __YS273.kanbanDragDrop.tasks[0].col === 0", timeout=900)
            e80.ok(st(pg, 'kanbanDragDrop')['keyboardMoves'] == 2, 'Enter toggles back to col0'); pg.wait_for_timeout(360)
            # mouse drag a from col0 to col1 crossing task center over midline
            board = pg.locator('#ys273KdBoard').bounding_box(); tb = taskA.bounding_box(); sx, sy = tb['x'] + tb['width']/2, tb['y'] + tb['height']/2
            tx = board['x'] + board['width'] * 0.78
            pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(sx + 18, sy, steps=3); pg.wait_for_timeout(40)
            sp = st(pg, 'kanbanDragDrop'); e80.ok(sp['draggingId'] == 'a' and sp['targetCol'] == 0, 'before crossing stays target col0: %s' % {k:sp[k] for k in ('draggingId','targetCol')})
            e80.ok(pg.locator('#ys273KdBoard .ys273-kd-col[data-col="0"] .ys273-kd-placeholder').is_visible(), 'placeholder reserved in current col before crossing')
            pg.mouse.move(tx, sy, steps=9); pg.wait_for_timeout(60)
            sd = st(pg, 'kanbanDragDrop'); e80.ok(sd['draggingId'] == 'a' and sd['targetCol'] == 1, 'crossing midline targets col1: %s' % {k:sd[k] for k in ('targetCol',)})
            vis = pg.evaluate("() => ({c0:!document.querySelector('#ys273KdBoard .ys273-kd-col[data-col=\"0\"] .ys273-kd-placeholder').hidden, c1:!document.querySelector('#ys273KdBoard .ys273-kd-col[data-col=\"1\"] .ys273-kd-placeholder').hidden, cls:document.querySelector('#ys273KdBoard .ys273-kd-task[data-task=\"a\"]').classList.contains('is-dragging')})")
            e80.ok(not vis['c0'] and vis['c1'] and vis['cls'], 'dashed placeholder moves to target col: %s' % vis)
            drag_td = pg.evaluate("() => getComputedStyle(document.querySelector('#ys273KdBoard .ys273-kd-task[data-task=\"a\"]')).transitionDuration")
            e80.ok(all(float(x.strip().rstrip('s')) == 0 for x in drag_td.split(',')), 'dragging task follows pointer with no transition lag: ' + drag_td)
            pg.wait_for_timeout(80); pg.mouse.up(); pg.wait_for_function("() => !__YS273.kanbanDragDrop.draggingId && __YS273.kanbanDragDrop.tasks[0].col === 1", timeout=1200)
            sg = st(pg, 'kanbanDragDrop'); e80.ok(sg['moves'] == 3 and sg['drags'] >= 1 and sg['targetCol'] == 1, 'drag drops a into col1: %s' % {k:sg[k] for k in ('moves','drags')})
            e80.ok(pg.evaluate("() => document.querySelector('#ys273KdBoard .ys273-kd-task[data-task=\"a\"]').closest('.ys273-kd-col').dataset.col === '1'"), 'task DOM moved into col1')
            e80.ok(pg.locator('#ys273KdBoard .ys273-kd-placeholder:not([hidden])').count() == 0, 'placeholder hidden after drop')
            pg.wait_for_timeout(380)
            # drag b and cancel with Escape
            taskB = pg.locator('#ys273KdBoard .ys273-kd-task[data-task="b"]'); bb = taskB.bounding_box(); bx, by = bb['x'] + bb['width']/2, bb['y'] + bb['height']/2
            pg.mouse.move(bx, by); pg.mouse.down(); pg.mouse.move(tx, by, steps=8); pg.wait_for_timeout(50)
            e80.eq(st(pg, 'kanbanDragDrop')['targetCol'], 1, 'b drag targets col1')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(70); sc = st(pg, 'kanbanDragDrop')
            e80.ok(not sc['draggingId'] and sc['cancels'] >= 1 and sc['tasks'][1]['col'] == 0 and not pg.locator('#ys273KdBoard .ys273-kd-placeholder:not([hidden])').count(), 'Esc cancels drag & returns b: %s' % {k:sc[k] for k in ('draggingId','cancels')})
            e80.ok(pg.locator('#e62Storage').evaluate("el => !el.hidden"), 'storage stays open after kanban Esc')
            e80.ok('已取消' in pg.locator('#ys273KdRead').inner_text(), 'cancel status not overwritten by counts: ' + pg.locator('#ys273KdRead').inner_text())
            pg.mouse.up(); pg.wait_for_timeout(80)
            e80.eq(pg.evaluate("() => [...document.querySelectorAll('#ys273KdBoard .ys273-kd-count')].map(e=>e.textContent)"), ['1','2'], 'counts after drop/cancel: b | c,a')
            # API move b to col1
            pg.evaluate("() => __YS273.kanbanDragDrop.move(1, 1)"); pg.wait_for_function("() => __YS273.kanbanDragDrop.tasks[1].col === 1", timeout=900)
            e80.eq(pg.evaluate("() => [...document.querySelectorAll('#ys273KdBoard .ys273-kd-count')].map(e=>e.textContent)"), ['0','3'], 'API move b -> counts 0/3')
            pg.evaluate("() => __YS273.kanbanDragDrop.configure({lift:10, duration:200})"); sk = st(pg, 'kanbanDragDrop'); e80.ok(sk['lift'] == 10 and sk['duration'] == 200, 'configure lift/duration'); pg.evaluate("() => __YS273.kanbanDragDrop.configure({lift:8, duration:320})")
        check('kanban-drag-drop：中心过中线换列 / 虚线落点 / 8px 抬起·320ms / Esc 回原列 / 键盘切换列保留焦点', t_kanban)

        def t_sidebar():
            scroll_card(pg, '#ys273CsCard', '#e62StBody'); pg.wait_for_timeout(140)
            s0 = st(pg, 'collapsibleSidebar')
            e80.ok(s0['mounted'] and not s0['collapsed'] and s0['width'] == 116 and approx(s0['sidebarWidth'], 116, 1.2) and s0['duration'] == 320 and s0['mainVisible'], 'sidebar initial 116px: %s' % {k:s0[k] for k in ('collapsed','width','sidebarWidth','mainVisible')})
            e80.ok(s0['names'] == ['概览','存储池','清理队列','分享记录'], 'nav aria names: %s' % s0['names'])
            toggle = pg.locator('#ys273CsToggle'); e80.eq(toggle.get_attribute('aria-expanded'), 'true', 'toggle expanded true'); e80.ok('折叠' in toggle.get_attribute('aria-label'), 'toggle label collapse')
            toggle.click(); pg.wait_for_function("() => __YS273.collapsibleSidebar.collapsed && __YS273.collapsibleSidebar.toggles === 1", timeout=900)
            pg.wait_for_function("() => __YS273.collapsibleSidebar.sidebarWidth <= 45", timeout=1600); s1 = st(pg, 'collapsibleSidebar')
            e80.ok(approx(s1['sidebarWidth'], 44, 1.2) and s1['mainVisible'], 'collapsed width 44px & main pane visible: %s' % {k:s1[k] for k in ('sidebarWidth','mainVisible')})
            e80.eq(toggle.get_attribute('aria-expanded'), 'false', 'aria-expanded false'); e80.ok('展开' in toggle.get_attribute('aria-label'), 'label switches to expand')
            txt = pg.locator('#ys273CsCard .ys273-cs-item[aria-label="概览"] .ys273-cs-txt').evaluate("el => ({vis:getComputedStyle(el).visibility, op:getComputedStyle(el).opacity})")
            e80.ok(txt['vis'] == 'hidden' or float(txt['op']) < 0.05, 'collapsed hides label text: %s' % txt)
            e80.eq(pg.locator('#ys273CsCard .ys273-cs-item[aria-label="概览"]').count(), 1, 'nav button keeps aria label')
            e80.ok(pg.locator('#ys273CsCard .ys273-cs-main').bounding_box()['width'] > 100, 'main column wider than 100px')
            # keyboard Enter expands
            pg.wait_for_timeout(360); toggle.focus(); pg.keyboard.press('Enter'); pg.wait_for_function("() => !__YS273.collapsibleSidebar.collapsed && __YS273.collapsibleSidebar.toggles === 2 && __YS273.collapsibleSidebar.keys >= 1", timeout=1200)
            pg.wait_for_function("() => __YS273.collapsibleSidebar.sidebarWidth >= 115", timeout=1600)
            e80.ok(approx(st(pg, 'collapsibleSidebar')['sidebarWidth'], 116, 1.2), 'keyboard Enter expands back to 116px')
            # configure width and collapse/expand endpoints
            pg.evaluate("() => __YS273.collapsibleSidebar.configure({width:104})"); pg.wait_for_function("() => Math.abs(__YS273.collapsibleSidebar.sidebarWidth - 104) <= 1.2", timeout=1500)
            e80.ok(approx(st(pg, 'collapsibleSidebar')['sidebarWidth'], 104, 1.2) and st(pg, 'collapsibleSidebar')['expandedPx'] == 104, 'configure width 104 applied')
            pg.locator('#ys273CsToggle').click(); pg.wait_for_function("() => __YS273.collapsibleSidebar.collapsed && Math.abs(__YS273.collapsibleSidebar.sidebarWidth - 44) <= 1.2", timeout=1700)
            pg.locator('#ys273CsToggle').click(); pg.wait_for_function("() => !__YS273.collapsibleSidebar.collapsed && Math.abs(__YS273.collapsibleSidebar.sidebarWidth - 104) <= 1.2", timeout=1700)
            e80.ok(approx(st(pg, 'collapsibleSidebar')['sidebarWidth'], 104, 1.5), 'collapsed 44 <-> expanded configured width 104')
            pg.locator('#ys273CsToggle').click(); pg.wait_for_function("() => __YS273.collapsibleSidebar.collapsed && Math.abs(__YS273.collapsibleSidebar.sidebarWidth - 44) <= 1.2", timeout=1700)
            pg.evaluate("() => __YS273.collapsibleSidebar.configure({width:116, duration:200})"); pg.locator('#ys273CsToggle').click(); pg.wait_for_timeout(300)
            e80.ok(st(pg, 'collapsibleSidebar')['duration'] == 200 and not st(pg, 'collapsibleSidebar')['collapsed'], 'configure duration 200')
        check('collapsible-sidebar：116↔44px 320ms / 原生按钮 aria 与文字收起 / 主栏常显 / 键盘 Enter', t_sidebar)

        def t_rope():
            scroll_card(pg, '#ys273SrCard', '#e62StBody'); pg.wait_for_timeout(140)
            s0 = st(pg, 'springRope')
            e80.ok(s0['mounted'] and s0['offset'] == 0 and s0['controlY'] == 75 and s0['stretch'] == 40 and s0['duration'] == 640 and s0['pathD'] == 'M 16 75 Q 160 75 304 75', 'rope initial curve: %s' % {k:s0[k] for k in ('offset','controlY','stretch','duration','pathD')})
            e80.eq(pg.locator('#ys273SrKnot').get_attribute('role'), 'slider', 'knot role slider')
            knot = pg.locator('#ys273SrKnot'); kb = knot.bounding_box(); kx, ky = kb['x'] + kb['width']/2, kb['y'] + kb['height']/2
            pg.mouse.move(kx, ky); pg.mouse.down(); pg.mouse.move(kx, ky + 30, steps=7); pg.wait_for_timeout(40)
            sd = st(pg, 'springRope')
            e80.ok(sd['dragging'] and approx(sd['offset'], 30, 1.5) and approx(sd['controlY'], 75 + 2 * sd['offset'], 0.2) and f"Q 160 {round(sd['controlY'])}" in sd['pathD'], 'drag stretches knot & doubles control offset: %s' % {k:sd[k] for k in ('offset','controlY','pathD')})
            e80.ok(pg.evaluate("() => document.querySelector('#ys273SrCard').classList.contains('is-dragging')"), 'rope card has is-dragging')
            pg.mouse.up(); pg.wait_for_function("() => __YS273.springRope.animating && __YS273.springRope.plucks === 1", timeout=900)
            pg.wait_for_timeout(120); mid = st(pg, 'springRope'); e80.ok(mid['offset'] != 30 and abs(mid['offset']) < 30 + 2, 'spring oscillates after release: offset=%s' % mid['offset'])
            pg.wait_for_function("() => !__YS273.springRope.animating", timeout=1500); s1 = st(pg, 'springRope')
            e80.ok(s1['offset'] == 0 and s1['controlY'] == 75 and s1['lastOscillations'] >= 2 and s1['drags'] == 1 and s1['pathD'] == 'M 16 75 Q 160 75 304 75', 'damped spring settles with oscillations: %s' % {k:s1[k] for k in ('offset','lastOscillations','drags','pathD')})
            # clamp at -40; new drag aborts rebound
            kb = knot.bounding_box(); kx, ky = kb['x'] + kb['width']/2, kb['y'] + kb['height']/2
            pg.mouse.move(kx, ky); pg.mouse.down(); pg.mouse.move(kx, ky - 100, steps=8); pg.wait_for_timeout(40)
            sc = st(pg, 'springRope'); e80.ok(approx(sc['offset'], -40, 0.2) and approx(sc['controlY'], -5, 0.4), 'stretch clamps at 40px: offset=%s controlY=%s' % (sc['offset'], sc['controlY']))
            pg.mouse.up(); pg.wait_for_function("() => __YS273.springRope.animating", timeout=800); pg.wait_for_timeout(80)
            e80.ok(st(pg, 'springRope')['animating'], 'rebound still animating before regrab')
            pg.evaluate("""() => { const k=document.querySelector('#ys273SrKnot'); const r=k.getBoundingClientRect(); const cx=r.left+r.width/2, cy=r.top+r.height/2; k.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,cancelable:true,button:0,buttons:1,pointerId:88,clientX:cx,clientY:cy,pointerType:'mouse',isPrimary:true})); k.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,cancelable:true,pointerId:88,buttons:1,clientX:cx,clientY:cy+22,pointerType:'mouse',isPrimary:true})); }""")
            pg.wait_for_function("() => __YS273.springRope.dragging && !__YS273.springRope.animating", timeout=800)
            pg.wait_for_timeout(40); pg.keyboard.press('Escape'); pg.wait_for_timeout(70)
            se = st(pg, 'springRope'); e80.ok(not se['dragging'] and not se['animating'] and se['offset'] == 0 and se['cancels'] >= 1, 'Esc cancels drag/rebound: %s' % {k:se[k] for k in ('dragging','animating','offset','cancels')})
            e80.ok(pg.locator('#e62Storage').evaluate("el => !el.hidden"), 'storage stays open on rope Esc')
            pg.mouse.up(); pg.wait_for_timeout(80)
            # keyboard arrow stretch & Enter pluck
            knot.focus(); pg.keyboard.press('ArrowDown'); pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(60); sk = st(pg, 'springRope')
            e80.ok(approx(sk['offset'], 16, 0.2) and approx(sk['controlY'], 107, 0.4) and sk['keys'] == 2 and knot.get_attribute('aria-valuenow') == '16', 'ArrowDown ×2 -> offset 16, aria-valuenow 16: %s' % {k:sk[k] for k in ('offset','controlY','keys')})
            pg.keyboard.press('Enter'); pg.wait_for_function("() => __YS273.springRope.animating && __YS273.springRope.plucks >= 2", timeout=900)
            pg.wait_for_function("() => !__YS273.springRope.animating", timeout=1500); e80.ok(st(pg, 'springRope')['offset'] == 0, 'keyboard pluck settles')
            pg.evaluate("() => __YS273.springRope.configure({stretch:30, duration:500})"); e80.ok(st(pg, 'springRope')['stretch'] == 30 and st(pg, 'springRope')['duration'] == 500, 'configure stretch/duration')
            pg.evaluate("() => __YS273.springRope.pull(-30)"); pg.wait_for_function("() => __YS273.springRope.animating", timeout=800)
            pg.wait_for_function("() => !__YS273.springRope.animating", timeout=1300); e80.ok(st(pg, 'springRope')['offset'] == 0, 'API pull rebounds to 0')
            pg.evaluate("() => __YS273.springRope.configure({stretch:40, duration:640})")
        check('spring-rope：40px 拉伸 / 控制点两倍 / 松手阻尼振荡 / 再拖中止 / 键盘与 Esc 取消', t_rope)

        # ---------- HELP (5) ----------
        close_storage(pg); open_help(pg)

        def t_refraction():
            scroll_card(pg, '#ys273RfCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(160)
            s0 = st(pg, 'scrollRefraction')
            e80.ok(s0['mounted'] and s0['p'] == 0 and s0['distance'] == 640 and s0['dispersion'] == 14 and s0['edge'] == 100 and s0['inwardX'] == 0.24 and s0['inwardY'] == 52 and s0['canvas'] == {'w':560,'h':336} and s0['maxScroll'] == 640, 'refraction initial specs: %s' % {k:s0[k] for k in ('distance','dispersion','edge','canvas','maxScroll')})
            e80.ok(not s0['compare'], 'desktop compare defaults off'); e80.eq(pg.locator('#ys273RfCanvas').get_attribute('width'), '560', 'canvas width 560'); e80.eq(pg.locator('#ys273RfCanvas').get_attribute('height'), '336', 'canvas height 336')
            e80.eq(pg.locator('#ys273RfCompare').get_attribute('aria-pressed'), 'false', 'compare aria false')
            hashes = """() => { const c=document.querySelector('#ys273RfCanvas'), g=c.getContext('2d'); const h=(y0,hh)=>{ const d=g.getImageData(0,y0,c.width,hh).data; let s=0; for(let i=0;i<d.length;i+=4){ s=(s*33 + d[i]*3 + d[i+1]*5 + d[i+2]*7)>>>0; } return s; }; return {top:h(0,40), mid:h(140,56), bot:h(296,40)}; }"""
            h0 = pg.evaluate(hashes)
            pg.locator('#ys273RfCompare').click(); pg.wait_for_function("() => __YS273.scrollRefraction.compare === true", timeout=900); pg.wait_for_timeout(80)
            e80.eq(pg.locator('#ys273RfCompare').get_attribute('aria-pressed'), 'true', 'compare aria true')
            h1 = pg.evaluate(hashes)
            e80.ok(h1['top'] != h0['top'] and h1['bot'] != h0['bot'], 'edge rows refract vs original: top %s->%s bot %s->%s' % (h0['top'], h1['top'], h0['bot'], h1['bot']))
            e80.eq(h1['mid'], h0['mid'], 'middle rows identical to original (only 100px edges bend)')
            pg.locator('#ys273RfCompare').click(); pg.wait_for_function("() => __YS273.scrollRefraction.compare === false", timeout=900); pg.wait_for_timeout(60)
            f0 = st(pg, 'scrollRefraction')['frames']
            pg.locator('#ys273RfScroll').evaluate("(el) => { el.scrollTop = 320; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollRefraction.p - 0.5) <= 0.02 && __YS273.scrollRefraction.frames > 0", timeout=1500); pg.wait_for_timeout(80)
            s1 = st(pg, 'scrollRefraction'); e80.ok(approx(s1['p'], 0.5, 0.02) and s1['frames'] > f0 and approx(s1['scrollTop'], 320, 1), 'scroll p=0.5: %s' % {k:s1[k] for k in ('p','scrollTop','frames')})
            h2 = pg.evaluate(hashes); e80.ok(h2['top'] != h0['top'], 'refraction render changes with scroll position')
            pg.locator('#ys273RfScroll').evaluate("(el) => { el.scrollTop = 9999; }"); pg.wait_for_function("() => __YS273.scrollRefraction.p >= 0.999", timeout=1500)
            s2 = st(pg, 'scrollRefraction'); e80.ok(s2['p'] == 1 and approx(s2['scrollTop'], 640, 1) and approx(s2['maxScroll'], 640, 1), 'clamps at 640px / p=1: %s' % {k:s2[k] for k in ('p','scrollTop','maxScroll')})
            pg.locator('#ys273RfScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_function("() => __YS273.scrollRefraction.p === 0", timeout=1500)
            pg.locator('#ys273RfScroll').focus(); pg.keyboard.press('ArrowDown'); pg.wait_for_function("() => __YS273.scrollRefraction.scrollTop > 0", timeout=1200)
            e80.ok(st(pg, 'scrollRefraction')['scrollTop'] > 0, 'ArrowDown scrolls region')
            pg.locator('#ys273RfScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_timeout(80)
        check('scroll-refraction：560×336 画布 / 100px 边缘折射与中间原图一致 / 640px 行程 / 对比切换 / 方向键', t_refraction)

        def t_imagezoom():
            scroll_card(pg, '#ys273IzCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(160)
            s0 = st(pg, 'scrollImageZoom')
            e80.ok(s0['mounted'] and s0['p'] == 0 and s0['scale'] == 0.65 and s0['radius'] == 36 and s0['start'] == 0.65 and s0['maxRadius'] == 36 and s0['distance'] == 500 and s0['maxScroll'] == 500 and s0['imgSrcReady'] and bool(s0['alt']), 'image zoom initial: %s' % {k:s0[k] for k in ('p','scale','radius','distance','maxScroll','imgSrcReady')})
            src = pg.locator('#ys273IzImg').get_attribute('src'); e80.ok(src.startswith('data:image/svg+xml'), 'inline svg data uri')
            geom = """() => { const f=document.querySelector('#ys273IzFrame'), i=document.querySelector('#ys273IzImg'); const cs=getComputedStyle(f); const tr=cs.transform; const m=tr==='none'?null:new DOMMatrixReadOnly(tr); return {scale:m?m.a:1, radius:parseFloat(cs.borderTopLeftRadius), fTransform:tr, imgTransform:getComputedStyle(i).transform}; }"""
            g0 = pg.evaluate(geom)
            e80.ok(g0['fTransform'] != 'none' and approx(g0['scale'], 0.65, 0.01) and approx(g0['radius'], 36, 0.6) and g0['imgTransform'] == 'none', 'initial frame scale .65 radius 36 & img not double-scaled: %s' % g0)
            pg.locator('#ys273IzScroll').evaluate("(el) => { el.scrollTop = 250; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollImageZoom.p - 0.5) <= 0.02", timeout=1500); pg.wait_for_timeout(120)
            s1 = st(pg, 'scrollImageZoom'); g1 = pg.evaluate(geom)
            e80.ok(approx(s1['scale'], 0.825, 0.012) and approx(s1['radius'], 18, 0.9) and approx(g1['scale'], 0.825, 0.01) and approx(g1['radius'], 18, 0.6), 'p=0.5 -> scale .825 / radius 18px: state=%s css=%s' % (s1, g1))
            pg.locator('#ys273IzScroll').evaluate("(el) => { el.scrollTop = 500; }"); pg.wait_for_function("() => Math.abs(__YS273.scrollImageZoom.p - 1) <= 0.005", timeout=1500); pg.wait_for_timeout(120)
            s2 = st(pg, 'scrollImageZoom'); g2 = pg.evaluate(geom)
            e80.ok(s2['scale'] == 1 and s2['radius'] == 0 and g2['fTransform'] == 'none' and g2['scale'] == 1 and g2['radius'] == 0, 'end -> scale 1, radius 0, transform none: %s / %s' % (s2, g2))
            pg.locator('#ys273IzScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_function("() => __YS273.scrollImageZoom.p === 0", timeout=1500); pg.wait_for_timeout(100)
            s3 = st(pg, 'scrollImageZoom'); e80.ok(s3['scale'] == 0.65 and s3['radius'] == 36, 'reverse scroll restores .65 / 36: %s' % {k:s3[k] for k in ('scale','radius')})
            pg.locator('#ys273IzScroll').focus(); pg.keyboard.press('ArrowDown'); pg.wait_for_function("() => __YS273.scrollImageZoom.scrollTop > 0", timeout=1200)
            pg.locator('#ys273IzScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_timeout(80)
        check('scroll-image-zoom：65%→100% 与 36→0px 圆角随滚动 / 内联 SVG / 反向回缩 / 单层变换', t_imagezoom)

        def t_path():
            scroll_card(pg, '#ys273PdCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(160)
            s0 = st(pg, 'scrollPathDrawing')
            e80.ok(s0['mounted'] and s0['p'] == 0 and s0['dashOffset'] == 1 and s0['width'] == 5 and s0['maxScroll'] == 400 and s0['pathLength'] == 1 and s0['viewBox'] == '0 0 320 180', 'path initial: %s' % {k:s0[k] for k in ('p','dashOffset','width','maxScroll','viewBox')})
            pdom = pg.evaluate("() => { const p=document.querySelector('#ys273PdPath'), cs=getComputedStyle(p), sv=p.ownerSVGElement; return {plen:p.getAttribute('pathLength'), da:p.style.strokeDasharray, off:p.style.strokeDashoffset, op:p.style.opacity, compOff:cs.strokeDashoffset, compW:cs.strokeWidth, cap:cs.strokeLinecap, vb:sv?sv.getAttribute('viewBox'):null}; }")
            e80.ok(pdom['plen'] == '1' and pdom['da'] == '1' and pdom['off'] == '1' and pdom['op'] == '0' and pdom['vb'] == '0 0 320 180', 'p=0 path hidden (no stray cap dot): %s' % pdom)
            e80.ok(pdom['compW'] == '5px' and pdom['cap'] == 'round', '5px round-cap stroke: %s' % pdom)
            pg.locator('#ys273PdScroll').evaluate("(el) => { el.scrollTop = 200; }"); pg.wait_for_function("() => Math.abs(__YS273.scrollPathDrawing.p - 0.5) <= 0.02", timeout=1500); pg.wait_for_timeout(80)
            s1 = st(pg, 'scrollPathDrawing'); pd1 = pg.evaluate("() => { const p=document.querySelector('#ys273PdPath'); return {off:p.style.strokeDashoffset, op:p.style.opacity}; }")
            e80.ok(approx(s1['dashOffset'], 0.5, 0.02) and approx(float(pd1['off']), 0.5, 0.02) and pd1['op'] == '1', 'p=0.5 -> dashoffset .5 visible: %s / %s' % (s1, pd1))
            pg.locator('#ys273PdScroll').evaluate("(el) => { el.scrollTop = 400; }"); pg.wait_for_function("() => __YS273.scrollPathDrawing.p >= 0.999", timeout=1500); pg.wait_for_timeout(80)
            s2 = st(pg, 'scrollPathDrawing'); pd2 = pg.evaluate("() => { const p=document.querySelector('#ys273PdPath'); return {off:p.style.strokeDashoffset, op:p.style.opacity}; }")
            e80.ok(s2['dashOffset'] == 0 and approx(s2['scrollTop'], 400, 1) and float(pd2['off']) == 0 and pd2['op'] == '1', 'p=1 -> fully drawn: %s / %s' % (s2, pd2))
            pg.locator('#ys273PdScroll').evaluate("(el) => { el.scrollTop = 100; }"); pg.wait_for_function("() => Math.abs(__YS273.scrollPathDrawing.p - 0.25) <= 0.02", timeout=1500); pg.wait_for_timeout(80)
            e80.ok(approx(st(pg, 'scrollPathDrawing')['dashOffset'], 0.75, 0.02), 'scroll back retracts to .75')
            pg.evaluate("() => __YS273.scrollPathDrawing.configure({width:8})"); pg.wait_for_timeout(50); e80.ok(st(pg, 'scrollPathDrawing')['width'] == 8 and pg.locator('#ys273PdPath').evaluate("el => getComputedStyle(el).strokeWidth") == '8px', 'configure width 8px')
            pg.evaluate("() => __YS273.scrollPathDrawing.configure({width:20})"); e80.eq(st(pg, 'scrollPathDrawing')['width'], 10, 'width clamps to 10')
            pg.evaluate("() => __YS273.scrollPathDrawing.configure({width:5})")
            pg.locator('#ys273PdScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_function("() => __YS273.scrollPathDrawing.p === 0", timeout=1500)
            pg.locator('#ys273PdScroll').focus(); pg.keyboard.press('ArrowDown'); pg.wait_for_function("() => __YS273.scrollPathDrawing.scrollTop > 0", timeout=1200)
            pg.locator('#ys273PdScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_timeout(80)
        check('scroll-path-drawing：pathLength=1 / 0→100% 描边与反向收缩 / 端点隐藏防圆帽残留 / 线宽 2–10 / 方向键', t_path)

        def t_story():
            scroll_card(pg, '#ys273SsCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(160)
            s0 = st(pg, 'scrollStory')
            e80.ok(s0['mounted'] and s0['p'] == 0 and s0['maxScroll'] == 400 and s0['fade'] == 12 and s0['thresholds'] == [0.25,0.75] and s0['activeScene'] == 0 and s0['opacities'] == [1,0,0] and s0['ariaHidden'] == ['false','true','true'] and s0['accessibleScene'] == 0, 'story initial: %s' % {k:s0[k] for k in ('p','maxScroll','fade','thresholds','activeScene','opacities','ariaHidden')})
            e80.eq(pg.locator('#ys273SsTrack .ys273-ss-scene').count(), 3, '3 story scenes')
            def set_scroll(v, want_p):
                pg.locator('#ys273SsScroll').evaluate("(el, v) => { el.scrollTop = v; }", v)
                pg.wait_for_function("(wp) => Math.abs(__YS273.scrollStory.p - wp) <= 0.015", arg=want_p, timeout=1500); pg.wait_for_timeout(90)
                return st(pg, 'scrollStory')
            s1 = set_scroll(100, 0.25)
            e80.ok(s1['activeScene'] == 1 and 0.35 < s1['opacities'][0] < 0.65 and 0.35 < s1['opacities'][1] < 0.65 and s1['opacities'][2] == 0, 'p=.25 crossfade 50/50 scene0->1: %s / %s' % (s1['opacities'], s1['activeScene']))
            e80.eq(s1['ariaHidden'], ['true','false','true'], 'crossfade exposes only scene 1 to AT')
            s2 = set_scroll(200, 0.5)
            e80.ok(s2['activeScene'] == 1 and s2['opacities'] == [0,1,0] and s2['ariaHidden'] == ['true','false','true'], 'p=.5 scene 1 fully visible: %s' % s2['opacities'])
            s3 = set_scroll(300, 0.75)
            e80.ok(s3['activeScene'] == 2 and 0.35 < s3['opacities'][1] < 0.65 and 0.35 < s3['opacities'][2] < 0.65 and s3['opacities'][0] == 0, 'p=.75 crossfade 50/50 scene1->2: %s' % s3['opacities'])
            e80.eq(s3['ariaHidden'], ['true','true','false'], 'crossfade exposes only scene 2 to AT')
            vis = pg.evaluate("() => [...document.querySelectorAll('#ys273SsTrack .ys273-ss-scene')].map(e => ({op:getComputedStyle(e).opacity, vis:getComputedStyle(e).visibility, aria:e.getAttribute('aria-hidden')}))")
            e80.ok(vis[1]['vis'] == 'visible' and vis[2]['vis'] == 'visible' and float(vis[1]['op']) > 0.3 and float(vis[2]['op']) > 0.3, 'both crossfading scenes visibly painted: %s' % vis)
            s4 = set_scroll(400, 1.0)
            e80.ok(s4['activeScene'] == 2 and s4['opacities'] == [0,0,1] and s4['ariaHidden'] == ['true','true','false'], 'p=1 scene 2 fully visible')
            set_scroll(0, 0)
            pg.locator('#ys273SsScroll').focus(); pg.keyboard.press('ArrowDown'); pg.wait_for_function("() => __YS273.scrollStory.scrollTop > 0", timeout=1200)
            e80.ok(st(pg, 'scrollStory')['scrollTop'] > 0, 'ArrowDown scrolls story')
            pg.locator('#ys273SsScroll').evaluate("(el) => { el.scrollTop = 0; }"); pg.wait_for_timeout(80)
        check('scroll-story：25%/75% 章节切换 / 12% 交叉淡化 / 仅一个场景可读给读屏 / 400px 行程 / 方向键', t_story)

        def t_ring():
            scroll_card(pg, '#ys273RgCard', '#drawer'); pg.wait_for_timeout(160)
            s0 = st(pg, 'ringGallery')
            e80.ok(s0['mounted'] and s0['count'] == 6 and s0['index'] == 0 and s0['pos'] == 0 and s0['radius'] == 90 and s0['duration'] == 320 and s0['stepDeg'] == 60 and s0['pxPerStep'] == 64, 'ring initial: %s' % {k:s0[k] for k in ('count','index','pos','radius','duration','stepDeg','pxPerStep')})
            e80.eq(pg.locator('#ys273RgStage .ys273-rg-item').count(), 6, '6 ring items')
            info = pg.evaluate("""() => { const items=[...document.querySelectorAll('#ys273RgStage .ys273-rg-item')]; const st=document.querySelector('#ys273RgStage').getBoundingClientRect(); return items.map(el=>{ const r=el.getBoundingClientRect(); return {i:+el.dataset.i, angle:+el.dataset.angle, front:el.classList.contains('is-front'), cur:el.getAttribute('aria-current'), tab:el.tabIndex, op:parseFloat(getComputedStyle(el).opacity), cx:r.left+r.width/2, cy:r.top+r.height/2, tr:el.style.transform}; }).map(o=>({...o, dx:Math.round((o.cx-(st.left+st.width/2))*10)/10, dy:Math.round((o.cy-(st.top+st.height/2))*10)/10})); }""")
            front = [x for x in info if x['front']]; e80.eq(len(front), 1, 'one front item'); e80.eq(front[0]['i'], 0, 'item 0 front')
            e80.ok(approx(front[0]['dx'], 0, 1.2) and approx(front[0]['dy'], 0, 1.2) and front[0]['cur'] == 'true' and front[0]['tab'] == 0, 'front centered/current/tabindex 0: %s' % front[0])
            e80.ok('translate3d(0px, 0px, 90px)' in front[0]['tr'], 'front at z=90px: ' + front[0]['tr'])
            e80.ok(approx(info[1]['angle'], 60, 0.2) and approx(info[5]['angle'], -60, 0.2) and info[3]['angle'] == 180, 'angles 60° spacing: %s' % [x['angle'] for x in info])
            e80.ok(info[1]['dx'] > 55 and info[5]['dx'] < -55 and approx(info[1]['dx'], -info[5]['dx'], 1.5), 'left/right side items symmetric: %s / %s' % (info[1]['dx'], info[5]['dx']))
            e80.ok(info[3]['op'] <= 0.5 and all(x['tab'] == -1 for x in info if not x['front']), 'back item dimmed & non-front tabindex -1')
            stage = pg.locator('#ys273RgStage'); batch = stage.bounding_box(); cx, cy = batch['x'] + batch['width']/2, batch['y'] + batch['height']/2
            # drag left 70 -> snaps to index 1
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 70, cy, steps=8); pg.wait_for_timeout(40)
            sd = st(pg, 'ringGallery'); e80.ok(sd['dragging'] and approx(sd['pos'], 70/64, 0.08) and sd['direction'] == 1, 'drag preview pos=.094/px step & direction +1: %s' % {k:sd[k] for k in ('pos','direction','dragging')})
            e80.ok(pg.locator('#ys273RgCard').evaluate("el => el.classList.contains('is-dragging')"), 'card is-dragging while ring turns')
            pg.mouse.up(); pg.wait_for_function("() => !__YS273.ringGallery.dragging && __YS273.ringGallery.snaps === 1", timeout=1200)
            s1 = st(pg, 'ringGallery'); e80.ok(s1['index'] == 1 and s1['pos'] == 1 and s1['settling'], 'release snaps to 1 & settling flag: %s' % {k:s1[k] for k in ('index','pos','settling')})
            pg.wait_for_function("() => !__YS273.ringGallery.settling", timeout=1500); s1b = st(pg, 'ringGallery')
            e80.ok(s1b['index'] == 1 and pg.locator('#ys273RgStage .ys273-rg-item[data-i="1"]').evaluate("el => el.classList.contains('is-front') && el.getAttribute('aria-current') === 'true'"), 'item 1 becomes front after settle')
            angs = pg.evaluate("() => [...document.querySelectorAll('#ys273RgStage .ys273-rg-item')].map(e=>+e.dataset.angle)")
            e80.ok(approx(angs[0], -60, 0.2) and angs[1] == 0 and approx(angs[2], 60, 0.2), 'angles after index1: %s' % angs)
            # small drag 20 doesn't change index
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 20, cy, steps=4); pg.mouse.up(); pg.wait_for_function("() => __YS273.ringGallery.snaps === 2 && !__YS273.ringGallery.settling", timeout=1600)
            s2 = st(pg, 'ringGallery'); e80.ok(s2['index'] == 1, 'nearest snap keeps index 1: %s' % s2['index'])
            pg.wait_for_timeout(120)
            # keyboard wrap keeps cumulative direction
            stage.focus(); pg.keyboard.press('ArrowLeft'); pg.wait_for_function("() => __YS273.ringGallery.keys === 1 && __YS273.ringGallery.index === 0 && !__YS273.ringGallery.settling", timeout=1600)
            e80.ok(st(pg, 'ringGallery')['direction'] == -1 and st(pg, 'ringGallery')['pos'] == 0, 'ArrowLeft -> 0 dir -1')
            pg.keyboard.press('ArrowLeft'); pg.wait_for_function("() => __YS273.ringGallery.keys === 2 && __YS273.ringGallery.index === 5 && !__YS273.ringGallery.settling", timeout=1600)
            s3 = st(pg, 'ringGallery'); e80.ok(s3['pos'] == -1 and s3['direction'] == -1 and pg.locator('#ys273RgStage .ys273-rg-item[data-i="5"]').evaluate("el => el.classList.contains('is-front')"), 'wrap left keeps pos=-1 dir=-1 front item5: %s' % {k:s3[k] for k in ('pos','index','direction')})
            pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.ringGallery.keys === 3 && __YS273.ringGallery.index === 0 && !__YS273.ringGallery.settling", timeout=1600)
            pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.ringGallery.keys === 4 && __YS273.ringGallery.index === 1 && !__YS273.ringGallery.settling", timeout=1600)
            e80.ok(st(pg, 'ringGallery')['pos'] == 1 and st(pg, 'ringGallery')['direction'] == 1, 'ArrowRight ×2 returns to pos1 dir+1')
            # click side item with a real pointer event brings it to front
            pg.locator('#ys273RgStage .ys273-rg-item[data-i="2"]').click()
            pg.wait_for_function("() => __YS273.ringGallery.index === 2 && !__YS273.ringGallery.settling", timeout=1600)
            e80.ok(st(pg, 'ringGallery')['pos'] == 2 and st(pg, 'ringGallery')['direction'] == 1, 'click side item 2 snaps to front')
            # Escape cancels drag and keeps drawer
            pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx - 30, cy, steps=5); pg.wait_for_timeout(30)
            pg.keyboard.press('Escape'); pg.wait_for_timeout(70)
            se = st(pg, 'ringGallery'); e80.ok(not se['dragging'] and se['cancels'] >= 1 and approx(se['pos'], 2, 0.01) and se['index'] == 2, 'Esc cancels drag & restores pos: %s' % {k:se[k] for k in ('dragging','cancels','pos')})
            e80.ok(pg.locator('#drawerPanel').evaluate("el => !el.hidden && !!el.querySelector('.panel-body.guide')"), 'help drawer stays open after ring Esc')
            pg.mouse.up(); pg.wait_for_timeout(140); e80.eq(st(pg, 'ringGallery')['index'], 2, 'Esc cancel mouseup does not change ring index')
            pg.wait_for_timeout(240)
            pg.evaluate("() => __YS273.ringGallery.configure({radius:100, duration:300})"); sg = st(pg, 'ringGallery')
            e80.ok(sg['radius'] == 100 and sg['duration'] == 300, 'configure radius/duration')
            pg.wait_for_timeout(60); tr = pg.locator('#ys273RgStage .ys273-rg-item[data-i="2"]').evaluate("el => el.style.transform"); e80.ok('translate3d(0px, 0px, 100px)' in tr, 'radius 100 reflected in transforms: ' + tr)
            pg.evaluate("() => __YS273.ringGallery.configure({radius:90, duration:320})")
        check('ring-gallery：6 图 60° 环 / 64px 步长拖动吸附 / 320ms 收敛 / 键盘正反向跨首尾 / Esc 取消', t_ring)

        # ---------- SHARE (5) ----------
        close_all(pg); open_share(pg)

        def scroll_share(sel):
            pg.evaluate("""(sel) => { const c=document.querySelector('#drawer'); const el=document.querySelector(sel); if(!c || !el) return; const r=el.getBoundingClientRect(), cr=c.getBoundingClientRect(); c.scrollTop += (r.top - cr.top) - 10; }""", sel)
            pg.wait_for_timeout(170)

        def t_vc():
            scroll_share('#ys273VcCard')
            s0 = st(pg, 'verificationCodeInput')
            e80.ok(s0['mounted'] and s0['value'] == '' and s0['length'] == 0 and not s0['completed'] and s0['completes'] == 0 and s0['lift'] == 6 and s0['duration'] == 240 and s0['stagger'] == 48 and s0['tabStops'] == 1, 'VC initial state: %s' % {k:s0[k] for k in ('value','completed','lift','duration','stagger','tabStops')})
            e80.eq(pg.locator('#ys273VcBoxes .ys273-vc-cell').count(), 6, '6 digit boxes')
            tabs = pg.evaluate("() => [...document.querySelectorAll('#ys273VcCard input, #ys273VcCard button, #ys273VcCard [tabindex]')].filter(e => e.tabIndex >= 0).length")
            e80.eq(tabs, 1, 'single tab stop in VC card')
            pg.locator('#ys273VcInput').focus(); pg.wait_for_function("() => __YS273.verificationCodeInput.focused && __YS273.verificationCodeInput.activeIndex === 0", timeout=900)
            e80.ok(pg.locator('#ys273VcBoxes .ys273-vc-cell[data-i="0"]').evaluate("el => el.classList.contains('is-active')"), 'empty focus frames first cell')
            pg.keyboard.press('Tab'); pg.wait_for_timeout(60)
            e80.ok(pg.evaluate("() => !document.activeElement.classList.contains('ys273-vc-cell')"), 'Tab leaves the single input (no 6 tab stops)')
            pg.locator('#ys273VcInput').focus()
            pg.keyboard.type('12a3b4567', delay=15)
            pg.wait_for_function("() => __YS273.verificationCodeInput.completed && __YS273.verificationCodeInput.completes === 1", timeout=1500)
            s1 = st(pg, 'verificationCodeInput'); e80.ok(s1['value'] == '123456' and s1['length'] == 6 and s1['lifts'] == 6 and s1['activeIndex'] == -1, 'letters/7th digit stripped -> first 6 digits: %s' % {k:s1[k] for k in ('value','lifts','activeIndex')})
            e80.ok(s1['animating'] > 0, 'WAAPI lift stagger running right after completion: %s' % s1['animating'])
            glyphs = pg.evaluate("() => [...document.querySelectorAll('#ys273VcBoxes .ys273-vc-cell .ys273-vc-glyph')].map(e=>e.textContent)")
            e80.eq(glyphs, ['1','2','3','4','5','6'], 'six boxes show digits')
            e80.eq(pg.locator('#ys273VcBoxes').get_attribute('data-complete'), '1', 'boxes data-complete 1')
            pg.wait_for_function("() => __YS273.verificationCodeInput.animating === 0", timeout=1500)
            # Backspace breaks completeness, cancels animation & returns active frame to last box
            pg.locator('#ys273VcInput').focus(); pg.keyboard.press('Backspace')
            pg.wait_for_function("() => !__YS273.verificationCodeInput.completed && __YS273.verificationCodeInput.length === 5", timeout=1000); pg.wait_for_timeout(50)
            s2 = st(pg, 'verificationCodeInput')
            e80.ok(s2['value'] == '12345' and s2['completes'] == 1 and s2['animating'] == 0 and s2['activeIndex'] == 5, 'Backspace -> incomplete/anim stopped/frame 6: %s' % {k:s2[k] for k in ('value','completes','animating','activeIndex')})
            e80.ok(not pg.locator('#ys273VcCard').evaluate("el => el.classList.contains('is-complete')") and pg.locator('#ys273VcBoxes .ys273-vc-cell.is-complete').count() == 0, 'complete style cleared')
            # leading zeros preserved
            pg.locator('#ys273VcInput').fill('001122'); pg.wait_for_function("() => __YS273.verificationCodeInput.completed && __YS273.verificationCodeInput.value === '001122'", timeout=1200)
            s3 = st(pg, 'verificationCodeInput'); e80.ok(s3['completes'] == 2 and s3['lifts'] == 12 and s3['value'] == '001122', 'leading zeros preserved & completes++. %s' % {k:s3[k] for k in ('value','completes','lifts')})
            g3 = pg.evaluate("() => [...document.querySelectorAll('#ys273VcBoxes .ys273-vc-cell .ys273-vc-glyph')].map(e=>e.textContent)"); e80.eq(g3, ['0','0','1','1','2','2'], 'boxes show 001122')
            pg.wait_for_function("() => __YS273.verificationCodeInput.animating === 0", timeout=1500)
            # punctuation stripped while already complete does not re-count
            pg.locator('#ys273VcInput').fill('12-34 567'); pg.wait_for_function("() => __YS273.verificationCodeInput.value === '123456'", timeout=1200)
            s4 = st(pg, 'verificationCodeInput'); e80.ok(s4['completes'] == 2 and s4['lifts'] == 12, 'punct stripped to 6 digits without duplicate complete: %s' % {k:s4[k] for k in ('value','completes','lifts')})
            pg.wait_for_function("() => __YS273.verificationCodeInput.animating === 0", timeout=1500)
            pg.locator('#ys273VcInput').focus(); pg.keyboard.press('Backspace'); pg.wait_for_function("() => __YS273.verificationCodeInput.value === '12345' && !__YS273.verificationCodeInput.completed", timeout=1000)
            # active frame advances as digits are entered from empty
            pg.locator('#ys273VcInput').fill(''); pg.wait_for_function("() => __YS273.verificationCodeInput.activeIndex === 0", timeout=900)
            pg.keyboard.type('7'); pg.wait_for_function("() => __YS273.verificationCodeInput.value === '7' && __YS273.verificationCodeInput.activeIndex === 1", timeout=900)
            e80.ok(pg.locator('#ys273VcBoxes .ys273-vc-cell[data-i="1"]').evaluate("el => el.classList.contains('is-active')") and not pg.locator('#ys273VcBoxes .ys273-vc-cell[data-i="0"]').evaluate("el => el.classList.contains('is-active')"), 'focus frame moves to next empty box')
            # configure lift/duration changes WAAPI timing
            pg.evaluate("() => __YS273.verificationCodeInput.configure({lift:8, duration:300})"); sc = st(pg, 'verificationCodeInput')
            e80.ok(sc['lift'] == 8 and sc['duration'] == 300 and approx(sc['stagger'], 60, 0.01), 'configure lift/duration/stagger: %s' % {k:sc[k] for k in ('lift','duration','stagger')})
            pg.locator('#ys273VcInput').fill('888888'); pg.wait_for_function("() => __YS273.verificationCodeInput.completed && __YS273.verificationCodeInput.completes === 3", timeout=1200)
            e80.ok(st(pg, 'verificationCodeInput')['lifts'] == 18, 'lift spec applied to new completion')
            pg.wait_for_function("() => __YS273.verificationCodeInput.animating === 0", timeout=1500)
            pg.evaluate("() => __YS273.verificationCodeInput.configure({lift:6, duration:240})")
        check('verification-code-input：单输入单 Tab 位 / 过滤非数字与前 6 位 / 保留前导 0 / 每格 6px·240ms 延迟 48ms 弹跳与取消 / 焦点框推进', t_vc)

        def t_copy():
            scroll_share('#ys273CcCard')
            s0 = st(pg, 'copyConfirmation')
            e80.ok(s0['mounted'] and s0['code'] == 'YS-7391' and s0['copies'] == 0 and not s0['copied'] and s0['failures'] == 0 and s0['resetMs'] == 1600 and s0['label'] == '复制提取码' and s0['icon'] == 'copy', 'copy initial: %s' % {k:s0[k] for k in ('code','copies','copied','resetMs','label','icon')})
            btn = pg.locator('#ys273CcBtn'); w0 = btn.evaluate("el => el.offsetWidth")
            btn.click(); pg.wait_for_function("() => __YS273.copyConfirmation.copies === 1 && __YS273.copyConfirmation.copied", timeout=1500)
            s1 = st(pg, 'copyConfirmation'); e80.ok(s1['failures'] == 0 and s1['label'] == '已复制' and s1['icon'] == 'check', 'copied state: %s' % {k:s1[k] for k in ('copies','failures','copied','label','icon')})
            clip = pg.evaluate("() => navigator.clipboard.readText()"); e80.eq(clip, 'YS-7391', 'clipboard actually contains code')
            e80.ok(btn.evaluate("el => el.classList.contains('is-copied') && el.getAttribute('aria-label').includes('已复制')"), 'button is-copied class + aria label')
            pg.wait_for_timeout(320)
            vis = pg.evaluate("() => { const b=document.querySelector('#ys273CcBtn'), cp=b.querySelector('.ys273-cc-copy'), ck=b.querySelector('.ys273-cc-check'); const cs=getComputedStyle(b); return {w:b.offsetWidth, rw:b.getBoundingClientRect().width, transform:cs.transform, copyOp:parseFloat(getComputedStyle(cp).opacity), checkOp:parseFloat(getComputedStyle(ck).opacity), copyScale:getComputedStyle(cp).transform, checkScale:getComputedStyle(ck).transform}; }")
            m = pg.evaluate("(tr) => new DOMMatrixReadOnly(tr).a", vis['transform'])
            e80.ok(vis['w'] == w0 and approx(vis['rw'] / vis['w'], 1.035, 0.012) and approx(m, 1.035, 0.01), 'button layout width stable & pressed scale 1.035: %s' % vis)
            e80.ok(vis['copyOp'] < 0.05 and vis['checkOp'] > 0.95, 'copy icon rotates out, check icon morphs in: copy=%s check=%s' % (vis['copyOp'], vis['checkOp']))
            # reset timer
            pg.wait_for_function("() => !__YS273.copyConfirmation.copied", timeout=2600)
            e80.ok(st(pg, 'copyConfirmation')['label'] == '复制提取码' and st(pg, 'copyConfirmation')['icon'] == 'copy', 'resets after 1600ms')
            # keyboard Enter counts keys & copies
            btn.focus(); pg.keyboard.press('Enter'); pg.wait_for_function("() => __YS273.copyConfirmation.copies === 2 && __YS273.copyConfirmation.copied", timeout=1500)
            s2 = st(pg, 'copyConfirmation'); e80.ok(s2['keys'] >= 1 and s2['label'] == '已复制', 'keyboard Enter copies & counts keys: %s' % {k:s2[k] for k in ('copies','keys','label')})
            pg.wait_for_function("() => !__YS273.copyConfirmation.copied", timeout=2600)
            # timer is reset by a second click: configure 800ms, click, wait 500, click, wait 430 -> still copied
            pg.evaluate("() => __YS273.copyConfirmation.configure({resetMs:800})"); e80.eq(st(pg, 'copyConfirmation')['resetMs'], 800, 'configure resetMs 800')
            btn.click(); pg.wait_for_function("() => __YS273.copyConfirmation.copies === 3 && __YS273.copyConfirmation.copied", timeout=1500)
            pg.wait_for_timeout(500); btn.click(); pg.wait_for_function("() => __YS273.copyConfirmation.copies === 4 && __YS273.copyConfirmation.copied", timeout=1500)
            pg.wait_for_timeout(430); e80.ok(st(pg, 'copyConfirmation')['copied'], 'second click restarts reset timer (still copied past 800ms from first)')
            pg.wait_for_function("() => !__YS273.copyConfirmation.copied", timeout=1500)
            # a stale slow copy completion must not resurrect the copied state
            pg.evaluate("""() => {
              const clip = navigator.clipboard; window.__ccWrite = clip.writeText; let n = 0;
              Object.defineProperty(clip, 'writeText', { configurable:true, value: () => new Promise(res => { n++; if (n === 1) setTimeout(res, 650); else res(); }) });
            }""")
            pg.evaluate("() => __YS273.copyConfirmation.configure({resetMs:400})")
            c_before = st(pg, 'copyConfirmation')['copies']
            btn.click(); pg.wait_for_timeout(30); btn.click()
            pg.wait_for_function("() => __YS273.copyConfirmation.copies >= %d && !__YS273.copyConfirmation.copied" % (c_before + 2), timeout=2600)
            pg.wait_for_timeout(400); so = st(pg, 'copyConfirmation')
            e80.ok(so['copies'] == c_before + 2 and not so['copied'] and so['label'] == '复制提取码', 'stale copy completion does not resurrect copied state: %s' % {k:so[k] for k in ('copies','copied','label')})
            pg.evaluate("() => { Object.defineProperty(navigator.clipboard, 'writeText', { configurable:true, value: window.__ccWrite }); delete window.__ccWrite; }")
            pg.evaluate("() => __YS273.copyConfirmation.configure({resetMs:1600})")
        check('copy-confirmation：实际写入剪贴板 / 文案与图标变形 260ms / 1.035 按压反馈 / 宽度不抖 / 1.6s 复位与重复点击续时 / 键盘触发', t_copy)

        def t_scissor():
            scroll_share('#ys273ScrCard')
            s0 = st(pg, 'scissorReveal')
            e80.ok(s0['mounted'] and s0['progress'] == 0 and not s0['revealed'] and s0['threshold'] == 70 and s0['duration'] == 1200 and s0['travelRatio'] == 78 and s0['phase'] == 'idle' and s0['cuts'] == 0, 'scissor initial: %s' % {k:s0[k] for k in ('progress','revealed','threshold','duration','travelRatio','phase')})
            dom0 = pg.evaluate("""() => { const c=document.querySelector('#ys273ScrCard'), st=document.querySelector('#ys273ScrStage'), sc=document.querySelector('#ys273ScrScissor'), tp=document.querySelector('.ys273-scr-top'), bp=document.querySelector('.ys273-scr-bottom'); return {blade:c.style.getPropertyValue('--scr-blade').trim(), dur:c.style.getPropertyValue('--scr-dur').trim(), scLeft:sc.style.left, top:tp.style.transform, bot:bp.style.transform, topOp:tp.style.opacity, botOp:bp.style.opacity, phase:c.dataset.phase, h:st.getBoundingClientRect().height}; }""")
            e80.ok(dom0['blade'] == '9deg' and dom0['dur'] == '1200ms' and dom0['scLeft'] == '6%' and dom0['topOp'] == '1' and dom0['botOp'] == '1' and dom0['phase'] == 'idle', 'initial DOM: %s' % dom0)
            sc = pg.locator('#ys273ScrScissor')
            sc.click(); pg.wait_for_function("() => __YS273.scissorReveal.plays === 1 && __YS273.scissorReveal.cutting && __YS273.scissorReveal.phase === 'cut'", timeout=1200)
            e80.eq(st(pg, 'scissorReveal')['drags'], 0, 'clicking to auto-play does not count as drag')
            pg.wait_for_function("() => __YS273.scissorReveal.phase === 'move' && __YS273.scissorReveal.move > 0.1 && __YS273.scissorReveal.move < 0.95", timeout=1800); sm = st(pg, 'scissorReveal')
            e80.ok(sm['progress'] == 100 and 0 < sm['move'] < 1 and sm['cutting'] and sm['phase'] == 'move', 'cut ends at 100%% after 72%% (864ms) then reveal moves: %s' % {k:sm[k] for k in ('progress','move','phase')})
            pg.wait_for_function("() => __YS273.scissorReveal.revealed && __YS273.scissorReveal.cuts === 1 && !__YS273.scissorReveal.cutting", timeout=1800)
            pg.wait_for_timeout(60); s1 = st(pg, 'scissorReveal'); dom1 = pg.evaluate("""() => ({top:document.querySelector('#ys273ScrCard .ys273-scr-top').style.transform, topOp:document.querySelector('#ys273ScrCard .ys273-scr-top').style.opacity, botOp:document.querySelector('#ys273ScrCard .ys273-scr-bottom').style.opacity, left:document.querySelector('#ys273ScrScissor').style.left, revealedCls:document.querySelector('#ys273ScrStage').classList.contains('is-revealed'), phase:document.querySelector('#ys273ScrCard').dataset.phase})""")
            e80.ok(s1['progress'] == 100 and s1['move'] == 1 and s1['revealed'] and s1['phase'] == 'idle' and approx(s1['bladeAngle'], 9, 0.1), 'auto play final state: %s' % {k:s1[k] for k in ('progress','move','revealed','phase','bladeAngle')})
            e80.ok(dom1['left'] == '84%' and dom1['revealedCls'] and approx(float(dom1['topOp']), 0.04, 0.01) and approx(float(dom1['botOp']), 0.04, 0.01) and 'translateY(130%)' in dom1['top'].replace('-130%','130%') and '48%' not in dom1['top'], 'papers separate 130%% & fade to .04, scissors 84%%: %s' % dom1)
            # click revealed scissor resets (no drag started)
            sc.click(); pg.wait_for_function("() => __YS273.scissorReveal.resets >= 1 && !__YS273.scissorReveal.revealed && __YS273.scissorReveal.progress === 0", timeout=1000); pg.wait_for_timeout(80)
            s2 = st(pg, 'scissorReveal'); e80.ok(s2['resets'] == 1 and s2['drags'] == 0 and s2['cuts'] == 1, 'click after reveal resets without counting drags: %s' % {k:s2[k] for k in ('resets','drags','cuts')})
            e80.ok(pg.locator('.ys273-scr-top').evaluate("el => el.style.opacity") == '1' and pg.locator('#ys273ScrScissor').evaluate("el => el.style.left") == '6%', 'reset restores papers & scissor')
            # drag 25% -> progress 25%, blade opens to 20deg; release at 50% below 70% returns closed
            stbox = pg.locator('#ys273ScrStage').bounding_box(); sb = sc.bounding_box(); sx, sy = sb['x'] + sb['width']/2, sb['y'] + sb['height']/2; travel = stbox['width'] * 0.78
            pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(sx + travel * 0.25, sy, steps=6); pg.wait_for_timeout(40)
            sd = st(pg, 'scissorReveal')
            e80.ok(sd['dragging'] and approx(sd['progress'], 25, 2) and approx(sd['bladeAngle'], 20, 1.2) and sd['phase'] == 'idle', '25%% drag opens blades to ~20°: %s' % {k:sd[k] for k in ('progress','bladeAngle','dragging')})
            vars = pg.evaluate("() => { const c=document.querySelector('#ys273ScrCard'); return {blade:c.style.getPropertyValue('--scr-blade').trim(), top:document.querySelector('.ys273-scr-top').style.transform, cls:document.querySelector('#ys273ScrStage').classList.contains('is-dragging')}; }")
            e80.ok(vars['cls'] and 'translateY(-20.5%)' in vars['top'] and approx(float(vars['blade'].replace('deg','')), sd['bladeAngle'], 0.3), 'drag vars sync paper cut & blades: %s' % vars)
            pg.mouse.move(sx + travel * 0.5, sy, steps=5); pg.wait_for_timeout(30); e80.ok(approx(st(pg, 'scissorReveal')['progress'], 50, 2), 'drag to 50%')
            pg.mouse.up(); pg.wait_for_function("() => __YS273.scissorReveal.phase === 'return'", timeout=900)
            pg.wait_for_function("() => __YS273.scissorReveal.phase === 'idle' && __YS273.scissorReveal.progress === 0", timeout=1300); s3 = st(pg, 'scissorReveal')
            e80.ok(not s3['revealed'] and s3['cuts'] == 1 and s3['drags'] == 1, 'release under 70%% returns closed, no cut: %s' % {k:s3[k] for k in ('progress','revealed','cuts','drags')})
            # drag 75% >= threshold cuts; synthetic click after drag does not reset/cancel
            sb = sc.bounding_box(); sx, sy = sb['x'] + sb['width']/2, sb['y'] + sb['height']/2
            pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(sx + travel * 0.75, sy, steps=8); pg.wait_for_timeout(30)
            e80.ok(approx(st(pg, 'scissorReveal')['progress'], 75, 2) and st(pg, 'scissorReveal')['drags'] == 2, 'drag to 75%')
            resets_before = st(pg, 'scissorReveal')['resets']
            pg.mouse.up(); pg.wait_for_function("() => __YS273.scissorReveal.cutting && (__YS273.scissorReveal.phase === 'cut' || __YS273.scissorReveal.phase === 'move')", timeout=900)
            pg.wait_for_timeout(80); e80.ok(st(pg, 'scissorReveal')['resets'] == resets_before, 'ghost click after drag suppressed')
            pg.wait_for_function("() => __YS273.scissorReveal.revealed && __YS273.scissorReveal.cuts === 2", timeout=2600)
            pg.wait_for_timeout(80); e80.ok(st(pg, 'scissorReveal')['resets'] == resets_before, 'still no reset once revealed')
            # reset then Escape cancels active drag
            sc.click(); pg.wait_for_function("() => __YS273.scissorReveal.resets >= 2 && !__YS273.scissorReveal.revealed", timeout=1000); pg.wait_for_timeout(350)
            sb = sc.bounding_box(); sx, sy = sb['x'] + sb['width']/2, sb['y'] + sb['height']/2
            pg.mouse.move(sx, sy); pg.mouse.down(); pg.mouse.move(sx + travel * 0.15, sy, steps=4); pg.wait_for_timeout(30)
            e80.ok(st(pg, 'scissorReveal')['dragging'] and approx(st(pg, 'scissorReveal')['progress'], 15, 2), 'drag 15%')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(70); se = st(pg, 'scissorReveal')
            e80.ok(not se['dragging'] and not se['revealed'] and se['progress'] == 0 and se['cancels'] >= 1 and se['phase'] == 'idle', 'Esc cancels drag: %s' % {k:se[k] for k in ('dragging','progress','cancels','cancels')})
            e80.ok(pg.locator('#ys273VcCard').evaluate("el => el.getBoundingClientRect().width > 0"), 'share panel stays open after scissor Esc')
            pg.mouse.up(); pg.wait_for_timeout(80)
            # auto play Esc cancels mid-cut
            canc0 = st(pg, 'scissorReveal')['cancels']; sc.click(); pg.wait_for_function("() => __YS273.scissorReveal.cutting && __YS273.scissorReveal.phase === 'cut'", timeout=1000)
            pg.wait_for_timeout(160); e80.ok(st(pg, 'scissorReveal')['progress'] > 2, 'auto cut progressing')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(70); sa = st(pg, 'scissorReveal')
            e80.ok(not sa['cutting'] and not sa['revealed'] and sa['progress'] == 0 and sa['phase'] == 'idle' and sa['cancels'] > canc0, 'Esc cancels cut animation: %s' % {k:sa[k] for k in ('cutting','progress','phase','cancels')})
            # keyboard Enter / Space trigger play
            keys0 = st(pg, 'scissorReveal')['keys']; plays0 = st(pg, 'scissorReveal')['plays']; sc.focus()
            pg.keyboard.press('Enter'); pg.wait_for_function("(p0) => __YS273.scissorReveal.plays > p0 && (__YS273.scissorReveal.cutting || __YS273.scissorReveal.revealed)", arg=plays0, timeout=1000)
            pg.wait_for_timeout(60); sc.focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(60)
            plays1 = st(pg, 'scissorReveal')['plays']; pg.keyboard.press(' '); pg.wait_for_function("(p0) => __YS273.scissorReveal.plays > p0", arg=plays1, timeout=1000)
            pg.wait_for_timeout(60); pg.keyboard.press('Escape'); pg.wait_for_timeout(60)
            sk = st(pg, 'scissorReveal'); e80.ok(sk['keys'] >= keys0 + 2 and sk['plays'] >= plays0 + 2 and sk['progress'] == 0, 'Enter/Space trigger auto play & count keys: %s' % {k:sk[k] for k in ('keys','plays','progress')})
            # blur cancels active cut
            canc1 = st(pg, 'scissorReveal')['cancels']; sc.click(); pg.wait_for_function("() => __YS273.scissorReveal.cutting", timeout=1000); pg.wait_for_timeout(100)
            pg.evaluate("() => document.querySelector('#ys273CcBtn').focus()"); pg.wait_for_timeout(80); sb2 = st(pg, 'scissorReveal')
            e80.ok(sb2['cancels'] > canc1 and not sb2['cutting'] and sb2['progress'] == 0, 'blur cancels active cut: %s' % {k:sb2[k] for k in ('cancels','cutting','progress')})
            pg.evaluate("() => __YS273.scissorReveal.configure({threshold:60, duration:800, travelRatio:70})"); sconf = st(pg, 'scissorReveal')
            e80.ok(sconf['threshold'] == 60 and sconf['duration'] == 800 and sconf['travelRatio'] == 70, 'configure threshold/duration/travelRatio')
            pg.evaluate("() => __YS273.scissorReveal.configure({threshold:70, duration:1200, travelRatio:78})")
        check('scissor-reveal：1200ms（剪切 72% + 揭开 28%）/ 刀口开合 / 拖动阈值 70% 与回退 / 点击重置 / Esc·blur 取消 / 回车空格播放', t_scissor)

        def t_spotlight():
            scroll_share('#ys273ScCard')
            pg.mouse.move(5, 5); pg.wait_for_timeout(360)
            s0 = st(pg, 'spotlightCard')
            e80.ok(s0['mounted'] and s0['enabled'] and s0['finePointer'] and s0['transitionMs'] == 260 and not s0['reduced'], 'spotlight enabled on desktop fine pointer: %s' % {k:s0[k] for k in ('enabled','finePointer','transitionMs','reduced')})
            face = pg.locator('#ys273ScFace'); fb = face.bounding_box(); fx, fy = fb['x'] + fb['width'] * 0.25, fb['y'] + fb['height'] * 0.4
            pg.mouse.move(fx, fy); pg.wait_for_function("() => __YS273.spotlightCard.active && __YS273.spotlightCard.moves >= 1", timeout=1000); pg.wait_for_timeout(320)
            s1 = st(pg, 'spotlightCard')
            e80.ok(approx(s1['x'], fb['width'] * 0.25, 3) and approx(s1['y'], fb['height'] * 0.4, 3), 'spotlight coords follow pointer: %s vs %s,%s' % ((s1['x'], s1['y']), fb['width']*0.25, fb['height']*0.4))
            d1 = pg.evaluate("""() => { const f=document.querySelector('#ys273ScFace'), g=document.querySelector('#ys273ScFace .ys273-sc-glow'); return {x:f.style.getPropertyValue('--sc-x'), y:f.style.getPropertyValue('--sc-y'), dur:f.style.getPropertyValue('--sc-dur'), on:f.classList.contains('is-on'), enabled:f.classList.contains('is-enabled'), glowOp:parseFloat(getComputedStyle(g).opacity), bg:getComputedStyle(g).backgroundImage}; }""")
            e80.ok(d1['on'] and d1['enabled'] and d1['x'] == f"{s1['x']}px" and d1['y'] == f"{s1['y']}px" and d1['dur'] == '260ms' and d1['glowOp'] > 0.92, 'CSS vars + glow painted: %s' % d1)
            e80.ok('radial-gradient' in d1['bg'], 'radial spotlight gradient present')
            rd1 = pg.locator('#ys273ScRead').inner_text()
            pg.mouse.move(fb['x'] + fb['width'] * 0.75, fb['y'] + fb['height'] * 0.65); pg.wait_for_function("() => __YS273.spotlightCard.moves >= 2 && __YS273.spotlightCard.x > 40", timeout=1000); pg.wait_for_timeout(80)
            s2 = st(pg, 'spotlightCard'); x1 = float(face.evaluate("el => el.style.getPropertyValue('--sc-x')").replace('px',''))
            e80.ok(s2['x'] > s1['x'] and approx(s2['x'], fb['width'] * 0.75, 3) and approx(x1, s2['x'], 1), 'spotlight follows second point: %s' % s2['x'])
            rd2 = pg.locator('#ys273ScRead').inner_text()
            e80.ok(rd1 == '聚光已点亮' and rd2 == rd1, 'aria-live announces once on enter, moves do not spam: %r -> %r' % (rd1, rd2))
            pg.mouse.move(5, 5); pg.wait_for_function("() => !__YS273.spotlightCard.active && __YS273.spotlightCard.leaves >= 1", timeout=1000); pg.wait_for_timeout(340)
            s3 = st(pg, 'spotlightCard'); glow = pg.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#ys273ScFace .ys273-sc-glow')).opacity)")
            e80.ok(not s3['active'] and glow < 0.05 and not face.evaluate("el => el.classList.contains('is-on')"), 'leaving fades glow out: %s' % glow)
            rd3 = pg.locator('#ys273ScRead').inner_text(); e80.ok(rd3 != rd1 and '将指针' in rd3, 'aria-live returns to hint on leave: ' + rd3)
            pg.wait_for_timeout(60); e80.ok(st(pg, 'spotlightCard')['leaves'] >= 2 and pg.evaluate("() => !document.querySelector('#ys273ScFace').classList.contains('is-on')"), 'hovering away again increments leaves')
        check('spotlight-card：桌面细指针聚光跟随 / --sc-x/y 与 120px 径向光 / 260ms 淡入淡出 / 离开熄灭', t_spotlight)

        def t_tabs():
            scroll_share('#ys273EtCard'); pg.wait_for_function("() => __YS273.elasticTabs.width > 0", timeout=1200)
            s0 = st(pg, 'elasticTabs')
            e80.ok(s0['active'] == 0 and s0['tabs'] == ['1 小时','1 天','7 天'] and s0['duration'] == 360 and s0['clicks'] == 0 and s0['keys'] == 0 and s0['panelLabelledBy'] == 'ys273EtTab0', 'tabs initial: %s' % {k:s0[k] for k in ('active','tabs','duration','panelLabelledBy','left','width')})
            roles = pg.evaluate("""() => { const tabs=[...document.querySelectorAll('#ys273EtTabs .ys273-et-tab')], p=document.querySelector('#ys273EtPanel'), ind=document.querySelector('#ys273EtInd'); return {tabs:tabs.map(b=>({role:b.getAttribute('role'), controls:b.getAttribute('aria-controls'), sel:b.getAttribute('aria-selected'), tab:b.tabIndex, id:b.id, w:b.getBoundingClientRect().width, left:b.getBoundingClientRect().left})), panel:{role:p.getAttribute('role'), labelled:p.getAttribute('aria-labelledby'), text:p.textContent}, ind:{w:ind.getBoundingClientRect().width, h:ind.getBoundingClientRect().height, left:ind.getBoundingClientRect().left}}; }""")
            e80.ok(all(x['role'] == 'tab' and x['controls'] == 'ys273EtPanel' for x in roles['tabs']) and roles['tabs'][0]['sel'] == 'true' and roles['tabs'][0]['tab'] == 0 and [x['tab'] for x in roles['tabs']] == [0,-1,-1], 'tab roles + aria-controls + roving tabindex: %s' % roles['tabs'])
            e80.ok(roles['panel']['role'] == 'tabpanel' and roles['panel']['labelled'] == 'ys273EtTab0' and '1 小时' in roles['panel']['text'], 'tabpanel wired to tab0')
            e80.ok(approx(roles['ind']['w'], roles['tabs'][0]['w'], 1.2) and approx(roles['ind']['left'], roles['tabs'][0]['left'], 1.2) and approx(roles['ind']['h'], 32, 0.6), 'indicator matches tab0 rect & 32px height: %s' % roles['ind'])
            pg.locator('#ys273EtTab1').click(); pg.wait_for_function("() => __YS273.elasticTabs.active === 1 && __YS273.elasticTabs.clicks === 1", timeout=900)
            s1 = st(pg, 'elasticTabs'); e80.ok(s1['label'] == '1 天' and s1['panelLabelledBy'] == 'ys273EtTab1', 'click tab1 -> 1 天 & labelledby: %s' % {k:s1[k] for k in ('active','label','panelLabelledBy')})
            st1 = pg.evaluate("""() => { const tabs=[...document.querySelectorAll('#ys273EtTabs .ys273-et-tab')], p=document.querySelector('#ys273EtPanel'); return {sels:tabs.map(b=>b.getAttribute('aria-selected')), tabs:tabs.map(b=>b.tabIndex), text:p.textContent, activeCls:tabs.map(b=>b.classList.contains('is-active'))}; }""")
            e80.ok(st1['sels'] == ['false','true','false'] and st1['tabs'] == [-1,0,-1] and '1 天' in st1['text'] and st1['activeCls'] == [False,True,False], 'aria-selected/tabindex/panel update: %s' % st1)
            pg.wait_for_timeout(440)
            al = pg.evaluate("""() => { const t=document.querySelector('#ys273EtTab1').getBoundingClientRect(), i=document.querySelector('#ys273EtInd').getBoundingClientRect(), cs=getComputedStyle(document.querySelector('#ys273EtInd')); return {tw:t.width, tl:t.left, iw:i.width, il:i.left, dur:cs.transitionDuration, prop:cs.transitionProperty, tf:cs.transitionTimingFunction}; }""")
            e80.ok(approx(al['iw'], al['tw'], 1.3) and approx(al['il'], al['tl'], 1.3), 'indicator settles on tab1: %s' % al)
            e80.ok('0.36s' in al['dur'] and 'left' in al['prop'] and 'width' in al['prop'], '360ms left/width transition: %s' % al)
            e80.ok('0.34, 1.56, 0.64, 1' in al['tf'] or 'cubic-bezier(0.34, 1.56, 0.64, 1)' in al['tf'], 'overshoot cubic-bezier(.34,1.56,.64,1): ' + al['tf'])
            # keyboard nav: roving focus + wrap + Home/End
            pg.locator('#ys273EtTab1').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.elasticTabs.active === 2 && __YS273.elasticTabs.keys === 1", timeout=900)
            e80.ok(pg.evaluate("() => document.activeElement.id === 'ys273EtTab2'"), 'ArrowRight focuses tab2'); pg.wait_for_timeout(60)
            pg.keyboard.press('ArrowRight'); pg.wait_for_function("() => __YS273.elasticTabs.active === 0 && __YS273.elasticTabs.keys === 2", timeout=900)
            e80.ok(pg.evaluate("() => document.activeElement.id === 'ys273EtTab0'"), 'ArrowRight wraps to tab0'); pg.wait_for_timeout(60)
            pg.keyboard.press('ArrowLeft'); pg.wait_for_function("() => __YS273.elasticTabs.active === 2 && __YS273.elasticTabs.keys === 3", timeout=900)
            e80.ok(pg.evaluate("() => document.activeElement.id === 'ys273EtTab2'"), 'ArrowLeft wraps to tab2'); pg.wait_for_timeout(60)
            pg.keyboard.press('Home'); pg.wait_for_function("() => __YS273.elasticTabs.active === 0 && __YS273.elasticTabs.keys === 4", timeout=900)
            e80.ok(pg.evaluate("() => document.activeElement.id === 'ys273EtTab0'"), 'Home focuses tab0'); pg.wait_for_timeout(60)
            pg.keyboard.press('End'); pg.wait_for_function("() => __YS273.elasticTabs.active === 2 && __YS273.elasticTabs.keys === 5", timeout=900)
            e80.ok(pg.evaluate("() => document.activeElement.id === 'ys273EtTab2'"), 'End focuses tab2'); pg.wait_for_timeout(440)
            al2 = pg.evaluate("() => { const t=document.querySelector('#ys273EtTab2').getBoundingClientRect(), i=document.querySelector('#ys273EtInd').getBoundingClientRect(); return {dw:Math.abs(t.width-i.width), dl:Math.abs(t.left-i.left)}; }")
            e80.ok(al2['dw'] <= 1.3 and al2['dl'] <= 1.3, 'indicator settles on tab2 after keyboard: %s' % al2)
            # configure duration and animate on next move
            pg.evaluate("() => __YS273.elasticTabs.configure({duration:480})"); e80.eq(st(pg, 'elasticTabs')['duration'], 480, 'configure duration 480')
            pg.locator('#ys273EtTab0').click(); pg.wait_for_function("() => __YS273.elasticTabs.active === 0 && __YS273.elasticTabs.clicks === 2", timeout=900)
            pg.wait_for_timeout(100); dur2 = pg.evaluate("() => getComputedStyle(document.querySelector('#ys273EtInd')).transitionDuration")
            e80.ok('0.48s' in dur2, 'configured 480ms applies on next switch: ' + dur2)
            pg.wait_for_timeout(500); pg.evaluate("() => __YS273.elasticTabs.configure({duration:360})")
        check('elastic-tabs：3 标签 / 指示条 360ms 过冲缓动贴合 / roving tabindex / 左右循环与 Home·End / 面板 aria-labelledby', t_tabs)

        def t_vc_escape():
            open_share(pg); scroll_share('#ys273VcCard'); pg.wait_for_timeout(140)
            pg.locator('#ys273VcInput').focus(); pg.keyboard.type('42'); pg.wait_for_timeout(60)
            pg.keyboard.press('Escape'); pg.wait_for_timeout(440)
            closed = pg.evaluate("() => { const c=document.querySelector('#content'), p=document.querySelector('#drawerPanel'); return !c || !c.classList.contains('with-drawer') || !p || p.hidden; }")
            e80.ok(closed, 'Escape from VC input closes the share drawer')
            pg.wait_for_timeout(200)
        check('verification-code-input：Esc 冒泡不被输入框吞掉，可关闭分享抽屉', t_vc_escape)

        def t_focus_and_configs():
            # mute / decibel: real mouse drag must focus the slider so Arrow keys keep working
            open_theme(pg); scroll_card(pg, '#ys273MmCard', '#themePop .es-right'); pg.wait_for_timeout(140)
            box = pg.locator('#ys273MmSlider').bounding_box(); sy = box['y'] + box['height'] / 2
            pg.mouse.move(box['x'] + box['width'] * .2, sy); pg.mouse.down(); pg.mouse.move(box['x'] + box['width'] * .5, sy, steps=6); pg.mouse.up(); pg.wait_for_timeout(80)
            e80.eq(pg.evaluate("() => document.activeElement && document.activeElement.id"), 'ys273MmSlider', 'mute slider focused after drag')
            k0, v0 = st(pg, 'muteMemory')['keys'], st(pg, 'muteMemory')['volume']
            pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(60)
            sm = st(pg, 'muteMemory'); e80.ok(sm['keys'] == k0 + 1 and sm['volume'] == min(100, v0 + 5), 'mute arrow works after drag: %s' % {k:sm[k] for k in ('keys','volume')})
            scroll_card(pg, '#ys273DmCard', '#themePop .es-right'); pg.wait_for_timeout(140)
            box = pg.locator('#ys273DmSlider').bounding_box(); sy = box['y'] + box['height'] / 2
            pg.mouse.move(box['x'] + box['width'] * .2, sy); pg.mouse.down(); pg.mouse.move(box['x'] + box['width'] * .5, sy, steps=6); pg.mouse.up(); pg.wait_for_timeout(80)
            e80.eq(pg.evaluate("() => document.activeElement && document.activeElement.id"), 'ys273DmSlider', 'decibel slider focused after drag')
            kd0, d0 = st(pg, 'decibelMeter')['keys'], st(pg, 'decibelMeter')['gainDb']
            pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(60)
            sd = st(pg, 'decibelMeter'); e80.ok(sd['keys'] == kd0 + 1 and approx(sd['gainDb'], min(6, d0 + 1), 0.11), 'decibel arrow works after drag: %s' % {k:sd[k] for k in ('keys','gainDb')})
            # waveform height endpoints 42..80 rescale existing bars
            pg.evaluate("() => __YS273.waveformSeek.configure({height:42})"); w42 = st(pg, 'waveformSeek')
            h42 = pg.evaluate("() => Math.max(...[...document.querySelectorAll('#ys273WsBars .ys273-ws-bar')].map(e => e.getBoundingClientRect().height))")
            e80.ok(w42['maxHeight'] == 42 and 39 < h42 <= 42.1, 'waveform height 42 applied: state=%s dom=%s' % (w42['maxHeight'], h42))
            pg.evaluate("() => __YS273.waveformSeek.configure({height:80})"); w80 = st(pg, 'waveformSeek')
            h80 = pg.evaluate("() => Math.max(...[...document.querySelectorAll('#ys273WsBars .ys273-ws-bar')].map(e => e.getBoundingClientRect().height))")
            e80.ok(w80['maxHeight'] == 80 and 75 < h80 <= 80.1, 'waveform height 80 applied: state=%s dom=%s' % (w80['maxHeight'], h80))
            pg.evaluate("() => __YS273.waveformSeek.configure({height:999})"); e80.eq(st(pg, 'waveformSeek')['maxHeight'], 80, 'waveform height clamps to 80')
            pg.evaluate("() => __YS273.waveformSeek.configure({height:60})")
            close_theme(pg)
            # cart max focus handoff
            open_storage(pg); scroll_card(pg, '#ys273CuCard', '#e62StBody'); pg.wait_for_timeout(140)
            q1_0 = st(pg, 'cartUpdates')['qty'][1]
            plus1 = pg.locator('#ys273CuCard .ys273-cu-row[data-row="1"] .ys273-cu-plus')
            for n in range(q1_0 + 1, 10):
                plus1.click(); pg.wait_for_function("(n) => __YS273.cartUpdates.qty[1] === n", arg=n, timeout=900)
            act = pg.evaluate("() => ({ minus: !!(document.activeElement && document.activeElement.classList.contains('ys273-cu-minus')), row: document.activeElement && document.activeElement.closest && document.activeElement.closest('.ys273-cu-row') ? document.activeElement.closest('.ys273-cu-row').dataset.row : null })")
            e80.ok(act['minus'] and act['row'] == '1' and st(pg, 'cartUpdates')['plusDisabled'][1], 'disabled max plus hands focus to same-row minus: %s' % act)
            minus1 = pg.locator('#ys273CuCard .ys273-cu-row[data-row="1"] .ys273-cu-minus')
            for n in range(8, q1_0 - 1, -1):
                minus1.click(); pg.wait_for_function("(n) => __YS273.cartUpdates.qty[1] === n", arg=n, timeout=900)
            # spring-rope stretch endpoint 16 and clamp 60
            scroll_card(pg, '#ys273SrCard', '#e62StBody'); pg.wait_for_timeout(140)
            pg.evaluate("() => __YS273.springRope.configure({stretch:16})"); pg.wait_for_timeout(30)
            sr16 = st(pg, 'springRope'); e80.ok(sr16['stretch'] == 16 and pg.locator('#ys273SrKnot').get_attribute('aria-valuemin') == '-16' and pg.locator('#ys273SrKnot').get_attribute('aria-valuemax') == '16', 'stretch endpoint 16 accepted: %s' % sr16['stretch'])
            pulled = pg.evaluate("() => { __YS273.springRope.pull(-50); const q = __YS273.springRope; return { offset:q.offset, controlY:q.controlY }; }")
            e80.ok(approx(pulled['offset'], -16, 0.01) and approx(pulled['controlY'], 43, 0.05), 'stretch 16 clamps pull and doubles control offset: %s' % pulled)
            pg.locator('#ys273SrKnot').focus(); pg.keyboard.press('Escape'); pg.wait_for_timeout(40)
            pg.evaluate("() => __YS273.springRope.configure({stretch:999})"); e80.eq(st(pg, 'springRope')['stretch'], 60, 'stretch clamps at 60')
            pg.evaluate("() => __YS273.springRope.configure({stretch:40})")
            # gantt radius endpoints
            pg.evaluate("() => __YS273.ganttSchedule.configure({radius:1})"); e80.eq(st(pg, 'ganttSchedule')['radius'], 2, 'gantt radius clamps min 2')
            pg.evaluate("() => __YS273.ganttSchedule.configure({radius:99})"); e80.eq(st(pg, 'ganttSchedule')['radius'], 14, 'gantt radius clamps max 14')
            pg.evaluate("() => __YS273.ganttSchedule.configure({radius:8})")
            close_storage(pg)
            # VC complete state still shows a visible focus ring
            open_share(pg); scroll_share('#ys273VcCard'); pg.wait_for_timeout(140)
            pg.locator('#ys273VcInput').focus(); pg.keyboard.type('135790')
            pg.wait_for_function("() => document.querySelector('#ys273VcBoxes').dataset.complete === '1'", timeout=900); pg.wait_for_timeout(60)
            vc = pg.evaluate("() => { const b=document.querySelector('#ys273VcBoxes'), c=getComputedStyle(b); return { focus:b.dataset.focus, complete:b.dataset.complete, style:c.outlineStyle, width:parseFloat(c.outlineWidth), active:document.querySelectorAll('#ys273VcBoxes .is-active').length }; }")
            e80.ok(vc['focus'] == '1' and vc['complete'] == '1' and vc['style'] == 'solid' and vc['width'] >= 1.5 and vc['active'] == 0, 'complete VC keeps a visible focus ring: %s' % vc)
            pg.evaluate("() => document.querySelector('#ys273VcInput').blur()"); pg.wait_for_timeout(40)
            e80.eq(pg.evaluate("() => getComputedStyle(document.querySelector('#ys273VcBoxes')).outlineStyle"), 'none', 'VC focus ring removed on blur')
            close_all(pg)
        check('审计补强：滑杆拖后聚焦可键盘 / 波形柱高 42–80 / 加购满额焦点接力 / 绳索 16–60 / 甘特圆角 2–14 / 验证码满格焦点环', t_focus_and_configs)

        def t_scroll_configs():
            open_help(pg)
            # refraction: dispersion 2..32 + distance progress preservation
            scroll_card(pg, '#ys273RfCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(140)
            checksum = """() => { const c=document.querySelector('#ys273RfCanvas'), g=c.getContext('2d'); const d=g.getImageData(0,0,560,80).data; let s=0; for(let i=0;i<d.length;i+=4){ s=(s*33+d[i]*3+d[i+1]*5+d[i+2]*7)>>>0; } return s; }"""
            pg.evaluate("() => { document.querySelector('#ys273RfScroll').scrollTop = 0; }"); pg.wait_for_timeout(80)
            pg.evaluate("() => __YS273.scrollRefraction.configure({dispersion:2})"); pg.wait_for_timeout(40)
            rf_lo = st(pg, 'scrollRefraction'); h_lo = pg.evaluate(checksum)
            pg.evaluate("() => __YS273.scrollRefraction.configure({dispersion:32})"); pg.wait_for_timeout(40)
            rf_hi = st(pg, 'scrollRefraction'); h_hi = pg.evaluate(checksum)
            e80.ok(rf_lo['dispersion'] == 2 and rf_hi['dispersion'] == 32 and h_lo != h_hi, 'refraction dispersion 2..32 changes render: %s->%s' % (rf_lo['dispersion'], rf_hi['dispersion']))
            pg.evaluate("() => __YS273.scrollRefraction.configure({dispersion:999})"); e80.eq(st(pg, 'scrollRefraction')['dispersion'], 32, 'dispersion clamps at 32')
            pg.evaluate("() => { document.querySelector('#ys273RfScroll').scrollTop = 320; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollRefraction.p - 0.5) <= 0.02", timeout=1500); pg.wait_for_timeout(60)
            pg.evaluate("() => __YS273.scrollRefraction.configure({distance:800})"); pg.wait_for_timeout(80)
            rf8 = st(pg, 'scrollRefraction'); e80.ok(rf8['distance'] == 800 and approx(rf8['p'], .5, .03) and approx(rf8['scrollTop'], 400, 3) and approx(rf8['maxScroll'], 800, 2), 'refraction distance 800 keeps progress: %s' % {k:rf8[k] for k in ('distance','p','scrollTop','maxScroll')})
            pg.evaluate("() => __YS273.scrollRefraction.configure({distance:640, dispersion:14})"); pg.wait_for_timeout(80)
            rf6 = st(pg, 'scrollRefraction'); e80.ok(rf6['distance'] == 640 and rf6['dispersion'] == 14 and approx(rf6['p'], .5, .03) and approx(rf6['scrollTop'], 320, 3) and approx(rf6['maxScroll'], 640, 2), 'refraction restore keeps progress: %s' % {k:rf6[k] for k in ('distance','dispersion','p','scrollTop','maxScroll')})
            # boundary scrolling chains to drawer via keyboard and wheel
            e80.eq(pg.evaluate("() => getComputedStyle(document.querySelector('#ys273RfScroll')).overscrollBehaviorY"), 'auto', 'scroll region allows chaining at boundary')
            pg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273RfScroll'); c.scrollTop = 800; el.scrollTop = 9999; el.focus({preventScroll:true}); }"); pg.wait_for_timeout(120)
            bnd = pg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273RfScroll'); return { drawer:c.scrollTop, dmax:c.scrollHeight-c.clientHeight, inner:el.scrollTop, imax:el.scrollHeight-el.clientHeight, active:document.activeElement && document.activeElement.id }; }")
            e80.ok(bnd['inner'] >= bnd['imax'] - 1 and bnd['active'] == 'ys273RfScroll', 'refraction inner at bottom & focused: %s' % bnd)
            pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(160)
            aft = pg.evaluate("() => document.querySelector('#drawer').scrollTop")
            e80.ok(aft > bnd['drawer'] + 4, 'ArrowDown at inner bottom scrolls outer drawer: %s -> %s (state=%s)' % (bnd['drawer'], aft, bnd))
            pg.mouse.move(300, 300); pg.evaluate("() => { const el=document.querySelector('#ys273RfScroll'); el.scrollIntoView({block:'center'}); el.scrollTop = 9999; }"); pg.wait_for_timeout(100)
            box = pg.locator('#ys273RfScroll').bounding_box(); e80.ok(box and box['y'] >= 0 and box['y'] + box['height'] <= 900 and box['x'] >= 0, 'refraction scroll visible in viewport for wheel: %s' % box)
            pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.wait_for_timeout(40)
            wpre = pg.evaluate("() => ({ drawer:document.querySelector('#drawer').scrollTop, inner:document.querySelector('#ys273RfScroll').scrollTop })")
            pg.mouse.wheel(0, 180); pg.wait_for_timeout(220)
            wpost = pg.evaluate("() => ({ drawer:document.querySelector('#drawer').scrollTop, inner:document.querySelector('#ys273RfScroll').scrollTop })")
            e80.ok(wpost['drawer'] > wpre['drawer'] + 30 and wpost['inner'] >= wpre['inner'] - 1, 'wheel at inner bottom chains to drawer: %s -> %s' % (wpre, wpost))
            pg.evaluate("() => { document.querySelector('#ys273RfScroll').scrollTop = 0; }"); pg.wait_for_timeout(60)

            # image zoom: configure start/radius/distance, preserving p
            scroll_card(pg, '#ys273IzCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(140)
            pg.evaluate("() => { document.querySelector('#ys273IzScroll').scrollTop = 250; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollImageZoom.p - 0.5) <= 0.02", timeout=1500); pg.wait_for_timeout(60)
            pg.evaluate("() => __YS273.scrollImageZoom.configure({start:.5, radius:20, distance:600})"); pg.wait_for_timeout(80)
            iz = st(pg, 'scrollImageZoom')
            izg = pg.evaluate("() => { const f=document.querySelector('#ys273IzFrame'), cs=getComputedStyle(f), m=new DOMMatrixReadOnly(cs.transform); return { scale:m.a, radius:parseFloat(cs.borderTopLeftRadius) }; }")
            e80.ok(iz['start'] == .5 and iz['maxRadius'] == 20 and iz['distance'] == 600 and approx(iz['p'], .5, .03) and approx(iz['scrollTop'], 300, 3) and approx(iz['maxScroll'], 600, 2) and approx(iz['scale'], .75, .01) and approx(iz['radius'], 10, .2) and approx(izg['scale'], .75, .01) and approx(izg['radius'], 10, .5), 'image zoom configure start/radius/distance: %s / %s' % ({k:iz[k] for k in ('start','maxRadius','distance','p','scrollTop','maxScroll','scale','radius')}, izg))
            pg.evaluate("() => __YS273.scrollImageZoom.configure({start:.65, radius:36, distance:500})"); pg.wait_for_timeout(80)
            izr = st(pg, 'scrollImageZoom'); e80.ok(izr['start'] == .65 and izr['maxRadius'] == 36 and izr['distance'] == 500 and approx(izr['p'], .5, .03) and approx(izr['scrollTop'], 250, 3) and approx(izr['scale'], .825, .01) and approx(izr['radius'], 18, .2), 'image zoom restore keeps p=.5: %s' % {k:izr[k] for k in ('start','maxRadius','distance','p','scrollTop','scale','radius')})
            pg.evaluate("() => { document.querySelector('#ys273IzScroll').scrollTop = 0; }"); pg.wait_for_timeout(60)

            # path drawing: distance configure + width endpoint 2
            scroll_card(pg, '#ys273PdCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(140)
            pg.evaluate("() => { document.querySelector('#ys273PdScroll').scrollTop = 200; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollPathDrawing.p - 0.5) <= 0.02", timeout=1500); pg.wait_for_timeout(60)
            pg.evaluate("() => __YS273.scrollPathDrawing.configure({distance:800})"); pg.wait_for_timeout(80)
            pd8 = st(pg, 'scrollPathDrawing'); e80.ok(pd8['distance'] == 800 and approx(pd8['p'], .5, .03) and approx(pd8['scrollTop'], 400, 3) and approx(pd8['maxScroll'], 800, 2) and approx(pd8['dashOffset'], .5, .03), 'path distance 800 keeps progress: %s' % {k:pd8[k] for k in ('distance','p','scrollTop','maxScroll','dashOffset')})
            pg.evaluate("() => __YS273.scrollPathDrawing.configure({width:2, distance:400})"); pg.wait_for_timeout(80)
            pd2 = st(pg, 'scrollPathDrawing'); pw2 = pg.evaluate("() => getComputedStyle(document.querySelector('#ys273PdPath')).strokeWidth")
            e80.ok(pd2['width'] == 2 and pd2['distance'] == 400 and approx(pd2['p'], .5, .03) and approx(pd2['scrollTop'], 200, 3) and approx(pd2['dashOffset'], .5, .03) and pw2 == '2px', 'path width 2 / distance restore: %s / %s' % ({k:pd2[k] for k in ('width','distance','p','scrollTop','dashOffset')}, pw2))
            pg.evaluate("() => __YS273.scrollPathDrawing.configure({width:5})"); pg.evaluate("() => { document.querySelector('#ys273PdScroll').scrollTop = 0; }"); pg.wait_for_timeout(60)

            # story: fade 4..24 + distance progress preservation
            scroll_card(pg, '#ys273SsCard', '#drawerPanel .panel-body.guide'); pg.wait_for_timeout(140)
            pg.evaluate("() => __YS273.scrollStory.configure({fade:4})"); pg.wait_for_timeout(60)
            pg.evaluate("() => { document.querySelector('#ys273SsScroll').scrollTop = 90; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollStory.p - 0.225) <= 0.01", timeout=1500); pg.wait_for_timeout(80)
            ss4 = st(pg, 'scrollStory'); e80.ok(ss4['fade'] == 4 and ss4['opacities'] == [1,0,0], 'story fade 4%% narrows crossfade (p=.225 solid scene0): %s' % {k:ss4[k] for k in ('fade','p','opacities')})
            pg.evaluate("() => __YS273.scrollStory.configure({fade:24})"); pg.wait_for_timeout(80)
            ss24 = st(pg, 'scrollStory'); e80.ok(ss24['fade'] == 24 and 0.2 < ss24['opacities'][0] < 0.8 and 0.2 < ss24['opacities'][1] < 0.8, 'story fade 24%% widens crossfade (p=.225 crossfading): %s' % {k:ss24[k] for k in ('fade','opacities')})
            pg.evaluate("() => __YS273.scrollStory.configure({fade:99})"); e80.eq(st(pg, 'scrollStory')['fade'], 24, 'story fade clamps max 24')
            pg.evaluate("() => { document.querySelector('#ys273SsScroll').scrollTop = 200; }")
            pg.wait_for_function("() => Math.abs(__YS273.scrollStory.p - 0.5) <= 0.02", timeout=1500); pg.wait_for_timeout(60)
            pg.evaluate("() => __YS273.scrollStory.configure({distance:800, fade:12})"); pg.wait_for_timeout(80)
            ss8 = st(pg, 'scrollStory'); e80.ok(ss8['distance'] == 800 and ss8['fade'] == 12 and approx(ss8['p'], .5, .03) and approx(ss8['scrollTop'], 400, 3) and approx(ss8['maxScroll'], 800, 2), 'story distance 800 keeps progress: %s' % {k:ss8[k] for k in ('distance','fade','p','scrollTop','maxScroll')})
            pg.evaluate("() => __YS273.scrollStory.configure({distance:400})"); pg.wait_for_timeout(80)
            ssr = st(pg, 'scrollStory'); e80.ok(ssr['distance'] == 400 and approx(ssr['p'], .5, .03) and approx(ssr['scrollTop'], 200, 3) and approx(ssr['maxScroll'], 400, 2), 'story distance restore keeps progress: %s' % {k:ssr[k] for k in ('distance','p','scrollTop','maxScroll')})
            pg.evaluate("() => { document.querySelector('#ys273SsScroll').scrollTop = 0; }"); pg.wait_for_timeout(60)
            close_all(pg)
        check('审计补强：滚动折射色散 2–32 / 四类滚动调整行程保留进度 / 滚到边界方向键与滚轮继续滚动外层', t_scroll_configs)

        # ---------- Desktop screenshots & errors ----------
        def t_desktop_shots():
            close_all(pg); open_theme(pg)
            pg.evaluate("() => { const c=document.querySelector('#themePop .es-right'), el=document.querySelector('#ys273ThemeExt'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 8; }")
            pg.wait_for_timeout(320); pg.evaluate("() => __YS273.vinylPlayer.toggle()"); pg.wait_for_timeout(700)
            pg.screenshot(path=str(shots / '01-theme-ext.png'))
            pg.evaluate("() => __YS273.vinylPlayer.toggle()"); pg.wait_for_timeout(600)
            close_theme(pg); open_storage(pg); scroll_card(pg, '#ys273StorageExt', '#e62StBody'); pg.wait_for_timeout(240)
            pg.screenshot(path=str(shots / '02-storage-ext.png'))
            close_storage(pg); open_help(pg); pg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273HelpExtras'); c.scrollTop += el.getBoundingClientRect().top - 302; }"); pg.wait_for_timeout(240)
            pg.screenshot(path=str(shots / '03-help-ext.png'))
            close_all(pg); open_share(pg)
            pg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273ShareExt'); c.scrollTop += el.getBoundingClientRect().top - 252; }")
            pg.wait_for_timeout(320); pg.screenshot(path=str(shots / '04-share-ext.png')); close_all(pg)
            e80.ok(all((shots / f).exists() and (shots / f).stat().st_size > 12000 for f in ['01-theme-ext.png','02-storage-ext.png','03-help-ext.png','04-share-ext.png']), 'E173 desktop screenshots saved')
        check('桌面截图：主题/存储/帮助/分享 E173 扩展实机截图落盘', t_desktop_shots)

        def t_desktop_clean():
            e80.ok(not errors, 'no desktop page/console errors: %d %s' % (len(errors), errors[:5]))
            e80.ok(not external, 'no external requests: %s' % external[:4])
        check('桌面无报错/无外链', t_desktop_clean)
        ctx.close()

        # ================= MOBILE 390 =================
        mctx = new_ctx(br, 390, 844, mobile=True); mpg = mctx.new_page(); cur_pg[0] = mpg; wire(mpg, 'mobile')
        mpg.goto(srv.base + '/', wait_until='domcontentloaded'); mpg.wait_for_function(WAIT_READY, timeout=20000); mpg.wait_for_timeout(700)

        def t_mobile_theme():
            open_theme(mpg); scroll_card(mpg, '#ys273ThemeExt', '#themePop'); mpg.wait_for_timeout(260)
            ov = overflow_of(mpg, '#ys273ThemeExt'); e80.ok(ov['ok'], 'theme ext fits 390px: %s' % ov)
            mpg.locator('#ys273MmBtn').scroll_into_view_if_needed(); mpg.wait_for_timeout(120); mpg.locator('#ys273MmBtn').tap()
            mpg.wait_for_function("() => __YS273.muteMemory.muted && __YS273.muteMemory.toggles === 1", timeout=1200)
            mpg.wait_for_timeout(120); e80.ok(st(mpg, 'muteMemory')['muted'], 'mobile tap mutes')
            mpg.locator('#ys273MmBtn').tap(); mpg.wait_for_function("() => !__YS273.muteMemory.muted && __YS273.muteMemory.toggles === 2", timeout=1200)
            mpg.evaluate("() => { const c=document.querySelector('#themePop'), el=document.querySelector('#ys273ThemeExt'); c.scrollTop += el.getBoundingClientRect().top - 176; }"); mpg.wait_for_timeout(260)
            mpg.screenshot(path=str(shots / '05-mobile-theme.png'))
            close_theme(mpg)
        check('移动端主题：390px 无溢出 / 触摸静音切换 / 截图', t_mobile_theme)

        def t_mobile_storage():
            open_storage(mpg); scroll_card(mpg, '#ys273StorageExt', '#e62StBody'); mpg.wait_for_timeout(260)
            ov = overflow_of(mpg, '#ys273StorageExt'); e80.ok(ov['ok'], 'storage ext fits 390px: %s' % ov)
            scroll_card(mpg, '#ys273CuCard', '#e62StBody'); mpg.wait_for_timeout(120)
            mpg.locator('#ys273CuCard .ys273-cu-row[data-row="0"] .ys273-cu-plus').tap()
            mpg.wait_for_function("() => __YS273.cartUpdates.qty[0] === 1", timeout=1200); mpg.wait_for_timeout(120)
            e80.eq(st(mpg, 'cartUpdates')['total'], 12, 'mobile tap plus adds item')
            scroll_card(mpg, '#ys273StorageExt', '#e62StBody'); mpg.wait_for_timeout(260)
            mpg.screenshot(path=str(shots / '06-mobile-storage.png'))
            close_storage(mpg)
        check('移动端存储：390px 无溢出 / 触摸加购 / 截图', t_mobile_storage)

        def t_mobile_help():
            open_help(mpg); mpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273HelpExtras'); c.scrollTop += el.getBoundingClientRect().top - 326; }"); mpg.wait_for_timeout(260)
            ov = overflow_of(mpg, '#ys273HelpExtras'); e80.ok(ov['ok'], 'help ext fits 390px: %s' % ov)
            mpg.screenshot(path=str(shots / '07-mobile-help.png'))
            close_all(mpg)
        check('移动端帮助：390px 无溢出 / 截图', t_mobile_help)

        def t_mobile_share():
            open_share(mpg)
            pg_eval_ext = """() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273ShareExt'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 8; }"""
            mpg.evaluate(pg_eval_ext); mpg.wait_for_timeout(280)
            ov = overflow_of(mpg, '#ys273ShareExt'); e80.ok(ov['ok'], 'share ext fits 390px: %s' % ov)
            mpg.locator('#ys273EtTab2').scroll_into_view_if_needed(); mpg.wait_for_timeout(120); mpg.locator('#ys273EtTab2').tap()
            mpg.wait_for_function("() => __YS273.elasticTabs.active === 2", timeout=1200)
            e80.ok(st(mpg, 'elasticTabs')['active'] == 2, 'mobile tap switches elastic tab')
            sp = st(mpg, 'spotlightCard'); e80.ok(not sp['enabled'] and not sp['finePointer'], 'coarse pointer disables spotlight: %s' % {k:sp[k] for k in ('enabled','finePointer','active','moves')})
            spc = mpg.locator('#ys273ScCard'); spc.scroll_into_view_if_needed(); mpg.wait_for_timeout(160)
            fb = mpg.locator('#ys273ScFace').bounding_box(); mpg.touchscreen.tap(fb['x'] + fb['width']/2, fb['y'] + fb['height']/2); mpg.wait_for_timeout(160)
            sp2 = st(mpg, 'spotlightCard'); e80.ok(not sp2['active'] and sp2['moves'] == 0, 'touch tap never lights spotlight: %s' % {k:sp2[k] for k in ('active','moves','enters')})
            mpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273ShareExt'); c.scrollTop += el.getBoundingClientRect().top - 266; }"); mpg.wait_for_timeout(280)
            mpg.screenshot(path=str(shots / '08-mobile-share.png'))
            close_all(mpg)
        check('移动端分享：390px 无溢出 / 触摸切标签 / 粗指针禁用聚光 / 截图', t_mobile_share)

        def t_mobile_clean():
            e80.ok(not [e for e in errors if e.startswith('mobile')], 'no mobile errors: %s' % [e for e in errors if e.startswith('mobile')][:5])
        check('移动端无报错', t_mobile_clean)
        mctx.close()

        # ================= REDUCED MOTION =================
        rctx = new_ctx(br, 1440, 900, reduced=True); rpg = rctx.new_page(); cur_pg[0] = rpg; wire(rpg, 'reduced')
        rpg.goto(srv.base + '/', wait_until='domcontentloaded'); rpg.wait_for_function(WAIT_READY, timeout=20000); rpg.wait_for_timeout(700)

        def t_reduced_theme():
            e80.ok(rpg.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches"), 'reduced media query active')
            open_theme(rpg); scroll_card(rpg, '#ys273ThemeExt', '#themePop .es-right'); rpg.wait_for_timeout(160)
            s = st(rpg, 'discCarousel'); e80.ok(s['reduced'], 'disc reduced')
            rpg.evaluate("() => __YS273.discCarousel.next()"); rpg.wait_for_timeout(40); s = st(rpg, 'discCarousel')
            e80.ok(s['index'] == 1 and not s['animationOn'], 'disc next immediate, no animation: %s' % {k:s[k] for k in ('index','animationOn')})
            trd = rpg.evaluate("() => getComputedStyle(document.querySelector('#ys273DcStage .ys273-dc-disc.is-center')).transitionDuration")
            e80.ok(trd.split(',')[0].strip() == '0s' and not rpg.locator('#ys273DcStage').evaluate("el => el.classList.contains('is-animating')"), 'disc has no transition in reduced: ' + trd)
            rpg.evaluate("() => __YS273.vinylPlayer.toggle()"); rpg.wait_for_timeout(260); v = st(rpg, 'vinylPlayer')
            e80.ok(v['reduced'] and v['playing'] and v['armAngle'] == 24 and not v['rafActive'] and v['angle'] == 0, 'vinyl jumps arm, no RAF in reduced: %s' % {k:v[k] for k in ('playing','armAngle','rafActive','angle')})
            rpg.evaluate("() => __YS273.vinylPlayer.toggle()")
            scroll_card(rpg, '#ys273WsCard', '#themePop .es-right'); rpg.wait_for_timeout(140)
            rpg.locator('#ys273WsPlay').click(); rpg.wait_for_timeout(300); w = st(rpg, 'waveformSeek')
            e80.ok(w['reduced'] and w['playing'] and w['progress'] == 0 and not w['rafActive'], 'waveform play does not advance in reduced: %s' % {k:w[k] for k in ('playing','progress','rafActive')})
            wb = rpg.locator('#ys273WsWave').bounding_box(); rpg.mouse.click(wb['x'] + wb['width'] * 0.4, wb['y'] + wb['height']/2); rpg.wait_for_timeout(60); w2 = st(rpg, 'waveformSeek')
            e80.ok(approx(w2['progress'], 0.1, 0.001) and w2['taps'] == 1 and w2['playing'], 'reduced tap advances +10%% and holds (no timer): %s' % {k:w2[k] for k in ('progress','taps','playing')})
            rpg.mouse.click(wb['x'] + wb['width'] * 0.4, wb['y'] + wb['height']/2); rpg.wait_for_timeout(50); w3 = st(rpg, 'waveformSeek')
            e80.ok(approx(w3['progress'], 0.2, 0.001) and w3['taps'] == 2 and not w3['rafActive'], 'second reduced tap +10%% -> 20%%: %s' % {k:w3[k] for k in ('progress','taps','rafActive')})
            scroll_card(rpg, '#ys273MmCard', '#themePop .es-right'); rpg.wait_for_timeout(120); rpg.locator('#ys273MmBtn').click(); rpg.wait_for_timeout(60)
            m = st(rpg, 'muteMemory'); op = rpg.evaluate("() => ({track:getComputedStyle(document.querySelector('#ys273MmCard .ys273-mm-track')).transitionDuration, wave:getComputedStyle(document.querySelector('#ys273MmCard .ys273-mm-wave')).transitionDuration})")
            mmv = rpg.evaluate("() => ({dur:document.querySelector('#ys273MmCard').style.getPropertyValue('--mm-dur').trim(), op:getComputedStyle(document.querySelector('#ys273MmCard .ys273-mm-track')).opacity})")
            e80.ok(m['reduced'] and m['muted'] and op['track'].split(',')[0].strip() == '0s' and op['wave'].split(',')[0].strip() == '0s' and mmv['dur'] == '0ms', 'mute snaps without transitions: %s / %s / %s' % ({k:m[k] for k in ('muted','reduced')}, op, mmv))
            scroll_card(rpg, '#ys273DmCard', '#themePop .es-right'); rpg.wait_for_timeout(120)
            rpg.evaluate("() => __YS273.decibelMeter.setGain(0)"); rpg.wait_for_timeout(40); d = st(rpg, 'decibelMeter'); nd = rpg.evaluate("() => getComputedStyle(document.querySelector('#ys273DmNeedle')).transitionDuration")
            e80.ok(d['reduced'] and d['lampOn'] and approx(d['angle'], 49.09, 0.1) and nd.split(',')[0].strip() == '0s', 'decibel snaps needle & lamp in reduced: %s' % {k:d[k] for k in ('gainDb','lampOn','angle','reduced')})
            close_theme(rpg)
        check('减少动态·主题：disc/vinyl/waveform/mute/decibel 全部即时落位、无 RAF/过渡', t_reduced_theme)

        def t_reduced_storage():
            open_storage(rpg); scroll_card(rpg, '#ys273StorageExt', '#e62StBody'); rpg.wait_for_timeout(140)
            scroll_card(rpg, '#ys273CuCard', '#e62StBody'); rpg.wait_for_timeout(80)
            c0 = st(rpg, 'cartUpdates'); rpg.locator('#ys273CuCard .ys273-cu-row[data-row="0"] .ys273-cu-plus').click(); rpg.wait_for_timeout(30); c1 = st(rpg, 'cartUpdates')
            e80.ok(c0['reduced'] and approx(c1['pillWidths'][0], 110, 1) and c1['total'] == 12, 'cart pill snaps 40->110 immediately: %s' % c1['pillWidths'])
            scroll_card(rpg, '#ys273GsCard', '#e62StBody'); rpg.wait_for_timeout(100)
            g = st(rpg, 'ganttSchedule'); rpg.locator('#ys273GsChart .ys273-gs-bar[data-task="archive"]').focus(); rpg.keyboard.press('ArrowRight'); rpg.wait_for_timeout(30); g1 = st(rpg, 'ganttSchedule')
            e80.ok(g['reduced'] and g1['tasks'][1]['start'] == 3 and g1['trail'] == {'task':1,'start':2} and g1['trailVisible'], 'gantt shift immediate with trail: %s' % g1['tasks'][1])
            scroll_card(rpg, '#ys273KdCard', '#e62StBody'); rpg.wait_for_timeout(100)
            k0 = st(rpg, 'kanbanDragDrop'); rpg.locator('#ys273KdBoard .ys273-kd-task[data-task="a"]').focus(); rpg.keyboard.press('ArrowRight'); rpg.wait_for_timeout(30); k1 = st(rpg, 'kanbanDragDrop')
            e80.ok(k0['reduced'] and k1['tasks'][0]['col'] == 1 and k1['moves'] == 1, 'kanban move immediate in reduced')
            scroll_card(rpg, '#ys273CsCard', '#e62StBody'); rpg.wait_for_timeout(100)
            rpg.locator('#ys273CsToggle').click(); rpg.wait_for_timeout(30); sb = st(rpg, 'collapsibleSidebar')
            e80.ok(sb['reduced'] and sb['collapsed'] and approx(sb['sidebarWidth'], 44, 1.5), 'sidebar snaps 44px: %s' % sb['sidebarWidth'])
            scroll_card(rpg, '#ys273SrCard', '#e62StBody'); rpg.wait_for_timeout(100)
            rpg.evaluate("() => __YS273.springRope.pull(-30)"); rpg.wait_for_timeout(40); sr = st(rpg, 'springRope')
            e80.ok(sr['reduced'] and sr['offset'] == 0 and not sr['animating'] and sr['plucks'] == 1, 'spring rope releases instantly in reduced: %s' % {k:sr[k] for k in ('offset','animating','plucks','reduced')})
            close_storage(rpg)
        check('减少动态·存储：cart/gantt/kanban/sidebar/rope 全部即时落位、无过渡/振荡', t_reduced_storage)

        def t_reduced_help():
            open_help(rpg); scroll_card(rpg, '#ys273HelpExtras', '#drawerPanel .panel-body.guide'); rpg.wait_for_timeout(160)
            rf = st(rpg, 'scrollRefraction'); e80.ok(rf['reduced'] and rf['compare'], 'refraction reduced shows original compare by default: %s' % {k:rf[k] for k in ('reduced','compare')})
            scroll_card(rpg, '#ys273IzCard', '#drawerPanel .panel-body.guide'); rpg.wait_for_timeout(100)
            iz = st(rpg, 'scrollImageZoom'); alt = rpg.locator('#ys273IzImg').get_attribute('alt'); tr = rpg.evaluate("() => getComputedStyle(document.querySelector('#ys273IzFrame')).transform")
            e80.ok(iz['reduced'] and iz['p'] == 1 and iz['scale'] == 1 and iz['radius'] == 0 and iz['maxScroll'] == 0 and tr == 'none' and bool(alt), 'image zoom reduced: final scale, no travel, alt kept: %s' % {k:iz[k] for k in ('p','scale','radius','maxScroll','reduced','alt')})
            sp = rpg.evaluate("() => document.querySelector('#ys273IzSpacer').getBoundingClientRect().height / document.querySelector('#ys273IzScroll').getBoundingClientRect().height")
            e80.ok(approx(sp, 1, 0.06), 'reduced image zoom spacer collapses to viewport: %s' % sp)
            scroll_card(rpg, '#ys273PdCard', '#drawerPanel .panel-body.guide'); rpg.wait_for_timeout(100)
            pd = st(rpg, 'scrollPathDrawing'); pop = rpg.locator('#ys273PdPath').evaluate("el => el.style.opacity"); poff = rpg.locator('#ys273PdPath').evaluate("el => el.style.strokeDashoffset")
            e80.ok(pd['reduced'] and pd['p'] == 1 and pd['dashOffset'] == 0 and pd['maxScroll'] == 0 and pop == '1' and float(poff) == 0, 'path reduced: fully drawn, no travel: %s' % {k:pd[k] for k in ('p','dashOffset','maxScroll','reduced')})
            scroll_card(rpg, '#ys273SsCard', '#drawerPanel .panel-body.guide'); rpg.wait_for_timeout(100)
            ss = st(rpg, 'scrollStory'); e80.ok(ss['reduced'] and ss['p'] == 0 and ss['maxScroll'] == 0 and ss['opacities'] == [1,0,0] and ss['activeScene'] == 0 and ss['ariaHidden'] == ['false','true','true'], 'story reduced: static first chapter & no travel: %s' % {k:ss[k] for k in ('p','maxScroll','opacities','ariaHidden','reduced')})
            scroll_card(rpg, '#ys273RgCard', '#drawerPanel .panel-body.guide'); rpg.wait_for_timeout(100)
            r0 = st(rpg, 'ringGallery'); rpg.evaluate("() => __YS273.ringGallery.next()"); rpg.wait_for_timeout(40); r1 = st(rpg, 'ringGallery')
            e80.ok(r0['reduced'] and r1['index'] == 1 and not r1['settling'], 'ring next immediate, no settling: %s' % {k:r1[k] for k in ('index','settling')})
            close_all(rpg)
        check('减少动态·帮助：refraction 默认原图 / image-zoom 终点无位移 / path 全显 / story 静态首章 / ring 即时切图', t_reduced_help)

        def t_reduced_share():
            open_share(rpg)
            scroll_card(rpg, '#ys273VcCard', '#shareLink') if False else None
            rpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273VcCard'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 10; }"); rpg.wait_for_timeout(140)
            rpg.locator('#ys273VcInput').focus(); rpg.locator('#ys273VcInput').fill('123456'); rpg.wait_for_timeout(60); vc = st(rpg, 'verificationCodeInput')
            e80.ok(vc['reduced'] and vc['completed'] and vc['completes'] == 1 and vc['lifts'] == 6 and vc['animating'] == 0, 'VC reduced lifts instantly without WAAPI: %s' % {k:vc[k] for k in ('completed','completes','lifts','animating','reduced')})
            rpg.locator('#ys273VcInput').fill(''); rpg.locator('#ys273VcInput').fill('654321'); rpg.wait_for_timeout(50); vc2 = st(rpg, 'verificationCodeInput'); e80.ok(vc2['completes'] == 2 and vc2['animating'] == 0 and vc2['lifts'] == 6, 'second reduced completion also instant, lifts stays 6: %s' % {k:vc2[k] for k in ('completes','lifts','animating')})
            rpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273CcCard'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 10; }"); rpg.wait_for_timeout(100)
            rpg.locator('#ys273CcBtn').click(); rpg.wait_for_function("() => __YS273.copyConfirmation.copied", timeout=1500); cp = st(rpg, 'copyConfirmation'); td = rpg.evaluate("() => getComputedStyle(document.querySelector('#ys273CcBtn')).transitionDuration")
            e80.ok(cp['reduced'] and cp['copied'] and td.split(',')[0].strip() == '0s', 'copy reduced snaps & still copies: %s / %s' % ({k:cp[k] for k in ('copied','reduced')}, td))
            rpg.wait_for_timeout(100)
            rpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273ScrCard'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 10; }"); rpg.wait_for_timeout(100)
            sc = rpg.locator('#ys273ScrScissor'); sc.click(); rpg.wait_for_timeout(60); s1 = st(rpg, 'scissorReveal')
            e80.ok(s1['reduced'] and s1['revealed'] and s1['progress'] == 100 and s1['move'] == 1 and s1['cuts'] == 1 and s1['phase'] == 'idle', 'scissor reduced opens instantly: %s' % {k:s1[k] for k in ('revealed','progress','move','cuts','phase','reduced')})
            sc.click(); rpg.wait_for_timeout(60); s2 = st(rpg, 'scissorReveal')
            e80.ok(not s2['revealed'] and s2['resets'] >= 1 and s2['progress'] == 0, 'scissor reduced resets instantly')
            rpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273ScCard'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 10; }"); rpg.wait_for_timeout(100)
            fb = rpg.locator('#ys273ScFace').bounding_box(); rpg.mouse.move(fb['x'] + fb['width']/2, fb['y'] + fb['height']/2); rpg.wait_for_timeout(60); sp = st(rpg, 'spotlightCard')
            gd = rpg.evaluate("() => ({glow:getComputedStyle(document.querySelector('#ys273ScFace .ys273-sc-glow')).transitionDuration, dur:document.querySelector('#ys273ScFace').style.getPropertyValue('--sc-dur'), op:parseFloat(getComputedStyle(document.querySelector('#ys273ScFace .ys273-sc-glow')).opacity)})")
            e80.ok(sp['reduced'] and sp['active'] and gd['dur'] == '0ms' and gd['glow'].split(',')[0].strip() == '0s' and gd['op'] > 0.92, 'spotlight reduced: glow on instantly, duration 0: %s / %s' % ({k:sp[k] for k in ('active','reduced')}, gd))
            rpg.mouse.move(5, 5); rpg.wait_for_timeout(40)
            rpg.evaluate("() => { const c=document.querySelector('#drawer'), el=document.querySelector('#ys273EtCard'); c.scrollTop += el.getBoundingClientRect().top - c.getBoundingClientRect().top - 10; }"); rpg.wait_for_timeout(100)
            rpg.locator('#ys273EtTab2').click(); rpg.wait_for_timeout(40); et = st(rpg, 'elasticTabs')
            etd = rpg.evaluate("() => { const i=document.querySelector('#ys273EtInd'), cs=getComputedStyle(i), t=document.querySelector('#ys273EtTab2').getBoundingClientRect(), ir=i.getBoundingClientRect(); return {dur:cs.transitionDuration, anims:i.getAnimations().length, dw:Math.abs(t.width-ir.width), dl:Math.abs(t.left-ir.left)}; }")
            e80.ok(et['reduced'] and et['active'] == 2 and et['clicks'] == 1 and etd['dur'].split(',')[0].strip() == '0s' and etd['anims'] == 0 and etd['dw'] <= 1.3 and etd['dl'] <= 1.3, 'elastic tabs reduced: 0ms snap, no animations, rect aligned: %s / %s' % ({k:et[k] for k in ('active','clicks','reduced')}, etd))
            close_all(rpg)
        check('减少动态·分享：VC 无 WAAPI / copy 复制即时 / scissor 点按即拆封与复原 / spotlight 0ms / tabs 0ms 贴合', t_reduced_share)

        def t_reduced_clean():
            e80.ok(not [e for e in errors if e.startswith('reduced')], 'no reduced errors: %s' % [e for e in errors if e.startswith('reduced')][:5])
            e80.ok(not external, 'no external requests overall: %s' % external[:5])
        check('减少动态无报错 / 全流程 0 外链', t_reduced_clean)
        rctx.close(); br.close()
    srv.stop()
    failed = [r for r in e80.results if not r[1]]
    print('\nE173 checks: %d passed / %d total' % (len(e80.results) - len(failed), len(e80.results)))
    if failed:
        print('FAILED:'); [print(' -', r[0], '::', r[2]) for r in failed]
    sys.exit(1 if failed else 0)

if __name__ == '__main__':
    main()
