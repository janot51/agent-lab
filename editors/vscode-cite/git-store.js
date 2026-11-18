'use strict';

// Même contrat que config/kilo-plugin/lab-store.mjs : ne pas diverger.
// Store d'affaire au format git, dossier .agentlab. Aucun git.exe.
// Dépôt non empaqueté (gc.auto=0). Un objet introuvable (pack) renvoie null.

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const AUTHOR = "agent-lab <agent-lab@local>"
const STORE_DIR = ".agentlab"
const MARKER = "# agent-lab : versionnage des Markdown de l'affaire"
const STORE_IGNORE = "*\n"
const CASE_IGNORE = [
  MARKER,
  "/*",
  "!/.gitignore",
  "!/NOTES.md",
  "!/output/",
  "/output/**",
  "!/output/**/",
  "!/output/**/*.md",
  "",
].join("\n")

const MSG_COEXIST =
  "agent-lab : .git et .agentlab coexistent ; Kilo restera lent tant que .git existe."
const MSG_PACKS =
  "agent-lab : historique compressé (fichier pack) illisible par le store JS ; .git non renommé."
const MSG_LOCK =
  "agent-lab : verrou refs/heads/master.lock déjà pris ; commit abandonné."
const MSG_BUSY =
  "agent-lab : .git verrouillé par un autre programme ; renommage reporté, pas de photo tant que .git reste."

const LOCK_RETRIES = 8
const LOCK_WAIT_MS = 150
const RENAME_RETRIES = 8
const BUSY_MS = 60_000
const MASTER_REF = "refs/heads/master"
const busyUntil = new Map()

function sleepSync(ms) {
  if (ms <= 0) return
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
}

function readText(p) {
  try {
    return fs.readFileSync(p, "utf8")
  } catch {
    return null
  }
}

function isBusyError(err) {
  return err && (err.code === "EPERM" || err.code === "EBUSY" || err.code === "EACCES")
}

function clockNow(opts) {
  if (opts && typeof opts.clock === "function") return opts.clock()
  if (opts && typeof opts.now === "function") return opts.now()
  return Date.now()
}

function rootKey(root) {
  return path.resolve(root)
}

function stillBusy(root, opts) {
  const until = busyUntil.get(rootKey(root))
  if (until == null) return false
  return clockNow(opts) < until
}

function markBusy(root, opts) {
  busyUntil.set(rootKey(root), clockNow(opts) + BUSY_MS)
}

function clearBusy(root) {
  busyUntil.delete(rootKey(root))
}

function renameOver(src, dest, opts) {
  const rename = opts && typeof opts.renameOver === "function" ? opts.renameOver : fs.renameSync
  const retries = opts && opts.renameRetries != null ? opts.renameRetries : RENAME_RETRIES
  const sleep = opts && opts.sleep ? opts.sleep : sleepSync
  let lastErr = null
  for (let i = 0; i <= retries; i++) {
    try {
      rename(src, dest)
      return
    } catch (err) {
      lastErr = err
      if (isBusyError(err) && i < retries) {
        sleep(LOCK_WAIT_MS)
        continue
      }
      throw err
    }
  }
  throw lastErr
}

function gitDir(root) {
  return path.join(root, STORE_DIR)
}

function gitPath(root) {
  return path.join(root, ".git")
}

function resolveRefFrom(dir, name) {
  const direct = readText(path.join(dir, name))
  if (direct && /^[0-9a-f]{40}$/im.test(direct.trim())) {
    return direct.trim().toLowerCase()
  }
  const packed = readText(path.join(dir, "packed-refs"))
  if (!packed) return null
  const needle = ` ${name}`
  for (const line of packed.split(/\r?\n/)) {
    if (line.startsWith("#") || line.startsWith("^")) continue
    if (line.endsWith(needle)) return line.slice(0, 40).toLowerCase()
  }
  return null
}

function readHeadFrom(dir) {
  const raw = (readText(path.join(dir, "HEAD")) || "").trim()
  if (raw.startsWith("ref:")) return resolveRefFrom(dir, raw.slice(4).trim())
  if (/^[0-9a-f]{40}$/i.test(raw)) return raw.toLowerCase()
  return null
}

