'use strict';

const vscode = require('vscode');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const logic = require('./cite-logic');
const diffLogic = require('./diff-logic');
const mapLogic = require('./media/map-logic');
const versions = require('./versions');

const URI_PATH = '/open';

/** @type {Map<string, { panel: import('vscode').WebviewPanel, clickable: Set<string>, docPath: string }>} */
const noteMapPanels = new Map();

/** @type {string | null} */
let lastOutputMarkdownPath = null;

/**
 * @param {import('vscode').Tab | undefined} tab
 * @returns {string | null}
 */
function fsPathFromTab(tab) {
  if (!tab || !tab.input || typeof tab.input !== 'object') {
    return null;
  }
  const input = tab.input;
  if (input.uri && input.uri.fsPath) {
    return input.uri.fsPath;
  }
  return null;
}

/**
 * @param {import('vscode').Uri | import('vscode').TextDocument | string | undefined} resource
 * @returns {string | null}
 */
function resolveOutputMarkdownPath(resource) {
  const candidates = [];
  if (resource instanceof vscode.Uri) {
    candidates.push(resource.fsPath);
  } else if (typeof resource === 'string') {
    candidates.push(resource);
  } else if (resource && resource.uri && resource.uri.fsPath) {
    candidates.push(resource.uri.fsPath);
  }
  const active = vscode.window.activeTextEditor;
  if (active) {
    candidates.push(active.document.uri.fsPath);
  }
  for (const ed of vscode.window.visibleTextEditors) {
    candidates.push(ed.document.uri.fsPath);
  }
  const groups = vscode.window.tabGroups;
  const activeTab = groups.activeTabGroup && groups.activeTabGroup.activeTab;
  const activeTabPath = fsPathFromTab(activeTab);
  if (activeTabPath) {
    candidates.push(activeTabPath);
  }
  for (const group of groups.all) {
    for (const tab of group.tabs) {
      const p = fsPathFromTab(tab);
      if (p) {
        candidates.push(p);
      }
    }
  }
  if (lastOutputMarkdownPath) {
    candidates.push(lastOutputMarkdownPath);
  }
  return logic.pickOutputMarkdownDoc(candidates);
}

function rememberOutputMarkdown(docPath) {
  if (docPath && logic.isOutputMarkdownDoc(docPath)) {
    lastOutputMarkdownPath = path.resolve(docPath);
  }
}

/**
 * @returns {string | undefined}
 */
function resolveAgentLabHome() {
  const fromConfig = vscode.workspace.getConfiguration('agentlab').get('home', '');
  if (fromConfig && String(fromConfig).trim()) {
    return path.resolve(String(fromConfig).trim());
  }
  if (process.env.AGENT_LAB_HOME && String(process.env.AGENT_LAB_HOME).trim()) {
    return path.resolve(process.env.AGENT_LAB_HOME.trim());
  }
  if (process.platform === 'win32') {
    try {
      const { execFileSync } = require('child_process');
      const out = execFileSync(
        'powershell.exe',
        [
          '-NoProfile',
          '-Command',
          "[Environment]::GetEnvironmentVariable('AGENT_LAB_HOME','User')",
        ],
        { encoding: 'utf8', windowsHide: true },
      ).trim();
      if (out) {
        return path.resolve(out);
      }
    } catch {
      /* ignore */
    }
  }
  return undefined;
}

/**
 * @returns {{ home: string, pythonExe: string } | null}
 */
function pythonExeForHome(home) {
  if (process.platform === 'win32') {
    return path.join(home, '.venv', 'Scripts', 'python.exe');
  }
  return path.join(home, '.venv', 'bin', 'python');
}

function resolveHarness() {
  const home = resolveAgentLabHome();
  if (!home) {
    vscode.window.showErrorMessage(
      'agent-lab cite : AGENT_LAB_HOME introuvable. Relance install.ps1 puis rouvre VS Code.',
    );
    return null;
  }
  const pythonExe = pythonExeForHome(home);
  if (!logic.isPathInside(pythonExe, home)) {
    vscode.window.showErrorMessage('agent-lab cite : chemins harness refusés.');
    return null;
  }
  return { home, pythonExe };
}

/** @type {{ home: string, pythonExe: string } | null | undefined} */
let harnessQuietCache;
/** @type {boolean} */
let harnessQuietFailed = false;

/**
 * Résolution harness sans message d'erreur (mémorisée).
 * @returns {{ home: string, pythonExe: string } | null}
 */
