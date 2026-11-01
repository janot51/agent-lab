'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const logic = require('./cite-logic');

const ECSS =
  '[../extracts/ECSS-E-ST-10C-Rev.1(15February2017).pdf.md#page:21]';
const ECSS_UNDERSCORE =
  '[../extracts/ECSS-M-ST-10C_Rev.16March2009.pdf.md#page:24]';
const SOURCE = '[sources/spec.pdf#page:3]';
const XLSX = '[extracts/measures.xlsx.md#page:1]';
const DOCX_SPACES =
  '[../extracts/projet/3.Activités/2026/130. SRR DRE/extracts/0506-DRE_SRR_organisation_note_v1.1 (1).docx.md#page:1]';
const TXT = '[../extracts/note.txt.md#page:1]';
const CALC = '[../analysis/foo.py#calcul]';
const CNES_SPACES =
  '[../extracts/projet/1.Référence/020. DD/XIFU-DD-40000-00820-CNES Is2 XIFU DJD Vol6 Command Control.pdf.md#page:65]';

describe('matchPdfCitationAt', () => {
  it('accepte ECSS avec parentheses', () => {
    const hit = logic.matchPdfCitationAt(ECSS);
    assert.ok(hit);
    assert.equal(hit.page, 21);
    assert.equal(hit.text, ECSS);
  });

  it('accepte underscore dans le nom', () => {
    const hit = logic.matchPdfCitationAt(ECSS_UNDERSCORE);
    assert.ok(hit);
    assert.equal(hit.page, 24);
  });

  it('accepte sources PDF', () => {
    const hit = logic.matchPdfCitationAt(SOURCE);
    assert.ok(hit);
    assert.equal(hit.page, 3);
  });

  it('accepte espaces dans le chemin entre crochets', () => {
    const hit = logic.matchPdfCitationAt(CNES_SPACES);
    assert.ok(hit);
    assert.equal(hit.page, 65);
    assert.equal(hit.text, CNES_SPACES);
    assert.equal(logic.matchPdfCitationAt(CNES_SPACES.slice(1)), null);
  });

  it('accepte xlsx.md', () => {
    const hit = logic.matchPdfCitationAt(XLSX);
    assert.ok(hit);
    assert.equal(hit.page, 1);
    assert.equal(hit.text, XLSX);
  });

  it('accepte docx avec espaces et parentheses', () => {
    const hit = logic.matchPdfCitationAt(DOCX_SPACES);
    assert.ok(hit);
    assert.equal(hit.page, 1);
    assert.equal(hit.text, DOCX_SPACES);
    assert.equal(logic.isPdfCitation(DOCX_SPACES), true);
    assert.equal(logic.isOfficeCitation(DOCX_SPACES), true);
  });

  it('refuse txt.md', () => {
    assert.equal(logic.matchPdfCitationAt(TXT), null);
  });

  it('refuse calcul', () => {
    assert.equal(logic.matchPdfCitationAt(CALC), null);
  });

  it('exige le crochet initial', () => {
    assert.equal(logic.matchPdfCitationAt(ECSS.slice(1)), null);
  });

  it('trouve la citation au milieu d une phrase', () => {
    const para = `revue SRR [${ECSS_UNDERSCORE.slice(1, -1)}] fin.`;
    const idx = para.indexOf('[');
    const hit = logic.matchPdfCitationAt(para.slice(idx));
    assert.ok(hit);
    assert.equal(hit.text, ECSS_UNDERSCORE);
  });
});

describe('isPdfCitation', () => {
  it('valide le crochet entier', () => {
    assert.equal(logic.isPdfCitation(ECSS), true);
    assert.equal(logic.isPdfCitation(ECSS + ' '), false);
  });
});

describe('isOutputMarkdownDoc', () => {
  it('accepte output racine et sous-dossier', () => {
    assert.equal(
      logic.isOutputMarkdownDoc('C:/affaire/output/note_livrables.md'),
      true,
    );
    assert.equal(
      logic.isOutputMarkdownDoc('C:\\affaire\\output\\sous\\note.md'),
      true,
    );
  });

  it('refuse NOTES et extracts', () => {
    assert.equal(logic.isOutputMarkdownDoc('C:/affaire/NOTES.md'), false);
    assert.equal(logic.isOutputMarkdownDoc('C:/affaire/extracts/x.pdf.md'), false);
  });
});

