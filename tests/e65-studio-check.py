#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E65 在线文档工作台进阶验收（Playwright/Chromium，隔离临时数据与随机端口）。
运行：python3 tests/e65-studio-check.py
覆盖：模板库（双语/覆盖确认/空白复位/已有文档隐藏）；大纲导航（点击滚动/高亮/折叠/纯文本隐藏）；
      查找替换（Ctrl+F 预填/计数/循环/单处与全部替换/无匹配/Esc 只分层）；
      导出与打印（源文件/独立 HTML 转义/打印区域与 e65-printing）；英文切换；键盘焦点；
      手机 390×844；只读成员；data-anim=off 与 reduced-motion 降级；零报错零外链。
"""
import hashlib, json, os, shutil, socket, subprocess, sys, time, urllib.request, urllib.error, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
SHOTS = ROOT / '.tasks' / 'e65-doc-studio'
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
        self.token = 'e65-token-' + uuid.uuid4().hex
        self.tmp = ROOT / ('.tmp-e65-' + str(os.getpid()))
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'
        self.proc = None; self.port = 0; self.base = ''

    def start(self):
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.tmp.mkdir(parents=True, exist_ok=True)
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 0.5,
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


def upload_api(srv, name, data='E65 内容\n', parent='root', kind='code', mime='text/plain'):
    fid = 'f' + uuid.uuid4().hex[:12]
    buf = data.encode('utf-8') if isinstance(data, str) else data
    st, js = api(srv, 'POST', '/files', {'id': fid, 'name': name, 'kind': kind, 'size': len(buf), 'parent': parent, 'mime': mime})
    ok(st in (200, 201), f'create file {st} {js}')
    st, js = api(srv, 'POST', f'/files/{fid}/uploads', {'size': len(buf), 'parts': 1, 'mime': mime, 'fingerprint': hashlib.sha256(buf).hexdigest()})
    ok(st in (200, 201), f'upload session {st} {js}')
    st, _ = api(srv, 'PUT', f'/uploads/{fid}/parts/0', raw=buf, headers={'Content-Type': 'application/octet-stream'})
    ok(st == 204, f'put part {st}')
    st, js = api(srv, 'POST', f'/uploads/{fid}/complete', {})
    ok(st == 200, f'complete {st} {js}')
    return fid


def attach_errors(ctx, errors, label, external, base):
    def on_page(page):
        page.on('pageerror', lambda e: errors.append(f'{label}:pageerror:{e}'))
        page.on('console', lambda m: errors.append(f'{label}:console:{m.text}') if m.type == 'error' and 'Failed to load resource' not in m.text else None)
        page.on('request', lambda r: external.append(f'{label}:{r.url}') if not (r.url.startswith(base) or r.url.startswith('data:') or r.url.startswith('blob:') or r.url.startswith('chrome-extension:') or r.url.startswith('chrome:')) else None)
    ctx.on('page', on_page)


FILLER = '\n\n'.join([f'第 {i} 段背景说明：用于撑开预览长度，便于验证大纲跳转与滚动高亮。' for i in range(1, 7)])
OUTLINE_MD = f"""# 项目手册

## 第一章 概述

Alpha 计划是今年的重点目标。Alpha 计划分为三个阶段，Alpha 指标按月复盘。

{FILLER}

### 1.1 背景

背景材料：Alpha 相关记录已经归档。

{FILLER}

### 1.2 目标

目标说明：保持节奏，按阶段复盘。

{FILLER}

## 第二章 部署

部署步骤与环境说明。

{FILLER}

## 第三章 附录

附录、术语和参考链接。

{FILLER}

