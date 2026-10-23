'use strict';

/** Même chaîne que MARKER dans config/kilo-plugin/lab-versions.ts. */
const GIT_MARKER = "# agent-lab : versionnage des Markdown de l'affaire";

/** Message du commit posé par « valider » : la référence du surlignage. */
const ACCEPT_MESSAGE = "valide par l'utilisateur";

const TITLE_MAX = 600;

/**
 * Blocs marqués : les plus fins que markdown-it situe par `map`. Pas
 * `html_block` : son rendu brut ignore les attributs (un commentaire
 * `<!-- -->` est invisible), le changement passe au bloc suivant.
 */
const LEAF_BLOCKS = new Set([
  'heading_open',
  'paragraph_open',
  'fence',
  'code_block',
  'hr',
  'tr_open',
]);

const HUNK_RE = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/;

/**
 * @typedef {{ start: number, end: number }} Range lignes 0-based, end exclu
 * @typedef {{
 *   added: Range[],
 *   modified: Array<Range & { old: string }>,
 *   deleted: Array<{ at: number, old: string }>,
 * }} Changes
 */

/** @returns {Changes} */
function emptyChanges() {
  return { added: [], modified: [], deleted: [] };
}

/** @returns {Changes} fichier absent du dernier enregistrement */
function wholeFileAdded() {
  return { added: [{ start: 0, end: Number.MAX_SAFE_INTEGER }], modified: [], deleted: [] };
}

function hasChanges(changes) {
  return Boolean(
    changes && (changes.added.length || changes.modified.length || changes.deleted.length),
  );
}

/**
 * @param {Changes} changes
 * @param {{ start: number, oldCount: number, newCount: number, removed: string[] }} hunk
 *   `start` : ligne 0-based du nouveau texte où commence le bloc (ou où la
 *   suppression a eu lieu si `newCount` vaut 0)
 */
function pushHunk(changes, hunk) {
  const old = hunk.removed.join('\n');
  if (hunk.newCount === 0) {
    changes.deleted.push({ at: hunk.start, old });
    return;
  }
  const end = hunk.start + hunk.newCount;
  const replaced = hunk.start + Math.min(hunk.oldCount, hunk.newCount);
  if (replaced > hunk.start) {
    changes.modified.push({ start: hunk.start, end: replaced, old });
  }
  if (end > replaced) {
    changes.added.push({ start: replaced, end });
  }
}

/**
 * Lit la sortie de `git diff -U0`.
 * @param {string} text
 * @returns {Changes}
 */
function parseUnifiedDiff(text) {
  const changes = emptyChanges();
  let hunk = null;
  for (const raw of String(text || '').split('\n')) {
    const line = raw.replace(/\r$/, '');
    const m = HUNK_RE.exec(line);
    if (m) {
      if (hunk) {
        pushHunk(changes, hunk);
      }
      const newStart = parseInt(m[3], 10);
      const newCount = m[4] === undefined ? 1 : parseInt(m[4], 10);
      hunk = {
        start: newCount === 0 ? newStart : newStart - 1,
        oldCount: m[2] === undefined ? 1 : parseInt(m[2], 10),
        newCount,
        removed: [],
      };
      continue;
    }
    if (hunk && line.startsWith('-')) {
      hunk.removed.push(line.slice(1));
    }
  }
  if (hunk) {
    pushHunk(changes, hunk);
  }
  return changes;
}

/** Au-delà, la partie centrale est traitée comme un seul bloc remplacé. */
const MAX_LCS_CELLS = 4_000_000;

function splitLines(text) {
  return String(text || '').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n').split('\n');
}

/**
 * Diff ligne à ligne (plus longue sous-suite commune), sans git : le
 * surlignage se recalcule à chaque écriture sans lancer de processus.
 * @param {string} oldText
 * @param {string} newText
 * @returns {Changes}
 */
function diffLines(oldText, newText) {
  const a = splitLines(oldText);
  const b = splitLines(newText);
  let pre = 0;
  while (pre < a.length && pre < b.length && a[pre] === b[pre]) {
    pre++;
  }
  let suf = 0;
  while (suf < a.length - pre && suf < b.length - pre && a[a.length - 1 - suf] === b[b.length - 1 - suf]) {
    suf++;
  }
  const A = a.slice(pre, a.length - suf);
  const B = b.slice(pre, b.length - suf);
  const changes = emptyChanges();
  const n = A.length;
  const m = B.length;
  if (n === 0 && m === 0) {
    return changes;
  }
  if ((n + 1) * (m + 1) > MAX_LCS_CELLS) {
    pushHunk(changes, { start: pre, oldCount: n, newCount: m, removed: A });
    return changes;
  }
  const w = m + 1;
  const dp = new Uint32Array((n + 1) * w);
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i * w + j] = A[i] === B[j]
        ? dp[(i + 1) * w + j + 1] + 1
        : Math.max(dp[(i + 1) * w + j], dp[i * w + j + 1]);
    }
  }
  let hunk = null;
  const open = (j) => hunk || (hunk = { start: pre + j, oldCount: 0, newCount: 0, removed: [] });
  const close = () => {
    if (hunk) {
      pushHunk(changes, hunk);
      hunk = null;
    }
  };
  let i = 0;
  let j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && A[i] === B[j]) {
      close();
      i++;
      j++;
    } else if (j >= m || (i < n && dp[(i + 1) * w + j] >= dp[i * w + j + 1])) {
      const h = open(j);
      h.oldCount++;
      h.removed.push(A[i]);
      i++;
    } else {
      open(j).newCount++;
      j++;
    }
  }
  close();
  return changes;
}

function overlaps(map, range) {
  return map[0] < range.end && range.start < map[1];
}

