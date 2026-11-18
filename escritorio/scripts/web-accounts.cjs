const { createHash, randomBytes, randomUUID, scrypt, timingSafeEqual } = require('node:crypto');
const { join } = require('node:path');
const { DatabaseSync } = require('node:sqlite');
const { promisify } = require('node:util');

const derive = promisify(scrypt);
const SESSION_SECONDS = 60 * 60 * 24 * 14;
const dummySalt = randomBytes(16);

class WebError extends Error {
  constructor(status, message, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function digest(value) {
  return createHash('sha256').update(value).digest();
}

function emailAddress(value) {
  if (typeof value !== 'string') return '';
  const email = value.trim().toLowerCase();
  return email.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? email : '';
}

function sessionToken(req) {
  const cookie = (req.headers.cookie || '').split(';').map(field => field.trim())
    .find(field => /^morgenstern_session=[A-Za-z0-9_-]{43}$/.test(field));
  return cookie?.slice('morgenstern_session='.length);
}

function createAccounts(dir, invitation, localFirstAccount) {
  const db = new DatabaseSync(join(dir, 'accounts.sqlite'));
  db.exec(`
    PRAGMA journal_mode = WAL;
    PRAGMA foreign_keys = ON;
    PRAGMA busy_timeout = 5000;
    CREATE TABLE IF NOT EXISTS accounts (
      id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, verifier BLOB NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sessions (
      token_hash BLOB PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
      expires INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires);
    CREATE TABLE IF NOT EXISTS chat_usage (
      month TEXT NOT NULL, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
      requests INTEGER NOT NULL, PRIMARY KEY(month, account_id)
    );
  `);
  const registration = db.prepare('INSERT INTO accounts VALUES (?, ?, ?, ?) ON CONFLICT(email) DO NOTHING');
  const anyAccount = db.prepare('SELECT 1 FROM accounts LIMIT 1');
  const findAccount = db.prepare('SELECT id,email,salt,verifier FROM accounts WHERE email = ?');
  const active = db.prepare(`SELECT accounts.id, accounts.email FROM accounts JOIN sessions
    ON accounts.id = sessions.account_id WHERE token_hash = ? AND expires > ?`);
  const remove = db.prepare('DELETE FROM sessions WHERE token_hash = ?');
  const sweep = db.prepare('DELETE FROM sessions WHERE expires <= ?');
  const issue = db.prepare('INSERT INTO sessions(token_hash,account_id,expires) VALUES (?, ?, ?)');
  const attempts = new Map();
  let hashing = 0;

  function checkAttempts(address, now) {
    for (const [key, entry] of attempts) {
      if (entry.until <= now) attempts.delete(key);
    }
    const entry = attempts.get(address) || { count: 0, until: now + 300_000 };
    if (entry.count >= 30 || attempts.size >= 5000 || hashing >= 4) {
      throw new WebError(429, 'Demasiados intentos. Prueba de nuevo en unos minutos.');
    }
    entry.count++;
    attempts.set(address, entry);
    return entry;
  }

  function current(req) {
    const token = sessionToken(req);
    return token ? active.get(digest(token), Date.now()) ?? null : null;
  }

  function revoke(req) {
    const token = sessionToken(req);
    if (token) remove.run(digest(token));
  }

  function firstAccountAvailable() {
    return localFirstAccount && !anyAccount.get();
  }

  function checkInvitation(invite) {
    if (firstAccountAvailable()) return;
    if (!invitation || typeof invite !== 'string' || !timingSafeEqual(digest(invitation), digest(invite))) {
      throw new WebError(403, 'Introduce una invitación válida para crear la cuenta.');
    }
  }

  async function authenticate(req, body, registering) {
    const address = req.socket.remoteAddress;
    const attempt = checkAttempts(address, Date.now());
    const email = emailAddress(body.email);
    const password = body.password;
    if (!email || typeof password !== 'string' || !password || Buffer.byteLength(password) > 512) {
      throw new WebError(400, 'Revisa el correo y la contraseña.');
    }
    if (registering) {
      checkInvitation(body.invite);
      if (password.length < 12) throw new WebError(400, 'La contraseña debe tener al menos 12 caracteres.');
    }
    const account = registering ? undefined : findAccount.get(email);
    const salt = registering ? randomBytes(16) : account?.salt ?? dummySalt;
    hashing++;
    let verifier;
    try {
      verifier = await derive(password, salt, 64, { N: 32768, r: 8, p: 1, maxmem: 64 * 1024 * 1024 });
    } finally {
      hashing--;
    }
    if (!registering && (!account || !timingSafeEqual(verifier, account.verifier))) {
      throw new WebError(401, 'El correo o la contraseña son incorrectos.');
    }
    const user = { id: registering ? randomUUID() : account.id, email };
    const token = randomBytes(32).toString('base64url');
    const now = Date.now();
    db.exec('BEGIN IMMEDIATE');
    try {
      if (registering) {
        // Dos registros pueden completar scrypt a la vez; solo el primero obtiene el alta personal.
        checkInvitation(body.invite);
        if (!registration.run(user.id, email, salt, verifier).changes) {
          throw new WebError(409, 'No se pudo registrar esta cuenta. Prueba a iniciar sesión.');
        }
      }
      revoke(req);
      sweep.run(now);
      issue.run(digest(token), user.id, now + SESSION_SECONDS * 1000);
      db.exec('COMMIT');
    } catch (err) {
      db.exec('ROLLBACK');
      throw err;
    }
    attempt.count--;
    return { user, token };
  }
  const usage = db.prepare(`SELECT COALESCE(SUM(requests),0) AS total,
    COALESCE(SUM(CASE WHEN account_id=? THEN requests ELSE 0 END),0) AS personal
    FROM chat_usage WHERE month=?`);
  const increment = db.prepare(`INSERT INTO chat_usage(month,account_id,requests) VALUES (?, ?, 1)
    ON CONFLICT(month,account_id) DO UPDATE SET requests=requests+1`);

  function reserveChat(accountId, limits) {
    const month = new Date().toISOString().slice(0, 7);
    db.exec('BEGIN IMMEDIATE');
    try {
      const spent = usage.get(accountId, month);
      if (spent.personal >= limits.perAccount || spent.total >= limits.global) {
        throw new WebError(429, 'Se ha alcanzado el límite mensual de consultas del asistente.');
      }
      increment.run(month, accountId);
      db.exec('COMMIT');
    } catch (err) {
      db.exec('ROLLBACK');
      throw err;
    }
  }

  return { current, authenticate, revoke, reserveChat, firstAccountAvailable, close: () => db.close() };
}

function sessionCookie(token, secure) {
  return `morgenstern_session=${token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${token ? SESSION_SECONDS : 0}${secure ? '; Secure' : ''}`;
}

module.exports = { createAccounts, sessionCookie, WebError };
