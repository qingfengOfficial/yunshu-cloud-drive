#!/usr/bin/env python3
"""E159 排版与交互验收：跨皮肤侧栏分组 / 悬停与选中 / Escape 关闭抽屉 / 演示模式网络错误降级。"""
import subprocess, sys, time, socket
from pathlib import Path
from playwright.sync_api import sync_playwright

CHROMIUM = '/usr/local/bin/chromium'
ROOT = str(Path(__file__).resolve().parent.parent)
s = socket.socket(); s.bind(('127.0.0.1', 0)); PORT = s.getsockname()[1]; s.close()
BASE = f'http://127.0.0.1:{PORT}'

def start_server():
    p = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '--bind', '127.0.0.1'], cwd=ROOT,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        try:
            with socket.create_connection(('127.0.0.1', PORT), timeout=.2): return p
        except OSError: time.sleep(.1)
    raise RuntimeError('server start failed')

def main():
    srv = start_server()
    fails = []
    checks = 0
    def ok(cond, name):
        nonlocal checks
        checks += 1
        print(('  ✓ ' if cond else '  ✗ ') + name)
        if not cond: fails.append(name)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            # 1. 四皮肤桌面侧栏：标签不换行、行高统一、无横向溢出
            pg = b.new_page(viewport={'width': 1440, 'height': 900})
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.goto(BASE + '/?demo=1', wait_until='load'); pg.wait_for_timeout(700)
            for skin in ['paper', 'fluent', 'glass', 'brutal']:
                pg.evaluate("(t) => setThemePref(t, {toast:false})", skin); pg.wait_for_timeout(350)
                info = pg.evaluate("""() => [...document.querySelectorAll('#sidebar .ys-nav-grid .nav-item')].map(e => {
                    const r = e.getBoundingClientRect(); const sp = [...e.children].find(c => c.tagName === 'SPAN');
                    return { id: e.id || e.dataset.view, h: r.height, sh: sp ? sp.getBoundingClientRect().height : 0, sw: e.scrollWidth, cw: e.clientWidth };
                })""")
                ok(info and all(x['sh'] <= 22 for x in info), f'{skin} 桌面分组侧栏标签单行不换行')
                ok(all(abs(x['h'] - 36) < 1 for x in info), f'{skin} 桌面分组项统一 36px')
                ok(pg.evaluate("document.documentElement.scrollWidth - innerWidth") == 0, f'{skin} 桌面无横向溢出')
            pg.evaluate("setThemePref('paper', {toast:false})"); pg.wait_for_timeout(350)

            # 2. 悬停 vs 选中
            pg.locator('#list .row').nth(1).locator('.checkbox').click(); pg.wait_for_timeout(250)
            pg.locator('#list .row').nth(3).hover(); pg.wait_for_timeout(250)
            st = pg.evaluate("""() => { const rows = [...document.querySelectorAll('#list .row')];
                const sel = rows[1], hov = rows[3];
                return { selColor: getComputedStyle(sel.querySelector('.fname')).color,
                         hovColor: getComputedStyle(hov.querySelector('.fname')).color,
                         ink: getComputedStyle(hov).getPropertyValue('--ink'),
                         hovBefore: getComputedStyle(hov, '::before').opacity,
                         selBar: getComputedStyle(sel, '::after').width }; }""")
            ok(st['selColor'] != st['hovColor'], '悬停与选中的文件名颜色不同')
            ok(st['hovBefore'] == '0', '悬停行不再画左侧装饰线')
            ok(pg.locator('#selectionBar [data-act="clear"]').count() >= 1, '仍保持 1 项选中')
            pg.locator('#selectionBar [data-act="clear"]').click(); pg.wait_for_timeout(200)

            # 3. Escape 逐层关闭抽屉（帮助 / 移动 / 分享设置）
            for opener, name in [
                (lambda: pg.locator('#helpBtn').click(), '帮助与设置'),
            ]:
                opener(); pg.wait_for_timeout(450)
                ok(pg.evaluate("document.querySelector('#content').classList.contains('with-drawer')"), f'{name} 已打开')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
                ok(not pg.evaluate("document.querySelector('#content').classList.contains('with-drawer')"), f'{name} Esc 关闭')
            pg.locator('#list .row').first.click(); pg.wait_for_timeout(400)
            pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
            pg.locator('#list .row').first.click(button='right'); pg.wait_for_timeout(250)
            pg.locator('#ctx button', has_text='发送到').count()
            pg.locator('#ctx button', has_text='分享设置').click(); pg.wait_for_timeout(500)
            ok(pg.evaluate("state.drawerMode") == 'share', '分享设置抽屉打开')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(350)
            ok(not pg.evaluate("document.querySelector('#content').classList.contains('with-drawer')"), '分享设置 Esc 关闭')
            pg.locator('#list .row').first.click(button='right'); pg.wait_for_timeout(250)
            if pg.locator('#ctx button', has_text='移动到').count():
                pg.locator('#ctx button', has_text='移动到').click(); pg.wait_for_timeout(450)
                ok(pg.evaluate("state.drawerMode") == 'move', '移动抽屉打开')
                pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
                ok(not pg.evaluate("document.querySelector('#content').classList.contains('with-drawer')"), '移动 Esc 关闭')
            ok(not errs, f'桌面交互过程 0 pageerror ({errs[:1]})')
            pg.close()

            # 4. 手机侧栏四皮肤：44px 触控高度、标签不换行、无横向溢出
            for skin in ['paper', 'fluent', 'glass', 'brutal']:
                pg = b.new_page(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
                pg.goto(BASE + '/?demo=1', wait_until='load'); pg.wait_for_timeout(600)
                pg.evaluate("(t) => setThemePref(t, {toast:false})", skin); pg.wait_for_timeout(350)
                pg.locator('#menuBtn').click(); pg.wait_for_timeout(450)
                info = pg.evaluate("""() => [...document.querySelectorAll('#sidebar .ys-nav-grid .nav-item')].map(e => {
                    const r = e.getBoundingClientRect(); const sp = [...e.children].find(c => c.tagName === 'SPAN');
                    return { h: r.height, sh: sp ? sp.getBoundingClientRect().height : 0 };
                })""")
                ok(info and all(abs(x['h'] - 44) < 1 for x in info), f'{skin} 手机分组导航 44px 触控')
                ok(all(x['sh'] <= 22 for x in info), f'{skin} 手机分组标签单行')
                ok(pg.evaluate("document.documentElement.scrollWidth - innerWidth") == 0, f'{skin} 手机无横向溢出')
                pg.close()

            # 5. 演示模式：所有服务端面板不再出现原始报错；存储助手/流转账为空态；toast 友好化
            for i in ['e70TeamNav', 'e80HubNav', 'e81ApprovalNav', 'e82TrashNav', 'e84NotifNav', 'activityNavBtn', 'e130McpNav', 'e75RemoteNav', 'e79CollectNav', 'e72AiNav']:
                pg = b.new_page(viewport={'width': 1440, 'height': 900})
                pg.goto(BASE + '/?demo=1', wait_until='load'); pg.wait_for_timeout(450)
                pg.locator('#' + i).first.click(force=True); pg.wait_for_timeout(600)
                raw = pg.evaluate("document.body.innerText.includes('演示模式已隔离网络请求')")
                ok(not raw, f'{i} 演示模式无原始网络报错')
                if i == 'activityNavBtn':
                    ok(pg.evaluate("document.querySelector('#e49EmptyTitle').textContent === '演示模式不记录流转账' && !document.querySelector('#e49Empty').hidden"), '流转账显示演示空态')
                else:
                    ok(pg.evaluate("!![...document.querySelectorAll('.ys-demo-raw')].find(e => e.offsetParent !== null)"), f'{i} 显示中性演示说明')
                pg.close()

            pg = b.new_page(viewport={'width': 1440, 'height': 900})
            pg.goto(BASE + '/?demo=1', wait_until='load'); pg.wait_for_timeout(500)
            pg.locator('.storage .storage-head').click(); pg.wait_for_timeout(600)
            ok(pg.evaluate("document.querySelector('#e62StBody').innerText.includes('演示模式未连接存储服务') && !document.querySelector('#e62StBody').innerText.includes('演示模式已隔离网络请求')"), '存储清理助手演示空态')
            pg.keyboard.press('Escape'); pg.wait_for_timeout(300)
            pg.evaluate("toast('操作失败：演示模式已隔离网络请求')"); pg.wait_for_timeout(250)
            ok('演示模式 · 未连接服务器' in pg.locator('.toast').inner_text(), '演示模式 toast 错误友好化')
            pg.close()
            b.close()
    finally:
        srv.terminate()
    print(f'\nE159 结果：{checks - len(fails)}/{checks} 通过')
    if fails:
        print('FAILED:', fails); sys.exit(1)

if __name__ == '__main__':
    main()
