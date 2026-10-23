'use strict';

// Lecture / écriture des objets git en JavaScript : git.exe met ~1 s à
// démarrer sur les postes d'entreprise (antivirus). Dépôt non empaqueté
// (le plugin pose gc.auto=0). Un objet introuvable (pack) renvoie null.

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const AUTHOR = 'agent-lab <agent-lab@local>';

function gitDir(root) {
  return path.join(root, '.git');
}

function readText(p) {
  try {
    return fs.readFileSync(p, 'utf8');
  } catch {
    return null;
  }
}

function resolveRef(root, name) {
  const direct = readText(path.join(gitDir(root), name));
  if (direct && /^[0-9a-f]{40}$/im.test(direct.trim())) {
    return direct.trim().toLowerCase();
  }
  const packed = readText(path.join(gitDir(root), 'packed-refs'));
  if (!packed) {
    return null;
  }
  const needle = ` ${name}`;
  for (const line of packed.split(/\r?\n/)) {
    if (line.startsWith('#') || line.startsWith('^')) {
      continue;
    }
    if (line.endsWith(needle)) {
      return line.slice(0, 40).toLowerCase();
    }
  }
  return null;
}

function readHead(root) {
  const raw = (readText(path.join(gitDir(root), 'HEAD')) || '').trim();
  if (raw.startsWith('ref:')) {
    return resolveRef(root, raw.slice(4).trim());
  }
  if (/^[0-9a-f]{40}$/i.test(raw)) {
    return raw.toLowerCase();
  }
  return null;
}

function headRef(root) {
  const raw = (readText(path.join(gitDir(root), 'HEAD')) || '').trim();
  if (raw.startsWith('ref:')) {
    return raw.slice(4).trim();
  }
  return 'refs/heads/master';
}

function writeRef(root, name, sha) {
  const p = path.join(gitDir(root), name);
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(p, `${sha}\n`, 'utf8');
}

function objectPath(root, sha) {
  return path.join(gitDir(root), 'objects', sha.slice(0, 2), sha.slice(2));
}

function readObject(root, sha) {
  if (!sha || !/^[0-9a-f]{40}$/i.test(sha)) {
    return null;
  }
  let raw;
  try {
    raw = zlib.inflateSync(fs.readFileSync(objectPath(root, sha.toLowerCase())));
  } catch {
    return null;
  }
  const i = raw.indexOf(0);
  if (i < 0) {
    return null;
  }
  const [type] = raw.slice(0, i).toString().split(' ');
  return { type, body: raw.slice(i + 1) };
}

function writeObject(root, type, body) {
  const store = Buffer.concat([Buffer.from(`${type} ${body.length}\0`), body]);
  const sha = crypto.createHash('sha1').update(store).digest('hex');
  const dest = objectPath(root, sha);
  if (!fs.existsSync(dest)) {
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.writeFileSync(dest, zlib.deflateSync(store));
  }
  return sha;
}

function parseCommit(body) {
  const text = body.toString('utf8');
  const i = text.indexOf('\n\n');
  const headers = i === -1 ? text : text.slice(0, i);
  const message = i === -1 ? '' : text.slice(i + 2).replace(/\n$/, '');
  const out = { tree: null, parents: [], message, author: '', when: 0 };
  for (const line of headers.split('\n')) {
    if (line.startsWith('tree ')) {
      out.tree = line.slice(5);
    } else if (line.startsWith('parent ')) {
      out.parents.push(line.slice(7));
    } else if (line.startsWith('author ')) {
      out.author = line.slice(7);
      const m = / (\d+) [+-]\d{4}$/.exec(line);
      out.when = m ? parseInt(m[1], 10) : 0;
    }
  }
  return out;
}

function parseTree(body) {
  const entries = [];
  let i = 0;
  while (i < body.length) {
    const sp = body.indexOf(0x20, i);
    const nul = body.indexOf(0, sp + 1);
    if (sp < 0 || nul < 0) {
      break;
    }
    entries.push({
      mode: body.slice(i, sp).toString(),
      name: body.slice(sp + 1, nul).toString(),
      sha: body.slice(nul + 1, nul + 21).toString('hex'),
    });
    i = nul + 21;
  }
  return entries;
}

function writeTree(root, entries) {
  const sorted = entries.slice().sort((a, b) => {
    const ka = a.mode === '40000' ? `${a.name}/` : a.name;
    const kb = b.mode === '40000' ? `${b.name}/` : b.name;
    return ka < kb ? -1 : ka > kb ? 1 : 0;
  });
  const parts = [];
  for (const e of sorted) {
    parts.push(Buffer.from(`${e.mode} ${e.name}\0`));
    parts.push(Buffer.from(e.sha, 'hex'));
  }
  return writeObject(root, 'tree', Buffer.concat(parts));
}

function flattenTree(root, treeSha, prefix, out) {
  const obj = readObject(root, treeSha);
  if (!obj || obj.type !== 'tree') {
    return out;
  }
  for (const e of parseTree(obj.body)) {
    const rel = prefix ? `${prefix}/${e.name}` : e.name;
    if (e.mode === '40000') {
      flattenTree(root, e.sha, rel, out);
    } else {
      out[rel] = e.sha;
    }
  }
  return out;
}

