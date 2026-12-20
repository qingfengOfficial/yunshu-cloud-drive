#!/usr/bin/env python3
# E93：真实数据展示回归（侧栏/个人中心/存储分析同口径；登录页与静态占位不造假数据；加载/失败不回退演示数据）
import importlib.util, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e93-real-data'
CHROMIUM = '/usr/local/bin/chromium'
MB = 1024 * 1024

spec = importlib.util.spec_from_file_location('e57', ROOT / 'tests' / 'e57-account-motion-check.py')
e57 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e57)
LocalServer = e57.LocalServer

passed = 0
def ok(cond, msg):
    if not cond: raise AssertionError(msg)
    print('  ✓', msg)
def eq(a, b, msg):
    if a != b: raise AssertionError(f'{msg}: {a!r} != {b!r}')
    print('  ✓', msg)
def test(name, fn):
    global passed
    print('▶', name)
    fn(); passed += 1

def seed_db(path):
    now = '2026-12-20T00:00:00.000Z'
    db = {
        'items': {
            'f-active': {
                'id': 'f-active', 'name': 'active.bin', 'kind': 'file', 'parent': 'root',
                'size': 50 * MB, 'modified': now, 'ownerId': 'admin', 'mime': 'application/octet-stream',
                '_rev': 3, 'hasContent': False,
                'versions': [
                    {'id': 'v-old', 'size': 40 * MB, 'at': '2026-12-18T00:00:00.000Z', 'name': '旧版本'},
                ],
            },
            'f-trash': {
                'id': 'f-trash', 'name': 'trashed.bin', 'kind': 'file', 'parent': 'root',
                'size': 30 * MB, 'modified': now, 'ownerId': 'admin', 'mime': 'application/octet-stream',
                '_rev': 2, 'hasContent': False, 'trashed': True, 'trashedAt': now,
            },
        },
        'shares': {}, 'users': {}, 'tomb': {}, 'hashIndex': {}, 'tombOwners': {},
        'spaceRev': {'admin': 3}, 'spaceFloorRev': {}, 'rev': 3,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(db, ensure_ascii=False), encoding='utf-8')

