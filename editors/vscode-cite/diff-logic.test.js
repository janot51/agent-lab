'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const diff = require('./diff-logic');
const cite = require('./cite-logic');

class Token {
  constructor(type, map, extra = {}) {
    this.type = type;
    this.map = map || null;
    this.attrs = null;
    this.hidden = false;
    Object.assign(this, extra);
  }

  attrGet(name) {
    const hit = (this.attrs || []).find((a) => a[0] === name);
    return hit ? hit[1] : null;
  }

  attrJoin(name, value) {
    const hit = (this.attrs || []).find((a) => a[0] === name);
    if (hit) {
      hit[1] = `${hit[1]} ${value}`;
    } else {
      this.attrs = this.attrs || [];
      this.attrs.push([name, value]);
    }
  }
}

const CITE = '[../extracts/ECSS-M-ST-10C_Rev.16March2009.pdf.md#page:24]';

/**
 * 0 # Titre
 * 1
 * 2 Responsivité 0.612 A/W CITE
 * 3
 * 4 - item a
 * 5 - item b
 * 6
 * 7 | a | b |
 * 8 |---|---|
 * 9 | 1 | 2 |
 */
function sampleTokens() {
  return [
    new Token('heading_open', [0, 1], { tag: 'h1' }),
    new Token('inline', [0, 1], { content: 'Titre' }),
    new Token('heading_close', null, { tag: 'h1' }),
    new Token('paragraph_open', [2, 3], { tag: 'p', attrs: [['class', 'code-line'], ['data-line', '2']] }),
    new Token('inline', [2, 3], { content: `Responsivité 0.612 A/W ${CITE}` }),
    new Token('paragraph_close', null, { tag: 'p' }),
    new Token('bullet_list_open', [4, 6], { tag: 'ul' }),
    new Token('list_item_open', [4, 5], { tag: 'li' }),
    new Token('paragraph_open', [4, 5], { tag: 'p', hidden: true }),
    new Token('inline', [4, 5], { content: 'item a' }),
    new Token('paragraph_close', null, { tag: 'p', hidden: true }),
    new Token('list_item_close', null, { tag: 'li' }),
    new Token('list_item_open', [5, 6], { tag: 'li' }),
    new Token('paragraph_open', [5, 6], { tag: 'p', hidden: true }),
    new Token('inline', [5, 6], { content: 'item b' }),
    new Token('paragraph_close', null, { tag: 'p', hidden: true }),
    new Token('list_item_close', null, { tag: 'li' }),
    new Token('bullet_list_close', null, { tag: 'ul' }),
    new Token('table_open', [7, 10], { tag: 'table' }),
    new Token('tr_open', [7, 8], { tag: 'tr' }),
    new Token('tr_close', null, { tag: 'tr' }),
    new Token('tr_open', [9, 10], { tag: 'tr' }),
    new Token('tr_close', null, { tag: 'tr' }),
    new Token('table_close', null, { tag: 'table' }),
  ];
}

function classOf(token) {
  return token.attrGet('class') || '';
}

/** Rendu minimal : balises ouvrantes avec attributs, inline via la règle cite. */
function fakeMd() {
  const docPath = 'C:/affaire/output/note.md';
  return {
    renderer: {
      render(tokens) {
        return tokens
          .map((t) => {
            if (t.type === 'inline') {
              const parts = t.content.split(CITE);
              return parts.join(cite.renderCitationLink('vscode', docPath, CITE, 24));
            }
            if (t.type.endsWith('_open') && !t.hidden) {
              const attrs = (t.attrs || []).map(([k, v]) => ` ${k}="${cite.escapeHtml(v)}"`).join('');
              return `<${t.tag}${attrs}>`;
            }
            return '';
          })
          .join('');
      },
    },
  };
}

