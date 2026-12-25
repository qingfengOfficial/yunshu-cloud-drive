'use strict';
/*
 * 云枢网盘 · E130/E131 外部 MCP 客户端（零依赖）
 * 支持两种传输：
 *  - http : Streamable HTTP MCP（POST JSON-RPC，兼容 application/json 与 text/event-stream 响应）
 *  - stdio: 本地子进程 MCP（按行 JSON-RPC）
 * 每次 test/list/call 使用一次性连接，避免在服务端残留常驻子进程。
 */
const { spawn } = require('child_process');
const crypto = require('crypto');
const DEFAULT_PROTOCOL = '2025-06-18';
const CLIENT_INFO = { name: 'yunshu-drive-mcp-client', title: '云枢网盘 MCP 客户端', version: '2.1.0' };

class McpClientError extends Error {
  constructor(message, code, data) {
    super(message);
    this.name = 'McpClientError';
    this.code = code || 0;
    this.data = data;
  }
}

function clampTimeout(v, def = 15000) {
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return def;
  return Math.max(1000, Math.min(60000, Math.floor(n)));
}

function parseJsonMaybe(text) {
  try { return JSON.parse(text); } catch (_) { return null; }
}

function parseSse(text) {
  const events = [];
  for (const block of String(text || '').replace(/\r\n/g, '\n').split(/\n\n+/)) {
    if (!block.trim()) continue;
    const dataLines = [];
    let event = 'message';
    for (const line of block.split('\n')) {
      if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''));
      else if (line.startsWith('event:')) event = line.slice(6).trim();
    }
    if (dataLines.length) events.push({ event, data: dataLines.join('\n') });
  }
  return events;
}

