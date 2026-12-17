#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E55 UI/动效精修验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e55-polish-check.py
覆盖：调阅台桌面打开/键盘导航/嵌套文件跳转/指令执行（网格、主题）/无障碍焦点圈/
      全盘搜索转交、移动端侧栏入口与底部抽屉、Toast 暂停与进度线、
      照片缺预览占位与灯箱回退（真实图片仍显示）、分享页 0 次 ViewTransition、
      reduced-motion、公共版边界、零 console/pageerror 与本次截图。
"""
import base64, hashlib, json, os, shutil, socket, struct, subprocess, sys, time, urllib.request, urllib.error, uuid, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e55-polish'
results = []


def ok(cond, msg):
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
        import traceback; traceback.print_exc(limit=4)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name, mode='account'):
        self.name = name; self.mode = mode
        self.token = 'e55-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e55-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': self.mode, 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': True, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 120}
        if self.mode == 'public':
            cfg['publicName'] = '云枢 · 公共投递'; cfg['publicOwner'] = 'public'
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': self.mode, 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '1'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy: ' + self.name)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        shutil.rmtree(self.tmp, ignore_errors=True)


def api(srv, method, path, body=None, raw=None, headers=None, token=True, timeout=20):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


def create_folder(srv, name, parent='root'):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent})
    ok(st in (200, 201), f'create folder {st} {js}')
    return fid


def add_file(srv, name, kind, size, parent='root', mime='application/octet-stream'):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': size, 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'add file {name} {st} {js}')
    return fid


def upload_file(srv, name, data, parent='root', kind='image', mime='image/png'):
    buf = data.encode('utf-8') if isinstance(data, str) else data
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'add file {name} {st} {js}')
    fp = hashlib.sha256(buf).hexdigest()
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': fp})
    ok(st in (200, 201), f'create upload {st} {js}')
    up = js.get('uploadId') or fid
    st, _ = api(srv, 'PUT', f'/uploads/{up}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    eq(st, 204, 'put part')
    st, js = api(srv, 'POST', f'/uploads/{up}/complete', {})
    eq(st, 200, f'complete {js}')
    return fid


def tiny_png(w=64, h=48):
    raw = b''.join(b'\x00' + bytes([186, 72, 52] * w) for _ in range(h))
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw))
            + chunk(b'IEND', b''))


def attach_errors(ctx, collector, label, ignore_network=False):
    def on_page(page):
        page.on('console', lambda m: collector.append(f'{label}:console:{m.text}')
                if m.type == 'error' and not (ignore_network and m.text.startswith('Failed to load resource')) else None)
        page.on('pageerror', lambda e: collector.append(f'{label}:pageerror:{e}'))
    ctx.on('page', on_page)


def no_overflow(page):
    return page.evaluate("() => ({doc: document.documentElement.scrollWidth - innerWidth, body: document.body.scrollWidth - innerWidth})")


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    acct = Server('acct', 'account'); pub = Server('pub', 'public')
    errors = []
    try:
        acct.start(); pub.start()
        folder = create_folder(acct, '项目卷宗')
        outer = add_file(acct, '年度报告.pdf', 'pdf', 2048, parent=folder, mime='application/pdf')
        add_file(acct, '年度计划.docx', 'doc', 1024, mime='application/msword')
        missing_img = add_file(acct, '山水合影.jpg', 'image', 5000, mime='image/jpeg')
        real_img = upload_file(acct, '封面图.png', tiny_png(), kind='image', mime='image/png')
        add_file(acct, '季度纪要.md', 'doc', 512, mime='text/markdown')
        st, sh = api(acct, 'POST', '/shares', {'ids': [outer], 'perm': 'download', 'expiryDays': 7,
                                               'allowComments': False, 'name': 'E55 分享页过渡检查'})
        eq(st, 201, 'create share'); slug = sh['slug']

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def new_desktop(label, **extra):
                opts = {'viewport': {'width': 1440, 'height': 900}}; opts.update(extra)
                ctx = browser.new_context(**opts); attach_errors(ctx, errors, label)
                return ctx, ctx.new_page()

            ctx, page = new_desktop('desktop')

            def wait_palette_open():
                page.wait_for_selector('#e55Cmdk:not([hidden])', timeout=5000)
                page.wait_for_function("() => document.getElementById('e55Cmdk').classList.contains('is-open')", timeout=3000)
                page.wait_for_timeout(320)

            def wait_palette_closed():
                page.wait_for_function("() => document.getElementById('e55Cmdk').hidden", timeout=3000)
                page.wait_for_timeout(120)

            def open_palette_by_key():
                page.keyboard.press('Control+K'); wait_palette_open()

            def t_desktop_open_jump():
                page.goto(acct.base + '/', wait_until='domcontentloaded')
                page.wait_for_selector('.row', timeout=12000); page.wait_for_timeout(600)
                ok(page.locator('#cmdBtn').is_visible(), '桌面顶栏调阅台按钮不可见')
                eq(page.locator('#e55SideCmd').is_visible(), False, '宽屏侧栏不应重复显示入口')
                open_palette_by_key()
                eq(page.evaluate('document.activeElement.id'), 'e55CmdInput', '打开后焦点应在调阅台输入框')
                eq(page.evaluate("document.querySelector('.app').inert"), True, '调阅台打开时主应用应 inert')
                ok(page.locator('.e55-cmd-row').count() >= 5, '默认应列出最近档案与指令')
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                ok('最近在册' in page.locator('#e55CmdList').inner_text(), '缺少最近在册分组')
                ok('指令' in page.locator('#e55CmdList').inner_text(), '缺少指令分组')
                first = page.locator('.e55-cmd-row.is-active .e55-cmd-label').inner_text()
                page.keyboard.press('ArrowDown'); page.wait_for_timeout(120)
                second = page.locator('.e55-cmd-row.is-active .e55-cmd-label').inner_text()
                ok(first != second, '方向键未移动活动项')
                page.screenshot(path=str(SHOTS / 'desktop-palette.png'))
                page.locator('#e55CmdInput').fill('报告'); page.wait_for_timeout(260)
                row_labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                ok(row_labels and row_labels[0] == '年度报告.pdf', '搜索命中顺序错误: ' + str(row_labels))
                ok(any('在整个云盘搜索「报告」' in x for x in row_labels), '缺少全盘搜索转交项')
                page.screenshot(path=str(SHOTS / 'desktop-palette-search.png'))
                page.keyboard.press('Enter'); wait_palette_closed()
                page.wait_for_selector('#content.with-drawer', timeout=5000)
                page.wait_for_timeout(320)
                eq(page.locator('#drawerName').inner_text(), '年度报告.pdf', '跳转后未打开目标详情')
                ok('项目卷宗' in page.locator('#crumbs').inner_text(), '未进入目标父目录: ' + page.locator('#crumbs').inner_text())
                stt = page.evaluate("() => ({folder: state.folder, detail: state.detail, inert: document.querySelector('.app').inert})")
                eq(stt['folder'], folder, 'state.folder'); eq(stt['detail'], outer, 'state.detail'); eq(stt['inert'], False, '关闭后解除 inert')
                page.screenshot(path=str(SHOTS / 'desktop-palette-jump.png'))
                page.keyboard.press('Escape'); page.wait_for_timeout(260)
                page.keyboard.press('Escape'); page.wait_for_timeout(200)
            test('调阅台：桌面按钮/⌘K 打开、方向键、命中排序、回车打开嵌套文件详情', t_desktop_open_jump)

            def t_actions_grid_theme():
                open_palette_by_key()
                page.locator('#e55CmdInput').fill('网格'); page.wait_for_timeout(260)
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                ok(labels and labels[0] == '切换为网格视图', '网格指令缺失或排序错: ' + str(labels))
                page.keyboard.press('Enter'); wait_palette_closed()
                page.wait_for_timeout(300)
                ok(page.locator('#list.grid').count() == 1, '未切到网格视图')
                eq(page.locator('#viewGrid').get_attribute('aria-pressed'), 'true', 'viewGrid 未激活')
                tr = page.evaluate("getComputedStyle(document.querySelector('.viewtoggle'), '::before').transform")
                ok(tr not in ('none', ''),
                   '视图滑轨没有位移: ' + str(tr))
                open_palette_by_key()
                page.locator('#e55CmdInput').fill('夜读'); page.wait_for_timeout(260)
                page.keyboard.press('Enter'); wait_palette_closed()
                eq(page.evaluate('document.documentElement.dataset.theme'), 'dark', '主题指令未切到深色')
                ok('夜读' in page.locator('#toasts').inner_text(), '切换深色后缺少 Toast 回执')
                open_palette_by_key()
                page.screenshot(path=str(SHOTS / 'desktop-palette-dark.png'))
                page.keyboard.press('Escape'); wait_palette_closed()
                open_palette_by_key()
                page.locator('#e55CmdInput').fill('纸本'); page.wait_for_timeout(260)
                page.keyboard.press('Enter'); wait_palette_closed()
                eq(page.evaluate('document.documentElement.dataset.theme'), 'light', '未切回浅色')
                page.evaluate("document.querySelectorAll('.toast').forEach(e => e.remove())")
            test('调阅台指令：切网格（滑轨位移）与明暗主题切换并回执', t_actions_grid_theme)

            def t_accessibility():
                page.locator('#cmdBtn').click(); wait_palette_open()
                eq(page.evaluate('document.activeElement.id'), 'e55CmdInput', '按钮打开后焦点不在输入框')
                page.locator('#e55CmdInput').fill('报'); page.wait_for_timeout(200)
                eq(page.locator('#e55CmdClear').is_visible(), True, '有输入时应显示清空按钮')
                page.keyboard.press('Tab'); page.wait_for_timeout(80)
                eq(page.evaluate('document.activeElement.id'), 'e55CmdClear', 'Tab 未圈到清空按钮')
                page.keyboard.press('Shift+Tab'); page.wait_for_timeout(80)
                eq(page.evaluate('document.activeElement.id'), 'e55CmdInput', 'Shift+Tab 未回到输入框')
                desc = page.evaluate("document.getElementById('e55CmdInput').getAttribute('aria-activedescendant')")
                ok(desc and page.locator('#' + desc + '.is-active').count() == 1, 'aria-activedescendant 与活动行不一致')
                page.keyboard.press('Escape'); wait_palette_closed()
                eq(page.evaluate('document.activeElement.id'), 'cmdBtn', '关闭后焦点未还给入口按钮')
                eq(page.evaluate("document.querySelector('.app').inert"), False, 'Esc 关闭后未解除 inert')
                page.keyboard.press('Meta+K'); wait_palette_open()
                page.mouse.click(40, 40); wait_palette_closed()
                eq(page.evaluate('document.activeElement.id'), 'cmdBtn', '点遮罩关闭后焦点未恢复')
            test('无障碍：Tab 焦点圈、aria-activedescendant、Esc/遮罩关闭与焦点归还、Meta+K', t_accessibility)

            def t_global_search():
                open_palette_by_key()
                q = 'zz绝无此档'
                page.locator('#e55CmdInput').fill(q); page.wait_for_timeout(280)
                labels = page.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                eq(len(labels), 1, '唯一命中应只剩全盘搜索项: ' + str(labels))
                ok('在整个云盘搜索「' + q + '」' in labels[0], '全盘搜索文案错误: ' + labels[0])
                page.keyboard.press('Enter'); wait_palette_closed()
                page.wait_for_timeout(420)
                st = page.evaluate("() => ({q: state.query, view: state.view, folder: state.folder, sval: document.getElementById('search').value})")
                eq(st['q'], q, '全盘搜索未写入 query'); eq(st['sval'], q, '搜索框未同步'); eq(st['view'], 'files', '未回到文件视图'); eq(st['folder'], 'root', '未回到根目录')
                ok(page.locator('.row[data-id]').count() == 0, '无匹配时仍显示结果行')
                page.screenshot(path=str(SHOTS / 'desktop-search-empty.png'))
                page.evaluate("() => { const s = document.getElementById('search'); s.value = ''; s.dispatchEvent(new Event('input', {bubbles:true})); }")
                page.wait_for_timeout(320)
            test('调阅台转交全盘搜索：无本地命中时回根目录并同步搜索框与空态', t_global_search)

            def t_toast_pause():
                page.evaluate("""() => {
                  document.querySelectorAll('.toast').forEach(e => e.remove());
                  toast('撤销计时测试', '撤销', () => {}, 1000);
                }""")
                page.wait_for_selector('.toast', timeout=2000); page.wait_for_timeout(100)
                t = page.locator('.toast').last
                eq(t.evaluate("el => el.style.getPropertyValue('--toast-ms')"), '1000ms', 'Toast 未写入节奏变量')
                eq(t.evaluate("el => getComputedStyle(el, '::after').animationName"), 'e55ToastDrain', 'Toast 缺少进度线动画')
                t.hover(); page.wait_for_timeout(120)
                ok('is-paused' in (t.get_attribute('class') or ''), '悬停未暂停 Toast')
                eq(t.evaluate("el => getComputedStyle(el, '::after').animationPlayState"), 'paused', '进度线未暂停')
                page.wait_for_timeout(1200)
                ok(page.locator('.toast').count() == 1, '悬停期间 Toast 不应被计时器关闭')
                page.mouse.move(12, 12); page.wait_for_timeout(180)
                ok('is-paused' not in (t.get_attribute('class') or ''), '移出后未恢复计时')
                ok(page.locator('.toast').count() == 1, '恢复计时后应留有余量')
                page.wait_for_timeout(1450)
                eq(page.locator('.toast').count(), 0, '恢复计时后 Toast 未自动消失')
            test('Toast：悬停暂停计时、进度线暂停，移出后按剩余时间自动消失', t_toast_pause)

            def t_photos():
                open_palette_by_key()
                page.locator('#e55CmdInput').fill('照片'); page.wait_for_timeout(260)
                page.keyboard.press('Enter'); wait_palette_closed()
                page.wait_for_selector('#list.e15-photos', timeout=5000); page.wait_for_timeout(500)
                eq(page.locator('.e15-photo').count(), 2, '照片视图项数错误')
                eq(page.locator('.e15-photo.is-missing').count(), 1, '无内容图片未进入占位态')
                miss = page.locator('.e15-photo.is-missing')
                ok('山水合影.jpg' in miss.inner_text() and '暂无预览' in miss.inner_text(), '缺失占位卡文案错误')
                eq(miss.locator('img').count(), 0, '缺失占位卡仍存在 img 破图')
                good = page.locator('.e15-photo:not(.is-missing)')
                eq(good.count(), 1, '真实图片未正常渲染')
                page.wait_for_function("() => { const i = document.querySelector('.e15-photo:not(.is-missing) img'); return i && i.complete && i.naturalWidth > 0; }", timeout=8000)
                page.screenshot(path=str(SHOTS / 'desktop-photos.png'))
                miss.click(); page.wait_for_selector('#e15Lb .e15-lb-missing', timeout=3000)
                ok('暂无可用预览' in page.locator('#e15Lb .e15-lb-missing').inner_text(), '灯箱缺失回退文案错误')
                page.screenshot(path=str(SHOTS / 'desktop-photo-lightbox-missing.png'))
                page.keyboard.press('Escape'); page.wait_for_timeout(220)
                eq(page.locator('#e15Lb').count(), 0, '灯箱 Esc 未关闭')
                good.click(); page.wait_for_selector('#e15Lb img', timeout=3000)
                page.wait_for_function("() => { const i = document.querySelector('#e15Lb img'); return i && i.complete && i.naturalWidth > 0; }", timeout=5000)
                page.keyboard.press('Escape'); page.wait_for_timeout(220)
                eq(page.locator('#e15Lb').count(), 0, '真实图片灯箱 Esc 未关闭')
            test('照片视图：缺失项变为占位卡与灯箱回退，真实图片仍正常加载显示', t_photos)
            ctx.close()

            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                attach_errors(mctx, errors, 'mobile')
                mp = mctx.new_page()
                mp.goto(acct.base + '/', wait_until='domcontentloaded'); mp.wait_for_selector('.row', timeout=12000); mp.wait_for_timeout(600)
                eq(mp.locator('#cmdBtn').is_visible(), False, '手机顶栏不应挤入调阅台按钮')
                mp.locator('#menuBtn').click(); mp.wait_for_timeout(450)
                ok(mp.locator('#e55SideCmd').is_visible(), '手机侧栏缺少调阅台入口')
                mp.screenshot(path=str(SHOTS / 'mobile-sidebar-cmd.png'))
                mp.locator('#e55SideCmd').click(); mp.wait_for_timeout(450)
                ok(mp.locator('#e55Cmdk').is_visible(), '手机调阅台未打开')
                ok('is-open' in (mp.locator('#e55Cmdk').get_attribute('class') or ''), '手机调阅台未进入动画态')
                eq(mp.evaluate('document.activeElement.id'), 'e55CmdInput', '手机调阅台焦点不在输入框')
                eq(mp.evaluate("document.body.classList.contains('nav-open')"), False, '打开调阅台后侧栏未收起')
                box = mp.locator('.e55-cmd-panel').bounding_box(); ok(box, '无面板尺寸')
                ok(abs((box['y'] + box['height']) - 844) <= 2, f"手机面板未贴底: {box}")
                ok(abs(box['width'] - 390) <= 1 and abs(box['x']) <= 1, f"手机面板未满宽: {box}")
                ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'手机调阅台横向溢出 {ov}')
                ok('点按条目调阅' in mp.locator('.e55-cmd-foot').inner_text(), '手机页脚缺少触屏提示')
                mp.screenshot(path=str(SHOTS / 'mobile-palette.png'))
                mp.locator('#e55CmdInput').fill('报告'); mp.wait_for_timeout(300)
                mp.locator('.e55-cmd-row').first.click(); mp.wait_for_timeout(420)
                mp.wait_for_function("() => document.getElementById('e55Cmdk').hidden", timeout=3000)
                mp.wait_for_selector('#content.with-drawer', timeout=5000); mp.wait_for_timeout(350)
                eq(mp.locator('#drawerName').inner_text(), '年度报告.pdf', '手机调阅台未打开目标详情')
                ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'手机跳转后横向溢出 {ov}')
                mp.screenshot(path=str(SHOTS / 'mobile-palette-jump.png'))
                mctx.close()
            test('手机 390×844：侧栏入口、底部抽屉贴底满宽、无横向溢出、点按跳转详情', t_mobile)

            def t_reduced():
                rctx, rp = new_desktop('reduced', viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                rp.goto(acct.base + '/', wait_until='domcontentloaded'); rp.wait_for_selector('.row', timeout=12000); rp.wait_for_timeout(500)
                rp.keyboard.press('Control+K'); rp.wait_for_selector('#e55Cmdk:not([hidden])', timeout=3000); rp.wait_for_timeout(80)
                eq(rp.locator('.e55-cmd-row').first.evaluate("el => getComputedStyle(el).animationName"), 'none', '减弱动效下行入场动画未关闭')
                dur = rp.locator('.e55-cmd-panel').evaluate("el => getComputedStyle(el).transitionDuration")
                ok(all(float(x.strip().rstrip('s')) <= 0.002 for x in dur.split(',')), '减弱动效下浮层过渡未收敛: ' + dur)
                rp.keyboard.press('Escape'); rp.wait_for_function("() => document.getElementById('e55Cmdk').hidden", timeout=1000)
                rctx.close()
            test('reduced-motion：调阅台行入场禁用，浮层过渡收敛', t_reduced)

            def t_share_vt():
                init = """(() => {
                  window.__vtCalls = 0;
                  const orig = Document.prototype.startViewTransition;
                  if (orig) Document.prototype.startViewTransition = function(){
                    window.__vtCalls++; return orig.apply(this, arguments);
                  };
                })();"""
                # 普通主页面：导航仍走 ViewTransition
                nctx = browser.new_context(viewport={'width': 1280, 'height': 800}); nctx.add_init_script(init)
                np = nctx.new_page(); np.goto(acct.base + '/', wait_until='domcontentloaded'); np.wait_for_selector('.row', timeout=12000); np.wait_for_timeout(500)
                np.evaluate("goView('recent')"); np.wait_for_timeout(420)
                ok(np.evaluate('window.__vtCalls') > 0, '普通主页面 ViewTransition 不应被误伤')
                nctx.close()
                # 分享失败页：不应触发任何 ViewTransition，避免旧骨架快照透底
                sctx = browser.new_context(viewport={'width': 1440, 'height': 900}); sctx.add_init_script(init)
                sp = sctx.new_page()
                sp.on('pageerror', lambda e: errors.append('share:pageerror:' + str(e)))
                sp.route('**/s/' + slug + '*', lambda route: route.fulfill(status=503, content_type='application/json', body='{"error":"E55 simulated outage"}'))
                sp.goto(acct.base + '/?share=' + slug, wait_until='domcontentloaded')
                sp.wait_for_selector('#e12Retry', timeout=15000); sp.wait_for_timeout(220)
                eq(sp.evaluate('window.__vtCalls'), 0, '分享页不应触发 ViewTransition')
                eq(sp.evaluate("document.elementFromPoint(innerWidth/2, innerHeight/2).closest('#e12Share') !== null"), True, '分享失败页未盖住主应用')
                ok(sp.locator('#e12Retry').is_visible(), '分享失败页缺少重新加载按钮')
                sp.screenshot(path=str(SHOTS / 'share-failure-no-vt.png'))
                sctx.close()
            test('分享页过渡：普通页面保留 ViewTransition，?share= 失败页 0 次 ViewTransition 且遮盖主应用', t_share_vt)

            def t_public():
                pctx, pp = new_desktop('public')
                pp.goto(pub.base + '/', wait_until='domcontentloaded'); pp.wait_for_timeout(1000)
                pp.keyboard.press('Control+K'); pp.wait_for_selector('#e55Cmdk:not([hidden])', timeout=5000); pp.wait_for_timeout(320)
                labels = pp.locator('.e55-cmd-row .e55-cmd-label').all_inner_texts()
                ok('上传文件' in labels and '新建文件夹' in labels, '公共版调阅台缺少基础指令: ' + str(labels))
                ok('打开流转账' not in labels and '打开后台管理' not in labels, '公共版不应出现账户管理指令: ' + str(labels))
                ov = no_overflow(pp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'公共版调阅台横向溢出 {ov}')
                pp.screenshot(path=str(SHOTS / 'public-palette.png'))
                pp.keyboard.press('Escape')
                pp.wait_for_function("() => document.getElementById('e55Cmdk').hidden", timeout=3000)
                pctx.close()
            test('公共版边界：调阅台可用但隐藏流转账/后台管理指令', t_public)

            browser.close()
    finally:
        acct.stop(); pub.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\nE55 结果：{passed}/{len(results)} 通过')
    if errors:
        print('console/pageerror 记录：')
        for e in errors[:20]: print('  -', e)
    if passed != len(results) or errors:
        sys.exit(1)


if __name__ == '__main__':
    main()