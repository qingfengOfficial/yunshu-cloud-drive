#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E95 手机/短屏 UI 缺陷复测（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e95-mobile-ui-fixes-check.py
覆盖：
  1) 右键菜单在 1440×900 / 844×390 / 667×375 / 390×844 / 320×568 均完整落在视口内，
     超高时可滚动且最后一个菜单项可达；
  2) 英文模式手机顶栏不再被 ARCHIVE INDEX 伪元素挤压裁切；桌面英文仍保留 ARCHIVE INDEX；
  3) 英文模式详情抽屉快捷操作 320/360/390 换行不裁字，844 横屏保持单行；
  4) 英文模式卷宗签条（全库 / 文件夹 / 最近 / 收藏 / 回收站 / 标签）全英文、不截断、不横向溢出；
  5) 中文模式卷宗签条保持原单行样式，零 pageerror。
"""
import hashlib, importlib.util, json, sys, urllib.error, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / '.tasks' / 'e95-mobile-ui-bugs'
CHROMIUM = '/usr/local/bin/chromium'

spec = importlib.util.spec_from_file_location('e57', ROOT / 'tests' / 'e57-account-motion-check.py')
e57 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e57)
LocalServer = e57.LocalServer

CJK = set('一二三四五六七八九十')


def has_cjk(s):
    return any('\u4e00' <= ch <= '\u9fff' for ch in (s or ''))


def japi(srv, method, path, body=None, raw=None, headers=None, cookie=None):
    h = dict(headers or {})
    if cookie:
        h['Cookie'] = cookie; h.setdefault('Origin', srv.base)
    data = None
    if body is not None:
        data = json.dumps(body).encode(); h.setdefault('Content-Type', 'application/json')
    elif raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode()
        h.setdefault('Content-Type', 'application/octet-stream')
    req = urllib.request.Request(srv.base + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def api_json(srv, method, path, body=None, cookie=None, raw=None, headers=None):
    st, data, h = japi(srv, method, path, body=body, cookie=cookie, raw=raw, headers=headers)
    try:
        return st, json.loads(data.decode() or '{}'), h
    except Exception:
        return st, {}, h


def create_file(srv, name, kind, cookie, parent='root', mime=''):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = api_json(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0,
                                                'parent': parent, 'mime': mime}, cookie=cookie)
    if st not in (200, 201):
        raise RuntimeError(f'create {name}: {st} {j}')
    return fid


def upload_file(srv, name, content, cookie, kind='text', parent='root', mime='text/plain'):
    fid = create_file(srv, name, kind, cookie, parent, mime)
    buf = content if isinstance(content, bytes) else content.encode()
    st, j, _ = api_json(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1,
                         'partSize': 4 * 1024 * 1024, 'mime': mime,
                         'fingerprint': hashlib.sha256(buf).hexdigest()}, cookie=cookie)
    if st not in (200, 201):
        raise RuntimeError(f'init upload {name}: {st} {j}')
    st, _, _ = japi(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, cookie=cookie)
    if st not in (200, 204):
        raise RuntimeError(f'part {name}: {st}')
    st, j, _ = api_json(srv, 'POST', f'/uploads/{fid}/complete', {}, cookie=cookie)
    if st not in (200, 201):
        raise RuntimeError(f'complete {name}: {st} {j}')
    return fid


def seed(srv):
    st, _, h = api_json(srv, 'POST', '/auth/login', {'user': 'admin', 'token': srv.token})
    cookie = h.get('Set-Cookie', '').split(';')[0]
    doc = upload_file(srv, '季度计划.md', '# 季度计划\n\n- 目标一\n- 目标二\n', cookie, kind='doc', mime='text/markdown')
    img = upload_file(srv, '现场截图.png', b'\x89PNG\r\n\x1a\n' + b'0' * 64, cookie, kind='image', mime='image/png')
    upload_file(srv, '会议纪要.txt', '第一行\n第二行\n', cookie)
    folder = create_file(srv, '森林战场', 'folder', cookie)
    for i in range(4):
        upload_file(srv, f'子文件-{i}.txt', f'child {i}\n', cookie, parent=folder)
    api_json(srv, 'POST', '/files/batch', {'action': 'star', 'ids': [doc, img]}, cookie=cookie)
    old = upload_file(srv, '待删除旧稿.txt', 'old', cookie)
    api_json(srv, 'POST', '/files/batch', {'action': 'trash', 'ids': [old]}, cookie=cookie)
    return cookie


passed = 0


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print('  ✓', msg)


def test(name, fn):
    global passed
    print('▶', name)
    fn(); passed += 1


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = LocalServer('e95-mobile', {'quotaGB': 2, 'maxFileGB': 1})
    srv.start()
    seed(srv)
    page_errors = []
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def new_ctx(w, h, state=None, mobile=True):
                kw = dict(viewport={'width': w, 'height': h}, is_mobile=mobile, has_touch=mobile)
                if state:
                    kw['storage_state'] = state
                ctx = browser.new_context(**kw)
                ctx.on('page', lambda pg: pg.on('pageerror', lambda e: page_errors.append(str(e))))
                return ctx

            def wait_app(pg):
                pg.wait_for_function("() => window.YUNSHU_ME && state.loadedOnce && !document.getElementById('e17Gate')", timeout=15000)
                pg.wait_for_timeout(650)

            def ensure_lang(pg, en):
                cur = pg.evaluate("() => document.documentElement.getAttribute('data-ys-lang') || (window.YunshuI18n && window.YunshuI18n.lang) || 'zh'")
                if (cur == 'en') != en:
                    pg.locator('#langBtn').click()
                    pg.wait_for_timeout(850)
                pg.wait_for_function("(en) => (document.documentElement.getAttribute('data-ys-lang') === 'en') === en", arg=en, timeout=5000)

            def login_state(w=1440, h=900):
                ctx = new_ctx(w, h, mobile=False)
                pg = ctx.new_page()
                pg.goto(srv.base + '/', wait_until='domcontentloaded')
                pg.wait_for_selector('#e17Gate', timeout=8000)
                pg.fill('#e17Email', 'admin'); pg.fill('#e17Pass', srv.token)
                pg.click('.e57-go'); wait_app(pg)
                st = ctx.storage_state(); ctx.close()
                return st

            state = login_state()

            # ── 1. 右键菜单不越界、可滚动到底 ──
            def t_ctx_bounds():
                for (w, h) in [(1440, 900), (844, 390), (667, 375), (390, 844), (320, 568)]:
                    ctx = new_ctx(w, h, state, mobile=(w < 768)); pg = ctx.new_page()
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    pg.evaluate("""() => {
                        const row = document.querySelector('#list .row');
                        row.dispatchEvent(new MouseEvent('contextmenu', {bubbles:true, cancelable:true, button:2,
                                                                        clientX: innerWidth - 24, clientY: innerHeight - 24}));
                    }""")
                    pg.wait_for_selector('#ctx', timeout=4000); pg.wait_for_timeout(320)
                    m = pg.evaluate("""() => {
                        const c = document.getElementById('ctx'), r = c.getBoundingClientRect(), cs = getComputedStyle(c);
                        const items = [...c.querySelectorAll('button')].filter(b => getComputedStyle(b).display !== 'none');
                        c.scrollTop = c.scrollHeight;
                        const last = items[items.length - 1].getBoundingClientRect();
                        const cr = c.getBoundingClientRect();
                        return {top: r.top, bottom: r.bottom, left: r.left, right: r.right, vw: innerWidth, vh: innerHeight,
                                oy: cs.overflowY, sh: c.scrollHeight, ch: c.clientHeight, n: items.length,
                                lastTop: last.top, lastBottom: last.bottom, crTop: cr.top, crBottom: cr.bottom,
                                docSW: document.documentElement.scrollWidth};
                    }""")
                    ok(m['top'] >= 0 and m['bottom'] <= h + 1 and m['left'] >= 0 and m['right'] <= w + 1,
                       f'{w}×{h} 右键菜单完全落在视口内：{m["top"]:.0f}..{m["bottom"]:.0f} / {h}')
                    ok(m['oy'] in ('auto', 'scroll') and m['n'] >= 5, f'{w}×{h} 菜单可滚动且项目完整：{m["n"]} 项 {m["oy"]}')
                    ok(m['lastTop'] >= m['crTop'] - 1 and m['lastBottom'] <= m['crBottom'] + 1 and m['lastBottom'] <= h + 1,
                       f'{w}×{h} 滚到底最后一项在菜单内可见：{m["lastTop"]:.0f}..{m["lastBottom"]:.0f}')
                    if (w, h) in [(844, 390), (320, 568)]:
                        pg.screenshot(path=str(SHOTS / f'ctx-{w}x{h}-fixed.png'))
                    ctx.close()
            test('1440/844/667/390/320 右键菜单不越界且滚动到底最后一项可达', t_ctx_bounds)

            # ── 2. 英文手机顶栏不裁切，桌面保留 ARCHIVE INDEX ──
            def t_en_topbar():
                for (w, h) in [(390, 844), (360, 640), (320, 568)]:
                    ctx = new_ctx(w, h, state); pg = ctx.new_page()
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); ensure_lang(pg, True)
                    m = pg.evaluate("""() => { const c = document.getElementById('crumbs'), cur = c.querySelector('.current');
                        const pr = getComputedStyle(c, '::before'), tb = document.querySelector('.topbar');
                        return {cur: cur ? cur.innerText.trim() : '', sw: cur ? cur.scrollWidth : 0, cw: cur ? cur.clientWidth : 0,
                                w: cur ? cur.getBoundingClientRect().width : 0, before: pr.content,
                                tbOver: tb.scrollWidth > tb.clientWidth + 1, docSW: document.documentElement.scrollWidth}; }""")
                    ok(m['cur'] == 'My files', f'{w}×{h} 英文顶栏标题文本正确：{m["cur"]}')
                    ok(m['before'] in ('none', '', 'normal') and m['sw'] <= m['cw'] + 1 and m['w'] >= 40,
                       f'{w}×{h} 手机不渲染 ARCHIVE INDEX，My files 不被裁切：{m}')
                    ok(not m['tbOver'] and m['docSW'] <= w + 1, f'{w}×{h} 顶栏与文档无横向溢出：{m}')
                    if (w, h) == (390, 844):
                        pg.screenshot(path=str(SHOTS / 'en-topbar-390x844-fixed.png'))
                    ctx.close()
                ctx = new_ctx(1440, 900, state, mobile=False); pg = ctx.new_page()
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); ensure_lang(pg, True)
                d = pg.evaluate("""() => { const c = document.getElementById('crumbs'), cur = c.querySelector('.current');
                    return {before: getComputedStyle(c, '::before').content, sw: cur.scrollWidth, cw: cur.clientWidth}; }""")
                ok('ARCHIVE INDEX' in d['before'] and d['sw'] <= d['cw'] + 1, f'1440 桌面英文保留 ARCHIVE INDEX 且标题完整：{d}')
                pg.screenshot(path=str(SHOTS / 'en-topbar-1440x900-fixed.png'))
                ctx.close()
            test('英文手机顶栏标题完整无裁切，桌面英文保留 ARCHIVE INDEX', t_en_topbar)

            # ── 3. 英文抽屉快捷操作不裁字 ──
            def t_en_drawer_qa():
                for (w, h) in [(320, 568), (360, 640), (390, 844), (844, 390)]:
                    ctx = new_ctx(w, h, state, mobile=(w < 768)); pg = ctx.new_page()
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); ensure_lang(pg, True)
                    pg.locator('#list .row', has_text='森林战场').first.click()
                    pg.wait_for_selector('#drawerQA button', timeout=6000); pg.wait_for_timeout(600)
                    m = pg.evaluate("""() => { const qa = document.getElementById('drawerQA');
                        const qr = qa.getBoundingClientRect();
                        const bs = [...qa.querySelectorAll('button')].map(b => { const r = b.getBoundingClientRect();
                            return {t: b.innerText.trim(), sw: b.scrollWidth, cw: b.clientWidth, w: r.width, h: r.height,
                                    top: r.top, left: r.left, right: r.right}; });
                        return {n: bs.length, bs, wrap: getComputedStyle(qa).flexWrap, qw: qr.width, docSW: document.documentElement.scrollWidth}; }""")
                    ok(m['n'] == 5 and all(b['sw'] <= b['cw'] + 1 and b['w'] >= 60 for b in m['bs']),
                       f'{w}×{h} 5 个快捷按钮文字完整不裁切：{[ (b["t"], b["sw"], b["cw"]) for b in m["bs"] ]}')
                    rows = []
                    for t in sorted(b['top'] for b in m['bs']):
                        if not rows or t - rows[-1] > 8: rows.append(t)
                    if w <= 400:
                        ok(len(rows) == 2 and m['wrap'] == 'wrap', f'{w}×{h} 窄屏英文按钮 3+2 两行显示：行数 {len(rows)}')
                    else:
                        ok(len(rows) == 1, f'{w}×{h} 横屏英文按钮保持单行：行数 {len(rows)}')
                    ok(all(b['left'] >= -1 and b['right'] <= w + 1 for b in m['bs']) and m['docSW'] <= w + 1,
                       f'{w}×{h} 按钮均在抽屉宽度内且无横向溢出')
                    if (w, h) in [(320, 568), (390, 844)]:
                        pg.screenshot(path=str(SHOTS / f'en-drawer-qa-{w}x{h}-fixed.png'))
                    ctx.close()
            test('英文抽屉快捷操作 320/360/390 两行不裁字、844 单行', t_en_drawer_qa)

            # ── 4. 英文卷宗签条全英文且不截断 ──
            STRIP_JS = """() => { const s = document.getElementById('e52Strip'), k = document.getElementById('e52Kicker'),
                m = document.getElementById('e52Main'), n = document.getElementById('e52Note');
                const sr = s.getBoundingClientRect(), nr = n ? n.getBoundingClientRect() : null,
                      mr = m.getBoundingClientRect(), kr = k.getBoundingClientRect();
                const ncs = n ? getComputedStyle(n) : null;
                return {display: getComputedStyle(s).display, hidden: s.hidden, wrap: getComputedStyle(s).flexWrap,
                        k: k.innerText.trim(), m: m.innerText.replace(/\\s+/g, ' ').trim(), n: n ? n.innerText.trim() : '',
                        aria: s.getAttribute('aria-label') || '', all: s.innerText.replace(/\\s+/g, ' ').trim(),
                        sw: s.scrollWidth, cw: s.clientWidth, sh: s.scrollHeight, ch: s.clientHeight,
                        sr: [sr.left, sr.top, sr.right, sr.bottom], kr: [kr.left, kr.top, kr.right, kr.bottom],
                        mr: [mr.left, mr.top, mr.right, mr.bottom], nr: nr ? [nr.left, nr.top, nr.right, nr.bottom] : null,
                        nDisp: ncs ? ncs.display : '', nSW: n ? n.scrollWidth : 0, nCW: n ? n.clientWidth : 0,
                        mSW: m.scrollWidth, mCW: m.clientWidth, nWhite: ncs ? ncs.whiteSpace : '',
                        docSW: document.documentElement.scrollWidth, vw: innerWidth}; }"""
            def check_en_strip(pg, w, label, expect_note=True):
                d = pg.evaluate(STRIP_JS)
                ok(not d['hidden'] and d['display'] != 'none', f'{w} {label} 签条可见：{d["k"]}')
                for fld in ('k', 'm', 'n', 'aria'):
                    ok(not has_cjk(d[fld]), f'{w} {label} {fld} 无中文：{d[fld]!r}')
                ok(d['k'] in ('All libraries', 'Folder', 'Recent', 'Starred', 'Trash', 'Tags'), f'{w} {label} kicker 正确：{d["k"]}')
                ok(d['mr'][2] <= w + 1 and d['kr'][2] <= d['mr'][0] + 1 and d['mSW'] <= d['mCW'] + 1,
                   f'{w} {label} 主行不溢出：{d["m"]}')
                ok(d['sw'] <= d['cw'] + 1 and d['sh'] <= d['ch'] + 1 and d['docSW'] <= w + 1,
                   f'{w} {label} 签条无内部/文档横向溢出：{d["sw"]}/{d["cw"]} {d["sh"]}/{d["ch"]}')
                if expect_note:
                    ok(d['nDisp'] != 'none' and d['n'] and d['nr'][2] <= w + 1 and d['nr'][0] >= 0 and d['nSW'] <= d['nCW'] + 1,
                       f'{w} {label} 次行完整可见不截断：{d["n"]}')
                else:
                    ok(d['nDisp'] == 'none', f'{w} {label} 320 按规则隐藏次行，主行完整')
                return d

            def t_en_strip():
                for (w, h) in [(390, 844), (320, 568)]:
                    ctx = new_ctx(w, h, state); pg = ctx.new_page()
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); ensure_lang(pg, True)
                    pg.wait_for_timeout(700)
                    d = check_en_strip(pg, w, '全库', expect_note=(w > 350))
                    ok('registered items' in d['m'] and (w == 320 or 'Last 7 days' in d['n']), f'{w} 全库摘要英文格式正确：{d["m"]} / {d["n"]}')
                    if w == 390:
                        pg.screenshot(path=str(SHOTS / 'en-strip-ledger-390x844-fixed.png'))
                        pg.locator('#list [data-check]').first.click()
                        pg.wait_for_selector('#selectionBar', state='visible'); pg.wait_for_timeout(350)
                        one = pg.evaluate("() => document.querySelector('#selectionBar .lead').innerText.replace(/\\s+/g, ' ').trim()")
                        ok('Selected 1 item' in one and 'Selected 1 items' not in one, f'390 英文单选文案单数正确：{one}')
                        pg.locator('#list [data-check]').nth(1).click(); pg.wait_for_timeout(300)
                        two = pg.evaluate("() => document.querySelector('#selectionBar .lead').innerText.replace(/\\s+/g, ' ').trim()")
                        ok('Selected 2 items' in two, f'390 英文多选文案复数正确：{two}')
                        pg.evaluate("() => document.querySelector('#selectionBar [data-act=\"clear\"]').click()"); pg.wait_for_timeout(400)
                    # 文件夹卷内
                    pg.locator('#list .row', has_text='森林战场').first.click()
                    pg.wait_for_selector('#drawerQA [data-qa="open"]'); pg.wait_for_timeout(400)
                    pg.locator('#drawerQA [data-qa="open"]').click(); pg.wait_for_timeout(900)
                    d = check_en_strip(pg, w, '文件夹', expect_note=(w > 350))
                    ok('items' in d['m'], f'{w} 文件夹摘要英文：{d["m"]}')
                    if w == 390: pg.screenshot(path=str(SHOTS / 'en-strip-folder-390x844-fixed.png'))
                    # 各视图（上下文内已持久化 EN，无需重复切换）
                    for view in ('recent', 'star', 'trash'):
                        pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                        if pg.locator('#menuBtn').is_visible():
                            pg.locator('#menuBtn').click(); pg.wait_for_timeout(320)
                        pg.locator(f'#sidebar .nav-item[data-view="{view}"]').first.click()
                        pg.wait_for_timeout(850)
                        d = check_en_strip(pg, w, view, expect_note=(w > 350))
                    # 标签视图（种子文件自带自动/手动标签时可进入）
                    pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg)
                    if pg.locator('#menuBtn').is_visible():
                        pg.locator('#menuBtn').click(); pg.wait_for_timeout(320)
                    clicked = pg.evaluate("""() => { const t = document.querySelector('#sidebar .nav-item[data-tag]');
                        if (!t) return false; t.scrollIntoView({block: 'center'}); t.click(); return true; }""")
                    if clicked:
                        pg.wait_for_timeout(1000)
                        d = check_en_strip(pg, w, 'tag', expect_note=(w > 350))
                        ok(d['k'] == 'Tags', f'{w} 标签视图 kicker=Tags：{d["k"]}')
                    ctx.close()
            test('英文卷宗签条全库/文件夹/最近/收藏/回收站/标签全英文且不截断', t_en_strip)

            # ── 5. 中文签条保持原单行，零 pageerror ──
            def t_zh_strip_control():
                ctx = new_ctx(390, 844, state); pg = ctx.new_page()
                pg.goto(srv.base + '/', wait_until='domcontentloaded'); wait_app(pg); ensure_lang(pg, False)
                pg.wait_for_timeout(600)
                d = pg.evaluate(STRIP_JS)
                ok('件在册' in d['m'] and '近7日' in d['n'] and has_cjk(d['k']) and has_cjk(d['aria']),
                   f'390 中文签条保持中文：{d["k"]} | {d["m"]} | {d["n"]}')
                ok(d['wrap'] == 'nowrap' and d['sh'] <= 46 and d['sr'][3] - d['sr'][1] <= 46,
                   f'390 中文签条仍为单行长条：h={d["sr"][3]-d["sr"][1]:.1f} wrap={d["wrap"]}')
                ok(d['nr'][2] <= 390 + 1 and d['mr'][2] <= 390 + 1, f'390 中文签条内容不超出视口：{d["mr"]} / {d["nr"]}')
                pg.screenshot(path=str(SHOTS / 'zh-strip-390x844-control.png'))
                ctx.close()
            test('中文卷宗签条保持原单行样式', t_zh_strip_control)

            browser.close()
    finally:
        srv.stop()
    ok(len(page_errors) == 0, f'全流程零 pageerror：{page_errors[:3]}')
    print(f'\nE95 结果：{passed}/5 通过')
    return 0 if passed == 5 else 1


if __name__ == '__main__':
    sys.exit(main())