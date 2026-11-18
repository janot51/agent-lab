'use strict';

// Versionnage des Markdown d'affaire (NOTES.md, output/**/*.md) : surlignage
// dans l'aperçu, valider, refuser, restaurer. L'historique vit dans
// `.agentlab` (plugin Kilo + git-store.js, sans git.exe). Si le .gitignore
// de l'affaire a disparu, il est remis ici.

const vscode = require('vscode');
const fs = require('fs');
const path = require('path');
const logic = require('./cite-logic');
const diffLogic = require('./diff-logic');
const store = require('./git-store');
const ignoreRepair = require('./case-ignore');

const MIRROR_DIR = 'agentlab-valide';
const MIRROR_OK = '.ok';

/** @type {Map<string, { docPath: string, changes: object | null }>} */
const diffCache = new Map();
/** @type {Map<string, boolean>} */
const diffPending = new Map();
/** @type {Map<string, Buffer | null>} */
const baselineCache = new Map();
const busyRoots = new Set();
const warnedRoots = new Set();

function warnCite(root, msg) {
  const k = `${key(root)}|${msg}`;
  if (warnedRoots.has(k)) {
    return;
  }
  warnedRoots.add(k);
  vscode.window.showWarningMessage(msg);
}

function key(p) {
  return path.resolve(p).toLowerCase();
}

function versionedDoc(docPath) {
  if (!docPath) {
    return null;
  }
  const resolved = path.resolve(docPath);
  let root = null;
  if (path.basename(resolved) === 'NOTES.md') {
    root = path.dirname(resolved);
  } else if (logic.isOutputMarkdownDoc(resolved)) {
    root = logic.caseRootFromOutputDoc(resolved);
  }
  if (!root) {
    return null;
  }
  try {
    store.migrateGitToAgentlab(root, { retries: 1, onWarn: (msg) => warnCite(root, msg) });
    if (!fs.existsSync(path.join(root, '.agentlab'))) {
      return null;
    }
    // Fichier effacé : on le remet tout de suite, le surlignage continue.
    if (!ignoreRepair.repairCaseGitignore(root)) {
      return null;
    }
  } catch {
    return null;
  }
  return { root, rel: logic.normalizePath(path.relative(root, resolved)), docPath: resolved };
}

function mirrorPath(root, rel) {
  return path.join(root, '.agentlab', MIRROR_DIR, ...rel.split('/'));
}

function hasMirror(root) {
  return fs.existsSync(path.join(root, '.agentlab', MIRROR_DIR, MIRROR_OK));
}

function caseMarkdown(root) {
  const out = [];
  if (fs.existsSync(path.join(root, 'NOTES.md'))) {
    out.push('NOTES.md');
  }
  const walk = (dir, rel) => {
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const e of entries) {
      const childRel = `${rel}/${e.name}`;
      if (e.isDirectory()) {
        walk(path.join(dir, e.name), childRel);
      } else if (e.isFile() && e.name.toLowerCase().endsWith('.md')) {
        out.push(childRel);
      }
    }
  };
  walk(path.join(root, 'output'), 'output');
  return out;
}

function worktreeFiles(root) {
  const files = {};
  const ignore = path.join(root, '.gitignore');
  if (fs.existsSync(ignore)) {
    files['.gitignore'] = fs.readFileSync(ignore);
  }
  for (const rel of caseMarkdown(root)) {
    files[rel] = fs.readFileSync(path.join(root, ...rel.split('/')));
  }
  return files;
}

function disableGc(root) {
  const p = path.join(root, '.agentlab', 'config');
  let text = '';
  try {
    text = fs.readFileSync(p, 'utf8');
  } catch {
    return;
  }
  if (/auto\s*=/.test(text) && /\[gc\]/.test(text)) {
    return;
  }
  fs.appendFileSync(p, '\n[gc]\n\tauto = 0\n');
}