class HttpMcpConnection {
  constructor(cfg) {
    this.transport = 'http';
    this.cfg = cfg || {};
    this.url = String(this.cfg.url || '');
    if (!/^https?:\/\//i.test(this.url)) throw new McpClientError('MCP 服务器 URL 必须是 http(s) 地址');
    this.headers = sanitizeHeaders(this.cfg.headers);
    this.timeoutMs = clampTimeout(this.cfg.timeoutMs, 15000);
    this.sessionId = '';
    this.protocolVersion = '';
    this.nextId = 1;
    this.closed = false;
  }
  async post(message) {
    const headers = Object.assign({ 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' }, this.headers);
    if (this.sessionId) headers['Mcp-Session-Id'] = this.sessionId;
    if (this.protocolVersion) headers['MCP-Protocol-Version'] = this.protocolVersion;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
    let res;
    try {
      res = await fetch(this.url, { method: 'POST', headers, body: JSON.stringify(message), signal: ctrl.signal, redirect: 'follow' });
    } catch (e) {
      clearTimeout(timer);
      if (e && e.name === 'AbortError') throw new McpClientError('连接 MCP 服务器超时（' + this.timeoutMs + 'ms）');
      throw new McpClientError('无法连接 MCP 服务器：' + String((e && e.message) || e));
    }
    const sid = res.headers.get('mcp-session-id');
    if (sid) this.sessionId = sid;
    const text = await res.text().catch(() => '');
    clearTimeout(timer);
    const ct = String(res.headers.get('content-type') || '').toLowerCase();
    if (res.status === 202) return null;
    if (!res.ok) {
      const j = parseJsonMaybe(text);
      throw new McpClientError('MCP 服务器返回 HTTP ' + res.status + (j && j.error ? '：' + (j.error.message || j.error) : (text ? '：' + text.slice(0, 220) : '')), res.status, j);
    }
    if (ct.includes('text/event-stream') || /^\s*(event:|data:)/.test(text)) {
      for (const ev of parseSse(text)) {
        const obj = parseJsonMaybe(ev.data);
        if (obj && obj.id === message.id) return obj;
      }
      throw new McpClientError('MCP SSE 响应中未找到匹配的 JSON-RPC 结果');
    }
    const obj = parseJsonMaybe(text);
    if (obj === null) throw new McpClientError('MCP 服务器返回了无效 JSON：' + text.slice(0, 160));
    return obj;
  }
  async request(method, params) {
    const id = this.nextId++;
    const msg = { jsonrpc: '2.0', id, method };
    if (params !== undefined) msg.params = params;
    const out = await this.post(msg);
    if (!out) throw new McpClientError('MCP 服务器未返回响应（HTTP 202）');
    if (out.error) throw new McpClientError(String(out.error.message || 'MCP 错误'), out.error.code, out.error.data);
    return out.result;
  }
  async notify(method, params) {
    const msg = { jsonrpc: '2.0', method };
    if (params !== undefined) msg.params = params;
    await this.post(msg);
  }
  async initialize() {
    const r = await this.request('initialize', { protocolVersion: DEFAULT_PROTOCOL, capabilities: {}, clientInfo: CLIENT_INFO });
    if (r && r.protocolVersion) this.protocolVersion = String(r.protocolVersion);
    await this.notify('notifications/initialized', {});
    return r || {};
  }
  async listTools() { return listToolsVia(this); }
  async callTool(name, args) { return callToolVia(this, name, args); }
  async listResources() { return listResourcesVia(this); }
  async readResource(uri) { return readResourceVia(this, uri); }
  async listResourceTemplates() { return listResourceTemplatesVia(this); }
  async listPrompts() { return listPromptsVia(this); }
  async getPrompt(name, args) { return getPromptVia(this, name, args); }
  async complete(ref, argument) { return completeVia(this, ref, argument); }
  async close() {
    if (this.closed) return;
    this.closed = true;
    if (!this.sessionId) return;
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 1000);
      await fetch(this.url, { method: 'DELETE', headers: Object.assign({ 'Mcp-Session-Id': this.sessionId }, this.headers), signal: ctrl.signal });
      clearTimeout(timer);
    } catch (_) {}
  }
}

class StdioMcpConnection {
  constructor(cfg) {
    this.transport = 'stdio';
    this.cfg = cfg || {};
    this.command = String(this.cfg.command || '').trim();
    if (!this.command) throw new McpClientError('stdio MCP 服务器缺少 command');
    const args = Array.isArray(this.cfg.args) ? this.cfg.args.map(String) : [];
    const env = Object.assign({}, process.env);
    if (this.cfg.env && typeof this.cfg.env === 'object') for (const [k, v] of Object.entries(this.cfg.env)) env[String(k)] = String(v);
    this.timeoutMs = clampTimeout(this.cfg.timeoutMs, 20000);
    this.nextId = 1;
    this.pending = new Map();
    this.buffer = '';
    this.stderr = '';
    this.closed = false;
    try {
      this.child = spawn(this.command, args, {
        cwd: this.cfg.cwd ? String(this.cfg.cwd) : process.cwd(),
        env,
        stdio: ['pipe', 'pipe', 'pipe'],
        shell: false,
      });
    } catch (e) {
      throw new McpClientError('无法启动 stdio MCP 服务器：' + String((e && e.message) || e));
    }
    this.child.on('error', e => {
      this.failAll('MCP 子进程启动/运行失败：' + String((e && e.message) || e));
    });
    this.child.on('exit', (code, signal) => {
      if (!this.closed) this.failAll('MCP 子进程已退出（code=' + code + (signal ? ', signal=' + signal : '') + '）' + (this.stderr ? '：' + this.stderr.slice(-400) : ''));
    });
    this.child.stdout.setEncoding('utf8');
    this.child.stdout.on('data', chunk => this.onStdout(chunk));
    this.child.stderr.setEncoding('utf8');
    this.child.stderr.on('data', chunk => { this.stderr = (this.stderr + chunk).slice(-8192); });
  }
  failAll(message) {
    for (const [, p] of this.pending) { clearTimeout(p.timer); p.reject(new McpClientError(message)); }
    this.pending.clear();
  }
  onStdout(chunk) {
    this.buffer += chunk;
    let nl;
    while ((nl = this.buffer.indexOf('\n')) >= 0) {
      const line = this.buffer.slice(0, nl).replace(/\r$/, '');
      this.buffer = this.buffer.slice(nl + 1);
      if (!line.trim()) continue;
      const obj = parseJsonMaybe(line);
      if (!obj) continue; // 忽略日志行
      const list = Array.isArray(obj) ? obj : [obj];
      for (const m of list) {
        if (!m || typeof m !== 'object') continue;
        if (m.id === undefined || m.id === null) continue; // notification
        const p = this.pending.get(m.id);
        if (!p) continue;
        clearTimeout(p.timer);
        this.pending.delete(m.id);
        if (m.error) p.reject(new McpClientError(String(m.error.message || 'MCP 错误'), m.error.code, m.error.data));
        else p.resolve(m.result);
      }
    }
    if (this.buffer.length > 4 * 1024 * 1024) this.buffer = '';
  }
  send(message) {
    if (this.closed || !this.child || this.child.killed) throw new McpClientError('MCP 子进程未运行');
    this.child.stdin.write(JSON.stringify(message) + '\n');
  }
  request(method, params) {
    const id = this.nextId++;
    const msg = { jsonrpc: '2.0', id, method };
    if (params !== undefined) msg.params = params;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new McpClientError('MCP stdio 请求超时（' + this.timeoutMs + 'ms）：' + method));
      }, this.timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      try { this.send(msg); } catch (e) { clearTimeout(timer); this.pending.delete(id); reject(e); }
    });
  }
  async notify(method, params) {
    const msg = { jsonrpc: '2.0', method };
    if (params !== undefined) msg.params = params;
    this.send(msg);
  }
  async initialize() {
    const r = await this.request('initialize', { protocolVersion: DEFAULT_PROTOCOL, capabilities: {}, clientInfo: CLIENT_INFO });
    await this.notify('notifications/initialized', {});
    return r || {};
  }
  async listTools() { return listToolsVia(this); }
  async callTool(name, args) { return callToolVia(this, name, args); }
  async listResources() { return listResourcesVia(this); }
  async readResource(uri) { return readResourceVia(this, uri); }
  async listResourceTemplates() { return listResourceTemplatesVia(this); }
  async listPrompts() { return listPromptsVia(this); }
  async getPrompt(name, args) { return getPromptVia(this, name, args); }
  async complete(ref, argument) { return completeVia(this, ref, argument); }
  async close() {
    if (this.closed) return;
    this.closed = true;
    this.failAll('MCP 连接已关闭');
    try { this.child.stdin.end(); } catch (_) {}
    try { this.child.kill('SIGTERM'); } catch (_) {}
    await new Promise(resolve => {
      const t = setTimeout(() => { try { this.child.kill('SIGKILL'); } catch (_) {} resolve(); }, 600);
      this.child.once('exit', () => { clearTimeout(t); resolve(); });
    });
  }
}

