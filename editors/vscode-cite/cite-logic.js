'use strict';

/** Aligné sur la branche entre crochets de check_citations.py.
 * PDF : ouverture à la page. Bureautique : ouverture du fichier.
 * Un blanc ou des parenthèses dans le chemin restent dans le crochet. */
const _OPEN_EXT = 'pdf|docx|doc|xlsx|xls|pptx|ppt';
const PDF_CITE_PATTERNS = [
  new RegExp(
    `\\[(?:(?:\\.\\.\\/)|(?:\\.\\.\\\\))?extracts[/\\\\][^\\]\\r\\n]+?\\.(?:${_OPEN_EXT})\\.md#page:(\\d+)\\]`,
    'i',
  ),
  new RegExp(
    `\\[(?:(?:\\.\\.\\/)|(?:\\.\\.\\\\))?sources[/\\\\][^\\]\\r\\n]+?\\.(?:${_OPEN_EXT})#page:(\\d+)\\]`,
    'i',
  ),
];

function normalizePath(p) {
  return String(p || '').replace(/\\/g, '/');
}

/**
 * @param {string} text depuis state.pos (doit commencer par '[')
 * @returns {{ text: string, page: number } | null}
 */
function matchPdfCitationAt(text) {
  if (!text || text.charCodeAt(0) !== 0x5b) {
    return null;
  }
  for (const re of PDF_CITE_PATTERNS) {
    const m = re.exec(text);
    if (m && m.index === 0) {
      return { text: m[0], page: parseInt(m[1], 10) };
    }
  }
  return null;
}

/**
 * @param {string} cite crochet complet
 */
function isPdfCitation(cite) {
  if (!cite || /[\r\n]/.test(cite)) {
    return false;
  }
  return PDF_CITE_PATTERNS.some((re) => {
    const m = re.exec(cite);
    return m && m.index === 0 && m[0] === cite;
  });
}

function pageFromCitation(cite) {
  for (const re of PDF_CITE_PATTERNS) {
    const m = re.exec(cite);
    if (m) {
      return parseInt(m[1], 10);
    }
  }
  return null;
}

function isOutputMarkdownDoc(docPath) {
  const norm = normalizePath(docPath).toLowerCase();
  if (!norm.endsWith('.md')) {
    return false;
  }
  const marker = '/output/';
  const idx = norm.lastIndexOf(marker);
  if (idx === -1) {
    return false;
  }
  const after = norm.slice(idx + marker.length);
  return after.length > 0 && !after.endsWith('/');
}

/**
 * @param {string} docPath chemin absolu du brouillon
 * @returns {string | null} racine de l'affaire
 */
function caseRootFromOutputDoc(docPath) {
  const norm = normalizePath(docPath);
  const lower = norm.toLowerCase();
  const marker = '/output/';
  const idx = lower.lastIndexOf(marker);
  if (idx === -1) {
    return null;
  }
  return norm.slice(0, idx);
}

/**
 * @param {string} uriScheme vscode | vscode-insiders
 */
function buildOpenUri(uriScheme, docPath, cite) {
  const query = `doc=${encodeURIComponent(docPath)}&cite=${encodeURIComponent(cite)}`;
  return `${uriScheme}://agent-lab.cite/open?${query}`;
}

/**
 * @param {string} uriString
 * @returns {{ doc: string, cite: string } | null}
 */
function parseOpenQuery(uriString) {
  const qIndex = uriString.indexOf('?');
  if (qIndex === -1) {
    return null;
  }
  const params = new URLSearchParams(uriString.slice(qIndex + 1));
  const doc = params.get('doc');
  const cite = params.get('cite');
  if (!doc || !cite) {
    return null;
  }
  return { doc, cite };
}

function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/**
 * @param {string} uriScheme
 * @param {string} docPath
 * @param {string} cite
 * @param {number | null} page
 */
function isOfficeCitation(cite) {
  return /\.(?:docx|doc|xlsx|xls|pptx|ppt)(?:\.md)?#page:\d+\]$/i.test(cite);
}

