const { test } = require('node:test');
const assert = require('node:assert/strict');
const { mkdtemp, rm, writeFile, mkdir } = require('node:fs/promises');
const { join } = require('node:path');
const { tmpdir } = require('node:os');
const { once } = require('node:events');
const { spawnSync } = require('node:child_process');
const { engineCommand } = require('./engine.cjs');
const { createWebServer } = require('./web.cjs');

async function start(t, settings = {}) {
  const dir = await mkdtemp(join(tmpdir(), 'morgenstern-web-test-'));
  const dist = join(dir, 'public');
  await mkdir(dist);
  await writeFile(join(dist, 'index.html'), '<title>Morgenstern</title>');
  const invite = 'prueba-invitacion-local';
  const options = { dataDir: join(dir, 'data'), dist, invitation: invite, ...settings };
  let server;
  let origin;
  async function boot() {
    server = createWebServer(options);
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    origin = 'http://127.0.0.1:' + server.address().port;
  }
  async function stop() {
    await new Promise(resolve => server.close(resolve));
  }
  await boot();
  t.after(async () => { await stop(); await rm(dir, { recursive: true, force: true }); });
  const identities = new Map();
  async function call(route, body, cookie, extra = {}) {
    const method = body ? 'POST' : 'GET';
    const headers = { origin, ...(cookie ? { cookie } : {}),
      ...(identities.has(cookie) ? { 'x-morgenstern-account': identities.get(cookie) } : {}), ...extra };
    if (body) headers['content-type'] = 'application/json';
    const res = await fetch(origin + route, { method, headers, body: body ? JSON.stringify(body) : undefined });
    const type = res.headers.get('content-type');
    const result = type === 'application/epub+zip' ? Buffer.from(await res.arrayBuffer()) : await res.json();
    const setCookie = res.headers.get('set-cookie');
    const newCookie = setCookie?.split(';')[0];
    if (newCookie && result.user) identities.set(newCookie, result.user.id);
    return { status: res.status, result, cookie: newCookie, setCookie, headers: res.headers };
  }
  return { call, invite, options, restart: async () => { await stop(); await boot(); }, url: () => origin };
}

