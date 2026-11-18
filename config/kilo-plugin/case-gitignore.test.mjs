import { describe, it } from "node:test"
import assert from "node:assert/strict"
import { createRequire } from "node:module"
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, existsSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { GITIGNORE, MARKER, repairCaseGitignore } from "./case-gitignore.mjs"
import { CASE_IGNORE } from "./lab-store.mjs"

const require = createRequire(import.meta.url)
const js = require("../../editors/vscode-cite/case-ignore.js")

function tempCase() {
  return mkdtempSync(path.join(tmpdir(), "agentlab-ignore-"))
}

describe("gabarit", () => {
  it("reste le même dans l'extension et le plugin", () => {
    assert.equal(js.MARKER, MARKER)
    assert.equal(js.GITIGNORE, GITIGNORE)
  })

  it(".ignore racine reprend les exclusions du .gitignore marqué", () => {
    assert.equal(CASE_IGNORE, GITIGNORE)
  })
})

describe("repairCaseGitignore", () => {
  it("recrée le fichier depuis le commit quand il a disparu", async () => {
    const root = tempCase()
    try {
      mkdirSync(path.join(root, ".agentlab"))
      const committed = `${MARKER}\n/*\n!/.gitignore\n`
      assert.equal(
        await repairCaseGitignore(root, {
          readCommitted: () => committed,
          hasMirror: () => false,
        }),
        true,
      )
      assert.equal(readFileSync(path.join(root, ".gitignore"), "utf8"), `${committed.replace(/\s*$/, "")}\n`)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("utilise le gabarit si seul le miroir de validation reste", async () => {
    const root = tempCase()
    try {
      mkdirSync(path.join(root, ".agentlab"))
      assert.equal(
        await repairCaseGitignore(root, {
          readCommitted: () => null,
          hasMirror: () => true,
        }),
        true,
      )
      assert.equal(readFileSync(path.join(root, ".gitignore"), "utf8"), GITIGNORE)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("laisse un dépôt étranger intact", async () => {
    const root = tempCase()
    try {
      mkdirSync(path.join(root, ".agentlab"))
      const file = path.join(root, ".gitignore")
      writeFileSync(file, "node_modules/\n")
      assert.equal(
        await repairCaseGitignore(root, {
          readCommitted: () => "node_modules/\n",
          hasMirror: () => false,
        }),
        false,
      )
      assert.equal(readFileSync(file, "utf8"), "node_modules/\n")
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("ne crée rien sans dépôt", async () => {
    const root = tempCase()
    try {
      assert.equal(
        await repairCaseGitignore(root, {
          readCommitted: () => GITIGNORE,
          hasMirror: () => true,
        }),
        false,
      )
      assert.equal(existsSync(path.join(root, ".gitignore")), false)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })

  it("remet seulement le marqueur si les règles sont encore là", async () => {
    const root = tempCase()
    try {
      mkdirSync(path.join(root, ".agentlab"))
      const file = path.join(root, ".gitignore")
      const rules = "/*\n!/.gitignore\n!/NOTES.md\n!/output/\n/output/**\n!/output/**/\n!/output/**/*.md\n"
      writeFileSync(file, rules)
      assert.equal(
        await repairCaseGitignore(root, {
          readCommitted: () => GITIGNORE,
          hasMirror: () => false,
        }),
        true,
      )
      assert.equal(readFileSync(file, "utf8"), `${MARKER}\n${rules}`)
    } finally {
      rmSync(root, { recursive: true, force: true })
    }
  })
})