def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    # ── 静态检查：源文件不再写死假存储/假统计 ──
    def t_static():
        s = (ROOT / 'index.html').read_text(encoding='utf-8')
        a = s.index('<div class="storage">'); b = s.index('</button>', a)
        block = s[a:b]
        for bad in ('68.4', '200', '32.1G', '16.0G', '11.2G', '9.1G'):
            ok(bad not in block, f'静态侧栏不含假数据 {bad}')
        c = s.index('<div class="e57-archive"'); d = s.index('<span class="e57-stamp">', c)
        deco = s[c:d]
        for bad in ('128 件在册', '2.4 GB', '12 分钟前', '2026'):
            ok(bad not in deco, f'登录页装饰卷宗不含假统计 {bad}')
        ok('登录后显示真实用量' in deco, '登录页装饰卷宗提示登录后显示真实用量')
        l = (ROOT / 'landing.html').read_text(encoding='utf-8')
        for bad in ('128<small>件在册</small>', '总容量 2.4 GB · 最近改动 12 分钟前', '档案索引 · 12 件在册'):
            ok(bad not in l, f'官网示意卡不含假存储统计 {bad}')
        ok('容量与构成按真实文件实时汇总' in l and '界面示意' in l, '官网示意卡标注界面示意并说明按真实文件汇总')
    test('静态源文件：侧栏占位、登录页与官网页均无假存储统计', t_static)

    srv = LocalServer('e93-realdata', {'quotaGB': 1, 'maxFileGB': 1, 'versionMaxCount': 5})
    seed_db(srv.data / 'db.json')
    srv.start()
    expected_used = 120 * MB
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def t_login_decoration():
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page()
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                txt = pg.locator('.e57-archive').inner_text().replace('\n', ' | ')
                for bad in ('128', '2.4', '12 分钟前', '2026'):
                    ok(bad not in txt, f'登录页装饰卷宗不显示假统计 {bad}: {txt}')
                ok('登录后显示真实用量' in txt, '登录页说明登录后显示真实用量')
                pg.wait_for_timeout(1400)
                pg.screenshot(path=str(SHOTS / 'desktop-login.png'))
                ctx.close()
            test('登录页：装饰卷宗不再展示假件数/假容量', t_login_decoration)

            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            pg = ctx.new_page()
            def t_after_login():
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token); pg.click('.e57-go')
                pg.wait_for_function("() => !document.getElementById('e17Gate') && window.YUNSHU_ME", timeout=15000)
                pg.wait_for_function("() => state.loadedOnce", timeout=15000)
                pg.wait_for_function(f"() => window.YUNSHU_ME && window.YUNSHU_ME.used === {expected_used}", timeout=8000)
                pg.wait_for_timeout(600)
                me = pg.evaluate('window.YUNSHU_ME')
                eq(me['used'], expected_used, '/me.used 含文件+版本+回收站 = 120 MB')
                eq(me['quota'], 1024 * MB, '/me.quota = 1 GB')
                head = pg.locator('.storage-head').inner_text().replace('\n', ' ')
                ok('120 MB' in head and '/ 1 GB' in head, '侧栏已用取 /me.used 真实值 120 MB: ' + head)
                ok('12%' in head, '侧栏百分比按 120 MB / 1 GB 计算为 12%: ' + head)
                key = pg.locator('.meter-key').inner_text().replace('\n', ' | ')
                ok('版本/回收站等 70.0 MB' in key, '侧栏单列版本/回收站等差额 70.0 MB: ' + key)
                ok('其他 50.0 MB' in key, '侧栏类型构成只统计在用文件 50.0 MB: ' + key)
                ov = pg.evaluate("async () => { const r = await e10Fetch('/storage/overview'); return {used:r.used, quota:r.quota, versionBytes:r.versionBytes, trashBytes:r.trashBytes}; }")
                eq(ov['used'], expected_used, '存储分析 /storage/overview 与 /me.used 同口径 120 MB')
                eq(ov['versionBytes'], 40 * MB, '存储分析历史版本 40 MB')
                eq(ov['trashBytes'], 30 * MB, '存储分析回收站 30 MB')
                eq(pg.evaluate('() => DB.reduce((s,x)=>s+(x.size||0),0)'), 80 * MB, '测试数据：本地 DB 条目大小合计仅 80 MB（旧实现会少算 40 MB）')
                pg.locator('.topbar .avatar').click()
                pg.wait_for_function("() => { const el = document.getElementById('pfUsage'); return el && /120 MB/.test(el.textContent); }", timeout=5000)
                pf_usage = pg.locator('#pfUsage').inner_text().strip()
                ok('120 MB' in pf_usage and '1.0 GB' in pf_usage, '个人中心显示真实已用/配额 120 MB / 1.0 GB: ' + pf_usage)
                pg.keyboard.press('Escape')
                pg.wait_for_timeout(350)
                pg.evaluate("() => { const sb = document.querySelector('.sidebar'); if (sb) sb.scrollTop = sb.scrollHeight; }")
                pg.wait_for_timeout(250)
                pg.screenshot(path=str(SHOTS / 'desktop-real-storage.png'))
            test('登录后：侧栏 / 个人中心 / 存储分析与 /me.used 同口径（含版本与回收站）', t_after_login)

            def t_storage_panel():
                pg.locator('.storage').click()
                pg.wait_for_selector('#e62StBody .e62-st-hero', timeout=9000)
                txt = pg.locator('#e62StBody').inner_text().replace('\n', ' | ')
                ok('120 MB' in txt and '/ 共 1.0 GB' in txt, '存储清理助手显示真实已用/配额: ' + txt[:160])
                ok('回收站占用' in txt and '30.0 MB' in txt, '存储清理助手回收站占用 30.0 MB')
                ok('历史版本占用' in txt and '40.0 MB' in txt, '存储清理助手历史版本占用 40.0 MB')
                pg.screenshot(path=str(SHOTS / 'desktop-storage-panel.png'))
                pg.locator('[data-e62-st-close]').click()
            test('存储清理助手：与真实 /storage/overview 一致（120 MB / 1 GB）', t_storage_panel)

            state = ctx.storage_state()
            def t_no_demo_flash():
                c2 = browser.new_context(viewport={'width': 1440, 'height': 900}, storage_state=state)
                p2 = c2.new_page()
                held = []
                def hold_files(route):
                    if route.request.url.rstrip('/').endswith('/files') and route.request.method == 'GET':
                        held.append(route)
                    else:
                        route.continue_()
                p2.route('**/*', hold_files)
                p2.goto(srv.base + '/', wait_until='domcontentloaded')
                p2.wait_for_timeout(400)
                st = p2.locator('.storage').inner_text().replace('\n', ' | ')
                ok('正在读取云端用量' in st, '加载中侧栏提示读取云端真实用量: ' + st)
                ok('120 MB' not in st, '加载中不提前显示未加载完成的用量: ' + st)
                for bad in ('68.4', '200 GB', '5.1 GB', '年度汇报-终稿.pptx'):
                    ok(bad not in st and bad not in p2.locator('body').inner_text(), f'加载中不显示演示假数据 {bad}')
                for r in held:
                    try: r.continue_()
                    except Exception: pass
                p2.wait_for_function("() => state.loadedOnce && window.YUNSHU_ME", timeout=15000)
                p2.wait_for_timeout(500)
                head = p2.locator('.storage-head').inner_text().replace('\n', ' ')
                ok('120 MB' in head, '加载完成后侧栏显示真实 120 MB: ' + head)
                c2.close()
            test('云端加载中：不回退演示 DB/写死占位，加载后显示真实数据', t_no_demo_flash)

            def t_load_failed():
                c3 = browser.new_context(viewport={'width': 1440, 'height': 900}, storage_state=state)
                p3 = c3.new_page()
                def abort_files(route):
                    if route.request.url.rstrip('/').endswith('/files') and route.request.method == 'GET':
                        route.abort()
                    else:
                        route.continue_()
                p3.route('**/*', abort_files)
                p3.goto(srv.base + '/', wait_until='domcontentloaded')
                p3.wait_for_function("() => state.loadFailed", timeout=10000)
                p3.wait_for_timeout(300)
                st = p3.locator('.storage').inner_text().replace('\n', ' | ')
                ok('用量读取失败' in st, '加载失败时侧栏提示读取失败而不是显示 0 或假数据: ' + st)
                body = p3.locator('body').inner_text()
                for bad in ('年度汇报-终稿.pptx', '68.4 GB', '5.1 GB'):
                    ok(bad not in body, f'加载失败不显示演示文件/假容量 {bad}')
                c3.close()
            test('云端加载失败：不显示演示文件或假存储数据', t_load_failed)

            def t_mobile_drawer():
                mc = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, storage_state=state)
                mp = mc.new_page()
                mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => state.loadedOnce && window.YUNSHU_ME", timeout=15000)
                mp.wait_for_timeout(600)
                mp.locator('#menuBtn').tap()
                mp.wait_for_timeout(400)
                head = mp.locator('.storage-head').inner_text().replace('\n', ' ')
                ok('120 MB' in head and '/ 1 GB' in head, '手机端抽屉侧栏显示真实 120 MB / 1 GB: ' + head)
                key = mp.locator('.meter-key').inner_text().replace('\n', ' | ')
                ok('版本/回收站等 70.0 MB' in key, '手机端侧栏同样列出真实差额 70.0 MB: ' + key)
                mp.locator('.storage').scroll_into_view_if_needed()
                mp.wait_for_timeout(300)
                mp.screenshot(path=str(SHOTS / 'mobile-drawer-real.png'))
                mc.close()
            test('手机 390×844：抽屉侧栏显示真实存储数据', t_mobile_drawer)
            ctx.close()
            browser.close()
    finally:
        srv.stop()

    print(f'E93 结果：全部通过 ({passed}/{passed})')

if __name__ == '__main__':
    try:
        main()
    except Exception as ex:
        print('E93 结果：失败 -', ex)
        sys.exit(1)
