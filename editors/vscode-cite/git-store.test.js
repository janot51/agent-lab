'use strict';

const { describe, it, before } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const store = require('./git-store');

function tmpRepo() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'agentlab-git-'));
  store.ensureStore(root);
  fs.writeFileSync(path.join(root, '.gitignore'), '# agent-lab : versionnage des Markdown de l\'affaire\n');
  fs.writeFileSync(path.join(root, 'NOTES.md'), '# v1\n');
  fs.mkdirSync(path.join(root, 'output'));
  fs.writeFileSync(path.join(root, 'output', 'note.md'), 'hello\n');
  return root;
}

const filesV1 = (root) => ({
  '.gitignore': fs.readFileSync(path.join(root, '.gitignore')),
  'NOTES.md': Buffer.from('# v1\n'),
  'output/note.md': Buffer.from('hello\n'),
});

describe('git-store', () => {
  let root;
  before(() => {
    root = tmpRepo();
    store.commitFiles(root, filesV1(root), 'avant edit NOTES.md', { now: 1000 });
  });

  it('commit puis relit NOTES.md et le journal', () => {
    const head = store.readHead(root);
    assert.match(head, /^[0-9a-f]{40}$/);
    assert.equal(store.readFileAt(root, head, 'NOTES.md').toString(), '# v1\n');
    assert.equal(store.firstCommit(root), head);
    const log = store.logFile(root, 'NOTES.md');
    assert.equal(log.length, 1);
    assert.equal(log[0].subject, 'avant edit NOTES.md');
  });

  it('un second commit n\'apparaît dans le journal du fichier que s\'il change', () => {
    fs.writeFileSync(path.join(root, 'NOTES.md'), '# v2\n');
    store.commitFiles(root, {
      '.gitignore': fs.readFileSync(path.join(root, '.gitignore')),
      'NOTES.md': Buffer.from('# v2\n'),
      'output/note.md': Buffer.from('hello\n'),
    }, 'avant edit NOTES.md', { now: 1001 });
    const log = store.logFile(root, 'NOTES.md');
    assert.equal(log.length, 2);
    assert.equal(log[0].blob.toString(), '# v2\n');
    assert.equal(store.logFile(root, 'output/note.md').length, 1);
    assert.equal(store.readFileAt(root, store.firstCommit(root), 'NOTES.md').toString(), '# v1\n');
  });

  it('saute un commit si l\'arbre est identique', () => {
    const isolated = tmpRepo();
    const files = filesV1(isolated);
    const sha1 = store.commitFiles(isolated, files, 'un', { now: 10 });
    const sha2 = store.commitFiles(isolated, files, 'deux', { now: 11 });
    assert.equal(sha1, sha2);
    assert.equal(store.readHead(isolated), sha1);
    fs.rmSync(isolated, { recursive: true, force: true });
  });

  it('enregistre une suppression', () => {
    const isolated = tmpRepo();
    fs.writeFileSync(path.join(isolated, 'output', 'gone.md'), 'bye\n');
    const first = store.commitFiles(isolated, {
      ...filesV1(isolated),
      'output/gone.md': Buffer.from('bye\n'),
    }, 'avec', { now: 20 });
    fs.rmSync(path.join(isolated, 'output', 'gone.md'));
    const second = store.commitFiles(isolated, filesV1(isolated), 'sans', { now: 21 });
    assert.notEqual(first, second);
    assert.equal(store.readFileAt(isolated, second, 'output/gone.md'), null);
    assert.equal(store.readFileAt(isolated, first, 'output/gone.md').toString(), 'bye\n');
    fs.rmSync(isolated, { recursive: true, force: true });
  });

  it('abandonne si le verrou est déjà pris', () => {
    const isolated = tmpRepo();
    const first = store.commitFiles(isolated, filesV1(isolated), 'base', { now: 30 });
    const lock = path.join(isolated, '.agentlab', 'refs', 'heads', 'master.lock');
    fs.writeFileSync(lock, '', { flag: 'wx' });
    const warnings = [];
    const sha = store.commitFiles(isolated, {
      ...filesV1(isolated),
      'NOTES.md': Buffer.from('# locked\n'),
    }, 'concurrent', {
      now: 31,
      lockRetries: 0,
      lockWaitMs: 0,
      sleep() {},
      onWarn: (m) => warnings.push(m),
    });
    assert.equal(sha, null);
    assert.equal(store.readHead(isolated), first);
    assert.equal(fs.existsSync(lock), true);
    assert.ok(warnings.includes(store.MSG_LOCK));
    fs.rmSync(isolated, { recursive: true, force: true });
  });
});