describe('caseRootFromOutputDoc', () => {
  it('remonte au-dessus de output/', () => {
    assert.equal(
      logic.caseRootFromOutputDoc('C:/proj/160_tests/output/sous/note.md'),
      'C:/proj/160_tests',
    );
  });
});

describe('buildOpenUri / parseOpenQuery', () => {
  it('conserve #page dans la query', () => {
    const doc = 'C:/affaire/output/note.md';
    const uri = logic.buildOpenUri('vscode', doc, ECSS);
    assert.match(uri, /^vscode:\/\/agent-lab\.cite\/open\?/);
    const parsed = logic.parseOpenQuery(uri);
    assert.ok(parsed);
    assert.equal(parsed.doc, doc);
    assert.equal(parsed.cite, ECSS);
    assert.ok(parsed.cite.includes('#page:21'));
    assert.ok(uri.includes('%23page%3A21'));
  });
});

describe('renderCitationLink', () => {
  it('lie seulement sous output/', () => {
    const out = logic.renderCitationLink(
      'vscode',
      'C:/affaire/output/note_livrables_SRR.md',
      ECSS,
      21,
    );
    assert.match(out, /class="agentlab-cite"/);
    assert.match(out, /vscode:\/\/agent-lab\.cite\/open\?/);
    assert.ok(out.includes(ECSS));
    const plain = logic.renderCitationLink('vscode', 'C:/affaire/NOTES.md', ECSS, 21);
    assert.equal(plain, ECSS);
    assert.doesNotMatch(plain, /agentlab-cite/);
    const office = logic.renderCitationLink(
      'vscode',
      'C:/affaire/output/note.md',
      DOCX_SPACES,
      1,
    );
    assert.match(office, /class="agentlab-cite"/);
    assert.match(office, /Ouvrir le document/);
    assert.ok(office.includes('(1).docx.md'));
  });
});

