#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E129：WorkBuddy 托管域名入口 ?sharecode= 必须保留在分享链接中，并在同源后续复用。"""
import importlib.util, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)

def main():
    from playwright.sync_api import sync_playwright
    results = []
    def check(name, fn):
        try:
            fn(); results.append((name, True, '')); print('✓ ' + name)
        except Exception as e:
            results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + e); raise
    srv = e80.Server(prefix='e129wb', extra_cfg={'quotaGB': 0.05}); srv.start(); browser = None
    try:
        admin = e80.login_cookie(srv, {'user': 'admin', 'token': srv.token})
        fid = e80.upload_bytes(srv, 'e129-workbuddy.txt', b'e129 workbuddy share payload\n' * 20, cookie=admin)
        SC = 'E129WBCODE'
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=e80.CHROMIUM, headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, permissions=['clipboard-read', 'clipboard-write'])
            e80.add_cookie(ctx, srv.base, admin)
            p = ctx.new_page(); errs = []
            p.on('pageerror', lambda e: errs.append(str(e)))
            state = {}

            def t_store():
                p.goto(srv.base + '/?sharecode=' + SC, wait_until='domcontentloaded')
                p.wait_for_function("() => window.YUNSHU_ME", timeout=20000)
                e80.eq(p.evaluate("() => localStorage.getItem('yunshu.sharecode')"), SC, '入口 sharecode 应被记住')
                e80.eq(p.evaluate("(sc) => ysShareCodeParam() === sc", SC), True, 'ysShareCodeParam 复用入口值')
                e80.eq(p.evaluate("() => ysIsWorkBuddyHost('a86eae4721527407d.app.workbuddy.host') && ysIsWorkBuddyHost('app.workbuddy.host')"), True, '识别 WorkBuddy 托管域名')
                e80.eq(p.evaluate("() => ysIsWorkBuddyHost('127.0.0.1') || ysIsWorkBuddyHost('app.workbuddy.host.evil.com') || ysIsWorkBuddyHost('fakeapp.workbuddy.host')"), False, '不误判其他域名')
                e80.eq(p.evaluate("() => ysWorkBuddyNeedsSharecode() || ysShareCopyWarn()"), '', '非 WorkBuddy 或已带 sharecode 时无警告')
                e80.ok('ysShareCopyWarn' in (ROOT / 'index.html').read_text(encoding='utf-8'), 'WorkBuddy 缺 sharecode 时有提示文案')
            check('E129-1 入口 URL 的 sharecode 会记住', t_store)

            def t_e12_keep():
                p.evaluate("(fid) => { state.detail=fid; state.shareIds=[fid]; state.drawerMode='share'; renderDrawer(); }", fid)
                p.wait_for_function("() => { const i=document.getElementById('shareLink'); return i && /\\/\\?share=[a-f0-9]+&sharecode=E129WBCODE$/.test(i.value); }", timeout=8000)
                link = p.locator('#shareLink').input_value(); state['link'] = link
                e80.ok('?share=' in link and '&sharecode=' + SC in link, f'分享面板链接保留 sharecode: {link}')
                p.locator('#drawerPanel button[data-p="copy"]').first.click()
                p.wait_for_function("(link) => navigator.clipboard.readText().then(v => v === link)", arg=link, timeout=5000)
                # 在不带 share 参数的匿名新 context 打开，仍能进入提取码页并看到文件
                actx = browser.new_context(viewport={'width': 1280, 'height': 800})
                pg = actx.new_page(); pg.goto(link, wait_until='domcontentloaded')
                pg.wait_for_selector('#e12Share .e12-gate', timeout=15000)
                e80.eq(pg.locator('#e12Share .e12-title').inner_text(), '这份档案需要提取码', '分享页提取码页')
                pg.fill('#e12Code', 'K7QM'); pg.click('#e12CodeGo')
                pg.wait_for_selector('#e12Share .e12-row', timeout=15000)
                e80.ok('e129-workbuddy.txt' in pg.locator('#e12Share').inner_text(), '输入提取码后看到文件')
                actx.close()
            check('E129-2 分享面板链接与复制内容保留 sharecode 且可打开', t_e12_keep)

            def t_reuse_after_reload():
                p.goto(srv.base + '/', wait_until='domcontentloaded')  # 不再带 sharecode，仅靠同源存储
                p.wait_for_function("() => window.YUNSHU_ME", timeout=20000)
                e80.eq(p.evaluate("() => ysShareUrl('abcd1234')"), srv.base + '/?share=abcd1234&sharecode=' + SC, '同源后续分享链接继续复用 sharecode')
            check('E129-3 后续不带 sharecode 进入仍复用已记住的值', t_reuse_after_reload)

            def t_e61_e80_links():
                p.evaluate("(fid) => { try{ closeDrawer && closeDrawer(); }catch(_){} openDetail(fid); }", fid)
                p.wait_for_selector('#e61ShareList .e61-share-item', timeout=12000)
                txt = p.locator('#e61ShareList .e61-share-item .ln').first.inner_text()
                e80.ok('&sharecode=' + SC in txt, f'E61 详情分享链接含 sharecode: {txt}')
                p.evaluate("() => { try{ closeDetail && closeDetail(); }catch(_){} }")
                p.wait_for_function("() => window.__E80 && typeof window.__E80.open === 'function'", timeout=15000)
                p.evaluate("() => window.__E80.open({ tab:'shares' })")
                p.wait_for_selector('#e80Hub:not([hidden])', timeout=8000)
                p.wait_for_function("() => document.querySelectorAll('#e80HubList .e80-card').length >= 1", timeout=12000)
                card = p.locator('#e80HubList .e80-card').first
                shown = card.locator('.e80-link').inner_text()
                e80.ok('&sharecode=' + SC in shown, f'E80 管理中心展示链接含 sharecode: {shown}')
                card.locator('[data-e80-act="copy"]').click()
                p.wait_for_timeout(250)
                clip = p.evaluate("() => navigator.clipboard.readText()")
                e80.ok('&sharecode=' + SC in clip and clip.startswith(srv.base + '/?share='), f'E80 复制链接保留 sharecode: {clip}')
            check('E129-4 文件详情与分享管理中心链接均保留 sharecode', t_e61_e80_links)

            def t_no_old_builders():
                src = (ROOT / 'index.html').read_text(encoding='utf-8')
                banned = ["location.origin + '/?share='", "(E10.base || location.origin).replace(/\\/+$/, '') + '/?share='"]
                for b in banned:
                    e80.ok(b not in src, f'不应残留旧分享链接拼接: {b}')
            check('E129-5 旧分享 URL 拼接点已全部统一到 ysShareUrl', t_no_old_builders)

            e80.ok(errs == [], f'页面脚本错误: {errs[:3]}')
    finally:
        try:
            if browser: browser.close()
        except Exception: pass
        srv.stop()
    bad = [r for r in results if not r[1]]
    print(f'\n{len(results) - len(bad)}/{len(results)} passed')
    if bad: sys.exit(1)

if __name__ == '__main__':
    main()
