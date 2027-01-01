#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E170 FeelCurve 官方规格动效/交互批次（20 项）：
liquid-glass-button / voxel-burst / hue-wheel / rgb-mixer / magnetic-knob / text-on-path / star-rating /
mood-slider / hold-to-like / crosshair-reveal / pixel-dissolve / gaze-tracking / particle-network /
particle-vortex / animated-contours / radar-profile / unit-converter / radial-progress / page-jump / starfield-warp。"""
import re
import importlib.util, json, struct, uuid, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

SLUGS = ['liquid-glass-button','voxel-burst','hue-wheel','rgb-mixer','magnetic-knob','text-on-path','star-rating',
         'mood-slider','hold-to-like','crosshair-reveal','pixel-dissolve','gaze-tracking','particle-network',
         'particle-vortex','animated-contours','radar-profile','unit-converter','radial-progress','page-jump','starfield-warp']
SHOTS = ROOT / '.tasks' / 'e170-shots'
WAIT_READY = "() => window.__YS270 && window.__YS270.state().ready && typeof state !== 'undefined' && state.loadedOnce"



def rgb_trip(val):
    val = (val or '').strip()
    if val.startswith('#'):
        h = val[1:]
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) if len(h) == 6 else ()
    nums = re.findall(r'-?\d+(?:\.\d+)?', val)
    return tuple(int(round(float(x))) for x in nums[:3]) if len(nums) >= 3 else ()

def rgb_close(a, b, tol=1):
    ta, tb = rgb_trip(a), rgb_trip(b)
    return len(ta) == 3 and len(tb) == 3 and all(abs(x - y) <= tol for x, y in zip(ta, tb))


def png_bytes(rgb, w=200, h=140):
    raw = b''.join(b'\x00' + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def mkfolder(srv, name, parent, cookie):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, j, _ = e80.japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent}, cookie=cookie)
    e80.ok(st in (200, 201), f'create folder {name} ({st})')
    return fid


def rect(pg, sel):
    return pg.evaluate("(sel) => { const el=document.querySelector(sel); if(!el) return null; const r=el.getBoundingClientRect(); return {x:r.left,y:r.top,w:r.width,h:r.height,right:r.right,bottom:r.bottom}; }", sel)


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = e80.Server(prefix='e170c', extra_cfg={'quotaGB': 0.2, 'trashRetentionDays': 30}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    # 根目录 25 个文件 + 1 文件夹 + 2 回收站项 → 列表 ≥14 行且可滚动，满足 page-jump / 存储可视化 / 预览
    img_id = e80.upload_bytes(srv, '烟测图.png', png_bytes((196, 72, 52)), cookie=admin, mime='image/png', kind='image')
    img_id = img_id if isinstance(img_id, str) else img_id.get('id', '')
    for i in range(24):
        r = e80.upload_bytes(srv, f'烟测文件-{i:02d}.txt', (('E170 sample %02d · 云枢档案\n' % i) * 4).encode(), cookie=admin, mime='text/plain', kind='text')
        if i < 3: img_ids_extra = r
    mkfolder(srv, '归档资料夹', 'root', admin)
    trash_ids = []
    for nm in ['待清理-甲.txt', '待清理-乙.txt']:
        r = e80.upload_bytes(srv, nm, b'trash seed\n', cookie=admin)
        trash_ids.append(r if isinstance(r, str) else r.get('id', ''))
    st, j, _ = e80.japi(srv, 'POST', '/files/batch', {'action': 'trash', 'ids': trash_ids}, cookie=admin)
    e80.ok(st == 200, f'seed trash batch ({st})')

    errors, external = [], []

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

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False, cookie=None):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile: opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced: opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        if cookie: e80.add_cookie(ctx, srv.base, cookie)
        return ctx

    cur_pg = [None]
    def check(n, fn):
        def run():
            try:
                fn()
            except Exception:
                try:
                    p = cur_pg[0]
                    if p is not None:
                        try: p.mouse.up()
                        except Exception: pass
                        try:
                            p.evaluate("""() => {
                              try{ const tc=document.querySelector('#themePop .th-close'); if (tc && document.querySelector('#themePop.is-open')) tc.click(); }catch(_){}
                              try{ const sc=document.querySelector('#thScrim.is-open'); if (sc) sc.click(); }catch(_){}
                              try{ const dz=document.querySelector('#dropzone'); if (dz) dz.classList.remove('is-on'); }catch(_){}
                              try{ const stb=document.querySelector('#e62Storage [data-e62-st-close]'); if (stb && !document.querySelector('#e62Storage').hidden) stb.click(); }catch(_){}
                              try{ const d=document.querySelector('#drawer'); if(d && d.classList.contains('is-open')){ const b=document.querySelector('#drawerClose'); if(b) b.click(); } }catch(_){}
                            }""")
                            p.wait_for_timeout(300)
                        except Exception: pass
                except Exception: pass
                raise
        e80.test(n, run)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态契约 ───────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys270-feel-style">' in html, 'E170 style present')
                e80.ok(re.search(r"win\.__YS270\s*=\s*\{[^}]*version:\s*'E170'", html) is not None, 'E170 API live')
                e80.eq(html.count('<style id="ys270-feel-style">'), 1, 'E170 style unique')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys270-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys270-theme-ext', '.ys270-lg-btn', '.ys270-vortex-canvas', '.ys270-hue', '.ys270-rgb', '.ys270-knob',
                            '.ys270-top-btn', '.ys270-stars', '.ys270-mood', '.ys270-like-btn', '.ys270-ch-color', '.ys270-ch-hit',
                            '.ys270-pd-stage', '.ys270-pd-tile', '.ys270-gaze', '.ys270-eye', '.ys270-pupil', '.ys270-pn',
                            '.ys270-voxel-canvas', '.ys270-radial', '.ys270-contour-canvas', '.ys270-radar-svg', '.ys270-unit-field',
                            '.ys270-sf-canvas', '.ys270-pj', '.ys270-pj-tick', '.ys270-pj-card', 'prefers-reduced-motion', 'data-anim="off"']:
                    e80.ok(tok in css, 'missing E170 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E170 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E170 style')
                for slug in SLUGS:
                    e80.ok(slug in html, 'effect slug in source: ' + slug)
                for tok in ['win.__YS270', 'aria-valuenow', 'aria-pressed', 'aria-checked', 'role="slider"', 'prefers-reduced-motion']:
                    e80.ok(tok in html, 'missing E170 spec token: ' + tok)
                for ed in ['账户空间版/index.html', '公共投递版/index.html']:
                    e80.eq((ROOT / ed).read_bytes(), (ROOT / 'index.html').read_bytes(), ed + ' byte-identical')
            check('静态：E170 20 项样式/规格 API/三版逐字节一致/无外链/59 段脚本', t_static)

            # ── 2. 桌面主流程 ─────────────────────────────────────────
            ctx = new_ctx(browser, cookie=admin); pg = ctx.new_page(); cur_pg[0] = pg
            wire(pg, 'desktop')
            pg.goto(srv.base + '/', wait_until='domcontentloaded')
            pg.wait_for_function(WAIT_READY, timeout=20000); pg.wait_for_timeout(1000)

            def t_boot():
                s = pg.evaluate("() => __YS270.state()")
                e80.ok(s['ready'], 'ready')
                e80.ok(s['scans'] >= 2, 'scan loop alive: %s' % s['scans'])
                keys = ['liquidGlassButton','voxelBurst','hueWheel','rgbMixer','magneticKnob','starRating','moodSlider','holdToLike',
                        'crosshairReveal','pixelDissolve','textOnPath','gazeTracking','particleNetwork','particleVortex','animatedContours',
                        'radarProfile','unitConverter','radialProgress','pageJump','starfieldWarp']
                e80.eq(sorted(s.keys()), sorted(['ready','scans'] + keys), '20 items exposed')
                e80.ok('ys270-feel-style' in html and html.count('ys270-') > 300, 'ys270 tokens present')
            check('桌面启动：__YS270 ready、扫描循环、20 项状态齐备', t_boot)

            def t_theme():
                pg.locator('#themePickerBtn').click(); pg.wait_for_timeout(700)
                pg.wait_for_function("() => __YS270.ensure() && !!document.querySelector('#ys270ThemeExt')", timeout=8000)
                pg.locator('#ys270Aurora').scroll_into_view_if_needed(); pg.wait_for_timeout(350)
                dom = pg.evaluate("""() => {
                  const pop=document.querySelector('#themePop'), right=pop.querySelector('.es-right'), ext=right.querySelector('#ys270ThemeExt');
                  const sys=right.querySelector('.es-system'), foot=pop.querySelector('.th-foot');
                  const au=document.querySelector('#ys270Aurora'), glass=document.querySelector('#ys270GlassBtn'), face=glass.querySelector('.lg-face');
                  const gr=glass.getBoundingClientRect(), ar=au.getBoundingClientRect(), fr=face.getBoundingClientRect(), fcs=getComputedStyle(face), acs=getComputedStyle(au);
                  const lp = document.querySelector('#ys269LightPad');
                  return { ext:!!ext, afterSys: !!(ext && sys && (sys.compareDocumentPosition(ext) & Node.DOCUMENT_POSITION_FOLLOWING)), afterPad: !!(ext && (!lp || (lp.compareDocumentPosition(ext) & Node.DOCUMENT_POSITION_FOLLOWING))), foot:!!foot,
                    gw:gr.width, gh:gr.height, fw:fr.width, fh:fr.height, frad:fcs.borderRadius, bf:fcs.backdropFilter || fcs.webkitBackdropFilter,
                    bg:fcs.backgroundImage, bw:fcs.borderTopWidth, bc:fcs.borderTopColor, auH:ar.height, auW:ar.width, ov:acs.overflow,
                    canvas:!!document.querySelector('#ys270VortexCanvas'), glassZ:getComputedStyle(glass).zIndex };
                }""")
                e80.ok(dom['ext'] and dom['afterSys'] and dom['afterPad'] and dom['foot'], 'theme ext appended after existing studio blocks & foot kept: %s' % dom)
                e80.ok(abs(dom['gw'] - 304) <= 2 and abs(dom['gh'] - 68) <= 2 and abs(dom['fw'] - 304) <= 2, 'glass button 304x68: %s' % dom)
                e80.ok(dom['frad'] == '34px' and dom['bw'] == '1px', 'glass radius 34 & 1px border: %s' % dom)
                bf = dom['bf'] or ''
                e80.ok('blur(10px)' in bf and 'saturate(1.8)' in bf and 'brightness(1.03)' in bf, 'glass backdrop 10/1.8/1.03: ' + bf)
                e80.ok('linear-gradient' in dom['bg'] and '155deg' in dom['bg'], 'glass 155deg gradient: ' + dom['bg'])
                e80.ok(abs(dom['auH'] - 172) <= 2 and dom['auW'] > 300 and dom['canvas'], 'aurora stage 172 high: %s' % dom)
                pg.screenshot(path=str(SHOTS / '01-theme-ext.png'))

                # particle-vortex：100 粒子 / 3 臂 / 6s；指针偏移与离开复位；暂停/继续
                v0 = pg.evaluate("() => __YS270.particleVortex.state()")
                pg.wait_for_timeout(280)
                v1 = pg.evaluate("() => __YS270.particleVortex.state()")
                e80.ok(v0['bound'] and v0['count'] == 100 and v0['arms'] == 3 and v0['period'] == 6000, 'vortex params: %s' % v0)
                e80.ok(v1['frames'] > v0['frames'] and v1['playing'], 'vortex frames advance: %s -> %s' % (v0['frames'], v1['frames']))
                ar = rect(pg, '#ys270Aurora')
                pg.mouse.move(ar['x'] + ar['w'] * 0.86, ar['y'] + ar['h'] * 0.28); pg.wait_for_timeout(60)
                v2 = pg.evaluate("() => __YS270.particleVortex.state()")
                e80.ok(v2['cx'] > 0.3 and v2['cy'] < -0.2 and v2['pointerMoves'] >= 1, 'vortex pointer shifts center: %s' % v2)
                pg.mouse.move(ar['x'] + ar['w'] * 0.5, 80); pg.wait_for_timeout(80)
                v3 = pg.evaluate("() => __YS270.particleVortex.state()")
                e80.ok(abs(v3['cx']) < 0.01 and abs(v3['cy']) < 0.01, 'vortex leave resets center: %s' % v3)
                pg.locator('#ys270VortexBtn').click(); pg.wait_for_timeout(160)
                vp1 = pg.evaluate("() => __YS270.particleVortex.state()"); pg.wait_for_timeout(320)
                vp2 = pg.evaluate("() => __YS270.particleVortex.state()")
                e80.ok(vp1['paused'] and not vp1['playing'] and vp2['frames'] == vp1['frames'] and abs(vp2['elapsed'] - vp1['elapsed']) < 1.2,
                       'vortex pause freezes: %s / %s' % (vp1, vp2))
                pg.locator('#ys270VortexBtn').click(); pg.wait_for_timeout(280)
                vp3 = pg.evaluate("() => __YS270.particleVortex.state()")
                e80.ok(not vp3['paused'] and vp3['playing'] and vp3['frames'] > vp2['frames'] and vp3['toggles'] == 2, 'vortex resume: %s' % vp3)

                # liquid-glass-button：悬停抬升、按压压扁、松手回弹过冲、点击应用配色
                gb = rect(pg, '#ys270GlassBtn'); gx, gy = gb['x'] + gb['w'] / 2, gb['y'] + gb['h'] / 2
                pg.mouse.move(gx, gy); pg.wait_for_timeout(300)
                gh = pg.evaluate("() => ({s:__YS270.liquidGlassButton.state(), tf:getComputedStyle(document.querySelector('#ys270GlassBtn')).transform, arrow:getComputedStyle(document.querySelector('.ys270-lg-btn .lg-arrow')).transform, spot:document.querySelector('#ys270GlassBtn').style.getPropertyValue('--lg-spot')})")
                e80.ok(gh['s']['hover'] > 0.6 and gh['s']['hoverTarget'] == 1, 'glass hover: %s' % gh)
                mh = re.findall(r'-?\d+(?:\.\d+)?', gh['tf'])
                e80.ok(gh['tf'].startswith('matrix(') and len(mh) >= 6 and abs(float(mh[5]) + 2) <= 0.12 and float(mh[0]) > 1.005, 'glass hover lifts -2px: ' + gh['tf'])
                ma = re.findall(r'-?\d+(?:\.\d+)?', gh['arrow'])
                e80.ok(gh['arrow'].startswith('matrix(') and len(ma) >= 6 and abs(float(ma[4]) - 2) <= 0.12 and abs(float(ma[5])) < 0.05, 'glass arrow shifts 2px: ' + gh['arrow'])
                pg.mouse.down(); pg.wait_for_timeout(150)
                gp = pg.evaluate("() => ({s:__YS270.liquidGlassButton.state(), tf:getComputedStyle(document.querySelector('#ys270GlassBtn')).transform})")
                m = gp['tf'].replace('matrix(', '').split(',') if 'matrix(' in gp['tf'] else []
                e80.ok(gp['s']['pressing'] and gp['s']['p'] > 0.15, 'glass pressing ramps: %s' % gp['s'])
                e80.ok(len(m) >= 2 and float(m[0]) > float(m[3]), 'glass press squashes (scaleX > scaleY): %s' % gp)
                pg.mouse.up(); pg.wait_for_timeout(750)
                gr2 = pg.evaluate("() => ({s:__YS270.liquidGlassButton.state(), applied:__YS270.themeExt.state().appliedCount, hex:__YS270.themeExt.state().appliedHex, sub:(document.querySelector('#ys270GlassSub')||{}).textContent||''})")
                e80.ok(gr2['s']['releases'] >= 1 and gr2['s']['overshot'] and abs(gr2['s']['maxOvershoot']) > 0.01 and gr2['s']['minP'] <= gr2['s']['maxOvershoot'] and gr2['s']['settled'], 'glass spring release overshoot & settle: %s' % gr2['s'])
                e80.ok(gr2['s']['clicks'] >= 1 and gr2['applied'] >= 1 and gr2['hex'].startswith('#') and '已应用' in gr2['sub'], 'glass click applies palette: %s' % gr2)
                pg.mouse.move(500, 90); pg.wait_for_timeout(420)
                gr3 = pg.evaluate("() => ({s:__YS270.liquidGlassButton.state(), tf:getComputedStyle(document.querySelector('#ys270GlassBtn')).transform})")
                e80.ok(gr3['s']['hover'] < 0.05, 'glass hover leaves: %s' % gr3['s'])

                # hue-wheel：拖环 / ±30° / 键盘 1° / Home / End
                pg.locator('#ys270Hue').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
                hb = rect(pg, '#ys270Hue'); cx, cy = hb['x'] + hb['w'] / 2, hb['y'] + hb['h'] / 2
                h0 = pg.evaluate("() => __YS270.hueWheel.state()")
                pg.mouse.move(cx, cy - 54); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(cx + 38, cy - 38, steps=3); pg.mouse.move(cx + 54, cy, steps=3); pg.wait_for_timeout(30)
                hd = pg.evaluate("() => __YS270.hueWheel.state()")
                pg.mouse.up(); pg.wait_for_timeout(80)
                h1 = pg.evaluate("() => ({st:__YS270.hueWheel.state(), hex:document.querySelector('#ys270HueHex').textContent, chip:document.querySelector('#ys270HueChip').style.background, now:document.querySelector('#ys270Hue').getAttribute('aria-valuenow')})")
                e80.ok(h0['bound'], 'hue bound')
                e80.ok(80 <= h1['st']['hue'] <= 100 and h1['st']['commits'] == 1 and h1['st']['changed'] > h0['changed'], 'hue drag commits ~90°: %s' % h1)
                e80.ok(h1['hex'] == h1['st']['hex'] and h1['now'] == str(h1['st']['hue']) and h1['chip'], 'hue DOM sync: %s' % h1)
                pg.locator('[data-ys270-hue-step="30"]').click(); pg.wait_for_timeout(60)
                h2 = pg.evaluate("() => __YS270.hueWheel.state()")
                e80.ok(abs(h2['hue'] - (h1['st']['hue'] + 30) % 360) <= 1 and h2['commits'] == 2, 'hue +30 button: %s' % h2)
                pg.locator('[data-ys270-hue-step="-30"]').click(); pg.wait_for_timeout(60)
                h3 = pg.evaluate("() => __YS270.hueWheel.state()")
                e80.ok(abs(h3['hue'] - h1['st']['hue']) <= 1, 'hue -30 button: %s' % h3)
                pg.locator('#ys270Hue').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(50)
                h4 = pg.evaluate("() => __YS270.hueWheel.state()")
                e80.ok(h4['hue'] == (h3['hue'] + 1) % 360 and h4['hueKeys'] == 1, 'hue ArrowRight +1: %s' % h4)
                pg.keyboard.press('Home'); pg.wait_for_timeout(40)
                e80.ok(pg.evaluate("() => __YS270.hueWheel.state().hue") == 0, 'hue Home 0')
                pg.keyboard.press('End'); pg.wait_for_timeout(40)
                he = pg.evaluate("() => __YS270.hueWheel.state()")
                e80.ok(he['hue'] == 359 and he['hueKeys'] == 3, 'hue End 359: %s' % he)

                # rgb-mixer：滑块输入 + 键盘 ±5 + 白/黑混色预览
                pg.locator('#ys270Rgb').scroll_into_view_if_needed(); pg.wait_for_timeout(150)
                r0 = pg.evaluate("() => __YS270.rgbMixer.state()")
                pg.evaluate("""() => { const inp=document.querySelector('#ys270Rgb input[data-ys270-rgb="0"]'); inp.value='120'; inp.dispatchEvent(new Event('input',{bubbles:true})); }""")
                pg.wait_for_timeout(80)
                r1 = pg.evaluate("""() => { const s=__YS270.rgbMixer.state(), inp=document.querySelector('#ys270Rgb input[data-ys270-rgb="0"]'), out=document.querySelectorAll('#ys270Rgb .ys270-rgb-row output')[0];
                  return {st:s, val:inp.value, out:out.textContent, hex:document.querySelector('#ys270RgbHex').textContent, l:document.querySelector('#ys270RgbL').style.background, r:document.querySelector('#ys270RgbR').style.background}; }""")
                e80.ok(r1['st']['rgb'][0] == 120 and r1['st']['rgbDrops'] == 1 and r1['st']['changed'] > r0['changed'], 'rgb slider sets R=120: %s' % r1)
                e80.ok(r1['val'] == '120' and r1['out'] == '120' and r1['hex'] == r1['st']['hex'], 'rgb DOM sync: %s' % r1)
                exp_l = '#%02x%02x%02x' % tuple(round(c * .75 + 255 * .25) for c in r1['st']['rgb'])
                exp_r = '#%02x%02x%02x' % tuple(round(c * .5) for c in r1['st']['rgb'])
                e80.ok(rgb_close(r1['l'], exp_l) and rgb_close(r1['r'], exp_r), 'rgb white/black mixes: %s / %s vs %s / %s' % (r1['l'], r1['r'], exp_l, exp_r))
                pg.locator('#ys270Rgb input[data-ys270-rgb="1"]').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(60)
                r2 = pg.evaluate("() => __YS270.rgbMixer.state()")
                e80.ok(r2['rgb'][1] == r1['st']['rgb'][1] + 5 and r2['rgbKeys'] == 1, 'rgb ArrowRight +5: %s -> %s' % (r1['st']['rgb'], r2['rgb']))
                pg.keyboard.press('Home'); pg.wait_for_timeout(50)
                r3 = pg.evaluate("() => __YS270.rgbMixer.state()")
                e80.ok(r3['rgb'][1] == 0 and r3['rgbKeys'] == 2, 'rgb Home 0: %s' % r3['rgb'])

                # magnetic-knob：拖拽吸附 / 旋转预览圆角 / Escape 取消 / 键盘
                pg.locator('#ys270Knob').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
                k0 = pg.evaluate("() => ({st:__YS270.magneticKnob.state(), tile:getComputedStyle(document.querySelector('#ys270KnobTile')).borderRadius, leds:document.querySelectorAll('#ys270KnobLeds i.is-on').length, val:document.querySelector('#ys270KnobVal').textContent})")
                e80.ok(k0['st']['bound'] and k0['st']['level'] == 6 and abs(k0['st']['angle']) < 0.01, 'knob initial 6/12: %s' % k0['st'])
                e80.ok(k0['tile'] == '9.2px' and k0['leds'] == 6 and k0['val'] == '6 / 12', 'knob initial tile/leds: %s' % k0)
                kb = rect(pg, '#ys270Knob'); kx, ky = kb['x'] + kb['w'] / 2, kb['y'] + kb['h'] / 2
                pg.mouse.move(kx, ky - 34); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(kx + 24, ky - 24, steps=4); pg.mouse.move(kx + 34, ky, steps=4); pg.wait_for_timeout(40)
                kd = pg.evaluate("() => __YS270.magneticKnob.state()")
                e80.ok(kd['dragging'] and kd['preview'] >= 9, 'knob drag preview follows: %s' % kd)
                pg.mouse.up(); pg.wait_for_timeout(80)
                k1 = pg.evaluate("() => ({st:__YS270.magneticKnob.state(), tile:document.querySelector('#ys270KnobTile').style.borderRadius, cls:document.querySelector('#ys270Knob').className})")
                lv = k1['st']['level']
                e80.ok(not k1['st']['dragging'] and lv in (9, 10) and k1['st']['snaps'] == 1 and k1['st']['changes'] == 1, 'knob snaps to nearest level: %s' % k1)
                e80.ok(k1['st']['viewLevel'] == lv and abs(float(k1['tile'].replace('px', '')) - (2 + lv * 1.2)) <= 0.05 and 'is-snapping' in k1['cls'], 'knob tile radius & snap class: %s' % k1)
                # Escape 取消拖拽
                pg.mouse.move(kx, ky - 34); pg.mouse.down(); pg.wait_for_timeout(20)
                pg.mouse.move(kx - 34, ky, steps=4); pg.wait_for_timeout(30)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(40); pg.mouse.up(); pg.wait_for_timeout(60)
                kc = pg.evaluate("() => __YS270.magneticKnob.state()")
                e80.ok(kc['cancels'] == 1 and kc['level'] == lv and not kc['dragging'], 'knob Escape cancels: %s' % kc)
                pg.locator('#ys270Knob').focus(); pg.keyboard.press('ArrowRight'); pg.keyboard.press('End'); pg.wait_for_timeout(50)
                kk = pg.evaluate("() => __YS270.magneticKnob.state()")
                e80.ok(kk['level'] == 12 and kk['keys'] == 2 and kk['viewLevel'] == 12, 'knob keys to 12: %s' % kk)
                pg.keyboard.press('Home'); pg.wait_for_timeout(40)
                kh = pg.evaluate("() => __YS270.magneticKnob.state()")
                e80.ok(kh['level'] == 0 and kh['keys'] == 3 and kh['viewLevel'] == 0, 'knob Home 0: %s' % kh)
                # 关闭主题工坊
                pg.locator('#themePop .th-close').first.click(); pg.wait_for_timeout(500)
            check('主题工坊：液玻按压回弹/极光漩涡/色相圆环/RGB 混合/磁吸旋钮', t_theme)

            def t_brand():
                # starfield-warp
                s0 = pg.evaluate("() => __YS270.starfieldWarp.state()")
                pg.wait_for_timeout(300)
                s1 = pg.evaluate("() => __YS270.starfieldWarp.state()")
                e80.ok(s0['bound'] and s0['btn'] and s0['count'] == 56 and s0['period'] == 2400 and s0['canvasW'] > 30, 'starfield params: %s' % s0)
                e80.ok(s1['frames'] > s0['frames'] and s1['playing'] and not s1['paused'], 'starfield frames advance: %s -> %s' % (s0['frames'], s1['frames']))
                pg.locator('#ys270SfBtn').click(); pg.wait_for_timeout(140)
                sp1 = pg.evaluate("() => __YS270.starfieldWarp.state()"); pg.wait_for_timeout(320)
                sp2 = pg.evaluate("() => __YS270.starfieldWarp.state()")
                e80.ok(sp1['paused'] and not sp1['playing'] and sp2['frames'] == sp1['frames'] and abs(sp2['elapsed'] - sp1['elapsed']) < 1.2, 'starfield pause: %s' % sp1)
                e80.ok(pg.evaluate("() => document.querySelector('#ys270SfBtn').getAttribute('aria-pressed')") == 'true', 'starfield pause aria')
                pg.locator('#ys270SfBtn').click(); pg.wait_for_timeout(280)
                sp3 = pg.evaluate("() => __YS270.starfieldWarp.state()")
                e80.ok(not sp3['paused'] and sp3['playing'] and sp3['frames'] > sp2['frames'] and sp3['toggles'] == 2, 'starfield resume: %s' % sp3)

                # pixel-dissolve
                pd0 = pg.evaluate("() => __YS270.pixelDissolve.state()")
                e80.ok(pd0['bound'] and pd0['btn'] and pd0['tiles'] == 96 and pd0['cols'] == 12 and pd0['rows'] == 8 and pd0['spread'] == 36 and pd0['duration'] == 640 and pd0['settled'], 'dissolve params: %s' % pd0)
                tx = pg.evaluate("() => { const st=document.querySelector('#ys270PdStage'); return {f:st.style.getPropertyValue('--ys270-pd-front'), b:st.style.getPropertyValue('--ys270-pd-back')}; }")
                e80.ok('data:image/png;base64,' in tx['f'] and 'data:image/png;base64,' in tx['b'] and tx['f'] != tx['b'], 'dissolve canvas textures cached: %s' % {k:(v[:30] if isinstance(v,str) else v) for k,v in tx.items()})
                pg.locator('#ys270SealBtn').click(); pg.wait_for_timeout(90)
                pd1 = pg.evaluate("""() => { const s=__YS270.pixelDissolve.state(), st=document.querySelector('#ys270PdStage'), tiles=[...document.querySelectorAll('.ys270-pd-tile')];
                  const moving=tiles.filter(t=>getComputedStyle(t).transform!=='none').length; const back=getComputedStyle(document.querySelector('.ys270-pd-back')).opacity;
                  return {s, cls:st.className, moving, back, press:document.querySelector('#ys270SealBtn').getAttribute('aria-pressed')}; }""")
                e80.ok(pd1['s']['open'] and pd1['s']['toggles'] == 1 and pd1['s']['anims'] == 1 and not pd1['s']['settled'] and 'is-open' in pd1['cls'], 'dissolve opens animating: %s / %s' % (pd1['s'], pd1['cls']))
                e80.ok(pd1['moving'] > 40 and pd1['press'] == 'true', 'dissolve tiles move (%s) & aria pressed' % pd1['moving'])
                pg.wait_for_timeout(720)
                pd2 = pg.evaluate("""() => { const s=__YS270.pixelDissolve.state(), tiles=[...document.querySelectorAll('.ys270-pd-tile')]; return {s, back:getComputedStyle(document.querySelector('.ys270-pd-back')).opacity, tileTf:getComputedStyle(tiles[0]).transform, tileOp:getComputedStyle(tiles[0]).opacity}; }""")
                e80.ok(pd2['s']['settled'] and pd2['s']['open'] and float(pd2['back']) > 0.9 and (pd2['tileTf'] != 'none' or float(pd2['tileOp']) < 0.05), 'dissolve open settled: %s' % pd2)
                pg.screenshot(path=str(SHOTS / '03-pixel-dissolve-open.png'))
                pg.locator('#ys270SealBtn').click(); pg.wait_for_timeout(90)
                pd3 = pg.evaluate("() => { const s=__YS270.pixelDissolve.state(), st=document.querySelector('#ys270PdStage'); return {s, cls:st.className, press:document.querySelector('#ys270SealBtn').getAttribute('aria-pressed')}; }")
                e80.ok((not pd3['s']['open']) and pd3['s']['toggles'] == 2 and 'is-open' not in pd3['cls'] and pd3['press'] == 'false', 'dissolve closes: %s' % pd3)
                pg.wait_for_timeout(720)
                pd4 = pg.evaluate("() => { const s=__YS270.pixelDissolve.state(), t=document.querySelector('.ys270-pd-tile'); return {s, tf:getComputedStyle(t).transform, back:getComputedStyle(document.querySelector('.ys270-pd-back')).opacity}; }")
                e80.ok(pd4['s']['settled'] and not pd4['s']['open'] and float(pd4['back']) < 0.05, 'dissolve closed settled: %s' % pd4)

                # voxel-burst：长按蓄力 800ms → 爆散；短按取消；长按不触发文件选择
                fc = []
                pg.on('filechooser', lambda f: (fc.append(1), f.set_files([])))
                pg.mouse.move(720, 300); pg.wait_for_timeout(80)
                vb = rect(pg, '#uploadBtn'); ux, uy = vb['x'] + vb['w'] / 2, vb['y'] + vb['h'] / 2
                pg.mouse.move(ux, uy); pg.mouse.down(); pg.wait_for_timeout(260)
                v1 = pg.evaluate("() => ({s:__YS270.voxelBurst.state(), cv:document.querySelector('.ys270-voxel-canvas') ? getComputedStyle(document.querySelector('.ys270-voxel-canvas')).position : ''})")
                e80.ok(v1['s']['charging'] and v1['s']['visible'] and v1['s']['progress'] > 0.2 and v1['s']['canvasSize'] == '160x160' and v1['cv'] == 'fixed', 'voxel charging: %s' % v1)
                pg.screenshot(path=str(SHOTS / '02-voxel-charge.png'))
                pg.wait_for_timeout(680)
                v2 = pg.evaluate("() => __YS270.voxelBurst.state()")
                e80.ok(v2['bursts'] == 1 and v2['triggered'] and not v2['charging'] and v2['lastReason'] == 'burst', 'voxel triggers at 800ms: %s' % v2)
                pg.mouse.up(); pg.wait_for_timeout(60)
                vbs = pg.evaluate("() => ({s:__YS270.voxelBurst.state(), fc:false})")
                e80.ok(vbs['s']['suppressedClicks'] == 1 and not vbs['s']['suppressClick'], 'voxel suppresses click after long press: %s' % vbs['s'])
                pg.wait_for_timeout(1220)
                v3 = pg.evaluate("() => ({s:__YS270.voxelBurst.state(), on:!!document.querySelector('.ys270-voxel-canvas.is-on')})")
                e80.ok(not v3['s']['triggered'] and not v3['s']['visible'] and not v3['on'] and v3['s']['bursts'] == 1, 'voxel burst finishes: %s' % v3)
                e80.ok(not fc, 'voxel long press never opens file chooser: %s' % fc)
                pg.evaluate("() => __YS270.voxelBurst.start()"); pg.wait_for_timeout(120)
                pg.evaluate("() => __YS270.voxelBurst.cancel()"); pg.wait_for_timeout(80)
                v4 = pg.evaluate("() => __YS270.voxelBurst.state()")
                e80.ok(v4['cancels'] == 1 and not v4['charging'] and not v4['visible'], 'voxel short/cancel resets: %s' % v4)
            check('品牌区：星轨穿梭/像素消散 96 瓦片/顶栏体素长按爆散（不弹文件选择）', t_brand)

            def t_feedback():
                pg.locator('#guideBtn').click(); pg.wait_for_timeout(500)
                pg.wait_for_function("() => __YS270.ensure() && !!document.querySelector('#ys270Feedback')", timeout=8000)
                pg.locator('#ys270Feedback').scroll_into_view_if_needed(); pg.wait_for_timeout(350)
                fb = pg.evaluate("() => { const el=document.querySelector('#ys270Feedback'), r=el.getBoundingClientRect(), host=document.querySelector('#drawerPanel'); return {inHost:el.parentElement===host, beforeFoot: !!(el.nextElementSibling && el.nextElementSibling.classList.contains('panel-foot')), w:r.width, h:r.height, top:r.top, bottom:r.bottom, vh:innerHeight}; }")
                e80.ok(fb['inHost'] and fb['beforeFoot'] and fb['w'] > 300, 'feedback card mounted in help panel: %s' % fb)

                # text-on-path
                t0 = pg.evaluate("() => { const p=document.querySelector('#ys270Feedback path[id^=\"ys270TopPath\"]'); return {s:__YS270.textOnPath.state(), paths:__YS270.textOnPath.ensurePaths(), d:p?p.getAttribute('d'):'', href:(document.querySelector('#ys270Feedback textPath')||{}).getAttribute ? document.querySelector('#ys270Feedback textPath').getAttribute('href') : ''}; }")
                e80.ok(t0['s']['bound'] and t0['s']['radius'] == 52 and t0['s']['period'] == 10000 and 'a 52,52' in t0['d'] and t0['paths'] == 1 and t0['s']['path'] == '#' + t0['s']['pathId'], 'text-on-path geometry 52px: %s' % t0)
                e80.ok(t0['href'] == t0['s']['path'] and t0['s']['text'] == 'YUNSHU · PRIVATE ARCHIVE · 云枢档案 · ', 'textPath href & copy: %s' % t0)
                pg.wait_for_timeout(300)
                t1 = pg.evaluate("() => __YS270.textOnPath.state()")
                e80.ok(t1['angle'] > t0['s']['angle'] and t1['frames'] > t0['s']['frames'], 'text-on-path rotates: %s -> %s' % (t0['s']['angle'], t1['angle']))
                pg.locator('#ys270TextPathBtn').click(); pg.wait_for_timeout(80)
                tp1 = pg.evaluate("() => __YS270.textOnPath.state()"); pg.wait_for_timeout(300)
                tp2 = pg.evaluate("() => __YS270.textOnPath.state()")
                e80.ok(tp1['paused'] and abs(tp2['angle'] - tp1['angle']) < 0.05 and tp1['toggles'] == 1, 'text-on-path pause: %s' % tp1)
                e80.ok(pg.evaluate("() => document.querySelector('#ys270TextPathBtn').getAttribute('aria-pressed')") == 'true', 'text-on-path pause aria')
                pg.locator('#ys270TextPathBtn').click(); pg.wait_for_timeout(260)
                tp3 = pg.evaluate("() => __YS270.textOnPath.state()")
                e80.ok(not tp3['paused'] and tp3['angle'] > tp2['angle'] and tp3['toggles'] == 2, 'text-on-path resume: %s' % tp3)

                # star-rating：半星悬停 / 拖动 + Esc 取消 / 松手确认弹跳与 8 光点 / 键盘
                stars = pg.locator('#ys270Stars .ys270-star')
                b4 = stars.nth(3).bounding_box(); b5 = stars.nth(4).bounding_box()
                pg.mouse.move(b4['x'] + b4['width'] * 0.25, b4['y'] + b4['height'] * 0.5); pg.wait_for_timeout(70)
                s1 = pg.evaluate("() => ({s:__YS270.starRating.state(), fracs:[...document.querySelectorAll('#ys270Stars .ys270-star')].map(b=>b.dataset.frac), sparks:document.querySelectorAll('#ys270Stars .ys270-star-sparks i').length})")
                e80.ok(s1['s']['preview'] == 3.5 and s1['fracs'] == ['1.00', '1.00', '1.00', '0.50', '0.00'], 'stars hover half star 3.5: %s' % s1)
                e80.eq(s1['sparks'], 40, '5 stars x 8 sparks')
                pg.mouse.move(b4['x'] + b4['width'] * 0.75, b4['y'] + b4['height'] * 0.5); pg.wait_for_timeout(60)
                e80.ok(pg.evaluate("() => __YS270.starRating.state().preview") == 4, 'stars hover fourth = 4')
                pg.mouse.down(); pg.wait_for_timeout(40)
                e80.ok(pg.evaluate("() => __YS270.starRating.state().dragging"), 'stars pointerdown enters drag')
                pg.mouse.move(b5['x'] + b5['width'] * 0.75, b5['y'] + b5['height'] * 0.5, steps=4); pg.wait_for_timeout(50)
                e80.ok(pg.evaluate("() => __YS270.starRating.state().preview") == 5, 'stars drag preview 5')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(50); pg.mouse.up(); pg.wait_for_timeout(70)
                s2 = pg.evaluate("() => __YS270.starRating.state()")
                e80.ok((not s2['dragging']) and s2['cancels'] == 1 and s2['value'] == 0 and s2['preview'] == 0, 'stars Escape cancels drag: %s' % s2)
                pg.mouse.move(b4['x'] + b4['width'] * 0.25, b4['y'] + b4['height'] * 0.5); pg.mouse.down(); pg.mouse.up(); pg.wait_for_timeout(35)
                s3 = pg.evaluate("""() => { const s=__YS270.starRating.state(), wrap=document.querySelector('#ys270Stars'), clip=wrap.querySelector('.ys270-star-clip'), clips=[...wrap.querySelectorAll('.ys270-star-clip')];
                  const cs=getComputedStyle(clip), c3=getComputedStyle(clips[2]); return {s, cls:wrap.className, delay3:c3.transitionDelay, dur3:c3.transitionDuration, bounceCls:!!wrap.querySelector('.ys270-star.is-bouncing')}; }""")
                e80.ok(s3['s']['value'] == 3.5 and s3['s']['commits'] == 1 and s3['s']['bounces'] == 1 and s3['bounceCls'], 'stars pointer commits 3.5 & bounce: %s' % s3)
                e80.ok('is-committing' in s3['cls'] and s3['dur3'] == '0.32s' and s3['delay3'] == '0.08s', 'stars commit transition 320ms & 40ms stagger: %s' % s3)
                e80.ok(s3['s']['readout'] == '3.5 / 5', 'stars readout 3.5: %s' % s3['s']['readout'])
                pg.wait_for_timeout(430)
                e80.ok(not pg.evaluate("() => __YS270.starRating.state().bouncing"), 'stars bounce class clears')
                pg.locator('#ys270Stars .ys270-star').nth(1).focus(); pg.keyboard.press('Space'); pg.wait_for_timeout(60)
                s4 = pg.evaluate("() => __YS270.starRating.state()")
                e80.ok(s4['value'] == 2 and s4['keys'] == 1 and s4['commits'] == 2 and s4['readout'] == '2 / 5', 'stars Space sets whole star: %s' % s4)
                pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(60)
                s5 = pg.evaluate("() => __YS270.starRating.state()")
                e80.ok(s5['value'] == 2.5 and s5['keys'] == 2 and s5['readout'] == '2.5 / 5', 'stars ArrowRight +0.5: %s' % s5)
                pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(60)
                e80.ok(pg.evaluate("() => __YS270.starRating.state().value") == 2, 'stars ArrowLeft -0.5')
                pg.evaluate("() => __YS270.starRating.setValue(4)"); pg.wait_for_timeout(60)

                # mood-slider：rAF 240ms 插值、嘴形/眼睛/底色、键盘
                m0 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m0['bound'] and m0['value'] == 4 and m0['mouth'] in ('M 30 53 Q 44 63 58 53', 'M 30 53 Q 44 63.00 58 53') and m0['eyeRy'] == '4.20' and m0['bg'] == 'rgb(143,189,145)', 'mood initial 4: %s' % m0)
                pg.evaluate("""() => { const inp=document.querySelector('#ys270Mood'); inp.value='5'; inp.dispatchEvent(new Event('input',{bubbles:true})); }""")
                pg.wait_for_timeout(50)
                m1 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m1['value'] == 5 and m1['animations'] == 1 and 4.15 < m1['viz'] < 5.01 and m1['readout'] == '5 / 5', 'mood animates toward 5: %s' % m1)
                e80.ok('Q 44 6' in m1['mouth'] and 'Q 44 73' not in m1['mouth'], 'mood mouth interpolating: ' + m1['mouth'])
                pg.wait_for_timeout(300)
                m2 = pg.evaluate("""() => { const s=__YS270.moodSlider.state(), bg=document.querySelector('.ys270-mood-bg'); return {s, bgFill:getComputedStyle(bg).fill, bgDur:getComputedStyle(bg).transitionDuration, eyeDur:getComputedStyle(document.querySelector('#ys270MoodEyeL')).transitionDuration, on:document.querySelectorAll('.ys270-mood-ticks i.is-on').length, score:document.querySelector('.ys270-mood').dataset.score}; }""")
                e80.ok(abs(m2['s']['viz'] - 5) < 0.02 and m2['s']['mouth'].endswith('Q 44 73.00 58 53') and m2['s']['eyeRy'] == '3.40' and m2['s']['bg'] == 'rgb(99,173,156)', 'mood 5 final face: %s' % m2)
                e80.ok(m2['on'] == 5 and m2['score'] == '5' and '0.24s' in m2['bgDur'] and '0.24s' in m2['eyeDur'], 'mood ticks/score/transitions: %s' % m2)
                pg.evaluate("""() => { const inp=document.querySelector('#ys270Mood'); inp.value='1'; inp.dispatchEvent(new Event('input',{bubbles:true})); }""")
                pg.wait_for_timeout(300)
                m3 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m3['value'] == 1 and m3['mouth'].endswith('Q 44 33.00 58 53') and m3['eyeRy'] == '3.40' and m3['bg'] == 'rgb(208,123,98)' and m3['readout'] == '1 / 5', 'mood 1 face: %s' % m3)
                pg.evaluate("""() => { const inp=document.querySelector('#ys270Mood'); inp.value='3'; inp.dispatchEvent(new Event('input',{bubbles:true})); }""")
                pg.wait_for_timeout(300)
                m4 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m4['mouth'].endswith('Q 44 53.00 58 53') and m4['eyeRy'] == '5.00' and m4['bg'] == 'rgb(216,194,106)', 'mood 3 neutral face: %s' % m4)
                pg.locator('#ys270Mood').focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(300)
                m5 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m5['value'] == 4 and m5['keys'] == 1 and m5['readout'] == '4 / 5', 'mood ArrowRight -> 4: %s' % m5)
                pg.keyboard.press('End'); pg.wait_for_timeout(300)
                m6 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m6['value'] == 5 and m6['keys'] == 2, 'mood End -> 5: %s' % m6)
                pg.keyboard.press('Home'); pg.wait_for_timeout(300)
                m7 = pg.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(m7['value'] == 1 and m7['keys'] == 3, 'mood Home -> 1: %s' % m7)
                pg.evaluate("""() => { const inp=document.querySelector('#ys270Mood'); inp.value='5'; inp.dispatchEvent(new Event('input',{bubbles:true})); }""")
                pg.wait_for_timeout(300)

                # hold-to-like：长按连赞、松手即停、浮心清理、键盘
                l0 = pg.evaluate("() => __YS270.holdToLike.state()")
                e80.ok(l0['bound'] and l0['count'] == 12 and l0['interval'] == 160 and l0['duration'] == 320, 'like initial: %s' % l0)
                lb = rect(pg, '#ys270LikeBtn'); lx, ly = lb['x'] + lb['w'] / 2, lb['y'] + lb['h'] / 2
                pg.mouse.move(lx, ly); pg.mouse.down(); pg.wait_for_timeout(470)
                l1 = pg.evaluate("() => __YS270.holdToLike.state()")
                e80.ok(l1['holding'] and l1['count'] >= 15 and l1['incs'] == l1['count'] - 12 and l1['spawns'] == l1['incs'] and l1['hearts'] > 0, 'like hold increments: %s' % l1)
                pg.mouse.up(); pg.wait_for_timeout(40)
                l2 = pg.evaluate("() => __YS270.holdToLike.state()")
                e80.ok((not l2['holding']) and l2['stops'] == 1 and l2['count'] >= l1['count'] and l2['incs'] == l2['count'] - 12 and l2['readout'] == str(l2['count']), 'like release stops: %s' % l2)
                pg.wait_for_timeout(400)
                l2b = pg.evaluate("() => __YS270.holdToLike.state()")
                e80.ok(l2b['count'] == l2['count'] and not l2b['holding'] and l2b['hearts'] == 0, 'like stops & hearts clear: %s' % l2b)
                pg.locator('#ys270LikeBtn').focus(); pg.keyboard.down('Space'); pg.wait_for_timeout(360)
                l3 = pg.evaluate("() => __YS270.holdToLike.state()")
                e80.ok(l3['holding'] and l3['keys'] == 1 and l3['count'] >= l2['count'] + 2, 'like Space hold repeats: %s' % l3)
                pg.keyboard.up('Space'); pg.wait_for_timeout(60)
                l4 = pg.evaluate("() => __YS270.holdToLike.state()")
                e80.ok((not l4['holding']) and l4['stops'] == 2 and l4['count'] >= l3['count'], 'like Space release stops: %s' % l4)
                pg.wait_for_timeout(420)
                pg.screenshot(path=str(SHOTS / '08-feedback-card.png'))
            check('帮助反馈卡：环绕文字/五星半星拖动/心情滑块/长按连赞', t_feedback)

            def t_preview_gaze():
                # 关闭帮助，打开图片详情抽屉
                pg.locator('#drawerClose').click(); pg.wait_for_timeout(450)
                e80.ok(pg.evaluate("() => !document.querySelector('#content').classList.contains('with-drawer')"), 'help drawer closed')
                pg.evaluate("(id) => { if (typeof openDetail === 'function') openDetail(id); else throw new Error('no openDetail'); }", img_id)
                pg.wait_for_function("() => __YS270.ensure() && __YS270.crosshairReveal.state().bound && !document.querySelector('#drawerDetail').hidden && document.querySelector('#content').classList.contains('with-drawer')", timeout=8000)
                pg.wait_for_timeout(500)
                ch0 = pg.evaluate("""() => { const s=__YS270.crosshairReveal.state(), frame=document.querySelector('.e61-pv-frame'), img=frame.querySelector(':scope > img.e61-pv-media'), color=frame.querySelector('.ys270-ch-color');
                  const pj=__YS270.pageJump.state(); return {s, frame:!!frame, imgFilter:getComputedStyle(img).filter, clip:getComputedStyle(color).clipPath || getComputedStyle(color).webkitClipPath, inlineClip:color.style.clipPath, hit:!!frame.querySelector('.ys270-ch-hit'), pjHidden:pj.hidden}; }""")
                e80.ok(ch0['frame'] and ch0['hit'] and 'grayscale(1)' in ch0['imgFilter'], 'crosshair frame gray img: %s' % ch0)
                e80.ok(ch0['s']['x'] == 60 and ch0['s']['y'] == 60 and '40%' in ch0['inlineClip'] and '0%' in ch0['inlineClip'], 'crosshair initial 60/60: %s' % ch0)
                e80.ok(ch0['pjHidden'], 'page-jump hidden while drawer open')
                # gaze-tracking
                g0 = pg.evaluate("() => __YS270.gazeTracking.state()")
                e80.ok(g0['bound'] and g0['eyes'] == 2 and g0['reach'] == 10 and g0['duration'] == 320, 'gaze bound 2 eyes: %s' % g0)
                dr = rect(pg, '#drawer')
                pg.mouse.move(dr['x'] + dr['w'] - 30, dr['y'] + dr['h'] * 0.55); pg.wait_for_timeout(90)
                g1 = pg.evaluate("() => __YS270.gazeTracking.state()")
                e80.ok(g1['active'] and g1['moves'] > g0['moves'] and g1['offsets'][0]['x'] > 0 and g1['maxOffset'] <= 10.05 and abs(g1['maxOffset'] - 10) < 1.2, 'gaze pupils follow right: %s' % g1)
                pg.mouse.move(dr['x'] + 8, dr['y'] + 8); pg.wait_for_timeout(90)
                g2 = pg.evaluate("() => __YS270.gazeTracking.state()")
                e80.ok(g2['active'] and g2['offsets'][0]['x'] < 0 and g2['offsets'][0]['y'] < 0 and g2['maxOffset'] <= 10.05, 'gaze pupils follow top-left: %s' % g2)
                pg.mouse.move(180, 320); pg.wait_for_timeout(90)
                g3 = pg.evaluate("() => __YS270.gazeTracking.state()")
                e80.ok((not g3['active']) and g3['resets'] > g0['resets'] and all(abs(o['x']) < 0.01 and abs(o['y']) < 0.01 for o in g3['offsets']), 'gaze resets outside drawer: %s' % g3)
                pg.evaluate("() => { const p=document.querySelector('#drawer .ys270-pupil'); return p ? p.style.transform : ''; }")

                # crosshair-reveal：拖动吸附 / 裁切层 / Esc 取消 / 键盘
                fr = rect(pg, '.e61-pv-frame'); assert fr and fr['w'] > 120 and fr['h'] > 80, fr
                sx0, sy0 = fr['x'] + fr['w'] * 0.50, fr['y'] + fr['h'] * 0.50
                tg_x, tg_y = fr['x'] + fr['w'] * 0.78, fr['y'] + fr['h'] * 0.84
                pg.mouse.move(sx0, sy0); pg.mouse.down(); pg.wait_for_timeout(40)
                c1 = pg.evaluate("() => __YS270.crosshairReveal.state()")
                e80.ok(c1['dragging'] and c1['presses'] == 1, 'crosshair drag begins: %s' % c1)
                pg.mouse.move(tg_x, tg_y, steps=6); pg.wait_for_timeout(50)
                c2 = pg.evaluate("() => __YS270.crosshairReveal.state()")
                e80.ok(abs(c2['x'] - 78) < 2.5 and abs(c2['y'] - 84) < 2.5 and c2['dragMoves'] >= 4, 'crosshair follows pointer: %s' % c2)
                pg.mouse.up(); pg.wait_for_timeout(230)
                c3 = pg.evaluate("""() => { const s=__YS270.crosshairReveal.state(), color=document.querySelector('.ys270-ch-color');
                  return {s, clip:color.style.clipPath, comp:getComputedStyle(color).clipPath, x:color.style.getPropertyValue('--ys270-ch-x'), y:color.style.getPropertyValue('--ys270-ch-y')}; }""")
                e80.ok(c3['s']['committedX'] == 80 and c3['s']['committedY'] == 80 and c3['s']['snaps'] == 1 and c3['s']['drags'] == 1, 'crosshair snaps to 80/80: %s' % c3)
                e80.ok(re.search(r'20(?:\.0+)?%', c3['clip']) is not None and '0%' in c3['clip'] and c3['x'] == '80.00%' and c3['y'] == '80.00%', 'crosshair clip/inset 80%%: %s' % c3)
                # Esc 取消
                pg.mouse.move(fr['x'] + fr['w'] * 0.3, fr['y'] + fr['h'] * 0.3); pg.mouse.down(); pg.wait_for_timeout(30)
                pg.mouse.move(fr['x'] + fr['w'] * 0.55, fr['y'] + fr['h'] * 0.55, steps=3); pg.wait_for_timeout(40)
                pg.keyboard.press('Escape'); pg.wait_for_timeout(40); pg.mouse.up(); pg.wait_for_timeout(80)
                c4 = pg.evaluate("() => __YS270.crosshairReveal.state()")
                e80.ok((not c4['dragging']) and c4['cancels'] == 1 and c4['committedX'] == 80 and c4['committedY'] == 80 and c4['x'] == 80, 'crosshair Escape restores 80/80: %s' % c4)
                # 键盘：Enter 全图 → 左移 90/100 → Enter 回全图 → Enter 回 60/60
                pg.locator('.ys270-ch-hit').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(230)
                c5 = pg.evaluate("() => ({s:__YS270.crosshairReveal.state(), clip:document.querySelector('.ys270-ch-color').style.clipPath, aria:document.querySelector('.ys270-ch-hit').getAttribute('aria-pressed')})")
                e80.ok(c5['s']['committedX'] == 100 and c5['s']['committedY'] == 100 and c5['s']['full'] and c5['aria'] == 'true' and re.match(r'inset\(\s*(?:0(?:\.0+)?%\s*){1,4}\)$', c5['clip']) is not None, 'crosshair Enter full: %s' % c5)
                pg.keyboard.press('ArrowLeft'); pg.wait_for_timeout(60)
                c6 = pg.evaluate("() => __YS270.crosshairReveal.state()")
                e80.ok(c6['committedX'] == 90 and c6['committedY'] == 100 and (not c6['full']) and c6['keys'] == 2, 'crosshair ArrowLeft -10: %s' % c6)
                pg.keyboard.press('Enter'); pg.wait_for_timeout(60)
                e80.ok(pg.evaluate("() => __YS270.crosshairReveal.state().committedX") == 100, 'crosshair Enter restores full from partial')
                pg.keyboard.press('Enter'); pg.wait_for_timeout(230)
                c7 = pg.evaluate("() => ({s:__YS270.crosshairReveal.state(), clip:document.querySelector('.ys270-ch-color').style.clipPath})")
                e80.ok(c7['s']['committedX'] == 60 and c7['s']['committedY'] == 60 and c7['s']['toggles'] == 3 and re.search(r'40(?:\.0+)?%', c7['clip']) is not None, 'crosshair Enter resets 60/60: %s' % c7)
                # 拖回 80/80 并截图
                pg.evaluate("() => __YS270.crosshairReveal.set(80, 80)"); pg.wait_for_timeout(230)
                dr = rect(pg, '#drawer'); pg.mouse.move(dr['x'] + dr['w'] * 0.75, dr['y'] + dr['h'] * 0.55); pg.wait_for_timeout(80)
                pg.screenshot(path=str(SHOTS / '04-detail-crosshair-gaze.png'))
            check('详情抽屉：十字线揭图（灰阶/裁切/吸附/键盘）+ 图标视线追踪', t_preview_gaze)

            def t_particle_network():
                pg.locator('#drawerClose').click(); pg.wait_for_timeout(450)
                pg.evaluate("""() => { const dt=new DataTransfer(); dt.items.add(new File(['x'],'a.txt',{type:'text/plain'})); window.dispatchEvent(new DragEvent('dragenter',{bubbles:true,cancelable:true,dataTransfer:dt})); }""")
                pg.wait_for_function("() => document.querySelector('#dropzone').classList.contains('is-on') && __YS270.ensure() && __YS270.particleNetwork.state().bound", timeout=8000)
                pg.wait_for_timeout(450)
                pn = pg.evaluate("""() => { const s=__YS270.particleNetwork.state(), dz=document.querySelector('#dropzone'), el=document.querySelector('#ys270Pn'), cv=document.querySelector('#ys270PnCanvas');
                  const r=el?el.getBoundingClientRect():null, cr=cv?cv.getBoundingClientRect():null; return {s, direct:!!(el && el.parentElement===dz), framePn:!!document.querySelector('#dropzone .frame #ys270Pn'), frameFiles:!!document.querySelector('#dropzone .frame .ys266-drop-files'),
                    elRect:r?{l:r.left,r:r.right,t:r.top,b:r.bottom,w:r.width,h:r.height}:null, cvH:cr?cr.height:0, cvW:cr?cr.width:0, iw:innerWidth, ih:innerHeight}; }""")
                e80.ok(pn['s']['bound'] and pn['s']['created'] and pn['direct'] and not pn['framePn'], 'particle network mounted as direct dropzone child: %s' % pn)
                e80.ok(pn['frameFiles'], 'E166 dropzone .frame content preserved')
                e80.ok(pn['s']['count'] == 26 and pn['s']['linkDistance'] == 70 and pn['s']['speed'] == 0.7 and pn['s']['radius'] == 2.3 and pn['s']['particles'] == 26, 'particle params: %s' % pn['s'])
                e80.ok(pn['s']['canvasH'] == 200 and abs(pn['cvH'] - 200) <= 1 and pn['cvW'] > 200, 'particle canvas 200 high: %s' % pn)
                e80.ok(pn['elRect'] and pn['elRect']['l'] >= 0 and pn['elRect']['r'] <= pn['iw'] + 1 and pn['elRect']['t'] >= 0 and pn['elRect']['b'] <= pn['ih'] + 1, 'particle panel inside viewport: %s' % pn['elRect'])
                p1 = pg.evaluate("() => __YS270.particleNetwork.state()"); pg.wait_for_timeout(280)
                p2 = pg.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(p2['frames'] > p1['frames'] and p2['playing'] and p2['visible'] and p2['links'] > 0 and p2['maxLinks'] >= p2['links'], 'particle frames & links: %s' % p2)
                cvr = pg.evaluate("() => { const r=document.querySelector('#ys270PnCanvas').getBoundingClientRect(); return {x:r.left,y:r.top,w:r.width,h:r.height}; }")
                pg.mouse.move(cvr['x'] + cvr['w'] * 0.4, cvr['y'] + cvr['h'] * 0.5); pg.wait_for_timeout(110)
                p3 = pg.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(p3['pointerActive'] and p3['hoverMoves'] >= 1 and p3['pointerX'] > 10 and p3['pointerY'] > 10, 'particle pointer nudge active: %s' % p3)
                pg.mouse.move(40, 420); pg.wait_for_timeout(110)
                p4 = pg.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(not p4['pointerActive'] and p4['leaves'] >= 1, 'particle pointer leave resets: %s' % p4)
                pg.screenshot(path=str(SHOTS / '05-particle-network.png'))
                pg.locator('#ys270PnBtn').click(); pg.wait_for_timeout(160)
                pp1 = pg.evaluate("() => __YS270.particleNetwork.state()"); pg.wait_for_timeout(320)
                pp2 = pg.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(pp1['paused'] and not pp1['playing'] and pp2['frames'] == pp1['frames'] and pp1['toggles'] == 1, 'particle pause freezes: %s' % pp1)
                pg.locator('#ys270PnBtn').click(); pg.wait_for_timeout(260)
                pp3 = pg.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(not pp3['paused'] and pp3['playing'] and pp3['frames'] > pp2['frames'], 'particle resume: %s' % pp3)
                pg.evaluate("() => document.querySelector('#dropzone').classList.remove('is-on')"); pg.wait_for_timeout(350)
                p5 = pg.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(not p5['dropped'], 'dropzone hidden after test')
            check('拖放遮罩：独立粒子连线面板（26 粒子/200px 画布/指针排斥/暂停/不侵入 E166 frame）', t_particle_network)

            def t_storage():
                pg.evaluate("() => window.__E62.openStorage()")
                pg.wait_for_function("() => { __YS270.ensure(); const ext=document.querySelector('#e62StBody #ys270StorageExt'); const s=__YS270.radialProgress.state(); return ext && ext.querySelectorAll('.ys270-st-card').length===4 && s.bound && document.querySelector('.ys270-contour-canvas'); }", timeout=10000)
                pg.wait_for_timeout(700)
                st0 = pg.evaluate("""() => { const ext=document.querySelector('#e62StBody #ys270StorageExt'), cards=document.querySelector('#e62StBody .e62-st-cards');
                  return { after: !!(cards && cards.nextElementSibling===ext), inBody: ext.parentElement.id==='e62StBody', cards: ext.querySelectorAll('.ys270-st-card').length,
                    r:__YS270.radialProgress.state(), c:__YS270.animatedContours.state(), p:__YS270.radarProfile.state(), u:__YS270.unitConverter.state() }; }""")
                e80.ok(st0['inBody'] and st0['after'] and st0['cards'] == 4, 'storage ext mounted after cards: %s' % st0)
                rd = st0['r']
                e80.ok(rd['bound'] and rd['value'] == 40 and rd['size'] == 88 and rd['stroke'] == 8 and rd['ticks'] == 0 and rd['tickMs'] == 480, 'radial initial params: %s' % rd)
                e80.ok(rd['ariaNow'] == '40' and rd['dash'].startswith('251.327') and rd['offset'] == '150.796', 'radial initial arc 40%%: %s' % rd)
                e80.ok(rd['transition'] not in ('0s', '') and float(rd['transition'].replace('s', '')) >= 0.4, 'radial mount has 480ms transition: %s' % rd['transition'])
                pg.locator('#ys270Radial').click(); pg.wait_for_timeout(80)
                r1 = pg.evaluate("() => ({s:__YS270.radialProgress.state(), num:document.querySelector('#ys270RadialNum').textContent})")
                e80.ok(r1['s']['value'] == 65 and r1['s']['ticks'] == 1 and r1['s']['ariaNow'] == '65' and r1['num'] == '65%' and r1['s']['lastSource'] in ('pointer', 'click'), 'radial tap +25%% -> 65: %s' % r1)
                pg.wait_for_timeout(560)
                r2 = pg.evaluate("() => { const s=__YS270.radialProgress.state(), f=document.querySelector('#ys270RadialFill'); return {s, comp:getComputedStyle(f).strokeDashoffset}; }")
                e80.ok(abs(float(r2['comp'].replace('px', '')) - 87.965) < 2.0, 'radial arc at 65%% ~87.96px: %s' % r2['comp'])
                pg.locator('#ys270Radial').focus(); pg.keyboard.press('End'); pg.wait_for_timeout(80)
                e80.ok(pg.evaluate("() => __YS270.radialProgress.state().value") == 100, 'radial End 100')
                pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(80)
                e80.ok(pg.evaluate("() => __YS270.radialProgress.state().value") == 100, 'radial clamps at 100')
                pg.keyboard.press('Home'); pg.wait_for_timeout(80)
                e80.ok(pg.evaluate("() => __YS270.radialProgress.state().value") == 0, 'radial Home 0')
                pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(80)
                r3 = pg.evaluate("() => __YS270.radialProgress.state()")
                e80.ok(r3['value'] == 10 and r3['keys'] == 4, 'radial ArrowRight +10: %s' % r3)
                pg.evaluate("() => __YS270.radialProgress.setValue(40)"); pg.wait_for_timeout(100)

                ct = st0['c']
                e80.ok(ct['bound'] and ct['amp'] == 21 and ct['period'] == 6000 and ct['lines'] == 4 and ct['samples'] == 64 and ct['canvasH'] == 128 and ct['canvasW'] > 100, 'contours params: %s' % ct)
                pg.wait_for_timeout(320)
                ct1 = pg.evaluate("() => __YS270.animatedContours.state()")
                e80.ok(ct1['playing'] and ct1['active'] and ct1['elapsed'] > ct['elapsed'] + 100 and ct1['frames'] > ct['frames'], 'contours animates: %s -> %s' % (ct['elapsed'], ct1['elapsed']))
                pg.locator('#ys270ContourBtn').click(); pg.wait_for_timeout(140)
                cp1 = pg.evaluate("() => ({s:__YS270.animatedContours.state(), press:document.querySelector('#ys270ContourBtn').getAttribute('aria-pressed'), txt:document.querySelector('#ys270ContourState').textContent})")
                pg.wait_for_timeout(320)
                cp2 = pg.evaluate("() => __YS270.animatedContours.state()")
                e80.ok(cp1['s']['paused'] and not cp1['s']['playing'] and cp2['frames'] == cp1['s']['frames'] and abs(cp2['elapsed'] - cp1['s']['elapsed']) < 0.5 and cp1['press'] == 'true', 'contours pause freezes: %s' % cp1)
                pg.locator('#ys270ContourBtn').click(); pg.wait_for_timeout(300)
                cp3 = pg.evaluate("() => __YS270.animatedContours.state()")
                e80.ok(not cp3['paused'] and cp3['frames'] > cp2['frames'] and cp3['toggles'] == 2 and cp3['elapsed'] > cp2['elapsed'], 'contours resume: %s' % cp3)
                am = pg.evaluate("() => { __YS270.animatedContours.setAmp(30); const a=__YS270.animatedContours.state().amp; __YS270.animatedContours.setAmp(2); const b=__YS270.animatedContours.state().amp; __YS270.animatedContours.setAmp(99); const c=__YS270.animatedContours.state().amp; __YS270.animatedContours.setAmp(21); return {a,b,c}; }")
                e80.eq(am, {'a': 30, 'b': 6, 'c': 36}, 'contours amp clamps 6–36')

                rp0 = st0['p']
                e80.ok(rp0['bound'] and rp0['values'] == [80, 65, 50, 55] and rp0['prev'] == [40, 80, 70, 45] and rp0['thickness'] == 3 and rp0['duration'] == 320 and rp0['delayStep'] == 30, 'radar initial: %s' % rp0)
                e80.ok(rp0['curStrokeWidth'] == '3' and rp0['curPoints'] == '90.00,33.20 126.40,78.00 90.00,106.00 59.20,78.00' and rp0['prevPoints'] == '90.00,55.60 134.80,78.00 90.00,117.20 64.80,78.00', 'radar geometry & 3px stroke: %s / %s' % (rp0['curPoints'], rp0['prevPoints']))
                e80.ok(rp0['bars'] == ['80%', '65%', '50%', '55%'] and rp0['barVals'] == ['80%', '65%', '50%', '55%'], 'radar bars: %s' % rp0['bars'])
                labels = pg.evaluate("() => [...document.querySelectorAll('#ys270RadarBars .ys270-radar-row span:first-child')].map(s=>s.textContent)")
                e80.eq(labels, ['文档', '图片', '影音', '其他'], 'radar 4 labels')
                dash = pg.evaluate("() => { const p=document.querySelector('#ys270RadarPrev'); return getComputedStyle(p).strokeDasharray; }")
                e80.ok(dash and dash != 'none', 'radar previous dashed: %s' % dash)
                pg.locator('#ys270RadarBtn').click(); pg.wait_for_timeout(130)
                rp1 = pg.evaluate("() => __YS270.radarProfile.state()")
                e80.ok(rp1['morphing'] and rp1['target'] == [40, 80, 70, 45] and rp1['prev'] == [80, 65, 50, 55] and 40 < rp1['values'][0] < 80 and rp1['switches'] == 1, 'radar morphing mid: %s' % rp1)
                pg.wait_for_timeout(430)
                rp2 = pg.evaluate("() => __YS270.radarProfile.state()")
                e80.ok((not rp2['morphing']) and rp2['values'] == [40, 80, 70, 45] and rp2['morphs'] == 1 and rp2['prevPoints'] == rp0['curPoints'] and rp2['curPoints'] == '90.00,55.60 134.80,78.00 90.00,117.20 64.80,78.00', 'radar morph final: %s / %s' % (rp2['values'], rp2['curPoints']))
                e80.ok(rp2['bars'] == ['40%', '80%', '70%', '45%'], 'radar bars after switch: %s' % rp2['bars'])
                pg.locator('#ys270RadarBtn').focus(); pg.keyboard.press('Enter'); pg.wait_for_timeout(80)
                pg.wait_for_function("() => !__YS270.radarProfile.state().morphing", timeout=2500)
                pg.wait_for_timeout(40)
                rp3 = pg.evaluate("() => __YS270.radarProfile.state()")
                e80.ok(rp3['values'] == [80, 65, 50, 55] and rp3['switches'] == 2 and rp3['morphs'] == 2 and not rp3['morphing'], 'radar keyboard Enter switches back: %s' % rp3)

                # unit-converter：双向换算 + 4 位小数 + 240ms 后结果上浮 10px + 文案保留
                u0 = st0['u']
                e80.ok(u0['bound'] and u0['gbValue'] == '2.5' and u0['mbValue'] == '2560' and u0['lift'] == 10 and u0['duration'] == 320 and u0['pause'] == 240 and u0['precision'] == 4, 'unit initial: %s' % u0)
                pg.locator('#ys270UnitGb').fill('25.4'); pg.wait_for_timeout(40)
                u1 = pg.evaluate("() => __YS270.unitConverter.state()")
                e80.ok(u1['gbRaw'] == '25.4' and u1['mbValue'] == '26009.6' and u1['sliderValue'] == '25.4' and u1['timerPending'] and u1['liftedSide'] is None, 'unit GB input: %s' % u1)
                pg.wait_for_timeout(280)
                u2 = pg.evaluate("() => ({s:__YS270.unitConverter.state(), gbTf:getComputedStyle(document.querySelector('#ys270UnitGbWrap')).transform, mbTf:getComputedStyle(document.querySelector('#ys270UnitMbWrap')).transform})")
                e80.ok(u2['s']['liftedSide'] == 'mb' and u2['s']['mbLifted'] and not u2['s']['gbLifted'] and not u2['s']['timerPending'], 'unit lifts result MB: %s' % u2['s'])
                pg.wait_for_timeout(420)
                u2b = pg.evaluate("() => ({s:__YS270.unitConverter.state(), mbTf:getComputedStyle(document.querySelector('#ys270UnitMbWrap')).transform, mbRaw:document.querySelector('#ys270UnitMb').value})")
                m = u2b['s']['mbTransform']
                ty = pg.evaluate("(tf) => { const d=new DOMMatrix(tf==='none'?'matrix(1,0,0,1,0,0)':tf); return d.m42; }", m)
                e80.ok(abs(ty + 10) < 0.6 and u2b['mbRaw'] == '26009.6', 'unit result lifted -10px: ty=%s scene=%s' % (ty, u2b))
                pg.screenshot(path=str(SHOTS / '06-storage-ext.png'))
                pg.locator('#ys270UnitMb').fill('10240'); pg.wait_for_timeout(40)
                u3 = pg.evaluate("() => __YS270.unitConverter.state()")
                e80.ok(u3['gbValue'] == '10' and u3['mbRaw'] == '10240' and u3['mbValue'] == '10240' and u3['sliderValue'] == '10', 'unit MB input -> 10 GB: %s' % u3)
                pg.wait_for_timeout(720)
                u4 = pg.evaluate("() => { const s=__YS270.unitConverter.state(); const ty=tf=>{const d=new DOMMatrix(tf==='none'?'matrix(1,0,0,1,0,0)':tf); return d.m42;}; return {s, gbTy:ty(s.gbTransform), mbTy:ty(s.mbTransform), gbRawEl:document.querySelector('#ys270UnitGb').value, mbRawEl:document.querySelector('#ys270UnitMb').value}; }")
                e80.ok(u4['s']['liftedSide'] == 'gb' and u4['s']['gbLifted'] and not u4['s']['mbLifted'] and abs(u4['gbTy'] + 10) < 0.6 and abs(u4['mbTy']) < 0.6, 'unit lifts GB & source MB keeps raw: %s' % u4)
                e80.ok(u4['mbRawEl'] == '10240' and u4['gbRawEl'] == '10', 'unit source text preserved: %s' % u4)
                pg.locator('#ys270UnitGb').fill('1.23456789'); pg.wait_for_timeout(40)
                e80.ok(pg.evaluate("() => __YS270.unitConverter.state().mbValue") == '1264.1975', 'unit rounds to <=4 decimals: ' + pg.evaluate("() => __YS270.unitConverter.state().mbValue"))
                pg.locator('#ys270UnitGb').fill('0.00005'); pg.wait_for_timeout(30)
                e80.ok(pg.evaluate("() => __YS270.unitConverter.state().mbValue") == '0.0512', 'unit tiny value 0.0512')
                pg.locator('#ys270UnitGb').fill(''); pg.wait_for_timeout(50)
                ue = pg.evaluate("() => __YS270.unitConverter.state()")
                e80.ok(ue['gbValue'] == '' and ue['mbValue'] == '' and ue['sliderValue'] == '0' and ue['liftedSide'] is None and not ue['timerPending'] and not ue['mbLifted'] and not ue['gbLifted'], 'unit empty clears & cancels lift: %s' % ue)
                pg.locator('#ys270UnitGb').click(); pg.keyboard.type('0.3'); pg.wait_for_timeout(80)
                uk = pg.evaluate("() => __YS270.unitConverter.state()")
                e80.ok(uk['gbValue'] == '0.3' and uk['mbValue'] == '307.2', 'unit typing 0.3 -> 307.2: %s' % uk)
                pg.wait_for_timeout(280)
                pg.evaluate("""() => { const r=document.querySelector('#ys270UnitRange'); r.value='3.5'; r.dispatchEvent(new Event('input',{bubbles:true})); }"""); pg.wait_for_timeout(60)
                ur = pg.evaluate("() => __YS270.unitConverter.state()")
                e80.ok(ur['gbValue'] == '3.5' and ur['mbValue'] == '3584' and ur['sliderValue'] == '3.5' and ur['rangeInputs'] == 1, 'unit range -> 3.5GB/3584MB: %s' % ur)
                pg.wait_for_timeout(280)
                e80.ok(pg.evaluate("() => __YS270.unitConverter.state().liftedSide") == 'mb', 'unit range lift after 240ms')
            check('存储清理扩展：清理进度环/流动等高线/四维雷达/GB⇄MB 换算上浮', t_storage)

            def t_pagejump():
                if pg.evaluate("() => { const m=document.querySelector('#e62Storage'); return !!m && !m.hidden; }"):
                    pg.locator('#e62Storage [data-e62-st-close]').click(); pg.wait_for_timeout(500)
                pg.evaluate("() => { const s=document.querySelector('#scroll'); if(s) s.scrollTop=0; __YS270.ensure(); }"); pg.wait_for_timeout(500)
                pj0 = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(pj0['visible'] and pj0['rows'] >= 14 and pj0['maxScroll'] > 160 and not pj0['hidden'], 'page-jump visible on long list: %s' % {k:pj0[k] for k in ['visible','rows','maxScroll','pages','ticks']})
                e80.ok(pj0['pages'] == 12 and pj0['ticks'] == 12 and pj0['size'] == 16 and pj0['duration'] == 320 and pj0['travel'] == 36 and pj0['tilt'] == 18, 'page-jump params: %s' % pj0)
                e80.ok(pj0['markSize'] == '16px' and pj0['previewCount'] == 4 and pj0['thumbs'] == 4 and pj0['page'] == 1 and pj0['activeTick'] == 1, 'page-jump initial: %s' % pj0)
                e80.ok(abs(pj0['activeTickTopPct'] - (0.5 / 12 * 100)) < 0.05, 'tick1 top pct: %s' % pj0['activeTickTopPct'])
                ov = pg.evaluate("""() => { const el=document.querySelector('#ys270PageJump'), r=el.getBoundingClientRect(), card=document.querySelector('#ys270PjCard'), cr=card.getBoundingClientRect(), comp=getComputedStyle(el), pc=getComputedStyle(card.parentElement);
                  return {right:r.right, left:r.left, top:r.top, bottom:r.bottom, iw:innerWidth, ih:innerHeight, pe:comp.pointerEvents, ppe:pc.pointerEvents, ch:cr.height, cw:cr.width, tickPe:getComputedStyle(document.querySelector('.ys270-pj-tick')).pointerEvents}; }""")
                e80.ok(ov['left'] >= 0 and ov['right'] <= ov['iw'] and ov['top'] >= 0 and ov['bottom'] <= ov['ih'], 'page-jump panel within viewport: %s' % ov)
                e80.ok(ov['pe'] == 'none' and ov['ppe'] == 'none' and ov['tickPe'] == 'auto', 'page-jump pass-through except ticks: %s' % ov)
                e80.ok(ov['ch'] < 185 and 70 < ov['cw'] < 130, 'preview card compact (not stretched): %s' % ov)
                # 点第 6 刻度
                pg.locator('.ys270-pj-tick[data-page="6"]').click(); pg.wait_for_timeout(40)
                p1 = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(p1['page'] == 6 and p1['dir'] == 1 and p1['lastSource'] == 'tick' and p1['animState'] == 'running' and p1['animCount'] == 1, 'tick6 starts jump: %s' % {k:p1[k] for k in ['page','dir','animState','animCount','scrollTop','maxScroll']})
                e80.ok(p1['lastAnimInfo'] and p1['lastAnimInfo']['travel'] == 36 and p1['lastAnimInfo']['tilt'] == 18 and not p1['lastAnimInfo']['skipped'], 'jump keyframes +36px/+18deg: %s' % p1['lastAnimInfo'])
                e80.ok('matrix' in p1['cardTransform'] and p1['cardTransform'] != 'none', 'card animating transform: %s' % p1['cardTransform'])
                e80.ok(p1['scrollReal'] > p1['maxScroll'] * 0.4 and p1['scrollReal'] < p1['maxScroll'] * 0.5, 'scroll lands on page 6: %s/%s' % (p1['scrollReal'], p1['maxScroll']))
                e80.ok(p1['activeTick'] == 6 and abs(p1['activeTickTopPct'] - 5.5 / 12 * 100) < 0.05 and p1['inputValue'] == '6' and p1['previewCount'] == 4, 'tick6 active/input/preview: %s' % p1)
                pg.wait_for_timeout(380)
                p2 = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(p2['animState'] == 'finished' and p2['lastAnimInfo']['finished'] and p2['animCount'] == 1, 'jump finishes & keeps WAAPI fill: %s' % {k:p2[k] for k in ['animState','animCount','lastAnimInfo']})
                pg.screenshot(path=str(SHOTS / '07-page-jump.png'))
                # 反向：第 3 页
                pg.locator('.ys270-pj-tick[data-page="3"]').click(); pg.wait_for_timeout(35)
                p3 = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(p3['page'] == 3 and p3['dir'] == -1 and p3['lastAnimInfo']['travel'] == -36 and p3['lastAnimInfo']['tilt'] == -18 and p3['animState'] == 'running', 'tick3 reverse jump: %s' % {k:p3[k] for k in ['page','dir','lastAnimInfo','scrollReal']})
                e80.ok(p3['scrollReal'] < p1['scrollReal'] and p3['activeTick'] == 3, 'reverse scroll up & active tick 3')
                pg.wait_for_timeout(380)
                # 输入 15 → 钳制到 12，滚到底部
                inp = pg.locator('#ys270PjInput'); inp.fill('15'); inp.press('Enter'); pg.wait_for_timeout(40)
                p4 = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(p4['page'] == 12 and p4['inputValue'] == '12' and p4['lastSource'] == 'input' and p4['scrollReal'] >= p4['maxScroll'] - 1.5 and p4['activeTick'] == 12, 'input 15 clamps to 12 & bottom: %s' % {k:p4[k] for k in ['page','inputValue','scrollReal','maxScroll','lastSource']})
                e80.ok(p4['lastAnimInfo']['travel'] == 36 * 1 or p4['lastAnimInfo']['dir'] == 1, 'input jump moves downward')
                pg.wait_for_timeout(380)
                # 输入 0 → 钳制到 1
                inp.fill('0'); inp.press('Enter'); pg.wait_for_timeout(40)
                p5 = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(p5['page'] == 1 and p5['inputValue'] == '1' and p5['scrollReal'] <= 1, 'input 0 clamps to 1 & top: %s' % {k:p5[k] for k in ['page','inputValue','scrollReal']})
                pg.wait_for_timeout(380)
                # 输入 Esc 还原
                inp.fill('9'); inp.press('Escape'); pg.wait_for_timeout(60)
                pe = pg.evaluate("() => ({v:document.querySelector('#ys270PjInput').value, active:document.activeElement && document.activeElement.id, page:__YS270.pageJump.state().page})")
                e80.ok(pe['v'] == '1' and pe['page'] == 1 and pe['active'] != 'ys270PjInput', 'input Escape restores page & blurs: %s' % pe)
                # 键盘：聚焦刻度 2，↓ → 3，Home → 1，End → 12，↑ → 11
                pg.locator('.ys270-pj-tick[data-page="2"]').focus(); pg.keyboard.press('ArrowDown'); pg.wait_for_timeout(60)
                e80.ok(pg.evaluate("() => __YS270.pageJump.state().page") == 3, 'tick ArrowDown -> +1')
                pg.keyboard.press('Home'); pg.wait_for_timeout(60)
                e80.ok(pg.evaluate("() => __YS270.pageJump.state().page") == 1, 'tick Home -> 1')
                pg.keyboard.press('End'); pg.wait_for_timeout(60)
                pk = pg.evaluate("() => ({s:__YS270.pageJump.state(), focus:document.activeElement ? document.activeElement.dataset.page : ''})")
                e80.ok(pk['s']['page'] == 12 and pk['focus'] == '12' and pk['s']['activeTick'] == 12, 'tick End -> 12 & focus follows: %s' % pk)
                pg.keyboard.press('ArrowUp'); pg.wait_for_timeout(60)
                pk2 = pg.evaluate("() => ({s:__YS270.pageJump.state(), focus:document.activeElement ? document.activeElement.dataset.page : ''})")
                e80.ok(pk2['s']['page'] == 11 and pk2['focus'] == '11', 'tick ArrowUp -> 11: %s' % pk2)
                pg.wait_for_timeout(360)
                # 打开抽屉隐藏，关闭后恢复
                pg.evaluate("(id) => openDetail(id)", img_id)
                pg.wait_for_function("() => document.querySelector('#content').classList.contains('with-drawer') && !document.querySelector('#drawerDetail').hidden", timeout=6000); pg.wait_for_timeout(700)
                pg.evaluate("() => __YS270.pageJump.ensure()")
                hid = pg.evaluate("() => ({s:__YS270.pageJump.state(), hidden:document.querySelector('#ys270PageJump').hidden})")
                e80.ok(not hid['s']['visible'] and hid['hidden'], 'page-jump hidden with drawer open: %s' % hid)
                pg.locator('#drawerClose').click(); pg.wait_for_timeout(650)
                pg.wait_for_function("() => !document.querySelector('#content').classList.contains('with-drawer')", timeout=5000)
                pg.evaluate("() => __YS270.pageJump.ensure()"); pg.wait_for_timeout(500)
                back = pg.evaluate("() => __YS270.pageJump.state()")
                e80.ok(back['visible'] and not back['hidden'] and back['ticks'] == 12, 'page-jump returns after drawer closes: %s' % {k:back[k] for k in ['visible','hidden','page','rows']})
                pg.screenshot(path=str(SHOTS / '07b-page-jump-list.png'))
            check('主列表快速跳页：12 刻度滑动预览卡 ±36px/±18°/320ms、输入钳制、键盘、抽屉隐藏', t_pagejump)

            # ── 3. 减弱动效 ─────────────────────────────────────────
            ctxr = new_ctx(browser, reduced=True, cookie=admin); rp = ctxr.new_page(); cur_pg[0] = rp; r3 = []
            rp.on('pageerror', lambda e: r3.append('reduced pageerror: ' + str(e)))
            rp.goto(srv.base + '/', wait_until='domcontentloaded')
            rp.wait_for_function(WAIT_READY, timeout=20000); rp.wait_for_timeout(900)

            def t_reduced():
                # 星轨 / 漩涡 / 粒子网络 / 等高线：零帧静态
                sfr = rp.evaluate("() => __YS270.starfieldWarp.state()")
                e80.ok(sfr['reduced'] and not sfr['playing'] and sfr['frames'] == 0 and sfr['canvasW'] > 30, 'reduced starfield static: %s' % sfr)
                # 像素消散：瞬态落位
                rp.locator('#ys270SealBtn').click(); rp.wait_for_timeout(60)
                pd = rp.evaluate("() => { const s=__YS270.pixelDissolve.state(), t=document.querySelector('.ys270-pd-tile'); return {s, tr:getComputedStyle(t).transitionDuration, settle:document.querySelector('#ys270PdStage').classList.contains('is-settled')}; }")
                e80.ok(pd['s']['open'] and pd['settle'] and not pd['s']['timer'] and pd['s']['reduced'], 'reduced dissolve immediate open: %s' % pd)
                e80.ok(pd['tr'] in ('0s', '0s, 0s') or float(pd['tr'].split(',')[0].replace('s', '')) == 0, 'reduced dissolve no tile transition: %s' % pd['tr'])
                rp.locator('#ys270SealBtn').click(); rp.wait_for_timeout(60)
                pd2 = rp.evaluate("() => __YS270.pixelDissolve.state()")
                e80.ok(not pd2['open'] and pd2['settled'] and not pd2['timer'], 'reduced dissolve closes immediately')
                # 快速跳页：无 WAAPI，直接落位
                rp.evaluate("() => { const s=document.querySelector('#scroll'); if(s) s.scrollTop=0; __YS270.ensure(); }"); rp.wait_for_timeout(450)
                rp.locator('.ys270-pj-tick[data-page="6"]').click(); rp.wait_for_timeout(70)
                pj = rp.evaluate("() => ({s:__YS270.pageJump.state(), tf:getComputedStyle(document.querySelector('#ys270PjCard')).transform})")
                e80.ok(pj['s']['page'] == 6 and pj['s']['lastAnimInfo']['skipped'] and pj['s']['lastAnimInfo']['finished'] and pj['s']['animCount'] == 0 and pj['tf'] == 'none', 'reduced page-jump instant & no anim: %s' % pj)
                e80.ok(pj['s']['scrollReal'] > 0, 'reduced page-jump still scrolls')
                rp.evaluate("() => { const s=document.querySelector('#scroll'); if(s) s.scrollTop=0; }"); rp.wait_for_timeout(120)

                # 主题工坊：液玻按下瞬态、漩涡暂停、色相/RGB 仍可操作
                rp.locator('#themePickerBtn').click(); rp.wait_for_timeout(650)
                rp.wait_for_function("() => __YS270.ensure() && !!document.querySelector('#ys270ThemeExt')", timeout=8000)
                rp.locator('#ys270Aurora').scroll_into_view_if_needed(); rp.wait_for_timeout(280)
                vr = rp.evaluate("() => __YS270.particleVortex.state()")
                e80.ok(vr['reduced'] and not vr['playing'] and vr['frames'] == 0, 'reduced vortex static: %s' % vr)
                gb = rect(rp, '#ys270GlassBtn'); gx, gy = gb['x'] + gb['w'] / 2, gb['y'] + gb['h'] / 2
                rp.mouse.move(gx, gy); rp.mouse.down(); rp.wait_for_timeout(130)
                gl = rp.evaluate("() => ({s:__YS270.liquidGlassButton.state(), tf:getComputedStyle(document.querySelector('#ys270GlassBtn')).transform})")
                e80.ok(gl['s']['reducedPresses'] >= 1 and not gl['s']['pressing'] and gl['s']['p'] == 0 and gl['tf'] == 'none', 'reduced glass press no deform: %s' % gl)
                rp.mouse.up(); rp.wait_for_timeout(80)
                g2 = rp.evaluate("() => ({s:__YS270.liquidGlassButton.state(), applied:__YS270.themeExt.state().appliedCount})")
                e80.ok(g2['s']['clicks'] >= 1 and g2['applied'] >= 1, 'reduced glass click still applies palette: %s' % g2)
                rp.locator('#themePop .th-close').first.click(); rp.wait_for_timeout(450)

                # 帮助反馈卡：环绕文字静止、星级瞬态提交、心情瞬态、连赞无浮心
                rp.locator('#guideBtn').click(); rp.wait_for_timeout(450)
                rp.wait_for_function("() => __YS270.ensure() && !!document.querySelector('#ys270Feedback')", timeout=8000)
                rp.locator('#ys270Feedback').scroll_into_view_if_needed(); rp.wait_for_timeout(300)
                fb = rp.evaluate("() => ({top:__YS270.textOnPath.state(), star:__YS270.starRating.state(), mood:__YS270.moodSlider.state(), like:__YS270.holdToLike.state()})")
                e80.ok(fb['top']['reduced'] and fb['top']['frames'] == 0 and not fb['top']['paused'], 'reduced text-on-path static: %s' % fb['top'])
                stars = rp.locator('#ys270Stars .ys270-star'); b4 = stars.nth(3).bounding_box()
                rp.mouse.move(b4['x'] + b4['width'] * 0.75, b4['y'] + b4['height'] * 0.5); rp.wait_for_timeout(40)
                rp.mouse.down(); rp.mouse.up(); rp.wait_for_timeout(60)
                sr = rp.evaluate("() => { const s=__YS270.starRating.state(), c=getComputedStyle(document.querySelector('#ys270Stars .ys270-star-clip')); return {s, td:c.transitionDuration, bc:document.querySelector('#ys270Stars .ys270-star.is-bouncing')?true:false}; }")
                e80.ok(sr['s']['value'] == 4 and sr['s']['commits'] == 1 and not sr['bc'] and not sr['s']['bouncing'], 'reduced star commits without bounce: %s' % sr)
                e80.ok(sr['td'] in ('0s', '0s, 0s') or float(sr['td'].split(',')[0].replace('s', '')) == 0, 'reduced star no clip transition: %s' % sr['td'])
                rp.evaluate("""() => { const inp=document.querySelector('#ys270Mood'); inp.value='5'; inp.dispatchEvent(new Event('input',{bubbles:true})); }"""); rp.wait_for_timeout(60)
                md = rp.evaluate("() => __YS270.moodSlider.state()")
                e80.ok(md['value'] == 5 and md['viz'] == 5 and md['animations'] == 0 and md['mouth'].endswith('Q 44 73.00 58 53') and md['eyeRy'] == '3.40' and md['bg'] == 'rgb(99,173,156)', 'reduced mood instant: %s' % md)
                rp.evaluate("() => __YS270.holdToLike.start()"); rp.wait_for_timeout(60)
                lk1 = rp.evaluate("() => __YS270.holdToLike.state()")
                e80.ok(lk1['holding'] and lk1['count'] == 13 and lk1['incs'] == 1 and lk1['spawns'] == 1 and lk1['hearts'] == 0, 'reduced like increments no floats: %s' % lk1)
                rp.evaluate("() => __YS270.holdToLike.stop()"); rp.wait_for_timeout(40)
                lk2 = rp.evaluate("() => __YS270.holdToLike.state()")
                e80.ok(not lk2['holding'] and lk2['stops'] == 1 and lk2['count'] == 13, 'reduced like stop: %s' % lk2)
                rp.locator('#drawerClose').click(); rp.wait_for_timeout(450)

                # 详情抽屉十字线：瞬态无过渡
                rp.evaluate("(id) => openDetail(id)", img_id)
                rp.wait_for_function("() => __YS270.ensure() && __YS270.crosshairReveal.state().bound && !document.querySelector('#drawerDetail').hidden && document.querySelector('#content').classList.contains('with-drawer')", timeout=8000); rp.wait_for_timeout(500)
                ch = rp.evaluate("() => { const s=__YS270.crosshairReveal.state(), c=document.querySelector('.ys270-ch-color'); return {s, td:getComputedStyle(c).transitionDuration, imm:c.classList.contains('is-immediate')}; }")
                e80.ok(ch['s']['reduced'] and ch['td'] in ('0s', '0s, 0s') and ch['imm'], 'reduced crosshair no transition: %s' % ch)
                rp.evaluate("() => __YS270.crosshairReveal.set(100, 100)"); rp.wait_for_timeout(40)
                ch2 = rp.evaluate("() => ({s:__YS270.crosshairReveal.state(), clip:document.querySelector('.ys270-ch-color').style.clipPath})")
                e80.ok(ch2['s']['full'] and ch2['s']['committedX'] == 100 and re.match(r'inset\(\s*(?:0(?:\.0+)?%\s*){1,4}\)$', ch2['clip'] or '') is not None, 'reduced crosshair set full works: %s' % ch2)
                rp.locator('#drawerClose').click(); rp.wait_for_timeout(450)

                # 粒子连线：静态绘制无帧
                rp.evaluate("""() => { const dt=new DataTransfer(); dt.items.add(new File(['x'],'a.txt',{type:'text/plain'})); window.dispatchEvent(new DragEvent('dragenter',{bubbles:true,cancelable:true,dataTransfer:dt})); }""")
                rp.wait_for_function("() => document.querySelector('#dropzone').classList.contains('is-on') && __YS270.ensure() && __YS270.particleNetwork.state().bound", timeout=8000); rp.wait_for_timeout(350)
                pn = rp.evaluate("() => __YS270.particleNetwork.state()")
                e80.ok(pn['reduced'] and not pn['playing'] and pn['frames'] == 0 and pn['canvasH'] == 200 and pn['particles'] == 26 and pn['links'] > 0, 'reduced particle network static draw: %s' % pn)
                rp.evaluate("() => document.querySelector('#dropzone').classList.remove('is-on')"); rp.wait_for_timeout(200)

                # 存储扩展：圆环即时、等高线静态、雷达瞬时、换算无上浮位移
                rp.evaluate("() => window.__E62.openStorage()")
                rp.wait_for_function("() => { __YS270.ensure(); const s=__YS270.radialProgress.state(); return s.bound && document.querySelector('#e62StBody #ys270StorageExt'); }", timeout=10000)
                rp.wait_for_timeout(500)
                sr0 = rp.evaluate("() => ({rad:__YS270.radialProgress.state(), ct:__YS270.animatedContours.state(), rp:__YS270.radarProfile.state()})")
                e80.ok(sr0['rad']['reduced'] and sr0['rad']['value'] == 40 and sr0['rad']['transition'] in ('0s', '0s, 0s'), 'reduced radial transition 0s: %s' % sr0['rad'])
                rp.locator('#ys270Radial').click(); rp.wait_for_timeout(60)
                rd2 = rp.evaluate("() => __YS270.radialProgress.state()")
                e80.ok(rd2['value'] == 65 and rd2['transition'] in ('0s', '0s, 0s'), 'reduced radial jumps instantly: %s' % rd2)
                e80.ok(sr0['ct']['reduced'] and not sr0['ct']['playing'] and sr0['ct']['frames'] == 0 and sr0['ct']['canvasW'] > 100, 'reduced contours static: %s' % sr0['ct'])
                rp.locator('#ys270RadarBtn').click(); rp.wait_for_timeout(60)
                rp2 = rp.evaluate("() => __YS270.radarProfile.state()")
                e80.ok(rp2['reduced'] and rp2['values'] == [40, 80, 70, 45] and not rp2['morphing'] and rp2['morphs'] == 1 and rp2['bars'] == ['40%', '80%', '70%', '45%'], 'reduced radar instant: %s' % rp2)
                rp.locator('#ys270UnitGb').fill('2'); rp.wait_for_timeout(40)
                rp.wait_for_timeout(280)
                u = rp.evaluate("() => ({s:__YS270.unitConverter.state(), mbTf:getComputedStyle(document.querySelector('#ys270UnitMbWrap')).transform})")
                e80.ok(u['s']['mbValue'] == '2048' and u['s']['liftedSide'] == 'mb' and u['mbTf'] == 'none', 'reduced unit converts & no lift transform: %s' % u)
                rp.locator('#e62Storage [data-e62-st-close]').click(); rp.wait_for_timeout(450)

                # 体素：减弱动效按下 800ms 后静态爆发一次
                vb = rect(rp, '#uploadBtn'); ux, uy = vb['x'] + vb['w'] / 2, vb['y'] + vb['h'] / 2
                rp.mouse.move(ux, uy); rp.mouse.down(); rp.wait_for_timeout(880)
                v1 = rp.evaluate("() => ({s:__YS270.voxelBurst.state(), cls:document.querySelector('.ys270-voxel-canvas') ? document.querySelector('.ys270-voxel-canvas').className : ''})")
                rp.mouse.up(); rp.wait_for_timeout(1300)
                v2 = rp.evaluate("() => __YS270.voxelBurst.state()")
                e80.ok(v1['s']['reduced'] and v1['s']['bursts'] == 1 and v1['s']['staticBursts'] == 1 and v1['s']['static'] and 'is-static' in v1['cls'], 'reduced voxel static burst: %s' % v1)
                e80.ok(not v2['visible'] and not v2['triggered'], 'reduced voxel hides after duration: %s' % v2)
                e80.eq(r3, [], 'reduced zero pageerror: ' + '; '.join(r3[:4]))
                rp.screenshot(path=str(SHOTS / '09-reduced-main.png'))
            check('减弱动效：液玻/漩涡/消散/跳页/环绕文字/星级/心情/连赞/十字线/粒子/存储/体素全部瞬态静态且可用', t_reduced)
            rp.close(); ctxr.close()

            # ── 4. 手机端 ───────────────────────────────────────────
            ctxm = new_ctx(browser, w=390, h=844, mobile=True, cookie=admin); mo = ctxm.new_page(); cur_pg[0] = mo; r4 = []
            mo.on('pageerror', lambda e: r4.append('mobile pageerror: ' + str(e)))
            mo.goto(srv.base + '/', wait_until='domcontentloaded')
            mo.wait_for_function(WAIT_READY, timeout=20000); mo.wait_for_timeout(1000)

            def t_mobile():
                ov0 = mo.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:innerWidth, body:document.body.scrollWidth})")
                e80.ok(ov0['sw'] - ov0['iw'] <= 1, 'mobile main no horizontal overflow: %s' % ov0)
                pj = mo.evaluate("""() => { const s=__YS270.pageJump.state(), el=document.querySelector('#ys270PageJump'); const cs=el?getComputedStyle(el):null; return {s, display:cs?cs.display:'', hidden:el?el.hidden:true, exists:!!el}; }""")
                e80.ok((not pj['s']['visible']) and (pj['hidden'] or pj['display'] == 'none'), 'mobile page-jump suppressed on narrow screen: %s' % pj)
                mo.screenshot(path=str(SHOTS / '10-mobile-main.png'))
                # 存储扩展窄屏单列不溢出
                mo.evaluate("() => window.__E62.openStorage()")
                mo.wait_for_function("() => { __YS270.ensure(); return !!document.querySelector('#e62StBody #ys270StorageExt'); }", timeout=10000)
                mo.wait_for_timeout(600)
                sm = mo.evaluate("""() => { const ext=document.querySelector('#e62StBody #ys270StorageExt'), grid=ext.querySelector('.ys270-st-grid'), gr=grid.getBoundingClientRect();
                  const cards=[...ext.querySelectorAll('.ys270-st-card')].map(c=>{const r=c.getBoundingClientRect(); return {l:r.left,r:r.right,w:r.width};});
                  return {cols:getComputedStyle(grid).gridTemplateColumns, l:gr.left, r:gr.right, iw:innerWidth, cards, ov:document.documentElement.scrollWidth-innerWidth, modalOv: (()=>{const m=document.querySelector('#e62Storage'); return m?m.scrollWidth-m.clientWidth:0;})()}; }""")
                e80.ok(len(sm['cols'].split()) == 1, 'mobile storage grid single column: %s' % sm['cols'])
                e80.ok(all(c['l'] >= -1 and c['r'] <= sm['iw'] + 1 for c in sm['cards']) and sm['ov'] <= 1, 'mobile storage cards fit viewport: %s' % sm)
                mo.screenshot(path=str(SHOTS / '11-mobile-storage.png'))
                mo.locator('#e62Storage [data-e62-st-close]').click(); mo.wait_for_timeout(500)
                # 帮助反馈卡窄屏
                mo.evaluate("() => openHelp('guide')"); mo.wait_for_timeout(500)
                mo.wait_for_function("() => __YS270.ensure() && !!document.querySelector('#ys270Feedback')", timeout=8000)
                mo.locator('#ys270Feedback').scroll_into_view_if_needed(); mo.wait_for_timeout(350)
                fbm = mo.evaluate("""() => { const el=document.querySelector('#ys270Feedback'), r=el.getBoundingClientRect(), top=el.querySelector('.ys270-top-btn').getBoundingClientRect(), stars=el.querySelector('#ys270Stars').getBoundingClientRect();
                  return {l:r.left, r:r.right, w:r.width, iw:innerWidth, topL:top.left, topR:top.right, starsL:stars.left, starsR:stars.right, ov:document.documentElement.scrollWidth-innerWidth}; }""")
                e80.ok(fbm['l'] >= -1 and fbm['r'] <= fbm['iw'] + 1 and fbm['topL'] >= -1 and fbm['topR'] <= fbm['iw'] + 1 and fbm['starsR'] <= fbm['iw'] + 1 and fbm['ov'] <= 1, 'mobile feedback card fits narrow screen: %s' % fbm)
                mo.screenshot(path=str(SHOTS / '12-mobile-feedback.png'))
                mo.locator('#drawerClose').click(); mo.wait_for_timeout(450)
                # 主题工坊窄屏：扩展卡与玻璃按钮不横向溢出
                if mo.locator('#themePickerBtn').is_visible():
                    mo.locator('#themePickerBtn').click(); mo.wait_for_timeout(650)
                    mo.wait_for_function("() => __YS270.ensure() && !!document.querySelector('#ys270ThemeExt')", timeout=8000)
                    mo.locator('#ys270ThemeExt').scroll_into_view_if_needed(); mo.wait_for_timeout(350)
                    tm = mo.evaluate("""() => { const ext=document.querySelector('#ys270ThemeExt'), r=ext.getBoundingClientRect(), gb=ext.querySelector('#ys270GlassBtn').getBoundingClientRect(), au=ext.querySelector('#ys270Aurora').getBoundingClientRect();
                      return {l:r.left, r:r.right, w:r.width, gl:gb.left, gr:gb.right, gw:gb.width, al:au.left, ar:au.right, iw:innerWidth, popOv: (()=>{const p=document.querySelector('#themePop .es-right'); return p?p.scrollWidth-p.clientWidth:0;})()}; }""")
                    e80.ok(tm['l'] >= -1 and tm['r'] <= tm['iw'] + 1 and tm['gl'] >= -1 and tm['gr'] <= tm['iw'] + 1 and tm['al'] >= -1 and tm['ar'] <= tm['iw'] + 1, 'mobile theme ext fits viewport: %s' % tm)
                    mo.screenshot(path=str(SHOTS / '13-mobile-theme.png'))
                    close = mo.locator('#themePop .th-close').first
                    if close.count() and close.is_visible(): close.click()
                    else: mo.keyboard.press('Escape')
                    mo.wait_for_timeout(450)
                e80.eq(r4, [], 'mobile zero pageerror: ' + '; '.join(r4[:4]))
            check('手机 390×844：跳页/存储单列/反馈卡/主题扩展不溢出且可操作', t_mobile)
            mo.close(); ctxm.close()

            e80.eq(errors, [], 'zero console/page errors: ' + '; '.join(errors[:5]))
            e80.eq(external, [], 'zero external requests: ' + '; '.join(external[:5]))
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE170 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