function readHead(root) {
  return readHeadFrom(gitDir(root))
}

function headRef(root) {
  const raw = (readText(path.join(gitDir(root), "HEAD")) || "").trim()
  if (raw.startsWith("ref:")) return raw.slice(4).trim()
  return MASTER_REF
}

function objectPathIn(dir, sha) {
  return path.join(dir, "objects", sha.slice(0, 2), sha.slice(2))
}

function objectPath(root, sha) {
  return objectPathIn(gitDir(root), sha)
}

function readObjectFrom(dir, sha) {
  if (!sha || !/^[0-9a-f]{40}$/i.test(sha)) return null
  let raw
  try {
    raw = zlib.inflateSync(fs.readFileSync(objectPathIn(dir, sha.toLowerCase())))
  } catch {
    return null
  }
  const i = raw.indexOf(0)
  if (i < 0) return null
  const [type] = raw.slice(0, i).toString().split(" ")
  return { type, body: raw.slice(i + 1) }
}

function readObject(root, sha) {
  return readObjectFrom(gitDir(root), sha)
}

function writeObjectIn(dir, type, body) {
  const store = Buffer.concat([Buffer.from(`${type} ${body.length}\0`), body])
  const sha = crypto.createHash("sha1").update(store).digest("hex")
  const dest = objectPathIn(dir, sha)
  if (fs.existsSync(dest)) return sha
  fs.mkdirSync(path.dirname(dest), { recursive: true })
  const tmp = path.join(
    path.dirname(dest),
    `.tmp-${process.pid}-${crypto.randomBytes(8).toString("hex")}`,
  )
  fs.writeFileSync(tmp, zlib.deflateSync(store))
  try {
    fs.renameSync(tmp, dest)
  } catch (err) {
    try {
      fs.unlinkSync(tmp)
    } catch {
      /* tmp déjà parti */
    }
    if (fs.existsSync(dest)) return sha
    throw err
  }
  return sha
}

function writeObject(root, type, body) {
  return writeObjectIn(gitDir(root), type, body)
}

function parseCommit(body) {
  const text = body.toString("utf8")
  const i = text.indexOf("\n\n")
  const headers = i === -1 ? text : text.slice(0, i)
  const message = i === -1 ? "" : text.slice(i + 2).replace(/\n$/, "")
  const out = { tree: null, parents: [], message, author: "", when: 0 }
  for (const line of headers.split("\n")) {
    if (line.startsWith("tree ")) out.tree = line.slice(5)
    else if (line.startsWith("parent ")) out.parents.push(line.slice(7))
    else if (line.startsWith("author ")) {
      out.author = line.slice(7)
      const m = / (\d+) [+-]\d{4}$/.exec(line)
      out.when = m ? parseInt(m[1], 10) : 0
    }
  }
  return out
}

function parseTree(body) {
  const entries = []
  let i = 0
  while (i < body.length) {
    const sp = body.indexOf(0x20, i)
    const nul = body.indexOf(0, sp + 1)
    if (sp < 0 || nul < 0) break
    entries.push({
      mode: body.slice(i, sp).toString(),
      name: body.slice(sp + 1, nul).toString(),
      sha: body.slice(nul + 1, nul + 21).toString("hex"),
    })
    i = nul + 21
  }
  return entries
}

function writeTree(root, entries) {
  const sorted = entries.slice().sort((a, b) => {
    const ka = a.mode === "40000" ? `${a.name}/` : a.name
    const kb = b.mode === "40000" ? `${b.name}/` : b.name
    return ka < kb ? -1 : ka > kb ? 1 : 0
  })
  const parts = []
  for (const e of sorted) {
    parts.push(Buffer.from(`${e.mode} ${e.name}\0`))
    parts.push(Buffer.from(e.sha, "hex"))
  }
  return writeObject(root, "tree", Buffer.concat(parts))
}