function resolveHarnessQuiet() {
  if (harnessQuietCache) {
    return harnessQuietCache;
  }
  if (harnessQuietFailed) {
    return null;
  }
  const home = resolveAgentLabHome();
  if (!home) {
    harnessQuietFailed = true;
    return null;
  }
  const pythonExe = pythonExeForHome(home);
  if (!logic.isPathInside(pythonExe, home)) {
    harnessQuietFailed = true;
    return null;
  }
  harnessQuietCache = { home, pythonExe };
  return harnessQuietCache;
}

/** @type {Map<string, { tips: object }>} */
const citeTipsCache = new Map();
/** @type {Map<string, boolean>} */
const citeTipsPending = new Map();

/**
 * @param {string} docPath
 * @param {string} cacheKey
 */
async function refreshCiteTips(docPath, cacheKey) {
  const resolved = path.resolve(docPath);
  const caseRoot = logic.caseRootFromOutputDoc(resolved);
  const harness = resolveHarnessQuiet();
  const empty = { cites: [], sources: [] };
  if (!caseRoot || !harness) {
    citeTipsCache.set(cacheKey, { tips: empty });
    citeTipsPending.delete(resolved);
    return;
  }
  const script = path.join(harness.home, 'scripts', 'cite_render.py');
  if (!logic.isPathInside(script, harness.home)) {
    citeTipsCache.set(cacheKey, { tips: empty });
    citeTipsPending.delete(resolved);
    return;
  }
  const args = [script, '--file', resolved, '--root', caseRoot, '--json'];
  const { code, stdout } = await runScript(harness.pythonExe, args);
  let tips = empty;
  if (code === 0) {
    try {
      tips = JSON.parse(stdout);
    } catch {
      tips = empty;
    }
  }
  citeTipsCache.set(cacheKey, { tips });
  citeTipsPending.delete(resolved);
  try {
    await vscode.commands.executeCommand('markdown.preview.refresh');
  } catch {
    /* ignore */
  }
}

/**
 * @param {unknown} currentDocument
 * @returns {object | null}
 */
function citeTipsFor(currentDocument) {
  const docPath = logic.documentFsPath(currentDocument);
  if (!docPath || !logic.isOutputMarkdownDoc(docPath) || logic.isRepriseDoc(docPath)) {
    return null;
  }
  const resolved = path.resolve(docPath);
  let mtime = 0;
  try {
    mtime = fs.statSync(resolved).mtimeMs;
  } catch {
    return null;
  }
  const cacheKey = `${resolved}\0${mtime}`;
  const hit = citeTipsCache.get(cacheKey);
  if (hit) {
    return hit.tips;
  }
  if (!citeTipsPending.has(resolved)) {
    citeTipsPending.set(resolved, true);
    refreshCiteTips(resolved, cacheKey);
  }
  return null;
}

/**
 * @param {string} pythonExe
 * @param {string[]} args
 * @returns {Promise<{ code: number, stdout: string, stderr: string }>}
 */
function runScript(pythonExe, args) {
  return new Promise((resolve) => {
    const child = spawn(pythonExe, args, { windowsHide: true });
    let stderr = '';
    let stdout = '';
    child.stdout?.on('data', (chunk) => {
      stdout += chunk;
    });
    child.stderr?.on('data', (chunk) => {
      stderr += chunk;
    });
    child.on('error', (err) => {
      resolve({ code: 1, stdout: '', stderr: err.message });
    });
    child.on('close', (code) => {
      resolve({ code: code ?? 1, stdout, stderr });
    });
  });
}

/**
 * @param {string} docPath
 * @param {string} cite
 */
