#!/usr/bin/env python3
# E101：真实数据全量核查与统计口径统一（legacy file 类型还原 / 存储与后台同口径 / 真实分享统计 / 去假演示字段）
import importlib.util, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e101-real-data-audit'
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
    print('▶', name); fn(); passed += 1

def seed_db(path):
    now = '2026-12-20T00:00:00.000Z'
    db = {
        'items': {
            'd1': {'id': 'd1', 'name': '资料', 'kind': 'folder', 'parent': 'root', 'size': 0, 'modified': now, 'ownerId': 'admin', '_rev': 1},
            'f-img': {'id': 'f-img', 'name': '照片.png', 'kind': 'file', 'mime': 'image/png', 'parent': 'd1', 'size': 10 * MB, 'modified': now, 'ownerId': 'admin', '_rev': 2, 'hasContent': False,
                      'versions': [{'id': 'v1', 'size': 40 * MB, 'at': now, 'name': '旧版本'}]},
            'f-code': {'id': 'f-code', 'name': '应用.html', 'kind': 'file', 'mime': 'text/html; charset=utf-8', 'parent': 'root', 'size': 5 * MB, 'modified': now, 'ownerId': 'admin', '_rev': 2, 'hasContent': False},
            'f-arc': {'id': 'f-arc', 'name': '打包.zip', 'kind': 'file', 'mime': 'application/zip', 'parent': 'root', 'size': 8 * MB, 'modified': now, 'ownerId': 'admin', '_rev': 2, 'hasContent': False},
            'f-bin': {'id': 'f-bin', 'name': '数据.bin', 'kind': 'file', 'mime': 'application/octet-stream', 'parent': 'root', 'size': 2 * MB, 'modified': now, 'ownerId': 'admin', '_rev': 2, 'hasContent': False},
            'f-trash': {'id': 'f-trash', 'name': '已删除.jpg', 'kind': 'file', 'mime': 'image/jpeg', 'parent': 'root', 'size': 30 * MB, 'modified': now, 'ownerId': 'admin', '_rev': 2, 'hasContent': False, 'trashed': True, 'trashedAt': now},
            'u-file': {'id': 'u-file', 'name': '成员笔记.txt', 'kind': 'file', 'mime': 'text/plain', 'parent': 'root', 'size': 3 * MB, 'modified': now, 'ownerId': 'u1', '_rev': 1, 'hasContent': False},
        },
        'shares': {}, 'users': {'u1': {'id': 'u1', 'username': 'm@example.com', 'email': 'm@example.com', 'role': 'viewer', 'enabled': True, 'quotaBytes': 100 * MB, 'salt': 'x', 'passwordHash': 'y', 'created': now}},
        'tomb': {}, 'hashIndex': {}, 'tombOwners': {}, 'spaceRev': {'admin': 4}, 'spaceFloorRev': {}, 'rev': 4,
        'vaults': {'admin': {'items': {'v1': {'size': 20 * MB}}, 'updated': now}},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(db, ensure_ascii=False), encoding='utf-8')

def api(srv, method, path, body=None, headers=None):
    import urllib.request, urllib.error
    hd = {'Authorization': 'Bearer ' + srv.token, **(headers or {})}
    data = None
    if body is not None:
        hd['Content-Type'] = 'application/json'; data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf

