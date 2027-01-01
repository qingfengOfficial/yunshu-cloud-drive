#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E163 FeelCurve 动效：骨架扫光 skeleton-shimmer / 通知列表错落入场 stagger-list /
详情抽屉阅读进度线 scroll-progress-line / 顶栏图标弹性提示 spring-tooltip。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright

FILES = [('One.txt', b'a' * 100), ('Two.txt', b'b' * 200), ('Three.txt', b'c' * 300), ('Four.txt', b'd' * 400), ('Five.txt', b'e' * 500)]


def main():
    srv = e80.Server(prefix='e163', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for n, c in FILES:
        e80.upload_bytes(srv, n, c, cookie=admin, mime='text/plain')
    errors = []

    def wire(pg, tag):
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        def on_console(m):
            if m.type != 'error':
                return
            if 'Failed to load resource' in m.text and ('401' in m.text or '404' in m.text):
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
        pg.wait_for_function("() => window.__YS263 && window.YUNSHU_ME && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(760)

    def inject_skel(pg):
        pg.evaluate("""() => {
            ['ys263TestSk','ys263TestE13','ys263TestE12'].forEach(id => { const o = document.getElementById(id); if (o) o.remove(); });
            const box = document.createElement('div'); box.className = 'sk-list'; box.id = 'ys263TestSk';
            box.innerHTML = '<div class="sk-row"><span class="sk sk-box"></span><span class="sk sk-name"></span><span class="sk sk-meta"></span><span class="sk sk-date"></span><span class="sk sk-size"></span></div>'.repeat(3);
            document.body.appendChild(box);
            const e13 = document.createElement('div'); e13.className = 'e13-skel'; e13.id = 'ys263TestE13';
            e13.innerHTML = '<div class="e13-skel-row"><i class="sk-icon"></i><i class="sk-name"></i><i class="sk-meta"></i></div>'.repeat(2);
            document.body.appendChild(e13);
            const e12 = document.createElement('div'); e12.id = 'ys263TestE12';
            e12.innerHTML = '<div class="e12-skel-row"><i class="sk-name"></i><i class="sk-meta"></i></div>'.repeat(2);
            document.body.appendChild(e12);
        }""")
        pg.wait_for_timeout(150)

    def cleanup_skel(pg):
        pg.evaluate("() => { ['ys263TestSk','ys263TestE13','ys263TestE12'].forEach(id => { const e = document.getElementById(id); if (e) e.remove(); }); }")

    def open_notif(pg):
        pg.evaluate("() => document.getElementById('e66NotifBtn').click()")
        pg.wait_for_function("() => { const p = document.getElementById('e66NotifPanel'), l = document.getElementById('e66NpList'); return p && !p.hidden && l; }", timeout=6000)
        pg.wait_for_function("() => window.__YS263.stagger.ready()", timeout=4000)
        pg.wait_for_timeout(420)  # 等首次 refreshNotifications 的异步重渲染落地，避免覆盖测试注入项

    def close_notif(pg):
        pg.evaluate("() => document.getElementById('e66NotifBtn').click()")
        pg.wait_for_function("() => document.getElementById('e66NotifPanel').hidden", timeout=4000)
        pg.wait_for_timeout(120)

    def fill_notif(pg, ids):
        pg.evaluate("""(ids) => {
            const list = document.getElementById('e66NpList');
            list.innerHTML = '';
            ids.forEach(id => { const b = document.createElement('button'); b.type = 'button'; b.className = 'e66-np-item'; b.dataset.e66n = id; b.textContent = '通知 ' + id; list.appendChild(b); });
        }""", ids)

    def open_detail(pg):
        fid = pg.evaluate("() => document.querySelector('#list .row[data-id]').dataset.id")
        pg.evaluate("(id) => openDetail(id)", fid)
        pg.wait_for_function("() => { const b = document.querySelector('#drawer .ys263-spl'); const d = document.getElementById('drawer'); return b && d && d.offsetWidth > 0; }", timeout=8000)
        pg.wait_for_timeout(520)

    def close_detail(pg):
        pg.keyboard.press('Escape'); pg.wait_for_timeout(450)

    def check(n, fn):
        e80.test(n, fn)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态 ───────────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys263-feel-style">' in html, 'E163 style present')
                e80.ok('E163 · FeelCurve' in html and 'window.__YS263' in html, 'E163 script hooks present')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys263-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['.e66-np-item.ys263-stagger{', '@keyframes ys263-sk-sweep', '1400ms linear infinite both', 'background-size: 200% 100%', 'rgba(9, 11, 16, .09)', 'rgba(255, 255, 255, .16)', 'rgba(255, 255, 255, .06)', 'rgba(255, 255, 255, .08)',
                            '@keyframes ys263-stagger-in', 'translateY(12px)', 'ys263-stagger-in 320ms cubic-bezier(0.2, 0.8, 0.2, 1)', 'linear-gradient(90deg, #0ca896, #5ae0be)', 'var(--ys263-spl-height, 3px)',
                            '240ms cubic-bezier(.3, 1.25, .4, 1)', 'width: 6px', 'prefers-reduced-motion: reduce', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E163 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E163 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E163 style')
                for tok in ['Math.min(i, 7) * 90', 'Math.min(addedOrder, 8) * 30', 'SMOOTH = 0.2', '12 * GLOW', '0.7 * GLOW', 'OFFSET = 10, ARROW = 6, SPRING = 240, H = 30']:
                    e80.ok(tok in html, 'missing E163 JS spec: ' + tok)
            check('静态：E163 样式/脚本在位、59 段脚本不变、四项官方数值 token 齐全、无外链', t_static)

            # ── 2. 骨架扫光 ────────────────────────────────────────────
            ctx = new_ctx(browser); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_skeleton():
                inject_skel(page)
                d = page.evaluate("""() => {
                    const sk = [...document.querySelectorAll('#ys263TestSk .sk')];
                    const af = sk.map(e => getComputedStyle(e, '::after'));
                    const cs = sk[0];
                    const e13 = [...document.querySelectorAll('#ys263TestE13 i')];
                    const e12 = [...document.querySelectorAll('#ys263TestE12 i')];
                    return {
                        n: sk.length, stamped: sk.filter(e => e.dataset.ys263Sk === '1').length, hidden: sk.every(e => e.getAttribute('aria-hidden') === 'true'),
                        delays: af.map(x => x.animationDelay), dur: af[0].animationDuration, timing: af[0].animationTimingFunction, iter: af[0].animationIterationCount,
                        bs: af[0].backgroundSize, pseudoBg: af[0].backgroundImage,
                        blockAnim: getComputedStyle(cs).animationName, bg: getComputedStyle(cs).backgroundColor, base: getComputedStyle(cs).getPropertyValue('--ys263-sk-base').trim(), sheen: getComputedStyle(cs).getPropertyValue('--ys263-sk-sheen').trim(),
                        radius: getComputedStyle(cs).borderRadius,
                        e13n: e13.length, e13stamped: e13.filter(e => e.dataset.ys263Sk === '1').length, e13delays: e13.map(e => getComputedStyle(e, '::after').animationDelay),
                        e12stamped: e12.filter(e => e.dataset.ys263Sk === '1').length
                    };
                }""")
                e80.eq(d['n'], 15, 'synthetic sk-list has 15 blocks')
                e80.eq(d['stamped'], 15, 'all sk blocks decorated')
                e80.ok(d['hidden'] is True, 'blocks aria-hidden')
                e80.eq(d['delays'][:8], ['0s', '0.09s', '0.18s', '0.27s', '0.36s', '0.45s', '0.54s', '0.63s'], '90ms stagger for first 8 blocks')
                e80.ok(set(d['delays'][7:]) == {'0.63s'}, f"stagger caps at 630ms ({d['delays'][7:]})")
                e80.eq(d['dur'], '1.4s', 'sweep duration 1400ms')
                e80.eq(d['timing'], 'linear', 'sweep timing linear')
                e80.eq(d['iter'], 'infinite', 'sweep infinite')
                e80.eq(d['bs'], '200% 100%', 'sheen background size 200%')
                e80.ok('rgba(255, 255, 255, 0.16)' in d['pseudoBg'], 'light tone sheen alpha .16: ' + d['pseudoBg'][:100])
                e80.eq(d['blockAnim'], 'none', 'old block shimmer animation disabled')
                e80.eq(d['bg'], 'rgba(9, 11, 16, 0.09)', 'light tone base alpha .09')
                e80.ok('.09' in d['base'] and '.16' in d['sheen'], f"light tone vars ({d['base']} / {d['sheen']})")
                e80.eq(d['radius'], '6px', 'block radius 6px')
                e80.eq(d['e13stamped'], d['e13n'], 'e13 skeleton blocks decorated')
                e80.eq(d['e13delays'][:4], ['0s', '0.09s', '0.18s', '0.27s'], 'e13 stagger starts 0/90/180/270ms')
                e80.eq(d['e12stamped'], 4, 'e12 share skeleton blocks decorated')
                dark = page.evaluate("""() => {
                    const root = document.documentElement; const prev = root.getAttribute('data-scheme');
                    root.setAttribute('data-scheme', 'dark');
                    const sk = document.querySelector('#ys263TestSk .sk');
                    const r = { base: getComputedStyle(sk).getPropertyValue('--ys263-sk-base').trim(), sheen: getComputedStyle(sk).getPropertyValue('--ys263-sk-sheen').trim(), bg: getComputedStyle(sk).backgroundColor, pseudo: getComputedStyle(sk, '::after').backgroundImage };
                    if (prev === null) root.removeAttribute('data-scheme'); else root.setAttribute('data-scheme', prev);
                    return r;
                }""")
                e80.ok('.06' in dark['base'] and '.08' in dark['sheen'], f"dark tone vars ({dark['base']} / {dark['sheen']})")
                e80.eq(dark['bg'], 'rgba(255, 255, 255, 0.06)', 'dark tone base alpha .06')
                e80.ok('rgba(255, 255, 255, 0.08)' in dark['pseudo'], 'dark tone sheen alpha .08')
                cleanup_skel(page)
            check('骨架扫光：15 格全部套官方 1400ms/linear/200% 扫光，90ms 错峰并封顶 630ms，浅/深两套 alpha，旧动画停用', t_skeleton)

            # ── 3. 通知列表错落入场 ────────────────────────────────────
            def t_stagger():
                open_notif(page)
                fill_notif(page, ['ys263-new-1'])
                page.wait_for_timeout(70)
                one = page.evaluate("""() => { const el = document.querySelector('#e66NpList .e66-np-item[data-e66n="ys263-new-1"]'); const cs = getComputedStyle(el); return {cls: el.className, delay: el.style.animationDelay, name: cs.animationName, dur: cs.animationDuration, ease: cs.animationTimingFunction, fill: cs.animationFillMode, op: Number(cs.opacity), tr: cs.transform}; }""")
                e80.ok('ys263-stagger' in one['cls'], 'new notification item gets ys263-stagger')
                e80.eq(one['delay'], '0ms', 'first added item delay 0ms')
                e80.eq(one['name'], 'ys263-stagger-in', 'official stagger keyframes')
                e80.eq(one['dur'], '0.32s', 'stagger duration 320ms')
                e80.ok('cubic-bezier(0.2, 0.8, 0.2, 1)' in one['ease'], 'stagger easing cubic-bezier(.2,.8,.2,1): ' + one['ease'])
                e80.eq(one['fill'], 'both', 'stagger fill both')
                e80.ok(one['op'] < 1 and ('matrix(1, 0, 0, 1, 0,' in one['tr']), f"item mid-animation rising/fading ({one['op']:.2f} / {one['tr']})")
                page.wait_for_timeout(470)
                end = page.evaluate("""() => { const el = document.querySelector('#e66NpList .e66-np-item[data-e66n="ys263-new-1"]'); return {cls: el.className, delay: el.style.animationDelay, op: getComputedStyle(el).opacity}; }""")
                e80.ok('ys263-stagger' not in end['cls'] and end['delay'] == '' and end['op'] == '1', f"item cleans class/delay after animation ({end})")
                fill_notif(page, ['ys263-batch-%d' % k for k in range(11)])
                page.wait_for_timeout(70)
                delays = page.evaluate("() => [...document.querySelectorAll('#e66NpList .e66-np-item[data-e66n^=\"ys263-batch-\"]')].map(el => el.style.animationDelay)")
                e80.eq(delays, ['0ms', '30ms', '60ms', '90ms', '120ms', '150ms', '180ms', '210ms', '240ms', '240ms', '240ms'], 'stagger delay 30ms, cap at 240ms (8th index)')
                page.wait_for_timeout(780)
                e80.eq(page.locator('#e66NpList .e66-np-item.ys263-stagger').count(), 0, 'batch stagger cleaned')
                page.evaluate("""() => {
                    const list = document.getElementById('e66NpList');
                    const ids = [...list.querySelectorAll('.e66-np-item')].map(el => el.dataset.e66n);
                    list.replaceChildren(...ids.map(id => { const b = document.createElement('button'); b.type = 'button'; b.className = 'e66-np-item'; b.dataset.e66n = id; b.textContent = '通知 ' + id; return b; }));
                }""")
                page.wait_for_timeout(90)
                e80.eq(page.locator('#e66NpList .e66-np-item').count(), 11, 'same-ID rerender keeps 11 items')
                e80.eq(page.locator('#e66NpList .e66-np-item.ys263-stagger').count(), 0, 'same-ID rerender does not replay stagger')
                close_notif(page)
                e80.eq(page.evaluate("() => window.__YS263.stagger.known().length"), 0, 'closing panel resets known IDs')
                open_notif(page)
                fill_notif(page, ['ys263-reopen-1'])
                page.wait_for_timeout(70)
                re = page.evaluate("""() => { const el = document.querySelector('#e66NpList .e66-np-item[data-e66n="ys263-reopen-1"]'); return {cls: el && el.className, dur: el && getComputedStyle(el).animationDuration}; }""")
                e80.ok(re['cls'] and 'ys263-stagger' in re['cls'] and re['dur'] == '0.32s', f"reopen panel resets and staggers items again ({re})")
                close_notif(page)
            check('错落入场：通知列表新增项 320ms/12px、延迟 30ms 递增且第 8 项后封顶 240ms、结束清理、同 ID 重渲染不重播、关闭面板后重开重置', t_stagger)

            # ── 4. 详情抽屉阅读进度线 ──────────────────────────────────
            def t_progress():
                open_detail(page)
                base = page.evaluate("""() => {
                    const bar = document.querySelector('#drawer .ys263-spl'), fill = bar.firstChild, drawer = document.getElementById('drawer');
                    const br = bar.getBoundingClientRect(), dr = drawer.getBoundingClientRect(), cs = getComputedStyle(bar), fs = getComputedStyle(fill);
                    return {role: bar.getAttribute('role'), vmin: bar.getAttribute('aria-valuemin'), vmax: bar.getAttribute('aria-valuemax'), vnow: bar.getAttribute('aria-valuenow'), label: bar.getAttribute('aria-label'),
                            sticky: cs.position, h: br.height, barTop: br.top, drawerTop: dr.top, bg: fs.backgroundImage, shadow: fs.boxShadow, transform: fill.style.transform, max: drawer.scrollHeight - drawer.clientHeight,
                            noI18n: bar.hasAttribute('data-ys-no-i18n')};
                }""")
                e80.eq(base['role'], 'progressbar', 'progressbar role')
                e80.eq(base['vmin'], '0', 'aria-valuemin 0')
                e80.eq(base['vmax'], '100', 'aria-valuemax 100')
                e80.eq(base['vnow'], '0', 'initial aria-valuenow 0')
                e80.eq(base['label'], '阅读进度', 'Chinese aria label')
                e80.ok(base['noI18n'] is True, 'progress labelled via self-managed i18n')
                e80.eq(base['sticky'], 'sticky', 'bar sticky at panel top')
                e80.eq(base['h'], 3, 'bar height 3px')
                e80.ok(abs(base['barTop'] - base['drawerTop']) <= 1.5, f"bar sits at drawer top ({base['barTop']} vs {base['drawerTop']})")
                e80.eq(base['bg'], 'linear-gradient(90deg, rgb(12, 168, 150), rgb(90, 224, 190))', 'official gradient #0ca896 -> #5ae0be')
                e80.ok('3.6px' in base['shadow'] and '0.21' in base['shadow'], 'glow .3 -> 3.6px / alpha .21: ' + base['shadow'])
                e80.ok(base['transform'] in ('scaleX(0.0000)', 'scaleX(0)'), 'initial fill scale 0: ' + base['transform'])
                e80.ok(base['max'] > 100, f"drawer scrollable ({base['max']})")
                page.evaluate("() => { const d = document.getElementById('drawer'); d.scrollTop = (d.scrollHeight - d.clientHeight) / 2; d.dispatchEvent(new Event('scroll')); }")
                page.wait_for_timeout(60)
                mid = page.evaluate("() => window.__YS263.progress.state()")
                e80.ok(mid['target'] > 0.45 and mid['current'] < mid['target'] - 0.01, f"smoothing in progress at 60ms (current {mid['current']:.3f} < target {mid['target']:.3f})")
                page.wait_for_function("() => { const s = window.__YS263.progress.state(); return Math.abs(s.current - s.target) < 0.0001; }", timeout=4000)
                half = page.evaluate("""() => { const bar = document.querySelector('#drawer .ys263-spl'); const drawer = document.getElementById('drawer'); const br = bar.getBoundingClientRect(), dr = drawer.getBoundingClientRect(); return {...window.__YS263.progress.state(), vnow: bar.getAttribute('aria-valuenow'), transform: bar.firstChild.style.transform, barTop: br.top, drawerTop: dr.top}; }""")
                e80.ok(abs(half['target'] - 0.5) <= 0.02 and abs(half['current'] - half['target']) <= 0.002, f"smooth converges to half ({half['target']:.3f}/{half['current']:.3f})")
                e80.ok(abs(int(half['vnow']) - 50) <= 2, f"aria-valuenow ~50 ({half['vnow']})")
                e80.ok(half['transform'].startswith('scaleX(0.4') or half['transform'].startswith('scaleX(0.5'), f"fill scaleX ~.5 ({half['transform']})")
                e80.ok(abs(half['barTop'] - half['drawerTop']) <= 1.5, 'bar remains sticky at top after scroll')
                page.evaluate("() => { const d = document.getElementById('drawer'); d.scrollTop = d.scrollHeight; d.dispatchEvent(new Event('scroll')); }")
                page.wait_for_function("() => { const s = window.__YS263.progress.state(); return Math.abs(s.current - s.target) < 0.0001 && document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow') === '100'; }", timeout=4000)
                bottom = page.evaluate("() => ({now: document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow'), tr: document.querySelector('#drawer .ys263-spl').firstChild.style.transform})")
                e80.eq(bottom['now'], '100', 'bottom aria 100')
                tv = float(bottom['tr'].replace('scaleX(', '').replace(')', ''))
                e80.ok(abs(tv - 1) < 0.0001, f"bottom fill scaleX 1 ({bottom['tr']})")
                page.evaluate("() => { const d = document.getElementById('drawer'); d.scrollTop = 0; d.dispatchEvent(new Event('scroll')); }")
                page.wait_for_function("() => { const s = window.__YS263.progress.state(); return Math.abs(s.current - s.target) < 0.0001 && document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow') === '0'; }", timeout=4000)
                e80.eq(page.evaluate("() => document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow')"), '0', 'top aria 0')
                page.evaluate("() => document.getElementById('drawer').focus()")
                page.keyboard.press('End')
                page.wait_for_function("() => { const d = document.getElementById('drawer'); const s = window.__YS263.progress.state(); return document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow') === '100' && Math.abs(s.current - s.target) < 0.0001 && d.scrollHeight - d.clientHeight - d.scrollTop <= 6; }", timeout=4500)
                kb1 = page.evaluate("() => { const d = document.getElementById('drawer'); return {now: document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow'), left: d.scrollHeight - d.clientHeight - d.scrollTop}; }")
                e80.ok(kb1['now'] == '100' and kb1['left'] <= 6, f"End scrolls panel to bottom ({kb1})")
                page.keyboard.press('Home')
                page.wait_for_function("() => { const d = document.getElementById('drawer'); const s = window.__YS263.progress.state(); return document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow') === '0' && Math.abs(s.current - s.target) < 0.0001 && d.scrollTop <= 6; }", timeout=4500)
                kb2 = page.evaluate("() => { const d = document.getElementById('drawer'); return {now: document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow'), top: d.scrollTop}; }")
                e80.ok(kb2['now'] == '0' and kb2['top'] <= 6, f"Home scrolls panel to top ({kb2})")
                page.keyboard.press('PageDown')
                page.wait_for_function("() => { const d = document.getElementById('drawer'); return d.scrollTop > 100 && Number(document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow')) > 5; }", timeout=4500)
                kb3 = page.evaluate("() => { const d = document.getElementById('drawer'); return {now: Number(document.querySelector('#drawer .ys263-spl').getAttribute('aria-valuenow')), top: d.scrollTop}; }")
                e80.ok(kb3['top'] > 100 and kb3['now'] > 5, f"PageDown scrolls forward and advances progress ({kb3})")
                close_detail(page)
                page.wait_for_timeout(200)
            check('阅读进度线：3px 官方渐变/glow .3、sticky 抽屉顶、平滑 .2 收敛、aria-valuenow 同步、PageUp/PageDown/Home/End 可用', t_progress)

            # ── 5. 顶栏弹性工具提示 ────────────────────────────────────
            def t_tooltip():
                e80.ok(page.evaluate("() => matchMedia('(hover: hover) and (pointer: fine)').matches"), 'desktop is fine pointer')
                page.hover('#siteSwitchBtn'); page.wait_for_timeout(160)
                first = page.evaluate("""() => {
                    const t = document.getElementById('ys263Tip'), b = document.getElementById('siteSwitchBtn'); const tr = t.getBoundingClientRect(), br = b.getBoundingClientRect(), cs = getComputedStyle(t);
                    return {cls: t.className, text: t.innerText, aria: t.getAttribute('aria-hidden'), role: t.getAttribute('role'), desc: b.getAttribute('aria-describedby'), title: b.getAttribute('title'), w: tr.width, h: tr.height, left: tr.left, top: tr.top, btnTop: br.top, btnBottom: br.bottom, btnLeft: br.left, btnW: br.width, side: t.dataset.side, transition: cs.transition, arrowW: getComputedStyle(t.querySelector('.ys263-tip-arrow')).width, arrowTr: getComputedStyle(t.querySelector('.ys263-tip-arrow')).transform};
                }""")
                e80.ok('is-on' in first['cls'] and first['aria'] == 'false', 'tooltip visible on hover')
                e80.eq(first['text'], '切换官网', 'label from aria-label')
                e80.eq(first['role'], 'tooltip', 'role tooltip')
                e80.eq(first['desc'], 'ys263Tip', 'describedby set on hovered button')
                e80.eq(first['title'], None, 'native title suppressed while shown')
                e80.eq(first['h'], 30, 'bubble height 30px')
                e80.ok(first['w'] >= 60, f"bubble width auto expanded ({first['w']})")
                e80.eq(first['side'], 'bottom', 'no room above topbar -> flips below')
                e80.ok(abs(first['top'] - (first['btnBottom'] + 16)) <= 1.2, f"below placement r.bottom+10+6 ({first['top']} vs {first['btnBottom']}+16)")
                e80.ok(abs((first['left'] + first['w'] / 2) - (first['btnLeft'] + first['btnW'] / 2)) <= 1.5, 'bubble centered on button')
                e80.ok('0.24s' in first['transition'] and 'cubic-bezier(0.3, 1.25, 0.4, 1)' in first['transition'] and '0.12s' in first['transition'], 'official spring transition: ' + first['transition'])
                e80.eq(first['arrowW'], '6px', 'arrow 6px')
                e80.ok('matrix(0.7' in first['arrowTr'] or 'matrix(0.707' in first['arrowTr'], 'arrow rotated 45deg')
                page.hover('#themePickerBtn'); page.wait_for_timeout(330)
                second = page.evaluate("""() => {
                    const t = document.getElementById('ys263Tip'); const tr = t.getBoundingClientRect(); const cur = document.querySelectorAll('[aria-describedby="ys263Tip"]'); const b = document.getElementById('themePickerBtn'); const br = b.getBoundingClientRect();
                    return {text: t.innerText, left: tr.left, top: tr.top, side: t.dataset.side, activeTip: window.__YS263.tooltip.active(), descCount: cur.length, descId: cur[0] && cur[0].id, titleSite: document.getElementById('siteSwitchBtn').getAttribute('title'), titleTheme: b.getAttribute('title'), arrowLeft: t.querySelector('.ys263-tip-arrow').style.left, center: tr.left + tr.width / 2, targetCenter: br.left + br.width / 2};
                }""")
                e80.eq(second['text'], '主题工坊', 'label switches to theme studio')
                e80.eq(second['activeTip'], 'themePickerBtn', 'active tooltip anchor updated')
                e80.eq(second['descCount'], 1, 'aria-describedby moves to one button only')
                e80.eq(second['descId'], 'themePickerBtn', 'describedby now on theme button')
                e80.eq(second['titleSite'], '切换官网宣传页', 'previous native title restored')
                e80.eq(second['titleTheme'], None, 'current native title suppressed')
                e80.ok(second['left'] > first['left'] + 40, f"bubble moved right following toolbar ({first['left']:.1f} -> {second['left']:.1f})")
                e80.ok(abs(second['center'] - second['targetCenter']) <= 2.5, 'bubble remains centered on new button')
                e80.ok(second['arrowLeft'].endswith('px') and float(second['arrowLeft'][:-2]) > 5, 'arrow position clamped/updated: ' + second['arrowLeft'])
                page.mouse.move(30, 500); page.wait_for_timeout(300)
                left = page.evaluate("""() => ({cls: document.getElementById('ys263Tip').className, aria: document.getElementById('ys263Tip').getAttribute('aria-hidden'), active: window.__YS263.tooltip.active(), desc: document.querySelectorAll('[aria-describedby="ys263Tip"]').length, title: document.getElementById('themePickerBtn').getAttribute('title')});""")
                e80.ok('is-on' not in left['cls'] and left['aria'] == 'true' and left['active'] is None and left['desc'] == 0, 'leaving hides tooltip and clears describedby')
                e80.ok((left['title'] or '').startswith('主题工坊'), 'native title restored on leave: ' + str(left['title']))
                page.keyboard.press('Tab'); page.focus('#themeBtn'); page.wait_for_timeout(170)
                kb = page.evaluate("() => ({fv: document.getElementById('themeBtn').matches(':focus-visible'), cls: document.getElementById('ys263Tip').className, text: document.getElementById('ys263Tip').innerText, active: window.__YS263.tooltip.active()})")
                e80.ok(kb['fv'] and 'is-on' in kb['cls'] and kb['text'] == '切换深色模式' and kb['active'] == 'themeBtn', f"keyboard focus shows tooltip ({kb})")
                page.keyboard.press('ArrowRight'); page.wait_for_timeout(130)
                ar = page.evaluate("() => ({focus: document.activeElement.id, text: document.getElementById('ys263Tip').innerText, active: window.__YS263.tooltip.active()})")
                e80.eq(ar, {'focus': 'themePickerBtn', 'text': '主题工坊', 'active': 'themePickerBtn'}, 'ArrowRight moves focus and morphs tooltip')
                page.keyboard.press('ArrowLeft'); page.wait_for_timeout(130)
                al = page.evaluate("() => ({focus: document.activeElement.id, text: document.getElementById('ys263Tip').innerText})")
                e80.eq(al, {'focus': 'themeBtn', 'text': '切换深色模式'}, 'ArrowLeft moves focus back')
                page.keyboard.press('Escape'); page.wait_for_timeout(100)
                esc = page.evaluate("() => ({cls: document.getElementById('ys263Tip').className, active: window.__YS263.tooltip.active(), desc: document.querySelectorAll('[aria-describedby=\"ys263Tip\"]').length})")
                e80.ok('is-on' not in esc['cls'] and esc['active'] is None and esc['desc'] == 0, 'Escape hides tooltip')
                page.hover('#themePickerBtn'); page.wait_for_timeout(140)
                page.click('#themePickerBtn'); page.wait_for_timeout(220)
                clk = page.evaluate("() => ({cls: document.getElementById('ys263Tip').className, active: window.__YS263.tooltip.active()})")
                e80.ok('is-on' not in clk['cls'] and clk['active'] is None, 'click hides tooltip')
                page.keyboard.press('Escape'); page.wait_for_timeout(350)
            check('弹性提示：悬停 30px 气泡/6px 箭头跟随、官方 240ms 弹簧过渡、入/出 aria-describedby、原生 title 临时规避并恢复、焦点与左右键/Esc/点击可用', t_tooltip)

            check('桌面全程零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('desktop')], [], 'desktop errors: ' + '; '.join(errors[:4])))
            ctx.close()

            # ── 6. 减弱动效 ────────────────────────────────────────────
            def t_reduced():
                ctx2 = new_ctx(browser, reduced=True); pg = ctx2.new_page(); wire(pg, 'reduced')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                inject_skel(pg)
                sk = pg.evaluate("""() => { const el = document.querySelector('#ys263TestSk .sk'); const af = getComputedStyle(el, '::after'); return {anims: af.animationName, opacity: af.opacity, bg: getComputedStyle(el).backgroundColor}; }""")
                e80.ok(sk['anims'] == 'none' and sk['opacity'] == '0' and sk['bg'] == 'rgba(9, 11, 16, 0.09)', f"reduced skeleton: no sweep, static base visible ({sk})")
                cleanup_skel(pg)
                open_notif(pg)
                fill_notif(pg, ['ys263-reduced-new'])
                pg.wait_for_timeout(120)
                st = pg.evaluate("""() => { const el = document.querySelector('#e66NpList .e66-np-item[data-e66n="ys263-reduced-new"]'); return {cls: el.className, op: getComputedStyle(el).opacity, tr: getComputedStyle(el).transform, anim: getComputedStyle(el).animationName}; }""")
                e80.ok('ys263-stagger' not in st['cls'] and st['op'] == '1' and st['tr'] == 'none', f"reduced stagger skipped ({st})")
                close_notif(pg)
                open_detail(pg)
                pg.evaluate("() => { const d = document.getElementById('drawer'); d.scrollTop = (d.scrollHeight - d.clientHeight) / 2; d.dispatchEvent(new Event('scroll')); }")
                pg.wait_for_timeout(100)
                pr = pg.evaluate("""() => { const b = document.querySelector('#drawer .ys263-spl'); return {now: b.getAttribute('aria-valuenow'), st: window.__YS263.progress.state(), tr: b.firstChild.style.transform}; }""")
                e80.ok(abs(int(pr['now']) - 50) <= 2 and abs(pr['st']['current'] - pr['st']['target']) < 0.0001, f"reduced progress jumps instantly (~50) ({pr})")
                close_detail(pg)
                pg.hover('#themePickerBtn'); pg.wait_for_timeout(150)
                tip = pg.evaluate("""() => { const t = document.getElementById('ys263Tip'); const cs = getComputedStyle(t); return {cls: t.className, td: cs.transitionDuration, text: t.innerText}; }""")
                e80.ok('is-on' in tip['cls'] and tip['text'] == '主题工坊', 'reduced tooltip still functional')
                e80.ok(all(x.strip() in ('0s', '0ms') for x in tip['td'].split(',')), 'reduced tooltip transition 0: ' + tip['td'])
                ctx2.close()
            check('减弱动效：骨架不扫光但保留底色、通知项不播放入场、进度线立即落位、提示无过渡仍可用', t_reduced)

            # ── 7. 手机端 ──────────────────────────────────────────────
            def t_mobile():
                ctx3 = new_ctx(browser, 390, 844, mobile=True); pg = ctx3.new_page(); wire(pg, 'mobile')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                fine = pg.evaluate("() => matchMedia('(hover: hover) and (pointer: fine)').matches")
                e80.ok(pg.locator('#ys263Tip').count() == 0, f"coarse pointer mobile skips tooltip init (fine={fine})")
                inject_skel(pg)
                sk = pg.evaluate("""() => { const els = [...document.querySelectorAll('#ys263TestSk .sk')]; const af = els.map(e => getComputedStyle(e, '::after')); return {delays: af.slice(0, 8).map(x => x.animationDelay), dur: af[0].animationDuration, over: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
                e80.eq(sk['delays'], ['0s', '0.09s', '0.18s', '0.27s', '0.36s', '0.45s', '0.54s', '0.63s'], 'mobile skeleton stagger mirrors desktop')
                e80.eq(sk['dur'], '1.4s', 'mobile sweep 1.4s')
                e80.ok(abs(sk['over']) <= 2, f"mobile skeleton no horizontal overflow ({sk['over']})")
                cleanup_skel(pg)
                open_notif(pg)
                fill_notif(pg, ['ys263-mobile-new'])
                pg.wait_for_timeout(70)
                st = pg.evaluate("""() => { const el = document.querySelector('#e66NpList .e66-np-item[data-e66n="ys263-mobile-new"]'); return {cls: el.className, delay: el.style.animationDelay, dur: getComputedStyle(el).animationDuration}; }""")
                e80.ok('ys263-stagger' in st['cls'] and st['delay'] == '0ms' and st['dur'] == '0.32s', f"mobile stagger works ({st})")
                pg.wait_for_timeout(500)
                close_notif(pg)
                open_detail(pg)
                pg.evaluate("() => { const d = document.getElementById('drawer'); d.scrollTop = (d.scrollHeight - d.clientHeight) / 2; d.dispatchEvent(new Event('scroll')); }")
                pg.wait_for_function("() => { const s = window.__YS263.progress.state(); return Math.abs(s.current - s.target) < 0.001; }", timeout=4000)
                pr = pg.evaluate("""() => { const b = document.querySelector('#drawer .ys263-spl'); const d = document.getElementById('drawer'); const br = b.getBoundingClientRect(), dr = d.getBoundingClientRect(); return {role: b.getAttribute('role'), h: br.height, barTop: br.top, drawerTop: dr.top, now: b.getAttribute('aria-valuenow'), over: document.documentElement.scrollWidth - document.documentElement.clientWidth, sticky: getComputedStyle(b).position}; }""")
                e80.eq(pr['role'], 'progressbar', 'mobile progressbar present')
                e80.eq(pr['h'], 3, 'mobile progress height 3px')
                e80.ok(abs(pr['barTop'] - pr['drawerTop']) <= 1.5, f"mobile progress sticky aligns drawer top ({pr['barTop']} vs {pr['drawerTop']})")
                e80.ok(abs(int(pr['now']) - 50) <= 3, f"mobile progress ~50% ({pr['now']})")
                e80.ok(abs(pr['over']) <= 2, f"mobile detail no horizontal overflow ({pr['over']})")
                ctx3.close()
            check('手机端：粗指针不挂载悬浮提示、骨架 90ms 错峰无横向溢出、通知项入场可用、详情进度线 3px 贴合且约 50%', t_mobile)

            check('手机端零 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('mobile')], [], 'mobile errors: ' + '; '.join(errors[:4])))
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE163 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
