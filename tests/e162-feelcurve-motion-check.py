#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E162 FeelCurve 动效：详情页签弹性指示条 elastic-tabs / 搜索命中高亮 highlight-search。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
from playwright.sync_api import sync_playwright


def main():
    srv = e80.Server(prefix='e162', extra_cfg={'quotaGB': 0.05}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for n, c in [('Alpha-report.txt', b'a' * 120), ('Bravo-notes.txt', b'b' * 40), ('Charlie-Alpha.txt', b'c' * 600), ('Delta.txt', b'd' * 20), ('Echo-alpha.txt', b'e' * 300)]:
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
        pg.wait_for_function("() => window.__YS261 && window.YUNSHU_ME && state && state.loadedOnce", timeout=20000)
        pg.wait_for_timeout(700)

    def open_detail(pg):
        fid = pg.evaluate("() => document.querySelector('#list .row[data-id]').dataset.id")
        pg.evaluate("(id) => openDetail(id)", fid)
        pg.wait_for_function("() => { const t = document.getElementById('e61DrawerTabs'); return t && t.classList.contains('ys261-et') && !t.hidden && t.offsetWidth > 0; }", timeout=8000)
        pg.wait_for_timeout(520)

    def check(n, fn):
        e80.test(n, fn)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            html = (ROOT / 'index.html').read_text(encoding='utf-8')

            # ── 1. 静态 ───────────────────────────────────────────────
            def t_static():
                e80.ok('<style id="ys261-feel-style">' in html, 'E162 style present')
                e80.ok('E162 · FeelCurve' in html and 'window.__YS261' in html, 'E162 script hooks present')
                e80.eq(html.count('<script'), 59, 'inline script count stays 59')
                i = html.index('<style id="ys261-feel-style">'); j = html.index('</style>', i); css = html[i:j]
                for tok in ['#e61DrawerTabs.ys261-et', '.ys261-et-ind', 'height: 4px', 'border-radius: 2px', '#ffce61', '#33250b', 'border-radius: 4px', 'prefers-reduced-motion', ':root[data-anim="off"]']:
                    e80.ok(tok in css, 'missing E162 css token: ' + tok)
                e80.ok('transition: all' not in css.replace(' ', ''), 'no transition: all in E162 style')
                e80.ok('http://' not in css and 'https://' not in css, 'no external resource in E162 style')
                for tok in ['DURATION = 360', 'STRETCH = 10', 'Math.round(DURATION * 0.45)', 'cubic-bezier(.3,1,.4,1)', 'duration: 320', "translateY(10px)"]:
                    e80.ok(tok in html, 'missing E162 JS spec: ' + tok)
            check('静态：E162 样式/脚本在位、59 段脚本不变、官方数值 token 齐全、无外链', t_static)

            # ── 2. 搜索命中高亮 ────────────────────────────────────────
            ctx = new_ctx(browser); page = ctx.new_page(); wire(page, 'desktop')
            page.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(page)

            def t_highlight():
                page.fill('#search', 'alpha')
                page.wait_for_function("() => window.__YS261.highlight.lastQuery() === 'alpha'", timeout=6000)
                d = page.evaluate("""() => {
                    const marks = [...document.querySelectorAll('#list .fname mark')];
                    const rows = [...document.querySelectorAll('#list .row')];
                    const cs = marks[0] ? getComputedStyle(marks[0]) : null;
                    const anims = marks.map(m => m.getAnimations().map(a => ({ dur: a.effect.getTiming().duration, delay: a.effect.getTiming().delay, ease: a.effect.getTiming().easing, ps: a.playState, kf: a.effect.getKeyframes().map(k => ({ t: k.transform, o: k.opacity })) })));
                    return {rows: rows.length, marks: marks.length, texts: marks.map(m => m.textContent), bg: cs && cs.backgroundColor, color: cs && cs.color, radius: cs && cs.borderRadius, display: cs && cs.display, anims, q: window.__YS261.highlight.lastQuery()};
                }""")
                e80.eq(d['rows'], 3, 'search alpha matches 3 files')
                e80.eq(d['marks'], 3, '3 marks rendered in row fname')
                e80.eq(sorted(x.lower() for x in d['texts']), ['alpha', 'alpha', 'alpha'], 'literal case-insensitive match, original case kept')
                e80.eq(d['bg'], 'rgb(255, 206, 97)', 'official mark background #ffce61')
                e80.eq(d['color'], 'rgb(51, 37, 11)', 'official mark text #33250b')
                e80.eq(d['radius'], '4px', 'mark radius 4px')
                e80.eq(d['display'], 'inline-block', 'mark display inline-block')
                e80.ok(len(d['anims'][0]) == 1, 'first mark has one highlight animation')
                a0 = d['anims'][0][0]
                e80.eq(a0['dur'], 320, 'highlight duration 320ms')
                e80.eq(a0['delay'], 0, 'first mark delay 0')
                e80.eq(d['anims'][1][0]['delay'], 18, 'second mark staggered 18ms')
                e80.eq(a0['kf'][0]['t'], 'translateY(10px)', 'keyframe starts at lift 10px')
                e80.eq(str(a0['kf'][0]['o']), '0', 'keyframe starts opacity 0')
                e80.ok(a0['kf'][1]['t'] in ('none', None) or a0['kf'][1]['t'] == 'none', f"keyframe ends translateY none ({a0['kf'][1]})")
                e80.eq(str(a0['kf'][1]['o']), '1', 'keyframe ends opacity 1')
                e80.ok('cubic-bezier(0.2, 0.8, 0.2, 1)' in a0['ease'], 'highlight easing cubic-bezier(.2,.8,.2,1): ' + a0['ease'])
                page.wait_for_timeout(560)
                end = page.evaluate("""() => { const m = document.querySelector('#list .fname mark'); const cs = getComputedStyle(m); return {opacity: cs.opacity, transform: cs.transform, anims: m.getAnimations().map(a => a.playState)}; }""")
                e80.ok(float(end['opacity']) >= 0.99, f"mark ends fully opaque ({end['opacity']})")
                e80.ok(end['transform'] == 'none' or 'matrix(1, 0, 0, 1, 0, 0)' in end['transform'], 'mark ends at translate 0: ' + end['transform'])
                e80.ok(end['anims'] and all(x == 'finished' for x in end['anims']), 'highlight animations finished')
                # 再搜同词不重复播放、改词/清空再搜重新播放
                same = page.evaluate("""() => { window.__YS261.highlight.scan(); const m = document.querySelector('#list .fname mark'); return m.getAnimations().map(a => a.playState); }""")
                e80.ok(all(s == 'finished' for s in same), f"same query does not replay animations ({same})")
                page.fill('#search', 'Alpha')
                page.wait_for_function("() => window.__YS261.highlight.lastQuery() === 'Alpha'", timeout=6000)
                active = page.evaluate("() => document.querySelector('#list .fname mark').getAnimations().map(a => a.playState)")
                e80.ok(len(active) == 1 and active[0] == 'running', f"changed query replays highlight on new marks ({active})")
                # 查询稳定后，无关重渲染产生的新 mark 不重复播放（只有改词/清空再搜才重新亮起）
                page.wait_for_timeout(1150)
                page.evaluate("() => renderList()")
                page.wait_for_timeout(120)
                quiet = page.evaluate("() => { const ms = [...document.querySelectorAll('#list .fname mark')]; return {n: ms.length, anims: ms.reduce((a, m) => a + m.getAnimations().length, 0)}; }")
                e80.ok(quiet['n'] == 3 and quiet['anims'] == 0, f"stable query rerender does not replay highlight ({quiet})")
                page.fill('#search', '')
                page.wait_for_function("() => window.__YS261.highlight.lastQuery() === '' && !document.querySelector('#list .fname mark')", timeout=6000)
                e80.eq(page.locator('#list mark').count(), 0, 'clear search removes marks')
            check('搜索高亮：字面忽略大小写、官方 #ffce61/#33250b/4px、320ms 上浮 10px、后续命中错峰 18ms、改词重播', t_highlight)

            # ── 3. 详情页签弹性指示条 ──────────────────────────────────
            def t_elastic():
                open_detail(page)
                base = page.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs');
                    const ind = tabs.querySelector('.ys261-et-ind');
                    const act = tabs.querySelector('.e61-dtab.is-on');
                    const tr = tabs.getBoundingClientRect(), ar = act.getBoundingClientRect(), ir = ind.getBoundingClientRect();
                    const cs = getComputedStyle(ind);
                    return {cls: tabs.className, inds: tabs.querySelectorAll('.ys261-et-ind').length, btns: [...tabs.querySelectorAll('.e61-dtab')].map(b => b.dataset.e61Tab),
                            gap: getComputedStyle(tabs).columnGap, after: getComputedStyle(act, '::after').content,
                            ax: ar.left, aw: ar.width, ix: ir.left, iw: ir.width, ih: ir.height, radius: cs.borderRadius, active: window.__YS261.elastic.state().active};
                }""")
                e80.ok('ys261-et' in base['cls'] and base['inds'] == 1, 'single elastic indicator mounted')
                e80.eq(base['btns'], ['overview', 'versions', 'activity', 'shares'], 'four detail tabs present')
                e80.eq(base['gap'], '4px', 'elastic tabs gap 4px')
                e80.eq(base['after'], 'none', 'old per-tab ::after underline removed')
                e80.eq(base['ih'], 4, 'indicator height 4px')
                e80.eq(base['radius'], '2px', 'indicator radius 2px')
                e80.eq(base['active'], 'overview', 'initial active tab overview')
                e80.ok(abs(base['ax'] - base['ix']) <= 1.5 and abs(base['aw'] - base['iw']) <= 1.5, f"initial indicator matches overview ({base['ax']}/{base['aw']} vs {base['ix']}/{base['iw']})")
                # 直接切换选中类（等价 E61 setTab 的 DOM 结果），验证 45% 拉伸 + 回弹两段
                info = page.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs');
                    const old = tabs.querySelector('.e61-dtab.is-on');
                    const next = tabs.querySelector('[data-e61-tab="activity"]');
                    old.classList.remove('is-on'); old.setAttribute('aria-selected', 'false');
                    next.classList.add('is-on'); next.setAttribute('aria-selected', 'true');
                    return {targetW: next.offsetWidth};
                }""")
                page.wait_for_timeout(55)
                mid = page.evaluate("() => window.__YS261.elastic.state()")
                e80.eq(mid['active'], 'activity', 'active switched to activity')
                e80.ok('162ms' in mid['transition'] and 'cubic-bezier(0.3, 1, 0.4, 1)' in mid['transition'], 'first phase 162ms cubic-bezier(.3,1,.4,1): ' + mid['transition'])
                wmid = float(mid['width'].replace('px', ''))
                e80.ok(abs(wmid - (info['targetW'] + 10)) <= 1.5, f"first phase stretches target width +10px ({wmid} vs {info['targetW']}+10)")
                page.wait_for_timeout(460)
                end = page.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs'), ind = tabs.querySelector('.ys261-et-ind'), act = tabs.querySelector('.e61-dtab.is-on');
                    const a = act.getBoundingClientRect(), i = ind.getBoundingClientRect();
                    return {st: window.__YS261.elastic.state(), ax: a.left, aw: a.width, ix: i.left, iw: i.width};
                }""")
                e80.eq(end['st']['active'], 'activity', 'activity remains selected')
                e80.ok('198ms' in end['st']['transition'], 'second phase 198ms (360-162): ' + end['st']['transition'])
                e80.ok(abs(end['ax'] - end['ix']) <= 1.5 and abs(end['aw'] - end['iw']) <= 1.5, 'indicator settles on activity')
                # 快速打断：切到 shares 后 70ms 再切回 overview，最终落最后一次目标且不残留
                page.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs');
                    const flip = id => { tabs.querySelectorAll('.e61-dtab').forEach(b => { const on = b.dataset.e61Tab === id; b.classList.toggle('is-on', on); b.setAttribute('aria-selected', String(on)); }); };
                    flip('shares');
                    setTimeout(() => flip('overview'), 70);
                }""")
                page.wait_for_timeout(560)
                fin = page.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs'), ind = tabs.querySelector('.ys261-et-ind'), act = tabs.querySelector('.e61-dtab.is-on');
                    const a = act.getBoundingClientRect(), i = ind.getBoundingClientRect();
                    return {st: window.__YS261.elastic.state(), ax: a.left, aw: a.width, ix: i.left, iw: i.width, indCount: tabs.querySelectorAll('.ys261-et-ind').length};
                }""")
                e80.eq(fin['st']['active'], 'overview', 'interrupted switch settles on last target overview')
                e80.ok(abs(fin['ax'] - fin['ix']) <= 1.5 and abs(fin['aw'] - fin['iw']) <= 1.5, 'indicator aligns after interruption')
                e80.eq(fin['indCount'], 1, 'no leftover indicator duplicates')
                # 键盘方向键：焦点移动到下一启用页签并触发切换
                page.locator('#e61DrawerTabs [data-e61-tab="activity"]').focus()
                page.keyboard.press('ArrowRight')
                page.wait_for_timeout(40)
                k = page.evaluate("() => ({focus: document.activeElement && document.activeElement.dataset && document.activeElement.dataset.e61Tab})")
                e80.eq(k['focus'], 'shares', 'ArrowRight moves focus to next tab (and activates it)')
                page.wait_for_timeout(600)
                page.keyboard.press('Home')
                page.wait_for_timeout(40)
                k2 = page.evaluate("() => ({focus: document.activeElement && document.activeElement.dataset && document.activeElement.dataset.e61Tab})")
                e80.eq(k2['focus'], 'overview', 'Home moves focus to first tab')
                page.wait_for_timeout(500)
            check('弹性页签：4px 高/2px 圆角/4px 间距、162ms 拉伸 +10px 后 198ms 回弹、快速切换落最后目标、方向键/Home 可用', t_elastic)

            check('全程零 pageerror / console error', lambda: e80.eq(errors, [], 'errors: ' + '; '.join(errors[:4])))
            ctx.close()

            # ── 4. 减弱动效 ────────────────────────────────────────────
            def t_reduced():
                ctx2 = new_ctx(browser, reduced=True); pg = ctx2.new_page(); wire(pg, 'reduced')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                pg.fill('#search', 'alpha')
                pg.wait_for_function("() => window.__YS261.highlight.lastQuery() === 'alpha'", timeout=6000)
                h = pg.evaluate("""() => { const m = document.querySelector('#list .fname mark'); const cs = getComputedStyle(m); return {anims: m.getAnimations().length, opacity: cs.opacity, transform: cs.transform, bg: cs.backgroundColor}; }""")
                e80.ok(h['anims'] == 0 and h['opacity'] == '1' and (h['transform'] == 'none' or 'matrix(1, 0, 0, 1, 0, 0)' in h['transform']) and h['bg'] == 'rgb(255, 206, 97)', f"reduced motion: highlight static but marked ({h})")
                pg.fill('#search', ''); pg.wait_for_timeout(320)
                open_detail(pg)
                st = pg.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs');
                    tabs.querySelectorAll('.e61-dtab').forEach(b => { const on = b.dataset.e61Tab === 'activity'; b.classList.toggle('is-on', on); b.setAttribute('aria-selected', String(on)); });
                    return window.__YS261.elastic.state();
                }""")
                pg.wait_for_timeout(60)
                after = pg.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs'), ind = tabs.querySelector('.ys261-et-ind'), act = tabs.querySelector('.e61-dtab.is-on');
                    const a = act.getBoundingClientRect(), i = ind.getBoundingClientRect(), cs = getComputedStyle(ind);
                    return {st: window.__YS261.elastic.state(), ax: a.left, aw: a.width, ix: i.left, iw: i.width, td: cs.transitionDuration};
                }""")
                e80.eq(after['st']['active'], 'activity', 'reduced: active tab updated')
                e80.ok(after['st']['transition'] == 'none', 'reduced: no staged transition: ' + str(after['st']['transition']))
                e80.ok(abs(after['ax'] - after['ix']) <= 1.5 and abs(after['aw'] - after['iw']) <= 1.5, 'reduced: indicator snaps to activity')
                e80.ok(after['td'] in ('0s', '0ms') or all(x in ('0s', '0ms') for x in after['td'].split(', ')), 'reduced: computed transition 0: ' + str(after['td']))
                ctx2.close()
            check('减弱动效：搜索高亮无动画且仍可见、详情页签直接落位无两段过渡', t_reduced)

            # ── 5. 手机端 ──────────────────────────────────────────────
            def t_mobile():
                ctx3 = new_ctx(browser, 390, 844, mobile=True); pg = ctx3.new_page(); wire(pg, 'mobile')
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                pg.fill('#search', 'alpha'); pg.wait_for_function("() => window.__YS261.highlight.lastQuery() === 'alpha'", timeout=6000)
                pg.wait_for_timeout(380)
                m = pg.evaluate("""() => { const m = document.querySelector('#list .fname mark'); const cs = m && getComputedStyle(m); return {marks: document.querySelectorAll('#list .fname mark').length, bg: cs && cs.backgroundColor, docSW: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth}; }""")
                e80.ok(m['marks'] == 3 and m['bg'] == 'rgb(255, 206, 97)', f"mobile highlight marks visible ({m})")
                e80.ok(m['docSW'] <= m['cw'] + 1, f"mobile search no horizontal overflow ({m['docSW']} <= {m['cw']})")
                ctx3.close()
                # 手机详情抽屉页签指示条
                ctx4 = new_ctx(browser, 390, 844, mobile=True); pg2 = ctx4.new_page(); wire(pg2, 'mobile-tabs')
                pg2.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg2)
                open_detail(pg2)
                d = pg2.evaluate("""() => {
                    const tabs = document.getElementById('e61DrawerTabs'), ind = tabs.querySelector('.ys261-et-ind');
                    if (!ind) return null;
                    tabs.querySelectorAll('.e61-dtab').forEach(b => { const on = b.dataset.e61Tab === 'shares'; b.classList.toggle('is-on', on); b.setAttribute('aria-selected', String(on)); });
                    return true;
                }""")
                pg2.wait_for_timeout(520)
                t = pg2.evaluate("""() => { const tabs = document.getElementById('e61DrawerTabs'), ind = tabs.querySelector('.ys261-et-ind'), act = tabs.querySelector('.e61-dtab.is-on'); const a = act.getBoundingClientRect(), i = ind.getBoundingClientRect(); const tr = tabs.getBoundingClientRect(); return {ax: a.left, aw: a.width, ix: i.left, iw: i.width, within: i.left >= tr.left - 1 && i.right <= tr.right + 1, docSW: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, active: window.__YS261.elastic.state().active}; }""")
                e80.eq(t['active'], 'shares', 'mobile active tab shares')
                e80.ok(abs(t['ax'] - t['ix']) <= 1.5 and abs(t['aw'] - t['iw']) <= 1.5, f"mobile indicator aligns tabs ({t['ax']}/{t['aw']} vs {t['ix']}/{t['iw']})")
                e80.ok(t['within'] is True, 'mobile indicator stays inside tab bar')
                e80.ok(t['docSW'] <= t['cw'] + 1, f"mobile detail tabs no horizontal overflow ({t['docSW']} <= {t['cw']})")
                ctx4.close()
            check('手机端：搜索高亮可见不溢出、详情页签指示条贴合且不超出页签栏', t_mobile)

            # zero errors check happened before mobile; check mobile errors separately
            check('手机端无 pageerror / console error', lambda: e80.eq([e for e in errors if e.startswith('mobile')], [], 'mobile errors: ' + '; '.join(errors[:4])))
            browser.close()
    finally:
        srv.stop()

    passed = sum(1 for _, ok, _ in e80.results if ok)
    print(f"\nE162 结果：{passed}/{len(e80.results)} 组通过")
    if passed != len(e80.results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
