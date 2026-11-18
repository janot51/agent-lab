'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const os = require('os');
const path = require('path');
const store = require('./git-store');
const repair = require('./case-ignore');

function tempCase() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'agentlab-ignore-js-'));
  fs.mkdirSync(path.join(root, '.agentlab', 'objects'), { recursive: true });
  fs.mkdirSync(path.join(root, '.agentlab', 'refs', 'heads'), { recursive: true });
  fs.writeFileSync(path.join(root, '.agentlab', 'HEAD'), 'ref: refs/heads/master\n');
  return root;
}

describe('case-ignore', () => {
  it('recrée le .gitignore commité après suppression', () => {
    const root = tempCase();
    try {
      const text = `${repair.GITIGNORE}`;
      fs.writeFileSync(path.join(root, '.gitignore'), text);
      fs.writeFileSync(path.join(root, 'NOTES.md'), '# v1\n');
      store.commitFiles(root, {
        '.gitignore': Buffer.from(text),
        'NOTES.md': Buffer.from('# v1\n'),
      }, 'avant edit NOTES.md');
      fs.rmSync(path.join(root, '.gitignore'));
      assert.equal(repair.repairCaseGitignore(root), true);
      assert.equal(fs.readFileSync(path.join(root, '.gitignore'), 'utf8'), text);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });

  it('écrit le gabarit quand seul le miroir reste', () => {
    const root = tempCase();
    try {
      const mirror = path.join(root, '.agentlab', 'agentlab-valide');
      fs.mkdirSync(mirror, { recursive: true });
      fs.writeFileSync(path.join(mirror, '.ok'), 'ok');
      assert.equal(repair.repairCaseGitignore(root), true);
      assert.equal(fs.readFileSync(path.join(root, '.gitignore'), 'utf8'), repair.GITIGNORE);
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });

  it('ne touche pas un dépôt sans marqueur ni miroir', () => {
    const root = tempCase();
    try {
      fs.writeFileSync(path.join(root, '.gitignore'), 'node_modules/\n');
      store.commitFiles(root, {
        '.gitignore': Buffer.from('node_modules/\n'),
      }, 'autre');
      fs.writeFileSync(path.join(root, '.gitignore'), 'node_modules/\n');
      assert.equal(repair.repairCaseGitignore(root), false);
      assert.equal(fs.readFileSync(path.join(root, '.gitignore'), 'utf8'), 'node_modules/\n');
    } finally {
      fs.rmSync(root, { recursive: true, force: true });
    }
  });
});
