#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E57 官网宣传页动效与微交互验收（Playwright / Chromium，隔离临时服务器）。
运行：python3 tests/e57-landing-motion-check.py
覆盖：顶栏滚动进度条与吸顶态、首屏指针视差（进入倾斜/离开归零）、
      工作流标签切换错峰入场、能力卡指针光斑与图标旋转、FAQ 答案入场、
      手机 390×844 无溢出与触控流程、reduced-motion 无视差/无动画、
      零 console/pageerror、零外部请求、零 4xx、本次截图。
"""
import importlib.util, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e57-account-motion'
results = []

_spec = importlib.util.spec_from_file_location('e55_helpers', ROOT / 'tests' / 'e55-polish-check.py')
_e55 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_e55)
Server = _e55.Server


def ok(cond, msg=''):
    if not cond:
        raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b:
        raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=6)


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server('e57l', 'account')
    errors, ext, bad_http = [], [], []
    try:
        srv.start()
        with urllib.request.urlopen(srv.base + '/landing.html', timeout=8) as r:
            raw = r.read().decode('utf-8')
        ok(r.status == 200 and len(raw) > 75000, '官网 HTTP 内容异常')
        ok('e57Landing' in raw and 'stage-scene' in raw and 'scroll-progress' in raw, '官网缺少 E57 动效标记')
        ok('https://' not in raw.replace('https://challenges.cloudflare.com', '') or 'fonts.googleapis' not in raw, '官网不应引用外部字体')

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def make_ctx(label, **extra):
                opts = {'viewport': {'width': 1440, 'height': 900}}
                opts.update(extra)
                ctx = browser.new_context(**opts)
                def on_page(pg):
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    def on_req(r):
                        if not r.url.startswith(srv.base) and not r.url.startswith('data:') and not r.url.endswith('/favicon.ico'):
                            ext.append(f'{label}:{r.url}')
                    pg.on('request', on_req)
                    pg.on('response', lambda r: bad_http.append(f'{label}:{r.status}:{r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                ctx.on('page', on_page)
                return ctx

            def load(pg, wait_anim=True):
                pg.goto(srv.base + '/landing.html', wait_until='load')
                pg.wait_for_function("() => document.documentElement.dataset.e57Landing === '1'", timeout=5000)
                pg.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; }")
                pg.wait_for_timeout(1750 if wait_anim else 250)

            def no_overflow(pg, label=''):
                v = pg.evaluate("() => ({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, iw: innerWidth})")
                ok(v['doc'] <= v['iw'] + 1 and v['body'] <= v['iw'] + 1, f'{label} 横向溢出: {v}')

            # ── 桌面 ─────────────────────────────────────────────
            ctx = make_ctx('desktop')
            page = ctx.new_page()

            def t_scroll_progress():
                load(page)
                no_overflow(page, '桌面首屏')
                st0 = page.evaluate("""() => {
                  const h = document.querySelector('.site-header'), p = document.querySelector('.scroll-progress'), c = document.querySelector('.stage-scene');
                  return {h: h.getBoundingClientRect().height, scrolled: h.classList.contains('is-scrolled'), sp: p.style.getPropertyValue('--sp'), tf: getComputedStyle(p).transform, sceneTf: getComputedStyle(c).transform};
                }""")
                ok(st0['h'] > 60, '顶栏高度异常: %s' % st0['h'])
                ok(not st0['scrolled'], '首屏不应进入 is-scrolled')
                ok(float(st0['sp'] or 0) < 0.01, '首屏滚动进度应接近 0: ' + st0['sp'])
                # 三行主标题不折行（每行一个独立行盒）
                lines = page.evaluate("""() => Array.from(document.querySelectorAll('.hero h1 .line')).map(l => ({t: l.getBoundingClientRect().top, h: l.getBoundingClientRect().height}))""")
                eq(len(lines), 3, '主标题应有 3 行')
                ok(all(lines[i]['t'] < lines[i+1]['t'] for i in range(2)), '三行标题发生折行/重叠: %s' % lines)
                page.evaluate("() => window.scrollTo(0, 900)")
                page.wait_for_timeout(180)
                st1 = page.evaluate("""() => {
                  const h = document.querySelector('.site-header'), p = document.querySelector('.scroll-progress');
                  return {scrolled: h.classList.contains('is-scrolled'), h: h.getBoundingClientRect().height, sp: parseFloat(p.style.getPropertyValue('--sp')), tf: getComputedStyle(p).transform, y: scrollY};
                }""")
                ok(st1['y'] >= 850, '未滚动到目标位置')
                ok(st1['scrolled'], '滚动后顶栏应加 is-scrolled')
                ok(abs(st1['h'] - st0['h']) < 0.6, 'is-scrolled 不应改变顶栏高度')
                ok(st1['sp'] > 0.08, '滚动进度应增长: %s' % st1)
                ok(st1['tf'].startswith('matrix(') and float(st1['tf'].split('(')[1].split(',')[0]) > 0.08, '进度条 transform 未增长: ' + st1['tf'])
                page.screenshot(path=str(SHOTS / 'landing-desktop-progress.png'))
                page.evaluate("() => window.scrollTo(0, 0)")
                page.wait_for_timeout(250)
                st2 = page.evaluate("() => document.querySelector('.site-header').classList.contains('is-scrolled')")
                ok(not st2, '回到顶部后应移除 is-scrolled')
            test('官网桌面：滚动进度条随滚动增长、吸顶阴影切换且不改变顶栏高度、首屏三行标题不折行', t_scroll_progress)

            def t_tilt():
                page.evaluate("() => window.scrollTo(0, 0)")
                page.wait_for_timeout(300)
                fine = page.evaluate("() => matchMedia('(hover: hover) and (pointer: fine)').matches")
                ok(fine, '桌面 Chromium 应匹配精细指针')
                box = page.locator('.hero-stage').bounding_box()
                page.mouse.move(box['x'] + box['width'] * 0.82, box['y'] + box['height'] * 0.28)
                page.wait_for_timeout(180)
                t1 = page.evaluate("""() => { const s = document.querySelector('.stage-scene'); return {px: parseFloat(s.style.getPropertyValue('--px')), py: parseFloat(s.style.getPropertyValue('--py')), tf: getComputedStyle(s).transform, tilting: s.classList.contains('is-tilting')}; }""")
                ok(t1['px'] > 0.3 and t1['py'] < -0.2, '指针视差变量未按位置写入: %s' % t1)
                ok(t1['tilting'], '指针进入舞台应加 is-tilting')
                ok(t1['tf'].startswith('matrix3d(') or (t1['tf'].startswith('matrix(') and t1['tf'] != 'matrix(1, 0, 0, 1, 0, 0)'), '舞台未产生 3D 倾斜: ' + t1['tf'])
                page.screenshot(path=str(SHOTS / 'landing-desktop-tilt.png'))
                page.mouse.move(box['x'] + box['width'] * 0.1, box['y'] + box['height'] * 0.8)
                page.wait_for_timeout(200)
                t2 = page.evaluate("() => { const s = document.querySelector('.stage-scene'); return {px: parseFloat(s.style.getPropertyValue('--px')), py: parseFloat(s.style.getPropertyValue('--py'))}; }")
                ok(t2['px'] < -0.3 and t2['py'] > 0.2, '指针移到另一侧应反转倾斜: %s' % t2)
                # 离开舞台归零
                page.mouse.move(20, 300)
                page.wait_for_timeout(600)
                t3 = page.evaluate("() => { const s = document.querySelector('.stage-scene'); return {px: parseFloat(s.style.getPropertyValue('--px')), py: parseFloat(s.style.getPropertyValue('--py')), tilting: s.classList.contains('is-tilting'), tf: getComputedStyle(s).transform}; }")
                ok(abs(t3['px']) < 0.02 and abs(t3['py']) < 0.02 and not t3['tilting'], '指针离开舞台应归零: %s' % t3)
                ok(t3['tf'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)') or 'matrix3d(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)' in t3['tf'], '指针离开后舞台应回正: ' + t3['tf'])
            test('官网桌面：首屏指针视差随位置双向倾斜，离开后平滑归零', t_tilt)

            def t_flow_cards():
                page.locator('#flowTab2').scroll_into_view_if_needed(); page.wait_for_timeout(350)
                page.locator('#flowTab2').click(); page.wait_for_timeout(120)
                f = page.evaluate("""() => {
                  const p = document.querySelector('#flowPanel2'), on = p.classList.contains('is-on');
                  const kids = Array.from(p.children).map(el => ({tag: el.className || el.tagName, anim: getComputedStyle(el).animationName, delay: getComputedStyle(el).animationDelay}));
                  const old = document.querySelector('#flowPanel1').classList.contains('is-on');
                  return {on, old, kids, aria: p.getAttribute('aria-hidden')};
                }""")
                ok(f['on'] and not f['old'] and f['aria'] == 'false', '工作流标签 2 切换失败: %s' % f)
                ok(len(f['kids']) >= 3, '面板 2 子项数量异常: %s' % f['kids'])
                ok(all(k['anim'] == 'e57ItemIn' for k in f['kids']), '面板子项应启用错峰入场: %s' % f['kids'])
                delays = [float(k['delay'].replace('s', '')) for k in f['kids']]
                ok(all(delays[i] < delays[i+1] for i in range(len(delays)-1)), '子项入场延迟应递增: %s' % delays)
                page.wait_for_timeout(900)
                page.screenshot(path=str(SHOTS / 'landing-desktop-flow.png'))
                # 能力卡光斑与图标旋转
                card = page.locator('.f-card').nth(1)
                card.scroll_into_view_if_needed(); page.wait_for_timeout(450)
                cb = card.bounding_box()
                page.mouse.move(cb['x'] + cb['width'] * 0.3, cb['y'] + cb['height'] * 0.35)
                page.wait_for_timeout(380)
                c = page.evaluate("""() => {
                  const card = document.querySelectorAll('.f-card')[1], ico = card.querySelector('.f-ico');
                  const cs = getComputedStyle(card, '::before');
                  return {gx: card.style.getPropertyValue('--gx'), gy: card.style.getPropertyValue('--gy'), spot: cs.opacity, ico: getComputedStyle(ico).transform, hover: card.matches(':hover')};
                }""")
                ok(c['hover'], '能力卡未处于 hover')
                ok(c['gx'] != '' and c['gy'] != '', '光斑坐标未写入: %s' % c)
                ok(float(c['spot']) > 0.85, 'hover 时光斑应显现: %s' % c)
                ok(c['ico'] not in ('none', 'matrix(1, 0, 0, 1, 0, 0)'), 'hover 时图标应旋转放大: %s' % c)
                page.screenshot(path=str(SHOTS / 'landing-desktop-feature-hover.png'))
                # FAQ
                page.locator('.faq-q').first.scroll_into_view_if_needed(); page.wait_for_timeout(350)
                page.locator('.faq-q').first.click(); page.wait_for_timeout(160)
                q = page.evaluate("""() => {
                  const it = document.querySelector('.faq-item'), p = it.querySelector('.faq-a p'), a = it.querySelector('.faq-a');
                  return {open: it.classList.contains('is-open'), aria: it.querySelector('.faq-q').getAttribute('aria-expanded'), anim: getComputedStyle(p).animationName, h: a.getBoundingClientRect().height};
                }""")
                ok(q['open'] and q['aria'] == 'true', 'FAQ 展开失败: %s' % q)
                ok(q['anim'] == 'e57FaqIn', 'FAQ 答案应启用入场动画: %s' % q)
                page.wait_for_timeout(550)
                q2 = page.evaluate("() => { const it = document.querySelector('.faq-item'); return {h: it.querySelector('.faq-a').getBoundingClientRect().height, op: getComputedStyle(it.querySelector('.faq-a p')).opacity}; }")
                ok(q2['h'] > 20 and q2['op'] == '1', 'FAQ 展开后内容不可见: %s' % q2)
                page.screenshot(path=str(SHOTS / 'landing-desktop-faq.png'))
            test('官网桌面：工作流子项错峰入场、能力卡指针光斑与图标旋转、FAQ 答案淡入', t_flow_cards)
            ctx.close()

            def t_mobile():
                ctx = make_ctx('mobile', viewport={'width': 390, 'height': 844}, has_touch=True)
                pg = ctx.new_page(); load(pg)
                no_overflow(pg, '手机首屏')
                m = pg.evaluate("""() => {
                  const s = document.querySelector('.stage-scene'), p = document.querySelector('.scroll-progress');
                  const share = document.querySelector('.stage-share').getBoundingClientRect(), title = document.querySelector('.stage-title').getBoundingClientRect(), upload = document.querySelector('.stage-upload').getBoundingClientRect();
                  const hit = (a, b) => !(a.bottom <= b.top + 1 || a.top >= b.bottom - 1 || a.right <= b.left + 1 || a.left >= b.right - 1);
                  return {px: s.style.getPropertyValue('--px'), tf: getComputedStyle(s).transform, pdisp: getComputedStyle(p).display, overlapTitle: hit(share, title), overlapUpload: hit(share, upload)};
                }""")
                ok(m['px'] == '' and m['tf'] in ('none', 'matrix(1, 0, 0, 1, 0, 0)'), '触屏设备不应产生指针视差: %s' % m)
                ok(m['pdisp'] != 'none', '手机滚动进度条应显示')
                ok(not m['overlapTitle'] and not m['overlapUpload'], '分享徽章不应覆盖标题或上传按钮: %s' % m)
                pg.screenshot(path=str(SHOTS / 'landing-mobile-hero.png'))
                pg.evaluate("() => window.scrollTo(0, document.querySelector('#flow').offsetTop + 240)")
                pg.wait_for_timeout(200)
                sp = pg.evaluate("() => ({sp: parseFloat(document.querySelector('.scroll-progress').style.getPropertyValue('--sp')), scrolled: document.querySelector('.site-header').classList.contains('is-scrolled')})")
                ok(sp['sp'] > 0.05 and sp['scrolled'], '手机滚动进度/吸顶状态未更新: %s' % sp)
                pg.locator('#flowTab2').tap(); pg.wait_for_timeout(150)
                f = pg.evaluate("() => ({on: document.querySelector('#flowPanel2').classList.contains('is-on'), anim: getComputedStyle(document.querySelector('#flowPanel2').children[0]).animationName})")
                ok(f['on'] and f['anim'] == 'e57ItemIn', '手机工作流切换/入场异常: %s' % f)
                pg.wait_for_timeout(750)
                no_overflow(pg, '手机滚动后')
                pg.screenshot(path=str(SHOTS / 'landing-mobile-flow.png'))
                pg.locator('.faq-q').first.scroll_into_view_if_needed(); pg.wait_for_timeout(300)
                pg.locator('.faq-q').first.tap(); pg.wait_for_timeout(600)
                ok(pg.locator('.faq-item').first.evaluate("e => e.classList.contains('is-open') && e.querySelector('.faq-a').getBoundingClientRect().height > 20"), '手机 FAQ 展开失败')
                no_overflow(pg, '手机 FAQ 展开后')
                ctx.close()
            test('官网手机 390×844：无溢出、无指针视差、滚动进度与吸顶生效、触控标签与 FAQ 正常', t_mobile)

            def t_reduced():
                ctx = make_ctx('reduced', reduced_motion='reduce')
                pg = ctx.new_page(); load(pg, wait_anim=False)
                r = pg.evaluate("""() => {
                  const s = document.querySelector('.stage-scene'), p = document.querySelector('.scroll-progress');
                  return {tf: getComputedStyle(s).transform, pdisp: getComputedStyle(p).display, sceneAnim: getComputedStyle(s).animationName};
                }""")
                ok(r['tf'] == 'none', 'reduced-motion 舞台不应有倾斜: %s' % r)
                ok(r['pdisp'] == 'none', 'reduced-motion 应隐藏滚动进度条: %s' % r)
                box = pg.locator('.hero-stage').bounding_box()
                pg.mouse.move(box['x'] + box['width'] * 0.85, box['y'] + box['height'] * 0.3); pg.wait_for_timeout(200)
                ok(pg.evaluate("() => getComputedStyle(document.querySelector('.stage-scene')).transform") == 'none', 'reduced-motion 指针移动后舞台仍应保持无变换')
                pg.locator('#flowTab2').scroll_into_view_if_needed(); pg.locator('#flowTab2').click(); pg.wait_for_timeout(120)
                anim = pg.evaluate("() => getComputedStyle(document.querySelector('#flowPanel2').children[0]).animationName")
                ok(anim == 'none', 'reduced-motion 工作流子项不应入场动画: ' + anim)
                no_overflow(pg, 'reduced-motion')
                pg.screenshot(path=str(SHOTS / 'landing-reduced.png'))
                ctx.close()
            test('官网 reduced-motion：无视差、无进度条、无新增动画且页面布局正常', t_reduced)

            browser.close()
        ok(not ext, '官网出现外部请求: ' + str(ext[:6]))
        ok(not bad_http, '官网出现 4xx/5xx 响应: ' + str(bad_http[:6]))
        ok(not errors, '官网控制台错误: ' + str(errors[:6]))
        results.append(('资源与错误', True, '')); print('✓ 资源与错误：零外部请求、零 4xx、零 console/pageerror')
    finally:
        srv.stop()

    failed = [r for r in results if not r[1]]
    print('\n%d/%d 通过' % (len(results) - len(failed), len(results)))
    if failed:
        for n, _, e in failed:
            print('FAIL', n, '::', e)
        sys.exit(1)


if __name__ == '__main__':
    main()
