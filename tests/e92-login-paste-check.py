#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E92 登录输入长按粘贴修复验收：移动端登录门禁不拦截 input 原生 contextmenu/paste，文件区右键菜单不受影响。"""
import importlib.util, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = '/usr/local/bin/chromium'
_spec = importlib.util.spec_from_file_location('e57_login_helpers', ROOT / 'tests' / 'e57-account-motion-check.py')
_e57 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_e57)
Server = _e57.LocalServer

def main():
    from playwright.sync_api import sync_playwright
    srv = Server('e92login')
    errors = []
    try:
        srv.start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=CHROMIUM, headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True,
                permissions=['clipboard-read','clipboard-write'])
            pg = ctx.new_page()
            pg.on('console', lambda m: errors.append('console:' + m.text) if m.type == 'error' and '401 (Unauthorized)' not in m.text else None)
            pg.on('pageerror', lambda e: errors.append('pageerror:' + str(e)))
            pg.goto(srv.base + '/', wait_until='domcontentloaded')
            pg.wait_for_selector('#e17Gate #e17Email', timeout=8000)

            # 1) 输入框样式允许文本选择；长按 contextmenu 不被全局处理器 preventDefault
            res = pg.evaluate("""() => {
              const out = {};
              for (const id of ['e17Email','e17Pass']) {
                const el = document.getElementById(id);
                const cs = getComputedStyle(el);
                const ev = new MouseEvent('contextmenu', {bubbles:true, cancelable:true});
                el.dispatchEvent(ev);
                out[id] = {userSelect: cs.userSelect || cs.webkitUserSelect, prevented: ev.defaultPrevented};
              }
              const blank = document.querySelector('#e17Gate .e57-pane') || document.getElementById('e17Gate');
              const ev2 = new MouseEvent('contextmenu', {bubbles:true, cancelable:true});
              blank.dispatchEvent(ev2);
              out.blankPrevented = ev2.defaultPrevented;
              out.ctxHidden = document.getElementById('ctx').hidden;
              return out;
            }""")
            assert res['e17Email']['userSelect'] == 'text', res
            assert res['e17Pass']['userSelect'] == 'text', res
            assert res['e17Email']['prevented'] is False, res
            assert res['e17Pass']['prevented'] is False, res
            assert res['blankPrevented'] is False and res['ctxHidden'] is True, res

            # 2) 登录输入框的 paste 事件不被全局文件粘贴处理器拦截
            pres = pg.evaluate("""() => {
              const out = {};
              for (const id of ['e17Email','e17Pass']) {
                const el = document.getElementById(id);
                const dt = new DataTransfer(); dt.setData('text/plain', 'paste@example.com');
                const ev = new ClipboardEvent('paste', {bubbles:true, cancelable:true, clipboardData:dt});
                el.dispatchEvent(ev);
                out[id] = ev.defaultPrevented;
              }
              return out;
            }""")
            assert pres == {'e17Email': False, 'e17Pass': False}, pres

            # 3) 真实 Ctrl+V 粘贴到账号与密码输入框生效
            pg.evaluate("navigator.clipboard.writeText('user@example.com')")
            pg.locator('#e17Email').click()
            pg.keyboard.press('Control+V')
            assert pg.locator('#e17Email').input_value() == 'user@example.com', pg.locator('#e17Email').input_value()
            pg.evaluate("navigator.clipboard.writeText('Passw0rd!23456')")
            pg.locator('#e17Pass').click()
            pg.keyboard.press('Control+V')
            assert pg.locator('#e17Pass').input_value() == 'Passw0rd!23456', pg.locator('#e17Pass').input_value()
            pg.screenshot(path=str(ROOT / '.tasks' / 'e92-login-paste' / 'mobile-login.png'))

            # 4) 文件区自定义右键菜单仍被接管（E56 行为保留）
            fres = pg.evaluate("""() => {
              const t = document.getElementById('scroll') || document.body;
              const before = document.getElementById('ctx').hidden;
              const ev = new MouseEvent('contextmenu', {bubbles:true, cancelable:true, clientX:120, clientY:160});
              t.dispatchEvent(ev);
              return {before, prevented:ev.defaultPrevented, hidden:document.getElementById('ctx').hidden};
            }""")
            assert fres['before'] is True and fres['prevented'] is True and fres['hidden'] is False, fres
            assert not errors, errors
            print('E92 结果：全部通过 (4/4)')
    finally:
        srv.stop()

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback; traceback.print_exc(limit=8)
        print('E92 失败:', type(e).__name__, e); sys.exit(1)