function snapshot(root, message) {
  try {
    store.migrateGitToAgentlab(root, { onWarn: (msg) => warnCite(root, msg) });
    if (!fs.existsSync(path.join(root, '.agentlab'))) {
      return null;
    }
    store.ensureStore(root);
    disableGc(root);
    return store.commitFiles(root, worktreeFiles(root), message, {
      onWarn: (msg) => warnCite(root, msg),
    });
  } catch {
    return null;
  }
}

function forgetBaseline(root) {
  const prefix = `${key(root)}|`;
  for (const k of [...baselineCache.keys()]) {
    if (k.startsWith(prefix)) {
      baselineCache.delete(k);
    }
  }
}

/** @returns {Buffer | null} null : le fichier n'existait pas dans la version validée */
function baselineOf(doc) {
  const k = `${key(doc.root)}|${doc.rel}`;
  if (baselineCache.has(k)) {
    return baselineCache.get(k);
  }
  let content = null;
  if (hasMirror(doc.root)) {
    const p = mirrorPath(doc.root, doc.rel);
    content = fs.existsSync(p) ? fs.readFileSync(p) : null;
  } else {
    const first = store.firstCommit(doc.root);
    content = first ? store.readFileAt(doc.root, first, doc.rel) : null;
  }
  baselineCache.set(k, content);
  return content;
}

function computeChanges(docPath) {
  const doc = versionedDoc(docPath);
  if (!doc || !fs.existsSync(doc.docPath)) {
    return null;
  }
  const base = baselineOf(doc);
  const current = fs.readFileSync(doc.docPath, 'utf8');
  if (base === null) {
    return current.trim() ? diffLogic.wholeFileAdded() : null;
  }
  const changes = diffLogic.diffLines(base.toString('utf8'), current);
  return diffLogic.hasChanges(changes) ? changes : null;
}

async function refreshDiff(docPath) {
  const k = key(docPath);
  if (diffPending.has(k)) {
    diffPending.set(k, true);
    return;
  }
  diffPending.set(k, false);
  try {
    const changes = computeChanges(docPath);
    const before = diffCache.get(k);
    diffCache.set(k, { docPath, changes });
    if (JSON.stringify(before ? before.changes : undefined) !== JSON.stringify(changes)) {
      await vscode.commands.executeCommand('markdown.preview.refresh');
    }
  } catch {
    /* l'aperçu reste sans surlignage */
  } finally {
    const again = diffPending.get(k);
    diffPending.delete(k);
    if (again) {
      refreshDiff(docPath);
    }
  }
}

function refreshAllDiffs() {
  for (const { docPath } of diffCache.values()) {
    refreshDiff(docPath);
  }
}

function changesFor(currentDocument) {
  const docPath = logic.documentFsPath(currentDocument);
  if (!docPath) {
    return null;
  }
  const hit = diffCache.get(key(docPath));
  if (hit) {
    return hit.changes;
  }
  refreshDiff(docPath);
  return null;
}

function resolveDoc(resource) {
  const candidates = [];
  if (resource instanceof vscode.Uri) {
    candidates.push(resource.fsPath);
  }
  const tab = vscode.window.tabGroups.activeTabGroup && vscode.window.tabGroups.activeTabGroup.activeTab;
  if (tab && tab.input && tab.input.uri && tab.input.uri.fsPath) {
    candidates.push(tab.input.uri.fsPath);
  }
  const active = vscode.window.activeTextEditor;
  if (active) {
    candidates.push(active.document.uri.fsPath);
  }
  for (const p of candidates) {
    const doc = versionedDoc(p);
    if (doc) {
      return doc;
    }
  }
  vscode.window.showErrorMessage(
    'agent-lab : ouvrez NOTES.md ou un output/*.md d’une affaire déjà versionnée.',
  );
  return null;
}

function exclusive(root, task) {
  const k = key(root);
  if (busyRoots.has(k)) {
    return false;
  }
  busyRoots.add(k);
  try {
    task();
    return true;
  } finally {
    busyRoots.delete(k);
  }
}

