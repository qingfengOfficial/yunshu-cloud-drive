#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E160 离线探活修复验收：慢 /health 不误判离线；失败后自动重连恢复；重连按钮即时探活且不刷新页面。"""
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
results = []

def ok(c, m=''):
    if not c: raise AssertionError(m or 'assertion failed')
def test(n, fn):
    try:
        fn(); results.append((n, True, '')); print('✓ ' + n)
    except Exception as e:
        results.append((n, False, str(e))); print('✗ ' + n + ' :: ' + str(e)); import traceback; traceback.print_exc(limit=5)

def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='.tmp-e160-', dir=str(ROOT)))
        self.port = free_port(); self.base = f'http://127.0.0.1:{self.port}'
        self.token = 'e160-' + uuid.uuid4().hex
        self.data = self.tmp / 'data'; self.cfg = self.tmp / 'config.json'; self.proc = None
    def start(self):
        cfg = {'port': self.port, 'host': '127.0.0.1', 'accessMode': 'account', 'dataDir': str(self.data),
               'token': self.token, 'serveStatic': True, 'injectToken': False, 'quotaGB': 1,
               'maxFileGB': 0.1, 'zipLimitGB': 0.2, 'downloadCacheGB': 0.5, 'versionMaxCount': 2,
               'trashRetentionDays': 30, 'searchIndexMaxBytes': 512 * 1024, 'activityMaxEntries': 160}
        self.cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        env = dict(os.environ); env.update({'PORT': str(self.port), 'HOST': '127.0.0.1',
            'YUNSHU_CONFIG': str(self.cfg), 'YUNSHU_TOKEN': self.token, 'DATA_DIR': str(self.data)})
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
        shutil.rmtree(self.tmp, ignore_errors=True)

def main():
    from playwright.sync_api import sync_playwright
    srv = Server(); srv.start(); errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])

            def new_page():
                ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, service_workers='block')
                page = ctx.new_page()
                page.on('pageerror', lambda e: errors.append(f'pageerror:{e}'))
                return ctx, page

            # 1) 首次 /health 延迟 2.6s（超过旧 1.8s 超时）仍应判定在线，不出现离线条
            ctx, page = new_page()
            slow = {'n': 0}
            def slow_health(route):
                slow['n'] += 1
                time.sleep(2.6)
                route.continue_()
            page.route('**/health', slow_health)

            def slow_first_load():
                page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E69 && window.__E69.state().probing === false && window.__E69.state().attempts === 0 && window.__E69.state().offline === false", timeout=15000)
                page.wait_for_timeout(600)
                st = page.evaluate("() => window.__E69.state()")
                ok(slow['n'] >= 1, '未触发 /health 路由')
                ok(st['offline'] is False and st['barOn'] is False, f'慢网不应判离线 {st}')
            test('首次 /health 延迟 2.6s：不误判离线、不显示离线条', slow_first_load)
            ctx.close()

            # 2) /health 连续失败后显示离线条，恢复成功后自动收起（无需刷新）
            ctx, page = new_page()
            fail = {'on': True}
            def flaky_health(route):
                if fail['on']:
                    route.fulfill(status=503, content_type='application/json', body='{"ok":false}')
                else:
                    route.continue_()
            page.route('**/health', flaky_health)

            def auto_recover():
                page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E69 && window.__E69.state().offline === true && window.__E69.state().barOn === true", timeout=10000)
                st = page.evaluate("() => window.__E69.state()")
                ok('当前离线' in st['text'], f'离线条文案异常 {st["text"]}')
                fail['on'] = False
                page.wait_for_function("() => window.__E69.state().offline === false && window.__E69.state().barOn === false", timeout=15000)
                st = page.evaluate("() => window.__E69.state()")
                ok(st['offline'] is False and st['barOn'] is False and st['attempts'] == 0, f'自动恢复失败 {st}')
            test('探活失败后自动重试：服务恢复后离线条自动收起', auto_recover)

            # 3) 离线状态下点“重新连接”：立即探活恢复，不刷新页面
            ctx.close()
            ctx, page = new_page()
            fail2 = {'on': True}
            def flaky_health2(route):
                if fail2['on']:
                    route.fulfill(status=503, content_type='application/json', body='{"ok":false}')
                else:
                    route.continue_()
            page.route('**/health', flaky_health2)

            def manual_retry():
                page.goto(srv.base + '/', wait_until='domcontentloaded')
                page.wait_for_function("() => window.__E69 && window.__E69.state().offline === true && window.__E69.state().barOn === true", timeout=10000)
                page.evaluate("() => { window.__e160marker = 1; }")
                fail2['on'] = False
                t0 = time.time()
                page.evaluate("() => document.querySelector('#e69Retry').click()")
                page.wait_for_function("() => window.__E69.state().offline === false && window.__E69.state().probing === false", timeout=5000)
                ok(time.time() - t0 < 4.0, '重连按钮未即时探活')
                ok(page.evaluate("() => window.__e160marker === 1"), '重连按钮刷新了页面')
                page.wait_for_function("() => window.__E69.state().barOn === false", timeout=6000)
            test('“重新连接”按钮：即时探活恢复且不刷新页面', manual_retry)
            ctx.close()
            browser.close()
        ok(not errors, '页面错误: ' + ' | '.join(errors[:5]))
    finally:
        srv.stop()
    passed = sum(1 for _, k, _ in results if k)
    print(f'\nE160 result: {passed}/{len(results)} passed')
    sys.exit(0 if passed == len(results) else 1)

if __name__ == '__main__': main()