async function openCitation(docPath, cite) {
  if (/[\r\n]/.test(cite) || /[\r\n]/.test(docPath)) {
    vscode.window.showErrorMessage('agent-lab cite : chemin ou citation refusé.');
    return;
  }
  if (!logic.isPdfCitation(cite)) {
    vscode.window.showErrorMessage('agent-lab cite : citation non reconnue.');
    return;
  }
  const resolvedDoc = path.resolve(docPath);
  if (!logic.isOutputMarkdownDoc(resolvedDoc)) {
    vscode.window.showErrorMessage('agent-lab cite : seuls les fichiers sous output/ sont pris en charge.');
    return;
  }
  const caseRoot = logic.caseRootFromOutputDoc(resolvedDoc);
  if (!caseRoot) {
    vscode.window.showErrorMessage('agent-lab cite : affaire introuvable.');
    return;
  }
  const harness = resolveHarness();
  if (!harness) {
    return;
  }
  const script = path.join(harness.home, 'scripts', 'open_source.py');
  if (!logic.isPathInside(script, harness.home)) {
    vscode.window.showErrorMessage('agent-lab cite : chemins harness refusés.');
    return;
  }
  if (!logic.isPathInside(resolvedDoc, caseRoot)) {
    vscode.window.showErrorMessage('agent-lab cite : brouillon hors affaire.');
    return;
  }
  const args = [script, '--cite', cite, '--root', caseRoot];
  const { code, stdout, stderr } = await runScript(harness.pythonExe, args);
  if (code !== 0) {
    const msg = (stderr || stdout || `code ${code}`).trim();
    vscode.window.showErrorMessage(`agent-lab cite : ${msg}`);
  }
}

/**
 * @param {vscode.Uri} uri
 */
async function handleOpenUri(uri) {
  if (uri.path !== URI_PATH && uri.path !== `${URI_PATH}/`) {
    return;
  }
  const doc = uri.query ? new URLSearchParams(uri.query).get('doc') : null;
  const cite = uri.query ? new URLSearchParams(uri.query).get('cite') : null;
  if (!doc || !cite) {
    vscode.window.showErrorMessage('agent-lab cite : paramètres doc ou cite manquants.');
    return;
  }
  await openCitation(doc, cite);
}

/**
 * @param {import('vscode').ExtensionContext} context
 * @param {string} docPath
 */
async function runNoteMapScript(docPath) {
  const resolvedDoc = path.resolve(docPath);
  const caseRoot = logic.caseRootFromOutputDoc(resolvedDoc);
  if (!caseRoot) {
    throw new Error('affaire introuvable');
  }
  const harness = resolveHarness();
  if (!harness) {
    throw new Error('harness absent');
  }
  const script = path.join(harness.home, 'scripts', 'note_map.py');
  if (!logic.isPathInside(script, harness.home)) {
    throw new Error('chemins harness refusés');
  }
  const args = [script, '--file', resolvedDoc, '--root', caseRoot, '--json'];
  const { code, stdout, stderr } = await runScript(harness.pythonExe, args);
  if (code !== 0) {
    throw new Error((stderr || stdout || `code ${code}`).trim());
  }
  return JSON.parse(stdout);
}

/**
 * @param {import('vscode').WebviewPanel} panel
 * @param {object} payload
 */
function updateNoteMapPanel(panel, payload) {
  const clickable = mapLogic.clickableCiteSet(payload);
  panel.webview.postMessage({ type: 'data', payload });
  return clickable;
}

/**
 * @param {import('vscode').Webview} webview
 * @param {import('vscode').Uri} extensionUri
 * @param {string} nonce
 */
function webviewHtml(webview, extensionUri, nonce) {
  const media = vscode.Uri.joinPath(extensionUri, 'media');
  const d3Uri = webview.asWebviewUri(vscode.Uri.joinPath(media, 'vendor', 'd3.min.js'));
  const mmUri = webview.asWebviewUri(vscode.Uri.joinPath(media, 'vendor', 'markmap-view.js'));
  const mapLogicUri = webview.asWebviewUri(vscode.Uri.joinPath(media, 'map-logic.js'));
  const noteMapUri = webview.asWebviewUri(vscode.Uri.joinPath(media, 'note-map.js'));
  const cssUri = webview.asWebviewUri(vscode.Uri.joinPath(media, 'note-map.css'));
  const csp = [
    "default-src 'none'",
    `img-src ${webview.cspSource} data:`,
    `style-src ${webview.cspSource} 'unsafe-inline'`,
    `script-src 'nonce-${nonce}'`,
  ].join('; ');
  return `<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8" />
  <meta http-equiv="Content-Security-Policy" content="${csp}">
  <link rel="stylesheet" href="${cssUri}">
</head>
<body>
  <div id="wrap"><svg id="markmap" class="markmap"></svg></div>
  <script nonce="${nonce}" src="${d3Uri}"></script>
  <script nonce="${nonce}" src="${mmUri}"></script>
  <script nonce="${nonce}" src="${mapLogicUri}"></script>
  <script nonce="${nonce}" src="${noteMapUri}"></script>
</body>
</html>`;
}