describe('installCitePlugin', () => {
  it('renvoie la même instance markdown-it', () => {
    const md = {
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    const out = logic.installCitePlugin(md, 'vscode');
    assert.equal(out, md);
    assert.equal(typeof md.renderer.rules.agentlab_cite, 'function');
  });

  it('laisse passer un moteur incomplet', () => {
    const broken = {};
    assert.equal(logic.installCitePlugin(broken, 'vscode'), broken);
  });

  it('rend un lien seulement quand currentDocument est sous output', () => {
    let rule;
    const md = {
      inline: {
        ruler: {
          before(_name, _id, fn) {
            rule = fn;
          },
        },
      },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode');
    const cite = '[../extracts/ECSS-M-ST-10C_Rev.16March2009.pdf.md#page:24]';
    const src = `SRR ${cite} fin`;
    const state = {
      src,
      pos: src.indexOf('['),
      push(type) {
        const token = { type, content: '', meta: null };
        this.tokens.push(token);
        return token;
      },
      tokens: [],
    };
    assert.equal(rule(state, false), true);
    const html = md.renderer.rules.agentlab_cite(
      state.tokens,
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    assert.match(html, /class="agentlab-cite"/);
    assert.match(html, /%23page%3A24/);
    const plain = md.renderer.rules.agentlab_cite(
      state.tokens,
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/NOTES.md' } },
    );
    assert.equal(plain, cite);
    assert.equal(rule({ src: 'pas de citation', pos: 0 }, false), false);
  });
});

describe('isPathInside', () => {
  it('borne sous AGENT_LAB_HOME', () => {
    const home = 'C:/agent-lab';
    assert.equal(logic.isPathInside('C:/agent-lab/scripts/open_source.py', home), true);
    assert.equal(logic.isPathInside('C:/evil/open_source.py', home), false);
  });
});

describe('pickOutputMarkdownDoc', () => {
  it('choisit le premier output/*.md valide', () => {
    const picked = logic.pickOutputMarkdownDoc([
      'C:/affaire/NOTES.md',
      'C:/affaire/output/note.md',
    ]);
    assert.equal(picked, 'C:/affaire/output/note.md');
  });
});

describe('numérotation', () => {
  it('citeKey confond sources/X.pdf et extracts/X.pdf.md', () => {
    const a = logic.citeKey('[../sources/ECSS-M-ST-10-01C15November2008.pdf#page:13]');
    const b = logic.citeKey('[../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12]');
    const c = logic.citeKey(
      '[../SOURCES/ECSS-M-ST-10-01C15November2008.PDF#page:3]',
    );
    const d = logic.citeKey(
      '[..\\extracts\\spec_courte.pdf.md#page:5]',
    );
    assert.equal(a, 'extracts/ecss-m-st-10-01c15november2008.pdf.md');
    assert.equal(b, a);
    assert.equal(c, a);
    assert.equal(d, 'extracts/spec_courte.pdf.md');
  });

  it('numberCitations attribue 1, 2 et réutilise le numéro', () => {
    const raws = [
      '[../extracts/a.pdf.md#page:1]',
      '[../extracts/b.pdf.md#page:2]',
      '[../extracts/a.pdf.md#page:3]',
      '[../extracts/a.pdf.md#page:1]',
    ];
    const numbered = logic.numberCitations(raws);
    assert.deepEqual(
      numbered.map((e) => ({ num: e.num, rank: e.rank })),
      [
        { num: 1, rank: 0 },
        { num: 2, rank: 0 },
        { num: 1, rank: 0 },
        { num: 1, rank: 1 },
      ],
    );
  });

  const path = require('node:path');
  const fs = require('node:fs');
  const expectedPath = path.join(
    __dirname,
    '..',
    '..',
    'tests',
    'fixtures',
    'cite_render',
    'expected.json',
  );
  const fixtureRoot = path.join(
    __dirname,
    '..',
    '..',
    'tests',
    'fixtures',
    'cite_render',
  );
  const expected = JSON.parse(fs.readFileSync(expectedPath, 'utf8'));

  function scanCitationsInText(text) {
    const raws = [];
    for (let i = 0; i < text.length; i++) {
      if (text.charCodeAt(i) !== 0x5b) {
        continue;
      }
      const hit = logic.matchPdfCitationAt(text.slice(i));
      if (hit) {
        raws.push(hit.text);
      }
    }
    return raws;
  }

  it('même ensemble de citations que cite_render (expected.json)', () => {
    for (const [rel, note] of Object.entries(expected.notes)) {
      if (!note.js_scan) {
        continue;
      }
      const filePath = path.join(fixtureRoot, rel);
      const text = fs.readFileSync(filePath, 'utf8');
      const scanned = scanCitationsInText(text);
      const expectedRaws = note.cites.map((c) => c.raw);
      assert.deepEqual(scanned, expectedRaws, rel);
    }
  });

  it('mêmes numéros que cite_render (expected.json)', () => {
    for (const [rel, note] of Object.entries(expected.notes)) {
      if (!note.js_scan) {
        continue;
      }
      const filePath = path.join(fixtureRoot, rel);
      const text = fs.readFileSync(filePath, 'utf8');
      const scanned = scanCitationsInText(text);
      const numbered = logic.numberCitations(scanned);
      assert.deepEqual(
        numbered.map((e) => ({ raw: e.raw, num: e.num })),
        note.cites.map((c) => ({ raw: c.raw, num: c.num })),
        rel,
      );
    }
  });

  function runCoreNumberRule(tokens) {
    let coreFn;
    const md = {
      core: {
        ruler: {
          push(_name, fn) {
            coreFn = fn;
          },
        },
      },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode');
    assert.equal(typeof coreFn, 'function');
    coreFn({ tokens });
    return tokens;
  }

  it('moteur sans md.core : rendu actuel', () => {
    const cite = '[../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12]';
    const md = {
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode');
    const html = md.renderer.rules.agentlab_cite(
      [{ content: cite, meta: { page: 12 } }],
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    const legacy = logic.renderCitationLink(
      'vscode',
      'C:/affaire/output/note.md',
      cite,
      12,
    );
    assert.equal(html, legacy);
    assert.ok(html.includes(cite));
  });

  it('jeton sans meta.num : rendu actuel', () => {
    const cite = ECSS_UNDERSCORE;
    const md = {
      core: { ruler: { push() {} } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode');
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 24 } }],
      },
    ];
    runCoreNumberRule(tokens);
    const child = tokens[0].children[0];
    delete child.meta.num;
    const html = md.renderer.rules.agentlab_cite(
      [child],
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    const legacy = logic.renderCitationLink(
      'vscode',
      'C:/affaire/output/note.md',
      cite,
      24,
    );
    assert.equal(html, legacy);
  });

  it('citeStyle chemin : rendu actuel octet pour octet', () => {
    const cite = ECSS;
    const md = {
      core: { ruler: { push() {} } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'chemin', citeTooltipMax: 300 }),
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 21 } }],
      },
    ];
    runCoreNumberRule(tokens);
    const html = md.renderer.rules.agentlab_cite(
      tokens[0].children,
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    const legacy = logic.renderCitationLink(
      'vscode',
      'C:/affaire/output/note.md',
      cite,
      21,
    );
    assert.equal(html, legacy);
  });

  it('style numero : texte [n p.N] et href identique', () => {
    const cite = ECSS;
    const doc = 'C:/affaire/output/note_livrables_SRR.md';
    let coreFn;
    const md = {
      core: {
        ruler: {
          push(_name, fn) {
            coreFn = fn;
          },
        },
      },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 21 } }],
      },
    ];
    coreFn({ tokens });
    const html = md.renderer.rules.agentlab_cite(
      tokens[0].children,
      0,
      {},
      { currentDocument: { fsPath: doc } },
    );
    const legacy = logic.renderCitationLink('vscode', doc, cite, 21);
    const hrefFrom = (fragment) => {
      const m = fragment.match(/href="([^"]*)"/);
      return m ? m[1] : '';
    };
    assert.match(html, /\[1 p\.21\]/);
    assert.match(html, /agentlab-cite-num/);
    assert.equal(hrefFrom(html), hrefFrom(legacy));
  });

  it('ne numérote pas [W1] sur la ligne', () => {
    const line =
      '12,5 kg [../extracts/spec_courte.pdf.md#page:1] et 10 kg [W1].';
    const scanned = [];
    for (let i = 0; i < line.length; i++) {
      if (line.charCodeAt(i) !== 0x5b) {
        continue;
      }
      const hit = logic.matchPdfCitationAt(line.slice(i));
      if (hit) {
        scanned.push(hit.text);
      }
    }
    assert.deepEqual(scanned, ['[../extracts/spec_courte.pdf.md#page:1]']);
    assert.equal(logic.matchPdfCitationAt('[W1]'), null);
  });
});

