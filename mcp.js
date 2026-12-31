#!/usr/bin/env node
'use strict';
/*
 * 云枢网盘 · E130/E131 MCP 核心
 * 零依赖：同时被 server.js（HTTP Streamable MCP 端点 /mcp）与 mcp.js CLI（stdio MCP 服务端）复用。
 * 所有工具执行都通过云枢现有 REST API 完成，天然复用鉴权、权限、配额、审计、版本与回收站规则。
 */
const crypto = require('crypto');

const SERVER_NAME = 'yunshu-drive';
const SERVER_TITLE = '云枢网盘 Yunshu Drive';
const SERVER_VERSION = process.env.YUNSHU_MCP_VERSION || '2.4.0';
const PROTOCOL_VERSIONS = ['2025-06-18', '2025-03-26', '2024-11-05'];
const DEFAULT_PROTOCOL = PROTOCOL_VERSIONS[0];
const MAX_TEXT_RESULT = 48000;
const MAX_READ_BYTES = 4 * 1024 * 1024;

class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.name = 'ApiError';
    this.status = status || 0;
    this.data = data;
  }
}

function qs(params) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v === undefined || v === null || v === '') continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? '?' + s : '';
}

function createFetchApi({ baseUrl, token, headers }) {
  const base = String(baseUrl || '').replace(/\/+$/, '');
  if (!/^https?:\/\//i.test(base)) throw new Error('YUNSHU_URL 必须是 http(s) 地址');
  return async function request(method, path, opts = {}) {
    const h = Object.assign({ Accept: 'application/json, text/plain, */*' }, headers || {}, opts.headers || {});
    if (token) h.Authorization = 'Bearer ' + token;
    let body;
    if (opts.json !== undefined) {
      h['Content-Type'] = 'application/json';
      body = JSON.stringify(opts.json);
    } else if (opts.raw !== undefined) {
      h['Content-Type'] = opts.contentType || h['Content-Type'] || 'application/octet-stream';
      body = opts.raw;
    }
    let res;
    try {
      res = await fetch(base + path, { method, headers: h, body, redirect: 'manual' });
    } catch (e) {
      throw new ApiError('无法连接云枢服务：' + String((e && e.message) || e), 0);
    }
    const ab = await res.arrayBuffer();
    const buffer = Buffer.from(ab);
    const outHeaders = {};
    res.headers.forEach((v, k) => { outHeaders[k.toLowerCase()] = v; });
    const text = buffer.toString('utf8');
    let json = null;
    const ct = String(outHeaders['content-type'] || '');
    if (ct.includes('json') || /^[\s]*[\[{]/.test(text.slice(0, 1))) {
      try { json = JSON.parse(text); } catch (_) {}
    }
    return { status: res.status, ok: res.status >= 200 && res.status < 300, headers: outHeaders, buffer, text, json };
  };
}

function errorText(r) {
  if (r && r.json && (r.json.error || r.json.message)) return String(r.json.error || r.json.message);
  if (r && r.text) return r.text.slice(0, 400);
  return 'HTTP ' + (r && r.status);
}

async function apiJson(api, method, path, opts) {
  const r = await api(method, path, opts);
  if (!r.ok) throw new ApiError(errorText(r), r.status, r.json);
  if (r.json !== null) return r.json;
  if (!r.text) return { ok: true, status: r.status };
  return r.text;
}

function guessMime(name) {
  const ext = String(name || '').toLowerCase().split('.').pop();
  const map = {
    txt: 'text/plain; charset=utf-8', md: 'text/markdown; charset=utf-8', markdown: 'text/markdown; charset=utf-8',
    json: 'application/json', js: 'text/javascript; charset=utf-8', mjs: 'text/javascript; charset=utf-8',
    ts: 'text/plain; charset=utf-8', css: 'text/css; charset=utf-8', html: 'text/html; charset=utf-8',
    htm: 'text/html; charset=utf-8', xml: 'application/xml', csv: 'text/csv; charset=utf-8',
    yml: 'text/yaml; charset=utf-8', yaml: 'text/yaml; charset=utf-8', log: 'text/plain; charset=utf-8',
    png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp',
    svg: 'image/svg+xml', pdf: 'application/pdf', zip: 'application/zip',
  };
  return map[ext] || 'application/octet-stream';
}
const TEXT_EXT = new Set(['txt','md','markdown','json','js','mjs','cjs','ts','tsx','jsx','css','html','htm','xml','csv','tsv','yml','yaml','log','sh','py','rs','go','java','c','h','cpp','ini','conf','toml','sql','svg']);
function isTextLike(mime, name) {
  const m = String(mime || '').toLowerCase();
  if (/^text\//.test(m) || /(json|xml|javascript|yaml|x-www-form-urlencoded)/.test(m)) return true;
  if (/^(image\/|audio\/|video\/|application\/(pdf|zip|octet-stream))/.test(m)) return false;
  return TEXT_EXT.has(String(name || '').toLowerCase().split('.').pop());
}

async function allItems(api) {
  const data = await apiJson(api, 'GET', '/files');
  if (!Array.isArray(data)) throw new ApiError('GET /files 返回格式异常', 500);
  return data;
}

const KIND_DOC = new Set(['doc', 'pdf', 'sheet', 'slide']);
function kindOf(it) { return String((it && it.kind) || 'file'); }
function matchKind(it, kindArg) {
  if (!kindArg) return true;
  const k = String(kindArg).trim().toLowerCase();
  if (!k || k === 'all' || k === 'any' || k === '全部') return true;
  const kk = kindOf(it);
  if (k === 'folder' || k === '文件夹') return kk === 'folder';
  if (k === 'file' || k === '文件') return kk !== 'folder';
  if (k === 'doc' || k === '文档') return KIND_DOC.has(kk) || kk === 'code'; // 云枢把 md/txt 归为 code，文档筛选一并包含
  if (k === 'other' || k === '其他') return kk !== 'folder' && !['image', 'video', 'audio'].includes(kk) && !KIND_DOC.has(kk) && kk !== 'code';
  if (k === 'text' || k === '文本') return kk === 'code' || kk === 'doc';
  return kk === k;
}
function extOf(name) {
  const n = String(name || '').toLowerCase();
  const i = n.lastIndexOf('.');
  return i > 0 && i < n.length - 1 ? n.slice(i + 1) : '';
}
function normExts(v) {
  const arr = Array.isArray(v) ? v : String(v || '').split(/[,\s]+/);
  return arr.map(x => String(x || '').trim().toLowerCase().replace(/^\./, '')).filter(Boolean).slice(0, 20);
}
function normPath(p) {
  let s = String(p == null ? '' : p).trim();
  if (!s || s === '/' || s === 'root' || s === '~' || s === '我的文件' || s === '根目录') return '/';
  s = s.replace(/\\/g, '/').replace(/\/+/g, '/');
  if (!s.startsWith('/')) s = '/' + s;
  s = s.replace(/\/+$/, '');
  return s || '/';
}
function joinPath(parentPath, name) { return parentPath === '/' ? '/' + name : parentPath + '/' + name; }
function parseSizeArg(v) {
  if (v === undefined || v === null || v === '') return null;
  if (typeof v === 'number') return Number.isFinite(v) ? v : null;
  const m = String(v).trim().match(/^(\d+(?:\.\d+)?)\s*(b|kb|k|mb|m|gb|g|tb|t)?$/i);
  if (!m) throw new ApiError('无法解析大小：' + v + '（示例：10MB、500KB）', 400);
  const unit = (m[2] || 'b').toLowerCase();
  const mul = { b: 1, k: 1024, kb: 1024, m: 1024 ** 2, mb: 1024 ** 2, g: 1024 ** 3, gb: 1024 ** 3, t: 1024 ** 4, tb: 1024 ** 4 }[unit] || 1;
  return Number(m[1]) * mul;
}
function parseTimeArg(v) {
  if (v === undefined || v === null || v === '') return null;
  if (typeof v === 'number' && Number.isFinite(v)) return v < 1e12 ? v * 1000 : v;
  const s = String(v).trim().toLowerCase();
  const m = s.match(/^(\d+(?:\.\d+)?)\s*(m|min|分钟|h|小时|d|天|w|周|mo|月|y|年)$/);
  if (m) {
    const n = Number(m[1]), u = m[2], day = 86400000;
    const mul = (u === 'm' || u === 'min' || u === '分钟') ? 60000 : (u === 'h' || u === '小时') ? 3600000 : (u === 'd' || u === '天') ? day : (u === 'w' || u === '周') ? 7 * day : (u === 'mo' || u === '月') ? 30 * day : 365 * day;
    return Date.now() - n * mul;
  }
  const t = Date.parse(s);
  if (!Number.isNaN(t)) return t;
  throw new ApiError('无法解析时间：' + v + '（可用 ISO 日期或 7d / 24h / 30m）', 400);
}
function globToRegExp(pattern) {
  const p = String(pattern || '').replace(/\\/g, '/');
  let re = '^';
  for (let i = 0; i < p.length; i++) {
    const c = p[i];
    if (c === '*') {
      if (p[i + 1] === '*') {
        i++;
        if (p[i + 1] === '/') { i++; re += '(?:.*/)?'; } else re += '.*';
      } else re += '[^/]*';
    } else if (c === '?') re += '[^/]';
    else if (c === '[') {
      const j = p.indexOf(']', i + 1);
      if (j > i) { re += p.slice(i, j + 1); i = j; } else re += '\\[';
    } else re += c.replace(/[.+^${}()|\\]/g, '\\$&');
  }
  return new RegExp(re + '$', 'i');
}

/* 目录索引：所有路径均以根目录 '/' 为基准，例如 '/项目/设计/方案.md'。
   名称里的 '/' 由服务端禁止，因此路径分段可靠；同名目录/文件用 id 消歧。 */
function buildIndex(rawItems) {
  const items = (rawItems || []).filter(x => x && x.id);
  const byId = new Map();
  for (const it of items) byId.set(it.id, it);
  const children = new Map();
  const rootObj = { id: 'root', name: '根目录', kind: 'folder', parent: null, size: 0, mime: 'folder', modified: '' };
  const parentOf = it => { const p = it.parent || 'root'; return p === 'root' || byId.has(p) ? p : 'root'; };
  for (const it of items) {
    const p = parentOf(it);
    if (!children.has(p)) children.set(p, []);
    children.get(p).push(it);
  }
  const chain = it => {
    const out = []; const seen = new Set(); let cur = it;
    while (cur && cur.id && cur.id !== 'root' && !seen.has(cur.id)) {
      seen.add(cur.id); out.unshift(cur);
      const p = cur.parent || 'root';
      if (!p || p === 'root') break;
      cur = byId.get(p) || null;
    }
    return out;
  };
  const pathOf = it => {
    if (!it || it.id === 'root') return '/';
    const c = chain(it);
    return c.length ? '/' + c.map(x => x.name).join('/') : '/' + it.name;
  };
  const breadcrumbsOf = it => {
    const out = [{ id: 'root', name: '根目录', kind: 'folder', path: '/' }];
    if (!it || it.id === 'root') return out;
    let acc = '';
    for (const x of chain(it)) { acc += '/' + x.name; out.push({ id: x.id, name: x.name, kind: kindOf(x), path: acc }); }
    return out;
  };
  const childrenOf = id => (children.get(id || 'root') || []).slice();
  const root = () => rootObj;
  const findByPath = (path, opts = {}) => {
    const norm = normPath(path);
    if (norm === '/') return rootObj;
    const segs = norm.slice(1).split('/').filter(Boolean);
    let parentId = 'root', cur = null;
    for (let i = 0; i < segs.length; i++) {
      const seg = segs[i];
      const kids = childrenOf(parentId).filter(x => opts.includeTrashed || !x.trashed);
      let hit = kids.find(x => x.name === seg);
      if (!hit) {
        const low = seg.toLocaleLowerCase();
        const ci = kids.filter(x => String(x.name || '').toLocaleLowerCase() === low);
        if (ci.length === 1) hit = ci[0];
        else if (ci.length > 1) {
          const at = '/' + segs.slice(0, i + 1).join('/');
          throw new ApiError('路径存在多个同名项：' + at, 409, { path: norm, matchedAt: at, candidates: ci.map(x => ({ id: x.id, name: x.name, kind: kindOf(x), path: pathOf(x) })) });
        }
      }
      if (!hit) throw new ApiError('路径不存在：' + norm + '（找不到「' + seg + '」）', 404, { path: norm, missing: seg });
      if (i < segs.length - 1 && kindOf(hit) !== 'folder') throw new ApiError('路径中的「' + seg + '」不是文件夹：' + norm, 400, { path: norm });
      parentId = hit.id; cur = hit;
    }
    return cur;
  };
  return { items, byId, children, root, parentOf, chain, pathOf, breadcrumbsOf, childrenOf, findByPath };
}

function folderFromArgs(idx, a, { allowTrashed = false } = {}) {
  if (a && a.path !== undefined && a.path !== null && String(a.path).trim() !== '') {
    const p = String(a.path).trim();
    const it = idx.findByPath(p, { includeTrashed: allowTrashed });
    if (kindOf(it) !== 'folder') throw new ApiError('不是文件夹：' + p, 400, { path: idx.pathOf(it), id: it.id });
    return it;
  }
  const fid = String((a && (a.folder_id || a.parent)) || 'root').trim() || 'root';
  if (fid === 'root' || fid === '/') return idx.root();
  const f = idx.byId.get(fid);
  if (!f || kindOf(f) !== 'folder' || (!allowTrashed && f.trashed)) throw new ApiError('文件夹不存在：' + fid, 404);
  return f;
}

function resolveParentFolder(idx, a) {
  if (a && a.parent_path !== undefined && a.parent_path !== null && String(a.parent_path).trim() !== '') {
    const p = String(a.parent_path).trim();
    const f = idx.findByPath(p, { includeTrashed: false });
    if (kindOf(f) !== 'folder') throw new ApiError('不是文件夹：' + p, 400, { path: idx.pathOf(f), id: f.id });
    return f;
  }
  return folderFromArgs(idx, { folder_id: (a && a.parent) || 'root' });
}

function inFolderScope(idx, it, folder, recursive) {
  if (!folder || folder.id === 'root') return recursive ? true : (it.parent || 'root') === 'root';
  if (it.id === folder.id) return false;
  if (!recursive) return (it.parent || 'root') === folder.id;
  let p = it.parent || 'root'; const seen = new Set();
  while (p && p !== 'root' && !seen.has(p)) {
    if (p === folder.id) return true;
    seen.add(p);
    const x = idx.byId.get(p); if (!x) break;
    p = x.parent || 'root';
  }
  return false;
}

function makeItemFilter(idx, a) {
  const kindArg = a.kind || a.type;
  const exts = a.ext ? normExts(a.ext) : [];
  const nameLow = a.name_contains ? String(a.name_contains).toLocaleLowerCase() : '';
  const pathLow = a.path_contains ? String(a.path_contains).toLocaleLowerCase() : '';
  const tags = [];
  if (a.tag !== undefined && a.tag !== null && String(a.tag).trim()) {
    for (const t of (Array.isArray(a.tag) ? a.tag : String(a.tag).split(','))) { const s = String(t).trim().toLowerCase(); if (s) tags.push(s); }
  }
  const starred = typeof a.starred === 'boolean' ? a.starred : (typeof a.star === 'boolean' ? a.star : null);
  const shared = typeof a.shared === 'boolean' ? a.shared : null;
  const after = parseTimeArg(a.modified_after);
  const before = parseTimeArg(a.modified_before);
  const minSize = parseSizeArg(a.size_min);
  const maxSize = parseSizeArg(a.size_max);
  const glob = a.glob ? String(a.glob) : '';
  const globRe = glob ? globToRegExp(glob) : null;
  const globHasSlash = glob.includes('/');
  const filter = it => {
    const k = kindOf(it);
    if (kindArg && !matchKind(it, kindArg)) return false;
    if (exts.length) { if (k === 'folder') return false; const n = String(it.name || '').toLowerCase(); if (!exts.some(e => n.endsWith('.' + e))) return false; }
    if (nameLow && !String(it.name || '').toLocaleLowerCase().includes(nameLow)) return false;
    const pth = idx.pathOf(it);
    if (pathLow && !pth.toLocaleLowerCase().includes(pathLow)) return false;
    if (tags.length) {
      const have = [...(Array.isArray(it.tags) ? it.tags : []), ...(Array.isArray(it.autoTags) ? it.autoTags : [])].map(x => String(x).toLowerCase());
      if (!tags.every(t => have.some(x => x.includes(t)))) return false;
    }
    if (starred !== null && !!it.star !== starred) return false;
    if (shared !== null) { const isShared = !!(it.shared && it.shared.length); if (isShared !== shared) return false; }
    if (after !== null || before !== null) {
      const mt = it.modified ? Date.parse(it.modified) : NaN;
      if (Number.isNaN(mt)) return false;
      if (after !== null && mt < after) return false;
      if (before !== null && mt > before) return false;
    }
    if (minSize !== null || maxSize !== null) {
      if (k === 'folder') return false;
      const sz = Number(it.size) || 0;
      if (minSize !== null && sz < minSize) return false;
      if (maxSize !== null && sz > maxSize) return false;
    }
    if (globRe) {
      const target = globHasSlash ? pth : String(it.name || '');
      const alt = globHasSlash && pth.startsWith('/') ? pth.slice(1) : target;
      if (!globRe.test(target) && !globRe.test(alt)) return false;
    }
    return true;
  };
  const desc = {};
  if (kindArg) desc.kind = kindArg;
  if (exts.length) desc.ext = exts;
  if (nameLow) desc.name_contains = a.name_contains;
  if (pathLow) desc.path_contains = a.path_contains;
  if (tags.length) desc.tag = tags;
  if (starred !== null) desc.starred = starred;
  if (shared !== null) desc.shared = shared;
  if (a.modified_after) desc.modified_after = a.modified_after;
  if (a.modified_before) desc.modified_before = a.modified_before;
  if (a.size_min !== undefined && a.size_min !== '') desc.size_min = a.size_min;
  if (a.size_max !== undefined && a.size_max !== '') desc.size_max = a.size_max;
  if (glob) desc.glob = glob;
  return { filter, desc };
}

function itemSummary(it, idx, opts = {}) {
  const k = kindOf(it);
  const out = {
    id: it.id, name: it.name, kind: k, parent: it.parent || 'root',
    path: idx ? idx.pathOf(it) : '/', size: Number(it.size) || 0, mime: it.mime || '',
    modified: it.modified || '', trashed: !!it.trashed, star: !!it.star,
    shared: !!(it.shared && it.shared.length), hasContent: !!it.hasContent, quarantine: !!it.quarantine,
  };
  if (it.id === 'root') out.path = '/';
  if (k !== 'folder') { const ex = extOf(it.name); if (ex) out.ext = ex; }
  if (Array.isArray(it.tags) && it.tags.length) out.tags = it.tags;
  if (Array.isArray(it.autoTags) && it.autoTags.length) out.autoTags = it.autoTags;
  if (k === 'folder' && idx) {
    const kids = idx.childrenOf(it.id).filter(x => !x.trashed);
    out.childCount = kids.length;
    out.folderCount = kids.filter(x => kindOf(x) === 'folder').length;
    out.fileCount = kids.length - out.folderCount;
  }
  if (opts.relativeTo) {
    const p = out.path;
    out.relative_path = p === opts.relativeTo ? '' : (opts.relativeTo === '/' ? p.slice(1) : p.slice(opts.relativeTo.length + 1));
  }
  return out;
}

function describeItem(it, idx) {
  const out = Object.assign({}, it);
  out.kind = kindOf(it);
  out.path = it.id === 'root' ? '/' : idx.pathOf(it);
  out.breadcrumbs = idx.breadcrumbsOf(it);
  const parentId = it.parent || 'root';
  if (it.id === 'root') { out.parent = null; out.folder = null; out.parent_path = null; }
  else if (parentId === 'root') { out.parent = 'root'; out.folder = { id: 'root', name: '根目录', path: '/' }; out.parent_path = '/'; }
  else {
    const p = idx.byId.get(parentId);
    out.folder = p ? { id: p.id, name: p.name, path: idx.pathOf(p) } : { id: parentId, name: '', path: '' };
    out.parent_path = out.folder.path;
  }
  if (kindOf(it) === 'folder' && it.id !== 'root') {
    const kids = idx.childrenOf(it.id).filter(x => !x.trashed).sort((x, y) => {
      const fx = kindOf(x) === 'folder' ? 0 : 1, fy = kindOf(y) === 'folder' ? 0 : 1;
      if (fx !== fy) return fx - fy;
      return String(x.name || '').localeCompare(String(y.name || ''), 'zh-Hans-CN');
    });
    out.childCount = kids.length;
    out.folderCount = kids.filter(x => kindOf(x) === 'folder').length;
    out.fileCount = kids.length - out.folderCount;
    out.children_preview = kids.slice(0, 12).map(x => itemSummary(x, idx));
  }
  return out;
}

function resolveSingleItem(items, idx, a, { allowTrashed = true } = {}) {
  if (a && a.id) {
    const id = String(a.id).trim(); const it = idx.byId.get(id);
    if (!it) throw new ApiError('文件不存在：' + id, 404);
    if (it.id === 'root') throw new ApiError('不能对根目录执行该操作', 400);
    return it;
  }
  if (a && a.path !== undefined && a.path !== null && String(a.path).trim() !== '') {
    const it = idx.findByPath(String(a.path).trim(), { includeTrashed: allowTrashed });
    if (it.id === 'root') throw new ApiError('不能对根目录执行该操作', 400);
    return it;
  }
  if (a && a.name) {
    const s = String(a.name).trim();
    if (s.includes('/')) {
      const it = idx.findByPath(s, { includeTrashed: allowTrashed });
      if (it.id === 'root') throw new ApiError('不能对根目录执行该操作', 400);
      return it;
    }
    const hits = items.filter(x => x && !x.trashed && x.name === s);
    if (!hits.length) throw new ApiError('未找到名为「' + s + '」的项目', 404);
    if (hits.length > 1) {
      const candidates = hits.map(x => ({ id: x.id, name: x.name, kind: kindOf(x), path: idx.pathOf(x), size: Number(x.size) || 0, modified: x.modified || '' }));
      throw new ApiError('找到多个同名项目，请改用 path 或 id 精确定位：' + candidates.map(c => c.path).join('、'), 409, { candidates });
    }
    return hits[0];
  }
  throw new ApiError('需要提供 id、path 或 name', 400);
}

function resolveIdsArgs(items, idx, a) {
  const out = [], missing = [];
  const add = it => {
    if (it && it.id && it.id !== 'root') out.push(it);
    else if (it && it.id === 'root') missing.push({ id: 'root', error: '不能对根目录执行该操作' });
  };
  if (Array.isArray(a.ids) && a.ids.length) {
    for (const raw of a.ids) {
      const id = String(raw); const it = idx.byId.get(id);
      if (!it) missing.push({ id }); else add(it);
    }
  }
  if (Array.isArray(a.paths) && a.paths.length) {
    for (const raw of a.paths) {
      try { add(idx.findByPath(String(raw), { includeTrashed: true })); }
      catch (e) { missing.push({ path: String(raw), error: String((e && e.message) || e) }); }
    }
  }
  if (!out.length && !missing.length && a.path !== undefined && a.path !== null && String(a.path).trim() !== '') {
    add(idx.findByPath(String(a.path).trim(), { includeTrashed: true }));
  }
  if (missing.length) throw new ApiError('部分项目未找到：' + missing.map(m => m.path || m.id).join('、'), 404, { missing });
  if (!out.length) throw new ApiError('需要提供 ids 或 paths（至少一项）', 400);
  return [...new Map(out.map(x => [x.id, x])).values()].map(x => x.id);
}

function cmpItems(idx, x, y, sort, order, foldersFirst) {
  if (foldersFirst) {
    const fx = kindOf(x) === 'folder' ? 0 : 1, fy = kindOf(y) === 'folder' ? 0 : 1;
    if (fx !== fy) return fx - fy;
  }
  const dir = order === 'desc' ? -1 : 1;
  let v = 0;
  if (sort === 'modified') v = String(x.modified || '').localeCompare(String(y.modified || ''));
  else if (sort === 'size') v = (Number(x.size) || 0) - (Number(y.size) || 0);
  else if (sort === 'kind') v = kindOf(x).localeCompare(kindOf(y));
  else if (sort === 'path') v = idx.pathOf(x).localeCompare(idx.pathOf(y), 'zh-Hans-CN');
  else v = String(x.name || '').localeCompare(String(y.name || ''), 'zh-Hans-CN');
  if (v === 0) v = String(x.name || '').localeCompare(String(y.name || ''), 'zh-Hans-CN');
  if (v === 0 && x.id && y.id) v = String(x.id).localeCompare(String(y.id));
  return v * dir;
}

async function ensureFolderChain(api, idx, items, parentPath, createParents) {
  const norm = normPath(parentPath);
  if (norm === '/') return { folder: idx.root(), idx };
  let parent = idx.root(), acc = '';
  for (const seg of norm.slice(1).split('/').filter(Boolean)) {
    acc += '/' + seg;
    const kids = idx.childrenOf(parent.id).filter(x => !x.trashed);
    let hit = kids.find(x => x.name === seg);
    if (!hit) {
      const ci = kids.filter(x => String(x.name || '').toLocaleLowerCase() === seg.toLocaleLowerCase());
      if (ci.length === 1) hit = ci[0];
      else if (ci.length > 1) throw new ApiError('路径存在多个同名项：' + acc, 409, { path: norm, matchedAt: acc });
    }
    if (hit && kindOf(hit) !== 'folder') throw new ApiError('路径中的「' + seg + '」不是文件夹：' + acc, 400, { path: norm });
    if (!hit) {
      if (!createParents) throw new ApiError('路径不存在：' + norm + '（找不到「' + seg + '」）', 404, { path: norm, missing: seg });
      const nm = validNameArg(seg);
      const newId = crypto.randomBytes(8).toString('hex');
      const created = await apiJson(api, 'POST', '/files', { json: { id: newId, name: nm, kind: 'folder', parent: parent.id, size: 0, mime: 'folder' } });
      const folder = Object.assign({ id: newId, name: nm, kind: 'folder', parent: parent.id, size: 0, mime: 'folder' }, created && created.id ? created : {});
      items.push(folder);
      idx = buildIndex(items);
      hit = idx.byId.get(newId) || folder;
    }
    parent = hit;
  }
  return { folder: parent, idx };
}

function validNameArg(name) {
  const s = String(name == null ? '' : name).trim();
  if (!s) throw new ApiError('名称不能为空', 400);
  if (s.length > 255 || /[\\/\0]/.test(s) || s === '.' || s === '..') throw new ApiError('名称不合法', 400);
  return s;
}

async function findById(api, id) {
  const items = await allItems(api);
  return items.find(x => x.id === id) || null;
}

async function batch(api, body) {
  return apiJson(api, 'POST', '/files/batch', { json: body });
}

async function createFolder(api, a) {
  a = a || {};
  let items = await allItems(api);
  let idx = buildIndex(items);
  let nm, parentId = 'root';
  if (a.path !== undefined && a.path !== null && String(a.path).trim() !== '') {
    const full = normPath(a.path);
    if (full === '/') throw new ApiError('不能创建根目录', 400);
    const segs = full.slice(1).split('/');
    nm = validNameArg(segs.pop());
    const parentPath = segs.length ? '/' + segs.join('/') : '/';
    const res = await ensureFolderChain(api, idx, items, parentPath, a.create_parents === true);
    idx = res.idx; parentId = res.folder.id;
  } else {
    if (!a.name) throw new ApiError('新建文件夹需要提供 name 或 path', 400);
    nm = validNameArg(a.name);
    if (a.parent_path !== undefined && a.parent_path !== null && String(a.parent_path).trim() !== '') {
      const res = await ensureFolderChain(api, idx, items, String(a.parent_path), a.create_parents === true);
      idx = res.idx; parentId = res.folder.id;
    } else {
      parentId = folderFromArgs(idx, { folder_id: a.parent || 'root' }).id;
    }
  }
  const dup = idx.childrenOf(parentId).find(it => it && !it.trashed && it.name === nm);
  if (dup) throw new ApiError('同一目录下已存在同名项目：' + nm, 409, { existing: dup, path: idx.pathOf(dup) });
  const id = crypto.randomBytes(8).toString('hex');
  const created = await apiJson(api, 'POST', '/files', { json: { id, name: nm, kind: 'folder', parent: parentId, size: 0, mime: 'folder' } });
  items = await allItems(api); idx = buildIndex(items);
  const fresh = idx.byId.get(id) || created || { id, name: nm, kind: 'folder', parent: parentId };
  return describeItem(fresh, idx);
}

async function writeFile(api, args) {
  const a = args || {};
  const encoding = a.encoding === 'base64' ? 'base64' : 'utf8';
  if (a.content === undefined || a.content === null) throw new ApiError('content 不能为空', 400);
  const rawStr = String(a.content);
  if (rawStr.length > 24 * 1024 * 1024) throw new ApiError('MCP 单次写入内容过大（上限约 16 MiB 原始数据）', 413);
  const buf = encoding === 'base64' ? Buffer.from(rawStr, 'base64') : Buffer.from(rawStr, 'utf8');
  if (buf.length > 16 * 1024 * 1024) throw new ApiError('MCP 单次写入上限为 16 MiB；更大的文件请使用网页/API 分片上传', 413);
  let items = await allItems(api);
  let idx = buildIndex(items);
  let item = null;
  if (a.id) {
    item = idx.byId.get(String(a.id));
    if (!item) throw new ApiError('文件不存在：' + a.id, 404);
    if (kindOf(item) === 'folder') throw new ApiError('不能向文件夹写入内容', 400);
    if (a.name && String(a.name).trim() && String(a.name).trim() !== item.name) {
      await batch(api, { action: 'rename', ids: [item.id], names: { [item.id]: validNameArg(a.name) }, onConflict: 'rename' });
      items = await allItems(api); idx = buildIndex(items);
      item = idx.byId.get(item.id) || item;
    }
  } else {
    let parentId = 'root', nm = '';
    if (a.path !== undefined && a.path !== null && String(a.path).trim() !== '') {
      const full = normPath(a.path);
      if (full === '/') throw new ApiError('path 必须是文件路径，例如 /项目/说明.md', 400);
      const segs = full.slice(1).split('/');
      nm = validNameArg(segs.pop());
      const parentPath = segs.length ? '/' + segs.join('/') : '/';
      const res = await ensureFolderChain(api, idx, items, parentPath, a.create_parents === true);
      idx = res.idx; parentId = res.folder.id;
    } else {
      if (!a.name) throw new ApiError('新建文件需要提供 name 或 path', 400);
      nm = validNameArg(a.name);
      if (a.parent_path !== undefined && a.parent_path !== null && String(a.parent_path).trim() !== '') {
        const res = await ensureFolderChain(api, idx, items, String(a.parent_path), a.create_parents === true);
        idx = res.idx; parentId = res.folder.id;
      } else {
        parentId = folderFromArgs(idx, { folder_id: a.parent || 'root' }).id;
      }
    }
    const kids = idx.childrenOf(parentId);
    const dupFolder = kids.find(x => !x.trashed && x.name === nm && kindOf(x) === 'folder');
    if (dupFolder) throw new ApiError('同一目录下已存在同名文件夹：' + nm, 409, { existing: dupFolder, path: idx.pathOf(dupFolder) });
    const dup = kids.find(x => !x.trashed && x.name === nm && kindOf(x) !== 'folder');
    if (dup) item = dup;
    else {
      const id = crypto.randomBytes(8).toString('hex');
      const mime = String(a.mime || guessMime(nm)).slice(0, 128);
      const created = await apiJson(api, 'POST', '/files', { json: { id, name: nm, kind: 'file', parent: parentId, size: 0, mime } });
      items = await allItems(api); idx = buildIndex(items);
      item = (created && created.id ? (idx.byId.get(created.id) || created) : idx.byId.get(id)) || { id, name: nm, kind: 'file', parent: parentId, mime };
    }
  }
  const mime = String(a.mime || item.mime || guessMime(a.name || item.name)).slice(0, 128);
  await apiJson(api, 'POST', '/files/' + encodeURIComponent(item.id) + '/uploads', { json: { size: buf.length, parts: 1, mime } });
  const partRes = await api('PUT', '/uploads/' + encodeURIComponent(item.id) + '/parts/0', { raw: buf, contentType: 'application/octet-stream' });
  if (!partRes.ok) throw new ApiError(errorText(partRes), partRes.status, partRes.json);
  const done = await apiJson(api, 'POST', '/uploads/' + encodeURIComponent(item.id) + '/complete', { json: {} });
  items = await allItems(api); idx = buildIndex(items);
  const fresh = idx.byId.get(item.id) || item;
  return { item: describeItem(fresh, idx), completed: done, uploadedBytes: buf.length };
}

async function readFile(api, args) {
  const items = await allItems(api);
  const idx = buildIndex(items);
  const it = resolveSingleItem(items, idx, args, { allowTrashed: true });
  if (kindOf(it) === 'folder') throw new ApiError('不能读取文件夹内容，请使用 yunshu_list_files 或 yunshu_tree', 400);
  const maxBytes = Math.max(1024, Math.min(MAX_READ_BYTES, Number(args.max_bytes) || 262144));
  const r = await api('GET', '/files/' + encodeURIComponent(it.id) + '/content', { headers: { Range: 'bytes=0-' + (maxBytes - 1), Accept: '*/*' } });
  if (!r.ok && r.status !== 206) throw new ApiError(errorText(r), r.status, r.json);
  const mime = String(r.headers['content-type'] || it.mime || guessMime(it.name)).split(';')[0];
  const mode = args.encoding === 'base64' ? 'base64' : args.encoding === 'text' ? 'text' : (isTextLike(mime, it.name) ? 'text' : 'base64');
  const size = Number(it.size) || r.buffer.length;
  const truncated = r.status === 206 && size > r.buffer.length;
  return {
    id: it.id, name: it.name, path: idx.pathOf(it), mime, size,
    returned_bytes: r.buffer.length, truncated, encoding: mode,
    content: mode === 'text' ? r.buffer.toString('utf8') : r.buffer.toString('base64'),
  };
}

async function getFile(api, a) {
  const items = await allItems(api);
  const idx = buildIndex(items);
  if (a.path !== undefined && a.path !== null && String(a.path).trim() !== '') return describeItem(idx.findByPath(String(a.path).trim(), { includeTrashed: true }), idx);
  if (a.id) {
    const it = idx.byId.get(String(a.id));
    if (!it) throw new ApiError('文件不存在：' + a.id, 404);
    return describeItem(it, idx);
  }
  if (a.name) {
    const s = String(a.name).trim();
    if (s.includes('/')) return describeItem(idx.findByPath(s, { includeTrashed: true }), idx);
    const hits = items.filter(x => x && !x.trashed && x.name === s);
    if (!hits.length) throw new ApiError('未找到名为「' + s + '」的项目', 404);
    if (hits.length > 1) {
      return {
        ambiguous: true, query: s,
        message: '找到 ' + hits.length + ' 个同名项目，请改用 path 或 id 精确定位',
        candidates: hits.map(x => ({ id: x.id, name: x.name, kind: kindOf(x), path: idx.pathOf(x), size: Number(x.size) || 0, modified: x.modified || '' })),
      };
    }
    return describeItem(hits[0], idx);
  }
  throw new ApiError('需要提供 id、path 或 name', 400);
}

async function listFiles(api, args) {
  const a = args || {};
  const items = await allItems(api);
  const idx = buildIndex(items);
  const folder = folderFromArgs(idx, a);
  const trashedOnly = a.trashed === true;
  const includeTrashed = trashedOnly || a.include_trashed === true;
  const recursive = a.recursive === true;
  let list = items.slice();
  if (trashedOnly) list = list.filter(it => !!it.trashed);
  else if (!includeTrashed) list = list.filter(it => !it.trashed);
  list = list.filter(it => recursive ? inFolderScope(idx, it, folder, true) : (it.parent || 'root') === folder.id);
  const f = makeItemFilter(idx, a);
  list = list.filter(f.filter);
  const sort = String(a.sort || (recursive ? 'path' : 'name')).toLowerCase();
  const foldersFirst = a.folders_first === undefined ? (!a.sort || sort === 'name' || sort === 'kind') : a.folders_first === true;
  const order = a.order === 'desc' ? 'desc' : a.order === 'asc' ? 'asc' : (sort === 'modified' || sort === 'size' ? 'desc' : 'asc');
  list = list.slice().sort((x, y) => cmpItems(idx, x, y, sort, order, foldersFirst));
  const total = list.length;
  const limit = Math.max(1, Math.min(500, Number(a.limit) || 100));
  const offset = Math.max(0, Number(a.offset) || 0);
  const folderPath = folder.id === 'root' ? '/' : idx.pathOf(folder);
  const page = list.slice(offset, offset + limit).map(it => itemSummary(it, idx, recursive ? { relativeTo: folderPath } : {}));
  const out = {
    folder: { id: folder.id || 'root', name: folder.id === 'root' ? '根目录' : folder.name, path: folderPath },
    path: folderPath, breadcrumbs: idx.breadcrumbsOf(folder), recursive,
    total, offset, limit, hasMore: offset + page.length < total,
    counts: { folders: list.filter(x => kindOf(x) === 'folder').length, files: list.filter(x => kindOf(x) !== 'folder').length },
    items: page,
  };
  if (Object.keys(f.desc).length) out.filters = f.desc;
  return out;
}

async function treeFiles(api, args) {
  const a = args || {};
  const items = await allItems(api);
  const idx = buildIndex(items);
  const start = folderFromArgs(idx, a);
  const maxDepth = Math.max(1, Math.min(6, Number(a.depth) || 3));
  const maxNodes = Math.max(1, Math.min(2000, Number(a.max_nodes) || 300));
  const includeFiles = a.include_files !== false;
  const includeTrashed = a.include_trashed === true;
  const hasFileFilter = !!(a.kind || a.type || a.name_contains || a.ext || typeof a.starred === 'boolean');
  const f = hasFileFilter ? makeItemFilter(idx, a) : null;
  let count = 0, truncated = false;
  const orderedChildren = id => idx.childrenOf(id).filter(x => includeTrashed || !x.trashed).sort((x, y) => {
    const fx = kindOf(x) === 'folder' ? 0 : 1, fy = kindOf(y) === 'folder' ? 0 : 1;
    if (fx !== fy) return fx - fy;
    return String(x.name || '').localeCompare(String(y.name || ''), 'zh-Hans-CN');
  });
  const build = (folder, remaining) => {
    if (remaining <= 0) return [];
    const out = [];
    for (const it of orderedChildren(folder.id)) {
      const isFolder = kindOf(it) === 'folder';
      if (!isFolder && (!includeFiles || (f && !f.filter(it)))) continue;
      if (count >= maxNodes) { truncated = true; break; }
      count++;
      const node = itemSummary(it, idx);
      if (isFolder) {
        const allKids = orderedChildren(it.id);
        if (remaining > 1) node.children = build(it, remaining - 1);
        else if (allKids.length) node.truncated = true;
      }
      out.push(node);
    }
    return out;
  };
  const startPath = start.id === 'root' ? '/' : idx.pathOf(start);
  const rootNode = {
    id: start.id || 'root', name: start.id === 'root' ? '根目录' : start.name, kind: 'folder', path: startPath,
    childCount: idx.childrenOf(start.id).filter(x => includeTrashed || !x.trashed).length,
    children: build(start, maxDepth),
  };
  return { path: startPath, breadcrumbs: idx.breadcrumbsOf(start), depth: maxDepth, max_nodes: maxNodes, nodes: count, truncated, root: rootNode };
}

async function searchFiles(api, a) {
  const items = await allItems(api);
  const idx = buildIndex(items);
  const query = String(a.query !== undefined ? a.query : (a.q !== undefined ? a.q : '')).trim();
  let scopeFolder = null;
  if (a.path !== undefined && a.path !== null && String(a.path).trim() !== '') {
    const cand = idx.findByPath(String(a.path).trim(), { includeTrashed: a.include_trashed === true });
    if (kindOf(cand) !== 'folder') throw new ApiError('搜索范围 path 必须是文件夹：' + a.path, 400);
    scopeFolder = cand;
  } else if (a.folder_id) {
    scopeFolder = folderFromArgs(idx, { folder_id: a.folder_id }, { allowTrashed: a.include_trashed === true });
  }
  const recursive = a.recursive !== false;
  const trashedOnly = a.trashed === true;
  const includeTrashed = trashedOnly || a.include_trashed === true || (!!scopeFolder && !!scopeFolder.trashed);
  const f = makeItemFilter(idx, a);
  const scopeContains = it => (scopeFolder ? inFolderScope(idx, it, scopeFolder, recursive) : true);
  const trashOk = it => trashedOnly ? !!it.trashed : (includeTrashed ? true : !it.trashed);
  let results = [], scanned = 0, scanTotal = 0, indexInfo = null;
  if (query) {
    const MAX_SCAN = 1000;
    let offset = 0;
    while (scanned < MAX_SCAN) {
      const reqLimit = Math.min(100, MAX_SCAN - scanned);
      const data = await apiJson(api, 'GET', '/search' + qs({ q: query, limit: reqLimit, offset, includeTrashed: includeTrashed ? '1' : undefined }));
      if (offset === 0) { scanTotal = Number(data.total) || 0; indexInfo = data.index || null; }
      const rows = Array.isArray(data.results) ? data.results : [];
      if (!rows.length) break;
      scanned += rows.length;
      for (const row of rows) {
        const it = idx.byId.get(row.id) || row;
        if (!scopeContains(it) || !trashOk(it) || !f.filter(it)) continue;
        const entry = Object.assign(itemSummary(it, idx), { snippet: row.snippet || '', match: row.match || 'name' });
        if (Array.isArray(row.snippetRanges) && row.snippetRanges.length) entry.snippetRanges = row.snippetRanges;
        results.push(entry);
      }
      if (!data.hasMore || rows.length < reqLimit) break;
      offset += rows.length;
    }
  } else {
    for (const it of items) {
      if (!scopeContains(it) || !trashOk(it) || !f.filter(it)) continue;
      results.push(Object.assign(itemSummary(it, idx), { match: 'filter', snippet: '' }));
    }
  }
  const explicitSort = a.sort ? String(a.sort).toLowerCase() : '';
  if (explicitSort) {
    const sort = explicitSort === 'relevance' ? 'modified' : explicitSort;
    const order = a.order === 'asc' || a.order === 'desc' ? a.order : (sort === 'modified' || sort === 'size' ? 'desc' : 'asc');
    results = results.slice().sort((x, y) => cmpItems(idx, x, y, sort, order, false));
  } else if (!query) {
    results = results.slice().sort((x, y) => cmpItems(idx, x, y, 'modified', 'desc', false));
  }
  const total = results.length;
  const limit = Math.max(1, Math.min(100, Number(a.limit) || 20));
  const offset = Math.max(0, Number(a.offset) || 0);
  const page = results.slice(offset, offset + limit);
  const scope = scopeFolder ? { id: scopeFolder.id === 'root' ? 'root' : scopeFolder.id, name: scopeFolder.id === 'root' ? '根目录' : scopeFolder.name, path: scopeFolder.id === 'root' ? '/' : idx.pathOf(scopeFolder), recursive } : null;
  const out = { query, scope, total, offset, limit, hasMore: offset + page.length < total, results: page };
  if (Object.keys(f.desc).length) out.filters = f.desc;
  if (query) {
    out.scanned = scanned;
    if (scanTotal > scanned) out.scan_total = scanTotal;
    if (scanTotal > scanned || scanned >= 1000) out.scan_truncated = scanTotal > scanned;
    if (indexInfo) out.index = { documents: indexInfo.documents, terms: indexInfo.terms };
  }
  return out;
}

function buildToolResult(result, special) {
  if (special) return special;
  let structured = result;
  if (result === null || typeof result !== 'object') structured = { value: result };
  let text = typeof result === 'string' ? result : JSON.stringify(result, null, 2);
  if (text == null) text = '';
  if (text.length > MAX_TEXT_RESULT) text = text.slice(0, MAX_TEXT_RESULT) + '\n…（结果过长已截断，完整内容请缩小查询范围）';
  return { content: [{ type: 'text', text }], structuredContent: structured };
}

const TOOL_DEFS = [
  {
    name: 'yunshu_list_files', title: '浏览目录', description: '浏览目录找文件（推荐先用它，不必猜 ID 或只靠字符串搜索）：按 path（如 "/"、"/项目/设计"）或 folder_id 列出直接子项，返回 folder、path、breadcrumbs 与每项完整 path；支持文件夹优先排序，以及 kind/ext/name_contains/收藏/回收站/时间/大小过滤、recursive 递归与分页。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      path: { type: 'string', description: '目录路径，例如 "/"、"/项目/设计"（推荐；不填则用 folder_id 或根目录）' },
      folder_id: { type: 'string', description: '父文件夹 ID；root 为根目录（兼容旧调用）' },
      kind: { type: 'string', description: 'folder / file / doc / image / video / audio / code / archive / pdf / sheet / slide / fig / other；doc 含 pdf/sheet/slide' },
      ext: { type: 'string', description: '扩展名过滤，如 md 或 jpg,png' },
      name_contains: { type: 'string', description: '名称包含的子串（不区分大小写）' },
      starred: { type: 'boolean' }, trashed: { type: 'boolean', description: 'true 只看回收站' }, include_trashed: { type: 'boolean', description: '是否把回收站项目也包含进来（默认不含）' },
      recursive: { type: 'boolean', default: false, description: 'true 递归列出所有后代（附 relative_path 相对路径）' },
      modified_after: { type: 'string', description: '修改时间下限：ISO 日期或 7d / 24h / 30m 这类相对时间' },
      modified_before: { type: 'string', description: '修改时间上限：ISO 日期或相对时间' },
      size_min: { type: 'string', description: '大小下限，如 10MB、500KB' }, size_max: { type: 'string' },
      sort: { type: 'string', enum: ['name', 'modified', 'size', 'kind', 'path'], default: 'name' },
      order: { type: 'string', enum: ['asc', 'desc'] },
      folders_first: { type: 'boolean', default: true, description: '是否文件夹优先（默认 true）' },
      limit: { type: 'integer', minimum: 1, maximum: 500, default: 100 }, offset: { type: 'integer', minimum: 0, default: 0 },
    } },
  },
  {
    name: 'yunshu_get_file', title: '查看文件详情', description: '按 ID、path（如 "/项目/设计/方案.md"）或名称查看详情；返回完整 path、breadcrumbs、父目录与文件夹子项计数/预览。同名项目会返回 candidates 供消歧。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      id: { type: 'string' }, path: { type: 'string', description: '完整路径，如 "/项目/设计/方案.md"' }, name: { type: 'string', description: '名称；重名时会返回 candidates，不会猜测' },
    } },
  },
  {
    name: 'yunshu_search_files', title: '搜索文件', description: '搜索文件名、路径与已索引正文，支持 type:/tag:/is:/size: 语法；还可按目录范围（path/folder_id）、kind/ext/tag/glob/名称/路径/收藏/共享/修改时间/大小过滤并排序。query 可留空（仅按过滤条件找，如最近修改的图片）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      query: { type: 'string', description: '关键词（可留空，仅使用过滤条件）；支持云枢搜索语法 type:doc、tag:项目、is:star 等' },
      path: { type: 'string', description: '限定搜索的目录路径，如 "/项目"（默认搜索全部）' }, folder_id: { type: 'string', description: '限定搜索的目录 ID' },
      recursive: { type: 'boolean', default: true, description: '是否包含子目录（默认 true）' },
      kind: { type: 'string', description: 'folder / file / doc / image / video / audio / code / archive / pdf / sheet / slide / fig / other' },
      ext: { type: 'string', description: '扩展名，如 md 或 jpg,png' },
      tag: { type: 'string', description: '标签（逗号分隔多个）' },
      glob: { type: 'string', description: '通配符过滤：无 / 匹配文件名（如 "*.md"、"报告-?.pdf"）；含 / 匹配完整路径（如 "/项目/**/*.md"）' },
      name_contains: { type: 'string' }, path_contains: { type: 'string' },
      starred: { type: 'boolean' }, shared: { type: 'boolean' },
      modified_after: { type: 'string', description: '修改时间下限：ISO 日期或 7d / 24h / 30m' }, modified_before: { type: 'string' },
      size_min: { type: 'string', description: '大小下限，如 10MB' }, size_max: { type: 'string' },
      trashed: { type: 'boolean', description: 'true 只搜回收站' }, include_trashed: { type: 'boolean' },
      sort: { type: 'string', enum: ['relevance', 'name', 'modified', 'size', 'kind', 'path'], default: 'relevance' },
      order: { type: 'string', enum: ['asc', 'desc'] },
      limit: { type: 'integer', minimum: 1, maximum: 100, default: 20 }, offset: { type: 'integer', minimum: 0, default: 0 },
    } },
  },
  {
    name: 'yunshu_tree', title: '查看目录树', description: '一次性查看某目录的层级结构（文件夹优先），适合先了解整体布局再定位文件；可控制 path、depth（默认 3 层）、max_nodes、是否包含文件，并可按 kind/ext/name_contains/收藏过滤文件（文件夹始终保留用于导航）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      path: { type: 'string', description: '起始目录路径，默认 "/"' }, folder_id: { type: 'string' },
      depth: { type: 'integer', minimum: 1, maximum: 6, default: 3 }, max_nodes: { type: 'integer', minimum: 1, maximum: 2000, default: 300 },
      include_files: { type: 'boolean', default: true }, include_trashed: { type: 'boolean' },
      kind: { type: 'string', description: '只显示匹配类型的文件（文件夹始终保留）' }, ext: { type: 'string' }, name_contains: { type: 'string' }, starred: { type: 'boolean' },
    } },
  },
  {
    name: 'yunshu_read_file', title: '读取文件内容', description: '读取文件内容：可按 id、path 或 name 读取；文本类返回 UTF-8 文本，二进制返回 base64（默认只取前 256 KiB，可调 max_bytes）。同名文件请改用 path 或 id。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      id: { type: 'string' }, path: { type: 'string', description: '完整路径，如 "/项目/说明.md"' }, name: { type: 'string' },
      encoding: { type: 'string', enum: ['auto', 'text', 'base64'], default: 'auto' },
      max_bytes: { type: 'integer', minimum: 1024, maximum: MAX_READ_BYTES, default: 262144 },
    } },
  },
  {
    name: 'yunshu_file_versions', title: '查看历史版本', description: '列出文件的历史版本记录（按 id 或 path 定位）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: { id: { type: 'string' }, path: { type: 'string' } } },
  },
  {
    name: 'yunshu_restore_version', title: '还原历史版本', description: '将文件内容还原到指定历史版本（按 id 或 path 定位）。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['version_id'], properties: { id: { type: 'string' }, path: { type: 'string' }, version_id: { type: 'string' } } },
  },
  {
    name: 'yunshu_storage_overview', title: '存储与统计', description: '查看当前空间用量、账户配额、宿主磁盘真实可用空间与项目统计（/storage/overview 与 /me）；容量以本次实时返回值为准，不假设固定值。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_create_folder', title: '新建文件夹', description: '在指定父目录下新建文件夹；支持 name+parent（ID）或 name+parent_path（路径），也可直接用 path 指定新文件夹完整路径（如 "/项目/新目录"）；create_parents=true 时自动补齐缺失的上级目录。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      name: { type: 'string', description: '文件夹名（使用 path 时可省略）' },
      parent: { type: 'string', description: '父文件夹 ID，默认 root' },
      parent_path: { type: 'string', description: '父文件夹路径，如 "/项目"（与 parent 二选一）' },
      path: { type: 'string', description: '新文件夹的完整路径，如 "/项目/新目录"（优先于 name/parent）' },
      create_parents: { type: 'boolean', default: false, description: '路径中缺失的上级目录是否自动创建（默认 false）' },
    } },
  },
  {
    name: 'yunshu_write_file', title: '写入文件', description: '新建或覆盖写入文件内容（UTF-8 文本或 base64，单次 ≤16 MiB）。可按 id 覆盖、path 指定完整文件路径（已存在则覆盖、不存在则新建、缺失上级目录时需 create_parents=true），或 name+parent/parent_path 新建（同名自动覆盖）。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['content'], properties: {
      id: { type: 'string', description: '已有文件 ID；不传则按 path 或 name+parent 新建/覆盖' },
      path: { type: 'string', description: '完整文件路径，如 "/项目/说明.md"（优先于 name/parent）' },
      name: { type: 'string' }, parent: { type: 'string', description: '新建时的父文件夹 ID，默认 root' },
      parent_path: { type: 'string', description: '新建时的父文件夹路径，如 "/项目"' },
      create_parents: { type: 'boolean', default: false, description: 'path/parent_path 中缺失的上级目录是否自动创建' },
      content: { type: 'string' }, encoding: { type: 'string', enum: ['utf8', 'base64'], default: 'utf8' }, mime: { type: 'string' },
    } },
  },
  {
    name: 'yunshu_move_items', title: '移动项目', description: '把文件/文件夹移动到目标文件夹；用 ids 或 paths 指定项目（至少一项），目标用 parent（ID）或 parent_path（目录路径）。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      ids: { type: 'array', items: { type: 'string' }, minItems: 1, maxItems: 200 },
      paths: { type: 'array', items: { type: 'string' }, minItems: 1, maxItems: 200, description: '待移动项目的完整路径（与 ids 可同时使用）' },
      parent: { type: 'string', description: '目标文件夹 ID；root 为根目录' },
      parent_path: { type: 'string', description: '目标文件夹路径，如 "/归档"（提供此项时优先于 parent）' },
      on_conflict: { type: 'string', enum: ['rename', 'skip', 'overwrite'], default: 'rename' },
    } },
  },
  {
    name: 'yunshu_rename_item', title: '重命名', description: '重命名单个文件或文件夹（用 id、path 或 name 定位，重名时必须用 id/path）。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['name'], properties: {
      id: { type: 'string' }, path: { type: 'string', description: '项目完整路径，如 "/项目/旧名.md"' }, name: { type: 'string', description: '新名称' },
    } },
  },
  {
    name: 'yunshu_star_items', title: '收藏/取消收藏', description: '批量收藏或取消收藏文件（用 ids 或 paths 指定）。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['star'], properties: {
      ids: { type: 'array', items: { type: 'string' }, maxItems: 200 }, paths: { type: 'array', items: { type: 'string' }, maxItems: 200 }, star: { type: 'boolean' },
    } },
  },
  {
    name: 'yunshu_trash_items', title: '移入回收站', description: '批量把项目移入回收站（可还原；用 ids 或 paths 指定）。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      ids: { type: 'array', items: { type: 'string' }, maxItems: 200 }, paths: { type: 'array', items: { type: 'string' }, maxItems: 200 },
    } },
  },
  {
    name: 'yunshu_restore_items', title: '从回收站还原', description: '批量把回收站项目还原到原位置（用 ids 或 paths 指定）。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      ids: { type: 'array', items: { type: 'string' }, maxItems: 200 }, paths: { type: 'array', items: { type: 'string' }, maxItems: 200 },
    } },
  },
  {
    name: 'yunshu_delete_items', title: '永久删除', description: '永久删除项目（不可恢复）。必须传 confirm=true 明确确认；用 ids 或 paths 指定项目。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['confirm'], properties: {
      ids: { type: 'array', items: { type: 'string' }, maxItems: 200 }, paths: { type: 'array', items: { type: 'string' }, maxItems: 200 },
      confirm: { type: 'boolean', description: '必须为 true' },
    } },
  },
  {
    name: 'yunshu_create_share', title: '创建分享', description: '为一个或多个项目创建/更新分享链接，支持权限、提取码、有效期、访问上限等；用 ids 或 paths 指定项目。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      ids: { type: 'array', items: { type: 'string' }, minItems: 1 },
      paths: { type: 'array', items: { type: 'string' }, minItems: 1, description: '待分享项目的完整路径（与 ids 可同时使用）' },
      perm: { type: 'string', enum: ['view', 'download', 'edit', 'drop'], default: 'download' },
      code: { type: 'string', description: '提取码，留空则无提取码' }, expiry_days: { type: 'integer', minimum: 0, maximum: 365, default: 7 },
      max_access: { type: 'integer', minimum: 0, description: '最大访问次数，0 不限' }, name: { type: 'string' },
      allow_comments: { type: 'boolean' }, require_login: { type: 'boolean' }, slug: { type: 'string', description: '自定义短链（4-32 位字母数字）' },
      drop_max_bytes: { type: 'integer' }, drop_max_files: { type: 'integer' },
    } },
  },
  {
    name: 'yunshu_list_shares', title: '列出分享', description: '列出当前空间的分享链接。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_get_share', title: '分享详情与统计', description: '查看单个分享的配置、访问统计与最近事件。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['slug'], properties: { slug: { type: 'string' }, limit: { type: 'integer', minimum: 1, maximum: 500, default: 50 } } },
  },
  {
    name: 'yunshu_delete_share', title: '取消分享', description: '删除/撤销一个分享链接。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['slug'], properties: { slug: { type: 'string' } } },
  },
  {
    name: 'yunshu_ai_search', title: 'AI 全文检索', description: '使用云枢本地 TF-IDF 全文索引检索文档。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['query'], properties: { query: { type: 'string' }, limit: { type: 'integer', minimum: 1, maximum: 20, default: 8 } } },
  },
  {
    name: 'yunshu_ai_ask', title: '向文档提问', description: '基于本地已索引文档原文抽取答案，不调用外部模型。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['question'], properties: { question: { type: 'string' } } },
  },
  {
    name: 'yunshu_ai_summary', title: '文档摘要', description: '生成指定文件的本地抽取式摘要。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['id'], properties: { id: { type: 'string' } } },
  },
  {
    name: 'yunshu_admin_stats', title: '空间统计', description: '查看管理统计信息（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_admin_users', title: '用户列表', description: '列出所有成员账户、角色与容量（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_admin_audit', title: '查询审计日志', description: '查询审计日志，可按关键词/用户/方法/状态/时间范围过滤（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      q: { type: 'string' }, actor: { type: 'string' }, method: { type: 'string' }, status: { type: 'string' },
      from: { type: 'string' }, to: { type: 'string' }, limit: { type: 'integer', minimum: 1, maximum: 200, default: 50 }, offset: { type: 'integer', minimum: 0, default: 0 },
    } },
  },
  {
    name: 'yunshu_list_downloads', title: '传输/下载队列', description: '查看下载队列与传输任务。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_list_external_tools', title: '外部 MCP 工具清单', description: '列出已接入的外部 MCP 服务器及其暴露的工具（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: true },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_call_external_tool', title: '调用外部 MCP 工具', description: '调用已配置的外部 MCP 服务器上的工具（管理员）。',
    annotations: { readOnlyHint: false, openWorldHint: true },
    inputSchema: { type: 'object', required: ['server_id', 'tool'], properties: {
      server_id: { type: 'string' }, tool: { type: 'string' }, arguments: { type: 'object', additionalProperties: true },
    } },
  },
  {
    name: 'yunshu_list_external_resources', title: '外部 MCP 资源清单', description: '列出已接入的外部 MCP 服务器通过 resources/list 暴露的资源（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: true },
    inputSchema: { type: 'object', properties: { server_id: { type: 'string', description: '可选：只看某个服务器' } } },
  },
  {
    name: 'yunshu_read_external_resource', title: '读取外部 MCP 资源', description: '读取指定外部 MCP 服务器上的一个资源 URI（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: true },
    inputSchema: { type: 'object', required: ['server_id', 'uri'], properties: { server_id: { type: 'string' }, uri: { type: 'string' } } },
  },
  {
    name: 'yunshu_list_external_prompts', title: '外部 MCP 提示词清单', description: '列出已接入的外部 MCP 服务器通过 prompts/list 暴露的提示词模板（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: true },
    inputSchema: { type: 'object', properties: { server_id: { type: 'string', description: '可选：只看某个服务器' } } },
  },
  {
    name: 'yunshu_get_external_prompt', title: '获取外部 MCP 提示词', description: '按名称获取指定外部 MCP 服务器上的提示词消息（管理员）。',
    annotations: { readOnlyHint: true, openWorldHint: true },
    inputSchema: { type: 'object', required: ['server_id', 'name'], properties: { server_id: { type: 'string' }, name: { type: 'string' }, arguments: { type: 'object', additionalProperties: true } } },
  },
  {
    name: 'yunshu_api_request', title: '通用 API 请求', description: '管理员高级逃生舱：直接调用云枢内部 REST API（JSON），覆盖本列表未单独封装的接口，例如用户管理、设置、回收站清理等。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['method', 'path'], properties: {
      method: { type: 'string', enum: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] },
      path: { type: 'string', description: '以 / 开头的站内 API 路径，可带查询串，如 /admin/spaces' },
      body: { type: 'object', description: 'JSON 请求体（GET 不需要）' },
    } },
  },
];
const TOOL_MAP = new Map(TOOL_DEFS.map(t => [t.name, t]));

