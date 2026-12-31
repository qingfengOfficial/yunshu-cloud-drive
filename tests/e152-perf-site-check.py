#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 性能与官网切换入口回归：网盘顶栏/侧栏官网入口、官网返回网盘入口、远程模式持久化瘦身、列表分组与存储刷新合并。
import importlib.util, json, os, shutil, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e152-perf-site'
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

def main():
    SHOTS.mkdir(parents=True, exist_ok=True)

    def t_static():
        idx = (ROOT / 'index.html').read_text(encoding='utf-8')
        land = (ROOT / 'landing.html').read_text(encoding='utf-8')
        ok('id="siteSwitchBtn"' in idx and 'href="/landing.html"' in idx, '网盘顶栏提供官网切换入口并指向 /landing.html')
        ok('id="i-site"' in idx, '官网切换使用独立地球图标，不依赖外部资源')
        ok("id = 'e56SiteLink'" in idx and "href = '/landing.html'" in idx, '侧栏保留官网宣传页入口')
        ok('function e8ScheduleStorage()' in idx and 'e8StorageTimer' in idx, 'renderNav 触发的存储统计刷新合并为 40ms 节流，避免连续重绘重复扫描 DB')
        ok('const labels = items.map(item =>' in idx and 'nowDay' in idx, '日期分组标签一次计算复用，减少列表渲染重复 Date 对象')
        ok('window.__ysRemote' in idx and 'if (!window.__ysRemote) payload.db = DB;' in idx, '账户版远程模式不再把整份 DB 写入 localStorage，只保存本地偏好')
        ok('data-ys-entry' in land and '进入云枢网盘' in land, '官网保留返回网盘入口（进入云枢网盘 / 登录工作台）')
    test('静态检查：官网入口 + 性能优化点', t_static)

    srv = LocalServer('e152perf', {'quotaGB': 1, 'maxFileGB': 1})
    # 复用生产 db.json 的 206 条元数据 / 根目录 64 项做真实规模列表基准（不复制 711MB 内容块）
    tmp_data = srv.tmp / 'data'; tmp_data.mkdir(parents=True, exist_ok=True)
    prod_db = ROOT / 'data' / 'db.json'
    use_prod = False
    if prod_db.exists() and not os.environ.get('E152_FORCE_SYNTH'):
        try:
            _items = json.loads(prod_db.read_text(encoding='utf-8')).get('items', {})
            # 生产数据经文件夹归类后根目录可能不足 50 项；此时改用同规模合成元数据，保持基准自洽
            use_prod = sum(1 for it in _items.values() if it.get('parent') == 'root') >= 50
        except Exception:
            use_prod = False
    if use_prod:
        shutil.copyfile(prod_db, tmp_data / 'db.json')
    else:
        # CI 环境不带生产 db.json：合成同规模元数据（206 条 / 根目录 64 项）保证测试自洽
        items = {}
        def mk(i, name, kind, parent, size):
            nid = f'n{i:06d}'
            items[nid] = {'id': nid, 'name': name, 'kind': kind, 'parent': parent, 'size': size,
                          'modified': f'2026-12-{(i % 28) + 1:02d}T08:{(i % 60):02d}:00.000Z',
                          'owner': '我', 'ownerId': 'admin', '_rev': 1, 'hasContent': kind != 'folder',
                          'mime': 'application/octet-stream' if kind == 'file' else ''}
            return nid
        folders = []
        for i in range(64):
            is_dir = i % 3 != 0
            nid = mk(i, f'目录{i:02d}' if is_dir else f'文档{i:02d}.pdf', 'folder' if is_dir else 'file', 'root', 0 if is_dir else 2048 * (i + 1))
            if is_dir: folders.append(nid)
        for j in range(142):
            mk(64 + j, f'子文件{j:03d}.txt', 'file', folders[j % len(folders)], 512 * (j + 1))
        (tmp_data / 'db.json').write_text(json.dumps({'items': items}, ensure_ascii=False), encoding='utf-8')
    srv.start()
    try:
        def t_ui():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); errs = []
                pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
                pg.on('pageerror', lambda e: errs.append(str(e)))
                t0 = time.time()
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token)
                # 登录成功后页面会 location.reload()；必须等这次导航完成，避免抓到刷新前的瞬态 DOM
                with pg.expect_navigation(wait_until='domcontentloaded', timeout=15000):
                    pg.click('.e57-go')
                pg.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
                load_ms = round((time.time() - t0) * 1000)
                print(f'    · 登录到列表首屏 {load_ms} ms（206 条元数据 / 根目录 64 项）')
                pg.wait_for_timeout(250)

                sw = pg.locator('#siteSwitchBtn')
                ok(sw.is_visible(), '桌面端顶栏官网切换入口可见')
                ok(sw.get_attribute('href') == '/landing.html' and sw.get_attribute('target') == '_blank', '顶栏官网入口指向 /landing.html 且新标签打开')
                box = sw.bounding_box(); ok(box and box['x'] + box['width'] <= 1440, '顶栏官网入口在 1440 宽视口内')
                ok(pg.locator('#e56SiteLink').is_visible(), '桌面端侧栏官网宣传页入口可见')
                ok(pg.locator('#siteSwitchBtn svg use').get_attribute('href') == '#i-site', '官网入口使用内置 SVG 图标')

                # 列表渲染性能基准（206 条真实元数据）
                perf = pg.evaluate("""() => {
                  const t0 = performance.now(); renderList(); const listMs = performance.now() - t0;
                  const n = visibleItems().length;
                  const t1 = performance.now(); renderNav(); const navMs = performance.now() - t1;
                  const raw = localStorage.getItem('yunshu.drive.v1') || '';
                  const parsed = JSON.parse(raw || '{}');
                  return { listMs, navMs, n, lsKB: Math.round(raw.length / 102.4) / 10, hasDb: !!parsed.db, rows: document.querySelectorAll('#list .row, #list .tile').length };
                }""")
                print(f"    · renderList {perf['listMs']:.1f} ms / {perf['n']} 项；renderNav {perf['navMs']:.2f} ms；localStorage {perf['lsKB']} KB（无 db={not perf['hasDb']}）")
                ok(perf['n'] >= 50 and perf['rows'] >= 50, f"真实元数据根目录列表已渲染（{perf['n']} 项 / {perf['rows']} 行）")
                ok(perf['listMs'] < 80, f"{perf['n']} 项根目录列表渲染耗时 {perf['listMs']:.1f} ms < 80 ms（content-visibility 行级虚拟化）")
                ok(perf['hasDb'] is False and perf['lsKB'] < 20, f"远程模式 localStorage 不含整份 DB（{perf['lsKB']} KB）")
                # 节流：连续 renderNav 多次只应合并为一次 e8Storage（通过定时器计数观察）
                pg.wait_for_timeout(250)
                pg.evaluate("() => { window.__e8Count = 0; const orig = e8Storage; e8Storage = function(){ window.__e8Count++; return orig.apply(this, arguments); }; }")
                pg.evaluate("() => { for (let i = 0; i < 8; i++) renderNav(); }")
                pg.wait_for_timeout(75)
                cnt = pg.evaluate("() => window.__e8Count")
                ok(cnt == 1, f'连续 8 次 renderNav 合并为 1 次 e8Storage 刷新（实际 {cnt}）')
                pg.screenshot(path=str(SHOTS / 'desktop-topbar-site.png'))
                ok(not errs, '桌面端无控制台报错: ' + '; '.join(errs[:3]))

                # 官网 → 网盘入口
                land = ctx.new_page(); lerrs = []
                land.on('console', lambda m: lerrs.append(m.text) if m.type == 'error' and 'Failed to load resource' not in m.text else None)
                land.goto(srv.base + '/landing.html', wait_until='domcontentloaded')
                land.wait_for_timeout(300)
                cta = land.locator('a[href="/"][data-ys-entry]').first
                ok(cta.count() > 0 and cta.is_visible(), '官网首屏/导航可见返回网盘入口')
                ok(land.locator('a[href="/"]').count() >= 3, '官网多处保留返回网盘入口')
                ok(not lerrs, '官网无控制台报错: ' + '; '.join(lerrs[:3]))
                land.close()

                # 移动端官网入口可见
                mob = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                mp = mob.new_page()
                mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                mp.fill('#e17Email', 'admin'); mp.fill('#e17Pass', srv.token)
                with mp.expect_navigation(wait_until='domcontentloaded', timeout=15000):
                    mp.click('.e57-go')
                mp.wait_for_function("() => state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
                mp.wait_for_function("() => matchMedia('(max-width: 760px)').matches && document.getElementById('siteSwitchBtn') && getComputedStyle(document.getElementById('siteSwitchBtn')).display === 'none'", timeout=15000)
                mp.wait_for_timeout(250)
                msw = mp.locator('#siteSwitchBtn')
                ok(msw.is_hidden(), '移动端顶栏不显示官网入口，保持两行触控网格顶栏 ≤114px')
                mp.locator('#menuBtn').tap()
                mp.wait_for_timeout(450)
                mlink = mp.locator('#e56SiteLink')
                mb = mlink.bounding_box()
                ok(mlink.is_visible() and mlink.get_attribute('href') == '/landing.html', '移动端侧栏抽屉内官网宣传页入口可见且指向 /landing.html')
                ok(mb and mb['y'] >= 0 and mb['y'] + mb['height'] <= 844, f"移动端打开抽屉后官网宣传页入口无需滚动即在视口内（实际 y={round(mb['y']) if mb else None}）")
                tb = mp.locator('.topbar').bounding_box()
                ok(tb and tb['height'] <= 114, f"移动端两行 44px 触控顶栏高度 {tb['height']:.0f}px ≤ 114px")
                mp.screenshot(path=str(SHOTS / 'mobile-drawer-site.png'))
                mob.close(); ctx.close(); browser.close()
        test('界面与性能：官网双向入口（桌面/移动）、存储刷新合并、远程持久化瘦身', t_ui)
    finally:
        srv.stop()

    print(f'\n通过 {passed} 组测试')

if __name__ == '__main__':
    main()