function acceptChanges(resource) {
  const doc = resolveDoc(resource);
  if (!doc) {
    return;
  }
  exclusive(doc.root, () => {
    const files = caseMarkdown(doc.root);
    const mirror = path.join(doc.root, '.agentlab', MIRROR_DIR);
    const same = hasMirror(doc.root)
      && files.every((rel) => {
        const p = mirrorPath(doc.root, rel);
        return fs.existsSync(p) && fs.readFileSync(p).equals(fs.readFileSync(path.join(doc.root, rel)));
      });
    if (same) {
      vscode.window.showInformationMessage('agent-lab : rien à valider.');
      return;
    }
    fs.rmSync(mirror, { recursive: true, force: true });
    for (const rel of files) {
      const dest = mirrorPath(doc.root, rel);
      fs.mkdirSync(path.dirname(dest), { recursive: true });
      fs.copyFileSync(path.join(doc.root, rel), dest);
    }
    fs.writeFileSync(path.join(mirror, MIRROR_OK), new Date().toISOString(), 'utf8');
    forgetBaseline(doc.root);
    snapshot(doc.root, diffLogic.ACCEPT_MESSAGE);
    refreshAllDiffs();
    vscode.window.showInformationMessage(
      'agent-lab : changements validés (NOTES.md et output/*.md de l’affaire).',
    );
  });
}

function writeBack(doc, content, label) {
  if (!snapshot(doc.root, `avant ${label} ${doc.rel}`)) {
    vscode.window.showErrorMessage('agent-lab : enregistrement préalable impossible.');
    return false;
  }
  if (content === null) {
    fs.rmSync(doc.docPath, { force: true });
  } else {
    fs.writeFileSync(doc.docPath, content);
  }
  snapshot(doc.root, `${label} ${doc.rel}`);
  refreshDiff(doc.docPath);
  return true;
}

async function rejectChanges(resource) {
  const doc = resolveDoc(resource);
  if (!doc) {
    return;
  }
  const choice = await vscode.window.showWarningMessage(
    `Revenir à la dernière version validée de ${doc.rel} ? La version actuelle reste dans l’historique.`,
    { modal: true },
    'Refuser les changements',
  );
  if (!choice) {
    return;
  }
  exclusive(doc.root, () => {
    const base = baselineOf(doc);
    if (writeBack(doc, base, 'refus utilisateur')) {
      vscode.window.showInformationMessage(`agent-lab : ${doc.rel} revenu à la version validée.`);
    }
  });
}

async function restoreVersion(resource) {
  const doc = resolveDoc(resource);
  if (!doc) {
    return;
  }
  const found = store.logFile(doc.root, doc.rel);
  if (!found.length) {
    vscode.window.showInformationMessage(`agent-lab : aucune version enregistrée pour ${doc.rel}.`);
    return;
  }
  const picked = await vscode.window.showQuickPick(
    found.map((v) => ({ label: v.date, description: diffLogic.describeVersion(v.subject), version: v })),
    { placeHolder: `Version de ${doc.rel} à restaurer (la plus récente en haut)` },
  );
  if (!picked) {
    return;
  }
  const { date, blob } = picked.version;
  exclusive(doc.root, () => {
    if (writeBack(doc, blob, `restauration ${date}`)) {
      vscode.window.showInformationMessage(`agent-lab : ${doc.rel} restauré à la version du ${date}.`);
    }
  });
}

function register(context) {
  context.subscriptions.push(
    vscode.commands.registerCommand('agentlab.acceptChanges', acceptChanges),
    vscode.commands.registerCommand('agentlab.rejectChanges', rejectChanges),
    vscode.commands.registerCommand('agentlab.restoreVersion', restoreVersion),
  );
  for (const glob of ['**/NOTES.md', '**/output/**/*.md']) {
    const watcher = vscode.workspace.createFileSystemWatcher(glob);
    const onFile = (uri) => refreshDiff(uri.fsPath);
    watcher.onDidChange(onFile);
    watcher.onDidCreate(onFile);
    watcher.onDidDelete(onFile);
    context.subscriptions.push(watcher);
  }
}

module.exports = { register, changesFor };