describe('parseUnifiedDiff', () => {
  it('distingue ajout, modification et suppression', () => {
    const out = diff.parseUnifiedDiff(
      [
        'diff --git a/NOTES.md b/NOTES.md',
        '--- a/NOTES.md',
        '+++ b/NOTES.md',
        '@@ -3 +3 @@',
        '-ancien paragraphe',
        '+nouveau paragraphe',
        '@@ -6,0 +7,2 @@',
        '+ajout 1',
        '+ajout 2',
        '@@ -9,2 +10,0 @@',
        '-retire 1',
        '-retire 2',
        '\\ No newline at end of file',
      ].join('\r\n'),
    );
    assert.deepEqual(out.modified, [{ start: 2, end: 3, old: 'ancien paragraphe' }]);
    assert.deepEqual(out.added, [{ start: 6, end: 8 }]);
    assert.deepEqual(out.deleted, [{ at: 10, old: 'retire 1\nretire 2' }]);
  });

  it('une ligne remplacee suivie de lignes en plus : modifie puis ajoute', () => {
    const out = diff.parseUnifiedDiff('@@ -1 +1,3 @@\n-# Titre\n+# Titre v2\n+\n+Nouveau paragraphe\n');
    assert.deepEqual(out.modified, [{ start: 0, end: 1, old: '# Titre' }]);
    assert.deepEqual(out.added, [{ start: 1, end: 3 }]);
  });

  it('rend des listes vides sans diff', () => {
    assert.equal(diff.hasChanges(diff.parseUnifiedDiff('')), false);
  });
});

describe('diffLines', () => {
  it('rend le meme resultat que git diff -U0 sur un cas mixte', () => {
    const before = ['# T', '', 'a', 'b', 'c', '', 'd', 'e'].join('\n');
    const after = ['# T', '', 'a', 'B', 'c', 'c2', '', 'e'].join('\r\n');
    const out = diff.diffLines(before, after);
    assert.deepEqual(out.modified, [{ start: 3, end: 4, old: 'b' }]);
    assert.deepEqual(out.added, [{ start: 5, end: 6 }]);
    assert.deepEqual(out.deleted, [{ at: 7, old: 'd' }]);
  });

  it('ignore BOM et fins de ligne', () => {
    assert.equal(diff.hasChanges(diff.diffLines('\uFEFFa\nb\n', 'a\r\nb\r\n')), false);
  });

  it('vide un chapitre', () => {
    const out = diff.diffLines('## D\n\n- x\n- y\n\n## C\n', '## D\n\n## C\n');
    assert.deepEqual(out.deleted, [{ at: 2, old: '- x\n- y\n' }]);
  });
});

describe('computeMarks', () => {
  it('marque le paragraphe modifie avec son ancien texte', () => {
    const tokens = sampleTokens();
    const marks = diff.computeMarks(tokens, {
      added: [],
      modified: [{ start: 2, end: 3, old: 'Responsivité 0.5 A/W' }],
      deleted: [],
    });
    const entry = marks.get(tokens[3]);
    assert.deepEqual(entry.cls, ['agentlab-modified']);
    assert.match(entry.title[0], /^Avant : Responsivité 0\.5 A\/W/);
    assert.equal(marks.size, 1);
  });

  it("remonte a l'element de liste compacte", () => {
    const tokens = sampleTokens();
    const marks = diff.computeMarks(tokens, {
      added: [{ start: 5, end: 6 }],
      modified: [],
      deleted: [],
    });
    assert.deepEqual(marks.get(tokens[12]).cls, ['agentlab-added']);
    assert.equal(marks.has(tokens[13]), false);
    assert.equal(marks.has(tokens[6]), false);
  });

  it('marque une ligne de tableau, pas le tableau', () => {
    const tokens = sampleTokens();
    const marks = diff.computeMarks(tokens, {
      added: [{ start: 9, end: 10 }],
      modified: [],
      deleted: [],
    });
    assert.deepEqual([...marks.keys()], [tokens[21]]);
  });

  it('pose la suppression sur le bloc suivant, ou le dernier en fin de fichier', () => {
    const tokens = sampleTokens();
    const marks = diff.computeMarks(tokens, {
      added: [],
      modified: [],
      deleted: [{ at: 1, old: 'texte retire' }, { at: 40, old: 'fin retiree' }],
    });
    assert.deepEqual(marks.get(tokens[3]).cls, ['agentlab-deleted-before']);
    assert.equal(marks.get(tokens[3]).title[0], 'Supprimé : texte retire');
    assert.deepEqual(marks.get(tokens[21]).cls, ['agentlab-deleted-after']);
  });

  it('une ligne vide ajoutee entre deux blocs marque le bloc suivant', () => {
    const tokens = sampleTokens();
    const marks = diff.computeMarks(tokens, {
      added: [{ start: 3, end: 4 }],
      modified: [],
      deleted: [],
    });
    assert.deepEqual([...marks.keys()], [tokens[7]]);
    assert.deepEqual(marks.get(tokens[7]).cls, ['agentlab-added-before']);
  });

  it('un commentaire HTML modifie marque le bloc suivant', () => {
    const tokens = [
      new Token('html_block', [0, 1], { content: '<!-- vide -->\n' }),
      new Token('heading_open', [2, 3], { tag: 'h2' }),
    ];
    const marks = diff.computeMarks(tokens, {
      added: [],
      modified: [{ start: 0, end: 1, old: '- decision' }],
      deleted: [],
    });
    assert.deepEqual(marks.get(tokens[1]).cls, ['agentlab-modified-before']);
    assert.equal(marks.get(tokens[1]).title[0], 'Avant : - decision');
  });

  it('fichier neuf : tout est ajoute', () => {
    const tokens = sampleTokens();
    const marks = diff.computeMarks(tokens, diff.wholeFileAdded());
    assert.equal(marks.size, 6);
  });
});

