#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E56 官网宣传页验收（HTTP 托管 + Playwright / Chromium 桌面、手机、减弱动效、公共版）。
运行：python3 tests/e56-landing-check.py
覆盖：双版本 /landing.html、/landing、/site 200 且不注入令牌；gzip/br/ETag 304/安全头；
      零外部请求、零 console/pageerror；桌面无横向溢出、三行主标题不折行、工作流标签
      点击与方向键、FAQ 单开手风琴、部署 tabs 与复制命令、滚动入场；手机 390×844 无横向
      溢出、汉堡菜单开关与链接关闭、各区块截图；reduced-motion 跳过打字与滚动动画；
      公共版 /site 浏览器可用；输出本次截图。
"""
import gzip, importlib.util, json, re, struct, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e56-clipboard-ui-site'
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
        import traceback; traceback.print_exc(limit=5)


def http_get(base, path, headers=None):
    req = urllib.request.Request(base + path, headers=headers or {}, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server('e56l', 'account')
    pub = Server('e56lp', 'public')
    errors = []
    reqs = []
    try:
        srv.start(); pub.start()

        def t_http_routes():
            for s in (srv, pub):
                for path in ('/landing.html', '/landing', '/site'):
                    st, hd, raw = http_get(s.base, path)
                    eq(st, 200, f'{s.mode} {path} 状态')
                    ok('text/html' in hd.get('Content-Type', ''), 'Content-Type 非 HTML: ' + str(hd.get('Content-Type')))
                    html = raw.decode('utf-8')
                    ok('<title>云枢' in html and '把散落的文件' in html and '部署方式' in html, '官网正文缺少关键内容')
                    ok(len(raw) > 70000, '官网页面异常偏小: %d' % len(raw))
                    ok(s.token not in html, '官网页面不应注入访问令牌')
                    ok('YUNSHU_CONFIG' not in html and 'Authorization' not in html, '官网不应包含配置或认证片段')
                    eq(hd.get('X-Content-Type-Options'), 'nosniff', 'X-Content-Type-Options')
                    eq(hd.get('X-Frame-Options'), 'SAMEORIGIN', 'X-Frame-Options')
                    ok("frame-ancestors 'self'" in hd.get('Content-Security-Policy', ''), 'CSP 缺少 frame-ancestors')
                    ok(hd.get('Referrer-Policy'), '缺少 Referrer-Policy')
                    ok('Accept-Encoding' in hd.get('Vary', ''), 'Vary 缺少 Accept-Encoding')
                    ok(hd.get('ETag', '').startswith('"'), '缺少 ETag')
                # gzip 压缩与 304
                st, hd, raw = http_get(s.base, '/landing.html', {'Accept-Encoding': 'gzip'})
                eq(st, 200, 'gzip 状态'); eq(hd.get('Content-Encoding'), 'gzip', 'gzip 响应头')
                plain = gzip.decompress(raw).decode('utf-8')
                ok('<title>云枢' in plain and len(plain) > 70000, 'gzip 解压内容异常')
                etag = hd.get('ETag', '')
                st304, hd304, _ = http_get(s.base, '/landing.html', {'Accept-Encoding': 'gzip', 'If-None-Match': etag})
                eq(st304, 304, 'If-None-Match 应返回 304')
                # br 压缩
                st, hd, raw = http_get(s.base, '/landing.html', {'Accept-Encoding': 'br'})
                eq(st, 200, 'br 状态'); eq(hd.get('Content-Encoding'), 'br', 'br 响应头')
                ok(len(raw) > 1000 and int(hd.get('Content-Length', '0')) == len(raw), 'br 响应长度不匹配')
        test('官网托管：两版 /landing.html、/landing、/site 均 200，不注入令牌，gzip/br/304 与安全头正常', t_http_routes)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def make_ctx(label, **extra):
                opts = {'viewport': {'width': 1440, 'height': 900},
                        'permissions': ['clipboard-read', 'clipboard-write']}
                opts.update(extra)
                ctx = browser.new_context(**opts)
                def on_page(pg):
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    def on_req(r):
                        reqs.append({'label': label, 'url': r.url, 'type': r.resource_type})
                    pg.on('request', on_req)
                    pg.on('response', lambda r: errors.append(f'{label}:http{r.status}:{r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                ctx.on('page', on_page)
                return ctx

            def fresh_ctx(label, **extra):
                opts = {'viewport': {'width': 1440, 'height': 900},
                        'permissions': ['clipboard-read', 'clipboard-write']}
                opts.update(extra)
                ctx = browser.new_context(**opts)
                def attach(pg):
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    pg.on('request', lambda r: reqs.append({'label': label, 'url': r.url, 'type': r.resource_type}))
                    pg.on('response', lambda r: errors.append(f'{label}:http{r.status}:{r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                ctx.on('page', attach)
                return ctx

            # ── 桌面端 ─────────────────────────────────────────────
            ctx = fresh_ctx('desktop')
            page = ctx.new_page()

            def load_landing(p, srv_base, path='/landing.html'):
                p.goto(srv_base + path, wait_until='load')
                p.wait_for_function("() => document.documentElement.classList.contains('js')", timeout=5000)
                p.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; }")
                # 首屏入场动画最长至 1.62s（stage-share），等其完全落定再截图/测量
                p.wait_for_timeout(1200 if p.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches") else 1750)

            def no_overflow(p, label=''):
                v = p.evaluate("""() => ({
                    iw: window.innerWidth,
                    doc: document.documentElement.scrollWidth,
                    body: document.body.scrollWidth
                })""")
                ok(v['doc'] <= v['iw'] + 1 and v['body'] <= v['iw'] + 1, f'{label} 横向溢出: {v}')
                return v

            def reveal_all(p, sel):
                # 把区块顶部对齐到 sticky 顶栏下方，确保截图从区块标题开始且不切卡片
                p.evaluate("""(sel) => {
                    document.documentElement.style.scrollBehavior = 'auto';
                    const el = document.querySelector(sel);
                    if (!el) return;
                    const y = el.getBoundingClientRect().top + window.scrollY - 78;
                    window.scrollTo(0, Math.max(0, y));
                }""", sel)
                # 入场动画最长 .75s + .24s 延迟，等待彻底完成
                p.wait_for_timeout(1250)

            def flush_reveals(p):
                # 逐一把尚未入场的元素滚入视口，模拟完整滚动阅读
                p.evaluate("""async () => {
                    document.documentElement.style.scrollBehavior = 'auto';
                    const pending = () => Array.from(document.querySelectorAll('.reveal:not(.is-in)'));
                    let guard = 0;
                    while (pending().length && guard++ < 40) {
                        pending()[0].scrollIntoView({ block: 'center' });
                        await new Promise(r => setTimeout(r, 140));
                    }
                }""")
                p.wait_for_timeout(1200)

            load_landing(page, srv.base)
            eq(page.title(), '云枢 YUNSHU · 把文件收进有秩序的档案馆', '官网标题')

            def t_desktop_hero():
                no_overflow(page, 'desktop hero')
                info = page.evaluate("""() => {
                    const h1 = document.querySelector('.hero h1');
                    const copy = document.querySelector('.hero-copy');
                    const lines = Array.from(h1.querySelectorAll('.line > span')).map(sp => {
                        const r = sp.getBoundingClientRect();
                        const lr = sp.parentElement.getBoundingClientRect();
                        return { w:r.width, h:r.height, left:r.left, right:r.right, parentH:lr.height, lh:parseFloat(getComputedStyle(sp).lineHeight) || 0,
                                 fs:parseFloat(getComputedStyle(sp).fontSize), text:sp.textContent };
                    });
                    const cr = copy.getBoundingClientRect();
                    const sheet = document.querySelector('.stage-sheet').getBoundingClientRect();
                    const pal = document.querySelector('.stage-palette').getBoundingClientRect();
                    const share = document.querySelector('.stage-share').getBoundingClientRect();
                    return { lines, copy:{left:cr.left,right:cr.right,width:cr.width}, sheet:{w:sheet.width,h:sheet.height,left:sheet.left,right:sheet.right},
                             upload:document.querySelector('.stage-upload').getBoundingClientRect().toJSON(),
                             shareBox:document.querySelector('.stage-share').getBoundingClientRect().toJSON(),
                             pal:{left:pal.left,right:pal.right,top:pal.top,bottom:pal.bottom}, share:{left:share.left,right:share.right},
                             cta:document.querySelector('.hero-ctas .btn-primary').getAttribute('href'),
                             q:document.getElementById('heroQuery').textContent,
                             qAnim:document.getElementById('heroQuery').style.cssText };
                }""")
                eq(len(info['lines']), 3, '主标题应为三行')
                ok(all(l['right'] <= info['copy']['right'] + 2 and l['left'] >= info['copy']['left'] - 2 for l in info['lines']), '主标题行超出左栏: ' + str(info['lines']))
                ok(all(l['h'] <= l['fs'] * 1.55 for l in info['lines']), '主标题单行发生换行: ' + str(info['lines']))
                ok(info['sheet']['w'] > 300 and info['sheet']['h'] > 200, '首屏界面 mock 尺寸异常')
                ok(info['sheet']['left'] >= 0 and info['sheet']['right'] <= 1441, '首屏界面 mock 超出视口')
                ok(info['pal']['right'] <= 1441 and info['share']['right'] <= 1441, '浮层超出视口右侧')
                up, sh = info['upload'], info['shareBox']
                overlap = not (up['right'] <= sh['left'] + 1 or sh['right'] <= up['left'] + 1 or up['bottom'] <= sh['top'] + 1 or sh['bottom'] <= up['top'] + 1)
                ok(not overlap and up['width'] > 20 and up['height'] > 10, '首屏“上传”按钮被访客分享徽章遮挡: ' + str({'upload': up, 'share': sh}))
                eq(info['cta'], '/', '主 CTA 应指向网盘首页 /')
                ok(info['q'] and '年度报告' in info['q'], '调阅台查询词初始值异常')
                # 调阅台打字循环：等待结果切换到下一项
                page.wait_for_function("() => document.getElementById('heroResultName').textContent !== '年度报告.pdf'", timeout=7500)
                name = page.locator('#heroResultName').inner_text()
                ok('产品界面截图' in name or '季度纪要' in name, '调阅台演示未循环: ' + name)
                page.screenshot(path=str(SHOTS / 'landing-desktop-hero.png'))
            test('官网桌面：首屏三行标题不折行、无横向溢出、界面 mock 完整、调阅台打字循环、CTA 指向 /', t_desktop_hero)

            def t_desktop_flow():
                reveal_all(page, '#flow')
                no_overflow(page, 'desktop flow')
                ok(page.locator('.flow-tab').count() == 4, '工作流标签数量')
                eq(page.locator('#flowTab1').get_attribute('aria-selected'), 'true', '初始 tab1')
                page.locator('#flowTab2').click(); page.wait_for_timeout(560)
                eq(page.locator('#flowTab2').get_attribute('aria-selected'), 'true', 'tab2 选中')
                eq(page.locator('#flowPanel2').get_attribute('aria-hidden'), 'false', 'panel2 显示')
                eq(page.locator('#flowPanel1').get_attribute('aria-hidden'), 'true', 'panel1 隐藏')
                ok(page.locator('#flowPanel2').evaluate("el => el.classList.contains('is-on') && getComputedStyle(el).visibility !== 'hidden' && el.getBoundingClientRect().height > 60"), 'panel2 不可见')
                page.screenshot(path=str(SHOTS / 'landing-desktop-flow.png'))
                # 键盘方向键 / End / Home
                page.locator('#flowTab2').focus()
                page.keyboard.press('ArrowRight'); page.wait_for_timeout(260)
                eq(page.locator('#flowTab3').get_attribute('aria-selected'), 'true', 'ArrowRight → tab3')
                eq(page.locator('#flowPanel3').get_attribute('aria-hidden'), 'false', 'panel3 显示')
                eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'flowTab3', '键盘焦点应在 tab3')
                page.keyboard.press('End'); page.wait_for_timeout(240)
                eq(page.locator('#flowTab4').get_attribute('aria-selected'), 'true', 'End → tab4')
                ok(page.locator('#flowPanel4').is_visible(), 'panel4 未显示')
                page.keyboard.press('Home'); page.wait_for_timeout(220)
                eq(page.locator('#flowTab1').get_attribute('aria-selected'), 'true', 'Home → tab1')
                # 回到 tab2 便于下一轮截图与检查
                page.locator('#flowTab2').click(); page.wait_for_timeout(450)
            test('官网桌面：工作流四标签可点击切换，方向键 / Home / End 正常', t_desktop_flow)

            def t_desktop_features_and_versions():
                reveal_all(page, '#features'); no_overflow(page, 'desktop features')
                ok(page.locator('.f-card').count() == 8, '能力卡片数量')
                ok(page.locator('.f-card .f-title, .f-card h3').first.is_visible(), '能力卡片标题不可见')
                ok(page.locator('.f-card').first.evaluate("el => el.classList.contains('is-in') && getComputedStyle(el).opacity === '1'"), '能力卡片未完成入场')
                page.screenshot(path=str(SHOTS / 'landing-desktop-features.png'))
                reveal_all(page, '#versions'); no_overflow(page, 'desktop versions')
                ok(page.locator('.version-grid .version-card, .version-grid > *').count() >= 2, '双版本对比卡片数量不足')
                boxes = page.locator('.version-grid > *').evaluate_all("els => els.map(e => { const r = e.getBoundingClientRect(); return { l:r.left, r:r.right, t:r.top, b:r.bottom }; })")
                ok(len(boxes) >= 2 and all(boxes[i]['r'] <= boxes[i+1]['l'] + 1 or boxes[i]['b'] <= boxes[i+1]['t'] + 1 for i in range(len(boxes)-1)), '双版本卡片发生重叠')
                page.screenshot(path=str(SHOTS / 'landing-desktop-versions.png'))
            test('官网桌面：8 张能力卡与双版本对比区无重叠且滚动入场生效', t_desktop_features_and_versions)

            def t_desktop_deploy():
                reveal_all(page, '#deploy'); no_overflow(page, 'desktop deploy')
                page.locator('#termTabPublic').click(); page.wait_for_timeout(220)
                ok('start-public.sh' in page.locator('#termCode').inner_text(), '公共版命令未出现')
                eq(page.locator('#termTabPublic').get_attribute('aria-selected'), 'true', '公共版 tab 选中')
                page.locator('#termTabBoth').click(); page.wait_for_timeout(220)
                ok('start-both.sh' in page.locator('#termCode').inner_text(), '双版命令未出现')
                page.locator('#copyCmd').click()
                page.wait_for_function("() => document.getElementById('copyCmd').textContent.trim() === '已复制'", timeout=3000)
                clip = page.evaluate("() => navigator.clipboard.readText()")
                ok('start-both.sh' in clip and clip.startswith('# 同时启动两版'), '复制命令内容错误: ' + repr(clip))
                page.screenshot(path=str(SHOTS / 'landing-desktop-deploy.png'))
                page.wait_for_function("() => document.getElementById('copyCmd').textContent.trim() === '复制命令'", timeout=3500)
                # 部署 tabs 方向键
                page.locator('#termTabBoth').focus()
                page.keyboard.press('ArrowLeft'); page.wait_for_timeout(200)
                eq(page.locator('#termTabPublic').get_attribute('aria-selected'), 'true', '部署 tab 方向键')
                ok('start-public.sh' in page.locator('#termCode').inner_text(), '方向键切换后命令未更新')
            test('官网桌面：部署命令标签切换、一键复制命令与恢复按钮、方向键可用', t_desktop_deploy)

            def t_desktop_faq_closing():
                reveal_all(page, '#faq'); no_overflow(page, 'desktop faq')
                q1 = page.locator('.faq-q').nth(0); q2 = page.locator('.faq-q').nth(1)
                q1.click(); page.wait_for_timeout(560)
                eq(q1.get_attribute('aria-expanded'), 'true', 'FAQ1 展开')
                ok(page.locator('.faq-item').nth(0).evaluate("el => el.classList.contains('is-open')"), 'FAQ1 is-open')
                ok(page.locator('.faq-a').nth(0).evaluate("el => el.getBoundingClientRect().height > 20"), 'FAQ1 答案高度为 0')
                page.screenshot(path=str(SHOTS / 'landing-desktop-faq.png'))
                q2.click(); page.wait_for_timeout(560)
                eq(q2.get_attribute('aria-expanded'), 'true', 'FAQ2 展开')
                eq(q1.get_attribute('aria-expanded'), 'false', 'FAQ1 应关闭（单开）')
                ok(page.locator('.faq-a').nth(1).evaluate("el => el.getBoundingClientRect().height > 20"), 'FAQ2 答案高度为 0')
                ok(page.locator('.faq-a').nth(0).evaluate("el => el.getBoundingClientRect().height < 2"), 'FAQ1 答案未收起')
                q2.click(); page.wait_for_timeout(300)
                eq(q2.get_attribute('aria-expanded'), 'false', 'FAQ2 再次点击收起')
                reveal_all(page, '.closing'); no_overflow(page, 'desktop closing')
                ok(page.locator('.closing-card .btn-primary').get_attribute('href') == '/', '结尾 CTA 链接错误')
                ok(page.locator('.closing-card').evaluate("el => getComputedStyle(el).opacity === '1'"), '结尾 CTA 未完成入场')
                page.locator('.site-footer').scroll_into_view_if_needed(); page.wait_for_timeout(260)
                ok(page.locator('.site-footer').is_visible(), '页脚不可见')
                page.screenshot(path=str(SHOTS / 'landing-desktop-closing.png'))
                # 全部 reveal 应已入场
                flush_reveals(page)
                left = page.locator('.reveal:not(.is-in)').count()
                eq(left, 0, '仍有 reveal 元素未入场')
            test('官网桌面：FAQ 单开手风琴、结尾 CTA 与页脚可见、全部滚动入场完成', t_desktop_faq_closing)

            ctx.close()

            # ── 手机端 390×844 ───────────────────────────────────
            mctx = fresh_ctx('mobile', viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True)
            mp = mctx.new_page()
            load_landing(mp, srv.base, '/landing')

            def t_mobile_hero_menu():
                no_overflow(mp, 'mobile hero')
                info = mp.evaluate("""() => {
                    const h1 = document.querySelector('.hero h1');
                    const lines = Array.from(h1.querySelectorAll('.line > span')).map(sp => {
                        const r = sp.getBoundingClientRect(); const fs = parseFloat(getComputedStyle(sp).fontSize);
                        return { h:r.height, fs, right:r.right, left:r.left, text:sp.textContent };
                    });
                    const stage = document.querySelector('.hero-stage').getBoundingClientRect();
                    const sheet = document.querySelector('.stage-sheet').getBoundingClientRect();
                    const title = document.querySelector('.stage-title').getBoundingClientRect();
                    const share = document.querySelector('.stage-share').getBoundingClientRect();
                    return { lines, stage:{l:stage.left,r:stage.right,w:stage.width}, sheet:{l:sheet.left,r:sheet.right,w:sheet.width}, iw:innerWidth,
                             title:{l:title.left,r:title.right,t:title.top,b:title.bottom}, share:{l:share.left,r:share.right,t:share.top,b:share.bottom} };
                }""")
                eq(len(info['lines']), 3, '手机主标题应为三行')
                ok(all(l['h'] <= l['fs'] * 1.6 for l in info['lines']), '手机主标题折行异常: ' + str(info['lines']))
                ok(info['stage']['w'] <= info['iw'] and info['sheet']['w'] <= info['iw'] and info['stage']['r'] <= info['iw'] + 1, '手机首屏界面 mock 超出视口')
                ok(mp.locator('.hero-ctas .btn-primary').is_visible() and mp.locator('.hero-ctas .btn-ghost').is_visible(), '手机首屏 CTA 不可见')
                t, sh = info['title'], info['share']
                overlap = not (t['r'] <= sh['l'] + 1 or sh['r'] <= t['l'] + 1 or t['b'] <= sh['t'] + 1 or sh['b'] <= t['t'] + 1)
                ok(not overlap, '手机首屏标题与访客分享徽章重叠: ' + str({'title': t, 'share': sh}))
                mp.screenshot(path=str(SHOTS / 'landing-mobile-hero.png'))
                # 汉堡菜单
                ok(mp.locator('#menuToggle').is_visible(), '手机菜单按钮不可见')
                mp.locator('#menuToggle').click(); mp.wait_for_timeout(380)
                nav = mp.evaluate("""() => { const n = document.getElementById('mobileNav'); const b = document.getElementById('menuToggle');
                    return { hidden:n.hidden, cls:n.classList.contains('is-open'), exp:b.getAttribute('aria-expanded'), h:n.getBoundingClientRect().height }; }""")
                ok(nav['hidden'] is False and nav['cls'] and nav['exp'] == 'true' and nav['h'] > 100, '手机菜单未打开: ' + str(nav))
                mp.screenshot(path=str(SHOTS / 'landing-mobile-menu.png'))
                mp.locator('#mobileNav a[href="#flow"]').click(); mp.wait_for_timeout(420)
                nav2 = mp.evaluate("() => { const n = document.getElementById('mobileNav'); const b = document.getElementById('menuToggle'); return { hidden:n.hidden, exp:b.getAttribute('aria-expanded') }; }")
                ok(nav2['hidden'] is True and nav2['exp'] == 'false', '点击菜单链接后未关闭: ' + str(nav2))
                # Esc 关闭
                mp.locator('#menuToggle').click(); mp.wait_for_timeout(180)
                mp.keyboard.press('Escape'); mp.wait_for_timeout(180)
                ok(mp.evaluate("() => document.getElementById('mobileNav').hidden"), 'Esc 未关闭手机菜单')
                no_overflow(mp, 'mobile after menu')
            test('官网手机 390×844：三行标题完整、无横向溢出、汉堡菜单开关与链接/Esc 关闭', t_mobile_hero_menu)

            def t_mobile_sections():
                for sel, shot in (('#flow', 'landing-mobile-flow.png'), ('#features', 'landing-mobile-features.png'),
                                  ('#versions', 'landing-mobile-versions.png'), ('#deploy', 'landing-mobile-deploy.png'),
                                  ('#faq', 'landing-mobile-faq.png'), ('.closing', 'landing-mobile-closing.png')):
                    reveal_all(mp, sel)
                    no_overflow(mp, 'mobile ' + sel)
                    ok(mp.locator(sel).is_visible(), '手机区块不可见: ' + sel)
                    if sel == '#flow':
                        mp.locator('#flowTab3').click(); mp.wait_for_timeout(520)
                        eq(mp.locator('#flowTab3').get_attribute('aria-selected'), 'true', '手机工作流 tab3')
                        ok(mp.locator('#flowPanel3').is_visible(), '手机 panel3 不可见')
                    if sel == '#faq':
                        mp.locator('.faq-q').nth(0).click(); mp.wait_for_timeout(520)
                        ok(mp.locator('.faq-a').nth(0).evaluate("el => el.getBoundingClientRect().height > 20"), '手机 FAQ 未展开')
                    mp.screenshot(path=str(SHOTS / shot))
                # 手机端代表性卡片宽度不超出视口
                bad = mp.evaluate("""() => {
                    const sels = ['.term-card', '.flow-stage', '.f-card', '.version-grid', '.faq-list', '.closing-card'];
                    return sels.flatMap(s => Array.from(document.querySelectorAll(s))).filter(e => {
                        const r = e.getBoundingClientRect(); return r.width > 0 && (r.left < -1 || r.right > innerWidth + 1);
                    }).map(e => e.className);
                }""")
                ok(not bad, '手机端卡片超出视口: ' + str(bad))
                flush_reveals(mp)
                left = mp.locator('.reveal:not(.is-in)').count()
                eq(left, 0, '手机端仍有 reveal 未入场')
            test('官网手机：各区块滚动入场、无横向溢出、卡片不越界，工作流与 FAQ 可交互，输出最新截图', t_mobile_sections)
            mctx.close()

            # ── 减弱动效 ──────────────────────────────────────────
            rctx = fresh_ctx('reduced', viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
            rp = rctx.new_page()
            load_landing(rp, srv.base)

            def t_reduced():
                info = rp.evaluate("""() => ({
                    q: document.getElementById('heroQuery').textContent,
                    name: document.getElementById('heroResultName').textContent,
                    allReveal: Array.from(document.querySelectorAll('.reveal')).every(e => e.classList.contains('is-in') || getComputedStyle(e).opacity === '1'),
                    tickerAnim: getComputedStyle(document.querySelector('.ticker-track')).animationName,
                    revealAnim: getComputedStyle(document.querySelector('.reveal')).transitionDuration,
                    vtSupported: typeof document.startViewTransition
                })""")
                ok(info['allReveal'], 'reduced-motion 下 reveal 应直接显示')
                eq(info['tickerAnim'], 'none', 'reduced-motion 下跑马灯动画应禁用')
                ok(info['q'] == '年度报告' and info['name'] == '年度报告.pdf', 'reduced-motion 下不应启动打字循环: ' + str(info))
                rp.wait_for_timeout(3300)
                info2 = rp.evaluate("""() => ({ q: document.getElementById('heroQuery').textContent,
                    name: document.getElementById('heroResultName').textContent, ticker: getComputedStyle(document.querySelector('.ticker-track')).animationName })""")
                eq(info2['q'], '年度报告', '打字循环 3 秒后仍不应变化')
                eq(info2['name'], '年度报告.pdf', '结果名不应变化')
                eq(info2['ticker'], 'none', '跑马灯无动画')
                # FAQ 仍可操作
                rp.locator('.faq-q').nth(0).click(); rp.wait_for_timeout(180)
                eq(rp.locator('.faq-q').nth(0).get_attribute('aria-expanded'), 'true', 'reduced-motion 下 FAQ 应可用')
                no_overflow(rp, 'reduced')
                rp.screenshot(path=str(SHOTS / 'landing-reduced-desktop.png'))
            test('官网 reduced-motion：滚动入场直接显示、跑马灯停止、打字循环跳过，交互仍可用', t_reduced)
            rctx.close()

            # ── 公共投递版浏览器验证 ───────────────────────────────
            pctx = fresh_ctx('public', viewport={'width': 1440, 'height': 900})
            pp = pctx.new_page()
            load_landing(pp, pub.base, '/site')

            def t_public_browser():
                eq(pp.title(), '云枢 YUNSHU · 把文件收进有秩序的档案馆', '公共版官网标题')
                ok(pp.locator('.hero-ctas .btn-primary').get_attribute('href') == '/', '公共版 CTA 链接应为 /')
                no_overflow(pp, 'public hero')
                ok(pub.token not in pp.content(), '公共版官网页面不应含令牌')
                ok(pp.locator('.flow-tab').count() == 4, '公共版官网脚本未加载完整')
                pp.locator('#flowTab2').scroll_into_view_if_needed(); pp.wait_for_timeout(400)
                pp.locator('#flowTab2').click(); pp.wait_for_timeout(300)
                eq(pp.locator('#flowTab2').get_attribute('aria-selected'), 'true', '公共版官网工作流交互')
                pp.locator('#top').scroll_into_view_if_needed(); pp.wait_for_timeout(200)
                pp.screenshot(path=str(SHOTS / 'landing-public-desktop.png'))
            test('官网公共投递版：/site 浏览器可打开、无令牌片段、交互与布局正常', t_public_browser)
            pctx.close()
            browser.close()

        # 零外部请求 / 零资源依赖检查
        def t_no_external():
            all_urls = [r['url'] for r in reqs]
            ok(all_urls, '未采集到任何页面请求')
            external = [u for u in all_urls if not (u.startswith(srv.base) or u.startswith(pub.base))]
            ok(not external, '出现外部请求: ' + str(external[:5]))
            assets = [r for r in reqs if r['type'] in ('stylesheet', 'script', 'image', 'font', 'media', 'xhr', 'fetch')]
            ok(not assets, '页面请求了外部或本地资源: ' + str(assets[:6]))
            docs = [r for r in reqs if r['type'] == 'document']
            ok(len(docs) >= 4, '文档请求数量异常: ' + str(len(docs)))
            raw = (ROOT / 'landing.html').read_text(encoding='utf-8')
            ok(not re.search(r'https?://', raw), 'landing.html 源文件含外部 URL')
            ok(not re.search(r'<script[^>]+src=', raw, re.I) and not re.search(r'<link[^>]+rel=["\']stylesheet', raw, re.I), 'landing.html 含外部脚本或样式表引用')
            ok(not re.search(r'<img[^>]+src=', raw, re.I), 'landing.html 不应含图片资源请求')
        test('官网独立性：零外部请求、零样式/脚本/图片资源请求、单文件自包含', t_no_external)

        def t_errors():
            ok(not errors, '官网浏览器错误: ' + '; '.join(errors[:6]))
        test('官网零 console error / pageerror / 4xx 资源请求', t_errors)

        print(f'\n汇总：{sum(1 for _, okk, _ in results if okk)}/{len(results)} 通过；截图目录 {SHOTS}')
        if not all(okk for _, okk, _ in results):
            sys.exit(1)
    finally:
        srv.stop(); pub.stop()


if __name__ == '__main__':
    main()