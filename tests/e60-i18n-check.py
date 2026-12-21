#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E60 全量中英文双语 + 网页端语言切换验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e60-i18n-check.py
覆盖：页面语言按钮与内联词典完整性、词条占位符与英文纯度、英文文档镜像与可点击互链、
      官网桌面/手机切换与往返原文恢复、账号门禁切换、主界面切换与刷新持久化、
      动态节点翻译与文件预览不翻译、公共版切换、零可见残留中文、零 pageerror、本次截图。
"""
import json, os, re, shutil, socket, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GH = Path(os.environ.get('E60_GH_MIRROR', '/home/user/gh-yunshu-release'))
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e60-bilingual'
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
        import traceback; traceback.print_exc(limit=5)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class LocalServer:
    """隔离临时服务器：账户版 / 公共版。"""
    def __init__(self, name, extra=None):
        self.name = name
        self.token = 'e60-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e60-' + name + '-' + str(os.getpid()))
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
            'YUNSHU_ACCESS_MODE': cfg['accessMode'], 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '1'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(140):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError('server not healthy: ' + self.name)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        shutil.rmtree(self.tmp, ignore_errors=True)


CJK_JS = """(rootSel) => {
  const root = (rootSel && document.querySelector(rootSel)) || document.body;
  const re = /[\\u3400-\\u9fff\\uf900-\\ufaff]/;
  const skip = el => el.closest && el.closest('[data-ys-no-i18n], script, style, noscript, textarea');
  const out = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
  let n;
  while ((n = walker.nextNode())) {
    const p = n.parentElement;
    if (!p || skip(p)) continue;
    const cs = getComputedStyle(p);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const b = p.getBoundingClientRect();
    if (b.width === 0 && b.height === 0) continue;
    if (p.offsetParent === null && cs.position !== 'fixed') continue;
    const t = (n.nodeValue || '').replace(/\\s+/g, ' ').trim();
    if (t && re.test(t)) out.push({tag: p.tagName, cls: (p.className || '').toString().slice(0, 40), text: t.slice(0, 140)});
  }
  for (const el of [root, ...root.querySelectorAll('*')]) {
    if (skip(el)) continue;
    for (const a of ['placeholder', 'title', 'aria-label', 'alt', 'aria-description']) {
      const v = el.getAttribute && el.getAttribute(a);
      if (v && re.test(v)) {
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        const b = el.getBoundingClientRect();
        if (b.width === 0 && b.height === 0) continue;
        out.push({tag: el.tagName + '@' + a, cls: (el.className || '').toString().slice(0, 40), text: v.slice(0, 140)});
      }
    }
  }
  return out;
}"""

EXTRACT_DICT_JS = """(page) => {
  const h = document.documentElement.outerHTML;
  const m = h.match(/const DICT = (\\{[\\s\\S]*?\\});\\n  const ATTRS/);
  return m ? m[1] : null;
}"""


def load_embedded_dict(path):
    text = Path(path).read_text(encoding='utf-8')
    m = re.search(r'const DICT = (\{.*?\});\n  const ATTRS', text, re.S)
    ok(m, f'{path} 缺少内联 DICT')
    return json.loads(m.group(1))


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = LocalServer('acct')
    pub = LocalServer('pub', {'accessMode': 'public'})
    page_errors = []
    console_errors = []
    ext_reqs = []

    # ---------- static tests ----------
    def t_controls_and_engine():
        idx = (ROOT / 'index.html').read_text(encoding='utf-8')
        land = (ROOT / 'landing.html').read_text(encoding='utf-8')
        ok('id="langToggle"' in land and 'data-ys-lang-toggle' in land, 'landing 语言按钮')
        ok('id="langBtn"' in idx and 'class="e57-lang"' in idx, 'index 顶栏/门禁语言按钮')
        ok('id="ys-i18n-engine"' in idx and 'id="ys-i18n-engine"' in land, '两页均应内联翻译引擎')
        ok('/*__YS_DICT__*/' not in idx and '/*__YS_DICT__*/' not in land, '词典占位符应已替换')
        ok('window.YunshuI18n' in idx and 'window.YunshuI18n' in land, '引擎应暴露调试接口')
        # 不应新增外部脚本/样式依赖
        for name, h in [('index', idx), ('landing', land)]:
            srcs = re.findall(r'<script[^>]+src="([^"]+)"', h)
            ok(all(not s.startswith('http') for s in srcs), f'{name} 不应引入外链脚本: {srcs}')
        ok('https://api.tokenrouter' not in idx and 'https://api.tokenrouter' not in land, '页面不应夹带外部接口')

    test('页面语言按钮与内联翻译引擎存在且无外链依赖', t_controls_and_engine)

    def t_dict_integrity():
        ld = load_embedded_dict(ROOT / 'landing.html')
        ix = load_embedded_dict(ROOT / 'index.html')
        ok(len(ld) >= 250, f'landing 词条不足: {len(ld)}')
        ok(len(ix) >= 1390, f'index 词条不足: {len(ix)}')
        cjk = re.compile(r'[\u3400-\u9fff]')
        for name, d in [('landing', ld), ('index', ix)]:
            bad_cjk = [k for k, v in d.items() if not isinstance(v, str) or not v.strip() or cjk.search(v)]
            ok(not bad_cjk, f'{name} 存在英文值含中文/为空: {bad_cjk[:5]}')
            bad_ph = [k for k, v in d.items() if v.count('@@') != k.count('@@')]
            ok(not bad_ph, f'{name} 占位符数量不一致: {bad_ph[:5]}')
        for k, v in [('我的文件', 'My files'), ('回收站', 'Trash'), ('欢迎回到云枢', 'Welcome back to Yunshu'), ('公共空间', 'Public Space')]:
            eq(ix.get(k), v, f'index 必选词条 {k}')
        ok(ld.get('云枢 YUNSHU · 把文件收进有秩序的档案馆', '').startswith('YUNSHU'), 'landing title 词条')
        ok(not any('Cloud Hub' in v for v in ld.values()) and not any('Cloud Hub' in v for v in ix.values()), '品牌名应为 Yunshu')

    test('内联中英词典覆盖完整、占位符一致且无中文残留/错译品牌', t_dict_integrity)

    def t_docs_pairs():
        pairs = [
            ('README.md', 'README.en.md'), ('README-双版本.md', 'README-双版本.en.md'),
            ('双版本说明.md', '双版本说明.en.md'), ('邮件验证码配置.md', '邮件验证码配置.en.md'),
            ('CHANGELOG.md', 'CHANGELOG.en.md'),
        ]
        for name in ['RELEASE_v1.0.0.md', 'RELEASE_v1.0.1.md', 'RELEASE_v1.0.2.md', 'RELEASE_v1.0.3.md', 'RELEASE_v1.1.0.md']:
            pairs.append((f'docs/{name}', f'docs/en/{name}'))
        pairs += [('docs/功能介绍.md', 'docs/en/features.md'), ('docs/设备端配置教程.md', 'docs/en/device-setup.md')]
        if GH.exists():
            for sub in ['releases', 'validation']:
                for f in sorted((GH / 'docs' / sub).iterdir()):
                    if f.is_file():
                        pairs.append((f'docs/{sub}/{f.name}', f'docs/en/{sub}/{f.name}'))
        # 仓库检出（如 GitHub Actions）没有本机历史发布镜像时，仅校验仓库内实际存在的成对文档，避免依赖 /home/user 环境。
        docbase = GH if GH.exists() else ROOT
        pairs = [(cn, en) for cn, en in pairs if (docbase / cn).exists() and (docbase / en).exists()]
        ok(len(pairs) >= (24 if GH.exists() else 3), f'文档配对数不足: {len(pairs)}')
        for cn, en in pairs:
            cp, ep = docbase / cn, docbase / en
            ok(cp.exists(), f'缺中文原稿 {cn}')
            ok(ep.exists(), f'缺英文译稿 {en}')
            ct, et = cp.read_text(encoding='utf-8'), ep.read_text(encoding='utf-8')
            if cn.endswith('.md'):
                ok('**简体中文**' in ct and '[English](' in ct, f'{cn} 缺中文侧切换头')
                ok('[简体中文](' in et and '**English**' in et, f'{en} 缺英文侧切换头')
                # 提取互相链接并解析
                def link_of(text, label):
                    m = re.search(r'\[' + re.escape(label) + r'\]\(([^)#]+)', text)
                    return m.group(1) if m else None
                l_en = link_of(ct, 'English'); l_cn = link_of(et, '简体中文')
                ok(l_en and (cp.parent / l_en).resolve() == ep.resolve(), f'{cn}→English 链接错误 {l_en}')
                ok(l_cn and (ep.parent / l_cn).resolve() == cp.resolve(), f'{en}→简体中文 链接错误 {l_cn}')
                # 英文纯度 & 结构
                cjk_ratio = len(re.findall(r'[\u4e00-\u9fff]', et)) / max(1, len(et))
                ok(cjk_ratio < 0.03, f'{en} 残留中文比例过高 {cjk_ratio:.3f}')
                ok(len(et) > max(120, len(ct) * 0.45), f'{en} 译文过短')
                ok(len(re.findall(r'^#{1,4} ', et, re.M)) >= max(1, len(re.findall(r'^#{1,4} ', ct, re.M)) - 2), f'{en} 标题结构丢失')
                ok(et.count('```') >= ct.count('```') - 2, f'{en} 代码块丢失')
            else:
                ok('English' in et and '简体中文' in et, f'{en} 缺双语说明行')
        # 生产目录同步根英文文档
        for name in ['README.en.md', 'CHANGELOG.en.md', 'README-双版本.en.md', '双版本说明.en.md', '邮件验证码配置.en.md']:
            ok((ROOT / name).exists(), f'生产目录缺 {name}')
        ok((ROOT / 'CHANGELOG.en.md').read_text(encoding='utf-8').count('\n') > 150, 'CHANGELOG.en.md 内容过短')

    test('GitHub 文档双语镜像齐全、可点击互链解析正确、英文译文结构完整', t_docs_pairs)

    def t_landing_static_assets():
        # 官网内容截图检查用：不应改变原始中文字符串
        land = (ROOT / 'landing.html').read_text(encoding='utf-8')
        ok('把散落的文件，' in land and '查看部署方式' in land, '中文源文案应保留（供切回中文）')
        ok('id="langToggle" type="button" data-ys-lang-toggle data-ys-no-i18n' in land, '按钮不应被二次翻译')

    test('源码保留中文原文且按钮排除二次翻译', t_landing_static_assets)

    # ---------- browser tests ----------
    try:
        srv.start(); pub.start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def new_page(label, w=1440, h=900, mobile=False):
                opts = {'viewport': {'width': w, 'height': h}}
                if mobile: opts['has_touch'] = True
                ctx = browser.new_context(**opts)
                pg = ctx.new_page()
                pg.on('pageerror', lambda e: page_errors.append(f'{label}: {e}'))
                def on_console(m):
                    if m.type == 'error' and '401' not in m.text and 'Failed to load resource' not in m.text:
                        console_errors.append(f'{label}: {m.text[:180]}')
                pg.on('console', on_console)
                def on_req(r):
                    u = r.url
                    if not (u.startswith(srv.base) or u.startswith(pub.base) or u.startswith('data:') or u.startswith('blob:')):
                        ext_reqs.append(f'{label}:{u}')
                pg.on('request', on_req)
                return ctx, pg

            # 1) 官网桌面：中文 -> 英文 -> 切回中文，验证往返恢复与刷新持久化
            def t_landing_desktop():
                ctx, pg = new_page('landing-desktop')
                pg.goto(srv.base + '/landing.html', wait_until='domcontentloaded'); pg.wait_for_timeout(500)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'zh', '默认中文')
                eq(pg.locator('#langToggle').inner_text().strip(), 'EN', '中文态按钮应为 EN')
                zh_h1 = pg.locator('.hero h1').inner_text().strip()
                ok('把散落的文件' in zh_h1, '中文 H1')
                zh_title = pg.title(); zh_static = pg.evaluate("() => ['.hero-copy', '#faq', '.closing'].map(s => { const e = document.querySelector(s); return e ? e.innerText : ''; })")
                pg.screenshot(path=str(SHOTS / 'landing-desktop-zh.png'))
                pg.locator('#langToggle').click(); pg.wait_for_timeout(350)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'en', '点击后应切到英文')
                eq(pg.evaluate('document.documentElement.lang'), 'en', 'html lang')
                eq(pg.evaluate('localStorage.getItem("yunshu.lang")'), 'en', 'localStorage 持久化')
                eq(pg.locator('#langToggle').inner_text().strip(), '中文', '英文态按钮应为 中文')
                en_h1 = pg.locator('.hero h1').inner_text().strip()
                ok('Bring scattered' in en_h1 and 'archive' in en_h1.lower(), '英文 H1: ' + en_h1)
                eq(pg.title(), 'YUNSHU · Your files, kept in quiet order', '英文 title')
                desc = pg.locator('meta[name="description"]').get_attribute('content') or ''
                ok('self-hosted cloud drive' in desc, '英文 meta description: ' + desc[:80])
                cjk = pg.evaluate(CJK_JS, 'body')
                ok(not cjk, '官网英文态可见中文残留: ' + str(cjk[:4]))
                pg.screenshot(path=str(SHOTS / 'landing-desktop-en-hero.png'))
                # 滚动各段触发入场并截图
                for anchor, fname in [('#flow', 'landing-desktop-en-flow.png'), ('#features', 'landing-desktop-en-features.png'), ('#versions', 'landing-desktop-en-versions.png'), ('#deploy', 'landing-desktop-en-deploy.png'), ('#faq', 'landing-desktop-en-faq.png')]:
                    pg.locator(anchor).scroll_into_view_if_needed(); pg.wait_for_timeout(650)
                    pg.screenshot(path=str(SHOTS / fname))
                    cjk = pg.evaluate(CJK_JS, 'body')
                    ok(not cjk, f'{anchor} 英文态中文残留: {str(cjk[:4])}')
                pg.evaluate('window.scrollTo(0,0)'); pg.wait_for_timeout(200)
                # 切回中文，核对原文精确恢复
                pg.locator('#langToggle').click(); pg.wait_for_timeout(350)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'zh', '再次点击应回到中文')
                eq(pg.evaluate('document.documentElement.lang'), 'zh-CN', 'html lang 回中文')
                eq(pg.title(), zh_title, '中文 title 恢复')
                eq(pg.locator('.hero h1').inner_text().strip(), zh_h1, '中文 H1 恢复')
                zh_static2 = pg.evaluate("() => ['.hero-copy', '#faq', '.closing'].map(s => { const e = document.querySelector(s); return e ? e.innerText : ''; })")
                eq(zh_static2, zh_static, '切回中文后静态正文应与初始一致')
                ok('EN' == pg.locator('#langToggle').inner_text().strip(), '切回中文后按钮应为 EN')
                # ?lang=en 优先级 & 持久化
                pg.goto(srv.base + '/landing.html?lang=en', wait_until='domcontentloaded'); pg.wait_for_timeout(500)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'en', '?lang=en 应直接英文')
                ok('Bring scattered' in pg.locator('.hero h1').inner_text(), '?lang=en 页面英文')
                pg.goto(srv.base + '/landing.html?lang=zh', wait_until='domcontentloaded'); pg.wait_for_timeout(400)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'zh', '?lang=zh 应切回中文')
                ctx.close()

            test('官网桌面：语言切换、全页可见文本英文、往返原文精确恢复、?lang 与刷新持久化', t_landing_desktop)

            # 2) 官网手机：按钮可见可点，无横向溢出
            def t_landing_mobile():
                ctx, pg = new_page('landing-mobile', 390, 844, mobile=True)
                pg.goto(srv.base + '/landing.html', wait_until='domcontentloaded'); pg.wait_for_timeout(500)
                btn = pg.locator('#langToggle')
                ok(btn.is_visible(), '手机语言按钮应可见')
                box = btn.bounding_box(); ok(box and box['x'] >= 0 and box['x'] + box['width'] <= 390, f'语言按钮越界 {box}')
                pg.locator('#langToggle').click(); pg.wait_for_timeout(350)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'en', '手机点击切换')
                ok('Bring scattered' in pg.locator('.hero h1').inner_text(), '手机英文 H1')
                cjk = pg.evaluate(CJK_JS, 'body'); ok(not cjk, f'手机英文态中文残留: {cjk[:4]}')
                ov = pg.evaluate('() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})')
                ok(ov['sw'] <= ov['cw'] + 1, f'手机英文版横向溢出 {ov}')
                pg.screenshot(path=str(SHOTS / 'landing-mobile-en-hero.png'))
                pg.locator('#features').scroll_into_view_if_needed(); pg.wait_for_timeout(600)
                pg.screenshot(path=str(SHOTS / 'landing-mobile-en-features.png'))
                cjk = pg.evaluate(CJK_JS, 'body'); ok(not cjk, f'手机能力区中文残留: {cjk[:4]}')
                ctx.close()

            test('官网手机 390px：语言按钮可见、切换后无中文残留与横向溢出', t_landing_mobile)

            # 3) 账号门禁 + 登录后主界面
            def t_account_gate_and_main():
                ctx, pg = new_page('account')
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                pg.wait_for_function("() => document.documentElement.dataset.e57 === 'account-v2'", timeout=5000)
                pg.wait_for_timeout(900)
                eq(pg.locator('.e57-lang').count(), 1, '门禁语言按钮')
                ok('欢迎回到云枢' in pg.locator('.e57-card').inner_text(), '门禁默认中文')
                pg.screenshot(path=str(SHOTS / 'account-gate-zh.png'))
                pg.locator('.e57-lang').click(); pg.wait_for_timeout(300)
                gate_text = pg.locator('.e57-card').inner_text()
                ok('Welcome back to Yunshu' in gate_text and 'Sign in' in gate_text, '门禁英文标题/按钮: ' + gate_text[:80])
                eq(pg.locator('.e57-lang').inner_text().strip(), '中文', '门禁按钮切到 中文')
                cjk = pg.evaluate(CJK_JS, '#e17Gate'); ok(not cjk, f'门禁英文态中文残留: {cjk[:4]}')
                eq(pg.locator('#e17Email').get_attribute('placeholder'), 'Email / admin account name', '邮箱占位符')
                eq(pg.locator('#e17Pass').get_attribute('placeholder'), 'Enter your account password', '密码占位符')
                pg.screenshot(path=str(SHOTS / 'account-gate-en.png'))
                # 切回中文再切英文并登录
                pg.locator('.e57-lang').click(); pg.wait_for_timeout(250)
                ok('欢迎回到云枢' in pg.locator('.e57-card').inner_text(), '门禁切回中文')
                pg.locator('.e57-lang').click(); pg.wait_for_timeout(250)
                pg.locator('#e17Email').fill('admin'); pg.locator('#e17Pass').fill(srv.token)
                pg.locator('.e57-go').click()
                pg.wait_for_selector('#e17Gate', state='detached', timeout=9000)
                pg.wait_for_timeout(1400)
                top = pg.locator('.topbar').inner_text()
                ok('My files' in top and 'New folder' in top and 'Upload' in top, '主界面英文顶栏: ' + top.replace('\n', ' / ')[:100])
                eq(pg.locator('#langBtn').inner_text().strip(), '中文', '主界面语言按钮')
                side = pg.locator('.sidebar').inner_text()
                for word in ['My files', 'Recently used', 'Photos', 'My favorites', 'Trash', 'Transfer ledger', 'Storage']:
                    ok(word in side, f'侧栏英文缺少 {word}')
                cjk = pg.evaluate(CJK_JS, 'body'); ok(not cjk, f'主界面英文态中文残留: {cjk[:4]}')
                ph = pg.evaluate("() => { const el = document.querySelector('input[type=search], #searchInput, .search-input'); return el ? el.placeholder : ''; }")
                ok('Search' in ph or ph == '', f'搜索占位符英文: {ph}')
                pg.screenshot(path=str(SHOTS / 'account-main-en.png'))
                # 动态节点翻译 + 预览区跳过
                pg.evaluate("() => { const d=document.createElement('div'); d.id='e60dyn'; d.textContent='回收站'; document.body.appendChild(d); const p=document.createElement('div'); p.id='e60skip'; p.className='e22-md'; p.textContent='回收站'; document.body.appendChild(p); }")
                pg.wait_for_timeout(250)
                eq(pg.locator('#e60dyn').inner_text(), 'Trash', '动态节点应被 MutationObserver 翻译')
                eq(pg.locator('#e60skip').inner_text(), '回收站', '文件预览 .e22-md 不应被翻译')
                pg.evaluate("() => { document.getElementById('e60dyn').remove(); document.getElementById('e60skip').remove(); }")
                # 刷新后英文持久化
                pg.reload(wait_until='domcontentloaded'); pg.wait_for_timeout(1500)
                ok(pg.locator('#e17Gate').count() == 0, '刷新后应保持登录')
                eq(pg.evaluate('window.YunshuI18n.lang'), 'en', '刷新后仍英文')
                ok('My files' in pg.locator('.topbar').inner_text(), '刷新后主界面仍英文')
                # 切回中文
                pg.locator('#langBtn').click(); pg.wait_for_timeout(350)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'zh', '主界面切回中文')
                zh_top = pg.locator('.topbar').inner_text()
                ok('我的文件' in zh_top and '新建文件夹' in zh_top, '中文顶栏恢复: ' + zh_top.replace('\n', ' / ')[:80])
                ok('我的文件' in pg.locator('.sidebar').inner_text(), '中文侧栏恢复')
                eq(pg.evaluate('localStorage.getItem("yunshu.lang")'), 'zh', '切回中文应写回 localStorage')
                pg.screenshot(path=str(SHOTS / 'account-main-zh.png'))
                ctx.close()

            test('账号版：门禁切换与恢复、登录后主界面全英文、动态翻译、预览跳过、刷新持久化', t_account_gate_and_main)

            # 4) 公共版
            def t_public():
                ctx, pg = new_page('public')
                pg.goto(pub.base + '/', wait_until='domcontentloaded'); pg.wait_for_timeout(1400)
                ok(pg.locator('#langBtn').is_visible(), '公共版顶栏语言按钮应可见')
                pg.locator('#langBtn').click(); pg.wait_for_timeout(450)
                eq(pg.evaluate('window.YunshuI18n.lang'), 'en', '公共版切英文')
                body = pg.locator('body').inner_text()
                ok('My files' in body and 'New folder' in body, '公共版英文界面: ' + body.replace('\n', ' / ')[:100])
                cjk = pg.evaluate(CJK_JS, 'body'); ok(not cjk, f'公共版英文态中文残留: {cjk[:4]}')
                pg.screenshot(path=str(SHOTS / 'public-main-en.png'))
                pg.locator('#langBtn').click(); pg.wait_for_timeout(300)
                ok('我的文件' in pg.locator('.topbar').inner_text(), '公共版切回中文')
                ctx.close()

            test('公共投递版：顶栏语言切换、全英文界面与切回中文', t_public)

            # 5) 中文页面不应被破坏：手机账号主界面按钮可见
            def t_mobile_account_button():
                ctx, pg = new_page('account-mobile', 390, 844, mobile=True)
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000); pg.wait_for_timeout(900)
                box = pg.locator('.e57-lang').bounding_box()
                ok(pg.locator('.e57-lang').is_visible() and box and box['x'] + box['width'] <= 390, f'手机门禁语言按钮越界 {box}')
                pg.locator('.e57-lang').click(); pg.wait_for_timeout(300)
                cjk = pg.evaluate(CJK_JS, '#e17Gate'); ok(not cjk, f'手机门禁英文残留: {cjk[:4]}')
                ov = pg.evaluate('() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})')
                ok(ov['sw'] <= ov['cw'] + 1, f'手机门禁横向溢出 {ov}')
                pg.screenshot(path=str(SHOTS / 'account-gate-mobile-en.png'))
                ctx.close()

            test('手机 390px 账号门禁：语言按钮可见、英文无残留且无横向溢出', t_mobile_account_button)

            browser.close()

        def t_runtime_errors():
            ok(not page_errors, '存在 pageerror: ' + str(page_errors[:3]))
            ok(not console_errors, '存在 console error: ' + str(console_errors[:3]))
            ok(not ext_reqs, '存在外部请求: ' + str(ext_reqs[:5]))

        test('运行期零 pageerror、零控制台错误、零外部请求', t_runtime_errors)
    finally:
        srv.stop(); pub.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE60 i18n: {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()