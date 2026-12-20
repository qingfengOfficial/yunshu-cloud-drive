#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E52 卷宗设计补完验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e52-dossier-check.py
覆盖：开卷空态 / 空文件夹 / 空视图 / 移动端卷宗签条 / 卷首事实与图例交互 /
      公共投递版空态 / 深色 / reduced-motion / 零 console 与 pageerror / 截图。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e52-dossier'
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
        self.token = 'e52-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e52-' + name + '-' + str(os.getpid()))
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


def api(srv, method, path, body=None, raw=None, headers=None, token=True):
    hd = dict(headers or {})
    if token: hd['Authorization'] = 'Bearer ' + srv.token
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


def create_folder(srv, name):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': 'root'})
    ok(st in (200, 201), f'create folder {st} {js}')
    return fid


def add_file(srv, name, kind, size, parent='root', mime='application/octet-stream'):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': size, 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'add file {name} {st} {js}')
    return fid


def upload_file(srv, name, text, parent='root'):
    fid = add_file(srv, name, 'code', 0, parent, 'text/plain')
    buf = text.encode('utf-8'); fp = hashlib.sha256(buf).hexdigest()
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': 'text/plain', 'fingerprint': fp})
    ok(st in (200, 201), f'create upload {st} {js}')
    up = js.get('uploadId') or fid
    st, _ = api(srv, 'PUT', f'/uploads/{up}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    eq(st, 204, 'put part')
    st, js = api(srv, 'POST', f'/uploads/{up}/complete', {})
    eq(st, 200, f'complete {js}')
    return fid


def patch(srv, fid, body):
    st, js = api(srv, 'PATCH', f'/files/{fid}', body)
    eq(st, 200, f'patch {body} {js}')
    return js


def wait_brief(page, sel, timeout=8000):
    page.wait_for_function("(s) => { const el = document.querySelector(s); return el && !el.hidden; }", arg=sel, timeout=timeout)
    page.wait_for_timeout(220)


def no_overflow(page):
    return page.evaluate("""() => ({
      doc: document.documentElement.scrollWidth - innerWidth,
      body: document.body.scrollWidth - innerWidth
    })""")


def attach_errors(ctx, collector, label):
    def on_page(page):
        page.on('console', lambda m: collector.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
        page.on('pageerror', lambda e: collector.append(f'{label}:pageerror:{e}'))
    ctx.on('page', on_page)


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    acct = Server('acct', 'account'); pub = Server('pub', 'public')
    errors = []
    try:
        acct.start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            actx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(actx, errors, 'desktop')
            page = actx.new_page()
            page.goto(acct.base + '/', wait_until='domcontentloaded')
            page.wait_for_selector('.e52-empty[data-e52-empty="first-account"]', timeout=12000)
            page.wait_for_timeout(350)

            def t_first_desktop():
                box = page.locator('.e52-empty[data-e52-empty="first-account"]')
                ok(box.is_visible(), '开卷空态不可见')
                txt = box.inner_text()
                ok('开卷' in txt and 'FIRST ARCHIVE' in txt, '缺少开卷眉题')
                ok('你的档案室，还没有第一份卷宗' in txt, '缺少开卷主标题')
                eq(page.locator('.e52-empty .e52-steps li').count(), 3, '三步说明数量')
                ok(page.locator('.e52-empty [data-act="upload"]').count() == 1, '缺少上传按钮')
                ok(page.locator('.e52-empty [data-act="newfolder"]').count() == 1, '缺少新建文件夹按钮')
                ok(page.locator('.e52-folio').is_visible(), '缺少开卷折页插画')
                ov = no_overflow(page); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'桌面空态横向溢出 {ov}')
                page.screenshot(path=str(SHOTS / 'desktop-empty-first.png'))

            def t_first_ledger_link():
                page.locator('.e52-empty [data-e52-ledger]').click()
                page.wait_for_selector('#e49Ledger.is-open', timeout=5000)
                page.wait_for_function("() => window.E49Activity.state.loaded === true && window.E49Activity.state.loading === false", timeout=8000)
                ok(page.evaluate("window.E49Activity.state.open"), '开卷空态未能打开流转账')
                page.keyboard.press('Escape'); page.wait_for_timeout(320)
                ok(not page.evaluate("window.E49Activity.state.open"), 'Esc 后流转账未关闭')

            def t_empty_folder_and_views():
                empty_fid = create_folder(acct, '空卷待填')
                page.reload(wait_until='domcontentloaded')
                page.wait_for_selector('.row', timeout=12000); page.wait_for_timeout(500)
                page.evaluate("(id) => goFolder(id)", empty_fid); page.wait_for_timeout(550)
                page.wait_for_selector('.e52-empty[data-e52-empty="folder"]', timeout=5000)
                ftxt = page.locator('.e52-empty').inner_text()
                ok('空卷' in ftxt and '「空卷待填」里还没有文件' in ftxt, f'空文件夹文案不对: {ftxt[:80]}')
                ok(page.locator('.e52-empty [data-act="upload"]').count() == 1, '空文件夹缺少上传按钮')
                page.screenshot(path=str(SHOTS / 'desktop-empty-folder.png'))
                # 各视图空态
                page.evaluate("goView('star')"); page.wait_for_timeout(420)
                ok('还没有收藏的卷宗' in page.locator('.e52-empty').inner_text(), '收藏空态标题不对')
                page.locator('.e52-empty [data-e52-goto="files"]').click(); page.wait_for_timeout(420)
                ok(page.evaluate("state.view") == 'files', '空态「浏览全部文件」未返回文件视图')
                page.evaluate("goView('share')"); page.wait_for_timeout(380)
                ok('还没有人分享给你' in page.locator('.e52-empty').inner_text(), '共享空态标题不对')
                page.evaluate("goView('recent')"); page.wait_for_timeout(380)
                ok('最近还没有动静' in page.locator('.e52-empty').inner_text(), '最近空态标题不对')
                ok(page.locator('.e52-empty [data-act="upload"]').count() == 1, '最近空态缺少上传按钮')
                page.evaluate("goView('trash')"); page.wait_for_timeout(380)
                tt = page.locator('.e52-empty').inner_text()
                ok('回收站是空的' in tt and '待清理' in tt, f'回收站空态文案不对: {tt[:60]}')
                page.locator('.e52-empty [data-e52-ledger]').click()
                page.wait_for_selector('#e49Ledger.is-open', timeout=5000); page.keyboard.press('Escape'); page.wait_for_timeout(300)
                ok(not page.evaluate("window.E49Activity.state.open"), '回收站空态流转账未关闭')
                # 搜索空态保持 E45 原样，不套 E52 开卷折页
                page.evaluate("goFolder('root')"); page.wait_for_timeout(300)
                page.locator('#search').fill('zzzz-no-match-e52'); page.wait_for_timeout(900)
                ok(page.locator('.e52-empty').count() == 0, '搜索空态不应套用 E52 卷宗空页')
                ok('没有找到匹配的文件' in page.locator('#list').inner_text(), '搜索空态标题丢失')
                page.locator('#search').fill(''); page.wait_for_timeout(500)
                page.evaluate("goFolder('root')"); page.wait_for_timeout(300)

            def t_first_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                attach_errors(mctx, errors, 'mobile-empty')
                mp = mctx.new_page(); mp.goto(acct.base + '/', wait_until='domcontentloaded')
                mp.wait_for_selector('.e52-empty[data-e52-empty="first-account"]', timeout=10000); mp.wait_for_timeout(350)
                ok(not mp.locator('.e52-folio').is_visible(), '手机空态不应展示大折页插画，避免挤压首屏')
                ok(mp.locator('.e52-empty .e52-steps li').count() == 3, '手机空态缺少三步说明')
                ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'手机空态横向溢出 {ov}')
                mp.screenshot(path=str(SHOTS / 'mobile-empty-first.png'))
                mctx.close()

            test('桌面端：空库「开卷」空态完整、三步说明与无横向溢出', t_first_desktop)
            test('桌面端：开卷空态可直达流转账并 Esc 关闭', t_first_ledger_link)
            test('手机 390×844：开卷空态紧凑无溢出', t_first_mobile)
            test('桌面端：空文件夹与收藏/共享/最近/回收站空页正确，搜索空态不误改', t_empty_folder_and_views)

            # ── 灌入多类型数据与分享事件 ──
            folder = create_folder(acct, '设计档案 2026')
            sub = create_folder(acct, '子目录'); api(acct, 'PATCH', f'/files/{sub}', {'parent': folder})
            add_file(acct, '封面主视觉.png', 'image', 2400000, folder, 'image/png')
            add_file(acct, '项目复盘.pdf', 'pdf', 320000, folder, 'application/pdf')
            add_file(acct, '交互规范.md', 'code', 14000, folder, 'text/markdown')
            add_file(acct, '演示片段.mp4', 'video', 4200000, folder, 'video/mp4')
            main_id = upload_file(acct, 'E52-主档.txt', 'E52 流转账与卷宗测试正文')
            patch(acct, main_id, {'star': True})
            st, sh = api(acct, 'POST', '/shares', {'ids': [main_id], 'perm': 'view', 'expiryDays': 7, 'name': 'E52 分享', 'allowComments': True})
            ok(st in (200, 201), f'create share {st} {sh}')

            page.reload(wait_until='domcontentloaded')
            page.wait_for_selector('.row', timeout=12000); page.wait_for_timeout(650)
            wait_brief(page, '#ledgerBrief')

            def t_root_facts():
                ok(page.locator('#lbTrash').get_attribute('role') == 'button', '回收站事实未变成可点按钮')
                ok(page.locator('#lbShared').get_attribute('role') == 'button', '已分享事实未变成可点按钮')
                page.locator('#lbTrash').click(); page.wait_for_timeout(420)
                eq(page.evaluate("state.view"), 'trash', '点击卷首回收站未进入回收站视图')
                page.evaluate("goFolder('root')"); page.wait_for_timeout(500); wait_brief(page, '#ledgerBrief')
                # 键盘触发「已分享」
                page.locator('#lbShared').focus(); page.keyboard.press('Enter')
                page.wait_for_selector('#e49Ledger.is-open', timeout=5000)
                page.wait_for_function("() => window.E49Activity.state.loaded === true && window.E49Activity.state.loading === false", timeout=8000)
                eq(page.evaluate("window.E49Activity.state.category"), 'share', '已分享未默认打开分享分类')
                ok(page.locator('[data-e49-cat="share"]').get_attribute('aria-pressed') == 'true', '分享分类按钮未激活')
                page.screenshot(path=str(SHOTS / 'desktop-share-ledger.png'))
                page.keyboard.press('Escape'); page.wait_for_timeout(300)
                # 再次通过顶栏打开应回到全部分类
                page.locator('#activityTopBtn').click(); page.wait_for_selector('#e49Ledger.is-open', timeout=5000)
                page.wait_for_function("() => window.E49Activity.state.loaded === true", timeout=8000)
                eq(page.evaluate("window.E49Activity.state.category"), 'all', '重新打开流转账应回到全部分类')
                page.keyboard.press('Escape'); page.wait_for_timeout(300)

            def t_legend_filter():
                page.evaluate("(id) => goFolder(id)", folder); page.wait_for_timeout(650)
                wait_brief(page, '#folderBrief')
                btns = page.locator('#fbLegend .fb-leg-btn')
                ok(btns.count() >= 2, f'文件夹卷宗可点图例不足: {btns.count()}')
                img = page.locator('#fbLegend .fb-leg-btn[data-e52-filter="image"]')
                ok(img.count() == 1, '缺少图片类型图例按钮')
                img.focus(); page.keyboard.press('Enter'); page.wait_for_timeout(550)
                eq(page.evaluate("state.filter"), 'image', '图例回车未应用图片筛选')
                ok(page.locator('.chip[data-filter="image"]').get_attribute('aria-pressed') == 'true', '图片筛选 chip 未激活')
                rows = page.locator('#list .row').all_inner_texts()
                ok(len(rows) == 1 and '封面主视觉.png' in rows[0], f'图片筛选结果不对: {rows}')
                ok(page.evaluate("document.getElementById('folderBrief').hidden"), '筛选后文件夹卷宗应隐藏')
                page.locator('.chip[data-filter="all"]').click(); page.wait_for_timeout(500)
                wait_brief(page, '#folderBrief')
                page.screenshot(path=str(SHOTS / 'desktop-folder-legend.png'))
                # 视图卷宗图例（最近使用）
                page.evaluate("goView('recent')"); page.wait_for_timeout(650)
                wait_brief(page, '#viewBrief')
                vbtns = page.locator('#vbLegend .fb-leg-btn')
                ok(vbtns.count() >= 1, '视图卷宗缺少可点图例')
                doc = page.locator('#vbLegend .fb-leg-btn[data-e52-filter="doc"]')
                if doc.count():
                    doc.click(); page.wait_for_timeout(550)
                    eq(page.evaluate("state.filter"), 'doc', '视图图例点击未应用文档筛选')
                    vrows = page.locator('#list .row').all_inner_texts()
                    ok(any('项目复盘.pdf' in r for r in vrows) and all('封面主视觉.png' not in r for r in vrows), f'视图文档筛选结果不对: {vrows}')
                    ok(page.evaluate("document.getElementById('viewBrief').hidden"), '筛选后视图卷宗应隐藏')
                page.locator('.chip[data-filter="all"]').click(); page.wait_for_timeout(450)
                page.evaluate("goFolder('root')"); page.wait_for_timeout(650); wait_brief(page, '#ledgerBrief')

            def t_mobile_strip():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                attach_errors(mctx, errors, 'mobile-strip'); mp = mctx.new_page()
                mp.goto(acct.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => { const s=document.getElementById('e52Strip'); return s && !s.hidden; }", timeout=10000)
                mp.wait_for_timeout(350)
                ok(mp.locator('#e52Strip').is_visible(), '手机根目录卷宗签条不可见')
                eq(mp.locator('#e52Kicker').inner_text(), '全库', '根目录签条眉题')
                ok('件在册' in mp.locator('#e52Main').inner_text(), '根目录签条主信息缺件数')
                ok(mp.locator('#e52Bars.is-week i').count() == 7, '根目录签条应变出 7 日迷你柱')
                ok('近7日' in mp.locator('#e52Note').inner_text(), '根目录签条缺近七日')
                ok(mp.locator('#e52Act').is_visible(), '根目录签条缺流转账入口')
                ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'手机签条横向溢出 {ov}')
                fit = mp.evaluate("() => { const s=document.getElementById('e52Strip'); return s.scrollWidth - s.clientWidth; }")
                ok(fit <= 1, f'手机签条内容横向溢出 {fit}')
                mp.screenshot(path=str(SHOTS / 'mobile-strip-root.png'))
                # 签条 -> 流转账
                mp.locator('#e52Act').click(); mp.wait_for_selector('#e49Ledger.is-open', timeout=5000)
                mp.wait_for_function("() => window.E49Activity.state.loaded === true", timeout=8000)
                ok(mp.evaluate("window.E49Activity.state.open"), '签条流转账按钮未打开账本')
                mp.keyboard.press('Escape'); mp.wait_for_timeout(350)
                ok(not mp.evaluate("window.E49Activity.state.open"), '手机 Esc 未关闭流转账')
                # 文件夹签条
                mp.evaluate("(id) => goFolder(id)", folder); mp.wait_for_timeout(700)
                mp.wait_for_function("() => { const s=document.getElementById('e52Strip'); return s && !s.hidden && s.dataset.kind === 'folder'; }", timeout=8000)
                eq(mp.locator('#e52Kicker').inner_text(), '卷内', '文件夹签条眉题')
                ok(mp.locator('#e52Bars.is-types i').count() >= 2, '文件夹签条缺类型构成条')
                ok('今日改动' in mp.locator('#e52Note').inner_text(), '文件夹签条缺今日改动')
                ok(not mp.locator('#e52Act').is_visible(), '文件夹签条不应显示流转账按钮')
                ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'文件夹签条横向溢出 {ov}')
                mp.screenshot(path=str(SHOTS / 'mobile-strip-folder.png'))
                # 视图签条
                mp.evaluate("goView('recent')"); mp.wait_for_timeout(700)
                mp.wait_for_function("() => { const s=document.getElementById('e52Strip'); return s && !s.hidden && s.dataset.kind === 'view'; }", timeout=8000)
                eq(mp.locator('#e52Kicker').inner_text(), '最近', '视图签条眉题')
                ok(mp.locator('#e52Bars.is-types i').count() >= 1, '视图签条缺类型条')
                ok(mp.locator('#e52Note').inner_text().strip() != '', '视图签条缺辅助数据')
                mp.screenshot(path=str(SHOTS / 'mobile-strip-recent.png'))
                # 抽屉打开时签条隐藏
                mp.evaluate("(id) => { goFolder('root'); setTimeout(() => openDetail(id), 120); }", main_id)
                mp.wait_for_function("() => document.querySelector('#content.with-drawer') && document.getElementById('e52Strip').hidden", timeout=8000)
                mp.evaluate("closeDetail(false)"); mp.wait_for_timeout(500)
                mp.wait_for_function("() => { const s=document.getElementById('e52Strip'); return s && !s.hidden; }", timeout=8000)
                # 深色
                mp.evaluate("document.documentElement.dataset.theme='dark'"); mp.wait_for_timeout(350)
                ok(mp.locator('#e52Strip').is_visible(), '深色下签条不可见')
                ov = no_overflow(mp); ok(ov['doc'] <= 1, f'深色签条横向溢出 {ov}')
                mp.screenshot(path=str(SHOTS / 'mobile-strip-dark.png'))
                mp.evaluate("document.documentElement.dataset.theme='light'")
                mctx.close()
                # reduced-motion
                rctx = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce', is_mobile=True, has_touch=True)
                attach_errors(rctx, errors, 'reduced')
                rp = rctx.new_page(); rp.goto(acct.base + '/', wait_until='domcontentloaded')
                rp.wait_for_function("() => { const s=document.getElementById('e52Strip'); return s && !s.hidden; }", timeout=10000)
                dur = rp.evaluate("getComputedStyle(document.getElementById('e52Act')).transitionDuration")
                sec = float(dur[:-2]) if dur.endswith('ms') else (float(dur[:-1]) if dur.endswith('s') else float(dur))
                ok(sec <= 0.000011, f'reduced-motion 下签条按钮过渡未收敛: {dur}')
                rp.evaluate("goFolder('root')"); rp.wait_for_timeout(300)
                rctx.close()

            test('桌面端：卷首「回收站」可点进入，键盘触发「已分享」直达分享流水', t_root_facts)
            test('桌面端：文件夹与视图卷宗图例可点选筛选并隐藏摘要，全部按钮复位', t_legend_filter)
            test('手机 390×844：根目录/文件夹/视图卷宗签条、账本入口、抽屉隐藏、深色与无溢出', t_mobile_strip)

            # ── 公共投递版 ──
            pub.start()
            def t_public():
                pctx = browser.new_context(viewport={'width': 1440, 'height': 900}); attach_errors(pctx, errors, 'public')
                pp = pctx.new_page(); pub_reqs = []
                pp.on('request', lambda r: pub_reqs.append(r.url))
                pp.goto(pub.base + '/', wait_until='domcontentloaded')
                pp.wait_for_selector('.e52-empty[data-e52-empty="first-public"]', timeout=12000); pp.wait_for_timeout(350)
                ok(not any('/approvals' in u or '/trash' in u for u in pub_reqs), '公共版不应请求审批/回收站等账户接口')
                ok(pp.locator('#e81ApprovalNav, #e82TrashNav, .e81-nav, .e82-nav').count() == 0, '公共版不应注入审批/回收站账户导航')
                txt = pp.locator('.e52-empty').inner_text()
                ok('公开投递' in txt and '投递箱还没有收到文件' in txt, f'公共版空态文案不对: {txt[:80]}')
                ok(pp.locator('.e52-empty [data-e52-ledger]').count() == 0, '公共版空态不应出现流转账入口')
                ok(pp.locator('#e52Strip').count() == 0 or pp.locator('#e52Strip').is_hidden(), '公共版桌面不应显示签条')
                ok(pp.locator('.lb-fact-link').count() == 0, '公共版不应绑定卷首事实入口')
                ov = no_overflow(pp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'公共版桌面横向溢出 {ov}')
                pp.screenshot(path=str(SHOTS / 'public-empty-desktop.png'))
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
                attach_errors(mctx, errors, 'public-mobile'); mp = mctx.new_page()
                mp.goto(pub.base + '/', wait_until='domcontentloaded')
                mp.wait_for_selector('.e52-empty[data-e52-empty="first-public"]', timeout=12000); mp.wait_for_timeout(350)
                ok(mp.locator('#e81ApprovalNav, #e82TrashNav, .e81-nav, .e82-nav').count() == 0, '公共版手机不应注入审批/回收站账户导航')
                ok(mp.locator('#e52Strip').count() == 0 or mp.locator('#e52Strip').is_hidden(), '公共版手机不应显示账户卷宗签条')
                ov = no_overflow(mp); ok(ov['doc'] <= 1 and ov['body'] <= 1, f'公共版手机横向溢出 {ov}')
                mp.screenshot(path=str(SHOTS / 'public-empty-mobile.png'))
                mctx.close(); pctx.close()

            test('公共投递版：空态换公共文案、无账户卷宗/流转账入口、桌面与手机无溢出', t_public)
            browser.close()
    finally:
        acct.stop(); pub.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print()
    if errors:
        print('浏览器错误：')
        for e in errors[:10]: print(' -', e)
    passed_err = 1 if errors else 0
    if errors:
        print('✗ 全部浏览器上下文 console error / pageerror 为 0')
    else:
        print('✓ 全部浏览器上下文 console error / pageerror 为 0'); passed += 1
    print(f'\nE52 设计验收：{passed}/{len(results) + (1 if not errors else 0)} 通过' if not errors else f'\nE52 设计验收：{passed}/{len(results)+1} 通过（含错误项失败）')
    sys.exit(0 if passed == len(results) + 1 and not errors else 1)


if __name__ == '__main__':
    main()
