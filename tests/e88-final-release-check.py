#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最终版验收（E88 → E130 星桥版 → E156 触感版）：release 元数据、官网版本标识、发布说明 PDF、源码包逐文件哈希对版 + 线上/浏览器。"""
import hashlib, importlib.util, json, re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e88-final-v2'
results = []
_spec = importlib.util.spec_from_file_location('e55_helpers', ROOT / 'tests' / 'e55-polish-check.py')
_e55 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_e55)
Server = _e55.Server
PDF = ROOT / 'docs' / '云枢网盘-v2.0.0-最终版发布说明.pdf'

def ok(cond, msg=''):
    if not cond: raise AssertionError(msg or 'assertion failed')
def eq(a, b, msg=''):
    if a != b: raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')
def sha(b): return hashlib.sha256(b).hexdigest()
def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=5)

def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server('e88a', 'account'); pub = Server('e88p', 'public')
    errors, reqs = [], []
    try:
        srv.start(); pub.start()

        def t_static():
            s = (ROOT / 'server.js').read_text(encoding='utf-8')
            for kw in ["edition:'Final'", "version:'2.5.0'", "baseline:'E159'", "codename:'编排'", "releasedAt:'2026-12-31'", 'ok: true, name: \'yunshu\', version: 8, release: RELEASE']:
                ok(kw in s, 'server.js 缺少: ' + kw)
            land = (ROOT / 'landing.html').read_text(encoding='utf-8')
            for kw in ['纸本档案美学的自托管网盘 · v2.5 编排版', '<span>v2.5 编排版</span>', 'v2.5 编排版包含哪些内容？', 'v2.5.0 编排版在 v2.4 演示版的演示', 'v2.5.0 Editorial Edition', 'v2.5 Editorial Edition', 'What is included in v2.5 Editorial Edition?', '四套独立设计语言', 'MCP']:
                ok(kw in land, 'landing.html 缺少: ' + kw)
            ok('E159' not in land and 'E88' not in land, '面向用户的 landing.html 不应暴露内部 E 编号')
            ok(not re.search(r'https?://', land), 'landing.html 含外部 URL')
            for f in ['README.md', 'README.en.md', 'CHANGELOG.md', 'CHANGELOG.en.md']:
                t = (ROOT / f).read_text(encoding='utf-8')
                ok('E159' in t and '2.5.0' in t, f + ' 未同步 E159/v2.5.0')
            ver = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
            for pj in ['package.json', '账户空间版/package.json', '公共投递版/package.json']:
                pkg = json.loads((ROOT / pj).read_text(encoding='utf-8'))
                eq(pkg.get('version'), ver, pj + ' version 与 VERSION 不一致')
                eq((pkg.get('scripts') or {}).get('start'), 'node server.js', pj + ' 缺少 start 脚本')
                ok('18' in str((pkg.get('engines') or {}).get('node', '')), pj + ' 未声明 Node >= 18')
            for docf in ['docs/源码包文件与配置说明.md', 'docs/en/PACKAGE-FILES-AND-CONFIG.md']:
                ok((ROOT / docf).exists(), '缺少文档: ' + docf)
            zh = (ROOT / 'README.md').read_text(encoding='utf-8')
            ok('docs/云枢网盘-v2.0.0-最终版发布说明.pdf' in zh, 'README 未链接最终版 PDF')
            ok((ROOT / 'docs/云枢网盘-v2.0.0-最终版发布说明.pdf').exists(), '最终版 PDF 不存在')
            for tgt in re.findall(r'\]\(([^)]+)\)', zh):
                if not tgt.startswith('http') and not tgt.startswith('#'):
                    ok((ROOT / tgt.split('#')[0]).exists(), 'README 链接不可达: ' + tgt)
            # PDF
            import pdfplumber
            ok(PDF.stat().st_size > 15000, 'PDF 体积过小')
            with pdfplumber.open(str(PDF)) as pdf:
                ok(len(pdf.pages) >= 5, f'PDF 页数不足: {len(pdf.pages)}')
                txt = '\n'.join(p.extract_text() or '' for p in pdf.pages)
            for kw in ['云枢网盘', 'v2.0.0 最终版发布说明', 'E88', '传输中心 3.0', '市场对标', '夸克网盘', '阿里云盘', 'Nextcloud', 'Cloudreve', '验证、交付与升级', '公开资料与引用链接', '边界与已知限制']:
                ok(kw in txt, 'PDF 缺少: ' + kw)
            ok('http' not in land, 'landing 不应出现 http')
            sums = list((ROOT / 'docs' / 'releases').glob('yunshu-drive-v2.5.0-*.zip.sha256'))
            zips = list((ROOT / 'docs' / 'releases').glob('yunshu-drive-v2.5.0-*.zip'))
            # 仓库检出（如 CI）不含发布 zip/sha 资产，此时跳过外部源码包核对；本地有包时仍逐文件哈希对版。
            if sums or zips:
                # 外部 SHA256SUMS + zip
                rel = ROOT / 'docs' / 'releases'
                sums = list(rel.glob('yunshu-drive-v2.5.0-*.zip.sha256'))
                ok(len(sums) == 1, f'源码包 sha256 文件数量: {len(sums)}')
                zips = list(rel.glob('yunshu-drive-v2.5.0-*.zip'))
                ok(len(zips) == 1, f'源码包数量: {len(zips)}')
                zp = zips[0]; ok(sums[0].stem == zp.name, 'sha256 文件名与 zip 不一致')
                recorded = sums[0].read_text().strip().split()[0]
                eq(recorded, sha(zp.read_bytes()), '外层 SHA256SUMS 与源码包哈希不一致')
                ok(zp.stat().st_size > 200000 and zp.stat().st_size < 25 * 1024 * 1024, '源码包体积异常')
                with zipfile.ZipFile(zp) as z:
                    names = set(z.namelist())
                    for req in ['package.json', '账户空间版/package.json', '公共投递版/package.json', 'server.js', 'mcp.js', 'mcp-client.js', 'index.html', 'landing.html', 'sw.js', 'README.md', 'README.en.md', 'CHANGELOG.md', 'CHANGELOG.en.md', 'LICENSE', 'NOTICE', 'RELEASE_NOTES.md', 'manifest.json', 'SHA256SUMS.txt', 'config.example.account.json', 'config.example.public.json', 'tools/e42-data-guard.js', 'tests/e88-final-release-check.py', 'tests/e130-mcp-check.py', 'tests/e130-mcp-ui-check.py', 'tests/e159-layout-polish-check.py', 'tests/e160-offline-probe-recovery-check.py', 'docs/云枢网盘-v2.0.0-最终版发布说明.pdf', 'docs/MCP支持.md', 'docs/en/MCP.md', 'docs/RELEASE_v2.5.0.md', 'docs/源码包文件与配置说明.md', 'docs/en/PACKAGE-FILES-AND-CONFIG.md', 'docs/assets/showcase-transfer.png', 'start-account.sh', 'start-public.sh', 'start-both.sh', 'ensure-up.sh', '账户空间版/mcp.js', '公共投递版/mcp-client.js']:
                        ok(req in names, '源码包缺少: ' + req)
                    for bad in ['config.json', 'config.account.json', 'config.public.json', 'data/', 'data-public/', 'logs/', 'e42-backups/', 'deploy/', '.tasks/', '__pycache__', '.tmp', 'docs/releases/']:
                        bad_hits = [n for n in names if n == bad or n.startswith(bad)]
                        ok(not bad_hits, f'源码包含不应打包内容 {bad}: {bad_hits[:3]}')
                    # 包内配置样例不含敏感值
                    for cf in ['config.example.account.json', 'config.example.public.json']:
                        c = json.loads(z.read(cf))
                        for k in ['token', 'emailApiKey', 'turnstileSecretKey', 'adminEmail', 'turnstileSiteKey']:
                            ok(not c.get(k), f'{cf} 敏感字段 {k} 未清空')
                    manifest = json.loads(z.read('manifest.json'))
                    eq(manifest['version'], '2.5.0', 'manifest version'); eq(manifest['baseline'], 'E159', 'manifest baseline')
                    eq(manifest['edition'], 'Final', 'manifest edition')
                    ok('yunshu-drive-v2.5.0' in manifest['package'], 'manifest package')
                    notes = z.read('RELEASE_NOTES.md').decode('utf-8')
                    for kw in ['v2.5.0 编排版', 'E159', '四套独立设计语言', '边界']:
                        ok(kw in notes, '包内 RELEASE_NOTES 缺少: ' + kw)
                    # 逐文件哈希对版：包内 SHA256SUMS 每一项 == zip 条目 == 工作副本
                    inner = {}
                    for line in z.read('SHA256SUMS.txt').decode('utf-8').splitlines():
                        if not line.strip(): continue
                        h, name = line.split(None, 1); inner[name.strip()] = h
                    ok(len(inner) >= 50, f'包内 SHA256SUMS 条目过少: {len(inner)}')
                    generated = {'RELEASE_NOTES.md', 'manifest.json', 'config.example.account.json', 'config.example.public.json'}
                    for name, h in inner.items():
                        ok(name in names, 'SHA256SUMS 条目不在 zip: ' + name)
                        eq(sha(z.read(name)), h, 'zip 内文件与 SHA256SUMS 不符: ' + name)
                        if name not in generated:
                            rootp = ROOT / name
                            ok(rootp.exists(), '工作副本缺少包内文件: ' + name)
                            eq(sha(rootp.read_bytes()), h, '工作副本与源码包不一致（包旧于源码）: ' + name)
                    # 源码核心文件必须一致
                    for core in ['server.js', 'index.html', 'landing.html', 'sw.js']:
                        ok(core in inner, '核心文件未列入 SHA256SUMS: ' + core)
            else:
                print('  · 未发现 docs/releases 源码包，跳过外部包哈希对版（CI checkout 模式）')
        test('E88-A 最终版静态：release 元数据、官网最终版标识、README/CHANGELOG、PDF 与源码包逐文件哈希对版 + 敏感/生产文件排除', t_static)

        def t_health():
            import urllib.request
            for s_, mode in [(srv, 'account'), (pub, 'public')]:
                with urllib.request.urlopen(s_.base + '/health') as r:
                    d = json.loads(r.read())
                eq(d.get('version'), 8, mode + ' schema version')
                rel = d.get('release') or {}
                eq(rel.get('name'), 'Yunshu Drive', mode + ' release.name')
                eq(rel.get('edition'), 'Final', mode + ' release.edition')
                eq(rel.get('version'), '2.5.0', mode + ' release.version')
                eq(rel.get('baseline'), 'E159', mode + ' release.baseline')
                eq(rel.get('codename'), '编排', mode + ' release.codename')
                eq(rel.get('releasedAt'), '2026-12-31', mode + ' release.releasedAt')
                eq(d['features'].get('transferCenter'), True, mode + ' transferCenter')
                eq(d['features'].get('transferPolicy'), mode == 'account', mode + ' transferPolicy')
                for path in ['/landing.html', '/landing', '/site']:
                    with urllib.request.urlopen(s_.base + path) as r:
                        body = r.read()
                    eq(r.status, 200, mode + ' ' + path)
                    eq(sha(body), sha((ROOT / 'landing.html').read_bytes()), mode + ' ' + path + ' 内容与本地不一致')
        test('E88-B 两版服务：/health 返回相同 release(v2.5.0 Editorial Edition/E159) 且 schema version=8，features 边界不变，三个官网路由 200 且与本地哈希一致', t_health)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path='/usr/local/bin/chromium', headless=True, args=['--no-sandbox'])
            def make_ctx(label, viewport=None, **extra):
                opts = {'viewport': viewport or {'width': 1440, 'height': 900}}; opts.update(extra)
                ctx = browser.new_context(**opts)
                def attach(pg):
                    pg.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
                    pg.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
                    pg.on('request', lambda r: reqs.append({'label': label, 'url': r.url}))
                    pg.on('response', lambda r: errors.append(f'{label}:http{r.status}:{r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                ctx.on('page', attach); return ctx
            def open_l(pg, base, path='/landing.html'):
                pg.goto(base + path, wait_until='domcontentloaded')
                pg.wait_for_function("() => document.documentElement.classList.contains('js')", timeout=6000)
                pg.wait_for_timeout(650)
            def no_overflow(pg, label):
                v = pg.evaluate("() => ({doc:document.documentElement.scrollWidth, body:document.body.scrollWidth, iw:window.innerWidth})")
                ok(v['doc'] <= v['iw'] + 1 and v['body'] <= v['iw'] + 1, f'{label} 横向溢出: {v}')

            def t_desktop():
                ctx = make_ctx('desktop'); pg = ctx.new_page(); open_l(pg, srv.base)
                no_overflow(pg, 'desktop')
                label = pg.locator('.hero-label').inner_text(); ok('v2.5 编排版' in label, '首屏未标编排版: ' + label)
                facts = pg.locator('.hero-facts').inner_text(); ok('v2.5 编排版' in facts and 'E159' not in facts, '首屏事实版本文案异常: ' + facts)
                items = pg.locator('.faq-item'); eq(items.count(), 7, 'FAQ 数量')
                q7 = items.nth(6)
                ok('v2.5 编排版包含哪些内容' in q7.inner_text(), 'FAQ7 标题异常')
                pg.screenshot(path=str(SHOTS / 'final-desktop-hero.png'))
                q7.scroll_into_view_if_needed(); pg.wait_for_timeout(500)
                q7.locator('.faq-q').click(); pg.wait_for_timeout(650)
                ok(q7.evaluate("el => el.classList.contains('is-open')"), 'FAQ7 未展开')
                ok(q7.locator('.faq-a').evaluate("el => el.getBoundingClientRect().height > 20"), 'FAQ7 答案高度为 0')
                ans = q7.inner_text(); ok('四套独立设计语言' in ans and 'MCP' in ans and '原生同步客户端' in ans and 'E159' not in ans and 'E88' not in ans, 'FAQ7 答案缺交付/边界说明或暴露内部 E 编号')
                pg.screenshot(path=str(SHOTS / 'final-desktop-faq.png'))
                # 英文切换
                pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(250)
                pg.locator('#langToggle').click(); pg.wait_for_timeout(700)
                eq(pg.evaluate("document.documentElement.lang"), 'en', 'EN lang')
                ok('v2.5 Editorial Edition' in pg.locator('.hero-label').inner_text(), '英文首屏标签未切: ' + pg.locator('.hero-label').inner_text())
                ok('v2.5 Editorial Edition' in pg.locator('.hero-facts').inner_text() and 'E159' not in pg.locator('.hero-facts').inner_text(), '英文首屏事实未切')
                faq7 = pg.locator('.faq-item').nth(6).inner_text()
                ok('v2.5.0 Editorial Edition' in faq7 and 'four independent design languages' in faq7 and 'MCP' in faq7 and 'native sync client' in faq7, '英文 FAQ7 异常: ' + faq7[:160])
                ok(not re.search(r'[\u4e00-\u9fff]', faq7), '英文 FAQ7 有中文残留: ' + faq7[:120])
                vfoot = pg.locator('.versions-foot').inner_text()
                ok('v2.5 Editorial Edition' in vfoot and 'Both editions can run' in vfoot, '英文双版本脚注未切: ' + vfoot)
                pg.screenshot(path=str(SHOTS / 'final-desktop-en.png'))
                pg.locator('#langToggle').click(); pg.wait_for_timeout(650)
                ok('v2.5 编排版' in pg.locator('.hero-label').inner_text(), '切回中文标签未恢复')
                ok('v2.5 编排版' in pg.locator('.versions-foot').inner_text(), '切回中文脚注未恢复')
                ctx.close()
            test('E88-C 官网桌面：首屏/脚注标明 v2.5 编排版 · E159，FAQ7 展开展示交付与边界，中英文切换完整', t_desktop)

            def t_mobile_public():
                ctx = make_ctx('mobile', viewport={'width': 390, 'height': 844}); pg = ctx.new_page(); open_l(pg, srv.base)
                no_overflow(pg, 'mobile')
                ok('v2.5 编排版' in pg.locator('.hero-label').inner_text(), '手机首屏未标编排版')
                pg.screenshot(path=str(SHOTS / 'final-mobile-hero.png'))
                q7 = pg.locator('.faq-item').nth(6); q7.scroll_into_view_if_needed(); pg.wait_for_timeout(450)
                q7.locator('.faq-q').click(); pg.wait_for_timeout(600)
                ok(q7.locator('.faq-a').evaluate("el => el.getBoundingClientRect().height > 20"), '手机 FAQ7 未展开')
                no_overflow(pg, 'mobile-faq')
                pg.screenshot(path=str(SHOTS / 'final-mobile-faq.png'))
                pg.locator('#langToggle').click(); pg.wait_for_timeout(650)
                eq(pg.evaluate("document.documentElement.lang"), 'en', '手机 EN')
                ok('v2.5 Editorial Edition' in pg.locator('.hero-label').inner_text(), '手机 EN 标签未切')
                no_overflow(pg, 'mobile-en'); ctx.close()
                ctx2 = make_ctx('public', viewport={'width': 1440, 'height': 900}); pp = ctx2.new_page(); open_l(pp, pub.base, '/site')
                no_overflow(pp, 'public')
                ok('v2.5 编排版' in pp.locator('.hero-label').inner_text(), '公共版官网未标编排版')
                ok(pub.token not in pp.content(), '公共版官网含令牌')
                pp.locator('#langToggle').click(); pp.wait_for_timeout(650)
                ok('v2.5 Editorial Edition' in pp.locator('.hero-label').inner_text(), '公共版 EN 未切')
                pp.screenshot(path=str(SHOTS / 'final-public.png')); ctx2.close()
            test('E88-D 手机 390×844 与公共版 /site：无横向溢出、v2.5 编排版标识与 FAQ7/中英文切换可用', t_mobile_public)
            browser.close()

        ok(not errors, '浏览器错误: ' + '; '.join(errors[:6]))
        ext = [r['url'] for r in reqs if not r['url'].startswith(srv.base) and not r['url'].startswith(pub.base) and not r['url'].startswith(('data:', 'blob:'))]
        ok(not ext, '出现外部请求: ' + str(ext[:4]))
    finally:
        srv.stop(); pub.stop()
        for p in Path(ROOT).glob('.tmp-e55-e88*'):
            import shutil; shutil.rmtree(p, ignore_errors=True)
    passed = sum(1 for _, o, _ in results if o)
    print(f'\n最终版结果：{passed}/{len(results)} 通过；截图目录 {SHOTS}')
    sys.exit(0 if passed == len(results) else 1)

if __name__ == '__main__':
    main()
