// Servidor de la edición web. Tauri sigue comunicándose directamente con su motor local.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { homedir } = require('node:os');
const { pipeline } = require('node:stream/promises');
const { createAccounts, sessionCookie, WebError } = require('./web-accounts.cjs');
const { engineCommand, requestEngine } = require('./engine.cjs');

const SOURCE = path.resolve(__dirname, '../..');
const DIST = path.resolve(__dirname, '../dist');
const EDITOR_ACTIONS = new Set(['workspace', 'project', 'read', 'save', 'history', 'create_project',
  'create_node', 'create_character', 'character_appearances', 'review_overview']);
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.ico': 'image/x-icon', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json',
  '.json': 'application/json', '.webp': 'image/webp' };

function json(res, status, body) {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(body));
}

async function bodyOf(req, limit) {
  if ((req.headers['content-type'] || '').split(';')[0].trim() !== 'application/json') {
    throw new WebError(415, 'Se requiere contenido JSON.');
  }
  if (Number(req.headers['content-length']) > limit) throw new WebError(413, 'Petición demasiado grande.');
  const chunks = [];
  let length = 0;
  for await (const chunk of req) {
    length += chunk.length;
    if (length > limit) throw new WebError(413, 'Petición demasiado grande.');
    chunks.push(chunk);
  }
  try {
    const body = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (body && typeof body === 'object' && !Array.isArray(body)) return body;
  } catch (err) {
    if (!(err instanceof SyntaxError)) throw err;
  }
  throw new WebError(400, 'No se pudo leer la petición.');
}

function engineEnv(root) {
  const env = {
    MORGENSTERN_ROOT: root, HOME: root, USERPROFILE: root,
    PYTHON_DOTENV_DISABLED: '1', PYTHONNOUSERSITE: '1',
    LLM_PROVIDER: 'mock', EMBEDDING_PROVIDER: 'mock',
    GIT_TERMINAL_PROMPT: '0',
  };
  for (const key of ['PATH', 'SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'LANG', 'LC_ALL', 'LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH']) {
    if (process.env[key]) env[key] = process.env[key];
  }
  return env;
}

function loopbackHttp(url) {
  return url.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname);
}

function validOrigin(configured) {
  const url = new URL(configured);
  if (url.origin !== configured || (url.protocol !== 'https:' && !loopbackHttp(url))) {
    throw Error('MORGENSTERN_WEB_ORIGIN requiere un origen HTTPS o HTTP en localhost.');
  }
  return url;
}

async function staticFile(req, res, pathname, dist) {
  if (req.method !== 'GET' && req.method !== 'HEAD') throw new WebError(405, 'Método no permitido.');
  let parts;
  try { parts = decodeURIComponent(pathname).split('/').filter(Boolean); }
  catch { throw new WebError(400, 'Ruta inválida.'); }
  if (parts.some(part => part.startsWith('.') || /[\\:\0]/.test(part))) {
    throw new WebError(404, 'Recurso no encontrado.');
  }
  if (!parts.length) parts.push('index.html');
  const file = path.join(dist, ...parts);
  const type = TYPES[path.extname(file)];
  if (!type) throw new WebError(404, 'Recurso no encontrado.');
  let info;
  try { info = await fs.promises.stat(file); }
  catch (err) { if (err.code !== 'ENOENT' && err.code !== 'ENOTDIR') throw err; }
  if (!info?.isFile()) throw new WebError(404, 'Recurso no encontrado.');
  res.writeHead(200, { 'Content-Type': type, 'Content-Length': info.size,
    'Cache-Control': parts[0] === 'assets' ? 'public, max-age=31536000, immutable' : 'no-cache' });
  if (req.method === 'HEAD') res.end();
  else await pipeline(fs.createReadStream(file), res);
}

