#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP 文件发现增强验收：路径浏览、目录树、结构化筛选、同名消歧、按路径写入/移动/重命名/批量操作。"""
import base64, importlib.util, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('e80', str(ROOT / 'tests' / 'e80-sharehub-check.py'))
e80 = importlib.util.module_from_spec(spec); spec.loader.exec_module(e80)
spec2 = importlib.util.spec_from_file_location('e130', str(ROOT / 'tests' / 'e130-mcp-check.py'))
e130 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(e130)

results = []
def test(name, fn):
    try:
        fn(); results.append((name, True, '')); print('✓ ' + name)
    except Exception as e:
        results.append((name, False, str(e))); print('✗ ' + name + ' :: ' + str(e))
        import traceback; traceback.print_exc(limit=8)

def tool(srv, name, args=None, rid=1):
    return e130.tool_json(e130.call_tool(srv.base, srv.token, name, args or {}, rid))

def expect_tool_error(srv, name, args):
    res = e130.call_tool(srv.base, srv.token, name, args, 99)
    e80.ok(res.get('isError'), f'expected tool error for {name} {args}, got {res}')
    return res

srv = e80.Server(prefix='mcpdisc', extra_cfg={'quotaGB': 0.05, 'maxFileGB': 0.02}); srv.start()
try:
    def t_write_by_path():
        r = tool(srv, 'yunshu_write_file', {'path': '/项目/设计/方案.md', 'content': '# 方案 v1\n路径定位测试', 'create_parents': True}, 1)
        e80.eq(r['item']['name'], '方案.md'); e80.eq(r['item']['path'], '/项目/设计/方案.md')
        e80.eq(r['uploadedBytes'], len('# 方案 v1\n路径定位测试'.encode()))
        r2 = tool(srv, 'yunshu_write_file', {'path': '/项目/设计/封面.png', 'content': base64.b64encode(b'\x89PNG\r\n\x1a\nfake').decode(), 'encoding': 'base64'}, 2)
        e80.eq(r2['item']['path'], '/项目/设计/封面.png'); e80.ok(r2['item']['kind'] in ('image', 'png', 'file'), f"png kind {r2['item']['kind']}")
        r3 = tool(srv, 'yunshu_write_file', {'path': '/项目/归档/方案.md', 'content': '归档副本', 'create_parents': True}, 3)
        e80.eq(r3['item']['path'], '/项目/归档/方案.md')
        r4 = tool(srv, 'yunshu_create_folder', {'path': '/项目/空目录'}, 4)
        e80.eq(r4['path'], '/项目/空目录'); e80.eq(r4['kind'], 'folder')
    test('按 path 写入文件与创建目录（create_parents 自动补齐）', t_write_by_path)

    def t_list_path():
        r = tool(srv, 'yunshu_list_files', {'path': '/项目/设计'}, 10)
        e80.eq(r['path'], '/项目/设计'); e80.eq(r['folder']['name'], '设计')
        e80.ok([b['path'] for b in r['breadcrumbs']][-1] == '/项目/设计', f"breadcrumbs {r['breadcrumbs']}")
        names = sorted(x['name'] for x in r['items'])
        e80.eq(names, ['封面.png', '方案.md'], f"list names {names}")
        e80.ok(all(x['path'].startswith('/项目/设计/') for x in r['items']), 'item path')
        e80.eq(r['counts'], {'folders': 0, 'files': 2}, f"counts {r['counts']}")
        e80.eq(r['hasMore'], False)
    test('list_files 按 path 浏览并返回 path/breadcrumbs/计数', t_list_path)

    def t_kind_filter():
        imgs = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'kind': 'image'}, 11)
        e80.eq([x['name'] for x in imgs['items']], ['封面.png'], f"kind=image {imgs['items']}")
        docs = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'kind': 'doc'}, 12)
        e80.eq([x['name'] for x in docs['items']], ['方案.md'], f"kind=doc {docs['items']}")
        folders = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'kind': 'folder'}, 13)
        e80.eq(folders['items'], [], f"kind=folder {folders['items']}")
        exts = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'ext': 'md'}, 14)
        e80.eq([x['name'] for x in exts['items']], ['方案.md'])
        allf = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'kind': 'file'}, 15)
        e80.eq(len(allf['items']), 2)
    test('list_files kind/ext 过滤修复（image/doc/folder/file）', t_kind_filter)

    def t_recursive_and_tree():
        r = tool(srv, 'yunshu_list_files', {'path': '/项目', 'recursive': True, 'kind': 'file'}, 20)
        rel = sorted(x['relative_path'] for x in r['items'])
        e80.eq(rel, ['归档/方案.md', '设计/封面.png', '设计/方案.md'], f"recursive rel {rel}")
        t = tool(srv, 'yunshu_tree', {'path': '/', 'depth': 3}, 21)
        e80.eq(t['path'], '/'); e80.eq(t['root']['name'], '根目录')
        top = [x['name'] for x in t['root']['children']]
        e80.ok('项目' in top, f"tree top {top}")
        proj = next(x for x in t['root']['children'] if x['name'] == '项目')
        sub = sorted(x['name'] for x in proj.get('children', []))
        e80.eq(sub, ['归档', '空目录', '设计'], f"tree sub {sub}")
        e80.ok(t['nodes'] >= 3 and t['truncated'] is False, f"tree nodes {t['nodes']} truncated {t['truncated']}")
        t2 = tool(srv, 'yunshu_tree', {'path': '/项目', 'depth': 1, 'include_files': True}, 22)
        e80.ok(all('children' not in x for x in t2['root']['children'] if x['kind'] == 'folder'), 'depth=1 no children expanded')
        t3 = tool(srv, 'yunshu_tree', {'path': '/项目', 'kind': 'image'}, 23)
        flat = json.dumps(t3, ensure_ascii=False)
        e80.ok('封面.png' in flat and '方案.md' not in flat, f'tree kind filter {flat[:300]}')
    test('list_files recursive 相对路径与 yunshu_tree 目录树/过滤', t_recursive_and_tree)

    def t_get_file_and_ambiguity():
        g = tool(srv, 'yunshu_get_file', {'path': '/项目/设计/方案.md'}, 30)
        e80.eq(g['name'], '方案.md'); e80.eq(g['path'], '/项目/设计/方案.md')
        e80.eq(g['parent_path'], '/项目/设计'); e80.eq(g['folder']['name'], '设计')
        amb = tool(srv, 'yunshu_get_file', {'name': '方案.md'}, 31)
        e80.eq(amb.get('ambiguous'), True, f"ambiguous {amb}")
        e80.eq(len(amb.get('candidates', [])), 2, f"candidates {amb}")
        e80.eq(sorted(c['path'] for c in amb['candidates']), ['/项目/归档/方案.md', '/项目/设计/方案.md'])
        gf = tool(srv, 'yunshu_get_file', {'path': '/项目/设计'}, 32)
        e80.eq(gf['kind'], 'folder'); e80.eq(gf['childCount'], 2)
        e80.eq(sorted(x['name'] for x in gf['children_preview']), ['封面.png', '方案.md'])
        expect_tool_error(srv, 'yunshu_get_file', {'path': '/项目/不存在.md'})
    test('get_file 按 path 定位、同名歧义候选与文件夹结构摘要', t_get_file_and_ambiguity)

    def t_structured_search():
        s = tool(srv, 'yunshu_search_files', {'path': '/项目', 'kind': 'image'}, 40)
        e80.eq([x['name'] for x in s['results']], ['封面.png'], f"filter-only search {s['results']}")
        e80.eq(s['scope']['path'], '/项目'); e80.eq(s['total'], 1)
        s2 = tool(srv, 'yunshu_search_files', {'query': '方案', 'path': '/项目/设计'}, 41)
        e80.eq([x['path'] for x in s2['results']], ['/项目/设计/方案.md'], f"scoped query {s2['results']}")
        s3 = tool(srv, 'yunshu_search_files', {'query': '方案', 'path': '/项目/设计', 'ext': 'png'}, 42)
        e80.eq(s3['results'], [], f"query+ext {s3['results']}")
        s4 = tool(srv, 'yunshu_search_files', {'glob': '*.md', 'path': '/项目'}, 43)
        e80.eq(sorted(x['name'] for x in s4['results']), ['方案.md', '方案.md'], f"glob md {s4['results']}")
        s5 = tool(srv, 'yunshu_search_files', {'path': '/项目', 'glob': '/项目/设计/**/*.png'}, 44)
        e80.eq([x['path'] for x in s5['results']], ['/项目/设计/封面.png'], f"path glob {s5['results']}")
        s6 = tool(srv, 'yunshu_search_files', {'path': '/项目', 'modified_after': '1d', 'kind': 'file'}, 45)
        e80.eq(sorted(x['name'] for x in s6['results']), ['封面.png', '方案.md', '方案.md'], f"time {s6['results']}")
        s7 = tool(srv, 'yunshu_search_files', {'path': '/项目', 'size_min': '10B', 'size_max': '2KB'}, 46)
        e80.ok(s7['total'] >= 2, f"size filter {s7['total']}")
        s8 = tool(srv, 'yunshu_search_files', {'path': '/项目', 'sort': 'name', 'order': 'asc', 'kind': 'file'}, 47)
        e80.eq([x['name'] for x in s8['results']][0], '方案.md', f"sort asc {s8['results']}")
        s9 = tool(srv, 'yunshu_search_files', {'path': '/项目', 'sort': 'size', 'kind': 'file'}, 48)
        e80.ok(s9['results'][0]['size'] >= s9['results'][-1]['size'], f"sort size {s9['results']}")
    test('search_files 目录范围 + kind/ext/glob/时间/大小/排序（query 可空）', t_structured_search)

    def t_path_mutations():
        mv = tool(srv, 'yunshu_move_items', {'paths': ['/项目/归档/方案.md'], 'parent_path': '/项目/空目录'}, 50)
        e80.ok(not mv.get('isError'), f'move {mv}')
        g = tool(srv, 'yunshu_get_file', {'path': '/项目/空目录/方案.md'}, 51)
        e80.eq(g['name'], '方案.md')
        rn = tool(srv, 'yunshu_rename_item', {'path': '/项目/空目录/方案.md', 'name': '归档方案.md'}, 52)
        e80.ok(not rn.get('isError'), f'rename {rn}')
        g2 = tool(srv, 'yunshu_get_file', {'path': '/项目/空目录/归档方案.md'}, 53)
        e80.eq(g2['name'], '归档方案.md')
        rd_raw = e130.call_tool(srv.base, srv.token, 'yunshu_read_file', {'path': '/项目/设计/方案.md'}, 54)
        rd = e130.tool_json(rd_raw)
        e80.eq(rd['path'], '/项目/设计/方案.md')
        e80.ok('方案 v1' in rd_raw['content'][0]['text'], f"read by path {rd_raw}")
        st = tool(srv, 'yunshu_star_items', {'paths': ['/项目/设计/方案.md'], 'star': True}, 55)
        e80.ok(not st.get('isError'))
        e80.eq(tool(srv, 'yunshu_get_file', {'path': '/项目/设计/方案.md'}, 56)['star'], True)
        tr = tool(srv, 'yunshu_trash_items', {'paths': ['/项目/空目录/归档方案.md']}, 57)
        e80.ok(not tr.get('isError'))
        listed = tool(srv, 'yunshu_list_files', {'path': '/项目/空目录'}, 58)
        e80.eq(listed['total'], 0, f"after trash {listed}")
        trashed = tool(srv, 'yunshu_search_files', {'path': '/项目/空目录', 'trashed': True}, 59)
        e80.eq([x['name'] for x in trashed['results']], ['归档方案.md'], f"trash search {trashed['results']}")
        rs = tool(srv, 'yunshu_restore_items', {'paths': ['/项目/空目录/归档方案.md']}, 60)
        e80.ok(not rs.get('isError'))
        e80.eq(tool(srv, 'yunshu_get_file', {'path': '/项目/空目录/归档方案.md'}, 61)['trashed'], False)
        sh = tool(srv, 'yunshu_create_share', {'paths': ['/项目/设计/方案.md']}, 62)
        e80.ok(sh.get('share', {}).get('slug'), f"share by path {sh}")
        v = tool(srv, 'yunshu_file_versions', {'path': '/项目/设计/方案.md'}, 63)
        e80.ok(isinstance(v, dict), f'versions {v}')
        res = expect_tool_error(srv, 'yunshu_delete_items', {'paths': ['/项目/设计/封面.png']})
        e80.ok('confirm' in json.dumps(res, ensure_ascii=False).lower(), f'confirm error {res}')
        tool(srv, 'yunshu_delete_items', {'paths': ['/项目/设计/封面.png'], 'confirm': True}, 64)
        left = tool(srv, 'yunshu_list_files', {'path': '/项目/设计'}, 65)
        e80.eq([x['name'] for x in left['items']], ['方案.md'])
    test('路径版移动/重命名/读取/收藏/回收站/还原/分享/版本/永久删除', t_path_mutations)

    def t_filters_and_errors():
        e80.ok(tool(srv, 'yunshu_get_file', {'path': '/项目/设计/方案.md'}, 70)['kind'] in ('code', 'doc'))
        docs = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'kind': 'doc'}, 70)
        e80.eq([x['name'] for x in docs['items']], ['方案.md'], f"doc group {docs['items']}")
        t = tool(srv, 'yunshu_list_files', {'path': '/项目/设计', 'starred': True, 'kind': 'file'}, 71)
        e80.eq([x['path'] for x in t['items']], ['/项目/设计/方案.md'], f"starred filter {t['items']}")
        expect_tool_error(srv, 'yunshu_list_files', {'path': '/项目/不存在'})
        expect_tool_error(srv, 'yunshu_rename_item', {'path': '/项目/设计/方案.md', 'name': 'bad/name'})
        expect_tool_error(srv, 'yunshu_create_folder', {'path': '/项目/设计/方案.md'})
        expect_tool_error(srv, 'yunshu_move_items', {'paths': [], 'parent_path': '/'})
    test('错误边界：不存在路径/非法名/路径落在文件上/空 ids', t_filters_and_errors)

finally:
    srv.stop()

passed = sum(1 for _, ok, _ in results if ok)
print(f'\n{passed}/{len(results)} passed')
sys.exit(0 if passed == len(results) else 1)