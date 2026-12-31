#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E157 手机端交互回归（隔离临时数据/随机端口，Playwright 真实触屏视口）。
运行：python3 tests/e157-mobile-interaction-check.py
覆盖（390×844 为主，另测 320×568 窄屏与 844×390 横屏）：
  1. 首页无横向溢出，顶栏控件与底部导航完整
  2. 搜索后清除，底栏恢复且可切换
  3. 点侧栏任意入口（含全部增强面板/指南/后台/调阅台）后侧栏自动收起，面板可关闭
  4. 详情抽屉为真模态：遮罩拦住顶栏误触、点遮罩关闭；关闭后不残留“已选 1 项”
  5. 详情页签切换、分享/移动面板打开关闭
  6. 新建文件夹（取消 + 创建）、更多菜单行内重命名
  7. 多选操作条横向可达删除/取消，删除→回收站还原
  8. 主题工坊切换皮肤并恢复、关闭
  9. 通知铃铛底部面板点遮罩关闭
 10. 列表/网格切换与点击打开详情
 11. 窄屏与横屏无横向溢出、抽屉在视口内
"""
import json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid, traceback, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e157-mobile-interaction'
SHOTS.mkdir(parents=True, exist_ok=True)
results = []


def ok(cond, msg=''):
    if not cond: raise AssertionError(msg or 'assertion failed')


def eq(a, b, msg=''):
    if a != b: raise AssertionError(f'{msg}: got {a!r}, expected {b!r}')


def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        traceback.print_exc(limit=5)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self):
        self.token = 'e157-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e157-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''; self.log = None

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        self.log = open(SHOTS / 'server.log', 'ab')
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env, stdout=self.log, stderr=self.log)
        for _ in range(160):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        if self.log:
            try: self.log.close()
            except Exception: pass
        shutil.rmtree(self.tmp, ignore_errors=True)


def http(srv, method, path, body=None, raw=None, headers=None, cookie=None, timeout=30):
    hd = dict(headers or {})
    if cookie:
        hd['Cookie'] = cookie; hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, cookie=None):
    st, data, h = http(srv, method, path, body=body, cookie=cookie)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_cookie(srv):
    st, j, h = japi(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    eq(st, 200, f'login {st} {j}')
    return h.get('Set-Cookie', '').split(';')[0]


def upload_file(srv, cookie, name, content):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    fid = 'f' + uuid.uuid4().hex[:14]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'code', 'size': 0, 'parent': 'root', 'mime': 'text/plain'}, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': 'text/plain', 'fingerprint': hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    ok(st in (200, 201), f'init upload: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, cookie=cookie)
    eq(st, 204, 'put part')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie)
    eq(st, 200, f'complete upload: {st} {j}')
    return fid


def make_ctx(browser, srv, cookie, w=390, h=844):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, accept_downloads=True)
    n, v = cookie.split('=', 1)
    ctx.add_cookies([{'name': n, 'value': v, 'url': srv.base}])
    ctx.add_init_script("try{localStorage.setItem('yunshu.api',JSON.stringify({base:location.origin,token:''}));}catch(e){}")
    errs = []
    pg = ctx.new_page(); pg.set_default_timeout(8000)
    pg.on('pageerror', lambda e: errs.append('pageerror:' + str(e)))
    pg.on('console', lambda m: errs.append('console:' + m.text[:160]) if m.type == 'error' else None)
    pg.goto(srv.base + '/', wait_until='domcontentloaded')
    pg.wait_for_selector('.app', timeout=15000)
    pg.wait_for_timeout(1100)
    return ctx, pg, errs


def close_visible_overlay(pg):
    """关闭可能残留的测试浮层。"""
    if pg.evaluate("document.body.classList.contains('nav-open')"):
        pg.touchscreen.tap(370, 420); pg.wait_for_timeout(300)
    if pg.locator('#drawer').is_visible() and pg.locator('#drawerClose').is_visible():
        pg.locator('#drawerClose').tap(); pg.wait_for_timeout(350)
    if pg.locator('#ctx').is_visible():
        pg.touchscreen.tap(15, 300); pg.wait_for_timeout(250)


def main():
    from playwright.sync_api import sync_playwright
    srv = Server(); srv.start()
    try:
        c = login_cookie(srv)
        fa = upload_file(srv, c, 'e157-a.txt', b'e157 file a')
        fb = upload_file(srv, c, 'e157-b.txt', b'e157 file b')

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            all_errs = []
            try:
                ctx, pg, errs = make_ctx(browser, srv, c)
                all_errs += errs
                try:
                    def t_home():
                        m = pg.evaluate("""() => {
                          const r = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
                          return { iw: innerWidth, sw: document.documentElement.scrollWidth,
                            tabs: [...document.querySelectorAll('#tabbar button')].map(b => ({t: b.dataset.tab, r: r(b), d: getComputedStyle(b).display})),
                            topOut: [...document.querySelectorAll('.topbar button, .topbar .avatar')].filter(e => {
                              const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return false;
                              const b = e.getBoundingClientRect(); return b.width > 2 && (b.left < -1 || b.right > innerWidth + 1);
                            }).length, rows: document.querySelectorAll('#list .row').length };
                        }""")
                        eq(m['sw'], m['iw'], f"首页横向溢出 {m}")
                        eq(len(m['tabs']), 5, f"底栏 tab 数 {m['tabs']}")
                        ok(all(t['d'] != 'none' and t['r'][3] - t['r'][1] >= 40 for t in m['tabs']), f"底栏不可见/过小 {m['tabs']}")
                        eq(m['topOut'], 0, f"顶栏控件超出视口 {m}")
                        ok(m['rows'] >= 2, f"测试数据未渲染 {m['rows']}")
                    test('1. 手机首页无横向溢出、顶栏与底栏完整', t_home)

                    def t_search_clear():
                        pg.locator('#search').tap(); pg.locator('#search').fill('e157-a'); pg.wait_for_timeout(500)
                        eq(pg.locator('#list .row').count(), 1, '搜索结果数')
                        pg.locator('.search-clear').tap(); pg.wait_for_timeout(500)
                        s = pg.evaluate("""() => { const t = document.querySelector('#tabbar'), r = t.getBoundingClientRect();
                            return { d: getComputedStyle(t).display, h: r.height, active: document.activeElement && document.activeElement.tagName }; }""")
                        ok(s['d'] != 'none' and s['h'] >= 40, f"清除搜索后底栏被隐藏 {s}")
                        pg.locator('#tabbar button[data-tab="recent"]').tap(); pg.wait_for_timeout(500)
                        ok(pg.locator('#tabbar button[data-tab="recent"]').evaluate("e=>e.classList.contains('is-on')"), '底栏未切到最近')
                        pg.locator('#tabbar button[data-tab="files"]').tap(); pg.wait_for_timeout(500)
                        ok(pg.locator('#tabbar button[data-tab="files"]').evaluate("e=>e.classList.contains('is-on')"), '底栏未切回文件')
                    test('2. 搜索清除后底栏恢复并可切换', t_search_clear)

                    def t_all_sidebar_entries():
                        items = [
                            ('调阅台', '#e55Cmdk', 'backdrop'),
                            ('智能查阅', '#e72Ai', '#e72Close'),
                            ('MCP 接入', '#e130Mcp', '#e130Close'),
                            ('远程下载', '#e75Remote', '#e75Close'),
                            ('投递收集', '#e79Collect', '.e79c-x'),
                            ('传输中心', '#e86TransferModal', '#e86Close'),
                            ('分享管理', '#e80Hub', '#e80Hub .e80-x'),
                            ('审批中心', '#e81Approvals', '#e81Approvals .e81-x'),
                            ('回收站中心', '#e82Trash', '#e82Trash .e82-x'),
                            ('通知中心', '#e84NotifCenter', '#e84NotifCenter #e84-x, #e84NotifCenter .e84-x'),
                            ('审计中心', '#e80Audit', '#e80Audit .e80-x'),
                            ('团队', '#e70Team', '#e70Close'),
                            ('流转账', '#e49Ledger', '#e49CloseBtn'),
                            ('后台管理', '#e17Admin', '#e17Admin .e17-x'),
                            ('使用说明与设置', '#drawer', '#drawerClose'),
                        ]
                        for label, ov, closer in items:
                            close_visible_overlay(pg)
                            pg.locator('#menuBtn').tap(); pg.wait_for_timeout(300)
                            item = pg.locator('.sidebar button, .sidebar .nav-item, .sidebar a').filter(has_text=label).first
                            item.scroll_into_view_if_needed(); item.tap(timeout=5000); pg.wait_for_timeout(650)
                            eq(pg.evaluate("document.body.classList.contains('nav-open')"), False, f'{label} 打开后侧栏未收起')
                            ok(pg.locator(ov).first.is_visible(), f'{label} 面板未打开')
                            if closer == 'backdrop':
                                pg.touchscreen.tap(195, 45); pg.wait_for_timeout(450)
                            else:
                                btn = pg.locator(closer).first
                                btn.tap(timeout=3500); pg.wait_for_timeout(500)
                            ok(not pg.locator(ov).first.is_visible(), f'{label} 关闭失败')
                        # 基础视图导航仍可用
                        pg.locator('#menuBtn').tap(); pg.wait_for_timeout(300)
                        pg.locator('.sidebar .nav-item[data-view="recent"]').first.tap(); pg.wait_for_timeout(500)
                        eq(pg.evaluate("document.body.classList.contains('nav-open')"), False, '基础视图导航后侧栏未收起')
                        ok(pg.locator('#tabbar button[data-tab="recent"]').evaluate("e=>e.classList.contains('is-on')"), '基础视图导航未生效')
                        pg.locator('#tabbar button[data-tab="files"]').tap(); pg.wait_for_timeout(500)
                    test('3. 15 个侧栏入口打开后侧栏自动收起且面板可关闭', t_all_sidebar_entries)

                    def t_drawer_modal():
                        row = pg.locator(f'#list .row[data-id="{fa}"] .fname')
                        row.tap(); pg.wait_for_timeout(600)
                        d = pg.evaluate("""() => { const s = getComputedStyle(document.body, '::before');
                            return { drawer: document.querySelector('#drawer').getBoundingClientRect().toJSON(), scrim: { vis: s.visibility, z: s.zIndex, pe: s.pointerEvents },
                              sel: document.querySelector('#selectionBar').hidden, body: document.body.className }; }""")
                        ok(d['scrim']['vis'] == 'visible' and d['scrim']['pe'] == 'auto', f"抽屉遮罩未启用 {d['scrim']}")
                        ok(d['scrim']['z'] == '64', f"遮罩层级 {d['scrim']}")
                        eq(d['sel'], True, '打开详情不应把行算作多选')
                        eq(d['body'], '', f"不应有 has-selection: {d['body']}")
                        # 点顶栏菜单按钮坐标：应被遮罩拦截并关闭抽屉，不打开侧栏
                        b = pg.locator('#menuBtn').bounding_box()
                        pg.touchscreen.tap(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2); pg.wait_for_timeout(600)
                        ok(not pg.locator('#drawer').is_visible(), '点遮罩未关闭详情抽屉')
                        eq(pg.evaluate("document.body.classList.contains('nav-open')"), False, '遮罩未拦住顶栏菜单按钮')
                        # 重开 → 点上方空白 → 关闭
                        pg.locator(f'#list .row[data-id="{fa}"] .fname').tap(); pg.wait_for_timeout(550)
                        pg.touchscreen.tap(195, 25); pg.wait_for_timeout(550)
                        ok(not pg.locator('#drawer').is_visible(), '点上方遮罩未关闭抽屉')
                        # 重开 → 点页签 → 关闭 X → 底栏恢复
                        pg.locator(f'#list .row[data-id="{fa}"] .fname').tap(); pg.wait_for_timeout(550)
                        ok(pg.locator('#drawer .e61-dtab').count() >= 4, '详情页签不足 4 个')
                        pg.locator('#drawer .e61-dtab').nth(1).tap(); pg.wait_for_timeout(350)
                        pg.locator('#drawerClose').tap(); pg.wait_for_timeout(650)
                        tb = pg.evaluate("""() => { const t = document.querySelector('#tabbar'), s = document.querySelector('#selectionBar');
                            return { td: getComputedStyle(t).display, th: t.getBoundingClientRect().height, sel: s.hidden, body: document.body.className }; }""")
                        ok(tb['td'] != 'none' and tb['th'] >= 40 and tb['sel'] and tb['body'] == '', f'关闭详情后状态未恢复 {tb}')
                    test('4. 详情抽屉真模态遮罩、关闭后不残留选中并恢复底栏', t_drawer_modal)

                    def t_share_move_panels():
                        pg.locator(f'#list .row[data-id="{fa}"] .fname').tap(); pg.wait_for_timeout(550)
                        pg.locator('#drawerQA [data-qa="share"]').tap(); pg.wait_for_timeout(550)
                        ok('分享设置' in pg.locator('#drawer').inner_text(), '分享设置面板未打开')
                        ok(pg.locator('#drawerPanel button', has_text='完成').first.is_visible(), '分享面板底部完成按钮不可见')
                        pg.locator('#drawerClose').tap(); pg.wait_for_timeout(450)
                        pg.locator(f'#list .row[data-id="{fa}"] .fname').tap(); pg.wait_for_timeout(550)
                        pg.locator('#drawerQA [data-qa="move"]').tap(); pg.wait_for_timeout(550)
                        ok('移动' in pg.locator('#drawer').inner_text(), '移动面板未打开')
                        pg.locator('#drawerClose').tap(); pg.wait_for_timeout(450)
                        ok(not pg.locator('#drawer').is_visible(), '移动面板关闭失败')
                    test('5. 详情内分享/移动面板可打开关闭', t_share_move_panels)

                    def t_new_folder_rename():
                        name = 'e157-new-folder'
                        pg.locator('#newFolderBtn').tap(); pg.wait_for_timeout(450)
                        ok(pg.locator('#e142FolderDlg').is_visible(), '新建文件夹弹窗未打开')
                        pg.locator('#e142Cancel').tap(); pg.wait_for_timeout(500)
                        ok(not pg.locator('#e142FolderDlg').is_visible(), '新建文件夹取消未关闭')
                        pg.locator('#newFolderBtn').tap(); pg.wait_for_timeout(450)
                        inp = pg.locator('#e142FolderDlg input').first
                        inp.fill(name); pg.locator('#e142Submit').tap(); pg.wait_for_timeout(900)
                        ok(pg.locator('#list .row', has_text=name).count() == 1 or pg.locator('#list .tile', has_text=name).count() == 1, '新建文件夹未出现在列表')
                        # 更多菜单 → 重命名 e157-a.txt
                        row = pg.locator(f'#list .row[data-id="{fa}"]')
                        row.locator('[data-more]').tap(); pg.wait_for_timeout(350)
                        ok(pg.locator('#ctx').is_visible(), '更多菜单未打开')
                        pg.locator('#ctx [data-act="rename"]').tap(); pg.wait_for_timeout(350)
                        ri = pg.locator('.rename-input')
                        ok(ri.count() == 1 and ri.is_visible(), '行内重命名输入框未出现')
                        ri.fill('e157-renamed.txt'); pg.keyboard.press('Enter'); pg.wait_for_timeout(600)
                        ok(pg.locator('#list .row', has_text='e157-renamed.txt').count() == 1, '重命名未生效')
                    test('6. 新建文件夹（取消/创建）与行内重命名', t_new_folder_rename)

                    def t_selection_delete_restore():
                        row = pg.locator(f'#list .row[data-id="{fa}"]')
                        row.locator('[data-check]').tap(); pg.wait_for_timeout(450)
                        ok(pg.locator('#selectionBar').is_visible(), '多选操作条未出现')
                        ok('已选' in pg.locator('#selectionBar .lead').inner_text(), '多选计数缺失')
                        m = pg.evaluate("""() => { const a = document.querySelector('#selectionBar .acts'); return { cw: a.clientWidth, sw: a.scrollWidth }; }""")
                        ok(m['sw'] > m['cw'], f"多选按钮应允许横向滑动 {m}")
                        pg.locator('#selectionBar .acts').evaluate("e => e.scrollLeft = e.scrollWidth"); pg.wait_for_timeout(250)
                        last = pg.locator('#selectionBar [data-act="clear"]').bounding_box()
                        ok(last and last['x'] >= 0 and last['x'] + last['width'] <= 390, f'取消按钮滑到末端仍不在视口 {last}')
                        pg.locator('#selectionBar [data-act="clear"]').tap(); pg.wait_for_timeout(400)
                        ok(not pg.locator('#selectionBar').is_visible(), '取消后操作条未隐藏')
                        # 再选并删除
                        pg.locator(f'#list .row[data-id="{fa}"] [data-check]').tap(); pg.wait_for_timeout(400)
                        pg.locator('#selectionBar .acts').evaluate("e => e.scrollLeft = e.scrollWidth"); pg.wait_for_timeout(250)
                        pg.locator('#selectionBar [data-act="delete"]').tap(); pg.wait_for_timeout(650)
                        ok(pg.locator(f'#list .row[data-id="{fa}"]').count() == 0, '删除后行仍在当前列表')
                        ok(pg.locator('#tabbar').is_visible(), '删除后底栏不可见')
                        # 回收站还原
                        pg.locator('#tabbar button[data-tab="trash"]').tap(); pg.wait_for_timeout(700)
                        tr = pg.locator('#list .row', has_text='e157-renamed.txt').first
                        ok(tr.count() == 1, '回收站未出现已删文件')
                        tr.locator('[data-restore]').tap(); pg.wait_for_timeout(650)
                        pg.locator('#tabbar button[data-tab="files"]').tap(); pg.wait_for_timeout(650)
                        ok(pg.locator(f'#list .row[data-id="{fa}"]').count() == 1, '还原后文件未回到列表')
                    test('7. 多选操作条滑动可达取消/删除，删除后可还原', t_selection_delete_restore)

                    def t_theme():
                        pg.locator('#themePickerBtn').tap(); pg.wait_for_timeout(550)
                        pg.locator('.es-skin[data-es-value="fluent"]').tap(); pg.wait_for_timeout(450)
                        eq(pg.evaluate("document.documentElement.getAttribute('data-skin')"), 'fluent', '未切到拂晓')
                        pg.locator('.es-skin[data-es-value="paper"]').tap(); pg.wait_for_timeout(350)
                        pg.locator('#thClose').tap(); pg.wait_for_timeout(450)
                        eq(pg.evaluate("document.documentElement.getAttribute('data-skin')"), 'paper', '未恢复纸本')
                        eq(pg.locator('.es-skin:visible').count(), 0, '主题面板关闭后仍可见')
                    test('8. 主题工坊切换并恢复、关闭', t_theme)

                    def t_notif():
                        pg.locator('#e66NotifBtn').tap(); pg.wait_for_timeout(550)
                        ok(pg.locator('#e66NotifPanel').is_visible(), '通知底部面板未打开')
                        pg.touchscreen.tap(10, 10); pg.wait_for_timeout(450)
                        ok(not pg.locator('#e66NotifPanel').is_visible(), '点遮罩未关闭通知面板')
                    test('9. 通知铃铛面板可打开并点遮罩关闭', t_notif)

                    def t_grid_tile():
                        pg.locator('#viewGrid').tap(); pg.wait_for_timeout(450)
                        ok(pg.locator('#list .tile').count() >= 2 or pg.locator('.tile').count() >= 2, '网格视图无磁贴')
                        pg.locator('.tile').first.tap(); pg.wait_for_timeout(500)
                        ok(pg.locator('#drawer').is_visible(), '点磁贴未打开详情')
                        pg.locator('#drawerClose').tap(); pg.wait_for_timeout(500)
                        pg.locator('#viewList').tap(); pg.wait_for_timeout(400)
                    test('10. 网格视图点击磁贴打开详情并返回列表', t_grid_tile)

                    # 汇总页面错误
                    test('11. 以上手机交互无页面脚本错误', lambda: (ok(all('pageerror' not in x for x in all_errs), f'pageerror {all_errs}'),
                                                                   ok(len([x for x in all_errs if 'console' in x]) == 0, f'console errors {all_errs}')))
                    pg.screenshot(path=str(SHOTS / 'final-390.png'))
                finally:
                    ctx.close()

                def t_viewports():
                    for w, h in [(320, 568), (844, 390)]:
                        ctx2, p2, e2 = make_ctx(browser, srv, c, w, h)
                        all_errs.extend(e2)
                        try:
                            m = p2.evaluate("""() => ({ iw: innerWidth, sw: document.documentElement.scrollWidth, iwH: innerHeight,
                              out: [...document.querySelectorAll('.topbar button, .topbar .avatar')].filter(e => {
                                const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return false;
                                const b = e.getBoundingClientRect(); return b.width > 2 && (b.left < -1 || b.right > innerWidth + 1 || b.bottom > innerHeight + 1);
                              }).map(e => e.id || e.className) })""")
                            eq(m['sw'], m['iw'], f'{w}×{h} 横向溢出 {m}')
                            eq(m['out'], [], f'{w}×{h} 顶栏控件出视口 {m}')
                            p2.locator(f'#list .row[data-id="{fa}"] .fname').tap(); p2.wait_for_timeout(600)
                            ok(p2.locator('#drawer').is_visible(), f'{w}×{h} 详情未打开')
                            b = p2.locator('#drawer').bounding_box()
                            ok(b and b['x'] >= -1 and b['x'] + b['width'] <= w + 1 and b['y'] >= -1 and b['y'] + b['height'] <= h + 1, f'{w}×{h} 抽屉超出视口 {b}')
                            p2.screenshot(path=str(SHOTS / f'{w}x{h}-drawer.png'))
                            # 关闭：窄屏可用 X；横屏 X 也可用
                            p2.locator('#drawerClose').tap(); p2.wait_for_timeout(500)
                            ok(not p2.locator('#drawer').is_visible(), f'{w}×{h} 抽屉关闭失败')
                        finally:
                            ctx2.close()
                test('12. 320 窄屏与 844×390 横屏无横向溢出、抽屉在视口内', t_viewports)
            finally:
                browser.close()

        failed = [r for r in results if not r[1]]
        print(f'\nE157 手机端交互回归：{len(results)-len(failed)}/{len(results)} 通过')
        if failed:
            for n, _, e in failed: print('  FAIL:', n, '-', e)
            sys.exit(1)
    finally:
        srv.stop()


if __name__ == '__main__':
    main()
