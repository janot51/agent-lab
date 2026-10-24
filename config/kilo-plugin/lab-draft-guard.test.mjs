import { describe, it } from "node:test"
import assert from "node:assert/strict"
import {
  countH2,
  draftWriteBlocked,
  isDraftGuardTarget,
} from "./lab-draft-guard.mjs"

describe("countH2", () => {
  it("compte les titres ## uniquement", () => {
    assert.equal(countH2("## a\n### b\n## c"), 2)
  })
})

describe("draftWriteBlocked", () => {
  it("refuse cinq sections sans journal", () => {
    const md = "## a\n\n## b\n\n## c\n\n## d\n\n## e\n"
    assert.ok(draftWriteBlocked("output/note.md", "", md, false))
  })

  it("accepte deux sections sans journal", () => {
    const md = "## a\n\n## b\n"
    assert.equal(draftWriteBlocked("output/note.md", "", md, false), null)
  })

  it("refuse la quatrieme section sans journal", () => {
    const before = "## a\n\n## b\n\n## c\n"
    const after = before + "\n## d\n"
    assert.ok(draftWriteBlocked("output/note.md", before, after, false))
  })

  it("accepte une section avec journal", () => {
    const before = "## a\n\n## b\n\n## c\n"
    const after = before + "\n## d\n"
    assert.equal(draftWriteBlocked("output/note.md", before, after, true), null)
  })

  it("ignore REPRISE.md", () => {
    assert.equal(isDraftGuardTarget("output/REPRISE.md"), false)
    assert.equal(
      draftWriteBlocked("output/REPRISE.md", "", "## a\n## b\n## c\n## d\n", false),
      null,
    )
  })
})