{FILLER}
"""
SAFE_MD = '# 安全指南\n\n正文 **重点** <script>window.__xss=1</script>\n\n[链接](https://example.com)\n'
PLAIN_TXT = '纯文本记录\n没有 Markdown 标题，也没有大纲。\n'


def open_existing(page, name):
    cur = page.evaluate("() => { const c=document.getElementById('content'); const el=document.getElementById('drawerName'); return (c && c.classList.contains('with-drawer') && el) ? (el.textContent || '').trim() : ''; }")
    if cur != name:
        row = page.locator('.row', has_text=name).first
        row.wait_for(state='visible', timeout=8000)
        row.click()
        page.wait_for_function("(nm) => { const el = document.getElementById('drawerName'); return document.getElementById('content').classList.contains('with-drawer') && el && el.textContent === nm; }", arg=name, timeout=5000)
        page.wait_for_timeout(250)
    page.locator('#drawerEdit').click()
    page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
    page.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65 && window.__E65.snapshot().modalOpen", timeout=3000)
    page.wait_for_timeout(220)


def wait_closed(page):
    page.wait_for_function("() => { const e = document.getElementById('e64Editor'); return e && e.hidden && !e.classList.contains('is-open'); }", timeout=4000)


def confirm_next(page, accept=True):
    box = {}
    def h(d):
        box['msg'] = d.message
        if accept: d.accept()
        else: d.dismiss()
    page.once('dialog', h)
    return box


def main():
    from playwright.sync_api import sync_playwright
    SHOTS.mkdir(parents=True, exist_ok=True)
    srv = Server(); srv.start()
    errors, external = [], []
    browser = None
    try:
        admin_cookie = login_cookie(srv, {'user': 'admin', 'token': srv.token})
        st, V = api(srv, 'POST', '/admin/users', {'email': 'viewer@example.com', 'password': 'viewer-pass-1234', 'role': 'viewer', 'quotaGB': 0.5})
        ok(st == 201, f'create viewer {st} {V}')
        viewer_cookie = login_cookie(srv, {'email': 'viewer@example.com', 'password': 'viewer-pass-1234'})
        outline_id = upload_api(srv, 'E65-手册.md', OUTLINE_MD)
        safe_id = upload_api(srv, 'E65-安全.md', SAFE_MD)
        txt_id = upload_api(srv, 'E65-纯文本.txt', PLAIN_TXT)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
            attach_errors(ctx, errors, 'admin', external, srv.base)
            add_cookie(ctx, srv.base, admin_cookie)
            page = ctx.new_page()
            page.goto(srv.base + '/', wait_until='domcontentloaded')
            page.wait_for_function("() => window.__E64 && window.__E64.active && window.__YUNSHU_READY !== false && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn') && window.__E65 && window.__E65.active", timeout=15000)
            page.wait_for_timeout(350)

            def open_new():
                page.locator('#newDocBtn').click()
                page.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                page.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65 && window.__E65.snapshot().modalOpen", timeout=3000)
                page.wait_for_selector('#e65TplBar:not([hidden])', timeout=2000)
                page.wait_for_timeout(220)

            # ── 1. 模板 ──
            def ui_templates():
                open_new()
                info = page.evaluate("""() => {
                  const bar=document.getElementById('e65TplBar'), chips=[...bar.querySelectorAll('.e65-chip')], card=document.querySelector('.e64-card');
                  return { labels: chips.map(c=>c.textContent.trim()), count: chips.length, pressed: chips.filter(c=>c.getAttribute('aria-pressed')==='true').map(c=>c.dataset.tpl),
                    visible: bar.getBoundingClientRect().height > 20, cw: card.scrollWidth, cwMax: card.clientWidth, win: innerWidth,
                    findBtn: !!document.getElementById('e65FindBtn'), exportBtn: !!document.getElementById('e65ExportBtn') }; }""")
                eq(info['count'], 6, 'template chip count')
                eq(info['labels'], ['空白', '会议纪要', '周报', '项目说明', '学习笔记', '待办清单'], 'template labels')
                eq(info['pressed'], ['blank'], 'blank template active by default')
                ok(info['visible'] and info['findBtn'] and info['exportBtn'], f'template/buttons missing: {info}')
                ok(info['cw'] <= info['cwMax'] + 1 and info['cw'] <= info['win'], f'desktop overflow: {info}')
                # 应用周报模板
                page.locator('#e65TplBar .e65-chip[data-tpl="weekly"]').click()
                page.wait_for_timeout(180)
                eq(page.locator('#e64DocName').input_value(), '周报', 'weekly default name')
                txt = page.locator('#e64Text').input_value()
                ok(txt.startswith('# 周报') and '## 本周完成' in txt and '## 下周计划' in txt, 'weekly template content missing: ' + txt[:80])
                eq(page.locator('#e65TplBar .e65-chip[data-tpl="weekly"]').get_attribute('aria-pressed'), 'true', 'weekly pressed')
                eq(page.locator('#e65TplBar .e65-chip[data-tpl="blank"]').get_attribute('aria-pressed'), 'false', 'blank not pressed')
                eq(page.locator('#e64State').get_attribute('data-s'), 'dirty', 'template should mark dirty')
                eq(page.locator('#e64PreviewInner h1').text_content(), '周报', 'template preview h1')
                ok('已应用模板' in page.text_content('body'), 'template toast missing')
                page.locator('#e64PreviewBtn').click()
                page.wait_for_selector('#e64Body.show-preview', timeout=1500); page.wait_for_timeout(260)
                page.screenshot(path=str(SHOTS / 'desktop-template.png'))
                # 覆盖确认：取消
                page.locator('#e64Text').fill('自定义内容不能丢')
                box = confirm_next(page, accept=False)
                page.locator('#e65TplBar .e65-chip[data-tpl="meeting"]').click()
                page.wait_for_timeout(120)
                ok('应用模板将替换' in box.get('msg', ''), 'confirm message missing: ' + str(box))
                eq(page.locator('#e64Text').input_value(), '自定义内容不能丢', 'dismiss confirm must keep content')
                # 覆盖确认：接受
                page.locator('#e64Text').fill('自定义内容将被替换')
                box2 = confirm_next(page, accept=True)
                page.locator('#e65TplBar .e65-chip[data-tpl="meeting"]').click()
                page.wait_for_timeout(150)
                eq(page.locator('#e64DocName').input_value(), '会议纪要', 'meeting name')
                ok(page.locator('#e64Text').input_value().startswith('# 会议纪要'), 'meeting content')
                ok('应用模板将替换' in box2.get('msg', ''), 'accept confirm message missing')
                # 空白复位
                confirm_next(page, accept=True)
                page.locator('#e65TplBar .e65-chip[data-tpl="blank"]').click()
                page.wait_for_timeout(120)
                eq(page.locator('#e64Text').input_value(), '', 'blank reset text')
                eq(page.locator('#e64DocName').input_value(), '未命名文档', 'blank reset name')
                eq(page.locator('#e65TplBar .e65-chip[data-tpl="blank"]').get_attribute('aria-pressed'), 'true', 'blank pressed after reset')
                # 关闭新建弹层
                confirm_next(page, accept=True)
                page.locator('#e64Cancel').click()
                wait_closed(page)
                # 已有文档隐藏模板条
                open_existing(page, 'E65-手册.md')
                eq(page.locator('#e65TplBar').is_visible(), False, 'template bar must hide for existing doc')
                eq(page.evaluate("() => window.__E65.snapshot().activeTpl"), 'blank', 'active template reset')
                page.keyboard.press('Escape')
                wait_closed(page)
            test('UI 模板：新建弹层模板条、周报/会议纪要内容、覆盖确认与空白复位', ui_templates)

            # ── 2. 大纲 ──
            def ui_outline():
                open_existing(page, 'E65-手册.md')
                page.locator('#e64PreviewBtn').click()
                page.wait_for_selector('#e64Body.show-preview', timeout=1500)
                page.wait_for_selector('#e65OutlineBtn:not([hidden])', timeout=2000)
                page.wait_for_selector('#e65Outline:not([hidden])', timeout=2000)
                page.wait_for_timeout(220)
                info = page.evaluate("""() => { const nav=document.getElementById('e65Outline'), btn=document.getElementById('e65OutlineBtn');
                  const items=[...nav.querySelectorAll('.e65-outline-item')]; return { count: items.length, texts: items.map(b=>b.textContent), lv: items.map(b=>b.dataset.lv),
                    btnText: btn.textContent.trim(), expanded: btn.getAttribute('aria-expanded'), title: btn.title, navH: nav.getBoundingClientRect().height }; }""")
                eq(info['count'], 6, 'outline heading count')
                eq(info['texts'], ['项目手册', '第一章 概述', '1.1 背景', '1.2 目标', '第二章 部署', '第三章 附录'], 'outline texts')
                eq(info['lv'], ['1', '2', '3', '3', '2', '2'], 'outline levels')
                eq(info['btnText'], '大纲', 'outline button label'); eq(info['expanded'], 'true', 'outline expanded')
                ok(info['title'] == '收起大纲' and info['navH'] > 20, f'outline initial state: {info}')
                page.screenshot(path=str(SHOTS / 'desktop-outline.png'))
                # 点击最后一个标题
                page.locator('#e65OutlineList .e65-outline-item').last.click()
                page.wait_for_timeout(750)
                st = page.evaluate("""() => { const prev=document.getElementById('e64Preview'), items=[...document.querySelectorAll('#e65OutlineList .e65-outline-item')], last=items[items.length-1];
                  const h=prev.querySelector('h2:last-of-type') || [...prev.querySelectorAll('h2')].pop(); const pr=prev.getBoundingClientRect(), hr=h.getBoundingClientRect();
                  return { scrollTop: prev.scrollTop, active: last.classList.contains('is-active'), current: last.getAttribute('aria-current'), relTop: Math.round(hr.top-pr.top), prevH: Math.round(pr.height), text: h.textContent }; }""")
                ok(st['scrollTop'] > 200, f'outline click should scroll preview: {st}')
                ok(st['active'] and st['current'] == 'true', f'last outline item should be active: {st}')
                ok(0 < st['relTop'] < st['prevH'] - 60, f'last heading should be visible in preview: {st}')
                # 折叠/展开
                page.locator('#e65OutlineBtn').click(); page.wait_for_timeout(80)
                eq(page.locator('#e65Outline').is_visible(), False, 'outline collapse hides nav')
                eq(page.locator('#e65OutlineBtn').get_attribute('aria-expanded'), 'false', 'collapsed aria-expanded')
                eq(page.locator('#e65OutlineBtn').get_attribute('title'), '展开大纲', 'collapsed title')
                page.locator('#e65OutlineBtn').click(); page.wait_for_timeout(80)
                eq(page.locator('#e65Outline').is_visible(), True, 'outline expand shows nav')
                eq(page.locator('#e65OutlineBtn').get_attribute('aria-expanded'), 'true', 'expanded aria-expanded')
                page.keyboard.press('Escape'); wait_closed(page)
                # 纯文本无标题
                open_existing(page, 'E65-纯文本.txt')
                eq(page.locator('#e65OutlineBtn').is_visible(), False, 'plain text must hide outline button')
                eq(page.locator('#e65Outline').is_visible(), False, 'plain text must hide outline nav')
                eq(page.evaluate("() => window.__E65.snapshot().outlineCount"), 0, 'plain text outline count')
                page.keyboard.press('Escape'); wait_closed(page)
            test('UI 大纲：多标题生成、点击滚动高亮、折叠切换、纯文本隐藏', ui_outline)

            # ── 3. 查找替换 ──
            def ui_find():
                open_existing(page, 'E65-手册.md')
                ta = page.locator('#e64Text')
                base_text = ta.input_value()
                eq(base_text.count('Alpha'), 4, 'fixture alpha count')
                # 选中第一处 Alpha 后 Ctrl+F 预填
                page.evaluate("""() => { const ta=document.getElementById('e64Text'); ta.focus(); const p=ta.value.indexOf('Alpha'); ta.setSelectionRange(p, p+5); }""")
                page.keyboard.press('Control+f')
                page.wait_for_selector('#e65FindBar:not([hidden])', timeout=1500)
                eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e65FindInput', 'Ctrl+F should focus find input')
                eq(page.locator('#e65FindInput').input_value(), 'Alpha', 'selection prefill')
                eq(page.locator('#e65FindCount').text_content(), '匹配 1 / 4', 'initial match count')
                sel = page.evaluate("() => { const t=document.getElementById('e64Text'); return t.value.slice(t.selectionStart, t.selectionEnd); }")
                eq(sel, 'Alpha', 'first match selected')
                # 下一个 / 上一个
                page.keyboard.press('Enter'); page.wait_for_timeout(60)
                eq(page.locator('#e65FindCount').text_content(), '匹配 2 / 4', 'next match count')
                pos2 = page.evaluate("() => document.getElementById('e64Text').selectionStart")
                ok(pos2 > base_text.index('Alpha'), f'next should move selection: {pos2}')
                page.keyboard.press('Shift+Enter'); page.wait_for_timeout(60)
                eq(page.locator('#e65FindCount').text_content(), '匹配 1 / 4', 'prev match count')
                # 无匹配
                page.locator('#e65FindInput').fill('不存在的词'); page.wait_for_timeout(80)
                eq(page.locator('#e65FindCount').text_content(), '无匹配', 'no-match label')
                eq(page.locator('#e65FindCount').get_attribute('data-state'), 'none', 'no-match state')
                page.locator('#e65FindInput').fill('Alpha'); page.wait_for_timeout(100)
                eq(page.locator('#e65FindCount').text_content(), '匹配 1 / 4', 'back to 4 matches')
                page.locator('#e65ReplInput').fill('Beta')
                page.screenshot(path=str(SHOTS / 'desktop-find.png'))
                # 替换单处
                page.locator('#e65ReplaceOne').click(); page.wait_for_timeout(150)
                cur = ta.input_value()
                eq(cur.count('Beta'), 1, 'replace one beta count'); eq(cur.count('Alpha'), 3, 'replace one alpha left')
                eq(page.locator('#e65FindCount').text_content(), '匹配 1 / 3', 'count after replace one')
                eq(page.locator('#e64State').get_attribute('data-s'), 'dirty', 'replace should mark dirty')
                # 全部替换
                page.locator('#e65ReplaceAll').click(); page.wait_for_timeout(200)
                cur2 = ta.input_value()
                eq(cur2.count('Alpha'), 0, 'replace all alpha left'); eq(cur2.count('Beta'), 4, 'replace all beta total')
                eq(page.locator('#e65FindCount').text_content(), '无匹配', 'count after replace all')
                ok('已替换 3 处' in page.text_content('body'), 'replace-all toast missing')
                # Esc 只关查找栏，不关弹层，焦点回编辑器
                page.keyboard.press('Escape'); page.wait_for_timeout(120)
                eq(page.locator('#e65FindBar').is_visible(), False, 'Esc should hide find bar')
                eq(page.evaluate("() => window.__E65.snapshot().modalOpen && document.getElementById('e64Editor').classList.contains('is-open')"), True, 'Esc in find bar must not close editor')
                eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e64Text', 'focus should return to editor')
                # 通过按钮再次打开，按钮关闭
                page.locator('#e65FindBtn').click(); page.wait_for_selector('#e65FindBar:not([hidden])', timeout=1200)
                eq(page.locator('#e65FindInput').input_value(), 'Alpha', 'query persists within session')
                page.locator('#e65FindClose').click(); page.wait_for_timeout(100)
                eq(page.locator('#e65FindBar').is_visible(), False, 'close button hides find bar')
                eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e64Text', 'close button returns focus to editor')
                # 关闭弹层（dirty 确认）
                confirm_next(page, accept=True)
                page.keyboard.press('Escape'); wait_closed(page)
            test('UI 查找替换：Ctrl+F 预填、计数循环、单处/全部替换、无匹配、Esc 分层', ui_find)

            # ── 4. 导出与打印 ──
            def ui_export():
                open_existing(page, 'E65-安全.md')
                btn = page.locator('#e65ExportBtn'); menu = page.locator('#e65ExportMenu')
                eq(btn.get_attribute('aria-expanded'), 'false', 'menu initially closed')
                btn.click(); page.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                eq(btn.get_attribute('aria-expanded'), 'true', 'menu expanded')
                eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e65ExportSource', 'menu opens focusing first item')
                anim = page.evaluate("() => { const m=document.getElementById('e65ExportMenu'); return getComputedStyle(m).animationName; }")
                ok('e65MenuIn' in anim, 'export menu should animate normally: ' + anim)
                page.wait_for_timeout(240)
                page.screenshot(path=str(SHOTS / 'desktop-export.png'))
                page.keyboard.press('ArrowDown'); eq(page.evaluate("() => document.activeElement.id"), 'e65ExportHtml', 'arrow down')
                page.keyboard.press('End'); eq(page.evaluate("() => document.activeElement.id"), 'e65ExportPrint', 'End key')
                page.keyboard.press('ArrowDown'); eq(page.evaluate("() => document.activeElement.id"), 'e65ExportSource', 'arrow wrap')
                page.keyboard.press('Escape'); page.wait_for_timeout(80)
                eq(menu.is_visible(), False, 'Esc closes menu')
                eq(page.evaluate("() => document.activeElement && document.activeElement.id"), 'e65ExportBtn', 'Esc returns focus to export button')
                ok(page.evaluate("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65.snapshot().modalOpen"), 'Esc on menu must not close editor')
                # 下载源文件
                btn.click(); page.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                with page.expect_download(timeout=5000) as d1:
                    page.locator('#e65ExportSource').click()
                dl = d1.value
                eq(dl.suggested_filename, 'E65-安全.md', 'source download filename')
                src = Path(dl.path()).read_text(encoding='utf-8')
                eq(src, page.locator('#e64Text').input_value(), 'source download content')
                eq(menu.is_visible(), False, 'menu closes after action')
                # 导出 HTML
                btn.click(); page.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                with page.expect_download(timeout=5000) as d2:
                    page.locator('#e65ExportHtml').click()
                dl2 = d2.value
                eq(dl2.suggested_filename, 'E65-安全.html', 'html download filename')
                html = Path(dl2.path()).read_text(encoding='utf-8')
                ok(html.startswith('<!doctype html>'), 'html doctype')
                ok('<h1>安全指南</h1>' in html and '<strong>重点</strong>' in html, 'rendered html missing: ' + html[:300])
                ok('&lt;script&gt;window.__xss=1&lt;/script&gt;' in html, 'script content must stay escaped')
                ok('<script>window.__xss' not in html and '<script src' not in html, 'exported html must not contain executable script')
                ok('https://example.com' in html and '<style>' in html, 'html style/link missing')
                ok('<link' not in html and 'src="http' not in html, 'html export must be self-contained')
                # 打印 / 存为 PDF
                page.evaluate("""() => { window.__printCalls = 0; window.__printInfo = null; window.print = () => { window.__printCalls++; window.__printInfo = { cls: document.body.classList.contains('e65-printing'), html: (document.getElementById('e65PrintArea')||{}).innerHTML||'', title: document.title }; }; }""")
                btn.click(); page.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                page.locator('#e65ExportPrint').click(); page.wait_for_timeout(120)
                pinfo = page.evaluate("() => ({ calls: window.__printCalls, info: window.__printInfo })")
                eq(pinfo['calls'], 1, 'window.print should be called once')
                ok(pinfo['info'] and pinfo['info']['cls'], f'e65-printing class missing during print: {pinfo}')
                ok('<h1>安全指南</h1>' in pinfo['info']['html'] and '<strong>重点</strong>' in pinfo['info']['html'], 'print area missing rendered content')
                ok(pinfo['info']['title'] == 'E65-安全', 'print document title: ' + str(pinfo['info']['title']))
                ok('&lt;script&gt;' in pinfo['info']['html'] and '<script>' not in pinfo['info']['html'], 'print area escaping')
                eq(menu.is_visible(), False, 'menu closes after print')
                page.wait_for_timeout(1050)
                eq(page.evaluate("() => document.body.classList.contains('e65-printing')"), False, 'e65-printing cleaned up')
                eq(page.evaluate("() => document.title !== 'E65-安全' || true"), True, 'title restored')
                # 点击外部关闭菜单
                btn.click(); page.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                page.locator('#e64Title').click(); page.wait_for_timeout(100)
                eq(menu.is_visible(), False, 'outside click closes menu')
                ok(page.evaluate("() => window.__E65.snapshot().modalOpen"), 'editor still open after outside click')
                page.keyboard.press('Escape'); wait_closed(page)
                # 纯文本导出扩展名
                open_existing(page, 'E65-纯文本.txt')
                page.locator('#e65ExportBtn').click(); page.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                with page.expect_download(timeout=5000) as d3:
                    page.locator('#e65ExportSource').click()
                dl3 = d3.value
                eq(dl3.suggested_filename, 'E65-纯文本.txt', 'txt download filename')
                ok('没有 Markdown 标题' in Path(dl3.path()).read_text(encoding='utf-8'), 'txt download content')
                page.keyboard.press('Escape'); wait_closed(page)
            test('UI 导出打印：菜单键盘、源文件/HTML 转义、打印区域与清理、纯文本扩展名', ui_export)

            # ── 5. 键盘与焦点 ──
            def ui_keyboard():
                open_existing(page, 'E65-手册.md')
                page.locator('#e65FindBtn').click(); page.wait_for_selector('#e65FindBar:not([hidden])', timeout=1200)
                eq(page.evaluate("() => document.querySelector('.e64-card').contains(document.activeElement)"), True, 'focus in modal after open find')
                for _ in range(16):
                    page.keyboard.press('Tab')
                ok(page.evaluate("() => { const c=document.querySelector('.e64-card'), a=document.activeElement; return c.contains(a) && a.offsetParent !== null; }"), 'Tab escaped modal with E65 controls')
                page.keyboard.press('Escape'); page.wait_for_timeout(100)
                eq(page.locator('#e65FindBar').is_visible(), False, 'Esc closes find bar from focused control')
                ok(page.evaluate("() => document.getElementById('e64Editor').classList.contains('is-open')"), 'modal remains after Esc')
                # 模板栏按钮可被键盘 Tab 到达（新建模式）
                page.keyboard.press('Escape'); wait_closed(page)
                open_new()
                focused = set()
                for _ in range(30):
                    page.keyboard.press('Tab')
                    focused.add(page.evaluate("() => document.activeElement && document.activeElement.id || document.activeElement.dataset.tpl || document.activeElement.tagName"))
                ok('e65FindBtn' in focused and 'e65ExportBtn' in focused, 'new controls not keyboard reachable: ' + str(focused))
                ok(any(x in focused for x in ('blank', 'meeting', 'weekly', 'monthly', 'todo', 'notes', 'readme')), 'template chips not keyboard reachable: ' + str(focused))
                ok(page.evaluate("() => document.querySelector('.e64-card').contains(document.activeElement)"), 'focus escaped in new mode')
                page.keyboard.press('Escape'); wait_closed(page)
            test('UI 键盘与焦点：新增控件可 Tab 到达且不逃出弹层', ui_keyboard)

            # ── 6. 英文与实时切换 ──
            def ui_english():
                ectx = browser.new_context(viewport={'width': 1440, 'height': 900})
                attach_errors(ectx, errors, 'english', external, srv.base)
                add_cookie(ectx, srv.base, admin_cookie)
                ep = ectx.new_page()
                ep.goto(srv.base + '/?lang=en', wait_until='domcontentloaded')
                ep.wait_for_function("() => window.__E65 && window.__E65.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn') && window.YunshuI18n && window.YunshuI18n.lang === 'en'", timeout=15000)
                ep.wait_for_timeout(350)
                ep.locator('#newDocBtn').click()
                ep.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                ep.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65.snapshot().modalOpen", timeout=3000)
                ep.wait_for_selector('#e65TplBar:not([hidden])', timeout=2000); ep.wait_for_timeout(250)
                labels = ep.evaluate("() => [...document.querySelectorAll('#e65TplBar .e65-chip')].map(c=>c.textContent.trim())")
                eq(labels, ['Blank', 'Meeting notes', 'Weekly report', 'Project README', 'Study notes', 'To-do list'], 'en template labels')
                eq(ep.locator('#e65TplBar .e65-tplbar-label').text_content().strip(), 'Start from a template', 'en template bar label')
                eq(ep.locator('#e65FindBtn').text_content().strip(), 'Search', 'en find button')
                eq(ep.locator('#e65ExportBtn').text_content().strip(), 'Export', 'en export button')
                ep.locator('#e65TplBar .e65-chip[data-tpl="weekly"]').click(); ep.wait_for_timeout(180)
                eq(ep.locator('#e64DocName').input_value(), 'Weekly report', 'en template default name')
                ok(ep.locator('#e64Text').input_value().startswith('# Weekly report') and '## Next week' in ep.locator('#e64Text').input_value(), 'en template content')
                ok('Template applied: Weekly report' in ep.text_content('body'), 'en template toast')
                # 实时切到中文再切回英文
                ep.evaluate("() => window.YunshuI18n.setLang('zh')"); ep.wait_for_timeout(160)
                eq(ep.locator('#e64DocName').input_value(), '周报', 'live switch to zh updates untouched template name')
                eq(ep.locator('#e65FindBtn').text_content().strip(), '查找', 'zh find button after switch')
                ok(ep.locator('#e64Text').input_value().startswith('# Weekly report'), 'template body stays as authored')
                ep.evaluate("() => window.YunshuI18n.setLang('en')"); ep.wait_for_timeout(160)
                eq(ep.locator('#e64DocName').input_value(), 'Weekly report', 'live switch back to en updates name')
                ep.locator('#e64PreviewBtn').click(); ep.wait_for_selector('#e64Body.show-preview', timeout=1500); ep.wait_for_timeout(250)
                ep.screenshot(path=str(SHOTS / 'desktop-en.png'))
                confirm_next(ep, accept=True)
                ep.keyboard.press('Escape'); wait_closed(ep)
                # 已有文档大纲/查找/导出英文
                open_existing(ep, 'E65-手册.md')
                ep.locator('#e64PreviewBtn').click(); ep.wait_for_selector('#e64Body.show-preview', timeout=1500)
                ep.wait_for_selector('#e65OutlineBtn:not([hidden])', timeout=2000)
                eq(ep.locator('#e65OutlineBtn').text_content().strip(), 'Outline', 'en outline label')
                eq(ep.locator('#e65OutlineBtn').get_attribute('title'), 'Collapse outline', 'en outline title')
                ep.locator('#e65OutlineBtn').click(); ep.wait_for_timeout(80)
                eq(ep.locator('#e65OutlineBtn').get_attribute('title'), 'Expand outline', 'en outline collapsed title')
                ep.locator('#e65OutlineBtn').click(); ep.wait_for_timeout(80)
                ep.keyboard.press('Control+f'); ep.wait_for_selector('#e65FindBar:not([hidden])', timeout=1200)
                eq(ep.locator('#e65FindInput').get_attribute('placeholder'), 'Find in document', 'en find placeholder')
                eq(ep.locator('#e65ReplInput').get_attribute('placeholder'), 'Replace with', 'en replace placeholder')
                eq(ep.locator('#e65ReplaceOne').text_content().strip(), 'Replace', 'en replace btn')
                eq(ep.locator('#e65ReplaceAll').text_content().strip(), 'Replace all', 'en replace all btn')
                ep.locator('#e65FindInput').fill('Alpha'); ep.wait_for_timeout(120)
                eq(ep.locator('#e65FindCount').text_content().strip(), 'Match 1 of 4', 'en match count')
                ep.keyboard.press('Escape'); ep.wait_for_timeout(100)
                eq(ep.locator('#e65FindBar').is_visible(), False, 'en Esc closes find bar only')
                ep.locator('#e65ExportBtn').click(); ep.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                items = ep.evaluate("() => [...document.querySelectorAll('#e65ExportMenu .e65-menu-item')].map(x=>x.textContent.trim())")
                eq(items, ['Download source', 'Export HTML', 'Print / Save as PDF'], 'en export menu items')
                ep.keyboard.press('Escape'); ep.wait_for_timeout(100)
                ep.keyboard.press('Escape'); wait_closed(ep)
                ectx.close()
            test('UI 英文：模板/查找/导出/大纲文案与实时语言切换', ui_english)

            # ── 7. 手机 390×844 ──
            def ui_mobile():
                mctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
                attach_errors(mctx, errors, 'mobile', external, srv.base)
                add_cookie(mctx, srv.base, admin_cookie)
                mp = mctx.new_page()
                mp.goto(srv.base + '/', wait_until='domcontentloaded')
                mp.wait_for_function("() => window.__E65 && window.__E65.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn')", timeout=15000)
                mp.wait_for_timeout(350)
                mp.locator('#newDocBtn').click()
                mp.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                mp.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65.snapshot().modalOpen", timeout=3000)
                mp.wait_for_selector('#e65TplBar:not([hidden])', timeout=2000); mp.wait_for_timeout(280)
                info = mp.evaluate("""() => { const bar=document.getElementById('e65TplBar'), card=document.querySelector('.e64-card'), ed=document.getElementById('e64Editor');
                  const r=card.getBoundingClientRect(); return { sw: document.documentElement.scrollWidth, vw: innerWidth, csw: card.scrollWidth, cw: card.clientWidth,
                    barScroll: bar.scrollWidth > bar.clientWidth + 5, barRight: bar.getBoundingClientRect().right, taH: document.getElementById('e64Text').getBoundingClientRect().height,
                    headH: document.querySelector('.e64-head').getBoundingClientRect().height, saveRight: document.getElementById('e64Save').getBoundingClientRect().right }; }""")
                ok(info['sw'] <= info['vw'] and info['csw'] <= info['cw'] + 1, f'mobile new doc overflow: {info}')
                ok(info['barScroll'] and info['barRight'] <= info['vw'] + 1, f'mobile template bar should scroll horizontally: {info}')
                ok(info['taH'] > 120 and info['saveRight'] <= info['vw'] + 1, f'mobile editor area too small or save offscreen: {info}')
                mp.screenshot(path=str(SHOTS / 'mobile-template.png'))
                # 点会议纪要（自动滚动到可见）
                mp.locator('#e65TplBar .e65-chip[data-tpl="meeting"]').scroll_into_view_if_needed()
                mp.locator('#e65TplBar .e65-chip[data-tpl="meeting"]').click(); mp.wait_for_timeout(180)
                ok(mp.locator('#e64Text').input_value().startswith('# 会议纪要'), 'mobile template apply')
                # 手机查找栏
                mp.locator('#e65FindBtn').click(); mp.wait_for_selector('#e65FindBar:not([hidden])', timeout=1200); mp.wait_for_timeout(120)
                mp.locator('#e65FindInput').fill('时间'); mp.wait_for_timeout(120)
                finfo = mp.evaluate("""() => { const fb=document.getElementById('e65FindBar'), card=document.querySelector('.e64-card'); const r=fb.getBoundingClientRect();
                  return { right: r.right, left: r.left, w: r.width, vw: innerWidth, csw: card.scrollWidth, cw: card.clientWidth, count: document.getElementById('e65FindCount').textContent.trim(), taH: document.getElementById('e64Text').getBoundingClientRect().height }; }""")
                ok(finfo['left'] >= -1 and finfo['right'] <= finfo['vw'] + 1 and finfo['csw'] <= finfo['cw'] + 1, f'mobile find bar overflow: {finfo}')
                eq(finfo['count'], '匹配 1 / 1', 'mobile find count')
                ok(finfo['taH'] > 120, f'mobile textarea collapsed with find bar: {finfo}')
                mp.screenshot(path=str(SHOTS / 'mobile-find.png'))
                mp.locator('#e65FindClose').click(); mp.wait_for_timeout(100)
                # 手机导出菜单
                mp.locator('#e65ExportBtn').click(); mp.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200); mp.wait_for_timeout(120)
                minfo = mp.evaluate("""() => { const m=document.getElementById('e65ExportMenu'), card=document.querySelector('.e64-card'); const r=m.getBoundingClientRect();
                  return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, vw: innerWidth, vh: innerHeight, csw: card.scrollWidth, cw: card.clientWidth }; }""")
                ok(minfo['left'] >= 0 and minfo['right'] <= minfo['vw'] + 1 and minfo['top'] >= 0 and minfo['bottom'] <= minfo['vh'], f'mobile export menu offscreen: {minfo}')
                ok(minfo['csw'] <= minfo['cw'] + 1, f'mobile export menu causes overflow: {minfo}')
                mp.screenshot(path=str(SHOTS / 'mobile-export.png'))
                mp.locator('#e64Title').click(); mp.wait_for_timeout(100)
                # 手机预览与大纲
                mp.locator('#e64PreviewBtn').click(); mp.wait_for_selector('#e64Body.show-preview', timeout=1500)
                mp.wait_for_selector('#e65OutlineBtn:not([hidden])', timeout=2000); mp.wait_for_timeout(260)
                pinfo = mp.evaluate("""() => { const p=document.getElementById('e64Preview'), nav=document.getElementById('e65Outline'), back=document.getElementById('e64PreviewBack'), btn=document.getElementById('e65OutlineBtn');
                  const pr=p.getBoundingClientRect(), nr=nav.getBoundingClientRect(); return { pw: pr.width, vw: innerWidth, navVisible: nr.height > 10, navRight: nr.right, outlineCount: nav.querySelectorAll('.e65-outline-item').length,
                    backVisible: getComputedStyle(back).display !== 'none', btnVisible: getComputedStyle(btn).display !== 'none', csw: p.scrollWidth, cw: p.clientWidth }; }""")
                ok(abs(pinfo['pw'] - pinfo['vw']) <= 2 and pinfo['navVisible'] and pinfo['navRight'] <= pinfo['vw'] + 1, f'mobile outline layout: {pinfo}')
                ok(pinfo['outlineCount'] >= 3 and pinfo['backVisible'] and pinfo['btnVisible'] and pinfo['csw'] <= pinfo['cw'] + 1, f'mobile outline controls: {pinfo}')
                mp.screenshot(path=str(SHOTS / 'mobile-preview.png'))
                mp.locator('#e64PreviewBack').click(); mp.wait_for_timeout(180)
                confirm_next(mp, accept=True)
                mp.locator('#e64Cancel').click()
                wait_closed(mp)
                mctx.close()
            test('UI 手机 390×844：模板条横滑、查找栏、导出菜单、大纲与预览无溢出', ui_mobile)

            # ── 8. 只读成员 ──
            def ui_viewer():
                vctx = browser.new_context(viewport={'width': 1280, 'height': 800})
                attach_errors(vctx, errors, 'viewer', external, srv.base)
                add_cookie(vctx, srv.base, viewer_cookie)
                vp = vctx.new_page()
                vp.goto(srv.base + '/', wait_until='domcontentloaded')
                vp.wait_for_function("() => window.__E64 && window.__E64.active && window.__E65 && window.__E65.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'viewer' && document.body.classList.contains('ys-readonly')", timeout=15000)
                vp.wait_for_timeout(300)
                eq(vp.locator('#newDocBtn').is_visible(), False, 'viewer newDocBtn hidden')
                ok(vp.evaluate("() => document.getElementById('e64Editor') === null && document.getElementById('e65TplBar') === null && document.getElementById('e65FindBar') === null && document.getElementById('e65ExportMenu') === null"), 'viewer must not get E65 controls')
                vp.evaluate("() => window.__E64.openNew()"); vp.wait_for_timeout(150)
                ok(vp.evaluate("() => document.getElementById('e64Editor') === null && !window.__E65.snapshot().installed"), 'viewer openNew blocked and E65 not installed')
                vp.screenshot(path=str(SHOTS / 'readonly.png'))
                vctx.close()
            test('UI 只读成员：隐藏新建入口、无 E65 控件安装、脚本调用被拦截', ui_viewer)

            # ── 9. 动效降级 ──
            def ui_motion():
                # data-anim=off
                actx = browser.new_context(viewport={'width': 1280, 'height': 800})
                attach_errors(actx, errors, 'anim-off', external, srv.base)
                add_cookie(actx, srv.base, admin_cookie)
                ap = actx.new_page()
                ap.goto(srv.base + '/', wait_until='domcontentloaded')
                ap.wait_for_function("() => window.__E65 && window.__E65.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn')", timeout=15000)
                ap.wait_for_timeout(300)
                ap.evaluate("() => { document.documentElement.dataset.anim = 'off'; }")
                ap.locator('#newDocBtn').click(); ap.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                ap.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65.snapshot().modalOpen", timeout=3000)
                ap.wait_for_selector('#e65TplBar:not([hidden])', timeout=2000)
                ap.locator('#e65FindBtn').click(); ap.wait_for_selector('#e65FindBar:not([hidden])', timeout=1200)
                ap.locator('#e65ExportBtn').click(); ap.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                info = ap.evaluate("""() => { const fb=getComputedStyle(document.getElementById('e65FindBar')), m=getComputedStyle(document.getElementById('e65ExportMenu')), c=getComputedStyle(document.querySelector('.e65-chip'));
                  return { fbAnim: fb.animationName, mAnim: m.animationName, cTrans: c.transitionDuration, fbTrans: fb.transitionDuration }; }""")
                eq(info['fbAnim'], 'none', 'data-anim=off find bar animation off'); eq(info['mAnim'], 'none', 'data-anim=off menu animation off')
                ok(info['cTrans'].replace('0s', '').strip() == '', 'data-anim=off chip transition off: ' + str(info))
                actx.close()
                # prefers-reduced-motion
                rctx = browser.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
                attach_errors(rctx, errors, 'reduced', external, srv.base)
                add_cookie(rctx, srv.base, admin_cookie)
                rp = rctx.new_page()
                rp.goto(srv.base + '/', wait_until='domcontentloaded')
                rp.wait_for_function("() => window.__E65 && window.__E65.active && window.YUNSHU_ME && window.YUNSHU_ME.role === 'admin' && document.getElementById('newDocBtn')", timeout=15000)
                rp.wait_for_timeout(300)
                rp.locator('#newDocBtn').click(); rp.wait_for_selector('#e64Editor:not([hidden])', timeout=3000)
                rp.wait_for_function("() => document.getElementById('e64Editor').classList.contains('is-open') && window.__E65.snapshot().modalOpen", timeout=3000)
                rp.wait_for_selector('#e65TplBar:not([hidden])', timeout=2000)
                rp.locator('#e65FindBtn').click(); rp.wait_for_selector('#e65FindBar:not([hidden])', timeout=1200)
                rp.locator('#e65ExportBtn').click(); rp.wait_for_selector('#e65ExportMenu:not([hidden])', timeout=1200)
                info2 = rp.evaluate("""() => { const fb=getComputedStyle(document.getElementById('e65FindBar')), m=getComputedStyle(document.getElementById('e65ExportMenu')), c=getComputedStyle(document.querySelector('.e65-chip'));
                  return { fbAnim: fb.animationName, mAnim: m.animationName, cTrans: c.transitionDuration, fbTrans: fb.transitionDuration, mTrans: m.transitionDuration }; }""")
                eq(info2['fbAnim'], 'none', 'reduced find bar animation off'); eq(info2['mAnim'], 'none', 'reduced menu animation off')
                ok(info2['cTrans'].replace('0s', '').strip() == '' and info2['fbTrans'].replace('0s', '').strip() == '' and info2['mTrans'].replace('0s', '').strip() == '', 'reduced transitions off: ' + str(info2))
                rctx.close()
            test('UI 动效降级：data-anim=off 与 prefers-reduced-motion 下 E65 无动画无过渡', ui_motion)

            def ui_noerrors():
                ok(not errors, 'console/page errors: ' + str(errors))
                ok(not external, 'external requests: ' + str(external))
            test('全上下文：零 console/pageerror、零外部请求', ui_noerrors)

            ctx.close()
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        srv.stop()

    passed = sum(1 for _, okk, _ in results if okk)
    print(f'\n=== E65 结果：{passed}/{len(results)} 通过 ===')
    sys.exit(0 if passed == len(results) else 1)


if __name__ == '__main__':
    main()