function flattenTreeFrom(dir, treeSha, prefix, out) {
  const obj = readObjectFrom(dir, treeSha)
  if (!obj || obj.type !== "tree") return out
  for (const e of parseTree(obj.body)) {
    const rel = prefix ? `${prefix}/${e.name}` : e.name
    if (e.mode === "40000") flattenTreeFrom(dir, e.sha, rel, out)
    else out[rel] = e.sha
  }
  return out
}

function flattenTree(root, treeSha, prefix, out) {
  return flattenTreeFrom(gitDir(root), treeSha, prefix, out)
}

function nest(root, flat) {
  const dirs = new Map()
  const ensure = (d) => {
    if (!dirs.has(d)) dirs.set(d, [])
    return dirs.get(d)
  }
  ensure("")
  for (const [rel, sha] of Object.entries(flat)) {
    const parts = rel.split("/")
    const name = parts.pop()
    let prefix = ""
    for (const part of parts) {
      const parent = prefix
      prefix = prefix ? `${prefix}/${part}` : part
      const list = ensure(parent)
      if (!list.some((e) => e.name === part && e.mode === "40000")) {
        list.push({ mode: "40000", name: part, sha: null, dir: prefix })
      }
      ensure(prefix)
    }
    ensure(parts.join("/")).push({ mode: "100644", name, sha })
  }
  const written = new Map()
  const writeDir = (d) => {
    if (written.has(d)) return written.get(d)
    const entries = (dirs.get(d) || []).map((e) =>
      e.mode === "40000" ? { ...e, sha: writeDir(e.dir) } : e,
    )
    const sha = writeTree(root, entries)
    written.set(d, sha)
    return sha
  }
  return writeDir("")
}

function readFileAt(root, rev, rel) {
  const commit = readObject(root, rev)
  if (!commit || commit.type !== "commit") return null
  const { tree } = parseCommit(commit.body)
  const flat = flattenTree(root, tree, "", {})
  const sha = flat[rel]
  if (!sha) return null
  const blob = readObject(root, sha)
  return blob && blob.type === "blob" ? blob.body : null
}

function firstCommit(root) {
  let sha = readHead(root)
  const seen = new Set()
  while (sha && !seen.has(sha)) {
    seen.add(sha)
    const obj = readObject(root, sha)
    if (!obj || obj.type !== "commit") break
    const { parents } = parseCommit(obj.body)
    if (!parents.length) return sha
    sha = parents[0]
  }
  return sha
}

