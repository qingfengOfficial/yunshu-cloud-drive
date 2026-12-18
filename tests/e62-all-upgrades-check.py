#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E62 四项增强验收（Playwright / Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e62-all-upgrades-check.py
覆盖：A 标签系统+自动标记（规则/批量/组合筛选/颜色/删除/搜索/隔离）；
      B 版本高级管理（备注/差异/快照内容/策略清理/还原/删除/隔离）；
      C 移动端手势（左滑快捷面板/下拉刷新/灯箱双指与双击缩放/抽屉冲突保护）；
      D 存储清理助手（配额环图/类型构成/重复清理/版本占用清理/只读拦截）；
      中英文切换、只读成员、本次截图与零意外报错。
"""
import base64, hashlib, json, os, re, shutil, socket, struct, subprocess, sys, time, urllib.request, urllib.error, urllib.parse, uuid, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e62-all-upgrades'
results = []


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
        results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
        import traceback; traceback.print_exc(limit=4)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self):
        self.token = 'e62-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e62-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(150):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy')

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
        with urllib.request.urlopen(req, timeout=20) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


def api_cookie(srv, cookie, method, path, body=None, raw=None, headers=None):
    hd = dict(headers or {}); hd['Cookie'] = cookie
    hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode()
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            buf = r.read(); ct = r.headers.get('Content-Type', '')
            return r.status, (json.loads(buf) if ('json' in ct and buf) else buf)
    except urllib.error.HTTPError as e:
        buf = e.read()
        try: return e.code, json.loads(buf)
        except Exception: return e.code, buf


def login_cookie(srv, body):
    req = urllib.request.Request(srv.base + '/auth/login', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=10) as r:
        sc = r.headers.get('Set-Cookie', '')
    ok(sc, 'login did not return Set-Cookie')
    return sc.split(';')[0]


def add_cookie(ctx, base, cookie):
    name, val = cookie.split('=', 1)
    ctx.add_cookies([{'name': name, 'value': val, 'url': base}])


def mk_file(srv, name, parent='root', kind='text', size=0, mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': size, 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'mk_file {st} {js}')
    return fid


def mk_folder(srv, name, parent='root'):
    fid = 'd' + uuid.uuid4().hex[:12]
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': 'folder', 'size': 0, 'parent': parent})
    ok(st in (200, 201), f'mk_folder {st} {js}')
    return fid


def upload_api(srv, name, kind, data, mime='application/octet-stream', parent='root', fid=None, cookie=None):
    if fid is None: fid = 'f' + uuid.uuid4().hex[:12]
    buf = data if isinstance(data, bytes) else data.encode('utf-8')
    call = (lambda method, path, body=None: api(srv, method, path, body)) if cookie is None else (lambda method, path, body=None: api_cookie(srv, cookie, method, path, body))
    st, js = call('POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': len(buf), 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'create file {st} {js}')
    payload = {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()}
    st, js = call('POST', f'/files/{fid}/uploads', payload)
    ok(st in (200, 201), f'upload session {st} {js}')
    if cookie is None:
        st, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
        ok(st == 204, f'put part {st}')
        st, js = api(srv, 'POST', f'/uploads/{fid}/complete', {})
    else:
        st, _ = api_cookie(srv, cookie, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
        ok(st == 204, f'put part {st}')
        st, js = api_cookie(srv, cookie, 'POST', f'/uploads/{fid}/complete', {})
    ok(st == 200, f'complete {st} {js}')
    return fid


def make_png(w=96, h=96):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for x in range(w):
            rows += bytes(((x * 2) % 256, (y * 2) % 256, 170))
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(bytes(rows))) + chunk(b'IEND', b'')


def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:')) else None)
    ctx.on('page', on_page)


def no_overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - innerWidth")


def wait_toast(page, txt, timeout=8000):
    page.wait_for_function("""(t) => { const el=document.querySelector('#toasts'); return el && el.textContent.includes(t); }""", arg=txt, timeout=timeout)


def poll(fn, cond, timeout=8, msg=''):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = fn()
        if cond(v): return v
        time.sleep(0.15)
    raise AssertionError(msg or f'poll timeout: {v!r}')


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    for f in SHOTS.glob('*.png'):
        try: f.unlink()
        except Exception: pass
    srv = Server(); errors = []; external = []; ids = {}
    try:
        srv.start()
        # ── 种子数据 ─────────────────────────────────────
        ids['ver'] = upload_api(srv, '界面版本.txt', 'text', '第一版界面内容\n', 'text/plain')
        upload_api(srv, '界面版本.txt', 'text', '第二版界面内容\n新增界面行\n', 'text/plain', fid=ids['ver'])
        ids['policy'] = upload_api(srv, '策略清理.txt', 'text', '策略A1\n', 'text/plain')
        upload_api(srv, '策略清理.txt', 'text', '策略A2\n', 'text/plain', fid=ids['policy'])
        upload_api(srv, '策略清理.txt', 'text', '策略A3\n', 'text/plain', fid=ids['policy'])
        upload_api(srv, '策略清理.txt', 'text', '策略A4\n', 'text/plain', fid=ids['policy'])
        ids['apiver'] = upload_api(srv, '接口版本.txt', 'text', '接口第一版\n', 'text/plain')
        upload_api(srv, '接口版本.txt', 'text', '接口第二版\n', 'text/plain', fid=ids['apiver'])
        ids['png'] = upload_api(srv, '图片.png', 'image', make_png(), 'image/png')
        ids['binver'] = upload_api(srv, '像素版本.png', 'image', make_png(8, 8), 'image/png')
        upload_api(srv, '像素版本.png', 'image', make_png(9, 9), 'image/png', fid=ids['binver'])
        dup_payload = 'duplicate-content-xyz-E62'
        ids['dupA'] = upload_api(srv, '副本A.txt', 'text', dup_payload, 'text/plain')
        ids['dupB'] = upload_api(srv, '副本B.txt', 'text', dup_payload, 'text/plain')
        ids['dupC'] = upload_api(srv, '副本C.txt', 'text', dup_payload, 'text/plain')
        ids['contract'] = upload_api(srv, '采购合同.txt', 'text', '合同条款与预算报价', 'text/plain')
        ids['report'] = upload_api(srv, '年度报告.csv', 'code', '项目,数量\n数据统计,3\n年度报告,1\n', 'text/csv')
        ids['design'] = upload_api(srv, '设计规范.txt', 'text', '品牌视觉设计规范', 'text/plain')
        ids['clip'] = upload_api(srv, '剪贴板记录.txt', 'text', '剪贴板里的文字', 'text/plain')
        ids['folder'] = mk_folder(srv, '项目资料')
        ids['mobile'] = upload_api(srv, '移动手势.txt', 'text', '移动端左滑快捷操作测试正文\n', 'text/plain')

        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        # viewer 成员：先 editor 上传两版并打标签，再降为 viewer
        st, V = api(srv, 'POST', '/admin/users', {'email': 'viewer@example.com', 'password': 'viewer-pass-1234', 'role': 'editor', 'quotaGB': 0.5})
        ok(st == 201, f'create viewer {st} {V}')
        vid = V['user']['id']
        vc_editor = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})
        ids['vfile'] = upload_api(srv, '只读云端.txt', 'text', '只读成员第一版\n', 'text/plain', cookie=vc_editor)
        upload_api(srv, '只读云端.txt', 'text', '只读成员第二版\n', 'text/plain', fid=ids['vfile'], cookie=vc_editor)
        st, js = api_cookie(srv, vc_editor, 'POST', '/tags/batch', {'ids': [ids['vfile']], 'tags': ['只读标签'], 'mode': 'add'})
        eq(st, 200, f'viewer editor tag {js}')
        # 另外一个用户用于跨账户标签隔离验证
        st, U2 = api(srv, 'POST', '/admin/users', {'email': 'other@example.com', 'password': 'other-pass-1234', 'role': 'editor', 'quotaGB': 0.5})
        ok(st == 201, f'create other {st} {U2}')
        c2 = login_cookie(srv, {'email': 'other@example.com', 'password': 'other-pass-1234'})
        ids['otherfile'] = upload_api(srv, '他人文件.txt', 'text', '他人私有内容', 'text/plain', cookie=c2)
        st, js = api_cookie(srv, c2, 'POST', '/tags/batch', {'ids': [ids['otherfile']], 'tags': ['私有标签'], 'mode': 'add'})
        eq(st, 200, f'other tag {js}')
        # 主账户再补一个可删除的临时标签
        st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['design']], 'tags': ['临时'], 'mode': 'add'})
        eq(st, 200, f'temp tag {js}')
        st, _ = api(srv, 'PATCH', f'/admin/users/{vid}', {'role': 'viewer'})
        eq(st, 200, 'demote viewer')
        viewer_cookie = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})

        def get_items(cookie=None):
            st, js = (api(srv, 'GET', '/files') if cookie is None else api_cookie(srv, cookie, 'GET', '/files'))
            ok(st == 200, f'list files {st} {js}')
            return {x['id']: x for x in js}

        def get_tags(cookie=None):
            st, js = (api(srv, 'GET', '/tags') if cookie is None else api_cookie(srv, cookie, 'GET', '/tags'))
            ok(st == 200, f'get tags {st} {js}')
            return {t['name']: t for t in js.get('tags', [])}

        # ── 接口级：A 自动标签、手动批量、组合筛选/搜索、颜色、删除、隔离 ──
        def t_api_tags():
            items = get_items()
            auto = lambda fid: items[fid].get('autoTags', [])
            ok('合同' in auto(ids['contract']) and '预算' in auto(ids['contract']), f'contract auto {auto(ids["contract"])}')
            ok('近期' in auto(ids['contract']), f'recent auto {auto(ids["contract"])}')
            ok('报告' in auto(ids['report']) and '数据' in auto(ids['report']), f'report auto {auto(ids["report"])}')
            ok('图片' in auto(ids['png']), f'image auto {auto(ids["png"])}')
            ok('设计' in auto(ids['design']), f'design auto {auto(ids["design"])}')
            ok('剪贴板' in auto(ids['clip']), f'clip auto {auto(ids["clip"])}')
            eq(auto(ids['folder']), [], 'folder auto tags should be empty')
            ok('近期' in auto(ids['contract']), 'recent tag missing')
            # 批量添加
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['contract']], 'tags': ['重点', '合同'], 'mode': 'add'})
            eq(st, 200, f'batch add contract {js}'); eq(js.get('updated'), 1, 'batch contract updated')
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['report']], 'tags': ['重点'], 'mode': 'add'})
            eq(st, 200, f'batch add report {js}'); eq(js.get('updated'), 1, 'batch report updated')
            items = get_items()
            eq(items[ids['contract']].get('tags'), ['重点', '合同'], 'contract manual tags')
            eq(items[ids['report']].get('tags'), ['重点'], 'report manual tags (already has auto 合同 irrelevant)')
            tg = get_tags()
            eq(tg['重点']['manualCount'], 2, '重点 manual count'); ok(tg['重点']['autoOnly'] is False, '重点 autoOnly')
            ok(tg['合同']['manualCount'] == 1 and tg['合同']['autoCount'] >= 1, f'合同 counts {tg.get("合同")}')
            # tag: 搜索
            st, sr = api(srv, 'GET', '/search?q=tag:' + urllib.parse.quote('重点'))
            eq(st, 200, 'search tag status'); eq(sr.get('total'), 2, f'search tag total {sr}')
            ok(set(x['id'] for x in sr['results']) == {ids['contract'], ids['report']}, 'search tag ids')
            st, sr = api(srv, 'GET', '/search?q=' + urllib.parse.quote('年度报告'))
            ok(sr.get('total', 0) >= 1 and any(x['id'] == ids['report'] for x in sr['results']), f'search name {sr}')
            # 颜色
            st, js = api(srv, 'POST', '/tags/meta', {'name': '重点', 'color': '#123456'})
            eq(st, 200, f'tag meta {js}'); eq(get_tags()['重点']['color'], '#123456', 'tag color persisted')
            st, js = api(srv, 'POST', '/tags/meta', {'name': '重点', 'color': 'bad'})
            eq(st, 400, 'bad color rejected')
            # PATCH tags array -> 旧 tag 字段同步（保留 临时 给界面测试）
            st, js = api(srv, 'PATCH', f'/files/{ids["design"]}', {'tags': ['设计', '临时']})
            eq(st, 200, f'patch tags {js}')
            items = get_items(); eq(items[ids['design']].get('tags'), ['设计', '临时'], 'patch tags array')
            ok(items[ids['design']].get('tag') == '设计', f'legacy tag synced {items[ids["design"]].get("tag")}')
            # 移除标签与 replace 模式
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['contract']], 'tags': ['转移'], 'mode': 'add'})
            eq(st, 200, f'batch add extra {js}'); ok('转移' in get_items()[ids['contract']].get('tags', []), 'extra tag missing')
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['contract']], 'tags': ['转移'], 'mode': 'remove'})
            eq(st, 200, 'batch remove'); ok('转移' not in get_items()[ids['contract']].get('tags', []), 'extra tag not removed')
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['contract']], 'tags': ['唯一标签'], 'mode': 'replace'})
            eq(st, 200, 'batch replace'); eq(get_items()[ids['contract']].get('tags'), ['唯一标签'], 'replace result')
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['contract']], 'tags': ['重点', '合同'], 'mode': 'replace'})
            eq(st, 200, 'restore manual tags'); eq(get_items()[ids['contract']].get('tags'), ['重点', '合同'], 'restored tags')
            # 删除标签不删文件（用接口专用标签，保留 重点/合同 给界面测试）
            st, js = api(srv, 'POST', '/tags/batch', {'ids': [ids['contract'], ids['report']], 'tags': ['接口待删'], 'mode': 'add'})
            eq(st, 200, f'add delete-test tag {js}')
            st, js = api(srv, 'DELETE', '/tags/' + urllib.parse.quote('接口待删'))
            eq(st, 200, f'delete tag {js}'); eq(js.get('filesDeleted'), 0, 'delete tag filesDeleted'); eq(js.get('removedFrom'), 2, 'delete tag removedFrom')
            items = get_items(); ok(ids['contract'] in items and ids['report'] in items, 'files deleted by tag delete')
            eq(items[ids['contract']].get('tags'), ['重点', '合同'], 'tag removed from contract')
            eq(items[ids['report']].get('tags'), ['重点'], 'tag removed from report')
            ok('接口待删' not in get_tags(), 'deleted tag still listed')
            st, raw = api(srv, 'GET', f'/files/{ids["contract"]}/content')
            ok(st == 200 and '合同条款' in raw.decode('utf-8'), 'file content intact after tag delete')
            # 跨账户隔离
            atg = get_tags(); ok('私有标签' not in atg, f'admin sees other private tag {list(atg)[:10]}')
            otg = get_tags(c2); ok('私有标签' in otg, 'owner missing private tag')
            ok('合同' not in otg, 'other sees admin tag')
            st, js = api(srv, 'DELETE', '/tags/' + urllib.parse.quote('私有标签'))
            eq(st, 200, 'admin delete other tag'); eq(js.get('removedFrom'), 0, 'admin delete other tag should affect 0')
            oitems = get_items(c2); eq(oitems[ids['otherfile']].get('tags'), ['私有标签'], 'other tag intact after admin delete')
            st, js = api(srv, 'GET', '/tags/auto')
            eq(st, 200, 'auto rules status'); ok(len(js.get('rules', [])) >= 5, f'auto rules {js}')

        # ── 接口级：B 版本高级管理 ──
        def t_api_versions():
            st, v = api(srv, 'GET', f'/files/{ids["apiver"]}/versions')
            eq(st, 200, f'versions {v}'); eq(len(v['versions']), 1, 'apiver history count')
            eq(v['globalMax'], 2, 'globalMax'); ok(v['totalBytes'] > 0, 'totalBytes'); eq(v['policy'], {'maxCount': 0, 'maxDays': 0}, 'default policy')
            ok(v['current'].get('hasContent') is True and v['current'].get('mime'), f'current meta {v.get("current")}')
            vid1 = v['versions'][0]['id']
            st, raw = api(srv, 'GET', f'/files/{ids["apiver"]}/versions/{vid1}/content')
            eq(st, 200, 'version content status'); ok('接口第一版' in raw.decode('utf-8'), f'version content {raw}')
            st, raw = api(srv, 'GET', f'/files/{ids["apiver"]}/versions/{vid1}/content?download=1')
            eq(st, 200, 'version download status'); ok('attachment' in str(raw).lower() or isinstance(raw, bytes), 'download body')
            st, d = api(srv, 'GET', f'/files/{ids["apiver"]}/versions/diff?from={vid1}&to=current')
            eq(st, 200, f'diff {d}')
            ok(d['added'] >= 1 and d['removed'] >= 1, f'diff counts {d}')
            ok(any(l['t'] == '+' and '接口第二版' in l['text'] for l in d['lines']), 'diff + line missing')
            ok(any(l['t'] == '-' and '接口第一版' in l['text'] for l in d['lines']), 'diff - line missing')
            # 备注
            st, js = api(srv, 'PATCH', f'/files/{ids["apiver"]}/versions/{vid1}', {'note': ' 接口备注 '})
            eq(st, 200, f'note patch {js}'); eq(js['version']['note'], '接口备注', 'note trimmed/persisted')
            st, v2 = api(srv, 'GET', f'/files/{ids["apiver"]}/versions'); eq(v2['versions'][0]['note'], '接口备注', 'note reread')
            # 二进制 diff 415 与版本 content 头部
            st, bv = api(srv, 'GET', f'/files/{ids["binver"]}/versions')
            bvid = bv['versions'][0]['id']
            st, js = api(srv, 'GET', f'/files/{ids["binver"]}/versions/diff?from={bvid}&to=current')
            eq(st, 415, f'binary diff status {st} {js}')
            st, raw = api(srv, 'GET', f'/files/{ids["binver"]}/versions/{bvid}/content')
            eq(st, 200, 'binary version content'); ok(raw.startswith(b'\x89PNG'), 'binary version png bytes')
            # 还原
            st, js = api(srv, 'POST', f'/files/{ids["apiver"]}/versions/{vid1}/restore', {})
            eq(st, 200, f'restore {js}')
            st, pv = api(srv, 'GET', f'/files/{ids["apiver"]}/preview')
            ok('接口第一版' in pv.get('text', ''), f'after restore preview {pv.get("text")}')
            st, v3 = api(srv, 'GET', f'/files/{ids["apiver"]}/versions'); eq(len(v3['versions']), 2, f'history after restore {len(v3["versions"])}')
            # 删除历史版本
            delid = v3['versions'][0]['id']
            st, js = api(srv, 'DELETE', f'/files/{ids["apiver"]}/versions/{delid}')
            eq(st, 200, f'delete version {js}')
            eq(len(api(srv, 'GET', f'/files/{ids["apiver"]}/versions')[1]['versions']), 1, 'history after delete')
            # 保留策略与清理（全局 config 2，策略 1）
            st, pv = api(srv, 'GET', f'/files/{ids["policy"]}/versions')
            eq(st, 200, 'policy versions'); eq(len(pv['versions']), 2, f'policy seed history {pv}')
            st, js = api(srv, 'POST', f'/files/{ids["policy"]}/versions/policy', {'maxCount': 1, 'maxDays': 0})
            eq(st, 200, f'policy post {js}'); eq(js['policy'], {'maxCount': 1, 'maxDays': 0}, 'policy saved')
            eq(js['pruned']['removed'], 1, f'policy pruned {js["pruned"]}'); ok(js['pruned']['bytes'] > 0, 'pruned bytes')
            eq(len(api(srv, 'GET', f'/files/{ids["policy"]}/versions')[1]['versions']), 1, 'history after policy prune')
            st, js = api(srv, 'POST', f'/files/{ids["policy"]}/versions/prune', {})
            eq(st, 200, f'prune again {js}'); eq(js['pruned']['removed'], 0, 'prune idempotent')
            st, js = api(srv, 'POST', f'/files/{ids["policy"]}/versions/policy', {'maxCount': 99, 'maxDays': 99999})
            ok(st == 400 or (isinstance(js, dict) and js.get('policy', {}).get('maxCount', 0) <= 50), f'policy clamp/reject {st} {js}')
            # 账号级策略恢复为 2，并补一版快照供后续界面策略清理验证（2 个历史版本）
            st, js = api(srv, 'POST', f'/files/{ids["policy"]}/versions/policy', {'maxCount': 2, 'maxDays': 0})
            eq(st, 200, f'policy reset {js}'); eq(js['policy'], {'maxCount': 2, 'maxDays': 0}, 'policy reset value')
            upload_api(srv, '策略清理.txt', 'text', '策略A5\n', 'text/plain', fid=ids['policy'])
            st, pv = api(srv, 'GET', f'/files/{ids["policy"]}/versions'); eq(len(pv['versions']), 2, f'policy reseed history {pv}')

        test('接口：自动标签规则、手动批量、tag: 搜索、颜色、删标签不删文件、跨账户隔离', t_api_tags)
        test('接口：版本备注/差异/快照内容/还原/删除/策略清理与二进制 415', t_api_versions)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            actx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
            attach_errors(actx, errors, 'desktop', external, srv.base)
            add_cookie(actx, srv.base, admin_cookie)
            page = actx.new_page()
            page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E62 && window.__E62.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin'", timeout=12000)
            page.wait_for_timeout(1200)

            def row(fid): return page.locator(f'#list .row[data-id="{fid}"]')
            def open_file(fid):
                if page.locator('#drawerDetail').is_visible():
                    page.locator('#drawerClose').click(); page.wait_for_timeout(260)
                row(fid).locator('.fname').click(); page.wait_for_timeout(480)
            def close_drawer():
                if not page.locator('#drawerDetail').is_hidden():
                    page.locator('#drawerClose').click(); page.wait_for_timeout(260)
            def visible_ids():
                return page.evaluate("() => [...document.querySelectorAll('#list .row[data-id]')].map(e => e.dataset.id)")

            def t_shell():
                ok(page.evaluate('window.__E62.active') is True, 'E62 not active')
                page.wait_for_selector('#e62TagBar:not([hidden])', timeout=5000)
                ok(page.locator('#e62TagFilterChips .e62-tb-chip').count() >= 5, 'tag chips missing')
                txt = page.locator('#tagList').inner_text()
                ok('合同' in txt and '近期' in txt, f'sidebar tags {txt}')
                eq(no_overflow(page), 0, 'desktop overflow')
                page.screenshot(path=str(SHOTS / 'desktop-main.png'))

            def t_tag_ui():
                # 侧栏标签浏览：自动标签命中
                page.locator('#tagList [data-tag="合同"]').click(); page.wait_for_timeout(500)
                ok(ids['contract'] in visible_ids(), 'tag view missing contract file')
                ok(ids['png'] not in visible_ids(), 'tag view includes unrelated image')
                page.locator('.nav-item[data-view="files"]').click(); page.wait_for_timeout(500)
                eq(no_overflow(page), 0, 'tag view overflow')
                # 组合标签 AND 筛选
                page.locator('#e62TagFilterChips [data-e62-filter-tag="重点"]').click(); page.wait_for_timeout(400)
                v = visible_ids(); ok(ids['contract'] in v and ids['report'] in v and ids['design'] not in v, f'filter 重点 {v}')
                page.locator('#e62TagFilterChips [data-e62-filter-tag="合同"]').click(); page.wait_for_timeout(400)
                v = visible_ids(); ok(v == [ids['contract']] or set(v) == {ids['contract']}, f'AND filter {v}')
                page.screenshot(path=str(SHOTS / 'tags-filter.png'))
                page.locator('[data-e62-filter-clear]').click(); page.wait_for_timeout(400)
                ok(ids['png'] in visible_ids() and ids['design'] in visible_ids(), 'filter clear failed')
                # 批量打标面板：已有标签 + 新建标签
                page.locator(f'[data-check="{ids["design"]}"]').click(); page.wait_for_timeout(220)
                page.locator('#e62TagPickBtn').click(); page.wait_for_selector('#e62TagPicker:not([hidden])', timeout=4000)
                page.locator('#e62PickTags [data-e62-pick-tag="临时"]').click()
                page.locator('#e62TagNewInput').fill('新标签，提案')
                page.screenshot(path=str(SHOTS / 'tag-picker.png'))
                page.locator('[data-e62-pick-action="add"]').click()
                page.wait_for_selector('#e62TagPicker', state='hidden', timeout=5000)
                wait_toast(page, '已更新标签')
                items = poll(lambda: get_items(), lambda m: '提案' in m[ids['design']].get('tags', []) and '新标签' in m[ids['design']].get('tags', []), msg='batch tag not persisted')
                eq(sorted(items[ids['design']]['tags']), sorted(['设计', '临时', '新标签', '提案']), f'design tags {items[ids["design"]]["tags"]}')
                page.evaluate("() => { if (typeof clearSelection === 'function') clearSelection(); else window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'})); }")
                page.wait_for_timeout(300)
                # 抽屉内标签：添加与移除
                open_file(ids['design'])
                page.wait_for_selector('#drawerTags [data-e62-dtag-remove="提案"]', timeout=5000)
                ok(page.locator('#drawerTags [data-e62-auto-tag="近期"]').count() >= 1, 'drawer auto tag missing')
                page.locator('#drawerTags [data-e62-dtag-add]').click()
                page.locator('#e62DTagInput').fill('会议')
                page.locator('#e62DTagSave, [data-e62-dtag-save]').first.click()
                page.wait_for_selector('#drawerTags [data-e62-dtag-remove="会议"]', timeout=5000)
                poll(lambda: get_items(), lambda m: '会议' in m[ids['design']].get('tags', []), msg='drawer add tag not persisted')
                page.screenshot(path=str(SHOTS / 'drawer-tags.png'))
                page.locator('#drawerTags [data-e62-dtag-remove="会议"]').click()
                poll(lambda: get_items(), lambda m: '会议' not in m[ids['design']].get('tags', []), msg='drawer remove tag not persisted')
                close_drawer()
                # 标签管理：改色、删除标签不删文件
                page.locator('#e62TagManageBtn').click(); page.wait_for_selector('#e62TagManager:not([hidden])', timeout=4000)
                page.evaluate("""() => { const el=document.querySelector('#e62TagManager [data-e62-tag-color="新标签"]'); el.value='#234567'; el.dispatchEvent(new Event('change',{bubbles:true})); }""")
                poll(lambda: get_tags(), lambda t: t.get('新标签', {}).get('color') == '#234567', msg='tag color not persisted')
                page.screenshot(path=str(SHOTS / 'tag-manager.png'))
                page.once('dialog', lambda d: d.accept())
                page.locator('#e62TagManager [data-e62-tag-del="临时"]').click()
                poll(lambda: get_tags(), lambda t: '临时' not in t, msg='tag delete not persisted')
                items = get_items(); ok(ids['design'] in items, 'file gone after tag delete'); ok('临时' not in items[ids['design']].get('tags', []), 'tmp tag still on file')
                page.locator('#e62TagManager [data-e62-mgr-close]').last.click(); page.wait_for_timeout(200)

            def t_version_ui():
                open_file(ids['ver'])
                page.locator('#e61DrawerTabs [data-e61-tab="versions"]').click()
                page.wait_for_selector('#drawerVers [data-e62-ver-row]', timeout=7000)
                page.wait_for_timeout(500)
                tools = page.locator('#e62VerTools').inner_text()
                ok('版本占用' in tools and '历史版本' in tools, f'ver tools {tools}')
                pg = page.locator('#drawerVers [data-e62-ver-row] [data-e62-ver-act="preview"]').first
                pg.click()
                page.wait_for_function("() => { const s=document.querySelector('#e62VerSub'); return s && !s.hidden && s.textContent.includes('第一版界面内容'); }", timeout=6000)
                page.screenshot(path=str(SHOTS / 'version-preview.png'))
                page.locator('#drawerVers [data-e62-ver-row] [data-e62-ver-act="diff"]').first.click()
                page.wait_for_selector('#e62VerSub .e62-dl.t-add', timeout=6000)
                stxt = page.locator('#e62VerSub').inner_text()
                ok('新增界面行' in stxt and '+2 新增' in stxt and '−1 删除' in stxt, f'diff panel {stxt}')
                page.screenshot(path=str(SHOTS / 'version-diff.png'))
                page.locator('#drawerVers [data-e62-ver-row] [data-e62-ver-act="note"]').first.click()
                page.wait_for_selector('#e62VerNoteInput', timeout=4000)
                page.locator('#e62VerNoteInput').fill('终稿前修订')
                page.locator('[data-e62-ver-act="note-save"]').click()
                poll(lambda: api(srv, 'GET', f'/files/{ids["ver"]}/versions')[1], lambda d: d['versions'][0].get('note') == '终稿前修订', msg='note not saved via UI')
                page.wait_for_function("() => { const r=document.querySelector('#drawerVers [data-e62-ver-row]'); return r && r.textContent.includes('终稿前修订'); }", timeout=6000)
                # 还原到第一版（先保存当前为新的历史版本）
                before = len(api(srv, 'GET', f'/files/{ids["ver"]}/versions')[1]['versions'])
                page.once('dialog', lambda d: d.accept())
                page.locator('#drawerVers [data-e62-ver-row] [data-e62-ver-act="restore"]').first.click()
                poll(lambda: api(srv, 'GET', f'/files/{ids["ver"]}/preview')[1], lambda p: '第一版界面内容' in p.get('text', ''), msg='restore via UI failed')
                try:
                    poll(lambda: api(srv, 'GET', f'/files/{ids["ver"]}/versions')[1], lambda d: len(d['versions']) == before + 1, timeout=4, msg='restore snapshot missing')
                except AssertionError as ex:
                    print('DBG restore before=', before, 'now=', api(srv, 'GET', f'/files/{ids["ver"]}/versions')[1], 'toast=', page.locator('#toasts').inner_text())
                    raise
                page.wait_for_timeout(700)
                ok(page.locator('#drawerVers [data-e62-ver-row]').count() >= 2, 'version rows not refreshed after restore')
                # 删除一个历史版本
                cnt = page.locator('#drawerVers [data-e62-ver-row]').count()
                page.once('dialog', lambda d: d.accept())
                page.locator('#drawerVers [data-e62-ver-row] [data-e62-ver-act="delete"]').first.click()
                poll(lambda: api(srv, 'GET', f'/files/{ids["ver"]}/versions')[1], lambda d: len(d['versions']) == cnt - 1, msg='delete version UI failed')
                page.wait_for_timeout(500)
                # 保留策略与清理 UI
                close_drawer(); open_file(ids['policy'])
                page.locator('#e61DrawerTabs [data-e61-tab="versions"]').click()
                page.wait_for_selector('#drawerVers [data-e62-ver-row]', timeout=7000)
                page.wait_for_function("() => document.querySelectorAll('#drawerVers [data-e62-ver-row]').length === 2", timeout=5000)
                page.locator('#e62VerTools [data-e62-ver-act="policy"]').click()
                page.wait_for_selector('#e62VerMaxCount', timeout=4000)
                page.select_option('#e62VerMaxCount', '1'); page.locator('#e62VerMaxDays').fill('0')
                page.screenshot(path=str(SHOTS / 'version-policy.png'))
                page.locator('[data-e62-ver-act="policy-save"]').click()
                poll(lambda: api(srv, 'GET', f'/files/{ids["policy"]}/versions')[1], lambda d: d['policy']['maxCount'] == 1 and len(d['versions']) == 1, msg='policy UI save/prune failed')
                page.wait_for_function("() => document.querySelectorAll('#drawerVers [data-e62-ver-row]').length === 1", timeout=5000)
                page.locator('#e62VerTools [data-e62-ver-act="prune"]').click()
                wait_toast(page, '没有可清理的旧版本')
                close_drawer()

            def t_storage_ui():
                page.locator('.storage').first.click()
                page.wait_for_selector('#e62Storage:not([hidden])', timeout=5000)
                page.wait_for_selector('.e62-dup-group', timeout=7000)
                intro = page.locator('#e62StBody').inner_text()
                ok('存储清理助手' in page.locator('#e62Storage').inner_text(), 'storage title missing')
                ok('空间用量' in intro and '类型构成' in intro and '重复文件' in intro, f'storage panel text {intro[:200]}')
                ok(page.locator('.e62-ring').count() == 1 and page.locator('.e62-st-card').count() == 3, 'ring/cards missing')
                ok(page.locator('.e62-dup-group').count() >= 1, 'duplicate group missing')
                page.screenshot(path=str(SHOTS / 'storage-main.png'))
                # 单个移入回收站
                btn = page.locator('.e62-dup-group [data-e62-dup-trash]').first
                did = btn.get_attribute('data-e62-dup-trash')
                btn.click()
                poll(lambda: get_items(), lambda m: m.get(did, {}).get('trashed') is True, msg='single duplicate trash failed')
                page.wait_for_function("() => { const g=document.querySelector('.e62-dup-group'); return g && g.textContent.includes('× 2'); }", timeout=6000)
                # 一键清理（保留一份）
                page.locator('[data-e62-dup-clean]').click()
                poll(lambda: api(srv, 'GET', '/storage/overview')[1], lambda d: d.get('duplicateGroups') == 0, msg='duplicate clean failed')
                page.wait_for_function("() => { const b=document.querySelector('#e62StBody'); return b && b.textContent.includes('未发现内容完全相同的重复文件'); }", timeout=6000)
                items = get_items()
                ok(ids['dupA'] in items and ids['dupB'] in items and ids['dupC'] in items, 'duplicate entries removed from trash instead of trashed')
                active_dups = [items[x]['id'] for x in (ids['dupA'], ids['dupB'], ids['dupC']) if not items[x].get('trashed')]
                eq(len(active_dups), 1, f'active duplicates left {active_dups}')
                # 版本占用清理按钮存在且可点击
                ok(page.locator('[data-e62-st-prune]').count() >= 1, 'storage prune button missing')
                page.locator('[data-e62-st-prune]').click(); page.wait_for_timeout(700)
                ok(page.locator('#e62Storage').is_visible(), 'storage closed unexpectedly')
                page.screenshot(path=str(SHOTS / 'storage-after.png'))
                page.locator('[data-e62-st-close]').click(); page.wait_for_timeout(250)
                ok(page.locator('#e62Storage').is_hidden(), 'storage did not close')

            def t_i18n_en():
                en = actx.new_page(); en.goto(srv.base + '/?lang=en', wait_until='domcontentloaded')
                en.wait_for_function("() => window.__E62 && window.__E62.active && window.YunshuI18n && YunshuI18n.lang === 'en'", timeout=12000)
                en.wait_for_timeout(1100)
                tb = en.locator('#e62TagBar').inner_text()
                ok('Tag filters' in tb and 'Bulk tagging' in tb and 'Manage tags' in tb, f'en tagbar {tb}')
                ok('标签筛选' not in tb, f'en tagbar still zh {tb}')
                ok(page.locator('#e62TagBar').count() == 1, 'tagbar not singleton')
                en.locator('.storage').first.click()
                en.wait_for_selector('#e62Storage:not([hidden])', timeout=6000)
                en.wait_for_function("() => { const t=document.querySelector('#e62StTitle'); return t && t.textContent.includes('Storage cleanup assistant') && document.querySelector('#e62StBody .e62-ring'); }", timeout=7000)
                st = en.locator('#e62StBody').inner_text()
                for word in ['Storage usage', 'Type breakdown', 'Version history storage', 'Trash storage', 'Largest files']:
                    ok(word in st, f'en storage missing {word}: {st[:200]}')
                ok('类型构成' not in st and '空间用量' not in st, f'en storage still zh')
                en.screenshot(path=str(SHOTS / 'storage-en.png'))
                # 点击页内语言按钮切回中文（不刷新页面）
                en.evaluate("() => document.querySelector('[data-ys-lang-toggle]').click()")
                en.wait_for_function("() => { const t=document.querySelector('#e62StTitle'); return t && t.textContent.includes('存储清理助手'); }", timeout=6000)
                en.evaluate("() => document.querySelector('[data-ys-lang-toggle]').click()")
                en.wait_for_function("() => window.YunshuI18n && YunshuI18n.lang === 'en' && document.querySelector('#e62StTitle').textContent.includes('Storage cleanup assistant')", timeout=6000)
                en.locator('[data-e62-st-close]').click(); en.wait_for_timeout(250)
                en.locator(f'#list .row[data-id="{ids["ver"]}"] .fname').click(); en.wait_for_timeout(700)
                en.locator('#e61DrawerTabs [data-e61-tab="versions"]').click()
                en.wait_for_selector('#drawerVers [data-e62-ver-row]', timeout=7000)
                en.wait_for_timeout(400)
                vtxt = en.locator('#drawerVerSec').inner_text()
                for word in ['Version storage', 'Clean old versions', 'Retention policy', 'Compare', 'Note', 'Restore', 'Delete']:
                    ok(word in vtxt, f'en version missing {word}: {vtxt[:260]}')
                ok('版本占用' not in vtxt and '清理旧版本' not in vtxt and '对比' not in vtxt, f'en version still zh {vtxt}')
                eq(no_overflow(en), 0, 'en desktop overflow')
                en.screenshot(path=str(SHOTS / 'version-en.png'))
                en.close()

            def t_viewer_ui():
                vctx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
                attach_errors(vctx, errors, 'viewer', external, srv.base)
                add_cookie(vctx, srv.base, viewer_cookie)
                vp = vctx.new_page(); vp.goto(srv.base + '/', wait_until='domcontentloaded')
                vp.wait_for_function("() => window.__E62 && window.__E62.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'viewer' && document.body.classList.contains('ys-readonly')", timeout=12000)
                vp.wait_for_timeout(900)
                ok(vp.locator('#e62TagBar').is_visible(), 'viewer tagbar hidden')
                vp.locator(f'[data-check="{ids["vfile"]}"]').click(); vp.wait_for_timeout(250)
                vp.locator('#e62TagPickBtn').click(); vp.wait_for_timeout(300)
                ok(vp.locator('#e62TagPicker').is_hidden(), 'viewer opened tag picker')
                wait_toast(vp, '只读成员不能执行此操作')
                vp.locator(f'#list .row[data-id="{ids["vfile"]}"] .fname').click(); vp.wait_for_timeout(700)
                vp.wait_for_selector('#drawerTags [data-e62-dtag-manual="只读标签"]', timeout=5000)
                ok(vp.locator('#drawerTags [data-e62-dtag-add]').count() == 0, 'viewer sees add tag button')
                ok(vp.locator('#drawerTags [data-e62-dtag-remove]').count() == 0, 'viewer sees removable tag button')
                vp.locator('#e61DrawerTabs [data-e61-tab="versions"]').click()
                vp.wait_for_selector('#drawerVers [data-e62-ver-row]', timeout=7000); vp.wait_for_timeout(400)
                vp.locator('#drawerVers [data-e62-ver-row] [data-e62-ver-act="restore"]').first.click()
                wait_toast(vp, '只读成员不能执行此操作')
                st, pv = api_cookie(srv, viewer_cookie, 'GET', f'/files/{ids["vfile"]}/preview')
                ok('只读成员第二版' in pv.get('text', ''), f'viewer restore leaked through: {pv.get("text")}')
                vp.locator('#e62VerTools [data-e62-ver-act="policy"]').click(); vp.wait_for_selector('#e62VerMaxCount', timeout=4000)
                vp.select_option('#e62VerMaxCount', '1'); vp.locator('[data-e62-ver-act="policy-save"]').click(); vp.wait_for_timeout(400)
                st, j = api_cookie(srv, viewer_cookie, 'GET', f'/files/{ids["vfile"]}/versions')
                eq(j['policy']['maxCount'], 0, f'viewer policy write leaked {j["policy"]}')
                vp.locator('#drawerClose').click(); vp.wait_for_timeout(300)
                vp.locator('.storage').first.click(); vp.wait_for_selector('#e62Storage:not([hidden])', timeout=6000)
                vp.wait_for_selector('[data-e62-st-prune]', timeout=6000)
                vp.locator('[data-e62-st-prune]').click(); vp.wait_for_timeout(500)
                wait_toast(vp, '只读成员不能执行此操作')
                st, j = api_cookie(srv, viewer_cookie, 'GET', f'/files/{ids["vfile"]}/versions')
                ok(len(j['versions']) >= 1, 'viewer prune leaked through')
                eq(no_overflow(vp), 0, 'viewer desktop overflow')
                vp.screenshot(path=str(SHOTS / 'readonly-desktop.png'))
                vp.locator('[data-e62-st-close]').click(); vctx.close()
                # 手机只读
                vmctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                attach_errors(vmctx, errors, 'viewer-mobile', external, srv.base)
                add_cookie(vmctx, srv.base, viewer_cookie)
                vmp = vmctx.new_page(); vmp.goto(srv.base + '/', wait_until='domcontentloaded')
                vmp.wait_for_function("() => window.__E62 && window.__E62.active && document.body.classList.contains('ys-readonly')", timeout=12000)
                vmp.wait_for_timeout(700)
                eq(no_overflow(vmp), 0, 'viewer mobile overflow')
                vmp.screenshot(path=str(SHOTS / 'readonly-mobile.png'))
                vmctx.close()

            def t_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                attach_errors(mctx, errors, 'mobile', external, srv.base)
                add_cookie(mctx, srv.base, admin_cookie)
                mp = mctx.new_page(); mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E62 && window.__E62.active", timeout=12000)
                mp.wait_for_timeout(1100)
                eq(no_overflow(mp), 0, 'mobile main overflow')
                mp.screenshot(path=str(SHOTS / 'mobile-main.png'))

                def swipe_row(fid):
                    mp.evaluate("""(fid) => {
                      const row = document.querySelector('#list .row[data-id="' + fid + '"]');
                      const r = row.getBoundingClientRect(); const x = r.right - 36, y = r.top + r.height / 2;
                      const mk = (type, tx, extra) => new PointerEvent(type, Object.assign({ bubbles:true, cancelable:true, pointerId:31, pointerType:'touch', isPrimary:true, button:0, clientX:tx, clientY:y }, extra || {}));
                      row.dispatchEvent(mk('pointerdown', x));
                      document.dispatchEvent(mk('pointermove', x - 95));
                      document.dispatchEvent(mk('pointerup', x - 95));
                    }""", fid)
                    mp.wait_for_selector('#e62SwipeSheet:not([hidden])', timeout=4000)

                # 左滑快捷操作：收藏、取消、移入回收站
                swipe_row(ids['mobile'])
                ok('移动手势.txt' in mp.locator('#e62SwipeName').inner_text(), 'swipe sheet name missing')
                ok(all(mp.locator(f'[data-e62-sheet-act="{a}"]').is_visible() for a in ['star','share','trash']), 'swipe actions missing')
                mp.screenshot(path=str(SHOTS / 'mobile-swipe.png'))
                mp.locator('[data-e62-sheet-act="star"]').click(); mp.wait_for_timeout(700)
                poll(lambda: get_items(), lambda m: m[ids['mobile']].get('star') is True, msg='swipe star failed')
                swipe_row(ids['mobile'])
                ok('取消收藏' in mp.locator('[data-e62-sheet-act="star"]').inner_text(), 'swipe sheet star label not updated')
                mp.locator('[data-e62-swipe-close]').last.click(); mp.wait_for_timeout(300)
                ok(mp.locator('#e62SwipeSheet').is_hidden(), 'swipe sheet did not close')
                swipe_row(ids['mobile'])
                mp.locator('[data-e62-sheet-act="trash"]').click()
                poll(lambda: get_items(), lambda m: m[ids['mobile']].get('trashed') is True, msg='swipe trash failed')
                mp.wait_for_timeout(500)
                ok(mp.locator(f'#list .row[data-id="{ids["mobile"]}"]').count() == 0, 'trashed row still visible')

                # 顶部下拉刷新
                mp.evaluate("() => { const sc=document.querySelector('#scroll'); if(sc) sc.scrollTop=0; }")
                mp.evaluate("""() => {
                  const c = document.querySelector('#content');
                  const mk = (type, y) => new PointerEvent(type, { bubbles:true, cancelable:true, pointerId:32, pointerType:'touch', isPrimary:true, button:0, clientX:195, clientY:y });
                  c.dispatchEvent(mk('pointerdown', 160));
                  document.dispatchEvent(mk('pointermove', 280));
                }""")
                mp.wait_for_function("() => { const p=document.querySelector('#e62Pull'); return p && p.classList.contains('is-on') && p.textContent.includes('松开刷新'); }", timeout=4000)
                mp.screenshot(path=str(SHOTS / 'mobile-pull.png'))
                mp.evaluate("""() => document.dispatchEvent(new PointerEvent('pointerup', { bubbles:true, cancelable:true, pointerId:32, pointerType:'touch', isPrimary:true, button:0, clientX:195, clientY:280 }))""")
                wait_toast(mp, '已刷新')
                mp.wait_for_function("() => { const p=document.querySelector('#e62Pull'); return p && !p.classList.contains('is-on'); }", timeout=4000)

                # 抽屉冲突保护：浮层打开 / 多指触摸时不触发下滑关闭
                mp.locator(f'#list .row[data-id="{ids["ver"]}"] .fname').click(); mp.wait_for_timeout(700)
                ok(mp.locator('#drawerDetail').is_visible(), 'mobile drawer not open')
                mp.evaluate("() => window.__E62.openStorage()")
                mp.wait_for_selector('#e62Storage:not([hidden])', timeout=5000); mp.wait_for_timeout(400)
                eq(no_overflow(mp), 0, 'mobile storage overflow')
                mp.screenshot(path=str(SHOTS / 'mobile-storage.png'))
                mp.evaluate("""() => {
                  const h = document.querySelector('#drawer .drawer-head');
                  h.dispatchEvent(new PointerEvent('pointerdown', { bubbles:true, cancelable:true, pointerId:41, pointerType:'touch', isPrimary:true, button:0, clientX:180, clientY:120 }));
                }""")
                mp.wait_for_timeout(120)
                ok(mp.evaluate("() => !document.querySelector('#drawer').classList.contains('is-e48-dragging')"), 'drawer drag started while storage overlay open')
                mp.locator('[data-e62-st-close]').click(); mp.wait_for_timeout(250)
                mp.evaluate("""() => {
                  const h = document.querySelector('#drawer .drawer-head');
                  h.dispatchEvent(new PointerEvent('pointerdown', { bubbles:true, cancelable:true, pointerId:42, pointerType:'touch', isPrimary:false, button:0, clientX:180, clientY:120 }));
                }""")
                mp.wait_for_timeout(120)
                ok(mp.evaluate("() => !document.querySelector('#drawer').classList.contains('is-e48-dragging')"), 'drawer drag started on non-primary pointer')
                mp.locator('#e61DrawerTabs [data-e61-tab="versions"]').click()
                mp.wait_for_selector('#drawerVers [data-e62-ver-row]', timeout=7000); mp.wait_for_timeout(500)
                eq(no_overflow(mp), 0, 'mobile versions overflow')
                mp.locator('#drawerClose').click(); mp.wait_for_timeout(320)

                # 灯箱图片：双指缩放 → 复位 → 双击缩放 → 复位
                mp.locator(f'#list .row[data-id="{ids["png"]}"] .fname').click(); mp.wait_for_timeout(800)
                mp.wait_for_selector('#drawerPreview img.e61-pv-media', timeout=6000)
                ok(mp.locator('#drawerPreview [data-lbopen]').is_visible(), 'fullscreen preview button missing')
                mp.locator('#drawerPreview [data-lbopen]').click()
                mp.wait_for_selector('#lightbox:not([hidden]) .lb-stage img', timeout=6000)
                mp.wait_for_function("() => { const i=document.querySelector('#lightbox .lb-stage img'); return i && i.complete && i.naturalWidth > 0; }", timeout=6000)
                ok(mp.locator('#e62ZoomCtl').is_visible(), 'zoom controls missing')
                box = mp.locator('#lightbox .lb-stage img').bounding_box()
                cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
                cdp = mctx.new_cdp_session(mp)
                def touch(t, pts):
                    cdp.send('Input.dispatchTouchEvent', {'type': t, 'touchPoints': pts})
                touch('touchStart', [{'x': cx - 28, 'y': cy, 'id': 1}, {'x': cx + 28, 'y': cy, 'id': 2}])
                for i in range(1, 5):
                    touch('touchMove', [{'x': cx - 28 - i * 14, 'y': cy, 'id': 1}, {'x': cx + 28 + i * 14, 'y': cy, 'id': 2}])
                    mp.wait_for_timeout(25)
                touch('touchEnd', [])
                mp.wait_for_timeout(250)
                z = mp.evaluate("() => window.__E62.zoom.get()")
                ok(z['scale'] > 1.4, f'pinch zoom scale {z}')
                ok(int(mp.locator('#lightbox').get_attribute('data-e62-zoom')) > 140, 'zoom dataset not updated')
                mp.screenshot(path=str(SHOTS / 'mobile-zoom.png'))
                mp.locator('[data-e62-zoom="reset"]').click(); mp.wait_for_timeout(250)
                eq(mp.evaluate("() => Math.round(window.__E62.zoom.get().scale * 100)"), 100, 'zoom reset failed')
                for _ in range(2):
                    touch('touchStart', [{'x': cx, 'y': cy, 'id': 3}])
                    touch('touchEnd', [])
                    mp.wait_for_timeout(70)
                mp.wait_for_timeout(300)
                z = mp.evaluate("() => window.__E62.zoom.get()")
                ok(z['scale'] > 1.5, f'double-tap zoom scale {z}')
                mp.locator('[data-e62-zoom="reset"]').click(); mp.wait_for_timeout(200)
                eq(mp.evaluate("() => Math.round(window.__E62.zoom.get().scale * 100)"), 100, 'zoom reset after double tap failed')
                mp.locator('#lightbox [data-lb="close"]').click(); mp.wait_for_timeout(250)
                ok(mp.locator('#lightbox').is_hidden(), 'lightbox did not close')
                eq(no_overflow(mp), 0, 'mobile end overflow')
                mctx.close()

            test('桌面主界面：E62 激活、标签栏与无横向溢出', t_shell)
            test('标签 UI：侧栏浏览、AND 组合筛选、批量打标/新建、抽屉增删、改色与删标签', t_tag_ui)
            test('版本 UI：版本工具条、预览、对比、备注、还原、删除、保留策略与清理', t_version_ui)
            test('存储清理助手：环形配额、类型构成、重复组单个与一键清理、版本清理入口', t_storage_ui)
            test('英文界面：E62 标签/版本/存储文案翻译与页内按钮切回中文', t_i18n_en)
            test('只读成员：标签/版本/存储写操作拦截，界面隐藏且接口不受影响', t_viewer_ui)
            test('手机端：左滑面板/下拉刷新/抽屉冲突保护/灯箱双指与双击缩放/无溢出', t_mobile)

            actx.close()

            def t_errors():
                ok(not errors, 'page/console errors: ' + ' | '.join(errors[:6]))
                ok(not external, 'external requests: ' + ' | '.join(external[:6]))

            test('零 pageerror/console error 与零外部请求', t_errors)
            browser.close()

    finally:
        srv.stop()
    failed = [x for x in results if not x[1]]
    print(f'\nE62 验收：{len(results)-len(failed)}/{len(results)} 通过')
    if failed:
        sys.exit(1)


if __name__ == '__main__':
    main()