async function listToolsVia(conn) {
  const tools = [];
  let cursor;
  for (let page = 0; page < 10; page++) {
    const r = await conn.request('tools/list', cursor ? { cursor } : undefined);
    if (r && Array.isArray(r.tools)) tools.push(...r.tools);
    cursor = r && r.nextCursor;
    if (!cursor) break;
  }
  return tools.map(t => {
    const out = {
      name: String(t && t.name || ''),
      title: t && t.title ? String(t.title) : '',
      description: t && t.description ? String(t.description).slice(0, 800) : '',
      inputSchema: (t && t.inputSchema && typeof t.inputSchema === 'object') ? t.inputSchema : { type: 'object', properties: {} },
    };
    if (t && t.annotations && typeof t.annotations === 'object') out.annotations = t.annotations;
    if (t && t.outputSchema && typeof t.outputSchema === 'object') out.outputSchema = t.outputSchema;
    return out;
  }).filter(t => t.name);
}

async function listResourcesVia(conn) {
  const out = [];
  let cursor;
  for (let page = 0; page < 10; page++) {
    const r = await conn.request('resources/list', cursor ? { cursor } : undefined);
    if (r && Array.isArray(r.resources)) out.push(...r.resources);
    cursor = r && r.nextCursor;
    if (!cursor) break;
  }
  return out.map(x => ({
    uri: String(x && x.uri || ''), name: String(x && x.name || ''), title: x && x.title ? String(x.title) : '',
    description: x && x.description ? String(x.description).slice(0, 800) : '',
    mimeType: x && x.mimeType ? String(x.mimeType) : '',
  })).filter(x => x.uri);
}

