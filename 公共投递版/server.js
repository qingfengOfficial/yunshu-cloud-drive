#!/usr/bin/env node
/* ============================================================
   云枢 · 开箱即用后端（Node ≥ 18，零依赖）
   用法：node server.js
     - 首次运行自动生成 config.json（含随机访问令牌）并打印即用地址
     - 自动托管前端页面（同目录 index.html），打开即连，无需手工配置
     - 可选：YUNSHU_CONFIG=/path/config.json 指定配置；环境变量可覆盖 config
   环境变量覆盖：PORT / HOST / YUNSHU_TOKEN / QUOTA_GB / MAX_FILE_GB / ORIGIN / DATA_DIR
   接口契约（前端 E10/E12 依赖）：
     GET    /health                      → 健康检查（公开；含 release / features / uptime / rev）
     GET    /me                          → { quota, used, maxFile, version }
     GET    /files                       → 条目数组
     POST   /files                       → 新增/幂等写入（客户端生成 id）
     PATCH  /files/:id                   → 更新
     DELETE /files/:id                   → 永久删除
     GET    /files/:id/content[?download=1] → 内容（Range 支持）
     GET    /files/:id/download          → 文件直下 / 文件夹打包 ZIP
     POST   /files/:id/uploads           → { uploadId }
     PUT    /uploads/:uploadId/parts/:n  → 分片
     POST   /uploads/:uploadId/complete  → 合并
     POST   /zip { ids }                 → { zipId } 打包任务
     GET    /zip/:zipId                  → 流式输出 ZIP
     POST   /shares                      → 创建/更新分享 { ids, slug?, code, perm, expiryDays }
     GET    /shares                      → 我的分享列表
     DELETE /shares/:slug                → 取消分享
     GET    /s/:slug[?code=]             → 分享内容（公开）
     GET    /s/:slug/content/:id[?code=&download=1] → 分享文件内容（公开）
   认证：Authorization: Bearer <token>，或 ?token=（供 <img>/<video>/<a> 使用）
   ============================================================ */
'use strict';
const http = require('http');
const https = require('https');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');
const crypto = require('crypto');
const os = require('os');
const dns = require('dns');
const net = require('net');
const { AsyncLocalStorage } = require('async_hooks');
const mcpCore = require('./mcp.js');
const mcpClient = require('./mcp-client.js');
const RELEASE = Object.freeze({ name:'Yunshu Drive', edition:'Final', version:'2.5.0', baseline:'E159', codename:'编排', releasedAt:'2026-12-31' });

/* ── 配置 ─────────────────────────────────────────────── */
const CONFIG_FILE = process.env.YUNSHU_CONFIG || path.join(__dirname, 'config.json');
const DEFAULTS = {
  port: 8787,                 // 监听端口
  host: '0.0.0.0',            // 监听地址（只本机用可设 127.0.0.1）
  token: '',                  // 访问令牌；留空则自动生成（后台登录密码）
  adminUser: 'admin',         // 后台管理员兼容登录名
  adminEmail: '',              // 管理员邮箱；配置后管理员必须使用邮箱 + 访问令牌登录
  allowLegacyUsernameLogin: false, // 仅迁移期间临时启用旧用户名登录
  sessionHours: 168,          // 登录会话有效期（小时，默认 7 天）
  maxSessionsPerAccount: 25,  // 每个账户最多保留的有效设备会话数
  accessMode: 'account',      // account = 必须登录；public = 免登录公共空间
  publicName: '公共空间',      // 公共模式顶部显示的名称
  publicOwner: 'public',      // 公共模式的数据归属（与账号空间隔离）
  indexFile: 'index.html',    // 托管的前端入口文件
  dataDir: './data',          // 数据目录（相对本文件）
  quotaGB: 10,                // 总空间（GB）
  maxFileGB: 2,               // 单文件上限（GB）
  origin: '*',                // CORS 来源；公开部署请设为页面域名
  injectToken: true,          // 托管页面时注入令牌（开箱即用；公开部署请设 false）
  serveStatic: true,          // 是否托管 index.html
  trashRetentionDays: 30,     // 回收站保留天数（0 = 不自动清理）
  zipLimitGB: 4,              // 单次打包上限（GB，ZIP 格式 4GB 限制）
  downloadCacheGB: 8,          // 持久化下载快照总缓存上限（GB）
  textPreviewMaxBytes: 512 * 1024, // 文本在线预览读取上限
  searchIndexMaxBytes: 2 * 1024 * 1024, // E47 全文索引单文件读取上限（默认 2MB）
  activityMaxEntries: 300,   // E49 每账户流转账本最多保留条数
  versionMaxCount: 5,       // 每个文件保留的历史版本数（0 = 关闭）
  registrationEnabled: false, // 邮箱注册；配置邮件与 Turnstile 后再开启
  emailProvider: 'resend',   // 当前支持 Resend HTTP API
  emailApiKey: '',           // 邮件服务 API Key
  emailFrom: '',              // 已验证发件人，例如 Yunshu <noreply@example.com>
  turnstileSiteKey: '',       // Cloudflare Turnstile Site Key
  turnstileSecretKey: '',     // Cloudflare Turnstile Secret Key
  turnstileVerifyUrl: 'https://challenges.cloudflare.com/turnstile/v0/siteverify',
  remoteFetchAllowedHosts: [], // E75 测试/内网场景可显式允许的主机名（默认阻止私网与环回地址）
  webauthnRpId: '',            // E98：可选的固定 WebAuthn RP ID（配置后不再隐含信任请求头推导值）
  webauthnOrigins: [],         // E98：可选的 Passkey 来源白名单（配置后只接受列表内来源）
  trustedOrigins: [],          // E109：反向代理部署时的外部可信来源（Origin/Referer 主机白名单），如 ["https://drive.example.com"]
};
function loadConfig(){
  let c = {}, fromFile = false;
  try{ c = JSON.parse(fs.readFileSync(CONFIG_FILE, 'utf8')); fromFile = true; }catch (e) { /* 首次运行 */ }
  const cfg = { ...DEFAULTS, ...c };
  let dirty = !fromFile;
  if (!cfg.token){ cfg.token = crypto.randomBytes(12).toString('base64url'); dirty = true; }
  if (dirty){                                  // 只持久化文件级配置；环境变量仅本次运行生效，不写回
    try{ fs.writeFileSync(CONFIG_FILE, JSON.stringify(cfg, null, 2) + '\n'); }catch (e) {
      console.warn('! 无法写入配置文件（只读运行）：' + e.message);
    }
  }
  if (process.env.PORT) cfg.port = +process.env.PORT;
  if (process.env.HOST) cfg.host = process.env.HOST;
  if (process.env.YUNSHU_TOKEN !== undefined) cfg.token = String(process.env.YUNSHU_TOKEN);
  if (!String(cfg.token || '').trim()){
    cfg.token = crypto.randomBytes(24).toString('base64url');
    console.warn('! 检测到空访问令牌，已为本次运行生成新的随机令牌；不会以无认证模式启动。');
  }
  if (process.env.QUOTA_GB) cfg.quotaGB = +process.env.QUOTA_GB;
  if (process.env.MAX_FILE_GB) cfg.maxFileGB = +process.env.MAX_FILE_GB;
  if (process.env.ORIGIN) cfg.origin = process.env.ORIGIN;
  if (process.env.DATA_DIR) cfg.dataDir = process.env.DATA_DIR;
  if (process.env.YUNSHU_ADMIN_USER) cfg.adminUser = process.env.YUNSHU_ADMIN_USER;
  if (process.env.YUNSHU_ADMIN_EMAIL) cfg.adminEmail = process.env.YUNSHU_ADMIN_EMAIL;
  if (process.env.YUNSHU_ALLOW_LEGACY_USERNAME_LOGIN !== undefined) cfg.allowLegacyUsernameLogin = String(process.env.YUNSHU_ALLOW_LEGACY_USERNAME_LOGIN).toLowerCase() === 'true';
  if (process.env.YUNSHU_SESSION_HOURS) cfg.sessionHours = +process.env.YUNSHU_SESSION_HOURS;
  if (process.env.YUNSHU_MAX_SESSIONS) cfg.maxSessionsPerAccount = +process.env.YUNSHU_MAX_SESSIONS;
  if (process.env.YUNSHU_ACCESS_MODE) cfg.accessMode = String(process.env.YUNSHU_ACCESS_MODE).toLowerCase();
  if (process.env.YUNSHU_PUBLIC_NAME) cfg.publicName = String(process.env.YUNSHU_PUBLIC_NAME);
  if (process.env.YUNSHU_INDEX_FILE) cfg.indexFile = String(process.env.YUNSHU_INDEX_FILE);
  if (process.env.YUNSHU_SEARCH_INDEX_MAX_BYTES) cfg.searchIndexMaxBytes = +process.env.YUNSHU_SEARCH_INDEX_MAX_BYTES;
  if (process.env.YUNSHU_ACTIVITY_MAX_ENTRIES) cfg.activityMaxEntries = +process.env.YUNSHU_ACTIVITY_MAX_ENTRIES;
  if (process.env.YUNSHU_TRUSTED_ORIGINS) cfg.trustedOrigins = String(process.env.YUNSHU_TRUSTED_ORIGINS).split(',').map(x => x.trim()).filter(Boolean);
  return cfg;
}
const CFG = loadConfig();
const PORT = CFG.port, TOKEN = CFG.token;
const ADMIN_USER = String(CFG.adminUser || 'admin');
const ACCESS_MODE = String(CFG.accessMode || 'account').toLowerCase() === 'public' ? 'public' : 'account';
const PUBLIC_MODE = ACCESS_MODE === 'public';
const PUBLIC_OWNER = String(CFG.publicOwner || 'public');
const PUBLIC_NAME = String(CFG.publicName || '公共空间').slice(0, 80);
const SESSION_TTL = Math.max(1, +CFG.sessionHours || 168) * 3600 * 1000;
const MAX_SESSIONS_PER_ACCOUNT = Math.max(1, Math.min(100, Math.floor(Number(CFG.maxSessionsPerAccount) || 25)));
const TEXT_PREVIEW_MAX = Math.max(4096, +CFG.textPreviewMaxBytes || 512 * 1024);
const SEARCH_INDEX_MAX = Math.max(4096, Math.min(16 * 1024 * 1024, +CFG.searchIndexMaxBytes || 2 * 1024 * 1024));
const ACTIVITY_MAX = Math.max(10, Math.min(2000, Number.isFinite(+CFG.activityMaxEntries) ? Math.floor(+CFG.activityMaxEntries) : 300));
const QUOTA = Math.floor((+CFG.quotaGB || 10) * 1024 ** 3);
const MAX_FILE = (+CFG.maxFileGB || 2) * 1024 ** 3;
const ZIP_LIMIT = (+CFG.zipLimitGB || 4) * 1024 ** 3;
const DOWNLOAD_CACHE_LIMIT = Math.max(1, Number(CFG.downloadCacheGB) || 8) * 1024 ** 3;
const VERSION_MAX = Math.max(0, Math.min(50, Number.isFinite(+CFG.versionMaxCount) ? Math.floor(+CFG.versionMaxCount) : 5));
const ORIGIN = CFG.origin || '*';

const DIR = path.resolve(__dirname, CFG.dataDir || './data');
const BLOBS = path.join(DIR, 'blobs');
const VERSIONS = path.join(DIR, 'versions');
const VAULT_DIR = path.join(DIR, 'vault');
const TMP = path.join(DIR, 'tmp');
const SEARCH_INDEX_DIR = path.join(DIR, 'search-index');
const DBF = path.join(DIR, 'db.json');
const DB_LOCK_FILE = path.join(DIR, 'db-write.lock');
const DB_TXN_FILE = path.join(DIR, 'db-transaction.json');
const AUDITF = path.join(DIR, 'audit.log');
const DAV_LOCKS_FILE = path.join(DIR, 'dav-locks.json');
fs.mkdirSync(BLOBS, { recursive: true });
fs.mkdirSync(VERSIONS, { recursive: true });
try{ fs.mkdirSync(VAULT_DIR, { recursive: true, mode:0o700 }); }catch(e){}
fs.mkdirSync(TMP, { recursive: true });
fs.mkdirSync(SEARCH_INDEX_DIR, { recursive: true });

/* 真实主机磁盘口径：统一读取数据目录所在文件系统，供 /me、存储概览与管理诊断复用。
   返回字节数；读取失败时返回 null，界面与 Agent 应显示“未知”而不是固定容量。 */
function hostDiskStats(){
  try{
    if (typeof fs.statfsSync !== 'function') return null;
    const st = fs.statfsSync(DIR);
    const bsize = Number(st.bsize) || 0;
    const totalBytes = (Number(st.blocks) || 0) * bsize;
    const freeBytes = (Number(st.bavail) || 0) * bsize;
    if (!(totalBytes > 0)) return null;
    return { totalBytes, freeBytes, usedBytes: Math.max(0, totalBytes - freeBytes) };
  }catch(e){ return null; }
}

/* 轻量审计日志：只记录元数据，不记录请求正文、令牌、Cookie 或文件内容。 */
function auditRecord(entry){
  try{
    const line = JSON.stringify({ at:new Date().toISOString(), ...entry }) + '\n';
    try{ if (fs.existsSync(AUDITF) && fs.statSync(AUDITF).size > 4 * 1024 * 1024){
      for (let i=2;i>=1;i--){ const from = AUDITF + '.' + i, to = AUDITF + '.' + (i+1); if (fs.existsSync(from)) fs.renameSync(from,to); }
      fs.renameSync(AUDITF, AUDITF + '.1');
    } }catch(e){}
    fs.appendFileSync(AUDITF, line, { encoding:'utf8', mode:0o600 });
  }catch(e){ console.warn('! 审计日志写入失败：' + String(e.message || e)); }
}
function readAudit(limit=50){
  try{
    if (!fs.existsSync(AUDITF)) return [];
    const raw = fs.readFileSync(AUDITF, 'utf8').split('\n').filter(Boolean);
    return raw.slice(-Math.max(1,Math.min(200,limit))).reverse().map(line=>{ try{ return JSON.parse(line); }catch(e){ return null; } }).filter(Boolean);
  }catch(e){ return []; }
}
function readAuditAll(maxLines=10000){
  const files = [AUDITF + '.2', AUDITF + '.1', AUDITF];
  let out = [];
  for (const f of files){
    try{
      if (!fs.existsSync(f)) continue;
      for (const line of fs.readFileSync(f, 'utf8').split('\n')){
        if (!line) continue;
        try{ const e = JSON.parse(line); if (e && typeof e === 'object' && !Array.isArray(e)) out.push(e); }catch(_){}
      }
    }catch(_){}
  }
  if (out.length > maxLines) out = out.slice(-maxLines);
  return out;
}
function auditFiltersFromQuery(u){
  const get = k => String(u.searchParams.get(k) || '').trim();
  const q = get('q').toLowerCase(), method = get('method').toUpperCase(), actor = get('actor'), owner = get('owner').toLowerCase();
  const statusRaw = get('status').toLowerCase();
  const from = get('from'), to = get('to');
  let fromMs = null, toMs = null;
  if (from){
    const t = Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(from) ? from + 'T00:00:00.000Z' : from);
    if (!Number.isFinite(t)) return { error:'开始时间格式无效' }; fromMs = t;
  }
  if (to){
    const t = Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(to) ? to + 'T23:59:59.999Z' : to);
    if (!Number.isFinite(t)) return { error:'结束时间格式无效' }; toMs = t;
  }
  if (fromMs != null && toMs != null && fromMs > toMs) return { error:'开始时间不能晚于结束时间' };
  return { q, method, actor, statusRaw, owner, fromMs, toMs };
}
function matchAudit(e, f){
  if (f.method && String(e.method || '').toUpperCase() !== f.method) return false;
  if (f.actor && String(e.actor || '') !== f.actor) return false;
  if (f.owner && String(e.owner || '').toLowerCase() !== f.owner) return false;
  if (f.statusRaw){
    const st = Number(e.status);
    if (/^[1-5]xx$/.test(f.statusRaw)){ if (Math.floor(st / 100) !== Number(f.statusRaw[0])) return false; }
    else if (f.statusRaw === 'success' || f.statusRaw === 'ok'){ if (!(st >= 200 && st < 400)) return false; }
    else if (f.statusRaw === 'error' || f.statusRaw === 'fail'){ if (!(st >= 400)) return false; }
    else { const want = Number(f.statusRaw); if (!Number.isFinite(want) || st !== want) return false; }
  }
  if (f.fromMs != null || f.toMs != null){
    const t = Date.parse(e.at); if (!Number.isFinite(t)) return false;
    if (f.fromMs != null && t < f.fromMs) return false;
    if (f.toMs != null && t > f.toMs) return false;
  }
  if (f.q){
    const hay = [e.at, e.actor, e.method, e.path, e.status, e.owner, e.ip, e.requestId].filter(v => v != null).join(' ').toLowerCase();
    if (!hay.includes(f.q)) return false;
  }
  return true;
}
function auditQuery(u){
  const f = auditFiltersFromQuery(u);
  if (f.error) return { error:f.error };
  const all = readAuditAll();
  const methods = [...new Set(all.map(e => e.method).filter(Boolean))].sort();
  const actors = [...new Set(all.map(e => e.actor).filter(Boolean))].sort().slice(0, 200);
  const matched = all.filter(e => matchAudit(e, f)).reverse();
  const byStatus = { '2xx':0, '3xx':0, '4xx':0, '5xx':0 };
  for (const e of matched){ const k = Math.floor(Number(e.status) / 100) + 'xx'; if (k in byStatus) byStatus[k]++; }
  return { entries:matched, methods, actors, summary:{ total:matched.length, byStatus } };
}
function auditCsv(entries){
  const cols = ['at','actor','method','path','status','owner','ip','requestId'];
  const head = ['时间','操作者','方法','路径','状态','属主','IP','请求ID'];
  const cell = v => {
    let x = v == null ? '' : String(v);
    if (/^[=+\-@]/.test(x)) x = "'" + x;
    return '"' + x.replace(/"/g, '""') + '"';
  };
  return '\uFEFF' + [head.map(cell).join(','), ...entries.map(e => cols.map(k => cell(e[k])).join(','))].join('\r\n') + '\r\n';
}

/* E36：启动迁移与事务恢复也必须先取得共享锁，避免第二进程以旧快照覆盖在线写入。 */
function acquireStartupDbLockSync(timeoutMs=120000){
  const host=os.hostname(),nonce=crypto.randomBytes(16).toString('hex'),started=Date.now();
  const sleeper=new Int32Array(new SharedArrayBuffer(4));
  while(Date.now()-started<timeoutMs){
    let fd;
    try{
      fd=fs.openSync(DB_LOCK_FILE,'wx',0o600);
      fs.writeFileSync(fd,JSON.stringify({pid:process.pid,host,nonce,created:Date.now()}));fs.fsyncSync(fd);fs.closeSync(fd);fd=undefined;
      return ()=>{try{const x=JSON.parse(fs.readFileSync(DB_LOCK_FILE,'utf8'));if(x.nonce===nonce&&x.pid===process.pid&&x.host===host)fs.unlinkSync(DB_LOCK_FILE);}catch(e){}};
    }catch(e){
      if(fd!==undefined)try{fs.closeSync(fd);}catch(e2){}
      if(e.code!=='EEXIST')throw e;
      try{const x=JSON.parse(fs.readFileSync(DB_LOCK_FILE,'utf8'));if(x.host===host){let alive=true;try{process.kill(Number(x.pid),0);}catch(pe){alive=pe.code==='EPERM';}if(!alive&&Date.now()-fs.statSync(DB_LOCK_FILE).mtimeMs>250){try{fs.unlinkSync(DB_LOCK_FILE);}catch(e2){};continue;}}}catch(e2){}
      Atomics.wait(sleeper,0,0,15);
    }
  }
  throw new Error('等待共享数据目录启动锁超时；请确认没有卡死的网盘进程');
}
const releaseStartupDbLock=acquireStartupDbLockSync();
/* E36：上传文件与 db.json 的两阶段提交恢复日志。只接受服务端生成的固定文件名。 */
function hashFileSync(abs){
  const fd=fs.openSync(abs,'r'), buf=Buffer.allocUnsafe(1024*1024), h=crypto.createHash('sha256');
  try{let n;while((n=fs.readSync(fd,buf,0,buf.length,null))>0)h.update(buf.subarray(0,n));return h.digest('hex');}
  finally{fs.closeSync(fd);}
}
function recoverPendingDbTransaction(){
  if(!fs.existsSync(DB_TXN_FILE))return;
  let journal=null;
  try{journal=JSON.parse(fs.readFileSync(DB_TXN_FILE,'utf8'));}catch(e){
    // A torn journal must not cause a database reset. Keep it for operator inspection.
    throw new Error('发现无法解析的 db-transaction.json；为保护数据已停止启动：'+String(e.message||e));
  }
  const pendingName=String(journal.pending||'');
  if(!/^db\.json\.pending-[a-f0-9]{16,64}$/.test(pendingName) || !validRecoveryId(journal.id) || !/^[a-f0-9]{64}$/.test(String(journal.sha256||'')) || !Number.isSafeInteger(Number(journal.size)) || Number(journal.size)<0){
    throw new Error('db-transaction.json 格式无效；为保护数据已停止启动');
  }
  const pendingPath=path.join(DIR,pendingName), blobPath=path.join(BLOBS,journal.id);
  if(fs.existsSync(pendingPath)){
    let verified=false;
    try{const st=fs.statSync(blobPath);verified=st.isFile()&&st.size===Number(journal.size)&&hashFileSync(blobPath)===journal.sha256;}catch(e){}
    if(verified){
      // The blob rename completed before the crash; finish the metadata side of the commit.
      fs.renameSync(pendingPath,DBF); fsyncDirectorySync(DIR);
      console.warn('· E36 已恢复一次中断的文件提交事务：'+journal.id);
    }else{
      // The blob never reached its commit point. Keep the previous db.json and discard pending metadata.
      try{fs.unlinkSync(pendingPath);}catch(e){}
      console.warn('! E36 丢弃未提交的数据库暂存快照：'+journal.id);
    }
  }
  try{fs.unlinkSync(DB_TXN_FILE);}catch(e){}
  fsyncDirectorySync(DIR);
}
function validRecoveryId(id){return typeof id==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(id)&&!['__proto__','prototype','constructor','toString','toLocaleString','valueOf','hasOwnProperty','isPrototypeOf','propertyIsEnumerable','__defineGetter__','__defineSetter__','__lookupGetter__','__lookupSetter__'].includes(id);}
/* ── 数据库装载：缺失表示新库；已有库损坏时必须停止，绝不静默覆盖为空库 ── */
function normalizeDatabase(raw){
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('db.json 顶层结构无效');
  let value;
  if (raw.items && typeof raw.items === 'object' && !Array.isArray(raw.items)) value = { shares:{}, users:{}, ...raw };
  else value = { items:raw, shares:{}, users:{} }; // 旧版平铺 → 迁移
  if (!value.items || typeof value.items !== 'object' || Array.isArray(value.items)) throw new Error('db.json items 结构无效');
  if (!value.shares || typeof value.shares !== 'object' || Array.isArray(value.shares)) value.shares = {};
  if (!value.users || typeof value.users !== 'object' || Array.isArray(value.users)) value.users = {};
  if (!value.tomb || typeof value.tomb !== 'object' || Array.isArray(value.tomb)) value.tomb = {};
  if (!value.hashIndex || typeof value.hashIndex !== 'object' || Array.isArray(value.hashIndex)) value.hashIndex = {};
  if (!value.tagMeta || typeof value.tagMeta !== 'object' || Array.isArray(value.tagMeta)) value.tagMeta = {};
  if (!value.versionPolicy || typeof value.versionPolicy !== 'object' || Array.isArray(value.versionPolicy)) value.versionPolicy = {};
  if (!value.activity || typeof value.activity !== 'object' || Array.isArray(value.activity)) value.activity = {};
  if (!value.notifications || typeof value.notifications !== 'object' || Array.isArray(value.notifications)) value.notifications = {};
  if (!value.groups || typeof value.groups !== 'object' || Array.isArray(value.groups)) value.groups = {};
  if (!value.libraries || typeof value.libraries !== 'object' || Array.isArray(value.libraries)) value.libraries = {};
  if (!value.totp || typeof value.totp !== 'object' || Array.isArray(value.totp)) value.totp = {};
  if (!Array.isArray(value.announcements)) value.announcements = [];
  if (!value.remoteJobs || typeof value.remoteJobs !== 'object' || Array.isArray(value.remoteJobs)) value.remoteJobs = {};
  if (!value.vaults || typeof value.vaults !== 'object' || Array.isArray(value.vaults)) value.vaults = {};
  if (!value.apiTokens || typeof value.apiTokens !== 'object' || Array.isArray(value.apiTokens)) value.apiTokens = {};
  if (!value.passkeys || typeof value.passkeys !== 'object' || Array.isArray(value.passkeys)) value.passkeys = {};
  if (!value.shareStats || typeof value.shareStats !== 'object' || Array.isArray(value.shareStats)) value.shareStats = {};
  if (!value.transferPolicies || typeof value.transferPolicies !== 'object' || Array.isArray(value.transferPolicies)) value.transferPolicies = {};
  if (!Array.isArray(value.transferEvents)) value.transferEvents = [];
  if (!value.approvals || typeof value.approvals !== 'object' || Array.isArray(value.approvals)) value.approvals = {};
  if (!value.mcpServers || typeof value.mcpServers !== 'object' || Array.isArray(value.mcpServers)) value.mcpServers = {};
  if (!value.tombOwners || typeof value.tombOwners !== 'object' || Array.isArray(value.tombOwners)) value.tombOwners = {};
  if (!value.spaceRev || typeof value.spaceRev !== 'object' || Array.isArray(value.spaceRev)) value.spaceRev = {};
  if (!value.spaceFloorRev || typeof value.spaceFloorRev !== 'object' || Array.isArray(value.spaceFloorRev)) value.spaceFloorRev = {};
  if (typeof value.rev !== 'number' || !Number.isFinite(value.rev)) value.rev = 0;
  return value;
}
function readDatabaseFromDisk(){
  try{ return normalizeDatabase(JSON.parse(fs.readFileSync(DBF, 'utf8'))); }
  catch(e){ if (e && e.code === 'ENOENT') return normalizeDatabase({items:{},shares:{},users:{}}); throw new Error('数据库文件无法安全读取，已停止启动以保护数据：' + String(e.message || e)); }
}
function dbFileSignature(){
  try{ const st=fs.statSync(DBF); return `${st.dev}:${st.ino}:${st.size}:${st.mtimeMs}`; }
  catch(e){ if(e.code==='ENOENT') return 'missing'; throw e; }
}
recoverPendingDbTransaction();
let db = readDatabaseFromDisk();
let dbDiskSignature = dbFileSignature();
/* ── 修订号 / 墓碑（供增量拉取） ── */
if (typeof db.rev !== 'number') db.rev = 0;
if (!db.tomb || typeof db.tomb !== 'object') db.tomb = {};
if (!db.users || typeof db.users !== 'object' || Array.isArray(db.users)) db.users = {};
/* ── 内容哈希索引（秒传/去重） ── */
if (!db.hashIndex || typeof db.hashIndex !== 'object' || Array.isArray(db.hashIndex)) db.hashIndex = {};
if (!db.tombOwners || typeof db.tombOwners !== 'object' || Array.isArray(db.tombOwners)) db.tombOwners = {};
if (!db.spaceRev || typeof db.spaceRev !== 'object' || Array.isArray(db.spaceRev)) db.spaceRev = {};
if (!db.spaceFloorRev || typeof db.spaceFloorRev !== 'object' || Array.isArray(db.spaceFloorRev)) db.spaceFloorRev = {};
if (!db.activity || typeof db.activity !== 'object' || Array.isArray(db.activity)) db.activity = {};
if (!db.notifications || typeof db.notifications !== 'object' || Array.isArray(db.notifications)) db.notifications = {};
if (!db.tagMeta || typeof db.tagMeta !== 'object' || Array.isArray(db.tagMeta)) db.tagMeta = {};
if (!db.notifications || typeof db.notifications !== 'object' || Array.isArray(db.notifications)) db.notifications = {};
if (!db.versionPolicy || typeof db.versionPolicy !== 'object' || Array.isArray(db.versionPolicy)) db.versionPolicy = {};
if (!db.groups || typeof db.groups !== 'object' || Array.isArray(db.groups)) db.groups = {};
if (!db.libraries || typeof db.libraries !== 'object' || Array.isArray(db.libraries)) db.libraries = {};
if (!db.totp || typeof db.totp !== 'object' || Array.isArray(db.totp)) db.totp = {};
if (!Array.isArray(db.announcements)) db.announcements = [];
if (!db.remoteJobs || typeof db.remoteJobs !== 'object' || Array.isArray(db.remoteJobs)) db.remoteJobs = {};
if (!db.vaults || typeof db.vaults !== 'object' || Array.isArray(db.vaults)) db.vaults = {};
if (!db.apiTokens || typeof db.apiTokens !== 'object' || Array.isArray(db.apiTokens)) db.apiTokens = {};
if (!db.passkeys || typeof db.passkeys !== 'object' || Array.isArray(db.passkeys)) db.passkeys = {};
if (!db.shareStats || typeof db.shareStats !== 'object' || Array.isArray(db.shareStats)) db.shareStats = {};
if (!db.transferPolicies || typeof db.transferPolicies !== 'object' || Array.isArray(db.transferPolicies)) db.transferPolicies = {};
if (!Array.isArray(db.transferEvents)) db.transferEvents = [];
if (!db.approvals || typeof db.approvals !== 'object' || Array.isArray(db.approvals)) db.approvals = {};
if (!db.mcpServers || typeof db.mcpServers !== 'object' || Array.isArray(db.mcpServers)) db.mcpServers = {};
/* ── E72 本地智能检索辅助 ───────────────────────────── */
const AI_STOP = new Set(['the','and','for','that','this','with','from','have','has','are','was','were','will','would','could','should','not','but','you','your','our','its','into','about','than','then','they','them','their','been','being','there','here','what','when','where','which','who','how','can','all','any','each','more','most','some','such','only','also','just','over','under','after','before','between','的','了','和','是','在','我','有','就','不','人','都','一','一个','上','也','很','到','说','要','去','你','会','着','没有','看','好','自己','这','那','以及','与','及','或','等','把','被','为','对','中','里','将','可以','进行','通过','我们','他们','这个','那个','一些','如果','因为','所以','但是','然后','已经','还是','或者','没有','不是']);
function aiTokens(text){
  const s0 = String(text || '').toLowerCase();
  const out = [];
  for (const m of s0.matchAll(/[a-z0-9][a-z0-9._-]{1,}|[\u4e00-\u9fff]+/g)){
    const w = m[0];
    if (/^[a-z0-9]/.test(w)){ if (w.length >= 2 && !AI_STOP.has(w)) out.push(w); }
    else {
      if (w.length === 1){ continue; }
      if (!AI_STOP.has(w)) out.push(w);
      for (let i = 0; i < w.length - 1; i++){ const bg = w.slice(i, i + 2); if (!AI_STOP.has(bg)) out.push(bg); }
    }
  }
  return out;
}
function aiDocMap(ownerIdArg){
  const items = Object.values(db.items).filter(it => itemOwnedBy(it, ownerIdArg) && !trashBlocked(it, ownerIdArg) && it.kind !== 'folder');
  return items;
}
async function aiCorpus(ownerIdArg){
  const sync = await syncSearchIndex(ownerIdArg);
  const docs = (sync && sync.index && sync.index.docs) || {};
  const files = aiDocMap(ownerIdArg);
  const list = [];
  for (const it of files){
    const entry = docs[it.id];
    const text = entry && typeof entry.text === 'string' ? entry.text : '';
    const tokens = aiTokens(String(it.name || '') + ' ' + String(it.name || '') + ' ' + text);
    const tf = new Map(); for (const t of tokens) tf.set(t, (tf.get(t) || 0) + 1);
    list.push({ it, text, tokens, tf, titleTokens:new Set(aiTokens(it.name || '')) });
  }
  const df = new Map();
  for (const d of list) for (const t of new Set(d.tokens)) df.set(t, (df.get(t) || 0) + 1);
  const N = Math.max(1, list.length);
  const idf = t => Math.log(1 + N / (1 + (df.get(t) || 0)));
  return { list, df, idf, index:sync ? sync.index : null, sync };
}
function aiRank(corpus, queryTokens, limit){
  const qset = [...new Set(queryTokens)];
  if (!qset.length) return [];
  const scored = [];
  for (const d of corpus.list){
    let score = 0, hits = 0;
    for (const t of qset){
      const n = d.tf.get(t) || 0; if (!n) continue;
      hits++;
      const weight = d.titleTokens.has(t) ? 2.4 : 1;
      score += (1 + Math.log(n)) * corpus.idf(t) * weight;
    }
    if (!score) continue;
    score = score / Math.sqrt(Math.max(8, d.tokens.length));
    if (d.titleTokens.size && [...qset].some(t => d.titleTokens.has(t))) score += 0.2;
    scored.push({ doc:d, score, hits });
  }
  scored.sort((a, b) => b.score - a.score || String(b.doc.it.modified || '').localeCompare(String(a.doc.it.modified || '')));
  return scored.slice(0, limit || 10);
}
function aiSentences(text){
  return String(text || '').replace(/\r/g, '').split(/(?<=[。！？!?\.])\s+|\n+/).map(x => x.replace(/\s+/g, ' ').trim()).filter(x => x.length >= 8).slice(0, 200);
}
function aiSummaryFor(doc, corpus){
  const sents = aiSentences(doc.text);
  const titleTok = [...doc.titleTokens];
  const freq = new Map();
  for (const [t, n] of doc.tf) if (!AI_STOP.has(t)) freq.set(t, n);
  const scored = sents.map((s, i) => {
    const ts = aiTokens(s); let sc = 0;
    for (const t of ts) sc += (1 + Math.log(freq.get(t) || 1)) * corpus.idf(t) * (titleTok.includes(t) ? 1.8 : 1);
    const posBoost = i === 0 ? 1.25 : (i < 3 ? 1.08 : 1);
    return { s, i, sc:sc * posBoost / Math.sqrt(Math.max(6, ts.length)) };
  });
  const top = scored.slice().sort((a, b) => b.sc - a.sc).slice(0, Math.min(3, Math.max(1, Math.ceil(sents.length / 4)))).sort((a, b) => a.i - b.i);
  const kw = [...doc.tf.entries()].filter(([t]) => !AI_STOP.has(t) && (corpus.df.get(t) || 0) >= Math.min(2, corpus.list.length)).sort((a, b) => (b[1] * corpus.idf(b[0])) - (a[1] * corpus.idf(a[0]))).slice(0, 8).map(([t]) => t);
  return { id:doc.it.id, name:doc.it.name, summary:top.map(x => x.s).join(' '), sentences:top.map(x => x.s), keywords:kw, sentenceCount:sents.length, chars:doc.text.length, readingMinutes:Math.max(1, Math.ceil(doc.text.length / 500)) };
}

/* ── E73 TOTP 双因素辅助（RFC 6238，零依赖） ─────────── */
function b32Encode(buf){
  const alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; let bits = '', out = '';
  for (const b of buf) bits += b.toString(2).padStart(8, '0');
  for (let i = 0; i + 5 <= bits.length; i += 5) out += alpha[parseInt(bits.slice(i, i + 5), 2)];
  if (bits.length % 5) out += alpha[parseInt(bits.slice(-(bits.length % 5)).padEnd(5, '0'), 2)];
  return out;
}
function b32Decode(str){
  const alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; let bits = '';
  for (const ch of String(str || '').toUpperCase().replace(/=+$/, '')){ const v = alpha.indexOf(ch); if (v < 0) continue; bits += v.toString(2).padStart(5, '0'); }
  const out = []; for (let i = 0; i + 8 <= bits.length; i += 8) out.push(parseInt(bits.slice(i, i + 8), 2));
  return Buffer.from(out);
}
function totpAt(secret, counter){
  const key = b32Decode(secret); const msg = Buffer.alloc(8); msg.writeUInt32BE(Math.floor(counter / 0x100000000), 0); msg.writeUInt32BE(counter >>> 0, 4);
  const h = crypto.createHmac('sha1', key).update(msg).digest(); const off = h[h.length - 1] & 0x0f;
  const code = ((h[off] & 0x7f) << 24 | h[off + 1] << 16 | h[off + 2] << 8 | h[off + 3]) % 1000000;
  return String(code).padStart(6, '0');
}
function verifyTotp(secret, code, afterStep = -1){
  const c = String(code || '').replace(/\s/g, ''); if (!/^\d{6}$/.test(c) || !secret) return null;
  const step = Math.floor(Date.now() / 1000 / 30);
  // E99：不再接受已使用过的时间步，防止同一 6 位验证码在有效窗口内被重放。
  for (let d = -1; d <= 1; d++){
    const usedStep = step + d;
    if (usedStep <= afterStep) continue;
    try{ if (same(totpAt(secret, usedStep), c)) return usedStep; }catch(_){}
  }
  return null;
}
function hashRecovery(code){ return crypto.createHash('sha256').update('ys-totp:' + String(code).toUpperCase().replace(/[^A-Z0-9]/g, '')).digest('hex'); }
function consumeRecovery(rec, code){
  if (!rec || !Array.isArray(rec.recovery) || !rec.recovery.length) return false;
  const h = hashRecovery(code); const i = rec.recovery.indexOf(h); if (i < 0) return false;
  rec.recovery.splice(i, 1); return true;
}
function totpRecord(principalId, create){
  if (!db.totp || typeof db.totp !== 'object' || Array.isArray(db.totp)) db.totp = {};
  if (!db.totp[principalId] && create) db.totp[principalId] = {};
  return db.totp[principalId] || null;
}

// E24: migrate the former shared workspace into the administrator's personal root.
// New accounts receive isolated ownership; existing records are never reassigned to a member.
let ownershipMigrationDirty = false;
for (const it of Object.values(db.items)) {
  if (!it.ownerId) { it.ownerId = 'admin'; ownershipMigrationDirty = true; }
  if (!it.modified) { it.modified = it.created && !Number.isNaN(Date.parse(it.created)) ? it.created : new Date().toISOString(); ownershipMigrationDirty = true; }
}
for (const sh of Object.values(db.shares || {})) if (!sh.ownerId) { sh.ownerId = 'admin'; ownershipMigrationDirty = true; }
for (const id of Object.keys(db.tomb || {})) if (!db.tombOwners[id]) { db.tombOwners[id] = 'admin'; ownershipMigrationDirty = true; }
// Scope legacy global SHA-256 entries to the owning personal space.
for (const [sha, id] of Object.entries({ ...db.hashIndex })) {
  if (String(sha).includes(':')) continue;
  const it = db.items[id];
  const scoped = String((it && it.ownerId) || 'admin') + ':' + sha;
  if (!db.hashIndex[scoped]) db.hashIndex[scoped] = id;
  delete db.hashIndex[sha]; ownershipMigrationDirty = true;
}

/* ── E34：登录会话改为持久化认证状态存储；Cookie SID 只保存其 HMAC 索引 ── */
function newSid(){ return crypto.randomBytes(24).toString('base64url'); }
function passwordDigest(password, salt){ return crypto.scryptSync(String(password), salt, 64).toString('hex'); }
function verifyPassword(password, account){
  if (!account || !account.salt || !account.passwordHash) return false;
  try{ return same(passwordDigest(password, account.salt), account.passwordHash); }catch(e){ return false; }
}
function publicAccount(account){ return { id:account.id, username:account.username, email:account.email || null, role:account.role, quotaBytes:Number(account.quotaBytes || 2*1024**3), enabled:account.enabled !== false, created:account.created, lastLogin:account.lastLogin || null }; }
function normalizeEmail(value){ return String(value || '').trim().toLowerCase(); }
function validEmail(value){ const e=normalizeEmail(value); return e.length<=254 && /^[a-z0-9.!#$%&'*+\/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$/.test(e); }
function validFromAddress(value){
  const raw=String(value||'').trim();
  if(!raw || raw.length>254 || /[\r\n]/.test(raw)) return false;
  const m=raw.match(/^([^<>]{1,80})\s*<([^<>]+)>$/);
  const addr=m?m[2].trim():raw;
  return validEmail(addr);
}
function emailConfigPublic(){
  const emailConfigured=!!(CFG.emailApiKey&&CFG.emailFrom);
  const captchaConfigured=!!(CFG.turnstileSiteKey&&CFG.turnstileSecretKey);
  return {
    provider:String(CFG.emailProvider||'resend'),
    emailFrom:String(CFG.emailFrom||''),
    adminEmail:normalizeEmail(CFG.adminEmail),
    emailConfigured,
    apiKeyConfigured:!!CFG.emailApiKey,
    apiKeyMasked:CFG.emailApiKey?'••••••••':'',
    captchaConfigured,
    turnstileSiteKey:String(CFG.turnstileSiteKey||''),
    turnstileSecretConfigured:!!CFG.turnstileSecretKey,
    otpLoginEnabled:emailConfigured,
    registrationEnabled:!!CFG.registrationEnabled,
    registrationReady:!!(CFG.registrationEnabled&&emailConfigured&&captchaConfigured),
  };
}
function persistConfigPatch(patch){
  let disk={};
  try{ disk=JSON.parse(fs.readFileSync(CONFIG_FILE,'utf8')); }catch(e){}
  const next={...disk,...patch};
  atomicWriteFileSync(CONFIG_FILE,JSON.stringify(next,null,2)+'\n',0o600);
  Object.assign(CFG,patch);
}
function accountByEmail(email){ const e=normalizeEmail(email); return Object.values(db.users || {}).find(a => normalizeEmail(a.email || '') === e) || null; }
function accountByName(name){
  const n = String(name || '').trim().toLowerCase();
  return Object.values(db.users || {}).find(a => String(a.username || '').toLowerCase() === n || normalizeEmail(a.email || '') === n) || null;
}
function principalFor(req){
  const s = req._session;
  return s ? { id:s.userId || 'admin', username:s.user, role:s.role || 'admin' } : { id:'admin', username:ADMIN_USER, role:'admin' };
}
function roleCanWrite(role){ return role === 'admin' || role === 'editor'; }
function validAccountName(name){ return /^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,31}$/.test(String(name || '')); }
function newAccountId(){ return 'u' + crypto.randomBytes(12).toString('hex'); }
function conflictCopyOf(rec, update){
  const stamp=new Date().toISOString().replace(/[:.]/g,'-').slice(0,19);
  const baseName=String(update.name || rec.name || '未命名文件');
  const ext=(baseName.match(/(\.[^.]+)$/)||[])[1] || '';
  const stem=ext ? baseName.slice(0,-ext.length) : baseName;
  const conflictName=(stem + '（冲突副本 ' + stamp + '）' + ext).slice(0,255);
  const sourceIds=[]; const seen=new Set(); let bytes=0;
  const ownerId = String(rec.ownerId || 'admin');
  const walk=id=>{ if(seen.has(id))return; seen.add(id); const node=db.items[id]; if(!node || !itemOwnedBy(node, ownerId))return; sourceIds.push(id); if(node.kind!=='folder')bytes+=Number(node.size)||0; if(node.kind==='folder') for(const child of Object.values(db.items)) if(child.parent===id && !child.trashed && itemOwnedBy(child, ownerId)) walk(child.id); };
  walk(rec.id);
  if(used(undefined, ownerId)+bytes>quotaFor(ownerId)) throw Object.assign(new Error('空间不足，无法自动保存冲突副本；请先释放空间'),{code:413});
  const idMap=new Map(), created=[];
  try{
    const cloneNode=(sourceId,parentId,root=false)=>{
      const source=db.items[sourceId]; if(!source)return null;
      const id=(root?'c':'d')+crypto.randomBytes(12).toString('hex'); idMap.set(sourceId,id);
      const next={...source,id,parent:parentId,name:root?conflictName:source.name,versions:[],trashed:false,modified:new Date().toISOString(),_rev:bumpRevision(ownerId)};
      delete next.thumbData; delete next.davProps; db.items[id]=next; created.push(id);
      if(source.kind!=='folder'){
        const src=path.join(BLOBS,safe(sourceId)), dst=path.join(BLOBS,safe(id));
        if(source.hasContent && fs.existsSync(src)){try{fs.linkSync(src,dst);}catch(e){fs.copyFileSync(src,dst);}}
        else if(source.hasContent){next.hasContent=false; next.size=0;}
        const thumb=path.join(BLOBS,safe(sourceId)+'.thumb');
        if(fs.existsSync(thumb)){try{fs.linkSync(thumb,path.join(BLOBS,safe(id)+'.thumb'));}catch(e){fs.copyFileSync(thumb,path.join(BLOBS,safe(id)+'.thumb'));}}
      }else{
        for(const child of Object.values(db.items).filter(x=>x.parent===sourceId && !x.trashed)) cloneNode(child.id,id,false);
      }
      return next;
    };
    const rootUpdate={...update};
    const root=cloneNode(rec.id,rootUpdate.parent===undefined?(rec.parent||'root'):rootUpdate.parent,true);
    if(root){ Object.assign(root,rootUpdate); root.id=created[0]; root.parent=rootUpdate.parent===undefined?(rec.parent||'root'):rootUpdate.parent; root.name=conflictName; root.versions=[]; root.trashed=false; root._rev=bumpRevision(ownerId); }
    return root;
  }catch(e){
    for(const id of created){ delete db.items[id]; for(const suffix of ['', '.thumb'])try{fs.unlinkSync(path.join(BLOBS,safe(id)+suffix));}catch(e2){} }
    throw e;
  }
}
function ifMatchForItem(header, rec){
  const value=String(header || '').trim();
  if(!value) return true; // legacy clients remain compatible; updated clients send the ETag.
  if(value==='*') return !!rec;
  return value.split(',').map(x=>x.trim()).includes(itemEtag(rec));
}

function sessionOf(req, u){
  const cookie = String(req.headers.cookie || '');
  const m = /(?:^|;\s*)yunshu_sid=([^;]+)/.exec(cookie);
  const sid = m ? (() => { try { return decodeURIComponent(m[1]); } catch (e) { return ''; } })() : '';
  if (!sid) return null;
  const sidKey = sessionStateKey(sid), now = Date.now();
  const result = authStateTransaction(state=>{
    const record=state.sessions[sidKey];
    if(!record)return {session:null,changed:false};
    if(!Number.isFinite(Number(record.created)) || !Number.isFinite(Number(record.expiresAt)) || now>=Number(record.expiresAt) || now-Number(record.created)>SESSION_TTL){
      delete state.sessions[sidKey];
      return {session:null,changed:true};
    }
    // 最近活动每分钟最多持久化一次，避免每个 API 请求都触发磁盘写入。
    const changed=now-Number(record.seen||record.created)>=60000;
    if(changed)record.seen=now;
    const account=record.userId&&record.userId!=='admin'?db.users[record.userId]:null;
    if(record.userId&&record.userId!=='admin'&&(!account||account.enabled===false)){
      delete state.sessions[sidKey];
      return {session:null,changed:true};
    }
    const displayUser=record.userId==='admin'?(normalizeEmail(CFG.adminEmail)||ADMIN_USER):(account?(account.email||account.username):'');
    return {session:{...record,user:displayUser,sid,sidKey},changed};
  },{writeIf:r=>!!(r&&r.changed)});
  return result&&result.session||null;
}
function setSessionCookie(res, sid, maxAgeSec, secure = false){
  const parts = [
    `yunshu_sid=${encodeURIComponent(sid)}`,
    'Path=/',
    'HttpOnly',
    'SameSite=Lax',
    ...(secure ? ['Secure'] : []),
    `Max-Age=${maxAgeSec}`,
  ];
  const prev = res.getHeader('Set-Cookie');
  const arr = prev ? (Array.isArray(prev) ? prev : [prev]) : [];
  arr.push(parts.join('; '));
  res.setHeader('Set-Cookie', arr);
}
function clearSessionCookie(res){
  res.setHeader('Set-Cookie', 'yunshu_sid=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0');
}
/* 登录失败限速：per-IP 10 次 / 5 分钟，记录也放入 E33 持久化认证状态。 */
function loginBlocked(ip){
  return authStateTransaction(state=>{const key=authRateKey('password-login-fail',ip),now=Date.now(),list=(state.limits[key]||[]).filter(t=>now-t<5*60*1000);state.limits[key]=list;return list.length>=10;});
}
function loginFailed(ip){
  authStateTransaction(state=>{const key=authRateKey('password-login-fail',ip),now=Date.now(),list=(state.limits[key]||[]).filter(t=>now-t<5*60*1000);list.push(now);state.limits[key]=list;});
}

/* E33/E34 认证状态：验证码、限流与登录会话落盘，并通过本地文件锁串行化读改写。
   注意：这是同一台主机/共享可靠本地文件系统上的协调，不等同 Redis，也不构成多主机集群。 */
const AUTH_STATE_FILE = path.join(DIR, 'auth-state.json');
const AUTH_STATE_LOCK = AUTH_STATE_FILE + '.lock';
const authWaitCell = new Int32Array(new SharedArrayBuffer(4));
function authStateDefaults(){ return { version:1, secret:crypto.randomBytes(32).toString('hex'), challenges:{}, limits:{}, sessions:{} }; }
function authStateTransaction(mutator,options={}){
  let lockFd=null, acquired=false;
  const until=Date.now()+10000;
  try{
    while(!acquired){
      try{ lockFd=fs.openSync(AUTH_STATE_LOCK,'wx',0o600); acquired=true; }
      catch(e){
        if(e.code!=='EEXIST') throw e;
        try{ const st=fs.statSync(AUTH_STATE_LOCK); if(Date.now()-st.mtimeMs>30000) fs.unlinkSync(AUTH_STATE_LOCK); }catch(e2){}
        if(Date.now()>until) throw new Error('认证状态锁等待超时，请检查是否有异常进程占用');
        Atomics.wait(authWaitCell,0,0,10);
      }
    }
    let state;
    try{ state=JSON.parse(fs.readFileSync(AUTH_STATE_FILE,'utf8')); }
    catch(e){ if(e.code==='ENOENT') state=authStateDefaults(); else throw new Error('认证状态文件损坏，已拒绝修改认证状态：'+e.message); }
    if(!state || state.version!==1 || typeof state.secret!=='string' || !state.secret || typeof state.challenges!=='object' || typeof state.limits!=='object') throw new Error('认证状态文件格式无效，已拒绝修改认证状态');
    if(!state.sessions || typeof state.sessions!=='object' || Array.isArray(state.sessions)) state.sessions={}; // E34：兼容 E33 认证状态文件
    const result=mutator(state);
    if(options.writeIf && !options.writeIf(result)) return result;
    const tmp=AUTH_STATE_FILE+'.'+process.pid+'.'+crypto.randomBytes(6).toString('hex')+'.tmp';
    const tmpFd=fs.openSync(tmp,'wx',0o600);
    try{fs.writeFileSync(tmpFd,JSON.stringify(state));fs.fsyncSync(tmpFd);}finally{fs.closeSync(tmpFd);}
    try{ fs.renameSync(tmp,AUTH_STATE_FILE); }catch(e){ try{fs.unlinkSync(tmp);}catch(e2){} throw e; }
    try{ fs.chmodSync(AUTH_STATE_FILE,0o600); }catch(e){}
    return result;
  }finally{
    if(lockFd!==null)try{fs.closeSync(lockFd);}catch(e){}
    if(acquired)try{fs.unlinkSync(AUTH_STATE_LOCK);}catch(e){}
  }
}
const AUTH_SECRET = authStateTransaction(st=>st.secret);
function sessionStateKey(sid){ return crypto.createHmac('sha256',AUTH_SECRET).update('session\n'+String(sid)).digest('hex'); }
function revokeSessionByKey(sidKey){ return authStateTransaction(state=>{const existed=!!state.sessions[sidKey];delete state.sessions[sidKey];return existed;},{writeIf:Boolean}); }
function revokeSession(sid){ return revokeSessionByKey(sessionStateKey(sid)); }
function cleanupImportRuntimeState(){
  const cleared = { uploads:0, downloadJobs:0, zipJobs:0, davLocks:0, remoteJobs:0 };
  // 断点上传：删除 TMP 中的 manifest 与对应分片，旧上传不能跨整库导入继续。
  try{
    const names = fs.existsSync(TMP) ? fs.readdirSync(TMP) : [];
    const uploadIds = new Set();
    for (const n of names){
      if (n.endsWith('.upload.json')){
        uploadIds.add(n.slice(0, -'.upload.json'.length));
        try{ fs.unlinkSync(path.join(TMP, n)); cleared.uploads++; }catch(e){}
      }
    }
    for (const n of names){
      const m = /^(.+)\.part\.\d+$/.exec(n);
      if (m && uploadIds.has(m[1])){ try{ fs.unlinkSync(path.join(TMP, n)); }catch(e){} }
    }
  }catch(e){}
  uploads.clear();
  // 下载队列：标记取消阻止异步准备重新落盘，销毁活动响应，删除快照与持久化清单。
  cleared.downloadJobs = downloadJobs.size;
  for (const job of downloadJobs.values()){ try{ job.status = 'cancelled'; job.updated = Date.now(); }catch(e){} }
  for (const set of activeDownloadResponses.values()) for (const r of set){ try{ r.destroy(); }catch(e){} }
  activeDownloadResponses.clear(); activeDownloadPreparations.clear();
  for (const id of [...downloadJobs.keys()]){
    try{ fs.unlinkSync(downloadPayloadPath(id)); }catch(e){}
    try{ fs.unlinkSync(downloadPayloadPath(id) + '.tmp'); }catch(e){}
  }
  downloadJobs.clear();
  try{ fs.rmSync(DOWNLOAD_JOBS_FILE, { force:true }); }catch(e){}
  // 打包任务
  cleared.zipJobs = zipJobs.size;
  zipJobs.clear();
  try{ fs.rmSync(ZIP_JOBS_FILE, { force:true }); }catch(e){}
  // WebDAV 锁与远端下载运行标记
  cleared.davLocks = davLocks.size;
  davLocks.clear();
  try{ persistDavLocks(); }catch(e){}
  for (const ctl of remoteAborts.values()){
    try{
      ctl.aborted = true; ctl.paused = false;
      for (const rq of ctl.reqSet) { try{ rq.destroy(); }catch(e){} }
      cleared.remoteJobs++;
    }catch(e){}
  }
  e62DupCache = null;
  return cleared;
}
function revokeNonAdminSessions(){
  return authStateTransaction(state=>{
    let count=0;
    for(const [key,record] of Object.entries(state.sessions)){
      if(record && record.userId && record.userId!=='admin'){ delete state.sessions[key]; count++; }
    }
    return count;
  },{writeIf:Boolean});
}
function revokeAccountSessions(userId,exceptSidKey=null){
  return authStateTransaction(state=>{let count=0;for(const [key,record] of Object.entries(state.sessions)){if(record.userId===userId&&key!==exceptSidKey){delete state.sessions[key];count++;}}return count;},{writeIf:n=>n>0});
}
function listAccountSessions(userId){
  const now=Date.now();
  return authStateTransaction(state=>Object.entries(state.sessions).filter(([,record])=>record.userId===userId&&Number(record.expiresAt)>now&&now-Number(record.created)<=SESSION_TTL).map(([sidKey,record])=>({...record,sidKey})),{writeIf:()=>false});
}
function findAndRevokeAccountSession(userId,sessionId){
  return authStateTransaction(state=>{for(const [key,record] of Object.entries(state.sessions)){if(record.userId===userId&&record.sessionId===sessionId){delete state.sessions[key];return {removed:true,sidKey:key};}}return {removed:false,sidKey:null};},{writeIf:r=>!!r.removed});
}
function countActiveSessions(){
  const now=Date.now();
  return authStateTransaction(state=>Object.values(state.sessions).filter(record=>Number(record.expiresAt)>now&&now-Number(record.created)<=SESSION_TTL).length,{writeIf:()=>false});
}
function authStateKey(purpose,email){ return crypto.createHmac('sha256',AUTH_SECRET).update(String(purpose)+'\\n'+normalizeEmail(email)).digest('hex'); }
function emailCodeDigest(key,code){ return crypto.createHmac('sha256',AUTH_SECRET).update(String(key)+'\\n'+String(code)).digest('hex'); }
function authRateKey(scope,value){ return crypto.createHmac('sha256',AUTH_SECRET).update(String(scope)+'\\n'+String(value)).digest('hex'); }
function authRateExceeded(state,key,windowMs,max,now=Date.now()){
  const list=(state.limits[key]||[]).filter(t=>now-t<windowMs); state.limits[key]=list; return list.length>=max;
}
function authRateAdd(state,key,now=Date.now()){ const list=state.limits[key]||[];list.push(now);state.limits[key]=list; }
function authChallengeStart(purpose,email,ip,options={}){
  const now=Date.now(), key=authStateKey(purpose,email), ipKey=authRateKey('ip:'+purpose,ip), emailKey=authRateKey('email:'+purpose,email);
  return authStateTransaction(state=>{
    const prev=state.challenges[key];
    if(prev && now-prev.sentAt<60000) return {error:'请间隔 60 秒后再获取验证码',status:429};
    const perEmail=options.perEmail||4,perIp=options.perIp||8;
    if(authRateExceeded(state,ipKey,3600000,perIp,now)||authRateExceeded(state,emailKey,3600000,perEmail,now)) return {error:'验证码发送过于频繁，请稍后再试',status:429};
    const code=String(crypto.randomInt(0,1000000)).padStart(6,'0');
    state.challenges[key]={digest:emailCodeDigest(key,code),createdAt:now,sentAt:now,expiresAt:now+600000,attempts:0,status:'pending'};
    authRateAdd(state,ipKey,now);authRateAdd(state,emailKey,now);
    return {code,key,digest:state.challenges[key].digest};
  });
}
function authChallengeActivate(key,digest){
  return authStateTransaction(state=>{const c=state.challenges[key];if(c&&c.digest===digest)c.status='active';return !!(c&&c.digest===digest);});
}
function authChallengeRemove(key,digest){ return authStateTransaction(state=>{const c=state.challenges[key];if(c&&(!digest||c.digest===digest))delete state.challenges[key];}); }
function authChallengeCheckInState(state,purpose,email,code,now=Date.now()){
  const key=authStateKey(purpose,email), c=state.challenges[key];
  if(!c||c.status!=='active'||now>c.expiresAt){delete state.challenges[key];return {ok:false,error:'验证码已过期或不存在，请重新获取'};}
  if(c.attempts>=5){delete state.challenges[key];return {ok:false,error:'验证码错误次数过多，请重新获取'};}
  if(!same(emailCodeDigest(key,code),c.digest)){c.attempts++;if(c.attempts>=5)delete state.challenges[key];return {ok:false,error:'邮箱验证码不正确'};}
  return {ok:true,key};
}
function consumeDurableOtp(purpose,email,code){
  return authStateTransaction(state=>{const result=authChallengeCheckInState(state,purpose,email,code);if(result.ok)delete state.challenges[result.key];return result.ok?'':result.error;});
}
function consumeDurableOtpPair(purposeA,emailA,codeA,purposeB,emailB,codeB){
  return authStateTransaction(state=>{
    const a=authChallengeCheckInState(state,purposeA,emailA,codeA), b=authChallengeCheckInState(state,purposeB,emailB,codeB);
    if(!a.ok||!b.ok)return !a.ok?a.error:b.error;
    delete state.challenges[a.key];delete state.challenges[b.key];return '';
  });
}
function recordAuthLimit(scope,value,windowMs,max){
  return authStateTransaction(state=>{const key=authRateKey(scope,value);if(authRateExceeded(state,key,windowMs,max))return false;authRateAdd(state,key);return true;});
}
/* E99：敏感操作（改邮箱、禁用 TOTP）的密码复核失败限速，按操作域与账号/IP 持久化计数。 */
const PASSWORD_ACTION_WINDOW = 5 * 60 * 1000, PASSWORD_ACTION_MAX = 8;
function passwordActionKey(scope, value){ return authRateKey('password-action-fail:' + String(scope || ''), value); }
function passwordActionBlocked(scope, value){
  const key = passwordActionKey(scope, value);
  return authStateTransaction(state=>authRateExceeded(state, key, PASSWORD_ACTION_WINDOW, PASSWORD_ACTION_MAX), { writeIf:()=>false });
}
function passwordActionFailed(scope, value){
  const key = passwordActionKey(scope, value);
  authStateTransaction(state=>{ authRateAdd(state, key); return true; });
}
function passwordActionClear(scope, value){
  const key = passwordActionKey(scope, value);
  authStateTransaction(state=>{ if (!state.limits[key]) return false; delete state.limits[key]; return true; }, { writeIf:Boolean });
}
async function verifyHuman(token, ip){
  if (!CFG.turnstileSiteKey || !CFG.turnstileSecretKey) return { ok:false, reason:'人机验证尚未配置' };
  if (!token || String(token).length>4096) return { ok:false, reason:'请先完成人机验证' };
  try{
    const r=await fetch(String(CFG.turnstileVerifyUrl || 'https://challenges.cloudflare.com/turnstile/v0/siteverify'),{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({secret:String(CFG.turnstileSecretKey),response:String(token),remoteip:String(ip||'')}) ,signal:AbortSignal.timeout(8000)});
    if(!r.ok)return {ok:false,reason:'人机验证服务暂不可用'};
    const j=await r.json(); return {ok:!!j.success,reason:j.success?'':'人机验证未通过'};
  }catch(e){ return {ok:false,reason:'人机验证服务连接失败'}; }
}
async function sendEmailMessage(to,subject,text){
  if (String(CFG.emailProvider||'resend')!=='resend') throw new Error('当前邮件服务商暂不支持');
  if (!CFG.emailApiKey || !CFG.emailFrom) throw new Error('邮件服务尚未配置');
  if (!validEmail(to)) throw new Error('收件邮箱地址无效');
  const r=await fetch('https://api.resend.com/emails',{method:'POST',headers:{Authorization:'Bearer '+String(CFG.emailApiKey),'Content-Type':'application/json'},body:JSON.stringify({from:String(CFG.emailFrom),to:[to],subject:String(subject).slice(0,160),text:String(text).slice(0,4000)}),signal:AbortSignal.timeout(10000)});
  if(!r.ok){ let msg='邮件发送失败'; try{const j=await r.json();msg=j.message||j.error||msg;}catch(e){} throw new Error(msg); }
  return true;
}
async function sendEmailOtp(email, code, purpose){
  const subjects={register:'云枢网盘注册验证码',login:'云枢网盘登录验证码',reset:'云枢网盘密码重置验证码',email_change_old:'云枢网盘原邮箱确认验证码',email_change_new:'云枢网盘新邮箱验证验证码'};
  const labels={register:'注册',login:'登录',reset:'密码重置',email_change_old:'原邮箱确认',email_change_new:'新邮箱验证'};
  const label=labels[purpose]||'身份验证';
  return sendEmailMessage(email,subjects[purpose]||'云枢网盘安全验证码',`你的云枢网盘${label}验证码为：${code}\n\n验证码 10 分钟内有效，最多可尝试 5 次。请勿向他人透露；若非本人操作，请忽略此邮件。`);
}
async function sendSecurityNotice(email,subject,text){
  if(!CFG.emailApiKey||!CFG.emailFrom||!validEmail(email))return false;
  return sendEmailMessage(email,subject,text);
}
function authDeviceLabel(ua){
  const x=String(ua||'').slice(0,240), platform=/Android/i.test(x)?'Android':/(iPhone|iPad|iPod)/i.test(x)?'iOS':/Windows/i.test(x)?'Windows':/(Macintosh|Mac OS)/i.test(x)?'macOS':/Linux/i.test(x)?'Linux':'未知设备';
  const browser=/Edg\//i.test(x)?'Edge':/Firefox\//i.test(x)?'Firefox':/(Chrome|CriOS)\//i.test(x)?'Chrome':/(Safari|Version)\//i.test(x)?'Safari':'浏览器';
  return platform+' · '+browser;
}
function createAccountSession(req,principal,account,requestedDeviceId,options={}){
  const sid=newSid(), now=Date.now(), ip=(req.socket && req.socket.remoteAddress) || '?', ua=String(req.headers['user-agent']||'').slice(0,240);
  const supplied=String(requestedDeviceId||'').trim();
  const deviceId=/^[a-zA-Z0-9_-]{16,100}$/.test(supplied)?supplied:crypto.randomBytes(18).toString('base64url');
  const fingerprint=crypto.createHmac('sha256',AUTH_SECRET).update(deviceId+'\n'+ua).digest('hex');
  const label=authDeviceLabel(ua);
  let newDevice=false;
  if(account){
    if(!Array.isArray(account.securityDevices))account.securityDevices=[];
    const known=account.securityDevices.find(d=>d.fingerprint===fingerprint);
    newDevice=!known;
    if(known){known.lastSeen=new Date(now).toISOString();known.label=label;known.deviceId=deviceId;}
    else account.securityDevices.push({fingerprint,deviceId,label,firstSeen:new Date(now).toISOString(),lastSeen:new Date(now).toISOString()});
    account.securityDevices.sort((a,b)=>Date.parse(b.lastSeen||0)-Date.parse(a.lastSeen||0));
    if(account.securityDevices.length>25)account.securityDevices=account.securityDevices.slice(0,25);
  }
  const sessionId=crypto.randomBytes(12).toString('base64url');
  const sidKey=sessionStateKey(sid);
  authStateTransaction(state=>{
    for(const [key,record] of Object.entries(state.sessions))if(!Number.isFinite(Number(record.expiresAt))||now>=Number(record.expiresAt)||now-Number(record.created)>SESSION_TTL)delete state.sessions[key];
    const existing=Object.entries(state.sessions).filter(([,record])=>record.userId===principal.id).sort((a,b)=>Number(a[1].seen||a[1].created)-Number(b[1].seen||b[1].created));
    while(existing.length>=MAX_SESSIONS_PER_ACCOUNT){const [oldest]=existing.shift();delete state.sessions[oldest];}
    state.sessions[sidKey]={userId:principal.id,role:principal.role,created:now,seen:now,expiresAt:now+SESSION_TTL,sessionId,deviceLabel:label,ip,userAgent:ua};return true;
  });
  if(account&&newDevice&&options.notify!==false){
    auditRecord({actor:principal.user,method:'NEW_DEVICE',path:'/auth/devices',status:200,ip,device:label});
    const notice=`你的云枢网盘账户刚刚在新设备登录。\n时间：${new Date(now).toISOString()}\n设备：${label}\n来源 IP：${ip}\n\n若不是本人操作，请立即在安全中心撤销其他设备会话并重置密码。`;
    sendSecurityNotice(account.email,'云枢网盘：检测到新设备登录',notice).catch(e=>auditRecord({actor:principal.user,method:'SECURITY_NOTICE_FAILED',path:'/auth/notice',status:502,reason:String(e.message||e).slice(0,160)}));
  }
  return {sid,sessionId,deviceId,label,newDevice};
}
function csrfTrustedHosts(req){
  const hosts = new Set();
  const host = String(req.headers.host || '').trim().toLowerCase();
  if (host) hosts.add(host);
  const list = Array.isArray(CFG.trustedOrigins) ? CFG.trustedOrigins : [];
  for (const raw of list){
    let v = String(raw || '').trim();
    if (!v) continue;
    if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(v)) v = 'https://' + v;
    try{
      const u = new URL(v);
      if ((u.protocol === 'http:' || u.protocol === 'https:') && u.host) hosts.add(u.host.toLowerCase());
    }catch(e){}
  }
  return hosts;
}
function csrfSourceState(req){
  const host=String(req.headers.host||'').toLowerCase();
  const origin=String(req.headers.origin||'');
  const referer=String(req.headers.referer||'');
  let sourceHost='';
  try{
    if(origin&&origin!=='null') sourceHost=new URL(origin).host.toLowerCase();
    else if(referer) sourceHost=new URL(referer).host.toLowerCase();
  }catch(e){return 'mismatch';}
  if(sourceHost) return csrfTrustedHosts(req).has(sourceHost) ? 'ok' : 'mismatch';
  return String(req.headers['sec-fetch-site']||'').toLowerCase()==='same-origin' ? 'ok' : 'missing';
}
function authCsrfAllowed(req){
  return csrfSourceState(req) === 'ok';
}
function currentMemberSession(req,u){
  const s=sessionOf(req,u);
  if(!s||!s.userId||s.userId==='admin')return null;
  const account=db.users[s.userId];
  if(!account||account.enabled===false)return null;
  return {session:s,account};
}
function publicDeviceSession(s,currentSidKey){
  return {id:s.sessionId||'',label:s.deviceLabel||'未知设备',ip:s.ip||'未知',userAgent:String(s.userAgent||'').slice(0,180),created:s.created,seen:s.seen,expiresAt:s.expiresAt,current:s.sidKey===currentSidKey};
}
async function sendRegistrationCode(email, code){ return sendEmailOtp(email,code,'register'); }
async function issueAuthFlowCode(purpose,email,ip){
  const reservation=authChallengeStart(purpose,email,ip,{perEmail:4,perIp:8});
  if(reservation.error)throw Object.assign(new Error(reservation.error),{status:reservation.status});
  try{ await sendEmailOtp(email,reservation.code,purpose); authChallengeActivate(reservation.key,reservation.digest); }
  catch(e){authChallengeRemove(reservation.key,reservation.digest);throw e;}
}
function consumeAuthFlowCode(purpose,email,code){return consumeDurableOtp(purpose,email,code);}
/* E34：验证码、限流和会话统一清理；状态由同机进程共享。 */
setInterval(() => {
  const now = Date.now();
  try{authStateTransaction(state=>{
    for(const [key,c] of Object.entries(state.challenges))if(now>c.expiresAt)delete state.challenges[key];
    for(const [key,list] of Object.entries(state.limits)){const kept=(list||[]).filter(t=>now-t<60*60*1000);if(kept.length)state.limits[key]=kept;else delete state.limits[key];}
    for(const [key,record] of Object.entries(state.sessions))if(!Number.isFinite(Number(record.expiresAt))||now>=Number(record.expiresAt)||now-Number(record.created)>SESSION_TTL)delete state.sessions[key];
  });}catch(e){console.warn('! 认证状态清理失败：'+e.message);}
}, 10 * 60 * 1000).unref();
/* ── 一次性迁移：旧版把缩略图 base64 存在记录里 → 拆到 blobs/<id>.thumb ── */
try{
  let migrated = false;
  const mSafe = s => String(s).replace(/[^\w.-]/g, '_');     // safe() 尚未初始化，本地实现
  for (const it of Object.values(db.items)){
    if (it._rev == null) it._rev = db.rev;
    const td = it.thumbData;
    if (typeof td === 'string' && td.startsWith('data:image')){
      const b64 = td.slice(td.indexOf(',') + 1);
      try{ fs.writeFileSync(path.join(BLOBS, mSafe(it.id) + '.thumb'), Buffer.from(b64, 'base64')); }catch (e) {}
      delete it.thumbData;
      it.hasThumb = true;
      migrated = true;
    }else if (it.thumbData !== undefined){
      delete it.thumbData;
      migrated = true;
    }
  }
  if (migrated){
    console.log('· 已把内嵌缩略图迁移到独立存储');
    try{ atomicWriteFileSync(DBF,JSON.stringify(db),0o600); dbDiskSignature=dbFileSignature(); }catch (e) {}   // 同步落盘，避免异常退出丢迁移
  }
}catch (e) { console.warn('! 缩略图迁移失败：' + e.message); }
function fsyncDirectorySync(dir){
  let fd; try{ fd=fs.openSync(dir, 'r'); fs.fsyncSync(fd); }catch(e){ /* Some filesystems do not support directory fsync. */ }
  finally{ if(fd!==undefined)try{fs.closeSync(fd);}catch(e){} }
}
function atomicWriteFileSync(target, data, mode=0o600){
  const temp = `${target}.tmp-${process.pid}-${crypto.randomBytes(8).toString('hex')}`;
  let fd;
  try{
    fd=fs.openSync(temp,'wx',mode);
    fs.writeFileSync(fd,data);
    fs.fsyncSync(fd);
    fs.closeSync(fd); fd=undefined;
    fs.renameSync(temp,target);
    fsyncDirectorySync(path.dirname(target));
  }catch(e){
    if(fd!==undefined)try{fs.closeSync(fd);}catch(e2){}
    try{fs.unlinkSync(temp);}catch(e2){}
    throw e;
  }
}
const dbTransactionContext = new AsyncLocalStorage();
let databaseRecoveryRequired=false;
function pidIsAlive(pid){
  if(!Number.isInteger(Number(pid)) || Number(pid)<=0) return false;
  try{ process.kill(Number(pid),0); return true; }catch(e){ return e.code==='EPERM'; }
}
async function acquireDbWriteLock(timeoutMs=30000){
  const started=Date.now(), nonce=crypto.randomBytes(16).toString('hex'), host=os.hostname();
  while(Date.now()-started<timeoutMs){
    let fd;
    try{
      fd=fs.openSync(DB_LOCK_FILE,'wx',0o600);
      const payload=JSON.stringify({pid:process.pid,host,nonce,created:Date.now()});
      fs.writeFileSync(fd,payload); fs.fsyncSync(fd); fs.closeSync(fd); fd=undefined;
      let released=false;
      return ()=>{
        if(released)return; released=true;
        try{const current=JSON.parse(fs.readFileSync(DB_LOCK_FILE,'utf8'));if(current.nonce===nonce&&current.pid===process.pid&&current.host===host)fs.unlinkSync(DB_LOCK_FILE);}catch(e){}
      };
    }catch(e){
      if(fd!==undefined)try{fs.closeSync(fd);}catch(e2){}
      if(e.code!=='EEXIST') throw e;
      // Only reclaim a demonstrably dead owner on this host. Never guess about a remote host lock.
      try{
        const record=JSON.parse(fs.readFileSync(DB_LOCK_FILE,'utf8'));
        if(record.host===host && !pidIsAlive(record.pid)){
          const st=fs.statSync(DB_LOCK_FILE);
          if(Date.now()-st.mtimeMs>250){ try{fs.unlinkSync(DB_LOCK_FILE);}catch(e2){}; continue; }
        }
      }catch(e2){
        try{const st=fs.statSync(DB_LOCK_FILE);if(Date.now()-st.mtimeMs>10*60*1000)fs.unlinkSync(DB_LOCK_FILE);}catch(e3){}
      }
      await new Promise(resolve=>setTimeout(resolve,12+Math.floor(Math.random()*12)));
    }
  }
  throw Object.assign(new Error('共享数据目录正被其他写入占用，请稍后重试'),{code:'DB_LOCK_TIMEOUT'});
}
function refreshDbFromDisk(force=false){
  const sig=dbFileSignature();
  if(!force && sig===dbDiskSignature)return false;
  if(sig==='missing' && dbDiskSignature!=='missing') throw new Error('数据库文件意外消失；拒绝以空库覆盖现有数据');
  db=readDatabaseFromDisk();
  dbDiskSignature=dbFileSignature();
  return true;
}
async function withDbWriteLock(fn){
  const inherited=dbTransactionContext.getStore();
  if(inherited && inherited.locked)return await fn();
  const release=await acquireDbWriteLock();
  try{
    refreshDbFromDisk(true);
    return await dbTransactionContext.run({locked:true},fn);
  }finally{release();}
}
const save = () => {
  if(!dbTransactionContext.getStore()?.locked && process.env.NODE_ENV !== 'test-startup'){
    // Startup migrations are the only deliberate exception; request/background writes must hold the shared lock.
    if(serverStarted) throw new Error('database write attempted without shared transaction lock');
  }
  atomicWriteFileSync(DBF,JSON.stringify(db),0o600);
  dbDiskSignature=dbFileSignature();
};
let serverStarted=false;
if (ownershipMigrationDirty) { try { save(); } catch (e) { console.warn('! E24 ownership migration not yet persisted: ' + String(e.message || e)); } }
const startupSpaceAudit=auditSpaceInvariants();
if(!startupSpaceAudit.ok) console.warn('! E42 空间完整性告警：'+JSON.stringify(startupSpaceAudit));
releaseStartupDbLock();
/* 合并写入：高频小改动（缩略图、修订号）用短延迟合并，避免同步落盘风暴 */
let saveTimer = null;
const saveSoon = () => {
  if (saveTimer) return;
  saveTimer = setTimeout(() => { saveTimer = null; try{ save(); }catch (e) { console.warn('! 落盘失败：' + e.message); } }, 150);
  if (saveTimer.unref) saveTimer.unref();
};
const items = () => db.items;
const shares = () => db.shares;
const ownerOf = principal => String((principal && principal.id) || 'admin');
const itemOwnedBy = (it, ownerId) => !!it && String(it.ownerId || 'admin') === String(ownerId || 'admin');
const ownerItems = ownerId => Object.values(db.items).filter(it => itemOwnedBy(it, ownerId));
/* E49 流转账本：按账户隔离的操作流水，只记元数据；不写入文件正文、留言正文、提取码或令牌。 */
function activityCategory(type){
  if(type==='trash'||type==='restore'||type==='delete') return 'trash';
  if(type==='share_create'||type==='share_update'||type==='share_revoke'||type==='comment'||type==='comment_delete'||type==='comment_reply') return 'share';
  if(type==='version_restore'||type==='version_delete'||type==='version_note'||type==='version_prune') return 'version';
  return 'file';
}
function activityClean(value, max=120){
  return String(value == null ? '' : value).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, max);
}
function recordActivity(ownerId, type, info={}){
  if(PUBLIC_MODE) return null; // 公共投递版不保留账户流转账本
  const scope=String(ownerId || 'admin');
  if(!db.activity || typeof db.activity !== 'object' || Array.isArray(db.activity)) db.activity={};
  const list=Array.isArray(db.activity[scope]) ? db.activity[scope] : [];
  const t=activityClean(type || 'update', 32) || 'update';
  const entry={
    id:'ac' + crypto.randomBytes(8).toString('hex'),
    at:new Date().toISOString(),
    type:t,
    category:activityCategory(t),
    actor:activityClean(info.actor || '我', 40) || '我',
  };
  if(info.itemId && validId(info.itemId)) entry.itemId=info.itemId;
  const name=activityClean(info.name, 160); if(name) entry.name=name;
  const kind=activityClean(info.kind, 24); if(kind) entry.kind=kind;
  const size=Number(info.size); if(Number.isFinite(size) && size>=0) entry.size=size;
  if(info.detail && typeof info.detail === 'object' && !Array.isArray(info.detail)){
    const detail={};
    for(const [key, value] of Object.entries(info.detail)){
      if(!/^[a-zA-Z][a-zA-Z0-9]{0,23}$/.test(key)) continue;
      if(typeof value === 'string') detail[key]=activityClean(value, 120);
      else if(typeof value === 'number' && Number.isFinite(value)) detail[key]=value;
      else if(typeof value === 'boolean') detail[key]=value;
    }
    if(Object.keys(detail).length) entry.detail=detail;
  }
  list.unshift(entry);
  db.activity[scope]=list.slice(0, ACTIVITY_MAX);
  return entry;
}

/* E66 通知中心：分享留言、访客编辑、投递等协作事件写入属主通知箱（仅元数据）。 */
function pushNotification(ownerId, info={}){
  if(PUBLIC_MODE) return null;
  const scope=String(ownerId || 'admin');
  if(!db.notifications || typeof db.notifications !== 'object' || Array.isArray(db.notifications)) db.notifications={};
  const list=Array.isArray(db.notifications[scope]) ? db.notifications[scope] : [];
  const t=['comment','share_edit','drop','share_access','remote','approval'].includes(info.type) ? info.type : 'share';
  const entry={
    id:'nt' + crypto.randomBytes(8).toString('hex'),
    at:new Date().toISOString(),
    type:t,
    read:false,
    actor:activityClean(info.actor || '访客', 40) || '访客',
    name:activityClean(info.name, 120) || '分享链接',
  };
  if(info.itemId && validId(info.itemId)) entry.itemId=info.itemId;
  if(info.share && validShareSlug(info.share)) entry.share=String(info.share);
  if(info.shareName) entry.shareName=activityClean(info.shareName, 100);
  if(info.approvalId && /^ap[0-9a-f]{8,40}$/i.test(String(info.approvalId))){
    entry.approvalId=String(info.approvalId);
    entry.approvalEvent=activityClean(info.approvalEvent || 'submitted', 24) || 'submitted';
  }
  if(Number.isFinite(Number(info.size))) entry.size=Number(info.size);
  list.unshift(entry);
  db.notifications[scope]=list.slice(0, 120);
  return entry;
}
function activityForOwner(ownerId){
  const scope=String(ownerId || 'admin');
  const list=Array.isArray(db.activity && db.activity[scope]) ? db.activity[scope] : [];
  return list.filter(e => e && typeof e === 'object' && typeof e.id === 'string' && typeof e.at === 'string' && typeof e.type === 'string')
    .map(e => ({ ...e, category:activityCategory(e.type) }));
}
function activityStats(list){
  const now=Date.now();
  const dayStart=new Date(); dayStart.setHours(0,0,0,0);
  const weekStart=now - 7 * 86400000;
  const stats={ total:list.length, today:0, week:0, byCategory:{ file:0, trash:0, share:0, version:0 } };
  for(const e of list){
    const t=Date.parse(e.at) || 0;
    if(t >= dayStart.getTime()) stats.today++;
    if(t >= weekStart) stats.week++;
    if(stats.byCategory[e.category] != null) stats.byCategory[e.category]++;
  }
  return stats;
}
/* E42：存储不变量审计。只返回聚合计数，不暴露成员文件名或内容。 */
function auditSpaceInvariants(){
  const known=new Set(['admin','public',String(CFG.publicOwner||'public'),...Object.keys(db.users||{})]);
  let missingOwner=0,unknownOwner=0,orphanParent=0,crossOwnerParent=0,missingShareOwner=0,crossOwnerShare=0,bareHash=0,invalidHash=0;
  for(const it of Object.values(db.items||{})){
    const owner=String(it && it.ownerId || 'admin');
    if(!it || !it.ownerId) missingOwner++;
    if(!known.has(owner)) unknownOwner++;
    const parent=it && it.parent;
    if(parent && parent!=='root'){
      const p0=db.items[parent];
      if(!p0) orphanParent++;
      else if(String(p0.ownerId||'admin')!==owner) crossOwnerParent++;
    }
  }
  for(const sh of Object.values(db.shares||{})){
    const owner=String(sh && sh.ownerId || 'admin');
    if(!sh || !sh.ownerId) missingShareOwner++;
    if(!known.has(owner)) crossOwnerShare++;
    const target=sh && db.items[sh.id];
    if(target && String(target.ownerId||'admin')!==owner) crossOwnerShare++;
  }
  for(const key of Object.keys(db.hashIndex||{})){
    if(!String(key).includes(':')){ bareHash++; continue; }
    const [owner,sha]=String(key).split(':');
    if(!known.has(owner)||!/^[a-f0-9]{64}$/i.test(sha||'')) invalidHash++;
  }
  const issues=missingOwner+unknownOwner+orphanParent+crossOwnerParent+missingShareOwner+crossOwnerShare+bareHash+invalidHash;
  return {
    ok:issues===0, checkedAt:new Date().toISOString(), issues,
    counts:{items:Object.keys(db.items||{}).length,shares:Object.keys(db.shares||{}).length,hashKeys:Object.keys(db.hashIndex||{}).length},
    missingOwner,unknownOwner,orphanParent,crossOwnerParent,missingShareOwner,crossOwnerShare,bareHash,invalidHash,
  };
}
const currentRevision = ownerId => {
  const scope=String(ownerId || 'admin');
  let max=Number(db.spaceRev && db.spaceRev[scope]) || 0;
  for (const it of Object.values(db.items)) if(itemOwnedBy(it,scope)) max=Math.max(max,Number(it._rev)||0);
  for (const [id,r] of Object.entries(db.tomb || {})) if(String(db.tombOwners[id] || 'admin')===scope) max=Math.max(max,Number(r)||0);
  return max;
};
const bumpRevision = ownerId => {
  const scope=String(ownerId || 'admin');
  const next=currentRevision(scope)+1;
  db.rev=(Number(db.rev)||0)+1;
  if(!db.spaceRev || typeof db.spaceRev!=='object') db.spaceRev={};
  db.spaceRev[scope]=next;
  return next;
};
const folderOf = (id, ownerId='admin') => Object.values(db.items).filter(x => x.parent === id && !x.trashed && itemOwnedBy(x, ownerId));

const versionBytes = it => Array.isArray(it.versions) ? it.versions.reduce((n, v) => n + (Number(v && v.size) || 0), 0) : 0;
const used = (skip, ownerId='admin') => Object.values(db.items).reduce((s, x) => s + (itemOwnedBy(x, ownerId) && x.id !== skip ? (x.size || 0) + versionBytes(x) : 0), 0) + vaultUsedBytes(ownerId);
const hashKey = (ownerId, sha) => String(ownerId || 'admin') + ':' + String(sha || '').toLowerCase();
const hashLookup = (ownerId, sha) => db.hashIndex[hashKey(ownerId, sha)];
const quotaFor = ownerId => {
  if (PUBLIC_MODE && String(ownerId || '') === PUBLIC_OWNER) return QUOTA;
  const member = !!(ownerId && ownerId !== 'admin'); const a = member ? db.users[ownerId] : null;
  const q = Number(a && a.quotaBytes); return Math.floor(Number.isFinite(q) && q > 0 ? q : (member ? 2*1024**3 : QUOTA));
};
const same = (a, b) => { const x = Buffer.from(a), y = Buffer.from(b); return x.length === y.length && crypto.timingSafeEqual(x, y); };
/* 有效类型：旧上传/导入可能把非文件夹都记成 file；按扩展名与 MIME 统一还原，
   让 /files、/storage/overview、/admin/stats 与自动标签使用同一口径（与前端 kindFromName 对齐）。 */
function effectiveKindOf(it){
  if (!it || it.kind === 'folder') return (it && it.kind) || 'file';
  if (it.kind && it.kind !== 'file') return String(it.kind);
  const n = String(it.name || '');
  const e = n.includes('.') ? n.split('.').pop().toLowerCase() : '';
  if (['png','jpg','jpeg','gif','webp','heic','svg'].includes(e)) return e === 'svg' ? 'code' : 'image';
  if (['mp4','mov','mkv','avi','webm'].includes(e)) return 'video';
  if (['mp3','m4a','wav','flac','aac','ogg'].includes(e)) return 'audio';
  if (e === 'pdf') return 'pdf';
  if (['doc','docx','rtf','md','txt'].includes(e)) return (e === 'md' || e === 'txt') ? 'code' : 'doc';
  if (['xls','xlsx','csv','numbers'].includes(e)) return 'sheet';
  if (['ppt','pptx','key'].includes(e)) return 'slide';
  if (['zip','rar','7z','tar','gz'].includes(e)) return 'archive';
  if (['fig','sketch','psd','ai','xd'].includes(e)) return 'fig';
  const m = String(it.mime || '').toLowerCase();
  if (m.startsWith('image/')) return 'image';
  if (m.startsWith('video/')) return 'video';
  if (m.startsWith('audio/')) return 'audio';
  if (m === 'application/pdf') return 'pdf';
  if (m.startsWith('text/')) return 'code';
  return 'file';
}
/* 对外条目：剔除内部字段，按磁盘实时计算缩略图标志 */
const itemEtag = it => `"${String(it.id)}-${String(it._rev || 0)}"`;
const pub = it => {
  const r = { ...it };
  r.kind = effectiveKindOf(it);
  r.revision = Number(it._rev || 0);
  r.etag = itemEtag(it);
  delete r._rev;
  delete r.thumbData;
  delete r.versions; // 历史清单按需通过 /files/:id/versions 获取，避免污染常规同步载荷
  delete r.davProps; // WebDAV dead properties 仅通过 PROPFIND 暴露
  r.tags = e62ManualTags(it);
  r.autoTags = e62AutoTags(it);
  if (r.kind !== 'folder') r.hasThumb = fs.existsSync(path.join(BLOBS, safe(it.id) + '.thumb'));
  return r;
};
const fails = new Map();                                   // ip → 近 60 秒内的失败时间戳
const mcpFails = new Map();                                // ip → 近 60 秒内 /mcp 失败时间戳（独立桶，放宽到 600 次/分钟）
const shareFails = new Map();                              // 分享 slug → 近 10 分钟提取码失败时间戳
const shareCommentHits = new Map();                        // ip → 近 60 秒留言时间戳（限速）
const shareEditHits = new Map();                           // E117：ip → 近 60 秒分享在线编辑时间戳（限速）
/* 失败表防内存膨胀：定时清除已过窗口的键 */
setInterval(() => {
  const now = Date.now();
  for (const [ip, list] of fails){
    const kept = list.filter(t => now - t < 60000);
    if (kept.length) fails.set(ip, kept); else fails.delete(ip);
  }
  for (const [slug, list] of shareFails){
    const kept = list.filter(t => now - t < 600000);
    if (kept.length) shareFails.set(slug, kept); else shareFails.delete(slug);
  }
  for (const [ip, list] of shareCommentHits){
    const kept = list.filter(t => now - t < 60000);
    if (kept.length) shareCommentHits.set(ip, kept); else shareCommentHits.delete(ip);
  }
  for (const [ip, list] of shareEditHits){
    const kept = list.filter(t => now - t < 60000);
    if (kept.length) shareEditHits.set(ip, kept); else shareEditHits.delete(ip);
  }
}, 5 * 60 * 1000).unref();
const safe = s => String(s).replace(/[^\w.-]/g, '_');                    // 文件系统 id 净化
const validId = s => typeof s === 'string' && s.length >= 1 && s.length <= 128 && /^[A-Za-z0-9_-]+$/.test(s) && !['__proto__','prototype','constructor','toString','toLocaleString','valueOf','hasOwnProperty','isPrototypeOf','propertyIsEnumerable','__defineGetter__','__defineSetter__','__lookupGetter__','__lookupSetter__'].includes(s);
const validShareSlug = s => typeof s === 'string' && /^[A-Za-z0-9_-]{4,32}$/.test(s);
const validName = s => typeof s === 'string' && s.trim().length > 0 && [...s].length <= 255 && !/[\x00-\x1f\x7f\\/]/.test(s) && s !== '.' && s !== '..';
function trashAncestorBlocked(it, ownerId='admin'){
  if (!it) return true;
  let p = it.parent, guard = 0;
  while (p && p !== 'root'){
    if (++guard > 10000) return true;
    const par = db.items[p];
    if (!par || !itemOwnedBy(par, ownerId) || par.trashed) return true;
    p = par.parent;
  }
  return false;
}
function trashBlocked(it, ownerId='admin'){
  return !it || !!it.trashed || trashAncestorBlocked(it, ownerId);
}
function parentIsValid(parent, ownerId='admin'){ return parent === 'root' || (!!db.items[parent] && itemOwnedBy(db.items[parent], ownerId) && db.items[parent].kind === 'folder' && !db.items[parent].trashed && !trashAncestorBlocked(db.items[parent], ownerId)); }
function isWithin(nodeId, ancestorId){
  let cur = db.items[nodeId], seen = new Set();
  while (cur && cur.parent && cur.parent !== 'root' && !seen.has(cur.id)){
    if (cur.parent === ancestorId) return true;
    seen.add(cur.id); cur = db.items[cur.parent];
  }
  return false;
}
const zipName = s => String(s).replace(/[\x00-\x1f\\/:*?"<>|]/g, '_').replace(/\.\./g, '_') || 'file';   // ZIP 内显示名：保留中文，只去掉路径/控制字符
const send = (res, code, obj) => {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(obj === undefined ? '' : JSON.stringify(obj));
};
const body = (req, max = 2 * 1024 * 1024) => new Promise((ok, no) => {
  const c = []; let n = 0;
  req.on('data', d => { n += d.length; if (n > max){ no(Object.assign(new Error('too large'), { code: 413 })); req.destroy(); } else c.push(d); });
  req.on('end', () => ok(Buffer.concat(c)));
  req.on('error', no);
});

const MIME = {
  '.html':'text/html; charset=utf-8', '.htm':'text/html; charset=utf-8', '.css':'text/css', '.js':'text/javascript',
  '.json':'application/json', '.png':'image/png', '.jpg':'image/jpeg', '.jpeg':'image/jpeg', '.gif':'image/gif',
  '.webp':'image/webp', '.svg':'image/svg+xml', '.ico':'image/x-icon', '.pdf':'application/pdf',
  '.mp4':'video/mp4', '.webm':'video/webm', '.mov':'video/quicktime', '.m4a':'audio/mp4', '.mp3':'audio/mpeg',
  '.wav':'audio/wav', '.ogg':'audio/ogg', '.txt':'text/plain; charset=utf-8', '.md':'text/plain; charset=utf-8',
  '.zip':'application/zip', '.csv':'text/csv; charset=utf-8', '.woff2':'font/woff2',
};
const mimeOf = f => MIME[path.extname(String(f)).toLowerCase()] || 'application/octet-stream';

/* ── ZIP 打包（store + 数据描述符，单遍流式，零依赖） ── */
const crcTable = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++){ let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
  return t;
})();
const crc32 = (buf, prev = 0) => {
  let c = ~prev >>> 0;
  for (let i = 0; i < buf.length; i++) c = crcTable[(c ^ buf[i]) & 0xFF] ^ (c >>> 8);
  return ~c >>> 0;
};
const dosTime = d => ((d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() / 2)) & 0xFFFF;
const dosDate = d => (((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate()) & 0xFFFF;

function zipLocalHeader(name, isDir, mtime){
  const n = Buffer.from((isDir ? name + '/' : name), 'utf8');
  const b = Buffer.alloc(30 + n.length);
  b.writeUInt32LE(0x04034b50, 0);
  b.writeUInt16LE(20, 4);            // version needed
  b.writeUInt16LE(0x0808, 6);        // flags：UTF-8 文件名 + 数据描述符
  b.writeUInt16LE(0, 8);            // method：store
  b.writeUInt16LE(dosTime(mtime), 10);
  b.writeUInt16LE(dosDate(mtime), 12);
  b.writeUInt32LE(0, 14);           // crc（数据描述符给出）
  b.writeUInt32LE(0, 18);           // comp size
  b.writeUInt32LE(0, 22);           // uncomp size
  b.writeUInt16LE(n.length, 26);
  b.writeUInt16LE(0, 28);
  n.copy(b, 30);
  return b;
}
function zipDataDesc(crc, size){
  const b = Buffer.alloc(16);
  b.writeUInt32LE(0x08074b50, 0);
  b.writeUInt32LE(crc, 4);
  b.writeUInt32LE(size, 8);
  b.writeUInt32LE(size, 12);
  return b;
}
function zipCentral(e){
  const n = Buffer.from(e.name, 'utf8');
  const b = Buffer.alloc(46 + n.length);
  b.writeUInt32LE(0x02014b50, 0);
  b.writeUInt16LE(20, 4);            // version made by
  b.writeUInt16LE(20, 6);            // version needed
  b.writeUInt16LE(e.flags == null ? 0x0808 : e.flags, 8);   // flags
  b.writeUInt16LE(0, 10);            // method
  b.writeUInt16LE(e.time, 12);
  b.writeUInt16LE(e.date, 14);
  b.writeUInt32LE(e.crc, 16);
  b.writeUInt32LE(e.size, 20);
  b.writeUInt32LE(e.size, 24);
  b.writeUInt16LE(n.length, 28);
  b.writeUInt16LE(0, 30);            // extra len
  b.writeUInt16LE(0, 32);            // comment len
  b.writeUInt16LE(0, 34);            // disk start
  b.writeUInt16LE(0, 36);            // internal attrs
  b.writeUInt32LE(e.isDir ? 0x10 : 0, 38);   // external attrs
  b.writeUInt32LE(e.offset, 42);     // local header offset
  n.copy(b, 46);
  return b;
}
function zipEnd(cdCount, cdSize, cdOffset){
  const b = Buffer.alloc(22);
  b.writeUInt32LE(0x06054b50, 0);
  b.writeUInt16LE(0, 4); b.writeUInt16LE(0, 6);
  b.writeUInt16LE(cdCount, 8); b.writeUInt16LE(cdCount, 10);
  b.writeUInt32LE(cdSize, 12); b.writeUInt32LE(cdOffset, 16);
  b.writeUInt16LE(0, 20);
  return b;
}
async function crcFile(abs){
  let crc = 0, size = 0;
  for await (const chunk of fs.createReadStream(abs)){ crc = crc32(chunk, crc); size += chunk.length; }
  return { crc: crc >>> 0, size };
}
/* entries: [{ name:'相对路径', abs:'磁盘路径', size, isDir, mtime }] → 写入 ws
   opts.plain：本地头写入真实大小、不写数据描述符（供导入解析器消费） */
async function zipWrite(ws, entries, opts = {}){
  const waitDrain = () => new Promise(ok => {
    if (ws.destroyed || ws.writableEnded) return ok();
    ws.once('drain', ok);
    ws.once('close', ok);
    ws.once('error', ok);
  });
  const out = async buf => { if (!ws.write(buf)) await waitDrain(); };
  const central = [];
  let offset = 0;
  for (const e of entries){
    const mtime = e.mtime || new Date();
    const name = e.isDir ? e.name.replace(/\/+$/, '') : e.name;
    if (!e.isDir && opts.plain){
      const { crc, size } = await crcFile(e.abs);
      const head = zipLocalHeader(name, false, mtime);
      head.writeUInt16LE(0x0800, 6);                 // 去掉数据描述符标志（导入解析需要本地头含真实大小）
      head.writeUInt32LE(crc, 14); head.writeUInt32LE(size, 18); head.writeUInt32LE(size, 22);
      central.push({ name, isDir: false, time: dosTime(mtime), date: dosDate(mtime), crc, size, offset, flags: 0x0800 });
      await out(head);
      offset += head.length;
      const rs = fs.createReadStream(e.abs);
      for await (const chunk of rs){ if (!ws.write(chunk)) await waitDrain(); }
      offset += size;
      continue;
    }
    const head = zipLocalHeader(name, e.isDir, mtime);
    central.push({ name: e.isDir ? name + '/' : name, isDir: e.isDir, time: dosTime(mtime), date: dosDate(mtime), crc: 0, size: 0, offset });
    await out(head);
    offset += head.length;
    if (!e.isDir){
      let crc = 0, size = 0;
      const rs = fs.createReadStream(e.abs);
      for await (const chunk of rs){
        crc = crc32(chunk, crc); size += chunk.length;
        if (!ws.write(chunk)) await waitDrain();
      }
      const desc = zipDataDesc(crc >>> 0, size);
      await out(desc);
      offset += size + desc.length;
      const ce = central[central.length - 1];
      ce.crc = crc >>> 0; ce.size = size;
    }
  }
  const cdStart = offset;
  for (const e of central){ const b = zipCentral(e); await out(b); offset += b.length; }
  await out(zipEnd(central.length, offset - cdStart, cdStart));
  if (!ws.writableEnded) ws.end();
}
/* 收集文件夹子树 → zip 条目（浅路径，规避路径穿越） */
function collectTree(rootId, prefix, outList, budget, ownerId='admin'){
  const walk = (pid, dir) => {
    for (const it of Object.values(db.items)){
      if (it.parent !== pid || trashBlocked(it, ownerId) || !itemOwnedBy(it, ownerId)) continue;
      const name = dir + zipName(it.name);
      if (it.kind === 'folder'){
        outList.push({ name, isDir: true, mtime: new Date(it.modified || Date.now()) });
        walk(it.id, name + '/');
      }else{
        const abs = path.join(BLOBS, safe(it.id));
        if (!fs.existsSync(abs)) continue;
        const st = fs.statSync(abs);
        budget.total += st.size;
        outList.push({ name, abs, size: st.size, isDir: false, mtime: st.mtime });
      }
    }
  };
  walk(rootId, prefix);
  return budget;
}
/* E121：ZIP 打包（/zip、/files/:id/download 文件夹）不得静默跳过隔离文件，命中即返回 409 FILE_QUARANTINED。 */
function treeHasQuarantine(rootId, ownerId='admin', seen=null){
  const mark = seen || new Set();
  const walk = pid => {
    if(!validId(pid) || mark.has(pid)) return false;
    mark.add(pid);
    const it = db.items[pid];
    if(!it || !itemOwnedBy(it, ownerId) || trashBlocked(it, ownerId)) return false;
    if(it.quarantine) return true;
    if(it.kind === 'folder') for(const c of Object.values(db.items)) if(c.parent === pid && walk(c.id)) return true;
    return false;
  };
  return walk(rootId);
}

/* ── 分享 ─────────────────────────────────────────────── */
const newSlug = () => { let slug=''; do{ slug=crypto.randomBytes(5).toString('hex'); }while(db.shares[slug]); return slug; };
function shareItems(slug){
  const sh = shares()[slug];
  if (!sh) return [];
  const ownerId = String(sh.ownerId || 'admin');
  const out = new Map();
  const addDesc = id => {
    const it = items()[id];
    if (!it || trashBlocked(it, ownerId) || !itemOwnedBy(it, ownerId)) return;
    out.set(id, it);
    if (it.kind === 'folder') for (const c of Object.values(db.items)) if (c.parent === id && itemOwnedBy(c, ownerId)) addDesc(c.id);
  };
  (sh.ids || []).forEach(addDesc);
  return [...out.values()];
}
function sharePath(it, ownerId='admin', roots=null){
  const stop = roots instanceof Set ? roots : (Array.isArray(roots) ? new Set(roots) : null);
  const parts = [];
  let cur = it, guard = 0;
  while (cur && cur.parent && cur.parent !== 'root' && !(stop && stop.has(cur.id)) && guard++ < 40){
    cur = items()[cur.parent];
    if (!cur || !itemOwnedBy(cur, ownerId)) break;
    parts.unshift(cur.name);
    if (stop && stop.has(cur.id)) break;
  }
  return parts.join('/');
}
/* E116：分享有效性统一校验属主账户存在且未停用；成员停用/删除后公开链接立即失效。 */
function shareOwnerValid(sh){
  const ownerId = String((sh && sh.ownerId) || 'admin');
  if (ownerId === 'admin') return true;
  const account = db.users && db.users[ownerId];
  return !!(account && account.enabled !== false);
}
function shareValid(sh){
  if (!sh || sh.paused) return null;
  if (!shareOwnerValid(sh)) return null;
  if (sh.expires){
    const exp = Date.parse(sh.expires);
    if (!Number.isFinite(exp) || Date.now() > exp) return null;
  }
  return sh;
}
function shareAuth(u, sh){
  if (!sh.code) return true;
  return same(String(u.searchParams.get('code') || ''), String(sh.code));
}
/* ── E80 分享洞察与治理：统计、事件环形日志、状态与集中视图 ── */
const SHARE_EVENT_MAX = 200;
function shareStatus(sh){
  if (!sh || !shareOwnerValid(sh)) return 'revoked';
  if (sh.paused) return 'paused';
  if (sh.expires && Date.now() > new Date(sh.expires).getTime()) return 'expired';
  const max = Math.max(0, Number(sh.maxAccess) || 0), count = Math.max(0, Number(sh.accessCount) || 0);
  if (max > 0 && count >= max) return 'exhausted';
  return 'active';
}
function shareTitleOf(sh){
  if (!sh) return '分享链接';
  if (sh.name) return String(sh.name);
  const first = Array.isArray(sh.ids) ? sh.ids.map(id => db.items && db.items[id]).find(Boolean) : null;
  return first && first.name ? first.name : '分享链接';
}
function shareStatsFor(slug, seedShare){
  if (!db.shareStats || typeof db.shareStats !== 'object' || Array.isArray(db.shareStats)) db.shareStats = {};
  let st = db.shareStats[slug];
  const sh = seedShare || (db.shares && db.shares[slug]) || null;
  if (!st || typeof st !== 'object' || Array.isArray(st)){
    st = db.shareStats[slug] = {
      views: Math.max(0, Number(sh && sh.accessCount) || 0),
      downloads: 0, uploads: 0,
      comments: Array.isArray(sh && sh.comments) ? sh.comments.length : 0,
      events: [], lastEventAt: (sh && sh.lastAccess) || null,
    };
  }
  for (const k of ['views','downloads','uploads','comments']){
    const n = Number(st[k]);
    st[k] = Number.isFinite(n) && n >= 0 ? Math.floor(n) : 0;
  }
  if (!Array.isArray(st.events)) st.events = [];
  st.events = st.events.filter(e => e && typeof e === 'object' && typeof e.type === 'string').slice(-SHARE_EVENT_MAX).map(e => {
    const out = { at:String(e.at || '').slice(0, 40), type:String(e.type || 'event').slice(0, 20) };
    for (const k of ['label','name','actor']) if (e[k]) out[k] = String(e[k]).slice(0, 120);
    return out;
  });
  return st;
}
function recordShareEvent(slug, type, detail){
  const sh = db.shares && db.shares[slug];
  if (!sh) return null;
  const st = shareStatsFor(slug, sh);
  const map = { view:'views', download:'downloads', upload:'uploads', comment:'comments' };
  if (map[type]) st[map[type]] = Math.max(0, Number(st[map[type]]) || 0) + 1;
  const ev = { at:new Date().toISOString(), type:String(type || 'event').slice(0, 20) };
  if (detail && typeof detail === 'object'){
    for (const k of ['label','name','actor']){
      if (detail[k] != null && detail[k] !== '') ev[k] = String(detail[k]).replace(/[\u0000-\u001f\u007f]/g, ' ').trim().slice(0, 120);
    }
  }
  st.events.push(ev);
  if (st.events.length > SHARE_EVENT_MAX) st.events.splice(0, st.events.length - SHARE_EVENT_MAX);
  st.lastEventAt = ev.at;
  return st;
}
function shareStatsSummary(st){
  st = st || {};
  return { views:Math.max(0, Number(st.views) || 0), downloads:Math.max(0, Number(st.downloads) || 0), uploads:Math.max(0, Number(st.uploads) || 0), comments:Math.max(0, Number(st.comments) || 0), events:Array.isArray(st.events) ? st.events.length : 0, lastEventAt:st.lastEventAt || null };
}
function shareHubView(sh){
  const { submissions, ...rest } = sh;
  const st = shareStatsFor(sh.slug, sh);
  const items = Array.isArray(sh.ids) ? sh.ids.map(id => db.items && db.items[id]).filter(Boolean) : [];
  const status = shareStatus(sh);
  return {
    ...rest,
    title: shareTitleOf(sh),
    itemCount: shareItems(sh.slug).length,
    itemNames: items.slice(0, 3).map(it => it.name),
    commentCount: Array.isArray(sh.comments) ? sh.comments.length : 0,
    stats: shareStatsSummary(st),
    status,
    paused: !!sh.paused,
    valid: status === 'active',
    ...(sh.perm === 'drop' ? {
      dropCount:e79DropActiveCount(sh), dropClosed:e79DropClosedState(sh).closed,
      dropMaxBytesEffective:e79DropEffectiveMax(sh), dropMaxFiles:e79DropMaxFiles(sh),
    } : {}),
  };
}

/* ── E81 文件审批中心：顺序审批、待办提醒与审批闭环 ── */
const E81_MAX_ITEMS = 20;
const E81_MAX_REVIEWERS = 5;
const E81_MAX_TITLE = 80;
const E81_MAX_NOTE = 500;
const E81_MAX_COMMENT = 300;
const E81_REMIND_MS = 60000;
const E81_DUE_MAX_MS = 180 * 86400000;
function e81Err(status, message, code){ const e = new Error(message); e.statusCode = status; e.code = code || 'APPROVAL_ERROR'; return e; }
function e81Clean(value, max, multiline){
  let s = String(value == null ? '' : value).replace(/\r\n?/g, '\n');
  s = multiline ? s.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '') : s.replace(/[\u0000-\u001f\u007f]/g, ' ');
  s = s.trim();
  if ([...s].length > max) return null;
  return s;
}
function e81AccountName(id){
  const key = String(id || 'admin');
  if (key === 'admin') return ADMIN_USER;
  const a = db.users && db.users[key];
  return (a && activityClean(a.username || a.email || key, 120)) || key;
}
function e81PrincipalName(principal){
  const id = String((principal && principal.id) || 'admin');
  if (id === 'admin') return ADMIN_USER;
  const a = db.users && db.users[id];
  return (a && activityClean(a.username || a.email || id, 120)) || (principal && activityClean(principal.username, 120)) || id;
}
function e81EnsureShape(a){
  if (!a || typeof a !== 'object') return null;
  if (!Array.isArray(a.items)) a.items = [];
  if (!Array.isArray(a.steps)) a.steps = [];
  if (!Array.isArray(a.history)) a.history = [];
  if (!['pending','approved','rejected','canceled','expired'].includes(a.status)) a.status = 'pending';
  const last = Math.max(0, a.steps.length - 1);
  a.currentStep = Math.max(0, Math.min(Number(a.currentStep) || 0, last));
  return a;
}
function e81ItemLive(it){ return !!(it && !trashBlocked(it, String(it.ownerId || 'admin'))); }
function e81Accessible(a, principal){
  if (!a || !principal) return false;
  if (principal.role === 'admin') return true;
  if (String(a.ownerId || 'admin') === String(principal.id || 'admin')) return true;
  return Array.isArray(a.steps) && a.steps.some(s => s && s.reviewerId === principal.id);
}
function e81ReviewersPool(principal){
  const me = String((principal && principal.id) || 'admin');
  const pool = [];
  if (me !== 'admin') pool.push({ id:'admin', name:ADMIN_USER, role:'admin' });
  for (const [id, a] of Object.entries(db.users || {})){
    if (id === me || !a || a.enabled === false || !roleCanWrite(a.role)) continue;
    pool.push({ id, name:activityClean(a.username || a.email || id, 120) || id, role:a.role });
  }
  pool.sort((x, y) => (x.id === 'admin' ? -1 : y.id === 'admin' ? 1 : x.id.localeCompare(y.id)));
  return pool;
}
function e81ValidReviewer(id, ownerId){
  const rid = String(id == null ? '' : id).trim();
  if (!rid || !validId(rid)) return { ok:false, code:'APPROVAL_REVIEWER_INVALID' };
  if (rid === String(ownerId || 'admin')) return { ok:false, code:'APPROVAL_REVIEWER_SELF' };
  if (rid === 'admin') return { ok:true, rec:{ id:'admin', name:ADMIN_USER, role:'admin' } };
  const a = db.users && db.users[rid];
  if (!a || a.enabled === false || !roleCanWrite(a.role)) return { ok:false, code:'APPROVAL_REVIEWER_INVALID' };
  return { ok:true, rec:{ id:rid, name:activityClean(a.username || a.email || rid, 120) || rid, role:a.role } };
}
function e81ApprovalView(a, principal){
  if (!e81EnsureShape(a)) return null;
  const pid = String((principal && principal.id) || 'admin');
  const cur = a.steps[a.currentStep] || null;
  return {
    id:a.id, title:a.title || '文件审批', note:a.note || '', ownerId:a.ownerId, ownerName:a.ownerName || e81AccountName(a.ownerId),
    status:a.status, currentStep:a.currentStep,
    currentReviewer: cur ? { id:cur.reviewerId, name:cur.reviewerName || e81AccountName(cur.reviewerId), status:cur.status || 'pending' } : null,
    steps: a.steps.map((s, i) => ({ index:i, reviewerId:s.reviewerId, reviewerName:s.reviewerName || e81AccountName(s.reviewerId), status:s.status || 'waiting', comment:s.comment || '', decidedAt:s.decidedAt || null })),
    items: a.items.map(it => ({ id:it.id, name:it.name || '（已移除）', size:Math.max(0, Number(it.size) || 0), mime:it.mime || '', kind:it.kind || 'file', exists:e81ItemLive(db.items && db.items[it.id]) })),
    history: a.history.slice(-30).map(h => ({ at:h.at || null, actorId:h.actorId || '', actorName:h.actorName || '', type:h.type || 'created', step:Number.isFinite(Number(h.step)) ? Number(h.step) : null, ...(h.comment ? { comment:String(h.comment).slice(0, E81_MAX_COMMENT) } : {}) })),
    createdAt:a.createdAt || null, updatedAt:a.updatedAt || null, dueAt:a.dueAt || null, decidedAt:a.decidedAt || null, expiredAt:a.expiredAt || null,
    remindAt:a.remindAt || null, remindCount:Math.max(0, Number(a.remindCount) || 0),
    isOwner: String(a.ownerId || 'admin') === pid,
    canDecide: a.status === 'pending' && !!cur && cur.reviewerId === pid,
    canCancel: String(a.ownerId || 'admin') === pid && a.status === 'pending',
    canRemind: String(a.ownerId || 'admin') === pid && a.status === 'pending',
  };
}
function e81SweepLocked(){
  if (!db.approvals || typeof db.approvals !== 'object' || Array.isArray(db.approvals)) db.approvals = {};
  const now = Date.now(), nowIso = new Date(now).toISOString(), expired = [];
  for (const a of Object.values(db.approvals)){
    if (!a || a.status !== 'pending' || !a.dueAt) continue;
    const due = Date.parse(a.dueAt);
    if (!Number.isFinite(due) || due > now) continue;
    e81EnsureShape(a);
    a.status = 'expired'; a.updatedAt = nowIso; a.expiredAt = nowIso;
    const step = a.steps[a.currentStep];
    if (step && (step.status === 'pending' || step.status === 'waiting')) step.status = 'expired';
    a.history.push({ at:nowIso, actorId:'system', actorName:'system', type:'expired', step:a.currentStep });
    expired.push(a);
  }
  return expired;
}
async function e81Sweep(){
  if (!db.approvals || typeof db.approvals !== 'object' || Array.isArray(db.approvals)) db.approvals = {};
  const now = Date.now();
  const due = Object.values(db.approvals).some(a => a && a.status === 'pending' && a.dueAt && Number.isFinite(Date.parse(a.dueAt)) && Date.parse(a.dueAt) <= now);
  if (!due) return [];
  return withDbWriteLock(() => {
    const expired = e81SweepLocked();
    if (expired.length){
      save();
      for (const a of expired) auditRecord({ actor:'system', method:'APPROVAL_EXPIRE', path:'/approvals/' + a.id, status:200, owner:a.ownerId, approval:a.id });
    }
    return expired;
  });
}
function e81Summary(list, principal, allAccessible){
  const sum = { total:list.length, pending:0, approved:0, rejected:0, canceled:0, expired:0, todo:0 };
  for (const a of list) if (sum[a.status] != null) sum[a.status]++;
  sum.todo = (allAccessible || []).filter(a => a.status === 'pending' && a.steps[a.currentStep] && a.steps[a.currentStep].reviewerId === principal.id).length;
  return sum;
}

/* ── E82 回收站治理中心 2.0：到期倒计时、筛选排序、汇总与彻底清理 ── */
const E82_PURGE_MAX = 200;
function e82Err(status, message, code){ const e = new Error(message); e.statusCode = status; e.code = code || 'TRASH_ERROR'; return e; }
function e82RetentionDays(){ const n = Number(CFG.trashRetentionDays); return Number.isFinite(n) && n > 0 ? Math.min(3650, Math.floor(n)) : 0; }
function e82Row(it, ownerId, now = Date.now()){
  const t = Date.parse(it && (it.trashedAt || it.modified) || '');
  const hasT = Number.isFinite(t);
  const days = e82RetentionDays();
  const expiresMs = hasT && days > 0 ? t + days * 86400000 : null;
  const daysLeft = expiresMs == null ? null : Math.max(0, Math.ceil((expiresMs - now) / 86400000));
  const parentIt = it && it.parent && it.parent !== 'root' ? db.items[it.parent] : null;
  const parentName = parentIt && itemOwnedBy(parentIt, ownerId) ? String(parentIt.name || '') : '';
  return {
    id:it.id, name:String(it.name || '未命名'), kind:String(it.kind || 'file'), isFolder:it.kind === 'folder',
    size:Math.max(0, Number(it.size) || 0), mime:String(it.mime || '').slice(0, 120), parent:String(it.parent || 'root'), parentName,
    trashedAt:hasT ? new Date(t).toISOString() : null, ageDays:hasT ? Math.max(0, Math.floor((now - t) / 86400000)) : 0,
    expiresAt:expiresMs == null ? null : new Date(expiresMs).toISOString(), daysLeft,
    expiringSoon:daysLeft !== null && daysLeft <= 3, expired:expiresMs !== null && expiresMs <= now,
  };
}
function e82Tree(id, ownerId){
  const ids = [], seen = new Set();
  const walk = xid => {
    if (seen.has(xid)) return;
    const it = db.items[xid];
    if (!it || !itemOwnedBy(it, ownerId)) return;
    seen.add(xid); ids.push(xid);
    for (const c of Object.values(db.items || {})) if (c && c.parent === xid && itemOwnedBy(c, ownerId)) walk(c.id);
  };
  walk(id);
  return { ids };
}

/* ── WebDAV（挂载为本地磁盘 / rclone 同步） ── */
const davLocks = new Map();                       // 路径 → { token, expires, depth }
const uploads = new Map();                        // uploadId → resumable upload metadata
/* E42：上传配额预留。仅统计 10 分钟内仍有进展的 manifest，避免过期会话长期占额。 */
function reservedBytesFor(ownerId, excludeId=''){
  const scope=String(ownerId || 'admin');
  let total=0;
  try{
    for (const n of fs.readdirSync(TMP)){
      if (!n.endsWith('.upload.json')) continue;
      const id=n.slice(0,-'.upload.json'.length);
      if (id===excludeId || !validId(id)) continue;
      let meta; try{ meta=JSON.parse(fs.readFileSync(path.join(TMP,n),'utf8')); }catch(e){ continue; }
      if (!meta || meta.completed || String(meta.ownerId || 'admin')!==scope) continue;
      const touched=Number(meta.touched || meta.created || 0);
      if (!touched || Date.now()-touched > 10*60*1000) continue;
      const reserved=Number(meta.reservedBytes);
      if (Number.isFinite(reserved) && reserved>0) total+=reserved;
      else if (Number.isFinite(Number(meta.size)) && Number(meta.size)>0) total+=Number(meta.size);
    }
  }catch(e){}
  return total;
}
function persistDavLocks(){
  const rows = [...davLocks].filter(([key, lock]) => (key.startsWith('/') || key.includes('|/')) && lock && /^opaquelocktoken:[a-f0-9]{32}$/i.test(lock.token) && Number(lock.expires) > Date.now())
    .map(([key, lock]) => [key, { token:lock.token, expires:Number(lock.expires), depth:lock.depth === '0' ? '0' : 'infinity' }]);
  try{ atomicWriteFileSync(DAV_LOCKS_FILE,JSON.stringify(rows),0o600); }
  catch(e){ console.warn('! WebDAV 锁状态落盘失败：' + String(e.message || e)); }
}
function refreshDavLocksFromDisk(){
  let saved=[];
  try{ saved=JSON.parse(fs.readFileSync(DAV_LOCKS_FILE,'utf8')); }
  catch(e){ if(e.code!=='ENOENT')throw new Error('WebDAV 锁状态文件损坏，拒绝按无锁状态继续：'+String(e.message||e)); }
  if(!Array.isArray(saved))throw new Error('WebDAV 锁状态结构无效');
  const next=new Map();
  for(const row of saved){
    if(!Array.isArray(row)||row.length!==2)continue;
    const [key,lock]=row;
    if(typeof key==='string'&&(key.startsWith('/')||key.includes('|/'))&&!key.includes('\0')&&lock&&
      /^opaquelocktoken:[a-f0-9]{32}$/i.test(String(lock.token||''))&&Number(lock.expires)>Date.now()){
      const scopedKey=key.includes('|/')?key:'admin|'+key;
      next.set(scopedKey,{token:String(lock.token),expires:Number(lock.expires),depth:lock.depth==='0'?'0':'infinity'});
    }
  }
  davLocks.clear(); for(const [k,v] of next)davLocks.set(k,v);
}
try{ refreshDavLocksFromDisk(); persistDavLocks(); }
catch(e){ console.warn('! WebDAV 锁状态读取失败：'+String(e.message||e)); }
function davRequestTokens(req){
  const tokens = [];
  const lockToken = String(req.headers['lock-token'] || '').replace(/[<>]/g, '').trim();
  if (lockToken) tokens.push(lockToken); // Lock-Token 头始终作用于当前 Request-URI
  const raw = String(req.headers['if'] || '');
  let currentPath = '';
  const normalizePath = value => {
    try{
      const pathname = new URL(value, 'http://' + String(req.headers.host || 'localhost')).pathname;
      return pathname.split('/').map(part=>{ try{return decodeURIComponent(part);}catch(e){return part;} }).join('/').replace(/\/+$/,'') || '/';
    }catch(e){ return ''; }
  };
  try{ currentPath = normalizePath(new URL(req.url, 'http://x').pathname); }catch(e){}
  // Tagged If lists only authorize the resource named by their URI tag. An untagged
  // list applies to this Request-URI. This prevents reusing a lock token from a
  // different locked folder/resource to bypass an inherited lock.
  const tagged = /<([^>]+)>\s*((?:\([^)]*\)\s*)+)/g;
  let rest = raw.replace(tagged, (full, href, lists) => {
    if (normalizePath(href) === currentPath) tokens.push(...[...lists.matchAll(/<([^>]+)>/g)].map(m=>m[1]));
    return ' ';
  });
  tokens.push(...[...rest.matchAll(/<([^>]+)>/g)].map(m=>m[1]));
  return [...new Set(tokens)];
}
function davLockViolation(segs, req, ownerId='admin'){
  const target = String(ownerId) + '|/' + segs.join('/');
  const tokens = davRequestTokens(req);
  const now = Date.now();
  let changed = false;
  for (const [key, lock] of davLocks){
    if (lock.expires <= now){ davLocks.delete(key); changed = true; continue; }
    const exact = target === key;
    const inherited = lock.depth === 'infinity' && (target === key || target.startsWith(key.endsWith('|/') ? key : key + '/'));
    if ((exact || inherited) && !tokens.includes(lock.token)){ if (changed) persistDavLocks(); return true; }
  }
  if (changed) persistDavLocks();
  return false;
}
function davClearLocks(pathKey, ownerId='admin'){
  pathKey = String(ownerId) + '|' + pathKey;
  const prefix = pathKey.endsWith('/') ? pathKey : pathKey + '/';
  let changed = false;
  for (const key of davLocks.keys()) if (key === pathKey || key.startsWith(prefix)){ davLocks.delete(key); changed = true; }
  if (changed) persistDavLocks();
}
function davMoveLocks(sourceKey, destinationKey, ownerId='admin'){
  sourceKey = String(ownerId) + '|' + sourceKey; destinationKey = String(ownerId) + '|' + destinationKey;
  const prefix = sourceKey.endsWith('/') ? sourceKey : sourceKey + '/';
  const moves = [];
  for (const [key, lock] of davLocks){
    if (key === sourceKey || key.startsWith(prefix)) moves.push([key, destinationKey + key.slice(sourceKey.length), lock]);
  }
  for (const [oldKey] of moves) davLocks.delete(oldKey);
  for (const [, nextKey, lock] of moves) davLocks.set(nextKey, lock);
  if (moves.length) persistDavLocks();
}
setInterval(() => {
  withDbWriteLock(()=>{
    refreshDavLocksFromDisk();
    const now=Date.now();let changed=false;
    for(const [key,lock] of davLocks)if(!lock||Number(lock.expires)<=now){davLocks.delete(key);changed=true;}
    if(changed)persistDavLocks();
  }).catch(e=>console.warn('! WebDAV 锁清理失败：'+String(e.message||e)));
},60*1000).unref();
function davXmlDecode(value){
  const src = String(value || '');
  if (/&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-f]+;)/i.test(src)) throw new Error('unsupported XML entity');
  return src.replace(/&(#x[0-9a-f]+|#\d+|amp|lt|gt|quot|apos);/gi, (all, ent) => {
    const e = ent.toLowerCase();
    if (e === 'amp') return '&'; if (e === 'lt') return '<'; if (e === 'gt') return '>';
    if (e === 'quot') return '"'; if (e === 'apos') return "'";
    const cp = e.startsWith('#x') ? parseInt(e.slice(2),16) : parseInt(e.slice(1),10);
    if (!Number.isFinite(cp) || cp < 0 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff) || (cp < 0x20 && ![0x09,0x0a,0x0d].includes(cp)) || (cp >= 0xfffe && cp <= 0xffff)) throw new Error('invalid XML character reference');
    return String.fromCodePoint(cp);
  });
}
function davParsePropPatch(xml){
  const src = String(xml || '');
  if (!src || src.length > 64 * 1024 || /<!\s*(?:DOCTYPE|ENTITY)/i.test(src) || /[\u0000-\u0008\u000B\u000C\u000E-\u001F]/.test(src)) throw new Error('invalid or oversized PROPPATCH XML');
  const root = /<([A-Za-z_][\w.-]*:)?propertyupdate\b([^>]*)>([\s\S]*)<\/\1propertyupdate\s*>/i.exec(src);
  if (!root) throw new Error('invalid propertyupdate document');
  const ns = { xml:'http://www.w3.org/XML/1998/namespace' };
  const addNs = attrs => { for (const m of String(attrs || '').matchAll(/xmlns(?::([\w.-]+))?\s*=\s*(["'])(.*?)\2/gi)) ns[m[1] || ''] = m[3]; };
  for (const m of src.matchAll(/<[^!?][^>]*>/g)) addNs(m[0]);
  const out = [];
  const opRe = /<([A-Za-z_][\w.-]*:)?(set|remove)\b[^>]*>([\s\S]*?)<\/\1\2\s*>/gi;
  let op, last = 0, sawOp = false;
  while ((op = opRe.exec(root[3]))){
    if (root[3].slice(last, op.index).trim()) throw new Error('unexpected XML content');
    last = opRe.lastIndex; sawOp = true;
    const propMatch = /<(?:[A-Za-z_][\w.-]*:)?prop\b[^>]*>([\s\S]*?)<\/(?:[A-Za-z_][\w.-]*:)?prop\s*>/i.exec(op[3]);
    if (!propMatch) throw new Error('missing DAV:prop');
    const area = propMatch[1];
    const propRe = /<([A-Za-z_][\w.-]*(?::[A-Za-z_][\w.-]*)?)([^<>]*?)\/>|<([A-Za-z_][\w.-]*(?::[A-Za-z_][\w.-]*)?)([^<>]*?)>([\s\S]*?)<\/\3\s*>/g;
    let pm, pos = 0;
    while ((pm = propRe.exec(area))){
      if (area.slice(pos, pm.index).trim()) throw new Error('invalid property element');
      pos = propRe.lastIndex;
      const qname = pm[1] || pm[3], attrs = pm[2] || pm[4] || '', rawValue = pm[5] || '';
      if (rawValue.includes('<') || rawValue.includes('>')) throw new Error('nested dead property values are not supported');
      const parts = qname.split(':');
      const prefix = parts.length > 1 ? parts[0] : '';
      const local = parts.length > 1 ? parts[1] : parts[0];
      if (!/^[A-Za-z_][\w.-]{0,126}$/.test(local)) throw new Error('invalid property name');
      const propNsMap = { ...ns };
      for (const nm of String(attrs).matchAll(/xmlns(?::([\w.-]+))?\s*=\s*(["'])(.*?)\2/gi)) propNsMap[nm[1] || ''] = nm[3];
      if (prefix && !propNsMap[prefix]) throw new Error('unbound property namespace prefix');
      const namespace = prefix ? (propNsMap[prefix] || '') : (propNsMap[''] || '');
      if (!namespace) throw new Error('dead properties must use a declared namespace');
      if (namespace.length > 512) throw new Error('property namespace too long');
      const value = op[2].toLowerCase() === 'remove' ? '' : davXmlDecode(rawValue);
      if (Buffer.byteLength(value,'utf8') > 4096) throw new Error('property value too large');
      out.push({ action:op[2].toLowerCase(), namespace, name:local, value });
      if (out.length > 64) throw new Error('too many properties in PROPPATCH');
    }
    if (area.slice(pos).trim()) throw new Error('invalid property list');
  }
  if (!sawOp || root[3].slice(last).trim()) throw new Error('empty or malformed PROPPATCH');
  return out;
}
function davDeadPropsXml(it){
  const props = Array.isArray(it && it.davProps) ? it.davProps : [];
  return props.map((p, i) => {
    if (!p || !/^[A-Za-z_][\w.-]{0,126}$/.test(p.name || '') || !p.namespace || p.namespace === 'DAV:') return '';
    return `<P${i}:${p.name} xmlns:P${i}="${davX(p.namespace)}">${davX(p.value || '')}</P${i}:${p.name}>`;
  }).join('');
}
function kindOf(name){
  return effectiveKindOf({ name:String(name || ''), kind:'file' });
}
/* ── E78 应用专用密码 / API 令牌（只存哈希，支持作用域、过期与撤销） ── */
const API_TOKEN_SCOPES = ['dav', 'read', 'write'];
function apiTokenHash(secret){ return crypto.createHash('sha256').update('ys-token:' + String(secret || '')).digest('hex'); }
function apiTokenScopes(raw){
  const list = Array.isArray(raw) ? raw : [];
  return [...new Set(list.map(x => String(x || '').trim().toLowerCase()).filter(x => API_TOKEN_SCOPES.includes(x)))];
}
function apiTokenPublic(rec){
  const expired = !!(rec.expiresAt && Date.parse(rec.expiresAt) <= Date.now());
  return {
    id: rec.id, name: rec.name, hint: rec.hint || '', scopes: Array.isArray(rec.scopes) ? rec.scopes.slice() : [],
    createdAt: rec.createdAt || null, lastUsedAt: rec.lastUsedAt || null, expiresAt: rec.expiresAt || null, expired,
  };
}
function apiTokenFindBySecret(secret){
  const s = String(secret || '').trim();
  if (!/^ys_[A-Za-z0-9_-]{32,80}$/.test(s)) return null;
  const hash = apiTokenHash(s);
  let rec = null;
  for (const t of Object.values(db.apiTokens || {})){
    if (!t || !t.id || !t.hash) continue;
    if (same(t.hash, hash)){ rec = t; break; }
  }
  if (!rec) return null;
  if (rec.expiresAt && Date.parse(rec.expiresAt) <= Date.now()) return null;
  const ownerId = String(rec.ownerId || 'admin');
  if (ownerId !== 'admin'){
    const account = db.users && db.users[ownerId];
    if (!account || account.enabled === false) return null;
    return { rec, ownerId, role: account.role || 'viewer', username: account.email || account.username || 'member', account };
  }
  return { rec, ownerId: 'admin', role: 'admin', username: ADMIN_USER, account: null };
}
const TRANSFER_POLICY_DEFAULTS = { lanes:2, limitMBps:0, downloadLanes:2, remoteLanes:2 };
const TRANSFER_LANE_VALUES = [1, 2, 3, 4, 5, 6];
const TRANSFER_LIMIT_VALUES = [0, 0.5, 1, 2, 5, 10];
const TRANSFER_DOWNLOAD_LANES = [1, 2, 3, 4];
const TRANSFER_REMOTE_LANES = [1, 2, 4];
const TRANSFER_EVENT_TYPES = ['upload', 'download', 'remote'];
const TRANSFER_EVENT_STATUSES = ['done', 'failed', 'canceled'];
function transferPolicyFor(ownerId){
  const raw = db.transferPolicies && db.transferPolicies[ownerId];
  const p = raw && typeof raw === 'object' ? raw : {};
  return {
    lanes: TRANSFER_LANE_VALUES.includes(Number(p.lanes)) ? Number(p.lanes) : TRANSFER_POLICY_DEFAULTS.lanes,
    limitMBps: TRANSFER_LIMIT_VALUES.includes(Number(p.limitMBps)) ? Number(p.limitMBps) : TRANSFER_POLICY_DEFAULTS.limitMBps,
    downloadLanes: TRANSFER_DOWNLOAD_LANES.includes(Number(p.downloadLanes)) ? Number(p.downloadLanes) : TRANSFER_POLICY_DEFAULTS.downloadLanes,
    remoteLanes: TRANSFER_REMOTE_LANES.includes(Number(p.remoteLanes)) ? Number(p.remoteLanes) : TRANSFER_POLICY_DEFAULTS.remoteLanes,
    updatedAt: (raw && raw.updatedAt) || null,
  };
}
function transferEventPublic(e){
  return { id:e.id, type:e.type, name:e.name, bytes:e.bytes, durationMs:e.durationMs, status:e.status, at:e.at };
}
function transferEventsFor(ownerId, days){
  const since = Date.now() - Math.max(1, Math.min(30, Number(days) || 7)) * 86400000;
  return (Array.isArray(db.transferEvents) ? db.transferEvents : [])
    .filter(e => e && String(e.ownerId || 'admin') === ownerId && Number.isFinite(Date.parse(e.at)) && Date.parse(e.at) >= since)
    .sort((a, b) => String(b.at).localeCompare(String(a.at)));
}
function transferStatsFor(ownerId, days){
  const span = Math.max(1, Math.min(30, Number(days) || 7));
  const events = transferEventsFor(ownerId, span);
  const makeBucket = () => ({ total:0, done:0, failed:0, canceled:0, bytes:0 });
  const byType = { upload:makeBucket(), download:makeBucket(), remote:makeBucket() };
  const summary = { total:0, done:0, failed:0, canceled:0, bytes:0, avgSpeedMBps:0, byType };
  let doneBytes = 0, doneMs = 0;
  const now = new Date();
  const seriesMap = new Map();
  for (let i = span - 1; i >= 0; i--){
    const d = new Date(now.getTime() - i * 86400000);
    seriesMap.set(d.toISOString().slice(0, 10), { date:d.toISOString().slice(0, 10), bytes:0, count:0 });
  }
  for (const e of events){
    const type = byType[e.type] || (byType[e.type] = makeBucket());
    summary.total++; type.total++;
    if (e.status === 'done'){ summary.done++; type.done++; doneBytes += Number(e.bytes) || 0; doneMs += Math.max(0, Number(e.durationMs) || 0); }
    else if (e.status === 'failed'){ summary.failed++; type.failed++; }
    else { summary.canceled++; type.canceled++; }
    const b = Number(e.bytes) || 0;
    summary.bytes += b; type.bytes += b;
    const day = String(e.at).slice(0, 10);
    const point = seriesMap.get(day);
    if (point){ point.bytes += b; point.count++; }
  }
  summary.avgSpeedMBps = doneMs > 0 ? Math.round((doneBytes / 1048576) / (doneMs / 1000) * 100) / 100 : 0;
  return { days:span, summary, series:[...seriesMap.values()], recent:events.slice(0, 20).map(transferEventPublic) };
}
function transferEventCleanName(raw){
  return String(raw == null ? '' : raw).replace(/[\u0000-\u001f\u007f]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 200);
}
const apiTokenTouchAt = new Map();
function revokeApiTokensForOwner(ownerId){
  let n = 0;
  for (const [id, t] of Object.entries(db.apiTokens || {})){
    if (t && String(t.ownerId || 'admin') === String(ownerId || 'admin')){ delete db.apiTokens[id]; n++; }
  }
  return n;
}
function touchApiToken(id){
  const now = Date.now();
  if (now - (apiTokenTouchAt.get(id) || 0) < 30000) return;
  apiTokenTouchAt.set(id, now);
  withDbWriteLock(async () => {
    const t = db.apiTokens && db.apiTokens[id];
    if (!t) return;
    t.lastUsedAt = new Date().toISOString();
    save();
  }).catch(() => {});
}
function davAdminIdentity(user){
  const u = String(user || '').trim();
  if (!u) return false;
  if (u.toLowerCase() === ADMIN_USER.toLowerCase()) return true;
  const em = normalizeEmail(CFG.adminEmail || '');
  return !!em && normalizeEmail(u) === em;
}
function davIdentityMatches(tok, user){
  const u = String(user || '').trim().toLowerCase();
  if (!u) return false;
  if (tok.ownerId === 'admin') return davAdminIdentity(user);
  const a = tok.account;
  return !!(a && (String(a.username || '').toLowerCase() === u || (a.email && normalizeEmail(a.email) === u)));
}
function davAuth(req, u){
  const h = req.headers.authorization || '';
  if (/^Basic /i.test(h)){
    try{
      const raw = Buffer.from(h.slice(6).trim(), 'base64').toString('utf8');
      const ix = raw.indexOf(':'); if (ix < 0) return false;
      const user = raw.slice(0, ix), pass = raw.slice(ix + 1);
      // 应用专用密码优先：只接受归属该用户名、带 dav 作用域且未撤销/未过期的令牌。
      if (/^ys_/.test(pass)){
        const tok = apiTokenFindBySecret(pass);
        if (tok && tok.rec.scopes.includes('dav') && davIdentityMatches(tok, user)){
          touchApiToken(tok.rec.id);
          return { ownerId:tok.ownerId, role:tok.role, username:tok.username, via:'app-token', tokenId:tok.rec.id };
        }
        return false;
      }
      const account = accountByName(user);
      if (account && account.enabled !== false && (account.role === 'admin' || account.role === 'editor' || account.role === 'viewer') && verifyPassword(pass, account)){
        return { ownerId:account.id, role:account.role || 'viewer', username:account.email || account.username, via:'password', account };
      }
      if (davAdminIdentity(user) && !!TOKEN && same(pass || '', TOKEN)) return { ownerId:'admin', role:'admin', username:ADMIN_USER, via:'token' };
      return false;
    }catch (e){ return false; }
  }
  const davReadOnly = ['GET','HEAD','OPTIONS','PROPFIND'].includes(String(req.method || 'GET').toUpperCase());
  const bearer = (h.replace(/^Bearer\s+/i, '').trim()) || (davReadOnly ? (u.searchParams.get('token') || '') : '');
  if (bearer && same(bearer, TOKEN)) return { ownerId:'admin', role:'admin', username:ADMIN_USER, via:'token' };
  const appTok = apiTokenFindBySecret(bearer);
  if (appTok && appTok.rec.scopes.includes('dav')){
    touchApiToken(appTok.rec.id);
    return { ownerId:appTok.ownerId, role:appTok.role, username:appTok.username, via:'app-token', tokenId:appTok.rec.id };
  }
  const s = sessionOf(req, u);
  if (s) return { ownerId:s.userId || 'admin', role:s.role || 'admin', username:s.user || ADMIN_USER, via:'session', sess:s };
  return false;
}
function davResolve(segs, ownerId='admin'){
  let parent = 'root', item = null;
  for (let i = 0; i < segs.length; i++){
    const dec = segs[i];
    const kids = Object.values(db.items).filter(it => it.parent === parent && !it.trashed && itemOwnedBy(it, ownerId));
    const found = kids.find(it => it.name === dec) || kids.find(it => it.name.toLowerCase() === dec.toLowerCase());
    if (!found) return { parent, item: null, name: dec, partial: i < segs.length - 1 };   // 中间段缺失 → 路径不完整
    item = found;
    parent = found.id;
  }
  // 目标已存在时，parent 必须是它的容器目录，而不是目标自身 ID。
  return { parent: item ? (item.parent || 'root') : parent, item, name: item ? item.name : '', partial: false };
}
const davX = s => String(s).replace(/[&<>"']/g, c => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }[c]));
function davHref(segs, isDir){
  return '/dav' + (segs.length ? '/' + segs.map(encodeURIComponent).join('/') : '') + (isDir ? '/' : '');
}
function davEtag(it){ return '"' + (it ? it.id : 'root') + '-' + ((it && it._rev) || 0) + '"'; }
function etagHeaderMatches(header, etag, weakOk=false){
  const value = String(header || '').trim();
  if (!value) return false;
  if (value === '*') return true;
  return value.split(',').map(x=>{ const tag=x.trim(); return weakOk ? tag.replace(/^W\//i,'') : tag; }).includes(etag);
}
function davProp(segs, it, isDir, ownerId='admin'){
  const mod = it && it.modified ? new Date(it.modified).toUTCString() : new Date().toUTCString();
  const root = isDir && segs.length === 0;
  const quotaUsed = root ? Math.max(0, used(undefined, ownerId)) : 0;
  const quotaAvail = root ? Math.max(0, quotaFor(ownerId) - quotaUsed) : 0;
  return `<D:response>
    <D:href>${davHref(segs, isDir)}</D:href>
    <D:propstat><D:prop>
      <D:displayname>${davX(it ? it.name : 'DAV')}</D:displayname>
      <D:resourcetype>${isDir ? '<D:collection/>' : ''}</D:resourcetype>
      ${isDir ? '' : `<D:getcontentlength>${(it && it.size) || 0}</D:getcontentlength>`}
      <D:getlastmodified>${mod}</D:getlastmodified>
      <D:getcontenttype>${isDir ? 'httpd/unix-directory' : (it && it.mime) || mimeOf(it ? it.name : '')}</D:getcontenttype>
      <D:getetag>${davEtag(it)}</D:getetag>
      ${root ? `<D:quota-used-bytes>${quotaUsed}</D:quota-used-bytes><D:quota-available-bytes>${quotaAvail}</D:quota-available-bytes>` : ''}
      ${davDeadPropsXml(it)}
    </D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat>
  </D:response>`;
}
function davMultistatus(parts){
  return `<?xml version="1.0" encoding="utf-8"?>
<D:multistatus xmlns:D="DAV:">${parts}</D:multistatus>`;
}
function davChildren(parentId, ownerId='admin'){
  return Object.values(db.items).filter(it => it.parent === parentId && !it.trashed && itemOwnedBy(it, ownerId))
    .sort((a, b) => (a.kind === 'folder' ? 0 : 1) - (b.kind === 'folder' ? 0 : 1) || String(a.name).localeCompare(String(b.name)));
}
function deleteTree(id, seen = new Set(), ownerId=null){
  if (seen.has(id)) return;
  seen.add(id);
  const it = db.items[id];
  if (!it) return;
  const scope = String(ownerId || it.ownerId || 'admin');
  if (!itemOwnedBy(it, scope)) return;
  // 删除目录时只递归本空间子项（包括回收站子项），不能触及其他账户。
  for (const kid of Object.values(db.items)) if (kid.parent === id && itemOwnedBy(kid, scope)) deleteTree(kid.id, seen, scope);
  delete db.items[id];
  db.tombOwners[id] = scope;
  db.tomb[id] = bumpRevision(scope);
  for (const [k, v] of Object.entries(db.hashIndex)) if (v === id) delete db.hashIndex[k];
  try{ fs.unlinkSync(path.join(BLOBS, safe(id))); }catch (e) {}
  try{ fs.unlinkSync(path.join(BLOBS, safe(id) + '.thumb')); }catch (e) {}
  try{ for (const n of fs.readdirSync(BLOBS)) if (n.startsWith(safe(id) + '.davtmp')) { try{ fs.unlinkSync(path.join(BLOBS, n)); }catch(e){} } }catch (e) {}
  try{ fs.rmSync(path.join(VERSIONS, safe(id)), { recursive:true, force:true }); }catch (e){}
  uploads.delete(id);
  try{ fs.unlinkSync(path.join(TMP, safe(id) + '.upload.json')); }catch (e) {}
  try{ for (const n of fs.readdirSync(TMP)) if (n.startsWith(safe(id) + '.part.')) fs.unlinkSync(path.join(TMP, n)); }catch (e) {}
  /* E114：源文件/目录被彻底删除后，引用它的下载快照立即失效并清理 payload。 */
  try{ invalidateDownloadJobsForIds(scope, [id]); }catch(e){}
}
function davDelTree(id){ deleteTree(id); }
function davNewId(){
  return 'w' + Date.now().toString(36) + crypto.randomBytes(5).toString('hex');
}
async function davHandle(req, res, u, rawSegs){
  let segs;
  try{ segs = rawSegs.map(s => decodeURIComponent(s)); } // 严格解码一次；拒绝畸形百分号编码
  catch(e){ return send(res, 400, { error:'invalid DAV path encoding' }); }
  if (segs.some(x => !validName(x))) return send(res, 400, { error: 'invalid DAV path' });
  const t0 = Date.now(), ip0 = (req.socket && req.socket.remoteAddress) || '?';
  const recent = (fails.get(ip0) || []).filter(t => t0 - t < 60000);
  if (recent.length >= 8) return send(res, 429, { error: 'too many attempts' });
  const davPrincipal = davAuth(req, u);
  if (!davPrincipal){
    recent.push(t0); fails.set(ip0, recent);
    res.setHeader('WWW-Authenticate', 'Basic realm="yunshu"');
    return send(res, 401, { error: 'unauthorized' });
  }
  const davOwnerId = davPrincipal.ownerId || 'admin';
  const davRole = davPrincipal.role || 'viewer';
  try{ refreshDavLocksFromDisk(); }catch(e){ return send(res,503,{error:String(e.message||e),code:'DAV_LOCK_STATE_UNAVAILABLE'}); }
  const method = req.method.toUpperCase();
  if (['PUT','DELETE','MKCOL','MOVE','COPY','PROPPATCH','LOCK','UNLOCK'].includes(method) && !roleCanWrite(davRole)) return send(res, 403, { error:'read-only account', code:'ROLE_READ_ONLY' });
  const cookieDavSession = davPrincipal.via === 'session' ? davPrincipal.sess : null;
  if (cookieDavSession && ['PUT','DELETE','MKCOL','MOVE','COPY','PROPPATCH','LOCK','UNLOCK'].includes(method)){
    if (!authCsrfAllowed(req)) return send(res, 403, { error: 'CSRF: same-origin DAV write required' });
  }
  if (['PUT','DELETE','MKCOL','MOVE','PROPPATCH'].includes(method) && davLockViolation(segs, req, davOwnerId)){
    res.setHeader('Lock-Token', '');
    return send(res, 423, { error: 'resource is locked; a valid Lock-Token is required' });
  }
  const isRoot = segs.length === 0;
  const r = davResolve(segs, davOwnerId);   // segs 已解码
  const currentDavTag = davEtag(r.item || null);
  const ifMatch = String(req.headers['if-match'] || '').trim();
  const ifNoneMatch = String(req.headers['if-none-match'] || '').trim();
  if (ifMatch && (!r.item && !isRoot || !etagHeaderMatches(ifMatch, currentDavTag))) return send(res, 412, { error:'If-Match condition failed' });
  if (ifNoneMatch && (r.item || isRoot) && etagHeaderMatches(ifNoneMatch, currentDavTag, true)) return send(res, 412, { error:'If-None-Match condition failed' });

  if (method === 'OPTIONS'){
    res.writeHead(200, {
      'DAV': '1, 2',
      'MS-Author-Via': 'DAV',
      'Allow': 'OPTIONS, GET, HEAD, PUT, DELETE, MKCOL, PROPFIND, PROPPATCH, COPY, MOVE, LOCK, UNLOCK',
    });
    return res.end();
  }
  if (method === 'PROPFIND'){
    let parts = '';
    const depth = String(req.headers.depth === undefined ? '1' : req.headers.depth);
    let visited = 0;
    const walk = (segs2, it, isDir, d) => {
      if (++visited > 10000) throw Object.assign(new Error('DAV listing too large'), { code: 413 });
      parts += davProp(segs2, it, isDir, davOwnerId);
      if (isDir && d > 0){
        for (const kid of davChildren(it ? it.id : 'root', davOwnerId)){
          walk(segs2.concat(kid.name), kid, kid.kind === 'folder', d - 1);
        }
      }
    };
    const maxDepth = depth === '0' ? 0 : depth === 'infinity' ? 32 : 1;
    try{
      if (isRoot) walk([], null, true, maxDepth);
      else if (!r.item) return send(res, 404, { error: 'not found' });
      else walk(segs, r.item, r.item.kind === 'folder', maxDepth);
    }catch(e){ return send(res, e.code === 413 ? 413 : 500, { error: String(e.message || e) }); }
    res.writeHead(207, { 'Content-Type': 'application/xml; charset=utf-8', 'DAV': '1, 2' });
    return res.end(davMultistatus(parts));
  }
  if (method === 'GET' || method === 'HEAD'){
    if (isRoot || (r.item && r.item.kind === 'folder')){
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      return method === 'HEAD' ? res.end() : res.end('<html><body>云枢 WebDAV</body></html>');
    }
    if (!r.item) return send(res, 404, { error: 'not found' });
    return serveBlob(req, res, r.item.id, false, undefined, davEtag(r.item));
  }
  if (method === 'MKCOL'){
    if (isRoot || r.item) return send(res, 405, { error: 'already exists' });
    if (!validName(r.name)) return send(res, 400, { error: 'invalid collection name' });
    if (r.partial) return send(res, 409, { error: 'parent missing' });
    const parentRaw = db.items[r.parent]; const parent = r.parent === 'root' ? { id:'root' } : (itemOwnedBy(parentRaw, davOwnerId) ? parentRaw : null);
    if (!parent || (parent.id !== 'root' && parent.kind !== 'folder')) return send(res, 409, { error: 'parent missing' });
    const id = davNewId();
    db.items[id] = { id, ownerId:davOwnerId, name: r.name, kind: 'folder', parent: r.parent, modified: new Date().toISOString(), owner: '我', _rev: bumpRevision(davOwnerId) };
    save();
    return send(res, 201);
  }
  if (method === 'PUT'){
    if (isRoot) return send(res, 405, { error: 'cannot put root' });
    if (!validName(r.name)) return send(res, 400, { error: 'invalid file name' });
    if (r.item && r.item.kind === 'folder') return send(res, 405, { error: 'is a folder' });
    if (r.item && r.item.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
    if (r.partial) return send(res, 409, { error: 'parent missing' });
    const parentRaw = db.items[r.parent]; const parent = r.parent === 'root' ? { id:'root' } : (itemOwnedBy(parentRaw, davOwnerId) ? parentRaw : null);
    if (!parent || (parent.id !== 'root' && parent.kind !== 'folder')) return send(res, 409, { error: 'parent missing' });
    const id = r.item ? r.item.id : davNewId();
    const declaredLength = Number(req.headers['content-length']);
    if (Number.isFinite(declaredLength) && declaredLength > MAX_FILE) return send(res, 413, { error: 'file too large' });
    // 每次 PUT 使用独立临时文件，避免同一文件的并发 PUT 互相截断/覆盖。
    const tmp = path.join(BLOBS, safe(id) + '.davtmp.' + crypto.randomBytes(6).toString('hex'));
    let size = 0, tooLarge = false;
    const fd = fs.openSync(tmp, 'w');
    try{
      for await (const chunk of req){
        size += chunk.length;
        if (size > MAX_FILE){ tooLarge = true; continue; }
        let off = 0;
        while (off < chunk.length) off += fs.writeSync(fd, chunk, off, chunk.length - off);
      }
    }catch (e){
      try{ fs.closeSync(fd); }catch(e2){}
      try{ fs.unlinkSync(tmp); }catch (e2){}
      return send(res, 500, { error: String(e.message || e) });
    }
    fs.closeSync(fd);
    if (tooLarge){ try{ fs.unlinkSync(tmp); }catch(e){} return send(res, 413, { error: 'file too large' }); }
    const rec = r.item || { id, ownerId:davOwnerId, kind: kindOf(r.name), owner: '我' };
    const snapshotBytes = VERSION_MAX && rec.hasContent && fs.existsSync(path.join(BLOBS, safe(id))) ? Number(rec.size || 0) : 0;
    if (used(id, davOwnerId) + size + snapshotBytes > quotaFor(davOwnerId)){ try{ fs.unlinkSync(tmp); }catch(e){} return send(res, 413, { error: 'quota exceeded' }); }
    try{ if (snapshotBytes) await snapshotCurrent(id, rec); }
    catch(e){ try{ fs.unlinkSync(tmp); }catch(e2){}; return send(res, 500, { error:'cannot preserve previous version: ' + String(e.message || e) }); }
    try{ fs.renameSync(tmp, path.join(BLOBS, safe(id))); }
    catch(e){ try{ fs.unlinkSync(tmp); }catch(e2){} return send(res, 500, { error:'cannot commit file' }); }
    dropThumbOnContentChange(id, rec);
    db.items[id] = {
      ...rec, id, name: r.name, parent: r.parent, size,
      mime: req.headers['content-type'] && req.headers['content-type'] !== 'application/x-www-form-urlencoded'
        ? String(req.headers['content-type']).split(';')[0] : (rec.mime || mimeOf(r.name)),
      kind: rec.kind || kindOf(r.name),
      hasContent: true, modified: new Date().toISOString(), _rev: bumpRevision(davOwnerId),
    };
    save();
    setImmediate(() => indexHash(id));
    return send(res, r.item ? 204 : 201);
  }
  if (method === 'DELETE'){
    if (isRoot || !r.item) return send(res, 404, { error: 'not found' });
    davClearLocks('/' + segs.join('/'), davOwnerId);
    davDelTree(r.item.id);
    save();
    return send(res, 204);
  }
  if (method === 'MOVE' || method === 'COPY'){
    if (isRoot || !r.item) return send(res, 404, { error: 'not found' });
    const dest = req.headers.destination;
    if (!dest) return send(res, 400, { error: 'missing Destination' });
    let dsegs = [];
    try{
      // Node 将请求头按 latin1 解码；若客户端发送原始 UTF-8（如 curl），需转回。
      const destRaw = Buffer.from(String(req.headers.destination), 'latin1').toString('utf8');
      const requestHost = String(req.headers.host || '').toLowerCase();
      if (!requestHost) throw new Error('missing Host');
      const du = new URL(destRaw, 'http://' + requestHost);
      if (!['http:','https:'].includes(du.protocol) || du.username || du.password || du.search || du.hash || du.host.toLowerCase() !== requestHost) throw new Error('cross-authority Destination');
      const rawParts = du.pathname.split('/').filter(Boolean);
      if (!rawParts.length || decodeURIComponent(rawParts[0]) !== 'dav') throw new Error('Destination must stay inside /dav');
      dsegs = rawParts.slice(1).map(part => decodeURIComponent(part));
    }catch (e){ return send(res, 400, { error: 'bad or cross-scope DAV Destination' }); }
    if (dsegs.some(x => !validName(x))) return send(res, 400, { error: 'invalid DAV destination' });
    if (davLockViolation(dsegs, req, davOwnerId)) return send(res, 423, { error: 'destination is locked; a valid Lock-Token is required' });
    const d = davResolve(dsegs, davOwnerId);
    if (d.partial) return send(res, 409, { error: 'destination parent missing' });
    const dParentRaw = db.items[d.parent]; const dParent = d.parent === 'root' ? { id:'root' } : (itemOwnedBy(dParentRaw, davOwnerId) ? dParentRaw : null);
    const overwrite = String(req.headers.overwrite || 'T').toUpperCase() !== 'F';
    if (!dParent || (dParent.id !== 'root' && dParent.kind !== 'folder')) return send(res, 409, { error: 'parent missing' });
    if (d.item && d.item.id === r.item.id) return send(res, 204);
    if ((r.item.kind === 'folder' && (d.parent === r.item.id || isWithin(d.parent, r.item.id))) ||
        (d.item && (d.item.id === r.item.id || isWithin(r.item.id, d.item.id)))){
      return send(res, 409, { error: 'cannot move or copy a folder into itself or replace its ancestor' });
    }
    if (d.item && !overwrite) return send(res, 412, { error: 'exists' });
    if (d.item && d.item.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
    if (method === 'COPY' && r.item.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
    const sourceKey = '/' + segs.join('/');
    const destinationKey = '/' + dsegs.join('/');
    if (method === 'MOVE'){
      if (d.item) { davClearLocks(destinationKey, davOwnerId); davDelTree(d.item.id); }
      const it = r.item;
      it.name = d.name || it.name;
      it.parent = d.parent;
      it.modified = new Date().toISOString();
      it._rev = bumpRevision(davOwnerId);
      davMoveLocks(sourceKey, destinationKey, davOwnerId);
      save();
      return send(res, d.item ? 204 : 201);
    }
    /* COPY：先核算替换后的净占用，完整复制成功后才删除旧目标。 */
    const treeBytes = (rootId, includeTrashed = false) => {
      const seen = new Set();
      const walk = id => {
        if (seen.has(id)) return 0;
        seen.add(id);
        const src = db.items[id]; if (!src || !itemOwnedBy(src, davOwnerId)) return 0;
        if (src.kind !== 'folder') return Number(src.size) || 0;
        return Object.values(db.items).filter(x => x.parent === id && itemOwnedBy(x, davOwnerId) && (includeTrashed || !x.trashed))
          .reduce((n, x) => n + walk(x.id), 0);
      };
      return walk(rootId);
    };
    const copySize = treeBytes(r.item.id, false);
    const replacedSize = d.item ? treeBytes(d.item.id, true) : 0;
    if (used(undefined, davOwnerId) - replacedSize + copySize > quotaFor(davOwnerId)) return send(res, 413, { error: 'quota exceeded' });
    const copyVisited = new Set(), createdIds = [];
    const copyTree = (srcId, destParent, name) => {
      if (copyVisited.has(srcId)) return;
      copyVisited.add(srcId);
      const src = db.items[srcId];
      if (!src || !itemOwnedBy(src, davOwnerId)) throw new Error('cross-space copy rejected');
      const nid2 = davNewId();
      createdIds.push(nid2);
      db.items[nid2] = { ...src, id: nid2, name, parent: destParent, versions:[], modified: new Date().toISOString(), _rev: bumpRevision(davOwnerId) };
      if (src.kind !== 'folder'){
        const sAbs = path.join(BLOBS, safe(srcId)), dAbs = path.join(BLOBS, safe(nid2));
        if (src.hasContent){
          if (!fs.existsSync(sAbs)) throw new Error('source content missing: ' + src.name);
          try{ fs.linkSync(sAbs, dAbs); }catch (e){ fs.copyFileSync(sAbs, dAbs); }
        }
        const sThumb = path.join(BLOBS, safe(srcId) + '.thumb');
        if (fs.existsSync(sThumb)){
          try{ fs.linkSync(sThumb, path.join(BLOBS, safe(nid2) + '.thumb')); }
          catch (e){ fs.copyFileSync(sThumb, path.join(BLOBS, safe(nid2) + '.thumb')); }
        }
      }else{
        for (const kid of davChildren(srcId, davOwnerId)) copyTree(kid.id, nid2, kid.name);
      }
    };
    try{ copyTree(r.item.id, d.parent, d.name || r.item.name); }
    catch (e){
      for (const id of createdIds){
        delete db.items[id];
        try{ fs.unlinkSync(path.join(BLOBS, safe(id))); }catch(e2){}
        try{ fs.unlinkSync(path.join(BLOBS, safe(id) + '.thumb')); }catch(e2){}
      }
      return send(res, 500, { error: 'copy failed; existing destination was preserved' });
    }
    if (d.item){ davClearLocks(destinationKey, davOwnerId); davDelTree(d.item.id); }
    save();
    return send(res, d.item ? 204 : 201);
  }
  if (method === 'LOCK'){
    if (!isRoot && !r.item) return send(res, 404, { error: 'resource not found; lock-null resources are not supported' });
    if (davLockViolation(segs, req, davOwnerId)) return send(res, 423, { error: 'parent resource is locked; a valid Lock-Token is required' });
    const key = davOwnerId + '|/' + segs.join('/');
    let lock = davLocks.get(key);
    const supplied = davRequestTokens(req);
    if (lock && lock.expires > Date.now() && !supplied.includes(lock.token)) return send(res, 423, { error: 'resource is already locked' });
    const timeoutHeader = String(req.headers.timeout || 'Second-3600');
    const timeoutMatch = /Second-(\d+)/i.exec(timeoutHeader);
    const ttl = timeoutMatch ? Math.max(60, Math.min(3600, +timeoutMatch[1])) : 3600;
    const depth = String(req.headers.depth || 'infinity').toLowerCase() === '0' ? '0' : 'infinity';
    if (!lock || lock.expires <= Date.now()) lock = { token: 'opaquelocktoken:' + crypto.randomBytes(16).toString('hex'), depth };
    lock.expires = Date.now() + ttl * 1000;
    lock.depth = depth;
    davLocks.set(key, lock);
    persistDavLocks();
    res.writeHead(200, { 'Content-Type': 'application/xml; charset=utf-8', 'Lock-Token': '<' + lock.token + '>', 'Timeout': 'Second-' + ttl });
    return res.end(`<?xml version="1.0" encoding="utf-8"?>
<D:prop xmlns:D="DAV:"><D:lockdiscovery><D:activelock>
  <D:locktype><D:write/></D:locktype><D:lockscope><D:exclusive/></D:lockscope>
  <D:depth>${lock.depth}</D:depth><D:timeout>Second-${ttl}</D:timeout>
  <D:locktoken><D:href>${lock.token}</D:href></D:locktoken>
</D:activelock></D:lockdiscovery></D:prop>`);
  }
  if (method === 'UNLOCK'){
    const key = davOwnerId + '|/' + segs.join('/');
    const lock = davLocks.get(key);
    const token = String(req.headers['lock-token'] || '').replace(/[<>]/g, '').trim();
    if (!lock || lock.expires <= Date.now()) return send(res, 409, { error: 'lock not found' });
    if (!token || token !== lock.token) return send(res, 409, { error: 'lock token mismatch' });
    davLocks.delete(key);
    persistDavLocks();
    return send(res, 204);
  }
  if (method === 'PROPPATCH'){
    if (!r.item) return send(res, 404, { error: 'not found' });
    let updates;
    try{ updates = davParsePropPatch(await body(req, 64 * 1024)); }
    catch(e){ return send(res, 400, { error:'invalid PROPPATCH: ' + String(e.message || e) }); }
    const current = Array.isArray(r.item.davProps) ? r.item.davProps.slice() : [];
    const byKey = new Map(current.map(p => [String(p.namespace || '') + '|' + String(p.name || ''), p]));
    const okProps = [], forbiddenProps = [];
    for (const p of updates){
      const key = p.namespace + '|' + p.name;
      if (p.namespace === 'DAV:'){ forbiddenProps.push(p); continue; }
      if (p.action === 'remove') byKey.delete(key);
      else byKey.set(key, { namespace:p.namespace, name:p.name, value:p.value });
      okProps.push(p);
    }
    if ([...byKey.values()].length > 128 || [...byKey.values()].reduce((n,p)=>n + Buffer.byteLength(String(p.value || ''),'utf8'),0) > 32 * 1024) return send(res, 507, { error:'dead property storage limit exceeded' });
    if (okProps.length){
      r.item.davProps = [...byKey.values()];
      r.item.modified = new Date().toISOString();
      r.item._rev = bumpRevision(davOwnerId);
      save();
    }
    const propXml = (list, empty=false) => list.map((p,i) => {
      const tag = `<P${i}:${p.name} xmlns:P${i}=\"${davX(p.namespace || 'DAV:')}\"/>`;
      return tag;
    }).join('') || (empty ? '<D:resourcetype/>' : '');
    const parts = [
      okProps.length ? `<D:propstat><D:prop>${propXml(okProps)}</D:prop><D:status>HTTP/1.1 200 OK</D:status></D:propstat>` : '',
      forbiddenProps.length ? `<D:propstat><D:prop>${propXml(forbiddenProps)}</D:prop><D:status>HTTP/1.1 403 Forbidden</D:status></D:propstat>` : '',
    ].join('');
    res.writeHead(207, { 'Content-Type': 'application/xml; charset=utf-8', 'DAV':'1, 2' });
    return res.end(davMultistatus(`<D:response><D:href>${davHref(segs, r.item.kind === 'folder')}</D:href>${parts}</D:response>`));
  }
  return send(res, 405, { error: 'method not allowed' });
}

/* ── 历史版本：旧内容先快照，再原子替换当前文件 ───────── */
function versionPath(id, versionId){
  if (!validId(id) || !/^[a-z0-9-]{8,80}$/i.test(String(versionId || ''))) return null;
  return path.join(VERSIONS, safe(id), String(versionId));
}
const E62_TAG_COLORS = ['#b4472e','#3f7258','#b0822e','#465a8a','#7a4a6b','#8a5a36','#3d7a82','#6b6b5a'];
const e62AutoCache = new Map();
function e62NormTag(s){ return String(s == null ? '' : s).replace(/^#+/, '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 24); }
function e62ManualTags(it){ const raw = Array.isArray(it && it.tags) ? it.tags : (it && it.tag ? [it.tag] : []); const out = []; for (const t of raw){ const n = e62NormTag(t); if (n && !out.includes(n)) out.push(n); } return out.slice(0, 20); }
function e62TagColor(ownerId, name){ const scope = String(ownerId || 'admin'); const m = (db.tagMeta && db.tagMeta[scope]) || {}; if (m[name] && /^#[0-9a-f]{6}$/i.test(m[name])) return m[name]; let h = 0; for (const ch of String(name)) h = (h * 31 + ch.codePointAt(0)) >>> 0; return E62_TAG_COLORS[h % E62_TAG_COLORS.length]; }
function e62AutoTags(it){
  if (!it || it.kind === 'folder') return [];
  const autoKind = effectiveKindOf(it);
  const key = String(it.id) + '|' + String(it.modified || '') + '|' + String(it.size || 0) + '|' + String(it.name || '') + '|' + autoKind + '|' + (it.hasContent ? 1 : 0);
  if (e62AutoCache.has(key)) return e62AutoCache.get(key);
  const out = [];
  const kindMap = { image:'图片', video:'视频', audio:'音频', pdf:'文档', doc:'文档', sheet:'表格', slide:'演示文稿', archive:'压缩包', code:'代码' };
  if (kindMap[autoKind]) out.push(kindMap[autoKind]);
  if (Number(it.size) >= 50 * 1024 * 1024) out.push('大文件');
  const mt = Date.parse(it.modified || it.created || '');
  if (Number.isFinite(mt) && Math.abs(Date.now() - mt) <= 7 * 86400000) out.push('近期');
  if (/^(剪贴板|粘贴文本)/.test(String(it.name || ''))) out.push('剪贴板');
  let hay = String(it.name || '');
  if (it.hasContent && (/^text\/|json|csv|markdown|xml/i.test(String(it.mime || '')) || /\.(txt|md|csv|json|js|ts|css|html|yml|yaml|log|py|sh|sql|conf)$/i.test(String(it.name || '')))){
    try{
      const fp = path.join(BLOBS, safe(it.id)); const st = fs.statSync(fp);
      if (st.isFile()){ const n = Math.min(st.size, 8192); const fd = fs.openSync(fp, 'r'); const buf = Buffer.alloc(n); fs.readSync(fd, buf, 0, n, 0); fs.closeSync(fd); hay += '\n' + buf.toString('utf8'); }
    }catch(e){}
  }
  const kw = [
    ['合同', /合同|采购|协议|法务/], ['预算', /预算|报价|财务|对账|成本|费用/],
    ['设计', /设计|视觉|品牌|logo|figma|ui|海报|封面/i], ['会议', /会议|纪要|访谈|录音|meeting/i],
    ['报告', /报告|周报|汇报|年度|总结|复盘/], ['数据', /数据|统计|分析|看板|报表|csv/i], ['需求', /需求|方案|路线图|计划|提案|roadmap/i],
  ];
  for (const [tag, re] of kw) if (re.test(hay) && !out.includes(tag)) out.push(tag);
  if (e62AutoCache.size > 1200) e62AutoCache.clear();
  e62AutoCache.set(key, out); return out;
}
function e62PathOf(it, ownerId){
  const names = [it.name]; const seen = new Set([it.id]); let par = it.parent;
  while (par && par !== 'root' && !seen.has(par)){ seen.add(par); const p0 = db.items[par]; if (!p0 || !itemOwnedBy(p0, ownerId)) break; names.unshift(p0.name); par = p0.parent; }
  return names.join(' / ');
}
function e62VersionPolicy(ownerId){
  const scope = String(ownerId || 'admin');
  const raw = (db.versionPolicy && db.versionPolicy[scope]) || {};
  const mc = Number(raw.maxCount), md = Number(raw.maxDays);
  return { maxCount: Number.isFinite(mc) ? Math.max(0, Math.min(50, Math.floor(mc))) : 0, maxDays: Number.isFinite(md) ? Math.max(0, Math.min(3650, Math.floor(md))) : 0 };
}
function trimVersions(id, rec){
  if (!Array.isArray(rec.versions)) rec.versions = [];
  let removed = 0, bytes = 0;
  const dropAt = ix => { const v = rec.versions[ix]; rec.versions.splice(ix, 1); const f = versionPath(id, v.id); if (f) try{ fs.unlinkSync(f); }catch(e){} removed++; bytes += Number(v.size || 0); };
  if (!VERSION_MAX){
    for (let i = rec.versions.length - 1; i >= 0; i--) dropAt(i);
    try{ fs.rmSync(path.join(VERSIONS, safe(id)), { recursive:true, force:true }); }catch(e){}
    rec.versions = [];
    return { removed, bytes };
  }
  const pol = e62VersionPolicy(rec.ownerId || 'admin');
  const limit = pol.maxCount > 0 ? Math.min(VERSION_MAX, pol.maxCount) : VERSION_MAX;
  let unpinned = rec.versions.filter(v => v && !v.pinned).length;
  for (let i = rec.versions.length - 1; i >= 0 && unpinned > limit; i--){ if (rec.versions[i] && !rec.versions[i].pinned){ dropAt(i); unpinned--; } }
  if (pol.maxDays > 0){
    const cutoff = Date.now() - pol.maxDays * 86400000;
    for (let i = rec.versions.length - 1; i >= 0; i--){
      const v = rec.versions[i]; if (!v || v.pinned) continue; const t = Date.parse(v.created || v.modified || '');
      if (Number.isFinite(t) && t < cutoff) dropAt(i);
    }
  }
  return { removed, bytes };
}
function pruneOwnerVersions(ownerId){
  let removed = 0, bytes = 0, files = 0;
  for (const it of Object.values(db.items)){
    if (!itemOwnedBy(it, ownerId) || !Array.isArray(it.versions) || !it.versions.length) continue;
    const r = trimVersions(it.id, it);
    if (r.removed){ removed += r.removed; bytes += r.bytes; files++; }
  }
  return { removed, bytes, files };
}
async function snapshotCurrent(id, rec){
  if (!VERSION_MAX || !rec || !rec.hasContent) return null;
  const current = path.join(BLOBS, safe(id));
  if (!fs.existsSync(current)) return null;
  const st = fs.statSync(current);
  if (!st.isFile()) return null;
  const versionId = Date.now().toString(36) + '-' + crypto.randomBytes(6).toString('hex');
  const dir = path.join(VERSIONS, safe(id));
  await fs.promises.mkdir(dir, { recursive:true });
  const dest = path.join(dir, versionId), temp = dest + '.tmp';
  await fs.promises.copyFile(current, temp);
  await fs.promises.rename(temp, dest);
  const v = { id:versionId, size:st.size, mime:rec.mime || mimeOf(rec.name), modified:rec.modified || st.mtime.toISOString(), created:new Date().toISOString(), name:rec.name, note:'', tags:[], pinned:false };
  if (!Array.isArray(rec.versions)) rec.versions = [];
  rec.versions.unshift(v);
  trimVersions(id, rec);
  return v;
}
function listVersions(id, rec){
  if (!rec || !Array.isArray(rec.versions)) return [];
  return rec.versions.filter(v => v && versionPath(id, v.id) && fs.existsSync(versionPath(id, v.id)))
    .map(v => ({ id:v.id, size:v.size, mime:v.mime || '', modified:v.modified || '', created:v.created || '', name:v.name || rec.name || '', note:v.note || '', tags:cleanVersionTags(v.tags), pinned:v.pinned === true }));
}
function cleanVersionTags(raw){
  if (!Array.isArray(raw)) return [];
  const out = [];
  for (const x of raw){
    let s = String(x == null ? '' : x).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim();
    s = [...s].slice(0, 16).join('');
    if (s && !out.includes(s)) out.push(s);
    if (out.length >= 4) break;
  }
  return out;
}

/* ── E64：在线文档创作与编辑辅助 ── */
const E64_EDIT_MAX = 2 * 1024 * 1024;
const E64_TEXT_EXT = new Set(['txt','md','markdown','json','js','ts','tsx','jsx','css','html','htm','xml','yml','yaml','log','py','sh','sql','conf','ini','csv']);
function e64TextName(name){ const ext = path.extname(String(name || '')).slice(1).toLowerCase(); return E64_TEXT_EXT.has(ext); }
function e64TextMime(name){ const ext = path.extname(String(name || '')).toLowerCase(); if (ext === '.md' || ext === '.markdown') return 'text/markdown; charset=utf-8'; return mimeOf(name) || 'text/plain; charset=utf-8'; }
function e64UniqueDocName(parent, name, ownerId){
  const siblings = new Set(ownerItems(ownerId).filter(it => !it.trashed && String(it.parent || 'root') === String(parent || 'root')).map(it => it.name));
  if (!siblings.has(name)) return name;
  const ext = path.extname(name), base = ext ? name.slice(0, -ext.length) : name;
  for (let i = 2; i < 1000; i++){ const cand = base + ' (' + i + ')' + ext; if (!siblings.has(cand)) return cand; }
  return base + ' (' + Date.now().toString(36) + ')' + ext;
}
/* ── E62：版本差异、版本内容与重复文件扫描辅助 ── */
function e62ReadLimited(file, maxBytes=262144){
  if (!fs.existsSync(file)) return null;
  const st = fs.statSync(file); const n = Math.min(st.size, maxBytes);
  const fd = fs.openSync(file, 'r'); const buf = Buffer.alloc(n); fs.readSync(fd, buf, 0, n, 0); fs.closeSync(fd);
  if (buf.includes(0)) return { binary:true, buf, truncated:st.size > maxBytes, size:st.size };
  return { binary:false, text:buf.toString('utf8'), truncated:st.size > maxBytes, size:st.size };
}
function e62LineDiff(aText, bText){
  let A = String(aText).split(/\r?\n/), B = String(bText).split(/\r?\n/);
  const trA = A.length > 800, trB = B.length > 800;
  if (trA) A = A.slice(0, 800); if (trB) B = B.slice(0, 800);
  const n = A.length, m = B.length;
  const dp = Array.from({ length:n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const lines = []; let i = 0, j = 0, added = 0, removed = 0;
  while (i < n && j < m){
    if (A[i] === B[j]){ lines.push({ t:' ', text:A[i] }); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]){ lines.push({ t:'-', text:A[i] }); i++; removed++; }
    else { lines.push({ t:'+', text:B[j] }); j++; added++; }
  }
  while (i < n){ lines.push({ t:'-', text:A[i++] }); removed++; }
  while (j < m){ lines.push({ t:'+', text:B[j++] }); added++; }
  const truncated = trA || trB || lines.length > 4000;
  return { lines: lines.slice(0, 4000), added, removed, truncated };
}
async function e62Duplicates(ownerId){
  const items = ownerItems(ownerId).filter(it => it.kind !== 'folder' && !it.trashed && it.hasContent && Number(it.size) > 0);
  const sig = items.map(it => it.id + ':' + (it._rev || 0) + ':' + (it.size || 0)).sort().join(',');
  if (!e62DupCache) e62DupCache = new Map();
  const hit = e62DupCache.get(ownerId); if (hit && hit.sig === sig) return hit.groups;
  const bySize = new Map();
  for (const it of items){ const k = Number(it.size); if (!bySize.has(k)) bySize.set(k, []); bySize.get(k).push(it); }
  const groups = [];
  for (const [size, list] of bySize){
    if (list.length < 2) continue;
    if (list.length > 200) continue;
    const byHash = new Map();
    for (const it of list){
      const fp = path.join(BLOBS, safe(it.id)); if (!fs.existsSync(fp)) continue;
      if (size > 200 * 1024 * 1024) continue;
      let sha; try{ sha = await hashFile(fp); }catch(e){ continue; }
      if (!byHash.has(sha)) byHash.set(sha, []); byHash.get(sha).push(it);
    }
    for (const [sha, same] of byHash){
      if (same.length < 2) continue;
      groups.push({
        sha, size, count: same.length, wasted: size * (same.length - 1),
        items: same.map(it => ({ id:it.id, name:it.name, parent:it.parent, modified:it.modified || '', path:e62PathOf(it, ownerId) })),
      });
    }
  }
  groups.sort((a, b) => b.wasted - a.wasted);
  e62DupCache.set(ownerId, { sig, groups });
  return groups;
}
let e62DupCache = null;

/* ── 内容哈希索引（秒传 / 去重） ── */
async function indexHash(id){
  const f = path.join(BLOBS, safe(id));
  try{
    if (!fs.existsSync(f)) return;
    const before=fs.statSync(f), h=crypto.createHash('sha256');
    for await (const chunk of fs.createReadStream(f)) h.update(chunk);
    const sha=h.digest('hex');
    await withDbWriteLock(()=>{
      const rec=db.items[id]; if(!rec||!fs.existsSync(f))return;
      const now=fs.statSync(f);
      if(now.size!==before.size||now.mtimeMs!==before.mtimeMs||now.ino!==before.ino)return;
      const key=hashKey(rec.ownerId||'admin',sha); let changed=false;
      for(const [k,v] of Object.entries(db.hashIndex))if(v===id&&k!==key){delete db.hashIndex[k];changed=true;}
      if(db.hashIndex[key]!==id){db.hashIndex[key]=id;changed=true;}
      if(changed)save();
    });
  }catch(e){ /* 索引失败不影响主流程；后续可由健康检查或上传后重试。 */ }
}

/* ── ZIP 只读解析（中央目录；供预览与单条解压） ── */
function zipList(abs){
  const fd = fs.openSync(abs, 'r');
  try{
    const size = fs.fstatSync(fd).size;
    const tailLen = Math.min(size, 66 * 1024);
    const tail = Buffer.alloc(tailLen);
    fs.readSync(fd, tail, 0, tailLen, size - tailLen);
    let eocd = -1;
    for (let i = tailLen - 22; i >= 0; i--){ if (tail.readUInt32LE(i) === 0x06054b50){ eocd = i; break; } }
    if (eocd < 0) throw Object.assign(new Error('不是有效的 zip 文件'), { code: 400 });
    const count = tail.readUInt16LE(eocd + 10);
    const cdSize = tail.readUInt32LE(eocd + 12);
    const cdOff = tail.readUInt32LE(eocd + 16);
    if (cdOff === 0xFFFFFFFF || count === 0xFFFF) throw Object.assign(new Error('暂不支持 zip64'), { code: 400 });
    const cd = Buffer.alloc(cdSize);
    fs.readSync(fd, cd, 0, cdSize, cdOff);
    const entries = [];
    let p = 0;
    while (p + 46 <= cd.length && cd.readUInt32LE(p) === 0x02014b50){
      const method = cd.readUInt16LE(p + 10);
      const csize = cd.readUInt32LE(p + 20), usize = cd.readUInt32LE(p + 24);
      const nlen = cd.readUInt16LE(p + 28), elen = cd.readUInt16LE(p + 30), clen = cd.readUInt16LE(p + 32);
      const lho = cd.readUInt32LE(p + 42);
      const name = cd.slice(p + 46, p + 46 + nlen).toString('utf8');
      entries.push({
        name, method, csize, usize, offset: lho,
        isDir: name.endsWith('/') || usize === 0xFFFFFFFF,
        unsupported: usize === 0xFFFFFFFF || (method !== 0 && method !== 8),
      });
      p += 46 + nlen + elen + clen;
    }
    return entries;
  }finally{ fs.closeSync(fd); }
}
function zipEntryStream(abs, entry){
  const fd = fs.openSync(abs, 'r');
  const h = Buffer.alloc(30);
  fs.readSync(fd, h, 0, 30, entry.offset);
  fs.closeSync(fd);
  if (h.readUInt32LE(0) !== 0x04034b50) throw Object.assign(new Error('zip 条目损坏'), { code: 400 });
  const nlen = h.readUInt16LE(26), elen = h.readUInt16LE(28);
  const start = entry.offset + 30 + nlen + elen;
  const rs = fs.createReadStream(abs, { start, end: start + Math.max(0, entry.csize - 1) });
  if (entry.method === 0) return rs;
  if (entry.method === 8) return rs.pipe(zlib.createInflateRaw());
  throw Object.assign(new Error('不支持的压缩方式'), { code: 400 });
}

// Bounded, read-only text extraction for common Office Open XML formats.
// Both compressed and expanded bytes are capped to reduce ZIP-bomb exposure.
async function zipEntryText(abs, entry, maxBytes=256*1024){
  if (!entry || entry.unsupported || entry.usize > maxBytes) throw Object.assign(new Error('Office XML entry exceeds preview limit'),{code:413});
  const stream=zipEntryStream(abs,entry), chunks=[]; let size=0;
  try{
    await new Promise((resolve,reject)=>{
      stream.on('data',chunk=>{ size+=chunk.length; if(size>maxBytes){ stream.destroy(Object.assign(new Error('Office XML entry exceeds preview limit'),{code:413})); return; } chunks.push(chunk); });
      stream.on('end',resolve); stream.on('error',reject);
    });
  }catch(e){ throw e; }
  return Buffer.concat(chunks,size).toString('utf8');
}
function officeTextNodes(xml, tagPattern='(?:w|a):t'){
  const out=[]; const re=new RegExp('<'+tagPattern+'\\b[^>]*>([\\s\\S]*?)<\\/'+tagPattern+'\\s*>','gi');
  for(const m of String(xml||'').matchAll(re)){
    const raw=m[1].replace(/<[^>]*>/g,'');
    try{ out.push(davXmlDecode(raw)); }catch(e){ out.push(raw.replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>')); }
  }
  return out;
}
async function officePreview(abs, ext){
  const entries=zipList(abs);
  if(entries.length>10000) throw Object.assign(new Error('Office package has too many entries'),{code:413});
  const byName=new Map(entries.map(e=>[e.name,e]));
  let text='', truncated=false;
  if(ext==='.docx'){
    const ent=byName.get('word/document.xml'); if(!ent) throw Object.assign(new Error('DOCX main document not found'),{code:400});
    const xml=await zipEntryText(abs,ent,512*1024);
    const blocks=[...xml.matchAll(/<w:p(?:\s[^>]*)?>[\s\S]*?<\/w:p>/gi)].map(m=>officeTextNodes(m[0]).join('')).filter(Boolean);
    text=blocks.join('\n') || officeTextNodes(xml).join('');
  }else if(ext==='.pptx'){
    const slides=entries.filter(e=>/^ppt\/slides\/slide\d+\.xml$/i.test(e.name)).sort((a,b)=>Number((a.name.match(/slide(\d+)/i)||[])[1])-Number((b.name.match(/slide(\d+)/i)||[])[1]));
    if(!slides.length) throw Object.assign(new Error('PPTX slides not found'),{code:400});
    const chunks=[]; let budget=512*1024;
    for(const [i,ent] of slides.slice(0,80).entries()){
      const xml=await zipEntryText(abs,ent,Math.min(128*1024,budget));
      const lines=officeTextNodes(xml).join(' '); if(lines) chunks.push('第'+(i+1)+'页\n'+lines);
      budget-=Buffer.byteLength(lines,'utf8'); if(budget<=0){truncated=true;break;}
    }
    if(slides.length>80) truncated=true;
    text=chunks.join('\n\n');
  }else if(ext==='.xlsx'){
    const strings=[]; const ss=byName.get('xl/sharedStrings.xml');
    if(ss){const xml=await zipEntryText(abs,ss,256*1024); for(const item of xml.matchAll(/<si(?:\s[^>]*)?>[\s\S]*?<\/si>/gi)) strings.push(officeTextNodes(item[0],'(?:t)').join(''));}
    const sheets=entries.filter(e=>/^xl\/worksheets\/sheet\d+\.xml$/i.test(e.name)).sort((a,b)=>Number((a.name.match(/sheet(\d+)/i)||[])[1])-Number((b.name.match(/sheet(\d+)/i)||[])[1]));
    if(!sheets.length) throw Object.assign(new Error('XLSX worksheets not found'),{code:400});
    const chunks=[]; let budget=512*1024;
    for(const [i,ent] of sheets.slice(0,20).entries()){
      const xml=await zipEntryText(abs,ent,Math.min(128*1024,budget));
      const rows=[];
      for(const row of xml.matchAll(/<row(?:\s[^>]*)?>[\s\S]*?<\/row>/gi)){
        const cells=[];
        for(const cell of row[0].matchAll(/<c\b([^>]*)>([\s\S]*?)<\/c>/gi)){
          const attrs=cell[1], body=cell[2], type=(/\bt="([^"]+)"/.exec(attrs)||[])[1]||'';
          const value=(/<v(?:\s[^>]*)?>([\s\S]*?)<\/v>/i.exec(body)||[])[1];
          if(type==='s' && value!==undefined) cells.push(strings[Number(value)]||'');
          else if(type==='inlineStr') cells.push(officeTextNodes(body,'(?:t)').join(''));
          else if(value!==undefined) cells.push(value.replace(/&amp;/g,'&').replace(/&lt;/g,'<'));
          else cells.push('');
        }
        rows.push(cells.join('\t'));
      }
      const part=rows.join('\n'); chunks.push('工作表 '+(i+1)+'\n'+part); budget-=Buffer.byteLength(part,'utf8');
      if(budget<=0){truncated=true;break;}
    }
    if(sheets.length>20) truncated=true;
    text=chunks.join('\n\n');
  }
  const limit=512*1024;
  if(Buffer.byteLength(text,'utf8')>limit){text=Buffer.from(text,'utf8').subarray(0,limit).toString('utf8');truncated=true;}
  return {text,truncated,officeFormat:ext.slice(1)};
}

/* ── 临时 ZIP 任务（内存态，30 分钟过期） ──────────────── */
const ZIP_JOBS_FILE = path.join(DIR, 'zip-jobs.json');
const zipJobs = new Map();     // durable, owner-bound ZIP job manifest; payload is built on demand
try{
  const savedJobs = JSON.parse(fs.readFileSync(ZIP_JOBS_FILE, 'utf8'));
  for (const [id, job] of Object.entries(savedJobs || {})){
    if (job && Array.isArray(job.ids) && Number(job.expires) > Date.now() && job.ownerId) zipJobs.set(id, job);
  }
}catch(e){}
function persistZipJobs(){
  const tmp = ZIP_JOBS_FILE + '.tmp';
  const data = Object.fromEntries([...zipJobs].filter(([,j]) => j && Number(j.expires) > Date.now()));
  fs.writeFileSync(tmp, JSON.stringify(data), { mode:0o600 });
  try{ fs.chmodSync(tmp,0o600); }catch(e){}
  fs.renameSync(tmp, ZIP_JOBS_FILE);
}
setInterval(() => {
  const now = Date.now();
  let changed = false; for (const [k, v] of zipJobs) if (Number(v.expires || (v.created + 30 * 60 * 1000)) < now){ zipJobs.delete(k); changed = true; } if (changed) persistZipJobs();
}, 5 * 60 * 1000).unref();

/* ── E30 持久化下载队列：稳定快照 + HTTP Range 断点续传 ── */
const DOWNLOAD_JOBS_FILE = path.join(DIR, 'download-jobs.json');
const DOWNLOAD_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const DOWNLOAD_MAX_PER_OWNER = 30;
const DOWNLOAD_MAX_PREPARERS = 2;
const downloadJobs = new Map();
const activeDownloadPreparations = new Set();
const activeDownloadResponses = new Map();
function downloadPayloadPath(id){ return path.join(TMP, 'download-' + safe(id) + '.payload'); }
function removeDownloadPayload(id){
  try{ fs.unlinkSync(downloadPayloadPath(id)); }catch(e){}
  try{ fs.unlinkSync(downloadPayloadPath(id) + '.tmp'); }catch(e){}
}
function saveDownloadJobsForJob(job){
  // E115：任务已被取消/过期/整库导入清理出队列后，旧下载流的 finish/close 不能再把清单写回或落盘空文件。
  if (!job || downloadJobs.get(job.id) !== job) return;
  saveDownloadJobs();
}
function saveDownloadJobs(){
  const tmp = DOWNLOAD_JOBS_FILE + '.tmp';
  const out = Object.fromEntries([...downloadJobs].filter(([,j]) => j && Number(j.expires) > Date.now()));
  fs.writeFileSync(tmp, JSON.stringify(out), { mode:0o600 });
  try{ fs.chmodSync(tmp,0o600); }catch(e){}
  fs.renameSync(tmp, DOWNLOAD_JOBS_FILE);
  try{ fs.chmodSync(DOWNLOAD_JOBS_FILE,0o600); }catch(e){}
}
function loadDownloadJobs(){
  let dirty=false;
  try{
    const saved=JSON.parse(fs.readFileSync(DOWNLOAD_JOBS_FILE,'utf8'));
    for(const [id,raw] of Object.entries(saved || {})){
      const ownerOk = !!(raw && raw.ownerId && (String(raw.ownerId) === 'admin' || (db.users && db.users[raw.ownerId])));
      if(!validId(id) || !raw || raw.id!==id || !raw.ownerId || !ownerOk || !Array.isArray(raw.ids) || Number(raw.expires)<=Date.now()) { dirty=true; if(validId(id)) removeDownloadPayload(id); continue; }
      const job={...raw};
      if(job.status==='preparing'){ job.status='queued'; dirty=true; }
      if(job.status==='downloading'){ job.status='ready'; dirty=true; }
      if(['ready','completed','paused'].includes(job.status) && !fs.existsSync(downloadPayloadPath(id))){ job.status='failed'; job.error='下载快照不存在，请重新创建任务'; dirty=true; }
      if(!Array.isArray(job.ranges)) job.ranges=[];
      downloadJobs.set(id,job);
    }
  }catch(e){}
  if(dirty){ try{saveDownloadJobs();}catch(e){console.warn('! 下载队列恢复状态落盘失败：'+e.message);} }
}
loadDownloadJobs();
/* E114：回收站子树与删除态会让既有下载快照失效，取消任务并删除磁盘 payload。 */
function cancelDownloadJobForSource(job, reason){
  if (!job) return false;
  const changed = !['cancelled','failed'].includes(job.status) || fs.existsSync(downloadPayloadPath(job.id));
  job.status = 'cancelled';
  job.error = reason || '源文件已移入回收站或已删除';
  job.pendingRanges = [];
  job.updated = Date.now();
  const active = activeDownloadResponses.get(job.id);
  if (active){ for (const r of [...active]) try{ r.destroy(); }catch(e){} activeDownloadResponses.delete(job.id); }
  removeDownloadPayload(job.id);
  return changed;
}
function downloadJobSourcesBlocked(job){
  const ownerId = String((job && job.ownerId) || 'admin');
  for (const snap of (job && job.sources) || []){
    const it = db.items[snap && snap.id];
    if (!itemOwnedBy(it, ownerId) || trashBlocked(it, ownerId) || it.quarantine) return true;
  }
  return false;
}
function pruneInvalidDownloadJobs(ownerId){
  let changed = 0;
  for (const job of downloadJobs.values()){
    if (String(job.ownerId || 'admin') !== String(ownerId || 'admin')) continue;
    if (!downloadJobSourcesBlocked(job)) continue;
    if (cancelDownloadJobForSource(job)) changed++;
  }
  if (changed) { try{ saveDownloadJobs(); }catch(e){} }
  return changed;
}
function invalidateDownloadJobsForIds(ownerId, ids){
  const set = ids instanceof Set ? ids : new Set(ids || []);
  if (!set.size) return 0;
  let changed = 0;
  for (const job of downloadJobs.values()){
    if (String(job.ownerId || 'admin') !== String(ownerId || 'admin')) continue;
    if (!(job.sources || []).some(s => s && set.has(s.id))) continue;
    if (cancelDownloadJobForSource(job)) changed++;
  }
  if (changed) { try{ saveDownloadJobs(); }catch(e){} }
  return changed;
}
/* E115：账户被删除时清理其专属运行时队列，避免不可访问的成员快照/分片继续占盘；管理员与其他成员不受影响。 */
/* E116：删除成员时清理其全部分享与统计，避免遗留可公开访问或可投递的链接。 */
function purgeOwnerShares(ownerId){
  const uid = String(ownerId || '');
  if (!uid || uid === 'admin') return 0;
  let count = 0;
  for (const [slug, sh] of Object.entries(db.shares || {})){
    if (!sh || String(sh.ownerId || 'admin') !== uid) continue;
    delete db.shares[slug];
    if (db.shareStats && typeof db.shareStats === 'object') delete db.shareStats[slug];
    count++;
  }
  return count;
}
function cleanupOwnerRuntimeState(ownerId){
  const uid = String(ownerId || '');
  const result = { downloadJobs:0, uploads:0, zipJobs:0 };
  if (!uid || uid === 'admin') return result;
  let jobsChanged = false;
  for (const [id, job] of [...downloadJobs]){
    if (String(job.ownerId || 'admin') !== uid) continue;
    cancelDownloadJobForSource(job, '账户已删除');
    downloadJobs.delete(id);
    result.downloadJobs++; jobsChanged = true;
  }
  if (jobsChanged){ try{ saveDownloadJobs(); }catch(e){} }
  for (const [id, job] of [...zipJobs]){
    if (String((job && job.ownerId) || 'admin') !== uid) continue;
    zipJobs.delete(id); result.zipJobs++;
  }
  if (result.zipJobs){ try{ persistZipJobs(); }catch(e){} }
  try{
    const names = fs.existsSync(TMP) ? fs.readdirSync(TMP) : [];
    const uploadIds = new Set();
    for (const n of names){
      if (!n.endsWith('.upload.json')) continue;
      const id = n.slice(0, -'.upload.json'.length);
      let meta = null; try{ meta = JSON.parse(fs.readFileSync(path.join(TMP, n), 'utf8')); }catch(e){}
      if (!meta || String(meta.ownerId || 'admin') !== uid) continue;
      uploadIds.add(id); result.uploads++;
      try{ fs.unlinkSync(path.join(TMP, n)); }catch(e){}
    }
    for (const id of uploadIds){
      uploads.delete(id);
      for (const n of names){
        if (n.startsWith(id + '.part.') || n.startsWith(id + '.upload.json.tmp-')){
          try{ fs.unlinkSync(path.join(TMP, n)); }catch(e){}
        }
      }
    }
  }catch(e){}
  return result;
}
function normalizeByteRanges(ranges,size){
  const sorted=(Array.isArray(ranges)?ranges:[]).filter(x=>Array.isArray(x)&&Number.isSafeInteger(x[0])&&Number.isSafeInteger(x[1])&&x[0]>=0&&x[1]>=x[0]&&x[1]<size).map(x=>[x[0],x[1]]).sort((a,b)=>a[0]-b[0]);
  const out=[];
  for(const r of sorted){ const last=out[out.length-1]; if(last && r[0]<=last[1]+1) last[1]=Math.max(last[1],r[1]); else out.push(r.slice()); }
  return out;
}
function downloadCoveredBytes(job){ return (job.ranges||[]).reduce((n,r)=>n+Math.max(0,Number(r[1])-Number(r[0])+1),0); }
function downloadPublic(job){
  return { id:job.id, name:job.fileName, archive:!!job.archive, status:job.status, totalBytes:Number(job.payloadSize||job.totalBytes||0),
    downloadedBytes:downloadCoveredBytes(job), ranges:(job.ranges||[]).map(r=>r.slice()), created:job.created, updated:job.updated,
    expires:job.expires, error:job.error||'', downloadUrl:'/downloads/'+encodeURIComponent(job.id)+'/content',
    contentType:job.contentType||'application/octet-stream', sha256:job.sha256||'' };
}
function buildDownloadPlan(ids,ownerId,name){
  const unique=[...new Set(ids)];
  if(!unique.length || unique.length>100) throw Object.assign(new Error('请选择 1–100 个有效项目'),{code:400});
  for(const id of unique){ const it=db.items[id]; if(!itemOwnedBy(it,ownerId) || trashBlocked(it,ownerId)) throw Object.assign(new Error('项目不存在或无权访问'),{code:404}); }
  const archive=unique.length>1 || unique.some(id=>db.items[id].kind==='folder');
  const sources=new Map(), entries=[]; let totalBytes=0, count=0;
  const addSource=it=>{ if(!sources.has(it.id)) sources.set(it.id,{id:it.id,rev:Number(it._rev||0),kind:it.kind}); };
  const addFile=(it,entryName)=>{
    if(it.quarantine) throw Object.assign(new Error('文件已被隔离，请从备份恢复后再使用'),{code:409,apiCode:'FILE_QUARANTINED'});
    const abs=path.join(BLOBS,safe(it.id));
    if(!it.hasContent || !fs.existsSync(abs)) throw Object.assign(new Error('文件内容不存在：'+String(it.name||it.id)),{code:409});
    const st=fs.statSync(abs); if(!st.isFile()) throw Object.assign(new Error('文件内容不可读取'),{code:409});
    totalBytes+=st.size; entries.push({name:entryName,isDir:false,id:it.id,size:st.size,mtime:st.mtime.toISOString()});
  };
  const walk=(folderId,prefix,depth,seen)=>{
    if(depth>128 || seen.has(folderId)) throw Object.assign(new Error('文件夹层级异常'),{code:409});
    seen.add(folderId);
    const children=Object.values(db.items).filter(x=>x.parent===folderId&&!trashBlocked(x,ownerId)&&itemOwnedBy(x,ownerId));
    for(const it of children){
      if(++count>10000) throw Object.assign(new Error('单个任务最多打包 10000 个条目'),{code:413});
      addSource(it); const rel=prefix+zipName(it.name);
      if(it.kind==='folder'){ entries.push({name:rel,isDir:true,id:it.id,mtime:it.modified||new Date().toISOString()}); walk(it.id,rel+'/',depth+1,seen); }
      else addFile(it,rel);
    }
    seen.delete(folderId);
  };
  for(const id of unique){
    const it=db.items[id]; addSource(it);
    if(it.kind==='folder'){
      const root=zipName(it.name); entries.push({name:root,isDir:true,id:it.id,mtime:it.modified||new Date().toISOString()});
      walk(it.id,root+'/',0,new Set());
    }else addFile(it,zipName(it.name));
  }
  if(!entries.length) throw Object.assign(new Error('没有可下载的内容'),{code:404});
  if(archive && totalBytes>ZIP_LIMIT) throw Object.assign(new Error('打包内容超过 ZIP 大小限制'),{code:413});
  const rootName=name?String(name).trim().slice(0,80): (unique.length===1?db.items[unique[0]].name:'云枢打包-'+unique.length+'项');
  const fileName=archive ? (zipName(rootName).replace(/\.zip$/i,'')+'.zip') : zipName(db.items[unique[0]].name);
  return { ids:unique, archive, entries, sources:[...sources.values()], totalBytes, fileName,
    contentType:archive?'application/zip':String(db.items[unique[0]].mime||mimeOf(db.items[unique[0]].name)).replace(/[\r\n]/g,'') };
}
function assertDownloadSourcesUnchanged(job){
  for(const snap of job.sources||[]){
    const it=db.items[snap.id];
    if(!itemOwnedBy(it,job.ownerId) || trashBlocked(it,job.ownerId) || Number(it._rev||0)!==Number(snap.rev||0))
      throw Object.assign(new Error('生成期间源文件已变化，请重新创建下载任务'),{code:409});
  }
}
async function prepareDownloadJob(job){
  const target=downloadPayloadPath(job.id), tmp=target+'.tmp';
  try{
    if(job.status!=='preparing') return;
    assertDownloadSourcesUnchanged(job);
    try{fs.unlinkSync(tmp);}catch(e){}
    if(job.archive){
      const entries=job.entries.map(e=>e.isDir?({name:e.name,isDir:true,mtime:new Date(e.mtime||Date.now())}):({name:e.name,isDir:false,abs:path.join(BLOBS,safe(e.id)),size:e.size,mtime:new Date(e.mtime||Date.now())}));
      const ws=fs.createWriteStream(tmp,{flags:'wx',mode:0o600});
      const finished=new Promise((resolve,reject)=>{ws.once('finish',resolve);ws.once('error',reject);});
      await zipWrite(ws,entries); await finished;
    }else{
      const ent=job.entries[0], src=path.join(BLOBS,safe(ent.id));
      await fs.promises.copyFile(src,tmp,fs.constants.COPYFILE_EXCL);
    }
    assertDownloadSourcesUnchanged(job);
    const st=await fs.promises.stat(tmp);
    if(!st.isFile()) throw new Error('快照生成失败');
    const sha=await hashFile(tmp);
    await fs.promises.rename(tmp,target);
    try{await fs.promises.chmod(target,0o600);}catch(e){}
    if(job.status==='cancelled' || downloadJobs.get(job.id)!==job){ try{await fs.promises.unlink(target);}catch(e){}; return; }
    job.payloadSize=st.size; job.sha256=sha; job.ranges=[]; job.status=job.status==='paused'?'paused':'ready'; job.error=''; job.updated=Date.now();
    saveDownloadJobs();
  }catch(e){
    try{await fs.promises.unlink(tmp);}catch(e){}
    if(job.status!=='cancelled'){
      job.status='failed'; job.error=String(e && e.message || '下载快照生成失败').slice(0,240); job.updated=Date.now();
      try{saveDownloadJobs();}catch(e2){console.warn('! 下载任务失败状态落盘失败：'+e2.message);}
    }
  }
}
function pumpDownloadJobs(){
  while(activeDownloadPreparations.size<DOWNLOAD_MAX_PREPARERS){
    const job=[...downloadJobs.values()].filter(j=>j.status==='queued' && Number(j.expires)>Date.now()).sort((a,b)=>a.created-b.created)[0];
    if(!job) break;
    job.status='preparing'; job.updated=Date.now(); activeDownloadPreparations.add(job.id);
    try{saveDownloadJobs();}catch(e){ job.status='queued'; activeDownloadPreparations.delete(job.id); console.warn('! 下载任务状态落盘失败：'+e.message); break; }
    setImmediate(async()=>{ try{await prepareDownloadJob(job);}finally{activeDownloadPreparations.delete(job.id);pumpDownloadJobs();} });
  }
}
function persistDownloadRanges(job,start,end){
  job.ranges=normalizeByteRanges([...(job.ranges||[]),[start,end]],Number(job.payloadSize||0));
  job.status=downloadCoveredBytes(job)>=Number(job.payloadSize||0)?'completed':'ready';
  job.updated=Date.now(); saveDownloadJobs();
}
setInterval(()=>{
  const now=Date.now(); let changed=false;
  for(const [id,job] of downloadJobs){
    if(Number(job.expires)<=now){ downloadJobs.delete(id); removeDownloadPayload(id); changed=true; }
  }
  if(changed) try{saveDownloadJobs();}catch(e){}
},5*60*1000).unref();
setImmediate(pumpDownloadJobs);

/* ── E44：回收站生命周期。trashedAt 是进入回收站的时间；旧条目回退到 modified。 ── */
function trashAgeMs(it, now = Date.now()){
  const t = Date.parse(it && (it.trashedAt || it.modified) || '');
  return Number.isFinite(t) ? now - t : Infinity;
}
function trashSweepStats(now = Date.now()){
  const days = +CFG.trashRetentionDays || 0;
  if (days <= 0) return { retentionDays:0, enabled:false, roots:0, items:0, files:0, bytes:0, rootIds:[] };
  const cutoff = days * 86400000;
  const trashed = Object.values(db.items || {}).filter(it => it && it.trashed && trashAgeMs(it, now) > cutoff);
  const idSet = new Set(trashed.map(it => it.id));
  const roots = trashed.filter(it => {
    let p = it.parent;
    while (p && p !== 'root'){
      if (idSet.has(p)) return false;
      const parent = db.items[p];
      if (!parent) break;
      p = parent.parent;
    }
    return true;
  });
  const seen = new Set(), all = [];
  const walk = id => {
    if (seen.has(id)) return;
    const it = db.items[id];
    if (!it) return;
    seen.add(id); all.push(it);
    for (const child of Object.values(db.items)) if (child.parent === id) walk(child.id);
  };
  roots.forEach(r => walk(r.id));
  return {
    retentionDays: days, enabled: true, roots: roots.length, items: all.length,
    files: all.filter(x => x.kind !== 'folder').length,
    bytes: all.reduce((n, x) => n + (Number(x.size) || 0), 0),
    rootIds: roots.map(r => r.id),
  };
}
function trashPublicStats(s){
  return { retentionDays:s.retentionDays, enabled:s.enabled, roots:s.roots, items:s.items, files:s.files, bytes:s.bytes };
}
/* ── 清理：残留分片 / 过期临时文件 / 回收站超期 ────────── */
function sweep(now = Date.now()){
  try{
    for (const n of fs.readdirSync(TMP)){
      const f = path.join(TMP, n);
      // A durable E30 snapshot follows its 7-day job expiry, not the generic 24h temp sweep.
      if(/^download-[A-Za-z0-9_.-]+\.payload$/.test(n)){
        const id=n.slice('download-'.length,-'.payload'.length), job=downloadJobs.get(id);
        if(job && Number(job.expires)>now && ['ready','downloading','paused','completed'].includes(job.status)) continue;
      }
      try{ if (now - fs.statSync(f).mtimeMs > 24 * 3600 * 1000) fs.unlinkSync(f); }catch (e) {}
    }
  }catch (e) {}
  const trashStats = trashSweepStats(now);
  let changed = false;
  if (trashStats.enabled && trashStats.rootIds.length){
    for (const id of trashStats.rootIds) deleteTree(id);
    changed = true;
  }
  /* 墓碑过期：修订号拉开足够距离后清理 */
  for (const [id, r] of Object.entries(db.tomb)){
    const scope=String(db.tombOwners[id] || 'admin');
    if (currentRevision(scope) - r > 10000){
      if (!db.spaceFloorRev || typeof db.spaceFloorRev !== 'object') db.spaceFloorRev = {};
      db.spaceFloorRev[scope] = Math.max(Number(db.spaceFloorRev[scope]) || 0, Number(r) || 0);
      delete db.tomb[id]; delete db.tombOwners[id]; changed = true;
    }
  }
  if (changed) save();
  return trashStats;
}
withDbWriteLock(()=>sweep()).catch(e=>console.warn('! 启动数据清理未执行：'+String(e.message||e)));
setInterval(()=>{withDbWriteLock(()=>sweep()).catch(e=>console.warn('! 定时数据清理未执行：'+String(e.message||e)));}, 3600 * 1000).unref();

/* ── 静态页面（托管前端 + 可选注入令牌 → 开箱即用） ───── */
const INDEX = path.join(__dirname, String(CFG.indexFile || 'index.html'));
/* 页面按 mtime 缓存：避免每次请求都做 300KB 读 + 字符串替换 */
let indexCache = { raw: null, mtime: 0, injected: null, token: null, mode: null, publicName: null };
function loadIndex(){
  let st;
  try{ st = fs.statSync(INDEX); }catch (e) { return null; }
  if (indexCache.mtime !== st.mtimeMs){ indexCache = { raw: fs.readFileSync(INDEX, 'utf8'), mtime: st.mtimeMs, injected: null, token: null, mode: null, publicName: null }; }
  const usersPresent = Object.keys(db.users || {}).length > 0;
  if (indexCache.injected !== null && indexCache.token === TOKEN && indexCache.mode === ACCESS_MODE && indexCache.publicName === PUBLIC_NAME && indexCache.usersPresent === usersPresent) return indexCache.injected;
  let html = indexCache.raw;
  const accountMode = !PUBLIC_MODE && usersPresent;
  let boot = '';
  if (PUBLIC_MODE){
    boot = `<script>window.YUNSHU_BOOT={publicMode:true,accountMode:false,publicName:${JSON.stringify(PUBLIC_NAME)},role:"editor"};<\/script>`;
  }else if (accountMode){
    boot = '<script>window.YUNSHU_BOOT={accountMode:true};</script>';
  }else if (CFG.injectToken && TOKEN){
    boot = `<script>window.YUNSHU_BOOT={token:${JSON.stringify(String(TOKEN))}};<\/script>`;
  }
  if (boot) html = /<\/head>/.test(html) ? html.replace(/<\/head>/, boot + '\n</head>') : html.replace(/<head[^>]*>/, m => m + boot);
  indexCache.injected = html;
  indexCache.token = TOKEN;
  indexCache.mode = ACCESS_MODE;
  indexCache.publicName = PUBLIC_NAME;
  indexCache.usersPresent = usersPresent;
  return html;
}
let indexGz = { src:null, buf:null, br:null, etag:null };
function serveIndex(req, res){
  const html = loadIndex();
  if (html == null) return send(res, 404, { error: 'index.html not found' });
  if (indexGz.src !== html){
    /* 性能：单文件首页约 2.3 MB，同步压缩用 br 5 级 + 大小提示比 9 级明显更快（本机约 62ms 对 192ms），体积仅约增 6% */
    const raw = Buffer.from(html);
    indexGz.buf = zlib.gzipSync(raw, { level: 6 });
    indexGz.br = zlib.brotliCompressSync(raw, { params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 5, [zlib.constants.BROTLI_PARAM_SIZE_HINT]: raw.length } });
    indexGz.etag = '"' + crypto.createHash('md5').update(html).digest('hex').slice(0, 20) + '"';
    indexGz.src = html;
  }
  const headers = {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'public, max-age=0, must-revalidate',
    'ETag': indexGz.etag,
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Content-Security-Policy': "frame-ancestors 'self'; base-uri 'self'; object-src 'none'",
    'X-Frame-Options': 'SAMEORIGIN',
    'Vary': 'Accept-Encoding',
  };
  const inm = String((req && req.headers && req.headers['if-none-match']) || '');
  if (inm && inm === indexGz.etag){
    res.writeHead(304, headers);
    return res.end();
  }
  const accept = String((req && req.headers && req.headers['accept-encoding']) || '');
  if (/\bbr\b/i.test(accept) && indexGz.br){
    res.writeHead(200, Object.assign({}, headers, { 'Content-Encoding': 'br', 'Content-Length': indexGz.br.length }));
    return res.end(indexGz.br);
  }
  if (/\bgzip\b/i.test(accept) && Buffer.byteLength(html) > 1024){
    res.writeHead(200, Object.assign({}, headers, { 'Content-Encoding': 'gzip', 'Content-Length': indexGz.buf.length }));
    return res.end(indexGz.buf);
  }
  res.writeHead(200, headers);
  res.end(html);
}

/* ── 官网宣传页（公开静态页；两版共用，不注入令牌） ───── */
const LANDING = path.join(__dirname, 'landing.html');
let landingCache = { mtime:0, html:null, buf:null, br:null, etag:null };
function serveLanding(req, res){
  let st;
  try{ st = fs.statSync(LANDING); }
  catch(e){ return send(res, 404, { error: 'landing.html not found' }); }
  if (landingCache.mtime !== st.mtimeMs || landingCache.html == null){
    const html = fs.readFileSync(LANDING, 'utf8');
    landingCache = {
      mtime: st.mtimeMs, html,
      buf: zlib.gzipSync(Buffer.from(html), { level: 6 }),
      br: zlib.brotliCompressSync(Buffer.from(html), { params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 6 } }),
      etag: '"' + crypto.createHash('md5').update(html).digest('hex').slice(0, 20) + '"',
    };
  }
  const headers = {
    'Content-Type': 'text/html; charset=utf-8',
    'Cache-Control': 'public, max-age=0, must-revalidate',
    'ETag': landingCache.etag,
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Content-Security-Policy': "frame-ancestors 'self'; base-uri 'self'; object-src 'none'",
    'X-Frame-Options': 'SAMEORIGIN',
    'Vary': 'Accept-Encoding',
  };
  const inm = String((req && req.headers && req.headers['if-none-match']) || '');
  if (inm && inm === landingCache.etag){
    res.writeHead(304, headers);
    return res.end();
  }
  const accept = String((req && req.headers && req.headers['accept-encoding']) || '');
  if (/\bbr\b/i.test(accept) && landingCache.br){
    res.writeHead(200, Object.assign({}, headers, { 'Content-Encoding': 'br', 'Content-Length': landingCache.br.length }));
    return res.end(landingCache.br);
  }
  if (/\bgzip\b/i.test(accept) && Buffer.byteLength(landingCache.html) > 1024){
    res.writeHead(200, Object.assign({}, headers, { 'Content-Encoding': 'gzip', 'Content-Length': landingCache.buf.length }));
    return res.end(landingCache.buf);
  }
  res.writeHead(200, headers);
  res.end(landingCache.html);
}

/* ── 内容输出（Range / 下载头 / 防脚本执行） ──────────── */
function serveBlob(req, res, id, download, nameHint, etagHint){
  const f = path.join(BLOBS, safe(id));
  const rec = db.items[id] || {};
  if (rec.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
  let st;
  try{ st = fs.statSync(f); }
  catch(e){ return send(res, 404, { error: 'no content' }); }
  const size = st.size;
  const etag = etagHint || ('"' + size.toString(16) + '-' + Math.trunc(st.mtimeMs).toString(16) + '"');
  const ifMatch = String(req.headers['if-match'] || '').trim();
  if (ifMatch && !etagHeaderMatches(ifMatch, etag)){ res.writeHead(412, { ETag:etag, 'Cache-Control':'no-cache' }); return res.end(); }
  if (!req.headers.range && etagHeaderMatches(req.headers['if-none-match'], etag, true)){
    res.writeHead(304, { ETag:etag, 'Last-Modified':st.mtime.toUTCString(), 'Cache-Control':'private, no-cache' }); return res.end();
  }
  const rangeAllowed = !req.headers['if-range'] || req.headers['if-range'] === etag || req.headers['if-range'] === st.mtime.toUTCString();
  const m = rangeAllowed ? /^bytes=(\d*)-(\d*)$/.exec(String(req.headers.range || '').trim()) : null;
  let s = 0, e = size - 1, partial = false;
  if (m && !size){                            // 空文件的任何字节区间都不可满足，返回 416 而非误走流式 404
    res.writeHead(416, { 'Content-Range': 'bytes */' + size, 'X-Content-Type-Options': 'nosniff' });
    return res.end();
  }
  if (m && size > 0){
    if (m[1] === '' && m[2] !== ''){          // 后缀范围：bytes=-N
      const len = Math.min(+m[2] || 0, size);
      if (len <= 0){                          // bytes=-0 不可满足，不能生成 start>end 的非法流式区间
        res.writeHead(416, { 'Content-Range': 'bytes */' + size, 'X-Content-Type-Options': 'nosniff' });
        return res.end();
      }
      s = size - len; e = size - 1; partial = true;
    } else if (m[1] !== ''){
      const from = +m[1];
      if (from >= size){
        res.writeHead(416, { 'Content-Range': 'bytes */' + size, 'X-Content-Type-Options': 'nosniff' });
        return res.end();
      }
      s = from;
      e = m[2] === '' ? size - 1 : Math.min(+m[2], size - 1);
      if (s > e){                               // 非法区间
        res.writeHead(416, { 'Content-Range': 'bytes */' + size, 'X-Content-Type-Options': 'nosniff' });
        return res.end();
      }
      partial = true;
    }
  }
  const h = {
    'X-Content-Type-Options': 'nosniff',
    'Content-Type': rec.mime || mimeOf(rec.name || id),
    'Accept-Ranges': 'bytes',
    'Content-Length': size ? e - s + 1 : 0,
    ETag:etag,
    'Last-Modified':st.mtime.toUTCString(),
    'Cache-Control':'private, no-cache',
  };
  if (/html|svg|xml|javascript/i.test(h['Content-Type'])) h['Content-Security-Policy'] = 'sandbox';
  if (download) h['Content-Disposition'] = "attachment; filename*=UTF-8''" + encodeURIComponent(nameHint || rec.name || id);
  if (partial) h['Content-Range'] = `bytes ${s}-${e}/${size}`;
  if (req.method === 'HEAD'){ res.writeHead(partial ? 206 : 200, h); return res.end(); }
  if (!size) { res.writeHead(partial ? 206 : 200, h); return res.end(); }
  // 文件在 stat 与打开之间可能被删除或移动：流错误必须就地销毁响应，绝不能让进程退出。
  let stream;
  try{ stream = fs.createReadStream(f, { start: s, end: e }); }
  catch(e){ return send(res, 404, { error: 'no content' }); }
  stream.once('error', () => { try{ res.destroy(); }catch(e2){} });
  res.writeHead(partial ? 206 : 200, h);
  return stream.pipe(res);
}

/* E110：文件内容被替换（上传覆盖/秒传/版本恢复/编辑/DAV PUT）后清理旧缩略图，避免继续展示上一版画面。 */
function dropThumbOnContentChange(id, rec){
  try{ fs.unlinkSync(path.join(BLOBS, safe(id) + '.thumb')); }catch(e){}
  if (rec){ delete rec.hasThumb; delete rec.thumbData; }
}

/* E30 下载快照响应：固定 ETag + 单区间 Range，适合断点续传客户端。 */
function serveDownloadPayload(req,res,job){
  if(job.status==='paused') return send(res,409,{error:'下载任务已暂停',code:'DOWNLOAD_PAUSED'});
  if(job.status==='cancelled'||job.status==='failed') return send(res,409,{error:'下载任务当前不可下载',code:'DOWNLOAD_NOT_READY'});
  const f=downloadPayloadPath(job.id);
  if(!fs.existsSync(f)) return send(res,410,{error:'下载快照已过期',code:'DOWNLOAD_PAYLOAD_MISSING'});
  const st=fs.statSync(f), size=st.size, etag='"sha256-'+String(job.sha256||'')+'"';
  if(!req.headers.range && etagHeaderMatches(req.headers['if-none-match'],etag,true)){
    res.writeHead(304,{ETag:etag,'Cache-Control':'private, no-cache'}); return res.end();
  }
  const rangeAllowed=!req.headers['if-range'] || req.headers['if-range']===etag || req.headers['if-range']===st.mtime.toUTCString();
  const range=rangeAllowed?String(req.headers.range||'').trim():'';
  let start=0,end=Math.max(0,size-1),partial=false;
  if(range){
    const m=/^bytes=(\d*)-(\d*)$/.exec(range);
    if(!m || !size){ res.writeHead(416,{'Content-Range':'bytes */'+size,'Accept-Ranges':'bytes',ETag:etag}); return res.end(); }
    if(m[1]==='' && m[2]!==''){
      const len=Math.min(Number(m[2])||0,size); if(len<=0){res.writeHead(416,{'Content-Range':'bytes */'+size});return res.end();}
      start=size-len; end=size-1; partial=true;
    }else if(m[1]!==''){
      start=Number(m[1]); end=m[2]===''?size-1:Math.min(Number(m[2]),size-1);
      if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||start>=size||start>end){res.writeHead(416,{'Content-Range':'bytes */'+size,'Accept-Ranges':'bytes',ETag:etag});return res.end();}
      partial=true;
    }else{res.writeHead(416,{'Content-Range':'bytes */'+size,'Accept-Ranges':'bytes',ETag:etag});return res.end();}
  }
  const ackToken=crypto.randomBytes(18).toString('base64url');
  const headers={'Content-Type':job.contentType||'application/octet-stream','Content-Length':size?end-start+1:0,'Accept-Ranges':'bytes',ETag:etag,
    'Last-Modified':st.mtime.toUTCString(),'Cache-Control':'private, no-cache','X-Content-Type-Options':'nosniff',
    'Content-Disposition':"attachment; filename*=UTF-8''"+encodeURIComponent(job.fileName||'download'),
    'X-Download-Ack-Token':ackToken};
  if(partial) headers['Content-Range']=`bytes ${start}-${end}/${size}`;
  if(req.method==='HEAD'){res.writeHead(partial?206:200,headers);return res.end();}
  if(!Array.isArray(job.pendingRanges)) job.pendingRanges=[];
  job.pendingRanges=job.pendingRanges.filter(x=>Number(x.expires)>Date.now());
  job.pendingRanges.push({token:ackToken,start,end,expires:Date.now()+30*60*1000});
  let active=activeDownloadResponses.get(job.id); if(!active){active=new Set();activeDownloadResponses.set(job.id,active);}
  active.add(res); job.status='downloading'; job.updated=Date.now();
  try{saveDownloadJobs();}catch(e){}
  const tracked=()=>downloadJobs.get(job.id)===job;
  let finished=false, stream=null;
  const detach=()=>{
    const set=activeDownloadResponses.get(job.id); if(set){set.delete(res);if(!set.size)activeDownloadResponses.delete(job.id);}
    if(!finished){ if(stream) stream.destroy(); job.pendingRanges=(job.pendingRanges||[]).filter(x=>x.token!==ackToken); }
    if(!tracked()) return;  // E115：已被整库导入/删除/过期移除的任务，旧响应回调不得修改状态或重建清单
    if(job.status==='downloading' && !activeDownloadResponses.has(job.id)){job.status='ready';job.updated=Date.now();}
    try{saveDownloadJobs();}catch(e){}
  };
  res.once('finish',()=>{
    finished=true;
    if(tracked()){
      const set=activeDownloadResponses.get(job.id);
      if(job.status==='downloading' && (!set || set.size<=1)) job.status='ready';
      job.updated=Date.now();
      try{saveDownloadJobs();}catch(e){console.warn('! 下载任务状态落盘失败：'+String(e.message||e));}
    }
    detach();
  });
  res.once('close',detach);
  res.writeHead(partial?206:200,headers);
  if(!size) return res.end();
  stream=fs.createReadStream(f,{start,end});
  stream.once('error',()=>{try{res.destroy();}catch(e){}});
  stream.pipe(res);
}

/* ── 上传分片合并 ─────────────────────────────────────── */
/* 分片上传会话防泄漏：10 分钟无进展即回收（分片临时文件由 sweep 负责删除） */
setInterval(() => {
  const now = Date.now();
  for (const [id, meta] of uploads){
    if (now - (meta.touched || meta.created || 0) > 10 * 60 * 1000) uploads.delete(id);
  }
}, 5 * 60 * 1000).unref();
function getUploadMeta(id, ownerId='admin'){
  // E36：进程内 Map 只能作缓存，不能作为权威状态。同一上传会话可能由另一个
  // Node 进程刚刚更新 manifest；在共享 db-write.lock 内必须每次读取最新磁盘版本。
  let meta;
  try{ meta = JSON.parse(fs.readFileSync(path.join(TMP, id + '.upload.json'), 'utf8')); }
  catch (e){ uploads.delete(id); return null; }
  if (meta && String(meta.ownerId || 'admin') !== String(ownerId || 'admin')) return null;
  const ttlMs = meta && meta.completed ? 24 * 60 * 60 * 1000 : 10 * 60 * 1000;
  if (!meta || !Number.isInteger(meta.parts) || meta.parts < 1 || meta.parts > 10000 ||
      !Number.isSafeInteger(meta.size) || meta.size < 0 || Date.now() - (meta.touched || meta.created || 0) > ttlMs){
    uploads.delete(id);
    try{ fs.unlinkSync(path.join(TMP, id + '.upload.json')); }catch(e){}
    return null;
  }
  uploads.set(id, meta);
  return meta;
}
function saveUploadMeta(id, meta){
  const file = path.join(TMP, id + '.upload.json');
  atomicWriteFileSync(file, JSON.stringify(meta), 0o600);
}
/* E119：上传合并成功后保留“已完成回执”，仅供同一上传的 complete 幂等重试确认；
   过期/取消后的旧会话不得再凭目标文件已有旧内容返回 recovered 200。 */
function markUploadCompleted(id, meta, rec, size, actualHash){
  try{
    meta.completed = true;
    meta.committedRevision = Number(rec && rec._rev || 0);
    meta.committedSize = size;
    meta.committedHash = actualHash;
    meta.touched = Date.now();
    saveUploadMeta(id, meta);
    uploads.set(id, meta);
  }catch(e){
    console.warn('! 上传完成回执落盘失败：'+String(e && e.message || e));
    uploads.delete(id);
    try{ fs.unlinkSync(path.join(TMP, id + '.upload.json')); }catch(e2){}
  }
}
function uploadPartExpected(meta, n){
  const ps = Number(meta && meta.partSize);
  if (!Number.isInteger(ps) || ps < 1) return -1;
  if (n < meta.parts - 1) return ps;
  return Math.max(0, meta.size - ps * (meta.parts - 1));
}
async function hashFile(abs){
  const h = crypto.createHash('sha256');
  for await (const chunk of fs.createReadStream(abs)) h.update(chunk);
  return h.digest('hex');
}
async function mergeParts(id, meta, ownerId='admin'){
  const final = path.join(BLOBS, id);
  if (!meta) throw Object.assign(new Error('upload session expired; restart upload'), { code: 410 });
  const tmpOut = final + '.tmp';
  const fd = fs.openSync(tmpOut, 'w');
  let size = 0;
  const totalHash = crypto.createHash('sha256');
  try{
    // 必须按 manifest 指定的 0..N-1 分片合并；缺片、乱序、额外分片及被篡改的分片均不能被静默接受。
    for (let i = 0; i < meta.parts; i++){
      const part = path.join(TMP, `${id}.part.${i}`);
      if (!fs.existsSync(part)) throw Object.assign(new Error(`missing upload part ${i}`), { code: 400 });
      const expectedPartHash = meta.partHashes && meta.partHashes[String(i)];
      if (!expectedPartHash || await hashFile(part) !== expectedPartHash) throw Object.assign(new Error(`upload part ${i} integrity check failed`), { code:400 });
      for await (const chunk of fs.createReadStream(part)){
        totalHash.update(chunk);
        size += chunk.length;
        if (size > MAX_FILE || size > meta.size) throw Object.assign(new Error('upload size exceeded'), { code: 413 });
        let off = 0;
        while (off < chunk.length) off += fs.writeSync(fd, chunk, off, chunk.length - off);
      }
    }
  }catch (e){
    try{ fs.closeSync(fd); }catch (e2){}
    try{ fs.unlinkSync(tmpOut); }catch (e2){}
    throw e;
  }
  try{fs.fsyncSync(fd);}catch(e){}
  fs.closeSync(fd);
  if (size !== meta.size){
    try{ fs.unlinkSync(tmpOut); }catch(e){}
    throw Object.assign(new Error(`upload size mismatch: expected ${meta.size}, got ${size}`), { code: 400 });
  }
  const actualHash = totalHash.digest('hex');
  if (/^[0-9a-f]{64}$/i.test(String(meta.fingerprint || '')) && actualHash !== meta.fingerprint.toLowerCase()){
    try{ fs.unlinkSync(tmpOut); }catch(e){}
    throw Object.assign(new Error('upload fingerprint verification failed'), { code:400 });
  }
  const rec = db.items[id];
  const sameCurrent = !!(meta.fingerprint && /^[0-9a-f]{64}$/i.test(meta.fingerprint) && hashLookup(ownerId, meta.fingerprint) === id);
  const snapshotBytes = VERSION_MAX && rec && rec.hasContent && !sameCurrent && fs.existsSync(final) ? (fs.statSync(final).size || 0) : 0;
  if (used(id, ownerId) + size + snapshotBytes > quotaFor(ownerId)){
    try{ fs.unlinkSync(tmpOut); }catch(e){}
    throw Object.assign(new Error('quota exceeded'), { code: 413 });
  }
  const previousRec=JSON.parse(JSON.stringify(rec||{})), previousRev=db.rev, previousSpaceRev={...(db.spaceRev||{})};
  let pendingPath=null, blobCommitted=false, metadataCommitted=false;
  try{
    if(snapshotBytes)await snapshotCurrent(id,rec);
    rec.hasContent=true; rec.size=size; rec.modified=new Date().toISOString();
    rec._rev=bumpRevision(ownerId);
    if(meta.mime&&!rec.mime)rec.mime=meta.mime;
    const nonce=crypto.randomBytes(12).toString('hex');
    const pendingName=`db.json.pending-${nonce}`; pendingPath=path.join(DIR,pendingName);
    atomicWriteFileSync(pendingPath,JSON.stringify(db),0o600);
    atomicWriteFileSync(DB_TXN_FILE,JSON.stringify({version:1,id,ownerId,size,sha256:actualHash,pending:pendingName,created:Date.now()}),0o600);
    fs.renameSync(tmpOut,final); blobCommitted=true; fsyncDirectorySync(BLOBS);
    fs.renameSync(pendingPath,DBF); metadataCommitted=true; fsyncDirectorySync(DIR); dbDiskSignature=dbFileSignature();
    try{fs.unlinkSync(DB_TXN_FILE);}catch(e){} fsyncDirectorySync(DIR);
  }catch(e){
    // Once the new blob is visible, never roll back metadata in memory or erase the recovery journal.
    // Prefer completing the pending DB rename immediately; otherwise fail closed until restart recovery.
    if(blobCommitted && !metadataCommitted){
      try{
        if(pendingPath && fs.existsSync(pendingPath) && fs.existsSync(final) && fs.statSync(final).size===size && hashFileSync(final)===actualHash){
          fs.renameSync(pendingPath,DBF); metadataCommitted=true; dbDiskSignature=dbFileSignature(); fsyncDirectorySync(DIR);
          try{fs.unlinkSync(DB_TXN_FILE);}catch(e2){}
        }
      }catch(e2){}
      if(!metadataCommitted){databaseRecoveryRequired=true;throw Object.assign(new Error('文件内容已提交，但数据库提交需要恢复；服务已暂停写入，请重启以自动恢复'),{code:500});}
    }
    if(!blobCommitted){
      for(const k of Object.keys(rec||{}))delete rec[k]; Object.assign(rec,previousRec);
      db.rev=previousRev; db.spaceRev=previousSpaceRev;
      try{fs.unlinkSync(tmpOut);}catch(e2){}
      if(pendingPath)try{fs.unlinkSync(pendingPath);}catch(e2){}
      try{fs.unlinkSync(DB_TXN_FILE);}catch(e2){}
    }
    if(metadataCommitted){
      dropThumbOnContentChange(id, rec);
      for(let i=0;i<meta.parts;i++)try{fs.unlinkSync(path.join(TMP,`${id}.part.${i}`));}catch(e2){}
      markUploadCompleted(id, meta, rec, size, actualHash);
      return size;
    }
    throw Object.assign(new Error('upload commit failed: '+String(e.message||e)),{code:500});
  }
  dropThumbOnContentChange(id, rec);
  for (let i = 0; i < meta.parts; i++){ try{ fs.unlinkSync(path.join(TMP, `${id}.part.${i}`)); }catch(e){} }
  markUploadCompleted(id, meta, rec, size, actualHash);
  return size;
}

/* ── E47 搜索 4.0：按 owner 隔离的持久化文本索引 ───────── */
/* 索引是派生数据：不存文件名/路径，仅缓存可检索正文与内容版本签名；
   名称/路径每次实时从 db 计算，因此重命名立即可搜且不会跨租户泄漏。 */
const SEARCH_INDEX_VERSION = 1;
const searchIndexCache = { file:'', sig:'', data:null };
const searchIndexInflight = new Map();
let searchIndexLastCorrupt = false;
function searchIndexFile(ownerId){
  const key = crypto.createHash('sha256').update('search-index\n' + String(ownerId || 'admin')).digest('hex').slice(0, 24);
  return path.join(SEARCH_INDEX_DIR, key + '.json');
}
function emptySearchIndex(){ return { version:SEARCH_INDEX_VERSION, updatedAt:null, docs:{} }; }
function searchIndexEntrySig(it){ return String(it._rev != null ? it._rev : (it.modified || '')) + ':' + Number(it.size || 0) + ':' + String(it.mime || '').slice(0, 128); }
function isSearchableText(it){
  if (!it || it.kind === 'folder' || !it.hasContent) return false;
  return it.kind === 'text' || /(text|json|xml|javascript|csv|markdown)/i.test(it.mime || '') ||
    /\.(txt|md|markdown|csv|json|js|ts|jsx|tsx|css|html|xml|svg|ya?ml|log|ini|sql|py|java|c|cc|cpp|go|rs|sh|vue|php|rb|toml|conf)$/i.test(it.name || '');
}
function decodeSearchText(buf){
  if (!buf || !buf.length) return '';
  let text = buf.toString('utf8');
  if (text.includes('\uFFFD') && buf.length > 0){
    const t16 = buf.toString('utf16le');
    if (!t16.includes('\uFFFD')) text = t16;
  }
  return text;
}
function readSearchTextFile(abs){
  let st;
  try{ st = fs.statSync(abs); }catch(e){ return null; }
  if (!st.isFile()) return null;
  const n = Math.min(st.size, SEARCH_INDEX_MAX);
  if (!n) return { text:'', truncated:false };
  const buf = Buffer.alloc(n);
  const fd = fs.openSync(abs, 'r');
  try{ fs.readSync(fd, buf, 0, n, 0); }finally{ try{ fs.closeSync(fd); }catch(e){} }
  const text = decodeSearchText(buf);
  // 扩展名/MIME 可能误标；NUL、替换符与控制字符共同拦截二进制。
  if (text.includes('\u0000')) return null;
  let replacement = 0, control = 0;
  for (let i = 0; i < text.length; i++){
    const c = text.charCodeAt(i);
    if (c === 0xFFFD) replacement++;
    else if (c < 9 || (c > 13 && c < 32)) control++;
  }
  if (replacement > Math.max(2, text.length * 0.01) || control > buf.length * 0.02) return null;
  return { text, truncated: st.size > SEARCH_INDEX_MAX };
}
function loadSearchIndex(ownerId){
  const file = searchIndexFile(ownerId);
  let st;
  try{ st = fs.statSync(file); }
  catch(e){
    if (searchIndexCache.file === file) searchIndexCache.sig = 'missing';
    return emptySearchIndex();
  }
  const sig = `${st.dev}:${st.ino}:${st.size}:${st.mtimeMs}`;
  if (searchIndexCache.file === file && searchIndexCache.sig === sig && searchIndexCache.data) return searchIndexCache.data;
  try{
    const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
    if (!raw || raw.version !== SEARCH_INDEX_VERSION || !raw.docs || typeof raw.docs !== 'object' || Array.isArray(raw.docs)) throw new Error('bad index schema');
    const data = { version:SEARCH_INDEX_VERSION, updatedAt:raw.updatedAt || null, docs:raw.docs };
    searchIndexCache.file = file; searchIndexCache.sig = sig; searchIndexCache.data = data;
    return data;
  }catch(e){
    // 索引损坏不能影响搜索可用性：丢弃内存视图并由 sync 全量重建（原子覆盖）。
    searchIndexLastCorrupt = true;
    searchIndexCache.file = file; searchIndexCache.sig = sig; searchIndexCache.data = null;
    return emptySearchIndex();
  }
}
function persistSearchIndex(ownerId, idx){
  const file = searchIndexFile(ownerId);
  fs.mkdirSync(SEARCH_INDEX_DIR, { recursive:true });
  idx.version = SEARCH_INDEX_VERSION;
  idx.updatedAt = new Date().toISOString();
  atomicWriteFileSync(file, JSON.stringify(idx), 0o600);
  try{
    const st = fs.statSync(file);
    searchIndexCache.file = file; searchIndexCache.sig = `${st.dev}:${st.ino}:${st.size}:${st.mtimeMs}`; searchIndexCache.data = idx;
  }catch(e){ searchIndexCache.file = ''; searchIndexCache.data = null; }
}
function doSyncSearchIndex(ownerId, force){
  searchIndexLastCorrupt = false;
  const idx = loadSearchIndex(ownerId);
  const recovered = searchIndexLastCorrupt;
  const items = Object.values(db.items).filter(it => itemOwnedBy(it, ownerId));
  const live = new Set(items.map(it => it.id));
  let changed = recovered || !fs.existsSync(searchIndexFile(ownerId));
  let pruned = 0, scanned = 0, reused = 0;
  for (const id of Object.keys(idx.docs)){
    if (!live.has(id)){ delete idx.docs[id]; pruned++; changed = true; }
  }
  for (const it of items){
    /* E123：隔离文件不进入全文索引，已存在的索引条目立即清理 */
    if (it.quarantine || !isSearchableText(it)){
      if (idx.docs[it.id]){ delete idx.docs[it.id]; pruned++; changed = true; }
      continue;
    }
    const sig = searchIndexEntrySig(it);
    const prev = idx.docs[it.id];
    if (!force && prev && prev.sig === sig && typeof prev.text === 'string'){ reused++; continue; }
    const abs = path.join(BLOBS, safe(it.id));
    const read = readSearchTextFile(abs);
    if (!read){
      if (idx.docs[it.id]){ delete idx.docs[it.id]; pruned++; changed = true; }
      continue;
    }
    idx.docs[it.id] = { sig, size: Number(it.size || 0), bytes: Buffer.byteLength(read.text), truncated: !!read.truncated, text: read.text };
    scanned++; changed = true;
  }
  if (changed) persistSearchIndex(ownerId, idx);
  return { index:idx, stats:{ scanned, reused, pruned, recovered, changed } };
}
async function syncSearchIndex(ownerId, opts={}){
  const key = String(ownerId || 'admin');
  const prev = searchIndexInflight.get(key) || Promise.resolve();
  const run = prev.catch(() => {}).then(() => doSyncSearchIndex(key, !!opts.force));
  searchIndexInflight.set(key, run);
  try{ return await run; }
  finally{ if (searchIndexInflight.get(key) === run) searchIndexInflight.delete(key); }
}
function searchIndexSummary(ownerId, idx){
  const data = idx || loadSearchIndex(ownerId);
  let docs = 0, indexedBytes = 0, truncatedDocs = 0;
  for (const e of Object.values(data.docs || {})){
    docs++; indexedBytes += Number(e.bytes) || Buffer.byteLength(String(e.text || '')); if (e.truncated) truncatedDocs++;
  }
  let indexBytes = 0;
  try{ indexBytes = fs.statSync(searchIndexFile(ownerId)).size; }catch(e){}
  return { version:SEARCH_INDEX_VERSION, docs, indexedBytes, truncatedDocs, indexBytes, limitBytes:SEARCH_INDEX_MAX, updatedAt:data.updatedAt || null };
}
function computeSnippetRanges(snippet, terms){
  const raw = String(snippet || ''), low = raw.toLocaleLowerCase();
  const spans = [];
  for (const term of (terms || [])){
    const t = String(term || '').toLocaleLowerCase();
    if (!t) continue;
    let from = 0;
    while (spans.length < 80){
      const at = low.indexOf(t, from);
      if (at < 0) break;
      spans.push([at, at + t.length]);
      from = at + t.length;
    }
  }
  spans.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  const merged = [];
  for (const span of spans){
    const last = merged[merged.length - 1];
    if (last && span[0] <= last[1]) last[1] = Math.max(last[1], span[1]);
    else merged.push(span.slice());
  }
  return merged;
}

/* ── E67 可观测性：请求追踪号与最近错误环形缓冲 ───────── */
const recentErrors = [];
function pushRecentError(info){
  try{
    recentErrors.unshift({ at:new Date().toISOString(), ...info });
    if (recentErrors.length > 40) recentErrors.length = 40;
  }catch(_){}
}
function collectDiagnostics(){
  const broken = [], missingBlobs = [], sizeMismatch = [];
  let itemCount = 0, fileCount = 0, contentCount = 0, blobBytes = 0, corruptCount = 0, versionCount = 0;
  try{
    const entries = fs.existsSync(BLOBS) ? fs.readdirSync(BLOBS) : [];
    const known = new Set(Object.keys(db.items || {}));
    for (const it of Object.values(db.items || {})){
      itemCount++;
      if (it.kind !== 'folder') fileCount++;
      if (Array.isArray(it.versions)) versionCount += it.versions.length;
      if (it.quarantine) corruptCount++;
      if (it.trashed || it.kind === 'folder' || !it.hasContent) continue;
      contentCount++;
      const abs = path.join(BLOBS, safe(it.id));
      let st = null; try{ st = fs.statSync(abs); }catch(e){}
      if (!st || !st.isFile()){
        const row = { id:it.id, name:it.name, ownerId:it.ownerId || 'admin', size:Number(it.size || 0), actual:null, reason:'missing-blob' };
        missingBlobs.push(row); broken.push(row); continue;
      }
      blobBytes += st.size;
      if (Number(it.size >= 0 ? it.size : st.size) !== st.size){
        const row = { id:it.id, name:it.name, ownerId:it.ownerId || 'admin', size:Number(it.size || 0), actual:st.size, reason:'size-mismatch' };
        sizeMismatch.push(row); broken.push(row);
      }
    }
    let orphanBlobs = 0;
    for (const n of entries){
      const base = String(n).replace(/\.(thumb|corrupt-.+)$/, '');
      if (!known.has(base) && !n.includes('.corrupt-')) orphanBlobs++;
    }
    var blobDirCount = entries.length;
    var orphanCount = orphanBlobs;
  }catch(e){ var blobDirCount = 0, orphanCount = 0; }
  let uploadCount = 0, staleUploads = 0, tmpFiles = 0;
  try{
    const now = Date.now();
    for (const n of (fs.existsSync(TMP) ? fs.readdirSync(TMP) : [])){
      tmpFiles++;
      if (!n.endsWith('.upload.json')) continue;
      uploadCount++;
      try{ const meta = JSON.parse(fs.readFileSync(path.join(TMP, n), 'utf8')); if (!meta.touched || now - Number(meta.touched) > 30 * 60 * 1000) staleUploads++; }catch(_){ staleUploads++; }
    }
  }catch(e){}
  const disk = hostDiskStats();
  let dbStat = null; try{ dbStat = fs.statSync(DBF); }catch(e){}
  const dbOk = !!(dbStat && dbStat.isFile());
  const checks = [
    { id:'database', label:'数据库', status: dbOk ? 'ok' : 'fail', detail: dbOk ? `可读 · ${dbStat.size} B` : 'db.json 不存在或不可读' },
    { id:'integrity', label:'文件完整性', status: broken.length ? 'fail' : 'ok', detail: broken.length ? `${broken.length} 项异常（缺失 ${missingBlobs.length} · 大小不符 ${sizeMismatch.length}）` : `已核对 ${contentCount} 个有内容文件` },
    { id:'orphans', label:'孤立内容', status: orphanCount ? 'warn' : 'ok', detail: orphanCount ? `${orphanCount} 个未登记文件` : '无孤立内容块' },
    { id:'uploads', label:'上传临时文件', status: staleUploads ? 'warn' : 'ok', detail: `${uploadCount} 个断点会话${staleUploads ? ' · ' + staleUploads + ' 个已超 30 分钟' : ''}` },
    { id:'disk', label:'磁盘空间', status: disk ? (disk.freeBytes > 128 * 1024 * 1024 ? 'ok' : 'warn') : 'warn', detail: disk ? `可用 ${(disk.freeBytes / 1024 / 1024).toFixed(1)} MB / 共 ${(disk.totalBytes / 1024 / 1024).toFixed(0)} MB` : '无法读取磁盘信息' },
    { id:'errors', label:'近期错误', status: recentErrors.length ? 'warn' : 'ok', detail: recentErrors.length ? `最近记录 ${recentErrors.length} 条失败请求` : '近期无失败请求' },
  ];
  const mem = process.memoryUsage();
  return {
    ok: checks.every(c => c.status !== 'fail'),
    at: new Date().toISOString(), version: 8, uptime: Math.round(process.uptime()),
    node: process.version, pid: process.pid,
    memory: { rss: mem.rss, heapUsed: mem.heapUsed },
    data: { dbBytes: dbStat ? dbStat.size : 0, itemCount, fileCount, contentCount, versionCount, corruptCount, blobDirCount, blobBytes, orphanBlobs: orphanCount },
    uploads: { active: uploadCount, stale: staleUploads, tmpFiles },
    disk: disk && { ...disk, freeMB: +(disk.freeBytes / 1048576).toFixed(1), totalMB: +(disk.totalBytes / 1048576).toFixed(0) },
    checks, broken, missingBlobs, sizeMismatch,
    recentErrors: recentErrors.slice(0, 20),
    features: { shareEdit:true, notifications:true, diagnostics:true, quarantine:true },
  };
}

/* ── E74 文档协同房间（内存在线状态） ─────────────────── */
const collabRooms = new Map();
const COLLAB_TTL = 12000;
function collabRoomKey(ownerId, id){ return String(ownerId || 'admin') + ':' + String(id); }
function collabRoom(ownerId, id){
  const key = collabRoomKey(ownerId, id);
  let room = collabRooms.get(key);
  if (!room){ room = { participants:new Map() }; collabRooms.set(key, room); }
  return room;
}
function collabPrune(room){
  const now = Date.now();
  if (!room || !room.participants) return room;
  for (const [cid, p] of room.participants){
    if (!p || now - Number(p.lastSeen || 0) > COLLAB_TTL) room.participants.delete(cid);
  }
  return room;
}
function collabColor(seed){
  const palette = ['#b4472e', '#3f7258', '#b0822e', '#465a8a', '#7a4a6b', '#3d7a82', '#8a5a36', '#6b6b5a'];
  let h = 0; for (const ch of String(seed || '')) h = (h * 31 + ch.codePointAt(0)) >>> 0;
  return palette[h % palette.length];
}
function collabPub(p){
  return { clientId:p.clientId, name:p.name, role:p.role, color:p.color, line:p.line, col:p.col, joinedAt:p.joinedAt, lastSeen:p.lastSeen };
}
const collabCleanupTimer = setInterval(() => { for (const [k, room] of collabRooms){ collabPrune(room); if (!room.participants.size) collabRooms.delete(k); } }, 30000);
if (collabCleanupTimer.unref) collabCleanupTimer.unref();

/* ── E79-A 通行密钥 Passkey / WebAuthn（零依赖：内置 crypto + 最小 CBOR 解码） ── */
const E79_PK_CHALLENGES = new Map();
const E79_PK_MAX_PER_OWNER = 10;
const E79_PK_TTL = 5 * 60 * 1000;
function e79PkErr(message, code, status){ const e = new Error(message); e.code = code || 'PASSKEY_ERROR'; e.statusCode = status || 400; return e; }
function e79PkB64u(buf){ return Buffer.from(buf).toString('base64url'); }
function e79PkB64uDec(s){
  const str = String(s == null ? '' : s).trim();
  if (!str || !/^[A-Za-z0-9_-]+={0,2}$/.test(str)) throw e79PkErr('凭据编码无效', 'PASSKEY_BAD_ENCODING', 400);
  let buf; try{ buf = Buffer.from(str, 'base64url'); }catch(_){ throw e79PkErr('凭据编码无效', 'PASSKEY_BAD_ENCODING', 400); }
  if (!buf.length) throw e79PkErr('凭据内容为空', 'PASSKEY_BAD_ENCODING', 400);
  return buf;
}
function e79PkRely(req){
  const host = String(req.headers['x-forwarded-host'] || req.headers.host || '').split(',')[0].trim().toLowerCase();
  const proto = String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim().toLowerCase() || (req.socket.encrypted ? 'https' : 'http');
  let hostname = host;
  if (hostname.startsWith('[')) hostname = hostname.replace(/^\[|\](:\d+)?$/g, '');
  else hostname = hostname.replace(/:\d+$/, '');
  const configuredRp = String(CFG.webauthnRpId || '').trim().toLowerCase();
  const rpId = configuredRp || String(hostname || 'localhost').trim().toLowerCase();
  const allowed = Array.isArray(CFG.webauthnOrigins) ? CFG.webauthnOrigins.map(x => String(x || '').trim().replace(/\/+$/, '').toLowerCase()).filter(Boolean) : [];
  // E98：配置了来源白名单时只信任白名单，不再并入 Host / X-Forwarded-Host 推导的来源，避免伪造请求头绕过。
  const defOrigin = (proto || 'http') + '://' + (host || rpId);
  return { rpId, origins: allowed.length ? Array.from(new Set(allowed)) : [defOrigin] };
}
function e79PkCheckOrigin(origin, rely){
  const o = String(origin || '').trim().replace(/\/+$/, '').toLowerCase();
  if (!rely.origins.includes(o)) return false;
  let oh = ''; try{ oh = new URL(o).hostname.toLowerCase(); }catch(_){ return false; }
  return oh === rely.rpId || oh.endsWith('.' + rely.rpId);
}
function e79PkIssueChallenge(kind, ownerId, rely){
  const now = Date.now();
  for (const [k, v] of E79_PK_CHALLENGES) if (!v || v.expiresAt <= now) E79_PK_CHALLENGES.delete(k);
  while (E79_PK_CHALLENGES.size >= 300){ const first = E79_PK_CHALLENGES.keys().next().value; E79_PK_CHALLENGES.delete(first); }
  const ch = crypto.randomBytes(32).toString('base64url');
  E79_PK_CHALLENGES.set(ch, { kind, ownerId: ownerId || null, rpId: rely.rpId, origins: rely.origins, expiresAt: now + E79_PK_TTL });
  return ch;
}
function e79PkTakeChallenge(ch){
  const key = String(ch || '');
  const rec = E79_PK_CHALLENGES.get(key) || null;
  if (rec) E79_PK_CHALLENGES.delete(key);
  if (!rec || rec.expiresAt <= Date.now()) throw e79PkErr('通行密钥验证已过期，请重试', 'PASSKEY_CHALLENGE', 400);
  return rec;
}
function e79PkCborDecode(buf, start, depth){
  const b = Buffer.isBuffer(buf) ? buf : Buffer.from(buf || []);
  let off = Number.isFinite(start) ? start : 0;
  depth = depth || 0;
  if (depth > 16) throw e79PkErr('CBOR 嵌套过深', 'PASSKEY_BAD_ATTESTATION', 400);
  if (off >= b.length) throw e79PkErr('CBOR 数据不完整', 'PASSKEY_BAD_ATTESTATION', 400);
  const ib = b[off++], major = ib >> 5, ai = ib & 31;
  const need = n => { if (n < 0 || off + n > b.length) throw e79PkErr('CBOR 数据不完整', 'PASSKEY_BAD_ATTESTATION', 400); };
  let n = 0;
  if (ai < 24) n = ai;
  else if (ai === 24){ need(1); n = b[off++]; }
  else if (ai === 25){ need(2); n = b.readUInt16BE(off); off += 2; }
  else if (ai === 26){ need(4); n = b.readUInt32BE(off); off += 4; }
  else if (ai === 27){ need(8); const hi = b.readUInt32BE(off), lo = b.readUInt32BE(off + 4); off += 8; if (hi > 0x1fffff) throw e79PkErr('CBOR 数值过大', 'PASSKEY_BAD_ATTESTATION', 400); n = hi * 4294967296 + lo; }
  else if (ai === 31) throw e79PkErr('不支持不定长 CBOR', 'PASSKEY_BAD_ATTESTATION', 400);
  else throw e79PkErr('CBOR 编码无效', 'PASSKEY_BAD_ATTESTATION', 400);
  if (major === 0) return { value:n, offset:off };
  if (major === 1) return { value:-1 - n, offset:off };
  if (major === 2){ need(n); const v = Buffer.from(b.subarray(off, off + n)); off += n; return { value:v, offset:off }; }
  if (major === 3){ need(n); const v = b.subarray(off, off + n).toString('utf8'); off += n; return { value:v, offset:off }; }
  if (major === 4){
    if (n > 4096) throw e79PkErr('CBOR 数组过大', 'PASSKEY_BAD_ATTESTATION', 400);
    const arr = [];
    for (let i = 0; i < n; i++){ const r = e79PkCborDecode(b, off, depth + 1); arr.push(r.value); off = r.offset; }
    return { value:arr, offset:off };
  }
  if (major === 5){
    if (n > 4096) throw e79PkErr('CBOR 映射过大', 'PASSKEY_BAD_ATTESTATION', 400);
    const map = new Map();
    for (let i = 0; i < n; i++){
      const k = e79PkCborDecode(b, off, depth + 1); off = k.offset;
      const v = e79PkCborDecode(b, off, depth + 1); off = v.offset;
      map.set(k.value, v.value);
    }
    return { value:map, offset:off };
  }
  if (major === 6){ const r = e79PkCborDecode(b, off, depth + 1); return { value:r.value, offset:r.offset }; }
  if (major === 7){
    if (ai === 20) return { value:false, offset:off };
    if (ai === 21) return { value:true, offset:off };
    if (ai === 22) return { value:null, offset:off };
    if (ai === 23) return { value:undefined, offset:off };
    if (ai === 25){ need(2); off += 2; return { value:0, offset:off }; }
    if (ai === 26){ need(4); off += 4; return { value:0, offset:off }; }
    if (ai === 27){ need(8); off += 8; return { value:0, offset:off }; }
    return { value:n, offset:off };
  }
  throw e79PkErr('CBOR 主类型无效', 'PASSKEY_BAD_ATTESTATION', 400);
}
function e79PkAuthData(authData){
  if (!Buffer.isBuffer(authData) || authData.length < 37) throw e79PkErr('认证数据无效', 'PASSKEY_BAD_AUTH_DATA', 400);
  const rpIdHash = authData.subarray(0, 32), flags = authData[32], signCount = authData.readUInt32BE(33);
  let off = 37, credentialId = null, coseKey = null;
  if (flags & 0x40){
    if (authData.length < off + 18) throw e79PkErr('认证数据缺少凭据公钥', 'PASSKEY_BAD_AUTH_DATA', 400);
    off += 16; // AAGUID
    const len = authData.readUInt16BE(off); off += 2;
    if (len < 16 || len > 1023 || off + len > authData.length) throw e79PkErr('凭据 ID 长度无效', 'PASSKEY_BAD_AUTH_DATA', 400);
    credentialId = Buffer.from(authData.subarray(off, off + len)); off += len;
    const rest = e79PkCborDecode(authData, off, 0);
    if (!(rest.value instanceof Map)) throw e79PkErr('凭据公钥格式无效', 'PASSKEY_BAD_KEY', 400);
    coseKey = rest.value;
  }
  return { rpIdHash, flags, signCount, credentialId, coseKey };
}
function e79PkCoseToJwk(cose){
  if (!(cose instanceof Map)) throw e79PkErr('凭据公钥格式无效', 'PASSKEY_BAD_KEY', 400);
  const kty = Number(cose.get(1)), alg = Number(cose.get(3));
  if (kty === 2){
    if (Number(cose.get(-1)) !== 1) throw e79PkErr('仅支持 P-256 椭圆曲线通行密钥', 'PASSKEY_UNSUPPORTED_KEY', 400);
    const x = cose.get(-2), y = cose.get(-3);
    if (!Buffer.isBuffer(x) || !Buffer.isBuffer(y) || x.length !== 32 || y.length !== 32) throw e79PkErr('EC 公钥无效', 'PASSKEY_BAD_KEY', 400);
    if (alg && alg !== -7) throw e79PkErr('不支持的签名算法', 'PASSKEY_UNSUPPORTED_ALG', 400);
    return { alg:-7, jwk:{ kty:'EC', crv:'P-256', x:e79PkB64u(x), y:e79PkB64u(y), ext:true } };
  }
  if (kty === 3){
    const nn = cose.get(-1), ee = cose.get(-2);
    if (!Buffer.isBuffer(nn) || !Buffer.isBuffer(ee)) throw e79PkErr('RSA 公钥无效', 'PASSKEY_BAD_KEY', 400);
    if (alg && alg !== -257) throw e79PkErr('不支持的签名算法', 'PASSKEY_UNSUPPORTED_ALG', 400);
    return { alg:-257, jwk:{ kty:'RSA', n:e79PkB64u(nn), e:e79PkB64u(ee), ext:true } };
  }
  if (kty === 1){
    if (Number(cose.get(-1)) !== 6) throw e79PkErr('仅支持 Ed25519 曲线', 'PASSKEY_UNSUPPORTED_KEY', 400);
    const x = cose.get(-2);
    if (!Buffer.isBuffer(x) || x.length !== 32) throw e79PkErr('Ed25519 公钥无效', 'PASSKEY_BAD_KEY', 400);
    if (alg && alg !== -8) throw e79PkErr('不支持的签名算法', 'PASSKEY_UNSUPPORTED_ALG', 400);
    return { alg:-8, jwk:{ kty:'OKP', crv:'Ed25519', x:e79PkB64u(x), ext:true } };
  }
  throw e79PkErr('不支持的凭据公钥类型', 'PASSKEY_UNSUPPORTED_KEY', 400);
}
function e79PkVerifySig(alg, data, jwk, sig){
  let key; try{ key = crypto.createPublicKey({ key:jwk, format:'jwk' }); }catch(_){ return false; }
  try{
    if (alg === -7) return crypto.verify('sha256', data, { key, dsaEncoding:'der' }, sig);
    if (alg === -257) return crypto.verify('sha256', data, { key }, sig);
    if (alg === -8) return crypto.verify(null, data, { key }, sig);
  }catch(_){ return false; }
  return false;
}
function e79PkClientData(r, expectedType, rely){
  const cdBytes = e79PkB64uDec(r.clientDataJSON);
  let cd; try{ cd = JSON.parse(cdBytes.toString('utf8')); }catch(_){ throw e79PkErr('clientDataJSON 无效', 'PASSKEY_BAD_CLIENT_DATA', 400); }
  if (!cd || typeof cd !== 'object') throw e79PkErr('clientDataJSON 无效', 'PASSKEY_BAD_CLIENT_DATA', 400);
  if (cd.type !== expectedType) throw e79PkErr('通行密钥操作类型不匹配', 'PASSKEY_BAD_TYPE', 400);
  if (!e79PkCheckOrigin(cd.origin, rely)) throw e79PkErr('通行密钥来源校验失败', 'PASSKEY_BAD_ORIGIN', 400);
  return { cd, cdBytes, challenge:String(cd.challenge || '') };
}
function e79PkPublicView(pk){
  return { id:pk.id, name:pk.name || '通行密钥', createdAt:pk.createdAt || '', lastUsedAt:pk.lastUsedAt || null, transports:Array.isArray(pk.transports) ? pk.transports.slice(0, 4) : [], algorithm:Number(pk.alg) || -7 };
}
function e79PasskeysOfOwner(ownerId){
  if (!db.passkeys || typeof db.passkeys !== 'object') db.passkeys = {};
  return Object.values(db.passkeys).filter(pk => pk && String(pk.ownerId || 'admin') === String(ownerId));
}
function e79PkPrincipalForOwner(ownerId){
  const oid = String(ownerId || 'admin');
  if (oid === 'admin') return { id:'admin', user:normalizeEmail(CFG.adminEmail) || ADMIN_USER, role:'admin', account:null };
  const account = db.users && db.users[oid];
  if (!account || account.enabled === false) return null;
  return { id:account.id, user:account.email || account.username, role:account.role || 'viewer', account };
}
function e79PkSessionOwner(s){
  if (!s) return '';
  return String(s.userId || (s.role === 'admin' ? 'admin' : ''));
}
function e79PkCredentialPayload(r){
  r = r || {};
  const c = r.credential && typeof r.credential === 'object' ? r.credential : r;
  const resp = c.response && typeof c.response === 'object' ? c.response : c;
  const id = String(c.id || c.rawId || r.id || '').trim();
  const out = {
    id,
    type: String(c.type || r.type || 'public-key'),
    clientDataJSON: resp.clientDataJSON || c.clientDataJSON || r.clientDataJSON,
    attestationObject: resp.attestationObject || c.attestationObject || r.attestationObject,
    authenticatorData: resp.authenticatorData || c.authenticatorData || r.authenticatorData,
    signature: resp.signature || c.signature || r.signature,
    userHandle: resp.userHandle || c.userHandle || r.userHandle || '',
    transports: Array.isArray(c.transports) ? c.transports.filter(x => ['usb','nfc','ble','internal','hybrid'].includes(x)).slice(0, 4) : [],
  };
  return out;
}
/* ── E79-C 投递收集 2.0：配置、访客信息、份数上限与提交台账 ── */
function e79CollectText(raw, max){
  const s = String(raw == null ? '' : raw).replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '').trim();
  return [...s].slice(0, max).join('');
}
function e79DropMaxBytesCap(){ return Math.min(MAX_FILE, 64 * 1024 * 1024); }
function e79DropEffectiveMax(sh){
  const cap = e79DropMaxBytesCap(), n = Number(sh && sh.dropMaxBytes);
  return Number.isFinite(n) && n > 0 ? Math.max(1, Math.min(cap, Math.floor(n))) : cap;
}
function e79DropMaxFiles(sh){
  const n = Number(sh && sh.dropMaxFiles);
  return Number.isFinite(n) && n > 0 ? Math.max(1, Math.min(500, Math.floor(n))) : 0;
}
function e79DropActiveCount(sh){
  const list = Array.isArray(sh && sh.submissions) ? sh.submissions : [];
  return list.filter(s => s && !s.removedAt && s.itemId && db.items[s.itemId] && !db.items[s.itemId].trashed).length;
}
function e79DropClosedState(sh){
  if (sh && sh.dropClosed) return { closed:true, reason:'closed' };
  const dl = sh && sh.dropDeadline ? Date.parse(sh.dropDeadline) : NaN;
  if (Number.isFinite(dl) && dl <= Date.now()) return { closed:true, reason:'deadline' };
  return { closed:false, reason:null };
}
function e79DropParseDeadline(v){
  if (v === null || v === undefined || v === '') return null;
  const t = Date.parse(String(v));
  return Number.isFinite(t) ? new Date(t).toISOString() : undefined;
}
function e79DropApplyConfig(base, r){
  base = base && typeof base === 'object' ? base : {};
  const cap = e79DropMaxBytesCap();
  const curMaxBytes = Number(base.dropMaxBytes);
  const out = {
    dropTitle: String(base.dropTitle || '').slice(0, 80),
    dropInstructions: String(base.dropInstructions || '').slice(0, 500),
    dropGuestInfo: base.dropGuestInfo !== false,
    dropRequireGuestName: base.dropRequireGuestName === true,
    dropMaxFiles: Number.isFinite(Number(base.dropMaxFiles)) ? Math.max(0, Math.min(500, Math.floor(Number(base.dropMaxFiles)))) : 0,
    dropMaxBytes: Number.isFinite(curMaxBytes) && curMaxBytes > 0 ? Math.max(1, Math.min(cap, Math.floor(curMaxBytes))) : cap,
    dropDeadline: base.dropDeadline && Number.isFinite(Date.parse(base.dropDeadline)) ? new Date(Date.parse(base.dropDeadline)).toISOString() : null,
    dropClosed: base.dropClosed === true,
  };
  if (!r || typeof r !== 'object' || Array.isArray(r)) return out;
  const has = k => Object.prototype.hasOwnProperty.call(r, k);
  if (has('dropTitle')) out.dropTitle = e79CollectText(r.dropTitle, 80);
  if (has('dropInstructions')) out.dropInstructions = e79CollectText(r.dropInstructions, 500);
  if (has('dropGuestInfo')) out.dropGuestInfo = r.dropGuestInfo !== false;
  if (has('dropRequireGuestName')) out.dropRequireGuestName = r.dropRequireGuestName === true;
  if (has('dropMaxFiles')){
    const n = Number(r.dropMaxFiles);
    if (!Number.isFinite(n) || n < 0 || n > 500) throw Object.assign(new Error('最多提交份数需为 0–500 的整数'), { statusCode:400, code:'DROP_BAD_CONFIG' });
    out.dropMaxFiles = Math.floor(n);
  }
  if (has('dropMaxBytes')){
    const n = Number(r.dropMaxBytes);
    if (!Number.isFinite(n) || n < 1024) throw Object.assign(new Error('单文件上限不能小于 1KB'), { statusCode:400, code:'DROP_BAD_CONFIG' });
    out.dropMaxBytes = Math.min(cap, Math.floor(n));
  }
  if (has('dropDeadline')){
    const d = e79DropParseDeadline(r.dropDeadline);
    if (d === undefined) throw Object.assign(new Error('截止时间无效'), { statusCode:400, code:'DROP_BAD_CONFIG' });
    out.dropDeadline = d;
  }
  if (has('dropClosed')) out.dropClosed = r.dropClosed === true;
  if (!out.dropGuestInfo) out.dropRequireGuestName = false;
  return out;
}
function e79CollectView(sh){
  const cfg = e79DropApplyConfig(sh, {});
  const closed = e79DropClosedState(sh);
  const subs = (Array.isArray(sh.submissions) ? sh.submissions : []).slice().sort((a, b) => String(b.created || '').localeCompare(String(a.created || ''))).map(s => {
    const it = s.itemId ? db.items[s.itemId] : null;
    return {
      id:s.id, guestName:s.guestName || '访客', guestNote:s.guestNote || '', itemId:s.itemId || '',
      name:(it && it.name) || s.name || '', size:Number(s.size) || 0, created:s.created || '',
      removedAt:s.removedAt || null, exists:!!(it && !it.trashed),
    };
  });
  const active = subs.filter(s => !s.removedAt && s.exists).length;
  const folder = Array.isArray(sh.ids) && sh.ids.length === 1 && db.items[sh.ids[0]] && !db.items[sh.ids[0]].trashed ? db.items[sh.ids[0]] : null;
  return {
    slug:sh.slug, name:sh.name || '', perm:'drop', created:sh.created || '', expires:sh.expires || null,
    requireCode:!!sh.code, ...cfg,
    dropClosed:closed.closed, dropClosedReason:closed.reason, dropMaxBytesEffective:e79DropEffectiveMax(sh),
    dropCount:active, dropRemaining:cfg.dropMaxFiles > 0 ? Math.max(0, cfg.dropMaxFiles - active) : null,
    target:folder ? { id:folder.id, name:folder.name } : null,
    submissions:subs, activeCount:active, totalCount:subs.length,
    totalBytes:subs.filter(s => !s.removedAt && s.exists).reduce((n, s) => n + (Number(s.size) || 0), 0),
  };
}
/* ── E75 远程链接下载（零依赖，SSRF 校验 + 队列 worker） ── */
const remoteLive = new Map();
const remoteAborts = new Map();
let remotePumpScheduled = false;
function remoteErr(message, code, status){ const e = new Error(message); e.code = code || 'REMOTE_ERROR'; e.statusCode = status || 400; return e; }
function remoteAllowedHost(host){
  const list = Array.isArray(CFG.remoteFetchAllowedHosts) ? CFG.remoteFetchAllowedHosts : [];
  const h = String(host || '').replace(/^\[|\]$/g, '').toLowerCase();
  return list.some(x => String(x || '').toLowerCase() === h);
}
function remoteIpPrivate(ip){
  const s = String(ip || '').replace(/^\[|\]$/g, '').toLowerCase();
  if (net.isIPv4(s)){
    const p = s.split('.').map(Number), a = p[0], b = p[1];
    if (a === 0 || a === 10 || a === 127 || a >= 224) return true;
    if (a === 100 && b >= 64 && b <= 127) return true;
    if (a === 169 && b === 254) return true;
    if (a === 172 && b >= 16 && b <= 31) return true;
    if (a === 192 && b === 168) return true;
    if (a === 192 && b === 0 && (p[2] === 0 || p[2] === 2)) return true;
    if (a === 198 && (b === 18 || b === 19 || b === 51)) return true;
    if (a === 203 && b === 0 && p[2] === 113) return true;
    return false;
  }
  if (net.isIPv6(s)){
    if (s === '::' || s === '::1') return true;
    if (s.startsWith('::ffff:')){
      const tail = s.slice(7);
      if (net.isIPv4(tail)) return remoteIpPrivate(tail);
      const m = tail.match(/^([0-9a-f]{1,4}):([0-9a-f]{1,4})$/);
      if (m){ const hi = parseInt(m[1], 16), lo = parseInt(m[2], 16); return remoteIpPrivate([(hi >> 8) & 255, hi & 255, (lo >> 8) & 255, lo & 255].join('.')); }
      return true;
    }
    if (s.startsWith('fc') || s.startsWith('fd')) return true;
    if (/^fe[89ab]/.test(s)) return true;
    if (s.startsWith('ff')) return true;
    if (s.startsWith('2001:db8:')) return true;
    return false;
  }
  return true;
}
async function remoteValidateUrl(raw){
  let url;
  try{ url = new URL(String(raw || '').trim()); }catch(_){ throw remoteErr('链接格式无效', 'REMOTE_BAD_URL', 400); }
  if (!['http:', 'https:'].includes(url.protocol)) throw remoteErr('仅支持 http/https 链接', 'REMOTE_BAD_URL', 400);
  if (url.username || url.password) throw remoteErr('链接不能包含用户名或密码', 'REMOTE_BAD_URL', 400);
  if (url.href.length > 2048) throw remoteErr('链接过长', 'REMOTE_BAD_URL', 400);
  const host = url.hostname.replace(/^\[|\]$/g, '').toLowerCase();
  if (!host) throw remoteErr('链接缺少主机名', 'REMOTE_BAD_URL', 400);
  if (remoteAllowedHost(host)) return url;
  let addrs = [];
  if (net.isIP(host)) addrs = [host];
  else {
    try{ addrs = (await dns.promises.lookup(host, { all:true, verbatim:true })).map(a => a.address); }
    catch(_){ throw remoteErr('无法解析链接主机', 'REMOTE_HOST_UNRESOLVED', 400); }
  }
  if (!addrs.length || addrs.some(remoteIpPrivate)) throw remoteErr('该链接指向受限网络地址，已拒绝', 'REMOTE_HOST_BLOCKED', 400);
  return url;
}
/* E98：把校验过的 DNS 结果固定到实际连接使用的 lookup，关闭“校验后重新解析”的 DNS 重绑定窗口。 */
function remoteGuardedLookup(hostname, allowPrivate){
  return (host, options, cb) => {
    if (typeof options === 'function'){ cb = options; options = {}; }
    if (allowPrivate) return dns.lookup(hostname, options, cb);
    dns.lookup(hostname, { all:true, verbatim:true }, (err, addrs) => {
      if (err) return cb(err);
      if (!addrs.length || addrs.some(a => remoteIpPrivate(a.address))){
        return cb(remoteErr('该链接指向受限网络地址，已拒绝', 'REMOTE_HOST_BLOCKED', 400));
      }
      if (options && options.all) return cb(null, addrs);
      const pick = addrs[0];
      cb(null, pick.address, pick.family);
    });
  };
}
function remoteCleanName(raw){
  let s = String(raw == null ? '' : raw).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/[\\/:*?"<>|]/g, '_').replace(/\s+/g, ' ').trim();
  s = s.replace(/^\.+$/, '').replace(/^\.+/, '');
  if (!s) return '';
  return [...s].slice(0, 180).join('');
}
function remoteDispositionName(h){
  const s = String(h || '');
  let m = s.match(/filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i);
  if (m){ try{ return decodeURIComponent(m[1].trim().replace(/^"|"$/g, '')); }catch(_){} }
  m = s.match(/filename\s*=\s*"([^"]+)"/i) || s.match(/filename\s*=\s*([^;]+)/i);
  if (m) return m[1].trim().replace(/^"|"$/g, '');
  return '';
}
function remoteNameFromUrl(raw){
  try{
    const u = new URL(String(raw || ''));
    const base = u.pathname.split('/').filter(Boolean).pop() || '';
    return remoteCleanName(decodeURIComponent(base));
  }catch(_){ return ''; }
}
function remoteExtFromMime(mime){
  const m = String(mime || '').toLowerCase();
  if (m === 'image/png') return '.png';
  if (m === 'image/jpeg') return '.jpg';
  if (m === 'image/webp') return '.webp';
  if (m === 'image/gif') return '.gif';
  if (m === 'application/pdf') return '.pdf';
  if (m === 'text/plain') return '.txt';
  if (m === 'video/mp4') return '.mp4';
  if (m === 'audio/mpeg') return '.mp3';
  if (m === 'application/zip') return '.zip';
  return '';
}
function remoteClampInt(v, min, max, def){
  const n = Number(v);
  if (!Number.isFinite(n)) return def;
  return Math.max(min, Math.min(max, Math.floor(n)));
}
function remoteRetryDelay(n){
  const cfg = Number(CFG.remoteRetryDelayMs);
  if (Number.isFinite(cfg) && cfg >= 0) return cfg;
  return Math.min(15000, 500 * Math.pow(2, Math.max(0, Number(n || 1) - 1)));
}
function remoteCleanResumeTmp(job){
  const t = job && job.resume && job.resume.tmpName;
  if (t && /^remote-[a-z0-9-]+-[a-f0-9]+\.part$/i.test(String(t))){ try{ fs.unlinkSync(path.join(TMP, t)); }catch(_){} }
  if (job) job.resume = null;
}
function remoteJobView(job){
  if (!job) return null;
  const live = remoteLive.get(job.id);
  const bytes = live && Number.isFinite(live.bytes) ? live.bytes : Number(job.bytes || 0);
  const total = live && live.total ? live.total : (job.total || null);
  let status = live ? (live.pauseRequested ? 'paused' : live.status) : (job.status || 'queued');
  if (status === 'queued' && job.scheduledAt && Date.parse(job.scheduledAt) > Date.now()) status = 'scheduled';
  let speed = 0;
  if (live && status === 'running' && Array.isArray(live.samples) && live.samples.length >= 2){
    const first = live.samples[0], last = live.samples[live.samples.length - 1];
    const dt = (last[0] - first[0]) / 1000;
    if (dt > 0.15) speed = Math.max(0, Math.round((last[1] - first[1]) / dt));
  }
  return {
    id:job.id, url:job.url, name:job.name || '', fileName:job.fileName || '',
    parent:job.parent || 'root', status, bytes, total,
    progress: total && total > 0 ? Math.max(0, Math.min(100, Math.round(bytes / total * 1000) / 10)) : null,
    error: live && live.error ? live.error : (job.error || ''), fileId:job.fileId || null,
    created:job.created, updated:job.updated, finishedAt:job.finishedAt || null,
    connections:remoteClampInt(job.connections, 1, 4, 1),
    speedLimit:remoteClampInt(job.speedLimit, 0, 100 * 1024 * 1024, 0),
    autoRetry:remoteClampInt(job.autoRetry, 0, 5, 0),
    retries:remoteClampInt(job.retries, 0, 5, 0),
    scheduledAt:job.scheduledAt || null,
    retryAt:job.retryAt || null,
    archiveFolder:job.archiveFolder || '',
    speed,
    partial:!!(job.resume && job.resume.tmpName && fs.existsSync(path.join(TMP, job.resume.tmpName))) || !!(live && live.resume),
  };
}
function remoteSample(live, bytes){
  const now = Date.now();
  if (!Array.isArray(live.samples)) live.samples = [];
  live.samples.push([now, bytes]);
  while (live.samples.length > 2 && now - live.samples[0][0] > 2500) live.samples.shift();
}
function remotePace(live, n, ctl){
  const lim = Number(live.speedLimit) || 0;
  if (lim <= 0 || n <= 0) return Promise.resolve();
  const now = Date.now();
  const startAt = Math.max(now, Number(live.paceAt) || 0);
  const target = startAt + (n / lim) * 1000;
  live.paceAt = target;
  const wait = target - now;
  if (wait < 2) return Promise.resolve();
  return new Promise(resolve => setTimeout(resolve, Math.ceil(wait)));
}
function remoteOpen(startUrl, headers, ctl){
  return new Promise((resolve, reject) => {
    let redirects = 0;
    const go = async (input) => {
      try{
        if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
        if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
        const u = await remoteValidateUrl(input.href || input);
        if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
        if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
        const mod = u.protocol === 'https:' ? https : http;
        const lookupHost = String(u.hostname || '').replace(/^\[|\]$/g, '').toLowerCase();
        const allowPrivate = remoteAllowedHost(lookupHost);
        const req = mod.request(u, { method:'GET', lookup:remoteGuardedLookup(lookupHost, allowPrivate), headers:Object.assign({ 'User-Agent':'Yunshu-Remote/2.0', 'Accept':'*/*' }, headers || {}), timeout:30000 }, res => {
          ctl.reqSet.delete(req);
          if (ctl.req === req) ctl.req = null;
          const code = Number(res.statusCode || 0);
          if ([301,302,303,307,308].includes(code) && res.headers.location){
            res.resume();
            if (redirects >= 5){ reject(remoteErr('重定向次数过多', 'REMOTE_TOO_MANY_REDIRECTS', 400)); return; }
            redirects++;
            let next; try{ next = new URL(String(res.headers.location), u); }catch(_){ reject(remoteErr('重定向地址无效', 'REMOTE_BAD_URL', 400)); return; }
            go(next); return;
          }
          resolve({ req, res, url:u.href, code });
        });
        ctl.reqSet.add(req); ctl.req = req;
        req.on('timeout', () => { try{ req.destroy(remoteErr('连接超时', 'REMOTE_TIMEOUT', 504)); }catch(_){} });
        req.on('error', err => {
          ctl.reqSet.delete(req);
          if (ctl.req === req) ctl.req = null;
          if (ctl.paused) return reject(remoteErr('已暂停', 'REMOTE_PAUSED', 499));
          if (ctl.aborted) return reject(remoteErr('已取消', 'REMOTE_CANCELED', 499));
          if (err && err.statusCode) return reject(err);
          reject(remoteErr('下载失败：' + String((err && (err.code || err.message)) || 'network'), 'REMOTE_NETWORK', 502));
        });
        req.end();
      }catch(e){ reject(e); }
    };
    go(startUrl);
  });
}
function remoteMetaFromHeaders(res, finalUrl){
  const h = res.headers || {};
  const name = remoteCleanName(remoteDispositionName(h['content-disposition'])) || remoteNameFromUrl(finalUrl);
  return {
    name:hintSafe(name), mime:String(h['content-type'] || '').split(';')[0].trim(),
    etag:String(h.etag || ''), lastModified:String(h['last-modified'] || ''),
  };
}
function hintSafe(s){ return remoteCleanName(s); }
async function remoteProbe(startUrl, ctl){
  const { res, url, code } = await remoteOpen(startUrl, { Range:'bytes=0-0' }, ctl);
  try{
    const meta = remoteMetaFromHeaders(res, url);
    if (code === 206){
      const m = /^bytes\s+0-0\/(\d+)$/i.exec(String(res.headers['content-range'] || '').trim());
      const total = m ? Number(m[1]) : 0;
      res.destroy();
      return Object.assign({ range:total > 0, total:Number.isFinite(total) ? total : 0, url }, meta);
    }
    if (code >= 200 && code < 300){
      const cl = Number(res.headers['content-length'] || 0);
      res.destroy();
      return Object.assign({ range:false, total:Number.isFinite(cl) && cl > 0 ? cl : 0, url }, meta);
    }
    res.resume();
    throw remoteErr('源站返回 HTTP ' + code, 'REMOTE_HTTP_' + code, 400);
  }catch(e){ try{ res.destroy(); }catch(_){} throw e; }
}
async function remoteFetchSegment(startUrl, seg, fd, live, ctl, meta){
  let pos = Number(seg.start) + (Number(seg.done) || 0);
  if (pos > Number(seg.end)) return;
  const headers = { Range:'bytes=' + pos + '-' + seg.end };
  const ifRange = meta.etag || meta.lastModified;
  if (ifRange) headers['If-Range'] = ifRange;
  const { res, code } = await remoteOpen(startUrl, headers, ctl);
  if (code !== 206){
    try{ res.destroy(); }catch(_){}
    if (code >= 200 && code < 300) throw remoteErr('源站内容已变化，需重新下载', 'REMOTE_RESTART', 409);
    if (code === 416) throw remoteErr('断点范围无效', 'REMOTE_RESTART', 409);
    throw remoteErr('源站返回 HTTP ' + code, 'REMOTE_HTTP_' + code, 400);
  }
  const cr = String(res.headers['content-range'] || '').trim();
  const m = /^bytes\s+(\d+)-(\d+)\/(\d+|\*)$/i.exec(cr);
  if (!m || Number(m[1]) !== pos){ try{ res.destroy(); }catch(_){} throw remoteErr('源站返回的续传范围不匹配', 'REMOTE_RESTART', 409); }
  let remaining = Number(seg.end) - pos + 1;
  try{
    for await (const chunk of res){
      if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
      if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
      let buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
      if (buf.length > remaining) buf = buf.subarray(0, remaining);
      if (!buf.length) continue;
      if (live.speedLimit > 0) await remotePace(live, buf.length, ctl);
      if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
      if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
      fs.writeSync(fd, buf, 0, buf.length, pos);
      pos += buf.length; remaining -= buf.length;
      seg.done = pos - Number(seg.start); live.bytes += buf.length;
      remoteSample(live, live.bytes);
      if (live.bytes > live.maxBytes){
        try{ res.destroy(); }catch(_){}
        throw remoteErr(live.maxBytes < MAX_FILE ? '空间不足' : '文件超过单文件大小上限', 'REMOTE_TOO_LARGE', 413);
      }
      if (remaining <= 0) break;
    }
    try{ res.destroy(); }catch(_){}
    if (remaining > 0){
      if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
      if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
      throw remoteErr('下载连接中断', 'REMOTE_ABORTED', 502);
    }
  }catch(e){
    try{ res.destroy(); }catch(_){}
    if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
    if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
    if (e && e.statusCode) throw e;
    throw remoteErr('下载连接中断：' + String((e && (e.code || e.message)) || 'network'), 'REMOTE_ABORTED', 502);
  }
}
function remoteSnapshotResume(live){
  if (!live || !live.resume) return null;
  const r = live.resume;
  return {
    tmpName:r.tmpName, url:r.url, etag:r.etag || '', lastModified:r.lastModified || '',
    total:r.total, mime:r.mime || '', name:r.name || '', ranged:!!r.ranged,
    segments:(r.segments || []).map(s => ({ start:s.start, end:s.end, done:Number(s.done) || 0 })),
    partialBytes:Number(live.bytes) || 0, savedAt:new Date().toISOString(),
  };
}
async function remoteRunSegmented(jobCopy, live, ctl, opts){
  const tmpAbs = path.join(TMP, opts.tmpName);
  let fd = null;
  try{
    if (opts.fresh){ fd = fs.openSync(tmpAbs, 'w+'); fs.ftruncateSync(fd, opts.total); }
    else { fd = fs.openSync(tmpAbs, 'r+'); }
    live.resume = {
      tmpName:opts.tmpName, url:opts.url, etag:opts.etag || '', lastModified:opts.lastModified || '',
      total:opts.total, mime:opts.mime || '', name:opts.name || '', ranged:true,
      segments:opts.segments.map(s => ({ start:s.start, end:s.end, done:Number(s.done) || 0 })),
      partialBytes:0,
    };
    live.bytes = live.resume.segments.reduce((n, s) => n + (Number(s.done) || 0), 0);
    live.total = opts.total;
    const segs = live.resume.segments;
    let firstErr = null;
    await Promise.all(segs.map(seg => remoteFetchSegment(opts.url, seg, fd, live, ctl, opts).catch(err => {
      if (!firstErr){
        firstErr = err;
        for (const r of ctl.reqSet){ try{ r.destroy(); }catch(_){} }
      }
    })));
    if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
    if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
    if (firstErr) throw firstErr;
    const got = segs.reduce((n, s) => n + (Number(s.done) || 0), 0);
    if (got < opts.total) throw remoteErr('下载未完成', 'REMOTE_ABORTED', 502);
    try{ fs.fsyncSync(fd); }catch(_){}
    fs.closeSync(fd); fd = null;
    live.resume.partialBytes = got;
    return { tmpAbs, bytes:got, total:opts.total, name:opts.name || '', mime:opts.mime || '', resume:live.resume };
  }catch(e){
    if (fd !== null){ try{ fs.closeSync(fd); }catch(_){} }
    if (live.resume) live.resume.partialBytes = Number(live.bytes) || 0;
    e.resumeSnapshot = remoteSnapshotResume(live);
    throw e;
  }
}
async function remoteRunSingle(jobCopy, live, ctl, opts){
  const tmpAbs = path.join(TMP, opts.tmpName);
  let fd = null;
  try{
    fd = fs.openSync(tmpAbs, 'w');
    const { res, code } = await remoteOpen(opts.url, {}, ctl);
    if (code < 200 || code >= 300){
      res.resume();
      throw remoteErr('源站返回 HTTP ' + code, 'REMOTE_HTTP_' + code, 400);
    }
    const cl = Number(res.headers['content-length'] || 0);
    if (cl > 0) live.total = cl;
    let pos = 0, failed = null;
    try{
      for await (const chunk of res){
        if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
        if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
        const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
        if (!buf.length) continue;
        if (live.speedLimit > 0) await remotePace(live, buf.length, ctl);
        if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
        if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
        fs.writeSync(fd, buf, 0, buf.length, pos);
        pos += buf.length; live.bytes = pos; remoteSample(live, pos);
        if (pos > live.maxBytes) throw remoteErr(live.maxBytes < MAX_FILE ? '空间不足' : '文件超过单文件大小上限', 'REMOTE_TOO_LARGE', 413);
      }
    }catch(e){
      try{ res.destroy(); }catch(_){}
      failed = e;
    }
    if (failed){
      if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
      if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
      if (failed && failed.statusCode) throw failed;
      throw remoteErr('下载连接中断：' + String((failed && (failed.code || failed.message)) || 'network'), 'REMOTE_ABORTED', 502);
    }
    try{ fs.fsyncSync(fd); }catch(_){}
    fs.closeSync(fd); fd = null;
    return { tmpAbs, bytes:pos, total:live.total || pos, name:opts.name || '', mime:opts.mime || '', resume:null };
  }catch(e){
    if (fd !== null){ try{ fs.closeSync(fd); }catch(_){} }
    try{ fs.unlinkSync(tmpAbs); }catch(_){}
    e.resumeSnapshot = null;
    throw e;
  }
}
async function remoteExecuteJob(jobCopy, live, ctl){
  const owner = String(jobCopy.ownerId || 'admin');
  const remaining = Math.max(0, quotaFor(owner) - used(undefined, owner));
  const hardLimit = Math.min(MAX_FILE, remaining);
  live.maxBytes = hardLimit;
  live.speedLimit = remoteClampInt(jobCopy.speedLimit, 0, 100 * 1024 * 1024, 0);
  live.samples = [];
  const saved = jobCopy.resume;
  if (saved && saved.ranged && Array.isArray(saved.segments) && saved.segments.length && saved.tmpName && /^remote-[a-z0-9-]+-[a-f0-9]+\.part$/i.test(String(saved.tmpName)) && fs.existsSync(path.join(TMP, saved.tmpName))){
    const total = Number(saved.total) || 0;
    if (!(total > 0) || total > hardLimit) throw remoteErr(total > MAX_FILE ? '文件超过单文件大小上限' : '空间不足', 'REMOTE_TOO_LARGE', 413);
    live.resume = {
      tmpName:saved.tmpName, url:saved.url || jobCopy.url, etag:saved.etag || '', lastModified:saved.lastModified || '',
      total, mime:saved.mime || '', name:saved.name || '', ranged:true,
      segments:saved.segments.map(s => ({ start:Number(s.start) || 0, end:Number(s.end) || 0, done:Number(s.done) || 0 })),
      partialBytes:0,
    };
    live.bytes = live.resume.segments.reduce((n, s) => n + s.done, 0);
    live.total = total;
    try{
      return await remoteRunSegmented(jobCopy, live, ctl, {
        fresh:false, tmpName:saved.tmpName, url:saved.url || jobCopy.url, total,
        mime:saved.mime || '', name:saved.name || '', etag:saved.etag || '', lastModified:saved.lastModified || '',
        segments:live.resume.segments.map(s => ({ ...s })),
      });
    }catch(e){
      if (ctl.paused || ctl.aborted || !e || e.code !== 'REMOTE_RESTART') throw e;
      try{ fs.unlinkSync(path.join(TMP, saved.tmpName)); }catch(_){}
      live.resume = null; live.bytes = 0; live.total = null;
    }
  }
  // 清理坏掉的 resume 元数据
  if (saved) remoteCleanResumeTmp(jobCopy);
  const probe = await remoteProbe(jobCopy.url, ctl);
  if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
  if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
  const total = Number(probe.total) || 0;
  if (total > 0 && total > hardLimit) throw remoteErr(total > MAX_FILE ? '文件超过单文件大小上限' : '空间不足', 'REMOTE_TOO_LARGE', 413);
  live.total = total || null;
  if (probe.range && total > 0 && probe.url){
    const n = Math.max(1, Math.min(4, Math.min(remoteClampInt(jobCopy.connections, 1, 4, 1), total)));
    const tmpName = 'remote-' + jobCopy.id + '-' + crypto.randomBytes(4).toString('hex') + '.part';
    const segments = [];
    let cursor = 0;
    for (let i = 0; i < n; i++){
      const len = Math.floor(total / n) + (i < total % n ? 1 : 0);
      segments.push({ start:cursor, end:cursor + len - 1, done:0 });
      cursor += len;
    }
    return await remoteRunSegmented(jobCopy, live, ctl, {
      fresh:true, tmpName, url:probe.url, total, mime:probe.mime || '', name:probe.name || '',
      etag:probe.etag || '', lastModified:probe.lastModified || '', segments,
    });
  }
  const tmpName = 'remote-' + jobCopy.id + '-' + crypto.randomBytes(4).toString('hex') + '.part';
  return await remoteRunSingle(jobCopy, live, ctl, { tmpName, url:probe.url, total, mime:probe.mime || '', name:probe.name || '' });
}
function remoteStartJob(jobId){
  if (remoteLive.has(jobId)) return;
  const live = { status:'running', bytes:0, total:null, name:'', mime:'', error:'', pauseRequested:false, resume:null, samples:[], speedLimit:0, maxBytes:0 };
  const ctl = { aborted:false, paused:false, req:null, reqSet:new Set() };
  remoteLive.set(jobId, live);
  remoteAborts.set(jobId, ctl);
  (async () => {
    let result = null, err = null;
    const cleanup = () => { remoteLive.delete(jobId); remoteAborts.delete(jobId); remotePump(); };
    try{
      const snapshot = db.remoteJobs && db.remoteJobs[jobId];
      if (!snapshot || snapshot.status !== 'queued' || snapshot.cancelRequested){ cleanup(); return; }
      const jobCopy = { ...snapshot };
      live.speedLimit = remoteClampInt(jobCopy.speedLimit, 0, 100 * 1024 * 1024, 0);
      result = await remoteExecuteJob(jobCopy, live, ctl);
      if (ctl.paused) throw remoteErr('已暂停', 'REMOTE_PAUSED', 499);
      if (ctl.aborted) throw remoteErr('已取消', 'REMOTE_CANCELED', 499);
    }catch(e){ err = e; }
    if (!err && result){
      try{
        let tmpAbs = result.tmpAbs;
        let finalErr = null;
        await withDbWriteLock(() => {
          const job = db.remoteJobs && db.remoteJobs[jobId];
          if (!job){ try{ fs.unlinkSync(tmpAbs); }catch(_){} finalErr = remoteErr('任务已删除', 'REMOTE_GONE', 404); return; }
          if (job.cancelRequested || ctl.aborted){
            try{ fs.unlinkSync(tmpAbs); }catch(_){}
            job.status = 'canceled'; job.bytes = result.bytes; job.total = result.total || result.bytes; job.resume = null;
            job.error = '已取消'; job.updated = new Date().toISOString(); job.finishedAt = job.updated;
            save(); finalErr = remoteErr('已取消', 'REMOTE_CANCELED', 499); return;
          }
          if (used(undefined, job.ownerId || 'admin') + result.bytes > quotaFor(job.ownerId || 'admin')){
            try{ fs.unlinkSync(tmpAbs); }catch(_){}
            finalErr = remoteErr('空间不足', 'REMOTE_TOO_LARGE', 413); return;
          }
          const owner = String(job.ownerId || 'admin');
          let desired = remoteCleanName(job.name) || remoteCleanName(result.name) || remoteNameFromUrl(job.url) || 'remote-file';
          if (!path.extname(desired) && result.mime){ const ext = remoteExtFromMime(result.mime); if (ext) desired += ext; }
          let destParent = parentIsValid(job.parent, owner) ? job.parent : 'root';
          const af = remoteCleanName(job.archiveFolder);
          if (af && validName(af) && af !== '.' && af !== '..'){
            let folder = Object.values(db.items).find(it => it && itemOwnedBy(it, owner) && it.kind === 'folder' && !it.trashed && String(it.parent || 'root') === String(destParent) && it.name === af);
            if (!folder){
              const fid = 'f' + crypto.randomBytes(12).toString('hex');
              db.items[fid] = { id:fid, ownerId:owner, name:af, kind:'folder', parent:destParent, size:0, modified:new Date().toISOString(), owner:'我', hasContent:false, _rev:bumpRevision(owner) };
              folder = db.items[fid];
            }
            destParent = folder.id;
          }
          const finalName = e64UniqueDocName(destParent, desired, owner);
          const id = 'f' + crypto.randomBytes(12).toString('hex');
          fs.renameSync(tmpAbs, path.join(BLOBS, safe(id))); tmpAbs = '';
          db.items[id] = {
            id, ownerId:owner, name:finalName, kind:kindOf(finalName), parent:destParent, size:result.bytes,
            modified:new Date().toISOString(), owner:'我', hasContent:true,
            mime:result.mime || mimeOf(finalName), _rev:bumpRevision(owner),
          };
          job.status = 'done'; job.fileId = id; job.fileName = finalName; job.bytes = result.bytes;
          job.total = result.bytes; job.mime = result.mime || ''; job.error = ''; job.cancelRequested = false;
          job.resume = null; job.pauseRequested = false; job.retryAt = null; job.pausedAt = null;
          job.updated = new Date().toISOString(); job.finishedAt = job.updated;
          recordActivity(owner, 'upload', { actor:'远程下载', itemId:id, name:finalName, kind:db.items[id].kind, size:result.bytes, detail:{ via:'remote', connections:remoteClampInt(job.connections, 1, 4, 1) } });
          pushNotification(owner, { type:'remote', actor:'远程下载', name:finalName, itemId:id, size:result.bytes });
          save();
          setImmediate(() => { try{ indexHash(id); }catch(_){} });
        });
        if (finalErr) throw finalErr;
        auditRecord({ actor:'remote:' + (snapshotOwner(jobId) || 'admin'), method:'REMOTE_DONE', path:'/remote/' + jobId, status:200, size:result.bytes });
      }catch(e){ err = e; }
    }
    if (err){
      const paused = ctl.paused || (err && err.code === 'REMOTE_PAUSED');
      const canceled = ctl.aborted || (err && err.code === 'REMOTE_CANCELED');
      const msg = activityClean(String((err && err.message) || err || '下载失败'), 200) || '下载失败';
      let retried = false, keepTmp = false;
      try{
        await withDbWriteLock(() => {
          const job = db.remoteJobs && db.remoteJobs[jobId]; if (!job) return;
          if (paused){
            const snap = err && err.resumeSnapshot ? err.resumeSnapshot : (remoteSnapshotResume(live) || null);
            job.status = 'paused'; job.pauseRequested = false; job.error = '';
            job.resume = snap; if (snap) job.bytes = Number(snap.partialBytes) || 0;
            job.updated = new Date().toISOString(); job.pausedAt = job.updated; job.finishedAt = null;
            keepTmp = !!snap;
            save();
            return;
          }
          if (canceled || job.cancelRequested){
            remoteCleanResumeTmp(job);
            job.status = 'canceled'; job.error = '已取消'; job.pauseRequested = false; job.retryAt = null;
            job.updated = new Date().toISOString(); job.finishedAt = job.updated;
            save(); return;
          }
          const auto = remoteClampInt(job.autoRetry, 0, 5, 0), retries = remoteClampInt(job.retries, 0, 5, 0);
          if (auto > 0 && retries < auto){
            retried = true;
            job.retries = retries + 1; job.status = 'queued'; job.error = msg;
            job.retryAt = new Date(Date.now() + remoteRetryDelay(job.retries)).toISOString();
            job.updated = new Date().toISOString(); job.finishedAt = null;
            const snap = err && err.resumeSnapshot ? err.resumeSnapshot : (remoteSnapshotResume(live) || null);
            if (snap && snap.ranged && snap.tmpName && fs.existsSync(path.join(TMP, snap.tmpName))){ job.resume = snap; job.bytes = Number(snap.partialBytes) || 0; keepTmp = true; }
            else { remoteCleanResumeTmp(job); job.bytes = 0; }
            save();
            return;
          }
          remoteCleanResumeTmp(job);
          job.status = 'failed'; job.error = msg; job.pauseRequested = false; job.retryAt = null;
          if (live.total) job.total = live.total;
          if (live.bytes) job.bytes = live.bytes;
          job.updated = new Date().toISOString(); job.finishedAt = job.updated;
          save();
        });
      }catch(_){}
      // 非重试/非暂停路径兜底清理临时文件
      if (!retried && !keepTmp && live.resume && live.resume.tmpName){ try{ fs.unlinkSync(path.join(TMP, live.resume.tmpName)); }catch(_){} }
      auditRecord({ actor:'remote', method:'REMOTE_' + (paused ? 'PAUSED' : canceled ? 'CANCELED' : retried ? 'RETRY_WAIT' : 'FAILED'), path:'/remote/' + jobId, status:paused ? 202 : canceled ? 499 : retried ? 202 : 502, error:msg.slice(0, 120) });
    }
    cleanup();
  })().catch(()=>{ remoteLive.delete(jobId); remoteAborts.delete(jobId); remotePump(); });
}
function snapshotOwner(jobId){ try{ const j = db.remoteJobs && db.remoteJobs[jobId]; return j && j.ownerId; }catch(_){ return ''; } }
let remoteScheduleTimer = 0;
function remotePump(){
  if (remotePumpScheduled) return;
  remotePumpScheduled = true;
  setImmediate(() => {
    remotePumpScheduled = false;
    try{
      const running = [...remoteLive.values()].filter(x => x.status === 'running' && !x.pauseRequested).length;
      const slots = Math.max(0, 2 - running);
      const now = Date.now();
      const queued = Object.values(db.remoteJobs || {}).filter(j => j && j.status === 'queued' && !j.cancelRequested && !remoteLive.has(j.id));
      const ready = []; let nextAt = 0;
      for (const j of queued){
        const t1 = j.scheduledAt ? Date.parse(j.scheduledAt) : 0;
        if (Number.isFinite(t1) && t1 > now){ nextAt = nextAt ? Math.min(nextAt, t1) : t1; continue; }
        const t2 = j.retryAt ? Date.parse(j.retryAt) : 0;
        if (Number.isFinite(t2) && t2 > now){ nextAt = nextAt ? Math.min(nextAt, t2) : t2; continue; }
        ready.push(j);
      }
      ready.sort((a, b) => String(a.created || '').localeCompare(String(b.created || '')));
      for (const j of ready.slice(0, slots)) remoteStartJob(j.id);
      if (nextAt > 0){
        if (remoteScheduleTimer) clearTimeout(remoteScheduleTimer);
        remoteScheduleTimer = setTimeout(() => { remoteScheduleTimer = 0; remotePump(); }, Math.max(40, nextAt - now + 30));
        if (remoteScheduleTimer.unref) remoteScheduleTimer.unref();
      }
    }catch(_){}
  });
}

/* ── E76 私人保险箱（scrypt + AES-256-GCM，内容与元数据加密落盘） ── */
const VAULT_TTL = 10 * 60 * 1000;
const VAULT_MAX_FILE = Math.min(MAX_FILE, 64 * 1024 * 1024);
const vaultSessions = new Map();
const vaultFails = new Map();
function vaultErr(message, code, status){ const e = new Error(message); e.code = code || 'VAULT_ERROR'; e.statusCode = status || 400; return e; }
function vaultAad(kind, ownerId, itemId){ return Buffer.from('yunshu-vault:' + kind + ':' + String(ownerId || 'admin') + ':' + String(itemId || ''), 'utf8'); }
function vaultKdf(pass, saltHex){ return crypto.scryptSync(String(pass), Buffer.from(String(saltHex), 'hex'), 32, { N:16384, r:8, p:1, maxmem:64 * 1024 * 1024 }); }
function vaultEncrypt(key, plain, aad){
  const iv = crypto.randomBytes(12);
  const c = crypto.createCipheriv('aes-256-gcm', key, iv); c.setAAD(aad);
  const ct = Buffer.concat([c.update(Buffer.isBuffer(plain) ? plain : Buffer.from(plain)), c.final()]);
  return { iv:iv.toString('base64'), tag:c.getAuthTag().toString('base64'), ct:ct.toString('base64') };
}
function vaultDecrypt(key, obj, aad){
  const iv = Buffer.from(obj && obj.iv || '', 'base64'), tag = Buffer.from(obj && obj.tag || '', 'base64'), ct = Buffer.from(obj && obj.ct || '', 'base64');
  const d = crypto.createDecipheriv('aes-256-gcm', key, iv); d.setAAD(aad); d.setAuthTag(tag);
  return Buffer.concat([d.update(ct), d.final()]);
}
function vaultUsedBytes(ownerId){
  try{
    const rec = db.vaults && db.vaults[String(ownerId || 'admin')];
    if (!rec || !rec.items) return 0;
    return Object.values(rec.items).reduce((n, it) => n + (Number(it && it.size) || 0), 0);
  }catch(_){ return 0; }
}
function vaultCleanName(raw){
  let s = String(raw == null ? '' : raw).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/[\\/:*?"<>|]/g, '_').replace(/\s+/g, ' ').trim();
  s = s.replace(/^\.+$/, '');
  if (!s) return '';
  return [...s].slice(0, 180).join('');
}
function vaultIssueSession(ownerId, key){
  const token = crypto.randomBytes(24).toString('base64url');
  const now = Date.now();
  vaultSessions.set(token, { ownerId:String(ownerId || 'admin'), key:Buffer.from(key), expiresAt:now + VAULT_TTL });
  return token;
}
function vaultSessionOf(req, ownerId){
  const token = String(req.headers['x-vault-token'] || '').trim();
  if (!token) return null;
  const s = vaultSessions.get(token);
  if (!s || s.ownerId !== String(ownerId || 'admin')) return null;
  if (Date.now() > s.expiresAt){ vaultSessions.delete(token); return null; }
  s.expiresAt = Date.now() + VAULT_TTL;
  return { token, ...s };
}
function vaultRevokeOwner(ownerId){
  const scope = String(ownerId || 'admin');
  for (const [tok, s] of vaultSessions){ if (s.ownerId === scope) vaultSessions.delete(tok); }
}
function vaultVerifyPassphrase(ownerId, pass){
  const scope = String(ownerId || 'admin');
  const rec = db.vaults && db.vaults[scope];
  if (!rec) return null;
  try{
    const kek = vaultKdf(pass, rec.salt);
    const master = vaultDecrypt(kek, rec.wrapped, vaultAad('key', scope, ''));
    if (!master || master.length !== 32) return null;
    return master;
  }catch(_){ return null; }
}
function vaultPassphraseOk(pass){
  const s = String(pass == null ? '' : pass);
  const len = [...s].length;
  return len >= 8 && len <= 128 && s.trim().length > 0;
}
function vaultMeta(sess, ownerId, item){
  try{
    const meta = JSON.parse(vaultDecrypt(sess.key, item.meta, vaultAad('meta', ownerId, item.id)).toString('utf8')) || {};
    return { name:String(meta.name || 'vault-item'), mime:String(meta.mime || 'application/octet-stream'), kind:String(meta.kind || 'file') };
  }catch(_){ return null; }
}
const vaultCleanupTimer = setInterval(() => {
  const now = Date.now();
  for (const [tok, s] of vaultSessions){ if (now > s.expiresAt) vaultSessions.delete(tok); }
  for (const [k, list] of vaultFails){ const kept = list.filter(t => now - t < 60000); if (kept.length) vaultFails.set(k, kept); else vaultFails.delete(k); }
}, 60000);
if (vaultCleanupTimer.unref) vaultCleanupTimer.unref();


/* ── E130 MCP 支持：服务端端点与外部 MCP 客户端管理 ─────────────── */
function mcpOwnerServers(ownerId){
  if (!db.mcpServers || typeof db.mcpServers !== 'object' || Array.isArray(db.mcpServers)) db.mcpServers = {};
  const key = String(ownerId || 'admin');
  if (!Array.isArray(db.mcpServers[key])) db.mcpServers[key] = [];
  return db.mcpServers[key];
}
function mcpConnConfig(rec){
  return {
    transport: rec.transport, url: rec.url, headers: rec.headers,
    command: rec.command, args: rec.args, env: rec.env, cwd: rec.cwd,
    timeoutMs: rec.timeoutMs,
  };
}
function mcpServerView(rec){
  return {
    id: rec.id, name: rec.name, transport: rec.transport, enabled: rec.enabled !== false,
    url: rec.url || '', headers: rec.headers || {}, command: rec.command || '', args: rec.args || [], env: rec.env || {}, cwd: rec.cwd || '',
    timeoutMs: rec.timeoutMs || (rec.transport === 'stdio' ? 20000 : 15000),
    allowedTools: Array.isArray(rec.allowedTools) ? rec.allowedTools : [],
    allowedResources: Array.isArray(rec.allowedResources) ? rec.allowedResources : [],
    allowedPrompts: Array.isArray(rec.allowedPrompts) ? rec.allowedPrompts : [],
    createdAt: rec.createdAt || '', updatedAt: rec.updatedAt || '',
    lastStatus: rec.lastStatus || 'idle', lastError: rec.lastError || '', lastCheckedAt: rec.lastCheckedAt || '',
    toolCount: Array.isArray(rec.tools) ? rec.tools.length : 0, tools: Array.isArray(rec.tools) ? rec.tools : [],
    capabilities: rec.capabilities || {}, resources: Array.isArray(rec.resources) ? rec.resources : [], prompts: Array.isArray(rec.prompts) ? rec.prompts : [],
    resourceTemplates: Array.isArray(rec.resourceTemplates) ? rec.resourceTemplates : [],
    resourceTemplateCount: Array.isArray(rec.resourceTemplates) ? rec.resourceTemplates.length : 0,
    resourceCount: Array.isArray(rec.resources) ? rec.resources.length : 0, promptCount: Array.isArray(rec.prompts) ? rec.prompts.length : 0,
    toolPresets: mcpPresetsOf(rec).map(mcpPresetView), toolPresetCount: mcpPresetsOf(rec).length,
    recentCalls: Array.isArray(rec.recentCalls) ? rec.recentCalls : [],
    protocolVersion: rec.protocolVersion || '', serverInfo: rec.serverInfo || {},
  };
}
const MCP_PRESET_MAX = 30;
const MCP_PRESET_ARGS_MAX = 64 * 1024;
function mcpPresetsOf(rec){
  if (!rec) return [];
  if (!Array.isArray(rec.toolPresets)) rec.toolPresets = [];
  return rec.toolPresets;
}
function mcpPresetView(p){
  return { id: String(p && p.id || ''), name: String(p && p.name || ''), tool: String(p && p.tool || ''), args: (p && p.args && typeof p.args === 'object' && !Array.isArray(p.args)) ? p.args : {}, createdAt: String(p && p.createdAt || ''), updatedAt: String(p && p.updatedAt || '') };
}
function mcpPresetInputError(message, code, status){
  const e = new Error(message); e.expose = true; e.code = code || 'MCP_PRESET_INVALID'; e.statusCode = status || 400; return e;
}
function mcpNormalizePresetInput(r){
  const rawName = String(r && r.name != null ? r.name : '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim();
  if (!rawName) throw mcpPresetInputError('请填写预设名称');
  if ([...rawName].length > 60) throw mcpPresetInputError('预设名称不能超过 60 个字符');
  const tool = String(r && r.tool != null ? r.tool : '').trim();
  if (!tool) throw mcpPresetInputError('请选择或填写工具名称');
  if (tool.length > 120) throw mcpPresetInputError('工具名称过长');
  const rawArgs = r && r.args !== undefined ? r.args : {};
  if (!rawArgs || typeof rawArgs !== 'object' || Array.isArray(rawArgs)) throw mcpPresetInputError('预设参数必须是 JSON 对象');
  let argsText;
  try { argsText = JSON.stringify(rawArgs); } catch (_) { throw mcpPresetInputError('预设参数无法序列化为 JSON'); }
  if (argsText === undefined) throw mcpPresetInputError('预设参数无法序列化为 JSON');
  if (Buffer.byteLength(argsText, 'utf8') > MCP_PRESET_ARGS_MAX) throw mcpPresetInputError('预设参数过大（上限 64 KiB）');
  return { name: rawName, tool, args: JSON.parse(argsText) };
}
function mcpLoopbackBase(){
  const addr = server && typeof server.address === 'function' ? server.address() : null;
  const port = addr && addr.port ? addr.port : PORT;
  return 'http://127.0.0.1:' + port;
}
function makeMcpLoopbackApi(req){
  const base = mcpLoopbackBase();
  const headers = { Origin: base, 'Sec-Fetch-Site': 'same-origin' };
  if (req.headers.authorization) headers.Authorization = req.headers.authorization;
  if (req.headers.cookie) headers.Cookie = req.headers.cookie;
  return mcpCore.createFetchApi({ baseUrl: base, headers, token: '' });
}
function mcpRecordCall(rec, entry){
  if (!Array.isArray(rec.recentCalls)) rec.recentCalls = [];
  rec.recentCalls.unshift(Object.assign({ at: new Date().toISOString() }, entry));
  if (rec.recentCalls.length > 20) rec.recentCalls.length = 20;
}
function mcpFilterQuery(u){
  const raw = u && u.searchParams ? u.searchParams.get('q') : '';
  return String(raw == null ? '' : raw).trim().toLowerCase().slice(0, 100);
}
function mcpFilterMatch(q, parts){
  if (!q) return true;
  const hay = parts.map(x => String(x == null ? '' : x)).join('\n').toLowerCase();
  return hay.indexOf(q) !== -1;
}
function mcpFilterItems(q, items, pick){
  if (!q) return items;
  return items.filter(x => mcpFilterMatch(q, pick(x)));
}
async function handleMcpClientRoutes(req, res, p, u, ownerId){
  if (req._principal.role !== 'admin') return send(res, 403, { error:'administrator role required' });
  const list = mcpOwnerServers(ownerId);
  const find = id => list.find(x => x && x.id === id);
  if (p[0] === 'mcp-tools' && p.length === 1 && req.method === 'GET'){
    const wanted = String(u.searchParams.get('server_id') || '');
    const q = mcpFilterQuery(u);
    const servers = list.filter(x => x && x.enabled !== false && (!wanted || x.id === wanted));
    const out = await Promise.all(servers.map(async rec => {
      try {
        const all = await mcpClient.listServerTools(mcpConnConfig(rec));
        const allowed = all.filter(t => mcpClient.toolAllowed(rec, t.name));
        const tools = mcpFilterItems(q, allowed, t => [t.name, t.title, t.description]);
        return { id: rec.id, name: rec.name, transport: rec.transport, ok: true, tools, unfilteredTools: allowed.length, blocked: all.length - allowed.length, allowedTools: Array.isArray(rec.allowedTools) ? rec.allowedTools : [] };
      } catch (e) {
        return { id: rec.id, name: rec.name, transport: rec.transport, ok: false, tools: [], unfilteredTools: 0, error: String((e && e.message) || e) };
      }
    }));
    const totalTools = out.reduce((n, s) => n + s.tools.length, 0);
    return send(res, 200, { servers: out, totalTools, unfilteredTools: out.reduce((n, s) => n + s.unfilteredTools, 0), query: q, serverId: wanted });
  }
  if (p[0] === 'mcp-tools' && p[1] === 'resources' && p.length === 2 && req.method === 'GET'){
    const wanted = String(u.searchParams.get('server_id') || '');
    const q = mcpFilterQuery(u);
    const servers = list.filter(x => x && x.enabled !== false && (!wanted || x.id === wanted));
    const out = await Promise.all(servers.map(async rec => {
      try {
        const all = await mcpClient.listServerResources(mcpConnConfig(rec));
        const allowed = all.filter(x => mcpClient.resourceAllowed(rec, x.uri));
        const resources = mcpFilterItems(q, allowed, x => [x.uri, x.name, x.title, x.description, x.mimeType]);
        return { id: rec.id, name: rec.name, transport: rec.transport, ok: true, resources, unfilteredResources: allowed.length, blocked: all.length - allowed.length, allowedResources: Array.isArray(rec.allowedResources) ? rec.allowedResources : [] };
      }
      catch (e) { return { id: rec.id, name: rec.name, transport: rec.transport, ok: false, resources: [], unfilteredResources: 0, error: String((e && e.message) || e) }; }
    }));
    const totalResources = out.reduce((n, s) => n + s.resources.length, 0);
    return send(res, 200, { servers: out, totalResources, unfilteredResources: out.reduce((n, s) => n + s.unfilteredResources, 0), query: q, serverId: wanted });
  }
  if (p[0] === 'mcp-tools' && p[1] === 'prompts' && p.length === 2 && req.method === 'GET'){
    const wanted = String(u.searchParams.get('server_id') || '');
    const q = mcpFilterQuery(u);
    const servers = list.filter(x => x && x.enabled !== false && (!wanted || x.id === wanted));
    const out = await Promise.all(servers.map(async rec => {
      try {
        const all = await mcpClient.listServerPrompts(mcpConnConfig(rec));
        const allowed = all.filter(x => mcpClient.promptAllowed(rec, x.name));
        const prompts = mcpFilterItems(q, allowed, x => [x.name, x.title, x.description, (Array.isArray(x.arguments) ? x.arguments.map(a => a && a.name).join(' ') : '')]);
        return { id: rec.id, name: rec.name, transport: rec.transport, ok: true, prompts, unfilteredPrompts: allowed.length, blocked: all.length - allowed.length, allowedPrompts: Array.isArray(rec.allowedPrompts) ? rec.allowedPrompts : [] };
      }
      catch (e) { return { id: rec.id, name: rec.name, transport: rec.transport, ok: false, prompts: [], unfilteredPrompts: 0, error: String((e && e.message) || e) }; }
    }));
    const totalPrompts = out.reduce((n, s) => n + s.prompts.length, 0);
    return send(res, 200, { servers: out, totalPrompts, unfilteredPrompts: out.reduce((n, s) => n + s.unfilteredPrompts, 0), query: q, serverId: wanted });
  }
  if (p[0] === 'mcp-tools' && p[1] === 'resource-templates' && p.length === 2 && req.method === 'GET'){
    const wanted = String(u.searchParams.get('server_id') || '');
    const q = mcpFilterQuery(u);
    const servers = list.filter(x => x && x.enabled !== false && (!wanted || x.id === wanted));
    const out = await Promise.all(servers.map(async rec => {
      try {
        const all = await mcpClient.listServerResourceTemplates(mcpConnConfig(rec));
        const resourceTemplates = mcpFilterItems(q, all, x => [x.uriTemplate, x.name, x.title, x.description, x.mimeType]);
        return { id: rec.id, name: rec.name, transport: rec.transport, ok: true, resourceTemplates, unfilteredResourceTemplates: all.length };
      }
      catch (e) { return { id: rec.id, name: rec.name, transport: rec.transport, ok: false, resourceTemplates: [], unfilteredResourceTemplates: 0, error: String((e && e.message) || e) }; }
    }));
    const totalResourceTemplates = out.reduce((n, s) => n + s.resourceTemplates.length, 0);
    return send(res, 200, { servers: out, totalResourceTemplates, unfilteredResourceTemplates: out.reduce((n, s) => n + s.unfilteredResourceTemplates, 0), query: q, serverId: wanted });
  }
  if (p[0] === 'mcp-servers' && p[1] === 'export' && p.length === 2 && req.method === 'GET'){
    // E137：导出可再次导入的 mcpServers 配置（仅管理员；含 headers/env，请妥善保管导出文件）
    const mcpServers = {};
    for (const rec of list){
      if (!rec || !rec.name) continue;
      let name = rec.name, n = 2;
      while (Object.prototype.hasOwnProperty.call(mcpServers, name)) name = rec.name + '-' + (n++);
      const cfg = { transport: rec.transport, enabled: rec.enabled !== false, timeoutMs: rec.timeoutMs || (rec.transport === 'stdio' ? 20000 : 15000) };
      if (rec.transport === 'stdio'){
        cfg.command = rec.command || '';
        cfg.args = Array.isArray(rec.args) ? rec.args.slice() : [];
        cfg.env = rec.env && typeof rec.env === 'object' && !Array.isArray(rec.env) ? rec.env : {};
        if (rec.cwd) cfg.cwd = rec.cwd;
      } else {
        cfg.url = rec.url || '';
        cfg.headers = rec.headers && typeof rec.headers === 'object' && !Array.isArray(rec.headers) ? rec.headers : {};
      }
      if (Array.isArray(rec.allowedTools) && rec.allowedTools.length) cfg.allowedTools = rec.allowedTools.slice();
      if (Array.isArray(rec.allowedResources) && rec.allowedResources.length) cfg.allowedResources = rec.allowedResources.slice();
      if (Array.isArray(rec.allowedPrompts) && rec.allowedPrompts.length) cfg.allowedPrompts = rec.allowedPrompts.slice();
      mcpServers[name] = cfg;
    }
    auditRecord({ actor: req._principal.username, method: 'MCP_SERVERS_EXPORT', path: '/mcp-servers/export', status: 200, target: Object.keys(mcpServers).join(',') });
    return send(res, 200, { ok: true, version: 1, exportedAt: new Date().toISOString(), count: Object.keys(mcpServers).length, mcpServers });
  }
  if (p[0] === 'mcp-servers' && p.length === 1 && req.method === 'GET'){
    const q = mcpFilterQuery(u);
    const status = String(u.searchParams.get('status') || 'all').trim().toLowerCase() || 'all';
    if (!['all','enabled','disabled','connected','error','idle'].includes(status)) return send(res, 400, { error: 'invalid status filter', code: 'MCP_FILTER_INVALID' });
    const statusOk = rec => {
      if (status === 'all') return true;
      if (status === 'disabled') return rec.enabled === false;
      if (rec.enabled === false) return false;
      if (status === 'enabled') return true;
      if (status === 'connected') return rec.lastStatus === 'ok';
      if (status === 'error') return rec.lastStatus === 'error';
      return rec.lastStatus !== 'ok' && rec.lastStatus !== 'error';
    };
    const matched = list.filter(rec => statusOk(rec) && mcpFilterMatch(q, [rec.name, rec.transport, rec.url, rec.command, (rec.args || []).join(' '), rec.lastError, (rec.tools || []).map(x => x && x.name).join(' '), (rec.allowedTools || []).join(' '), (rec.allowedResources || []).join(' '), (rec.allowedPrompts || []).join(' '), rec.serverInfo && rec.serverInfo.name, (Array.isArray(rec.toolPresets) ? rec.toolPresets : []).map(x => x && ((x.name || '') + ' ' + (x.tool || ''))).join(' ')]));
    return send(res, 200, { servers: matched.map(mcpServerView), total: list.length, matched: matched.length, query: q, status });
  }
  if (p[0] === 'mcp-servers' && p.length === 1 && req.method === 'POST'){
    let r; try { r = JSON.parse((await body(req, 64 * 1024)).toString('utf8')) || {}; } catch (e) { return send(res, e && e.code === 413 ? 413 : 400, { error: '请求格式无效' }); }
    let norm; try { norm = mcpClient.normalizeServerInput(r); } catch (e) { return send(res, 400, { error: String((e && e.message) || e) }); }
    const now = new Date().toISOString();
    let rec = r.id ? find(String(r.id)) : null;
    if (!rec){
      if (list.some(x => x && x.name === norm.name)) return send(res, 409, { error: '已存在同名 MCP 服务器：' + norm.name });
      rec = Object.assign({ id: 'mcp_' + crypto.randomBytes(6).toString('hex'), createdAt: now }, norm, {
        updatedAt: now, lastStatus: 'idle', lastError: '', lastCheckedAt: '', tools: [], toolCount: 0, capabilities: {}, resources: [], prompts: [], resourceTemplates: [], recentCalls: [], toolPresets: [],
      });
      list.push(rec);
    } else {
      Object.assign(rec, norm, { updatedAt: now, lastStatus: 'idle', lastError: '', lastCheckedAt: '', tools: [], toolCount: 0, capabilities: {}, resources: [], prompts: [], resourceTemplates: [], recentCalls: rec.recentCalls || [], toolPresets: Array.isArray(rec.toolPresets) ? rec.toolPresets : [] });
    }
    save();
    auditRecord({ actor: req._principal.username, method: 'MCP_SERVER_SAVE', path: '/mcp-servers', status: 200, target: rec.name, transport: rec.transport });
    return send(res, 200, { ok: true, server: mcpServerView(rec) });
  }
  if (p[0] === 'mcp-servers' && p[1] === 'import' && p.length === 2 && req.method === 'POST'){
    let r; try { r = JSON.parse((await body(req, 128 * 1024)).toString('utf8')) || {}; } catch (e) { return send(res, e && e.code === 413 ? 413 : 400, { error: '请求格式无效' }); }
    let items;
    try { items = mcpClient.parseImport(r.json !== undefined ? r.json : r); } catch (e) { return send(res, 400, { error: String((e && e.message) || e) }); }
    const now = new Date().toISOString();
    const added = [], skipped = [], errors = [];
    for (const it of items){
      if (it.error){ errors.push({ name: it.name, error: it.error }); continue; }
      if (list.some(x => x && x.name === it.name)){ skipped.push(it.name); continue; }
      const rec = Object.assign({ id: 'mcp_' + crypto.randomBytes(6).toString('hex'), createdAt: now, updatedAt: now, lastStatus: 'idle', lastError: '', lastCheckedAt: '', tools: [], toolCount: 0, capabilities: {}, resources: [], prompts: [], resourceTemplates: [], recentCalls: [], toolPresets: [] }, it);
      list.push(rec); added.push(it.name);
    }
    if (added.length){ save(); auditRecord({ actor: req._principal.username, method: 'MCP_SERVER_IMPORT', path: '/mcp-servers/import', status: 200, target: added.join(',') }); }
    return send(res, 200, { ok: true, added, skipped, errors, servers: list.map(mcpServerView) });
  }
  // E138：调用预设（按服务器保存工具 + 参数 JSON，可应用/更新/删除，供网页调工具复用）
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'presets' && p.length === 3 && req.method === 'GET'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP server not found', code: 'MCP_SERVER_NOT_FOUND' });
    const presets = mcpPresetsOf(rec).map(mcpPresetView);
    return send(res, 200, { ok: true, presets, count: presets.length, server: mcpServerView(rec) });
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'presets' && p.length === 3 && req.method === 'POST'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP server not found', code: 'MCP_SERVER_NOT_FOUND' });
    let r; try { r = JSON.parse((await body(req, 128 * 1024)).toString('utf8')) || {}; } catch (e) { return send(res, e && e.code === 413 ? 413 : 400, { error: '请求格式无效' }); }
    let norm;
    try { norm = mcpNormalizePresetInput(r); }
    catch (e) { return send(res, e && e.statusCode ? e.statusCode : 400, { error: String((e && e.message) || e), code: (e && e.code) || 'MCP_PRESET_INVALID' }); }
    if (!mcpClient.toolAllowed(rec, norm.tool)) return send(res, 403, { error: '工具未在允许列表中：' + norm.tool, code: 'MCP_TOOL_NOT_ALLOWED' });
    const presets = mcpPresetsOf(rec);
    const pid = r.id != null ? String(r.id) : '';
    let cur = null;
    if (pid){ cur = presets.find(x => x && x.id === pid) || null; if (!cur) return send(res, 404, { error: 'MCP preset not found', code: 'MCP_PRESET_NOT_FOUND' }); }
    else if (presets.length >= MCP_PRESET_MAX) return send(res, 409, { error: '每台服务器最多保存 ' + MCP_PRESET_MAX + ' 个调用预设', code: 'MCP_PRESET_LIMIT' });
    if (presets.some(x => x && x.id !== pid && String(x.name || '').toLowerCase() === norm.name.toLowerCase())) return send(res, 409, { error: '已存在同名调用预设：' + norm.name, code: 'MCP_PRESET_NAME_TAKEN' });
    const now = new Date().toISOString();
    let saved;
    if (cur){ cur.name = norm.name; cur.tool = norm.tool; cur.args = norm.args; cur.updatedAt = now; saved = cur; }
    else { saved = { id: 'mcp_p_' + crypto.randomBytes(5).toString('hex'), name: norm.name, tool: norm.tool, args: norm.args, createdAt: now, updatedAt: now }; presets.push(saved); }
    rec.updatedAt = now;
    save();
    auditRecord({ actor: req._principal.username, method: 'MCP_PRESET_SAVE', path: '/mcp-servers/' + p[1] + '/presets', status: 200, target: rec.name + ':' + saved.name, tool: saved.tool });
    return send(res, 200, { ok: true, created: !cur, preset: mcpPresetView(saved), presets: presets.map(mcpPresetView), count: presets.length, server: mcpServerView(rec) });
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'presets' && p[3] && p.length === 4 && req.method === 'DELETE'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP server not found', code: 'MCP_SERVER_NOT_FOUND' });
    const presets = mcpPresetsOf(rec);
    const ix = presets.findIndex(x => x && x.id === p[3]);
    if (ix < 0) return send(res, 404, { error: 'MCP preset not found', code: 'MCP_PRESET_NOT_FOUND' });
    const [removed] = presets.splice(ix, 1);
    rec.updatedAt = new Date().toISOString();
    save();
    auditRecord({ actor: req._principal.username, method: 'MCP_PRESET_DELETE', path: '/mcp-servers/' + p[1] + '/presets/' + p[3], status: 200, target: rec.name + ':' + String(removed && removed.name || '') });
    return send(res, 200, { ok: true, deleted: p[3], presets: presets.map(mcpPresetView), count: presets.length, server: mcpServerView(rec) });
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'calls' && p.length === 3 && req.method === 'GET'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP server not found', code: 'MCP_SERVER_NOT_FOUND' });
    const q = mcpFilterQuery(u);
    const status = String(u.searchParams.get('status') || 'all').trim().toLowerCase() || 'all';
    if (!['all','ok','failed'].includes(status)) return send(res, 400, { error: 'invalid status filter', code: 'MCP_FILTER_INVALID' });
    const all = Array.isArray(rec.recentCalls) ? rec.recentCalls : [];
    const calls = all.filter(c => {
      if (status === 'ok' && !c.ok) return false;
      if (status === 'failed' && c.ok) return false;
      return mcpFilterMatch(q, [c.tool, c.preset, c.code, c.error, c.ok ? 'ok success' : 'failed error']);
    });
    return send(res, 200, { calls, total: all.length, matched: calls.length, query: q, status, serverId: rec.id });
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'calls' && p.length === 3 && req.method === 'DELETE'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP server not found', code: 'MCP_SERVER_NOT_FOUND' });
    const cleared = Array.isArray(rec.recentCalls) ? rec.recentCalls.length : 0;
    rec.recentCalls = []; rec.updatedAt = new Date().toISOString();
    save();
    auditRecord({ actor: req._principal.username, method: 'MCP_CALLS_CLEAR', path: '/mcp-servers/' + p[1] + '/calls', status: 200, target: rec.name, cleared });
    return send(res, 200, { ok: true, cleared, server: mcpServerView(rec) });
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 2 && req.method === 'PATCH'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    let r; try { r = JSON.parse((await body(req, 8192)).toString('utf8')) || {}; } catch (e) { return send(res, 400, { error: '请求格式无效' }); }
    if (typeof r.enabled !== 'boolean') return send(res, 400, { error: 'enabled 必须是布尔值' });
    rec.enabled = r.enabled; rec.updatedAt = new Date().toISOString();
    save();
    auditRecord({ actor: req._principal.username, method: 'MCP_SERVER_TOGGLE', path: '/mcp-servers/' + p[1], status: 200, target: rec.name, enabled: rec.enabled });
    return send(res, 200, { ok: true, server: mcpServerView(rec) });
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 3 && p[2] === 'resources' && req.method === 'GET'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    if (rec.enabled === false) return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    try {
      const all = await mcpClient.listServerResources(mcpConnConfig(rec));
      const resources = all.filter(x => mcpClient.resourceAllowed(rec, x.uri));
      return send(res, 200, { ok: true, resources, blocked: all.length - resources.length, server: mcpServerView(rec) });
    }
    catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 3 && p[2] === 'resource-templates' && req.method === 'GET'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    if (rec.enabled === false) return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    try { const resourceTemplates = await mcpClient.listServerResourceTemplates(mcpConnConfig(rec)); return send(res, 200, { ok: true, resourceTemplates, server: mcpServerView(rec) }); }
    catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'resources' && p[3] === 'read' && p.length === 4 && req.method === 'POST'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    let r; try { r = JSON.parse((await body(req, 32768)).toString('utf8')) || {}; } catch (e) { return send(res, 400, { error: '请求格式无效' }); }
    if (!r.uri || typeof r.uri !== 'string') return send(res, 400, { error: '缺少资源 uri' });
    if (rec.enabled === false) return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    if (!mcpClient.resourceAllowed(rec, r.uri)) {
      auditRecord({ actor: req._principal.username, method: 'MCP_RESOURCE_READ', path: '/mcp-servers/' + p[1] + '/resources/read', status: 403, target: rec.name + ':' + r.uri, error: 'resource not allowed' });
      return send(res, 403, { error: '资源未在允许列表中：' + r.uri, code: 'MCP_RESOURCE_NOT_ALLOWED' });
    }
    try { const result = await mcpClient.readServerResource(mcpConnConfig(rec), r.uri); return send(res, 200, { ok: true, result }); }
    catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 3 && p[2] === 'prompts' && req.method === 'GET'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    if (rec.enabled === false) return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    try {
      const all = await mcpClient.listServerPrompts(mcpConnConfig(rec));
      const prompts = all.filter(x => mcpClient.promptAllowed(rec, x.name));
      return send(res, 200, { ok: true, prompts, blocked: all.length - prompts.length, server: mcpServerView(rec) });
    }
    catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'prompts' && p[3] === 'get' && p.length === 4 && req.method === 'POST'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    let r; try { r = JSON.parse((await body(req, 32768)).toString('utf8')) || {}; } catch (e) { return send(res, 400, { error: '请求格式无效' }); }
    if (!r.name || typeof r.name !== 'string') return send(res, 400, { error: '缺少提示词 name' });
    if (rec.enabled === false) return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    if (!mcpClient.promptAllowed(rec, r.name)) {
      auditRecord({ actor: req._principal.username, method: 'MCP_PROMPT_GET', path: '/mcp-servers/' + p[1] + '/prompts/get', status: 403, target: rec.name + ':' + r.name, error: 'prompt not allowed' });
      return send(res, 403, { error: '提示词未在允许列表中：' + r.name, code: 'MCP_PROMPT_NOT_ALLOWED' });
    }
    try { const result = await mcpClient.getServerPrompt(mcpConnConfig(rec), r.name, r.arguments || {}); return send(res, 200, { ok: true, result }); }
    catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p[2] === 'completion' && p.length === 3 && req.method === 'POST'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    if (rec.enabled === false) return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    let r; try { r = JSON.parse((await body(req, 16384)).toString('utf8')) || {}; } catch (e) { return send(res, 400, { error: '请求格式无效' }); }
    if (!r.name || typeof r.name !== 'string' || !r.argument || typeof r.argument !== 'string') return send(res, 400, { error: '需要提供提示词 name 与参数名 argument' });
    if (!mcpClient.promptAllowed(rec, r.name)) {
      auditRecord({ actor: req._principal.username, method: 'MCP_PROMPT_COMPLETE', path: '/mcp-servers/' + p[1] + '/completion', status: 403, target: rec.name + ':' + r.name, error: 'prompt not allowed' });
      return send(res, 403, { error: '提示词未在允许列表中：' + r.name, code: 'MCP_PROMPT_NOT_ALLOWED' });
    }
    try {
      const value = r.value == null ? '' : String(r.value);
      const result = await mcpClient.completeServerArgument(mcpConnConfig(rec), { type: 'ref/prompt', name: r.name }, { name: r.argument, value });
      return send(res, 200, { ok: true, prompt: r.name, argument: r.argument, completion: (result && result.completion) || { values: [], total: 0, hasMore: false }, result });
    }
    catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 2 && req.method === 'DELETE'){
    const ix = list.findIndex(x => x && x.id === p[1]);
    if (ix < 0) return send(res, 404, { error: 'MCP 服务器不存在' });
    const [removed] = list.splice(ix, 1);
    save();
    auditRecord({ actor: req._principal.username, method: 'MCP_SERVER_DELETE', path: '/mcp-servers/' + p[1], status: 200, target: removed.name });
    return send(res, 200, { ok: true, deleted: p[1] });
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 3 && p[2] === 'test' && req.method === 'POST'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    const now = new Date().toISOString();
    try {
      const result = await mcpClient.testServer(mcpConnConfig(rec));
      rec.lastStatus = 'ok'; rec.lastError = ''; rec.lastCheckedAt = now; rec.protocolVersion = result.protocolVersion || '';
      rec.serverInfo = result.serverInfo || {}; rec.tools = result.tools || []; rec.toolCount = rec.tools.length; rec.updatedAt = rec.updatedAt || now;
      rec.capabilities = result.capabilities || {}; rec.resources = result.resources || []; rec.prompts = result.prompts || []; rec.resourceTemplates = result.resourceTemplates || [];
      save();
      auditRecord({ actor: req._principal.username, method: 'MCP_SERVER_TEST', path: '/mcp-servers/' + p[1] + '/test', status: 200, target: rec.name, tools: rec.toolCount });
      return send(res, 200, { ok: true, transport: result.transport, protocolVersion: result.protocolVersion, serverInfo: result.serverInfo, instructions: result.instructions, capabilities: rec.capabilities, tools: rec.tools, resources: rec.resources, prompts: rec.prompts, resourceTemplates: rec.resourceTemplates, resourceError: result.resourceError || '', promptError: result.promptError || '', resourceTemplateError: result.resourceTemplateError || '', server: mcpServerView(rec) });
    } catch (e) {
      const msg = String((e && e.message) || e);
      rec.lastStatus = 'error'; rec.lastError = msg; rec.lastCheckedAt = now;
      save();
      auditRecord({ actor: req._principal.username, method: 'MCP_SERVER_TEST', path: '/mcp-servers/' + p[1] + '/test', status: 502, target: rec.name, error: msg.slice(0, 200) });
      return send(res, 200, { ok: false, error: msg, server: mcpServerView(rec) });
    }
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 3 && p[2] === 'tools' && req.method === 'GET'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    try {
      const tools = await mcpClient.listServerTools(mcpConnConfig(rec));
      return send(res, 200, { ok: true, tools, server: mcpServerView(rec) });
    } catch (e) { return send(res, 502, { error: String((e && e.message) || e) }); }
  }
  if (p[0] === 'mcp-servers' && p[1] && p.length === 3 && p[2] === 'call' && req.method === 'POST'){
    const rec = find(p[1]); if (!rec) return send(res, 404, { error: 'MCP 服务器不存在' });
    let r; try { r = JSON.parse((await body(req, 256 * 1024)).toString('utf8')) || {}; } catch (e) { return send(res, e && e.code === 413 ? 413 : 400, { error: '请求格式无效' }); }
    if (!r.tool || typeof r.tool !== 'string') return send(res, 400, { error: '缺少 tool 名称' });
    const toolName = r.tool;
    const presetForCall = r.presetId != null && r.presetId !== '' ? mcpPresetsOf(rec).find(x => x && x.id === String(r.presetId) && x.tool === toolName) : null;
    const presetEntry = presetForCall ? { preset: presetForCall.name } : {};
    if (rec.enabled === false) {
      mcpRecordCall(rec, Object.assign({ tool: toolName }, presetEntry, { ok: false, ms: 0, code: 'MCP_SERVER_DISABLED', error: '服务器已停用' }));
      save();
      auditRecord({ actor: req._principal.username, method: 'MCP_TOOL_CALL', path: '/mcp-servers/' + p[1] + '/call', status: 409, target: rec.name + ':' + toolName, error: 'server disabled' });
      return send(res, 409, { error: 'MCP 服务器已停用：' + rec.name, code: 'MCP_SERVER_DISABLED' });
    }
    if (!mcpClient.toolAllowed(rec, toolName)) {
      mcpRecordCall(rec, Object.assign({ tool: toolName }, presetEntry, { ok: false, ms: 0, code: 'MCP_TOOL_NOT_ALLOWED', error: '工具未在允许列表中' }));
      save();
      auditRecord({ actor: req._principal.username, method: 'MCP_TOOL_CALL', path: '/mcp-servers/' + p[1] + '/call', status: 403, target: rec.name + ':' + toolName, error: 'tool not allowed' });
      return send(res, 403, { error: '工具未在允许列表中：' + toolName, code: 'MCP_TOOL_NOT_ALLOWED' });
    }
    const args = (r.arguments && typeof r.arguments === 'object' && !Array.isArray(r.arguments)) ? r.arguments : {};
    const started = Date.now();
    try {
      const out = await mcpClient.callServerTool(mcpConnConfig(rec), toolName, args);
      const ms = Date.now() - started;
      rec.lastStatus = out.ok ? 'ok' : 'error'; rec.lastError = out.ok ? '' : '工具返回 isError'; rec.lastCheckedAt = new Date().toISOString();
      mcpRecordCall(rec, Object.assign({ tool: toolName }, presetEntry, { ok: !!out.ok, ms }, out.ok ? {} : { code: 'MCP_TOOL_ERROR', error: '工具返回 isError' }));
      save();
      auditRecord({ actor: req._principal.username, method: 'MCP_TOOL_CALL', path: '/mcp-servers/' + p[1] + '/call', status: 200, target: rec.name + ':' + toolName });
      return send(res, 200, { ok: out.ok, result: out.result });
    } catch (e) {
      const msg = String((e && e.message) || e);
      const ms = Date.now() - started;
      rec.lastStatus = 'error'; rec.lastError = msg; rec.lastCheckedAt = new Date().toISOString();
      mcpRecordCall(rec, Object.assign({ tool: toolName }, presetEntry, { ok: false, ms, code: 'MCP_CALL_FAILED', error: msg.slice(0, 200) }));
      save();
      auditRecord({ actor: req._principal.username, method: 'MCP_TOOL_CALL', path: '/mcp-servers/' + p[1] + '/call', status: 502, target: rec.name + ':' + toolName, error: msg.slice(0, 200) });
      return send(res, 502, { error: msg });
    }
  }
  return send(res, 404, { error: 'not found' });
}

/* ── 主服务 ───────────────────────────────────────────── */
async function handleRequest(req, res) {
  res.setHeader('Access-Control-Allow-Origin', ORIGIN);
  res.setHeader('Access-Control-Allow-Headers', 'Authorization,Content-Type,Range,Depth,Destination,Overwrite,Timeout,Lock-Token,If,If-Match,If-None-Match,If-Range,Content-Range,X-Vault-Token');
  res.setHeader('Access-Control-Allow-Methods', 'GET,HEAD,POST,PUT,PATCH,DELETE,OPTIONS,PROPFIND,MKCOL,MOVE,COPY,LOCK,UNLOCK,PROPPATCH');
  res.setHeader('Access-Control-Expose-Headers', 'Accept-Ranges,Content-Range,Content-Length,ETag,DAV,Lock-Token,X-Yunshu-Rev,X-Download-Ack-Token');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  res.setHeader('Permissions-Policy', 'camera=(), microphone=(), geolocation=()');
  res.setHeader('X-Permitted-Cross-Domain-Policies', 'none');
  // E99：API/认证响应默认禁止共享与浏览器缓存；静态页、下载、缩略图等路由在 writeHead 中显式覆盖。
  res.setHeader('Cache-Control', 'no-store');
  const requestId = 'r' + Date.now().toString(36) + '-' + crypto.randomBytes(4).toString('hex');
  res.setHeader('X-Request-Id', requestId);
  res.once('finish', () => {
    if (res.statusCode >= 400){
      const q = String(req.url || '');
      pushRecentError({ requestId, method:req.method || 'GET', path:q.split('?')[0].slice(0, 160), status:res.statusCode });
    }
  });
  if (req.socket.encrypted || String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim() === 'https') res.setHeader('Strict-Transport-Security', 'max-age=31536000');
  const u = new URL(req.url, 'http://x');
  if (req.method === 'OPTIONS'){
    if (/^\/dav(\/|$)/.test(u.pathname)) res.setHeader('DAV', '1, 2');
    res.writeHead(204, { 'Cache-Control': 'no-store' });
    return res.end();
  }
  const p = u.pathname.split('/').filter(Boolean);
  const authReadOnly = ['GET','HEAD','OPTIONS'].includes(String(req.method || 'GET').toUpperCase());
  // 只填一个地址的 AI 客户端无法设置 Authorization 头：/mcp 支持 ?token=<令牌>（也接受 ?key=）
  const mcpQueryAuth = (p[0] === 'mcp' && p.length === 1) ? (u.searchParams.get('token') || u.searchParams.get('key') || '').trim() : '';
  // 常见 AI 客户端兼容：Bearer 大小写/多空格、裸令牌 Authorization、X-API-Key / X-Yunshu-Token
  const rawAuthHeader = String(req.headers.authorization || '').trim();
  const headerAuth = rawAuthHeader ? rawAuthHeader.replace(/^bearer\s+/i, '').trim() : '';
  const altHeaderAuth = String(req.headers['x-api-key'] || req.headers['x-yunshu-token'] || '').trim();
  const auth = headerAuth || altHeaderAuth || (authReadOnly ? (u.searchParams.get('token') || '') : '') || mcpQueryAuth;

  /* 公开端点：健康检查 / 分享 / 静态首页 */
  if (p[0] === 'health' && req.method === 'GET') return send(res, 200, {
    ok: true, name: 'yunshu', version: 8, release: RELEASE,
    accessMode: ACCESS_MODE, publicMode: PUBLIC_MODE, publicName: PUBLIC_NAME,
    uptime: Math.round(process.uptime()),
    features: { dedup: true, zip: true, share: true, incremental: true, range: true, resume: true, personalSpaces:!PUBLIC_MODE, publicDrop:PUBLIC_MODE, mcp:!PUBLIC_MODE, downloadQueue:true, durableDownloads:true, rangeDownloads:true, downloadAck:true, searchIndex:true, searchHighlight:true, shareComments:true, shareEdit:true, shareLoginGate:true, notifications:true, transferControls:true, downloadQueuePrune:true, searchRebuild:true, activityLedger:!PUBLIC_MODE, activityFilters:!PUBLIC_MODE, activityClear:!PUBLIC_MODE, appTokens:!PUBLIC_MODE, webdavTokens:!PUBLIC_MODE, uploadPartSize:true, davQuota:true, shareHub:!PUBLIC_MODE, sharePause:true, commentReply:true, commentCenter:!PUBLIC_MODE, auditQuery:!PUBLIC_MODE, approvals:!PUBLIC_MODE, approvalFlow:!PUBLIC_MODE, trashCenter:!PUBLIC_MODE, trashPurge:!PUBLIC_MODE, notifCenter:!PUBLIC_MODE, notifManage:!PUBLIC_MODE, palette2:true, paletteGlobal:!PUBLIC_MODE, transferCenter:true, transferPolicy:!PUBLIC_MODE, transferStats:!PUBLIC_MODE },
  });

  if (p[0] === 's' && p[1] && (req.method === 'GET' || req.method === 'POST' || req.method === 'PUT' || (req.method === 'HEAD' && p[2] === 'content'))){
    /* E53: 浏览器直接打开 /s/<slug>（或 /s/<slug>/view）时跳转到真人分享页；
       JSON API 客户端（Accept 不含 text/html）仍得到原有 JSON 内容。 */
    if (req.method === 'GET' && ((p.length === 2 && /text\/html/i.test(String(req.headers.accept || ''))) || (p.length === 3 && p[2] === 'view'))){
      const qs = new URLSearchParams();
      qs.set('share', p[1]);
      const codeParam = u.searchParams.get('code');
      if (codeParam) qs.set('code', codeParam);
      res.writeHead(302, { Location: '/?' + qs.toString(), 'Cache-Control': 'no-store', 'Vary': 'Accept' });
      return res.end();
    }
    /* 公开分享响应一律不缓存：暂停/恢复、访问计数、留言回复和统计都要求每次实时读取 */
    res.setHeader('Cache-Control', 'no-store');
    if (!validShareSlug(p[1])) return send(res,404,{error:'分享不存在或已过期'});
    const shSlug = p[1];
    const rawSh = shares()[shSlug];
    if (rawSh && rawSh.paused) return send(res, 410, { error:'分享已暂停', code:'SHARE_PAUSED', paused:true });
    let sh = shareValid(rawSh);
    if (!sh) return send(res, 404, { error: '分享不存在或已过期' });
    if (!PUBLIC_MODE && sh.requireLogin && !sessionOf(req, u)){
      return send(res, 401, { error:'请先登录后访问', code:'login-required', loginRequired:true });
    }
    /* 提取码暴力破解防护：先限速后验码（限流期间正确码也拦）
       per-IP 8 次/分 + per-slug 20 次/10 分 */
    const ip0 = (req.socket && req.socket.remoteAddress) || '?', t0 = Date.now();
    const r0 = (fails.get(ip0) || []).filter(t => t0 - t < 60000);
    const s0 = (shareFails.get(shSlug) || []).filter(t => t0 - t < 600000);
    if (r0.length >= 8 || s0.length >= 20) return send(res, 429, { error: 'too many attempts' });
    if (!shareAuth(u, sh)){
      /* 未携带提取码只是打开分享页/触发输入码界面的正常前置请求，不计入暴力破解次数；
         只有实际提交了错误提取码才计入，避免同一出口连续打开多个加密分享被误限流。 */
      if (String(u.searchParams.get('code') || '') !== ''){
        r0.push(t0); fails.set(ip0, r0);
        s0.push(t0); shareFails.set(shSlug, s0);
      }
      return send(res, 401, { error: 'code', message: '需要提取码' });
    }
    shareFails.delete(shSlug);
    if (!p[2]){
      if (req.method !== 'GET') return send(res, 405, { error:'method not allowed' });
      /* E43: 访问次数在写锁内原子累加；超过上限返回 410，不泄露文件列表 */
      const access = await withDbWriteLock(() => {
        const live = db.shares[shSlug];
        if (!shareValid(live)) return { invalid:true };
        const max = Math.max(0, Number(live.maxAccess) || 0);
        const count = Math.max(0, Number(live.accessCount) || 0);
        if (max > 0 && count >= max) return { limited:true, max };
        shareStatsFor(shSlug, { ...live, accessCount:count });
        live.accessCount = count + 1;
        live.lastAccess = new Date().toISOString();
        recordShareEvent(shSlug, 'view', { label:'访问分享' });
        save();
        return { share:live, count:live.accessCount, max };
      });
      if (access.invalid) return send(res, 404, { error:'分享不存在或已过期' });
      if (access.limited) return send(res, 410, { error:'分享访问次数已达上限', code:'access-limit', maxAccess:access.max });
      sh = access.share;
      const items = sh.perm === 'drop' ? [] : shareItems(sh.slug).map(it => ({
        id: it.id, name: it.name, kind: it.kind, size: it.size || 0,
        modified: it.modified, mime: it.mime || null, parent: it.parent,
        hasContent: !!(it.hasContent), path: sharePath(it, sh.ownerId || 'admin', sh.ids),
        etag: itemEtag(it),
      }));
      const dropTarget = sh.perm === 'drop' && Array.isArray(sh.ids) && sh.ids.length === 1 && db.items[sh.ids[0]]
        ? { id: sh.ids[0], name: db.items[sh.ids[0]].name } : null;
      const commentsEnabled = sh.perm !== 'drop' && sh.allowComments !== false;
      const commentCount = Array.isArray(sh.comments) ? sh.comments.length : 0;
      const comments = commentsEnabled ? (Array.isArray(sh.comments) ? sh.comments.slice(-100) : []) : [];
      const dropCfg = e79DropApplyConfig(sh, {});
      const dropClosedState = e79DropClosedState(sh);
      const dropActive = sh.perm === 'drop' ? e79DropActiveCount(sh) : 0;
      return send(res, 200, {
        slug: sh.slug, name: sh.name || '云枢分享', perm: sh.perm || 'download',
        requireLogin: !!sh.requireLogin || (!PUBLIC_MODE && !!sh.requireLogin),
        codeRequired: !!sh.code, expires: sh.expires || null,
        accessCount: access.count, maxAccess: access.max,
        remaining: access.max > 0 ? Math.max(0, access.max - access.count) : null,
        drop: sh.perm === 'drop', dropTarget, dropMaxBytes: sh.perm === 'drop' ? e79DropEffectiveMax(sh) : Math.min(MAX_FILE, 64 * 1024 * 1024),
        dropTitle: sh.perm === 'drop' ? dropCfg.dropTitle : '', dropInstructions: sh.perm === 'drop' ? dropCfg.dropInstructions : '',
        dropGuestInfo: dropCfg.dropGuestInfo, dropRequireGuestName: sh.perm === 'drop' ? dropCfg.dropRequireGuestName : false,
        dropMaxFiles: dropCfg.dropMaxFiles, dropDeadline: dropCfg.dropDeadline,
        dropClosed: sh.perm === 'drop' ? dropClosedState.closed : false, dropClosedReason: sh.perm === 'drop' ? dropClosedState.reason : null,
        dropCount: dropActive, dropRemaining: dropCfg.dropMaxFiles > 0 ? Math.max(0, dropCfg.dropMaxFiles - dropActive) : null,
        commentsEnabled, comments, commentCount,
        items,
      });
    }
    /* E47 分享留言：访客可在查看/下载分享页留言；投递分享与已关闭留言的分享拒绝。 */
    if (p[2] === 'comments' && req.method === 'POST' && p.length === 3){
      if (sh.perm === 'drop') return send(res, 403, { error:'该分享不支持留言', code:'comments-disabled' });
      if (sh.allowComments === false) return send(res, 403, { error:'分享者已关闭留言', code:'comments-disabled' });
      if (!/application\/json/i.test(String(req.headers['content-type'] || ''))) return send(res, 415, { error:'expecting application/json' });
      const ipc = (req.socket && req.socket.remoteAddress) || '?', nowc = Date.now();
      const hits = (shareCommentHits.get(ipc) || []).filter(t => nowc - t < 60000);
      if (hits.length >= 30) return send(res, 429, { error:'留言过于频繁，请稍后再试' });
      shareCommentHits.set(ipc, [...hits, nowc]);
      let r;
      try{ r = JSON.parse((await body(req, 16 * 1024)).toString('utf8')) || {}; }
      catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'留言格式无效' }); }
      if (!r || typeof r !== 'object' || Array.isArray(r)) return send(res, 400, { error:'留言格式无效' });
      let name = String(r.name || '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim();
      const text = String(r.text || '').replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '').trim();
      if ([...name].length > 40) name = [...name].slice(0, 40).join('');
      if (!name) name = '访客';
      const len = [...text].length;
      if (!len) return send(res, 400, { error:'留言内容不能为空' });
      if (len > 500) return send(res, 400, { error:'留言内容不能超过 500 字' });
      let saved = null, count = 0;
      try{
        await withDbWriteLock(() => {
          const live = db.shares[shSlug];
          if (!shareValid(live)) throw Object.assign(new Error('分享不存在或已过期'), { code:404 });
          if (live.perm === 'drop') throw Object.assign(new Error('该分享不支持留言'), { code:403 });
          if (live.allowComments === false) throw Object.assign(new Error('分享者已关闭留言'), { code:403 });
          if (!Array.isArray(live.comments)) live.comments = [];
          if (live.comments.length >= 500) throw Object.assign(new Error('留言数量已达上限'), { code:409 });
          shareStatsFor(shSlug, live);
          const comment = { id:'sc' + crypto.randomBytes(8).toString('hex'), name, text, created:new Date().toISOString() };
          live.comments.push(comment);
          recordShareEvent(shSlug, 'comment', { actor:name, label:'访客留言' });
          const ownerId = String(live.ownerId || 'admin');
          const firstItem = Array.isArray(live.ids) && live.ids.length === 1 ? db.items[live.ids[0]] : null;
          const shareTitle = live.name || (firstItem ? firstItem.name : '分享链接');
          recordActivity(ownerId, 'comment', {
            actor:name, ...(Array.isArray(live.ids) && live.ids.length === 1 ? { itemId:live.ids[0] } : {}),
            name:shareTitle,
            kind:firstItem ? firstItem.kind : 'share',
            detail:{ commentId:comment.id, chars:len, perm:live.perm || 'download' },
          });
          pushNotification(ownerId, { type:'comment', actor:name, name:shareTitle, share:shSlug, shareName:shareTitle,
            ...(Array.isArray(live.ids) && live.ids.length === 1 ? { itemId:live.ids[0] } : {}) });
          save(); saved = comment; count = live.comments.length;
        });
      }catch(e){ return send(res, e && e.code ? e.code : 500, { error:String(e.message || '留言失败') }); }
      auditRecord({ actor:'share:' + shSlug, method:'SHARE_COMMENT', path:'/s/' + shSlug + '/comments', status:201, owner:String(sh.ownerId || 'admin'), chars:len });
      return send(res, 201, { ok:true, comment:saved, commentCount:count });
    }
/* E43/E79: 投递链接只接收文件，不返回分享内文件列表；支持收集说明、访客姓名/附言、截止、关闭、份数上限、单文件上限与提交台账。 */
    if (p[2] === 'upload' && req.method === 'POST'){
      if (sh.perm !== 'drop') return send(res, 403, { error:'该分享不允许上传' });
      const targetId = Array.isArray(sh.ids) && sh.ids.length === 1 ? sh.ids[0] : '';
      const folder = targetId && db.items[targetId];
      const owner = String(sh.ownerId || 'admin');
      if (!folder || folder.kind !== 'folder' || trashBlocked(folder, owner) || !itemOwnedBy(folder, owner)) {
        return send(res, 409, { error:'接收文件夹已不可用', code:'DROP_TARGET_GONE' });
      }
      const closedNow = e79DropClosedState(sh);
      if (closedNow.closed) return send(res, 410, { error:closedNow.reason === 'deadline' ? '投递已截止' : '投递已关闭', code:'DROP_CLOSED', reason:closedNow.reason });
      const maxFilesNow = e79DropMaxFiles(sh);
      if (maxFilesNow > 0 && e79DropActiveCount(sh) >= maxFilesNow) return send(res, 409, { error:'投递份数已达上限', code:'DROP_FULL', maxFiles:maxFilesNow });
      const maxBytesNow = e79DropEffectiveMax(sh);
      const guestInfoOn = sh.dropGuestInfo !== false;
      const guestName0 = guestInfoOn ? e79CollectText(u.searchParams.get('guestName') || '', 40) : '';
      const guestNoteRaw = guestInfoOn ? String(u.searchParams.get('guestNote') || '').replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '').trim() : '';
      if ([...guestNoteRaw].length > 200) return send(res, 400, { error:'访客附言不能超过 200 字', code:'DROP_NOTE_TOO_LONG' });
      const guestNote = e79CollectText(guestNoteRaw, 200);
      if (sh.dropRequireGuestName && !guestName0) return send(res, 400, { error:'请填写访客姓名', code:'DROP_GUEST_NAME_REQUIRED' });
      const guestName = guestName0 || '访客';
      const declared = Number(req.headers['content-length'] || 0);
      if (declared > maxBytesNow) return send(res, 413, { error:'投递文件超过单文件大小上限', maxBytes:maxBytesNow, code:'DROP_TOO_LARGE' });
      let rawName = String(u.searchParams.get('name') || req.headers['x-filename'] || '').trim();
      rawName = path.basename(rawName).replace(/[\x00-\x1f\x7f\\/:*?"<>|]/g, '_').trim().slice(0, 180);
      if (!validName(rawName)) return send(res, 400, { error:'文件名无效' });
      let buf;
      try{ buf = await body(req, maxBytesNow + 1); }
      catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'投递文件读取失败或超过单文件大小上限', maxBytes:maxBytesNow, code:'DROP_TOO_LARGE' }); }
      if (!buf || !buf.length) return send(res, 400, { error:'空文件不能投递' });
      if (buf.length > maxBytesNow) return send(res, 413, { error:'投递文件超过单文件大小上限', maxBytes:maxBytesNow, code:'DROP_TOO_LARGE' });
      const id = 'f' + crypto.randomBytes(12).toString('hex');
      const targetAbs = path.join(BLOBS, safe(id));
      const tmpAbs = targetAbs + '.drop.' + process.pid + '.' + crypto.randomBytes(4).toString('hex') + '.tmp';
      try{ fs.writeFileSync(tmpAbs, buf, { mode:0o600 }); }
      catch(e){ return send(res, 500, { error:'投递写入失败' }); }
      let finalName = rawName, submissionOut = null;
      try{
        await withDbWriteLock(() => {
          const liveShare = db.shares[shSlug];
          if (!liveShare || !shareValid(liveShare) || liveShare.perm !== 'drop') throw Object.assign(new Error('分享已失效'), { statusCode:410, code:'DROP_SHARE_GONE' });
          const liveClosed = e79DropClosedState(liveShare);
          if (liveClosed.closed) throw Object.assign(new Error(liveClosed.reason === 'deadline' ? '投递已截止' : '投递已关闭'), { statusCode:410, code:'DROP_CLOSED' });
          const liveMaxFiles = e79DropMaxFiles(liveShare);
          if (liveMaxFiles > 0 && e79DropActiveCount(liveShare) >= liveMaxFiles) throw Object.assign(new Error('投递份数已达上限'), { statusCode:409, code:'DROP_FULL' });
          if (liveShare.dropRequireGuestName && !guestName0) throw Object.assign(new Error('请填写访客姓名'), { statusCode:400, code:'DROP_GUEST_NAME_REQUIRED' });
          const liveMaxBytes = e79DropEffectiveMax(liveShare);
          if (buf.length > liveMaxBytes) throw Object.assign(new Error('投递文件超过单文件大小上限'), { statusCode:413, code:'DROP_TOO_LARGE' });
          if (used(undefined, owner) + buf.length > quotaFor(owner)) throw Object.assign(new Error('空间不足'), { statusCode:413, code:'DROP_QUOTA' });
          const liveFolder = db.items[targetId];
          if (!liveFolder || liveFolder.kind !== 'folder' || trashBlocked(liveFolder, owner) || !itemOwnedBy(liveFolder, owner)) throw Object.assign(new Error('接收文件夹已不可用'), { statusCode:409, code:'DROP_TARGET_GONE' });
          const names = new Set(Object.values(db.items).filter(it => itemOwnedBy(it, owner) && it.parent === targetId && !it.trashed).map(it => it.name));
          if (names.has(finalName)){
            const dot = finalName.lastIndexOf('.');
            const stem = dot > 0 ? finalName.slice(0, dot) : finalName, ext = dot > 0 ? finalName.slice(dot) : '';
            let n = 2; while (names.has(stem + ' (' + n + ')' + ext) && n < 1000) n++;
            finalName = stem + ' (' + n + ')' + ext;
          }
          fs.renameSync(tmpAbs, targetAbs);
          const nowIso = new Date().toISOString();
          db.items[id] = {
            id, ownerId:owner, name:finalName, kind:kindOf(finalName), parent:targetId,
            size:buf.length, modified:nowIso, owner:'我', hasContent:true,
            mime:mimeOf(finalName), _rev:bumpRevision(owner),
          };
          const sub = { id:'ds' + crypto.randomBytes(8).toString('hex'), guestName, guestNote, itemId:id, name:finalName, size:buf.length, created:nowIso, removedAt:null };
          if (!Array.isArray(liveShare.submissions)) liveShare.submissions = [];
          liveShare.submissions.push(sub);
          if (liveShare.submissions.length > 5000) liveShare.submissions.splice(0, liveShare.submissions.length - 5000);
          recordShareEvent(shSlug, 'upload', { actor:guestName, name:finalName, label:'上传文件' });
          recordActivity(owner, 'upload', {
            actor:guestName, itemId:id, name:finalName, kind:db.items[id].kind, size:buf.length,
            detail:{ via:'drop', folder:liveFolder.name, guestName, guestNote:guestNote.slice(0, 200), submissionId:sub.id },
          });
          pushNotification(owner, { type:'drop', actor:guestName, name:finalName, itemId:id, size:buf.length,
            share:shSlug, shareName:liveShare.dropTitle || liveShare.name || liveFolder.name || '公开投递', guestName, guestNote:guestNote.slice(0, 200) });
          save();
          auditRecord({ actor:'share:' + shSlug, method:'SHARE_DROP_UPLOAD', path:'/s/' + shSlug + '/upload', status:201, owner, size:buf.length, guest:guestName });
          submissionOut = { id:sub.id, itemId:id, guestName:sub.guestName, guestNote:sub.guestNote, name:sub.name, size:sub.size, created:sub.created };
        });
      }catch(e){
        try{ fs.unlinkSync(tmpAbs); }catch(e2){}
        const st = (e && e.statusCode) || 500;
        return send(res, st, { error:String((e && e.message) || '投递失败'), code:(e && e.code) || 'DROP_ERROR' });
      }
      setImmediate(() => indexHash(id));
      return send(res, 201, { ok:true, name:finalName, size:buf.length, submission:submissionOut });
    }
    /* E54：访客整包下载。复用既有零依赖 zipWrite 流式输出，按分享内相对路径归档；
       沿用提取码/限速/有效期校验，只读与投递分享不可下载。 */
    if (p[2] === 'zip' && p.length === 3 && req.method === 'GET'){
      if ((sh.perm || 'download') !== 'download') return send(res, 403, { error:'该分享仅可在线查看，不能下载' });
      const ownerId = String(sh.ownerId || 'admin');
      const used = new Set(), entries = [];
      let totalBytes = 0, fileCount = 0;
      const claim = (name, isDir) => {
        const key = String(name || 'file').replace(/\/+$/, '') || 'file';
        let cand = key, n = 2;
        while (used.has(cand)){
          const slash = key.lastIndexOf('/'), dir = slash >= 0 ? key.slice(0, slash + 1) : '', base = key.slice(slash + 1);
          const dot = isDir ? -1 : base.lastIndexOf('.');
          const stem = dot > 0 ? base.slice(0, dot) : base, ext = dot > 0 ? base.slice(dot) : '';
          cand = dir + stem + ' (' + n + ')' + ext; n++;
        }
        used.add(cand);
        return cand;
      };
      for (const it of shareItems(sh.slug)){
        const rel = sharePath(it, ownerId, sh.ids).split('/').filter(Boolean).map(zipName).join('/');
        const rawName = rel ? rel + '/' + zipName(it.name) : zipName(it.name);
        if (it.kind === 'folder'){
          if (entries.length >= 10000) return send(res, 413, { error:'分享内容条目过多，无法打包' });
          entries.push({ name: claim(rawName, true), isDir:true, mtime:new Date(it.modified || Date.now()) });
          continue;
        }
        const abs = path.join(BLOBS, safe(it.id));
        if (!it.hasContent || !fs.existsSync(abs)) continue;
        let st; try{ st = fs.statSync(abs); }catch(e){ continue; }
        if (!st.isFile()) continue;
        totalBytes += st.size;
        if (totalBytes > ZIP_LIMIT) return send(res, 413, { error:'打包内容超过 ZIP 大小限制' });
        if (entries.length >= 10000) return send(res, 413, { error:'分享内容条目过多，无法打包' });
        entries.push({ name: claim(rawName, false), isDir:false, abs, size:st.size, mtime:new Date(it.modified || Date.now()) });
        fileCount++;
      }
      if (!fileCount) return send(res, 404, { error:'没有可下载的文件内容' });
      const zipFileName = (zipName(String(sh.name || '云枢分享').trim() || '云枢分享').replace(/\.zip$/i, '') || '云枢分享') + '.zip';
      let zipGone = null;
      await withDbWriteLock(() => {
        const live = db.shares[shSlug];
        if (!live) zipGone = 'missing';
        else if (live.paused) zipGone = 'paused';
        else if (!shareValid(live)) zipGone = 'gone';
        else if ((live.perm || 'download') !== 'download') zipGone = 'forbidden';
        if (zipGone) return;
        recordShareEvent(shSlug, 'download', { label:'打包下载', name:zipFileName });
        save();
      });
      if (zipGone === 'paused') return send(res, 410, { error:'分享已暂停', code:'SHARE_PAUSED', paused:true });
      if (zipGone === 'forbidden') return send(res, 403, { error:'该分享仅可在线查看，不能下载' });
      if (zipGone) return send(res, 404, { error:'分享不存在或已过期' });
      res.writeHead(200, {
        'Content-Type': 'application/zip',
        'Content-Disposition': "attachment; filename*=UTF-8''" + encodeURIComponent(zipFileName),
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
      });
      try{ await zipWrite(res, entries); }
      catch(e){ try{ res.destroy(e); }catch(_){} }
      return;
    }
    if (p[2] === 'content' && p[3]){
      if (!validId(p[3])) return send(res,404,{error:'not found'});
      /* E116：投递分享只接收上传，不暴露目标文件夹内已有文件内容（含下载改投递后的旧链接）。 */
      if (sh.perm === 'drop') return send(res, 403, { error:'投递分享不提供文件内容访问', code:'DROP_NO_CONTENT' });
      const id = p[3];
      if (req.method === 'PUT'){
        if (sh.perm !== 'edit') return send(res, 403, { error:'该分享不允许在线编辑', code:'share-not-editable' });
        /* E117：分享在线编辑按 IP 限速（30 次/分钟），避免匿名访客刷版本/通知/磁盘写入。 */
        const ipe = (req.socket && req.socket.remoteAddress) || '?', nowe = Date.now();
        const editHits = (shareEditHits.get(ipe) || []).filter(t => nowe - t < 60000);
        if (editHits.length >= 30) return send(res, 429, { error:'编辑过于频繁，请稍后再试', code:'EDIT_RATE_LIMITED' });
        shareEditHits.set(ipe, [...editHits, nowe]);
        let raw;
        try{ raw = await body(req, E64_EDIT_MAX + 1); }
        catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'内容读取失败' }); }
        if (raw.length > E64_EDIT_MAX) return send(res, 413, { error:'document too large (max 2 MiB)', code:'TOO_LARGE' });
        if (raw.includes(0)) return send(res, 400, { error:'text contains NUL byte' });
        const ifMatch = String(req.headers['if-match'] || '').trim();
        let result, conflict = null, quarantined = false;
        try{
          result = await withDbWriteLock(async () => {
            const live = db.shares[shSlug];
            if (!live || !shareValid(live)) throw Object.assign(new Error('分享不存在或已过期'), { code:404 });
            if (live.perm !== 'edit') throw Object.assign(new Error('该分享不允许在线编辑'), { code:403 });
            const liveItems = shareItems(shSlug);
            const rec = liveItems.find(it => it.id === id);
            if (!rec) throw Object.assign(new Error('not found'), { code:404 });
            if (rec.kind === 'folder' || rec.trashed) throw Object.assign(new Error('not found'), { code:404 });
            /* E117：隔离文件禁止经分享在线编辑写回（与属主 PUT /files/:id/content 一致）。 */
            if (rec.quarantine){ quarantined = true; return null; }
            if (!e64TextName(rec.name) && !/^text\//i.test(String(rec.mime || ''))) throw Object.assign(new Error('该文件不是可在线编辑的文本格式'), { code:415 });
            const ownerId = String(live.ownerId || 'admin');
            if (ifMatch && !ifMatchForItem(ifMatch, rec)){
              conflict = { error:'文件已被他人更新', code:'EDIT_CONFLICT', etag:itemEtag(rec), current:{ size:Number(rec.size || 0), modified:rec.modified || null, etag:itemEtag(rec) } };
              return null;
            }
            const out = Buffer.from(raw.toString('utf8').replace(/^\uFEFF/, ''), 'utf8');
            const oldSize = Number(rec.size || 0);
            const target = path.join(BLOBS, id);
            const oldHad = !!rec.hasContent && fs.existsSync(target);
            const snapshotBytes = VERSION_MAX && oldHad ? oldSize : 0;
            const projected = used(null, ownerId) - (oldHad ? oldSize : 0) + out.length + snapshotBytes;
            if (projected > quotaFor(ownerId)) throw Object.assign(new Error('quota exceeded'), { code:413 });
            const temp = target + '.e66.tmp';
            let snap = null;
            try{
              fs.writeFileSync(temp, out, { mode:0o600 });
              if (oldHad) snap = await snapshotCurrent(id, rec);
              fs.renameSync(temp, target); fsyncDirectorySync(path.dirname(target));
            }catch(e){ try{ fs.unlinkSync(temp); }catch(e2){}; throw e; }
            rec.size = out.length; rec.hasContent = true;
            rec.mime = e64TextMime(rec.name) || rec.mime || 'text/plain; charset=utf-8';
            rec.modified = new Date().toISOString(); rec._rev = bumpRevision(ownerId);
            dropThumbOnContentChange(id, rec); /* E117：分享编辑覆盖内容后清理旧缩略图 */
            const shareTitle = live.name || rec.name || '分享链接';
            recordActivity(ownerId, 'edit', {
              actor:'分享访客', itemId:id, name:rec.name, kind:rec.kind, size:out.length,
              detail:{ previousSize:oldSize, versioned:!!snap, via:'share', share:shSlug },
            });
            pushNotification(ownerId, { type:'share_edit', actor:'分享访客', name:rec.name, itemId:id, size:out.length, share:shSlug, shareName:shareTitle });
            save();
            return { ok:true, item:{ id:rec.id, name:rec.name, size:rec.size, modified:rec.modified, kind:rec.kind }, etag:itemEtag(rec),
              version:snap ? { id:snap.id, size:snap.size, created:snap.created } : null };
          });
        }catch(e){
          const c = e && e.code ? e.code : 500;
          return send(res, [400,403,404,409,413,415].includes(c) ? c : 500, { error:String(e.message || '保存失败') });
        }
        if (quarantined) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        if (conflict) return send(res, 409, conflict);
        setImmediate(() => indexHash(id));
        res.setHeader('ETag', result.etag);
        auditRecord({ actor:'share:' + shSlug, method:'SHARE_EDIT', path:'/s/' + shSlug + '/content/' + id, status:200, owner:String(sh.ownerId || 'admin'), size:result.item.size });
        return send(res, 200, result);
      }
      if (req.method !== 'GET' && req.method !== 'HEAD') return send(res, 405, { error:'method not allowed' });
      const allow = shareItems(sh.slug).some(it => it.id === id);
      if (!allow) return send(res, 404, { error: 'not found' });
      const isDl = sh.perm === 'download' && u.searchParams.get('download') === '1';
      if (isDl && req.method === 'GET'){
        const rec = shareItems(sh.slug).find(it => it.id === id);
        await withDbWriteLock(() => {
          const live = db.shares[shSlug];
          if (!live || !shareValid(live)) return;
          recordShareEvent(shSlug, 'download', { label:'下载文件', name:rec ? rec.name : id });
          save();
        });
      }
      return serveBlob(req, res, id, isDl);
    }
    return send(res, 404, { error: 'not found' });
  }

  /* ── 登录与后台（公开入口 + 会话鉴权） ─────────────── */
  if (p[0] === 'auth'){
    if (p[1] === 'announcements' && req.method === 'GET'){
      const nowMs = Date.now();
      const list = (Array.isArray(db.announcements) ? db.announcements : []).filter(a => a && a.active !== false && (!a.expiresAt || Date.parse(a.expiresAt) > nowMs)).sort((a,b) => String(b.created || '').localeCompare(String(a.created || ''))).slice(0, 5).map(a => ({ id:a.id, text:a.text, level:a.level || 'info', created:a.created, expiresAt:a.expiresAt || null }));
      return send(res, 200, { announcements:list, now:nowMs });
    }
    /* 登录状态：公开，用来决定页面显示登录页还是后台 */
    if (p[1] === 'session' && req.method === 'GET'){
      if (PUBLIC_MODE){
        return send(res, 200, {
          authenticated: true, publicMode: true, user: PUBLIC_NAME, email: null, role: 'editor',
          isAdmin: false, adminUser: '', adminEmail: '', tokenHint: '', injectToken: false,
          publicName: PUBLIC_NAME, accountMode: 'public-drop',
          emailAuth: { registrationEnabled:false, emailConfigured:false, captchaConfigured:false, otpLoginEnabled:false, siteKey:'' },
          expiresIn: 0,
        });
      }
      const s = sessionOf(req, u);
      return send(res, 200, {
        authenticated: !!s,
        user: s ? s.user : null,
        email: s ? (s.userId && s.userId !== 'admin' ? ((db.users[s.userId] && db.users[s.userId].email) || null) : (normalizeEmail(CFG.adminEmail) || null)) : null,
        role: s ? (s.role || 'admin') : null,
        isAdmin: !!(s && (s.role || 'admin') === 'admin'),
        adminUser: ADMIN_USER,       // 兼容迁移用户名
        adminEmail: normalizeEmail(CFG.adminEmail),
        tokenHint: '',
        injectToken: !!CFG.injectToken,
        emailAuth: (()=>{const c=emailConfigPublic();return { registrationEnabled:c.registrationReady, emailConfigured:c.emailConfigured, captchaConfigured:c.captchaConfigured, otpLoginEnabled:c.otpLoginEnabled, siteKey:c.turnstileSiteKey }; })(),
        expiresIn: s ? Math.max(0, SESSION_TTL - (Date.now() - s.created)) : 0,
      });
    }
    /* E34：持久化设备会话管理；设备列表仅返回当前账户会话，不返回 Cookie/SID。 */
    if (p[1] === 'devices'){
      const me=currentMemberSession(req,u);
      if(!me)return send(res,401,{error:'请使用成员邮箱账户登录后管理设备'});
      if(req.method!=='GET'&&!authCsrfAllowed(req))return send(res,403,{error:'CSRF: origin mismatch'});
      if(p.length===2&&req.method==='GET'){
        const devices=listAccountSessions(me.account.id).map(record=>publicDeviceSession(record,me.session.sidKey));
        devices.sort((a,b)=>Number(b.seen)-Number(a.seen));
        return send(res,200,{devices,current:me.session.sessionId||null,sessionCount:devices.length,knownDevices:(me.account.securityDevices||[]).length,storage:'persistent',maxSessionsPerAccount:MAX_SESSIONS_PER_ACCOUNT});
      }
      if(p.length===3&&p[2]==='revoke-others'&&req.method==='POST'){
        const count=revokeAccountSessions(me.account.id,me.session.sidKey);
        auditRecord({actor:me.account.email,method:'SESSIONS_REVOKE_OTHERS',path:'/auth/devices/revoke-others',status:200,ip:(req.socket && req.socket.remoteAddress) || '?',count});
        return send(res,200,{ok:true,revoked:count});
      }
      if(p.length===3&&p[2]==='revoke-all'&&req.method==='POST'){
        const count=revokeAccountSessions(me.account.id);
        clearSessionCookie(res);auditRecord({actor:me.account.email,method:'SESSIONS_REVOKE_ALL',path:'/auth/devices/revoke-all',status:200,ip:(req.socket && req.socket.remoteAddress) || '?',count});
        return send(res,200,{ok:true,revoked:count});
      }
      if(p.length===3&&req.method==='DELETE'){
        const revoked=findAndRevokeAccountSession(me.account.id,p[2]);
        if(!revoked.removed)return send(res,404,{error:'设备会话不存在或已失效'});
        if(revoked.sidKey===me.session.sidKey)clearSessionCookie(res);
        auditRecord({actor:me.account.email,method:'SESSION_REVOKE',path:'/auth/devices/'+p[2],status:204,ip:(req.socket && req.socket.remoteAddress) || '?',current:revoked.sidKey===me.session.sidKey});
        return send(res,204);
      }
      return send(res,405,{error:'method not allowed'});
    }
    /* E33：邮箱换绑必须同时证明旧邮箱、新邮箱和当前密码的控制权。 */
    if(p[1]==='email'&&p[2]==='change'&&p[3]==='send-code'&&req.method==='POST'){
      const me=currentMemberSession(req,u);if(!me)return send(res,401,{error:'请先登录成员账户'});
      if(!authCsrfAllowed(req))return send(res,403,{error:'CSRF: origin mismatch'});
      let r={};try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const pIp=(req.socket && req.socket.remoteAddress) || '?', pKey=String(me.account.id||'')+'|'+pIp;
      if(passwordActionBlocked('email-change',pKey))return send(res,429,{error:'密码尝试过于频繁，请 5 分钟后再试',code:'PASSWORD_ACTION_LIMITED'});
      if(!verifyPassword(String(r.currentPassword||''),me.account)){passwordActionFailed('email-change',pKey);return send(res,401,{error:'当前密码不正确'});}
      passwordActionClear('email-change',pKey);
      if(!me.account.email||!me.account.emailVerified)return send(res,409,{error:'当前账户没有已验证邮箱，暂不支持自助换绑'});
      const stage=String(r.stage||''),newEmail=normalizeEmail(r.newEmail||'');
      if(!['old','new'].includes(stage))return send(res,400,{error:'验证阶段无效'});
      let target=me.account.email,purpose='email_change_old';
      if(stage==='new'){
        if(!validEmail(newEmail)||newEmail===normalizeEmail(me.account.email))return send(res,400,{error:'请输入不同且有效的新邮箱地址'});
        if(normalizeEmail(CFG.adminEmail)&&newEmail===normalizeEmail(CFG.adminEmail))return send(res,409,{error:'该邮箱为管理员保留邮箱'});
        const occupied=accountByEmail(newEmail),nameCollision=Object.values(db.users||{}).find(a=>String(a.username||'').toLowerCase()===newEmail&&a.id!==me.account.id);if((occupied&&occupied.id!==me.account.id)||nameCollision)return send(res,409,{error:'新邮箱已被其他账户使用'});
        target=newEmail;purpose='email_change_new';
      }
      if(!CFG.emailApiKey||!CFG.emailFrom)return send(res,503,{error:'邮件服务尚未配置'});
      try{await issueAuthFlowCode(purpose,target,(req.socket && req.socket.remoteAddress) || '?');}
      catch(e){return send(res,e.status||502,{error:e.status?e.message:'验证码邮件发送失败，请稍后重试'});}
      auditRecord({actor:me.account.email,method:stage==='old'?'EMAIL_CHANGE_OLD_CODE':'EMAIL_CHANGE_NEW_CODE',path:'/auth/email/change/send-code',status:200,ip:(req.socket && req.socket.remoteAddress) || '?'});
      return send(res,200,{ok:true,expiresIn:600,resendAfter:60,message:'验证码已发送，请检查邮箱'});
    }
    if(p[1]==='email'&&p[2]==='change'&&p.length===3&&req.method==='POST'){
      const me=currentMemberSession(req,u);if(!me)return send(res,401,{error:'请先登录成员账户'});
      if(!authCsrfAllowed(req))return send(res,403,{error:'CSRF: origin mismatch'});
      let r={};try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const oldEmail=normalizeEmail(me.account.email||''),newEmail=normalizeEmail(r.newEmail||''),oldCode=String(r.oldCode||'').trim(),newCode=String(r.newCode||'').trim();
      const pIp=(req.socket && req.socket.remoteAddress) || '?', pKey=String(me.account.id||'')+'|'+pIp;
      if(passwordActionBlocked('email-change',pKey))return send(res,429,{error:'密码尝试过于频繁，请 5 分钟后再试',code:'PASSWORD_ACTION_LIMITED'});
      if(!verifyPassword(String(r.currentPassword||''),me.account)){passwordActionFailed('email-change',pKey);return send(res,401,{error:'当前密码不正确'});}
      passwordActionClear('email-change',pKey);
      if(!me.account.emailVerified||!validEmail(newEmail)||newEmail===oldEmail)return send(res,400,{error:'邮箱信息无效或未完成当前邮箱验证'});
      if(!/^\d{6}$/.test(oldCode)||!/^\d{6}$/.test(newCode))return send(res,400,{error:'请输入两组 6 位验证码'});
      if(normalizeEmail(CFG.adminEmail)&&newEmail===normalizeEmail(CFG.adminEmail))return send(res,409,{error:'该邮箱为管理员保留邮箱'});
      const occupied=accountByEmail(newEmail),nameCollision=Object.values(db.users||{}).find(a=>String(a.username||'').toLowerCase()===newEmail&&a.id!==me.account.id);if((occupied&&occupied.id!==me.account.id)||nameCollision)return send(res,409,{error:'新邮箱已被其他账户使用'});
      const codeError=consumeDurableOtpPair('email_change_old',oldEmail,oldCode,'email_change_new',newEmail,newCode);
      if(codeError)return send(res,400,{error:codeError});
      me.account.email=newEmail;me.account.username=newEmail;me.account.emailVerified=true;me.account.emailVerifiedAt=new Date().toISOString();me.account.emailChangedAt=new Date().toISOString();
      const revoked=revokeAccountSessions(me.account.id);
      save();clearSessionCookie(res);
      auditRecord({actor:newEmail,method:'EMAIL_CHANGE',path:'/auth/email/change',status:200,previousEmail:oldEmail,ip:(req.socket && req.socket.remoteAddress) || '?',revokedSessions:revoked});
      const note=`你的云枢网盘账户邮箱已更换。\n时间：${new Date().toISOString()}\n原邮箱：${oldEmail}\n新邮箱：${newEmail}\n来源 IP：${(req.socket && req.socket.remoteAddress) || '?'}\n\n如果不是本人操作，请尽快联系管理员。`;
      sendSecurityNotice(oldEmail,'云枢网盘：账户邮箱已变更',note).catch(e=>auditRecord({actor:newEmail,method:'SECURITY_NOTICE_FAILED',path:'/auth/notice',status:502,reason:String(e.message||e).slice(0,160)}));
      sendSecurityNotice(newEmail,'云枢网盘：新邮箱绑定成功',note).catch(e=>auditRecord({actor:newEmail,method:'SECURITY_NOTICE_FAILED',path:'/auth/notice',status:502,reason:String(e.message||e).slice(0,160)}));
      return send(res,200,{ok:true,email:newEmail,revokedSessions:revoked,message:'邮箱已更换，所有设备已退出，请使用新邮箱重新登录'});
    }
    /* E31：公开邮箱注册配置与验证码流程 */
    if (p[1] === 'config' && req.method === 'GET') { const c=emailConfigPublic(); return send(res,200,{registrationEnabled:c.registrationReady,emailConfigured:c.emailConfigured,captchaConfigured:c.captchaConfigured,otpLoginEnabled:c.otpLoginEnabled,siteKey:c.turnstileSiteKey}); }
    if (p[1] === 'register' && p[2] === 'send-code' && req.method === 'POST'){
      const ip=(req.socket && req.socket.remoteAddress) || '?'; let r={}; try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const email=normalizeEmail(r.email);
      if(!CFG.registrationEnabled)return send(res,403,{error:'当前暂未开放自助注册'});
      if(!validEmail(email))return send(res,400,{error:'请输入有效邮箱地址'});
      if(normalizeEmail(CFG.adminEmail) && email===normalizeEmail(CFG.adminEmail))return send(res,409,{error:'该邮箱为管理员保留邮箱'});
      if(!CFG.emailApiKey||!CFG.emailFrom||!CFG.turnstileSiteKey||!CFG.turnstileSecretKey)return send(res,503,{error:'邮箱服务或人机验证尚未完成配置'});
      const human=await verifyHuman(r.captchaToken,ip); if(!human.ok)return send(res,400,{error:human.reason});
      if(accountByEmail(email)||accountByName(email))return send(res,409,{error:'该邮箱已注册或与旧账户标识冲突，请直接登录或联系管理员'});
      const reservation=authChallengeStart('register',email,ip,{perEmail:3,perIp:8});
      if(reservation.error)return send(res,reservation.status,{error:reservation.error});
      try{await sendRegistrationCode(email,reservation.code);authChallengeActivate(reservation.key,reservation.digest);}catch(e){authChallengeRemove(reservation.key,reservation.digest);auditRecord({actor:'unknown',method:'REGISTER_CODE_SEND',path:'/auth/register/send-code',status:502,ip});return send(res,502,{error:'验证码邮件发送失败，请检查邮件服务配置'});}
      auditRecord({actor:'unknown',method:'REGISTER_CODE_SEND',path:'/auth/register/send-code',status:200,ip}); return send(res,200,{ok:true,expiresIn:600,resendAfter:60});
    }
    if (p[1] === 'register' && !p[2] && req.method === 'POST'){
      const ip=(req.socket && req.socket.remoteAddress) || '?'; let r={}; try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const email=normalizeEmail(r.email), password=String(r.password||''), code=String(r.code||'').trim();
      if(!CFG.registrationEnabled)return send(res,403,{error:'当前暂未开放自助注册'});
      if(!validEmail(email))return send(res,400,{error:'请输入有效邮箱地址'});
      if(normalizeEmail(CFG.adminEmail) && email===normalizeEmail(CFG.adminEmail))return send(res,409,{error:'该邮箱为管理员保留邮箱'});
      if(password.length<10||password.length>256)return send(res,400,{error:'密码长度需为 10–256 个字符'});
      if(!/^\d{6}$/.test(code))return send(res,400,{error:'请输入 6 位邮箱验证码'});
      if(!recordAuthLimit('register-attempt-ip',ip,60*60*1000,10))return send(res,429,{error:'注册尝试过于频繁，请稍后再试'});
      const human=await verifyHuman(r.captchaToken,ip); if(!human.ok)return send(res,400,{error:human.reason});
      if(accountByEmail(email)||accountByName(email))return send(res,409,{error:'该邮箱已注册或与旧账户标识冲突，请直接登录'});
      const codeError=consumeDurableOtp('register',email,code);if(codeError)return send(res,codeError.includes('次数过多')?429:400,{error:codeError});
      const id=newAccountId(),salt=crypto.randomBytes(16).toString('hex'),quotaBytes=2*1024**3;
      const account={id,username:email,email,role:'editor',quotaBytes,salt,passwordHash:passwordDigest(password,salt),enabled:true,emailVerified:true,emailVerifiedAt:new Date().toISOString(),created:new Date().toISOString(),lastLogin:new Date().toISOString()};
      db.users[id]=account;
      const createdSession=createAccountSession(req,{id,user:email,role:'editor'},account,r.deviceId,{notify:false}); save();
      const secure=!!req.socket.encrypted||String(req.headers['x-forwarded-proto']||'').split(',')[0].trim()==='https'; setSessionCookie(res,createdSession.sid,Math.floor(SESSION_TTL/1000),secure);
      auditRecord({actor:email,method:'REGISTER',path:'/auth/register',status:201,ip,role:'editor'});
      return send(res,201,{ok:true,user:email,role:'editor',expiresIn:SESSION_TTL});
    }
    /* E32/E40：已验证邮箱的一次性登录与密码重置。邮件服务是硬前提；Turnstile 配置后强制校验，未配置则依赖邮箱/IP 双限流。 */
    if ((p[1] === 'login' && p[2] === 'send-code' || p[1] === 'password' && p[2] === 'reset' && p[3] === 'send-code') && req.method === 'POST'){
      const purpose=p[1]==='login'?'login':'reset', ip=(req.socket && req.socket.remoteAddress) || '?'; let r={};
      try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const email=normalizeEmail(r.email);
      if(!validEmail(email))return send(res,400,{error:'请输入有效邮箱地址'});
      if(!CFG.emailApiKey||!CFG.emailFrom)return send(res,503,{error:'邮件服务尚未配置，请管理员在后台「邮件与验证码」中完成配置'});
      if(CFG.turnstileSiteKey&&CFG.turnstileSecretKey){
        const human=await verifyHuman(r.captchaToken,ip);if(!human.ok)return send(res,400,{error:human.reason});
      }
      const account=accountByEmail(email);
      const adminEmail=normalizeEmail(CFG.adminEmail);
      const adminLogin=purpose==='login'&&!!adminEmail&&email===adminEmail;
      // 对外统一响应，避免通过接口枚举已注册邮箱；仅对启用且已验证邮箱的账户或管理员邮箱发送邮件。
      if(adminLogin||(account&&account.enabled!==false&&account.emailVerified)){
        try{await issueAuthFlowCode(purpose,email,ip);}catch(e){return send(res,e.status||502,{error:e.status?e.message:'验证码邮件发送失败，请稍后重试'});}
      }else{
        if(!recordAuthLimit('opaque-auth-send-ip',ip,3600000,8))return send(res,429,{error:'请求过于频繁，请稍后再试'});
      }
      return send(res,200,{ok:true,message:'如果该邮箱已验证且账户可用，验证码邮件将很快送达',expiresIn:600,resendAfter:60});
    }
    if (p[1] === 'login' && p[2] === 'code' && req.method === 'POST'){
      const ip=(req.socket && req.socket.remoteAddress) || '?';if(loginBlocked(ip))return send(res,429,{error:'尝试过于频繁，请 5 分钟后再试'});
      let r={};try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const email=normalizeEmail(r.email),code=String(r.code||'').trim();if(!validEmail(email)||!/^\d{6}$/.test(code))return send(res,400,{error:'邮箱或验证码格式无效'});
      const err=consumeAuthFlowCode('login',email,code);if(err){loginFailed(ip);return send(res,401,{error:err});}
      const adminEmail=normalizeEmail(CFG.adminEmail);
      const adminLogin=!!adminEmail&&email===adminEmail;
      const account=adminLogin?null:accountByEmail(email);
      if(!adminLogin&&(!account||account.enabled===false||!account.emailVerified)){loginFailed(ip);return send(res,401,{error:'邮箱或验证码不正确，或账户不可用'});}
      const principal=adminLogin?{id:'admin',user:adminEmail,role:'admin'}:{id:account.id,user:email,role:account.role||'viewer'};
      const createdSession=createAccountSession(req,principal,account,r.deviceId);
      if(account){account.lastLogin=new Date().toISOString();save();}
      const secure=!!req.socket.encrypted||String(req.headers['x-forwarded-proto']||'').split(',')[0].trim()==='https';setSessionCookie(res,createdSession.sid,Math.floor(SESSION_TTL/1000),secure);
      auditRecord({actor:email,method:'LOGIN_OTP',path:'/auth/login/code',status:200,ip,role:principal.role});return send(res,200,{ok:true,user:email,role:principal.role,expiresIn:SESSION_TTL});
    }
    if (p[1] === 'password' && p[2] === 'reset' && !p[3] && req.method === 'POST'){
      let r={};try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
      const email=normalizeEmail(r.email),code=String(r.code||'').trim(),password=String(r.newPassword||'');
      if(!validEmail(email)||!/^\d{6}$/.test(code))return send(res,400,{error:'邮箱或验证码格式无效'});
      if(password.length<10||password.length>256)return send(res,400,{error:'新密码长度需为 10–256 个字符'});
      const err=consumeAuthFlowCode('reset',email,code);if(err)return send(res,400,{error:err});
      const account=accountByEmail(email);if(!account||account.enabled===false||!account.emailVerified)return send(res,400,{error:'账户不可用，请联系管理员'});
      const salt=crypto.randomBytes(16).toString('hex');account.salt=salt;account.passwordHash=passwordDigest(password,salt);account.passwordChangedAt=new Date().toISOString();save();
      revokeAccountSessions(account.id); revokeApiTokensForOwner(account.id); save();
      auditRecord({actor:email,method:'PASSWORD_RESET',path:'/auth/password/reset',status:200,ip:(req.socket && req.socket.remoteAddress) || '?',role:account.role});
      sendSecurityNotice(email,'云枢网盘：账户密码已重置',`你的云枢网盘账户密码已重置。\n时间：${new Date().toISOString()}\n来源 IP：${(req.socket && req.socket.remoteAddress) || '?'}\n\n如果不是本人操作，请立即联系管理员。`).catch(e=>auditRecord({actor:email,method:'SECURITY_NOTICE_FAILED',path:'/auth/notice',status:502,reason:String(e.message||e).slice(0,160)}));
      return send(res,200,{ok:true,message:'密码已重置，请使用新密码登录'});
    }
    /* 登录：邮箱 + 密码；旧账号在绑定邮箱前暂保留用户名迁移入口 */
    if (p[1] === 'login' && req.method === 'POST'){
      const ip = (req.socket && req.socket.remoteAddress) || '?';
      if (loginBlocked(ip)){ auditRecord({ actor:'unknown', method:'LOGIN', path:'/auth/login', status:429, ip }); return send(res, 429, { error: '尝试过于频繁，请 5 分钟后再试' }); }
      let r = {};
      try{ r = JSON.parse(await body(req, 4096)) || {}; }catch (e) { return send(res, 400, { error: 'bad request' }); }
      const user = String(r.email || r.user || ADMIN_USER).trim();
      const emailInput = normalizeEmail(r.email || '');
      const pass = String(r.token || r.password || '');
      let account = emailInput ? accountByEmail(emailInput) : (CFG.allowLegacyUsernameLogin ? accountByName(user) : null);
      if (!emailInput && account && account.email) account = null; // 已绑定邮箱的账户禁止继续使用旧用户名登录
      let principal = null;
      if (account){
        if (account.enabled !== false && verifyPassword(pass, account)) principal = { id:account.id, user:account.email || account.username, role:account.role || 'viewer' };
      }else if (normalizeEmail(CFG.adminEmail) && emailInput === normalizeEmail(CFG.adminEmail) && TOKEN && same(pass, TOKEN)){
        principal = { id:'admin', user:normalizeEmail(CFG.adminEmail), role:'admin' };
      }else if (!normalizeEmail(CFG.adminEmail) && user.toLowerCase() === ADMIN_USER.toLowerCase() && TOKEN && same(pass, TOKEN)){
        principal = { id:'admin', user:ADMIN_USER, role:'admin' };
      }
      if (!principal){
        loginFailed(ip);
        auditRecord({ actor:user || 'unknown', method:'LOGIN', path:'/auth/login', status:401, ip });
        return send(res, 401, { error: '用户名或密码/令牌不正确，或账户已停用' });
      }
      const totpRec = totpRecord(principal.id, false);
      if (totpRec && totpRec.enabled){
        const code = String(r.totp || '').trim();
        if (!code){ loginFailed(ip); return send(res, 401, { error:'需要输入双因素验证码', code:'TOTP_REQUIRED', totpRequired:true }); }
        const prevStep = Number(totpRec.lastUsedStep) || 0;
        const totpStep = verifyTotp(totpRec.secret, code, prevStep);
        let passed = totpStep !== null;
        let replay = false;
        if (!passed && /^\d{6}$/.test(code)){
          const anyStep = verifyTotp(totpRec.secret, code, -1);
          replay = anyStep !== null && anyStep <= prevStep;
        }
        if (!passed && !replay && /^[A-Za-z0-9-]{8,16}$/.test(code)){ passed = consumeRecovery(totpRec, code); if (passed) save(); }
        if (replay){ loginFailed(ip); auditRecord({ actor:principal.user, method:'LOGIN_TOTP', path:'/auth/login', status:401, ip, code:'TOTP_REPLAY' }); return send(res, 401, { error:'双因素验证码已使用，请等待下一个验证码', code:'TOTP_REPLAY', totpRequired:true }); }
        if (!passed){ loginFailed(ip); auditRecord({ actor:principal.user, method:'LOGIN_TOTP', path:'/auth/login', status:401, ip }); return send(res, 401, { error:'双因素验证码不正确', code:'TOTP_INVALID', totpRequired:true }); }
        if (totpStep !== null){ totpRec.lastUsedStep = Math.max(prevStep, totpStep); save(); }
      }
      const createdSession = createAccountSession(req,principal,account,r.deviceId);
      if (account){ account.lastLogin = new Date().toISOString(); save(); }
      const secure = !!req.socket.encrypted || String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim() === 'https';
      setSessionCookie(res, createdSession.sid, Math.floor(SESSION_TTL / 1000), secure);
      auditRecord({ actor:principal.user, method:'LOGIN', path:'/auth/login', status:200, ip, role:principal.role });
      return send(res, 200, { ok: true, user: principal.user, role:principal.role, expiresIn: SESSION_TTL });
    }
/* E79-A：通行密钥 Passkey（WebAuthn）无密码登录与账户安全中心管理 */
    if ((p[1] === 'passkey' || p[1] === 'passkeys') && !PUBLIC_MODE){
      const pkIp = (req.socket && req.socket.remoteAddress) || '?';
      const rely = e79PkRely(req);
      if (p[1] === 'passkey' && p[2] === 'login' && p[3] === 'options' && p.length === 4 && req.method === 'POST'){
        let r = {};
        try{ const raw = await body(req, 4096); r = raw && raw.length ? (JSON.parse(raw.toString('utf8')) || {}) : {}; }
        catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        let ownerHint = null;
        const emailIn = normalizeEmail(r.email || '');
        if (emailIn){
          const acc = accountByEmail(emailIn);
          if (acc && acc.enabled !== false) ownerHint = acc.id;
          else if (normalizeEmail(CFG.adminEmail) && emailIn === normalizeEmail(CFG.adminEmail)) ownerHint = 'admin';
        }
        const challenge = e79PkIssueChallenge('login', ownerHint, rely);
        let allowCredentials = [];
        if (ownerHint){
          allowCredentials = e79PasskeysOfOwner(ownerHint).slice(0, 32).map(pk => ({ type:'public-key', id:pk.id, transports:Array.isArray(pk.transports) ? pk.transports.slice(0, 4) : [] }));
        }
        return send(res, 200, { challenge, rpId:rely.rpId, timeout:300000, userVerification:'preferred', allowCredentials });
      }
      if (p[1] === 'passkey' && p[2] === 'login' && p[3] === 'verify' && p.length === 4 && req.method === 'POST'){
        if (loginBlocked(pkIp)){ auditRecord({ actor:'unknown', method:'LOGIN_PASSKEY', path:'/auth/passkey/login/verify', status:429, ip:pkIp }); return send(res, 429, { error:'尝试过于频繁，请 5 分钟后再试' }); }
        let r; try{ r = JSON.parse((await body(req, 64 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        try{
          const c = e79PkCredentialPayload(r);
          if (c.type !== 'public-key') throw e79PkErr('凭据类型无效', 'PASSKEY_BAD_TYPE', 400);
          if (!c.id) throw e79PkErr('缺少凭据 ID', 'PASSKEY_BAD_ENCODING', 400);
          const cd = e79PkClientData(c, 'webauthn.get', rely);
          const ch = e79PkTakeChallenge(cd.challenge);
          if (ch.kind !== 'login') throw e79PkErr('挑战类型不匹配', 'PASSKEY_CHALLENGE', 400);
          if (ch.rpId !== rely.rpId || !e79PkCheckOrigin(cd.cd.origin, rely)) throw e79PkErr('通行密钥来源校验失败', 'PASSKEY_BAD_ORIGIN', 400);
          const credKey = e79PkB64u(e79PkB64uDec(c.id));
          const pk = db.passkeys && db.passkeys[credKey];
          if (!pk) throw e79PkErr('该设备尚未注册通行密钥', 'PASSKEY_UNKNOWN', 401);
          if (ch.ownerId && String(pk.ownerId || 'admin') !== String(ch.ownerId)) throw e79PkErr('通行密钥与账户不匹配', 'PASSKEY_OWNER_MISMATCH', 401);
          const authData = e79PkB64uDec(c.authenticatorData);
          const ad = e79PkAuthData(authData);
          const expectedRp = crypto.createHash('sha256').update(ch.rpId).digest();
          if (ad.rpIdHash.length !== 32 || !ad.rpIdHash.equals(expectedRp)) throw e79PkErr('通行密钥 RP 标识不匹配', 'PASSKEY_BAD_RP', 401);
          if (!(ad.flags & 0x01)) throw e79PkErr('通行密钥未完成用户验证', 'PASSKEY_UV_REQUIRED', 401);
          const clientHash = crypto.createHash('sha256').update(cd.cdBytes).digest();
          const sig = e79PkB64uDec(c.signature);
          if (!e79PkVerifySig(Number(pk.alg), Buffer.concat([authData, clientHash]), pk.publicKey, sig)) throw e79PkErr('通行密钥签名校验失败', 'PASSKEY_BAD_SIGNATURE', 401);
          const prevCount = Number(pk.counter) || 0;
          if (prevCount > 0 && ad.signCount <= prevCount) throw e79PkErr('检测到通行密钥计数器异常，已拒绝登录', 'PASSKEY_COUNTER', 401);
          const target = e79PkPrincipalForOwner(pk.ownerId);
          if (!target) throw e79PkErr('账户已停用', 'PASSKEY_DISABLED', 403);
          pk.counter = Math.max(prevCount, ad.signCount); pk.lastUsedAt = new Date().toISOString();
          if (target.account) target.account.lastLogin = pk.lastUsedAt;
          save();
          const createdSession = createAccountSession(req, { id:target.id, user:target.user, role:target.role }, target.account, r.deviceId);
          const secure = !!req.socket.encrypted || String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim() === 'https';
          setSessionCookie(res, createdSession.sid, Math.floor(SESSION_TTL / 1000), secure);
          auditRecord({ actor:target.user, method:'LOGIN_PASSKEY', path:'/auth/passkey/login/verify', status:200, ip:pkIp, role:target.role, newDevice:!!createdSession.newDevice });
          return send(res, 200, { ok:true, user:target.user, role:target.role, expiresIn:SESSION_TTL });
        }catch(e){
          loginFailed(pkIp);
          const st = (e && e.statusCode) || 400;
          auditRecord({ actor:'unknown', method:'LOGIN_PASSKEY', path:'/auth/passkey/login/verify', status:st, ip:pkIp, code:(e && e.code) || 'PASSKEY_ERROR' });
          return send(res, st, { error:String((e && e.message) || e || '通行密钥登录失败'), code:(e && e.code) || 'PASSKEY_ERROR' });
        }
      }
      if (p[1] === 'passkeys'){
        const s = sessionOf(req, u);
        if (!s || req._appToken) return send(res, 401, { error:'请先登录后管理通行密钥' });
        const pkOwner = e79PkSessionOwner(s);
        if (!pkOwner) return send(res, 403, { error:'当前会话无法管理通行密钥' });
        if (req.method !== 'GET' && !authCsrfAllowed(req)) return send(res, 403, { error:'CSRF: origin mismatch' });
        const passkeyList = () => e79PasskeysOfOwner(pkOwner).sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || ''))).map(e79PkPublicView);
        if (p.length === 2 && req.method === 'GET'){
          return send(res, 200, { passkeys:passkeyList(), max:E79_PK_MAX_PER_OWNER });
        }
        if (p[2] === 'register' && p[3] === 'options' && p.length === 4 && req.method === 'POST'){
          let r = {};
          try{ const raw = await body(req, 4096); r = raw && raw.length ? (JSON.parse(raw.toString('utf8')) || {}) : {}; }
          catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
          if (e79PasskeysOfOwner(pkOwner).length >= E79_PK_MAX_PER_OWNER) return send(res, 409, { error:'通行密钥数量已达上限（' + E79_PK_MAX_PER_OWNER + ' 个）', code:'PASSKEY_LIMIT' });
          const challenge = e79PkIssueChallenge('register', pkOwner, rely);
          const target = e79PkPrincipalForOwner(pkOwner);
          const disp = (target && target.user) || s.user || '云枢用户';
          const uidBytes = crypto.createHash('sha256').update('yunshu-passkey-user:' + pkOwner).digest().subarray(0, 16);
          const excludeCredentials = e79PasskeysOfOwner(pkOwner).map(pk => ({ type:'public-key', id:pk.id, transports:Array.isArray(pk.transports) ? pk.transports.slice(0, 4) : [] }));
          return send(res, 200, {
            challenge,
            rp:{ id:rely.rpId, name:'云枢网盘' },
            user:{ id:e79PkB64u(uidBytes), name:disp, displayName:disp },
            pubKeyCredParams:[ { type:'public-key', alg:-7 }, { type:'public-key', alg:-257 }, { type:'public-key', alg:-8 } ],
            timeout:300000,
            attestation:'none',
            authenticatorSelection:{ residentKey:'preferred', userVerification:'preferred' },
            excludeCredentials,
          });
        }
        if (p[2] === 'register' && p[3] === 'verify' && p.length === 4 && req.method === 'POST'){
          let r; try{ r = JSON.parse((await body(req, 128 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
          try{
            if (e79PasskeysOfOwner(pkOwner).length >= E79_PK_MAX_PER_OWNER) throw e79PkErr('通行密钥数量已达上限（' + E79_PK_MAX_PER_OWNER + ' 个）', 'PASSKEY_LIMIT', 409);
            const c = e79PkCredentialPayload(r);
            if (c.type !== 'public-key') throw e79PkErr('凭据类型无效', 'PASSKEY_BAD_TYPE', 400);
            if (!c.id) throw e79PkErr('缺少凭据 ID', 'PASSKEY_BAD_ENCODING', 400);
            const cd = e79PkClientData(c, 'webauthn.create', rely);
            const ch = e79PkTakeChallenge(cd.challenge);
            if (ch.kind !== 'register' || String(ch.ownerId || '') !== String(pkOwner)) throw e79PkErr('注册挑战不匹配', 'PASSKEY_CHALLENGE', 400);
            if (ch.rpId !== rely.rpId || !e79PkCheckOrigin(cd.cd.origin, rely)) throw e79PkErr('通行密钥来源校验失败', 'PASSKEY_BAD_ORIGIN', 400);
            const attBytes = e79PkB64uDec(c.attestationObject);
            const att = e79PkCborDecode(attBytes, 0, 0).value;
            if (!(att instanceof Map)) throw e79PkErr('attestationObject 无效', 'PASSKEY_BAD_ATTESTATION', 400);
            const fmt = att.get('fmt'), authData = att.get('authData');
            if (typeof fmt !== 'string' || !Buffer.isBuffer(authData)) throw e79PkErr('attestationObject 缺少字段', 'PASSKEY_BAD_ATTESTATION', 400);
            const ad = e79PkAuthData(authData);
            const expectedRp = crypto.createHash('sha256').update(ch.rpId).digest();
            if (ad.rpIdHash.length !== 32 || !ad.rpIdHash.equals(expectedRp)) throw e79PkErr('通行密钥 RP 标识不匹配', 'PASSKEY_BAD_RP', 400);
            if (!(ad.flags & 0x01)) throw e79PkErr('通行密钥未完成用户验证', 'PASSKEY_UP_REQUIRED', 400);
            if (!(ad.flags & 0x40) || !ad.credentialId || !ad.coseKey) throw e79PkErr('认证数据缺少凭据公钥', 'PASSKEY_BAD_AUTH_DATA', 400);
            if (!e79PkB64uDec(c.id).equals(ad.credentialId)) throw e79PkErr('凭据 ID 与认证数据不一致', 'PASSKEY_CRED_MISMATCH', 400);
            const credId = e79PkB64u(ad.credentialId);
            if (db.passkeys && db.passkeys[credId]) throw e79PkErr('该通行密钥已注册', 'PASSKEY_EXISTS', 409);
            const keyInfo = e79PkCoseToJwk(ad.coseKey);
            let nm = String((r.name !== undefined ? r.name : c.name) || '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim();
            nm = [...(nm || '通行密钥')].slice(0, 40).join('');
            if (!db.passkeys || typeof db.passkeys !== 'object' || Array.isArray(db.passkeys)) db.passkeys = {};
            const nowIso = new Date().toISOString();
            db.passkeys[credId] = {
              id:credId, ownerId:pkOwner, name:nm, publicKey:keyInfo.jwk, alg:keyInfo.alg,
              counter:ad.signCount || 0, created:nowIso, createdAt:nowIso, lastUsedAt:null, transports:c.transports,
            };
            save();
            auditRecord({ actor:s.user || pkOwner, method:'PASSKEY_REGISTER', path:'/auth/passkeys/register/verify', status:201, owner:pkOwner, alg:keyInfo.alg, fmt:fmt.slice(0, 24) });
            return send(res, 201, { ok:true, passkey:e79PkPublicView(db.passkeys[credId]), passkeys:passkeyList() });
          }catch(e){
            const st = (e && e.statusCode) || 400;
            auditRecord({ actor:s.user || pkOwner, method:'PASSKEY_REGISTER_FAILED', path:'/auth/passkeys/register/verify', status:st, owner:pkOwner, code:(e && e.code) || 'PASSKEY_ERROR' });
            return send(res, st, { error:String((e && e.message) || e || '通行密钥注册失败'), code:(e && e.code) || 'PASSKEY_ERROR' });
          }
        }
        if (p.length === 3 && p[2] && (req.method === 'PATCH' || req.method === 'DELETE')){
          const credId = String(p[2]).slice(0, 2048);
          const pk = db.passkeys && db.passkeys[credId];
          if (!pk || String(pk.ownerId || 'admin') !== String(pkOwner)) return send(res, 404, { error:'通行密钥不存在', code:'PASSKEY_UNKNOWN' });
          if (req.method === 'PATCH'){
            let r; try{ r = JSON.parse((await body(req, 4096)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
            let nm = String(r.name == null ? '' : r.name).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim();
            nm = [...nm].slice(0, 40).join('');
            if (!nm) return send(res, 400, { error:'通行密钥名称不能为空' });
            pk.name = nm; save();
            auditRecord({ actor:s.user || pkOwner, method:'PASSKEY_RENAME', path:'/auth/passkeys/' + credId, status:200, owner:pkOwner });
            return send(res, 200, { ok:true, passkey:e79PkPublicView(pk), passkeys:passkeyList() });
          }
          delete db.passkeys[credId];
          save();
          auditRecord({ actor:s.user || pkOwner, method:'PASSKEY_DELETE', path:'/auth/passkeys/' + credId, status:200, owner:pkOwner });
          return send(res, 200, { ok:true, passkeys:passkeyList() });
        }
        return send(res, 404, { error:'not found' });
      }
    }
    if (p[1] === 'logout' && req.method === 'POST'){
      const s = sessionOf(req, u);
      if (s){ revokeSessionByKey(s.sidKey); auditRecord({ actor:s.user, method:'LOGOUT', path:'/auth/logout', status:200, ip:(req.socket && req.socket.remoteAddress) || '?' }); }
      clearSessionCookie(res);
      return send(res, 200, { ok: true });
    }
    return send(res, 404, { error: 'not found' });
  }

  /* 静态首页（公开，令牌由注入或设置面板提供） */
  if ((p.length === 0 || (p[0] === 'index.html' && !p[1])) && req.method === 'GET'){
    if (!CFG.serveStatic) return send(res, 404, { error: 'not found' });
    return serveIndex(req, res);
  }
  if (['landing','landing.html','site'].includes(p[0]) && !p[1] && req.method === 'GET'){
    if (!CFG.serveStatic) return send(res, 404, { error: 'not found' });
    return serveLanding(req, res);
  }
  if (p[0] === 'favicon.ico') return send(res, 204);
  /* PWA：manifest 与图标（公开） */
  if (p[0] === 'manifest.json' && req.method === 'GET'){
    res.writeHead(200, { 'Content-Type': 'application/manifest+json; charset=utf-8', 'Cache-Control': 'public, max-age=3600' });
    return res.end(JSON.stringify({
      name: '云枢 · 网盘', short_name: '云枢', description: '纸本档案美学的网盘',
      id: '/', start_url: '/', scope: '/', display: 'standalone', display_override: ['standalone', 'minimal-ui'],
      lang: 'zh-CN', dir: 'ltr', categories: ['productivity', 'utilities'],
      background_color: '#faf6ed', theme_color: '#b4472e',
      icons: [{ src: '/icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }],
    }));
  }
  if (p[0] === 'icon.svg' && req.method === 'GET'){
    res.writeHead(200, { 'Content-Type': 'image/svg+xml', 'Cache-Control': 'public, max-age=86400' });
    return res.end("<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 64 64\"><rect x=\"2\" y=\"2\" width=\"60\" height=\"60\" rx=\"14\" fill=\"#b4472e\"/><text x=\"32\" y=\"45\" font-size=\"34\" text-anchor=\"middle\" fill=\"#faf6ed\" font-family=\"Georgia,serif\">云</text></svg>");
  }
  if (p[0] === 'sw.js' && !p[1] && req.method === 'GET'){
    if (!CFG.serveStatic) return send(res, 404, { error: 'not found' });
    try{
      const swBody = fs.readFileSync(path.join(__dirname, 'sw.js'));
      res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-cache, no-store, must-revalidate', 'Service-Worker-Allowed': '/' });
      return res.end(swBody);
    }catch(e){ return send(res, 404, { error: 'sw.js not found' }); }
  }

  /* ── WebDAV（自带 Basic/令牌/会话认证，挂载网盘用） ── */
  if (p[0] === 'dav'){
    if (PUBLIC_MODE) return send(res, 404, { error:'public mode does not expose WebDAV' });
    if (['PUT','DELETE','MKCOL','MOVE','COPY','PROPPATCH','LOCK','UNLOCK'].includes(req.method)) res.once('finish',()=>auditRecord({ actor:'webdav', method:req.method, path:u.pathname, status:res.statusCode, ip:(req.socket && req.socket.remoteAddress) || '?' }));
    return davHandle(req, res, u, p.slice(1));
  }

  /* 其余端点需要令牌（Bearer token 或登录会话 cookie） */
  const ip = (req.socket && req.socket.remoteAddress) || '?';
  const now = Date.now();
  const recent = (fails.get(ip) || []).filter(t => now - t < 60000);
  const sess = PUBLIC_MODE ? null : sessionOf(req, u);
  const tokenOk = !PUBLIC_MODE && !!TOKEN && same(auth, TOKEN);
  // E78：应用专用密码走 Bearer / ?token=。显式携带应用令牌时优先于同源 Cookie，避免作用域被会话绕过。
  const appToken = (!PUBLIC_MODE && !tokenOk && auth) ? apiTokenFindBySecret(auth) : null;
  const useAppToken = !!appToken && !tokenOk;
  const effSess = useAppToken ? null : sess;
  const authed = PUBLIC_MODE || tokenOk || !!effSess || useAppToken;
  if (!authed){
    if (p[0] === 'mcp' && p.length === 1){
      const mlist = (mcpFails.get(ip) || []).filter(t => now - t < 60000);
      if (mlist.length >= 600) return send(res, 429, { error: 'too many attempts', code: 'AUTH_RATE_LIMITED' });
      mlist.push(now); mcpFails.set(ip, mlist);
      return send(res, 401, { error: 'unauthorized', hint: '支持 Authorization: Bearer <访问令牌>、X-API-Key: <访问令牌>，或在地址后追加 ?token=<访问令牌>；也可在网盘「MCP 接入」面板点击「复制直连地址（含令牌）」' });
    }
    if (recent.length >= 8) return send(res, 429, { error: 'too many attempts', code: 'AUTH_RATE_LIMITED' });
    recent.push(now); fails.set(ip, recent);
    return send(res, 401, { error: 'unauthorized' });
  }
  if (p[0] === 'mcp' && p.length === 1 && auth && !rawAuthHeader){
    // 让 MCP 工具执行时的内部 loopback 请求也能带上同一令牌（query / X-API-Key / X-Yunshu-Token 均归一为 Bearer）
    req.headers.authorization = 'Bearer ' + auth;
  }
  if (useAppToken) touchApiToken(appToken.rec.id);
  req._session = effSess || null;
  req._principal = PUBLIC_MODE
    ? { id:PUBLIC_OWNER, username:PUBLIC_NAME, role:'editor' }
    : (useAppToken
      ? { id:appToken.ownerId, username:appToken.username, role:appToken.role, tokenId:appToken.rec.id, tokenName:appToken.rec.name, tokenScopes:appToken.rec.scopes.slice(), via:'app-token' }
      : (sess ? { id:sess.userId || 'admin', username:sess.user, role:sess.role || 'admin' } : { id:'admin', username:ADMIN_USER, role:'admin' }));
  req._appToken = useAppToken ? appToken : null;
  req._ownerId = ownerOf(req._principal);
  const ownerId = req._ownerId;
  if (useAppToken){
    const tokenApiRoots = new Set(['me','files','uploads','downloads','zip','search','tags','storage','shares','ai','mcp']);
    const isMcpPost0 = String(req.method || '').toUpperCase() === 'POST' && p[0] === 'mcp' && p.length === 1;
    const m0 = String(req.method || 'GET').toUpperCase();
    const isRead = m0 === 'GET' || m0 === 'HEAD';
    // AI 检索/问答是只读计算接口，只读令牌也可调用（不产生写入）
    const isReadOnlyAiPost = m0 === 'POST' && p[0] === 'ai' && (p[1] === 'search' || p[1] === 'ask');
    const scopes = appToken.rec.scopes;
    if (!tokenApiRoots.has(p[0])) return send(res, 403, { error:'应用密码可用于文件、分享、AI 与存储概览 API；系统管理与外部 MCP 端点需要管理员令牌', code:'TOKEN_SCOPE_FORBIDDEN' });
    if (!(scopes.includes('read') || scopes.includes('write'))) return send(res, 403, { error:'此应用密码没有 API 访问权限', code:'TOKEN_SCOPE_READ_ONLY' });
    if (!isRead && !isMcpPost0 && !isReadOnlyAiPost && !scopes.includes('write')) return send(res, 403, { error:'此应用密码为 API 只读权限，不能执行写入', code:'TOKEN_SCOPE_READ_ONLY' });
  }
  const isWriteRequest = ['POST','PUT','PATCH','DELETE','MKCOL','MOVE','COPY','PROPPATCH','LOCK','UNLOCK'].includes(req.method);
  // ZIP job creation only prepares a read-only download of existing workspace entries; viewers may use it.
  const isReadOnlyZipPost = req.method === 'POST' && p[0] === 'zip' && !p[1];
  const isDownloadQueueMutation = ['POST','PATCH','DELETE'].includes(req.method) && p[0] === 'downloads';
  const isNotificationReadPost = req.method === 'POST' && p[0] === 'notifications' && (p[1] === 'read' || p[1] === 'delete') && p.length === 2;
  const isTransferEventPost = req.method === 'POST' && p[0] === 'transfer' && p[1] === 'events' && p.length === 2;
  const isMcpPost = req.method === 'POST' && p[0] === 'mcp' && p.length === 1;
  if (isWriteRequest && !roleCanWrite(req._principal.role) && !isMcpPost && !isReadOnlyZipPost && !isDownloadQueueMutation && !isNotificationReadPost && !isTransferEventPost) return send(res, 403, { error:'read-only account', code:'ROLE_READ_ONLY' });
  if ((p[0] === 'export' || p[0] === 'import' || p[0] === 'admin') && req._principal.role !== 'admin') return send(res, 403, { error:'administrator role required' });
  if (['POST','PUT','PATCH','DELETE','MKCOL','MOVE','COPY','PROPPATCH','LOCK','UNLOCK'].includes(req.method) && !(p[0] === 'uploads' && p[2] === 'parts')){
    res.once('finish',()=>auditRecord({ actor:useAppToken ? ('token:' + appToken.rec.name) : (sess ? sess.user : 'token'), method:req.method, path:u.pathname, status:res.statusCode, ip:(req.socket && req.socket.remoteAddress) || '?' }));
  }
  /* 仅会话 Cookie 认证的写操作：校验 Origin/Referer，防 CSRF；E109 支持显式 trustedOrigins 适配改写 Host 的反向代理 */
  if (!tokenOk && effSess && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(req.method)){
    const csrf = csrfSourceState(req);
    if (csrf !== 'ok') return send(res, 403, { error: csrf === 'missing' ? 'CSRF: missing same-origin context' : 'CSRF: origin mismatch' });
  }
  /* JSON 体端点只接受 application/json（挡住表单 CSRF 与误用） */
  const wantsJson = ((req.method === 'POST' || req.method === 'PATCH' || req.method === 'PUT') && p[0] === 'transfer') || ((req.method === 'POST' || req.method === 'PATCH') &&
    (p[0] === 'files' || p[0] === 'tags' || p[0] === 'tokens' || p[0] === 'shares' || p[0] === 'zip' || p[0] === 'groups' || p[0] === 'libraries' || p[0] === 'ai' || p[0] === 'security' || p[0] === 'remote' || p[0] === 'approvals' || p[0] === 'trash' ||
     (p[0] === 'vault' && p[1] !== 'items') ||
     (p[0] === 'uploads' && (p[1] === 'check' || p[2] === 'complete')) || p[0] === 'downloads' || p[0] === 'notifications' || p[0] === 'mcp-servers'));
  if (wantsJson && !/application\/json/i.test(String(req.headers['content-type'] || ''))){
    return send(res, 415, { error: 'expecting application/json' });
  }

  try{

    /* ── E130 MCP：云枢作为 MCP 服务端 + 外部 MCP 客户端管理 ── */
    if (p[0] === 'mcp' && !PUBLIC_MODE){
      if (p.length === 2 && p[1] === 'info' && req.method === 'GET'){
        return send(res, 200, {
          endpoint: '/mcp', transport: 'streamable-http', protocolVersions: mcpCore.PROTOCOL_VERSIONS,
          serverInfo: { name: mcpCore.SERVER_NAME, title: mcpCore.SERVER_TITLE, version: mcpCore.SERVER_VERSION },
          toolCount: mcpCore.TOOL_DEFS.length, tools: mcpCore.listToolDescriptors(),
          resourceTemplates: mcpCore.RESOURCE_TEMPLATES || [], promptCount: mcpCore.PROMPTS.length, prompts: mcpCore.PROMPTS,
          stdio: { command: 'node mcp.js', argsHint: '--url <云枢地址> --token <访问令牌>', configFile: 'config.json' },
          auth: '支持 Authorization: Bearer <访问令牌>（大小写不敏感）、X-API-Key / X-Yunshu-Token 请求头、URL 查询参数 ?token=<令牌>（适合只能填一个地址的 AI 客户端）、应用专用密码（文件 / 分享 / AI / 存储概览，受 read/write 作用域限制）和同源登录会话',
          ...((!req._appToken && req._principal && req._principal.role === 'admin') ? { accessToken: TOKEN } : {}),
        });
      }
      if (p.length === 1){
        return await mcpCore.handleHttpRequest(req, res, {
          api: makeMcpLoopbackApi(req), ownerId, principal: req._principal,
        });
      }
      return send(res, 404, { error: 'not found' });
    }
    if ((p[0] === 'mcp-servers' || p[0] === 'mcp-tools') && !PUBLIC_MODE){
      return await handleMcpClientRoutes(req, res, p, u, ownerId);
    }
    /* ── E78 应用专用密码 / API 令牌管理（仅登录会话或管理员总令牌） ── */
    if (p[0] === 'tokens' && !PUBLIC_MODE){
      if (req._appToken) return send(res, 403, { error:'应用密码不能管理应用密码', code:'TOKEN_SCOPE_FORBIDDEN' });
      if (p.length === 1 && req.method === 'GET'){
        const list = Object.values(db.apiTokens || {}).filter(t => t && String(t.ownerId || 'admin') === ownerId).map(apiTokenPublic)
          .sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
        return send(res, 200, { tokens:list, max:20, scopes:API_TOKEN_SCOPES });
      }
      if (p.length === 1 && req.method === 'POST'){
        let r = {}; try{ r = JSON.parse(await body(req, 8192)) || {}; }catch(e){ return send(res, 400, { error:'请求格式无效' }); }
        const name = String(r.name || '').trim();
        if (name.length < 1 || name.length > 40) return send(res, 400, { error:'应用名称需为 1–40 个字符' });
        const scopes = apiTokenScopes(r.scopes);
        if (!scopes.length) return send(res, 400, { error:'至少选择一种权限' });
        const days = Number(r.expiresDays || 0);
        if (![0, 7, 30, 90, 365].includes(days)) return send(res, 400, { error:'有效期仅支持 7/30/90/365 天或永不过期' });
        const active = Object.values(db.apiTokens || {}).filter(t => t && String(t.ownerId || 'admin') === ownerId && !t.revokedAt && !(t.expiresAt && Date.parse(t.expiresAt) <= Date.now()));
        if (active.length >= 20) return send(res, 429, { error:'最多保留 20 个有效应用密码，请先撤销旧密码', code:'TOKEN_LIMIT' });
        const id = 'tk' + crypto.randomBytes(10).toString('hex');
        const secret = 'ys_' + crypto.randomBytes(32).toString('base64url');
        const rec = { id, ownerId, name, hash:apiTokenHash(secret), hint:secret.slice(0, 10) + '…', scopes, createdAt:new Date().toISOString(), lastUsedAt:null, expiresAt:days ? new Date(Date.now() + days * 86400000).toISOString() : null };
        db.apiTokens[id] = rec; save();
        auditRecord({ actor:req._principal.username, method:'TOKEN_CREATE', path:'/tokens', status:201, target:name, scopes });
        return send(res, 201, { token:secret, record:apiTokenPublic(rec), warning:'密钥只显示一次，请立即保存' });
      }
      if (p.length === 2 && req.method === 'DELETE'){
        if (!validId(p[1])) return send(res, 400, { error:'bad token id' });
        const rec = db.apiTokens[p[1]];
        if (!rec || String(rec.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'token not found' });
        delete db.apiTokens[p[1]]; save();
        auditRecord({ actor:req._principal.username, method:'TOKEN_REVOKE', path:'/tokens/' + p[1], status:204, target:rec.name || '' });
        return send(res, 204);
      }
      return send(res, 405, { error:'method not allowed' });
    }

    /* ── E86 传输中心：账户级传输策略与近 7 日事件统计（公共版不暴露） ── */
    if (p[0] === 'transfer' && !PUBLIC_MODE){
      if (p.length === 2 && p[1] === 'policy' && req.method === 'GET'){
        return send(res, 200, { policy:transferPolicyFor(ownerId) });
      }
      if (p.length === 2 && p[1] === 'policy' && req.method === 'PUT'){
        let r; try{ r = JSON.parse(await body(req, 16 * 1024)) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        if (!r || typeof r !== 'object' || Array.isArray(r)) return send(res, 400, { error:'请求格式无效' });
        const current = transferPolicyFor(ownerId);
        const next = { ...current, updatedAt:new Date().toISOString() };
        if (r.lanes !== undefined){
          const n = Number(r.lanes);
          if (!Number.isInteger(n) || !TRANSFER_LANE_VALUES.includes(n)) return send(res, 400, { error:'上传并发仅支持 1–6 路', code:'TRANSFER_BAD_LANES' });
          next.lanes = n;
        }
        if (r.limitMBps !== undefined){
          const n = Number(r.limitMBps);
          if (!Number.isFinite(n) || !TRANSFER_LIMIT_VALUES.includes(n)) return send(res, 400, { error:'限速仅支持不限速或 0.5/1/2/5/10 MB/s', code:'TRANSFER_BAD_LIMIT' });
          next.limitMBps = n;
        }
        if (r.downloadLanes !== undefined){
          const n = Number(r.downloadLanes);
          if (!Number.isInteger(n) || !TRANSFER_DOWNLOAD_LANES.includes(n)) return send(res, 400, { error:'下载并发仅支持 1–4 路', code:'TRANSFER_BAD_DOWNLOAD_LANES' });
          next.downloadLanes = n;
        }
        if (r.remoteLanes !== undefined){
          const n = Number(r.remoteLanes);
          if (!Number.isInteger(n) || !TRANSFER_REMOTE_LANES.includes(n)) return send(res, 400, { error:'远程连接仅支持 1–4 路', code:'TRANSFER_BAD_REMOTE_LANES' });
          next.remoteLanes = n;
        }
        db.transferPolicies[ownerId] = { lanes:next.lanes, limitMBps:next.limitMBps, downloadLanes:next.downloadLanes, remoteLanes:next.remoteLanes, updatedAt:next.updatedAt };
        save();
        auditRecord({ actor:req._principal.username, method:'TRANSFER_POLICY', path:'/transfer/policy', status:200, owner:ownerId, lanes:next.lanes, limitMBps:next.limitMBps, downloadLanes:next.downloadLanes, remoteLanes:next.remoteLanes });
        return send(res, 200, { policy:transferPolicyFor(ownerId) });
      }
      if (p.length === 2 && p[1] === 'events' && req.method === 'POST'){
        let r; try{ r = JSON.parse(await body(req, 16 * 1024)) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        const type = String(r.type || '');
        const status = String(r.status || '');
        if (!TRANSFER_EVENT_TYPES.includes(type)) return send(res, 400, { error:'传输类型无效', code:'TRANSFER_BAD_TYPE' });
        if (!TRANSFER_EVENT_STATUSES.includes(status)) return send(res, 400, { error:'传输状态无效', code:'TRANSFER_BAD_STATUS' });
        const name = transferEventCleanName(r.name);
        if (!name) return send(res, 400, { error:'任务名称不能为空', code:'TRANSFER_BAD_NAME' });
        const bytes = Number.isSafeInteger(Number(r.bytes)) && Number(r.bytes) >= 0 && Number(r.bytes) <= 1e15 ? Number(r.bytes) : (Number(r.bytes) >= 0 ? Math.floor(Number(r.bytes)) : 0);
        const durationMs = Number.isFinite(Number(r.durationMs)) ? Math.max(0, Math.min(7 * 86400000, Math.floor(Number(r.durationMs)))) : 0;
        const rec = { id:'te' + crypto.randomBytes(8).toString('hex'), ownerId, type, name, bytes, durationMs, status, at:new Date().toISOString() };
        db.transferEvents.push(rec);
        if (db.transferEvents.length > 2000) db.transferEvents = db.transferEvents.slice(-2000);
        save();
        return send(res, 201, { ok:true, event:transferEventPublic(rec) });
      }
      if (p.length === 2 && p[1] === 'stats' && req.method === 'GET'){
        let days = Number(u.searchParams.get('days') || 7);
        if (!Number.isFinite(days) || days < 1 || days > 30) return send(res, 400, { error:'days 需为 1–30', code:'TRANSFER_BAD_DAYS' });
        days = Math.floor(days);
        return send(res, 200, transferStatsFor(ownerId, days));
      }
      return send(res, 404, { error:'not found' });
    }

    if (p[0] === 'me' && req.method === 'GET'){
      const account = ownerId === 'admin' ? null : db.users[ownerId];
      const quota = account ? (Number.isFinite(Number(account.quotaBytes)) && Number(account.quotaBytes)>0 ? Number(account.quotaBytes) : 2*1024**3) : QUOTA;
      return send(res, 200, { quota, used: used(undefined, ownerId), disk: hostDiskStats(), maxFile: MAX_FILE, name: '云枢', version: 8, share: true, zip: true, versions:VERSION_MAX > 0, rev: currentRevision(ownerId), user:req._principal.username, role:req._principal.role, accountMode:PUBLIC_MODE?'public-drop':'personal-spaces', publicMode:PUBLIC_MODE, spaceId:ownerId });
    }

    /* ── E30 持久化下载队列 ── */
    if(p[0]==='downloads'){
      if(p[1] && !validId(p[1])) return send(res,404,{error:'download job not found'});
      pruneInvalidDownloadJobs(ownerId);
      /* E47：仅清理当前账户已结束（完成/取消/失败）的任务，活动任务与快照不受影响。 */
      if(p.length===2 && p[1]==='prune' && req.method==='POST'){
        let removed=0;
        for(const [id,job] of [...downloadJobs]){
          if(String(job.ownerId)!==ownerId) continue;
          if(!['completed','cancelled','failed'].includes(job.status)) continue;
          downloadJobs.delete(id);
          removeDownloadPayload(id);
          removed++;
        }
        if(removed) saveDownloadJobs();
        const remaining=[...downloadJobs.values()].filter(j=>String(j.ownerId)===ownerId&&Number(j.expires)>Date.now()).length;
        auditRecord({actor:req._principal.username,method:'DOWNLOAD_PRUNE',path:'/downloads/prune',status:200,removed,remaining});
        return send(res,200,{ok:true,removed,remaining});
      }
      if(p.length===1 && req.method==='GET'){
        const jobs=[...downloadJobs.values()].filter(j=>String(j.ownerId)===ownerId&&Number(j.expires)>Date.now()).sort((a,b)=>b.created-a.created).map(downloadPublic);
        return send(res,200,{jobs,limit:DOWNLOAD_MAX_PER_OWNER});
      }
      if(p.length===1 && req.method==='POST'){
        const r=JSON.parse(await body(req,128*1024))||{};
        const ids=Array.isArray(r.ids)?r.ids.filter(validId):[];
        if(!ids.length||ids.length>100||ids.some(id=>!itemOwnedBy(db.items[id],ownerId)||trashBlocked(db.items[id],ownerId))) return send(res,404,{error:'项目不存在或无权访问'});
        const ownedJobs=[...downloadJobs.values()].filter(j=>String(j.ownerId)===ownerId&&Number(j.expires)>Date.now()&&!['cancelled','failed'].includes(j.status));
        if(ownedJobs.length>=DOWNLOAD_MAX_PER_OWNER) return send(res,429,{error:'下载队列已满，请清理已完成任务',code:'DOWNLOAD_QUEUE_FULL'});
        let plan; try{plan=buildDownloadPlan(ids,ownerId,r.name);}catch(e){return send(res,e.code===413?413:(e.code===404?404:(e.code===409?409:400)),{error:String(e.message||e),...(e.apiCode?{code:e.apiCode}:{})});}
        const projected=plan.totalBytes + (plan.archive ? plan.entries.length*128+65536 : 0);
        const cacheUsed=[...downloadJobs.values()].filter(j=>Number(j.expires)>Date.now()&&!['cancelled','failed'].includes(j.status)).reduce((n,j)=>n+Number(j.payloadSize||j.totalBytes||0)+(j.archive?65536:0),0);
        if(cacheUsed+projected>DOWNLOAD_CACHE_LIMIT) return send(res,507,{error:'下载快照缓存空间不足，请清理已完成任务或提高 downloadCacheGB',code:'DOWNLOAD_CACHE_FULL'});
        const id='dl'+crypto.randomBytes(14).toString('hex'), now=Date.now();
        const job={id,ownerId, ...plan, status:'queued', ranges:[], payloadSize:0, sha256:'', error:'', created:now,updated:now,expires:now+DOWNLOAD_TTL_MS};
        downloadJobs.set(id,job);
        try{saveDownloadJobs();}catch(e){downloadJobs.delete(id);return send(res,500,{error:'下载任务无法持久化'});}
        pumpDownloadJobs();
        auditRecord({actor:req._principal.username,method:'DOWNLOAD_CREATE',path:'/downloads/'+id,status:201,items:ids.length});
        return send(res,201,downloadPublic(job));
      }
      if(p[1] && p.length===2 && req.method==='GET'){
        const job=downloadJobs.get(p[1]);
        if(!job||String(job.ownerId)!==ownerId||Number(job.expires)<=Date.now()) return send(res,404,{error:'download job not found'});
        return send(res,200,downloadPublic(job));
      }
      if(p[1] && p[2]==='content' && p.length===3 && (req.method==='GET'||req.method==='HEAD')){
        const job=downloadJobs.get(p[1]);
        if(!job||String(job.ownerId)!==ownerId||Number(job.expires)<=Date.now()) return send(res,404,{error:'download job not found'});
        if(job.status==='queued'||job.status==='preparing') return send(res,202,{error:'download snapshot is preparing',code:'DOWNLOAD_PREPARING',job:downloadPublic(job)});
        return serveDownloadPayload(req,res,job);
      }
      if(p[1] && p.length===2 && req.method==='PATCH'){
        const job=downloadJobs.get(p[1]);
        if(!job||String(job.ownerId)!==ownerId||Number(job.expires)<=Date.now()) return send(res,404,{error:'download job not found'});
        const r=JSON.parse(await body(req,16*1024))||{}, action=String(r.action||'');
        if(action==='pause'){
          if(!['ready','downloading'].includes(job.status)) return send(res,409,{error:'任务仍在准备或当前状态无法暂停'});
          job.status='paused'; job.pendingRanges=[]; job.updated=Date.now();
          const active=activeDownloadResponses.get(job.id); if(active) for(const response of [...active]) try{response.destroy();}catch(e){}
          try{saveDownloadJobs();}catch(e){return send(res,500,{error:'任务状态保存失败'});}
          return send(res,200,downloadPublic(job));
        }
        if(action==='resume'){
          if(job.status!=='paused') return send(res,409,{error:'只有已暂停任务可以继续'});
          if(!fs.existsSync(downloadPayloadPath(job.id))) return send(res,410,{error:'下载快照已丢失'});
          job.status='ready'; job.updated=Date.now(); saveDownloadJobs();
          return send(res,200,downloadPublic(job));
        }
        if(action==='ack'){
          if(['queued','preparing','paused','cancelled','failed'].includes(job.status)) return send(res,409,{error:'任务当前状态不能确认下载区间',code:'DOWNLOAD_NOT_READY'});
          const ackToken=String(r.token||'');
          const pending=(job.pendingRanges||[]).find(x=>x.token===ackToken&&Number(x.expires)>Date.now());
          if(!pending) return send(res,409,{error:'下载区间确认凭据无效或已过期',code:'DOWNLOAD_ACK_INVALID'});
          job.pendingRanges=(job.pendingRanges||[]).filter(x=>x.token!==ackToken);
          job.ranges=normalizeByteRanges([...(job.ranges||[]),[pending.start,pending.end]],Number(job.payloadSize||0));
          job.status=downloadCoveredBytes(job)>=Number(job.payloadSize||0)?'completed':(activeDownloadResponses.has(job.id)?'downloading':'ready');
          job.updated=Date.now(); saveDownloadJobs();
          return send(res,200,downloadPublic(job));
        }
        if(action==='retry'){
          if(job.status!=='failed') return send(res,409,{error:'只有失败任务可以重试'});
          let plan; try{plan=buildDownloadPlan(job.ids,ownerId,job.name);}catch(e){return send(res,e.code===413?413:409,{error:String(e.message||e)});}
          removeDownloadPayload(job.id);
          job.pendingRanges=[];
          Object.assign(job,plan,{status:'queued',ranges:[],payloadSize:0,sha256:'',error:'',updated:Date.now()}); saveDownloadJobs(); pumpDownloadJobs();
          return send(res,202,downloadPublic(job));
        }
        return send(res,400,{error:'unsupported download action'});
      }
      if(p[1] && p.length===2 && req.method==='DELETE'){
        const job=downloadJobs.get(p[1]);
        if(!job||String(job.ownerId)!==ownerId||Number(job.expires)<=Date.now()) return send(res,404,{error:'download job not found'});
        cancelDownloadJobForSource(job, '下载任务已取消');
        try{saveDownloadJobs();}catch(e){return send(res,500,{error:'任务状态保存失败'});}
        return send(res,204);
      }
    }

    /* ── E23/E24 成员账户管理：每个账户拥有独立私有空间 ── */
    /* E40：管理员可视化配置邮件验证码；密钥只写不读，接口只返回是否已配置。 */
    if (p[0] === 'admin' && p[1] === 'email-config'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      if (p.length === 2 && req.method === 'GET') return send(res,200,{ok:true,emailAuth:emailConfigPublic()});
      if (p.length === 3 && p[2] === 'test' && req.method === 'POST'){
        const ip=(req.socket && req.socket.remoteAddress) || '?';
        let r={};try{r=JSON.parse(await body(req,8192))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
        const to=normalizeEmail(r.to||CFG.adminEmail||'');
        if(!validEmail(to))return send(res,400,{error:'请输入有效的测试收件邮箱'});
        if(!CFG.emailApiKey||!CFG.emailFrom)return send(res,503,{error:'邮件服务尚未配置，请先填写发件地址与 API Key'});
        if(!recordAuthLimit('email-config-test',ip,60000,3))return send(res,429,{error:'测试邮件发送过于频繁，请稍后再试'});
        try{await sendEmailMessage(to,'云枢网盘：邮件服务配置测试',`这是一封来自云枢网盘的配置测试邮件。\n\n发件地址：${CFG.emailFrom}\n时间：${new Date().toISOString()}\n\n如果你收到这封邮件，说明 Resend 发件配置可用。`);}
        catch(e){auditRecord({actor:req._principal.username,method:'EMAIL_CONFIG_TEST',path:'/admin/email-config/test',status:502,ip,reason:String(e.message||e).slice(0,160)});return send(res,502,{error:'测试邮件发送失败：'+String(e.message||e).slice(0,180)});}
        auditRecord({actor:req._principal.username,method:'EMAIL_CONFIG_TEST',path:'/admin/email-config/test',status:200,ip,to});
        return send(res,200,{ok:true,message:'测试邮件已发送，请检查收件箱与垃圾邮件'});
      }
      if (p.length === 2 && (req.method === 'POST' || req.method === 'PATCH')){
        let r={};try{r=JSON.parse(await body(req,32768))||{};}catch(e){return send(res,400,{error:'请求格式无效'});}
        const updates={};let changed=false;
        if(r.emailProvider!==undefined){
          const provider=String(r.emailProvider||'resend').toLowerCase();
          if(provider!=='resend')return send(res,400,{error:'当前仅支持 Resend 邮件服务'});
          updates.emailProvider=provider;changed=true;
        }
        if(r.emailFrom!==undefined){
          const from=String(r.emailFrom||'').trim();
          if(from&&!validFromAddress(from))return send(res,400,{error:'发件地址格式无效，例如：云枢 <noreply@example.com>'});
          updates.emailFrom=from;changed=true;
        }
        if(r.clearEmailApiKey===true){updates.emailApiKey='';changed=true;}
        else if(r.emailApiKey!==undefined){
          const key=String(r.emailApiKey||'').trim();
          if(key.length>4096||/[\r\n]/.test(key))return send(res,400,{error:'邮件 API Key 格式无效'});
          if(key){updates.emailApiKey=key;changed=true;}
        }
        if(r.turnstileSiteKey!==undefined){
          const key=String(r.turnstileSiteKey||'').trim();
          if(key.length>256||/[\r\n]/.test(key))return send(res,400,{error:'Turnstile Site Key 格式无效'});
          updates.turnstileSiteKey=key;changed=true;
        }
        if(r.clearTurnstileSecret===true){updates.turnstileSecretKey='';changed=true;}
        else if(r.turnstileSecretKey!==undefined){
          const key=String(r.turnstileSecretKey||'').trim();
          if(key.length>4096||/[\r\n]/.test(key))return send(res,400,{error:'Turnstile Secret Key 格式无效'});
          if(key){updates.turnstileSecretKey=key;changed=true;}
        }
        if(r.registrationEnabled!==undefined){updates.registrationEnabled=!!r.registrationEnabled;changed=true;}
        if(r.adminEmail!==undefined){
          const ae=normalizeEmail(r.adminEmail);
          if(ae&&!validEmail(ae))return send(res,400,{error:'管理员邮箱格式无效'});
          if(ae&&(accountByEmail(ae)||accountByName(ae)))return send(res,409,{error:'该邮箱已被成员账户使用，不能设为管理员邮箱'});
          updates.adminEmail=ae;changed=true;
        }
        if(!changed)return send(res,400,{error:'没有可保存的配置项'});
        try{persistConfigPatch(updates);}
        catch(e){return send(res,500,{error:'配置写入失败：'+String(e.message||e).slice(0,180)});}
        auditRecord({actor:req._principal.username,method:'EMAIL_CONFIG_UPDATE',path:'/admin/email-config',status:200,ip:(req.socket && req.socket.remoteAddress) || '?',fields:Object.keys(updates).join(',')});
        return send(res,200,{ok:true,emailAuth:emailConfigPublic(),message:'邮件与验证码配置已保存'});
      }
      return send(res,404,{error:'not found'});
    }
    if (p[0] === 'admin' && p[1] === 'announcements'){
      if (p.length === 2 && req.method === 'GET'){
        const list = (Array.isArray(db.announcements) ? db.announcements : []).slice().sort((a,b) => String(b.created || '').localeCompare(String(a.created || '')));
        return send(res, 200, { announcements:list });
      }
      if (p.length === 2 && req.method === 'POST'){
        const r = JSON.parse(await body(req, 32*1024)) || {};
        const text = String(r.text || '').trim().slice(0, 500); if (!text) return send(res, 400, { error:'请填写公告内容' });
        const level = ['info','warn','critical'].includes(r.level) ? r.level : 'info';
        let expiresAt = null; if (r.expiresAt){ const ts = Date.parse(r.expiresAt); if (!Number.isFinite(ts) || ts <= Date.now()) return send(res, 400, { error:'到期时间无效或已过期' }); expiresAt = new Date(ts).toISOString(); }
        const a = { id:'an' + crypto.randomBytes(8).toString('hex'), text, level, active:true, createdBy:req._principal.username, created:new Date().toISOString(), expiresAt };
        db.announcements = Array.isArray(db.announcements) ? db.announcements : []; db.announcements.push(a); save();
        auditRecord({ actor:req._principal.username, method:'ANNOUNCEMENT_CREATE', path:'/admin/announcements', status:201, id:a.id });
        return send(res, 201, { announcement:a });
      }
      if (p.length === 3 && p[2] && req.method === 'DELETE'){
        const before = (db.announcements || []).length; db.announcements = (db.announcements || []).filter(a => a.id !== p[2]);
        if ((db.announcements || []).length === before) return send(res, 404, { error:'公告不存在' });
        save(); return send(res, 200, { ok:true });
      }
      return send(res, 404, { error:'not found' });
    }
    if (p[0] === 'admin' && p[1] === 'users'){
      if (req._principal.role !== 'admin') return send(res, 403, { error:'administrator role required' });
      if (p.length === 2 && req.method === 'GET') return send(res, 200, {
        users:Object.values(db.users).map(account => ({
          ...publicAccount(account),
          used:used(undefined,account.id),
          items:ownerItems(account.id).length,
          files:ownerItems(account.id).filter(it => !it.trashed && it.kind !== 'folder').length,
          folders:ownerItems(account.id).filter(it => !it.trashed && it.kind === 'folder').length,
          quotaBytes:quotaFor(account.id),
        })),
        roles:['admin','editor','viewer'],
        workspace:'personal-spaces'
      });
      if (p.length === 2 && req.method === 'POST'){
        const r = JSON.parse(await body(req, 8192)) || {};
        const email=normalizeEmail(r.email || ''); const username=String(r.username || email || '').trim(); const password=String(r.password || ''); const role=String(r.role || 'editor');
        if (email && !validEmail(email)) return send(res,400,{error:'邮箱地址无效'});
        if (email && normalizeEmail(CFG.adminEmail) && email===normalizeEmail(CFG.adminEmail)) return send(res,409,{error:'该邮箱为管理员保留邮箱'});
        if (!email && !validAccountName(username)) return send(res, 400, { error:'请填写有效邮箱地址（旧版用户名仅用于迁移）' });
        if (username.toLowerCase() === ADMIN_USER.toLowerCase() || accountByName(username) || (email && accountByEmail(email))) return send(res, 409, { error:'用户名或邮箱已存在或保留' });
        if (password.length < 10 || password.length > 256) return send(res, 400, { error:'密码长度需为 10–256 个字符' });
        if (!['editor','viewer'].includes(role)) return send(res, 400, { error:'成员角色仅支持 editor / viewer' });
        const requestedQuota = r.quotaGB === undefined ? 2 : Number(r.quotaGB);
        if (!Number.isFinite(requestedQuota) || requestedQuota < 0.1 || requestedQuota > 1024) return send(res, 400, { error:'成员配额需在 0.1–1024 GB 之间' });
        const salt=crypto.randomBytes(16).toString('hex'), id=newAccountId();
        const account={ id, username, ...(email?{email,emailVerified:true}:{}), role, quotaBytes:Math.floor(requestedQuota * 1024 ** 3), salt, passwordHash:passwordDigest(password,salt), enabled:true, created:new Date().toISOString(), lastLogin:null };
        db.users[id]=account; save(); auditRecord({ actor:req._principal.username, method:'USER_CREATE', path:'/admin/users', status:201, target:username, role });
        return send(res, 201, { user:publicAccount(account) });
      }
      if (p[2] && req.method === 'PATCH'){
        if(!validId(p[2])) return send(res,404,{error:'user not found'});
        const account=db.users[p[2]]; if (!account) return send(res, 404, { error:'user not found' });
        const r=JSON.parse(await body(req,8192)) || {};
        if (r.email !== undefined){ const email=normalizeEmail(r.email); if(!validEmail(email))return send(res,400,{error:'邮箱地址无效'}); if(normalizeEmail(CFG.adminEmail)&&email===normalizeEmail(CFG.adminEmail))return send(res,409,{error:'该邮箱为管理员保留邮箱'}); const other=accountByEmail(email), otherName=Object.values(db.users||{}).find(a=>String(a.username||'').toLowerCase()===email&&a.id!==account.id); if((other&&other.id!==account.id)||otherName)return send(res,409,{error:'邮箱已被其他账户占用'}); account.email=email; account.emailVerified=true; account.emailVerifiedAt=new Date().toISOString(); account.username=email; }
        if (r.role !== undefined){ if (!['editor','viewer'].includes(String(r.role))) return send(res,400,{error:'角色无效'}); account.role=String(r.role); }
        if (r.enabled !== undefined) account.enabled=!!r.enabled;
        if (r.quotaGB !== undefined){ const q=Number(r.quotaGB); if(!Number.isFinite(q)||q<0.1||q>1024)return send(res,400,{error:'成员配额需在 0.1–1024 GB 之间'}); if(used(undefined,account.id)>q*1024**3)return send(res,409,{error:'新配额低于当前已用空间'}); account.quotaBytes=Math.floor(q*1024**3); }
        if (r.password !== undefined){ const password=String(r.password); if(password.length<10 || password.length>256)return send(res,400,{error:'密码长度需为 10–256 个字符'}); account.salt=crypto.randomBytes(16).toString('hex'); account.passwordHash=passwordDigest(password,account.salt); }
        // 角色/密码/停用变化后撤销该用户全部在线会话；密码变更或停用时同时撤销应用专用密码。
        revokeAccountSessions(account.id);
        if (r.password !== undefined || r.enabled === false) revokeApiTokensForOwner(account.id);
        save(); auditRecord({ actor:req._principal.username, method:'USER_UPDATE', path:'/admin/users/'+account.id, status:200, target:account.username, role:account.role, enabled:account.enabled });
        return send(res,200,{user:publicAccount(account)});
      }
      if (p[2] && req.method === 'DELETE'){
        if(!validId(p[2])) return send(res,404,{error:'user not found'});
        const account=db.users[p[2]]; if(!account)return send(res,404,{error:'user not found'});
        revokeAccountSessions(account.id);
        revokeApiTokensForOwner(account.id);
        delete db.users[account.id];
        const clearedShares = purgeOwnerShares(account.id);
        save();
        // E115：账户删除后清理其下载快照/断点上传/打包任务，避免孤儿运行时文件长期占盘。
        let clearedRuntime = { downloadJobs:0, uploads:0, zipJobs:0 };
        try{ clearedRuntime = cleanupOwnerRuntimeState(account.id); }catch(e){}
        auditRecord({ actor:req._principal.username, method:'USER_DELETE', path:'/admin/users/'+account.id, status:204, target:account.username, clearedRuntime, clearedShares });
        return send(res,204);
      }
      return send(res,405,{error:'method not allowed'});
    }

    /* ── E43 管理员分享总览与强制下线：只给聚合信息 ── */
    if (p[0] === 'admin' && p[1] === 'shares'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      if (req.method === 'GET'){
        const rows = Object.values(db.shares || {}).map(s => ({
          slug:s.slug, ownerId:s.ownerId || 'admin', name:s.name || '', perm:s.perm || 'download',
          itemCount:shareItems(s.slug).length, accessCount:Number(s.accessCount) || 0,
          maxAccess:Number(s.maxAccess) || 0, expires:s.expires || null, created:s.created || null,
          lastAccess:s.lastAccess || null, valid:!!shareValid(s),
        }));
        return send(res,200,{shares:rows});
      }
      if (p[2] && req.method === 'DELETE'){
        if (!validShareSlug(p[2])) return send(res,404,{error:'not found'});
        const sh=db.shares[p[2]];
        if (!sh) return send(res,404,{error:'not found'});
        delete db.shares[p[2]];
        if (db.shareStats && typeof db.shareStats === 'object') delete db.shareStats[p[2]];
        save();
        auditRecord({actor:req._principal.username,method:'SHARE_FORCE_OFFLINE',path:'/admin/shares/'+p[2],status:204,ip:(req.socket && req.socket.remoteAddress) || '?',owner:sh.ownerId||'admin'});
        return send(res,204);
      }
      return send(res,405,{error:'method not allowed'});
    }
    /* ── E44 回收站维护：只返回聚合数字，管理员可预览并显式执行 ── */
    if (p[0] === 'admin' && p[1] === 'trash'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      if (p[2] === 'preview' && req.method === 'GET') return send(res,200,trashPublicStats(trashSweepStats()));
      if (p[2] === 'sweep' && req.method === 'POST'){
        let r = {}; try{ r = JSON.parse(await body(req) || '{}') || {}; }catch(e){ return send(res,400,{error:'bad json'}); }
        if (r.confirm !== true) return send(res,400,{error:'必须显式确认清理',code:'confirmation-required'});
        const result = await withDbWriteLock(() => sweep(Date.now()));
        auditRecord({actor:req._principal.username,method:'TRASH_SWEEP',path:'/admin/trash/sweep',status:200,ip:(req.socket && req.socket.remoteAddress) || '?',roots:result.roots,items:result.items,files:result.files,bytes:result.bytes,retentionDays:result.retentionDays});
        return send(res,200,{ok:true,...trashPublicStats(result)});
      }
      return send(res,405,{error:'method not allowed'});
    }
    /* ── E42 管理员运行策略：回收站保留天数等，仅后台可写 ── */
    if (p[0] === 'admin' && p[1] === 'settings'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      if (req.method === 'GET') return send(res,200,{settings:{trashRetentionDays:Number(CFG.trashRetentionDays)||0}});
      if (req.method === 'PATCH' || req.method === 'POST'){
        let r={}; try{ r=JSON.parse(await body(req,8192))||{}; }catch(e){ return send(res,400,{error:'请求格式无效'}); }
        if (r.trashRetentionDays === undefined) return send(res,400,{error:'没有可保存的配置项'});
        const days=Number(r.trashRetentionDays);
        if (!Number.isInteger(days) || days < 0 || days > 3650) return send(res,400,{error:'回收站保留天数需为 0–3650 的整数（0 表示不自动清理）'});
        try{ persistConfigPatch({trashRetentionDays:days}); }
        catch(e){ return send(res,500,{error:'配置写入失败：'+String(e.message||e).slice(0,180)}); }
        auditRecord({actor:req._principal.username,method:'SETTINGS_UPDATE',path:'/admin/settings',status:200,ip:(req.socket && req.socket.remoteAddress) || '?',fields:'trashRetentionDays',value:days});
        return send(res,200,{ok:true,settings:{trashRetentionDays:Number(CFG.trashRetentionDays)||0}});
      }
      return send(res,405,{error:'method not allowed'});
    }
    /* ── E42 空间完整性审计：只给聚合数字 ── */
    if (p[0] === 'admin' && p[1] === 'space-audit' && req.method === 'GET'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      return send(res,200,{...auditSpaceInvariants(),startup:startupSpaceAudit});
    }
    /* ── E24 账户空间容量总览：只给聚合数字，不暴露成员文件名或内容 ── */
    if (p[0] === 'admin' && p[1] === 'spaces' && req.method === 'GET'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      const spaceOf = (id, username, role, enabled) => {
        const list = ownerItems(id);
        return { id, username, role, enabled, used:used(undefined,id), quota:quotaFor(id), items:list.length,
          files:list.filter(it => !it.trashed && it.kind !== 'folder').length, folders:list.filter(it => !it.trashed && it.kind === 'folder').length };
      };
      const spaces = [spaceOf('admin', ADMIN_USER, 'admin', true)];
      for (const account of Object.values(db.users || {})) spaces.push(spaceOf(account.id, account.username, account.role, account.enabled !== false));
      return send(res,200,{spaces,totalUsed:spaces.reduce((n,x)=>n+x.used,0),totalQuota:spaces.reduce((n,x)=>n+x.quota,0)});
    }

    /* ── 管理后台审计查询（E80-C：筛选、分页、摘要与 CSV 导出；保留旧 ?limit= 兼容） ── */
    if (p[0] === 'admin' && p[1] === 'audit' && req.method === 'GET'){
      if (p.length === 2){
        const limit = Math.max(1, Math.min(200, Number(u.searchParams.get('limit')) || 50));
        return send(res, 200, { entries:readAudit(limit), limit });
      }
      if (p.length === 3 && p[2] === 'query'){
        const resq = auditQuery(u);
        if (resq.error) return send(res, 400, { error:resq.error });
        const limit = Math.max(1, Math.min(200, Number(u.searchParams.get('limit')) || 50));
        const offset = Math.max(0, Math.min(100000, Math.floor(Number(u.searchParams.get('offset')) || 0)));
        const page = resq.entries.slice(offset, offset + limit);
        return send(res, 200, {
          entries:page, total:resq.entries.length, offset, limit,
          hasMore: offset + page.length < resq.entries.length,
          methods:resq.methods, actors:resq.actors,
          summary:resq.summary,
        });
      }
      if (p.length === 3 && p[2] === 'export.csv'){
        const resq = auditQuery(u);
        if (resq.error) return send(res, 400, { error:resq.error });
        const rows = resq.entries.slice(0, 5000);
        const csv = auditCsv(rows);
        auditRecord({ actor:req._principal.username, method:'AUDIT_EXPORT', path:'/admin/audit/export.csv', status:200, count:rows.length });
        const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        res.writeHead(200, {
          'Content-Type':'text/csv; charset=utf-8',
          'Content-Disposition':'attachment; filename="yunshu-audit-' + day + '.csv"',
          'Cache-Control':'no-store',
          'Content-Length':Buffer.byteLength(csv),
        });
        return res.end(csv);
      }
      return send(res, 404, { error:'not found' });
    }

    /* E28: operational health / storage integrity diagnostics (administrator only). */
    if (p[0] === 'admin' && p[1] === 'health' && req.method === 'GET'){
      if (req._principal.role !== 'admin') return send(res,403,{error:'administrator role required'});
      const hd = hostDiskStats();
      const disk = hd ? { total: hd.totalBytes, free: hd.freeBytes, available: hd.freeBytes, totalBytes: hd.totalBytes, freeBytes: hd.freeBytes, usedBytes: hd.usedBytes } : { available:false };
      let missingBlobs=0, sizeMismatch=0, missingVersions=0;
      const scoped = Object.values(db.items);
      for (const it of scoped){
        if (it.kind === 'folder' || !it.hasContent) continue;
        const blob=path.join(BLOBS,safe(it.id));
        if (!fs.existsSync(blob)){ missingBlobs++; continue; }
        try{ if(fs.statSync(blob).size !== Number(it.size||0)) sizeMismatch++; }catch(e){ missingBlobs++; }
        for (const v of (Array.isArray(it.versions)?it.versions:[])){
          const vf=versionPath(it.id,v.id); if(!vf || !fs.existsSync(vf)) missingVersions++;
        }
      }
      let uploadSessions=0;
      try{ uploadSessions=fs.readdirSync(TMP).filter(n=>n.endsWith('.upload.json')).length; }catch(e){}
      return send(res,200,{ok:missingBlobs===0&&sizeMismatch===0&&missingVersions===0,version:8,uptime:Math.round(process.uptime()),revision:currentRevision('admin'),spaces:Object.keys(db.users||{}).length+1,storage:{disk,used:Object.keys(db.users||{}).reduce((n,id)=>n+used(undefined,id),used(undefined,'admin')),quota:QUOTA+Object.values(db.users||{}).reduce((n,a)=>n+quotaFor(a.id),0)},integrity:{checkedFiles:scoped.filter(it=>it.kind!=='folder'&&it.hasContent).length,missingBlobs,sizeMismatch,missingVersions},queues:{zipJobs:zipJobs.size,downloadJobs:downloadJobs.size,downloadQueued:[...downloadJobs.values()].filter(j=>j.status==='queued').length,downloadPreparing:[...downloadJobs.values()].filter(j=>j.status==='preparing').length,downloadReady:[...downloadJobs.values()].filter(j=>j.status==='ready').length,downloadDownloading:[...downloadJobs.values()].filter(j=>j.status==='downloading').length,downloadPaused:[...downloadJobs.values()].filter(j=>j.status==='paused').length,downloadFailed:[...downloadJobs.values()].filter(j=>j.status==='failed').length,uploadSessions},auditLog:{exists:fs.existsSync(AUDITF),bytes:fs.existsSync(AUDITF)?fs.statSync(AUDITF).size:0}});
    }

    /* ── 后台总览 ─────────────────────────────────────── */
    if (p[0] === 'admin' && p[1] === 'stats' && req.method === 'GET'){
      const all = ownerItems(ownerId);
      const byKind = {};
      for (const it of all){ const k = effectiveKindOf(it); byKind[k] = (byKind[k] || 0) + 1; }
      const typeBytes = {};
      for (const it of all){
        if (it.kind !== 'folder'){ const k = effectiveKindOf(it); typeBytes[k] = (typeBytes[k] || 0) + (Number(it.size) || 0); }
      }
      const recent = all
        .filter(it => !it.trashed)
        .sort((a, b) => (b.modified || '').localeCompare(a.modified || ''))
        .slice(0, 8)
        .map(it => ({ id: it.id, name: it.name, kind: effectiveKindOf(it), size: it.size || 0, modified: it.modified, parent: it.parent }));
      const topTypes = Object.entries(typeBytes)
        .map(([kind, bytes]) => ({ kind, bytes }))
        .sort((a, b) => b.bytes - a.bytes)
        .slice(0, 8);
      const liveShares = Object.values(db.shares).filter(s => String(s.ownerId || 'admin') === ownerId && shareValid(s)).length;
      const sharedIds = new Set();
      for (const s of Object.values(db.shares)){
        if (String(s.ownerId || 'admin') !== ownerId || !shareValid(s) || !Array.isArray(s.ids)) continue;
        for (const id of s.ids){ const it = db.items[id]; if (it && itemOwnedBy(it, ownerId) && !trashBlocked(it, ownerId)) sharedIds.add(id); }
      }
      return send(res, 200, {
        ok: true,
        items: all.length,
        folders: all.filter(it => it.kind === 'folder' && !it.trashed).length,
        files: all.filter(it => it.kind !== 'folder' && !it.trashed).length,
        trashed: all.filter(it => it.trashed).length,
        starred: all.filter(it => it.star && !it.trashed).length,
        shared: sharedIds.size,
        byKind, topTypes,
        used: used(undefined, ownerId), quota: quotaFor(ownerId),
        shares: liveShares,
        sessions: countActiveSessions(),
        users: Object.keys(db.users || {}).length + 1,
        roles: { admin:1, editor:Object.values(db.users || {}).filter(a=>a.role==='editor' && a.enabled!==false).length, viewer:Object.values(db.users || {}).filter(a=>a.role==='viewer' && a.enabled!==false).length },
        rev: currentRevision(ownerId),
        uptime: Math.round(process.uptime()),
        version: 8,
        spaceIsolation:'ownerId',
        versionBytes:all.reduce((n,it) => n + versionBytes(it), 0),
        auditLog:fs.existsSync(AUDITF),
        recent,
        emailAuth: emailConfigPublic(),
        config: {
          quotaGB: +CFG.quotaGB, maxFileGB: +CFG.maxFileGB,
          adminUser: ADMIN_USER, sessionHours: +CFG.sessionHours, maxSessionsPerAccount:MAX_SESSIONS_PER_ACCOUNT,
          injectToken: !!CFG.injectToken, trashRetentionDays: +CFG.trashRetentionDays,
          zipLimitGB: +CFG.zipLimitGB, downloadCacheGB:+CFG.downloadCacheGB, versionMaxCount:VERSION_MAX, zipJobs:zipJobs.size, downloadJobs:downloadJobs.size,
        },
      });
    }
    /* ── E47 搜索索引统计 / 全量重建（仅当前账户空间） ───── */
    /* ── E49 流转账本：当前账户空间的操作流水与汇总 ───────── */
    if (p[0] === 'activity' && p.length === 1 && (req.method === 'GET' || req.method === 'DELETE') && PUBLIC_MODE){
      return send(res, 404, { error: 'public mode does not expose activity ledger' });
    }
    if (p[0] === 'activity' && p.length === 1 && req.method === 'GET'){
      const all=activityForOwner(ownerId);
      const stats=activityStats(all);
      const category=String(u.searchParams.get('category') || 'all');
      if(!['all','file','trash','share','version'].includes(category)) return send(res,400,{error:'bad category'});
      const q=activityClean(u.searchParams.get('q') || '', 60).toLocaleLowerCase();
      const itemId=String(u.searchParams.get('itemId') || '');
      if(itemId && !validId(itemId)) return send(res,400,{error:'bad itemId'});
      const limit=Math.max(1,Math.min(100,Math.floor(Number(u.searchParams.get('limit')) || 30)));
      const offset=Math.max(0,Math.floor(Number(u.searchParams.get('offset')) || 0));
      let rows=all;
      if(category !== 'all') rows=rows.filter(e => e.category === category);
      if(itemId) rows=rows.filter(e => e.itemId === itemId);
      if(q) rows=rows.filter(e =>
        (String(e.name || '') + ' ' + String(e.actor || '') + ' ' + String(e.type || '')).toLocaleLowerCase().includes(q) ||
        Object.values(e.detail || {}).some(v => String(v).toLocaleLowerCase().includes(q))
      );
      const total=rows.length;
      const page=rows.slice(offset, offset + limit);
      return send(res,200,{
        items:page, total, offset, limit, hasMore:offset + page.length < total,
        category, q, stats, maxEntries:ACTIVITY_MAX, categories:['file','trash','share','version'],
      });
    }
    if (p[0] === 'activity' && p.length === 1 && req.method === 'DELETE'){
      const cleared=activityForOwner(ownerId).length;
      db.activity[ownerId]=[];
      save();
      auditRecord({ actor:req._principal.username, method:'ACTIVITY_CLEAR', path:'/activity', status:200, cleared });
      return send(res,200,{ ok:true, cleared });
    }

    if (p[0] === 'search' && p[1] === 'stats' && p.length === 2 && req.method === 'GET'){
      const summary = searchIndexSummary(ownerId);
      const eligible = Object.values(db.items).filter(it => itemOwnedBy(it, ownerId) && !it.quarantine && isSearchableText(it)).length;
      return send(res, 200, { ...summary, eligibleTextFiles: eligible });
    }
    if (p[0] === 'search' && p[1] === 'reindex' && p.length === 2 && req.method === 'POST'){
      const r = await syncSearchIndex(ownerId, { force:true });
      return send(res, 200, { ok:true, ...searchIndexSummary(ownerId, r.index), scanned:r.stats.scanned, pruned:r.stats.pruned });
    }

    /* ── 服务端文件搜索：名称 / 路径 / 持久化文本索引 ─────── */
    if (p[0] === 'search' && req.method === 'GET'){
      const rawQuery = String(u.searchParams.get('q') || '').trim().slice(0, 120);
      const query = rawQuery.toLocaleLowerCase();
      const limit = Math.max(1, Math.min(100, Number(u.searchParams.get('limit')) || 50));
      const offset = Math.max(0, Math.floor(Number(u.searchParams.get('offset')) || 0));
      if (!query) return send(res, 200, { query:'', total:0, offset, limit, hasMore:false, results:[] });
      /* 与前端 E9 语法保持一致：type:/tag:/owner:/is:/size: 只作为过滤条件，
         不参与名称、路径、正文的词项匹配；否则 type:代码 云枢 会把 type:代码 当正文词。 */
      const filterNames = { '类型':'type', '标签':'tag', '所有者':'owner', '大小':'size' };
      const filters = { type:[], tag:[], owner:[], is:[], size:[] };
      const terms = [];
      for (const token of query.split(/\s+/).filter(Boolean).slice(0, 12)){
        const m = token.match(/^(type|类型|tag|标签|owner|所有者|is|size|大小)[:：](.+)$/i);
        if (!m){ terms.push(token); continue; }
        const key = filterNames[m[1]] || m[1].toLowerCase();
        if (filters[key]) filters[key].push(m[2]);
      }
      terms.splice(8);
      const e9Group = { pdf:'doc', doc:'doc', sheet:'doc', slide:'doc', image:'image', video:'video', audio:'audio', archive:'other', code:'other', fig:'other', file:'other' };
      const e9Label = { folder:'文件夹', pdf:'PDF 文档', doc:'Word 文档', sheet:'表格', slide:'演示文稿', image:'图片', video:'视频', audio:'音频', archive:'压缩包', code:'代码 / 文本', fig:'设计源文件', file:'文件' };
      const e9Limit = value => {
        const m = String(value).match(/^([<>])(\d+(?:\.\d+)?)(b|kb|mb|gb)?$/);
        return m ? [m[1], +m[2] * ({ b:1, kb:1024, mb:1048576, gb:1073741824 })[m[3] || 'mb']] : null;
      };
      const e9Filter = it => {
        for (const value of filters.type){
          if (it.kind === 'folder') return false;
          const group = e9Group[it.kind] || 'other';
          if (!(group === value || it.kind === value || String(e9Label[it.kind] || '').toLowerCase().includes(value))) return false;
        }
        for (const value of filters.tag) if (![...e62ManualTags(it), ...e62AutoTags(it)].some(t => t.toLowerCase().includes(value))) return false;
        for (const value of filters.owner) if (!String(it.owner || '我').toLowerCase().includes(value)) return false;
        for (const value of filters.is){
          if (value === 'star' || value === '收藏'){ if (!it.star) return false; }
          else if (value === 'shared' || value === '共享'){ if (!(it.shared && it.shared.length)) return false; }
          else if (value === 'folder' || value === '文件夹'){ if (it.kind !== 'folder') return false; }
          else if (value === 'file' || value === '文件'){ if (it.kind === 'folder') return false; }
          else return false;
        }
        for (const value of filters.size){
          const r = e9Limit(value);
          if (!r || it.kind === 'folder') return false;
          if (r[0] === '>' ? (it.size || 0) <= r[1] : (it.size || 0) >= r[1]) return false;
        }
        return true;
      };
      const includeTrashed = u.searchParams.get('includeTrashed') === '1';
      let indexSync = null, indexDocs = {};
      if (terms.length){
        indexSync = await syncSearchIndex(ownerId);
        indexDocs = indexSync.index.docs || {};
      }
      const matches = [];
      const pathOf = it => {
        const names = [it.name], seen = new Set([it.id]); let parent = it.parent;
        while (parent && parent !== 'root' && !seen.has(parent)){
          seen.add(parent); const p0 = db.items[parent]; if (!p0 || !itemOwnedBy(p0, ownerId)) break; names.unshift(p0.name); parent = p0.parent;
        }
        return names.join(' / ');
      };
      const cleanSnippet = value => String(value || '')
        .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, ' ')
        .replace(/\s+/g, ' ').trim().slice(0, 220);
      for (const it of Object.values(db.items)){
        if (!itemOwnedBy(it, ownerId) || (!includeTrashed && trashBlocked(it, ownerId))) continue;
        /* E123：隔离文件不出现在搜索结果（名称/路径/正文均不命中），与回收站隐藏语义一致 */
        if (it.quarantine) continue;
        if (!e9Filter(it)) continue;
        const hasTerms = terms.length > 0;
        const rawPath = pathOf(it);
        const fullPath = rawPath.toLocaleLowerCase();
        const effTags = [...new Set([...e62ManualTags(it), ...e62AutoTags(it)])];
        const nameHay = (String(it.name || '') + ' ' + String(it.tag || '') + ' ' + effTags.join(' ')).toLocaleLowerCase();
        const nameMatch = hasTerms ? terms.every(t => nameHay.includes(t)) : true;
        const pathMatch = hasTerms ? terms.every(t => fullPath.includes(t)) : true;
        let hay = fullPath, rawHay = rawPath, snippet = '', contentMatch = false, contentOffset = -1;
        // 只有名称和路径都没有全量命中时才查正文；正文来自增量维护的持久化索引，不再每次读盘。
        if (hasTerms && !nameMatch && !pathMatch && it.kind !== 'folder'){
          const entry = indexDocs[it.id];
          if (entry && typeof entry.text === 'string' && entry.text.length){
            rawHay = rawPath + '\n' + entry.text;
            hay = fullPath + '\n' + entry.text.toLocaleLowerCase();
            contentOffset = fullPath.length + 1;
            contentMatch = terms.every(t => hay.includes(t));
          }
        }
        if (!nameMatch && !pathMatch && !contentMatch) continue;
        const match = nameMatch ? 'name' : (pathMatch ? 'path' : 'content');
        if (match === 'content'){
          /* 多词查询时，首词可能只在路径里；必须在正文区间找最早出现的关键词，
             否则会出现 match=content 却没有摘要的“内容命中”空结果。 */
          let idx = -1;
          const from = contentOffset >= 0 ? contentOffset : fullPath.length;
          for (const t of terms){
            const at = hay.indexOf(t, from);
            if (at >= 0 && (idx < 0 || at < idx)) idx = at;
          }
          if (idx >= 0){
            let start = Math.max(from, idx - 80);
            let end = Math.min(rawHay.length, idx + 180);
            // 切在词/标点边界，避免摘要从半个单词开始。
            if (start > from){
              const boundary = rawHay.slice(start, idx).search(/[\s，。；、,.;:!?！？]/);
              if (boundary >= 0) start += boundary + 1;
            }
            while (end < rawHay.length && !/[\s，。；、,.;:!?！？]/.test(rawHay[end])) end++;
            snippet = cleanSnippet((start > from ? '…' : '') + rawHay.slice(start, end) + (end < rawHay.length ? '…' : ''));
          }
        }
        const snippetRanges = snippet ? computeSnippetRanges(snippet, terms) : [];
        matches.push({ id:it.id, name:it.name, kind:it.kind, size:it.size || 0, modified:it.modified || '', parent:it.parent || 'root', trashed:!!it.trashed, path:rawPath, snippet, snippetRanges, match });
      }
      matches.sort((a,b) => (b.modified || '').localeCompare(a.modified || ''));
      const total = matches.length;
      const page = matches.slice(offset, offset + limit);
      const indexInfo = indexSync ? { ...searchIndexSummary(ownerId, indexSync.index), scanned:indexSync.stats.scanned, reused:indexSync.stats.reused, pruned:indexSync.stats.pruned, recovered:indexSync.stats.recovered } : null;
      return send(res, 200, { query, total, offset, limit, hasMore: offset + page.length < total, results:page, index:indexInfo });
    }

    /* ── E62 标签系统：手动标签 + 自动规则标签 + 组合统计 ── */
    if (p[0] === 'tags'){
      if (p.length === 1 && req.method === 'GET'){
        const map = new Map();
        for (const it of ownerItems(ownerId)){
          if (it.trashed) continue;
          const manual = e62ManualTags(it), auto = e62AutoTags(it);
          for (const t of manual){ if (!map.has(t)) map.set(t, { name:t, manualCount:0, autoCount:0 }); map.get(t).manualCount++; }
          for (const t of auto){ if (!map.has(t)) map.set(t, { name:t, manualCount:0, autoCount:0 }); map.get(t).autoCount++; }
        }
        const tags = [...map.values()].map(x => ({ ...x, count: x.manualCount + x.autoCount, color: e62TagColor(ownerId, x.name), autoOnly: x.manualCount === 0 }))
          .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'zh-Hans-CN'));
        return send(res, 200, { tags, total: tags.length, rules:['类型','大文件','近期','剪贴板','关键词'] });
      }
      if (p[1] === 'batch' && p.length === 2 && req.method === 'POST'){
        const r = JSON.parse(await body(req)) || {};
        const mode = ['add','remove','replace'].includes(String(r.mode || '')) ? String(r.mode) : 'add';
        const rawTags = Array.isArray(r.tags) ? r.tags.slice(0, 30) : [];
        const tags = []; for (const t of rawTags){ const n = e62NormTag(t); if (n && !tags.includes(n)) tags.push(n); }
        if (mode !== 'remove' && !tags.length) return send(res, 400, { error:'no tags' });
        const ids = [...new Set((Array.isArray(r.ids) ? r.ids : []).filter(validId))].slice(0, 200);
        let updated = 0;
        for (const id of ids){
          const it = db.items[id];
          if (!it || !itemOwnedBy(it, ownerId) || it.trashed) continue;
          const cur = e62ManualTags(it);
          let next = mode === 'add' ? [...cur, ...tags.filter(t => !cur.includes(t))] : mode === 'remove' ? cur.filter(t => !tags.includes(t)) : tags.slice();
          next = [...new Set(next)].slice(0, 20);
          if (JSON.stringify(next) === JSON.stringify(cur)) continue;
          it.tags = next; it.tag = next[0] || ''; it._rev = bumpRevision(ownerId); updated++;
          recordActivity(ownerId, 'tag', { actor:'我', itemId:id, name:it.name, kind:it.kind, size:Number(it.size || 0), detail:{ tags:next.join('、').slice(0,120), mode } });
        }
        if (updated) save();
        auditRecord({ actor:req._principal.username, method:'TAGS_BATCH', path:'/tags/batch', status:200, mode, updated, requested:ids.length });
        return send(res, 200, { ok:true, updated, ids, tags });
      }
      if (p[1] === 'meta' && p.length === 2 && req.method === 'POST'){
        const r = JSON.parse(await body(req)) || {};
        const name = e62NormTag(r.name); const color = String(r.color || '');
        if (!name || !/^#[0-9a-f]{6}$/i.test(color)) return send(res, 400, { error:'bad tag meta' });
        const scope = String(ownerId); if (!db.tagMeta[scope] || typeof db.tagMeta[scope] !== 'object') db.tagMeta[scope] = {};
        db.tagMeta[scope][name] = color.toLowerCase(); save();
        return send(res, 200, { ok:true, name, color:db.tagMeta[scope][name] });
      }
      if (p[1] && p.length === 2 && req.method === 'DELETE'){
        const name = e62NormTag(decodeURIComponent(p[1]));
        if (!name) return send(res, 400, { error:'bad tag' });
        let updated = 0;
        for (const it of Object.values(db.items)){
          if (!itemOwnedBy(it, ownerId)) continue;
          const cur = e62ManualTags(it); if (!cur.includes(name)) continue;
          const next = cur.filter(t => t !== name); it.tags = next; it.tag = next[0] || ''; it._rev = bumpRevision(ownerId); updated++;
        }
        const scope = String(ownerId); if (db.tagMeta[scope]) delete db.tagMeta[scope][name];
        if (updated) save();
        auditRecord({ actor:req._principal.username, method:'TAG_DELETE', path:'/tags/' + encodeURIComponent(name), status:200, updated });
        return send(res, 200, { ok:true, name, removedFrom:updated, filesDeleted:0 });
      }
      if (p[1] === 'auto' && p.length === 2 && req.method === 'GET'){
        return send(res, 200, { rules:[
          { id:'kind', label:'按文件类型', tags:['图片','视频','音频','文档','表格','演示文稿','压缩包','代码'] },
          { id:'size', label:'大文件（≥50MB）', tags:['大文件'] }, { id:'recent', label:'近 7 天改动', tags:['近期'] },
          { id:'source', label:'剪贴板来源', tags:['剪贴板'] }, { id:'keywords', label:'文件名/正文关键词', tags:['合同','预算','设计','会议','报告','数据','需求'] },
        ] });
      }
      return send(res, 404, { error:'not found' });
    }

    /* ── E62 存储清理助手：配额、构成、版本占用与重复文件扫描 ── */
    if (p[0] === 'storage' && p[1] === 'overview' && p.length === 2 && req.method === 'GET'){
      const all = ownerItems(ownerId);
      const active = all.filter(it => !it.trashed);
      const quota = quotaFor(ownerId), usedBytes = used(undefined, ownerId);
      const byMap = new Map();
      for (const it of active){
        if (it.kind === 'folder') continue;
        const k = effectiveKindOf(it);
        const cur = byMap.get(k) || { kind:k, bytes:0, count:0 };
        cur.bytes += Number(it.size || 0); cur.count++; byMap.set(k, cur);
      }
      const byKind = [...byMap.values()].sort((a, b) => b.bytes - a.bytes);
      const largest = active.filter(it => it.kind !== 'folder').sort((a, b) => (b.size || 0) - (a.size || 0)).slice(0, 8)
        .map(it => ({ id:it.id, name:it.name, kind:effectiveKindOf(it), size:Number(it.size || 0), modified:it.modified || '', path:e62PathOf(it, ownerId) }));
      const verTop = active.filter(it => versionBytes(it) > 0).map(it => ({ id:it.id, name:it.name, kind:effectiveKindOf(it), size:Number(it.size || 0), versionCount:it.versions.length, versionBytes:versionBytes(it), modified:it.modified || '' })).sort((a, b) => b.versionBytes - a.versionBytes).slice(0, 8);
      const trashBytes = all.filter(it => it.trashed).reduce((n, it) => n + Number(it.size || 0) + versionBytes(it), 0);
      const totalVersionBytes = all.reduce((n, it) => n + versionBytes(it), 0);
      let dupGroups = [];
      try{ dupGroups = await e62Duplicates(ownerId); }catch(e){ dupGroups = []; }
      return send(res, 200, {
        quota, used: usedBytes, free: Math.max(0, quota - usedBytes), percent: quota > 0 ? Math.min(100, Math.round(usedBytes / quota * 1000) / 10) : 0,
        disk: hostDiskStats(),
        items: all.length, files: active.filter(it => it.kind !== 'folder').length, folders: active.filter(it => it.kind === 'folder').length,
        trashed: all.filter(it => it.trashed).length, trashBytes, versionBytes: totalVersionBytes, vaultBytes: vaultUsedBytes(ownerId), versionTop: verTop,
        byKind, largest, duplicates: dupGroups, duplicateGroups: dupGroups.length, duplicateWasted: dupGroups.reduce((n, g) => n + g.wasted, 0),
        policy: e62VersionPolicy(ownerId), versionMax: VERSION_MAX, scannedAt:new Date().toISOString(),
      });
    }

    /* ── 文件内容预览 ─────────────────────────────────── */
    if (p[0] === 'files' && p[2] === 'preview' && req.method === 'GET'){
      if (!validId(p[1])) return send(res,404,{error:'not found'});
      const id = p[1];
      const it = db.items[id];
      if (!itemOwnedBy(it, ownerId) || trashBlocked(it, ownerId)) return send(res, 404, { error: 'not found' });
      /* E122：隔离文件预览与历史版本拦截，禁止返回空预览/历史版本内容 */
      if (it.quarantine) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
      const abs = path.join(BLOBS, safe(id));
      const mime = it.mime || mimeOf(it.name) || 'application/octet-stream';
      const base = { id, name: it.name, kind: it.kind, mime, size: it.size || 0, modified: it.modified, parent: it.parent };
      if (it.kind === 'folder') return send(res, 200, { ...base, folder: folderOf(id, ownerId).length });
      /* Office Open XML：只读提取文本，不伪装成版式保真预览或在线编辑。 */
      const officeExt=path.extname(it.name||'').toLowerCase();
      if(['.docx','.pptx','.xlsx'].includes(officeExt)){
        if(!fs.existsSync(abs)) return send(res,404,{error:'office document content missing'});
        try{ const office=await officePreview(abs,officeExt); return send(res,200,{...base,...office,previewKind:'office-text',readOnly:true}); }
        catch(e){ return send(res,e.code===413?413:400,{error:'Office preview failed: '+String(e.message||e)}); }
      }
      /* 文本类：读前 N 字节，尽力 UTF-8 解码 */
      const textKinds = { text: 1 };
      if (textKinds[it.kind] || /^text\/|json|xml|javascript|svg|markdown|csv/.test(mime) || /\.(md|txt|csv|json|js|ts|jsx|tsx|css|html|xml|svg|yml|yaml|ini|log|py|java|c|cpp|go|rs|sh|sql|vue|php|rb|toml|conf)$/i.test(it.name)){
        if (!fs.existsSync(abs)) return send(res, 200, { ...base, text: '', truncated: false });
        const st = fs.statSync(abs);
        const n = Math.min(st.size, TEXT_PREVIEW_MAX);
        const fd = fs.openSync(abs, 'r');
        const buf = Buffer.alloc(n);
        fs.readSync(fd, buf, 0, n, 0);
        fs.closeSync(fd);
        const truncated = st.size > TEXT_PREVIEW_MAX;
        let text = buf.toString('utf8');
        if (text.includes('\uFFFD') && buf.length > 0){
          // 含替换符：可能是 UTF-16 或 GBK，尝试 UTF-16LE 解码
          const t16 = buf.toString('utf16le');
          if (!t16.includes('\uFFFD')) text = t16;
        }
        return send(res, 200, { ...base, text, truncated, encoding: 'utf8', previewKind: 'text' });
      }
      /* 可直接嵌入的媒体/文档：返回带令牌的内容地址 */
      if (['image', 'video', 'audio', 'pdf'].includes(it.kind)){
        return send(res, 200, {
          ...base,
          contentUrl: '/files/' + encodeURIComponent(id) + '/content' + (TOKEN ? '?token=' + encodeURIComponent(TOKEN) : ''),
          previewKind: 'media',
        });
      }
      if (it.kind === 'archive'){
        return send(res, 200, {
          ...base,
          contentUrl: '/files/' + encodeURIComponent(id) + '/download',
          previewKind: 'archive',
        });
      }
      return send(res, 200, { ...base, previewKind: 'none' });
    }

    /* E67 系统自检与损坏文件隔离（仅管理员） */
    if (p[0] === 'diagnostics'){
      if (req._principal.role !== 'admin') return send(res, 403, { error:'administrator role required', code:'ADMIN_REQUIRED' });
      if (p.length === 1 && req.method === 'GET'){
        return send(res, 200, collectDiagnostics());
      }
      if (p[1] === 'quarantine' && p.length === 2 && req.method === 'POST'){
        if (!/application\/json/i.test(String(req.headers['content-type'] || ''))) return send(res, 415, { error:'expecting application/json' });
        let r; try{ r = JSON.parse((await body(req, 32 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, 400, { error:'bad json' }); }
        const diag = collectDiagnostics();
        const wanted = Array.isArray(r.ids) ? new Set(r.ids.map(String)) : null;
        const targets = diag.broken.filter(b => !wanted || wanted.has(b.id));
        const done = [];
        for (const b of targets){
          const it = db.items[b.id];
          if (!it || it.quarantine) continue;
          let moved = null;
          const abs = path.join(BLOBS, safe(b.id));
          try{
            if (fs.existsSync(abs) && fs.statSync(abs).isFile()){
              moved = path.basename(abs) + '.corrupt-' + Date.now();
              fs.renameSync(abs, path.join(BLOBS, moved));
            }
          }catch(e){ moved = null; }
          it.quarantine = { at:new Date().toISOString(), reason:b.reason, originalSize:Number(it.size || 0), actualSize:b.actual == null ? null : Number(b.actual), movedTo:moved };
          it.hasContent = false; it._rev = bumpRevision(it.ownerId || 'admin');
          dropThumbOnContentChange(it.id, it); /* E117：隔离文件同步清理旧缩略图，避免继续返回陈旧缩略图 */
          recordActivity(it.ownerId || 'admin', 'update', { actor:'我', itemId:it.id, name:it.name, kind:it.kind,
            detail:{ quarantine:true, reason:b.reason } });
          done.push({ id:b.id, name:it.name, reason:b.reason, movedTo:moved });
        }
        /* E120：隔离文件后立即取消并清理引用它的下载快照，避免旧任务继续输出隔离文件内容。 */
        if (done.length){
          const byOwner = new Map();
          for (const d of done){
            const it = db.items[d.id];
            const o = String((it && it.ownerId) || 'admin');
            if (!byOwner.has(o)) byOwner.set(o, []);
            byOwner.get(o).push(d.id);
          }
          for (const [o, ids] of byOwner){ try{ invalidateDownloadJobsForIds(o, ids); }catch(e){} }
          /* E123：若该账户已有持久化搜索索引，立即同步清理隔离文件正文条目，避免索引残留内容 */
          for (const o of byOwner.keys()){
            if (fs.existsSync(searchIndexFile(o))){ try{ await syncSearchIndex(o); }catch(err){} }
          }
        }
        if (done.length){
          save();
          auditRecord({ actor:req._principal.username, method:'DIAGNOSTICS_QUARANTINE', path:'/diagnostics/quarantine', status:200, count:done.length });
        }
        return send(res, 200, { ok:true, quarantined:done, diagnostics:collectDiagnostics() });
      }
      return send(res, 404, { error:'not found' });
    }

    /* E66 通知中心 + E84 通知中心 2.0：查询筛选/分页/统计与删除管理 */
    if (p[0] === 'notifications'){
      const scope = ownerId;
      const list = () => Array.isArray(db.notifications[scope]) ? db.notifications[scope] : [];
      const notifTypes = ['comment','share_edit','share_access','remote','approval','drop','share'];
      if (p.length === 1 && req.method === 'GET'){
        const status = String(u.searchParams.get('status') || 'all').trim().toLowerCase();
        if (!['all','unread','read'].includes(status)) return send(res, 400, { error:'invalid notification status', code:'NOTIF_STATUS_INVALID' });
        const type = String(u.searchParams.get('type') || 'all').trim().toLowerCase();
        if (type !== 'all' && !notifTypes.includes(type)) return send(res, 400, { error:'invalid notification type', code:'NOTIF_TYPE_INVALID' });
        const q = String(u.searchParams.get('q') || '').trim().toLowerCase().slice(0, 160);
        const all = list().slice().sort((a,b) => String(b.at || '').localeCompare(String(a.at || '')));
        const unread = all.filter(n => !n.read).length;
        const limit = Math.max(1, Math.min(100, Number(u.searchParams.get('limit')) || 30));
        const offset = Math.max(0, Math.min(1000000, Math.floor(Number(u.searchParams.get('offset')) || 0)));
        const byType = {}; for (const k of notifTypes) byType[k] = 0;
        for (const n of all){ const k = String(n.type || 'share'); byType[k] = (byType[k] || 0) + 1; }
        const counts = { total: all.length, unread, read: all.length - unread, byType };
        const filtered = all.filter(n => {
          if (status === 'unread' && n.read) return false;
          if (status === 'read' && !n.read) return false;
          if (type !== 'all'){
            const nt = String(n.type || 'share');
            if (type === 'share_access'){ if (nt !== 'share_access' && nt !== 'share') return false; }
            else if (nt !== type) return false;
          }
          if (q){
            const hay = [n.actor, n.name, n.shareName, n.share, n.approvalEvent, n.type].map(v => String(v || '')).join(' ').toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        });
        const pageItems = filtered.slice(offset, offset + limit);
        return send(res, 200, { items: pageItems, total: filtered.length, allTotal: all.length, offset, limit,
          hasMore: offset + pageItems.length < filtered.length, unread, counts });
      }
      if (p[1] === 'read' && p.length === 2 && req.method === 'POST'){
        if (!/application\/json/i.test(String(req.headers['content-type'] || ''))) return send(res, 415, { error:'expecting application/json' });
        let r; try{ r = JSON.parse((await body(req, 32 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, 400, { error:'bad json' }); }
        const listNow = list(); let changed = 0;
        if (r.all === true || !Array.isArray(r.ids)){
          for (const n of listNow){ if (!n.read){ n.read = true; n.readAt = new Date().toISOString(); changed++; } }
        } else {
          const want = new Set(r.ids.map(String).slice(0, 500));
          for (const n of listNow){ if (want.has(n.id) && !n.read){ n.read = true; n.readAt = new Date().toISOString(); changed++; } }
        }
        if (changed) save();
        return send(res, 200, { ok:true, changed, unread: listNow.filter(n => !n.read).length });
      }
      if (p[1] === 'delete' && p.length === 2 && req.method === 'POST'){
        if (PUBLIC_MODE) return send(res, 404, { error:'not found' });
        if (!/application\/json/i.test(String(req.headers['content-type'] || ''))) return send(res, 415, { error:'expecting application/json' });
        let r; try{ r = JSON.parse((await body(req, 32 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'bad json' }); }
        const listNow = list(); const remove = new Set();
        if (Array.isArray(r.ids)){
          if (!r.ids.length || r.ids.length > 500) return send(res, 400, { error:'ids must contain 1-500 notification ids', code:'NOTIF_DELETE_INVALID' });
          for (const id of r.ids) remove.add(String(id));
        } else if (r.mode === 'read'){
          for (const n of listNow){ if (n.read) remove.add(n.id); }
        } else if (r.mode === 'all'){
          if (r.confirm !== true) return send(res, 400, { error:'confirm required to delete all notifications', code:'NOTIF_CONFIRM_REQUIRED' });
          for (const n of listNow) remove.add(n.id);
        } else {
          return send(res, 400, { error:'provide ids or mode=read|all', code:'NOTIF_DELETE_INVALID' });
        }
        let removed = 0; const kept = [];
        for (const n of listNow){ if (remove.has(n.id)) removed++; else kept.push(n); }
        if (removed){ db.notifications[scope] = kept; save(); }
        return send(res, 200, { ok:true, removed, remaining: kept.length, unread: kept.filter(n => !n.read).length });
      }
      return send(res, 404, { error:'not found' });
    }

    /* E74 文档协同房间：在线成员、光标行号与修订同步 */
    if (p[0] === 'files' && p[2] === 'collab' && !PUBLIC_MODE){
      if (!validId(p[1])) return send(res, 404, { error:'not found' });
      const docId = p[1], doc = db.items[docId];
      if (!itemOwnedBy(doc, ownerId) || trashBlocked(doc, ownerId) || doc.kind === 'folder') return send(res, 404, { error:'not found' });
      if (!e64TextName(doc.name) && !/^text\//i.test(String(doc.mime || ''))) return send(res, 415, { error:'该文件不支持协同编辑' });
      if (p.length === 4 && p[3] === 'leave' && req.method === 'POST'){
        let r; try{ r = JSON.parse((await body(req, 8 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'bad json' }); }
        const cid = String(r.clientId || '');
        if (/^[A-Za-z0-9_-]{6,64}$/.test(cid)){
          const room = collabRooms.get(collabRoomKey(ownerId, docId));
          if (room){ room.participants.delete(cid); collabPrune(room); }
        }
        return send(res, 200, { ok:true });
      }
      if (p.length === 3 && req.method === 'GET'){
        const cid = String(u.searchParams.get('clientId') || '');
        if (!/^[A-Za-z0-9_-]{6,64}$/.test(cid)) return send(res, 400, { error:'clientId required', code:'COLLAB_CLIENT_REQUIRED' });
        const line = Math.max(0, Math.min(1000000, Math.floor(Number(u.searchParams.get('line')) || 0)));
        const col = Math.max(0, Math.min(1000000, Math.floor(Number(u.searchParams.get('col')) || 0)));
        const room = collabPrune(collabRoom(ownerId, docId));
        const prev = room.participants.get(cid);
        room.participants.set(cid, {
          clientId:cid, name:String(req._principal.username || '成员').slice(0, 80), role:req._principal.role || 'editor',
          color:collabColor(cid), line, col, joinedAt:(prev && prev.joinedAt) || new Date().toISOString(), lastSeen:Date.now(),
        });
        const rev = String(doc._rev || 0);
        const sinceRev = String(u.searchParams.get('sinceRev') || '');
        const list = [...room.participants.values()].map(x => ({ ...collabPub(x), self:x.clientId === cid }));
        return send(res, 200, {
          ok:true, docId, revision:rev, etag:itemEtag(doc), modified:doc.modified || null,
          changed:!!sinceRev && sinceRev !== rev, participants:list, activeCount:list.length,
        });
      }
      return send(res, 404, { error:'not found' });
    }

/* E75/E79 远程链接下载 2.0：断点续传、暂停/恢复、多连接、限速、定时、自动重试与归档目录 */
    if (p[0] === 'remote' && !PUBLIC_MODE){
      if (p.length === 1 && req.method === 'GET'){
        const jobs = Object.values(db.remoteJobs || {}).filter(j => j && String(j.ownerId || 'admin') === ownerId)
          .sort((a, b) => String(b.created || '').localeCompare(String(a.created || ''))).map(remoteJobView);
        return send(res, 200, { jobs, limits:{ maxBytes:MAX_FILE, maxConnections:4, maxSpeedLimit:100 * 1024 * 1024, maxAutoRetry:5 } });
      }
      if (p.length === 1 && req.method === 'POST'){
        let r; try{ r = JSON.parse((await body(req, 64 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        let parsedUrl;
        try{ parsedUrl = await remoteValidateUrl(r.url); }
        catch(e){ return send(res, e.statusCode || 400, { error:e.message, code:e.code || 'REMOTE_BAD_URL' }); }
        if (r.parent !== undefined && r.parent !== 'root' && !parentIsValid(r.parent, ownerId)) return send(res, 400, { error:'目标文件夹无效' });
        let reqName = '';
        if (r.name !== undefined && r.name !== null && String(r.name).trim()){
          reqName = remoteCleanName(r.name);
          if (!reqName || !validName(reqName)) return send(res, 400, { error:'文件名无效' });
        }
        let scheduledAt = null;
        if (r.scheduledAt !== undefined && r.scheduledAt !== null && String(r.scheduledAt).trim()){
          const st = Date.parse(String(r.scheduledAt));
          if (!Number.isFinite(st)) return send(res, 400, { error:'定时开始时间无效', code:'REMOTE_BAD_SCHEDULE' });
          if (st > Date.now()) scheduledAt = new Date(st).toISOString();
        }
        let archiveFolder = '';
        if (r.archiveFolder !== undefined && r.archiveFolder !== null && String(r.archiveFolder).trim()){
          archiveFolder = remoteCleanName(r.archiveFolder);
          if (!archiveFolder || !validName(archiveFolder) || archiveFolder === '.' || archiveFolder === '..') return send(res, 400, { error:'归档文件夹名称无效', code:'REMOTE_BAD_ARCHIVE' });
        }
        const connections = remoteClampInt(r.connections === undefined ? transferPolicyFor(ownerId).remoteLanes : r.connections, 1, 4, 1);
        const speedLimit = remoteClampInt(r.speedLimit, 0, 100 * 1024 * 1024, 0);
        const autoRetry = remoteClampInt(r.autoRetry, 0, 5, 0);
        const id = 'rm' + crypto.randomBytes(9).toString('hex');
        const nowIso = new Date().toISOString();
        db.remoteJobs[id] = {
          id, ownerId, url:parsedUrl.href, name:reqName, parent:(r.parent && r.parent !== 'root') ? r.parent : 'root',
          status:'queued', bytes:0, total:null, fileId:null, fileName:'', error:'',
          connections, speedLimit, autoRetry, retries:0, scheduledAt, retryAt:null, archiveFolder,
          resume:null, pauseRequested:false, pausedAt:null,
          created:nowIso, updated:nowIso, finishedAt:null,
        };
        save();
        auditRecord({ actor:req._principal.username, method:'REMOTE_CREATE', path:'/remote', status:201, owner:ownerId, connections, speedLimit, autoRetry, scheduled:!!scheduledAt });
        setImmediate(remotePump);
        return send(res, 201, { ok:true, job:remoteJobView(db.remoteJobs[id]) });
      }
      if (p.length === 2 && p[1]){
        if (!validId(p[1])) return send(res, 404, { error:'任务不存在' });
        const job = db.remoteJobs[p[1]];
        if (!job || String(job.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'任务不存在' });
        if (req.method === 'GET') return send(res, 200, { job:remoteJobView(job) });
        if (req.method === 'DELETE'){
          if (remoteLive.has(job.id) || job.status === 'queued' || job.status === 'paused') return send(res, 409, { error:'请先取消进行中的任务', code:'REMOTE_ACTIVE' });
          remoteCleanResumeTmp(job);
          delete db.remoteJobs[job.id]; save();
          return send(res, 200, { ok:true });
        }
      }
      if (p.length === 3 && p[1] && p[2] === 'cancel' && req.method === 'POST'){
        if (!validId(p[1])) return send(res, 404, { error:'任务不存在' });
        try{ await body(req, 4 * 1024); }catch(_){}
        const job = db.remoteJobs[p[1]];
        if (!job || String(job.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'任务不存在' });
        if (['done', 'failed', 'canceled'].includes(job.status)) return send(res, 409, { error:'任务已结束', code:'REMOTE_DONE' });
        const ctl = remoteAborts.get(job.id), live = remoteLive.get(job.id);
        job.cancelRequested = true; job.pauseRequested = false; job.scheduledAt = null; job.retryAt = null; job.updated = new Date().toISOString();
        if (ctl){
          ctl.aborted = true; ctl.paused = false;
          for (const rq of ctl.reqSet){ try{ rq.destroy(); }catch(_){} }
          if (live){ live.status = 'canceled'; live.pauseRequested = false; live.error = '已取消'; }
        } else {
          remoteCleanResumeTmp(job);
          job.status = 'canceled'; job.error = '已取消'; job.finishedAt = job.updated;
        }
        save();
        return send(res, 200, { ok:true, job:remoteJobView(job) });
      }
      if (p.length === 3 && p[1] && p[2] === 'retry' && req.method === 'POST'){
        if (!validId(p[1])) return send(res, 404, { error:'任务不存在' });
        try{ await body(req, 4 * 1024); }catch(_){}
        const job = db.remoteJobs[p[1]];
        if (!job || String(job.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'任务不存在' });
        if (remoteLive.has(job.id)) return send(res, 409, { error:'任务仍在运行', code:'REMOTE_ACTIVE' });
        if (!['failed', 'canceled'].includes(job.status)) return send(res, 409, { error:'当前状态不可重试', code:'REMOTE_NOT_RETRYABLE' });
        remoteCleanResumeTmp(job);
        job.status = 'queued'; job.cancelRequested = false; job.pauseRequested = false; job.bytes = 0; job.total = null; job.fileId = null; job.fileName = '';
        job.error = ''; job.finishedAt = null; job.retries = 0; job.retryAt = null; job.scheduledAt = null; job.pausedAt = null; job.updated = new Date().toISOString();
        save();
        setImmediate(remotePump);
        return send(res, 200, { ok:true, job:remoteJobView(job) });
      }
      if (p.length === 3 && p[1] && p[2] === 'pause' && req.method === 'POST'){
        if (!validId(p[1])) return send(res, 404, { error:'任务不存在' });
        try{ await body(req, 4 * 1024); }catch(_){}
        const job = db.remoteJobs[p[1]];
        if (!job || String(job.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'任务不存在' });
        if (['done', 'failed', 'canceled'].includes(job.status)) return send(res, 409, { error:'任务已结束', code:'REMOTE_DONE' });
        if (job.status === 'paused' && !remoteLive.has(job.id)) return send(res, 200, { ok:true, job:remoteJobView(job) });
        const ctl = remoteAborts.get(job.id), live = remoteLive.get(job.id);
        if (ctl && live){
          ctl.paused = true; live.pauseRequested = true; live.error = '';
          job.pauseRequested = true; job.updated = new Date().toISOString(); save();
          for (const rq of ctl.reqSet){ try{ rq.destroy(); }catch(_){} }
          return send(res, 200, { ok:true, job:remoteJobView(job) });
        }
        job.status = 'paused'; job.pauseRequested = false; job.error = ''; job.updated = new Date().toISOString(); job.pausedAt = job.updated; job.finishedAt = null;
        save();
        return send(res, 200, { ok:true, job:remoteJobView(job) });
      }
      if (p.length === 3 && p[1] && p[2] === 'resume' && req.method === 'POST'){
        if (!validId(p[1])) return send(res, 404, { error:'任务不存在' });
        try{ await body(req, 4 * 1024); }catch(_){}
        const job = db.remoteJobs[p[1]];
        if (!job || String(job.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'任务不存在' });
        if (remoteLive.has(job.id)) return send(res, 409, { error:'任务仍在运行', code:'REMOTE_ACTIVE' });
        if (job.status !== 'paused') return send(res, 409, { error:'任务未处于暂停状态', code:'REMOTE_NOT_PAUSED' });
        job.status = 'queued'; job.pauseRequested = false; job.cancelRequested = false; job.error = ''; job.retryAt = null; job.scheduledAt = null;
        job.retries = 0; job.finishedAt = null; job.updated = new Date().toISOString();
        save();
        setImmediate(remotePump);
        return send(res, 200, { ok:true, job:remoteJobView(job) });
      }
      return send(res, 404, { error:'not found' });
    }

    /* E76 私人保险箱：口令派生密钥、AES-256-GCM 静态加密、内存解锁会话 */
    if (p[0] === 'vault' && !PUBLIC_MODE){
      const vaultRec = () => db.vaults && db.vaults[ownerId];
      const vaultErrSend = (res, e) => send(res, (e && e.statusCode) || 400, { error:String((e && e.message) || e || '请求失败'), code:(e && e.code) || 'VAULT_ERROR' });
      if (p[1] === 'status' && p.length === 2 && req.method === 'GET'){
        const rec = vaultRec(), sess = vaultSessionOf(req, ownerId);
        return send(res, 200, {
          enabled:!!rec, unlocked:!!sess,
          itemCount:rec && rec.items ? Object.keys(rec.items).length : 0,
          usedBytes:vaultUsedBytes(ownerId), autoLockMinutes:Math.round(VAULT_TTL / 60000),
          updatedAt:rec ? (rec.updated || null) : null,
        });
      }
      if (p[1] === 'setup' && p.length === 2 && req.method === 'POST'){
        let r; try{ r = JSON.parse((await body(req, 16 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        if (vaultRec()) return send(res, 409, { error:'保险箱已设置', code:'VAULT_EXISTS' });
        const pass = String(r.passphrase == null ? '' : r.passphrase);
        if (!vaultPassphraseOk(pass)) return send(res, 400, { error:'主密码至少需要 8 个字符', code:'VAULT_WEAK_PASSPHRASE' });
        const salt = crypto.randomBytes(16).toString('hex');
        const master = crypto.randomBytes(32);
        const kek = vaultKdf(pass, salt);
        const wrapped = vaultEncrypt(kek, master, vaultAad('key', ownerId, ''));
        const nowIso = new Date().toISOString();
        if (!db.vaults || typeof db.vaults !== 'object' || Array.isArray(db.vaults)) db.vaults = {};
        db.vaults[ownerId] = { enabled:true, salt, wrapped, items:{}, created:nowIso, updated:nowIso };
        save();
        const token = vaultIssueSession(ownerId, master);
        const sess = vaultSessions.get(token);
        auditRecord({ actor:req._principal.username, method:'VAULT_SETUP', path:'/vault/setup', status:200, owner:ownerId });
        return send(res, 200, { ok:true, vaultToken:token, expiresAt:new Date(sess.expiresAt).toISOString(), enabled:true, itemCount:0, usedBytes:0 });
      }
      if (p[1] === 'unlock' && p.length === 2 && req.method === 'POST'){
        let r; try{ r = JSON.parse((await body(req, 16 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        const rec = vaultRec();
        if (!rec) return send(res, 404, { error:'尚未设置保险箱', code:'VAULT_NOT_SETUP' });
        const nowMs = Date.now();
        const hits = (vaultFails.get(ownerId) || []).filter(t => nowMs - t < 60000);
        if (hits.length >= 6) return send(res, 429, { error:'尝试次数过多，请稍后再试', code:'VAULT_TOO_MANY_ATTEMPTS' });
        const master = vaultVerifyPassphrase(ownerId, r.passphrase);
        if (!master){ hits.push(nowMs); vaultFails.set(ownerId, hits); return send(res, 401, { error:'主密码错误', code:'VAULT_BAD_PASSPHRASE' }); }
        vaultFails.delete(ownerId);
        const token = vaultIssueSession(ownerId, master);
        const sess = vaultSessions.get(token);
        return send(res, 200, { ok:true, vaultToken:token, expiresAt:new Date(sess.expiresAt).toISOString(), enabled:true });
      }
      if (p[1] === 'lock' && p.length === 2 && req.method === 'POST'){
        try{ await body(req, 4 * 1024); }catch(_){}
        vaultRevokeOwner(ownerId);
        return send(res, 200, { ok:true });
      }
      if (p[1] === 'passphrase' && p.length === 2 && req.method === 'POST'){
        let r; try{ r = JSON.parse((await body(req, 16 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        const rec = vaultRec();
        if (!rec) return send(res, 404, { error:'尚未设置保险箱', code:'VAULT_NOT_SETUP' });
        const nowMs = Date.now();
        const hits = (vaultFails.get(ownerId) || []).filter(t => nowMs - t < 60000);
        if (hits.length >= 6) return send(res, 429, { error:'尝试次数过多，请稍后再试', code:'VAULT_TOO_MANY_ATTEMPTS' });
        const master = vaultVerifyPassphrase(ownerId, r.oldPassphrase);
        if (!master){ hits.push(nowMs); vaultFails.set(ownerId, hits); return send(res, 401, { error:'原主密码错误', code:'VAULT_BAD_PASSPHRASE' }); }
        vaultFails.delete(ownerId);
        const newPass = String(r.newPassphrase == null ? '' : r.newPassphrase);
        if (!vaultPassphraseOk(newPass)) return send(res, 400, { error:'新主密码至少需要 8 个字符', code:'VAULT_WEAK_PASSPHRASE' });
        const salt = crypto.randomBytes(16).toString('hex');
        const kek = vaultKdf(newPass, salt);
        rec.salt = salt; rec.wrapped = vaultEncrypt(kek, master, vaultAad('key', ownerId, '')); rec.updated = new Date().toISOString();
        vaultRevokeOwner(ownerId);
        save();
        const token = vaultIssueSession(ownerId, master);
        const sess = vaultSessions.get(token);
        auditRecord({ actor:req._principal.username, method:'VAULT_PASSPHRASE', path:'/vault/passphrase', status:200, owner:ownerId });
        return send(res, 200, { ok:true, vaultToken:token, expiresAt:new Date(sess.expiresAt).toISOString() });
      }
      if (p[1] === 'items' && p.length === 2 && req.method === 'GET'){
        const rec = vaultRec(), sess = vaultSessionOf(req, ownerId);
        if (!rec) return send(res, 404, { error:'尚未设置保险箱', code:'VAULT_NOT_SETUP' });
        if (!sess) return send(res, 401, { error:'保险箱已锁定', code:'VAULT_LOCKED' });
        const items = [];
        for (const it of Object.values(rec.items || {})){
          const meta = vaultMeta(sess, ownerId, it); if (!meta) continue;
          items.push({ id:it.id, name:meta.name, mime:meta.mime, kind:meta.kind, size:Number(it.size || 0), created:it.created || null });
        }
        items.sort((a, b) => String(b.created || '').localeCompare(String(a.created || '')));
        return send(res, 200, { items, usedBytes:vaultUsedBytes(ownerId), autoLockMinutes:Math.round(VAULT_TTL / 60000) });
      }
      if (p[1] === 'items' && p.length === 2 && req.method === 'POST'){
        const rec = vaultRec(), sess = vaultSessionOf(req, ownerId);
        if (!rec) return send(res, 404, { error:'尚未设置保险箱', code:'VAULT_NOT_SETUP' });
        if (!sess) return send(res, 401, { error:'保险箱已锁定', code:'VAULT_LOCKED' });
        const rawName = u.searchParams.get('name') || req.headers['x-filename'] || '';
        const name = vaultCleanName(rawName);
        if (!name || !validName(name)) return send(res, 400, { error:'文件名无效' });
        const declared = Number(req.headers['content-length'] || 0);
        if (declared > VAULT_MAX_FILE) return send(res, 413, { error:'保险箱单个文件不能超过 ' + Math.round(VAULT_MAX_FILE / 1024 / 1024) + ' MB', code:'VAULT_TOO_LARGE' });
        let buf;
        try{ buf = await body(req, VAULT_MAX_FILE + 1); }
        catch(e){ return send(res, 413, { error:'保险箱文件读取失败或超过上限', code:'VAULT_TOO_LARGE' }); }
        if (!buf || !buf.length) return send(res, 400, { error:'空文件不能放入保险箱', code:'VAULT_EMPTY' });
        if (buf.length > VAULT_MAX_FILE) return send(res, 413, { error:'保险箱文件超过上限', code:'VAULT_TOO_LARGE' });
        if (used(undefined, ownerId) + buf.length > quotaFor(ownerId)) return send(res, 413, { error:'空间不足', code:'QUOTA_EXCEEDED' });
        const id = 'vi' + crypto.randomBytes(10).toString('hex');
        const created = new Date().toISOString();
        const mime = mimeOf(name), kind = kindOf(name);
        const metaEnc = vaultEncrypt(sess.key, Buffer.from(JSON.stringify({ name, mime, kind }), 'utf8'), vaultAad('meta', ownerId, id));
        let contentEnc;
        try{ contentEnc = vaultEncrypt(sess.key, buf, vaultAad('content', ownerId, id)); }
        catch(e){ return send(res, 500, { error:'保险箱加密失败', code:'VAULT_CRYPTO_FAILED' }); }
        const abs = path.join(VAULT_DIR, safe(id) + '.enc'), tmp = abs + '.tmp.' + crypto.randomBytes(4).toString('hex');
        try{
          fs.writeFileSync(tmp, Buffer.from(contentEnc.ct, 'base64'), { mode:0o600 });
          fs.renameSync(tmp, abs);
        }catch(e){ try{ fs.unlinkSync(tmp); }catch(_){}; return send(res, 500, { error:'保险箱写入失败', code:'VAULT_WRITE_FAILED' }); }
        if (!rec.items || typeof rec.items !== 'object' || Array.isArray(rec.items)) rec.items = {};
        rec.items[id] = { id, size:buf.length, created, meta:metaEnc, content:{ iv:contentEnc.iv, tag:contentEnc.tag } };
        rec.updated = created;
        try{ save(); }
        catch(e){ delete rec.items[id]; try{ fs.unlinkSync(abs); }catch(_){}; return send(res, 500, { error:'保险箱保存失败', code:'VAULT_WRITE_FAILED' }); }
        auditRecord({ actor:req._principal.username, method:'VAULT_ITEM_UPLOAD', path:'/vault/items', status:201, owner:ownerId, size:buf.length });
        return send(res, 201, { ok:true, item:{ id, name, mime, kind, size:buf.length, created } });
      }
      if (p[1] === 'items' && p.length === 3 && p[2] && req.method === 'DELETE'){
        const rec = vaultRec(), sess = vaultSessionOf(req, ownerId);
        if (!rec) return send(res, 404, { error:'尚未设置保险箱', code:'VAULT_NOT_SETUP' });
        if (!sess) return send(res, 401, { error:'保险箱已锁定', code:'VAULT_LOCKED' });
        if (!validId(p[2]) || !rec.items || !rec.items[p[2]]) return send(res, 404, { error:'条目不存在' });
        delete rec.items[p[2]]; rec.updated = new Date().toISOString();
        try{ fs.unlinkSync(path.join(VAULT_DIR, safe(p[2]) + '.enc')); }catch(_){}
        save();
        auditRecord({ actor:req._principal.username, method:'VAULT_ITEM_DELETE', path:'/vault/items/' + p[2], status:200, owner:ownerId });
        return send(res, 200, { ok:true });
      }
      if (p[1] === 'items' && p.length === 4 && p[2] && p[3] === 'download' && req.method === 'GET'){
        const rec = vaultRec(), sess = vaultSessionOf(req, ownerId);
        if (!rec) return send(res, 404, { error:'尚未设置保险箱', code:'VAULT_NOT_SETUP' });
        if (!sess) return send(res, 401, { error:'保险箱已锁定', code:'VAULT_LOCKED' });
        if (!validId(p[2]) || !rec.items || !rec.items[p[2]]) return send(res, 404, { error:'条目不存在' });
        const it = rec.items[p[2]];
        const meta = vaultMeta(sess, ownerId, it);
        if (!meta) return send(res, 500, { error:'保险箱元数据损坏', code:'VAULT_CORRUPT' });
        let plain;
        try{
          const raw = fs.readFileSync(path.join(VAULT_DIR, safe(p[2]) + '.enc'));
          if (!it.content || !it.content.iv || !it.content.tag) throw new Error('missing content envelope');
          plain = vaultDecrypt(sess.key, { iv:it.content.iv, tag:it.content.tag, ct:raw.toString('base64') }, vaultAad('content', ownerId, p[2]));
        }catch(_){
          return send(res, 500, { error:'保险箱数据损坏', code:'VAULT_CORRUPT' });
        }
        if (!plain) return send(res, 500, { error:'保险箱数据损坏', code:'VAULT_CORRUPT' });
        res.writeHead(200, {
          'Content-Type': meta.mime || 'application/octet-stream',
          'Content-Length': String(plain.length),
          'Content-Disposition': "attachment; filename*=UTF-8''" + encodeURIComponent(meta.name || 'vault-item'),
          'Cache-Control': 'no-store',
          'X-Content-Type-Options': 'nosniff',
        });
        return res.end(plain);
      }
      return send(res, 404, { error:'not found' });
    }

    /* 分享管理 */
    /* ── E70 团队空间：用户组、共享库、引用与文件锁 ─────────── */
    if (p[0] === 'groups' && !PUBLIC_MODE){
      const isAdmin = req._principal.role === 'admin';
      const groupPub = g => ({ id:g.id, name:g.name, description:g.description || '', members:(g.members || []).slice(), createdBy:g.createdBy, created:g.created, updated:g.updated });
      if (p.length === 1 && req.method === 'GET'){
        const all = Object.values(db.groups || {}).map(groupPub);
        const visible = isAdmin ? all : all.filter(g => g.members.includes(req._principal.id) || g.createdBy === req._principal.id);
        return send(res, 200, { groups:visible });
      }
      if (p.length === 1 && req.method === 'POST'){
        if (!isAdmin) return send(res, 403, { error:'administrator role required' });
        const r = JSON.parse(await body(req, 64*1024)) || {};
        const name = String(r.name || '').trim().slice(0, 60);
        if (!name) return send(res, 400, { error:'请填写用户组名称' });
        const members = Array.isArray(r.members) ? [...new Set(r.members.map(String).filter(id => id === 'admin' || db.users[id]))] : [];
        const id = 'g' + crypto.randomBytes(8).toString('hex');
        const g = { id, name, description:String(r.description || '').slice(0, 200), members, createdBy:req._principal.username, created:new Date().toISOString(), updated:new Date().toISOString() };
        db.groups[id] = g; save(); auditRecord({ actor:req._principal.username, method:'GROUP_CREATE', path:'/groups', status:201, group:id });
        return send(res, 201, { group:groupPub(g) });
      }
      if (p[1] && p.length === 2 && (req.method === 'PATCH' || req.method === 'DELETE')){
        const g = db.groups[p[1]]; if (!g) return send(res, 404, { error:'用户组不存在' });
        if (!isAdmin) return send(res, 403, { error:'administrator role required' });
        if (req.method === 'DELETE'){ delete db.groups[p[1]]; save(); return send(res, 200, { ok:true }); }
        const r = JSON.parse(await body(req, 64*1024)) || {};
        if (r.name !== undefined){ const n = String(r.name || '').trim().slice(0, 60); if (!n) return send(res, 400, { error:'请填写用户组名称' }); g.name = n; }
        if (r.description !== undefined) g.description = String(r.description || '').slice(0, 200);
        if (Array.isArray(r.members)) g.members = [...new Set(r.members.map(String).filter(id => id === 'admin' || db.users[id]))];
        g.updated = new Date().toISOString(); save(); return send(res, 200, { group:groupPub(g) });
      }
      return send(res, 404, { error:'not found' });
    }
    if (p[0] === 'libraries' && !PUBLIC_MODE){
      const libRank = { viewer:1, editor:2, manager:3 };
      const userIdsOf = principal => {
        const ids = new Set([principal.id]);
        for (const g of Object.values(db.groups || {})) if ((g.members || []).includes(principal.id)) ids.add('group:' + g.id);
        return ids;
      };
      const roleOfMember = (lib, principal) => {
        if (principal.role === 'admin') return 'manager';
        const ids = userIdsOf(principal); let best = '';
        for (const m of (lib.members || [])){
          if (!ids.has(m.type === 'group' ? 'group:' + m.id : m.id)) continue;
          if (!best || (libRank[m.role] || 0) > (libRank[best] || 0)) best = m.role;
        }
        return best;
      };
      const nameOfUser = id => id === 'admin' ? ADMIN_USER : ((db.users[id] && (db.users[id].email || db.users[id].username)) || '未知成员');
      const lockActive = ref => !!(ref.lock && ref.lock.by && (!ref.lock.until || Number(ref.lock.until) > Date.now()));
      const cleanRef = ref => {
        const it = db.items[ref.itemId];
        return { id:ref.id, itemId:ref.itemId, ownerId:ref.ownerId, addedBy:ref.addedBy, added:ref.added,
          name:it ? it.name : '（已移除）', kind:it ? it.kind : 'file', size:it ? Number(it.size || 0) : 0, mime:it ? (it.mime || '') : '',
          modified:it ? (it.modified || '') : '', exists:!!(it && ref.ownerId === (it.ownerId || 'admin')), trash:!!(it && it.trashed),
          lock:lockActive(ref) ? { by:ref.lock.by, byName:ref.lock.byName, note:ref.lock.note || '', at:ref.lock.at, until:ref.lock.until || 0, mine:ref.lock.by === req._principal.id } : null,
          contentUrl:'/libraries/' + ref.libraryId + '/items/' + ref.id + '/content' };
      };
      const pubLib = lib => {
        const my = roleOfMember(lib, req._principal) || (req._principal.role === 'admin' ? 'manager' : '');
        return { id:lib.id, name:lib.name, description:lib.description || '', createdBy:lib.createdBy, created:lib.created, updated:lib.updated, myRole:my,
          members:(lib.members || []).map(m => ({ type:m.type || 'user', id:m.id, role:m.role, name:m.type === 'group' ? ((db.groups[m.id] && db.groups[m.id].name) || '已删除用户组') : nameOfUser(m.id) })),
          items:(lib.items || []).map(cleanRef) };
      };
      if (p.length === 1 && req.method === 'GET'){
        const libs = Object.values(db.libraries || {}).filter(lib => !!roleOfMember(lib, req._principal)).map(pubLib);
        return send(res, 200, { libraries:libs });
      }
      if (p.length === 1 && req.method === 'POST'){
        const r = JSON.parse(await body(req, 128*1024)) || {};
        const name = String(r.name || '').trim().slice(0, 80);
        if (!name) return send(res, 400, { error:'请填写共享库名称' });
        const id = 'lib' + crypto.randomBytes(8).toString('hex');
        const members = [{ type:'user', id:req._principal.id, role:'manager' }];
        for (const m of (Array.isArray(r.members) ? r.members : []).slice(0, 100)){
          const type = m.type === 'group' ? 'group' : 'user'; const gid = String(m.id || ''); const role = libRank[m.role] ? m.role : 'viewer';
          if (type === 'group' ? !db.groups[gid] : !(gid === 'admin' || db.users[gid])) continue;
          if (members.some(x => x.type === type && x.id === gid)) continue;
          members.push({ type, id:gid, role });
        }
        const lib = { id, name, description:String(r.description || '').slice(0, 300), createdBy:req._principal.username, created:new Date().toISOString(), updated:new Date().toISOString(), members, items:[] };
        db.libraries[id] = lib; save(); auditRecord({ actor:req._principal.username, method:'LIBRARY_CREATE', path:'/libraries', status:201, library:id });
        return send(res, 201, { library:pubLib(lib) });
      }
      const lib = p[1] ? db.libraries[p[1]] : null;
      if (p[1] && !lib) return send(res, 404, { error:'共享库不存在' });
      const myRole = lib ? roleOfMember(lib, req._principal) : '';
      if (lib && !myRole) return send(res, 403, { error:'access denied', code:'LIBRARY_FORBIDDEN' });
      if (lib && p.length === 2 && req.method === 'PATCH'){
        if (myRole !== 'manager') return send(res, 403, { error:'需要共享库管理员权限' });
        const r = JSON.parse(await body(req, 128*1024)) || {};
        if (r.name !== undefined){ const n = String(r.name || '').trim().slice(0, 80); if (!n) return send(res, 400, { error:'请填写共享库名称' }); lib.name = n; }
        if (r.description !== undefined) lib.description = String(r.description || '').slice(0, 300);
        if (Array.isArray(r.members)){
          const members = [{ type:'user', id:req._principal.id, role:'manager' }];
          for (const m of r.members.slice(0, 100)){
            const type = m.type === 'group' ? 'group' : 'user'; const gid = String(m.id || ''); const role = libRank[m.role] ? m.role : 'viewer';
            if (type === 'group' ? !db.groups[gid] : !(gid === 'admin' || db.users[gid])) continue;
            if (members.some(x => x.type === type && x.id === gid)) continue;
            members.push({ type, id:gid, role });
          }
          lib.members = members;
        }
        lib.updated = new Date().toISOString(); save(); return send(res, 200, { library:pubLib(lib) });
      }
      if (lib && p.length === 2 && req.method === 'DELETE'){
        if (myRole !== 'manager') return send(res, 403, { error:'需要共享库管理员权限' });
        delete db.libraries[lib.id]; save(); auditRecord({ actor:req._principal.username, method:'LIBRARY_DELETE', path:'/libraries/'+lib.id, status:200, library:lib.id });
        return send(res, 200, { ok:true });
      }
      if (lib && p.length === 2 && req.method === 'GET'){
        return send(res, 200, { library:pubLib(lib) });
      }
      if (lib && p.length === 3 && p[2] === 'items' && req.method === 'POST'){
        if (myRole === 'viewer') return send(res, 403, { error:'只读成员不能添加项目' });
        const r = JSON.parse(await body(req, 128*1024)) || {};
        const ids = Array.isArray(r.itemIds) ? [...new Set(r.itemIds.map(String))].slice(0, 50) : [];
        if (!ids.length) return send(res, 400, { error:'请选择要添加的文件' });
        let added = 0; const skipped = [];
        for (const iid of ids){
          const it = db.items[iid];
          if (!it || trashBlocked(it, ownerId) || it.kind === 'folder' || it.ownerId !== ownerId) continue;
          if ((lib.items || []).some(x => x.ownerId === ownerId && x.itemId === iid)) continue;
          const ref = { id:'lr' + crypto.randomBytes(8).toString('hex'), libraryId:lib.id, itemId:iid, ownerId, addedBy:req._principal.username, added:new Date().toISOString() };
          lib.items.push(ref); added++;
        }
        if (!added) return send(res, 400, { error:'没有可添加的文件（仅当前空间中的文件，且不能重复）' });
        lib.updated = new Date().toISOString(); save(); auditRecord({ actor:req._principal.username, method:'LIBRARY_ADD', path:'/libraries/'+lib.id+'/items', status:200, added });
        return send(res, 200, { ok:true, added, library:pubLib(lib) });
      }
      if (lib && p.length === 4 && p[2] === 'items' && req.method === 'DELETE'){
        const ref = (lib.items || []).find(x => x.id === p[3]); if (!ref) return send(res, 404, { error:'项目不存在' });
        if (myRole !== 'manager' && ref.addedBy !== req._principal.username) return send(res, 403, { error:'只有共享库管理员或添加者可以移除' });
        if (lockActive(ref) && ref.lock.by !== req._principal.id && myRole !== 'manager') return send(res, 409, { error:'文件已被其他成员锁定', code:'ITEM_LOCKED' });
        lib.items = lib.items.filter(x => x.id !== ref.id); lib.updated = new Date().toISOString(); save();
        return send(res, 200, { ok:true, library:pubLib(lib) });
      }
      if (lib && p.length === 5 && p[2] === 'items' && p[4] === 'content' && req.method === 'GET'){
        const ref = (lib.items || []).find(x => x.id === p[3]); if (!ref) return send(res, 404, { error:'项目不存在' });
        const it = db.items[ref.itemId];
        if (!it || trashBlocked(it, ref.ownerId) || it.ownerId !== ref.ownerId) return send(res, 404, { error:'文件已不存在' });
        return serveBlob(req, res, it.id, true, it.name);
      }
      if (lib && p.length === 5 && p[2] === 'items' && p[4] === 'lock' && (req.method === 'POST' || req.method === 'DELETE')){
        const ref = (lib.items || []).find(x => x.id === p[3]); if (!ref) return send(res, 404, { error:'项目不存在' });
        if (req.method === 'POST'){
          if (myRole === 'viewer') return send(res, 403, { error:'只读成员不能锁定文件' });
          if (lockActive(ref) && ref.lock.by !== req._principal.id) return send(res, 409, { error:'文件已被 ' + ref.lock.byName + ' 锁定', code:'ITEM_LOCKED', lock:ref.lock });
          const r = JSON.parse(await body(req, 16*1024)) || {};
          const note = String(r.note || '').slice(0, 120);
          const minutes = Math.max(1, Math.min(480, Number(r.minutes) || 30));
          ref.lock = { by:req._principal.id, byName:req._principal.username, note, at:new Date().toISOString(), until:Date.now() + minutes*60000 };
          lib.updated = new Date().toISOString(); save();
          return send(res, 200, { ok:true, item:cleanRef(ref), library:pubLib(lib) });
        }
        if (!lockActive(ref)) return send(res, 200, { ok:true, item:cleanRef(ref), library:pubLib(lib) });
        if (ref.lock.by !== req._principal.id && myRole !== 'manager') return send(res, 403, { error:'只有锁定者或共享库管理员可以解锁' });
        ref.lock = null; lib.updated = new Date().toISOString(); save();
        return send(res, 200, { ok:true, item:cleanRef(ref), library:pubLib(lib) });
      }
      return send(res, 404, { error:'not found' });
    }
    /* ── E72 智能查阅：本地 TF-IDF 检索、提取式摘要与问答 ── */
    if (p[0] === 'ai' && !PUBLIC_MODE){
      if (p[1] === 'overview' && req.method === 'GET'){
        const corpus = await aiCorpus(ownerId);
        const top = [...corpus.df.entries()].filter(([t]) => t.length >= 2 && !AI_STOP.has(t)).sort((a,b) => b[1] - a[1]).slice(0, 12).map(([term,count]) => ({ term, count }));
        const indexed = corpus.list.filter(d => d.text.length > 0).length;
        const bytes = corpus.list.reduce((n,d) => n + d.text.length, 0);
        return send(res, 200, { docs:corpus.list.length, indexed, bytes, topTerms:top, mode:'local-tfidf', note:'本地统计与提取式摘要，不调用外部模型' });
      }
      if (p[1] === 'search' && req.method === 'POST'){
        const r = JSON.parse(await body(req, 32*1024)) || {};
        const q = String(r.query || '').trim().slice(0, 200);
        if (!q) return send(res, 400, { error:'请输入检索内容' });
        const limit = Math.max(1, Math.min(20, Number(r.limit) || 8));
        const corpus = await aiCorpus(ownerId);
        const ranked = aiRank(corpus, aiTokens(q), limit);
        const results = ranked.map(({ doc, score, hits }) => {
          const sents = aiSentences(doc.text); const qt = new Set(aiTokens(q));
          let snip = '';
          for (const s of sents){ if (aiTokens(s).some(t => qt.has(t))){ snip = s.slice(0, 220); break; } }
          if (!snip) snip = (doc.text || '').slice(0, 180);
          return { id:doc.it.id, name:doc.it.name, kind:doc.it.kind, modified:doc.it.modified || '', score:Number(score.toFixed(3)), hits, snippet:snip, tags:doc.it.tags || [] };
        });
        return send(res, 200, { query:q, total:results.length, results, mode:'local-tfidf' });
      }
      if (p[1] === 'summary' && p.length === 2 && req.method === 'GET'){
        const id = String(u.searchParams.get('id') || '');
        if (!validId(id)) return send(res, 400, { error:'bad request' });
        const it = db.items[id]; if (!it || !itemOwnedBy(it, ownerId) || trashBlocked(it, ownerId)) return send(res, 404, { error:'文件不存在' });
        const corpus = await aiCorpus(ownerId);
        const doc = corpus.list.find(d => d.it.id === id);
        if (!doc || !doc.text.trim()) return send(res, 200, { id, name:it.name, summary:'', sentences:[], keywords:[], sentenceCount:0, chars:0, readingMinutes:0, empty:true });
        return send(res, 200, aiSummaryFor(doc, corpus));
      }
      if (p[1] === 'ask' && req.method === 'POST'){
        const r = JSON.parse(await body(req, 32*1024)) || {};
        const q = String(r.question || '').trim().slice(0, 300);
        if (!q) return send(res, 400, { error:'请输入问题' });
        const corpus = await aiCorpus(ownerId);
        const ranked = aiRank(corpus, aiTokens(q), 3);
        const qt = new Set(aiTokens(q));
        const picked = []; const sources = [];
        for (const { doc, score } of ranked){
          const sents = aiSentences(doc.text);
          const scoredS = sents.map((s, i) => { const ts = aiTokens(s); const hit = ts.filter(t => qt.has(t)).length; return { s, i, hit, ratio:hit / Math.sqrt(Math.max(6, ts.length)) }; }).filter(x => x.hit > 0).sort((a,b) => b.ratio - a.ratio).slice(0, 2);
          if (!scoredS.length) continue;
          sources.push({ id:doc.it.id, name:doc.it.name, score:Number(score.toFixed(3)) });
          for (const x of scoredS) picked.push({ text:x.s.slice(0, 260), docId:doc.it.id, docName:doc.it.name });
          if (picked.length >= 4) break;
        }
        const answer = picked.length ? picked.map(p => p.text).join(' ') : '未在已索引文档中找到与问题相关的内容。可以换一个说法，或先上传包含文本的文件。';
        return send(res, 200, { question:q, answer, sentences:picked.slice(0,4), sources, mode:'extractive-local', note:'答案摘自文档原文，不会生成未出现的结论' });
      }
      return send(res, 404, { error:'not found' });
    }

    /* ── E73 双因素认证（TOTP）管理 ─────────────────────── */
    if (p[0] === 'security' && p[1] === 'totp' && !PUBLIC_MODE){
      const rec = totpRecord(req._principal.id, false);
      if (p.length === 2 && req.method === 'GET'){
        return send(res, 200, { enabled:!!(rec && rec.enabled), recoveryRemaining:rec && Array.isArray(rec.recovery) ? rec.recovery.length : 0 });
      }
      if (p[2] === 'setup' && req.method === 'POST'){
        if (rec && rec.enabled) return send(res, 409, { error:'双因素认证已启用', code:'TOTP_ALREADY_ENABLED' });
        const r2 = totpRecord(req._principal.id, true);
        const secret = b32Encode(crypto.randomBytes(20));
        r2.pendingSecret = secret; r2.pendingAt = new Date().toISOString(); r2.lastUsedStep = 0; save();
        const label = encodeURIComponent('Yunshu:' + req._principal.username);
        const uri = 'otpauth://totp/' + label + '?secret=' + secret + '&issuer=Yunshu&algorithm=SHA1&digits=6&period=30';
        return send(res, 200, { ok:true, secret, uri, digits:6, period:30 });
      }
      if (p[2] === 'enable' && req.method === 'POST'){
        const r = JSON.parse(await body(req, 4096)) || {};
        const r2 = totpRecord(req._principal.id, true);
        if (r2.enabled) return send(res, 409, { error:'双因素认证已启用' });
        if (!r2.pendingSecret) return send(res, 400, { error:'请先生成密钥', code:'TOTP_NO_SETUP' });
        if (verifyTotp(r2.pendingSecret, r.code) === null) return send(res, 400, { error:'验证码不正确，请检查设备时间后重试', code:'TOTP_INVALID' });
        const codes = Array.from({length:8}, () => crypto.randomBytes(4).toString('hex').toUpperCase().match(/.{1,4}/g).join('-'));
        r2.secret = r2.pendingSecret; delete r2.pendingSecret; r2.enabled = true; r2.enabledAt = new Date().toISOString(); r2.lastUsedStep = 0; r2.recovery = codes.map(hashRecovery);
        save(); auditRecord({ actor:req._principal.username, method:'TOTP_ENABLE', path:'/security/totp/enable', status:200 });
        return send(res, 200, { ok:true, enabled:true, recoveryCodes:codes });
      }
      if (p[2] === 'disable' && req.method === 'POST'){
        const r = JSON.parse(await body(req, 4096)) || {};
        const r2 = totpRecord(req._principal.id, false);
        if (!r2 || !r2.enabled) return send(res, 200, { ok:true, enabled:false });
        const pass = String(r.password || '');
        const pKey = String(req._principal.id || 'admin');
        if (passwordActionBlocked('totp-disable', pKey)) return send(res, 429, { error:'密码尝试过于频繁，请 5 分钟后再试', code:'PASSWORD_ACTION_LIMITED' });
        const account = req._principal.id === 'admin' ? null : db.users[req._principal.id];
        const passOk = account ? verifyPassword(pass, account) : (!!TOKEN && same(pass, TOKEN));
        if (!passOk){ passwordActionFailed('totp-disable', pKey); return send(res, 403, { error:'当前密码不正确', code:'BAD_PASSWORD' }); }
        passwordActionClear('totp-disable', pKey);
        let codeOk = verifyTotp(r2.secret, r.code, Number(r2.lastUsedStep) || 0) !== null;
        if (!codeOk) codeOk = consumeRecovery(r2, r.code);
        if (!codeOk) return send(res, 400, { error:'双因素验证码不正确', code:'TOTP_INVALID' });
        db.totp[req._principal.id] = { enabled:false };
        save(); auditRecord({ actor:req._principal.username, method:'TOTP_DISABLE', path:'/security/totp/disable', status:200 });
        return send(res, 200, { ok:true, enabled:false });
      }
      return send(res, 404, { error:'not found' });
    }
    if (p[0] === 'shares'){
      if (!p[1] && req.method === 'GET'){
        const list = Object.values(db.shares).filter(s => String(s.ownerId || 'admin') === ownerId)
          .map(shareHubView)
          .sort((a, b) => String(b.created || '').localeCompare(String(a.created || '')));
        return send(res, 200, list);
      }
      if (!p[1] && req.method === 'POST'){
        const r = JSON.parse(await body(req)) || {};
        const ids = Array.isArray(r.ids) ? [...new Set(r.ids.filter(validId).filter(id => itemOwnedBy(db.items[id], ownerId) && !trashBlocked(db.items[id], ownerId)))] : [];
        if (!ids.length) return send(res, 400, { error: 'bad ids' });
        /* E123：隔离文件及含隔离子项的文件夹不允许新建或更新进分享 */
        if (ids.some(id => treeHasQuarantine(id, ownerId))) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        if (r.perm === 'drop' && (ids.length !== 1 || db.items[ids[0]].kind !== 'folder')) {
          return send(res, 400, { error: '投递分享必须且只能选择一个文件夹作为接收位置', code:'drop-target' });
        }
        const requested = r.slug && /^[a-z0-9_-]{4,32}$/i.test(r.slug) ? db.shares[r.slug] : null;
        const prev = requested && String(requested.ownerId || 'admin') === ownerId ? requested : null;
        const slug = prev ? r.slug : newSlug();
        const daysRaw = Number(r.expiryDays);
        const days = r.expiryDays === 0 ? 0 : (Number.isFinite(daysRaw) ? Math.max(1, Math.min(365, Math.floor(daysRaw))) : 7);
        const maxAccessRaw = Number(r.maxAccess);
        const maxAccess = Number.isFinite(maxAccessRaw) ? Math.max(0, Math.min(100000, Math.floor(maxAccessRaw))) : 0;
        const perm = ['view','download','edit','drop'].includes(r.perm) ? r.perm : 'download';
        const allowComments = perm === 'drop' ? false : (r.allowComments === undefined ? (prev ? prev.allowComments !== false : true) : r.allowComments !== false);
        let dropCfg = {};
        if (perm === 'drop'){ try{ dropCfg = e79DropApplyConfig(prev || (r.dropMaxBytes && Number(r.dropMaxBytes) > 0 ? { dropMaxBytes:r.dropMaxBytes } : {}), r); }catch(e){ return send(res, e.statusCode || 400, { error:e.message, code:e.code || 'DROP_BAD_CONFIG' }); } }
        db.shares[slug] = {
          ...(prev || {}),
          slug, ownerId, ids,
          code: r.code ? String(r.code).slice(0, 16) : '',
          perm,
          requireLogin: perm === 'drop' ? false : (r.requireLogin === undefined ? !!(prev && prev.requireLogin) : r.requireLogin === true),
          allowComments,
          comments: Array.isArray(prev && prev.comments) ? prev.comments : [],
          name: r.name ? String(r.name).slice(0, 80) : '',
          maxAccess,
          accessCount: Number(prev && prev.accessCount) || 0,
          lastAccess: prev && prev.lastAccess || null,
          created: prev && prev.created || new Date().toISOString(),
          expires: days > 0 ? new Date(Date.now() + days * 86400000).toISOString() : null,
          submissions: Array.isArray(prev && prev.submissions) ? prev.submissions : [],
          ...dropCfg,
        };
        const savedShare = db.shares[slug];
        const firstShareItem = ids.length === 1 ? db.items[ids[0]] : null;
        recordActivity(ownerId, prev ? 'share_update' : 'share_create', {
          actor:'我',
          ...(ids.length === 1 ? { itemId:ids[0] } : {}),
          name: savedShare.name || (firstShareItem ? firstShareItem.name : '分享链接'),
          kind: firstShareItem ? firstShareItem.kind : 'share',
          detail:{ perm, allowComments, requireLogin: db.shares[slug].requireLogin, itemCount:ids.length, maxAccess, expiresDays:days },
        });
        save();
        return send(res, 201, db.shares[slug]);
      }
      /* E80-A 分享管理中心：单分享统计与最近事件 */
      if (p[1] && p[2] === 'stats' && p.length === 3 && req.method === 'GET'){
        if (!validShareSlug(p[1])) return send(res, 404, { error:'not found' });
        const share = db.shares[p[1]];
        if (!share || String(share.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'not found' });
        const st = shareStatsFor(p[1], share);
        const lim = Math.max(1, Math.min(SHARE_EVENT_MAX, Number(u.searchParams.get('limit')) || 50));
        return send(res, 200, {
          share: shareHubView(share),
          stats: { ...shareStatsSummary(st), events: st.events.slice(-lim).reverse() },
        });
      }
      /* E80-A 分享管理动作：暂停/恢复、续期/永久、访问上限/重置计数、提取码、留言开关 */
      if (p[1] && p.length === 2 && req.method === 'PATCH'){
        if (!validShareSlug(p[1])) return send(res, 404, { error:'not found' });
        const share = db.shares[p[1]];
        if (!share || String(share.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'not found' });
        let r; try{ r = JSON.parse((await body(req, 16 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        if (!r || typeof r !== 'object' || Array.isArray(r)) return send(res, 400, { error:'请求格式无效' });
        const changed = [];
        if (r.paused !== undefined){
          share.paused = r.paused === true; changed.push('paused');
        }
        if (r.permanent === true){
          share.expires = null; changed.push('permanent');
        } else if (r.extendDays !== undefined){
          const days = Number(r.extendDays);
          if (!Number.isInteger(days) || days < 1 || days > 3650) return send(res, 400, { error:'续期天数需为 1–3650 的整数', code:'BAD_EXTEND' });
          const cur = share.expires ? Date.parse(share.expires) : 0;
          const baseMs = Math.max(Date.now(), Number.isFinite(cur) ? cur : 0);
          share.expires = new Date(baseMs + days * 86400000).toISOString(); changed.push('expiry');
        }
        if (r.maxAccess !== undefined){
          const maxAccess = Number(r.maxAccess);
          if (!Number.isFinite(maxAccess) || maxAccess < 0 || maxAccess > 100000) return send(res, 400, { error:'访问上限需在 0–100000 之间', code:'BAD_MAX_ACCESS' });
          share.maxAccess = Math.floor(maxAccess); changed.push('maxAccess');
        }
        if (r.resetAccess === true){ share.accessCount = 0; changed.push('accessCount'); }
        if (r.code !== undefined){
          const nc = String(r.code == null ? '' : r.code).trim().slice(0, 16);
          if (nc && !/^[\w.-]{1,16}$/.test(nc)) return send(res, 400, { error:'提取码只能包含字母、数字、下划线和点', code:'BAD_CODE' });
          if (share.perm === 'drop' && share.requireLogin) { /* no-op */ }
          share.code = nc; shareFails.delete(p[1]); changed.push('code');
        }
        if (r.allowComments !== undefined){
          if (share.perm !== 'drop'){ share.allowComments = r.allowComments !== false; changed.push('allowComments'); }
        }
        if (!changed.length) return send(res, 400, { error:'没有可应用的修改', code:'NO_CHANGES' });
        save();
        auditRecord({ actor:req._principal.username, method:'SHARE_MANAGE', path:'/shares/' + p[1], status:200, owner:ownerId, changed, paused:!!share.paused, hasCode:!!share.code, perm:share.perm || 'download' });
        return send(res, 200, { ok:true, share: shareHubView(share) });
      }
      /* E80-B 留言回复：所有者可回复/清空回复访客留言（公开分享页展示回复） */
      if (p[1] && p[2] === 'comments' && p[3] && p.length === 4 && req.method === 'PATCH'){
        if (!validShareSlug(p[1])) return send(res, 404, { error:'not found' });
        const share = db.shares[p[1]];
        if (!share || String(share.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'not found' });
        let r; try{ r = JSON.parse((await body(req, 8 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'留言格式无效' }); }
        const replyRaw = String(r.reply == null ? '' : r.reply).replace(/\r\n?/g, '\n').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '').trim();
        if ([...replyRaw].length > 300) return send(res, 400, { error:'回复不能超过 300 字', code:'REPLY_TOO_LONG' });
        const list = Array.isArray(share.comments) ? share.comments : [];
        const comment = list.find(c => c && c.id === p[3]);
        if (!comment) return send(res, 404, { error:'comment not found' });
        const nowIso = new Date().toISOString();
        if (replyRaw){ comment.reply = replyRaw; comment.repliedAt = nowIso; }
        else { delete comment.reply; delete comment.repliedAt; }
        const replyLen = [...replyRaw].length;
        recordActivity(ownerId, 'comment_reply', {
          actor:'我', ...(Array.isArray(share.ids) && share.ids.length === 1 ? { itemId:share.ids[0] } : {}),
          name: shareTitleOf(share), kind:'share', detail:{ commentId:comment.id, cleared:!replyRaw, chars:replyLen },
        });
        save();
        auditRecord({ actor:req._principal.username, method:'SHARE_COMMENT_REPLY', path:'/shares/' + p[1] + '/comments/' + p[3], status:200, owner:ownerId, cleared:!replyRaw, chars:replyLen });
        return send(res, 200, { ok:true, comment, commentCount:list.length });
      }
      if (p[1] && p[2] === 'comments' && p[3] && p.length === 4 && req.method === 'DELETE'){
        if (!validShareSlug(p[1])) return send(res,404,{error:'not found'});
        const share = db.shares[p[1]];
        if (!share || String(share.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'not found' });
        const list = Array.isArray(share.comments) ? share.comments : [];
        const ix = list.findIndex(c => c && c.id === p[3]);
        if (ix < 0) return send(res, 404, { error:'comment not found' });
        list.splice(ix, 1);
        recordActivity(ownerId, 'comment_delete', {
          actor:'我', ...(share.ids && share.ids.length === 1 ? { itemId:share.ids[0] } : {}),
          name:share.name || ((share.ids && share.ids.length === 1 && db.items[share.ids[0]]) ? db.items[share.ids[0]].name : '分享链接'),
          kind:'share', detail:{ commentId:p[3] },
        });
        save();
        auditRecord({ actor:req._principal.username, method:'SHARE_COMMENT_DELETE', path:'/shares/' + p[1] + '/comments/' + p[3], status:200 });
        return send(res, 200, { ok:true, commentCount:list.length });
      }
      if (p[1] && p.length === 2 && req.method === 'DELETE'){
        if (!validShareSlug(p[1])) return send(res,404,{error:'not found'});
        const share = db.shares[p[1]];
        if (!share || String(share.ownerId || 'admin') !== ownerId) return send(res, 404, { error:'not found' });
        const firstShareItem = share.ids && share.ids.length === 1 && db.items[share.ids[0]] ? db.items[share.ids[0]] : null;
        recordActivity(ownerId, 'share_revoke', {
          actor:'我', ...(share.ids && share.ids.length === 1 ? { itemId:share.ids[0] } : {}),
          name:share.name || (firstShareItem ? firstShareItem.name : '分享链接'), kind:firstShareItem ? firstShareItem.kind : 'share',
          detail:{ itemCount:Array.isArray(share.ids) ? share.ids.length : 0 },
        });
        delete db.shares[p[1]];
        if (db.shareStats && typeof db.shareStats === 'object') delete db.shareStats[p[1]];
        save(); return send(res, 204);
      }
      return send(res, 404, { error: 'not found' });
    }

/* E80-B 访客留言中心：跨本人全部分享聚合留言、搜索与按分享筛选 */
    if (p[0] === 'comments' && !PUBLIC_MODE && p.length === 1 && req.method === 'GET'){
      const meShares = Object.values(db.shares || {}).filter(sh => sh && String(sh.ownerId || 'admin') === ownerId);
      const shareFilter = String(u.searchParams.get('share') || '').trim();
      const q = String(u.searchParams.get('q') || '').trim().toLowerCase();
      const facets = [];
      const items = [];
      for (const sh of meShares){
        const list = Array.isArray(sh.comments) ? sh.comments : [];
        if (list.length){
          facets.push({ slug:sh.slug, title:shareTitleOf(sh), count:list.length, replied:list.filter(c => c && c.reply).length });
        }
        if (shareFilter && sh.slug !== shareFilter) continue;
        const title = shareTitleOf(sh);
        for (const c of list){
          if (!c || !c.id) continue;
          const row = {
            shareSlug:sh.slug, shareTitle:title, perm:sh.perm || 'download',
            id:c.id, name:c.name || '访客', text:c.text || '', created:c.created || null,
            reply:c.reply || '', repliedAt:c.repliedAt || null,
          };
          if (q){
            const hay = (row.name + ' ' + row.text + ' ' + row.reply + ' ' + title).toLowerCase();
            if (!hay.includes(q)) continue;
          }
          items.push(row);
        }
      }
      items.sort((a, b) => String(b.created || '').localeCompare(String(a.created || '')));
      facets.sort((a, b) => b.count - a.count || String(a.title).localeCompare(String(b.title)));
      return send(res, 200, {
        items, total:items.length,
        totals:{ comments:items.length, replied:items.filter(x => x.reply).length, pending:items.filter(x => !x.reply).length },
        shares:facets,
      });
    }

/* E81 文件审批中心：顺序审批、待办提醒、撤销与审批闭环（仅账户版） */
    if (p[0] === 'approvals' && !PUBLIC_MODE){
      const principal = req._principal;
      const pid = String((principal && principal.id) || 'admin');
      const readJson = async (limit) => {
        let raw; try{ raw = await body(req, limit); }catch(e){ throw e81Err(e && e.code === '413' ? 413 : 400, '请求格式无效', 'BAD_REQUEST'); }
        if (!raw || !raw.length) return {};
        let obj; try{ obj = JSON.parse(raw.toString('utf8')); }catch(_){ throw e81Err(400, '请求格式无效', 'BAD_JSON'); }
        if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw e81Err(400, '请求格式无效', 'BAD_JSON');
        return obj;
      };
      const fail = (e, res2) => send(res2, (e && e.statusCode) || 400, { error:(e && e.message) || '审批操作失败', ...(e && e.code ? { code:e.code } : {}) });
      try{
        if (p.length === 1 && req.method === 'GET'){
          await e81Sweep();
          const scope = String(u.searchParams.get('scope') || 'mine').trim().toLowerCase();
          if (!['mine','todo','all'].includes(scope)) return send(res, 400, { error:'审批范围无效', code:'APPROVAL_SCOPE_INVALID' });
          if (scope === 'all' && principal.role !== 'admin') return send(res, 403, { error:'仅管理员可查看全部审批', code:'APPROVAL_ADMIN_REQUIRED' });
          const allAccessible = Object.values(db.approvals || {}).map(a => e81EnsureShape(a)).filter(a => e81Accessible(a, principal));
          let scoped;
          if (scope === 'mine') scoped = allAccessible.filter(a => String(a.ownerId || 'admin') === pid);
          else if (scope === 'todo') scoped = allAccessible.filter(a => a.status === 'pending' && a.steps[a.currentStep] && a.steps[a.currentStep].reviewerId === pid);
          else scoped = allAccessible;
          const summary = e81Summary(scoped, principal, allAccessible);
          const statusFilter = String(u.searchParams.get('status') || '').trim().toLowerCase();
          if (statusFilter && !['pending','approved','rejected','canceled','expired'].includes(statusFilter)) return send(res, 400, { error:'审批状态无效', code:'APPROVAL_STATUS_INVALID' });
          const q = String(u.searchParams.get('q') || '').trim().toLowerCase();
          const list = scoped.filter(a => {
            if (statusFilter && a.status !== statusFilter) return false;
            if (!q) return true;
            const hay = [a.id, a.title, a.note, a.ownerName, ...a.steps.map(s => s.reviewerName), ...a.items.map(it => it.name)].join(' ').toLowerCase();
            return hay.includes(q);
          });
          list.sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')) || String(b.id).localeCompare(String(a.id)));
          const limit = Math.max(1, Math.min(100, Number(u.searchParams.get('limit')) || 30));
          const rawOffset = Number(u.searchParams.get('offset'));
          const offset = Number.isFinite(rawOffset) ? Math.max(0, Math.floor(rawOffset)) : 0;
          const slice = list.slice(offset, offset + limit);
          return send(res, 200, {
            items:slice.map(a => e81ApprovalView(a, principal)), total:list.length, offset, limit,
            hasMore: offset + slice.length < list.length, scope, summary,
          });
        }
        if (p.length === 2 && p[1] === 'reviewers' && req.method === 'GET'){
          return send(res, 200, {
            reviewers:e81ReviewersPool(principal),
            me:{ id:pid, name:e81PrincipalName(principal), role:principal.role || 'editor' },
            maxReviewers:E81_MAX_REVIEWERS,
          });
        }
        if (p.length === 1 && req.method === 'POST'){
          const r = await readJson(64 * 1024);
          const titleClean = e81Clean(r.title, E81_MAX_TITLE, false);
          if (titleClean === null) return send(res, 400, { error:'审批标题不能超过 80 字', code:'APPROVAL_TITLE_TOO_LONG' });
          const note = e81Clean(r.note, E81_MAX_NOTE, true);
          if (note === null) return send(res, 400, { error:'审批说明不能超过 500 字', code:'APPROVAL_NOTE_TOO_LONG' });
          const rawItemIds = Array.isArray(r.itemIds) ? r.itemIds : (Array.isArray(r.items) ? r.items : []);
          const itemIds = [...new Set(rawItemIds.map(x => String(x == null ? '' : x).trim()).filter(Boolean))];
          if (!itemIds.length) return send(res, 400, { error:'请至少选择一个文件', code:'APPROVAL_ITEMS_REQUIRED' });
          if (itemIds.length > E81_MAX_ITEMS) return send(res, 400, { error:'最多选择 20 个文件', code:'APPROVAL_ITEMS_LIMIT' });
          const itemSnapshots = [];
          for (const iid of itemIds){
            if (!validId(iid)) return send(res, 400, { error:'审批文件无效', code:'APPROVAL_ITEM_INVALID' });
            const it = db.items[iid];
            if (!it || !itemOwnedBy(it, ownerId) || trashBlocked(it, ownerId) || it.kind === 'folder') return send(res, 400, { error:'审批文件不存在或不可审批', code:'APPROVAL_ITEM_INVALID' });
            itemSnapshots.push({ id:it.id, name:activityClean(it.name, 160) || '未命名文件', size:Math.max(0, Number(it.size) || 0), mime:String(it.mime || '').slice(0, 120), kind:String(it.kind || 'file').slice(0, 24) });
          }
          const rawReviewers = Array.isArray(r.reviewers) ? r.reviewers : (Array.isArray(r.reviewerIds) ? r.reviewerIds : []);
          const reviewerIds = [...new Set(rawReviewers.map(x => String(x == null ? '' : x).trim()).filter(Boolean))];
          if (!reviewerIds.length) return send(res, 400, { error:'请至少选择一位审批人', code:'APPROVAL_REVIEWERS_REQUIRED' });
          if (reviewerIds.length > E81_MAX_REVIEWERS) return send(res, 400, { error:'最多选择 5 位审批人', code:'APPROVAL_REVIEWERS_LIMIT' });
          const reviewers = [];
          for (const rid of reviewerIds){
            const v = e81ValidReviewer(rid, ownerId);
            if (!v.ok) return send(res, 400, { error: v.code === 'APPROVAL_REVIEWER_SELF' ? '不能选择自己作为审批人' : '审批人不存在、已停用或为只读成员', code:v.code });
            if (!reviewers.some(x => x.id === v.rec.id)) reviewers.push(v.rec);
          }
          let dueAt = null;
          if (r.dueAt !== undefined && r.dueAt !== null && String(r.dueAt).trim() !== ''){
            const dueMs = typeof r.dueAt === 'number' ? r.dueAt : Date.parse(String(r.dueAt));
            if (!Number.isFinite(dueMs) || dueMs <= Date.now()) return send(res, 400, { error:'截止时间必须晚于当前时间', code:'APPROVAL_DUE_INVALID' });
            if (dueMs > Date.now() + E81_DUE_MAX_MS) return send(res, 400, { error:'截止时间不能超过 180 天后', code:'APPROVAL_DUE_RANGE' });
            dueAt = new Date(dueMs).toISOString();
          }
          const derivedTitle = [...('审批：' + itemSnapshots[0].name)].slice(0, E81_MAX_TITLE).join('');
          const title = titleClean || derivedTitle;
          const ownerName = e81PrincipalName(principal);
          const created = await withDbWriteLock(() => {
            if (!db.approvals || typeof db.approvals !== 'object' || Array.isArray(db.approvals)) db.approvals = {};
            const now = new Date().toISOString();
            const id = 'ap' + crypto.randomBytes(8).toString('hex');
            const steps = reviewers.map((rv, i) => ({ reviewerId:rv.id, reviewerName:rv.name, status:i === 0 ? 'pending' : 'waiting', comment:'', decidedAt:null }));
            const a = {
              id, title, note, ownerId, ownerName, items:itemSnapshots, steps, currentStep:0, status:'pending',
              createdAt:now, updatedAt:now, dueAt, decidedAt:null, remindAt:null, remindCount:0,
              history:[{ at:now, actorId:pid, actorName:ownerName, type:'created' }],
            };
            db.approvals[id] = a;
            pushNotification(steps[0].reviewerId, { type:'approval', actor:ownerName, name:title, approvalId:id, approvalEvent:'submitted' });
            recordActivity(ownerId, 'approval_create', { actor:ownerName, name:title, kind:'approval', detail:{ approvalId:id, steps:steps.length, itemCount:itemSnapshots.length } });
            save();
            auditRecord({ actor:principal.username, method:'APPROVAL_CREATE', path:'/approvals', status:201, owner:ownerId, approval:id, steps:steps.length, items:itemSnapshots.length, due:!!dueAt });
            return a;
          });
          return send(res, 201, { ok:true, approval:e81ApprovalView(created, principal) });
        }
        if (p[1] && p.length === 2 && req.method === 'GET'){
          if (!validId(p[1])) return send(res, 404, { error:'审批不存在' });
          await e81Sweep();
          const a = e81EnsureShape(db.approvals && db.approvals[p[1]]);
          if (!a || !e81Accessible(a, principal)) return send(res, 404, { error:'审批不存在' });
          return send(res, 200, { approval:e81ApprovalView(a, principal) });
        }
        if (p[1] && p.length === 3 && p[2] === 'decision' && req.method === 'POST'){
          if (!validId(p[1])) return send(res, 404, { error:'审批不存在' });
          await e81Sweep();
          const r = await readJson(16 * 1024);
          const decision = String(r.decision || '').trim().toLowerCase();
          if (!['approve','reject'].includes(decision)) return send(res, 400, { error:'审批决定无效', code:'APPROVAL_DECISION_INVALID' });
          const comment = e81Clean(r.comment, E81_MAX_COMMENT, true);
          if (comment === null) return send(res, 400, { error:'审批意见不能超过 300 字', code:'APPROVAL_COMMENT_TOO_LONG' });
          const result = await withDbWriteLock(() => {
            const a = e81EnsureShape(db.approvals && db.approvals[p[1]]);
            if (!a || !e81Accessible(a, principal)) return { err:[404, '审批不存在', 'APPROVAL_NOT_FOUND'] };
            if (a.status !== 'pending') return { err:[409, '审批已结束，不能再次处理', a.status === 'expired' ? 'APPROVAL_EXPIRED' : 'APPROVAL_NOT_PENDING', a.status] };
            if (a.dueAt && Number.isFinite(Date.parse(a.dueAt)) && Date.parse(a.dueAt) <= Date.now()){ e81SweepLocked(); save(); return { err:[409, '审批已过期', 'APPROVAL_EXPIRED', 'expired'] }; }
            const step = a.steps[a.currentStep];
            if (!step || step.reviewerId !== pid) return { err:[409, '当前不是你的审批环节', 'APPROVAL_NOT_YOUR_TURN'] };
            const now = new Date().toISOString(), actorName = e81PrincipalName(principal), stepIndex = a.currentStep;
            step.status = decision === 'approve' ? 'approved' : 'rejected';
            step.comment = comment || ''; step.decidedAt = now; a.updatedAt = now;
            a.history.push({ at:now, actorId:pid, actorName, type: decision === 'approve' ? 'approved' : 'rejected', step:stepIndex, ...(comment ? { comment } : {}) });
            let nextStep = null;
            if (decision === 'approve'){
              if (a.currentStep < a.steps.length - 1){ a.currentStep++; nextStep = a.steps[a.currentStep]; nextStep.status = 'pending'; }
              else { a.status = 'approved'; a.decidedAt = now; }
            } else { a.status = 'rejected'; a.decidedAt = now; }
            if (nextStep){
              pushNotification(nextStep.reviewerId, { type:'approval', actor:actorName, name:a.title, approvalId:a.id, approvalEvent:'step_approved' });
              pushNotification(a.ownerId, { type:'approval', actor:actorName, name:a.title, approvalId:a.id, approvalEvent:'step_approved' });
            } else {
              pushNotification(a.ownerId, { type:'approval', actor:actorName, name:a.title, approvalId:a.id, approvalEvent:a.status === 'approved' ? 'approved' : 'rejected' });
            }
            recordActivity(a.ownerId, 'approval_decision', { actor:actorName, name:a.title, kind:'approval', detail:{ approvalId:a.id, decision, step:stepIndex + 1, finalStatus:a.status } });
            save();
            auditRecord({ actor:principal.username, method:'APPROVAL_DECISION', path:'/approvals/' + a.id + '/decision', status:200, owner:a.ownerId, approval:a.id, decision, step:stepIndex + 1, finalStatus:a.status, commentChars:[...comment].length });
            return { approval:a };
          });
          if (result.err) return send(res, result.err[0], { error:result.err[1], code:result.err[2], ...(result.err[3] ? { status:result.err[3] } : {}) });
          return send(res, 200, { ok:true, approval:e81ApprovalView(result.approval, principal) });
        }
        if (p[1] && p.length === 3 && p[2] === 'cancel' && req.method === 'POST'){
          if (!validId(p[1])) return send(res, 404, { error:'审批不存在' });
          await e81Sweep();
          const result = await withDbWriteLock(() => {
            const a = e81EnsureShape(db.approvals && db.approvals[p[1]]);
            if (!a || !e81Accessible(a, principal)) return { err:[404, '审批不存在', 'APPROVAL_NOT_FOUND'] };
            if (String(a.ownerId || 'admin') !== pid) return { err:[403, '只有发起人可以撤销审批', 'APPROVAL_OWNER_REQUIRED'] };
            if (a.status !== 'pending') return { err:[409, '审批已结束，不能撤销', a.status === 'expired' ? 'APPROVAL_EXPIRED' : 'APPROVAL_NOT_PENDING', a.status] };
            if (a.dueAt && Number.isFinite(Date.parse(a.dueAt)) && Date.parse(a.dueAt) <= Date.now()){ e81SweepLocked(); save(); return { err:[409, '审批已过期', 'APPROVAL_EXPIRED', 'expired'] }; }
            const now = new Date().toISOString(), actorName = e81PrincipalName(principal), cur = a.steps[a.currentStep];
            if (cur && (cur.status === 'pending' || cur.status === 'waiting')) cur.status = 'canceled';
            a.status = 'canceled'; a.updatedAt = now; a.decidedAt = now;
            a.history.push({ at:now, actorId:pid, actorName, type:'canceled' });
            if (cur && cur.reviewerId !== pid) pushNotification(cur.reviewerId, { type:'approval', actor:actorName, name:a.title, approvalId:a.id, approvalEvent:'canceled' });
            recordActivity(a.ownerId, 'approval_cancel', { actor:actorName, name:a.title, kind:'approval', detail:{ approvalId:a.id, step:a.currentStep + 1 } });
            save();
            auditRecord({ actor:principal.username, method:'APPROVAL_CANCEL', path:'/approvals/' + a.id + '/cancel', status:200, owner:a.ownerId, approval:a.id });
            return { approval:a };
          });
          if (result.err) return send(res, result.err[0], { error:result.err[1], code:result.err[2] });
          return send(res, 200, { ok:true, approval:e81ApprovalView(result.approval, principal) });
        }
        if (p[1] && p.length === 3 && p[2] === 'remind' && req.method === 'POST'){
          if (!validId(p[1])) return send(res, 404, { error:'审批不存在' });
          await e81Sweep();
          const result = await withDbWriteLock(() => {
            const a = e81EnsureShape(db.approvals && db.approvals[p[1]]);
            if (!a || !e81Accessible(a, principal)) return { err:[404, '审批不存在', 'APPROVAL_NOT_FOUND'] };
            if (String(a.ownerId || 'admin') !== pid) return { err:[403, '只有发起人可以催办审批', 'APPROVAL_OWNER_REQUIRED'] };
            if (a.status !== 'pending') return { err:[409, '审批已结束，不能催办', a.status === 'expired' ? 'APPROVAL_EXPIRED' : 'APPROVAL_NOT_PENDING', a.status] };
            if (a.dueAt && Number.isFinite(Date.parse(a.dueAt)) && Date.parse(a.dueAt) <= Date.now()){ e81SweepLocked(); save(); return { err:[409, '审批已过期', 'APPROVAL_EXPIRED', 'expired'] }; }
            const now = Date.now(), prev = a.remindAt ? Date.parse(a.remindAt) : 0;
            if (Number.isFinite(prev) && prev && now - prev < E81_REMIND_MS){
              const retryAfter = Math.max(1, Math.ceil((E81_REMIND_MS - (now - prev)) / 1000));
              return { err:[429, '刚刚已催办，请稍后再试', 'APPROVAL_REMIND_TOO_SOON', undefined, retryAfter] };
            }
            const nowIso = new Date(now).toISOString(), cur = a.steps[a.currentStep], actorName = e81PrincipalName(principal);
            a.remindAt = nowIso; a.remindCount = Math.max(0, Number(a.remindCount) || 0) + 1; a.updatedAt = nowIso;
            a.history.push({ at:nowIso, actorId:pid, actorName, type:'reminded', step:a.currentStep });
            if (cur) pushNotification(cur.reviewerId, { type:'approval', actor:actorName, name:a.title, approvalId:a.id, approvalEvent:'reminded' });
            recordActivity(a.ownerId, 'approval_remind', { actor:actorName, name:a.title, kind:'approval', detail:{ approvalId:a.id, count:a.remindCount } });
            save();
            auditRecord({ actor:principal.username, method:'APPROVAL_REMIND', path:'/approvals/' + a.id + '/remind', status:200, owner:a.ownerId, approval:a.id, count:a.remindCount });
            return { approval:a, retryAfter:60 };
          });
          if (result.err) return send(res, result.err[0], { error:result.err[1], code:result.err[2], ...(result.err[4] ? { retryAfter:result.err[4] } : {}) });
          return send(res, 200, { ok:true, approval:e81ApprovalView(result.approval, principal), retryAfter:result.retryAfter });
        }
        return send(res, 404, { error:'not found' });
      }catch(e){ return fail(e, res); }
    }

/* E82 回收站治理中心 2.0：回收站列表、彻底删除与清空（仅账户版） */
    if (p[0] === 'trash' && !PUBLIC_MODE){
      const principal = req._principal;
      const ownerId = String((principal && principal.id) || 'admin');
      const readJson = async (limit) => {
        let raw; try{ raw = await body(req, limit); }catch(e){ throw e82Err(e && e.code === '413' ? 413 : 400, '请求格式无效', 'BAD_REQUEST'); }
        if (!raw || !raw.length) return {};
        let obj; try{ obj = JSON.parse(raw.toString('utf8')); }catch(_){ throw e82Err(400, '请求格式无效', 'BAD_JSON'); }
        if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw e82Err(400, '请求格式无效', 'BAD_JSON');
        return obj;
      };
      try{
        if (p.length === 1 && req.method === 'GET'){
          const now = Date.now();
          const rows = Object.values(db.items || {}).filter(it => it && it.trashed && itemOwnedBy(it, ownerId)).map(it => e82Row(it, ownerId, now));
          const retentionDays = e82RetentionDays();
          const summary = {
            total:rows.length, files:rows.filter(r => !r.isFolder).length, folders:rows.filter(r => r.isFolder).length,
            bytes:rows.reduce((n, r) => n + r.size, 0), expiringSoon:rows.filter(r => r.expiringSoon).length,
            retentionDays, enabled:retentionDays > 0,
          };
          const kind = String(u.searchParams.get('kind') || 'all').trim().toLowerCase();
          if (!['all','file','folder'].includes(kind)) return send(res, 400, { error:'回收站类型筛选无效', code:'TRASH_KIND_INVALID' });
          const filter = String(u.searchParams.get('filter') || 'all').trim().toLowerCase();
          if (!['all','soon'].includes(filter)) return send(res, 400, { error:'回收站到期筛选无效', code:'TRASH_FILTER_INVALID' });
          const sort = String(u.searchParams.get('sort') || 'deleted_desc').trim().toLowerCase();
          if (!['deleted_desc','deleted_asc','size_desc','name_asc'].includes(sort)) return send(res, 400, { error:'回收站排序无效', code:'TRASH_SORT_INVALID' });
          const q = String(u.searchParams.get('q') || '').trim().toLowerCase();
          let list = rows.filter(r => {
            if (kind === 'folder' && !r.isFolder) return false;
            if (kind === 'file' && r.isFolder) return false;
            if (filter === 'soon' && !r.expiringSoon) return false;
            if (q && !(String(r.name).toLowerCase().includes(q) || String(r.parentName || '').toLowerCase().includes(q))) return false;
            return true;
          });
          const tOf = r => Date.parse(r.trashedAt || '') || 0;
          if (sort === 'deleted_desc') list.sort((a, b) => tOf(b) - tOf(a) || String(b.id).localeCompare(String(a.id)));
          else if (sort === 'deleted_asc') list.sort((a, b) => tOf(a) - tOf(b) || String(a.id).localeCompare(String(b.id)));
          else if (sort === 'size_desc') list.sort((a, b) => b.size - a.size || tOf(b) - tOf(a) || String(b.id).localeCompare(String(a.id)));
          else list.sort((a, b) => String(a.name).localeCompare(String(b.name), 'zh-Hans-CN') || tOf(b) - tOf(a) || String(a.id).localeCompare(String(b.id)));
          const limit = Math.max(1, Math.min(100, Number(u.searchParams.get('limit')) || 30));
          const rawOffset = Number(u.searchParams.get('offset'));
          const offset = Number.isFinite(rawOffset) ? Math.max(0, Math.floor(rawOffset)) : 0;
          const slice = list.slice(offset, offset + limit);
          return send(res, 200, { items:slice, total:list.length, offset, limit, hasMore:offset + slice.length < list.length, summary });
        }
        if (p.length === 2 && p[1] === 'purge' && req.method === 'POST'){
          const r = await readJson(64 * 1024);
          const rawIds = Array.isArray(r.ids) ? r.ids : [];
          const ids = [...new Set(rawIds.map(x => String(x == null ? '' : x).trim()).filter(Boolean))];
          if (!ids.length) return send(res, 400, { error:'请选择要彻底删除的项目', code:'TRASH_IDS_REQUIRED' });
          if (ids.length > E82_PURGE_MAX) return send(res, 400, { error:'一次最多彻底删除 200 项', code:'TRASH_PURGE_LIMIT' });
          const results = [], touched = new Set();
          let removed = 0, totalItems = 0, totalBytes = 0, totalFiles = 0, failed = 0;
          for (const id of ids){
            if (!validId(id)){ failed++; results.push({ id, status:'failed', error:'invalid-id' }); continue; }
            const it = db.items[id];
            if (!it || !itemOwnedBy(it, ownerId)){ failed++; results.push({ id, status:'failed', error:'not-found' }); continue; }
            if (!it.trashed){ failed++; results.push({ id, status:'failed', error:'not-in-trash' }); continue; }
            const tree = e82Tree(id, ownerId);
            const fresh = tree.ids.filter(x => !touched.has(x));
            if (!fresh.length){ failed++; results.push({ id, status:'failed', error:'already-removed' }); continue; }
            const bytes = fresh.reduce((n, x) => n + Math.max(0, Number((db.items[x] || {}).size) || 0), 0);
            const fileCount = fresh.filter(x => db.items[x] && db.items[x].kind !== 'folder').length;
            fresh.forEach(x => touched.add(x));
            recordActivity(ownerId, 'delete', { actor:'我', itemId:it.id, name:it.name, kind:it.kind, size:Number(it.size) || 0, detail:{ via:'trash-purge', items:fresh.length, bytes } });
            deleteTree(it.id, new Set(), ownerId);
            removed++; totalItems += fresh.length; totalBytes += bytes; totalFiles += fileCount;
            results.push({ id, status:'ok', items:fresh.length, bytes });
          }
          if (removed) save();
          auditRecord({ actor:principal.username, method:'TRASH_PURGE', path:'/trash/purge', status:200, owner:ownerId, requested:ids.length, removed, items:totalItems, bytes:totalBytes, failed });
          return send(res, 200, { ok:true, summary:{ requested:ids.length, removed, items:totalItems, files:totalFiles, bytes:totalBytes, failed }, results });
        }
        if (p.length === 2 && p[1] === 'empty' && req.method === 'POST'){
          const r = await readJson(16 * 1024);
          if (r.confirm !== true) return send(res, 400, { error:'必须显式确认清空回收站', code:'TRASH_CONFIRM_REQUIRED' });
          const owned = Object.values(db.items || {}).filter(it => it && it.trashed && itemOwnedBy(it, ownerId));
          const idSet = new Set(owned.map(it => it.id));
          const isRoot = it => {
            let p = it.parent;
            while (p && p !== 'root'){
              const par = db.items[p];
              if (!par || !itemOwnedBy(par, ownerId)) return true;
              if (par.trashed && idSet.has(p)) return false;
              p = par.parent;
            }
            return true;
          };
          const roots = owned.filter(isRoot);
          let removedRoots = 0, totalItems = 0, totalBytes = 0, totalFiles = 0;
          for (const it of roots){
            const live = db.items[it.id];
            if (!live || !live.trashed) continue;
            const tree = e82Tree(it.id, ownerId);
            const bytes = tree.ids.reduce((n, x) => n + Math.max(0, Number((db.items[x] || {}).size) || 0), 0);
            const fileCount = tree.ids.filter(x => db.items[x] && db.items[x].kind !== 'folder').length;
            recordActivity(ownerId, 'delete', { actor:'我', itemId:it.id, name:it.name, kind:it.kind, size:Number(it.size) || 0, detail:{ via:'trash-empty', items:tree.ids.length, bytes } });
            deleteTree(it.id, new Set(), ownerId);
            removedRoots++; totalItems += tree.ids.length; totalBytes += bytes; totalFiles += fileCount;
          }
          if (removedRoots){
            save();
            auditRecord({ actor:principal.username, method:'TRASH_EMPTY', path:'/trash/empty', status:200, owner:ownerId, roots:removedRoots, items:totalItems, files:totalFiles, bytes:totalBytes });
          }
          return send(res, 200, { ok:true, summary:{ roots:removedRoots, items:totalItems, files:totalFiles, bytes:totalBytes } });
        }
        return send(res, 404, { error:'not found' });
      }catch(e){
        const st = e && e.code === '413' ? 413 : ((e && e.statusCode) || 400);
        return send(res, st, { error:(e && e.message) || '回收站操作失败', ...(e && e.code ? { code:e.code } : {}) });
      }
    }

/* E79-C 投递收集 2.0：所有者管理收集设置与提交台账 */
    if (p[0] === 'collect' && !PUBLIC_MODE){
      if (p.length === 1 && req.method === 'GET'){
        const list = Object.values(db.shares || {}).filter(sh => sh && String(sh.ownerId || 'admin') === ownerId && sh.perm === 'drop')
          .sort((a, b) => String(b.created || '').localeCompare(String(a.created || ''))).map(e79CollectView);
        return send(res, 200, {
          items:list,
          summary:{ collections:list.length, submissions:list.reduce((n, x) => n + x.activeCount, 0), bytes:list.reduce((n, x) => n + x.totalBytes, 0) },
        });
      }
      if (p.length === 2 && p[1] && req.method === 'PATCH'){
        if (!validShareSlug(p[1])) return send(res, 404, { error:'收集不存在' });
        const shSlug = p[1], share = db.shares[shSlug];
        if (!share || String(share.ownerId || 'admin') !== ownerId || share.perm !== 'drop') return send(res, 404, { error:'收集不存在' });
        let r; try{ r = JSON.parse((await body(req, 64 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        let cfg;
        try{ cfg = e79DropApplyConfig(share, r); }
        catch(e){ return send(res, e.statusCode || 400, { error:e.message, code:e.code || 'DROP_BAD_CONFIG' }); }
        Object.assign(share, cfg); share.collectUpdatedAt = new Date().toISOString();
        save();
        auditRecord({ actor:req._principal.username, method:'COLLECT_UPDATE', path:'/collect/' + shSlug, status:200, owner:ownerId, closed:cfg.dropClosed, maxFiles:cfg.dropMaxFiles });
        return send(res, 200, { ok:true, collect:e79CollectView(share) });
      }
      if (p.length === 4 && p[1] && p[2] === 'submissions' && p[3] && req.method === 'DELETE'){
        if (!validShareSlug(p[1])) return send(res, 404, { error:'收集不存在' });
        const shSlug = p[1], share = db.shares[shSlug];
        if (!share || String(share.ownerId || 'admin') !== ownerId || share.perm !== 'drop') return send(res, 404, { error:'收集不存在' });
        const subs = Array.isArray(share.submissions) ? share.submissions : [];
        const sub = subs.find(s => s && s.id === p[3]);
        if (!sub) return send(res, 404, { error:'提交记录不存在' });
        if (!sub.removedAt){
          sub.removedAt = new Date().toISOString();
          const it = sub.itemId ? db.items[sub.itemId] : null;
          if (it && itemOwnedBy(it, ownerId) && !trashBlocked(it, ownerId)){
            it.trashed = true; it.trashedAt = sub.removedAt; it._rev = bumpRevision(ownerId);
            recordActivity(ownerId, 'trash', { actor:'我', itemId:it.id, name:it.name, kind:it.kind, size:Number(it.size) || 0, detail:{ via:'collect', submissionId:sub.id } });
            try{ invalidateDownloadJobsForIds(ownerId, e82Tree(it.id, ownerId).ids); }catch(e){}
          }
          save();
        }
        auditRecord({ actor:req._principal.username, method:'COLLECT_REMOVE', path:'/collect/' + shSlug + '/submissions/' + p[3], status:200, owner:ownerId });
        return send(res, 200, { ok:true, removed:sub.id, collect:e79CollectView(share) });
      }
      return send(res, 404, { error:'not found' });
    }

    /* 打包任务 */
    if (p[0] === 'zip' && !p[1] && req.method === 'POST'){
      const r = JSON.parse(await body(req)) || {};
      const ids = Array.isArray(r.ids) ? [...new Set(r.ids.filter(validId).filter(id => itemOwnedBy(db.items[id], ownerId) && !trashBlocked(db.items[id], ownerId))) ] : [];
      if (!ids.length) return send(res, 400, { error: 'bad ids' });
      if (ids.some(id => treeHasQuarantine(id, ownerId))) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
      const zipId = newSlug() + '-' + Date.now().toString(36);
      zipJobs.set(zipId, { ids, ownerId, created: Date.now(), expires:Date.now()+30*60*1000, name: r.name ? String(r.name).slice(0, 80) : '' });
      persistZipJobs();
      return send(res, 201, { zipId, expiresIn:1800, state:'queued' });
    }
    if (p[0] === 'zip' && p[1] && req.method === 'GET'){
      if(!validId(p[1])) return send(res,404,{error:'zip expired or not found'});
      const job = zipJobs.get(p[1]);
      if (!job || String(job.ownerId || 'admin') !== ownerId || Number(job.expires || 0) < Date.now()) return send(res, 404, { error: 'zip expired or not found' });
      if (job.ids.some(id => treeHasQuarantine(id, ownerId))){
        zipJobs.delete(p[1]); try{ persistZipJobs(); }catch(e){}
        return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
      }
      const entries = [];
      const budget = { total: 0 };
      for (const id of job.ids){
        const it = db.items[id];
        if (!it || !itemOwnedBy(it, ownerId) || trashBlocked(it, ownerId)) continue;
        if (it.kind === 'folder'){
          entries.push({ name: zipName(it.name), isDir: true, mtime: new Date(it.modified || Date.now()) });
          collectTree(id, zipName(it.name) + '/', entries, budget, ownerId);
        }else{
          const abs = path.join(BLOBS, safe(id));
          if (!fs.existsSync(abs)) continue;
          const st = fs.statSync(abs);
          budget.total += st.size;
          entries.push({ name: zipName(it.name), abs, size: st.size, isDir: false, mtime: st.mtime });
        }
      }
      if (!entries.length) return send(res, 404, { error: 'nothing to pack' });
      if (budget.total > ZIP_LIMIT) return send(res, 413, { error: 'zip too large' });
      const fname = (job.name || '云枢打包') + '.zip';
      res.writeHead(200, {
        'Content-Type': 'application/zip',
        'Content-Disposition': "attachment; filename*=UTF-8''" + encodeURIComponent(fname),
        'X-Content-Type-Options': 'nosniff',
      });
      res.once('finish', () => { zipJobs.delete(p[1]); try{ persistZipJobs(); }catch(e){} });
      await zipWrite(res, entries);
      return;
    }

    /* 数据导出（换机迁移：db.json + blobs，plain 格式可再导入） */
    if (p[0] === 'export' && req.method === 'GET'){
      const expDir = path.join(TMP, 'export-' + Date.now());
      fs.mkdirSync(expDir, { recursive: true });
      const dbFile = path.join(expDir, 'db.json');
      fs.writeFileSync(dbFile, JSON.stringify(db));
      const entries = [{ name: 'db.json', abs: dbFile, size: fs.statSync(dbFile).size, isDir: false, mtime: new Date() }];
      for (const n of fs.readdirSync(BLOBS)){
        const abs = path.join(BLOBS, n);
        const st = fs.statSync(abs);
        if (!st.isFile()) continue;
        entries.push({ name: 'blobs/' + n, abs, size: st.size, isDir: false, mtime: st.mtime });
      }
      for (const itemId of fs.readdirSync(VERSIONS)){
        const dir = path.join(VERSIONS, itemId);
        let stDir; try{ stDir = fs.statSync(dir); }catch(e){ continue; }
        if (!stDir.isDirectory() || !validId(itemId)) continue;
        for (const vn of fs.readdirSync(dir)){
          if (!/^[a-z0-9-]{8,80}$/i.test(vn)) continue;
          const abs = path.join(dir, vn); const st = fs.statSync(abs);
          if (st.isFile()) entries.push({ name:'versions/' + itemId + '/' + vn, abs, size:st.size, isDir:false, mtime:st.mtime });
        }
      }
      // 保险箱密文同样纳入备份（不导出明文；恢复后仍需原主密码解锁）。
      for (const vn of fs.readdirSync(VAULT_DIR)){
        if (!/^[A-Za-z0-9_-]{1,128}\.enc$/.test(vn)) continue;
        const abs = path.join(VAULT_DIR, vn); const st = fs.statSync(abs);
        if (st.isFile()) entries.push({ name:'vault/' + vn, abs, size:st.size, isDir:false, mtime:st.mtime });
      }
      // E106：导出内容校验清单（SHA-256 + 大小），用于发现备份传输损坏/误改；不是数字签名。
      const manifestFiles = {};
      for (const e of entries) manifestFiles[e.name] = { size: e.size, sha256: await hashFile(e.abs) };
      const manifestFile = path.join(expDir, 'backup-manifest.json');
      fs.writeFileSync(manifestFile, JSON.stringify({ version: 1, algorithm: 'sha256', createdAt: new Date().toISOString(), files: manifestFiles }));
      entries.push({ name: 'backup-manifest.json', abs: manifestFile, size: fs.statSync(manifestFile).size, isDir: false, mtime: new Date() });
      res.writeHead(200, {
        'Content-Type': 'application/zip',
        'Content-Disposition': "attachment; filename*=UTF-8''" + encodeURIComponent('云枢备份-' + new Date().toISOString().slice(0, 10) + '.zip'),
        'X-Content-Type-Options': 'nosniff',
      });
      await zipWrite(res, entries, { plain: true });
      try{ fs.rmSync(expDir, { recursive: true, force: true }); }catch (e) {}
      return;
    }
    /* 数据导入（消费本工具导出的 plain zip；整库替换） */
    if (p[0] === 'import' && req.method === 'POST'){
      const impDir = path.join(TMP, 'import-' + Date.now());
      fs.mkdirSync(impDir, { recursive: true });
      const files = [];
      let state = 'hdr', need = 0, buf = Buffer.alloc(0), cur = null;
      let total = 0;
      const MAX_TOTAL = QUOTA * 2 + 1024 ** 3;
      const cleanup = () => { try{ fs.rmSync(impDir, { recursive: true, force: true }); }catch (e) {} };
      const bad = m => { if (cur){ cur.end(); cur = null; } cleanup(); throw Object.assign(new Error(m), { code: 400 }); };
      const finishCur = () => new Promise(ok => {
        if (!cur){ ok(); return; }
        const c = cur; cur = null;
        c.end(ok);                       // 等待落盘后再校验内容
      });
      const feed = async chunk => {
        buf = buf.length ? Buffer.concat([buf, chunk]) : Buffer.from(chunk);
        for (;;){
          if (state === 'hdr'){
            if (buf.length < 30) return;
            const sig = buf.readUInt32LE(0);
            if (sig === 0x02014b50 || sig === 0x06054b50){ state = 'end'; return; }
            if (sig !== 0x04034b50) return bad('不是本工具导出的 zip');
            const flags = buf.readUInt16LE(6), method = buf.readUInt16LE(8);
            const csize = buf.readUInt32LE(18), nlen = buf.readUInt16LE(26), elen = buf.readUInt16LE(28);
            if ((flags & 0x08) || method !== 0) return bad('zip 格式不受支持（需用本工具导出的备份）');
            if (buf.length < 30 + nlen + elen) return;
            const name = buf.slice(30, 30 + nlen).toString('utf8');
            buf = buf.slice(30 + nlen + elen);
            total += csize;
            if (total > MAX_TOTAL) return bad('备份体积超出限制');
            if (name === 'db.json' || name === 'backup-manifest.json' || /^blobs\/[A-Za-z0-9_-]{1,128}(?:\.thumb)?$/.test(name) || /^versions\/[A-Za-z0-9_-]{1,128}\/[a-z0-9-]{8,80}$/i.test(name) || /^vault\/[A-Za-z0-9_-]{1,128}\.enc$/.test(name)){
              const full = path.join(impDir, files.length + '.bin');
              cur = fs.createWriteStream(full);
              files.push({ name, path: full, size: csize });
            }else cur = null;
            need = csize;
            state = 'data';
            if (need === 0){ await finishCur(); state = 'hdr'; }
            continue;
          }
          if (state === 'data'){
            if (!buf.length) return;
            const take = Math.min(need, buf.length);
            if (cur){
              const ok = cur.write(buf.slice(0, take));
              if (!ok) await new Promise(r => cur.once('drain', r));
            }
            buf = buf.slice(take);
            need -= take;
            if (need === 0){ await finishCur(); state = 'hdr'; }
            continue;
          }
          return;
        }
      };
      try{
        for await (const chunk of req){
          if (state === 'end') break;
          await feed(chunk);
        }
      }catch (e){
        if (e.code === 400) return send(res, 400, { error: e.message });
        cleanup();
        return send(res, 500, { error: String(e.message || e) });
      }
      await finishCur();
      // E106：校验导出清单（旧备份无清单时跳过，保持兼容）。
      const manifestEntry = files.find(f => f.name === 'backup-manifest.json');
      if (manifestEntry){
        let manifest = null;
        try{ manifest = JSON.parse(fs.readFileSync(manifestEntry.path, 'utf8')); }catch(e){}
        const mfFiles = manifest && manifest.version === 1 && manifest.algorithm === 'sha256' && manifest.files && typeof manifest.files === 'object' && !Array.isArray(manifest.files) ? manifest.files : null;
        if (!mfFiles){ cleanup(); return send(res, 400, { error:'备份校验清单格式无效' }); }
        const allowedEntry = n => n === 'db.json' || /^blobs\/[A-Za-z0-9_-]{1,128}(?:\.thumb)?$/.test(n) || /^versions\/[A-Za-z0-9_-]{1,128}\/[a-z0-9-]{8,80}$/i.test(n) || /^vault\/[A-Za-z0-9_-]{1,128}\.enc$/.test(n);
        const archiveFiles = files.filter(f => f.name !== 'backup-manifest.json');
        const archiveByName = new Map(archiveFiles.map(f => [f.name, f]));
        const listed = new Set();
        for (const [name, meta] of Object.entries(mfFiles)){
          if (!allowedEntry(name) || !meta || typeof meta !== 'object' || Array.isArray(meta) || !/^[a-f0-9]{64}$/i.test(String(meta.sha256 || '')) || !Number.isSafeInteger(Number(meta.size)) || Number(meta.size) < 0){
            cleanup(); return send(res, 400, { error:'备份校验清单条目无效：' + name });
          }
          const f = archiveByName.get(name);
          if (!f){ cleanup(); return send(res, 400, { error:'备份缺少校验清单中的文件：' + name }); }
          if (f.size !== Number(meta.size)){ cleanup(); return send(res, 400, { error:'备份文件大小与校验清单不一致：' + name }); }
          let actual = '';
          try{ actual = await hashFile(f.path); }catch(e){ cleanup(); return send(res, 400, { error:'备份文件无法校验：' + name }); }
          if (actual.toLowerCase() !== String(meta.sha256).toLowerCase()){ cleanup(); return send(res, 400, { error:'备份文件内容与校验清单不一致：' + name }); }
          listed.add(name);
        }
        for (const f of archiveFiles){
          if (!listed.has(f.name)){ cleanup(); return send(res, 400, { error:'备份包含校验清单之外的文件：' + f.name }); }
        }
      }
      const dbEntry = files.find(f => f.name === 'db.json');
      if (!dbEntry){ cleanup(); return send(res, 400, { error: '备份里缺少 db.json' }); }
      let parsed;
      try{ parsed = JSON.parse(fs.readFileSync(dbEntry.path, 'utf8')); }
      catch (e){ cleanup(); return send(res, 400, { error: 'db.json 解析失败' }); }
      const newItems = parsed && parsed.items && typeof parsed.items === 'object' ? parsed.items : parsed;
      if (!newItems || typeof newItems !== 'object' || Array.isArray(newItems)){ cleanup(); return send(res, 400, { error: '数据格式不对' }); }
      const newUsers = parsed && parsed.users && typeof parsed.users === 'object' && !Array.isArray(parsed.users) ? parsed.users : {};
      for (const [uid, account] of Object.entries(newUsers)){
        if (!validId(uid) || !account || account.id !== uid || !(validAccountName(account.username) || (validEmail(String(account.username || '')) && normalizeEmail(account.username) === normalizeEmail(account.email || account.username))) || !['editor','viewer'].includes(account.role) || !/^[a-f0-9]{32}$/i.test(String(account.salt||'')) || !/^[a-f0-9]{128}$/i.test(String(account.passwordHash||''))){ cleanup(); return send(res,400,{error:'备份中的成员账户结构无效：'+uid}); }
        if (account.quotaBytes !== undefined && (!Number.isSafeInteger(Number(account.quotaBytes)) || Number(account.quotaBytes)<Math.floor(.1*1024**3) || Number(account.quotaBytes)>1024*1024**3)){ cleanup(); return send(res,400,{error:'备份中的成员配额无效：'+uid}); }
      }
      // Pre-E24 backups have no owner columns; preserve those legacy records in the admin space.
      for (const it of Object.values(newItems)) if (it && !it.ownerId) it.ownerId='admin';
      for (const [id,it] of Object.entries(newItems)) if (it && it.ownerId!=='admin' && !newUsers[it.ownerId]){ cleanup(); return send(res,400,{error:'备份引用了不存在的空间：'+id}); }
      const newShares = parsed && parsed.shares && typeof parsed.shares === 'object' && !Array.isArray(parsed.shares) ? parsed.shares : {};
      for (const [slug,sh] of Object.entries(newShares)){
        if (!sh || (sh.ownerId && sh.ownerId!=='admin' && !newUsers[sh.ownerId])){ cleanup(); return send(res,400,{error:'备份中的分享空间无效：'+slug}); }
        if (!sh.ownerId) sh.ownerId='admin';
      }
      const newTombOwners = parsed && parsed.tombOwners && typeof parsed.tombOwners === 'object' && !Array.isArray(parsed.tombOwners) ? parsed.tombOwners : {};
      for (const id of Object.keys((parsed && parsed.tomb) || {})) if (!newTombOwners[id]) newTombOwners[id]='admin';
      for (const [id,scope] of Object.entries(newTombOwners)) if (scope!=='admin' && !newUsers[scope]){ cleanup(); return send(res,400,{error:'备份中的删除记录空间无效：'+id}); }
      /* 记录与文件引用完整性：校验 ID、名称、父目录、大小、循环与内容文件。 */
      const staged = new Map();
      for (const f of files){
        if (f.name.startsWith('blobs/')){
          const n = f.name.slice(6);
          if (staged.has(n)){ cleanup(); return send(res, 400, { error: '备份中有重复文件：' + n }); }
          staged.set(n, f);
        }
      }
      const archiveNames = new Set();
      for (const f of files){
        if (archiveNames.has(f.name)){ cleanup(); return send(res, 400, { error:'备份中存在重复路径：' + f.name }); }
        archiveNames.add(f.name);
      }
      let importBytes = 0;
      const ownerImportBytes = new Map();
      const totalImportQuota = QUOTA + Object.values(newUsers).reduce((n,a)=>n+(Number(a.quotaBytes)||2*1024**3),0);
      const ownerImportQuota = scope => scope==='admin' ? QUOTA : (Number(newUsers[scope] && newUsers[scope].quotaBytes)||2*1024**3);
      for (const [k, it] of Object.entries(newItems)){
        if (!validId(k) || !it || typeof it !== 'object' || Array.isArray(it) || (it.id !== undefined && it.id !== k) || !validName(it.name) || typeof it.kind !== 'string'){
          cleanup(); return send(res, 400, { error: '备份中有损坏的记录：' + k });
        }
        it.id = k;
        if (!it.parent) it.parent = 'root';
        const size = Number(it.size || 0);
        if (!Number.isFinite(size) || size < 0 || size > MAX_FILE){ cleanup(); return send(res, 400, { error: '备份中有非法文件大小：' + k }); }
        importBytes += size;
        if (importBytes > totalImportQuota){ cleanup(); return send(res, 413, { error: '备份内容超过所有空间配额总和' }); }
        if (it.parent && it.parent !== 'root' && !newItems[it.parent]){ cleanup(); return send(res, 400, { error: '备份中有缺失的父目录：' + k }); }
        if (it.parent && it.parent !== 'root' && newItems[it.parent].ownerId !== it.ownerId){ cleanup(); return send(res,400,{error:'备份目录跨越账户空间：'+k}); }
        const ownerScope=String(it.ownerId||'admin');
        ownerImportBytes.set(ownerScope,(ownerImportBytes.get(ownerScope)||0)+size);
        if(ownerImportBytes.get(ownerScope)>ownerImportQuota(ownerScope)){ cleanup(); return send(res,413,{error:'空间配额不足：'+ownerScope}); }
        if (it.kind !== 'folder' && it.hasContent){
          const content = staged.get(k);
          if (!content || content.size !== size){ cleanup(); return send(res, 400, { error: '备份缺少文件内容或大小不匹配：' + k }); }
        }
        if (it.versions !== undefined && (!Array.isArray(it.versions) || it.versions.length > 50)){ cleanup(); return send(res, 400, { error:'历史版本清单格式错误：' + k }); }
        for (const v of (it.versions || [])){
          const key = 'versions/' + k + '/' + String(v && v.id || '');
          const vf = files.find(x => x.name === key);
          const vsize = Number(v && v.size);
          if (!v || !/^[a-z0-9-]{8,80}$/i.test(String(v.id || '')) || !Number.isSafeInteger(vsize) || vsize < 0 || vsize > MAX_FILE || !vf || vf.size !== vsize){ cleanup(); return send(res, 400, { error:'备份缺少历史版本或大小不匹配：' + k }); }
          importBytes += vsize;
          ownerImportBytes.set(ownerScope,(ownerImportBytes.get(ownerScope)||0)+vsize);
          if(ownerImportBytes.get(ownerScope)>ownerImportQuota(ownerScope)){ cleanup(); return send(res,413,{error:'空间历史版本超出配额：'+ownerScope}); }
        }
      }
      // 父链循环检测，防止异常备份造成目录树无限递归。
      for (const [k, it] of Object.entries(newItems)){
        let parent = it.parent, seen = new Set([k]);
        while (parent && parent !== 'root'){
          if (seen.has(parent)){ cleanup(); return send(res, 400, { error: '备份目录结构存在循环：' + k }); }
          seen.add(parent);
          const pi = newItems[parent];
          if (!pi || pi.kind !== 'folder'){ cleanup(); return send(res, 400, { error: '备份父级不是文件夹：' + k }); }
          parent = pi.parent;
        }
      }
      const expectedVersionPaths = new Set();
      for (const [k, it] of Object.entries(newItems)) for (const v of (it.versions || [])) expectedVersionPaths.add('versions/' + k + '/' + v.id);
      for (const f of files){
        if (f.name.startsWith('versions/')){
          const parts = f.name.split('/');
          if (parts.length !== 3 || !validId(parts[1]) || !/^[a-z0-9-]{8,80}$/i.test(parts[2]) || !expectedVersionPaths.has(f.name)){ cleanup(); return send(res, 400, { error:'备份包含未引用或路径非法的历史版本：' + f.name }); }
        }
      }
      /* 保险箱密文与元数据必须对应：备份显式携带 vaults/密文时整体恢复，旧备份未携带时保留本机保险箱。 */
      const backupVaultsRaw = parsed && parsed.vaults && typeof parsed.vaults === 'object' && !Array.isArray(parsed.vaults) ? parsed.vaults : null;
      const stagedVault = new Map();
      for (const f of files){
        if (!f.name.startsWith('vault/')) continue;
        const vid = f.name.slice(6).replace(/\.enc$/, '');
        if (stagedVault.has(vid)){ cleanup(); return send(res, 400, { error:'备份中有重复保险箱密文：' + f.name }); }
        stagedVault.set(vid, f);
      }
      const restoreVaults = !!(backupVaultsRaw || stagedVault.size);
      if (restoreVaults){
        if (!backupVaultsRaw){ cleanup(); return send(res, 400, { error:'备份包含未引用的保险箱密文' }); }
        const referencedVault = new Set();
        for (const [scope, rec] of Object.entries(backupVaultsRaw)){
          if (scope !== 'admin' && !newUsers[scope]){ cleanup(); return send(res, 400, { error:'备份中的保险箱空间无效：' + scope }); }
          if (!rec || typeof rec !== 'object' || Array.isArray(rec) || rec.enabled !== true || !rec.items || typeof rec.items !== 'object' || Array.isArray(rec.items) || !/^[a-f0-9]{32}$/i.test(String(rec.salt || '')) || !rec.wrapped || typeof rec.wrapped !== 'object'){
            cleanup(); return send(res, 400, { error:'备份中的保险箱结构无效：' + scope });
          }
          for (const [vid, item] of Object.entries(rec.items)){
            if (!/^vi[a-f0-9]{20}$/.test(vid) || !item || typeof item !== 'object' || item.id !== vid || !stagedVault.has(vid)){
              cleanup(); return send(res, 400, { error:'备份缺少保险箱密文或条目无效：' + vid });
            }
            referencedVault.add(vid);
          }
        }
        for (const vid of stagedVault.keys()){
          if (!referencedVault.has(vid)){ cleanup(); return send(res, 400, { error:'备份包含未引用的保险箱密文：' + vid }); }
        }
      }
      /* E105：在移动暂存文件前按哈希索引校验内容 SHA-256，拒绝同大小篡改或伪造索引的备份。 */
      const backupHashIndexRaw = parsed && parsed.hashIndex && typeof parsed.hashIndex === 'object' && !Array.isArray(parsed.hashIndex) ? parsed.hashIndex : {};
      for (const [rawHash, id] of Object.entries(backupHashIndexRaw)){
        const rec = newItems[id]; if (!rec || rec.kind === 'folder' || !rec.hasContent || !validId(id)) continue;
        const match = /^([A-Za-z0-9_-]+):([a-f0-9]{64})$/i.exec(rawHash);
        const sha = match ? match[2] : (/^([a-f0-9]{64})$/i.test(rawHash) ? rawHash : null);
        if (!sha) continue;
        const owner = String(rec.ownerId || 'admin');
        if (match && match[1] !== owner) continue;
        const blob = staged.get(id);
        if (!blob){ cleanup(); return send(res, 400, { error:'备份哈希索引缺少文件内容：' + id }); }
        let actual = '';
        try{ actual = hashFileSync(blob.path); }
        catch(e){ cleanup(); return send(res, 400, { error:'备份文件内容无法校验：' + id }); }
        if (actual.toLowerCase() !== sha.toLowerCase()){ cleanup(); return send(res, 400, { error:'备份文件内容与哈希索引不一致：' + id }); }
      }
      let blobCount = 0;
      const stagedBlobDir = path.join(TMP, 'import-blobs-' + Date.now());
      const backupBlobDir = path.join(TMP, 'previous-blobs-' + Date.now());
      const stagedVersionsDir = path.join(TMP, 'import-versions-' + Date.now());
      const backupVersionsDir = path.join(TMP, 'previous-versions-' + Date.now());
      const stagedVaultDir = path.join(TMP, 'import-vault-' + Date.now());
      const backupVaultDir = path.join(TMP, 'previous-vault-' + Date.now());
      fs.mkdirSync(stagedBlobDir, { recursive: true });
      fs.mkdirSync(stagedVersionsDir, { recursive: true });
      fs.mkdirSync(stagedVaultDir, { recursive: true, mode: 0o700 });
      try{
        for (const f of files){
          if (f.name.startsWith('blobs/')){
            const name = f.name.slice(6);
            fs.renameSync(f.path, path.join(stagedBlobDir, name));
            blobCount++;
          }else if (f.name.startsWith('versions/')){
            const parts = f.name.split('/');
            const dir = path.join(stagedVersionsDir, parts[1]);
            fs.mkdirSync(dir, { recursive:true });
            fs.renameSync(f.path, path.join(dir, parts[2]));
          }else if (f.name.startsWith('vault/')){
            fs.renameSync(f.path, path.join(stagedVaultDir, f.name.slice(6)));
          }
        }
      }catch (e){
        try{ fs.rmSync(stagedBlobDir, { recursive: true, force: true }); }catch(e2){}
        try{ fs.rmSync(stagedVaultDir, { recursive: true, force: true }); }catch(e2){}
        cleanup(); return send(res, 500, { error: '准备恢复文件失败：' + String(e.message || e) });
      }
      // 保留备份中的全部元数据（标签、活动、通知、团队共享库、审批、投票式分享统计等），避免导入后只剩文件。
      const backupMeta = normalizeDatabase(parsed);
      const nextDb = {
        ...backupMeta,
        items: newItems,
        shares: newShares,
        users: newUsers,
        tomb: parsed.tomb && typeof parsed.tomb === 'object' && !Array.isArray(parsed.tomb) ? parsed.tomb : {},
        tombOwners: newTombOwners,
        spaceRev: parsed.spaceRev && typeof parsed.spaceRev === 'object' && !Array.isArray(parsed.spaceRev) ? parsed.spaceRev : {},
        spaceFloorRev: parsed.spaceFloorRev && typeof parsed.spaceFloorRev === 'object' && !Array.isArray(parsed.spaceFloorRev) ? parsed.spaceFloorRev : {},
        hashIndex: parsed.hashIndex && typeof parsed.hashIndex === 'object' && !Array.isArray(parsed.hashIndex) ? parsed.hashIndex : {},
        rev: typeof parsed.rev === 'number' ? parsed.rev : 0,
      };
      // Normalize the hash index into per-owner namespaces; malformed/stale entries are discarded.
      const scopedHashes={};
      for(const [rawHash,id] of Object.entries(nextDb.hashIndex)){
        const rec=nextDb.items[id]; if(!rec || rec.kind==='folder' || !rec.hasContent || !validId(id)) continue;
        const match=/^([A-Za-z0-9_-]+):([a-f0-9]{64})$/i.exec(rawHash);
        const sha=match?match[2]:(/^([a-f0-9]{64})$/i.test(rawHash)?rawHash:null);
        if(!sha) continue;
        const owner=String(rec.ownerId||'admin');
        if(match && match[1]!==owner) continue;
        scopedHashes[owner+':'+sha.toLowerCase()]=id;
      }
      nextDb.hashIndex=scopedHashes;
      // Restore is a new global state transition: revisions must move beyond the live DB,
      // not merely beyond the imported snapshot, otherwise clients with a newer cursor miss it.
      const previousDb = db;
      nextDb.remoteJobs = previousDb.remoteJobs && typeof previousDb.remoteJobs === 'object' && !Array.isArray(previousDb.remoteJobs) ? previousDb.remoteJobs : {};
      nextDb.vaults = restoreVaults ? backupVaultsRaw : (previousDb.vaults && typeof previousDb.vaults === 'object' && !Array.isArray(previousDb.vaults) ? previousDb.vaults : {});
      const previousScopes = ['admin', ...Object.keys(previousDb.users || {}), ...Object.keys(nextDb.users || {})];
      const previousMaxRev = Math.max(Number(previousDb.rev) || 0, ...previousScopes.map(scope => currentRevision(scope)));
      const R = Math.max(Number(nextDb.rev) || 0, previousMaxRev) + 1;
      nextDb.rev = R;
      // Existing clients must observe deletions caused by rolling back to an older backup.
      for (const [id, oldItem] of Object.entries(previousDb.items || {})){
        const replacement = nextDb.items[id];
        const oldOwner = String(oldItem && oldItem.ownerId || 'admin');
        if (!replacement || String(replacement.ownerId || 'admin') !== oldOwner){
          nextDb.tomb[id] = R;
          nextDb.tombOwners[id] = oldOwner;
        }
      }
      // Re-stamp retained tombstones so clients ahead of an old backup cursor still see them.
      for (const id of Object.keys(nextDb.tomb || {})){
        const tombOwner = String(nextDb.tombOwners[id] || 'admin');
        const live = nextDb.items[id];
        if (live && String(live.ownerId || 'admin') === tombOwner){
          delete nextDb.tomb[id]; delete nextDb.tombOwners[id];
        }else nextDb.tomb[id] = R;
      }
      // Keep the cursor-compaction watermark from both the live DB and imported backup.
      for (const scope of previousScopes){
        nextDb.spaceFloorRev[scope] = Math.max(Number(nextDb.spaceFloorRev[scope]) || 0, Number(previousDb.spaceFloorRev && previousDb.spaceFloorRev[scope]) || 0);
      }
      for (const it of Object.values(nextDb.items)) it._rev = R;
      for(const uid of ['admin',...Object.keys(nextDb.users)]) nextDb.spaceRev[uid]=R;
      let blobsSwapped = false, versionsSwapped = false, vaultSwapped = false;
      try{
        fs.renameSync(BLOBS, backupBlobDir);
        fs.renameSync(stagedBlobDir, BLOBS);
        blobsSwapped = true;
        fs.renameSync(VERSIONS, backupVersionsDir);
        fs.renameSync(stagedVersionsDir, VERSIONS);
        versionsSwapped = true;
        if (restoreVaults){
          fs.renameSync(VAULT_DIR, backupVaultDir);
          try{ fs.renameSync(stagedVaultDir, VAULT_DIR); }
          catch(e){ try{ fs.renameSync(backupVaultDir, VAULT_DIR); }catch(e2){}; throw e; }
          try{ fs.chmodSync(VAULT_DIR, 0o700); }catch(e2){}
          vaultSwapped = true;
        }
        db = nextDb;
        save();
        if (restoreVaults) for (const tok of [...vaultSessions.keys()]) vaultSessions.delete(tok);
      }catch (e){
        db = previousDb;
        if (vaultSwapped){
          try{ fs.renameSync(VAULT_DIR, stagedVaultDir); }catch(e2){}
          if (fs.existsSync(backupVaultDir)) try{ fs.renameSync(backupVaultDir, VAULT_DIR); }catch(e2){}
        }
        if (versionsSwapped){ try{ fs.renameSync(VERSIONS, stagedVersionsDir); }catch(e2){} }
        if (fs.existsSync(backupVersionsDir)) try{ fs.renameSync(backupVersionsDir, VERSIONS); }catch(e2){}
        if (blobsSwapped){ try{ fs.renameSync(BLOBS, stagedBlobDir); }catch(e2){} }
        if (fs.existsSync(backupBlobDir)) try{ fs.renameSync(backupBlobDir, BLOBS); }catch(e2){}
        try{ fs.rmSync(stagedBlobDir, { recursive: true, force: true }); }catch(e2){}
        try{ fs.rmSync(stagedVersionsDir, { recursive: true, force: true }); }catch(e2){}
        try{ fs.rmSync(stagedVaultDir, { recursive: true, force: true }); }catch(e2){}
        cleanup(); return send(res, 500, { error: '恢复未能提交，已尝试回滚：' + String(e.message || e) });
      }
      try{ fs.rmSync(backupBlobDir, { recursive: true, force: true }); }catch(e){}
      try{ fs.rmSync(backupVersionsDir, { recursive: true, force: true }); }catch(e){}
      try{ fs.rmSync(backupVaultDir, { recursive: true, force: true }); }catch(e){}
      try{ fs.rmSync(stagedVaultDir, { recursive: true, force: true }); }catch(e){}
      // E108：整库替换后清理旧下载快照/打包任务/断点上传/DAV 锁/远端运行标记，避免恢复后仍可访问旧数据或残留旧任务。
      let clearedRuntime = { uploads:0, downloadJobs:0, zipJobs:0, davLocks:0, remoteJobs:0 };
      try{ clearedRuntime = cleanupImportRuntimeState(); }catch(e){}
      // E107：整库替换账户/密码/角色后撤销全部非管理员成员会话，避免旧会话沿用旧角色或孤儿空间；保留当前管理员会话。
      let revokedSessions = 0;
      try{ revokedSessions = revokeNonAdminSessions(); }catch(e){}
      for (const it of Object.values(db.items)) if (it.kind !== 'folder' && it.hasContent) setImmediate(() => indexHash(it.id));
      cleanup();
      return send(res, 200, { ok: true, imported: Object.keys(db.items).length, blobs: blobCount, revokedSessions, clearedRuntime });
    }

    /* ── E64 新建在线文本文档 ───────────────────────── */
    if (p[0] === 'files' && p[1] === 'doc' && p.length === 2 && req.method === 'POST'){
      const r = JSON.parse(await body(req, E64_EDIT_MAX + 65536)) || {};
      let name = String(r.name == null ? '' : r.name).trim();
      if (!name) name = '未命名文档';
      if (/[\x00-\x1f\x7f\\/]/.test(name)) return send(res, 400, { error:'bad document name' });
      if ([...name].length > 180) name = [...name].slice(0, 180).join('');
      const chosenExt = String(r.ext || '').toLowerCase() === '.txt' ? '.txt' : '.md';
      if (!e64TextName(name)) name += chosenExt;
      if (!validName(name)) return send(res, 400, { error:'bad document name' });
      const content = String(r.content == null ? '' : r.content).replace(/^\uFEFF/, '');
      if (content.includes('\u0000')) return send(res, 400, { error:'text contains NUL byte' });
      const buf = Buffer.from(content, 'utf8');
      if (buf.length > E64_EDIT_MAX) return send(res, 413, { error:'document too large (max 2 MiB)' });
      const parent = r.parent || 'root';
      if (!parentIsValid(parent, ownerId)) return send(res, 409, { error:'parent folder not found' });
      if (used(undefined, ownerId) + buf.length > quotaFor(ownerId)) return send(res, 413, { error:'quota exceeded' });
      name = e64UniqueDocName(parent, name, ownerId);
      let id; do { id = 'doc' + crypto.randomBytes(8).toString('hex'); } while (db.items[id]);
      const target = path.join(BLOBS, id);
      atomicWriteFileSync(target, buf, 0o600);
      const now = new Date().toISOString();
      db.items[id] = { id, name, kind:'code', parent, ownerId, size:buf.length, mime:e64TextMime(name), modified:now, created:now, hasContent:true, versions:[], _rev:bumpRevision(ownerId) };
      recordActivity(ownerId, 'file_create', { actor:'我', itemId:id, name, kind:'code', size:buf.length, detail:{ editor:true } });
      save(); setImmediate(() => indexHash(id));
      res.setHeader('ETag', itemEtag(db.items[id]));
      return send(res, 201, { ok:true, item:pub(db.items[id]), etag:itemEtag(db.items[id]) });
    }
    /* 条目 CRUD */
    if (p[0] === 'files' && !p[1]){
      if (req.method === 'GET'){
        const since = u.searchParams.get('since');
        res.setHeader('X-Yunshu-Rev', String(currentRevision(ownerId)));
        if (since != null && /^\d+$/.test(since)){
          const n = +since;
          const rev = currentRevision(ownerId);
          const floor = Number(db.spaceFloorRev && db.spaceFloorRev[ownerId]) || 0;
          // Tombstones older than the compaction watermark no longer exist. Force a full
          // owner-scoped snapshot rather than silently leaving stale deleted items on clients.
          if (n < floor) return send(res, 200, {
            items: ownerItems(ownerId).map(pub), deleted: [], rev,
            reset: true, resetReason: 'cursor_expired', minRevision: floor,
          });
          return send(res, 200, {
            items: ownerItems(ownerId).filter(it => (it._rev || 0) > n).map(pub),
            deleted: Object.entries(db.tomb).filter(([id, r]) => r > n && String(db.tombOwners[id] || 'admin') === ownerId).map(([id]) => id),
            rev,
          });
        }
        return send(res, 200, ownerItems(ownerId).map(pub));
      }
      if (req.method === 'POST'){
        const r = JSON.parse(await body(req));
        if (!r || !validId(r.id) || !validName(r.name)) return send(res, 400, { error: 'bad id or name' });
        const parent = r.parent || 'root';
        if (!parentIsValid(parent, ownerId)) return send(res, 409, { error: 'parent folder not found' });
        if (typeof r.kind !== 'string' || !r.kind.trim()) return send(res, 400, { error: 'bad item kind' });
        if (r.kind !== 'folder') r.kind = effectiveKindOf({ name:r.name, mime:r.mime, kind:r.kind });
        const rawExisting = db.items[r.id];
        if (rawExisting && !itemOwnedBy(rawExisting, ownerId)) return send(res, 404, { error:'not found' });
        if (rawExisting && (rawExisting.trashed || trashAncestorBlocked(rawExisting, ownerId))) return send(res, 409, { error:'该项目在回收站中，先还原它', code:'IN_TRASH' });
        const existing = rawExisting;
        if (existing && existing.kind !== r.kind && effectiveKindOf(existing) !== r.kind) return send(res, 409, { error: 'item kind is immutable; create a new item to change its type' });
        let size = Number(r.size || 0);
        if (!Number.isFinite(size) || size < 0) return send(res, 400, { error: 'bad file size' });
        if (r.kind === 'folder' && size !== 0) return send(res, 400, { error: 'folder size must be zero' });
        // E99：已有内容或被隔离的文件 size 由上传/编辑/恢复/诊断流程维护；忽略客户端传入的缩小或伪造值，防止绕过配额。
        if (existing && r.kind !== 'folder' && (existing.hasContent || existing.quarantine)) size = Number(existing.size || 0);
        if (r.kind !== 'folder' && (size > MAX_FILE || used(r.id, ownerId) + size > quotaFor(ownerId))) return send(res, 413, { error: 'quota exceeded' });
        if (existing && parent !== existing.parent && isWithin(parent, r.id)) return send(res, 409, { error: 'folder cycle' });
        // E99：剥离服务端只读字段；旧式 POST 同步不能清除隔离标记、注入版本或改写内容状态。
        for (const key of ['thumbData','_rev','revision','etag','versions','davProps','owner','ownerId','hasContent','hasThumb','autoTags','quarantine']) delete r[key];
        db.items[r.id] = { ...existing, ...r, ownerId, parent, id:r.id, name:r.name, size, modified:r.modified||new Date().toISOString(), _rev: bumpRevision(ownerId) };
        const saved=db.items[r.id];
        if (!(existing && existing.trashed) && saved.trashed) { try{ invalidateDownloadJobsForIds(ownerId, e82Tree(saved.id, ownerId).ids); }catch(e){} }
        recordActivity(ownerId, existing ? 'update' : (saved.kind === 'folder' ? 'folder_create' : 'file_create'), {
          actor:'我', itemId:saved.id, name:saved.name, kind:saved.kind, size:Number(saved.size || 0),
          ...(existing ? { detail:{ updated:true } } : {}),
        });
        save();
        res.setHeader('ETag', itemEtag(db.items[r.id]));
        return send(res, existing ? 200 : 201, pub(db.items[r.id]));
      }
    }
    /* ── E61 批量文件操作（逐项回执、同名冲突三态） ─────── */
    if (p[0] === 'files' && p[1] === 'batch' && p.length === 2 && req.method === 'POST'){
      const r = JSON.parse(await body(req)) || {};
      const action = String(r.action || '');
      const allowed = ['move','trash','restore','star','unstar','rename','delete'];
      if (!allowed.includes(action)) return send(res, 400, { error:'bad batch action' });
      const rawIds = Array.isArray(r.ids) ? r.ids : [];
      if (rawIds.length > 200) return send(res, 400, { error:'too many items (max 200)' });
      const ids = [...new Set(rawIds.filter(validId))];
      if (!ids.length) return send(res, 400, { error:'bad ids' });
      const idSet = new Set(ids);
      let target = null;
      if (action === 'move'){
        target = String(r.parent || 'root');
        if (!parentIsValid(target, ownerId)) return send(res, 409, { error:'parent folder not found' });
      }
      const onConflict = ['rename','skip','overwrite'].includes(String(r.onConflict || '')) ? String(r.onConflict) : '';
      const names = (r.names && typeof r.names === 'object' && !Array.isArray(r.names)) ? r.names : {};
      const stemExt = name => { const i = name.lastIndexOf('.'); return i > 0 ? [name.slice(0,i), name.slice(i)] : [name, '']; };
      const originalSets = new Map();
      const takenFor = parent => {
        if (!originalSets.has(parent)){
          originalSets.set(parent, new Set(Object.values(db.items)
            .filter(it => it.parent === parent && !it.trashed && itemOwnedBy(it, ownerId) && !idSet.has(it.id))
            .map(it => String(it.name))));
        }
        return new Set(originalSets.get(parent));
      };
      const freeName = (baseName, taken) => {
        if (!taken.has(baseName)){ taken.add(baseName); return baseName; }
        const [b, e] = stemExt(baseName);
        let n = 2, cand = b + '（' + n + '）' + e;
        while (taken.has(cand)){ n++; cand = b + '（' + n + '）' + e; }
        taken.add(cand); return cand;
      };
      const plans = [], conflicts = [];
      for (const id of ids){
        const it = db.items[id];
        if (!it || !itemOwnedBy(it, ownerId)){ plans.push({ id, ok:false, error:'not found' }); continue; }
        if (action === 'move'){
          if (trashBlocked(it, ownerId)){ plans.push({ id, ok:false, error:'item is in trash' }); continue; }
          if (it.parent === target){ plans.push({ id, ok:true, unchanged:true }); continue; }
          if (target === id || (it.kind === 'folder' && isWithin(target, id))){ plans.push({ id, ok:false, error:'folder cycle' }); continue; }
          const taken = takenFor(target);
          if (taken.has(it.name)) conflicts.push({ id, name:it.name, existingName:it.name, parent:target, reason:'name-conflict' });
          plans.push({ id, ok:true, parent:target, taken });
        } else if (action === 'restore'){
          if (!it.trashed){ plans.push({ id, ok:true, unchanged:true }); continue; }
          const dest = parentIsValid(it.parent, ownerId) ? it.parent : 'root';
          if (it.kind === 'folder' && isWithin(dest, id)){ plans.push({ id, ok:false, error:'folder cycle' }); continue; }
          const taken = takenFor(dest);
          if (taken.has(it.name)) conflicts.push({ id, name:it.name, existingName:it.name, parent:dest, reason:'name-conflict' });
          plans.push({ id, ok:true, parent:dest, taken });
        } else if (action === 'rename'){
          if (trashBlocked(it, ownerId)){ plans.push({ id, ok:false, error:'item is in trash' }); continue; }
          const next = names[id];
          if (typeof next !== 'string' || !validName(next)){ plans.push({ id, ok:false, error:'bad name' }); continue; }
          const trimmed = next.trim();
          if (trimmed === it.name){ plans.push({ id, ok:true, unchanged:true }); continue; }
          const taken = takenFor(it.parent);
          if (taken.has(trimmed)) conflicts.push({ id, name:trimmed, from:it.name, existingName:trimmed, parent:it.parent, reason:'name-conflict' });
          plans.push({ id, ok:true, parent:it.parent, nextName:trimmed, taken });
        } else if (action === 'trash'){
          if (it.trashed){ plans.push({ id, ok:true, unchanged:true }); continue; }
          plans.push({ id, ok:true });
        } else if (action === 'delete'){
          if (!it.trashed){ plans.push({ id, ok:false, error:'not in trash' }); continue; }
          plans.push({ id, ok:true });
        } else if (action === 'star' || action === 'unstar'){
          plans.push({ id, ok:true, star:action === 'star' });
        }
      }
      if (conflicts.length && !onConflict) return send(res, 409, { error:'目标位置已有同名文件', code:'NAME_CONFLICT', conflicts });
      const results = [];
      let applied = 0, skipped = 0, failed = 0;
      const parentLabel = pid => pid === 'root' ? '我的文件' : ((db.items[pid] && itemOwnedBy(db.items[pid], ownerId)) ? db.items[pid].name : '文件夹');
      for (const plan of plans){
        if (!plan.ok){ failed++; results.push({ id:plan.id, status:'failed', error:plan.error }); continue; }
        const it = db.items[plan.id];
        if (!it){ failed++; results.push({ id:plan.id, status:'failed', error:'not found' }); continue; }
        if (plan.unchanged){ skipped++; results.push({ id:plan.id, status:'skipped', reason:'unchanged', item:pub(it) }); continue; }
        try{
          if (action === 'move' || action === 'restore' || action === 'rename'){
            const destParent = plan.parent !== undefined ? plan.parent : it.parent;
            const taken = plan.taken;
            const originalSet = originalSets.get(destParent) || new Set();
            let finalName = action === 'rename' ? plan.nextName : it.name;
            let replacedId = null;
            if (taken.has(finalName)){
              const existing = Object.values(db.items).find(x => !idSet.has(x.id) && x.id !== it.id && x.parent === destParent && !x.trashed && itemOwnedBy(x, ownerId) && String(x.name) === finalName) || null;
              if (onConflict === 'skip'){ skipped++; results.push({ id:it.id, status:'skipped', reason:'name-conflict', item:pub(it) }); continue; }
              if (onConflict === 'overwrite' && existing){
                existing.trashed = true; existing.trashedAt = new Date().toISOString(); existing._rev = bumpRevision(ownerId);
                try{ invalidateDownloadJobsForIds(ownerId, e82Tree(existing.id, ownerId).ids); }catch(e){}
                replacedId = existing.id;
                taken.delete(finalName); taken.add(finalName);
                recordActivity(ownerId, 'trash', { actor:'我', itemId:existing.id, name:existing.name, kind:existing.kind, size:Number(existing.size || 0), detail:{ replacedBy:it.id } });
              } else {
                finalName = freeName(finalName, taken);
              }
            } else {
              taken.add(finalName);
            }
            const fromParent = it.parent, fromName = it.name, wasTrashed = !!it.trashed;
            const upd = { _rev: bumpRevision(ownerId) };
            if (action === 'move') upd.parent = destParent;
            if (action === 'restore'){ upd.trashed = false; upd.trashedAt = null; if (destParent !== it.parent) upd.parent = destParent; }
            if (finalName !== it.name) upd.name = finalName;
            const updated = Object.assign({}, it, upd);
            db.items[it.id] = updated;
            const actBase = { actor:'我', itemId:it.id, name:updated.name, kind:updated.kind, size:Number(updated.size || 0) };
            if (action === 'move') recordActivity(ownerId, 'move', { ...actBase, detail:{ from:parentLabel(fromParent), to:parentLabel(destParent) } });
            else if (action === 'restore') recordActivity(ownerId, 'restore', actBase);
            else if (action === 'rename') recordActivity(ownerId, 'rename', { ...actBase, detail:{ from:fromName, to:updated.name } });
            if (wasTrashed && action !== 'restore') { /* move/rename only touch active items above */ }
            applied++;
            results.push({ id:it.id, status:'ok', item:pub(updated), replacedId:replacedId || undefined, renamedTo:updated.name !== fromName ? updated.name : undefined });
          } else if (action === 'trash'){
            it.trashed = true; it.trashedAt = new Date().toISOString(); it._rev = bumpRevision(ownerId);
            try{ invalidateDownloadJobsForIds(ownerId, e82Tree(it.id, ownerId).ids); }catch(e){}
            recordActivity(ownerId, 'trash', { actor:'我', itemId:it.id, name:it.name, kind:it.kind, size:Number(it.size || 0) });
            applied++; results.push({ id:it.id, status:'ok', item:pub(it) });
          } else if (action === 'delete'){
            recordActivity(ownerId, 'delete', { actor:'我', itemId:it.id, name:it.name, kind:it.kind, size:Number(it.size || 0) });
            deleteTree(it.id, new Set(), ownerId);
            applied++; results.push({ id:it.id, status:'ok', deleted:true });
          } else if (action === 'star' || action === 'unstar'){
            const nextStar = action === 'star';
            if (!!it.star === nextStar){ skipped++; results.push({ id:it.id, status:'skipped', reason:'unchanged', item:pub(it) }); continue; }
            it.star = nextStar; it._rev = bumpRevision(ownerId);
            recordActivity(ownerId, nextStar ? 'star' : 'unstar', { actor:'我', itemId:it.id, name:it.name, kind:it.kind, size:Number(it.size || 0), detail:{ on:nextStar } });
            applied++; results.push({ id:it.id, status:'ok', item:pub(it) });
          }
        }catch(err){
          failed++; results.push({ id:plan.id, status:'failed', error:String((err && err.message) || err) });
        }
      }
      if (applied) save();
      auditRecord({ actor:req._principal.username, method:'FILES_BATCH', path:'/files/batch', status:200, action, applied, skipped, failed, conflicts:conflicts.length });
      return send(res, 200, { ok:true, action, summary:{ requested:ids.length, applied, skipped, failed }, results, conflicts });
    }
    if (p[0] === 'files' && p[1]){
      if (!validId(p[1])) return send(res, 400, { error: 'bad id' });
      const id = p[1];
      const rawRec = db.items[id];
      const rec = itemOwnedBy(rawRec, ownerId) ? rawRec : null;
      if (p[2] === 'versions' && req.method === 'GET' && p.length === 3){
        if (!rec || trashBlocked(rec, ownerId) || rec.kind === 'folder') return send(res, 404, { error:'file not found' });
        const tr = trimVersions(id, rec); if (tr.removed) save();
        return send(res, 200, { id, enabled:VERSION_MAX > 0, versions:listVersions(id, rec), current:{ size:rec.size || 0, modified:rec.modified || '', name:rec.name, mime:rec.mime || mimeOf(rec.name), hasContent:!!rec.hasContent }, totalBytes:versionBytes(rec), policy:e62VersionPolicy(ownerId), globalMax:VERSION_MAX });
      }
      if (p[2] === 'versions' && p[3] === 'policy' && p.length === 4 && req.method === 'GET'){
        const pr = pruneOwnerVersions(ownerId); if (pr.removed) save();
        return send(res, 200, { policy:e62VersionPolicy(ownerId), globalMax:VERSION_MAX, pruned:pr, versionBytes:ownerItems(ownerId).reduce((n, it) => n + versionBytes(it), 0) });
      }
      if (p[2] === 'versions' && p[3] === 'policy' && p.length === 4 && req.method === 'POST'){
        const r = JSON.parse(await body(req)) || {};
        const mc = Number(r.maxCount), md = Number(r.maxDays);
        if ((r.maxCount !== undefined && (!Number.isFinite(mc) || mc < 0 || mc > 50)) || (r.maxDays !== undefined && (!Number.isFinite(md) || md < 0 || md > 3650))) return send(res, 400, { error:'bad version policy' });
        const scope = String(ownerId); if (!db.versionPolicy[scope] || typeof db.versionPolicy[scope] !== 'object') db.versionPolicy[scope] = {};
        db.versionPolicy[scope] = { maxCount: Number.isFinite(mc) ? Math.floor(mc) : 0, maxDays: Number.isFinite(md) ? Math.floor(md) : 0 };
        const pr = pruneOwnerVersions(ownerId);
        if (pr.removed){ recordActivity(ownerId, 'version_prune', { actor:'我', name:'历史版本', detail:{ removed:pr.removed, bytes:pr.bytes } }); }
        save();
        auditRecord({ actor:req._principal.username, method:'VERSION_POLICY', path:'/files/' + id + '/versions/policy', status:200, maxCount:db.versionPolicy[scope].maxCount, maxDays:db.versionPolicy[scope].maxDays, removed:pr.removed });
        return send(res, 200, { ok:true, policy:e62VersionPolicy(ownerId), globalMax:VERSION_MAX, pruned:pr, versionBytes:ownerItems(ownerId).reduce((n, it) => n + versionBytes(it), 0) });
      }
      if (p[2] === 'versions' && p[3] === 'prune' && p.length === 4 && req.method === 'POST'){
        const pr = pruneOwnerVersions(ownerId);
        if (pr.removed){ recordActivity(ownerId, 'version_prune', { actor:'我', name:'历史版本', detail:{ removed:pr.removed, bytes:pr.bytes } }); save(); }
        auditRecord({ actor:req._principal.username, method:'VERSION_PRUNE', path:'/files/' + id + '/versions/prune', status:200, removed:pr.removed, bytes:pr.bytes });
        return send(res, 200, { ok:true, pruned:pr, policy:e62VersionPolicy(ownerId), versionBytes:ownerItems(ownerId).reduce((n, it) => n + versionBytes(it), 0) });
      }
      if (p[2] === 'versions' && p[3] === 'diff' && p.length === 4 && req.method === 'GET'){
        if (!rec || trashBlocked(rec, ownerId) || rec.kind === 'folder') return send(res, 404, { error:'file not found' });
        /* E122：隔离文件预览与历史版本拦截 */
        if (rec.quarantine) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        const fromRef = String(u.searchParams.get('from') || 'current').slice(0, 80);
        const toRef = String(u.searchParams.get('to') || 'current').slice(0, 80);
        const readRef = ref => {
          if (ref === 'current'){ if (!rec.hasContent) return null; return { label:'当前版本', ...e62ReadLimited(path.join(BLOBS, safe(id)), 262144) }; }
          const v = Array.isArray(rec.versions) ? rec.versions.find(x => x.id === ref) : null; const vp = versionPath(id, ref);
          if (!v || !vp || !fs.existsSync(vp)) return null;
          return { label:'版本 ' + String(v.created || v.modified || '').slice(0, 16).replace('T', ' '), ...e62ReadLimited(vp, 262144) };
        };
        const A = readRef(fromRef), B = readRef(toRef);
        if (!A || !B) return send(res, 404, { error:'version not found' });
        if (A.binary || B.binary) return send(res, 415, { error:'仅文本文件支持版本对比' });
        const d = e62LineDiff(A.text, B.text);
        return send(res, 200, { ok:true, from:{ ref:fromRef, label:A.label, size:A.size, truncated:A.truncated }, to:{ ref:toRef, label:B.label, size:B.size, truncated:B.truncated }, ...d });
      }
      if (p[2] === 'versions' && p[3] && p[4] === 'content' && (req.method === 'GET' || req.method === 'HEAD')){
        if (!rec || trashBlocked(rec, ownerId) || rec.kind === 'folder') return send(res, 404, { error:'file not found' });
        /* E122：隔离文件预览与历史版本拦截 */
        if (rec.quarantine) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        const v = Array.isArray(rec.versions) ? rec.versions.find(x => x.id === p[3]) : null; const vp = versionPath(id, p[3]);
        if (!v || !vp || !fs.existsSync(vp)) return send(res, 404, { error:'version not found' });
        const st = fs.statSync(vp); const mime = v.mime || rec.mime || mimeOf(rec.name) || 'application/octet-stream';
        const h = { 'Content-Type': mime, 'Content-Length': st.size, 'Cache-Control':'private, no-cache', 'X-Content-Type-Options':'nosniff',
          'Content-Disposition': (u.searchParams.get('download') === '1' ? 'attachment' : 'inline') + "; filename*=UTF-8''" + encodeURIComponent(v.name || rec.name || 'version') };
        if (/html|svg|xml|javascript/i.test(mime)) h['Content-Security-Policy'] = 'sandbox';
        res.writeHead(200, h);
        if (req.method === 'HEAD') return res.end();
        const stream = fs.createReadStream(vp); stream.on('error', () => { try{ res.destroy(); }catch(e){} }); return stream.pipe(res);
      }
      if (p[2] === 'versions' && p[3] && p.length === 4 && req.method === 'PATCH'){
        if (!rec || trashBlocked(rec, ownerId) || !Array.isArray(rec.versions)) return send(res, 404, { error:'version not found' });
        const v = rec.versions.find(x => x.id === p[3]); if (!v) return send(res, 404, { error:'version not found' });
        let r; try{ r = JSON.parse((await body(req, 32 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        const changed = [];
        if (Object.prototype.hasOwnProperty.call(r, 'note')){
          v.note = String(r.note == null ? '' : r.note).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 200);
          changed.push('note');
        }
        if (Object.prototype.hasOwnProperty.call(r, 'tags')){
          if (!Array.isArray(r.tags)) return send(res, 400, { error:'版本标签需为数组', code:'VERSION_BAD_TAGS' });
          v.tags = cleanVersionTags(r.tags); changed.push('tags');
        }
        if (Object.prototype.hasOwnProperty.call(r, 'pinned')){
          v.pinned = r.pinned === true; changed.push('pinned');
        }
        if (!changed.length) return send(res, 400, { error:'没有可更新的版本字段' });
        rec._rev = bumpRevision(ownerId);
        recordActivity(ownerId, 'version_note', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:Number(rec.size || 0), detail:{ versionId:v.id, changed, note:v.note || '', pinned:!!v.pinned, tags:cleanVersionTags(v.tags) } });
        save();
        auditRecord({ actor:req._principal.username, method:'VERSION_META', path:'/files/' + id + '/versions/' + v.id, status:200, owner:ownerId, changed });
        return send(res, 200, { ok:true, version:{ ...v, note:v.note || '', tags:cleanVersionTags(v.tags), pinned:!!v.pinned }, versions:listVersions(id, rec) });
      }
      if (p[2] === 'versions' && p[3] === 'batch' && p.length === 4 && req.method === 'POST'){
        if (!rec || trashBlocked(rec, ownerId) || !Array.isArray(rec.versions)) return send(res, 404, { error:'file not found' });
        let r; try{ r = JSON.parse((await body(req, 32 * 1024)).toString('utf8')) || {}; }catch(e){ return send(res, e && e.code === 413 ? 413 : 400, { error:'请求格式无效' }); }
        const action = String(r.action || '');
        if (!['delete', 'tag', 'pin', 'unpin'].includes(action)) return send(res, 400, { error:'不支持的批量操作', code:'VERSION_BAD_ACTION' });
        const ids = Array.isArray(r.ids) ? [...new Set(r.ids.map(x => String(x || '')))].filter(Boolean).slice(0, 50) : [];
        if (!ids.length) return send(res, 400, { error:'请先选择版本', code:'VERSION_NO_IDS' });
        const selected = rec.versions.filter(v => v && ids.includes(v.id));
        if (!selected.length) return send(res, 404, { error:'version not found' });
        let removed = 0, bytes = 0, tags = null;
        if (action === 'delete'){
          for (const v of selected){
            const ix = rec.versions.findIndex(x => x && x.id === v.id);
            if (ix < 0) continue;
            const f = versionPath(id, v.id); if (f) try{ fs.unlinkSync(f); }catch(_){}
            rec.versions.splice(ix, 1); removed++; bytes += Number(v.size) || 0;
          }
          rec._rev = bumpRevision(ownerId);
          recordActivity(ownerId, 'version_batch', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:Number(rec.size || 0), detail:{ action, count:removed, bytes } });
          save();
          auditRecord({ actor:req._principal.username, method:'VERSION_BATCH', path:'/files/' + id + '/versions/batch', status:200, owner:ownerId, action, count:removed, bytes });
        } else if (action === 'tag'){
          if (!Array.isArray(r.tags)) return send(res, 400, { error:'版本标签需为数组', code:'VERSION_BAD_TAGS' });
          tags = cleanVersionTags(r.tags);
          for (const v of selected) v.tags = tags.slice();
          rec._rev = bumpRevision(ownerId);
          recordActivity(ownerId, 'version_batch', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:Number(rec.size || 0), detail:{ action, count:selected.length, tags } });
          save();
          auditRecord({ actor:req._principal.username, method:'VERSION_BATCH', path:'/files/' + id + '/versions/batch', status:200, owner:ownerId, action, count:selected.length });
        } else {
          for (const v of selected) v.pinned = action === 'pin';
          rec._rev = bumpRevision(ownerId);
          recordActivity(ownerId, 'version_batch', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:Number(rec.size || 0), detail:{ action, count:selected.length } });
          save();
          auditRecord({ actor:req._principal.username, method:'VERSION_BATCH', path:'/files/' + id + '/versions/batch', status:200, owner:ownerId, action, count:selected.length });
        }
        return send(res, 200, { ok:true, action, affected:removed || selected.length, removed, bytes, tags, versions:listVersions(id, rec) });
      }
      if (p[2] === 'versions' && p[3] && p[4] === 'restore' && req.method === 'POST'){
        if (!rec || rec.kind === 'folder') return send(res, 404, { error:'file not found' });
        if (rec.trashed || trashAncestorBlocked(rec, ownerId)) return send(res, 409, { error:'该项目在回收站中，先还原它', code:'IN_TRASH' });
        if (rec.quarantine) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        const source = versionPath(id, p[3]);
        const v = Array.isArray(rec.versions) ? rec.versions.find(x => x.id === p[3]) : null;
        if (!source || !v || !fs.existsSync(source)) return send(res, 404, { error:'version not found' });
        const newSize = fs.statSync(source).size;
        const oldSize = Number(rec.size || 0);
        const snapshotBytes = VERSION_MAX && rec.hasContent && fs.existsSync(path.join(BLOBS, id)) ? Number(rec.size || 0) : 0;
        if (used(id, ownerId) + newSize + snapshotBytes > quotaFor(ownerId)) return send(res, 413, { error:'quota exceeded' });
        const target = path.join(BLOBS, id), temp = target + '.restore.tmp';
        try{
          await fs.promises.copyFile(source, temp);
          if (snapshotBytes) await snapshotCurrent(id, rec);
          fs.renameSync(temp, target);
          dropThumbOnContentChange(id, rec);
          rec.size = newSize; rec.hasContent = true; rec.mime = v.mime || rec.mime || mimeOf(rec.name);
          rec.modified = new Date().toISOString(); rec._rev = bumpRevision(ownerId);
          recordActivity(ownerId, 'version_restore', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:newSize, detail:{ versionId:v.id, fromSize:oldSize } });
          save(); setImmediate(() => indexHash(id));
          return send(res, 200, { ok:true, item:pub(rec), restoredVersion:v.id, versions:listVersions(id, rec) });
        }catch(e){ try{ fs.unlinkSync(temp); }catch(e2){}; return send(res, 500, { error:'restore failed: ' + String(e.message || e) }); }
      }
      if (p[2] === 'versions' && p[3] && req.method === 'DELETE'){
        if (!rec || trashBlocked(rec, ownerId) || !Array.isArray(rec.versions)) return send(res, 404, { error:'version not found' });
        const ix = rec.versions.findIndex(x => x.id === p[3]);
        if (ix < 0) return send(res, 404, { error:'version not found' });
        const f = versionPath(id, p[3]); if (f) try{ fs.unlinkSync(f); }catch(e){}
        rec.versions.splice(ix, 1); rec._rev = bumpRevision(ownerId);
        recordActivity(ownerId, 'version_delete', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:Number(rec.size || 0), detail:{ versionId:p[3] } });
        save();
        return send(res, 200, { ok:true, versions:listVersions(id, rec) });
      }
      if (p[2] === 'content' && p.length === 3 && req.method === 'PUT'){
        if (!rec || rec.kind === 'folder') return send(res, 404, { error:'file not found' });
        if (trashBlocked(rec, ownerId)) return send(res, 409, { error:'该项目在回收站中，先还原它', code:'IN_TRASH' });
        if (rec.quarantine) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        if (!e64TextName(rec.name) && !/^text\//i.test(String(rec.mime || ''))) return send(res, 415, { error:'该文件不是可在线编辑的文本格式' });
        const ifMatch = req.headers['if-match'];
        if (ifMatch && !ifMatchForItem(ifMatch, rec)) return send(res, 409, { error:'文件已在其他设备修改', code:'EDIT_CONFLICT', current:pub(rec), etag:itemEtag(rec) });
        const raw = await body(req, E64_EDIT_MAX + 1);
        if (raw.length > E64_EDIT_MAX) return send(res, 413, { error:'document too large (max 2 MiB)' });
        if (raw.includes(0)) return send(res, 400, { error:'text contains NUL byte' });
        const out = Buffer.from(raw.toString('utf8').replace(/^\uFEFF/, ''), 'utf8');
        const oldSize = Number(rec.size || 0);
        const target = path.join(BLOBS, id);
        const oldHad = !!rec.hasContent && fs.existsSync(target);
        const snapshotBytes = VERSION_MAX && oldHad ? oldSize : 0;
        const projected = used(null, ownerId) - (oldHad ? oldSize : 0) + out.length + snapshotBytes;
        if (projected > quotaFor(ownerId)) return send(res, 413, { error:'quota exceeded' });
        const temp = target + '.e64.tmp';
        let snap = null;
        try{
          fs.writeFileSync(temp, out, { mode:0o600 });
          if (oldHad) snap = await snapshotCurrent(id, rec);
          fs.renameSync(temp, target); fsyncDirectorySync(path.dirname(target));
        }catch(e){ try{ fs.unlinkSync(temp); }catch(e2){}; throw e; }
        dropThumbOnContentChange(id, rec);
        rec.size = out.length; rec.hasContent = true;
        rec.mime = e64TextMime(rec.name) || rec.mime || 'text/plain; charset=utf-8';
        rec.modified = new Date().toISOString(); rec._rev = bumpRevision(ownerId);
        recordActivity(ownerId, 'edit', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:out.length, detail:{ previousSize:oldSize, versioned:!!snap } });
        save(); setImmediate(() => indexHash(id));
        res.setHeader('ETag', itemEtag(rec));
        return send(res, 200, { ok:true, item:pub(rec), etag:itemEtag(rec), version:snap ? { id:snap.id, size:snap.size, created:snap.created } : null, versions:listVersions(id, rec) });
      }
      if (p[2] === 'content' && (req.method === 'GET' || req.method === 'HEAD')){
        if (!rec || trashBlocked(rec, ownerId)) return send(res, 404, { error:'not found' });
        return serveBlob(req, res, id, u.searchParams.get('download') === '1');
      }
      if (p[2] === 'download' && (req.method === 'GET' || req.method === 'HEAD')){
        if (!rec || trashBlocked(rec, ownerId)) return send(res, 404, { error: 'not found' });
        if (rec.kind !== 'folder') return serveBlob(req, res, id, true);
        if (treeHasQuarantine(id, ownerId)) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        if (req.method === 'HEAD'){ res.writeHead(200, { 'Content-Type': 'application/zip' }); return res.end(); }
        const entries = [];
        const budget = { total: 0 };
        entries.push({ name: zipName(rec.name), isDir: true, mtime: new Date(rec.modified || Date.now()) });
        collectTree(id, zipName(rec.name) + '/', entries, budget, ownerId);
        if (budget.total > ZIP_LIMIT) return send(res, 413, { error: '内容过大，请分批下载' });
        res.writeHead(200, {
          'Content-Type': 'application/zip',
          'Content-Disposition': "attachment; filename*=UTF-8''" + encodeURIComponent(zipName(rec.name) + '.zip'),
          'X-Content-Type-Options': 'nosniff',
        });
        await zipWrite(res, entries);
        return;
      }
      if (p[2] === 'thumb' && req.method === 'GET'){
        if (!rec || trashBlocked(rec, ownerId) || rec.quarantine) return send(res, 404, { error:'not found' });
        const f = path.join(BLOBS, id + '.thumb');
        if (!fs.existsSync(f)) return send(res, 404, { error: 'no thumb' });
        res.writeHead(200, {
          'Content-Type': 'image/jpeg',
          'Content-Length': fs.statSync(f).size,
          'Cache-Control': 'private, max-age=31536000, immutable',
          'X-Content-Type-Options': 'nosniff',
        });
        const thumbStream=fs.createReadStream(f);
        thumbStream.once('error',()=>{try{res.destroy();}catch(e2){}});
        return thumbStream.pipe(res);
      }
      if (p[2] === 'thumb' && req.method === 'PUT'){
        if (!rec || !itemOwnedBy(rec, ownerId)) return send(res, 404, { error: 'not found' });
        if (trashBlocked(rec, ownerId)) return send(res, 409, { error:'该项目在回收站中，先还原它', code:'IN_TRASH' });
        /* E123：隔离文件禁止继续写入缩略图（不得改写 hasThumb/_rev 或落盘 .thumb） */
        if (rec.quarantine) return send(res, 409, { error:'文件已被隔离，请从备份恢复后再使用', code:'FILE_QUARANTINED' });
        const buf = await body(req, 1024 * 1024);
        if (!buf.length) return send(res, 400, { error: 'empty thumb' });
        const f = path.join(BLOBS, id + '.thumb');
        fs.writeFileSync(f + '.tmp', buf);
        fs.renameSync(f + '.tmp', f);
        if (db.items[id]){ db.items[id]._rev = bumpRevision(ownerId); save(); }
        return send(res, 204);
      }
      if (p[2] === 'zip' && req.method === 'GET'){
        const f = path.join(BLOBS, id);
        if (!rec || trashBlocked(rec, ownerId) || rec.quarantine || rec.kind === 'folder' || !fs.existsSync(f)) return send(res, 404, { error: 'not found' });
        let entries;
        try{ entries = zipList(f); }catch(e){ return send(res, e.code === 400 ? 400 : 500, { error: String(e.message || e) }); }
        if (!p[3]){
          return send(res, 200, { name: rec.name, entries: entries.map((e, i) =>
            ({ i, name: e.name, size: e.isDir ? 0 : e.usize, isDir: e.isDir, method: e.method, unsupported: !!e.unsupported })) });
        }
        const ent = entries[+p[3]];
        if (!ent || ent.isDir) return send(res, 404, { error: 'not found' });
        if (ent.unsupported) return send(res, 415, { error: '不支持的压缩方式' });
        const h = {
          'Content-Type': mimeOf(ent.name),
          'X-Content-Type-Options': 'nosniff',
          'Content-Disposition': (u.searchParams.get('download') === '1' ? 'attachment' : 'inline') +
            "; filename*=UTF-8''" + encodeURIComponent(ent.name.split('/').pop() || 'entry'),
        };
        if (/html|svg|xml|javascript/i.test(h['Content-Type'])) h['Content-Security-Policy'] = 'sandbox';
        res.writeHead(200, h);
        const stream = zipEntryStream(f, ent);
        stream.on('error', () => { try{ res.destroy(); }catch(e){} });
        return stream.pipe(res);
      }
      if (p[2] === 'uploads' && req.method === 'POST'){
        if (!rec || rec.kind === 'folder') return send(res, 404, { error: 'upload target not found' });
        if (trashBlocked(rec, ownerId)) return send(res, 409, { error: '该项目在回收站中，先还原它', code: 'IN_TRASH' });
        if (rec.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
        const r = JSON.parse(await body(req)) || {};
        const size = Number(r.size), parts = Number(r.parts);
        const now = Date.now();
        const mime = String(r.mime || '').slice(0, 128);
        const fingerprint = String(r.fingerprint || '').slice(0, 200);
        let partSize = 0;
        if (r.partSize !== undefined && r.partSize !== null){
          partSize = Number(r.partSize);
          if (!Number.isInteger(partSize) || partSize < 64 * 1024 || partSize > 64 * 1024 * 1024) return send(res, 400, { error: 'invalid partSize' });
        }
        const expectedTag=String(req.headers['if-match'] || '').trim();
        if (expectedTag && !ifMatchForItem(expectedTag, rec)) return send(res,409,{error:'上传开始前文件已被其他设备修改',code:'UPLOAD_CONFLICT',current:pub(rec)});
        const sameCurrent = !!(fingerprint && /^[0-9a-f]{64}$/i.test(fingerprint) && hashLookup(ownerId, fingerprint) === id);
        const snapshotBytes = VERSION_MAX && rec.hasContent && !sameCurrent && fs.existsSync(path.join(BLOBS, id)) ? Number(rec.size || 0) : 0;
        const reservedBytes = size + snapshotBytes;
        const reservedOther = reservedBytesFor(ownerId, id);
        if (!Number.isSafeInteger(size) || size < 0 || size > MAX_FILE || used(id, ownerId) + reservedBytes + reservedOther > quotaFor(ownerId) ||
            !Number.isInteger(parts) || parts < 1 || parts > 10000) return send(res, 413, { error: 'invalid upload size or quota exceeded' });
        if (partSize && parts !== Math.max(1, Math.ceil(size / partSize))) return send(res, 400, { error: 'part count does not match partSize' });
        let meta = getUploadMeta(id, ownerId);
        const resumable = !!meta && !meta.completed && meta.size === size && meta.parts === parts && (meta.mime || '') === mime && (meta.fingerprint || '') === fingerprint && Number(meta.baseRev || 0) === Number(rec._rev || 0) && Number(meta.partSize || 0) === partSize;
        if (!resumable){
          // 新会话才清理旧分片；相同声明的重试会保留已落盘分片，可跨进程重启续传。
          for (const n of fs.readdirSync(TMP)) if (n.startsWith(id + '.part.')) { try{ fs.unlinkSync(path.join(TMP, n)); }catch(e){} }
          meta = { ownerId, size, parts, mime, fingerprint, partSize, baseRev:Number(rec._rev || 0), reservedBytes, created:now, touched:now };
        }else{ meta.touched = now; meta.reservedBytes = reservedBytes; }
        if (!meta.partHashes || typeof meta.partHashes !== 'object') meta.partHashes = {};
        uploads.set(id, meta);
        saveUploadMeta(id, meta);
        const received = [];
        for (let i = 0; i < parts; i++){
          const part = path.join(TMP, `${id}.part.${i}`);
          const expected = meta.partHashes[String(i)];
          const expSize = uploadPartExpected(meta, i);
          const sizeOk = expSize < 0 || (fs.existsSync(part) && fs.statSync(part).size === expSize);
          if (fs.existsSync(part) && expected && sizeOk && await hashFile(part) === expected) received.push(i);
          else if (fs.existsSync(part)){ try{ fs.unlinkSync(part); }catch(e){}; delete meta.partHashes[String(i)]; }
        }
        saveUploadMeta(id, meta);
        return send(res, resumable ? 200 : 201, { uploadId:id, received, resumed:resumable });
      }
      if (!p[2] && req.method === 'PATCH'){
        if (!rec) return send(res, 404, { error: 'not found' });
        if (trashAncestorBlocked(rec, ownerId)) return send(res, 409, { error:'父文件夹在回收站中，先还原它', code:'IN_TRASH' });
        const upd = JSON.parse(await body(req));
        if (!upd || typeof upd !== 'object' || Array.isArray(upd)) return send(res, 400, { error: 'bad update' });
        const recKind = effectiveKindOf(rec);
        if (upd.kind !== undefined && upd.kind !== rec.kind && upd.kind !== recKind) return send(res, 409, { error: 'item kind is immutable' });
        if (upd.kind !== undefined) upd.kind = recKind;
        if (upd.tags !== undefined){
          if (!Array.isArray(upd.tags) || upd.tags.length > 20) return send(res, 400, { error:'bad tags' });
          const clean = []; for (const t of upd.tags){ const n = e62NormTag(t); if (n && !clean.includes(n)) clean.push(n); }
          upd.tags = clean; upd.tag = clean[0] || '';
        } else if (upd.tag !== undefined){
          const n = e62NormTag(upd.tag); upd.tag = n; upd.tags = n ? [n] : [];
        }
        if (upd.name !== undefined && !validName(upd.name)) return send(res, 400, { error: 'bad name' });
        if (upd.parent !== undefined){
          if (!parentIsValid(upd.parent, ownerId)) return send(res, 409, { error: 'parent folder not found' });
          if (upd.parent === id || (rec.kind === 'folder' && isWithin(upd.parent, id))) return send(res, 409, { error: 'folder cycle' });
        }
        if (upd.size !== undefined){
          const size = Number(upd.size);
          if (!Number.isFinite(size) || size < 0 || size > MAX_FILE) return send(res, 413, { error: 'quota exceeded' });
          if (rec.kind === 'folder' && size !== 0) return send(res, 400, { error: 'folder size must be zero' });
          // E99：已有内容或被隔离的文件 size 由上传/编辑/恢复/诊断流程维护，不接受客户端元数据同步改写（含改为 0 绕过配额）。
          const sizeFrozen = rec.kind !== 'folder' && (!!rec.hasContent || !!rec.quarantine);
          if (!sizeFrozen && used(id, ownerId) + size > quotaFor(ownerId)) return send(res, 413, { error: 'quota exceeded' });
          upd.size = sizeFrozen ? Number(rec.size || 0) : size;
        }
        // Internal/security fields and content ownership cannot be overwritten by metadata sync.
        const wasTrashed = !!rec.trashed;
        for (const key of ['thumbData','_rev','id','revision','etag','versions','davProps','owner','ownerId','hasContent','mime','trashedAt','quarantine','hasThumb','autoTags']) delete upd[key];
        if (upd.trashed !== undefined && typeof upd.trashed !== 'boolean') return send(res, 400, { error:'trashed must be boolean' });
        if (upd.trashed === true && !wasTrashed) upd.trashedAt = new Date().toISOString();
        if (upd.trashed === false) upd.trashedAt = null;
        if (!ifMatchForItem(req.headers['if-match'], rec)){
          let copy;
          try{ copy=conflictCopyOf(rec, upd); }catch(e){ return send(res,e.code===413?413:500,{error:String(e.message||e),code:e.code===413?'SYNC_CONFLICT_QUOTA':'SYNC_CONFLICT_COPY_FAILED',current:pub(rec)}); }
          save();
          auditRecord({ actor:req._principal.username, method:'SYNC_CONFLICT', path:'/files/'+id, status:409, conflictId:copy.id });
          return send(res,409,{ error:'检测到其他设备已修改此文件，已保留为冲突副本', code:'SYNC_CONFLICT', current:pub(rec), conflictCopy:pub(copy) });
        }
        const updated = { ...rec, ...upd, id, _rev: bumpRevision(ownerId) };
        db.items[id] = updated;
        if (!wasTrashed && upd.trashed === true) { try{ invalidateDownloadJobsForIds(ownerId, e82Tree(id, ownerId).ids); }catch(e){} }
        const actor = '我';
        const parentLabel = pid => pid === 'root' ? '我的文件' : ((db.items[pid] && itemOwnedBy(db.items[pid], ownerId)) ? db.items[pid].name : '文件夹');
        const actBase = { actor, itemId:id, name:updated.name, kind:updated.kind, size:Number(updated.size || 0) };
        let logged = 0;
        if (!wasTrashed && upd.trashed === true){ recordActivity(ownerId, 'trash', actBase); logged++; }
        else if (wasTrashed && upd.trashed === false){ recordActivity(ownerId, 'restore', actBase); logged++; }
        if (upd.name !== undefined && upd.name !== rec.name){
          recordActivity(ownerId, 'rename', { ...actBase, detail:{ from:rec.name, to:updated.name } });
          logged++;
        }
        if (upd.parent !== undefined && upd.parent !== rec.parent){
          recordActivity(ownerId, 'move', { ...actBase, detail:{ from:parentLabel(rec.parent), to:parentLabel(updated.parent) } });
          logged++;
        }
        if (upd.star !== undefined && !!upd.star !== !!rec.star){
          recordActivity(ownerId, upd.star ? 'star' : 'unstar', { ...actBase, detail:{ on:!!upd.star } });
          logged++;
        }
        const oldTags = e62ManualTags(rec), newTags = e62ManualTags(updated);
        if (upd.tags !== undefined && (oldTags.length !== newTags.length || newTags.some((t, i) => t !== oldTags[i]))){
          recordActivity(ownerId, 'tag', { ...actBase, detail:{ tag:newTags.join('、').slice(0,120), tags:newTags.join('、').slice(0,120) } });
          logged++;
        }
        if (!logged && upd.name === undefined && upd.parent === undefined && upd.star === undefined && upd.tag === undefined && upd.tags === undefined && upd.trashed === undefined && upd.size !== undefined && Number(upd.size) !== Number(rec.size || 0)){
          recordActivity(ownerId, 'update', actBase);
        }
        save();
        res.setHeader('ETag', itemEtag(db.items[id]));
        return send(res, 200, pub(db.items[id]));
      }
      if (!p[2] && req.method === 'DELETE'){
        if (!rec) return send(res, 204);
        recordActivity(ownerId, 'delete', { actor:'我', itemId:id, name:rec.name, kind:rec.kind, size:Number(rec.size || 0) });
        deleteTree(id);
        save();
        return send(res, 204);
      }
    }
    /* 秒传 / 去重：同内容命中则硬链接，免重复上传 */
    if (p[0] === 'uploads' && p[1] === 'check' && req.method === 'POST'){
      const r = JSON.parse(await body(req)) || {};
      const sha = String(r.sha256 || '').toLowerCase();
      const target = String(r.targetId || '');
      if (!/^[0-9a-f]{64}$/.test(sha) || !validId(target)) return send(res, 400, { error: 'bad request' });
      if (!itemOwnedBy(db.items[target], ownerId) || db.items[target].kind === 'folder') return send(res, 404, { error: 'target item not found' });
      if (trashBlocked(db.items[target], ownerId)) return send(res, 409, { error: '该项目在回收站中，先还原它', code: 'IN_TRASH' });
      if (db.items[target].quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
      const expectedTag = String(req.headers['if-match'] || '').trim();
      if (expectedTag && !ifMatchForItem(expectedTag, db.items[target])) return send(res, 409, { error: '秒传前文件已被其他设备修改', code: 'UPLOAD_CONFLICT', current: pub(db.items[target]) });
      const src = hashLookup(ownerId, sha);
      const srcFile = src ? path.join(BLOBS, safe(src)) : null;
      if (!src || !fs.existsSync(srcFile)){
        if (src) delete db.hashIndex[hashKey(ownerId, sha)];
        return send(res, 200, { deduped: false });
      }
      const st = fs.statSync(srcFile);
      const wantSize = Number(r.size);
      if (Number.isFinite(wantSize) && wantSize >= 0 && st.size !== wantSize) return send(res, 200, { deduped: false, sizeMismatch: true });
      if (target === src) return send(res, 200, { deduped: false });
      if (st.size > MAX_FILE || used(target, ownerId) + st.size + (VERSION_MAX && db.items[target].hasContent ? Number(db.items[target].size || 0) : 0) > quotaFor(ownerId)) return send(res, 413, { error: 'quota exceeded' });
      const dst = path.join(BLOBS, target);
      const tmp = dst + '.dedup.tmp';
      try{ await snapshotCurrent(target, db.items[target]); }catch(e){ return send(res, 500, { error:'cannot preserve previous version: ' + String(e.message || e) }); }
      try{ fs.unlinkSync(tmp); }catch(e){}
      try{ fs.linkSync(srcFile, tmp); }catch (e) { fs.copyFileSync(srcFile, tmp); }
      fs.renameSync(tmp, dst);
      dropThumbOnContentChange(target, db.items[target]);
      db.items[target].hasContent = true;
      db.items[target].size = st.size;
      db.items[target].modified = new Date().toISOString();
      db.items[target]._rev = bumpRevision(ownerId);
      db.hashIndex[hashKey(ownerId, sha)] = target; // 哈希命中仅限当前个人空间
      save();
      res.setHeader('ETag', itemEtag(db.items[target]));
      return send(res, 200, { deduped: true, from: src, size: st.size, revision: db.items[target]._rev, etag: itemEtag(db.items[target]) });
    }
    if (p[0] === 'uploads' && p[1]){
      if (!validId(p[1])) return send(res, 400, { error: 'bad upload id' });
      const id = p[1];
      if (p[0] === 'uploads' && p[1] && !p[2] && req.method === 'DELETE'){
        const meta = getUploadMeta(id, ownerId);
        if (!meta) return send(res, 404, { error: 'upload session not found' });
        const parts=Number(meta.parts||0);
        for(let i=0;i<parts;i++){ try{ fs.unlinkSync(path.join(TMP,`${id}.part.${i}`)); }catch(e){} }
        try{ fs.unlinkSync(path.join(TMP,id+'.upload.json')); }catch(e){}
        uploads.delete(id);
        return send(res, 204);
      }
      if (p[2] === 'parts' && req.method === 'PUT'){
        const n = Number(p[3]);
        const targetRec = db.items[id];
        if (targetRec && itemOwnedBy(targetRec, ownerId) && trashBlocked(targetRec, ownerId)) return send(res, 409, { error: '该项目在回收站中，先还原它', code: 'IN_TRASH' });
        if (targetRec && itemOwnedBy(targetRec, ownerId) && targetRec.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
        const pre = getUploadMeta(id, ownerId);
        if (!pre) return send(res, 410, { error: 'upload session expired; restart upload', code:'UPLOAD_SESSION_EXPIRED' });
        if (pre.completed) return send(res, 409, { error: '该上传已完成，请重新发起上传', code: 'UPLOAD_COMPLETED' });
        if (!Number.isInteger(n) || n < 0 || n >= pre.parts) return send(res, 400, { error: 'part index out of range' });
        const buf = await body(req, 64 * 1024 * 1024);
        // E78：分片 PUT 不持有 db.json 写锁以便真正并行；读完请求体后重新读取清单，
        // 再同步写入哈希与 manifest，避免并发分片各自用旧 meta 覆盖对方的 partHashes。
        const meta = getUploadMeta(id, ownerId);
        if (!meta) return send(res, 410, { error: 'upload session expired; restart upload', code:'UPLOAD_SESSION_EXPIRED' });
        if (meta.completed) return send(res, 409, { error: '该上传已完成，请重新发起上传', code: 'UPLOAD_COMPLETED' });
        if (n >= meta.parts) return send(res, 400, { error: 'part index out of range' });
        if (buf.length > meta.size) return send(res, 413, { error: 'part too large' });
        const expSize = uploadPartExpected(meta, n);
        if (expSize >= 0 && buf.length !== expSize) return send(res, 400, { error: 'part size mismatch', code: 'PART_SIZE_MISMATCH' });
        const f = path.join(TMP, `${id}.part.${n}`);
        // 分片先做唯一临时文件写入与 fsync，再原子替换；随后才把哈希写入 manifest。
        atomicWriteFileSync(f, buf, 0o600);
        if (!meta.partHashes || typeof meta.partHashes !== 'object') meta.partHashes = {};
        meta.partHashes[String(n)] = crypto.createHash('sha256').update(buf).digest('hex');
        meta.touched = Date.now();
        saveUploadMeta(id, meta);
        return send(res, 204);
      }
      if (p[2] === 'complete' && req.method === 'POST'){
        const rawTarget = db.items[id];
        const rec = itemOwnedBy(rawTarget, ownerId) ? rawTarget : null;
        if (!rec || rec.kind === 'folder') return send(res, 404, { error: 'upload target not found' });
        if (trashBlocked(rec, ownerId)) return send(res, 409, { error: '该项目在回收站中，先还原它', code: 'IN_TRASH' });
        if (rec.quarantine) return send(res, 409, { error: '文件已被隔离，请从备份恢复后再使用', code: 'FILE_QUARANTINED' });
        const meta = getUploadMeta(id, ownerId);
        if (meta && meta.completed){
          if (Number(meta.committedRevision || 0) === Number(rec._rev || 0) && rec.hasContent && fs.existsSync(path.join(BLOBS,id))){
            res.setHeader('ETag', itemEtag(rec));
            return send(res,200,{ok:true,size:Number(meta.committedSize != null ? meta.committedSize : rec.size || 0),revision:rec._rev,etag:itemEtag(rec),recovered:true});
          }
          return send(res,409,{error:'上传完成后文件又被修改，请刷新后重试',code:'UPLOAD_CONFLICT',current:pub(rec)});
        }
        if (!meta) return send(res,410,{error:'upload session expired; restart upload',code:'UPLOAD_SESSION_EXPIRED'});
        if (meta.baseRev !== undefined && Number(meta.baseRev) !== Number(rec._rev || 0)) return send(res,409,{error:'上传期间文件已被其他设备修改，请重新发起上传',code:'UPLOAD_CONFLICT',current:pub(rec)});
        const merged = await mergeParts(id, meta, ownerId);
        setImmediate(() => indexHash(id));        // 后台建哈希索引，供后续秒传
        const liveItem = db.items[id] || rec;
        recordActivity(ownerId, 'upload', { actor:'我', itemId:id, name:liveItem.name, kind:liveItem.kind, size:merged });
        save();
        return send(res, 200, { ok: true, size: merged, revision:rec._rev, etag:itemEtag(rec) });
      }
    }
    send(res, 404, { error: 'not found' });
  }catch (e){
    send(res, ([400,410,413].includes(e.code) ? e.code : 500), { error: String(e.message || e) });
  }
}
function requestNeedsDbLock(req){
  const method=String(req.method||'').toUpperCase();
  if(!['POST','PUT','PATCH','DELETE','MKCOL','MOVE','COPY','PROPPATCH','LOCK','UNLOCK'].includes(method))return false;
  const pathname=String(req.url||'').split('?')[0];
  // ZIP preparation and download queue persist their own manifests; they do not mutate db.json.
  if(/^\/zip(?:\/|$)/.test(pathname)||/^\/downloads(?:\/|$)/.test(pathname)||/^\/mcp(?:\/|$)/.test(pathname))return false;
  // E78：分片 PUT 只写 TMP 分片与上传清单；不持 db 写锁，允许多个分片真正并行接收。
  if(method==='PUT' && /^\/uploads\/[^/]+\/parts\/[^/]+\/?$/.test(pathname))return false;
  return true;
}
const server=http.createServer(async (req,res)=>{
  try{
    if(databaseRecoveryRequired){res.setHeader('Retry-After','5');return send(res,503,{error:'数据提交需要恢复，请重启服务后自动修复',code:'DB_RECOVERY_REQUIRED'});}
    if(requestNeedsDbLock(req)){
      await withDbWriteLock(()=>handleRequest(req,res));
    }else{
      refreshDbFromDisk(false);
      await handleRequest(req,res);
    }
  }catch(e){
    if(!res.headersSent){
      if(e.code==='DB_LOCK_TIMEOUT'){res.setHeader('Retry-After','1');send(res,503,{error:e.message,code:'DB_BUSY'});}
      else send(res,500,{error:'数据状态读取或事务失败：'+String(e.message||e)});
    }else{try{res.destroy(e);}catch(e2){}}
  }
}).listen(PORT, CFG.host, () => {
  serverStarted=true;
  const url = `http://${CFG.host === '0.0.0.0' ? 'localhost' : CFG.host}:${PORT}`;
  console.log('┌──────────────────────────────────────────────┐');
  console.log('│  云枢 · 网盘后端已启动                        │');
  console.log('├──────────────────────────────────────────────┤');
  console.log(`│  页面地址：${url}/  （浏览器直接打开即可用）`);
  console.log(`│  访问令牌：${TOKEN}`);
  console.log(`│  配置文件：${CONFIG_FILE}`);
  console.log(`│  数据目录：${DIR}`);
  console.log('└──────────────────────────────────────────────┘');
  if (CFG.injectToken) console.log('提示：托管页面会自动带令牌（开箱即用）。公开部署请在 config.json 设 "injectToken": false 并自行加 HTTPS / 反代鉴权。');
}).on('error', err => {
  if (err.code === 'EADDRINUSE'){
    console.error('× 端口 ' + PORT + ' 被占用。请关闭占用该端口的程序，或在 config.json 里改 port 后重启。');
    process.exit(1);
  }
  throw err;
});
