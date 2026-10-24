import { describe, it } from "node:test"
import assert from "node:assert/strict"
import {
  countH2,
  DRAFT_BLOCK_MESSAGE,
  draftWriteBlocked,
  isDraftGuardTarget,
  legacyRepriseNames,
  repriseRelFor,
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

describe("reprise par note", () => {
  it("isDraftGuardTarget exclut output/reprise/", () => {
    assert.equal(isDraftGuardTarget("output/reprise/note.md"), false)
    assert.equal(isDraftGuardTarget("output\\reprise\\note.md"), false)
    assert.equal(isDraftGuardTarget("output/REPRISE.md"), false)
    assert.equal(isDraftGuardTarget("output/note.md"), true)
  })

  it("repriseRelFor", () => {
    assert.equal(repriseRelFor("output/note.md"), "output/reprise/note.md")
    assert.equal(repriseRelFor("output/a/b.md"), "output/reprise/b.md")
    assert.equal(
      repriseRelFor("Users/x/aff/output/note.md"),
      "output/reprise/note.md",
    )
  })

  it("legacyRepriseNames", () => {
    const t = "Livrable : output/foo.md\nVoir output/bar/baz.md aussi\n"
    assert.deepEqual(legacyRepriseNames(t).sort(), ["baz", "foo"])
  })

  it("message de blocage cite output/reprise/", () => {
    assert.ok(DRAFT_BLOCK_MESSAGE.includes("output/reprise/"))
    assert.ok(!DRAFT_BLOCK_MESSAGE.includes("cree output/REPRISE.md"))
  })
})
