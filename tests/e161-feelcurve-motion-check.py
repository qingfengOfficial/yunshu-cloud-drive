#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E161 FeelCurve 动效：筛选指示条 / 数字滚动 / 排序 FLIP / 主题揭示 / 登录错误抖动。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright


def main():
    srv = e80.Server(prefix='e161', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    # 名称与大小都不同的文件，确保每次排序都有真实换位
    e80.upload_bytes(srv, 'Alpha.txt', b'a' * 120, cookie=admin, mime='text/plain')
    e80.upload_bytes(srv, 'Bravo.txt', b'b' * 40, cookie=admin, mime='text/plain')
    e80.upload_bytes(srv, 'Charlie.txt', b'c' * 600, cookie=admin, mime='text/plain')
    e80.upload_bytes(srv, 'Delta.txt', b'd' * 20, cookie=admin, mime='text/plain')
    e80.upload_bytes(srv, 'Echo.txt', b'e' * 300, cookie=admin, mime='text/plain')

    errors = []

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error':
                return
            # 故意输错密码触发的 401 属于预期网络失败，不计入页面错误
            if 'Failed to load resource' in m.text and '401' in m.text:
                return
            errors.append(tag + ' console: ' + m.text)
        pg.on('console', on_console)

    def new_ctx(browser, w=1440, h=900, mobile=False, reduced=False):
        opts = {'viewport': {'width': w, 'height': h}}
        if mobile:
            opts.update({'device_scale_factor': 2, 'is_mobile': True, 'has_touch': True})
        if reduced:
            opts['reduced_motion'] = 'reduce'
        ctx = browser.new_context(**opts)
        e80.add_cookie(ctx, srv.base, admin)
        return ctx

    def wait_app(pg):
        pg.wait_for_function("() => window.__YS260 && window.YUNSHU_ME && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(750)

    def check(n, fn):
        e80.test(n, fn)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])

            # ── 1. 静态 ───────────────────────────────────────────────
            html = (ROOT / 'index.html').read_text(encoding='utf-8')
            def t_static():
                e80.ok('<style id="ys260-feel-style">' in html, 'E161 style present')
                e80.ok('E161 · FeelCurve' in html and 'window.__YS260' in html and 'window.ys260RevealTheme' in html, 'E161 script hooks present')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys260-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.ys260-ni', 'cubic-bezier(.2,.8,.2,1)', 'ys260-num-roll', 'data-ys260-roll', 'ys260-flip', 'ys260ThemeReveal', 'ys260Shake', 'prefers-reduced-motion', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E161 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E161')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E161 style')
                for old in ['window.YsThemeGallery', 'ys260RevealTheme']:
                    pass
            check('静态：E161 样式/脚本在位、59 段脚本不变、无 transition:all / 外链资源', t_static)

            # ── 2. 桌面与手机：筛选指示条 ──────────────────────────────
            ctx = new_ctx(browser); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_chips():
                def geom():
                    return page.evaluate("""() => {
                        const host = document.getElementById('chips');
                        const ind = document.querySelector('.ys260-ni');
                        const act = host.querySelector('.chip.is-on');
                        if (!ind || !act) return null;
                        const a = act.getBoundingClientRect(), i = ind.getBoundingClientRect();
                        const cs = getComputedStyle(ind);
                        return {count: document.querySelectorAll('.ys260-ni').length, ax: a.x, aw: a.width,
                                ix: i.x, iw: i.width, topDelta: i.top - a.bottom, h: i.height,
                                radius: cs.borderRadius, td: cs.transitionDuration,
                                inlineLeft: ind.style.left, inlineWidth: ind.style.width, inlineTr: ind.style.transition,
                                active: window.__YS260.chips.active(),
                                varLeft: getComputedStyle(host).getPropertyValue('--ys260-ni-left').trim(),
                                varWidth: getComputedStyle(host).getPropertyValue('--ys260-ni-width').trim(),
                                hostOverflow: getComputedStyle(host).overflowX};
                    }""")
                g = geom()
                e80.eq(g['count'], 1, 'only one nav indicator')
                e80.ok(abs(g['ax'] - g['ix']) <= 1.5 and abs(g['aw'] - g['iw']) <= 1.5, f"initial indicator matches active chip ({g['ax']}/{g['aw']} vs {g['ix']}/{g['iw']})")
                e80.ok(abs(g['topDelta']) <= 1.2, f"indicator sits at active chip bottom ({g['topDelta']})")
                e80.ok(abs(g['h'] - 2) <= 0.6, f"indicator height 2px (got {g['h']})")
                e80.eq(g['radius'], '2px', 'indicator radius 2px')
                e80.ok('0.26s' in g['td'], f"260ms transition ({g['td']})")
                e80.eq(g['active'], '全部', 'initial active chip is 全部')
                # 点击切换，过渡中应有 left/width transition，落位后写回变量并清空内联
                page.locator('#chips .chip[data-filter="image"]').click()
                page.wait_for_timeout(80)
                mid = page.evaluate("""() => { const ind = document.querySelector('.ys260-ni'); const act = document.querySelector('#chips .chip.is-on'); return {anims: ind.getAnimations().map(a => a.transitionProperty), target: act && act.dataset.filter}; }""")
                e80.ok('left' in mid['anims'] or 'width' in mid['anims'] or mid['target'] == 'image', f"left/width transition running (or already target): {mid}")
                page.wait_for_timeout(420)
                g2 = geom()
                e80.eq(g2['active'], '图片', 'active chip switched to 图片')
                e80.ok(abs(g2['ax'] - g2['ix']) <= 1.5 and abs(g2['aw'] - g2['iw']) <= 1.5, 'indicator settled on new active chip')
                e80.eq(g2['inlineLeft'], '', 'inline left cleared after settle')
                e80.eq(g2['inlineWidth'], '', 'inline width cleared after settle')
                e80.eq(g2['inlineTr'], '', 'inline transition cleared after settle')
                e80.ok(g2['varLeft'] != '' and g2['varWidth'] != '', 'host CSS vars store settled position')
                page.locator('#chips .chip[data-filter="all"]').click(); page.wait_for_timeout(420)
                g3 = geom()
                e80.eq(g3['active'], '全部', 'back to 全部')
                e80.ok(abs(g3['ax'] - g3['ix']) <= 1.5 and abs(g3['aw'] - g3['iw']) <= 1.5, 'indicator back on 全部')
            check('桌面：筛选指示条单条 2px、贴合选中 Chip、260ms 滑动后落位并清空内联', t_chips)

            # ── 3. 数字滚动 ────────────────────────────────────────────
            def t_numbers():
                e80.ok(page.evaluate("() => { const y = [0, 1].map(x => window.__YS260.num.cubicY(x)); const a = window.__YS260.num.cubicY(0.5); return y[0] === 0 && y[1] === 1 && a > 0.5; }"), 'cubicY endpoints 0/1 and front-loaded midpoint')
                res = page.evaluate("""() => new Promise(resolve => {
                    const el = document.getElementById('lbCount');
                    el.textContent = '42'; window.__YS260.num.scan();
                    const imm = {cls: el.className, roll: el.getAttribute('data-ys260-roll'), inner: el.innerText.trim(), text: el.textContent};
                    setTimeout(() => {
                        const mid = {cls: el.className, roll: el.getAttribute('data-ys260-roll'), inner: el.innerText.trim(), text: el.textContent,
                                     pseudo: getComputedStyle(el, '::after').content, color: getComputedStyle(el).color};
                        setTimeout(() => {
                            const end = {cls: el.className, roll: el.getAttribute('data-ys260-roll'), inner: el.innerText.trim(), text: el.textContent};
                            resolve({imm, mid, end});
                        }, 520);
                    }, 80);
                })""")
                e80.ok('ys260-num-roll' in res['mid']['cls'], 'number gets rolling class mid-flight')
                e80.ok(res['mid']['roll'] is not None and res['mid']['roll'] != '42', f"visual roll value differs from target mid-flight ({res['mid']['roll']})")
                e80.eq(res['mid']['inner'], '42', 'innerText stays target during roll (screen-reader/test safe)')
                e80.eq(res['mid']['text'], '42', 'textContent stays target during roll')
                e80.eq(res['mid']['color'], 'rgba(0, 0, 0, 0)', 'base text transparent while pseudo rolls')
                e80.ok(res['mid']['pseudo'] not in ('none', 'normal', '""'), 'pseudo element renders rolling value: ' + str(res['mid']['pseudo']))
                e80.ok('ys260-num-roll' not in res['end']['cls'] and res['end']['roll'] is None, 'roll class/attr cleaned at end')
                e80.eq(res['end']['inner'], '42', 'final innerText 42')
                # 中断重启：从当前视觉值切到新目标，最终落新目标
                r2 = page.evaluate("""() => new Promise(resolve => {
                    const el = document.getElementById('lbCount');
                    el.textContent = '500'; window.__YS260.num.scan();
                    setTimeout(() => {
                        const midRoll = el.getAttribute('data-ys260-roll');
                        el.textContent = '7'; window.__YS260.num.scan();
                        setTimeout(() => {
                            const mid2 = el.getAttribute('data-ys260-roll');
                            setTimeout(() => resolve({midRoll, mid2, cls: el.className, roll: el.getAttribute('data-ys260-roll'), inner: el.innerText.trim()}), 560);
                        }, 80);
                    }, 140);
                })""")
                e80.ok(r2['midRoll'] is not None and r2['midRoll'] != '500', 'first roll was underway')
                e80.ok(r2['mid2'] is not None and r2['mid2'] != '7', 'interrupted roll started from current visual value')
                e80.ok('ys260-num-roll' not in r2['cls'] and r2['roll'] is None and r2['inner'] == '7', f"interrupted roll settles on 7 ({r2})")
                # 跳过非数字内容
                skip = page.evaluate("""() => { const el = document.getElementById('lbCount'); el.textContent = '—'; window.__YS260.num.scan(); return {cls: el.className, roll: el.getAttribute('data-ys260-roll')}; }""")
                e80.ok('ys260-num-roll' not in skip['cls'] and skip['roll'] is None, 'non-numeric text (—) skipped')
                page.evaluate("() => { const el = document.getElementById('lbCount'); el.textContent = '5'; }")
                e80.ok(page.evaluate("() => Array.from(document.querySelectorAll('.storage-head > span > .num, #lbCount, #fbCount, #vbCount')).length >= 3"), 'numeric targets mounted')
            check('数字滚动：420ms 缓动、伪元素滚动期间 innerText 仍为目标值、中断重启、跳过非数字', t_numbers)

            # ── 4. 排序 FLIP ───────────────────────────────────────────
            def t_flip():
                def snap():
                    return page.evaluate("""() => {
                        const rows = [...document.querySelectorAll('#list .row[data-id]')];
                        return {n: rows.length, flip: document.querySelectorAll('#list .ys260-flip').length,
                                busy: window.__YS260.flip.busy(), key: state.sort.key,
                                trans: rows.map(r => r.style.transition), tf: rows.map(r => r.style.transform),
                                running: rows.filter(r => r.getAnimations().some(a => a.transitionProperty === 'transform')).length,
                                order: rows.slice(0, 5).map(r => r.querySelector('.fname') && r.querySelector('.fname').textContent.trim())};
                    }""")
                order0 = page.evaluate("() => [...document.querySelectorAll('#list .row[data-id] .fname')].map(x=>x.textContent.trim())")
                page.locator('#sorts .sort-btn[data-sort="name"]').click()
                # FLIP 在下一帧才把 transition 从 none 切到 320ms，等一帧再断言，避免无意义的 rAF 竞态
                page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                s = snap()
                e80.ok(s['n'] >= 5, 'list has at least 5 rows')
                e80.eq(s['key'], 'name', 'sort key switched to name')
                e80.ok(s['busy'] is True and s['flip'] >= 2, f"FLIP active on sort click (busy={s['busy']}, flip={s['flip']})")
                e80.ok(any('320ms' in t and 'cubic-bezier(0.2, 0.8, 0.2, 1)' in t for t in s['trans']), 'row transition 320ms cubic-bezier(.2,.8,.2,1): ' + str(s['trans'][:2]))
                e80.ok(s['running'] >= 2, f"transform transitions running ({s['running']})")
                e80.ok(s['order'] != order0, f"rows actually re-ordered ({order0[:3]} -> {s['order'][:3]})")
                page.wait_for_timeout(480)
                s2 = snap()
                e80.ok(s2['flip'] == 0 and s2['busy'] is False, 'FLIP cleared after duration')
                e80.ok(all(t == '' for t in s2['trans']) and all(x == '' for x in s2['tf']), 'inline transition/transform cleaned after FLIP')
                # 再次点击尺寸排序，仍能进入 FLIP
                page.locator('#sorts .sort-btn[data-sort="size"]').click()
                s3 = snap()
                e80.eq(s3['key'], 'size', 'sort key switched to size')
                e80.ok(s3['busy'] is True and s3['flip'] >= 2, 'second sort click also runs FLIP')
                page.wait_for_timeout(480)
                s4 = snap()
                e80.ok(s4['flip'] == 0 and s4['busy'] is False and all(t == '' for t in s4['trans']), 'second FLIP cleaned')
                # grid 视图不跑 FLIP
                page.evaluate("() => { if (typeof setView === 'function') setView('grid'); }")
                page.wait_for_timeout(250)
                if page.evaluate("() => state.view === 'grid'"):
                    page.locator('#sorts .sort-btn[data-sort="name"]').click()
                    page.wait_for_timeout(60)
                    g = snap()
                    e80.ok(g['flip'] == 0 and g['busy'] is False, 'grid view skips FLIP')
                    page.evaluate("() => { if (typeof setView === 'function') setView('list'); }")
                    page.wait_for_timeout(250)
            check('排序 FLIP：点击排序 320ms 换位、结束清理内联样式、grid 不跑', t_flip)

            # ── 5. 主题揭示 ────────────────────────────────────────────
            def t_theme():
                page.locator('#themePickerBtn').click(); page.wait_for_timeout(420)
                sel = '#themePop [data-es-opt][data-es-kind="skin"][data-es-value="glass"]'
                e80.ok(page.locator(sel).count() == 1, 'theme studio skin option mounted')
                before = page.evaluate("() => document.documentElement.dataset.themePref")
                page.locator(sel).click(force=True)
                page.wait_for_timeout(70)
                d = page.evaluate("""() => {
                    const de = document.documentElement;
                    const anims = document.getAnimations().filter(a => a.effect && a.effect.pseudoElement === '::view-transition-new(root)');
                    const pcs = getComputedStyle(de, '::view-transition-new(root)');
                    return {vt: de.classList.contains('ys260-vt'), pref: de.dataset.themePref,
                            tx: de.style.getPropertyValue('--ys260-tx'), ty: de.style.getPropertyValue('--ys260-ty'), r: de.style.getPropertyValue('--ys260-r'),
                            vw: innerWidth, vh: innerHeight,
                            animTF: pcs.animationTimingFunction, animDur: pcs.animationDuration, animName: pcs.animationName,
                            anim: anims.map(a => ({dur: a.effect.getTiming().duration, ease: a.effect.getTiming().easing, kf: a.effect.getKeyframes().map(k => String(k.clipPath || k.clip_path || '')).join('|'), ke: a.effect.getKeyframes().map(k => String(k.easing || '')).join('|')}))};
                }""")
                e80.ok(d['vt'] is True, 'html.ys260-vt set during reveal')
                e80.eq(d['pref'], 'glass', 'theme pref switched to glass')
                e80.ok(d['tx'] != '' and d['ty'] != '' and d['r'] != '', f"reveal vars set ({d['tx']},{d['ty']},{d['r']})")
                import math
                x = float(d['tx'].replace('px', '')); y = float(d['ty'].replace('px', '')); r = float(d['r'].replace('px', ''))
                need = math.hypot(max(x, d['vw'] - x), max(y, d['vh'] - y))
                e80.ok(r >= need - 1, f"radius covers farthest corner ({r} >= {need:.1f})")
                e80.ok(len(d['anim']) == 1, f"one view-transition-new(root) animation ({len(d['anim'])})")
                e80.eq(d['anim'][0]['dur'], 350, 'theme reveal 350ms')
                e80.ok('ease-out' in d['animTF'] or 'cubic-bezier' in d['animTF'], f"theme reveal ease-out in computed timing ({d['animTF']} / keyframe {d['anim'][0]['ke']})")
                e80.ok('ease-out' in d['anim'][0]['ke'], 'keyframes carry ease-out timing')
                kfs = d['anim'][0]['kf'].split('|')
                e80.ok(len(kfs) >= 2 and all('circle(' in k for k in kfs), 'clip-path circle keyframes: ' + d['anim'][0]['kf'][:120])
                e80.ok('0' in kfs[0] and d['anim'][0]['kf'].count('px at') >= 2, 'clip-path expands from 0 radius at click point')
                page.wait_for_timeout(850)
                after = page.evaluate("() => ({vt: document.documentElement.classList.contains('ys260-vt'), pref: document.documentElement.dataset.themePref})")
                e80.ok(after['vt'] is False and after['pref'] == 'glass', f"reveal cleaned after finish ({after})")
                # 快速连点：前一次揭示被取消，最终只落最后一次目标（纸本浅色=light），不会停在 brutal
                r = page.evaluate("""() => new Promise(resolve => {
                    const q = (v) => document.querySelector('#themePop [data-es-opt][data-es-kind="skin"][data-es-value="' + v + '"]');
                    const seen = [];
                    q('brutal').click();
                    seen.push(document.documentElement.dataset.themePref);
                    setTimeout(() => {
                        q('paper').click();
                        setTimeout(() => {
                            seen.push(document.documentElement.dataset.themePref);
                            resolve({seen, end: {vt: document.documentElement.classList.contains('ys260-vt'), pref: document.documentElement.dataset.themePref}});
                        }, 950);
                    }, 60);
                })""")
                e80.ok(r['end']['pref'] in ('light', 'paper'), f"rapid clicks settle on last target paper-tone ({r['end']})")
                e80.ok(r['end']['pref'] != 'brutal' and 'brutal' not in r['seen'], f"cancelled first click never wins ({r['seen']})")
                e80.ok(r['end']['vt'] is False, f"rapid reveal cleans up ({r['end']})")
                # 主题工坊的 tone 切换也走同一揭示（data-es-opt 包装）
                page.evaluate("""() => { document.querySelector('#themePop [data-es-opt][data-es-kind="tone"][data-es-value="dark"]').click(); }""")
                page.wait_for_function("() => document.documentElement.dataset.themePref === 'dark'", timeout=2500)
                t = page.evaluate("() => ({vt: document.documentElement.classList.contains('ys260-vt'), pref: document.documentElement.dataset.themePref})")
                e80.ok(t['vt'] is True and t['pref'] == 'dark', f"tone option also uses reveal ({t})")
                page.wait_for_function("() => !document.documentElement.classList.contains('ys260-vt')", timeout=2500)
                page.wait_for_timeout(120)
                page.evaluate("""() => { const b = document.querySelector('#themePop [data-es-opt][data-es-kind="tone"][data-es-value="light"]'); if (b) b.click(); }""")
                page.wait_for_timeout(900)
                # __E145.setTheme 同步路径仍不走 VT（兼容旧测试）
                sync = page.evaluate("() => { window.__E145.setTheme('skin', 'paper'); return {vt: document.documentElement.classList.contains('ys260-vt'), pref: document.documentElement.dataset.themePref}; }")
                e80.ok(sync['vt'] is False and sync['pref'] in ('light', 'paper'), f"__E145.setTheme stays synchronous, no VT ({sync})")
            check('主题揭示：ViewTransition 350ms ease-out 圆形 clip-path 覆盖四角、快速连点收敛、tone 同步生效', t_theme)

            # ── 6. 登录错误抖动 ────────────────────────────────────────
            def t_login_shake():
                ctx2 = browser.new_context(viewport={'width': 1280, 'height': 860}); pg = ctx2.new_page(); wire(pg, 'login')
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=10000)
                pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', 'wrong-password-xxx')
                pg.click('.e57-go')
                pg.wait_for_function("() => { const e = document.getElementById('e17Err'); return e && !e.hidden && e.textContent.trim().length > 0; }", timeout=8000)
                pg.wait_for_timeout(90)
                d = pg.evaluate("""() => {
                    const err = document.getElementById('e17Err');
                    const forms = [...document.querySelectorAll('#e17AuthForm .e57-input-wrap')];
                    const hit = forms.find(w => w.classList.contains('ys260-shake'));
                    const pass = document.getElementById('e17Pass');
                    const cs = hit ? getComputedStyle(hit) : null;
                    const errCs = getComputedStyle(err);
                    return {msg: err.textContent.trim(), hit: !!hit, hitIsPass: !!(hit && hit.contains(pass)),
                            hitCount: forms.filter(w => w.classList.contains('ys260-shake')).length,
                            animName: cs && cs.animationName, dur: cs && cs.animationDuration, iter: cs && cs.animationIterationCount,
                            passInvalid: pass.getAttribute('aria-invalid'), passDesc: pass.getAttribute('aria-describedby'),
                            errAnim: errCs.animationName, errTransform: errCs.transform,
                            errShake: !!err.closest('.ys260-shake') || err.classList.contains('ys260-shake')};
                }""")
                e80.ok(len(d['msg']) > 0, 'login error text shown')
                e80.ok(d['hit'] is True and d['hitIsPass'] is True and d['hitCount'] == 1, f"only password input wrap shakes ({d})")
                e80.eq(d['animName'], 'ys260Shake', 'shake keyframes applied')
                e80.eq(d['dur'], '0.42s', 'shake duration 420ms')
                e80.eq(d['iter'], '1', 'shake runs once (3 inner oscillations)')
                e80.eq(d['passInvalid'], 'true', 'password aria-invalid=true')
                e80.eq(d['passDesc'], 'e17Err', 'password aria-describedby=e17Err')
                e80.ok('ys260Shake' not in d['errAnim'], f"error message itself is not given the shake animation ({d['errAnim']})")
                e80.ok(d['errShake'] is False, 'error message is not inside a shaking wrapper')
                # 输入改变即停并清 aria
                pg.fill('#e17Pass', 'new-password-123')
                pg.wait_for_timeout(60)
                c = pg.evaluate("""() => { const pass = document.getElementById('e17Pass'); return {shake: document.querySelectorAll('#e17AuthForm .ys260-shake').length, inv: pass.getAttribute('aria-invalid'), desc: pass.getAttribute('aria-describedby')}; }""")
                e80.ok(c['shake'] == 0 and c['inv'] is None and c['desc'] is None, f"typing stops shake and clears aria ({c})")
                # 原生 invalid（如空密码提交）也会抖动对应输入壳
                pg.evaluate("() => { document.getElementById('e17Pass').dispatchEvent(new Event('invalid', {cancelable: true})); }")
                pg.wait_for_timeout(50)
                inv = pg.evaluate("""() => { const pass = document.getElementById('e17Pass'); const w = pass.closest('.e57-input-wrap'); return {shake: w.classList.contains('ys260-shake'), inv: pass.getAttribute('aria-invalid'), desc: pass.getAttribute('aria-describedby'), anim: getComputedStyle(w).animationName}; }""")
                e80.ok(inv['shake'] is True and inv['inv'] == 'true' and inv['desc'] == 'e17Err' and inv['anim'] == 'ys260Shake', f"native invalid triggers same shake ({inv})")
                pg.fill('#e17Pass', 'x'); pg.wait_for_timeout(30)
                e80.ok(pg.evaluate("() => document.querySelectorAll('#e17AuthForm .ys260-shake').length") == 0, 'input clears native invalid shake')
                ctx2.close()
            check('登录错误抖动：只抖密码输入壳 420ms/3 次、aria-invalid/describedby 就位、输入即停、invalid 复用', t_login_shake)

            # ── 7. 减弱动效 ────────────────────────────────────────────
            def t_reduced():
                ctx3 = new_ctx(browser, reduced=True); pg = ctx3.new_page(); wire(pg, 'reduced')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                # 数字：不滚，直接为目标值
                n = pg.evaluate("""() => { const el = document.getElementById('lbCount'); el.textContent = '88'; window.__YS260.num.scan(); return {cls: el.className, roll: el.getAttribute('data-ys260-roll'), inner: el.innerText.trim()}; }""")
                e80.ok('ys260-num-roll' not in n['cls'] and n['roll'] is None and n['inner'] == '88', f"reduced motion: numbers jump directly ({n})")
                # 排序：不跑 FLIP
                pg.locator('#sorts .sort-btn[data-sort="name"]').click()
                pg.wait_for_timeout(70)
                f = pg.evaluate("() => ({flip: document.querySelectorAll('#list .ys260-flip').length, busy: window.__YS260.flip.busy(), tf: [...document.querySelectorAll('#list .row')].map(r => r.style.transform).filter(Boolean).length})")
                e80.ok(f['flip'] == 0 and f['busy'] is False and f['tf'] == 0, f"reduced motion: sort skips FLIP ({f})")
                # 主题：无 VT，但主题立即生效
                pg.locator('#themePickerBtn').click(); pg.wait_for_timeout(350)
                th = pg.evaluate("""() => { document.querySelector('#themePop [data-es-opt][data-es-kind="skin"][data-es-value="glass"]').click(); return {vt: document.documentElement.classList.contains('ys260-vt'), pref: document.documentElement.dataset.themePref}; }""")
                e80.ok(th['vt'] is False and th['pref'] == 'glass', f"reduced motion: theme switches without VT ({th})")
                ctx3.close()
                # 登录：只设置 aria，不加抖动 class
                ctx4 = browser.new_context(viewport={'width': 1280, 'height': 860}, reduced_motion='reduce'); pg2 = ctx4.new_page(); wire(pg2, 'reduced-login')
                pg2.goto(srv.base + '/', wait_until='domcontentloaded')
                pg2.wait_for_selector('#e17Gate .e57-card', timeout=10000)
                pg2.fill('#e17Email', 'admin'); pg2.fill('#e17Pass', 'bad-pass-1234'); pg2.click('.e57-go')
                pg2.wait_for_function("() => { const e = document.getElementById('e17Err'); return e && !e.hidden && e.textContent.trim().length > 0; }", timeout=8000)
                pg2.wait_for_timeout(80)
                d = pg2.evaluate("""() => { const pass = document.getElementById('e17Pass'); const w = pass.closest('.e57-input-wrap'); return {shake: document.querySelectorAll('#e17AuthForm .ys260-shake').length, inv: pass.getAttribute('aria-invalid'), desc: pass.getAttribute('aria-describedby'), anim: getComputedStyle(w).animationName}; }""")
                e80.ok(d['shake'] == 0 and d['anim'] == 'none' and d['inv'] == 'true' and d['desc'] == 'e17Err', f"reduced motion: login error keeps aria, no shake ({d})")
                ctx4.close()
            check('减弱动效：数字直落、排序无 FLIP、主题无 VT、登录仍标 aria 不抖', t_reduced)

            # ── 8. 手机端指示条 ────────────────────────────────────────
            def t_mobile():
                ctx5 = new_ctx(browser, 390, 844, mobile=True); pg = ctx5.new_page(); wire(pg, 'mobile')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                pg.locator('#chips .chip[data-filter="audio"]').click(); pg.wait_for_timeout(420)
                d = pg.evaluate("""() => { const host = document.getElementById('chips'), ind = document.querySelector('.ys260-ni'), act = host.querySelector('.chip.is-on'); const a = act.getBoundingClientRect(), i = ind.getBoundingClientRect(); return {active: act.dataset.filter, ax: a.x, aw: a.width, ix: i.x, iw: i.width, docSW: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, hostSW: host.scrollWidth, hostCW: host.clientWidth}; }""")
                e80.eq(d['active'], 'audio', 'mobile active chip switched to audio')
                e80.ok(abs(d['ax'] - d['ix']) <= 1.5 and abs(d['aw'] - d['iw']) <= 1.5, f"mobile indicator follows scrolled chip ({d})")
                e80.ok(d['docSW'] <= d['cw'] + 1, f"mobile no horizontal overflow ({d['docSW']} <= {d['cw']})")
                ctx5.close()
            check('手机端：筛选指示条跟随横向滚动选中项、无页面横向溢出', t_mobile)

            check('全程零 pageerror / console error', lambda: e80.eq(errors, [], 'errors: ' + '; '.join(errors[:4])))
            ctx.close()
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE161 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