describe('parseFileLog / describeVersion', () => {
  it('lit le journal et ignore les lignes vides', () => {
    const out = diff.parseFileLog(
      "3de1b02aa\t2026-10-22 18:29:56\tavant edit NOTES.md\r\n\r\n1ef4803bb\t2026-10-22 18:20:00\tvalide par l'utilisateur\n",
    );
    assert.equal(out.length, 2);
    assert.deepEqual(out[0], { hash: '3de1b02aa', date: '2026-10-22 18:29:56', subject: 'avant edit NOTES.md' });
  });

  it('nomme les versions pour le choix', () => {
    assert.equal(diff.describeVersion("valide par l'utilisateur"), 'version validée');
    assert.equal(diff.describeVersion('avant edit NOTES.md'), 'état juste avant edit NOTES.md');
  });
});

describe('installDiffPlugin', () => {
  it('laisse passer un moteur incomplet', () => {
    const broken = {};
    assert.equal(diff.installDiffPlugin(broken, () => null), broken);
  });

  it('sans changement, le rendu est identique', () => {
    const plain = fakeMd().renderer.render(sampleTokens());
    const md = diff.installDiffPlugin(fakeMd(), () => null);
    assert.equal(md.renderer.render(sampleTokens(), {}, {}), plain);
  });

  it('garde le lien de citation intact dans un paragraphe modifie', () => {
    const tokens = sampleTokens();
    const plain = fakeMd().renderer.render(sampleTokens());
    const md = diff.installDiffPlugin(fakeMd(), () => ({
      added: [],
      modified: [{ start: 2, end: 3, old: 'avant' }],
      deleted: [],
    }));
    const html = md.renderer.render(tokens, {}, { currentDocument: 'C:/affaire/output/note.md' });
    const link = cite.renderCitationLink('vscode', 'C:/affaire/output/note.md', CITE, 24);
    assert.ok(plain.includes(link));
    assert.ok(html.includes(link));
    assert.ok(html.includes('<p class="code-line agentlab-modified" data-line="2" title="Avant : avant">'));
    assert.equal(html.replace(' agentlab-modified', '').replace(' title="Avant : avant"', ''), plain);
  });

  it('retire les marques apres le rendu (jetons en cache)', () => {
    const tokens = sampleTokens();
    const md = diff.installDiffPlugin(fakeMd(), () => diff.wholeFileAdded());
    md.renderer.render(tokens, {}, {});
    assert.deepEqual(tokens[3].attrs, [['class', 'code-line'], ['data-line', '2']]);
    assert.equal(tokens[0].attrs, null);
    assert.equal(classOf(tokens[12]), '');
  });

  it('une erreur de calcul ne casse pas le rendu', () => {
    const plain = fakeMd().renderer.render(sampleTokens());
    const md = diff.installDiffPlugin(fakeMd(), () => {
      throw new Error('boom');
    });
    assert.equal(md.renderer.render(sampleTokens(), {}, {}), plain);
  });
});