describe('infobulle', () => {
  it('buildCiteTitle entoure le nombre de ‹ › et tronque à citeTooltipMax', () => {
    const entry = {
      raw: '[../extracts/x.pdf.md#page:1]',
      num: 1,
      label: 'ECSS',
      page: 12,
      excerpt: `The nominal ratio is ‹0.612› on this line. ${'mot '.repeat(40)}`,
      a_confirmer: '',
    };
    const full = logic.buildCiteTitle(entry, 300);
    assert.ok(full.includes('‹0.612›'));
    const short = logic.buildCiteTitle(entry, 80);
    assert.ok(short.length <= 81);
    assert.ok(short.endsWith('…'));
  });

  it('buildCiteTitle signale à confirmer (vlm)', () => {
    const entry = {
      raw: '[../extracts/x.pdf.md#page:2]',
      num: 2,
      label: 'spec',
      page: 2,
      excerpt: 'texte',
      a_confirmer: 'à confirmer (vlm)',
    };
    const title = logic.buildCiteTitle(entry, 300);
    assert.match(title, /à confirmer \(vlm\)/);
  });

  it('sans entrée de cache : title actuel', () => {
    const cite = ECSS;
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
      tipsFor: () => null,
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 21 } }],
      },
    ];
    coreFn({ tokens });
    const html = md.renderer.rules.agentlab_cite(
      tokens[0].children,
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    assert.match(html, /title="Ouvrir la page 21"/);
  });

  it('title échappé (<script>, ", &)', () => {
    const entry = {
      raw: '[../extracts/x.pdf.md#page:1]',
      num: 1,
      label: 'x',
      page: 1,
      excerpt: '<script>alert("a&b")</script>',
      a_confirmer: '',
    };
    const title = logic.buildCiteTitle(entry, 300);
    const html = `<a title="${logic.escapeHtml(title)}">`;
    assert.doesNotMatch(html, /<script>/);
    assert.ok(html.includes('&quot;'));
    assert.ok(html.includes('&amp;'));
  });

  it('document Office : ouvre le document', () => {
    const entry = {
      raw: DOCX_SPACES,
      num: 3,
      label: 'note',
      page: 1,
      excerpt: 'extrait',
      a_confirmer: '',
    };
    const title = logic.buildCiteTitle(entry, 300);
    assert.match(title, /— ouvre le document$/);
  });

  it('un changement de réglage est pris au rendu suivant sans recharger la fenêtre', () => {
    const cite = ECSS;
    let max = 300;
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    const entry = {
      raw: cite,
      rank: 0,
      num: 1,
      label: 'ECSS-E-ST-10C',
      page: 21,
      excerpt: 'A'.repeat(200),
      a_confirmer: '',
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: max }),
      tipsFor: () => ({ cites: [entry], sources: [] }),
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 21 } }],
      },
    ];
    coreFn({ tokens });
    const env = { currentDocument: { fsPath: 'C:/affaire/output/note.md' } };
    const longHtml = md.renderer.rules.agentlab_cite(tokens[0].children, 0, {}, env);
    max = 100;
    const shortHtml = md.renderer.rules.agentlab_cite(tokens[0].children, 0, {}, env);
    const titleFrom = (fragment) => {
      const m = fragment.match(/title="([^"]*)"/);
      return m ? m[1] : '';
    };
    assert.ok(titleFrom(longHtml).length > titleFrom(shortHtml).length);
  });

  it('jointure tips par clé : title et Sources suivent le numéro JS', () => {
    const cite = '[../extracts/ECSS-M-ST-10-01C15November2008.pdf.md#page:12]';
    const tips = {
      cites: [
        {
          raw: cite,
          rank: 0,
          num: 2,
          label: 'ECSS-M-ST-10-01C',
          page: 12,
          excerpt: 'extrait ECSS',
          a_confirmer: '',
        },
      ],
      sources: [
        {
          num: 1,
          label: 'spec courte',
          path: 'extracts/spec_courte.pdf.md',
        },
        {
          num: 2,
          label: 'ECSS-M-ST-10-01C',
          path: 'extracts/ECSS-M-ST-10-01C15November2008.pdf.md',
        },
      ],
    };
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
      tipsFor: () => tips,
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 12 } }],
      },
    ];
    coreFn({ tokens });
    const env = { currentDocument: { fsPath: 'C:/affaire/output/chiffres.md' } };
    const citeHtml = md.renderer.rules.agentlab_cite(
      tokens[0].children,
      0,
      {},
      env,
    );
    assert.match(citeHtml, /title="\[1\] ECSS-M-ST-10-01C/);
    const sourcesTok = tokens.find((t) => t.type === 'agentlab_sources');
    assert.ok(sourcesTok);
    const tableHtml = md.renderer.rules.agentlab_sources(
      tokens,
      tokens.indexOf(sourcesTok),
      {},
      env,
    );
    const firstRow = tableHtml.match(/<tbody><tr>(.*?)<\/tr>/);
    assert.ok(firstRow);
    assert.match(firstRow[1], /<td>1<\/td><td>ECSS-M-ST-10-01C<\/td>/);
  });

  it('agentlab_cite échappe excerpt et label dans le HTML rendu', () => {
    const cite = '[../extracts/injection.pdf.md#page:1]';
    const payload = '<script>alert("a&b")</script>';
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
      tipsFor: () => ({
        cites: [
          {
            raw: cite,
            rank: 0,
            num: 9,
            label: payload,
            page: 1,
            excerpt: payload,
            a_confirmer: '',
          },
        ],
        sources: [],
      }),
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 1 } }],
      },
    ];
    coreFn({ tokens });
    const html = md.renderer.rules.agentlab_cite(
      tokens[0].children,
      0,
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    assert.doesNotMatch(html, /<script>/);
    assert.doesNotMatch(html, /alert\("a&b"\)/);
    assert.ok(html.includes('&lt;script&gt;'));
    assert.ok(html.includes('&quot;'));
    assert.ok(html.includes('&amp;'));
  });
});

