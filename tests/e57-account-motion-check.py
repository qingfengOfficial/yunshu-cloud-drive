#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E57 账号页「档案馆入口」重设计验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e57-account-motion-check.py
覆盖：桌面双栏布局与层级、手机单列品牌标题、密码可见切换与可访问属性、
      错误口令提示与按钮加载态复位、管理员登录后门禁消失、暗色主题、
      reduced-motion 降级、完整邮件配置下 4 个标签切换（滑块位移/宽度、
      字段文案与显隐、人机验证挂载）、手机四标签无横向溢出、
      零 pageerror / 零页面外部请求 / 本次截图。
"""
import importlib.util, json, os, shutil, socket, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e57-account-motion'
results = []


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


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class LocalServer:
    """隔离临时账户服务器：不注入令牌、可附加邮件/注册/人机验证配置。"""
    def __init__(self, name, extra=None):
        self.name = name
        self.token = 'e57-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e57-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''
        self.extra = extra or {}

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 120}
        cfg.update(self.extra)
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '1'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(140):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200:
                        with urllib.request.urlopen(self.base + '/auth/session', timeout=2) as r2:
                            self.session = json.loads(r2.read())
                        return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError('server not healthy: ' + self.name)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        shutil.rmtree(self.tmp, ignore_errors=True)


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = LocalServer('acct')
    mail = LocalServer('mail', {
        'emailApiKey': 'e57-test-key', 'emailFrom': 'noreply@example.com',
        'registrationEnabled': True,
        'turnstileSiteKey': '1x00000000000000000000AA',
        'turnstileSecretKey': '1x0000000000000000000000000000000AA',
    })
    errors = []
    ext_reqs = []
    try:
        srv.start(); mail.start()
        eq(srv.session.get('authenticated'), False, '默认账号服务应未登录')
        ea = mail.session.get('emailAuth') or {}
        ok(ea.get('registrationEnabled') is True and ea.get('emailConfigured') is True and ea.get('captchaConfigured') is True,
           '邮件测试服务应启用注册/邮件/人机验证: ' + str(ea))

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def make_ctx(label, **extra):
                opts = {'viewport': {'width': 1440, 'height': 900}}
                opts.update(extra)
                ctx = browser.new_context(**opts)
                def on_page(pg):
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    def on_req(r):
                        if not r.url.startswith(srv.base) and not r.url.startswith(mail.base) and not r.url.startswith('data:'):
                            ext_reqs.append(f'{label}:{r.url}')
                    pg.on('request', on_req)
                ctx.on('page', on_page)
                return ctx

            def open_gate(pg, base, label=''):
                pg.goto(base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                pg.wait_for_function("() => document.documentElement.dataset.e57 === 'account-v2'", timeout=5000)
                pg.wait_for_timeout(850)

            def layout(pg):
                return pg.evaluate("""() => {
                  const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return {x:b.x, y:b.y, w:b.width, h:b.height, right:b.right, bottom:b.bottom}; };
                  const cs = s => { const e = document.querySelector(s); return e ? getComputedStyle(e) : null; };
                  return {
                    brand: r('.e57-brand'), card: r('.e57-card'), pane: r('.e57-authpane'), shell: r('.e57-shell'),
                    brandDisplay: cs('.e57-brand').display, mbrandDisplay: cs('.e57-mbrand') ? cs('.e57-mbrand').display : 'none',
                    mheroDisplay: cs('.e57-mhero') ? cs('.e57-mhero').display : 'none',
                    sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,
                    sh: document.documentElement.scrollHeight, ch: document.documentElement.clientHeight,
                    cardBg: cs('.e57-card').backgroundColor, titleColor: cs('.e17-title').color,
                    mbrandColor: cs('.e57-mbrand') ? cs('.e57-mbrand').color : '',
                    mbrandDeco: cs('.e57-mbrand') ? cs('.e57-mbrand').textDecorationLine : ''
                  };
                }""")

            desc_ctx = make_ctx('desktop')
            page = desc_ctx.new_page()

            def t_desktop_layout():
                open_gate(page, srv.base)
                L = layout(page)
                eq(L['brandDisplay'], 'flex', '桌面左栏应显示')
                eq(L['mbrandDisplay'], 'none', '桌面不显示手机品牌条')
                ok(L['brand']['w'] >= 420, '左栏太窄: %s' % L['brand'])
                ok(L['card']['x'] >= L['brand']['right'] - 1, '卡片应位于左栏右侧: %s' % L)
                ok(380 <= L['card']['w'] <= 470, '卡片宽度异常: %s' % L['card'])
                ok(abs((L['card']['x'] + L['card']['w']/2) - (L['pane']['x'] + L['pane']['w']/2)) < 3, '卡片应在右栏水平居中')
                ok(L['card']['y'] > 60 and L['card']['bottom'] < 900, '卡片未完整落在首屏: %s' % L['card'])
                ok(L['sw'] <= L['cw'] + 1, '桌面横向溢出: %s' % L)
                ok(page.locator('.e57-tabs').count() == 0, '默认配置不应出现登录方式标签')
                eq(page.locator('.e57-go').inner_text().strip(), '登录', '默认按钮文案')
                ok(page.locator('.e57-site-link').get_attribute('href') == '/landing.html', '官网链接地址')
                # 首屏动效元素已落定
                ok(page.evaluate("() => getComputedStyle(document.querySelector('.e57-card')).opacity") == '1', '卡片入场后应完全不透明')
                # 键盘顺序：邮箱 → 密码 → 密码可见按钮 → 提交
                page.locator('#e17Email').focus()
                page.keyboard.press('Tab'); eq(page.evaluate("() => document.activeElement.id"), 'e17Pass', 'Tab 应到密码框')
                page.keyboard.press('Tab'); eq(page.evaluate("() => document.activeElement.id"), 'e17PassToggle', 'Tab 应到密码可见按钮')
                page.keyboard.press('Tab'); ok('e57-go' in (page.evaluate("() => document.activeElement.className") or ''), 'Tab 应到登录按钮')
                page.screenshot(path=str(SHOTS / 'account-desktop.png'))
            test('账号页桌面：双栏布局、卡片居中无溢出、品牌与官网链接齐全、键盘顺序正确', t_desktop_layout)

            def t_password_and_error():
                # 密码可见切换
                eq(page.locator('#e17Pass').get_attribute('type'), 'password', '初始密码框类型')
                eq(page.locator('#e17PassToggle').get_attribute('aria-pressed'), 'false', '初始 aria-pressed')
                page.locator('#e17Pass').fill('example-password')
                page.locator('#e17PassToggle').click()
                eq(page.locator('#e17Pass').get_attribute('type'), 'text', '点击后应显示密码')
                eq(page.locator('#e17PassToggle').get_attribute('aria-pressed'), 'true', '显示后 aria-pressed')
                eq(page.locator('#e17PassToggle').get_attribute('aria-label'), '隐藏密码', '显示后 aria-label')
                ok('is-on' in (page.locator('#e17PassToggle').get_attribute('class') or ''), '显示后按钮应有 is-on')
                eq(page.evaluate("() => document.activeElement.id"), 'e17Pass', '切换后焦点应回到密码框')
                page.locator('#e17PassToggle').click()
                eq(page.locator('#e17Pass').get_attribute('type'), 'password', '再次点击应隐藏密码')
                eq(page.locator('#e17PassToggle').get_attribute('aria-pressed'), 'false', '隐藏后 aria-pressed')
                # 错误口令：显示错误、按钮恢复并清理加载态
                page.locator('#e17Email').fill('admin')
                page.locator('#e17Pass').fill('wrong-password-123')
                page.locator('.e57-go').click()
                page.wait_for_selector('#e17Err:not([hidden])', timeout=6000)
                ok(len(page.locator('#e17Err').inner_text().strip()) >= 2, '错误提示为空')
                ok(page.locator('.e57-go').is_enabled(), '错误后登录按钮应恢复可点')
                eq(page.locator('.e57-go').get_attribute('data-busy'), None, '错误后应移除 data-busy')
                eq(page.locator('#e17Gate').count(), 1, '错误口令不应离开门禁')
                page.screenshot(path=str(SHOTS / 'account-desktop-error.png'))
                # 错误提示后切到成功登录（真实管理员凭据）
                page.locator('#e17Pass').fill(srv.token)
                page.locator('.e57-go').click()
                page.wait_for_selector('#e17Gate', state='detached', timeout=9000)
                page.wait_for_timeout(500)
                page.reload(wait_until='domcontentloaded')
                page.wait_for_timeout(1400)
                eq(page.locator('#e17Gate').count(), 0, '登录后刷新不应再次出现门禁')
                ok(page.locator('.topbar').count() > 0 and page.locator('.topbar').is_visible(), '登录后应进入主界面')
                page.screenshot(path=str(SHOTS / 'account-after-login.png'))
            test('账号页登录：密码可见切换、错误口令提示与按钮复位、管理员登录后门禁消失', t_password_and_error)
            desc_ctx.close()

            def t_mobile():
                ctx = make_ctx('mobile', viewport={'width': 390, 'height': 844}, has_touch=True)
                pg = ctx.new_page(); open_gate(pg, srv.base)
                L = layout(pg)
                eq(L['brandDisplay'], 'none', '手机应隐藏左栏')
                eq(L['mbrandDisplay'], 'flex', '手机应显示品牌条')
                eq(L['mheroDisplay'], 'block', '手机应显示品牌标题')
                ok(L['card']['x'] >= 10 and L['card']['right'] <= 380, '手机卡片边距异常: %s' % L['card'])
                ok(L['card']['w'] >= 330, '手机卡片过窄: %s' % L['card'])
                ok(L['sw'] <= L['cw'] + 1, '手机横向溢出: %s' % L)
                ok(L['mbrandColor'] not in ('rgb(0, 0, 238)', 'rgb(85, 26, 139)'), '手机品牌链接应为正文色: ' + L['mbrandColor'])
                eq(L['mbrandDeco'], 'none', '手机品牌链接不应有下划线')
                # 触控尺寸
                eye = pg.locator('#e17PassToggle').bounding_box()
                ok(eye['width'] >= 32 and eye['height'] >= 32, '密码可见按钮触控区域过小: %s' % eye)
                go = pg.locator('.e57-go').bounding_box(); ok(go['height'] >= 44, '登录按钮高度不足: %s' % go)
                pg.locator('#e17Pass').fill('mobile-password'); pg.locator('#e17PassToggle').tap()
                eq(pg.locator('#e17Pass').get_attribute('type'), 'text', '手机点按应显示密码')
                pg.screenshot(path=str(SHOTS / 'account-mobile.png'))
                ctx.close()
            test('账号页手机 390×844：单列 + 品牌标题、无横向溢出、品牌色正确、触控目标达标', t_mobile)

            def t_dark_and_reduced():
                ctx = make_ctx('dark')
                pg = ctx.new_page(); open_gate(pg, srv.base)
                light_bg = layout(pg)['cardBg']
                pg.evaluate("() => { document.documentElement.dataset.theme = 'dark'; }")
                pg.wait_for_timeout(350)
                D = layout(pg)
                ok(D['cardBg'] != light_bg, '暗色主题下卡片底色应变化: %s' % D['cardBg'])
                ok(D['titleColor'] != '', '暗色主题标题颜色应存在')
                ok(D['card']['w'] > 380 and D['sw'] <= D['cw'] + 1, '暗色主题布局异常')
                pg.screenshot(path=str(SHOTS / 'account-dark.png'))
                ctx.close()
                ctx = make_ctx('reduced', reduced_motion='reduce')
                pg = ctx.new_page(); open_gate(pg, srv.base)
                names = pg.evaluate("""() => [' .e57-card', '.e57-folder', '.e57-stamp'].map(s => getComputedStyle(document.querySelector(s.trim())).animationName)""")
                ok(all(n == 'none' for n in names), 'reduced-motion 下应关闭账号页入场动画: %s' % names)
                pg.locator('#e17Pass').fill('reduced-password'); pg.locator('#e17PassToggle').click()
                eq(pg.locator('#e17Pass').get_attribute('type'), 'text', 'reduced-motion 下交互应正常')
                pg.screenshot(path=str(SHOTS / 'account-reduced.png'))
                ctx.close()
            test('账号页主题：暗色主题底色/文字切换正常，reduced-motion 关闭入场动画且交互可用', t_dark_and_reduced)

            # ── 完整邮件配置：四标签 ─────────────────────────────
            ext_before = len(ext_reqs)
            c2 = make_ctx('email')
            p2 = c2.new_page()
            stub_hits = []
            def turnstile_route(route):
                stub_hits.append(route.request.url)
                route.fulfill(status=200, content_type='application/javascript',
                              body="window.turnstile={render:function(s){var el=document.querySelector(s);if(el)el.innerHTML='<div style=\"width:300px;height:65px\"></div>';return 1;},reset:function(){},remove:function(){}};")
            p2.route('https://challenges.cloudflare.com/**', turnstile_route)

            def thumb_geom():
                return p2.evaluate("""() => {
                  const t = document.querySelector('.e57-tab-thumb');
                  const a = document.querySelector('.e57-tabs button.is-active');
                  const tr = t.getBoundingClientRect(), ar = a.getBoundingClientRect();
                  return { tw: tr.width, tx: tr.x, aw: ar.width, ax: ar.x, active: a.dataset.mode, transform: getComputedStyle(t).transform };
                }""")

            def wait_thumb_ready(pg, timeout=3000):
                pg.wait_for_function("""() => {
                  const t = document.querySelector('.e57-tab-thumb');
                  const a = document.querySelector('.e57-tabs button.is-active');
                  if (!t || !a) return false;
                  const tr = t.getBoundingClientRect(), ar = a.getBoundingClientRect();
                  return Math.abs(tr.x - ar.x) <= 1.5 && Math.abs(tr.width - ar.width) <= 1.5;
                }""", timeout=timeout)

            def t_email_tabs():
                open_gate(p2, mail.base)
                btns = p2.locator('.e57-tabs button')
                eq(btns.count(), 4, '完整邮件配置应出现 4 个标签')
                texts = [btns.nth(i).inner_text().strip() for i in range(4)]
                eq(texts, ['密码登录', '邮件验证码', '重置密码', '创建账户'], '标签文案')
                p2.wait_for_function("() => !!window.turnstile", timeout=6000)
                p2.wait_for_timeout(350)
                g1 = thumb_geom()
                eq(g1['active'], 'login', '默认激活')
                ok(g1['tw'] > 40 and abs(g1['tw'] - g1['aw']) <= 1.5, '滑块宽度未对齐激活标签: %s' % g1)
                ok(abs(g1['tx'] - g1['ax']) <= 1.5, '滑块位移未对齐激活标签: %s' % g1)
                # 邮件验证码
                btns.nth(1).click(); wait_thumb_ready(p2)
                g2 = thumb_geom(); eq(g2['active'], 'otp', '切换到邮件验证码')
                ok(g2['tx'] > g1['tx'] + 20, '滑块应向右移动: %s -> %s' % (g1, g2))
                ok(g2['tw'] > 40 and abs(g2['tw'] - g2['aw']) <= 1.5, 'otp 滑块宽度: %s' % g2)
                ok(not p2.locator('#e17PasswordLabel').is_visible(), 'otp 模式应隐藏密码框')
                ok(p2.locator('#e17CodeLabel').is_visible(), 'otp 模式应显示验证码框')
                ok(p2.locator('#e17MailState').is_visible() and '验证码' in p2.locator('#e17MailState').inner_text(), 'otp 应显示邮件状态提示')
                ok('验证码登录' in p2.locator('.e57-go').inner_text(), 'otp 按钮文案')
                page_txt = p2.locator('#e17Email').get_attribute('placeholder'); eq(page_txt, '邮箱地址', 'otp 邮箱占位')
                ok(p2.locator('#e17CaptchaWrap').is_visible(), 'otp 应显示人机验证容器')
                p2.screenshot(path=str(SHOTS / 'account-email-otp.png'))
                # 重置密码
                btns.nth(2).click(); wait_thumb_ready(p2)
                g3 = thumb_geom(); eq(g3['active'], 'reset', '切换到重置密码')
                ok(g3['tx'] > g2['tx'] + 20, '滑块继续右移')
                ok(p2.locator('#e17PasswordLabel').is_visible(), '重置模式应显示新密码框')
                eq(p2.locator('#e17PasswordLabel').inner_text().strip().split('\n')[0], '新密码', '重置模式密码标签')
                eq(p2.locator('#e17Pass').get_attribute('placeholder'), '至少 10 个字符', '重置密码占位')
                ok('确认重置密码' in p2.locator('.e57-go').inner_text(), '重置按钮文案')
                ok(p2.locator('#e17CodeLabel').is_visible(), '重置模式应显示验证码框')
                # 创建账户
                btns.nth(3).click(); wait_thumb_ready(p2)
                g4 = thumb_geom(); eq(g4['active'], 'register', '切换到创建账户')
                ok(g4['tx'] > g3['tx'] + 20, '滑块继续右移')
                eq(p2.locator('#e17PasswordLabel').inner_text().strip().split('\n')[0], '密码', '创建账户密码标签')
                eq(p2.locator('#e17Email').get_attribute('placeholder'), '邮箱地址', '注册邮箱占位')
                ok('验证邮箱并创建账户' in p2.locator('.e57-go').inner_text(), '注册按钮文案')
                # 密码可见切换后切换模式应重置为 password
                p2.locator('#e17PassToggle').click(); eq(p2.locator('#e17Pass').get_attribute('type'), 'text', '切模式前显示密码')
                # 回到密码登录
                btns.nth(0).click(); wait_thumb_ready(p2)
                g5 = thumb_geom(); eq(g5['active'], 'login', '回到密码登录')
                ok(g5['tx'] < g2['tx'] - 20, '滑块应回到左侧: %s' % g5)
                ok(abs(g5['tx'] - g1['tx']) <= 2 and abs(g5['tw'] - g1['tw']) <= 2, '滑块应回到初始位置: %s vs %s' % (g5, g1))
                eq(p2.locator('#e17Pass').get_attribute('type'), 'password', '切换模式应重置密码可见状态')
                eq(p2.locator('#e17PassToggle').get_attribute('aria-pressed'), 'false', '切换模式后 aria-pressed 应复位')
                eq(p2.locator('#e17Email').get_attribute('placeholder'), '邮箱 / 管理员账户名', '登录邮箱占位')
                ok(not p2.locator('#e17CodeLabel').is_visible(), '登录模式应隐藏验证码')
                ok(not p2.locator('#e17CaptchaWrap').is_visible(), '登录模式应隐藏人机验证')
                p2.set_viewport_size({'width': 1440, 'height': 900}); wait_thumb_ready(p2)
                g6 = thumb_geom(); ok(abs(g6['tw'] - g6['aw']) <= 1.5, 'resize 后滑块宽度应保持对齐: %s' % g6)
                p2.screenshot(path=str(SHOTS / 'account-email-tabs.png'))
                ok(len(stub_hits) == 1, '人机验证脚本应由本地 stub 提供一次: %s' % stub_hits)
            test('账号页四标签：滑块位移/宽度对齐、字段显隐与文案、模式切换重置密码可见、resize 重算', t_email_tabs)
            c2.close()

            def t_email_mobile():
                ctx = make_ctx('email-mobile', viewport={'width': 390, 'height': 844}, has_touch=True)
                pg = ctx.new_page()
                pg.route('https://challenges.cloudflare.com/**', lambda r: r.fulfill(status=200, content_type='application/javascript',
                    body="window.turnstile={render:function(s){var el=document.querySelector(s);if(el)el.innerHTML='<div style=\"width:300px;height:65px\"></div>';return 1;},reset:function(){},remove:function(){}};"))
                open_gate(pg, mail.base)
                eq(pg.locator('.e57-tabs button').count(), 4, '手机应显示 4 个标签')
                sw = pg.evaluate("() => ({doc: document.documentElement.scrollWidth, iw: innerWidth, tabsW: document.querySelector('.e57-tabs').clientWidth, tabsSW: document.querySelector('.e57-tabs').scrollWidth})")
                ok(sw['doc'] <= sw['iw'] + 1, '手机标签页横向溢出: %s' % sw)
                # 依次点击，四个标签都可见可点
                for i, mode in enumerate(['otp', 'reset', 'register', 'login']):
                    btn = pg.locator('.e57-tabs button').nth(i + 1 if i < 3 else 0)
                    btn.tap(); pg.wait_for_timeout(340)
                    eq(pg.locator('.e57-tabs button.is-active').get_attribute('data-mode'), mode, f'手机点击 {mode}')
                btn = pg.locator('.e57-tabs button').nth(3); btn.tap(); pg.wait_for_timeout(380)
                pg.locator('#e17PassToggle').tap()
                eq(pg.locator('#e17Pass').get_attribute('type'), 'text', '手机注册模式密码切换')
                pg.screenshot(path=str(SHOTS / 'account-email-mobile.png'))
                ctx.close()
            test('账号页手机四标签：无页面横向溢出、逐个可点、模式与激活态同步', t_email_mobile)

            browser.close()

        # 外部网络请求：仅允许被本地 stub 拦截的 Turnstile 脚本域名
        bad_ext = [u for u in ext_reqs[ext_before:] if not u.split(':', 1)[1].startswith('https://challenges.cloudflare.com/')]
        first_ext = [u for u in ext_reqs[:ext_before] if not u.split(':', 1)[1].startswith('https://challenges.cloudflare.com/')]
        ok(not first_ext, '账号页出现意外外部请求: ' + str(first_ext[:5]))
        ok(not bad_ext, '邮件配置账号页出现意外外部请求: ' + str(bad_ext[:5]))
        ok(not errors, '页面脚本错误: ' + str(errors[:5]))
        print('✓ 资源与错误：零 pageerror，外部请求仅本地 stub 的 Turnstile 脚本')
        results.append(('资源与错误', True, ''))
    finally:
        srv.stop(); mail.stop()

    failed = [r for r in results if not r[1]]
    print('\n%d/%d 通过' % (len(results) - len(failed), len(results)))
    if failed:
        for n, _, e in failed:
            print('FAIL', n, '::', e)
        sys.exit(1)


if __name__ == '__main__':
    main()