const PROMPTS = [
  { name: 'summarize_file', title: '总结云枢文件', description: '用云枢 AI 摘要与读取工具总结指定文件。', arguments: [{ name: 'id', description: '文件 ID', required: true }] },
  { name: 'find_file', title: '查找云枢文件', description: '在云枢网盘中搜索并整理相关文件。', arguments: [{ name: 'query', description: '搜索关键词', required: true }] },
  { name: 'share_file', title: '生成分享链接', description: '为指定文件创建受控分享链接。', arguments: [{ name: 'id', description: '文件 ID', required: true }, { name: 'days', description: '有效天数', required: false }] },
];

async function runTool(name, args, ctx) {
  const api = ctx.api;
  const a = (args && typeof args === 'object' && !Array.isArray(args)) ? args : {};
  switch (name) {
    case 'yunshu_list_files': return buildToolResult(await listFiles(api, a));
    case 'yunshu_get_file': return buildToolResult(await getFile(api, a));
    case 'yunshu_search_files': return buildToolResult(await searchFiles(api, a));
    case 'yunshu_tree': return buildToolResult(await treeFiles(api, a));
    case 'yunshu_read_file': {
      const out = await readFile(api, a);
      const meta = Object.assign({}, out); delete meta.content;
      if (out.encoding === 'text') {
        return { content: [{ type: 'text', text: out.content }], structuredContent: meta };
      }
      return buildToolResult(out);
    }
    case 'yunshu_file_versions': {
      const items = await allItems(api); const idx = buildIndex(items);
      const it = resolveSingleItem(items, idx, a);
      return buildToolResult(await apiJson(api, 'GET', '/files/' + encodeURIComponent(it.id) + '/versions'));
    }
    case 'yunshu_restore_version': {
      const items = await allItems(api); const idx = buildIndex(items);
      const it = resolveSingleItem(items, idx, a);
      return buildToolResult(await apiJson(api, 'POST', '/files/' + encodeURIComponent(it.id) + '/versions/' + encodeURIComponent(a.version_id) + '/restore', { json: {} }));
    }
    case 'yunshu_storage_overview': {
      const [overview, me] = await Promise.all([apiJson(api, 'GET', '/storage/overview'), apiJson(api, 'GET', '/me')]);
      return buildToolResult({ overview, me });
    }
    case 'yunshu_create_folder': return buildToolResult(await createFolder(api, a));
    case 'yunshu_write_file': return buildToolResult(await writeFile(api, a));
    case 'yunshu_move_items': {
      const items = await allItems(api); const idx = buildIndex(items);
      const ids = resolveIdsArgs(items, idx, a);
      const parent = resolveParentFolder(idx, a);
      return buildToolResult(await batch(api, { action: 'move', ids, parent: parent.id, onConflict: a.on_conflict || 'rename' }));
    }
    case 'yunshu_rename_item': {
      const items = await allItems(api); const idx = buildIndex(items);
      const target = resolveSingleItem(items, idx, a);
      const nm = validNameArg(a.name);
      return buildToolResult(await batch(api, { action: 'rename', ids: [target.id], names: { [target.id]: nm }, onConflict: 'rename' }));
    }
    case 'yunshu_star_items': {
      const items = await allItems(api); const idx = buildIndex(items);
      const ids = resolveIdsArgs(items, idx, a);
      return buildToolResult(await batch(api, { action: a.star ? 'star' : 'unstar', ids }));
    }
    case 'yunshu_trash_items': {
      const items = await allItems(api); const idx = buildIndex(items);
      return buildToolResult(await batch(api, { action: 'trash', ids: resolveIdsArgs(items, idx, a) }));
    }
    case 'yunshu_restore_items': {
      const items = await allItems(api); const idx = buildIndex(items);
      return buildToolResult(await batch(api, { action: 'restore', ids: resolveIdsArgs(items, idx, a) }));
    }
    case 'yunshu_delete_items': {
      if (a.confirm !== true) throw new ApiError('永久删除必须传 confirm=true 明确确认', 400);
      const items = await allItems(api); const idx = buildIndex(items);
      const ids = resolveIdsArgs(items, idx, a);
      // 服务端永久删除只接受回收站内项目：先移入回收站再删除（confirm=true 已确认），避免“看似成功实际 failed”
      await batch(api, { action: 'trash', ids });
      const del = await batch(api, { action: 'delete', ids });
      if (del && Number(del.failed) > 0) throw new ApiError('部分项目永久删除失败（可能仍在回收站或被占用）', 409, del);
      return buildToolResult(del);
    }
    case 'yunshu_create_share': {
      const items = await allItems(api); const idx = buildIndex(items);
      const ids = resolveIdsArgs(items, idx, a);
      const body = { ids, perm: a.perm || 'download', code: a.code || '', expiryDays: a.expiry_days === undefined ? 7 : a.expiry_days };
      if (a.max_access !== undefined) body.maxAccess = a.max_access;
      if (a.name !== undefined) body.name = a.name;
      if (a.allow_comments !== undefined) body.allowComments = a.allow_comments;
      if (a.require_login !== undefined) body.requireLogin = a.require_login;
      if (a.slug) body.slug = a.slug;
      if (a.drop_max_bytes !== undefined) body.dropMaxBytes = a.drop_max_bytes;
      if (a.drop_max_files !== undefined) body.dropMaxFiles = a.drop_max_files;
      const share = await apiJson(api, 'POST', '/shares', { json: body });
      const path = '/s/' + share.slug + (share.code ? '?code=' + encodeURIComponent(share.code) : '');
      return buildToolResult({ share, path, webPath: '/?share=' + encodeURIComponent(share.slug) + (share.code ? '&code=' + encodeURIComponent(share.code) : '') });
    }
    case 'yunshu_list_shares': return buildToolResult(await apiJson(api, 'GET', '/shares'));
    case 'yunshu_get_share': return buildToolResult(await apiJson(api, 'GET', '/shares/' + encodeURIComponent(a.slug) + '/stats' + qs({ limit: a.limit || 50 })));
    case 'yunshu_delete_share': {
      const r = await api('DELETE', '/shares/' + encodeURIComponent(a.slug));
      if (!r.ok) throw new ApiError(errorText(r), r.status, r.json);
      return buildToolResult({ ok: true, deleted: a.slug });
    }
    case 'yunshu_ai_search': return buildToolResult(await apiJson(api, 'POST', '/ai/search', { json: { query: a.query, limit: a.limit || 8 } }));
    case 'yunshu_ai_ask': return buildToolResult(await apiJson(api, 'POST', '/ai/ask', { json: { question: a.question } }));
    case 'yunshu_ai_summary': return buildToolResult(await apiJson(api, 'GET', '/ai/summary' + qs({ id: a.id })));
    case 'yunshu_admin_stats': return buildToolResult(await apiJson(api, 'GET', '/admin/stats'));
    case 'yunshu_admin_users': return buildToolResult(await apiJson(api, 'GET', '/admin/users'));
    case 'yunshu_admin_audit':
      return buildToolResult(await apiJson(api, 'GET', '/admin/audit/query' + qs({
        q: a.q, actor: a.actor, method: a.method, status: a.status, from: a.from, to: a.to, limit: a.limit || 50, offset: a.offset || 0,
      })));
    case 'yunshu_list_downloads': return buildToolResult(await apiJson(api, 'GET', '/downloads'));
    case 'yunshu_list_external_tools': return buildToolResult(await apiJson(api, 'GET', '/mcp-tools'));
    case 'yunshu_call_external_tool':
      return buildToolResult(await apiJson(api, 'POST', '/mcp-servers/' + encodeURIComponent(a.server_id) + '/call', { json: { tool: a.tool, arguments: a.arguments || {} } }));
    case 'yunshu_list_external_resources':
      return buildToolResult(await apiJson(api, 'GET', '/mcp-tools/resources' + qs({ server_id: a.server_id })));
    case 'yunshu_read_external_resource':
      return buildToolResult(await apiJson(api, 'POST', '/mcp-servers/' + encodeURIComponent(a.server_id) + '/resources/read', { json: { uri: a.uri } }));
    case 'yunshu_list_external_prompts':
      return buildToolResult(await apiJson(api, 'GET', '/mcp-tools/prompts' + qs({ server_id: a.server_id })));
    case 'yunshu_get_external_prompt':
      return buildToolResult(await apiJson(api, 'POST', '/mcp-servers/' + encodeURIComponent(a.server_id) + '/prompts/get', { json: { name: a.name, arguments: a.arguments || {} } }));
    case 'yunshu_api_request': {
      const method = String(a.method || 'GET').toUpperCase();
      if (!['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) throw new ApiError('不支持的 HTTP 方法', 400);
      let p = String(a.path || '');
      if (!p.startsWith('/') || p.startsWith('//')) throw new ApiError('path 必须以单个 / 开头', 400);
      if (/^\/mcp(?:\/|$)/.test(p)) throw new ApiError('禁止通过通用请求递归访问 /mcp', 400);
      if (/^\/auth(?:\/|$)/.test(p)) throw new ApiError('禁止通过通用请求访问 /auth', 400);
      if (/^\/dav(?:\/|$)/.test(p)) throw new ApiError('WebDAV 请使用专用客户端', 400);
      const r = await api(method, p, method === 'GET' ? undefined : { json: a.body === undefined ? {} : a.body });
      if (!r.ok) throw new ApiError(errorText(r), r.status, r.json);
      return buildToolResult({ status: r.status, data: r.json !== null ? r.json : r.text });
    }
    default:
      throw new ApiError('未知工具：' + name, 404);
  }
}

const RESOURCE_TEMPLATES = [
  { uriTemplate: 'yunshu://file/{id}', name: '云枢文件内容', title: 'Yunshu file content', description: '按文件 ID 读取云枢文件正文（文本返回 UTF-8，二进制返回 base64，最多 1 MiB）。', mimeType: 'text/plain' },
  { uriTemplate: 'yunshu://folder/{id}', name: '云枢文件夹清单', title: 'Yunshu folder listing', description: '按文件夹 ID 列出直接子项（JSON，含 id、名称、类型、大小、修改时间）；根目录使用 root。', mimeType: 'application/json' },
];

function listToolDescriptors() {
  return TOOL_DEFS.map(t => {
    const out = { name: t.name, description: t.description, inputSchema: t.inputSchema };
    if (t.title) out.title = t.title;
    if (t.annotations) out.annotations = t.annotations;
    return out;
  });
}

async function listResources(api) {
  const items = await allItems(api);
  return items.filter(it => it && !it.trashed && it.kind !== 'folder').slice(0, 300).map(it => ({
    uri: 'yunshu://file/' + encodeURIComponent(it.id),
    name: it.name,
    title: it.name,
    mimeType: it.mime || guessMime(it.name),
    description: (it.kind || 'file') + ' · ' + (it.size || 0) + ' bytes',
  }));
}
async function readResource(api, uri) {
  const fm = String(uri || '').match(/^yunshu:\/\/file\/([^/?#]+)$/);
  if (fm) {
    const id = decodeURIComponent(fm[1]);
    const out = await readFile(api, { id, max_bytes: 1048576 });
    if (out.encoding === 'text') return { contents: [{ uri, mimeType: out.mime, text: out.content }] };
    return { contents: [{ uri, mimeType: out.mime, blob: out.content }] };
  }
  const dm = String(uri || '').match(/^yunshu:\/\/folder\/([^/?#]+)$/);
  if (dm) {
    const id = decodeURIComponent(dm[1]);
    const items = await allItems(api);
    let folder = null;
    if (id !== 'root') {
      folder = items.find(x => x && x.id === id && x.kind === 'folder' && !x.trashed);
      if (!folder) throw new ApiError('文件夹不存在：' + id, 404);
    }
    const children = items.filter(x => x && !x.trashed && (x.parent || 'root') === (id === 'root' ? 'root' : id)).slice(0, 500).map(x => ({
      id: x.id, name: x.name, kind: x.kind === 'folder' ? 'folder' : (x.kind || 'file'), parent: x.parent || 'root',
      size: x.size || 0, mime: x.mime || '', modified: x.modified || '', star: !!x.star,
    }));
    const payload = { id: id === 'root' ? 'root' : id, name: folder ? folder.name : '根目录', total: children.length, items: children };
    return { contents: [{ uri, mimeType: 'application/json', text: JSON.stringify(payload, null, 2) }] };
  }
  throw new ApiError('不支持的资源 URI：' + uri, 400);
}

async function completionValues(api, params) {
  const ref = params && params.ref && typeof params.ref === 'object' ? params.ref : {};
  const arg = params && params.argument && typeof params.argument === 'object' ? params.argument : {};
  const empty = { values: [], total: 0, hasMore: false };
  if (String(ref.type || '') !== 'ref/prompt') return empty;
  const pname = String(ref.name || ''), aname = String(arg.name || ''), prefix = String(arg.value == null ? '' : arg.value);
  if ((pname === 'summarize_file' || pname === 'share_file') && aname === 'id') {
    const items = await allItems(api);
    const files = items.filter(x => x && !x.trashed && x.kind !== 'folder');
    const low = prefix.toLowerCase();
    const hits = files.filter(x => !prefix || String(x.id).startsWith(prefix) || String(x.name || '').toLowerCase().startsWith(low));
    const values = hits.slice(0, 20).map(x => String(x.id));
    return { values, total: hits.length, hasMore: hits.length > values.length };
  }
  if (pname === 'share_file' && aname === 'days') {
    const values = ['1', '3', '7', '30'].filter(v => v.startsWith(prefix));
    return { values, total: values.length, hasMore: false };
  }
  return empty;
}

function jsonRpcError(id, code, message, data) {
  const err = { code, message };
  if (data !== undefined) err.data = data;
  return { jsonrpc: '2.0', id: id === undefined ? null : id, error: err };
}

async function handleRpc(msg, api, ctx = {}) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg)) return jsonRpcError(null, -32600, 'Invalid Request');
  const hasId = Object.prototype.hasOwnProperty.call(msg, 'id');
  const id = msg.id;
  if (!hasId) return null; // notification（含 notifications/initialized）
  const method = String(msg.method || '');
  const params = (msg.params && typeof msg.params === 'object') ? msg.params : {};
  try {
    switch (method) {
      case 'initialize': {
        const wanted = params.protocolVersion;
        return { jsonrpc: '2.0', id, result: {
          protocolVersion: PROTOCOL_VERSIONS.includes(wanted) ? wanted : DEFAULT_PROTOCOL,
          capabilities: { tools: { listChanged: false }, resources: { listChanged: false, subscribe: false }, prompts: { listChanged: false }, logging: {}, completions: {} },
          serverInfo: { name: SERVER_NAME, title: SERVER_TITLE, version: SERVER_VERSION },
          instructions: '云枢网盘 MCP：可读写文件、搜索、管理分享、查询审计与调用外部 MCP 工具。工具通过云枢 REST API 执行，遵守当前账号权限。找文件优先浏览目录：yunshu_list_files 传 path（如 "/项目/设计"）返回完整 path、breadcrumbs 与子项；想看整体结构用 yunshu_tree；不确定位置再用 yunshu_search_files（支持目录范围、kind/ext/tag/glob/时间/大小/收藏过滤与排序，query 可留空）。写文件/建目录/移动/重命名/批量操作都支持 path、paths、parent_path，不必先记 ID。',
        } };
      }
      case 'ping': return { jsonrpc: '2.0', id, result: {} };
      case 'tools/list': return { jsonrpc: '2.0', id, result: { tools: listToolDescriptors() } };
      case 'tools/call': {
        const name = String(params.name || '');
        if (!TOOL_MAP.has(name)) return jsonRpcError(id, -32602, 'Unknown tool: ' + name);
        try {
          const result = await runTool(name, params.arguments || {}, { api, ...ctx });
          return { jsonrpc: '2.0', id, result };
        } catch (e) {
          const message = String((e && e.message) || e);
          const errResult = { content: [{ type: 'text', text: '工具执行失败：' + message }], isError: true };
          if (e && e.status) errResult.structuredContent = { error: message, status: e.status, data: e.data || null };
          return { jsonrpc: '2.0', id, result: errResult };
        }
      }
      case 'resources/list': {
        const resources = await listResources(api);
        return { jsonrpc: '2.0', id, result: { resources } };
      }
      case 'resources/templates/list': return { jsonrpc: '2.0', id, result: { resourceTemplates: RESOURCE_TEMPLATES } };
      case 'resources/read': {
        const result = await readResource(api, params.uri);
        return { jsonrpc: '2.0', id, result };
      }
      case 'prompts/list': return { jsonrpc: '2.0', id, result: { prompts: PROMPTS } };
      case 'prompts/get': {
        const nm = String(params.name || '');
        const p = PROMPTS.find(x => x.name === nm);
        if (!p) return jsonRpcError(id, -32602, 'Unknown prompt: ' + nm);
        const args = params.arguments || {};
        let text = '';
        if (nm === 'summarize_file') text = '请使用 yunshu_ai_summary 和 yunshu_read_file 工具总结云枢文件（id: ' + (args.id || '') + '），先用 yunshu_ai_summary 获取摘要，再读取正文补充细节，并标注文件名称。';
        else if (nm === 'find_file') text = '请先用 yunshu_list_files 或 yunshu_tree 浏览云枢目录（优先用 path 而不是猜 ID 或只搜关键词），或用 yunshu_search_files 搜索「' + (args.query || '') + '」（可加 path、kind、ext、tag、modified_after、glob 等过滤），列出最相关文件（含 id、完整 path、类型、大小、修改时间），确认无误后再执行后续操作。';
        else if (nm === 'share_file') text = '请使用 yunshu_create_share 为云枢文件（id: ' + (args.id || '') + '）创建一个有效期 ' + (args.days || '7') + ' 天的下载分享链接，返回分享短链、提取码（如有）与访问说明。';
        return { jsonrpc: '2.0', id, result: { description: p.description, messages: [{ role: 'user', content: { type: 'text', text } }] } };
      }
      case 'logging/setLevel': return { jsonrpc: '2.0', id, result: {} };
      case 'completion/complete': return { jsonrpc: '2.0', id, result: { completion: await completionValues(api, params) } };
      default:
        return jsonRpcError(id, -32601, 'Method not found: ' + method);
    }
  } catch (e) {
    return jsonRpcError(id, -32603, String((e && e.message) || e), e && e.status ? { status: e.status, data: e.data || null } : undefined);
  }
}

async function handlePayload(payload, api, ctx) {
  if (Array.isArray(payload)) {
    if (!payload.length) return jsonRpcError(null, -32600, 'Invalid Request');
    const out = await Promise.all(payload.map(m => handleRpc(m, api, ctx)));
    return out.filter(Boolean);
  }
  return handleRpc(payload, api, ctx);
}

function writeJsonLine(obj) {
  try { process.stdout.write(JSON.stringify(obj) + '\n'); } catch (_) {}
}

async function runStdio(argv) {
  const args = Array.isArray(argv) ? argv.slice() : process.argv.slice(2);
  let url = process.env.YUNSHU_URL || '';
  let token = process.env.YUNSHU_TOKEN || '';
  let configPath = process.env.YUNSHU_CONFIG || '';
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a === '--url' && args[i + 1]) { url = args[++i]; }
    else if (a === '--token' && args[i + 1]) { token = args[++i]; }
    else if (a === '--config' && args[i + 1]) { configPath = args[++i]; }
    else if (a === '--help' || a === '-h') {
      process.stderr.write('云枢 MCP stdio 服务端\n用法: node mcp.js [--url http://127.0.0.1:8787] [--token <访问令牌>] [--config config.json]\n也可用环境变量 YUNSHU_URL / YUNSHU_TOKEN。\n');
      return;
    }
  }
  if (!url) {
    if (!configPath) {
      const fs = require('fs'); const path = require('path');
      const local = path.join(process.cwd(), 'config.json');
      if (fs.existsSync(local)) configPath = local;
    }
    if (configPath) {
      try {
        const fs = require('fs');
        const cfg = JSON.parse(fs.readFileSync(configPath, 'utf8'));
        const port = Number(cfg.port) || 8787;
        url = 'http://127.0.0.1:' + port;
        if (!token && cfg.token) token = String(cfg.token);
      } catch (e) { process.stderr.write('读取配置失败：' + String((e && e.message) || e) + '\n'); }
    }
  }
  if (!url) url = 'http://127.0.0.1:8787';
  if (!token) {
    process.stderr.write('云枢 MCP：缺少访问令牌。请设置 YUNSHU_TOKEN 或传 --token / --config。\n');
    process.exit(2);
  }
  let api;
  try { api = createFetchApi({ baseUrl: url, token }); }
  catch (e) { process.stderr.write(String((e && e.message) || e) + '\n'); process.exit(2); }
  process.stderr.write('云枢 MCP stdio 服务端已启动，目标：' + url + '\n');
  const readline = require('readline');
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  let pending = 0, inputClosed = false;
  const finishIfIdle = () => { if (inputClosed && pending === 0) process.exit(0); };
  rl.on('line', async line => {
    const trimmed = String(line || '').trim();
    if (!trimmed) return;
    let payload;
    try { payload = JSON.parse(trimmed); } catch (e) { writeJsonLine(jsonRpcError(null, -32700, 'Parse error')); return; }
    pending++;
    try {
      const out = await handlePayload(payload, api, { baseUrl: url });
      if (Array.isArray(out)) { if (out.length) writeJsonLine(out); }
      else if (out) writeJsonLine(out);
    } finally {
      pending--;
      finishIfIdle();
    }
  });
  rl.on('close', () => { inputClosed = true; finishIfIdle(); });
}

// ── 供 server.js 复用的 HTTP Streamable MCP 端点处理 ──
async function handleHttpRequest(req, res, { api, ownerId, principal }) {
  const method = String(req.method || 'GET').toUpperCase();
  if (method === 'GET') {
    res.setHeader('Allow', 'POST, DELETE');
    res.writeHead(405, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end(JSON.stringify({ error: '使用 POST 发送 JSON-RPC 请求；本端点不提供独立 SSE 推送流', code: 'MCP_POST_ONLY' }));
  }
  if (method === 'DELETE') { res.writeHead(204, { 'Cache-Control': 'no-store' }); return res.end(); }
  if (method !== 'POST') {
    res.setHeader('Allow', 'POST, DELETE');
    res.writeHead(405, { 'Content-Type': 'application/json; charset=utf-8' });
    return res.end(JSON.stringify({ error: 'method not allowed' }));
  }
  const chunks = []; let size = 0; const LIMIT = 24 * 1024 * 1024;
  try {
    for await (const chunk of req) {
      size += chunk.length;
      if (size > LIMIT) { res.writeHead(413, { 'Content-Type': 'application/json; charset=utf-8' }); return res.end(JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32600, message: 'Request too large' } })); }
      chunks.push(chunk);
    }
  } catch (e) {
    res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8' }); return res.end(JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } }));
  }
  let payload;
  try { payload = JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}'); }
  catch (e) { res.writeHead(400, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }); return res.end(JSON.stringify(jsonRpcError(null, -32700, 'Parse error'))); }
  const out = await handlePayload(payload, api, { ownerId, principal });
  if (out === null || (Array.isArray(out) && !out.length)) {
    res.writeHead(202, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
    return res.end();
  }
  // 兼容只接受 SSE 的 MCP 客户端（Accept: text/event-stream 且未同时声明 application/json / */*）
  const accept = String(req.headers.accept || '');
  const wantsSse = /text\/event-stream/i.test(accept) && !/application\/json|\*\/\*/i.test(accept);
  const list = Array.isArray(payload) ? payload : [payload];
  const headers = { 'Cache-Control': 'no-store', 'Vary': 'Accept' };
  if (list.some(m => m && m.method === 'initialize')) headers['Mcp-Session-Id'] = crypto.randomBytes(12).toString('hex');
  if (wantsSse){
    const bodyObj = Buffer.from('event: message\ndata: ' + JSON.stringify(out) + '\n\n', 'utf8');
    headers['Content-Type'] = 'text/event-stream; charset=utf-8';
    headers['Content-Length'] = bodyObj.length;
    res.writeHead(200, headers);
    return res.end(bodyObj);
  }
  const bodyObj = Buffer.from(JSON.stringify(out), 'utf8');
  headers['Content-Type'] = 'application/json; charset=utf-8';
  headers['Content-Length'] = bodyObj.length;
  res.writeHead(200, headers);
  res.end(bodyObj);
}

module.exports = {
  SERVER_NAME, SERVER_TITLE, SERVER_VERSION, PROTOCOL_VERSIONS,
  TOOL_DEFS, TOOL_MAP, PROMPTS, RESOURCE_TEMPLATES,
  ApiError, createFetchApi, apiJson, handleRpc, handlePayload, handleHttpRequest, runStdio,
  listToolDescriptors,
};

if (require.main === module) {
  runStdio(process.argv.slice(2)).catch(e => { process.stderr.write(String((e && e.stack) || e) + '\n'); process.exit(1); });
}