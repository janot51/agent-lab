import { describe, it } from "node:test"
import assert from "node:assert/strict"
import fs from "node:fs"
import os from "node:os"
import path from "node:path"
import {
  COMPACTION_REX_MAX_CHARS,
  COMPACTION_REX_OPEN,
  COMPACTION_REX_POST_CHECK,
  COMPACTION_REX_PREUVES,
  compactionContext,
  compactionRexBlock,
  compactionRexGeneralBlock,
  countH2,
  countPatchH2Delta,
  DRAFT_BLOCK_MESSAGE,
  draftUnverifiableBlocked,
  draftWriteBlocked,
  isCaseDirectory,
  isDraftGuardTarget,
  projectMarkdownAfterTool,
  UNVERIFIABLE_BLOCK_MESSAGE,
  isPalierFile,
  legacyRepriseNames,
  palierAdvancesFromUserMessage,
  palierRelFor,
  palierToPersist,
  paceTurnAfterGap,
  PACE_TURN_GAP_MS,
  syncPaliersFromReprises,
  livrableRelFromReprise,
  parsePalier,
  PACE_BLOCK_MESSAGE,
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

  it("regime court : trois ## sans reprise", () => {
    const md = "## a\n\n## b\n\n## c\n"
    assert.equal(draftWriteBlocked("output/note.md", "", md, false), null)
  })

  it("regime long : plus d'un ## d'un coup meme sous le plafond 3", () => {
    const md = "## a\n\n## b\n\n## c\n"
    assert.equal(
      draftWriteBlocked("output/note.md", "", md, true),
      DRAFT_BLOCK_MESSAGE,
    )
  })

  it("regime long : un second ## du meme tour est refuse", () => {
    const before = "## a\n\n## b\n\n## c\n\n## d\n"
    const after = before + "\n## e\n"
    assert.equal(
      draftWriteBlocked("output/note.md", before, after, true, 3, {
        alreadyAddedThisTurn: true,
      }),
      PACE_BLOCK_MESSAGE,
    )
  })

  it("regime long : un ## d'un nouveau tour passe meme palier perime", () => {
    const before = "## a\n\n## b\n\n## c\n\n## d\n"
    const after = before + "\n## e\n"
    assert.equal(draftWriteBlocked("output/note.md", before, after, true, 3), null)
  })
})

describe("palierAdvancesFromUserMessage", () => {
  it("refuse seulement l'auto-continue", () => {
    assert.equal(palierAdvancesFromUserMessage({}), true)
    assert.equal(palierAdvancesFromUserMessage({ autoContinue: true }), false)
    assert.equal(palierAdvancesFromUserMessage({ autoContinue: false }), true)
  })
})

describe("paceTurnAfterGap", () => {
  it("nouveau tour apres le delai, pas avant", () => {
    const first = paceTurnAfterGap(null, 1000)
    assert.equal(first.added, false)
    const mid = paceTurnAfterGap({ added: true, lastToolAt: 1000 }, 1000 + 100)
    assert.equal(mid.added, true)
    const next = paceTurnAfterGap(
      { added: true, lastToolAt: 1000 },
      1000 + PACE_TURN_GAP_MS,
    )
    assert.equal(next.added, false)
  })
})

