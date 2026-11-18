import { describe, it } from "node:test"
import assert from "node:assert/strict"
import { createRequire } from "node:module"
import { spawn, spawnSync } from "node:child_process"
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, existsSync, renameSync, cpSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"
import { GITIGNORE, MARKER, repairCaseGitignore } from "./case-gitignore.mjs"
import {
  AUTHOR,
  CASE_IGNORE,
  MSG_BUSY,
  MSG_COEXIST,
  MSG_LOCK,
  MSG_PACKS,
  STORE_IGNORE,
  commitFiles,
  ensureStore,
  gitDir,
  logFile,
  migrateGitToAgentlab,
  parseCommit,
  readFileAt,
  readHead,
  readObject,
  snapshot,
  worktreeFiles,
} from "./lab-store.mjs"

const require = createRequire(import.meta.url)
const cjs = require("../../editors/vscode-cite/git-store.js")
const here = path.dirname(fileURLToPath(import.meta.url))
const esmUrl = pathToFileURL(path.join(here, "lab-store.mjs")).href
const cjsPath = path.join(here, "..", "..", "editors", "vscode-cite", "git-store.js")
const versionsJs = path.join(here, "..", "..", "editors", "vscode-cite", "versions.js")
const labVersionsTs = path.join(here, "lab-versions.ts")

function tmpCase() {
  return mkdtempSync(path.join(tmpdir(), "agentlab-store-"))
}

function seedWorktree(root) {
  writeFileSync(path.join(root, ".gitignore"), GITIGNORE)
  writeFileSync(path.join(root, "NOTES.md"), "# v1\n")
  mkdirSync(path.join(root, "output"))
  writeFileSync(path.join(root, "output", "note.md"), "hello\n")
}

function filesV1(root) {
  return {
    ".gitignore": readFileSync(path.join(root, ".gitignore")),
    "NOTES.md": Buffer.from("# v1\n"),
    "output/note.md": Buffer.from("hello\n"),
  }
}

function configText(dir) {
  try {
    return readFileSync(path.join(dir, "config"), "utf8")
  } catch {
    return ""
  }
}

function hasGcAuto(dir) {
  const text = configText(dir)
  return /\[gc\]/.test(text) && /auto\s*=\s*0/.test(text)
}

function sleepMs(ms) {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms)
}

function moveDir(src, dest) {
  let last = null
  for (let i = 0; i < 8; i++) {
    try {
      renameSync(src, dest)
      return
    } catch (err) {
      last = err
      sleepMs(40 * (i + 1))
    }
  }
  cpSync(src, dest, { recursive: true })
  for (let i = 0; i < 8; i++) {
    try {
      rmSync(src, { recursive: true, force: true })
      return
    } catch {
      sleepMs(40 * (i + 1))
    }
  }
  throw last
}

function oursGitFromStore(root, extra = {}) {
  seedWorktree(root)
  ensureStore(root)
  if (extra.config) writeFileSync(path.join(gitDir(root), "config"), extra.config)
  commitFiles(root, filesV1(root), "init", { now: 1, author: extra.author })
  const dest = path.join(root, ".git")
  moveDir(gitDir(root), dest)
  return dest
}

function history(mod, root) {
  const shas = []
  let sha = mod.readHead(root)
  const seen = new Set()
  while (sha && !seen.has(sha)) {
    seen.add(sha)
    shas.push(sha)
    const obj = mod.readObject(root, sha)
    if (!obj || obj.type !== "commit") break
    sha = mod.parseCommit(obj.body).parents[0]
  }
  return shas
}

function hasRg() {
  const r = spawnSync("rg", ["--version"], { encoding: "utf8", windowsHide: true })
  return r.status === 0
}

