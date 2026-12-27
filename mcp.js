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
const SERVER_VERSION = process.env.YUNSHU_MCP_VERSION || '2.2.0';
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

function byIdOrName(items, id, name, { preferFiles = false } = {}) {
  if (id) {
    const it = items.find(x => x && x.id === id);
    if (!it) throw new ApiError('文件不存在：' + id, 404);
    return it;
  }
  if (name) {
    const s = String(name).trim();
    const hits = items.filter(x => x && x.name === s && !x.trashed);
    if (!hits.length) throw new ApiError('未找到名为「' + s + '」的项目', 404);
    if (preferFiles) return hits.find(x => x.kind !== 'folder') || hits[0];
    return hits[0];
  }
  throw new ApiError('需要提供 id 或 name', 400);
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

async function createFolder(api, { name, parent }) {
  const nm = validNameArg(name);
  const parentId = parent || 'root';
  const items = await allItems(api);
  const dup = items.find(it => it && !it.trashed && (it.parent || 'root') === parentId && it.name === nm);
  if (dup) throw new ApiError('同一目录下已存在同名项目：' + nm, 409, { existing: dup });
  const id = crypto.randomBytes(8).toString('hex');
  const created = await apiJson(api, 'POST', '/files', { json: { id, name: nm, kind: 'folder', parent: parentId, size: 0, mime: 'folder' } });
  return created || { id, name: nm, kind: 'folder', parent: parentId };
}

async function writeFile(api, args) {
  const encoding = args.encoding === 'base64' ? 'base64' : 'utf8';
  if (args.content === undefined || args.content === null) throw new ApiError('content 不能为空', 400);
  const rawStr = String(args.content);
  if (rawStr.length > 24 * 1024 * 1024) throw new ApiError('MCP 单次写入内容过大（上限约 16 MiB 原始数据）', 413);
  const buf = encoding === 'base64' ? Buffer.from(rawStr, 'base64') : Buffer.from(rawStr, 'utf8');
  if (buf.length > 16 * 1024 * 1024) throw new ApiError('MCP 单次写入上限为 16 MiB；更大的文件请使用网页/API 分片上传', 413);
  let item = null;
  if (args.id) {
    item = await findById(api, args.id);
    if (!item) throw new ApiError('文件不存在：' + args.id, 404);
    if (item.kind === 'folder') throw new ApiError('不能向文件夹写入内容', 400);
    if (args.name && String(args.name).trim() && String(args.name).trim() !== item.name) {
      await batch(api, { action: 'rename', ids: [item.id], names: { [item.id]: validNameArg(args.name) }, onConflict: 'rename' });
      item = await findById(api, item.id);
    }
  } else {
    if (!args.name) throw new ApiError('新建文件需要提供 name', 400);
    const nm = validNameArg(args.name);
    const parentId = args.parent || 'root';
    const items = await allItems(api);
    const dup = items.find(it => it && !it.trashed && it.kind !== 'folder' && (it.parent || 'root') === parentId && it.name === nm);
    if (dup) item = dup;
    else {
      const id = crypto.randomBytes(8).toString('hex');
      const mime = String(args.mime || guessMime(nm)).slice(0, 128);
      const created = await apiJson(api, 'POST', '/files', { json: { id, name: nm, kind: 'file', parent: parentId, size: 0, mime } });
      item = created && created.id ? created : await findById(api, id);
      if (!item) item = { id, name: nm, kind: 'file', parent: parentId, mime };
    }
  }
  const mime = String(args.mime || item.mime || guessMime(args.name || item.name)).slice(0, 128);
  await apiJson(api, 'POST', '/files/' + encodeURIComponent(item.id) + '/uploads', { json: { size: buf.length, parts: 1, mime } });
  const partRes = await api('PUT', '/uploads/' + encodeURIComponent(item.id) + '/parts/0', { raw: buf, contentType: 'application/octet-stream' });
  if (!partRes.ok) throw new ApiError(errorText(partRes), partRes.status, partRes.json);
  const done = await apiJson(api, 'POST', '/uploads/' + encodeURIComponent(item.id) + '/complete', { json: {} });
  const fresh = await findById(api, item.id);
  return { item: fresh || item, completed: done, uploadedBytes: buf.length };
}

async function readFile(api, args) {
  let id = String(args.id || '').trim();
  let item = null;
  if (!id && args.name) {
    const hit = byIdOrName(await allItems(api), null, args.name, { preferFiles: true });
    id = hit.id; item = hit;
  }
  if (!id) throw new ApiError('需要提供 id 或 name', 400);
  const items = await allItems(api);
  const it = item || items.find(x => x.id === id);
  if (!it) throw new ApiError('文件不存在：' + id, 404);
  if (it.kind === 'folder') throw new ApiError('不能读取文件夹内容，请使用 yunshu_list_files', 400);
  const maxBytes = Math.max(1024, Math.min(MAX_READ_BYTES, Number(args.max_bytes) || 262144));
  const r = await api('GET', '/files/' + encodeURIComponent(id) + '/content', { headers: { Range: 'bytes=0-' + (maxBytes - 1), Accept: '*/*' } });
  if (!r.ok && r.status !== 206) throw new ApiError(errorText(r), r.status, r.json);
  const mime = String(r.headers['content-type'] || it.mime || guessMime(it.name)).split(';')[0];
  const mode = args.encoding === 'base64' ? 'base64' : args.encoding === 'text' ? 'text' : (isTextLike(mime, it.name) ? 'text' : 'base64');
  const size = Number(it.size) || r.buffer.length;
  const truncated = r.status === 206 && size > r.buffer.length;
  const out = { id, name: it.name, mime, size, returned_bytes: r.buffer.length, truncated, encoding: mode, content: mode === 'text' ? r.buffer.toString('utf8') : r.buffer.toString('base64') };
  return out;
}

async function listFiles(api, args) {
  const items = await allItems(api);
  let list = items;
  if (args.trashed === true) list = list.filter(x => x.trashed);
  else if (args.trashed === false) list = list.filter(x => !x.trashed);
  if (args.folder_id) list = list.filter(x => (x.parent || 'root') === args.folder_id);
  if (args.kind) list = list.filter(x => args.kind === 'folder' ? x.kind === 'folder' : (x.kind === args.kind || x.kind !== 'folder'));
  if (typeof args.starred === 'boolean') list = list.filter(x => !!x.star === args.starred);
  const total = list.length;
  const limit = Math.max(1, Math.min(500, Number(args.limit) || 100));
  const offset = Math.max(0, Number(args.offset) || 0);
  list = list.slice(offset, offset + limit).map(x => ({
    id: x.id, name: x.name, kind: x.kind, parent: x.parent || 'root', size: x.size || 0, mime: x.mime || '',
    modified: x.modified || '', trashed: !!x.trashed, star: !!x.star, shared: !!(x.shared && x.shared.length),
    hasContent: !!x.hasContent, quarantine: !!x.quarantine,
  }));
  return { total, offset, limit, items: list };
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
    name: 'yunshu_list_files', title: '列出文件', description: '列出云枢网盘文件/文件夹（可按 parent、kind、starred、trashed 过滤）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      folder_id: { type: 'string', description: '父文件夹 ID；root 为根目录' },
      kind: { type: 'string', description: 'folder / file / image / doc / video / audio / other' },
      starred: { type: 'boolean' }, trashed: { type: 'boolean' },
      limit: { type: 'integer', minimum: 1, maximum: 500, default: 100 }, offset: { type: 'integer', minimum: 0, default: 0 },
    } },
  },
  {
    name: 'yunshu_get_file', title: '查看文件详情', description: '按文件 ID 或名称查看元数据。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' } } },
  },
  {
    name: 'yunshu_search_files', title: '搜索文件', description: '搜索文件名、路径与已索引正文；支持云枢搜索语法（如 type:doc、tag:项目、is:star）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['query'], properties: {
      query: { type: 'string', description: '搜索关键词' }, limit: { type: 'integer', minimum: 1, maximum: 100, default: 20 }, offset: { type: 'integer', minimum: 0, default: 0 },
    } },
  },
  {
    name: 'yunshu_read_file', title: '读取文件内容', description: '读取文件内容：可按 id 或 name 读取；文本类返回 UTF-8 文本，二进制返回 base64（默认只取前 256 KiB，可调 max_bytes）。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {
      id: { type: 'string' }, name: { type: 'string' }, encoding: { type: 'string', enum: ['auto', 'text', 'base64'], default: 'auto' },
      max_bytes: { type: 'integer', minimum: 1024, maximum: MAX_READ_BYTES, default: 262144 },
    } },
  },
  {
    name: 'yunshu_file_versions', title: '查看历史版本', description: '列出文件的历史版本记录。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['id'], properties: { id: { type: 'string' } } },
  },
  {
    name: 'yunshu_restore_version', title: '还原历史版本', description: '将文件内容还原到指定历史版本。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['id', 'version_id'], properties: { id: { type: 'string' }, version_id: { type: 'string' } } },
  },
  {
    name: 'yunshu_storage_overview', title: '存储与统计', description: '查看当前空间用量、账户配额、宿主磁盘真实可用空间与项目统计（/storage/overview 与 /me）；容量以本次实时返回值为准，不假设固定值。',
    annotations: { readOnlyHint: true, openWorldHint: false },
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'yunshu_create_folder', title: '新建文件夹', description: '在指定父目录下新建文件夹。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['name'], properties: { name: { type: 'string' }, parent: { type: 'string', description: '父文件夹 ID，默认 root' } } },
  },
  {
    name: 'yunshu_write_file', title: '写入文件', description: '新建或覆盖写入文件内容（UTF-8 文本或 base64，单次 ≤16 MiB）；可不带 id 新建，或带 id 覆盖已有文件。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['content'], properties: {
      id: { type: 'string', description: '已有文件 ID；不传则按 name 新建（同名自动覆盖）' },
      name: { type: 'string' }, parent: { type: 'string', description: '新建时的父文件夹 ID，默认 root' },
      content: { type: 'string' }, encoding: { type: 'string', enum: ['utf8', 'base64'], default: 'utf8' }, mime: { type: 'string' },
    } },
  },
  {
    name: 'yunshu_move_items', title: '移动项目', description: '把文件/文件夹移动到目标文件夹。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['ids', 'parent'], properties: {
      ids: { type: 'array', items: { type: 'string' }, minItems: 1, maxItems: 200 }, parent: { type: 'string' },
      on_conflict: { type: 'string', enum: ['rename', 'skip', 'overwrite'], default: 'rename' },
    } },
  },
  {
    name: 'yunshu_rename_item', title: '重命名', description: '重命名单个文件或文件夹。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['id', 'name'], properties: { id: { type: 'string' }, name: { type: 'string' } } },
  },
  {
    name: 'yunshu_star_items', title: '收藏/取消收藏', description: '批量收藏或取消收藏文件。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['ids', 'star'], properties: { ids: { type: 'array', items: { type: 'string' } }, star: { type: 'boolean' } } },
  },
  {
    name: 'yunshu_trash_items', title: '移入回收站', description: '批量把项目移入回收站（可还原）。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['ids'], properties: { ids: { type: 'array', items: { type: 'string' }, minItems: 1, maxItems: 200 } } },
  },
  {
    name: 'yunshu_restore_items', title: '从回收站还原', description: '批量把回收站项目还原到原位置。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['ids'], properties: { ids: { type: 'array', items: { type: 'string' }, minItems: 1, maxItems: 200 } } },
  },
  {
    name: 'yunshu_delete_items', title: '永久删除', description: '永久删除项目（不可恢复）。必须传 confirm=true 明确确认。',
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
    inputSchema: { type: 'object', required: ['ids', 'confirm'], properties: {
      ids: { type: 'array', items: { type: 'string' }, minItems: 1, maxItems: 200 }, confirm: { type: 'boolean', description: '必须为 true' },
    } },
  },
  {
    name: 'yunshu_create_share', title: '创建分享', description: '为一个或多个项目创建/更新分享链接，支持权限、提取码、有效期、访问上限等。',
    annotations: { readOnlyHint: false, openWorldHint: false },
    inputSchema: { type: 'object', required: ['ids'], properties: {
      ids: { type: 'array', items: { type: 'string' }, minItems: 1 },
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
    case 'yunshu_get_file': {
      const items = await allItems(api);
      return buildToolResult(byIdOrName(items, a.id, a.name, { preferFiles: true }));
    }
    case 'yunshu_search_files': {
      const query = String(a.query || '').trim();
      if (!query) throw new ApiError('query 不能为空', 400);
      return buildToolResult(await apiJson(api, 'GET', '/search' + qs({ q: query, limit: a.limit || 20, offset: a.offset || 0 })));
    }
    case 'yunshu_read_file': {
      const out = await readFile(api, a);
      const meta = Object.assign({}, out); delete meta.content;
      if (out.encoding === 'text') {
        return { content: [{ type: 'text', text: out.content }], structuredContent: meta };
      }
      return buildToolResult(out);
    }
    case 'yunshu_file_versions': return buildToolResult(await apiJson(api, 'GET', '/files/' + encodeURIComponent(a.id) + '/versions'));
    case 'yunshu_restore_version':
      return buildToolResult(await apiJson(api, 'POST', '/files/' + encodeURIComponent(a.id) + '/versions/' + encodeURIComponent(a.version_id) + '/restore', { json: {} }));
    case 'yunshu_storage_overview': {
      const [overview, me] = await Promise.all([apiJson(api, 'GET', '/storage/overview'), apiJson(api, 'GET', '/me')]);
      return buildToolResult({ overview, me });
    }
    case 'yunshu_create_folder': return buildToolResult(await createFolder(api, a));
    case 'yunshu_write_file': return buildToolResult(await writeFile(api, a));
    case 'yunshu_move_items': {
      if (!Array.isArray(a.ids) || !a.ids.length) throw new ApiError('ids 不能为空', 400);
      return buildToolResult(await batch(api, { action: 'move', ids: a.ids, parent: a.parent || 'root', onConflict: a.on_conflict || 'rename' }));
    }
    case 'yunshu_rename_item': {
      if (!a.id) throw new ApiError('id 不能为空', 400);
      const nm = validNameArg(a.name);
      return buildToolResult(await batch(api, { action: 'rename', ids: [a.id], names: { [a.id]: nm }, onConflict: 'rename' }));
    }
    case 'yunshu_star_items': return buildToolResult(await batch(api, { action: a.star ? 'star' : 'unstar', ids: a.ids || [] }));
    case 'yunshu_trash_items': return buildToolResult(await batch(api, { action: 'trash', ids: a.ids || [] }));
    case 'yunshu_restore_items': return buildToolResult(await batch(api, { action: 'restore', ids: a.ids || [] }));
    case 'yunshu_delete_items': {
      if (a.confirm !== true) throw new ApiError('永久删除必须传 confirm=true 明确确认', 400);
      return buildToolResult(await batch(api, { action: 'delete', ids: a.ids || [] }));
    }
    case 'yunshu_create_share': {
      const body = { ids: a.ids, perm: a.perm || 'download', code: a.code || '', expiryDays: a.expiry_days === undefined ? 7 : a.expiry_days };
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
          instructions: '云枢网盘 MCP：可读写文件、搜索、管理分享、查询审计与调用外部 MCP 工具。工具通过云枢 REST API 执行，遵守当前账号权限。',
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
        else if (nm === 'find_file') text = '请使用 yunshu_search_files 工具在云枢网盘搜索「' + (args.query || '') + '」，列出最相关的文件（含 id、名称、类型、大小、修改时间），并给出下一步建议。';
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
  const bodyObj = Buffer.from(JSON.stringify(out), 'utf8');
  const headers = { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'Content-Length': bodyObj.length };
  const list = Array.isArray(payload) ? payload : [payload];
  if (list.some(m => m && m.method === 'initialize')) headers['Mcp-Session-Id'] = crypto.randomBytes(12).toString('hex');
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