test('Dos sesiones de una cuenta comparten cambios; otra cuenta conserva su propia biblioteca', async t => {
  const app = await start(t);
  const { call, invite } = app;
  assert.equal((await call('/api/session')).result.user, null);
  assert.equal((await fetch(app.url() + '/')).status, 200);
  const logins = { email: 'EDITORA@example.test', password: 'clave de pruebas larga' };
  const first = await call('/api/register', { ...logins, invite });
  assert.equal(first.status, 200);
  assert.equal(first.result.user.email, 'editora@example.test');
  assert.equal(first.result.capabilities.chat, false);
  assert.match(first.setCookie, /HttpOnly/);
  assert.match(first.setCookie, /SameSite=/);
  const later = await call('/api/login', logins);
  assert.equal(later.result.user.id, first.result.user.id);
  const other = await call('/api/register', { ...logins, email: 'segundo@example.test', invite });
  assert.notEqual(other.result.user.id, first.result.user.id);
  const staleTab = await call('/api/engine', { action: 'workspace' }, other.cookie,
    { 'x-morgenstern-account': first.result.user.id });
  assert.equal(staleTab.status, 409);
  assert.equal(staleTab.result.code, 'SESSION_CHANGED');
  async function engine(cookie, action, data = {}) {
    return call('/api/engine', { action, ...data }, cookie);
  }
  const created = await engine(first.cookie, 'create_project', { title: 'Libro de prueba', schema: 'novela' });
  assert.equal(created.status, 200, JSON.stringify(created.result));
  const project = created.result.data.slug;
  const library = await engine(later.cookie, 'workspace');
  assert.equal(library.result.data.projects[0].slug, project);
  assert.equal(library.result.data.root, 'Biblioteca personal');
  assert.deepEqual((await engine(other.cookie, 'workspace')).result.data.projects, []);
  assert.equal((await engine(other.cookie, 'project', { project })).result.ok, false);
  const section = await engine(first.cookie, 'create_node', { project, slugs: [], title: 'El regreso' });
  assert.equal(section.status, 200, JSON.stringify(section.result));
  const sectionSlug = section.result.data.path.split('/').at(-1);
  const chapter = await engine(later.cookie, 'create_node', { project, slugs: [sectionSlug], title: 'La carta' });
  assert.equal(chapter.status, 200, JSON.stringify(chapter.result));
  const tree = await engine(later.cookie, 'project', { project });
  const leaf = tree.result.data.nodes[0].children[0];
  assert.equal(leaf.leaf, true);
  const path = leaf.document;
  const read = await engine(first.cookie, 'read', { project, path });
  const revision = read.result.data.revision;
  const save = await engine(later.cookie, 'save', { project, path, revision, content: 'Texto de la autora.' });
  assert.equal(save.status, 200, JSON.stringify(save.result));
  const version = save.result.data.path;
  assert.match(version, /texto_v001\.md$/);
  assert.equal((await engine(first.cookie, 'read', { project, path: version })).result.data.content, 'Texto de la autora.');
  const profile = await engine(later.cookie, 'create_character', { project, title: 'Autora' });
  assert.equal(profile.status, 200, JSON.stringify(profile.result));
  const character = profile.result.data.path.split('/').at(-1);
  const appearances = await engine(first.cookie, 'character_appearances', { project, character });
  assert.equal(appearances.status, 200, JSON.stringify(appearances.result));
  const [source] = appearances.result.data.documents;
  assert.equal(source.path, version);
  assert.equal(source.revision, save.result.data.revision);
  assert.equal(source.mentions, 1);
  assert.equal((await engine(other.cookie, 'character_appearances', { project, character })).result.ok, false);
  assert.equal((await engine(first.cookie, 'save', { project, path, revision, content: 'Antiguo' })).status, 409);
  assert.equal((await call('/api/epub', { project })).status, 401);
  assert.notEqual((await call('/api/epub', { project }, other.cookie)).status, 200);
  assert.equal((await call('/api/epub', { project }, other.cookie,
    { 'x-morgenstern-account': first.result.user.id })).result.code, 'SESSION_CHANGED');
  const delivery = await call('/api/epub', { project }, later.cookie);
  assert.equal(delivery.status, 200, JSON.stringify(delivery.result.error));
  assert.equal(delivery.headers.get('content-type'), 'application/epub+zip');
  assert.equal(delivery.headers.get('content-disposition'), `attachment; filename="${project}.epub"`);
  const python = engineCommand({ packaged: false, sourceRoot: join(__dirname, '../..'),
    python: process.env.MORGENSTERN_PYTHON }).executable;
  const verifyBook = spawnSync(python, ['-c', [
    'import io, sys, zipfile',
    'with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as book:',
    '    assert book.testzip() is None',
    '    assert book.read("mimetype") == b"application/epub+zip"',
    '    assert b"Texto de la autora." in book.read("EPUB/capitulo_1.xhtml")',
  ].join('\n')], { input: delivery.result });
  assert.equal(verifyBook.status, 0, verifyBook.stderr?.toString());
  await app.restart();
  assert.equal((await call('/api/session', null, later.cookie)).result.user.id, first.result.user.id);
  assert.equal((await engine(later.cookie, 'read', { project, path: version })).result.data.content, 'Texto de la autora.');
  assert.equal((await call('/api/logout', {}, later.cookie)).result.user, null);
  assert.equal((await engine(later.cookie, 'workspace')).status, 401);
  assert.equal((await call('/api/session', null, first.cookie)).result.user.id, first.result.user.id);
});