describe("lab-store", () => {
  it("ensureStore pose .agentlab, .ignore * et gc.auto=0", () => {
    const root = tmpCase()
    try {
      ensureStore(root)
      const dir = gitDir(root)
      assert.equal(existsSync(path.join(dir, "objects")), true)
      assert.equal(readFileSync(path.join(dir, "HEAD"), "utf8"), "ref: refs/heads/master\n")
      assert.equal(readFileSync(path.join(dir, ".ignore"), "utf8"), STORE_IGNORE)
      assert.equal(readFileSync(path.join(root, ".ignore"), "utf8"), CASE_IGNORE)
      assert.equal(hasGcAuto(dir), true)
      assert.equal(existsSync(path.join(root, ".git")), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("commit, journal, skip identique", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      ensureStore(root)
      const sha1 = commitFiles(root, filesV1(root), "avant edit NOTES.md", { now: 1000 })
      assert.match(sha1, /^[0-9a-f]{40}$/)
      assert.equal(readFileAt(root, sha1, "NOTES.md").toString(), "# v1\n")
      assert.equal(logFile(root, "NOTES.md").length, 1)
      const sha2 = commitFiles(root, filesV1(root), "encore", { now: 1001 })
      assert.equal(sha1, sha2)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("un fichier supprimé n'est plus dans l'arbre suivant", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      writeFileSync(path.join(root, "output", "gone.md"), "bye\n")
      ensureStore(root)
      const first = commitFiles(
        root,
        { ...filesV1(root), "output/gone.md": Buffer.from("bye\n") },
        "avec",
        { now: 20 },
      )
      rmSync(path.join(root, "output", "gone.md"))
      const second = commitFiles(root, filesV1(root), "sans", { now: 21 })
      assert.notEqual(first, second)
      assert.equal(readFileAt(root, second, "output/gone.md"), null)
      assert.equal(readFileAt(root, first, "output/gone.md").toString(), "bye\n")
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("verrou déjà pris : abandon, ref inchangée", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      ensureStore(root)
      const first = commitFiles(root, filesV1(root), "base", { now: 30 })
      const lock = path.join(root, ".agentlab", "refs", "heads", "master.lock")
      writeFileSync(lock, "", { flag: "wx" })
      const warnings = []
      const sha = commitFiles(
        root,
        { ...filesV1(root), "NOTES.md": Buffer.from("# locked\n") },
        "concurrent",
        { now: 31, lockRetries: 0, lockWaitMs: 0, sleep() {}, onWarn: (m) => warnings.push(m) },
      )
      assert.equal(sha, null)
      assert.equal(readHead(root), first)
      assert.equal(existsSync(lock), true)
      assert.ok(warnings.includes(MSG_LOCK))
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

describe("parité ESM / CJS", () => {
  it("mêmes entrées → mêmes SHA de blob, d'arbre et de commit", () => {
    const rootE = tmpCase()
    const rootC = tmpCase()
    try {
      seedWorktree(rootE)
      seedWorktree(rootC)
      ensureStore(rootE)
      cjs.ensureStore(rootC)
      const files = filesV1(rootE)
      const opts = { now: 1730000000, author: AUTHOR }
      const shaE = commitFiles(rootE, files, "avant edit NOTES.md", opts)
      const shaC = cjs.commitFiles(rootC, files, "avant edit NOTES.md", opts)
      assert.equal(shaE, shaC)
      const objE = parseCommit(readObject(rootE, shaE).body)
      const objC = cjs.parseCommit(cjs.readObject(rootC, shaC).body)
      assert.equal(objE.tree, objC.tree)
      assert.equal(readFileAt(rootE, shaE, "NOTES.md").toString(), cjs.readFileAt(rootC, shaC, "NOTES.md").toString())
    } finally {
      rmSync(rootE, { recursive: true, force: true })
      rmSync(rootC, { recursive: true, force: true })
    }
  })
})

describe("concurrence plugin + cite", () => {
  it("deux processus posent chacun un commit, ref valide", async () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      ensureStore(root)
      commitFiles(root, filesV1(root), "base", { now: 1 })
      const worker = `
        import { createRequire } from "node:module";
        const kind = process.argv[2];
        const root = process.argv[3];
        const tag = process.argv[4];
        const now = Number(process.argv[5]);
        const esmUrl = process.argv[6];
        const cjsPath = process.argv[7];
        let commitFiles;
        if (kind === "esm") {
          ({ commitFiles } = await import(esmUrl));
        } else {
          commitFiles = createRequire(esmUrl)(cjsPath).commitFiles;
        }
        const sha = commitFiles(root, { "NOTES.md": Buffer.from(tag + "\\n") }, "commit " + tag, {
          now,
          lockRetries: 20,
          lockWaitMs: 25,
        });
        if (!sha) process.exit(2);
        process.stdout.write(sha);
      `
      const workerFile = path.join(root, "_worker.mjs")
      writeFileSync(workerFile, worker)
      const run = (kind, tag, now) =>
        new Promise((resolve) => {
          const child = spawn(
            process.execPath,
            [workerFile, kind, root, tag, String(now), esmUrl, cjsPath],
            { windowsHide: true },
          )
          let stdout = ""
          let stderr = ""
          child.stdout.on("data", (d) => {
            stdout += d
          })
          child.stderr.on("data", (d) => {
            stderr += d
          })
          child.on("close", (status) => resolve({ status, stdout, stderr }))
        })
      const [a, b] = await Promise.all([run("esm", "plugin", 50), run("cjs", "cite", 51)])
      if (a.status !== 0 || b.status !== 0) {
        assert.fail(`workers: esm=${a.status} ${a.stderr} cjs=${b.status} ${b.stderr}`)
      }
      const shas = history({ readHead, readObject, parseCommit }, root)
      assert.ok(shas.includes(a.stdout.trim()), `manque ${a.stdout} dans ${shas}`)
      assert.ok(shas.includes(b.stdout.trim()), `manque ${b.stdout} dans ${shas}`)
      assert.match(readHead(root), /^[0-9a-f]{40}$/)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

describe("migration .git → .agentlab", () => {
  it("marqueur : renomme, pose .ignore, garde gc.auto=0, HEAD lisible", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root)
      const beforeHead = readFileSync(path.join(root, ".git", "HEAD"), "utf8")
      const mig = migrateGitToAgentlab(root)
      assert.equal(mig.status, "migrated")
      assert.equal(existsSync(path.join(root, ".git")), false)
      assert.equal(existsSync(gitDir(root)), true)
      assert.equal(readFileSync(path.join(gitDir(root), ".ignore"), "utf8"), STORE_IGNORE)
      assert.equal(hasGcAuto(gitDir(root)), true)
      assert.equal(readFileSync(path.join(gitDir(root), "HEAD"), "utf8"), beforeHead)
      assert.match(readHead(root), /^[0-9a-f]{40}$/)
      assert.equal(readFileAt(root, readHead(root), "NOTES.md").toString(), "# v1\n")
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("déjà migré par l'autre programme : succès, rien modifié", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      ensureStore(root)
      const head = readFileSync(path.join(gitDir(root), "HEAD"), "utf8")
      const mig = migrateGitToAgentlab(root)
      assert.equal(mig.status, "already")
      assert.equal(existsSync(path.join(root, ".git")), false)
      assert.equal(readFileSync(path.join(gitDir(root), "HEAD"), "utf8"), head)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("coexistence .git + .agentlab : rien modifié, signalement", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      ensureStore(root)
      mkdirSync(path.join(root, ".git"))
      writeFileSync(path.join(root, ".git", "HEAD"), "ref: refs/heads/master\n")
      const warnings = []
      const mig = migrateGitToAgentlab(root, { onWarn: (m) => warnings.push(m) })
      assert.equal(mig.status, "coexist")
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), true)
      assert.equal(readFileSync(path.join(root, ".git", "HEAD"), "utf8"), "ref: refs/heads/master\n")
      assert.ok(warnings.includes(MSG_COEXIST))
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("packs : refus, .git intact", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root)
      mkdirSync(path.join(root, ".git", "objects", "pack"), { recursive: true })
      writeFileSync(path.join(root, ".git", "objects", "pack", "x.pack"), "pack")
      const warnings = []
      const mig = migrateGitToAgentlab(root, { onWarn: (m) => warnings.push(m) })
      assert.equal(mig.status, "packs")
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), false)
      assert.ok(warnings.includes(MSG_PACKS))
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("renommage EPERM : réessais puis abandon, .git intact", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root)
      let calls = 0
      const err = new Error("busy")
      err.code = "EPERM"
      const mig = migrateGitToAgentlab(root, {
        retries: 3,
        sleep() {},
        rename() {
          calls += 1
          throw err
        },
      })
      assert.equal(mig.status, "busy")
      assert.equal(calls, 4)
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("renommage déjà fait par l'autre : succès", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root)
      const mig = migrateGitToAgentlab(root, {
        rename(src, dest) {
          renameSync(src, dest)
          const e = new Error("gone")
          e.code = "ENOENT"
          throw e
        },
      })
      assert.equal(mig.status, "raced")
      assert.equal(existsSync(path.join(root, ".git")), false)
      assert.equal(existsSync(gitDir(root)), true)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it(".git sans marqueur ni miroir : inchangé", () => {
    const root = tmpCase()
    try {
      mkdirSync(path.join(root, ".git"))
      writeFileSync(path.join(root, ".git", "HEAD"), "ref: refs/heads/master\n")
      writeFileSync(path.join(root, ".gitignore"), "node_modules/\n")
      const mig = migrateGitToAgentlab(root)
      assert.equal(mig.status, "foreign")
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("marqueur mais remote origin : inchangé", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root, {
        config: '[gc]\n\tauto = 0\n[remote "origin"]\n\turl = git@example.com:x.git\n',
      })
      const mig = migrateGitToAgentlab(root)
      assert.equal(mig.status, "foreign")
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("auteur HEAD différent : inchangé", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root, { author: "other <other@local>" })
      const mig = migrateGitToAgentlab(root)
      assert.equal(mig.status, "foreign")
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

describe("affaire neuve", () => {
  it(".gitignore marqué écrit, repairCaseGitignore accepte (versions.js L49-55)", async () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      mkdirSync(path.join(root, "sources"))
      ensureStore(root)
      assert.equal(readFileSync(path.join(root, ".gitignore"), "utf8"), GITIGNORE)
      assert.equal(existsSync(gitDir(root)), true)
      assert.equal(
        await repairCaseGitignore(root, {
          readCommitted: () => null,
          hasMirror: () => false,
        }),
        true,
      )
      const src = readFileSync(versionsJs, "utf8")
      assert.match(src, /repairCaseGitignore\(root\)/)
      assert.match(src, /path\.join\(root, '\.agentlab'\)/)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

describe("lab-versions sans git.exe", () => {
  it("le plugin n'appelle plus git", () => {
    const src = readFileSync(labVersionsTs, "utf8")
    assert.equal(src.includes("execFile"), false)
    assert.equal(src.includes("node:child_process"), false)
    assert.equal(src.includes("git init"), false)
    assert.match(src, /writeFileSync\(ignore, GITIGNORE/)
  })

  it("snapshot sans binaire git sur PATH", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      mkdirSync(path.join(root, "sources"))
      const script = `
        import { snapshot } from ${JSON.stringify(esmUrl)};
        const sha = snapshot(${JSON.stringify(root)}, "avant edit NOTES.md", { now: 9 });
        if (!sha) process.exit(2);
        process.stdout.write(sha);
      `
      const r = spawnSync(process.execPath, ["--input-type=module", "-e", script], {
        encoding: "utf8",
        windowsHide: true,
        env: { ...process.env, PATH: path.dirname(process.execPath) },
      })
      assert.equal(r.status, 0, r.stderr || r.stdout)
      assert.match(r.stdout, /^[0-9a-f]{40}$/)
      assert.equal(existsSync(path.join(root, ".git")), false)
      assert.equal(existsSync(gitDir(root)), true)
      assert.equal(readFileAt(root, r.stdout, "NOTES.md").toString(), "# v1\n")
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("snapshot construit l'arbre depuis le worktree (suppression comprise)", () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      writeFileSync(path.join(root, "output", "gone.md"), "x\n")
      const first = snapshot(root, "avec")
      rmSync(path.join(root, "output", "gone.md"))
      const second = snapshot(root, "sans")
      assert.notEqual(first, second)
      assert.equal(readFileAt(root, second, "output/gone.md"), null)
      assert.equal(Object.keys(worktreeFiles(root)).includes("output/gone.md"), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

describe("recherche Kilo", () => {
  it("le miroir .agentlab n'apparaît pas ; sources/ est masqué par .ignore", (t) => {
    if (!hasRg()) {
      t.skip("rg absent")
      return
    }
    const root = tmpCase()
    try {
      seedWorktree(root)
      mkdirSync(path.join(root, "sources"))
      writeFileSync(path.join(root, "sources", "x.txt"), "secret-token-xyz\n")
      ensureStore(root)
      mkdirSync(path.join(gitDir(root), "agentlab-valide"), { recursive: true })
      writeFileSync(path.join(gitDir(root), "agentlab-valide", "NOTES.md"), "miroir-unique\n")
      const files = spawnSync("rg", ["--hidden", "--glob=!**/.git/**", "--files", "."], {
        cwd: root,
        encoding: "utf8",
        windowsHide: true,
      })
      const listed = `${files.stdout || ""}`.replace(/\\/g, "/")
      assert.equal(files.status, 0, files.stderr || listed)
      assert.equal(listed.includes("agentlab-valide/NOTES.md"), false)
      assert.equal(listed.includes("sources/x.txt"), false)
      assert.match(listed, /(^|\/)NOTES\.md\s*$/m)
      const kilo = (pat) =>
        spawnSync("rg", ["--hidden", "--glob=!**/.git/**", pat, "."], {
          cwd: root,
          encoding: "utf8",
          windowsHide: true,
        })
      const notes = kilo("v1")
      assert.equal(notes.status, 0, notes.stderr || notes.stdout)
      assert.equal(kilo("secret-token-xyz").status, 1)
      assert.equal(kilo("miroir-unique").status, 1)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

function eperm() {
  const err = new Error("EPERM")
  err.code = "EPERM"
  return err
}

function lockFile(root) {
  return path.join(root, ".agentlab", "refs", "heads", "master.lock")
}

describe("verrou et rename de ref", () => {
  for (const [name, mod] of [
    ["esm", { commitFiles, readHead }],
    ["cjs", cjs],
  ]) {
    it(`${name} : rename de ref EPERM 2 fois puis succès`, () => {
      const root = tmpCase()
      try {
        seedWorktree(root)
        ensureStore(root)
        commitFiles(root, filesV1(root), "base", { now: 1 })
        let n = 0
        const sha = mod.commitFiles(
          root,
          { ...filesV1(root), "NOTES.md": Buffer.from(`# ${name}\n`) },
          "retry",
          {
            now: 2,
            sleep() {},
            renameOver(src, dest) {
              n += 1
              if (n <= 2) throw eperm()
              renameSync(src, dest)
            },
          },
        )
        assert.match(sha, /^[0-9a-f]{40}$/)
        assert.equal(mod.readHead(root), sha)
        assert.equal(existsSync(lockFile(root)), false)
        assert.equal(n, 3)
      } finally {
        rmSync(root, { recursive: true, force: true })
      }
    })

    it(`${name} : rename de ref toujours EPERM, ref inchangée, verrou libéré`, () => {
      const root = tmpCase()
      try {
        seedWorktree(root)
        ensureStore(root)
        const before = commitFiles(root, filesV1(root), "base", { now: 3 })
        assert.throws(
          () =>
            mod.commitFiles(
              root,
              { ...filesV1(root), "NOTES.md": Buffer.from("# fail\n") },
              "nope",
              {
                now: 4,
                sleep() {},
                renameRetries: 2,
                renameOver() {
                  throw eperm()
                },
              },
            ),
        )
        assert.equal(mod.readHead(root), before)
        assert.equal(existsSync(lockFile(root)), false)
      } finally {
        rmSync(root, { recursive: true, force: true })
      }
    })
  }
})

describe("stress concurrence", () => {
  it("4 processus ESM/CJS × 20 commits : historique complet, pas de lock restant", async () => {
    const root = tmpCase()
    try {
      seedWorktree(root)
      ensureStore(root)
      commitFiles(root, filesV1(root), "base", { now: 1 })
      const worker = `
        import { createRequire } from "node:module";
        const kind = process.argv[2];
        const root = process.argv[3];
        const tag = process.argv[4];
        const esmUrl = process.argv[5];
        const cjsPath = process.argv[6];
        const count = Number(process.argv[7]);
        let commitFiles;
        if (kind === "esm") {
          ({ commitFiles } = await import(esmUrl));
        } else {
          commitFiles = createRequire(esmUrl)(cjsPath).commitFiles;
        }
        const shas = [];
        for (let i = 0; i < count; i++) {
          const sha = commitFiles(root, { "NOTES.md": Buffer.from(tag + "-" + i + "\\n") }, "commit " + tag + " " + i, {
            now: 2000 + i,
            lockRetries: 40,
            lockWaitMs: 20,
          });
          if (!sha) process.exit(2);
          shas.push(sha);
        }
        process.stdout.write(JSON.stringify(shas));
      `
      const workerFile = path.join(root, "_stress.mjs")
      writeFileSync(workerFile, worker)
      const run = (kind, tag) =>
        new Promise((resolve) => {
          const child = spawn(
            process.execPath,
            [workerFile, kind, root, tag, esmUrl, cjsPath, "20"],
            { windowsHide: true },
          )
          let stdout = ""
          let stderr = ""
          child.stdout.on("data", (d) => {
            stdout += d
          })
          child.stderr.on("data", (d) => {
            stderr += d
          })
          child.on("close", (status) => resolve({ status, stdout, stderr }))
        })
      const results = await Promise.all([
        run("esm", "e0"),
        run("esm", "e1"),
        run("cjs", "c0"),
        run("cjs", "c1"),
      ])
      const failed = results.filter((r) => r.status !== 0)
      if (failed.length) {
        assert.fail(failed.map((r) => `${r.status} ${r.stderr}`).join("\n"))
      }
      const returned = results.flatMap((r) => JSON.parse(r.stdout))
      assert.equal(returned.length, 80)
      const shas = history({ readHead, readObject, parseCommit }, root)
      for (const sha of returned) {
        assert.ok(shas.includes(sha), `manque ${sha}`)
      }
      assert.match(readHead(root), /^[0-9a-f]{40}$/)
      assert.equal(existsSync(lockFile(root)), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})

describe("migration busy et packs", () => {
  it("busy : MSG_BUSY, aucun nouvel essai avant 60 s", () => {
    const root = tmpCase()
    try {
      oursGitFromStore(root)
      let calls = 0
      let t = 0
      const warnings = []
      const opts = {
        retries: 0,
        sleep() {},
        clock: () => t,
        rename() {
          calls += 1
          throw eperm()
        },
        onWarn: (m) => warnings.push(m),
      }
      const first = migrateGitToAgentlab(root, opts)
      assert.equal(first.status, "busy")
      assert.ok(warnings.includes(MSG_BUSY))
      assert.equal(calls, 1)
      warnings.length = 0
      t = 30_000
      const second = migrateGitToAgentlab(root, opts)
      assert.equal(second.status, "busy")
      assert.equal(calls, 1)
      t = 60_000
      const third = migrateGitToAgentlab(root, opts)
      assert.equal(third.status, "busy")
      assert.equal(calls, 2)
      assert.ok(warnings.includes(MSG_BUSY))
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("HEAD empaqueté : statut packs", () => {
    const root = tmpCase()
    try {
      mkdirSync(path.join(root, ".git", "objects", "pack"), { recursive: true })
      mkdirSync(path.join(root, ".git", "refs", "heads"), { recursive: true })
      writeFileSync(path.join(root, ".git", "objects", "pack", "x.pack"), "pack")
      writeFileSync(path.join(root, ".git", "HEAD"), "ref: refs/heads/master\n")
      writeFileSync(path.join(root, ".git", "refs", "heads", "master"), `${"a".repeat(40)}\n`)
      writeFileSync(path.join(root, ".gitignore"), `${MARKER}\n`)
      writeFileSync(path.join(root, ".git", "config"), "[core]\n\tbare = false\n")
      const warnings = []
      const mig = migrateGitToAgentlab(root, { onWarn: (m) => warnings.push(m) })
      assert.equal(mig.status, "packs")
      assert.ok(warnings.includes(MSG_PACKS))
      assert.equal(existsSync(path.join(root, ".git")), true)
      assert.equal(existsSync(gitDir(root)), false)
      const viaCjs = cjs.migrateGitToAgentlab(root, { onWarn() {} })
      assert.equal(viaCjs.status, "packs")
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("versionedDoc limite les réessais, snapshot et ensureRepo gardent le défaut", () => {
    const versions = readFileSync(versionsJs, "utf8")
    assert.match(versions, /retries:\s*1/)
    assert.match(versions, /store\.migrateGitToAgentlab\(root, \{ onWarn:/)
    const plugin = readFileSync(labVersionsTs, "utf8")
    assert.match(plugin, /migrateGitToAgentlab\(root, \{\s*onWarn:/)
    assert.equal(/migrateGitToAgentlab\(root, \{[^}]*retries/.test(plugin), false)
  })
})