function defaultCitationTitle(cite, page) {
  return isOfficeCitation(cite)
    ? 'Ouvrir le document'
    : (page ? `Ouvrir la page ${page}` : 'Ouvrir le PDF');
}

function renderCitationLink(uriScheme, docPath, cite, page) {
  if (!isOutputMarkdownDoc(docPath)) {
    return escapeHtml(cite);
  }
  const href = buildOpenUri(uriScheme, docPath, cite);
  const title = defaultCitationTitle(cite, page);
  return (
    `<a class="agentlab-cite" href="${escapeHtml(href)}" title="${escapeHtml(title)}">` +
    `${escapeHtml(cite)}</a>`
  );
}

/**
 * @param {string} raw crochet complet
 * @returns {string} clé canonique alignée sur cite_render.doc_key
 */
function citeKey(raw) {
  let path = String(raw || '');
  if (path.startsWith('[') && path.endsWith(']')) {
    path = path.slice(1, -1);
  }
  path = normalizePath(path);
  if (path.startsWith('../')) {
    path = path.slice(3);
  }
  const lower = path.toLowerCase();
  const pageIdx = lower.lastIndexOf('#page:');
  if (pageIdx !== -1) {
    path = path.slice(0, pageIdx);
  }
  const lowered = path.toLowerCase();
  if (lowered.startsWith('sources/')) {
    return `extracts/${path.slice('sources/'.length)}.md`.toLowerCase();
  }
  return lowered;
}

/**
 * @param {string[]} raws citations dans l'ordre du document
 * @returns {Array<{ raw: string, num: number, key: string, rank: number }>}
 */
function numberCitations(raws) {
  const keyToNum = new Map();
  const rawRank = new Map();
  let nextNum = 0;
  const out = [];
  for (const raw of raws) {
    const key = citeKey(raw);
    let num = keyToNum.get(key);
    if (num === undefined) {
      nextNum += 1;
      num = nextNum;
      keyToNum.set(key, num);
    }
    const rank = rawRank.get(raw) || 0;
    rawRank.set(raw, rank + 1);
    out.push({ raw, num, key, rank });
  }
  return out;
}

/**
 * @param {string} raw
 * @returns {string} chemin relatif d'affichage (casse du premier raw)
 */
function displayPathFromRaw(raw) {
  let path = String(raw || '');
  if (path.startsWith('[') && path.endsWith(']')) {
    path = path.slice(1, -1);
  }
  path = normalizePath(path);
  if (path.startsWith('../')) {
    path = path.slice(3);
  }
  const lower = path.toLowerCase();
  const pageIdx = lower.lastIndexOf('#page:');
  if (pageIdx !== -1) {
    path = path.slice(0, pageIdx);
  }
  if (lower.startsWith('sources/')) {
    return `extracts/${path.slice('sources/'.length)}.md`;
  }
  return path;
}

/**
 * @param {Array<object>} tokens jetons markdown-it
 */
function applyCitationNumbering(tokens) {
  const citeTokens = [];
  const raws = [];
  for (const block of tokens) {
    if (block.type !== 'inline' || !Array.isArray(block.children)) {
      continue;
    }
    for (const child of block.children) {
      if (child.type === 'agentlab_cite') {
        citeTokens.push(child);
        raws.push(child.content);
      }
    }
  }
  if (!citeTokens.length) {
    return null;
  }
  const numbered = numberCitations(raws);
  for (let i = 0; i < citeTokens.length; i++) {
    const entry = numbered[i];
    const prev = citeTokens[i].meta || {};
    citeTokens[i].meta = {
      page: prev.page != null ? prev.page : pageFromCitation(entry.raw),
      num: entry.num,
      rank: entry.rank,
      key: entry.key,
    };
  }
  return numbered;
}

/**
 * @param {Array<{ num: number, key: string, raw: string }>} numbered
 */
