'use strict';

// Même gabarit que config/kilo-plugin/case-gitignore.mjs.
// Le marqueur vient de diff-logic.js (GIT_MARKER).

const fs = require('fs');
const path = require('path');
const diffLogic = require('./diff-logic');
const store = require('./git-store');

const MARKER = diffLogic.GIT_MARKER;

const GITIGNORE = [
  MARKER,
  '/*',
  '!/.gitignore',
  '!/NOTES.md',
  '!/output/',
  '/output/**',
  '!/output/**/',
  '!/output/**/*.md',
  '',
].join('\n');

function hasMarker(text) {
  return String(text || '').includes(MARKER);
}

function readIgnore(root) {
  const file = path.join(root, '.gitignore');
  try {
    if (!fs.existsSync(file)) {
      return null;
    }
    return fs.readFileSync(file, 'utf8');
  } catch {
    return null;
  }
}

function withNewline(text) {
  return `${String(text || '').replace(/^\uFEFF/, '').replace(/\s*$/, '')}\n`;
}

function defaultReadCommitted(root) {
  try {
    const head = store.readHead(root);
    if (!head) {
      return null;
    }
    const buf = store.readFileAt(root, head, '.gitignore');
    return buf ? buf.toString('utf8') : null;
  } catch {
    return null;
  }
}

function defaultHasMirror(root) {
  return fs.existsSync(path.join(root, '.agentlab', 'agentlab-valide', '.ok'));
}

/**
 * Remet le .gitignore si l'affaire est déjà la nôtre : le marqueur est dans
 * le dernier commit, ou le miroir de validation est là. Un dépôt étranger
 * n'est pas modifié. Aucun git.exe : la lecture passe par git-store.js.
 * @param {string} root
 * @param {{ readCommitted?: (root: string) => string | null, hasMirror?: (root: string) => boolean }} [io]
 * @returns {boolean}
 */
function repairCaseGitignore(root, io) {
  const current = readIgnore(root);
  if (current !== null && hasMarker(current)) {
    return true;
  }
  if (!fs.existsSync(path.join(root, '.agentlab'))) {
    return false;
  }
  const readCommitted = (io && io.readCommitted) || defaultReadCommitted;
  const hasMirror = (io && io.hasMirror) || defaultHasMirror;
  let restored = null;
  try {
    const committed = readCommitted(root);
    if (committed && hasMarker(committed)) {
      restored = committed;
    }
  } catch {
    restored = null;
  }
  if (!restored && hasMirror(root)) {
    restored = GITIGNORE;
  }
  if (!restored) {
    return false;
  }
  const file = path.join(root, '.gitignore');
  try {
    if (current === null && !fs.existsSync(file)) {
      fs.writeFileSync(file, withNewline(restored), 'utf8');
    } else {
      const cur = current || '';
      if (!hasMarker(cur)) {
        const rulesKept = cur.includes('!/NOTES.md') && cur.includes('!/output/**/*.md');
        const next = rulesKept
          ? `${MARKER}\n${cur.replace(/^\uFEFF/, '')}`
          : `${cur.replace(/\s*$/, '')}\n${withNewline(GITIGNORE)}`;
        fs.writeFileSync(file, next.endsWith('\n') ? next : `${next}\n`, 'utf8');
      }
    }
  } catch {
    return false;
  }
  const after = readIgnore(root);
  return after !== null && hasMarker(after);
}

module.exports = {
  MARKER,
  GITIGNORE,
  repairCaseGitignore,
};