function clip(text) {
  const t = String(text || '').trim();
  return t.length > TITLE_MAX ? `${t.slice(0, TITLE_MAX)}…` : t;
}

/**
 * Blocs à marquer, dans l'ordre du document. Dans une liste compacte, le
 * paragraphe est masqué : on remonte à l'élément de liste.
 * @param {Array<object>} tokens
 */
function leafBlocks(tokens) {
  const out = [];
  const items = [];
  for (const token of tokens) {
    if (token.type === 'list_item_open') {
      items.push(token);
    } else if (token.type === 'list_item_close') {
      items.pop();
    }
    if (!LEAF_BLOCKS.has(token.type) || !Array.isArray(token.map)) {
      continue;
    }
    const host = token.hidden && items.length ? items[items.length - 1] : token;
    if (!Array.isArray(host.map)) {
      continue;
    }
    if (out.length && out[out.length - 1].host === host) {
      continue;
    }
    out.push({ host, map: token.map });
  }
  return out;
}

/**
 * @param {Array<object>} tokens
 * @param {Changes} changes
 * @returns {Map<object, { cls: string[], title: string[] }>}
 */
function computeMarks(tokens, changes) {
  const marks = new Map();
  if (!hasChanges(changes)) {
    return marks;
  }
  const blocks = leafBlocks(tokens);
  const mark = (host, cls, title) => {
    const entry = marks.get(host) || { cls: [], title: [] };
    if (!entry.cls.includes(cls)) {
      entry.cls.push(cls);
    }
    if (title) {
      entry.title.push(title);
    }
    marks.set(host, entry);
  };
  for (const { host, map } of blocks) {
    const modified = changes.modified.filter((r) => overlaps(map, r));
    if (modified.length) {
      mark(host, 'agentlab-modified', `Avant : ${clip(modified.map((r) => r.old).join('\n'))}`);
    } else if (changes.added.some((r) => overlaps(map, r))) {
      mark(host, 'agentlab-added', '');
    }
  }
  const markAt = (at, kind, title) => {
    const next = blocks.find((b) => b.map[0] >= at);
    if (next) {
      mark(next.host, `agentlab-${kind}-before`, title);
    } else if (blocks.length) {
      mark(blocks[blocks.length - 1].host, `agentlab-${kind}-after`, title);
    }
  };
  for (const del of changes.deleted) {
    markAt(del.at, 'deleted', `Supprimé : ${clip(del.old)}`);
  }
  // Lignes vides ou espaces entre deux blocs : aucun bloc ne les couvre.
  const uncovered = (r) => !blocks.some((b) => overlaps(b.map, r));
  for (const r of changes.added.filter(uncovered)) {
    markAt(r.start, 'added', 'Ajouté : ligne vide ou espacement');
  }
  for (const r of changes.modified.filter(uncovered)) {
    markAt(r.start, 'modified', `Avant : ${clip(r.old) || '(ligne vide)'}`);
  }
  return marks;
}

function joinAttr(token, name, value) {
  if (typeof token.attrJoin === 'function') {
    token.attrJoin(name, value);
    return;
  }
  token.attrs = token.attrs || [];
  const hit = token.attrs.find((a) => a[0] === name);
  if (hit) {
    hit[1] = `${hit[1]} ${value}`;
  } else {
    token.attrs.push([name, value]);
  }
}

/**
 * Pose les classes le temps d'un rendu. VS Code met les jetons en cache par
 * version du document : les marques sont retirées après chaque rendu pour
 * suivre un nouvel enregistrement sans que le fichier change.
 * @param {object} md
 * @param {(currentDocument: unknown) => Changes | null} getChanges
 * @returns {object}
 */
function installDiffPlugin(md, getChanges) {
  if (!md || !md.renderer || typeof md.renderer.render !== 'function') {
    return md;
  }
  const render = md.renderer.render.bind(md.renderer);
  md.renderer.render = (tokens, options, env) => {
    let saved = null;
    try {
      const changes = getChanges(env && env.currentDocument);
      const marks = computeMarks(tokens || [], changes);
      if (marks.size) {
        saved = [];
        for (const [token, entry] of marks) {
          saved.push([token, token.attrs ? token.attrs.map((a) => a.slice()) : null]);
          joinAttr(token, 'class', entry.cls.join(' '));
          if (entry.title.length) {
            joinAttr(token, 'title', entry.title.join('\n\n'));
          }
        }
      }
    } catch {
      saved = restore(saved);
    }
    try {
      return render(tokens, options, env);
    } finally {
      restore(saved);
    }
  };
  return md;
}

/**
 * Lit `git log --format=%H%x09%ad%x09%s`.
 * @returns {Array<{ hash: string, date: string, subject: string }>}
 */
function parseFileLog(text) {
  const out = [];
  for (const line of String(text || '').split(/\r?\n/)) {
    const [hash, date, ...rest] = line.split('\t');
    if (hash && /^[0-9a-f]{7,64}$/i.test(hash) && date) {
      out.push({ hash, date, subject: rest.join('\t') });
    }
  }
  return out;
}

/** Un commit « avant edit X » contient l'état d'avant cette écriture. */
function describeVersion(subject) {
  const s = String(subject || '');
  if (s === ACCEPT_MESSAGE) {
    return 'version validée';
  }
  if (s.startsWith('avant ')) {
    return `état juste ${s}`;
  }
  return s;
}

function restore(saved) {
  if (saved) {
    for (const [token, attrs] of saved) {
      token.attrs = attrs;
    }
  }
  return null;
}

module.exports = {
  GIT_MARKER,
  ACCEPT_MESSAGE,
  parseFileLog,
  describeVersion,
  emptyChanges,
  wholeFileAdded,
  hasChanges,
  parseUnifiedDiff,
  diffLines,
  computeMarks,
  installDiffPlugin,
};
