import { describe, it } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { repriseStatutEnCours } from "./lab-draft-guard.mjs"

const FIXTURE = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../tests/fixtures/reprise_statut_cases.json",
)

describe("reprise statut — cas partagés", () => {
  const cases = JSON.parse(fs.readFileSync(FIXTURE, "utf8"))
  for (const row of cases) {
    it(row.id, () => {
      assert.equal(repriseStatutEnCours(row.body), row.en_cours, row.id)
    })
  }
})
