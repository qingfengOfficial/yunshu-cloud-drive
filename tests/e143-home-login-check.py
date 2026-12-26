#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E143 官网做主页 + 登录浮层 / 排版与入口收口：
- 未登录访问 /：landing 以整屏 iframe 铺成主页，E57 门禁退为浮层（桌面居中弹窗 / 手机底部抽屉）；
- 关闭浮层可完整浏览官网，官网 CTA 通过 postMessage 再唤起登录；Esc / 遮罩 / 返回官网均可关闭；
- 密钥：语言双向同步、焦点与 inert、短视口可滚动登录、已登录/公共版零副作用；
- 独立 /landing：手机顶栏新增可见入口胶囊、CTA 指向 / 且零外部请求；
- 手机 Toast 宽度自适应不再把操作按钮折成竖排；零 console/pageerror/4xx。
运行：python3 tests/e143-home-login-check.py
"""
import importlib.util, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
SHOTS = ROOT / '.tasks' / 'e143-home' / 'shots'; SHOTS.mkdir(parents=True, exist_ok=True)
CHROMIUM = e80.CHROMIUM


def main():
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e)[:500]); raise

    srv = e80.Server(prefix='e143', extra_cfg={}); srv.start()
    admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
    for nm, kind, mime in [('季度纪要.docx', 'doc', 'application/msword'), ('年度报告.pdf', 'doc', 'application/pdf')]:
        e80.create_file(srv, nm, kind=kind, parent='root', cookie=admin, mime=mime)

    from playwright.sync_api import sync_playwright
    errors = []
    def wire(pg, tag, bag=None):
        bag = bag if bag is not None else {'bad': [], 'notif': []}
        pg.on('pageerror', lambda e: errors.append(tag + ' pageerror: ' + str(e)))
        pg.on('console', lambda m: errors.append(tag + ' console: ' + m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        pg.on('response', lambda r: bag['bad'].append((r.status, r.url.replace(srv.base, ''))) if r.status >= 400 else None)
        pg.on('request', lambda r: bag['notif'].append(r.url.replace(srv.base, '')) if '/notifications' in r.url else None)
        return bag

    def wait_gate(pg, base):
        pg.goto(base + '/', wait_until='domcontentloaded')
        pg.wait_for_selector('#e17Gate .e57-card', timeout=10000)
        pg.wait_for_function("() => window.__E143 && window.__E143.state.active && window.__E143.state.open && !window.__E143.state.browse", timeout=6000)
        fr = pg.frame_locator('#e143HomeFrame')
        fr.locator('.hero h1').wait_for(timeout=10000)
        pg.wait_for_timeout(1000)
        return fr

    def gate_visible(pg):
        return pg.evaluate("() => { const g = document.getElementById('e17Gate'); if (!g) return false; const cs = getComputedStyle(g); const r = g.getBoundingClientRect(); return cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 0 && r.height > 0; }")

    def rect(pg, sel):
        return pg.evaluate("""(sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(); return {x:b.x, y:b.y, w:b.width, h:b.height, right:b.right, bottom:b.bottom}; }""", sel)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            # ── 1. 静态契约 ─────────────────────────────────────
            def t_static():
                idx = (ROOT / 'index.html').read_text(encoding='utf-8')
                land = (ROOT / 'landing.html').read_text(encoding='utf-8')
                e80.ok('id="e143-home-style"' in idx and 'id="e143-home-script"' in idx, 'index 缺少 E143 注入层')
                e80.ok(idx.count('<script') == 58, 'index 内联脚本应为 58 段: %d' % idx.count('<script'))
                e80.ok('id="e143-landing-script"' in land and 'nav-cta-mobile' in land and 'data-ys-entry-label' in land, 'landing 缺少 E143 入口层')
                e80.ok(not __import__('re').search(r'https?://', land), 'landing 不得含外部 URL')
                e80.ok(not __import__('re').search(r'<script[^>]+src=', land, __import__('re').I), 'landing 不得含外链脚本')
                e80.ok('http' not in land, 'landing 不得出现 http 字样')
                for d in ['账户空间版', '公共投递版']:
                    e80.ok((ROOT / d / 'index.html').read_bytes() == (ROOT / 'index.html').read_bytes(), d + ' index 未同步')
                    e80.ok((ROOT / d / 'landing.html').read_bytes() == (ROOT / 'landing.html').read_bytes(), d + ' landing 未同步')
                for variant in ['index.html', 'landing.html']:
                    r = subprocess.run(['node', '-e', "const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');const re=/<script(?![^>]*\\bsrc=)[^>]*>([\\s\\S]*?)<\\/script>/g;let m,n=0;const bad=[];while((m=re.exec(s))){n+=1;try{new Function(m[1]);}catch(e){bad.push([n,e.message]);}}process.stdout.write(JSON.stringify({count:n,bad}));", str(ROOT / variant)], capture_output=True, text=True)
                    c = json.loads(r.stdout.strip().splitlines()[-1])
                    e80.ok(c['bad'] == [], variant + ' 脚本编译失败: ' + str(c['bad']))
                e80.ok(idx.count('window.YUNSHU_ME && window.YUNSHU_AUTHED !== false') >= 1, '缺少门禁期间 focus 不匿名请求通知的守卫')
            check('静态契约：E143 注入层/58 段脚本/三版一致/landing 零外链', t_static)

            # ── 2. 桌面 1440×900：未登录 / 官网主页 + 登录浮层 ─────
            c1 = browser.new_context(viewport={'width': 1440, 'height': 900})
            p1 = c1.new_page(); bag1 = wire(p1, 'desktop')

            def t_desktop_home():
                fr = wait_gate(p1, srv.base)
                st = p1.evaluate("() => window.__E143.state")
                e80.eq(st['frame'], '/landing?embed=home&lang=zh', 'iframe 地址')
                e80.ok('把散落的文件' in fr.locator('.hero h1').inner_text(), '主页未渲染官网首屏')
                G = p1.evaluate("""() => {
                  const r = s => { const e = document.querySelector(s); const b = e.getBoundingClientRect(); return {x:b.x,y:b.y,w:b.width,h:b.height,right:b.right,bottom:b.bottom}; };
                  const cs = s => getComputedStyle(document.querySelector(s));
                  const bg = r('#e143HomeBg'), sh = r('.e57-shell'), card = r('.e57-card'), brand = r('.e57-brand'), pane = r('.e57-authpane');
                  return { bg, sh, card, brand, pane,
                    bgPos: cs('#e143HomeBg').position, bgZ: +cs('#e143HomeBg').zIndex, gateZ: +cs('#e17Gate').zIndex,
                    shellRadius: cs('.e57-shell').borderRadius, brandDisplay: cs('.e57-brand').display,
                    bodyOverflow: cs('body').overflow, appInert: document.querySelector('.app').inert === true,
                    frameInert: document.getElementById('e143HomeBg').inert === true,
                    siteText: document.querySelector('.e57-site-link').innerText.trim(),
                    siteHref: document.querySelector('.e57-site-link').getAttribute('href'),
                    sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                    cardOpacity: cs('.e57-card').opacity
                  };
                }""")
                e80.eq(G['bgPos'], 'fixed', '主页背景应 fixed 全屏'); e80.ok(G['bg']['w'] == 1440 and G['bg']['h'] == 900, '主页背景未铺满视口: %s' % G['bg'])
                e80.ok(G['bgZ'] < G['gateZ'], '背景层应低于登录浮层')
                e80.ok(G['appInert'] and G['frameInert'], '门禁打开时 app 与 iframe 均应为 inert')
                e80.ok(G['bodyOverflow'] == 'hidden', 'html/body 应锁定滚动')
                e80.ok(abs(G['sh']['w'] - 1020) <= 3 and G['sh']['h'] >= 600 and G['sh']['h'] <= 780, '桌面登录弹窗尺寸异常: %s' % G['sh'])
                e80.ok(abs((G['sh']['x'] + G['sh']['w'] / 2) - 720) <= 3 and G['sh']['y'] >= 24 and G['sh']['bottom'] <= 876, '登录弹窗未居中且完整落在首屏: %s' % G['sh'])
                e80.ok(G['shellRadius'].startswith('24px'), '弹窗圆角应为 24px: ' + G['shellRadius'])
                e80.ok(G['brandDisplay'] == 'flex' and G['brand']['w'] >= 420, '桌面应保留 E57 品牌栏')
                e80.ok(G['card']['x'] >= G['brand']['right'] - 1 and 380 <= G['card']['w'] <= 470, '登录卡片位置/宽度异常: %s' % G['card'])
                e80.ok(abs((G['card']['x'] + G['card']['w'] / 2) - (G['pane']['x'] + G['pane']['w'] / 2)) < 3, '卡片未在右栏水平居中')
                site_norm = ' '.join(G['siteText'].split())
                e80.ok('返回官网' in site_norm and G['siteHref'] == '/landing.html', '返回官网链接异常: %s / %s' % (site_norm, G['siteHref']))
                e80.ok(G['sw'] <= G['cw'] + 1, '桌面横向溢出: %s' % G)
                e80.eq(G['cardOpacity'], '1', '卡片入场后应完全不透明')
                e80.ok(p1.evaluate("() => document.activeElement && document.activeElement.id === 'e17Email'"), '门禁打开后应聚焦邮箱输入框')
                p1.screenshot(path=str(SHOTS / 'e143-desktop-home.png'))
            check('桌面 1440·未登录：官网整屏做主页面，E57 门禁变 1020px 居中浮层，app/iframe inert', t_desktop_home)

            # ── 3. 关闭/浏览/再唤起 + Esc + 遮罩 + 焦点闭环 ─────────
            def t_close_browse_reopen():
                p1.locator('.e57-site-link').click()
                p1.wait_for_function("() => window.__E143.state.browse && !window.__E143.state.open", timeout=4000)
                p1.wait_for_timeout(250)
                e80.ok(not gate_visible(p1), '点返回官网后门禁应隐藏')
                e80.ok(p1.evaluate("() => document.getElementById('e143HomeBg').inert === false && document.querySelector('.app').inert === true"), '浏览态：iframe 可交互、app 保持 inert')
                fr = p1.frame_locator('#e143HomeFrame')
                e80.ok(fr.locator('.hero h1').is_visible(), '浏览态：官网首屏应可见')
                e80.eq(fr.locator('.nav-cta').inner_text().strip(), '登录工作台', '嵌入模式桌面 CTA 文案')
                p1.screenshot(path=str(SHOTS / 'e143-desktop-browse.png'))
                # 触发 window focus：门禁/浏览期间不得匿名请求 /notifications（原 401 根因）
                p1.evaluate("() => window.dispatchEvent(new Event('focus'))")
                p1.wait_for_timeout(260)
                e80.ok(not bag1['notif'], '主页/门禁期间不应请求 /notifications: %s' % bag1['notif'])
                # 官网 CTA 再唤起
                fr.locator('.nav-cta').click()
                p1.wait_for_function("() => window.__E143.state.open && !window.__E143.state.browse", timeout=4000)
                p1.wait_for_timeout(240)
                e80.ok(gate_visible(p1), '官网 CTA 应重新唤起登录浮层')
                e80.ok(p1.evaluate("() => document.activeElement && document.activeElement.id === 'e17Email'"), '再唤起后焦点回到邮箱输入框')
                e80.ok(p1.evaluate("() => document.getElementById('e143HomeBg').inert === true"), '再唤起后 iframe 重新 inert')
                # Esc 关闭
                p1.keyboard.press('Escape'); p1.wait_for_timeout(250)
                e80.ok(p1.evaluate("() => window.__E143.state.browse") and not gate_visible(p1), 'Esc 应关闭浮层进入浏览')
                # 遮罩点击关闭（先经官网 CTA 打开）
                fr.locator('.hero-ctas .btn-primary').click()
                p1.wait_for_function("() => window.__E143.state.open", timeout=4000); p1.wait_for_timeout(220)
                p1.mouse.click(6, 6); p1.wait_for_timeout(260)
                e80.ok(p1.evaluate("() => window.__E143.state.browse") and not gate_visible(p1), '点击遮罩应关闭浮层')
                # 键盘 Tab 不逃入被遮挡的 app
                fr.locator('.nav-cta').click()
                p1.wait_for_function("() => window.__E143.state.open", timeout=4000); p1.wait_for_timeout(220)
                p1.locator('#e17Email').focus()
                for _ in range(14):
                    p1.keyboard.press('Tab')
                inside = p1.evaluate("() => !!(document.activeElement && document.activeElement.closest && document.activeElement.closest('#e17Gate'))")
                e80.ok(inside, 'Tab 焦点应被约束在登录浮层内')
            check('关闭/浏览/再唤起：返回官网 & 官网 CTA(桌面/首屏) 闭环、Esc/遮罩关闭、焦点回到邮箱且不逃逸', t_close_browse_reopen)

            # ── 4. 中英双向同步 ──────────────────────────────────
            def t_lang_sync():
                p1.locator('.e57-site-link').click(); p1.wait_for_timeout(200)
                fr = p1.frame_locator('#e143HomeFrame')
                fr.locator('.nav-cta').click(); p1.wait_for_function("() => window.__E143.state.open", timeout=4000); p1.wait_for_timeout(250)
                p1.locator('.e57-lang').click()
                p1.wait_for_function("() => document.documentElement.dataset.ysLang === 'en'", timeout=5000)
                p1.wait_for_function("() => document.getElementById('e143HomeFrame').contentDocument && document.getElementById('e143HomeFrame').contentDocument.documentElement.lang === 'en'", timeout=6000)
                p1.wait_for_timeout(300)
                lab = ' '.join(p1.locator('.e57-site-link').inner_text().split())
                e80.ok('Back to site' in lab and '返回官网' not in lab, '门禁英文返回官网文案: ' + lab)
                e80.eq(fr.locator('.hero-ctas .btn-primary').inner_text().strip(), 'Sign in', 'iframe 英文主 CTA')
                e80.eq(fr.locator('.nav-links').evaluate("el => getComputedStyle(el).display !== 'none' && el.innerText.trim().length > 0"), True, 'iframe 保持完整渲染')
                p1.screenshot(path=str(SHOTS / 'e143-desktop-home-en.png'))
                # 关闭浮层浏览官网，在 iframe 内切回中文 → 父窗口语言即时跟随，再唤起时门禁已是中文
                p1.keyboard.press('Escape'); p1.wait_for_function("() => window.__E143.state.browse", timeout=4000); p1.wait_for_timeout(250)
                fr.locator('#langToggle').click()
                p1.wait_for_function("() => document.documentElement.dataset.ysLang === 'zh'", timeout=6000)
                p1.wait_for_function("() => document.getElementById('e143HomeFrame').contentDocument.documentElement.lang === 'zh-CN'", timeout=6000)
                p1.wait_for_timeout(300)
                e80.eq(fr.locator('.nav-cta').inner_text().strip(), '登录工作台', 'iframe 中文 CTA 恢复')
                fr.locator('.nav-cta').click()
                p1.wait_for_function("() => window.__E143.state.open", timeout=4000); p1.wait_for_timeout(320)
                zh_lab = ' '.join(p1.locator('.e57-site-link').inner_text().split())
                e80.ok('返回官网' in zh_lab and 'Back to site' not in zh_lab, '门禁中文恢复: ' + zh_lab)
                e80.eq(p1.locator('.e57-lang').count(), 1, '门禁语言按钮仍为一个')
                e80.ok(p1.locator('.e57-lang').inner_text().strip() == 'EN', '门禁语言按钮回到 EN')
            check('语言双向同步：门禁切 EN → 官网与返回链接同步；iframe 内切回中文 → 门禁即时跟随', t_lang_sync)

            # ── 5. 在浮层内直接登录 → 进入工作台（浮层/iframe 消失）──
            def t_login_success():
                p1.locator('#e17Email').fill('admin'); p1.locator('#e17Pass').fill(srv.token)
                p1.locator('.e57-go').click()
                p1.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate')", timeout=20000)
                p1.wait_for_function("() => window.__E143 && window.__E143.state.active === false", timeout=8000)
                p1.wait_for_timeout(900)
                S = p1.evaluate("""() => ({ home: document.documentElement.classList.contains('e143-home'), bg: !!document.getElementById('e143HomeBg'),
                    inertApp: document.querySelector('.app').inert === true, me: !!(window.YUNSHU_ME && window.YUNSHU_ME.user),
                    title: (document.querySelector('#e141Crumbs, .crumbs') || {}).innerText || '', sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })""")
                e80.ok(not S['home'] and not S['bg'] and not S['inertApp'] and S['me'], '登录后 E143 层应完全退出: %s' % S)
                e80.ok(S['sw'] <= S['cw'] + 1, '登录后工作台横向溢出')
                p1.screenshot(path=str(SHOTS / 'e143-desktop-app.png'))
                # 已登录访问独立官网：通用入口文案 → 点击直接进工作台（不再出现门禁/官网背景）
                p1.goto(srv.base + '/landing', wait_until='load'); p1.wait_for_timeout(1200)
                e80.eq(p1.locator('.nav-cta').inner_text().strip(), '进入云枢网盘', '已登录/独立官网 CTA 文案')
                e80.eq(p1.locator('.nav-cta').get_attribute('href'), '/', '主页 CTA 仍指向 /')
                p1.locator('.nav-cta').click()
                p1.wait_for_timeout(2500)
                p1.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate')", timeout=20000)
                p1.wait_for_timeout(500)
                e80.ok(p1.evaluate("() => !document.getElementById('e143HomeBg') && !document.documentElement.classList.contains('e143-home')"), '已登录访问 / 不应再出现官网/门禁层')
            check('登录闭环：在官网背景的浮层上登录 → 刷新进入工作台、E143 零残留；已登录访问 /landing 点击直接进工作台', t_login_success)
            e80.eq(bag1['bad'], [], '桌面流程出现 4xx/5xx：%s' % bag1['bad'])
            c1.close()

            # ── 6. 独立官网（未登录）：桌面入口 & 手机可见登录胶囊 ──
            def t_standalone_landing():
                c = browser.new_context(viewport={'width': 1440, 'height': 900}); p = c.new_page(); bag = wire(p, 'landing')
                p.goto(srv.base + '/landing', wait_until='load'); p.wait_for_timeout(1500)
                e80.ok(not p.locator('.nav-cta-mobile').is_visible(), '桌面不应显示手机入口胶囊')
                e80.eq(p.locator('.nav-cta').inner_text().strip(), '进入云枢网盘', '桌面独立官网 CTA')
                e80.eq(p.locator('.hero-ctas .btn-primary').inner_text().strip(), '进入云枢网盘', '首屏 CTA')
                p.locator('.nav-cta').click()
                p.wait_for_selector('#e17Gate .e57-card', timeout=10000)
                p.wait_for_function("() => window.__E143 && window.__E143.state.active && window.__E143.state.open", timeout=6000)
                p.wait_for_timeout(700)
                e80.ok(p.evaluate("() => document.querySelector('.nav-cta') === null"), '已跳转到 /')
                e80.ok(p.frame_locator('#e143HomeFrame').locator('.hero h1').is_visible(), '独立官网 CTA 进入 / 后背景仍是官网')
                e80.eq(bag['bad'], [], '独立官网跳转出现 4xx/5xx: %s' % bag['bad']); c.close()
                # 手机 390 & 320：可见入口胶囊，无重叠/溢出
                for (w, h, tag) in [(390, 844, '390'), (320, 568, '320')]:
                    c = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=True, has_touch=True, device_scale_factor=2)
                    p = c.new_page(); wire(p, 'landing-m' + tag)
                    p.goto(srv.base + '/landing', wait_until='load'); p.wait_for_timeout(1400)
                    G = p.evaluate("""() => { const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {x:b.x,right:b.right,y:b.y,w:b.width,h:b.height}; };
                      return { brand:r('.brand'), cta:r('.nav-cta-mobile'), lang:r('#langToggle'), menu:r('#menuToggle'),
                        vis: getComputedStyle(document.querySelector('.nav-cta-mobile')).display, text:document.querySelector('.nav-cta-mobile').innerText.trim(), href:document.querySelector('.nav-cta-mobile').getAttribute('href'),
                        sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth }; }""")
                    e80.ok(G['vis'] != 'none', tag + ' 手机顶栏入口胶囊应可见')
                    e80.eq(G['text'], '进入', tag + ' 独立官网胶囊文案')
                    e80.eq(G['href'], '/', tag + ' 胶囊应指向 /')
                    e80.ok(G['brand']['right'] <= G['cta']['x'] + 1 and G['cta']['right'] <= G['lang']['x'] + 1 and G['lang']['right'] <= G['menu']['x'] + 1 and G['menu']['right'] <= w + 1, tag + ' 顶栏元素重叠/越界: %s' % G)
                    e80.ok(G['sw'] <= G['cw'] + 1, tag + ' 独立官网横向溢出')
                    if tag == '390':
                        p.screenshot(path=str(SHOTS / 'e143-mobile-landing.png'))
                    p.locator('.nav-cta-mobile').click()
                    p.wait_for_selector('#e17Gate .e57-card', timeout=10000)
                    p.wait_for_function("() => window.__E143 && window.__E143.state.active && window.__E143.state.open", timeout=6000)
                    p.wait_for_timeout(500)
                    fr = p.frame_locator('#e143HomeFrame')
                    fr.locator('.hero h1').wait_for(timeout=10000)
                    e80.ok(fr.locator('.nav-cta-mobile').is_visible(), tag + ' 嵌入主页手机胶囊应可见')
                    e80.eq(fr.locator('.nav-cta-mobile').inner_text().strip(), '登录', tag + ' 嵌入主页手机胶囊文案应为登录')
                    c.close()
            check('独立官网入口：桌面 CTA → / 进入主页+浮层；390/320 顶栏可见入口胶囊（独立=进入、嵌入=登录）且无重叠溢出', t_standalone_landing)

            # ── 7. 手机 390×844：底部抽屉 + 浏览 + CTA 再唤起 ─────
            c2 = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
            p2 = c2.new_page(); bag2 = wire(p2, 'mobile')

            def t_mobile_sheet():
                fr = wait_gate(p2, srv.base)
                G = p2.evaluate("""() => {
                  const r = s => { const e = document.querySelector(s); const b = e.getBoundingClientRect(); return {x:+b.x.toFixed(1),y:+b.y.toFixed(1),w:+b.width.toFixed(1),h:+b.height.toFixed(1),right:+b.right.toFixed(1),bottom:+b.bottom.toFixed(1)}; };
                  const cs = s => getComputedStyle(document.querySelector(s));
                  const sh = r('.e57-shell'), card = r('.e57-card'), go = r('.e57-go'), g = document.getElementById('e17Gate');
                  return { sh, card, go, radius: cs('.e57-shell').borderRadius, mbrand: cs('.e57-mbrand').display, mhero: cs('.e57-mhero').display,
                    overflow: [document.documentElement.scrollWidth, document.documentElement.clientWidth], gateScroll: [g.scrollHeight, g.clientHeight] };
                }""")
                e80.eq(G['mbrand'], 'flex', '手机应显示品牌条'); e80.eq(G['mhero'], 'block', '手机应显示品牌标题')
                e80.ok(abs(G['sh']['w'] - 390) <= 1 and abs(G['sh']['bottom'] - 844) <= 1 and G['sh']['x'] >= 0, '手机抽屉应贴底全宽: %s' % G['sh'])
                e80.ok(G['sh']['y'] >= 48 and G['sh']['y'] <= 220, '手机抽屉应露出官网顶部（48–220px）: %s' % G['sh'])
                e80.eq(G['radius'], '24px 24px 0px 0px', '手机抽屉上圆角 24px')
                e80.ok(G['card']['x'] >= 10 and G['card']['right'] <= 380 and G['card']['w'] >= 330, '手机登录卡片边距/宽度异常: %s' % G['card'])
                e80.ok(G['go']['bottom'] <= 844 and G['go']['h'] >= 44, '手机登录按钮不可达: %s' % G['go'])
                e80.ok(G['overflow'][0] <= G['overflow'][1] + 1, '手机横向溢出: %s' % G['overflow'])
                e80.eq(G['gateScroll'][0], G['gateScroll'][1], '390×844 抽屉无需内部滚动应完整显示')
                e80.ok('返回官网' in ' '.join(p2.locator('.e57-site-link').inner_text().split()), '手机返回官网文案')
                p2.screenshot(path=str(SHOTS / 'e143-mobile-home.png'))
                # 关闭 → 浏览官网 → 顶栏胶囊再唤起
                p2.locator('.e57-site-link').tap(); p2.wait_for_timeout(450)
                e80.ok(p2.evaluate("() => window.__E143.state.browse") and not gate_visible(p2), '手机点返回官网应隐藏抽屉')
                e80.ok(fr.locator('.nav-cta-mobile').is_visible(), '浏览态手机官网顶栏胶囊应可见')
                p2.screenshot(path=str(SHOTS / 'e143-mobile-browse.png'))
                fr.locator('.nav-cta-mobile').tap()
                p2.wait_for_function("() => window.__E143.state.open && !window.__E143.state.browse", timeout=4000); p2.wait_for_timeout(350)
                e80.ok(gate_visible(p2), '手机官网胶囊应再唤起抽屉')
                e80.eq(bag2['bad'], [], '手机流程 4xx/5xx: %s' % bag2['bad'])
            check('手机 390×844：底部抽屉露官网顶栏、24px 上圆角、卡片 362px、无横向溢出；返回官网浏览 → 胶囊再唤起', t_mobile_sheet)

            # ── 8. 手机 320×568 与横屏 844×390：门禁可滚动并完成登录 ──
            def t_short_viewports():
                for (w, h) in [(320, 568), (844, 390)]:
                    c = browser.new_context(viewport={'width': w, 'height': h}, is_mobile=True, has_touch=True, device_scale_factor=2)
                    p = c.new_page(); wire(p, 'short-%dx%d' % (w, h))
                    p.goto(srv.base + '/', wait_until='domcontentloaded'); p.wait_for_selector('#e17Gate .e57-card', timeout=10000)
                    p.wait_for_function("() => window.__E143 && window.__E143.state.open", timeout=6000); p.wait_for_timeout(500)
                    G = p.evaluate("() => { const g = document.getElementById('e17Gate'); const cs = getComputedStyle(g); const b = e => { const r = e.getBoundingClientRect(); return {top:r.top,bottom:r.bottom,x:r.x,right:r.right,w:r.width}; }; return { sh:g.scrollHeight, ch:g.clientHeight, oy:cs.overflowY, shell:b(document.querySelector('.e57-shell')), card:b(document.querySelector('.e57-card')) }; }")
                    e80.ok(G['sh'] > G['ch'] and G['oy'] in ('auto', 'scroll'), '%d×%d 浮层应可内部滚动: %s' % (w, h, G))
                    e80.ok(G['shell']['x'] >= -1 and G['shell']['right'] <= w + 1, '%d×%d 抽屉横向越界: %s' % (w, h, G['shell']))
                    p.evaluate("() => { const g = document.getElementById('e17Gate'); g.scrollTop = g.scrollHeight; }"); p.wait_for_timeout(220)
                    R = p.evaluate("() => { const b = document.querySelector('.e57-go').getBoundingClientRect(); return {top:b.top, bottom:b.bottom, ih:innerHeight}; }")
                    e80.ok(R['top'] >= 0 and R['bottom'] <= R['ih'] + 1, '%d×%d 滚动后登录按钮应完整可见: %s' % (w, h, R))
                    if w == 320:
                        p.screenshot(path=str(SHOTS / 'e143-mobile-320.png'))
                    p.fill('#e17Email', 'admin'); p.fill('#e17Pass', srv.token); p.click('.e57-go')
                    p.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate')", timeout=20000)
                    p.wait_for_function("() => window.__E143 && window.__E143.state.active === false", timeout=8000)
                    c.close()
            check('短视口 320×568 / 横屏 844×390：抽屉内部可滚动、登录按钮可达并能完成登录进入工作台', t_short_viewports)

            c2.close()

            # ── 9. 手机 Toast 宽度修复 ───────────────────────────
            def t_mobile_toast():
                c = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                e80.add_cookie(c, srv.base, admin)
                p = c.new_page(); bag = wire(p, 'toast')
                p.goto(srv.base + '/', wait_until='domcontentloaded')
                p.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate') && window.__E142", timeout=20000)
                p.wait_for_timeout(800)
                p.locator('#newFolderBtn').tap()
                p.wait_for_function("() => { const d = document.querySelector('#e142FolderDlg'); return d && !d.hidden && document.activeElement && document.activeElement.id === 'e142Name'; }", timeout=5000)
                p.locator('#e142Name').fill('移动端资料'); p.locator('#e142Submit').tap()
                p.wait_for_selector('.toast', timeout=6000); p.wait_for_timeout(350)
                T = p.evaluate("""() => { const t = document.querySelector('.toast'); const b = t && t.querySelector('button'); const s = t && t.querySelector('span'); const tr = t.getBoundingClientRect(); const br = b ? b.getBoundingClientRect() : null; const sr = s.getBoundingClientRect();
                  return { text:t ? t.innerText.replace(/\\n/g,' | ') : '', tr:{x:tr.x, y:tr.y, w:tr.width, h:tr.height, right:tr.right, bottom:tr.bottom}, br: br ? {x:br.x,y:br.y,w:br.width,h:br.height,top:br.top,bottom:br.bottom} : null, sr:{x:sr.x,y:sr.y,w:sr.width,h:sr.height,top:sr.top,bottom:sr.bottom}, iw:innerWidth, sw:document.documentElement.scrollWidth }; }""")
                e80.ok('已创建文件夹「移动端资料」' in T['text'] and '打开' in T['text'], 'Toast 文案异常: ' + T['text'])
                e80.ok(T['tr']['x'] >= 0 and T['tr']['right'] <= T['iw'] + 1, 'Toast 超出视口: %s' % T['tr'])
                e80.ok(T['tr']['h'] <= 54, 'Toast 被折成两行/过高: %s' % T['tr'])
                e80.ok(T['br'] and T['br']['h'] <= 30 and T['br']['w'] >= 26 and T['br']['top'] >= T['tr']['y'] - 1 and T['br']['bottom'] <= T['tr']['bottom'] + 1, 'Toast 操作按钮被挤变形: %s' % T['br'])
                e80.ok(abs(T['br']['y'] + T['br']['h'] / 2 - (T['sr']['y'] + T['sr']['h'] / 2)) <= 3, 'Toast 文本与按钮未垂直居中对齐: %s / %s' % (T['sr'], T['br']))
                e80.ok(T['sw'] <= T['iw'] + 1, 'Toast 出现横向溢出')
                e80.eq(bag['bad'], [], 'Toast 测试出现 4xx/5xx: %s' % bag['bad'])
                p.screenshot(path=str(SHOTS / 'e143-mobile-toast.png')); c.close()
            check('手机 390 Toast：宽度自适应、单行不折行、打开按钮保持水平居中且不溢出', t_mobile_toast)

            # ── 10. 主题与降级：暗色 / reduced-motion / data-anim=off ──
            def t_theme_and_motion():
                c = browser.new_context(viewport={'width': 1440, 'height': 900}); p = c.new_page(); wire(p, 'dark')
                wait_gate(p, srv.base)
                bg0 = p.evaluate("() => getComputedStyle(document.querySelector('.e57-card')).backgroundColor")
                p.evaluate("() => { document.documentElement.dataset.theme = 'dark'; }"); p.wait_for_timeout(450)
                bg1 = p.evaluate("() => getComputedStyle(document.querySelector('.e57-card')).backgroundColor")
                e80.ok(bg0 != bg1, '暗色主题下浮层卡片底色应跟随装帧变化: %s -> %s' % (bg0, bg1))
                p.screenshot(path=str(SHOTS / 'e143-desktop-home-dark.png')); c.close()

                c = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce'); p = c.new_page(); wire(p, 'reduced')
                wait_gate(p, srv.base)
                M = p.evaluate("""() => { const cs = s => getComputedStyle(document.querySelector(s)); return { shellAnim:cs('.e57-shell').animationName, linkTr:cs('.e57-site-link').transitionDuration, arrowTr:cs('.e57-site-link .e143-site-arrow').transitionDuration }; }""")
                e80.eq(M['shellAnim'], 'none', 'reduced-motion 应关闭浮层入场动画')
                e80.ok(M['linkTr'] in ('0s', '0s, 0s', '0s, 0s, 0s') and M['arrowTr'] in ('0s', '0s, 0s'), 'reduced-motion 应关闭返回链接过渡: %s' % M)
                p.locator('.e57-site-link').click(); p.wait_for_timeout(250)
                e80.ok(p.evaluate("() => window.__E143.state.browse") and not gate_visible(p), 'reduced-motion 下关闭仍可用')
                p.frame_locator('#e143HomeFrame').locator('.nav-cta').click()
                p.wait_for_function("() => window.__E143.state.open", timeout=4000); p.wait_for_timeout(200)
                e80.ok(gate_visible(p), 'reduced-motion 下再唤起仍可用')
                p.evaluate("() => { document.documentElement.dataset.anim = 'off'; }"); p.wait_for_timeout(200)
                e80.eq(p.evaluate("() => getComputedStyle(document.querySelector('.e57-shell')).animationName"), 'none', 'data-anim=off 应关闭浮层动画')
                c.close()
            check('主题与降级：夜读主题卡片底色跟随；reduced-motion / data-anim=off 关闭动画且开关闭环可用', t_theme_and_motion)

            # ── 11. 公共投递版零副作用 ────────────────────────────
            def t_public_zero_side_effect():
                r = subprocess.run(['node', '-e', "console.log(require('fs').readFileSync('index.html','utf8').includes('e143-home-script'))"], cwd=str(ROOT), capture_output=True, text=True)
                e80.ok(r.stdout.strip() == 'true', 'index 应含 E143 脚本')
                # 公共版/分享页 e17Boot 不创建门禁 → E143 不应激活；用 /?share= 模拟无门禁路径
                c = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                p = c.new_page(); wire(p, 'share')
                p.goto(srv.base + '/?share=nonexistent-e143', wait_until='domcontentloaded'); p.wait_for_timeout(1400)
                e80.ok(p.evaluate("() => !document.documentElement.classList.contains('e143-home') && !document.getElementById('e143HomeBg')"), '分享页不应出现官网背景/登录浮层')
                e80.ok(p.evaluate("() => window.__E143 && window.__E143.state.active === false"), '无门禁时 E143 应保持未激活')
                c.close()
            check('无门禁路径（分享页）零副作用：不创建官网 iframe、不加 e143-home', t_public_zero_side_effect)

            browser.close()
    finally:
        srv.stop()
        for d in ROOT.glob('.tmp-e143-*'):
            pass

    ok_all = all(x[1] for x in results)
    if errors:
        print('✗ 页面错误:')
        for e in errors[:12]:
            print('   ', e[:260])
        ok_all = False
    print('\nE143 官网主页 + 登录浮层检查：%d/%d 通过' % (sum(1 for x in results if x[1]), len(results)))
    print('截图目录:', SHOTS)
    sys.exit(0 if ok_all else 1)

if __name__ == '__main__':
    main()