function nest(root, flat) {
  const dirs = new Map();
  const ensure = (d) => {
    if (!dirs.has(d)) {
      dirs.set(d, []);
    }
    return dirs.get(d);
  };
  ensure('');
  for (const [rel, sha] of Object.entries(flat)) {
    const parts = rel.split('/');
    const name = parts.pop();
    let prefix = '';
    for (const part of parts) {
      const parent = prefix;
      prefix = prefix ? `${prefix}/${part}` : part;
      const list = ensure(parent);
      if (!list.some((e) => e.name === part && e.mode === '40000')) {
        list.push({ mode: '40000', name: part, sha: null, dir: prefix });
      }
      ensure(prefix);
    }
    ensure(parts.join('/')).push({ mode: '100644', name, sha });
  }
  const written = new Map();
  const writeDir = (d) => {
    if (written.has(d)) {
      return written.get(d);
    }
    const entries = (dirs.get(d) || []).map((e) => (
      e.mode === '40000' ? { ...e, sha: writeDir(e.dir) } : e
    ));
    const sha = writeTree(root, entries);
    written.set(d, sha);
    return sha;
  };
  return writeDir('');
}

function readFileAt(root, rev, rel) {
  const commit = readObject(root, rev);
  if (!commit || commit.type !== 'commit') {
    return null;
  }
  const { tree } = parseCommit(commit.body);
  const flat = flattenTree(root, tree, '', {});
  const sha = flat[rel];
  if (!sha) {
    return null;
  }
  const blob = readObject(root, sha);
  return blob && blob.type === 'blob' ? blob.body : null;
}

function firstCommit(root) {
  let sha = readHead(root);
  const seen = new Set();
  while (sha && !seen.has(sha)) {
    seen.add(sha);
    const obj = readObject(root, sha);
    if (!obj || obj.type !== 'commit') {
      break;
    }
    const { parents } = parseCommit(obj.body);
    if (!parents.length) {
      return sha;
    }
    sha = parents[0];
  }
  return sha;
}

function formatLogDate(when) {
  const d = new Date(when * 1000);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

function logFile(root, rel) {
  const out = [];
  let sha = readHead(root);
  let prev = null;
  const seen = new Set();
  while (sha && !seen.has(sha)) {
    seen.add(sha);
    const obj = readObject(root, sha);
    if (!obj || obj.type !== 'commit') {
      break;
    }
    const c = parseCommit(obj.body);
    const blob = readFileAt(root, sha, rel);
    const key = blob ? crypto.createHash('sha1').update(blob).digest('hex') : '';
    if (key !== prev) {
      out.push({
        hash: sha,
        date: formatLogDate(c.when),
        subject: c.message.split('\n')[0],
        blob,
      });
      prev = key;
    }
    sha = c.parents[0];
  }
  return out;
}

function be32(n) {
  const b = Buffer.alloc(4);
  b.writeUInt32BE(n >>> 0, 0);
  return b;
}

function writeIndex(root, files) {
  const entries = files.slice().sort((a, b) => (a.rel < b.rel ? -1 : a.rel > b.rel ? 1 : 0));
  const parts = [Buffer.from('DIRC'), be32(2), be32(entries.length)];
  for (const f of entries) {
    const st = f.stat;
    const name = Buffer.from(f.rel, 'utf8');
    const sec = Math.floor((st.mtimeMs || 0) / 1000);
    const nsec = Math.floor(((st.mtimeMs || 0) % 1000) * 1e6);
    const csec = Math.floor((st.ctimeMs || st.mtimeMs || 0) / 1000);
    const cnsec = Math.floor(((st.ctimeMs || st.mtimeMs || 0) % 1000) * 1e6);
    const entry = Buffer.alloc(62);
    entry.writeUInt32BE(csec, 0);
    entry.writeUInt32BE(cnsec, 4);
    entry.writeUInt32BE(sec, 8);
    entry.writeUInt32BE(nsec, 12);
    entry.writeUInt32BE(0o100644, 24);
    entry.writeUInt32BE(st.size >>> 0, 36);
    Buffer.from(f.sha, 'hex').copy(entry, 40);
    entry.writeUInt16BE(Math.min(name.length, 0xFFF), 60);
    const pad = (8 - ((62 + name.length + 1) % 8)) % 8;
    parts.push(entry, name, Buffer.alloc(1 + pad));
  }
  const body = Buffer.concat(parts);
  const index = Buffer.concat([body, crypto.createHash('sha1').update(body).digest()]);
  fs.writeFileSync(path.join(gitDir(root), 'index'), index);
}

/**
 * Enregistre le worktree `files` (`rel` → Buffer) en un commit, sans git.exe.
 * @returns {string | null} sha du commit
 */
function commitFiles(root, files, message) {
  const flat = {};
  for (const [rel, buf] of Object.entries(files)) {
    flat[rel] = writeObject(root, 'blob', buf);
  }
  const parent = readHead(root);
  if (parent) {
    const obj = readObject(root, parent);
    if (obj && obj.type === 'commit') {
      const old = flattenTree(root, parseCommit(obj.body).tree, '', {});
      for (const [rel, sha] of Object.entries(old)) {
        if (!(rel in flat)) {
          flat[rel] = sha;
        }
      }
    }
  }
  const indexFiles = [];
  for (const [rel, sha] of Object.entries(flat)) {
    const abs = path.join(root, ...rel.split('/'));
    let stat;
    try {
      stat = fs.statSync(abs);
    } catch {
      continue;
    }
    indexFiles.push({ rel, sha, stat });
  }
  const tree = nest(root, flat);
  const now = Math.floor(Date.now() / 1000);
  const lines = [`tree ${tree}`];
  if (parent) {
    lines.push(`parent ${parent}`);
  }
  lines.push(`author ${AUTHOR} ${now} +0000`, `committer ${AUTHOR} ${now} +0000`, '', message, '');
  const sha = writeObject(root, 'commit', Buffer.from(lines.join('\n')));
  writeRef(root, headRef(root), sha);
  try {
    writeIndex(root, indexFiles);
  } catch {
    /* l'index est un confort pour l'explorateur Git */
  }
  return sha;
}

module.exports = {
  readHead,
  readFileAt,
  firstCommit,
  logFile,
  commitFiles,
  readObject,
  parseCommit,
};
