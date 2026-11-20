import { describe, it } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import os from "node:os"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { compactionContext, repriseCases } from "./lab-draft-guard.mjs"

const FIXTURE = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../tests/fixtures/reprise_statut_cases.json",
)

describe("reprise attente — cas partagés", () => {
  const cases = JSON.parse(fs.readFileSync(FIXTURE, "utf8"))
  for (const row of cases) {
    if (!("attente_ouverts" in row)) continue
    it(row.id, () => {
      const c = repriseCases(row.body)
      assert.equal(c.attenteOuverts.length, row.attente_ouverts, row.id)
      assert.equal(`${c.sections.k}/${c.sections.n}`, row.sections_kn, row.id)
    })
  }
})

function mkAffaire(dir) {
  fs.mkdirSync(path.join(dir, "sources"), { recursive: true })
  fs.writeFileSync(path.join(dir, "NOTES.md"), "# Notes\n")
}

describe("compactionContext — en attente", () => {
  it("affiche k/n et m en attente", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-att-"))
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(
      path.join(rep, "t.md"),
      "Statut : terminé\n\nSections :\n- [x] A\n\nEn attente :\n- [ ] p (2026-10-24)\n",
    )
    fs.writeFileSync(
      path.join(rep, "c.md"),
      "Statut : terminé\n- [x] s\n",
    )
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("output/reprise/t.md (1/1, 1 en attente)"))
    assert.ok(!out[0].includes("output/reprise/c.md"))
  })

  it("mentionne En attente et relis NOTES.md", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-att-b-"))
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(
      path.join(rep, "a.md"),
      "Statut : en cours\n\nEn attente :\n- [ ] x (2026-10-24)\n",
    )
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("En attente"))
    assert.ok(out[0].includes("relis NOTES.md"))
    assert.ok(out[0].includes("demande laquelle"))
  })
})
