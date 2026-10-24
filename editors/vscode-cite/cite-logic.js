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

function renderCitationLink(uriScheme, docPath, cite, page) {
  if (!isOutputMarkdownDoc(docPath)) {
    return escapeHtml(cite);
  }
  const href = buildOpenUri(uriScheme, docPath, cite);
  const title = isOfficeCitation(cite)
    ? 'Ouvrir le document'
    : (page ? `Ouvrir la page ${page}` : 'Ouvrir le PDF');
  return (
    `<a class="agentlab-cite" href="${escapeHtml(href)}" title="${escapeHtml(title)}">` +
    `${escapeHtml(cite)}</a>`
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
function installCitePlugin(md, uriScheme) {
  if (!md || !md.inline || !md.inline.ruler || !md.renderer) {
    return md;
  }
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

  md.renderer.rules.agentlab_cite = (tokens, idx, _options, env) => {
    const token = tokens[idx];
    const cite = token.content;
    const page = token.meta && token.meta.page != null
      ? token.meta.page
      : pageFromCitation(cite);
    const docPath = documentFsPath(env && env.currentDocument);
    return renderCitationLink(uriScheme, docPath, cite, page);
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
  renderCitationLink,
  documentFsPath,
  installCitePlugin,
  isPathInside,
  pickOutputMarkdownDoc,
};