/**
 * @param {import('vscode').ExtensionContext} context
 * @param {import('vscode').Uri | import('vscode').TextDocument | string | undefined} resource
 */
async function showNoteMap(context, resource) {
  const docPath = resolveOutputMarkdownPath(resource);
  if (!docPath) {
    vscode.window.showErrorMessage(
      'agent-lab carte : ouvrez un fichier output/*.md dans l’éditeur (pas seulement l’aperçu), ou cliquez depuis l’onglet du fichier.',
    );
    return;
  }
  rememberOutputMarkdown(docPath);
  if (!logic.isOutputMarkdownDoc(docPath)) {
    vscode.window.showErrorMessage('agent-lab carte : seuls les fichiers sous output/ sont pris en charge.');
    return;
  }
  const key = path.resolve(docPath);
  const existing = noteMapPanels.get(key);
  if (existing) {
    existing.panel.reveal(vscode.ViewColumn.Beside);
    try {
      const payload = await runNoteMapScript(key);
      existing.clickable = updateNoteMapPanel(existing.panel, payload);
    } catch (err) {
      vscode.window.showErrorMessage(`agent-lab carte : ${err.message || err}`);
    }
    return;
  }
  const base = path.basename(docPath);
  const panel = vscode.window.createWebviewPanel(
    'agentlabNoteMap',
    `Carte : ${base}`,
    vscode.ViewColumn.Beside,
    {
      enableScripts: true,
      retainContextWhenHidden: true,
      localResourceRoots: [vscode.Uri.joinPath(context.extensionUri, 'media')],
    },
  );
  const nonce = crypto.randomBytes(16).toString('base64');
  panel.webview.html = webviewHtml(panel.webview, context.extensionUri, nonce);
  const entry = { panel, clickable: new Set(), docPath: key };
  noteMapPanels.set(key, entry);
  panel.onDidDispose(() => {
    noteMapPanels.delete(key);
  });
  panel.webview.onDidReceiveMessage(async (msg) => {
    if (!msg || msg.type !== 'open' || typeof msg.cite !== 'string') {
      return;
    }
    const cite = msg.cite;
    if (!logic.isPdfCitation(cite) || !entry.clickable.has(cite)) {
      vscode.window.showErrorMessage('agent-lab carte : citation refusée.');
      return;
    }
    await openCitation(key, cite);
  });
  try {
    const payload = await runNoteMapScript(key);
    entry.clickable = updateNoteMapPanel(panel, payload);
  } catch (err) {
    vscode.window.showErrorMessage(`agent-lab carte : ${err.message || err}`);
  }
}

/** @param {import('vscode').ExtensionContext} context */
function activate(context) {
  versions.register(context);

  context.subscriptions.push(
    vscode.window.registerUriHandler({
      handleUri: (uri) => handleOpenUri(uri),
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('agentlab.noteMap', (resource) => showNoteMap(context, resource)),
  );

  context.subscriptions.push(
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      if (editor) {
        rememberOutputMarkdown(editor.document.uri.fsPath);
      }
    }),
  );

  context.subscriptions.push(
    vscode.workspace.onDidOpenTextDocument((doc) => {
      rememberOutputMarkdown(doc.uri.fsPath);
    }),
  );

  context.subscriptions.push(
    vscode.workspace.onDidSaveTextDocument(async (saved) => {
      const key = path.resolve(saved.uri.fsPath);
      const entry = noteMapPanels.get(key);
      if (!entry) {
        return;
      }
      try {
        const payload = await runNoteMapScript(key);
        entry.clickable = updateNoteMapPanel(entry.panel, payload);
      } catch {
        /* ignore refresh errors on save */
      }
    }),
  );

  const uriScheme = vscode.env.uriScheme;

  function getCiteSettings() {
    const cfg = vscode.workspace.getConfiguration('agentlab');
    return {
      citeStyle: cfg.get('citeStyle', 'numero'),
      citeTooltipMax: cfg.get('citeTooltipMax', 300),
    };
  }

  return {
    extendMarkdownIt(md) {
      const withCite = logic.installCitePlugin(md, uriScheme, {
        getSettings: getCiteSettings,
        tipsFor: citeTipsFor,
      }) || md;
      return diffLogic.installDiffPlugin(withCite, versions.changesFor) || withCite;
    },
  };
}

function deactivate() {}

module.exports = {
  activate,
  deactivate,
  openCitation,
  resolveHarness,
  resolveHarnessQuiet,
  citeTipsFor,
  runScript,
};