describe('sources', () => {
  function runCore(tokens) {
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
      tipsFor: () => null,
    });
    coreFn({ tokens });
    return { md, tokens };
  }

  it('jeton agentlab_sources sans map ni extrait', () => {
    const cite = ECSS;
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 21 } }],
      },
    ];
    runCore(tokens);
    const sources = tokens.find((t) => t.type === 'agentlab_sources');
    assert.ok(sources);
    assert.equal(sources.map, undefined);
    assert.ok(sources.meta.entries.length >= 1);
    const html = logic.renderSourcesTable(sources.meta.entries, null);
    assert.doesNotMatch(html, /‹/);
    assert.doesNotMatch(html, /«/);
  });

  it('absent sans citation numérotée', () => {
    const tokens = [{ type: 'paragraph_open' }, { type: 'paragraph_close' }];
    runCore(tokens);
    assert.equal(tokens.some((t) => t.type === 'agentlab_sources'), false);
  });

  it('ignoré par installDiffPlugin', () => {
    const diffLogic = require('./diff-logic');
    const sources = {
      type: 'agentlab_sources',
      block: true,
      meta: { entries: [{ num: 1, key: 'k', pages: [1], path: 'extracts/x.pdf.md' }] },
    };
    const tokens = [sources];
    const md = { renderer: { render() { return ''; } } };
    diffLogic.installDiffPlugin(md, () => ({
      added: [],
      modified: [{ start: 0, end: 1, old: 'a', new: 'b' }],
      deleted: [],
    }));
    md.renderer.render(tokens, {}, { currentDocument: 'C:/affaire/output/n.md' });
    assert.equal(sources.attrs, undefined);
  });

  it('agentlab_sources échappe le label dans le HTML rendu', () => {
    const payload = '<script>alert("a&b")</script>';
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    const cite = '[../extracts/injection.pdf.md#page:1]';
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
      tipsFor: () => ({
        cites: [],
        sources: [
          {
            num: 99,
            label: payload,
            path: 'extracts/injection.pdf.md',
          },
        ],
      }),
    });
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 1 } }],
      },
    ];
    coreFn({ tokens });
    const sourcesTok = tokens.find((t) => t.type === 'agentlab_sources');
    const html = md.renderer.rules.agentlab_sources(
      tokens,
      tokens.indexOf(sourcesTok),
      {},
      { currentDocument: { fsPath: 'C:/affaire/output/note.md' } },
    );
    assert.doesNotMatch(html, /<script>/);
    assert.doesNotMatch(html, /alert\("a&b"\)/);
    assert.ok(html.includes('&lt;script&gt;'));
    assert.ok(html.includes('&quot;'));
    assert.ok(html.includes('&amp;'));
  });
});

