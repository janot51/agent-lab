import { describe, it } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import os from "node:os"
import path from "node:path"
import {
  compactionContext,
  countH2,
  DRAFT_BLOCK_MESSAGE,
  draftWriteBlocked,
  isDraftGuardTarget,
  legacyRepriseNames,
  repriseRelFor,
  repriseStatutEnCours,
  normalizeLabelLine,
  cleanFieldValue,
} from "./lab-draft-guard.mjs"

describe("normalizeLabelLine", () => {
  it("garde __ dans la valeur Livrable", () => {
    assert.equal(
      normalizeLabelLine("Livrable : output/my__file.md"),
      "Livrable : output/my__file.md",
    )
  })

  it("Livrable avec chemin entièrement en gras", () => {
    const norm = normalizeLabelLine("Livrable : **output/a_b.md**")
    const m = norm.match(/^Livrable\s*:\s*(.+)$/i)
    assert.ok(m)
    assert.equal(cleanFieldValue(m[1]), "output/a_b.md")
  })
})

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

describe("compactionContext", () => {
  it("liste toutes les reprises en cours dans une seule chaîne", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-reprise-"))
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.mkdirSync(path.join(dir, "sources"))
    fs.writeFileSync(
      path.join(rep, "a.md"),
      "Statut : en cours\n- [x] s\n- [x] s\n- [ ] s\n- [ ] s\n- [ ] s\n",
    )
    fs.writeFileSync(
      path.join(rep, "b.md"),
      "Statut : en cours\n- [ ] s\n- [ ] s\n- [ ] s\n",
    )
    fs.writeFileSync(path.join(rep, "c.md"), "Statut : terminé\n- [x] s\n")
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("output/reprise/a.md (2/5)"))
    assert.ok(out[0].includes("output/reprise/b.md (0/3)"))
    assert.ok(out[0].includes("relis NOTES.md"))
    assert.ok(out[0].includes("demande laquelle"))
    assert.ok(!out[0].includes("c.md"))
  })

  it("renvoie vide sans dossier reprise", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-empty-"))
    assert.deepEqual(compactionContext(dir), [])
  })

  it("ignore un fichier illisible", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-bad-"))
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.mkdirSync(path.join(rep, "x.md"))
    assert.deepEqual(compactionContext(dir), [])
  })

  it("règle unique : terminé puis en cours de relecture n'est pas en cours", () => {
    const text =
      "Statut : terminé\n\nTexte.\n\n- Statut : en cours de relecture\n"
    assert.equal(repriseStatutEnCours(text), false)
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-stat-a-"))
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(path.join(rep, "x.md"), text)
    assert.deepEqual(compactionContext(dir), [])
  })

  it("règle unique : **Statut :** en cours", () => {
    assert.equal(repriseStatutEnCours("- **Statut :** en cours\n"), true)
  })

  it("règle unique : **Statut** : en cours", () => {
    assert.equal(repriseStatutEnCours("**Statut** : en cours\n"), true)
  })

  it("règle unique : en cours (section 3) refuse", () => {
    assert.equal(repriseStatutEnCours("Statut : en cours (section 3)\n"), false)
  })

  it("lit Statut en cours dans une reprise Markdown riche", () => {
    const rich = `# Reprise — a

- Livrable : \`output/a.md\`
- Statut : en cours

## Sections

- [x] 1. Contexte (2026-10-24)
- [ ] 2. Hypothèses

## Prochaine étape

Suite.
`
    const richB = rich.replace("Reprise — a", "Reprise — b").replace("output/a.md", "output/b.md")
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-rich-"))
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(path.join(rep, "a.md"), rich)
    fs.writeFileSync(path.join(rep, "b.md"), richB)
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("output/reprise/a.md"))
    assert.ok(out[0].includes("output/reprise/b.md"))
  })

  it("compaction cite output/reprise/note_srr.md quand Statut en cours", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-note-srr-"))
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(
      path.join(rep, "note_srr.md"),
      [
        "Livrable : output/note_srr.md",
        "Statut : en cours",
        "- [x] A",
        "- [ ] B",
      ].join("\n") + "\n",
    )
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("output/reprise/note_srr.md"))
  })
})

describe("bloc Sources genere (sources_table.py)", () => {
  const note = "# Note\n\n## A\n\nx\n\n## B\n\ny\n\n## References externes\n\n- [W1] z\n"
  const block =
    "\n<!-- agent-lab:sources debut sha:0123456789ab -->\n" +
    "**Sources et méthodes d'extraction** — bloc généré par agent-lab, ne pas modifier à la main.\n\n" +
    "| N° | Document | Page | Méthode | Statut |\n|---|---|---|---|---|\n| 1 | spec | 1 | native | fiable |\n\n" +
    "Légende :\n\n- native : texte lu directement dans le PDF, fiable\n\n" +
    "Trace :\n\n- Citations non résolues : aucune\n" +
    "<!-- agent-lab:sources fin -->\n"

  it("le bloc n'ajoute aucun titre ##", () => {
    assert.equal(countH2(note + block), countH2(note))
  })

  it("n'est pas bloque sur une note de 3 sections, sans reprise", () => {
    assert.equal(draftWriteBlocked("output/note.md", note, note + block, false), null)
  })

  it("regeneration du bloc sur une note deja munie du bloc", () => {
    const before = note + block
    const after = note + block.replace("native | fiable", "layout | fiable")
    assert.equal(draftWriteBlocked("output/note.md", before, after, false), null)
  })
})