test('Registro por invitación y peticiones de escritura del mismo origen', async t => {
  const { call, invite } = await start(t);
  const form = { email: 'lectora@example.test', password: 'una frase de acceso larga' };
  assert.equal((await call('/api/register', form)).status, 403);
  const user = await call('/api/register', { ...form, invite });
  assert.equal(user.status, 200);
  assert.equal((await call('/api/register', { ...form, invite })).status, 409);
  assert.equal((await call('/api/login', { ...form, password: 'contraseña distinta' })).status, 401);
  assert.equal((await call('/api/logout', {}, user.cookie, { origin: 'https://otro.example' })).status, 403);
  assert.equal((await call('/api/engine', { action: 'settings' }, user.cookie)).status, 403);
  assert.equal((await call('/api/engine', { action: 'chat' }, user.cookie)).status, 403);
});

test('El asistente reserva cupos persistentes por cuenta y globales antes de cada envío', async t => {
  const requests = [];
  const chat = { key: 'solo-sintetica', global: 2, perAccount: 1 };
  const { call, invite, restart } = await start(t, { chat, runEngine: async (body, { env }) => {
    requests.push(body);
    assert.equal(env.OPENAI_API_KEY, chat.key);
    assert.equal(env.LLM_PROVIDER, 'openai');
    assert.equal(env.MORGENSTERN_WEB_CHAT, '1');
    assert.equal(env.LLM_DAILY_BUDGET_LIMIT, undefined, 'El cupo web limita las consultas en SQLite');
    assert.equal(env.OPENAI_BASE_URL, 'https://api.openai.com/v1');
    assert.equal(env.MORGENSTERN_WEB_INVITE, undefined);
    if (requests.length === 2) return { ok: false, error: 'Diagnóstico interno del proveedor' };
    return { ok: true, data: { messages: [] } };
  } });
  const users = [];
  for (const email of ['uno@example.test', 'dos@example.test', 'tres@example.test']) {
    const registered = await call('/api/register', { email, password: 'una contraseña larga', invite });
    assert.equal(registered.result.capabilities.chat, true);
    users.push(registered.cookie);
  }
  const message = { action: 'chat', project: 'libro', message: 'Revisa este título.' };
  await Promise.all([0, 1].map(async () => {
    await call('/api/engine', message, users[0]);
  }));
  assert.equal(requests.length, 1);
  await restart();
  assert.equal((await call('/api/engine', message, users[0])).status, 429);
  const failed = await call('/api/engine', message, users[1]);
  assert.equal(failed.status, 502);
  assert.doesNotMatch(failed.result.error, /Diagnóstico interno/);
  assert.equal((await call('/api/engine', message, users[2])).status, 429);
  assert.equal(requests.length, 2);
});

test('Arranque personal concede una sola primera alta local y persiste esa decisión', async t => {
  const { call, invite, restart } = await start(t, { local: true });
  assert.equal((await call('/api/session')).result.capabilities.firstAccount, true);
  const password = 'una contraseña local larga';
  const forms = ['primera@example.test', 'simultanea@example.test'].map(email => ({ email, password }));
  const registrations = await Promise.all(forms.map(form => call('/api/register', form)));
  assert.deepEqual(registrations.map(row => row.status).sort(), [200, 403]);
  const winner = registrations.find(row => row.status === 200);
  assert.equal(winner.result.capabilities.firstAccount, false);
  assert.equal((await call('/api/logout', {}, winner.cookie)).result.capabilities.firstAccount, false);
  await restart();
  assert.equal((await call('/api/session')).result.capabilities.firstAccount, false);
  const later = { email: 'posterior@example.test', password };
  assert.equal((await call('/api/register', later)).status, 403);
  assert.equal((await call('/api/register', { ...later, invite })).status, 200);
});

test('El alta personal solo está disponible en modo local con origen HTTP loopback', async t => {
  const hosted = await start(t);
  assert.equal((await hosted.call('/api/session')).result.capabilities.firstAccount, false);
  assert.throws(() => createWebServer({ ...hosted.options, local: true, origin: 'https://estudio.example.org' }), /localhost/);
  assert.throws(() => createWebServer({ ...hosted.options, local: true, origin: 'http://estudio.example.org' }), /localhost/);
});
