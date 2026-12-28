#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# E155：缩略图按需懒加载与节流持久化——移除全库后台 pump，照片视图只加载视口附近原图并原位缩图。
import importlib.util, json, os, shutil, struct, sys, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e155-perf'
CHROMIUM = '/usr/local/bin/chromium'

spec = importlib.util.spec_from_file_location('e57', ROOT / 'tests' / 'e57-account-motion-check.py')
e57 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e57)
LocalServer = e57.LocalServer

passed = 0
def ok(cond, msg):
    if not cond: raise AssertionError(msg)
    print('  ✓', msg)
def test(name, fn):
    global passed
    print('▶', name); fn(); passed += 1

def login(pg, srv):
    pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
    pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token)
    with pg.expect_navigation(wait_until='domcontentloaded', timeout=15000):
        pg.click('.e57-go')
    pg.wait_for_function("() => state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
    pg.wait_for_timeout(300)

def open_photos(pg):
    pg.evaluate("""() => { const n = [...document.querySelectorAll('#sidebar .nav-item')].find(e => e.innerText.trim().startsWith('照片')); if (n) n.click(); }""")

def distinct_ids(reqs):
    return len({u.split('/files/')[-1].split('/')[0] for u in reqs})

def make_png(w=64, h=48):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    raw = b''.join(b'\x00' + bytes([80, 150, 90]) * w for _ in range(h))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

def seed_synth(data):
    blobs = data / 'blobs'; blobs.mkdir(parents=True, exist_ok=True)
    png = make_png(); items = {}
    for i in range(130):
        nid = f'n955{i:04d}'
        (blobs / nid).write_bytes(png)
        items[nid] = {'id': nid, 'name': f'测试照片-{i:03d}.png', 'kind': 'file', 'parent': 'root',
                      'size': len(png), 'mime': 'image/png', 'modified': f'2026-12-{(i % 28) + 1:02d}T09:{i % 60:02d}:00.000Z',
                      'owner': '我', 'ownerId': 'admin', '_rev': 1, 'hasContent': True}
    (data / 'db.json').write_text(json.dumps({'items': items}, ensure_ascii=False), encoding='utf-8')

def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    prod_db = ROOT / 'data' / 'db.json'
    prod_blobs = ROOT / 'data' / 'blobs'
    use_prod = prod_db.exists() and prod_blobs.exists() and not os.environ.get('E155_FORCE_SYNTH')

    def t_static():
        idx = (ROOT / 'index.html').read_text(encoding='utf-8')
        ok('function e16Pump' not in idx and 'setTimeout(e16Pump' not in idx,
           '已移除 renderList 后全库扫描预载原图的 e16Pump 后台任务')
        ok('function e16FromLoadedImage' in idx and "addEventListener('load'" in idx and "img.src = url" in idx,
           '图片真正加载后再原位缩放为缩略图并替换 img.src')
        ok('window.e16EnsureThumb = e16Bind' in idx and 'e16EnsureThumb(x)' in idx,
           'E15 照片/E71 媒体视图能挂接 thumbData getter 复用已存缩略图')
        ok('e16SaveTimer' in idx and '1200' in idx and 'pagehide' in idx,
           '缩略图 localStorage 改为防抖合并写入并在离页前落盘')
        ok('LIMIT = 2600000' in idx and 'e16ThumbMap.delete(k)' in idx,
           '缩略图持久化设 2.6MB 预算上限，超限按旧到新淘汰')
        ok('IntersectionObserver' in idx and "rootMargin: '280px 0px'" in idx and 'data-e15src' in idx,
           '照片视图用滚动容器 IntersectionObserver + 280px 提前量挂 src，不再依赖过宽的原生懒加载阈值')
        ok('.e15-photo:not(.e16-loaded):not(.is-missing){ min-height:200px; }' in idx,
           '照片未加载前有 200px 占位高度，避免全部挤进视口触发集中加载')
    test('静态契约：无全库预载 + 视口懒加载 + 节流落盘', t_static)

    srv = LocalServer('e155thumb', {'quotaGB': 10240, 'maxFileGB': 1})
    data = srv.tmp / 'data'; data.mkdir(parents=True, exist_ok=True)
    if use_prod:
        shutil.copyfile(prod_db, data / 'db.json')
        os.symlink(prod_blobs, data / 'blobs')
    else:
        seed_synth(data)
    srv.start()
    try:
        def t_mobile():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                pg = ctx.new_page(); errs = []; reqs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
                pg.on('request', lambda r: reqs.append(r.url) if '/files/' in r.url and ('/content' in r.url or '/thumb' in r.url) else None)
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                login(pg, srv)
                pg.wait_for_timeout(2500)
                ok(len(reqs) == 0, f'首页停留 2.5s 不再后台下载图片原图（实测请求 {len(reqs)} 个）')

                reqs.clear(); open_photos(pg); pg.wait_for_timeout(2200)
                first = len(reqs); first_d = distinct_ids(reqs)
                st = pg.evaluate("""() => { const imgs = [...document.querySelectorAll('.e15-photo img')]; return {
                  figs: document.querySelectorAll('.e15-photo').length,
                  dataImgs: imgs.filter(i => i.src.startsWith('data:')).length,
                  pending: document.querySelectorAll('.e15-photo img[data-e15src]').length }; }""")
                ok(st['figs'] >= 100, f"照片视图已渲染 {st['figs']} 张")
                ok(0 < first_d <= 24, f'首次进入照片视图只加载视口附近原图（实测 {first_d} 张，旧实现一次 130 张）')
                ok(st['dataImgs'] >= 4 and st['pending'] >= 50, f"已加载图片已原位转为缩略图（data={st['dataImgs']}，待滚动加载={st['pending']}）")
                ok(first == first_d, '同一张原图只请求一次，无重复拉取')
                pg.screenshot(path=str(SHOTS / 'e155-photos-mobile-initial.png'))

                pg.wait_for_timeout(1400)
                v2 = pg.evaluate("() => (localStorage.getItem('yunshu.thumbs.v2') || '').length")
                ok(10000 < v2 <= 2600000, f'缩略图合并写入 localStorage（{v2} 字符，位于 2.6MB 预算内）')
                sum_reqs = []
                for i in range(3):
                    reqs.clear(); sum_reqs += list(reqs)
                    before = pg.evaluate("() => [...document.querySelectorAll('.e15-photo img')].filter(i => i.src.startsWith('data:')).length")
                    pg.evaluate("() => { document.getElementById('scroll').scrollTop += 1400; }"); pg.wait_for_timeout(1400)
                    after = pg.evaluate("() => [...document.querySelectorAll('.e15-photo img')].filter(i => i.src.startsWith('data:')).length")
                    ok(len(reqs) > 0 and after > before, f'第 {i + 1} 次下滑按需补拉 {distinct_ids(reqs)} 张（{before}→{after}）')
                    ok(len(reqs) == distinct_ids(reqs), f'第 {i + 1} 次下滑无重复图片请求')
                pg.screenshot(path=str(SHOTS / 'e155-photos-mobile-scrolled.png'))

                pg.wait_for_timeout(1400)
                saved = pg.evaluate("() => [...document.querySelectorAll('.e15-photo img')].filter(i => i.src.startsWith('data:')).length")
                reqs.clear()
                pg.reload(wait_until='domcontentloaded')
                pg.wait_for_function("() => state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
                pg.wait_for_timeout(400)
                reqs.clear(); open_photos(pg); pg.wait_for_timeout(1600)
                ok(len(reqs) == 0, f'刷新后重进照片视图直接复用已存缩略图，0 个原图请求（实测 {len(reqs)}）')
                st2 = pg.evaluate("""() => { const imgs = [...document.querySelectorAll('.e15-photo img')]; return {
                  dataImgs: imgs.filter(i => i.src.startsWith('data:')).length,
                  pending: document.querySelectorAll('.e15-photo img[data-e15src]').length }; }""")
                ok(st2['dataImgs'] >= saved, f"重载后复用已存缩略图（{saved}→{st2['dataImgs']}，懒占位={st2['pending']}）")
                ok(not errs, f'无页面脚本报错（{errs[:2]}）')
                browser.close()
        test('手机 390×844：首页 0 原图请求、照片视图分批懒载、刷新 0 原图请求', t_mobile)

        def t_desktop():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); errs = []; reqs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.on('request', lambda r: reqs.append(r.url) if '/files/' in r.url and ('/content' in r.url or '/thumb' in r.url) else None)
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); login(pg, srv); pg.wait_for_timeout(2200)
                ok(len(reqs) == 0, f'桌面首页也不后台拉原图（实测 {len(reqs)}）')
                open_photos(pg); pg.wait_for_timeout(2200)
                n = distinct_ids(reqs)
                ok(0 < n <= 36, f'桌面首次进照片视图按需加载 {n} 张原图（旧实现 130 张）')
                pg.screenshot(path=str(SHOTS / 'e155-photos-desktop.png'))
                ok(not errs, f'桌面无脚本报错（{errs[:2]}）')
                browser.close()
        test('桌面 1440×900：首页 0 原图请求、照片视图按需加载', t_desktop)
    finally:
        srv.stop()
        shutil.rmtree(ROOT / '.tasks' / 'e155-perf' / 'tmp-shots', ignore_errors=True)
    print(f"数据源：{'生产 db/blobs' if use_prod else '合成 130 张 PNG'}；全部通过：{passed}/{passed}")
    return passed

if __name__ == '__main__':
    sys.exit(0 if main() else 0)
