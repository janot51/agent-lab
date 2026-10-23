'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const mapLogic = require('./media/map-logic');

const sample = {
  docs: { D1: { short: 'ECSS-M-ST-10C', path: 'extracts/x.pdf.md' } },
  root: {
    kind: 'root',
    label: 'Racine <test>',
    warn: null,
    agg: [{ doc: 'D1', page: 24, count: 2, raw: '[extracts/x.pdf.md#page:24]' }],
    cites: [],
    children: [
      {
        kind: 'item',
        label: 'Item',
        inherited: true,
        cites: [
          {
            raw: '[extracts/x.pdf.md#page:24]',
            doc: 'D1',
            page: 24,
            clickable: true,
          },
        ],
        children: [],
      },
      {
        kind: 'para',
        label: 'Calcul',
        inherited: false,
        cites: [
          {
            raw: '[../analysis/foo.py#calcul]',
            doc: 'D1',
            page: null,
            clickable: false,
          },
        ],
        children: [],
      },
    ],
  },
};

describe('toMarkmap', () => {
  it('échappe les chevrons dans le label', () => {
    const tree = mapLogic.toMarkmap(sample);
    assert.match(tree.content, /&lt;test&gt;/);
    assert.doesNotMatch(tree.content, /<test>/);
  });

  it('affiche le badge agrégat ×2', () => {
    const tree = mapLogic.toMarkmap(sample);
    assert.match(tree.content, /×2/);
  });

  it('marque une citation héritée', () => {
    const tree = mapLogic.toMarkmap(sample);
    const item = tree.children[0];
    assert.match(item.content, /class="cite inherited"/);
    assert.match(item.content, /data-cite="/);
  });

  it('calcul sans data-cite cliquable', () => {
    const tree = mapLogic.toMarkmap(sample);
    const para = tree.children[1];
    assert.match(para.content, /cite-static/);
    assert.doesNotMatch(para.content, /data-cite="/);
  });
});

describe('clickableCiteSet', () => {
  it('inclut agg et cites cliquables', () => {
    const set = mapLogic.clickableCiteSet(sample);
    assert.ok(set.has('[extracts/x.pdf.md#page:24]'));
    assert.equal(set.size, 1);
  });
});