function buildSourceEntries(numbered) {
  const byNum = new Map();
  for (const entry of numbered) {
    let row = byNum.get(entry.num);
    if (!row) {
      row = {
        num: entry.num,
        key: entry.key,
        pages: new Set(),
        path: displayPathFromRaw(entry.raw),
      };
      byNum.set(entry.num, row);
    }
    const page = pageFromCitation(entry.raw);
    if (page != null) {
      row.pages.add(page);
    }
  }
  return [...byNum.values()]
    .sort((a, b) => a.num - b.num)
    .map((row) => ({
      num: row.num,
      key: row.key,
      pages: [...row.pages].sort((a, b) => a - b),
      path: row.path,
    }));
}

/**
 * @param {object | null} tips
 * @param {string} raw
 * @param {number} rank
 */
function findCiteTipEntry(tips, raw, rank) {
  if (!tips || !Array.isArray(tips.cites)) {
    return null;
  }
  const exact = tips.cites.find((e) => e.raw === raw && e.rank === rank);
  if (exact) {
    return exact;
  }
  return tips.cites.find((e) => e.raw === raw) || null;
}

/**
 * @param {object} entry entrée cite_render
 * @param {number} max
 */
function buildCiteTitle(entry, max) {
  const limit = Math.max(80, max || 300);
  const quote = entry.excerpt ? `« ${entry.excerpt} »` : '« »';
  let text = `[${entry.num}] ${entry.label || ''} · p.${entry.page} — ${quote}`;
  if (entry.a_confirmer) {
    text += ` ${entry.a_confirmer}`;
  }
  if (isOfficeCitation(entry.raw)) {
    text += ' — ouvre le document';
  }
  if (text.length <= limit) {
    return text;
  }
  let cut = text.slice(0, limit);
  const sp = cut.lastIndexOf(' ');
  if (sp > 0) {
    cut = cut.slice(0, sp);
  }
  return `${cut}…`;
}

/**
 * @param {string} docPath
 */
function isRepriseDoc(docPath) {
  const norm = normalizePath(docPath).toLowerCase();
  const marker = '/output/';
  const idx = norm.lastIndexOf(marker);
  if (idx === -1) {
    return false;
  }
  const after = norm.slice(idx + marker.length);
  return after.startsWith('reprise/') || after === 'reprise.md';
}

/** Marqueur du bloc Sources généré par sources_table.py (jumeau de cite_methods.py). */
const SOURCES_BLOCK_BEGIN_RE = /^<!-- agent-lab:sources debut(?: sha:[0-9a-f]{12})? -->\s*$/m;

/**
 * @param {string} src
 */
function hasGeneratedSourcesBlock(src) {
  return SOURCES_BLOCK_BEGIN_RE.test(String(src || ''));
}

/**
 * Statut affiché d'une ligne source_pages (jumeau de cite_render.status_cell).
 * @param {object} row
 */
function sourcePageStatus(row) {
  const status = String(row.status || '');
  if (row.resolved && row.resolved !== 'ok') {
    return `${status} (${row.resolved})`;
  }
  return status;
}

/**
 * Table document + page avec méthode et statut, puis légende, depuis cite_render --json.
 * @param {Array<object>} entries
 * @param {object} tips
 * @returns {string} '' si les numéros de tips ne correspondent pas à l'aperçu
 */
