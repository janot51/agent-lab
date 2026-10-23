'use strict';

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/**
 * @param {Record<string, { short: string }>} docs
 * @param {string} docId
 */
function docShort(docs, docId) {
  const entry = docs && docs[docId];
  return entry && entry.short ? entry.short : docId;
}

/**
 * @param {Record<string, { short: string }>} docs
 * @param {{ doc: string, page?: number | null, count?: number }} agg
 */
function aggBadge(docs, agg) {
  const short = docShort(docs, agg.doc);
  const page = agg.page != null ? ` p.${agg.page}` : '';
  const mult = agg.count && agg.count > 1 ? ` ×${agg.count}` : '';
  return `<span class="badge">${escapeHtml(short + page + mult)}</span>`;
}

/**
 * @param {Record<string, { short: string }>} docs
 * @param {{ raw: string, doc: string, page?: number | null, clickable?: boolean, inherited?: boolean }} cite
 */
function citeBadge(docs, cite) {
  const short = docShort(docs, cite.doc);
  const page = cite.page != null ? ` p.${cite.page}` : '';
  const prefix = cite.inherited ? '↑ ' : '';
  if (cite.clickable && cite.raw) {
    return (
      `<span class="cite${cite.inherited ? ' inherited' : ''}" data-cite="${escapeHtml(cite.raw)}" title="${escapeHtml(cite.raw)}">` +
      `${escapeHtml(prefix + short + page)}</span>`
    );
  }
  return `<span class="cite-static${cite.inherited ? ' inherited' : ''}">${escapeHtml(prefix + short + page)}</span>`;
}

/**
 * @param {object} node
 * @param {Record<string, { short: string }>} docs
 */
function nodeHtml(node, docs) {
  const parts = [`<span class="label">${escapeHtml(node.label)}</span>`];
  if (node.warn === 'sans_citation') {
    parts.push('<span class="warn">sans citation</span>');
  }
  const showAgg = node.kind === 'section' || node.kind === 'root';
  if (showAgg && Array.isArray(node.agg)) {
    for (const a of node.agg) {
      parts.push(aggBadge(docs, a));
    }
  }
  if (!showAgg && Array.isArray(node.cites) && node.cites.length) {
    for (const c of node.cites) {
      parts.push(citeBadge(docs, { ...c, inherited: node.inherited }));
    }
  }
  return parts.join(' ');
}

/**
 * @param {object} node
 * @param {Record<string, { short: string }>} docs
 * @returns {{ content: string, children: object[] }}
 */
function toMarkmapNode(node, docs) {
  const children = (node.children || []).map((ch) => toMarkmapNode(ch, docs));
  return {
    content: nodeHtml(node, docs),
    children,
  };
}

/**
 * @param {{ root: object, docs: Record<string, { short: string }> }} json
 */
function toMarkmap(json) {
  if (!json || !json.root) {
    return { content: '', children: [] };
  }
  return toMarkmapNode(json.root, json.docs || {});
}

/**
 * @param {object} node
 * @param {Set<string>} out
 */
function collectClickableCites(node, out) {
  if (!node) {
    return;
  }
  if (Array.isArray(node.cites)) {
    for (const c of node.cites) {
      if (c.clickable && c.raw) {
        out.add(c.raw);
      }
    }
  }
  for (const ch of node.children || []) {
    collectClickableCites(ch, out);
  }
}

/**
 * @param {{ root: object }} json
 * @returns {Set<string>}
 */
function clickableCiteSet(json) {
  const out = new Set();
  if (json && json.root) {
    collectClickableCites(json.root, out);
  }
  return out;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    escapeHtml,
    toMarkmap,
    toMarkmapNode,
    clickableCiteSet,
    citeBadge,
  };
} else {
  window.agentlabMap = {
    escapeHtml,
    toMarkmap,
    toMarkmapNode,
    clickableCiteSet,
  };
}
