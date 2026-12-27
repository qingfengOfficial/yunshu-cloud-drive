#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E87 文档与官网门面同步验收（静态文档链接/展示图 + Playwright 桌面/手机/公共版/reduced-motion）。
运行：python3 tests/e87-docs-landing-check.py
覆盖：README 系列与双版本说明本地链接/图片全部可达且包含 E86 能力基线；landing.html 同步 E86 功能并
      支持中英文切换（新能力文案无中文残留）；手机 390×844 无横向溢出；公共版 /site 可用且无令牌；
      reduced-motion 下 reveal 直接可见、能力卡 8 张；landing 零外部 URL/资源；输出本轮截图。
"""
import importlib.util, json, os, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e87-docs-landing'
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

def local_md_targets(md):
    out = []
    for m in re.findall(r'\]\(([^)]+)\)', md):
        t = m.strip()
        if not t or t.startswith('#') or t.startswith('http://') or t.startswith('https://') or t.startswith('mailto:'):
            continue
        t = t.split('#', 1)[0]
        if t:
            out.append(t)
    for m in re.findall(r'!\[[^\]]*\]\(([^)]+)\)', md):
        if m not in out and not m.startswith('http'):
            out.append(m)
    return out

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server('e87d', 'account')
    pub = Server('e87dp', 'public')
    errors = []
    reqs = []
    try:
        srv.start(); pub.start()

        def t_docs_static():
            docs = ['README.md', 'README.en.md', 'README-双版本.md', 'README-双版本.en.md', '双版本说明.en.md']
            for d in docs:
                raw = (ROOT / d).read_text(encoding='utf-8')
                ok(len(raw) > 1500, d + ' 过短')
                for tgt in local_md_targets(raw):
                    ok((ROOT / tgt).exists(), f'{d} 本地链接/图片不可达: {tgt}')
            zh = (ROOT / 'README.md').read_text(encoding='utf-8')
            en = (ROOT / 'README.en.md').read_text(encoding='utf-8')
            for kw in ['v2.2.0', 'E145', '四套独立设计语言', '传输中心 3.0', '调阅台 2.0', '通知中心 2.0', '文件审批', 'Passkey', 'TOTP', '私人保险箱', '离线 PWA', '回收站 2.0', '审计中心', 'WebDAV 2.0', '远程下载 2.0', '团队空间']:
                ok(kw in zh, 'README.md 缺少能力关键词: ' + kw)
            for kw in ['v2.2.0', 'E145', 'four independent design languages', 'Transfer Center 3.0', 'Review Desk 2.0', 'Notification Center 2.0', 'File Approvals', 'Passkey', 'TOTP', 'private vault', 'Offline PWA', 'Trash 2.0', 'Audit Center', 'WebDAV 2.0', 'Remote Downloads 2.0', 'Team Spaces']:
                ok(kw.lower() in en.lower(), 'README.en.md 缺少能力关键词: ' + kw)
            for stale in ['功能基线为 E57', 'the feature baseline is the E57 final acceptance']:
                ok(stale not in zh and stale not in en, 'README 仍保留过时基线: ' + stale)
            # 展示图真实存在且体积合理
            imgs = sorted((ROOT / 'docs' / 'assets').glob('*.png'))
            ok(len(imgs) >= 9, f'展示图数量不足: {len(imgs)}')
            for p in imgs:
                b = p.read_bytes()
                ok(b[:8] == b'\x89PNG\r\n\x1a\n' and len(b) > 20000, f'展示图异常: {p.name} {len(b)}')
            # 双版本文档包含新差异
            dual = (ROOT / 'README-双版本.md').read_text(encoding='utf-8')
            dual_en = (ROOT / 'README-双版本.en.md').read_text(encoding='utf-8')
            for kw in ['## 双版本差异', '传输中心 3.0', '/transfer/*', 'Passkey', '私人保险箱']:
                ok(kw in dual, 'README-双版本.md 缺少: ' + kw)
            for kw in ['## Dual-Edition Differences', 'Transfer Center 3.0', '/transfer/*', 'Passkey', 'private vault']:
                ok(kw.lower() in dual_en.lower(), 'README-双版本.en.md 缺少: ' + kw)
            notes = (ROOT / '双版本说明.en.md').read_text(encoding='utf-8')
            for kw in ['Transfer Center 3.0', 'WebDAV 2.0', 'start-both.sh', '/transfer/*']:
                ok(kw in notes, '双版本说明.en.md 缺少: ' + kw)
            # landing 静态基线
            raw = (ROOT / 'landing.html').read_text(encoding='utf-8')
            for kw in ['传输中心 3.0', '调阅台 2.0', 'Passkey / TOTP', '私人保险箱', '审计中心', '回收站 2.0', '离线 PWA']:
                ok(kw in raw, 'landing.html 缺少能力关键词: ' + kw)
            ok(not re.search(r'https?://', raw), 'landing.html 含外部 URL')
            ok(not re.search(r'<script[^>]+src=', raw, re.I), 'landing.html 含外部脚本')
            ok(not re.search(r'<link[^>]+rel=["\']stylesheet', raw, re.I), 'landing.html 含外部样式表')
            ok(not re.search(r'<img[^>]+src=', raw, re.I), 'landing.html 含图片请求')
            ok(raw.count('class="f-card') >= 8, '能力卡片数量异常')
        test('E87-A 文档静态：README/双版本说明本地链接与展示图全部可达，包含当前版本基线与 landing 自包含', t_docs_static)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def make_ctx(label, viewport=None, **extra):
                opts = {'viewport': viewport or {'width': 1440, 'height': 900}}
                opts.update(extra)
                ctx = browser.new_context(**opts)
                def attach(pg):
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    pg.on('request', lambda r: reqs.append({'label': label, 'url': r.url, 'type': r.resource_type}))
                    pg.on('response', lambda r: errors.append(f'{label}:http{r.status}:{r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                ctx.on('page', attach)
                return ctx

            def open_landing(pg, base, path='/landing.html'):
                pg.goto(base + path, wait_until='domcontentloaded')
                pg.wait_for_function("() => document.documentElement.classList.contains('js')", timeout=6000)
                pg.wait_for_timeout(600)

            def no_overflow(pg, label):
                v = pg.evaluate("""() => ({ doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, iw: window.innerWidth })""")
                ok(v['doc'] <= v['iw'] + 1 and v['body'] <= v['iw'] + 1, f'{label} 横向溢出: {v}')

            def t_desktop_en():
                ctx = make_ctx('desktop')
                pg = ctx.new_page()
                open_landing(pg, srv.base)
                no_overflow(pg, 'desktop')
                ok('云枢' in pg.title(), '官网标题异常: ' + pg.title())
                body = pg.locator('body').inner_text()
                zh_terms = ['传输中心 3.0 · 实时吞吐', '调阅台 2.0', '分享治理', '治理与协作', 'Passkey / TOTP', '私人保险箱']
                for t in zh_terms:
                    ok(t in body, '中文官网缺少: ' + t)
                ok(pg.locator('.f-card').count() == 8, '能力卡片应为 8 张')
                pg.screenshot(path=str(SHOTS / 'landing-desktop-hero.png'))
                pg.locator('#features').scroll_into_view_if_needed(); pg.wait_for_timeout(700)
                pg.evaluate("() => { document.querySelectorAll('.site-header,.skip-link').forEach(el => el.style.visibility='hidden'); }")
                pg.wait_for_timeout(120)
                pg.locator('#features').screenshot(path=str(SHOTS / 'landing-desktop-features.png'))
                pg.locator('#versions').scroll_into_view_if_needed(); pg.wait_for_timeout(700)
                pg.locator('#versions').screenshot(path=str(SHOTS / 'landing-desktop-versions.png'))
                pg.evaluate("() => { document.querySelectorAll('.site-header,.skip-link').forEach(el => el.style.visibility=''); }")
                # 切换到英文
                pg.evaluate("window.scrollTo(0, 0)"); pg.wait_for_timeout(300)
                pg.locator('#langToggle').click(); pg.wait_for_timeout(700)
                eq(pg.evaluate("document.documentElement.lang"), 'en', 'EN 切换后 html lang')
                facts = pg.locator('.hero-facts').inner_text()
                ok('Transfer Center 3.0 · Live throughput' in facts, '英文首屏事实未切换: ' + facts)
                feat = pg.locator('#features').inner_text()
                for t in ['Transfer Center 3.0', 'Review desk 2.0', 'Share governance', 'Governance & collaboration', 'Self-hosting & data security', 'Passkey / TOTP', 'private vault', 'Offline PWA', 'Remote downloads 2.0', 'Trash 2.0', 'Audit center']:
                    ok(t.lower() in feat.lower(), '英文能力区缺少: ' + t)
                ok(not re.search(r'[\u4e00-\u9fff]', feat), '英文能力区仍有中文残留: ' + str(re.findall(r'.{0,8}[\u4e00-\u9fff].{0,8}', feat)[:3]))
                vers = pg.locator('.version-grid').inner_text()
                for t in ['Passkey/TOTP', 'Transfer Center 3.0', 'WebDAV 2.0', 'Offline PWA', 'local policy and uploads']:
                    ok(t.lower() in vers.lower(), '英文双版本区缺少: ' + t)
                ok(not re.search(r'[\u4e00-\u9fff]', vers), '英文双版本区仍有中文残留: ' + str(re.findall(r'.{0,8}[\u4e00-\u9fff].{0,8}', vers)[:3]))
                faq3 = pg.locator('.faq-item').nth(2).text_content()
                ok('share hub adds pause/resume' in faq3, '英文 FAQ3 未包含分享治理说明')
                faq5 = pg.locator('.faq-item').nth(4).text_content()
                ok('AES-256-GCM' in faq5, '英文 FAQ5 未包含保险箱说明')
                pg.screenshot(path=str(SHOTS / 'landing-desktop-en.png'))
                pg.locator('#langToggle').click(); pg.wait_for_timeout(700)
                eq(pg.evaluate("document.documentElement.lang"), 'zh-CN', '切回中文后 html lang')
                ok('传输中心 3.0 · 实时吞吐' in pg.locator('.hero-facts').inner_text(), '切回中文首屏未恢复')
                ok('审计中心' in pg.locator('#features').inner_text(), '切回中文能力区未恢复')
                ctx.close()
            test('E87-B 官网桌面：中文同步 E86 能力地图，英文切换完整无中文残留并可切回，双版本列表与 FAQ 同步', t_desktop_en)

            def t_mobile_public():
                ctx = make_ctx('mobile', viewport={'width': 390, 'height': 844})
                pg = ctx.new_page()
                open_landing(pg, srv.base)
                no_overflow(pg, 'mobile')
                ok(pg.locator('#menuToggle').is_visible(), '手机菜单按钮不可见')
                ok(pg.locator('.hero-facts').is_visible(), '手机首屏事实不可见')
                pg.screenshot(path=str(SHOTS / 'landing-mobile-hero.png'))
                pg.locator('#features').scroll_into_view_if_needed(); pg.wait_for_timeout(700)
                no_overflow(pg, 'mobile-features')
                ok(pg.locator('.f-card').count() == 8, '手机能力卡片数量')
                pg.screenshot(path=str(SHOTS / 'landing-mobile-features.png'))
                # 手机切英文
                pg.evaluate("window.scrollTo(0, 0)"); pg.wait_for_timeout(250)
                pg.locator('#langToggle').click(); pg.wait_for_timeout(650)
                eq(pg.evaluate("document.documentElement.lang"), 'en', '手机 EN 切换')
                ok('Transfer Center 3.0 · Live throughput' in pg.locator('.hero-facts').inner_text(), '手机英文首屏未生效')
                no_overflow(pg, 'mobile-en')
                pg.screenshot(path=str(SHOTS / 'landing-mobile-en.png'))
                ctx.close()

                ctx2 = make_ctx('public', viewport={'width': 1440, 'height': 900})
                pp = ctx2.new_page()
                open_landing(pp, pub.base, '/site')
                no_overflow(pp, 'public')
                ok('云枢' in pp.title(), '公共版官网标题异常')
                ok('传输中心 3.0' in pp.locator('body').inner_text(), '公共版官网缺少新能力')
                ok(pub.token not in pp.content(), '公共版官网不应含访问令牌')
                pp.locator('#langToggle').click(); pp.wait_for_timeout(650)
                eq(pp.evaluate("document.documentElement.lang"), 'en', '公共版 EN 切换')
                pp.screenshot(path=str(SHOTS / 'landing-public.png'))
                ctx2.close()
            test('E87-C 手机 390×844 与公共版 /site：无横向溢出、菜单/中英文切换可用、公共版不含令牌', t_mobile_public)

            def t_reduced_assets():
                ctx = make_ctx('reduced', reduced_motion='reduce')
                pg = ctx.new_page()
                open_landing(pg, srv.base)
                no_overflow(pg, 'reduced')
                info = pg.evaluate("""() => ({
                    cards: document.querySelectorAll('.f-card').length,
                    allReveal: Array.from(document.querySelectorAll('.reveal')).every(e => e.classList.contains('is-in') || getComputedStyle(e).opacity === '1'),
                    cardOpacity: getComputedStyle(document.querySelector('.f-card')).opacity,
                    facts: document.querySelector('.hero-facts').innerText
                })""")
                ok(info['cards'] == 8, 'reduced-motion 能力卡数量')
                ok(info['allReveal'], 'reduced-motion 下 reveal 应直接可见')
                ok(info['cardOpacity'] == '1', 'reduced-motion 下卡片应可见: ' + str(info['cardOpacity']))
                ok('离线 PWA' in info['facts'], 'reduced-motion 下首屏事实异常: ' + str(info['facts']))
                pg.screenshot(path=str(SHOTS / 'landing-desktop-reduced.png'))
                ctx.close()
                # 文档展示图与 README 引用检查
                readme = (ROOT / 'README.md').read_text(encoding='utf-8') + (ROOT / 'README.en.md').read_text(encoding='utf-8')
                for m in re.findall(r'!\[[^\]]*\]\(([^)]+)\)', readme):
                    p = ROOT / m
                    ok(p.exists() and p.stat().st_size > 20000, 'README 展示图不可用: ' + m)
                ok((ROOT / 'docs' / 'assets' / 'showcase-landing.png').stat().st_size > 20000, 'showcase-landing 过小')
                ok((ROOT / 'docs' / 'assets' / 'yunshu-promo-real.png').stat().st_size > 20000, 'yunshu-promo-real 过小')
            test('E87-D reduced-motion 能力卡/首屏正常，README 展示图与 docs/assets 全部可用且体积正常', t_reduced_assets)

            browser.close()

        # 汇总零错误/零外链（给测试可读性单独列出，但归入最终断言）
        ok(not errors, '官网浏览器错误: ' + '; '.join(errors[:6]))
        external = [r['url'] for r in reqs if not r['url'].startswith(srv.base) and not r['url'].startswith(pub.base) and not r['url'].startswith('data:') and not r['url'].startswith('blob:')]
        ok(not external, '官网出现外部请求: ' + str(external[:5]))
    finally:
        srv.stop(); pub.stop()
        for p in Path(ROOT).glob('.tmp-e55-e87*'):
            try:
                import shutil; shutil.rmtree(p, ignore_errors=True)
            except Exception: pass

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE87 结果：{passed}/{len(results)} 通过；截图目录 {SHOTS}')
    sys.exit(0 if passed == len(results) else 1)

if __name__ == '__main__':
    main()