def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    def t_static():
        s = (ROOT / 'index.html').read_text(encoding='utf-8')
        sv = (ROOT / 'server.js').read_text(encoding='utf-8')
        for bad in ('owner:林清', "concat(['林清','周越'])", '<span class="field-label">协作者</span>'):
            ok(bad not in s, f'前端已移除假数据片段：{bad}')
        ok('分享范围' in s and 'ysSharedCount' in s and '保险箱占用' in s, '前端包含真实分享范围/真实分享统计/保险箱占用')
        ok('effectiveKindOf' in sv and 'vaultBytes: vaultUsedBytes(ownerId)' in sv and "cell('已分享项目'" in s, '服务端有效类型与保险箱占用、后台已分享口径已接入')
    test('静态源文件：假协作者/假 owner 示例清除，真实口径代码存在', t_static)

    srv = LocalServer('e101-realdata', {'quotaGB': 1, 'maxFileGB': 1, 'versionMaxCount': 5})
    seed_db(srv.data / 'db.json')
    srv.start()
    expected_used = 115 * MB
    try:
        def t_api_consistency():
            st, me = api(srv, 'GET', '/me'); eq(st, 200, '/me 200'); eq(me['used'], expected_used, '/me.used = 活跃25+版本40+回收站30+保险箱20 = 115 MB')
            st, ov = api(srv, 'GET', '/storage/overview'); eq(st, 200, '/storage/overview 200')
            eq(ov['used'], expected_used, '/storage/overview.used 与 /me.used 同口径')
            eq(ov['versionBytes'], 40 * MB, 'versionBytes = 40 MB'); eq(ov['trashBytes'], 30 * MB, 'trashBytes = 30 MB'); eq(ov['vaultBytes'], 20 * MB, 'vaultBytes = 20 MB')
            eq(ov['files'], 4, '活跃文件 4'); eq(ov['folders'], 1, '活跃文件夹 1'); eq(ov['trashed'], 1, '回收站 1')
            bk = {x['kind']: (x['bytes'], x['count']) for x in ov['byKind']}
            eq(bk, {'image': (10 * MB, 1), 'code': (5 * MB, 1), 'archive': (8 * MB, 1), 'file': (2 * MB, 1)}, 'byKind 按有效类型拆分（不再把 4 个文件都算作 file/其他）')
            st, ad = api(srv, 'GET', '/admin/stats'); eq(st, 200, '/admin/stats 200')
            eq(ad['used'], expected_used, '/admin/stats.used 含版本/回收站/保险箱，与 /me.used 一致')
            eq(ad['files'], 4, '/admin/stats.files 只计活跃文件'); eq(ad['folders'], 1, '/admin/stats.folders = 1'); eq(ad['trashed'], 1, 'trashed = 1')
            tt = {x['kind']: x['bytes'] for x in ad['topTypes']}
            eq(tt, {'image': 40 * MB, 'archive': 8 * MB, 'code': 5 * MB, 'file': 2 * MB}, 'topTypes 按有效类型汇总')
            eq(sum(tt.values()), 55 * MB, 'topTypes 合计 55 MB，差额 60 MB 为版本+保险箱')
            eq(ad['byKind'].get('image'), 2, 'byKind image 含活跃照片与回收站照片')
            st, files = api(srv, 'GET', '/files'); eq(st, 200, '/files 200')
            km = {x['id']: x['kind'] for x in files}
            eq((km['f-img'], km['f-code'], km['f-arc'], km['f-bin'], km['f-trash'], km['d1']), ('image', 'code', 'archive', 'file', 'image', 'folder'), '/files 返回有效类型')
            st, tags = api(srv, 'GET', '/tags'); eq(st, 200, '/tags 200')
            names = {t['name']: t for t in tags.get('tags', [])}
            ok(all(k in names for k in ('图片', '代码', '压缩包')), f'自动标签按有效类型生成：{sorted(names)[:12]}')
            eq(ad['shared'], 0, '未创建分享时 admin shared = 0')
            st, sh = api(srv, 'POST', '/shares', {'ids': ['f-img'], 'perm': 'view', 'expiryDays': 7}); eq(st, 201, '创建真实分享 201')
            st, ad2 = api(srv, 'GET', '/admin/stats'); eq(ad2['shared'], 1, '后台已分享项目数来自真实活跃分享 = 1'); eq(ad2['shares'], 1, '活跃分享 = 1')
            st, spaces = api(srv, 'GET', '/admin/spaces'); eq(st, 200, '/admin/spaces 200')
            sp0 = spaces['spaces'][0]
            eq((sp0['files'], sp0['folders'], sp0['items']), (4, 1, 6), '空间分配区分活跃文件/文件夹与全部条目')
            sp1 = [x for x in spaces['spaces'] if x['id'] == 'u1'][0]
            eq((sp1['files'], sp1['folders'], sp1['used']), (1, 0, 3 * MB), '成员空间 files/folders/used 真实')
            st, users = api(srv, 'GET', '/admin/users'); eq(st, 200, '/admin/users 200')
            eq((users['users'][0]['files'], users['users'][0]['folders']), (1, 0), '成员账户列表区分文件/文件夹')
            # legacy 条目 PATCH 携带规范化 kind 不再 409
            st, patched = api(srv, 'PATCH', '/files/f-img', {'kind': 'image', 'star': True, 'name': '照片-重命名.png'})
            eq(st, 200, 'legacy kind:file 条目可带规范化 kind 更新（不再 409 item kind immutable）')
            eq((patched.get('kind'), patched.get('star'), patched.get('name')), ('image', True, '照片-重命名.png'), 'PATCH 返回规范化类型与更新字段')
            st, bad = api(srv, 'PATCH', '/files/f-img', {'kind': 'video'}); eq(st, 409, '真实改类型仍被拒绝 409')
            st, ad3 = api(srv, 'GET', '/admin/stats'); eq(ad3['starred'], 1, '真实收藏计数 = 1')
        test('API：有效类型、/me /storage/overview /admin/stats 同口径、保险箱占用、真实分享/成员计数、legacy PATCH', t_api_consistency)

        if os.environ.get('E101_API_ONLY') == '1':
            print('  · E101_API_ONLY=1：跳过浏览器界面检查（CI 仅跑静态与 API 部分）')
        else:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
                pg = ctx.new_page(); errs = []
                pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
                pg.on('pageerror', lambda e: errs.append(str(e)))

                def t_ui():
                    pg.goto(srv.base + '/', wait_until='domcontentloaded')
                    pg.wait_for_selector('#e17Gate .e57-card', timeout=9000)
                    pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token); pg.click('.e57-go')
                    pg.wait_for_function("() => !document.getElementById('e17Gate') && window.YUNSHU_ME && state.loadedOnce", timeout=15000)
                    pg.wait_for_function("() => window.YUNSHU_ME.used === %d" % expected_used, timeout=8000)
                    pg.wait_for_function("() => document.getElementById('lbShared') && document.getElementById('lbShared').textContent.trim() === '1'", timeout=8000)
                    head = pg.locator('.storage-head').inner_text().replace('\n', ' ')
                    ok('115 MB' in head and '/ 1 GB' in head, '侧栏已用/配额取 /me.used 真实值: ' + head)
                    key = pg.locator('.meter-key').inner_text().replace('\n', ' | ')
                    ok('版本/回收站等 90.0 MB' in key, '侧栏差额含版本40+回收站30+保险箱20: ' + key)
                    ok('图片 10.0 MB' in key and '代码 5.0 MB' in key and '压缩包 8.0 MB' in key and '其他 2.0 MB' in key, '侧栏分类按有效类型拆分: ' + key)
                    eq(pg.locator('#lbCount').inner_text().strip(), '5', '卷首全库在册 = 5（4 文件 + 1 文件夹）')
                    eq(pg.locator('#lbFolders').inner_text().strip(), '1', '卷首文件夹 = 1')
                    eq(pg.locator('#lbShared').inner_text().strip(), '1', '卷首已分享 = 真实活跃分享项目 1')
                    eq(pg.locator('#lbTrash').inner_text().strip(), '1', '卷首回收站 = 1')
                    pg.screenshot(path=str(SHOTS / 'desktop-main.png'))

                    # 文件夹卷宗：真实分享
                    pg.evaluate("() => { state.view='files'; state.folder='d1'; state.query=''; state.filter='all'; state.selection.clear(); render(); }")
                    pg.wait_for_function("() => { const el=document.getElementById('fbShare'); return el && el.textContent.trim()==='1'; }", timeout=5000)
                    eq(pg.locator('#fbCount').inner_text().strip(), '1', '文件夹卷宗件数 = 1'); eq(pg.locator('#fbShare').inner_text().strip(), '1', '文件夹卷宗已分享 = 真实分享 1')
                    # 收藏视图：真实分享
                    pg.evaluate("() => { state.view='star'; state.folder='root'; state.query=''; state.filter='all'; state.selection.clear(); render(); }")
                    pg.wait_for_function("() => { const el=document.getElementById('vbF2'); return el && el.textContent.trim()==='1'; }", timeout=5000)
                    eq(pg.locator('#vbCount').inner_text().strip(), '1', '收藏视图件数 = 1'); eq(pg.locator('#vbF2').inner_text().strip(), '1', '收藏视图已分享 = 1')

                    # 存储清理助手
                    pg.evaluate("() => { state.view='files'; state.folder='root'; render(); openStorage(); }")
                    pg.wait_for_selector('#e62StBody .e62-st-hero', timeout=9000)
                    txt = pg.locator('#e62StBody').inner_text().replace('\n', ' | ')
                    ok('115 MB' in txt and '/ 共 1.0 GB' in txt, '存储助手已用/配额为真实 115 MB / 1 GB: ' + txt[:180])
                    ok('保险箱占用 20.0 MB' in txt, '存储助手显示保险箱占用 20.0 MB')
                    ok('历史版本占用' in txt and '40.0 MB' in txt and '回收站占用' in txt and '30.0 MB' in txt, '存储助手历史版本/回收站占用真实')
                    for frag in ('图片', '10.0 MB', '代码', '5.0 MB', '压缩包', '8.0 MB', '其他', '2.0 MB'):
                        ok(frag in txt, f'类型构成包含真实项：{frag}')
                    pg.screenshot(path=str(SHOTS / 'desktop-storage.png'))
                    pg.locator('[data-e62-st-close]').click()

                    # 真实分享面板：不再出现假协作者
                    pg.evaluate("() => openDetail('f-img')")
                    pg.wait_for_selector('#drawerShare', timeout=5000)
                    pg.locator('#drawerShare').click()
                    pg.wait_for_selector('#drawerPanel #shareLink', timeout=5000)
                    share_txt = pg.locator('#drawer').inner_text()
                    for bad in ('林清', '周越', '协作者'):
                        ok(bad not in share_txt, f'分享面板不出现假数据：{bad}')
                    ok('分享范围' in share_txt, '分享面板改为真实口径的分享范围说明')
                    pg.screenshot(path=str(SHOTS / 'desktop-share-panel.png'))
                    pg.keyboard.press('Escape')

                    # 后台总览：真实已分享项目、类型、差额、空间文件/文件夹
                    pg.wait_for_selector('#adminNavBtn', timeout=15000)  # 后台入口由异步脚本注入，慢 CI 下先等挂载
                    pg.evaluate("() => document.getElementById('adminNavBtn').click()")
                    pg.wait_for_selector('#e17Admin', timeout=5000)
                    ad_txt = re.sub(r'\s+', ' ', pg.locator('#e17Admin').inner_text())
                    ok('已分享项目' in ad_txt and '分享给我' not in ad_txt, '后台总览不再显示永假的「分享给我」')
                    ok('版本/保险箱 60.0 MB' in ad_txt, '后台总览单列版本/保险箱差额 60.0 MB: ' + ad_txt[:260])
                    ok('图片 40.0 MB' in ad_txt and '代码 / 文本 5.0 MB' in ad_txt and '压缩包 8.0 MB' in ad_txt, '后台类型构成按有效类型显示真实字节')
                    ok('4 个文件 · 1 个文件夹' in ad_txt, '空间分配显示真实文件/文件夹数量')
                    pg.screenshot(path=str(SHOTS / 'desktop-admin.png'))
                    ok(not errs, '全程无 console/page error：' + str(errs[:3]))
                test('真实前端：侧栏/卷首/卷宗/存储助手/分享面板/后台总览全部使用真实数据', t_ui)
                browser.close()
    finally:
        srv.stop()
    print(f'\n=== E101 结果：{passed}/{passed} 组通过 ===')

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback; traceback.print_exc(); raise