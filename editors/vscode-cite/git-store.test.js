'use strict';

const { describe, it, before } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const store = require('./git-store');

function tmpRepo() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'agentlab-git-'));
  fs.mkdirSync(path.join(root, '.git', 'objects'), { recursive: true });
  fs.mkdirSync(path.join(root, '.git', 'refs', 'heads'), { recursive: true });
  fs.writeFileSync(path.join(root, '.git', 'HEAD'), 'ref: refs/heads/master\n');
  fs.writeFileSync(path.join(root, '.gitignore'), '# agent-lab : versionnage des Markdown de l\'affaire\n');
  fs.writeFileSync(path.join(root, 'NOTES.md'), '# v1\n');
  fs.mkdirSync(path.join(root, 'output'));
  fs.writeFileSync(path.join(root, 'output', 'note.md'), 'hello\n');
  return root;
}

describe('git-store', () => {
  let root;
  before(() => {
    root = tmpRepo();
    store.commitFiles(root, {
      '.gitignore': fs.readFileSync(path.join(root, '.gitignore')),
      'NOTES.md': Buffer.from('# v1\n'),
      'output/note.md': Buffer.from('hello\n'),
    }, 'avant edit NOTES.md');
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
      'NOTES.md': Buffer.from('# v2\n'),
      'output/note.md': Buffer.from('hello\n'),
    }, 'avant edit NOTES.md');
    const log = store.logFile(root, 'NOTES.md');
    assert.equal(log.length, 2);
    assert.equal(log[0].blob.toString(), '# v2\n');
    assert.equal(store.logFile(root, 'output/note.md').length, 1);
    assert.equal(store.readFileAt(root, store.firstCommit(root), 'NOTES.md').toString(), '# v1\n');
  });
});
