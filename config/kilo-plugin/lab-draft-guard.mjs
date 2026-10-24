/** Logique pure brouillon long (partagée plugin + tests node). */

import fs from "node:fs"
import path from "node:path"

export const DRAFT_BLOCK_MESSAGE =
  "Brouillon long : cree output/reprise/<nom>.md (une case par section), pose une seule section (## ), coche dans la reprise, puis arrete-toi."

/** Titres de niveau 2 uniquement (ligne commençant par `## `, pas `###`). */
export function countH2(markdown) {
  let n = 0
  for (const line of String(markdown ?? "").split(/\r?\n/)) {
    if (/^## /.test(line)) n++
  }
  return n
}

export function countAddedH2(before, after) {
  return countH2(after) - countH2(before)
}

export function isDraftGuardTarget(relPath) {
  const norm = String(relPath ?? "").replace(/\\/g, "/")
  const base = norm.split("/").pop() ?? ""
  if (base === "REPRISE.md" || base === "NOTES.md") return false
  if (norm.includes("output/reprise/")) return false
  return norm.includes("output/") && norm.endsWith(".md")
}

/** Chemin relatif de la reprise pour un livrable output/….md */
export function repriseRelFor(relPath) {
  const norm = String(relPath ?? "").replace(/\\/g, "/")
  const idx = norm.toLowerCase().lastIndexOf("/output/")
  const rel = idx === -1 ? norm : norm.slice(idx + 1)
  const base = rel.split("/").pop() ?? ""
  const stem = base.endsWith(".md") ? base.slice(0, -3) : base
  return `output/reprise/${stem}.md`
}

const LEGACY_LIVRABLE_RE = /output\/([^\s`/]+(?:\/[^\s`]+)*)\.md/gi

/** Noms de base des livrables cites dans un ancien REPRISE.md */
export function legacyRepriseNames(text) {
  const names = new Set()
  for (const m of String(text ?? "").matchAll(LEGACY_LIVRABLE_RE)) {
    const parts = m[1].split("/")
    names.add(parts[parts.length - 1])
  }
  return [...names]
}

/**
 * @returns {string|null} message d'erreur si l'écriture doit être refusée
 */
export function draftWriteBlocked(relPath, before, after, reprisePresent) {
  if (!isDraftGuardTarget(relPath)) return null
  const afterCount = countH2(after)
  if (afterCount <= 3) return null
  if (!reprisePresent) return DRAFT_BLOCK_MESSAGE
  const added = countAddedH2(before, after)
  if (added > 1) return DRAFT_BLOCK_MESSAGE
  return null
}

function pickString(obj, ...keys) {
  for (const k of keys) {
    if (typeof obj?.[k] === "string") return obj[k]
  }
  return null
}

/** Projette le contenu après write / edit / multiedit ; null si indéterminé. */
export function projectMarkdownAfterTool(tool, args, before) {
  const prior = String(before ?? "")
  if (tool === "write") {
    const c = pickString(args, "content", "text", "markdown", "body")
    return c === null ? null : c
  }
  if (tool === "edit") {
    const oldS = pickString(args, "oldString", "old_text", "oldText")
    const newS = pickString(args, "newString", "new_text", "newText")
    if (oldS === null || newS === null) return null
    const idx = prior.indexOf(oldS)
    if (idx === -1) return null
    return prior.slice(0, idx) + newS + prior.slice(idx + oldS.length)
  }
  if (tool === "multiedit") {
    const edits = args?.edits ?? args?.replacements
    if (!Array.isArray(edits)) return null
    let cur = prior
    for (const e of edits) {
      const oldS = pickString(e, "oldString", "old_text", "oldText")
      const newS = pickString(e, "newString", "new_text", "newText")
      if (oldS === null || newS === null) return null
      const idx = cur.indexOf(oldS)
      if (idx === -1) return null
      cur = cur.slice(0, idx) + newS + cur.slice(idx + oldS.length)
    }
    return cur
  }
  return null
}

/** Contexte ajouté au résumé de compaction Kilo (reprises en cours). */
export function compactionContext(directory) {
  try {
    const root = String(directory ?? "")
    const repDir = path.join(root, "output", "reprise")
    if (!fs.existsSync(repDir)) return []
    const active = []
    for (const name of fs.readdirSync(repDir).filter((n) => n.endsWith(".md"))) {
      const full = path.join(repDir, name)
      let text
      try {
        text = fs.readFileSync(full, "utf8")
      } catch {
        continue
      }
      const statLine = text.split(/\r?\n/).find((l) => /^\s*Statut\s*:/i.test(l)) ?? ""
      if (!/en cours/i.test(statLine)) continue
      let k = 0
      let n = 0
      for (const line of text.split(/\r?\n/)) {
        if (/^-\s*\[x\]/i.test(line)) {
          k++
          n++
        } else if (/^-\s*\[\s\]/i.test(line)) {
          n++
        }
      }
      active.push({ rel: `output/reprise/${name}`, k, n })
    }
    if (!active.length) return []
    active.sort((a, b) => a.rel.localeCompare(b.rel))
    const listing = active.map((x) => `${x.rel} (${x.k}/${x.n})`).join(", ")
    return [
      `Reprises en cours dans cette affaire : ${listing}. ` +
        "Après ce résumé, relis NOTES.md puis la reprise de la note en cours " +
        "(sinon demande laquelle à l'utilisateur) avant tout edit.",
    ]
  } catch {
    return []
  }
}