describe('reprise', () => {
  it('isRepriseDoc reconnaît output/reprise/ et output/REPRISE.md seulement', () => {
    assert.equal(logic.isRepriseDoc('C:/affaire/output/reprise/suivi.md'), true);
    assert.equal(logic.isRepriseDoc('C:/affaire/output/REPRISE.md'), true);
    assert.equal(logic.isRepriseDoc('C:/affaire/output/note.md'), false);
    assert.equal(logic.isRepriseDoc('C:/affaire/NOTES.md'), false);
  });

  it('output/reprise garde le rendu chemin sans Sources', () => {
    const cite = ECSS;
    let coreFn;
    const doc = 'C:/affaire/output/reprise/suivi.md';
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode');
    const tokens = [
      {
        type: 'inline',
        children: [{ type: 'agentlab_cite', content: cite, meta: { page: 21 } }],
      },
    ];
    coreFn({ tokens });
    const legacy = logic.renderCitationLink('vscode', doc, cite, 21);
    const html = md.renderer.rules.agentlab_cite(
      tokens[0].children,
      0,
      {},
      { currentDocument: { fsPath: doc } },
    );
    assert.equal(html, legacy);
    const sources = tokens.find((t) => t.type === 'agentlab_sources');
    if (sources) {
      const table = md.renderer.rules.agentlab_sources(
        tokens,
        tokens.indexOf(sources),
        {},
        { currentDocument: { fsPath: doc } },
      );
      assert.equal(table, '');
    }
  });
});

