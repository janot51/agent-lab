'use strict';

/** Aligné sur la branche entre crochets de check_citations.py.
 * PDF : ouverture à la page. Bureautique : ouverture du fichier.
 * Un blanc ou des parenthèses dans le chemin restent dans le crochet.
 * L'aperçu accepte en plus `./`, `#page=N` et un `[n]` dans le nom
 * (copie Windows). Le crochet se ferme au premier `]` qui rééquilibre
 * le `[` ouvrant : une citation ne peut pas en avaler une suivante. */
const _OPEN_EXT = 'pdf|docx|doc|xlsx|xls|pptx|ppt';
const _REL_PREFIX = '(?:\\.\\./|\\./|\\.\\.\\\\|\\.\\\\)?';
const EXTRACT_PATH_RE = new RegExp(
  `^${_REL_PREFIX}extracts[/\\\\].+\\.(?:${_OPEN_EXT})\\.md$`,
  'i',
);
const SOURCE_PATH_RE = new RegExp(
  `^${_REL_PREFIX}sources[/\\\\].+\\.(?:${_OPEN_EXT})$`,
  'i',
);
const PAGE_SUFFIX_RE = /#page[:=](\d+)$/i;

function normalizePath(p) {
  return String(p || '').replace(/\\/g, '/');
}

/**
 * Premier crochet équilibré. Un `]` de `[n]` dans le nom ne le ferme pas.
 * @param {string} text depuis state.pos (doit commencer par '[')
 * @returns {string | null}
 */
function balancedBracket(text) {
  if (!text || text.charCodeAt(0) !== 0x5b) {
    return null;
  }
  let depth = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '\r' || c === '\n') {
      return null;
    }
    if (c === '[') {
      depth += 1;
    } else if (c === ']') {
      depth -= 1;
      if (depth === 0) {
        return text.slice(0, i + 1);
      }
    }
  }
  return null;
}

/**
 * @param {string} text depuis state.pos (doit commencer par '[')
 * @returns {{ text: string, page: number } | null}
 */
function matchPdfCitationAt(text) {
  const bracket = balancedBracket(text);
  if (!bracket) {
    return null;
  }
  const inner = bracket.slice(1, -1);
  const pageMatch = PAGE_SUFFIX_RE.exec(inner);
  if (!pageMatch) {
    return null;
  }
  const path = inner.slice(0, pageMatch.index);
  if (!EXTRACT_PATH_RE.test(path) && !SOURCE_PATH_RE.test(path)) {
    return null;
  }
  return { text: bracket, page: parseInt(pageMatch[1], 10) };
}

/**
 * @param {string} cite crochet complet
 */
function isPdfCitation(cite) {
  if (!cite || /[\r\n]/.test(cite)) {
    return false;
  }
  const hit = matchPdfCitationAt(cite);
  return !!hit && hit.text === cite;
}

function pageFromCitation(cite) {
  const hit = matchPdfCitationAt(cite);
  return hit ? hit.page : null;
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
  return /\.(?:docx|doc|xlsx|xls|pptx|ppt)(?:\.md)?#page[:=]\d+\]$/i.test(cite);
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
/**
 * @param {string} raw crochet complet ou chemin déjà nu
 * @returns {string} chemin sans préfixe relatif ni ancre de page
 */
function citationBody(raw) {
  let path = String(raw || '');
  if (path.startsWith('[') && path.endsWith(']')) {
    path = path.slice(1, -1);
  }
  path = normalizePath(path);
  if (path.startsWith('../')) {
    path = path.slice(3);
  } else if (path.startsWith('./')) {
    path = path.slice(2);
  }
  const lower = path.toLowerCase();
  const pageIdx = Math.max(lower.lastIndexOf('#page:'), lower.lastIndexOf('#page='));
  if (pageIdx !== -1) {
    path = path.slice(0, pageIdx);
  }
  return path;
}

function citeKey(raw) {
  const path = citationBody(raw);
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
  const path = citationBody(raw);
  if (path.toLowerCase().startsWith('sources/')) {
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

/**
 * @param {Array<object>} entries
 * @param {object | null} tips
 */
function renderSourcesTable(entries, tips) {
  if (!entries || !entries.length) {
    return '';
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
      if (numbered && numbered.length) {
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
    const label = `[${num} p.${page}]`;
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
  displayPathFromRaw,
  documentFsPath,
  installCitePlugin,
  isPathInside,
  pickOutputMarkdownDoc,
};