async function sendEpub(res, root, project, report) {
  const epub = report?.epub;
  if (!report?.ok || !epub?.ok || epub.skipped !== false || typeof epub.ruta !== 'string') {
    throw new WebError(422, 'No se pudo preparar una edición nueva. Comprueba que haya capítulos guardados.');
  }
  const dist = path.join(root, 'proyectos', project, 'distribucion');
  const parts = path.relative(dist, epub.ruta).split(path.sep);
  const fileName = project + '.epub';
  if (parts.length !== 3 || !/^entrega_\d{8}_\d{6}_\d{6}$/.test(parts[0]) ||
      parts[1] !== 'epub' || parts[2] !== fileName) {
    throw new Error('Destino EPUB inesperado');
  }
  const file = path.join(dist, ...parts);
  if (await fs.promises.realpath(file) !== file) throw new Error('Destino EPUB inválido');
  const handle = await fs.promises.open(file, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
  try {
    const stat = await handle.stat();
    if (!stat.isFile() || !stat.size) throw new Error('Edición EPUB vacía');
    res.writeHead(200, { 'Content-Type': 'application/epub+zip', 'Content-Length': stat.size,
      'Content-Disposition': `attachment; filename="${fileName}"`, 'Cache-Control': 'private, no-store' });
    await pipeline(handle.createReadStream(), res);
  } finally {
    await handle.close();
  }
}

function createWebServer({ dataDir, origin, invitation, dist = DIST, python, chat, local = false,
  runEngine = requestEngine } = {}) {
  const publicOrigin = origin ? validOrigin(origin) : null;
  if (local && publicOrigin && !loopbackHttp(publicOrigin)) {
    throw Error('El arranque personal requiere HTTP en localhost.');
  }
  if (!dataDir || !path.isAbsolute(dataDir)) throw Error('Define MORGENSTERN_WEB_DATA con una ruta absoluta.');
  const src = fs.realpathSync(SOURCE);
  const isRepoPath = dir => dir === src || dir.startsWith(src + path.sep);
  if (isRepoPath(path.resolve(dataDir))) throw Error('Guarda los datos de cuentas fuera del repositorio.');
  fs.mkdirSync(dataDir, { recursive: true, mode: 0o700 });
  const storage = fs.realpathSync(dataDir);
  if (isRepoPath(storage)) throw Error('Guarda los datos de cuentas fuera del repositorio.');
  const chatEnabled = Boolean(chat?.key && Number.isSafeInteger(chat.global) && chat.global > 0 &&
    Number.isSafeInteger(chat.perAccount) && chat.perAccount > 0);
  const accounts = createAccounts(storage, invitation, local);
  const command = engineCommand({ packaged: false, sourceRoot: SOURCE, python });
  const counts = new Map();
  let running = 0;

  async function editor(id, body, download) {
    const isChat = body.action === 'chat';
    const isReview = body.action === 'review' || body.action === 'review_status';
    if (!download && !((isChat || isReview) && chatEnabled) && !EDITOR_ACTIONS.has(body.action)) {
      throw new WebError(403, 'Esta función está disponible en escritorio.');
    }
    if (isChat && (typeof body.message !== 'string' || !body.message.trim() ||
        Buffer.byteLength(body.message) > 4000 || typeof (body.context ?? '') !== 'string' ||
        Buffer.byteLength(body.context ?? '') > 64_000)) {
      throw new WebError(400, 'Acorta el mensaje o la selección y vuelve a intentarlo.');
    }
    for (const key of ['title', 'project']) {
      if (typeof body[key] === 'string' && body[key].length > 140) throw new WebError(400, 'Nombre demasiado largo.');
    }
    const count = counts.get(id) || 0;
    if (count >= 3 || running >= 8) throw new WebError(429, 'El estudio está ocupado. Inténtalo en un momento.');
    counts.set(id, count + 1);
    running++;
    const root = path.join(storage, 'workspaces', id);
    try {
      await fs.promises.mkdir(root, { recursive: true, mode: 0o700 });
      // El propio motor bloquea creación, edición y comprobación de revisión entre procesos.
      const env = engineEnv(root);
      let request = body;
      if (isReview) {
        request = { action: body.action, project: body.project, slugs: body.slugs,
          path: body.path, revision: body.revision, profile: body.profile };
        const status = await runEngine({ ...request, action: 'review_status' }, {
          command, cwd: SOURCE, env, timeoutMs: 45_000,
        });
        if (body.action === 'review_status' || status.data?.review || status.data?.available === false) {
          if (status.ok) return status;
        }
        if (!status.ok) throw new WebError(409, 'Abre la última versión guardada para evaluar.');
      }
      if (isChat) {
        request = { action: 'chat', project: body.project, slugs: body.slugs ?? [],
          message: body.message, context: body.context ?? '' };
      }
      if (isChat || isReview) {
        accounts.reserveChat(id, chat);
        Object.assign(env, { MORGENSTERN_WEB_CHAT: '1', OPENAI_API_KEY: chat.key, LLM_PROVIDER: 'openai',
          LLM_MODEL: 'gpt-6.1-terra', OPENAI_BASE_URL: 'https://api.openai.com/v1' });
      }
      const response = await runEngine(request, { command, cwd: SOURCE, env, timeoutMs: isChat || isReview ? 120_000 : 45_000 });
      if (!response.ok) {
        if (download) throw new WebError(422, 'No se pudo exportar esta obra. Comprueba que tenga un capítulo guardado.');
        if (isChat || isReview) {
          const messages = {
            OPENAI_KEY: 'OpenAI rechazó la clave configurada en el servidor.',
            OPENAI_ACCESS: 'La clave del servidor no tiene acceso a esta operación.',
            OPENAI_MODEL: 'El modelo no está disponible para este proyecto de OpenAI.',
            OPENAI_CREDITS: 'Se han agotado los créditos de la organización de OpenAI.',
            OPENAI_QUOTA: 'OpenAI ha rechazado la petición por cuota o facturación.',
            OPENAI_RATE: 'OpenAI ha limitado temporalmente las peticiones.',
          };
          const known = Object.hasOwn(messages, response.code);
          throw new WebError(502, known ? messages[response.code] :
            'El asistente no pudo completar la lectura. Comprueba el estado del servicio.',
          known ? response.code : undefined);
        }
        // El motor puede adjuntar rutas de diagnóstico locales a un error.
        const message = String(response.error || '').replaceAll(root, 'tu biblioteca');
        if (message.includes(SOURCE) || message.includes(storage)) throw new WebError(400, 'No se pudo completar la operación.');
        throw new WebError(/[Rr]ecárgal|ya existe/.test(message) ? 409 : 400, message);
      }
      if (download) return await sendEpub(download, root, body.project, response.data);
      if (body.action === 'workspace') {
        response.data.root = 'Biblioteca personal';
        response.data.providers = [];
        delete response.data.openai;
        if (chatEnabled) response.data.settings = { provider: 'openai', model: 'gpt-6.1-terra' };
      }
      return response;
    } finally {
      running--;
      const remaining = counts.get(id) - 1;
      if (remaining) counts.set(id, remaining); else counts.delete(id);
    }
  }

  const server = http.createServer({ requestTimeout: 60_000, headersTimeout: 15_000 }, async (req, res) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('X-Frame-Options', 'DENY');
    res.setHeader('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'");
    try {
      const url = publicOrigin || new URL(`http://127.0.0.1:${req.socket.localPort}`);
      if (req.headers.host !== url.host) throw new WebError(403, 'Host no permitido.');
      const pathname = new URL(req.url, url).pathname;
      if (!pathname.startsWith('/api/')) return await staticFile(req, res, pathname, dist);
      const sessionBody = user => ({ user, capabilities: { chat: chatEnabled, firstAccount: accounts.firstAccountAvailable() } });
      if (pathname === '/api/session' && req.method === 'GET') {
        return json(res, 200, sessionBody(accounts.current(req)));
      }
      if (req.method !== 'POST') throw new WebError(405, 'Método no permitido.');
      if (req.headers.origin !== url.origin) throw new WebError(403, 'Origen no permitido.');
      const secure = url.protocol === 'https:';
      if (pathname === '/api/engine' || pathname === '/api/epub') {
        const user = accounts.current(req);
        if (!user) throw new WebError(401, 'Inicia sesión para abrir tu estudio.');
        if (req.headers['x-morgenstern-account'] !== user.id) {
          throw new WebError(409, 'La cuenta activa ha cambiado. Vuelve a abrir el estudio.', 'SESSION_CHANGED');
        }
        if (pathname === '/api/epub') {
          const body = await bodyOf(req, 4096);
          if (Object.keys(body).length !== 1 || typeof body.project !== 'string' ||
              !/^[a-z0-9][a-z0-9_]{0,99}$/.test(body.project)) {
            throw new WebError(400, 'Selecciona una obra de tu biblioteca.');
          }
          return await editor(user.id, { action: 'export', project: body.project }, res);
        }
        const result = await editor(user.id, await bodyOf(req, 2_000_000));
        return json(res, 200, result);
      }
      const body = await bodyOf(req, 4096);
      if (pathname === '/api/register' || pathname === '/api/login') {
        const { user, token } = await accounts.authenticate(req, body, pathname === '/api/register');
        res.setHeader('Set-Cookie', sessionCookie(token, secure));
        return json(res, 200, sessionBody(user));
      }
      if (pathname === '/api/logout') {
        accounts.revoke(req);
        res.setHeader('Set-Cookie', sessionCookie('', secure));
        return json(res, 200, sessionBody(null));
      }
      throw new WebError(404, 'Recurso no encontrado.');
    } catch (err) {
      if (res.headersSent || res.destroyed) return;
      const known = err instanceof WebError;
      json(res, known ? err.status : 500, { ok: false,
        ...(known && err.code ? { code: err.code } : {}),
        error: known ? err.message : 'El servidor no pudo completar la operación.' });
      if (!known) console.error('[estudio web]', err.name, err.code || 'operación fallida');
    }
  });
  server.on('close', () => accounts.close());
  return server;
}

if (require.main === module) {
  const port = Number(process.env.MORGENSTERN_WEB_PORT || 1478);
  const origin = process.env.MORGENSTERN_WEB_ORIGIN || `http://127.0.0.1:${port}`;
  const local = process.argv.slice(2).includes('--local');
  const userData = process.env.XDG_DATA_HOME || (process.platform === 'win32' && process.env.LOCALAPPDATA)
    || path.join(homedir(), '.local', 'share');
  const dataDir = process.env.MORGENSTERN_WEB_DATA || (local ? path.join(userData, 'morgenstern-web') : undefined);
  const server = createWebServer({ origin, local, dataDir, invitation: process.env.MORGENSTERN_WEB_INVITE,
    python: process.env.MORGENSTERN_PYTHON,
    chat: { key: process.env.OPENAI_API_KEY,
      global: Number(process.env.MORGENSTERN_WEB_CHAT_MONTHLY_REQUESTS ?? (local ? 30 : 0)),
      perAccount: Number(process.env.MORGENSTERN_WEB_CHAT_ACCOUNT_MONTHLY_REQUESTS ?? (local ? 10 : 0)) } });
  server.listen(port, '127.0.0.1', () => console.info(`Morgenstern · ${origin}`));
}

module.exports = { createWebServer };