function formatLogDate(when) {
  const d = new Date(when * 1000)
  const p = (n) => String(n).padStart(2, "0")
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

function logFile(root, rel) {
  const out = []
  let sha = readHead(root)
  let prev = null
  const seen = new Set()
  while (sha && !seen.has(sha)) {
    seen.add(sha)
    const obj = readObject(root, sha)
    if (!obj || obj.type !== "commit") break
    const c = parseCommit(obj.body)
    const blob = readFileAt(root, sha, rel)
    const key = blob ? crypto.createHash("sha1").update(blob).digest("hex") : ""
    if (key !== prev) {
      out.push({
        hash: sha,
        date: formatLogDate(c.when),
        subject: c.message.split("\n")[0],
        blob,
      })
      prev = key
    }
    sha = c.parents[0]
  }
  return out
}

function be32(n) {
  const b = Buffer.alloc(4)
  b.writeUInt32BE(n >>> 0, 0)
  return b
}

function writeIndex(root, files, opts) {
  const entries = files.slice().sort((a, b) => (a.rel < b.rel ? -1 : a.rel > b.rel ? 1 : 0))
  const parts = [Buffer.from("DIRC"), be32(2), be32(entries.length)]
  for (const f of entries) {
    const st = f.stat
    const name = Buffer.from(f.rel, "utf8")
    const sec = Math.floor((st.mtimeMs || 0) / 1000)
    const nsec = Math.floor(((st.mtimeMs || 0) % 1000) * 1e6)
    const csec = Math.floor((st.ctimeMs || st.mtimeMs || 0) / 1000)
    const cnsec = Math.floor(((st.ctimeMs || st.mtimeMs || 0) % 1000) * 1e6)
    const entry = Buffer.alloc(62)
    entry.writeUInt32BE(csec, 0)
    entry.writeUInt32BE(cnsec, 4)
    entry.writeUInt32BE(sec, 8)
    entry.writeUInt32BE(nsec, 12)
    entry.writeUInt32BE(0o100644, 24)
    entry.writeUInt32BE(st.size >>> 0, 36)
    Buffer.from(f.sha, "hex").copy(entry, 40)
    entry.writeUInt16BE(Math.min(name.length, 0xfff), 60)
    const pad = (8 - ((62 + name.length + 1) % 8)) % 8
    parts.push(entry, name, Buffer.alloc(1 + pad))
  }
  const body = Buffer.concat(parts)
  const index = Buffer.concat([body, crypto.createHash("sha1").update(body).digest()])
  const dest = path.join(gitDir(root), "index")
  const tmp = path.join(
    gitDir(root),
    `.index-${process.pid}-${crypto.randomBytes(8).toString("hex")}`,
  )
  fs.writeFileSync(tmp, index)
  try {
    renameOver(tmp, dest, {
      sleep: opts && opts.sleep,
      renameRetries: opts && opts.renameRetries,
    })
  } catch (err) {
    try {
      fs.unlinkSync(tmp)
    } catch {
      /* tmp déjà parti */
    }
    throw err
  }
}

function asBuffer(buf) {
  return Buffer.isBuffer(buf) ? buf : Buffer.from(buf)
}

function warn(opts, message) {
  if (opts && typeof opts.onWarn === "function") opts.onWarn(message)
}

function lockPath(root) {
  return path.join(gitDir(root), `${headRef(root)}.lock`)
}

function acquireLock(root, opts) {
  const p = lockPath(root)
  fs.mkdirSync(path.dirname(p), { recursive: true })
  const retries = opts && opts.lockRetries != null ? opts.lockRetries : LOCK_RETRIES
  const wait = opts && opts.lockWaitMs != null ? opts.lockWaitMs : LOCK_WAIT_MS
  const sleep = opts && opts.sleep ? opts.sleep : sleepSync
  for (let i = 0; i <= retries; i++) {
    try {
      const fd = fs.openSync(p, "wx")
      fs.closeSync(fd)
      return true
    } catch (err) {
      if (!err || err.code !== "EEXIST") throw err
      if (i === retries) {
        warn(opts, MSG_LOCK)
        return false
      }
      sleep(wait * (i + 1))
    }
  }
  warn(opts, MSG_LOCK)
  return false
}

function releaseOurLock(root) {
  const p = lockPath(root)
  try {
    if (fs.existsSync(p)) fs.unlinkSync(p)
  } catch {
    /* le verrou n'est plus à nous ou déjà renommé */
  }
}

function ensureGcAuto(configPath) {
  let text = ""
  try {
    text = fs.readFileSync(configPath, "utf8")
  } catch {
    fs.mkdirSync(path.dirname(configPath), { recursive: true })
    fs.writeFileSync(
      configPath,
      "[core]\n\trepositoryformatversion = 0\n\tbare = false\n[gc]\n\tauto = 0\n",
      "utf8",
    )
    return
  }
  if (/auto\s*=/.test(text) && /\[gc\]/.test(text)) return
  fs.appendFileSync(configPath, "\n[gc]\n\tauto = 0\n")
}

function writeIgnoreFiles(root, dir) {
  fs.writeFileSync(path.join(dir, ".ignore"), STORE_IGNORE, "utf8")
  const caseIgnore = path.join(root, ".ignore")
  if (!fs.existsSync(caseIgnore)) {
    fs.writeFileSync(caseIgnore, CASE_IGNORE, "utf8")
  }
}

function ensureStore(root) {
  const dir = gitDir(root)
  fs.mkdirSync(path.join(dir, "objects"), { recursive: true })
  fs.mkdirSync(path.join(dir, "refs", "heads"), { recursive: true })
  const head = path.join(dir, "HEAD")
  if (!fs.existsSync(head)) {
    fs.writeFileSync(head, `ref: ${MASTER_REF}\n`, "utf8")
  }
  ensureGcAuto(path.join(dir, "config"))
  writeIgnoreFiles(root, dir)
  return dir
}

function hasPacks(dir) {
  const packDir = path.join(dir, "objects", "pack")
  try {
    return fs.readdirSync(packDir).some((name) => name.endsWith(".pack"))
  } catch {
    return false
  }
}

function hasMarker(root) {
  const text = readText(path.join(root, ".gitignore"))
  if (text && text.includes(MARKER)) return true
  return false
}

function hasMirror(dir) {
  return fs.existsSync(path.join(dir, "agentlab-valide", ".ok"))
}

function configHasRemote(dir) {
  const text = readText(path.join(dir, "config"))
  if (!text) return false
  return /\[remote/.test(text)
}

function headAuthorIsOurs(dir) {
  const sha = readHeadFrom(dir)
  if (!sha) return null
  const obj = readObjectFrom(dir, sha)
  if (!obj || obj.type !== "commit") return false
  const { author } = parseCommit(obj.body)
  return author.startsWith(`${AUTHOR} `) || author === AUTHOR
}

function isOurGit(root, dir) {
  if (!hasMarker(root) && !hasMirror(dir)) return false
  if (configHasRemote(dir)) return false
  if (hasPacks(dir)) return true
  const author = headAuthorIsOurs(dir)
  if (author === null) return true
  return author === true
}

function result(ok, status, message) {
  return message ? { ok, status, message } : { ok, status }
}

/**
 * Renomme `.git` → `.agentlab` si c'est le dépôt d'affaire.
 * @param {string} root
 * @param {{ rename?: Function, sleep?: Function, retries?: number, onWarn?: Function }} [opts]
 */
function migrateGitToAgentlab(root, opts) {
  const dest = gitDir(root)
  const src = gitPath(root)
  const destExists = fs.existsSync(dest)
  const srcExists = fs.existsSync(src)
  if (destExists && !srcExists) return result(true, "already")
  if (destExists && srcExists) {
    warn(opts, MSG_COEXIST)
    return result(false, "coexist", MSG_COEXIST)
  }
  if (!srcExists) return result(true, "absent")
  if (!isOurGit(root, src)) return result(false, "foreign")
  if (hasPacks(src)) {
    warn(opts, MSG_PACKS)
    return result(false, "packs", MSG_PACKS)
  }
  if (stillBusy(root, opts)) {
    warn(opts, MSG_BUSY)
    return result(false, "busy", MSG_BUSY)
  }
  const retries = opts && opts.retries != null ? opts.retries : RENAME_RETRIES
  const sleep = opts && opts.sleep ? opts.sleep : sleepSync
  const rename = opts && opts.rename ? opts.rename : fs.renameSync
  let lastErr = null
  for (let i = 0; i <= retries; i++) {
    try {
      rename(src, dest)
      ensureGcAuto(path.join(dest, "config"))
      writeIgnoreFiles(root, dest)
      clearBusy(root)
      return result(true, "migrated")
    } catch (err) {
      lastErr = err
      if (!fs.existsSync(src) && fs.existsSync(dest)) {
        ensureGcAuto(path.join(dest, "config"))
        writeIgnoreFiles(root, dest)
        clearBusy(root)
        return result(true, "raced")
      }
      if (isBusyError(err) && i < retries) {
        sleep(LOCK_WAIT_MS * (i + 1))
        continue
      }
      break
    }
  }
  if (lastErr && isBusyError(lastErr)) {
    warn(opts, MSG_BUSY)
    markBusy(root, opts)
    return result(false, "busy", MSG_BUSY)
  }
  throw lastErr
}

function indexFilesFor(root, flat) {
  const indexFiles = []
  for (const [rel, sha] of Object.entries(flat)) {
    const abs = path.join(root, ...rel.split("/"))
    let stat
    try {
      stat = fs.statSync(abs)
    } catch {
      continue
    }
    indexFiles.push({ rel, sha, stat })
  }
  return indexFiles
}

/**
 * Enregistre le worktree `files` (`rel` → Buffer) en un commit, sans git.exe.
 * L'arbre est construit à partir des seuls fichiers fournis (les absents
 * sont des suppressions). Aucun commit si l'arbre est identique au parent.
 * @returns {string | null} sha du commit (parent si inchangé, null si verrou)
 */
function commitFiles(root, files, message, opts) {
  const flat = {}
  for (const [rel, buf] of Object.entries(files)) {
    flat[rel] = writeObject(root, "blob", asBuffer(buf))
  }
  const tree = nest(root, flat)
  const now = opts && opts.now != null ? opts.now : Math.floor(Date.now() / 1000)
  const author = (opts && opts.author) || AUTHOR
  if (!acquireLock(root, opts)) return null
  let lockHeld = true
  try {
    const parent = readHead(root)
    if (parent) {
      const obj = readObject(root, parent)
      if (obj && obj.type === "commit") {
        const old = parseCommit(obj.body)
        if (old.tree === tree) return parent
      }
    }
    const lines = [`tree ${tree}`]
    if (parent) lines.push(`parent ${parent}`)
    lines.push(
      `author ${author} ${now} +0000`,
      `committer ${author} ${now} +0000`,
      "",
      message,
      "",
    )
    const sha = writeObject(root, "commit", Buffer.from(lines.join("\n")))
    const lock = lockPath(root)
    fs.writeFileSync(lock, `${sha}\n`, "utf8")
    const ref = path.join(gitDir(root), headRef(root))
    fs.mkdirSync(path.dirname(ref), { recursive: true })
    try {
      writeIndex(root, indexFilesFor(root, flat), opts)
    } catch {
      /* l'index est un confort pour l'explorateur Git */
    }
    renameOver(lock, ref, opts)
    lockHeld = false
    return sha
  } finally {
    if (lockHeld) releaseOurLock(root)
  }
}

function worktreeFiles(root) {
  const files = {}
  const ignore = path.join(root, ".gitignore")
  if (fs.existsSync(ignore)) files[".gitignore"] = fs.readFileSync(ignore)
  const notes = path.join(root, "NOTES.md")
  if (fs.existsSync(notes)) files["NOTES.md"] = fs.readFileSync(notes)
  const walk = (dir, rel) => {
    let entries = []
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true })
    } catch {
      return
    }
    for (const e of entries) {
      const childRel = `${rel}/${e.name}`
      if (e.isDirectory()) walk(path.join(dir, e.name), childRel)
      else if (e.isFile() && e.name.toLowerCase().endsWith(".md")) {
        files[childRel] = fs.readFileSync(path.join(dir, e.name))
      }
    }
  }
  walk(path.join(root, "output"), "output")
  return files
}

/**
 * Photo du worktree suivi (NOTES.md, output Markdown, .gitignore).
 * @returns {string | null}
 */
function snapshot(root, message, opts) {
  const mig = migrateGitToAgentlab(root, opts)
  if (!fs.existsSync(gitDir(root))) {
    if (fs.existsSync(gitPath(root))) return null
    ensureStore(root)
  } else {
    ensureStore(root)
  }
  if (mig.status === "coexist") {
    /* store utilisable ; le .git restant est seulement signalé */
  }
  return commitFiles(root, worktreeFiles(root), message, opts)
}

module.exports = {
  AUTHOR,
  STORE_DIR,
  MARKER,
  STORE_IGNORE,
  CASE_IGNORE,
  MSG_COEXIST,
  MSG_PACKS,
  MSG_LOCK,
  MSG_BUSY,
  gitDir,
  readHead,
  readObject,
  parseCommit,
  readFileAt,
  firstCommit,
  logFile,
  ensureStore,
  migrateGitToAgentlab,
  commitFiles,
  worktreeFiles,
  snapshot,
};
