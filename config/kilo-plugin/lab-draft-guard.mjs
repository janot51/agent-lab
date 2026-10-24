/** Logique pure brouillon long (partagée plugin + tests node). */

export const DRAFT_BLOCK_MESSAGE =
  "Brouillon long : cree output/REPRISE.md, pose une seule section (## ), coche dans REPRISE.md, puis arrete-toi."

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
  return norm.includes("output/") && norm.endsWith(".md")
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