describe('sources : méthode, statut, légende', () => {
  const cite = '[../extracts/spec.pdf.md#page:3]';
  const tips = {
    cites: [
      { raw: cite, rank: 0, num: 1, label: 'spec', page: 3, excerpt: 'x', a_confirmer: 'à confirmer (vlm)', status: 'à confirmer' },
    ],
    sources: [{ num: 1, label: 'spec', path: 'extracts/spec.pdf.md' }],
    source_pages: [
      { num: 1, label: 'spec', page: 1, method_label: 'native', status: 'fiable', resolved: 'ok', path: 'extracts/spec.pdf.md' },
      { num: 1, label: 'spec', page: 3, method_label: 'vlm', status: 'à confirmer', resolved: 'ok', path: 'extracts/spec.pdf.md' },
      { num: 1, label: '<b>x</b>', page: 9, method_label: '—', status: 'non résolu', resolved: 'page absente', path: 'extracts/spec.pdf.md' },
    ],
    legend: [
      { key: 'native', text: 'texte lu directement dans le PDF, fiable' },
      { key: 'vlm', text: 'page lue par un modèle de vision, à confirmer sur la source' },
    ],
    asterisk_note: '* après un numéro de citation [n p.N*] (Word, PDF, aperçu) : valeur à confirmer sur la source.',
  };

  function plugin(tipsValue) {
    let coreFn;
    const md = {
      core: { ruler: { push(_n, fn) { coreFn = fn; } } },
      inline: { ruler: { before() {} } },
      renderer: { rules: {} },
    };
    logic.installCitePlugin(md, 'vscode', {
      getSettings: () => ({ citeStyle: 'numero', citeTooltipMax: 300 }),
      tipsFor: () => tipsValue,
    });
    return { md, core: (state) => coreFn(state) };
  }

  const env = { currentDocument: { fsPath: 'C:/affaire/output/note.md' } };

  it('une ligne par document et page, méthode, statut, légende', () => {
    const html = logic.renderSourcesTable([{ num: 1, key: 'k', pages: [1, 3, 9], path: 'extracts/spec.pdf.md' }], tips);
    assert.match(html, /<th>Méthode<\/th><th>Statut<\/th>/);
    assert.match(html, /<td>1<\/td><td>spec<\/td><td>1<\/td><td>native<\/td><td>fiable<\/td><td>extracts\/spec.pdf.md<\/td>/);
    assert.match(html, /<td>3<\/td><td>vlm<\/td><td>à confirmer<\/td><td><\/td>/);
    assert.match(html, /<td>non résolu \(page absente\)<\/td>/);
    assert.match(html, /<li>native : texte lu directement dans le PDF, fiable<\/li>/);
    assert.match(html, /<li>\* après un numéro de citation/);
    assert.doesNotMatch(html, /<b>x<\/b>/);
    assert.ok(html.includes('&lt;b&gt;x&lt;/b&gt;'));
  });

  it('numéros divergents : repli sur la table simple', () => {
    const html = logic.renderSourcesTable([{ num: 2, key: 'k', pages: [1], path: 'extracts/autre.pdf.md' }], tips);
    assert.doesNotMatch(html, /Méthode/);
    assert.match(html, /<th>Pages<\/th>/);
  });

  it('étiquette [n p.N*] pour une page à confirmer', () => {
    const { md, core } = plugin(tips);
    const tokens = [{ type: 'inline', children: [{ type: 'agentlab_cite', content: cite, meta: { page: 3 } }] }];
    core({ tokens, src: `x ${cite}\n` });
    const html = md.renderer.rules.agentlab_cite(tokens[0].children, 0, {}, env);
    assert.match(html, />\[1 p\.3\*\]<\/a>/);
  });

  it('pas d’astérisque sans statut à confirmer', () => {
    const fiable = { ...tips, cites: [{ ...tips.cites[0], status: 'fiable', a_confirmer: '' }] };
    const { md, core } = plugin(fiable);
    const tokens = [{ type: 'inline', children: [{ type: 'agentlab_cite', content: cite, meta: { page: 3 } }] }];
    core({ tokens, src: `x ${cite}\n` });
    const html = md.renderer.rules.agentlab_cite(tokens[0].children, 0, {}, env);
    assert.match(html, />\[1 p\.3\]<\/a>/);
  });

  it('bloc généré présent : pas de table virtuelle en double', () => {
    const { core } = plugin(tips);
    const tokens = [{ type: 'inline', children: [{ type: 'agentlab_cite', content: cite, meta: { page: 3 } }] }];
    const src = `x ${cite}\n\n<!-- agent-lab:sources debut sha:0123456789ab -->\n**Sources**\n<!-- agent-lab:sources fin -->\n`;
    core({ tokens, src });
    assert.equal(tokens.some((t) => t.type === 'agentlab_sources'), false);
    assert.equal(tokens[0].children[0].meta.num, 1);
  });

  it('marqueur cité en ligne : la table virtuelle reste', () => {
    const { core } = plugin(tips);
    const tokens = [{ type: 'inline', children: [{ type: 'agentlab_cite', content: cite, meta: { page: 3 } }] }];
    core({ tokens, src: `x ${cite} voir \`<!-- agent-lab:sources debut -->\`\n` });
    assert.equal(tokens.some((t) => t.type === 'agentlab_sources'), true);
  });
});