async function readResourceVia(conn, uri) {
  if (!uri) throw new McpClientError('缺少资源 URI');
  const r = await conn.request('resources/read', { uri: String(uri) });
  return r || { contents: [] };
}

async function listResourceTemplatesVia(conn) {
  const out = [];
  let cursor;
  for (let page = 0; page < 10; page++) {
    const r = await conn.request('resources/templates/list', cursor ? { cursor } : undefined);
    if (r && Array.isArray(r.resourceTemplates)) out.push(...r.resourceTemplates);
    cursor = r && r.nextCursor;
    if (!cursor) break;
  }
  return out.map(x => ({
    uriTemplate: String(x && x.uriTemplate || ''), name: String(x && x.name || ''), title: x && x.title ? String(x.title) : '',
    description: x && x.description ? String(x.description).slice(0, 800) : '',
    mimeType: x && x.mimeType ? String(x.mimeType) : '',
  })).filter(x => x.uriTemplate);
}

async function listPromptsVia(conn) {
  const out = [];
  let cursor;
  for (let page = 0; page < 10; page++) {
    const r = await conn.request('prompts/list', cursor ? { cursor } : undefined);
    if (r && Array.isArray(r.prompts)) out.push(...r.prompts);
    cursor = r && r.nextCursor;
    if (!cursor) break;
  }
  return out.map(x => ({
    name: String(x && x.name || ''), title: x && x.title ? String(x.title) : '',
    description: x && x.description ? String(x.description).slice(0, 800) : '',
    arguments: Array.isArray(x && x.arguments) ? x.arguments.map(a => ({ name: String(a && a.name || ''), description: a && a.description ? String(a.description) : '', required: !!(a && a.required) })).filter(a => a.name) : [],
  })).filter(x => x.name);
}

async function getPromptVia(conn, name, args) {
  if (!name) throw new McpClientError('缺少提示词名称');
  const r = await conn.request('prompts/get', { name: String(name), arguments: (args && typeof args === 'object' && !Array.isArray(args)) ? args : {} });
  return r || { messages: [] };
}

async function completeVia(conn, ref, argument) {
  if (!ref || typeof ref !== 'object' || !ref.type) throw new McpClientError('缺少补全引用 ref');
  const arg = argument || {};
  if (!arg.name) throw new McpClientError('缺少补全参数名 argument.name');
  const r = await conn.request('completion/complete', {
    ref,
    argument: { name: String(arg.name), value: String(arg.value == null ? '' : arg.value).slice(0, 2000) },
  });
  const c = (r && r.completion) || {};
  const values = Array.isArray(c.values) ? c.values.map(x => String(x)) : [];
  const total = typeof c.total === 'number' ? c.total : values.length;
  const hasMore = typeof c.hasMore === 'boolean' ? c.hasMore : false;
  return { completion: { values, total, hasMore } };
}

async function callToolVia(conn, name, args) {
  if (!name) throw new McpClientError('缺少工具名称');
  const r = await conn.request('tools/call', { name: String(name), arguments: (args && typeof args === 'object' && !Array.isArray(args)) ? args : {} });
  return r || { content: [] };
}