function renderSourcePagesTable(entries, tips) {
  const pages = tips && Array.isArray(tips.source_pages) ? tips.source_pages : [];
  if (!pages.length) {
    return '';
  }
  const want = new Set(entries.map((e) => e.num));
  const got = new Set(pages.map((r) => r.num));
  if (want.size !== got.size || [...want].some((n) => !got.has(n))) {
    return '';
  }
  const seen = new Set();
  const rows = pages.map((row) => {
    const first = !seen.has(row.num);
    seen.add(row.num);
    return (
      '<tr>' +
      `<td>${escapeHtml(String(row.num))}</td>` +
      `<td>${escapeHtml(String(row.label || ''))}</td>` +
      `<td>${escapeHtml(String(row.page))}</td>` +
      `<td>${escapeHtml(String(row.method_label || '—'))}</td>` +
      `<td>${escapeHtml(sourcePageStatus(row))}</td>` +
      `<td>${first ? escapeHtml(String(row.path || '')) : ''}</td>` +
      '</tr>'
    );
  });
  let html =
    '<table class="agentlab-sources">' +
    '<thead><tr><th>N°</th><th>Document</th><th>Page</th><th>Méthode</th><th>Statut</th><th>Chemin</th></tr></thead>' +
    `<tbody>${rows.join('')}</tbody></table>`;
  const legend = Array.isArray(tips.legend) ? tips.legend : [];
  const items = legend.map((e) => `${e.key} : ${e.text}`);
  if (pages.some((r) => r.status === 'à confirmer') && tips.asterisk_note) {
    items.push(String(tips.asterisk_note));
  }
  if (items.length) {
    html +=
      '<p class="agentlab-sources-legend-title"><strong>Légende</strong></p>' +
      `<ul class="agentlab-sources-legend">${items.map((t) => `<li>${escapeHtml(t)}</li>`).join('')}</ul>`;
  }
  return html;
}

/**
 * @param {Array<object>} entries
 * @param {object | null} tips
 */
function renderSourcesTable(entries, tips) {
  if (!entries || !entries.length) {
    return '';
  }
  const detailed = renderSourcePagesTable(entries, tips);
  if (detailed) {
    return detailed;
  }
  const rows = entries.map((entry) => {
    let label = '';
    if (tips && Array.isArray(tips.sources)) {
      const hit = tips.sources.find((s) => citeKey(s.path) === entry.key);
      if (hit && hit.label) {
        label = hit.label;
      }
    }
    if (!label) {
      const parts = normalizePath(entry.path).split('/');
      label = parts[parts.length - 1] || entry.path;
    }
    const pages = Array.isArray(entry.pages) ? entry.pages.join(', ') : String(entry.pages || '');
    return (
      '<tr>' +
      `<td>${escapeHtml(String(entry.num))}</td>` +
      `<td>${escapeHtml(label)}</td>` +
      `<td>${escapeHtml(pages)}</td>` +
      `<td>${escapeHtml(entry.path)}</td>` +
      '</tr>'
    );
  });
  return (
    '<table class="agentlab-sources">' +
    '<thead><tr><th>N°</th><th>Document</th><th>Pages</th><th>Chemin</th></tr></thead>' +
    `<tbody>${rows.join('')}</tbody></table>`
  );
}

function documentFsPath(currentDocument) {
  if (!currentDocument) {
    return '';
  }
  if (typeof currentDocument === 'string') {
    return currentDocument;
  }
  if (currentDocument.fsPath) {
    return currentDocument.fsPath;
  }
  if (currentDocument.path) {
    return currentDocument.path;
  }
  return String(currentDocument);
}

/**
 * Branche la règle sur l'instance markdown-it et la renvoie.
 * VS Code remplace son moteur par la valeur de retour : undefined casse
 * markdown/parse (lecture de `.block` sur undefined).
 * @param {object} md
 * @param {string} uriScheme
 * @returns {object}
 */