describe("palier", () => {
  it("palierRelFor", () => {
    assert.equal(palierRelFor("output/note.md"), "output/reprise/note.palier")
  })

  it("isPalierFile", () => {
    assert.equal(isPalierFile("output/reprise/note.palier"), true)
    assert.equal(isPalierFile("output/note.md"), false)
  })

  it("parsePalier", () => {
    assert.equal(parsePalier("3\n"), 3)
    assert.equal(parsePalier("  "), null)
  })

  it("countPatchH2Delta", () => {
    assert.equal(countPatchH2Delta("+## a\n+texte\n"), 1)
    assert.equal(countPatchH2Delta("+## a\n+## b\n"), 2)
    assert.equal(countPatchH2Delta("-## a\n+## a\n"), 0)
  })

  it("livrableRelFromReprise lit l'etiquette", () => {
    assert.equal(
      livrableRelFromReprise("Livrable : output/note_srr.md\n", "x.md"),
      "output/note_srr.md",
    )
    assert.equal(livrableRelFromReprise("Statut : en cours\n", "w.md"), "output/w.md")
  })

  it("syncPaliersFromReprises aligne le palier sur les ## poses", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-palier-sync-"))
    const out = path.join(dir, "output")
    const rep = path.join(out, "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(
      path.join(out, "note.md"),
      "## a\n\n## b\n\n## c\n\n## d\n",
    )
    fs.writeFileSync(
      path.join(rep, "note.md"),
      "Livrable : output/note.md\nStatut : en cours\n- [x] a\n- [ ] e\n",
    )
    fs.writeFileSync(path.join(rep, "note.palier"), "3\n")
    const written = syncPaliersFromReprises(dir)
    assert.deepEqual(written, [{ rel: "output/note.md", n: 4 }])
    assert.equal(fs.readFileSync(path.join(rep, "note.palier"), "utf8").trim(), "4")
    const after = "## a\n\n## b\n\n## c\n\n## d\n\n## e\n"
    assert.equal(
      draftWriteBlocked("output/note.md", "## a\n\n## b\n\n## c\n\n## d\n", after, true, 4),
      null,
    )
  })

  it("persiste le palier au premier ## , pas ensuite", () => {
    const before = "## a\n"
    const after = before + "\n## b\n"
    assert.equal(palierToPersist("output/note.md", before, after, true, null), 1)
    assert.equal(palierToPersist("output/note.md", before, after, true, 1), null)
    assert.equal(palierToPersist("output/note.md", "", after, false, null), null)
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

function mkAffaire(dir, extra = () => {}) {
  fs.mkdirSync(path.join(dir, "sources"), { recursive: true })
  fs.writeFileSync(path.join(dir, "NOTES.md"), "# Notes\n")
  extra()
}

function assertRexBlockLimits(block, label) {
  assert.ok(block.length <= COMPACTION_REX_MAX_CHARS, `${label} chars=${block.length}`)
  const words = block.split(/\s+/).filter(Boolean).length
  assert.ok(words <= 150, `${label} mots=${words}`)
}

function assertPostCheckPresent(text) {
  assert.ok(text.includes(COMPACTION_REX_POST_CHECK))
  assert.ok(text.includes("avant tout outil ou écriture"))
  assert.ok(text.includes("continuer la tâche en cours"))
  assert.ok(text.includes("relis NOTES.md"))
  assert.ok(text.includes("distinguant fichiers et résumé"))
}

describe("draftUnverifiableBlocked", () => {
  it("edit introuvable + reprise => refus", () => {
    const after = projectMarkdownAfterTool(
      "edit",
      { oldString: "absent", newString: "x" },
      "## a\n",
    )
    assert.equal(after, null)
    assert.equal(
      draftUnverifiableBlocked("output/note.md", after, true),
      UNVERIFIABLE_BLOCK_MESSAGE,
    )
  })

  it("edit introuvable sans reprise => passe", () => {
    const after = projectMarkdownAfterTool("edit", { oldString: "absent", newString: "x" }, "## a\n")
    assert.equal(draftUnverifiableBlocked("output/note.md", after, false), null)
  })

  it("multiedit invalide + reprise => refus", () => {
    const after = projectMarkdownAfterTool(
      "multiedit",
      { edits: [{ oldString: "absent", newString: "x" }] },
      "## a\n",
    )
    assert.equal(draftUnverifiableBlocked("output/note.md", after, true), UNVERIFIABLE_BLOCK_MESSAGE)
  })

  it("write projete + reprise => passe la garde verif", () => {
    const after = projectMarkdownAfterTool("write", { content: "## a\n\n## b\n" }, "")
    assert.equal(draftUnverifiableBlocked("output/note.md", after, true), null)
    assert.equal(draftWriteBlocked("output/note.md", "", after, true), DRAFT_BLOCK_MESSAGE)
  })

  it("hors cible garde : projection null => passe", () => {
    assert.equal(draftUnverifiableBlocked("NOTES.md", null, true), null)
  })
})

describe("apply_patch — projection", () => {
  it("delta H2 ne produit jamais null", () => {
    const before = "## a\n"
    const patch = "*** Update File: output/x.md\n+## b\n"
    const delta = countPatchH2Delta(patch)
    assert.ok(delta >= 0)
    const after =
      delta === 0 ? before : before + "\n" + Array.from({ length: delta }, (_, i) => `## patch-${i}\n`).join("")
    assert.notEqual(after, null)
  })
})

describe("COMPACTION_REX_POST_CHECK", () => {
  it("present et sous les limites — general, 1 reprise, plusieurs reprises", () => {
    const general = compactionRexGeneralBlock()
    assertPostCheckPresent(general)
    assertRexBlockLimits(general, "general")

    const one = compactionRexBlock([{ rel: "output/reprise/a.md" }])
    assertPostCheckPresent(one)
    assertRexBlockLimits(one, "une reprise")

    const many = compactionRexBlock([
      { rel: "output/reprise/a.md" },
      { rel: "output/reprise/b.md" },
    ])
    assertPostCheckPresent(many)
    assertRexBlockLimits(many, "plusieurs reprises")
  })

  it("compactionContext — avec et sans reprise active", () => {
    const noRep = fs.mkdtempSync(path.join(os.tmpdir(), "lab-post-norep-"))
    mkAffaire(noRep)
    const outGeneral = compactionContext(noRep)
    assert.equal(outGeneral.length, 1)
    assertPostCheckPresent(outGeneral[0])

    const withRep = fs.mkdtempSync(path.join(os.tmpdir(), "lab-post-rep-"))
    mkAffaire(withRep)
    const rep = path.join(withRep, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(path.join(rep, "z.md"), "Statut : en cours\n- [ ] s\n")
    const outActive = compactionContext(withRep)
    assert.equal(outActive.length, 1)
    assertPostCheckPresent(outActive[0])
    assert.ok(outActive[0].includes("Reprises en cours"))
  })
})

describe("compactionContext", () => {
  it("liste toutes les reprises en cours dans une seule chaîne", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-reprise-"))
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    mkAffaire(dir)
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

  it("hors affaire => vide", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-empty-"))
    assert.equal(isCaseDirectory(dir), false)
    assert.deepEqual(compactionContext(dir), [])
  })

  it("affaire sans reprise en cours => consignes generales seules", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-case-norep-"))
    mkAffaire(dir)
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes(COMPACTION_REX_PREUVES))
    assertPostCheckPresent(out[0])
    assert.ok(!out[0].includes("Reprises en cours"))
    assert.ok(!out[0].includes("output/reprise/<livrable>.md"))
    assertRexBlockLimits(compactionRexGeneralBlock(), "contexte sans reprise")
  })

  it("ignore un fichier illisible sans reprise active", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-bad-"))
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.mkdirSync(path.join(rep, "x.md"))
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("Preuves consultées"))
  })

  it("règle unique : terminé puis en cours de relecture n'est pas en cours", () => {
    const text =
      "Statut : terminé\n\nTexte.\n\n- Statut : en cours de relecture\n"
    assert.equal(repriseStatutEnCours(text), false)
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-stat-a-"))
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(path.join(rep, "x.md"), text)
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(!out[0].includes("output/reprise/x.md"))
    assert.ok(out[0].includes("Preuves consultées"))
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
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(path.join(rep, "a.md"), rich)
    fs.writeFileSync(path.join(rep, "b.md"), richB)
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    assert.ok(out[0].includes("output/reprise/a.md"))
    assert.ok(out[0].includes("output/reprise/b.md"))
  })

  it("bloc REX : trois consignes, taille, contenu antérieur conservé", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-rex-"))
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(
      path.join(rep, "solo.md"),
      "Statut : en cours\n- [ ] s\n",
    )
    const out = compactionContext(dir)
    assert.equal(out.length, 1)
    const msg = out[0]
    assert.ok(msg.includes("Reprises en cours"))
    assert.ok(msg.includes("relis NOTES.md"))
    assert.ok(msg.includes(COMPACTION_REX_OPEN.trim().slice(0, 40)))
    assert.ok(msg.includes("résultats déjà acquis"))
    assert.ok(msg.includes("output/reprise/solo.md"))
    assert.ok(msg.includes("avant d'écrire quoi que ce soit dans le livrable"))
    assert.ok(msg.includes(COMPACTION_REX_PREUVES))
    assertPostCheckPresent(msg)
    assertRexBlockLimits(compactionRexBlock([{ rel: "output/reprise/solo.md" }]), "solo")
  })

  it("chemin reprise multiple : gabarit <livrable>", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-rex2-"))
    mkAffaire(dir)
    const rep = path.join(dir, "output", "reprise")
    fs.mkdirSync(rep, { recursive: true })
    fs.writeFileSync(path.join(rep, "a.md"), "Statut : en cours\n- [ ] s\n")
    fs.writeFileSync(path.join(rep, "b.md"), "Statut : en cours\n- [ ] s\n")
    const out = compactionContext(dir)
    assert.ok(out[0].includes("output/reprise/<livrable>.md"))
  })

  it("compaction cite output/reprise/note_srr.md quand Statut en cours", () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lab-note-srr-"))
    mkAffaire(dir)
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