function sanitizeHeaders(raw) {
  const out = {};
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return out;
  for (const [k, v] of Object.entries(raw)) {
    const key = String(k || '').trim();
    if (!key) continue;
    if (!/^[A-Za-z0-9!#$%&'*+.^_`|~-]+$/.test(key)) continue;
    out[key] = String(v == null ? '' : v).replace(/[\r\n]/g, '').slice(0, 4096);
  }
  return out;
}

function createConnection(cfg) {
  const c = cfg || {};
  if (c.transport === 'stdio') return new StdioMcpConnection(c);
  if (!c.transport || c.transport === 'http') return new HttpMcpConnection(c);
  throw new McpClientError('不支持的 MCP 传输类型：' + c.transport);
}

async function withConnection(cfg, fn) {
  const conn = createConnection(cfg);
  try { return await fn(conn); }
  finally { try { await conn.close(); } catch (_) {} }
}

async function testServer(cfg) {
  return withConnection(cfg, async conn => {
    const init = await conn.initialize();
    const caps = init.capabilities || {};
    const tools = await conn.listTools();
    let resources = [], prompts = [], resourceTemplates = [], resourceError = '', promptError = '', resourceTemplateError = '';
    if (caps.resources) {
      try { resources = await conn.listResources(); } catch (e) { resourceError = String((e && e.message) || e); }
      try { resourceTemplates = await conn.listResourceTemplates(); } catch (e) { resourceTemplateError = String((e && e.message) || e); }
    }
    if (caps.prompts) {
      try { prompts = await conn.listPrompts(); } catch (e) { promptError = String((e && e.message) || e); }
    }
    return {
      ok: true,
      transport: conn.transport,
      protocolVersion: init.protocolVersion || '',
      serverInfo: init.serverInfo || {},
      instructions: init.instructions ? String(init.instructions).slice(0, 2000) : '',
      capabilities: caps,
      tools, resources, prompts, resourceTemplates, resourceError, promptError, resourceTemplateError,
    };
  });
}

async function listServerTools(cfg) {
  return withConnection(cfg, async conn => {
    await conn.initialize();
    return listToolsVia(conn);
  });
}

async function callServerTool(cfg, tool, args) {
  return withConnection(cfg, async conn => {
    await conn.initialize();
    const result = await conn.callTool(tool, args);
    return { ok: !(result && result.isError), result };
  });
}

async function listServerResources(cfg) {
  return withConnection(cfg, async conn => { await conn.initialize(); return conn.listResources(); });
}
async function readServerResource(cfg, uri) {
  return withConnection(cfg, async conn => { await conn.initialize(); return conn.readResource(uri); });
}
async function listServerPrompts(cfg) {
  return withConnection(cfg, async conn => { await conn.initialize(); return conn.listPrompts(); });
}
async function getServerPrompt(cfg, name, args) {
  return withConnection(cfg, async conn => { await conn.initialize(); return conn.getPrompt(name, args); });
}
async function listServerResourceTemplates(cfg) {
  return withConnection(cfg, async conn => { await conn.initialize(); return conn.listResourceTemplates(); });
}
async function completeServerArgument(cfg, ref, argument) {
  return withConnection(cfg, async conn => { await conn.initialize(); return conn.complete(ref, argument); });
}
function normalizeAllowList(v) {
  const raw = Array.isArray(v) ? v : (typeof v === 'string' ? v.split(/[,\n]/) : []);
  return [...new Set(raw.map(x => String(x || '').trim()).filter(Boolean))].slice(0, 200);
}
function resourceAllowed(cfg, uri) {
  const list = Array.isArray(cfg && cfg.allowedResources) ? cfg.allowedResources : [];
  if (!list.length) return true;
  const u = String(uri || '');
  return list.some(p => p.endsWith('*') ? u.startsWith(p.slice(0, -1)) : u === p);
}
function promptAllowed(cfg, name) {
  const list = Array.isArray(cfg && cfg.allowedPrompts) ? cfg.allowedPrompts : [];
  if (!list.length) return true;
  return list.includes(String(name || ''));
}
function toolAllowed(cfg, tool) {
  const list = Array.isArray(cfg && cfg.allowedTools) ? cfg.allowedTools : [];
  if (!list.length) return true;
  return list.includes(String(tool || ''));
}

function normalizeServerInput(input, { allowStdio = true } = {}) {
  const r = input || {};
  if (!r || typeof r !== 'object' || Array.isArray(r)) throw new McpClientError('请求格式无效');
  const name = String(r.name || '').trim().slice(0, 60);
  if (!name) throw new McpClientError('请填写服务器名称');
  const transport = r.transport === 'stdio' ? 'stdio' : (r.transport === 'http' || !r.transport ? 'http' : null);
  if (!transport) throw new McpClientError('transport 仅支持 http 或 stdio');
  if (transport === 'stdio' && !allowStdio) throw new McpClientError('当前环境不允许 stdio MCP 服务器');
  const allowedTools = normalizeAllowList(r.allowedTools !== undefined ? r.allowedTools : r.allowed_tools);
  const allowedResources = normalizeAllowList(r.allowedResources !== undefined ? r.allowedResources : r.allowed_resources);
  const allowedPrompts = normalizeAllowList(r.allowedPrompts !== undefined ? r.allowedPrompts : r.allowed_prompts);
  const out = {
    name,
    transport,
    enabled: r.enabled === undefined ? true : !!r.enabled,
    timeoutMs: clampTimeout(r.timeoutMs || r.timeout_ms, transport === 'stdio' ? 20000 : 15000),
    allowedTools,
    allowedResources,
    allowedPrompts,
  };
  if (transport === 'http') {
    let url = String(r.url || '').trim().slice(0, 2000);
    if (url && !/^https?:\/\//i.test(url)) throw new McpClientError('URL 必须以 http:// 或 https:// 开头');
    if (url) { try { new URL(url); } catch (_) { throw new McpClientError('URL 格式无效'); } }
    out.url = url;
    out.headers = sanitizeHeaders(r.headers);
  } else {
    const command = String(r.command || '').trim().slice(0, 500);
    if (!command) throw new McpClientError('stdio 服务器需要填写 command');
    out.command = command;
    const rawArgs = Array.isArray(r.args) ? r.args : (r.args ? String(r.args).split(/\s+/) : []);
    out.args = rawArgs.map(x => String(x).slice(0, 1000)).slice(0, 64);
    out.env = {};
    if (r.env && typeof r.env === 'object' && !Array.isArray(r.env)) {
      for (const [k, v] of Object.entries(r.env)) { const key = String(k).trim(); if (key) out.env[key] = String(v == null ? '' : v); }
    }
    if (r.cwd) out.cwd = String(r.cwd).trim().slice(0, 500);
  }
  return out;
}

function parseImport(raw) {
  let obj = raw;
  if (typeof raw === 'string') { obj = parseJsonMaybe(raw); if (!obj) throw new McpClientError('导入的 JSON 无法解析'); }
  if (!obj || typeof obj !== 'object') throw new McpClientError('导入内容必须是 JSON 对象');
  const map = obj.mcpServers || obj.servers || obj;
  if (!map || typeof map !== 'object' || Array.isArray(map)) throw new McpClientError('未找到 mcpServers 配置');
  const out = [];
  for (const [name, cfg0] of Object.entries(map)) {
    if (!cfg0 || typeof cfg0 !== 'object' || Array.isArray(cfg0)) continue;
    const cfg = Object.assign({ name }, cfg0);
    if (cfg0.transport === undefined && cfg0.command) cfg.transport = 'stdio';
    if (cfg0.transport === undefined && cfg0.url) cfg.transport = 'http';
    try { out.push(normalizeServerInput(cfg)); } catch (e) { out.push({ error: String((e && e.message) || e), name }); }
  }
  if (!out.length) throw new McpClientError('没有可导入的 MCP 服务器配置');
  return out;
}

function redactServer(cfg) {
  const c = Object.assign({}, cfg);
  if (c.headers && typeof c.headers === 'object') {
    const masked = {};
    for (const [k, v] of Object.entries(c.headers)) masked[k] = (/(authorization|token|key|secret|cookie)/i.test(k) && v) ? '••••••' : v;
    c.headersMasked = masked;
    delete c.headers;
  }
  if (c.env && typeof c.env === 'object') {
    const masked = {};
    for (const [k, v] of Object.entries(c.env)) masked[k] = (/(token|key|secret|password|passwd|cookie|auth)/i.test(k) && v) ? '••••••' : v;
    c.envMasked = masked;
    delete c.env;
  }
  return c;
}

module.exports = {
  McpClientError, HttpMcpConnection, StdioMcpConnection,
  createConnection, testServer, listServerTools, callServerTool, listServerResources, readServerResource, listServerResourceTemplates, listServerPrompts, getServerPrompt, completeServerArgument,
  toolAllowed, resourceAllowed, promptAllowed,
  normalizeServerInput, parseImport, redactServer, sanitizeHeaders,
};