#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E103 备份恢复演练、损坏备份拒绝、并发写入基准与导出入口验收（隔离临时数据/随机端口）。
运行：python3 tests/e103-backup-restore-concurrency-check.py
覆盖：
  1. 真实种子（成员/文件夹/文件/版本/回收站/分享/留言/团队组/共享库/审批/通知/流转账/保险箱）
     → 后台设置面板导出真实 zip → 全新服务整库导入 → 逐项校验元数据、文件内容、版本、保险箱等全部恢复；
  2. 缺 blob、缺保险箱密文、夹带未引用密文、损坏结构的备份均被 400 拒绝，目标库现有数据保持不变；
  3. 8 线程 × 10 次并发上传基准：全部成功、条目/内容一致、DB 可解析，输出耗时/吞吐/延迟分位。
"""
import hashlib, json, os, shutil, socket, statistics, struct, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, uuid, zipfile, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e103-backup-concurrency'
SHOTS.mkdir(parents=True, exist_ok=True)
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
        results.append((name, False, str(e))); print('✗ ' + name + '\n  ' + str(e).splitlines()[0])
        import traceback; traceback.print_exc(limit=6)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __init__(self, name, extra=None):
        self.name = name
        self.token = 'e103-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e103-' + name + '-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''
        self.extra = extra or {}

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.3,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 3,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        cfg.update(self.extra)
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token,
            'YUNSHU_ACCESS_MODE': 'account', 'DATA_DIR': str(self.data), 'YUNSHU_SESSION_HOURS': '2'})
        self.log = open(SHOTS / ('server-' + self.name + '.log'), 'ab')
        self.proc = subprocess.Popen(['node', 'server.js'], cwd=str(ROOT), env=env,
                                     stdout=self.log, stderr=self.log)
        for _ in range(160):
            try:
                with urllib.request.urlopen(self.base + '/health', timeout=1) as r:
                    if r.status == 200: return
            except Exception: time.sleep(0.1)
        raise RuntimeError('server not healthy: ' + self.name)

    def halt(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
    def restart(self): self.halt(); self.start()
    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait(timeout=2)
        self.proc = None
        shutil.rmtree(self.tmp, ignore_errors=True)


def http(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, timeout=40):
    hd = dict(headers or {})
    if tok: hd['Authorization'] = 'Bearer ' + tok
    if cookie:
        hd['Cookie'] = cookie
        hd.setdefault('Origin', srv.base); hd.setdefault('Referer', srv.base + '/'); hd.setdefault('Sec-Fetch-Site', 'same-origin')
    data = raw
    if body is not None:
        hd.setdefault('Content-Type', 'application/json'); data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(srv.base + path, data=data, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def japi(srv, method, path, body=None, raw=None, headers=None, tok=None, cookie=None, timeout=40):
    st, data, h = http(srv, method, path, body=body, raw=raw, headers=headers, tok=tok, cookie=cookie, timeout=timeout)
    try: j = json.loads(data.decode('utf-8') or '{}')
    except Exception: j = {'_raw': data[:300].decode('utf-8', 'replace')}
    return st, j, h


def login_cookie(srv, body):
    st, j, h = japi(srv, 'POST', '/auth/login', body)
    eq(st, 200, f'login {st} {j}')
    sc = h.get('Set-Cookie', '').split(';')[0]
    ok(sc, 'login cookie')
    return sc


def add_cookie(ctx, base, cookie):
    n, v = cookie.split('=', 1); ctx.add_cookies([{'name': n, 'value': v, 'url': base}])


def mk_file(srv, name, kind='code', parent='root', mime='text/plain', tok=None, cookie=None):
    fid = 'f' + uuid.uuid4().hex[:12]
    st, j, _ = japi(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': 0, 'parent': parent, 'mime': mime}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'create file {name}: {st} {j}')
    return fid


def upload_bytes(srv, name, content, kind='code', mime='text/plain', parent='root', tok=None, cookie=None):
    buf = content if isinstance(content, bytes) else content.encode('utf-8')
    fid = mk_file(srv, name, kind=kind, parent=parent, mime=mime, tok=tok, cookie=cookie)
    st, j, _ = japi(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'partSize': 512 * 1024, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()}, tok=tok, cookie=cookie)
    ok(st in (200, 201), f'upload session {name}: {st} {j}')
    st, _, _ = http(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'}, tok=tok, cookie=cookie)
    eq(st, 204, f'put part {name}')
    st, j, _ = japi(srv, 'POST', f'/uploads/{fid}/complete', {}, tok=tok, cookie=cookie)
    eq(st, 200, f'complete {name}: {j}')
    return fid


def make_png(w=24, h=24):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    rows = bytearray()
    for _ in range(h):
        rows.append(0); rows.extend(b'\x9a\x6b\x5a' * w)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(rows))) + chunk(b'IEND', b'')


def attach(ctx, label, errs, bad, writes):
    def on_page(pg):
        pg.on('console', lambda m: errs.append(f'{label}:console:{m.text}') if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(f'{label}:pageerror:{e}'))
        pg.on('response', lambda r: bad.append(f'{label}:{r.status}:{r.request.method}:{r.url.split("?")[0]}') if r.status >= 400 else None)
        def on_req(r):
            if r.method not in ('GET', 'HEAD', 'OPTIONS'):
                writes.append(f'{label}:{r.method}:{r.url.split("?")[0]}')
        pg.on('request', on_req)
    ctx.on('page', on_page)


def main():
    from playwright.sync_api import sync_playwright
    srvA = Server('src'); srvB = Server('dst'); srvC = Server('guard'); srvD = Server('bench')
    for s in (srvA, srvB, srvC, srvD): s.start()
    S = {}
    try:
        adminA = login_cookie(srvA, {'user': 'admin', 'token': srvA.token})
        adminB = login_cookie(srvB, {'user': 'admin', 'token': srvB.token})
        adminC = login_cookie(srvC, {'user': 'admin', 'token': srvC.token})
        adminD = login_cookie(srvD, {'user': 'admin', 'token': srvD.token})

        # ── 种子：真实 API 写入多空间、多类型数据 ──
        st, uj, _ = japi(srvA, 'POST', '/admin/users', {'email': 'e103-member@example.com', 'password': 'e103-member-pass-12345', 'role': 'editor', 'quotaGB': 0.1}, tok=srvA.token)
        ok(st in (200, 201), f'create member {st} {uj}'); member_id = uj['user']['id']
        member_cookie = login_cookie(srvA, {'email': 'e103-member@example.com', 'password': 'e103-member-pass-12345'})

        folder = mk_file(srvA, 'E103 备份资料', kind='folder', tok=srvA.token)
        sub = mk_file(srvA, 'E103 附件', kind='folder', parent=folder, tok=srvA.token)
        report = upload_bytes(srvA, '备份说明.md', '# E103 备份\n\n第一版正文。\n', kind='code', mime='text/markdown', parent=folder, tok=srvA.token)
        st, j, _ = japi(srvA, 'PUT', f'/files/{report}/content', raw='# E103 备份\n\n第二版正文，含历史版本。\n'.encode(), headers={'Content-Type': 'text/markdown'}, cookie=adminA)
        eq(st, 200, f'update report {st} {j}')
        st, vj, _ = japi(srvA, 'GET', f'/files/{report}/versions', cookie=adminA); eq(st, 200, f'versions {st} {vj}')
        ok(len(vj.get('versions', [])) >= 1, f'report version exists {vj}')
        ver_id = vj['versions'][0]['id']
        png_bytes = make_png()
        poster = upload_bytes(srvA, '归档图片.png', png_bytes, kind='image', mime='image/png', parent=sub, tok=srvA.token)
        secret_txt = '成员的私有说明，只有本人空间可见。\n'
        member_file = upload_bytes(srvA, '成员私有.txt', secret_txt, kind='code', parent='root', cookie=member_cookie)
        trash_file = upload_bytes(srvA, '等待回收.txt', 'trash e103\n', kind='code', tok=srvA.token)
        st, j, _ = japi(srvA, 'POST', '/files/batch', {'action': 'trash', 'ids': [trash_file]}, tok=srvA.token); eq(st, 200, f'trash {j}')
        st, shj, _ = japi(srvA, 'POST', '/shares', {'ids': [report], 'perm': 'view', 'allowComments': True, 'expiryDays': 7, 'name': 'E103 备份分享'}, tok=srvA.token)
        eq(st, 201, f'share {st} {shj}'); slug = shj['slug']
        for nm, txt in [('访客甲', 'E103 留言一'), ('访客乙', 'E103 留言二')]:
            st, j, _ = japi(srvA, 'POST', f'/s/{slug}/comments', {'name': nm, 'text': txt}); eq(st, 201, f'comment {st} {j}')
        st, gj, _ = japi(srvA, 'POST', '/groups', {'name': 'E103 团队组', 'description': '备份恢复组', 'members': [member_id]}, tok=srvA.token); eq(st, 201, f'group {st} {gj}')
        gid = gj['group']['id']
        st, lj, _ = japi(srvA, 'POST', '/libraries', {'name': 'E103 共享库', 'description': '备份恢复共享库', 'members': [{'type': 'group', 'id': gid, 'role': 'viewer'}]}, tok=srvA.token); eq(st, 201, f'library {st} {lj}')
        st, aj, _ = japi(srvA, 'POST', '/approvals', {'title': 'E103 备份审批', 'note': '审批也应随备份恢复', 'itemIds': [report], 'reviewers': [member_id]}, tok=srvA.token); eq(st, 201, f'approval {st} {aj}')
        st, j, _ = japi(srvA, 'PATCH', f'/files/{report}', {'tags': ['E103', '归档']}, tok=srvA.token); eq(st, 200, f'tag report {st} {j}')
        st, j, _ = japi(srvA, 'PATCH', f'/files/{poster}', {'star': True}, tok=srvA.token); eq(st, 200, f'star poster {j}')

        vault_pass = 'E103 Vault Pass 2026!'
        st, vj, _ = japi(srvA, 'POST', '/vault/setup', {'passphrase': vault_pass}, cookie=adminA); eq(st, 200, f'vault setup {st} {vj}')
        vtok = vj['vaultToken']; vault_secret = b'E103 vault secret ciphertext roundtrip.\n'
        st, vi, _ = japi(srvA, 'POST', '/vault/items?name=' + urllib.parse.quote('保险箱机密.txt'), raw=vault_secret, headers={'X-Vault-Token': vtok, 'Content-Type': 'application/octet-stream'}, cookie=adminA)
        eq(st, 201, f'vault upload {st} {vi}'); vault_item = vi['item']['id']
        st, sj, _ = japi(srvA, 'GET', '/vault/status', cookie=adminA); eq(st, 200, f'vault status {sj}')
        ok(sj['enabled'] and sj['itemCount'] == 1, f'vault status {sj}')
        # 预置版本备注/标签、版本策略与回收站保留策略，验证非 items 元数据同样不丢
        st, wj, _ = japi(srvA, 'PATCH', f'/files/{report}/versions/{ver_id}', {'note': 'E103 初版', 'tags': ['初稿'], 'pinned': True}, cookie=adminA)
        eq(st, 200, f'version patch {st} {wj}')
        st, j, _ = japi(srvA, 'POST', '/admin/settings', {'trashRetentionDays': 21}, tok=srvA.token)
        if st >= 400:
            st, j, _ = japi(srvA, 'PATCH', '/admin/settings', {'trashRetentionDays': 21}, cookie=adminA)
        eq(st, 200, f'settings {st} {j}')

        # ── 1. 后台设置面板导出真实 zip（Playwright；只读 GET 下载，无写请求） ──
        def ui_export_download():
            errors, bad, writes = [], [], []
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
                ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
                add_cookie(ctx, srvA.base, adminA); attach(ctx, 'export-ui', errors, bad, writes)
                pg = ctx.new_page()
                pg.goto(srvA.base + '/', wait_until='domcontentloaded')
                pg.wait_for_function("() => window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.querySelector('.topbar .avatar[data-pf-ready=\"1\"]') && document.getElementById('pfPop') && document.documentElement.dataset.e63Account === '1'", timeout=15000)
                pg.locator('.topbar .avatar').click(); pg.wait_for_selector('#pfPop.is-open', timeout=4000)
                pg.locator('#pfPop [data-pf-act="settings"]').click()
                pg.wait_for_function("() => document.getElementById('content').classList.contains('with-drawer') && /偏好设置/.test(document.getElementById('drawerPanel').innerText)", timeout=6000)
                btn = pg.locator('[data-p="data-export"]')
                ok(btn.count() == 1 and btn.is_visible(), 'data-export button visible')
                with pg.expect_download(timeout=20000) as dl_info:
                    btn.click()
                dl = dl_info.value
                path = SHOTS / 'e103-ui-export.zip'; dl.save_as(str(path))
                data = path.read_bytes()
                ok(data[:2] == b'PK' and len(data) > 1000, f'ui export zip size {len(data)}')
                with zipfile.ZipFile(path) as zf:
                    names = set(zf.namelist())
                    ok('db.json' in names, 'ui export has db.json')
                    ok(any(n.startswith('blobs/') for n in names), 'ui export has blobs/')
                    ok(any(n.startswith('versions/') for n in names), 'ui export has versions/')
                    ok(any(n.startswith('vault/') and n.endswith('.enc') for n in names), f'ui export has vault ciphertext: {len([n for n in names if n.startswith("vault/")])}')
                pg.screenshot(path=str(SHOTS / 'e103-settings-export.png'))
                eq(errors, [], f'ui export console errors: {errors}')
                eq(bad, [], f'ui export bad responses: {bad}')
                eq(writes, [], f'ui export unexpected writes: {writes}')
                S['ui_export_bytes'] = len(data)
                browser.close()
        test('后台设置面板导出真实 zip（含 db.json/blobs/versions/vault 密文）', ui_export_download)

        # 导出 API（整库备份）
        st, raw_zip, hdr = http(srvA, 'GET', '/export', cookie=adminA, timeout=60)
        eq(st, 200, f'GET /export {st}')
        ok(raw_zip[:2] == b'PK', 'export zip signature')
        ok('attachment' in hdr.get('Content-Disposition', ''), f'export disposition {hdr.get("Content-Disposition")}')
        (SHOTS / 'e103-api-export.zip').write_bytes(raw_zip)
        with zipfile.ZipFile(SHOTS / 'e103-api-export.zip') as zf:
            names = set(zf.namelist())
            ok('db.json' in names, 'api export db.json')
            vault_entries = [n for n in names if n.startswith('vault/') and n.endswith('.enc')]
            eq(len(vault_entries), 1, f'api export vault entries {vault_entries}')
            blob_entries = [n for n in names if n.startswith('blobs/')]
            ok(len(blob_entries) >= 4, f'api export blobs {len(blob_entries)}')
            version_entries = [n for n in names if n.startswith('versions/')]
            ok(len(version_entries) >= 1, f'api export versions {version_entries}')
            S['api_export_bytes'] = len(raw_zip)
            S['api_blob_count'] = len(blob_entries)

        # ── 2. 导入目标服务（先放 sentinel 验证整库替换）并逐项核对 ──
        sentinel = upload_bytes(srvB, '目标原有哨兵.txt', 'target-before-import\n', kind='code', tok=srvB.token)
        # 目标库先设一个不同的保险箱，确认导入会替换为备份中的保险箱
        st, j, _ = japi(srvB, 'POST', '/vault/setup', {'passphrase': 'Target Old Pass 2026!'}, cookie=adminB); eq(st, 200, f'target vault setup {st} {j}')
        st, imp, _ = japi(srvB, 'POST', '/import', raw=raw_zip, headers={'Content-Type': 'application/zip'}, cookie=adminB, timeout=60)
        eq(st, 200, f'import {st} {imp}')
        ok(imp.get('ok') is True, f'import ok flag {imp}')
        eq(imp.get('imported'), 6, f'imported item count {imp}')
        ok(imp.get('blobs', 0) == S['api_blob_count'], f'imported blobs {imp} vs {S["api_blob_count"]}')

        def verify_restored():
            nonlocal adminB
            # 目标哨兵已被整库替换移除
            st, files_after, _ = japi(srvB, 'GET', '/files', cookie=adminB); eq(st, 200, 'files after import')
            names = {x['name'] for x in files_after}
            ok('目标原有哨兵.txt' not in names, 'target sentinel replaced')
            ok({'E103 备份资料', 'E103 附件', '备份说明.md', '归档图片.png', '等待回收.txt'} <= names, f'restored admin files {names}')
            eq(len(files_after), 5, f'admin file count {len(files_after)}')
            # 文件内容逐字节
            st, content, _ = http(srvB, 'GET', f'/files/{report}/content?download=1', cookie=adminB); eq(st, 200, f'report content {st}')
            eq(content.decode('utf-8'), '# E103 备份\n\n第二版正文，含历史版本。\n', 'report content restored')
            st, content, _ = http(srvB, 'GET', f'/files/{poster}/content?download=1', cookie=adminB); eq(st, 200, 'poster content')
            eq(hashlib.sha256(content).hexdigest(), hashlib.sha256(png_bytes).hexdigest(), 'poster bytes restored')
            # 版本列表、备注与历史内容
            st, vj, _ = japi(srvB, 'GET', f'/files/{report}/versions', cookie=adminB); eq(st, 200, f'restored versions {st} {vj}')
            vids = [v['id'] for v in vj.get('versions', [])]
            ok(ver_id in vids, f'version id restored {vids}')
            vrow = next(v for v in vj['versions'] if v['id'] == ver_id)
            eq(vrow.get('note'), 'E103 初版', 'version note restored')
            eq(vrow.get('tags'), ['初稿'], 'version tags restored')
            eq(vrow.get('pinned'), True, 'version pinned restored')
            st, vc, _ = http(srvB, 'GET', f'/files/{report}/versions/{ver_id}/content', cookie=adminB); eq(st, 200, f'version content {st}')
            eq(vc.decode('utf-8'), '# E103 备份\n\n第一版正文。\n', 'version content restored')
            # 标签/收藏
            row = next(x for x in files_after if x['id'] == report)
            ok('E103' in (row.get('tags') or []), f'restored tags {row.get("tags")}')
            prow = next(x for x in files_after if x['id'] == poster)
            ok(prow.get('star') is True, f'restored star {prow.get("star")}')
            # 回收站
            st, tr, _ = japi(srvB, 'GET', '/trash', cookie=adminB); eq(st, 200, 'trash restored')
            ok(any(x['name'] == '等待回收.txt' for x in tr.get('items', [])), f'trash items {tr.get("items")}')
            # 分享与留言
            st, shares, _ = japi(srvB, 'GET', '/shares', cookie=adminB); eq(st, 200, 'shares restored')
            ok(any(x.get('slug') == slug for x in shares), f'share restored {shares}')
            st, cj, _ = japi(srvB, 'GET', '/comments', cookie=adminB); eq(st, 200, f'comments restored {cj}')
            texts = {c.get('text') for c in cj.get('items', [])}
            ok({'E103 留言一', 'E103 留言二'} <= texts, f'restored comments {texts}')
            # 团队组 / 共享库 / 审批 / 通知 / 流转账
            st, gj, _ = japi(srvB, 'GET', '/groups', cookie=adminB); eq(st, 200, f'groups restored {gj}')
            gtxt = json.dumps(gj, ensure_ascii=False); ok('E103 团队组' in gtxt, f'group restored {gtxt[:200]}')
            st, lj2, _ = japi(srvB, 'GET', '/libraries', cookie=adminB); eq(st, 200, f'libraries restored {lj2}')
            ok('E103 共享库' in json.dumps(lj2, ensure_ascii=False), 'library restored')
            st, aj2, _ = japi(srvB, 'GET', '/approvals?scope=all', cookie=adminB); eq(st, 200, f'approvals restored {aj2}')
            ok(any(x.get('title') == 'E103 备份审批' for x in aj2.get('items', [])), f'approval restored {aj2}')
            st, nj, _ = japi(srvB, 'GET', '/notifications?limit=100', cookie=adminB); eq(st, 200, f'notifications restored {nj}')
            ok(nj.get('total', 0) >= 1, f'notifications total {nj.get("total")}')
            st, ac, _ = japi(srvB, 'GET', '/activity?limit=50', cookie=adminB); eq(st, 200, 'activity restored')
            ok(len(ac.get('items', [])) >= 1, f'activity restored {len(ac.get("items", []))}')
            # 成员可登录，且成员空间文件内容保留
            memberB = login_cookie(srvB, {'email': 'e103-member@example.com', 'password': 'e103-member-pass-12345'})
            st, mf, _ = japi(srvB, 'GET', '/files', cookie=memberB); eq(st, 200, 'member files after import')
            ok(any(x['name'] == '成员私有.txt' for x in mf), f'member file restored {mf}')
            mrow = next(x for x in mf if x['name'] == '成员私有.txt')
            st, mc, _ = http(srvB, 'GET', f'/files/{mrow["id"]}/content?download=1', cookie=memberB); eq(st, 200, 'member content')
            eq(mc.decode('utf-8'), secret_txt, 'member content restored')
            # 保险箱：旧锁口令失效、备份口令可解锁、密文可下载明文
            st, vs, _ = japi(srvB, 'GET', '/vault/status', cookie=adminB); eq(st, 200, f'vault status restored {vs}')
            ok(vs.get('enabled') and vs.get('itemCount') == 1 and not vs.get('unlocked'), f'vault restored locked {vs}')
            st, bad_unlock, _ = japi(srvB, 'POST', '/vault/unlock', {'passphrase': 'Target Old Pass 2026!'}, cookie=adminB); eq(st, 401, f'old vault pass rejected {st} {bad_unlock}')
            st, uj2, _ = japi(srvB, 'POST', '/vault/unlock', {'passphrase': vault_pass}, cookie=adminB); eq(st, 200, f'vault unlock restored pass {st} {uj2}')
            vt2 = uj2['vaultToken']
            st, vitems, _ = japi(srvB, 'GET', '/vault/items', headers={'X-Vault-Token': vt2}, cookie=adminB); eq(st, 200, f'vault items after import {st} {vitems}')
            eq(len(vitems.get('items', [])), 1, 'vault item count')
            eq(vitems['items'][0]['id'], vault_item, 'vault item id')
            eq(vitems['items'][0]['name'], '保险箱机密.txt', 'vault item name')
            st, vplain, vh = http(srvB, 'GET', f'/vault/items/{vault_item}/download', headers={'X-Vault-Token': vt2}, cookie=adminB); eq(st, 200, f'vault download {st}')
            eq(vplain, vault_secret, 'vault plaintext restored')
            # 服务重启后导入的数据与保险箱仍在（持久化）
            srvB.restart()
            adminB = login_cookie(srvB, {'user': 'admin', 'token': srvB.token})
            st, files2, _ = japi(srvB, 'GET', '/files', cookie=adminB); eq(st, 200, 'files after restart')
            eq({x['name'] for x in files2}, names, 'files persist after restart')
            st, uj3, _ = japi(srvB, 'POST', '/vault/unlock', {'passphrase': vault_pass}, cookie=adminB); eq(st, 200, f'vault unlock after restart {st} {uj3}')
            st, vplain2, _ = http(srvB, 'GET', f'/vault/items/{vault_item}/download', headers={'X-Vault-Token': uj3['vaultToken']}, cookie=adminB); eq(st, 200, 'vault after restart')
            eq(vplain2, vault_secret, 'vault plaintext after restart')
        test('整库导入完整恢复：文件/内容/版本/回收站/分享留言/团队库/审批/通知/成员/保险箱', verify_restored)

        # ── 3. 损坏/不完整备份拒绝，且目标现有数据不变 ──
        # 在 srvC 放哨兵文件 + 设置现有保险箱，用于验证导入失败不会破坏现有数据
        seedC = upload_bytes(srvC, '目标哨兵.txt', 'guard-sentinel-content\n', kind='code', tok=srvC.token)
        st, j, _ = japi(srvC, 'POST', '/vault/setup', {'passphrase': 'Guard Vault Pass 2026!'}, cookie=adminC); eq(st, 200, 'guard vault setup')
        def build_zip(modifier):
            out = SHOTS / ('tampered-' + modifier.__name__ + '.zip')
            with zipfile.ZipFile(SHOTS / 'e103-api-export.zip') as zin, zipfile.ZipFile(out, 'w') as zout:
                entries = {n: zin.read(n) for n in zin.namelist() if n != 'backup-manifest.json'}  # E106：结构损坏用例走无清单旧备份路径
                modifier(entries)
                for n, data in entries.items():
                    if n is not None: zout.writestr(n, data)
            return out.read_bytes()

        def drop_blob(e):
            k = next(n for n in e if n.startswith('blobs/')); del e[k]
        def drop_vault(e):
            k = next(n for n in e if n.startswith('vault/')); del e[k]
        def add_orphan_vault(e):
            e['vault/vi00000000000000000000.enc'] = b'orphan'
        def corrupt_vault_meta(e):
            d = json.loads(e['db.json'].decode('utf-8')); d['vaults']['admin'] = {'enabled': True, 'salt': 'short', 'wrapped': {}}
            e['db.json'] = json.dumps(d, ensure_ascii=False).encode('utf-8')
        bad_cases = [
            ('缺 blob 的备份', build_zip(drop_blob), '备份缺少文件内容'),
            ('缺保险箱密文的备份', build_zip(drop_vault), '备份缺少保险箱密文'),
            ('夹带未引用保险箱密文的备份', build_zip(add_orphan_vault), '未引用的保险箱密文'),
            ('保险箱元数据损坏的备份', build_zip(corrupt_vault_meta), '保险箱结构无效'),
            ('非 zip 的垃圾数据', b'not-a-zip-e103' * 8, '不是本工具导出的 zip'),
            ('截断的导出 zip', raw_zip[:len(raw_zip)//3], ''),
        ]
        def guard_cases():
            for label, payload, expect in bad_cases:
                print('  · 拒绝用例：' + label, flush=True)
                st, j, _ = japi(srvC, 'POST', '/import', raw=payload, headers={'Content-Type': 'application/zip'}, cookie=adminC, timeout=40)
                eq(st, 400, f'{label} 应 400，实际 {st} {j}')
                if expect:
                    ok(expect in str(j.get('error', '')), f'{label} 错误信息含「{expect}」: {j}')
                st, files, _ = japi(srvC, 'GET', '/files', cookie=adminC); eq(st, 200, f'{label} 后 /files')
                eq([x['name'] for x in files], ['目标哨兵.txt'], f'{label} 后条目不应变化: {files}')
                st, body, _ = http(srvC, 'GET', f'/files/{seedC}/content?download=1', cookie=adminC); eq(st, 200, f'{label} 后内容')
                eq(body, b'guard-sentinel-content\n', f'{label} 后哨兵内容不变')
                st, vs, _ = japi(srvC, 'GET', '/vault/status', cookie=adminC); eq(st, 200, f'{label} 后保险箱状态')
                ok(vs.get('enabled') and not vs.get('unlocked'), f'{label} 后保险箱元数据不变 {vs}')
            st, raw, _ = http(srvC, 'GET', '/health'); eq(st, 200, 'guard health after rejects')
        test('损坏/缺文件/缺保险箱密文/截断备份全部被拒绝，现有数据与保险箱不受损', guard_cases)

        # ── 4. 并发写入基准：8 线程 × 10 次真实上传，同时并发读取 ──
        def concurrency_benchmark():
            workers, per_worker, file_size = 8, 10, 16 * 1024
            barrier = threading.Barrier(workers)
            latencies = []; errors = []; created_ids = []; lock = threading.Lock()
            read_status = []
            stop_read = threading.Event()
            def reader():
                while not stop_read.is_set():
                    try:
                        st, j, _ = japi(srvD, 'GET', '/files', cookie=adminD, timeout=15)
                        read_status.append(st)
                    except Exception as e:
                        read_status.append(str(e))
                    time.sleep(0.02)
            def worker(w):
                local_lat = []; local_ids = []; local_err = []
                barrier.wait()
                for i in range(per_worker):
                    name = f'并发-{w:02d}-{i:02d}.bin'
                    content = (f'worker-{w}-item-{i}-'.encode() * (file_size // 16 + 1))[:file_size]
                    t0 = time.perf_counter()
                    try:
                        fid = upload_bytes(srvD, name, content, kind='other', mime='application/octet-stream', tok=srvD.token)
                        local_lat.append((time.perf_counter() - t0) * 1000); local_ids.append((fid, hashlib.sha256(content).hexdigest()))
                    except Exception as e:
                        local_err.append(f'{name}: {e}')
                with lock:
                    latencies.extend(local_lat); created_ids.extend(local_ids); errors.extend(local_err)
            rt = threading.Thread(target=reader, daemon=True); rt.start()
            ths = [threading.Thread(target=worker, args=(w,)) for w in range(workers)]
            t0 = time.perf_counter()
            for th in ths: th.start()
            for th in ths: th.join()
            elapsed = time.perf_counter() - t0
            stop_read.set(); rt.join(timeout=3)
            eq(errors, [], f'concurrent upload errors: {errors[:5]}')
            eq(len(created_ids), workers * per_worker, 'all uploads created')
            eq(len({fid for fid, _ in created_ids}), workers * per_worker, 'unique upload ids')
            ok(all(x == 200 for x in read_status), f'concurrent reads all 200: {[x for x in read_status if x != 200][:5]}')
            st, files, _ = japi(srvD, 'GET', '/files', cookie=adminD); eq(st, 200, 'bench files list')
            eq(len(files), workers * per_worker, 'bench file count')
            ok(all(x['name'].startswith('并发-') for x in files), 'bench file names')
            # 随机抽检 10 个内容哈希与导出 API 可用性
            by_id = {x['id']: x for x in files}
            for fid, sha in created_ids[::8]:
                st, body, _ = http(srvD, 'GET', f'/files/{fid}/content?download=1', cookie=adminD); eq(st, 200, 'bench content')
                eq(hashlib.sha256(body).hexdigest(), sha, f'bench content sha {fid}')
            db = json.loads((srvD.data / 'db.json').read_text(encoding='utf-8'))
            eq(len([x for x in db['items'].values() if x.get('name', '').startswith('并发-')]), workers * per_worker, 'db persisted all bench items')
            st, _, _ = http(srvD, 'GET', '/health'); eq(st, 200, 'bench health')
            latencies.sort(); n = len(latencies)
            p50 = statistics.median(latencies); p95 = latencies[max(0, int(n * 0.95) - 1)]
            total_bytes = workers * per_worker * file_size
            report = {'workers': workers, 'per_worker': per_worker, 'files': n, 'bytes': total_bytes, 'elapsed_s': round(elapsed, 3),
                      'files_per_s': round(n / elapsed, 1), 'mb_per_s': round(total_bytes / elapsed / 1024 / 1024, 2),
                      'p50_ms': round(p50, 1), 'p95_ms': round(p95, 1), 'max_ms': round(latencies[-1], 1), 'reads': len(read_status)}
            print('  BENCH ' + json.dumps(report, ensure_ascii=False))
            (SHOTS / 'benchmark.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
            ok(elapsed < 90, f'bench elapsed too slow: {elapsed:.1f}s')
        test('并发写入基准：8 线程 × 10 文件同时上传并并发读取（全部成功、内容/DB 完整）', concurrency_benchmark)

    finally:
        for s in (srvA, srvB, srvC, srvD): s.stop()

    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)


if __name__ == '__main__':
    main()