function installCitePlugin(md, uriScheme, options) {
  if (!md || !md.inline || !md.inline.ruler || !md.renderer) {
    return md;
  }
  const getSettings = options && typeof options.getSettings === 'function'
    ? options.getSettings
    : () => ({ citeStyle: 'numero', citeTooltipMax: 300 });
  const tipsFor = options && typeof options.tipsFor === 'function'
    ? options.tipsFor
    : () => null;

  md.inline.ruler.before('emphasis', 'agentlab_cite', function agentlabCiteRule(state, silent) {
    const hit = matchPdfCitationAt(state.src.slice(state.pos));
    if (!hit) {
      return false;
    }
    if (silent) {
      return true;
    }
    const token = state.push('agentlab_cite', '', 0);
    token.content = hit.text;
    token.meta = { page: hit.page };
    state.pos += hit.text.length;
    return true;
  });

  if (md.core && md.core.ruler) {
    md.core.ruler.push('agentlab_cite_number', (state) => {
      const numbered = applyCitationNumbering(state.tokens);
      // Le bloc généré par sources_table.py est déjà dans la note : pas de doublon.
      if (numbered && numbered.length && !hasGeneratedSourcesBlock(state.src)) {
        state.tokens.push({
          type: 'agentlab_sources',
          block: true,
          meta: { entries: buildSourceEntries(numbered) },
        });
      }
    });
  }

  md.renderer.rules.agentlab_cite = (tokens, idx, _options, env) => {
    const token = tokens[idx];
    const cite = token.content;
    const page = token.meta && token.meta.page != null
      ? token.meta.page
      : pageFromCitation(cite);
    const docPath = documentFsPath(env && env.currentDocument);
    const settings = getSettings();
    const citeStyle = settings.citeStyle || 'numero';
    const maxTip = Math.max(80, settings.citeTooltipMax || 300);
    const num = token.meta && token.meta.num;
    if (!num || citeStyle === 'chemin' || isRepriseDoc(docPath)) {
      return renderCitationLink(uriScheme, docPath, cite, page);
    }
    if (!isOutputMarkdownDoc(docPath)) {
      return escapeHtml(cite);
    }
    const href = buildOpenUri(uriScheme, docPath, cite);
    const tips = tipsFor(env && env.currentDocument);
    const rank = token.meta && token.meta.rank != null ? token.meta.rank : 0;
    const tipEntry = findCiteTipEntry(tips, cite, rank);
    const title = tipEntry
      ? buildCiteTitle({ ...tipEntry, num }, maxTip)
      : defaultCitationTitle(cite, page);
    const star = tipEntry && tipEntry.status === 'à confirmer' ? '*' : '';
    const label = `[${num} p.${page}${star}]`;
    return (
      `<a class="agentlab-cite agentlab-cite-num" href="${escapeHtml(href)}" title="${escapeHtml(title)}">` +
      `${escapeHtml(label)}</a>`
    );
  };

  md.renderer.rules.agentlab_sources = (tokens, idx, _options, env) => {
    const token = tokens[idx];
    const docPath = documentFsPath(env && env.currentDocument);
    const settings = getSettings();
    const citeStyle = settings.citeStyle || 'numero';
    if (citeStyle === 'chemin' || isRepriseDoc(docPath) || !isOutputMarkdownDoc(docPath)) {
      return '';
    }
    const entries = token.meta && token.meta.entries;
    const tips = tipsFor(env && env.currentDocument);
    return renderSourcesTable(entries, tips);
  };
  return md;
}

/**
 * @param {string} child chemin à vérifier
 * @param {string} parent racine autorisée
 */
/**
 * @param {string[]} candidates chemins absolus, ordre de priorité
 * @returns {string | null}
 */
function pickOutputMarkdownDoc(candidates) {
  if (!Array.isArray(candidates)) {
    return null;
  }
  for (const raw of candidates) {
    const p = String(raw || '').trim();
    if (p && isOutputMarkdownDoc(p)) {
      return p;
    }
  }
  return null;
}

function isPathInside(child, parent) {
  const c = normalizePath(child).toLowerCase();
  const p = normalizePath(parent).toLowerCase().replace(/\/$/, '');
  if (!p) {
    return false;
  }
  return c === p || c.startsWith(p + '/');
}

module.exports = {
  PDF_CITE_PATTERNS,
  normalizePath,
  matchPdfCitationAt,
  isPdfCitation,
  pageFromCitation,
  isOutputMarkdownDoc,
  caseRootFromOutputDoc,
  buildOpenUri,
  parseOpenQuery,
  escapeHtml,
  isOfficeCitation,
  defaultCitationTitle,
  renderCitationLink,
  citeKey,
  numberCitations,
  applyCitationNumbering,
  buildSourceEntries,
  buildCiteTitle,
  findCiteTipEntry,
  isRepriseDoc,
  renderSourcesTable,
  renderSourcePagesTable,
  hasGeneratedSourcesBlock,
  sourcePageStatus,
  displayPathFromRaw,
  documentFsPath,
  installCitePlugin,
  isPathInside,
  pickOutputMarkdownDoc,
};
