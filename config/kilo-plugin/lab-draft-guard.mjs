/** Logique pure brouillon long (partagée plugin + tests node). */

import fs from "node:fs"
import path from "node:path"

// jumeau de reprise.py CASE_RE
const CASE_LINE_RE = /^-\s*\[(x| )\]\s*(.+?)(?:\s*\(\d{4}-\d{2}-\d{2}\))?\s*$/i

export const DRAFT_BLOCK_MESSAGE =
  "Brouillon long : cree output/reprise/<nom>.md (une case par section), pose une seule section (## ), coche dans la reprise, puis arrete-toi."

export const PACE_BLOCK_MESSAGE =
  "Brouillon long : une seule section ## par tour. Dans cette session, un nouveau message suffit ; session neuve : /reprendre."

export const PALIER_FILE_BLOCK_MESSAGE =
  "Fichier palier : /reprendre le met a jour, pas l'agent."

export const UNVERIFIABLE_BLOCK_MESSAGE =
  "Brouillon long : modification non verifiable par la garde. Refais-la plus petite avec edit (texte exact a remplacer)."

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
function livrableStem(relPath) {
  const norm = String(relPath ?? "").replace(/\\/g, "/")
  const idx = norm.toLowerCase().lastIndexOf("/output/")
  const rel = idx === -1 ? norm : norm.slice(idx + 1)
  const base = rel.split("/").pop() ?? ""
  if (base.endsWith(".palier")) return base.slice(0, -".palier".length)
  return base.endsWith(".md") ? base.slice(0, -3) : base
}

export function repriseRelFor(relPath) {
  return `output/reprise/${livrableStem(relPath)}.md`
}

export function palierRelFor(relPath) {
  return `output/reprise/${livrableStem(relPath)}.palier`
}

export function isPalierFile(relPath) {
  const norm = String(relPath ?? "").replace(/\\/g, "/")
  return /(?:^|\/)output\/reprise\/[^/]+\.palier$/i.test(norm)
}

export function parsePalier(text) {
  const m = String(text ?? "").trim().match(/^-?\d+/)
  if (!m) return null
  const n = Number.parseInt(m[0], 10)
  return Number.isFinite(n) ? n : null
}

/** Lignes `+## ` / `-## ` d'un apply_patch (delta de titres de niveau 2). */
export function countPatchH2Delta(patchText) {
  let n = 0
  for (const line of String(patchText ?? "").split(/\r?\n/)) {
    if (/^\+## /.test(line)) n++
    else if (/^-## /.test(line)) n--
  }
  return n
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
 * @param {number|null} [palier]
 * @param {{ alreadyAddedThisTurn?: boolean }} [opts]
 * @returns {string|null} message d'erreur si l'écriture doit être refusée
 */
export function draftWriteBlocked(relPath, before, after, reprisePresent, palier = null, opts = {}) {
  if (!isDraftGuardTarget(relPath)) return null
  const afterCount = countH2(after)
  const added = countAddedH2(before, after)
  if (!reprisePresent) {
    if (afterCount <= 3) return null
    return DRAFT_BLOCK_MESSAGE
  }
  if (added > 1) return DRAFT_BLOCK_MESSAGE
  if (added <= 0) return null
  if (opts.alreadyAddedThisTurn) return PACE_BLOCK_MESSAGE
  return null
}

/** Un message utilisateur (pas l'auto-continue de compaction) avance le palier. */
export function palierAdvancesFromUserMessage({ autoContinue = false } = {}) {
  return !autoContinue
}

/** Écart mini entre deux vagues d'outils : au-delà, c'est un nouveau tour utilisateur. */
export const PACE_TURN_GAP_MS = 4000

export function paceTurnAfterGap(state, now, gapMs = PACE_TURN_GAP_MS) {
  if (!state || now - state.lastToolAt >= gapMs) {
    return { added: false, lastToolAt: now }
  }
  return { added: state.added, lastToolAt: now }
}

/**
 * Valeur à écrire dans le sidecar palier après un ajout autorisé, ou null.
 * Premier `## ` du régime long : fige le compteur avant écriture.
 * Suite : /reprendre (session neuve) ou un message de la même session
 * (syncPaliersFromReprises). L'agent n'écrit pas le fichier.
 */

export function livrableRelFromReprise(text, repriseFileName = "") {
  for (const line of String(text ?? "").split(/\r?\n/)) {
    const norm = normalizeLabelLine(line)
    const m = norm.match(/^Livrable\s*:\s*(.+)$/i)
    if (m) {
      const v = cleanFieldValue(m[1]).replace(/\\/g, "/")
      if (v.endsWith(".md") && (v.startsWith("output/") || v.startsWith("output\\"))) {
        return v.replace(/\\/g, "/")
      }
    }
  }
  const base = String(repriseFileName ?? "").replace(/\\/g, "/").split("/").pop() ?? ""
  if (base.endsWith(".md")) return `output/${base}`
  return null
}

/** Aligne chaque palier d'une reprise en cours sur le nombre de ## du livrable. */
export function syncPaliersFromReprises(directory) {
  try {
    const root = String(directory ?? "")
    const repDir = path.join(root, "output", "reprise")
    if (!fs.existsSync(repDir)) return []
    const written = []
    for (const name of fs.readdirSync(repDir).filter((n) => n.endsWith(".md"))) {
      const full = path.join(repDir, name)
      let text
      try {
        text = fs.readFileSync(full, "utf8")
      } catch {
        continue
      }
      if (!repriseStatutEnCours(text)) continue
      const rel = livrableRelFromReprise(text, name)
      if (!rel) continue
      const livAbs = path.join(root, rel)
      let n = 0
      if (fs.existsSync(livAbs)) {
        try {
          n = countH2(fs.readFileSync(livAbs, "utf8"))
        } catch {
          n = 0
        }
      }
      const palierAbs = path.join(root, palierRelFor(rel))
      fs.mkdirSync(path.dirname(palierAbs), { recursive: true })
      fs.writeFileSync(palierAbs, `${n}\n`, "utf8")
      written.push({ rel, n })
    }
    return written
  } catch {
    return []
  }
}

export function palierToPersist(relPath, before, after, reprisePresent, palier = null) {
  if (!isDraftGuardTarget(relPath) || !reprisePresent) return null
  if (countAddedH2(before, after) !== 1) return null
  if (palier != null) return null
  return countH2(before)
}

/**
 * @returns {string|null} message si la projection est indéterminée en régime long
 */
export function draftUnverifiableBlocked(relPath, after, reprisePresent) {
  if (after !== null) return null
  if (!isDraftGuardTarget(relPath)) return null
  if (!reprisePresent) return null
  return UNVERIFIABLE_BLOCK_MESSAGE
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

export function normalizeLabelLine(line) {
  let s = String(line ?? "").trim()
  s = s.replace(/^[-*+]\s+/, "")
  s = s.replace(/^#{1,6}\s+/, "")
  s = s.trim()
  for (const [a, b] of [["**", "**"], ["__", "__"]]) {
    if (s.startsWith(a) && s.endsWith(b) && s.length > a.length + b.length) {
      s = s.slice(a.length, -b.length).trim()
      break
    }
  }
  const m = s.match(/^(.*?)(\s*:\s*)(.*)$/)
  if (m) {
    const rawLabel = m[1]
    const label = rawLabel.replace(/\*\*|__/g, "")
    let value = m[3]
    const oddStar =
      ((rawLabel.split("**").length - 1) % 2) === 1 ||
      ((rawLabel.split("__").length - 1) % 2) === 1
    if (oddStar) {
      value = value.replace(/^(\*\*|__)+/, "")
    }
    s = label + m[2] + value
  } else {
    s = s.replace(/\*\*|__/g, "")
  }
  return s.trim()
}

function foldStatut(s) {
  return s
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
}

export function cleanFieldValue(val) {
  let v = String(val ?? "").trim()
  const pairs = [
    ["**", "**"],
    ["__", "__"],
    ["*", "*"],
    ["_", "_"],
    ["`", "`"],
    ["«", "»"],
    ['"', '"'],
  ]
  for (;;) {
    let stripped = false
    for (const [left, right] of pairs) {
      if (v.length >= left.length + right.length && v.startsWith(left) && v.endsWith(right)) {
        v = v.slice(left.length, -right.length).trim()
        stripped = true
        break
      }
    }
    if (!stripped) break
  }
  return v
}

function statutEnCoursValue(statut) {
  return foldStatut(cleanFieldValue(statut)) === "en cours"
}

function followingContent(lines, i) {
  for (let j = i + 1; j < lines.length; j++) {
    const t = lines[j].trim()
    if (!t) continue
    if (/^#{1,6}\s/.test(t)) return null
    return cleanFieldValue(t)
  }
  return null
}

function followingStatutValue(lines, i) {
  for (let j = i + 1; j < lines.length; j++) {
    let t = lines[j].trim()
    if (!t) continue
    if (/^#{1,6}\s/.test(t)) return null
    t = t.replace(/^[-*+]\s+/, "")
    const norm = normalizeLabelLine(t)
    const m = norm.match(/^Statut\s*:\s*(.+)$/i)
    if (m) return cleanFieldValue(m[1])
    return cleanFieldValue(t)
  }
  return null
}

function statutSeulEnCours(text) {
  const lines = String(text ?? "").split(/\r?\n/)
  for (let i = 0; i < lines.length; i++) {
    const norm = normalizeLabelLine(lines[i])
    const m = norm.match(/^Statut\s*:\s*(.+)$/i)
    if (m) return statutEnCoursValue(m[1])
    if (foldStatut(norm) === "statut") {
      const v = followingStatutValue(lines, i)
      if (v === null) continue
      return statutEnCoursValue(v)
    }
  }
  return false
}

/** @returns {{ sections: { k: number, n: number }, attenteOuverts: string[] }} */
export function repriseCases(text) {
  const lines = String(text ?? "").split(/\r?\n/)
  let zone = "sections"
  const sections = []
  const attenteOuverts = []
  for (const raw of lines) {
    const m = raw.match(CASE_LINE_RE)
    if (m) {
      const checked = m[1].toLowerCase() === "x"
      const title = m[2].trim()
      if (zone === "attente") {
        if (!checked) attenteOuverts.push(title)
      } else {
        sections.push(checked)
      }
      continue
    }
    if (raw.trim()) {
      const normLine = normalizeLabelLine(raw)
      zone =
        foldStatut(normLine).replace(/[\s:]+$/u, "") === "en attente"
          ? "attente"
          : "sections"
    }
  }
  const n = sections.length
  const k = sections.filter(Boolean).length
  return { sections: { k, n }, attenteOuverts }
}

/** Règle unique, identique à reprise.py fields_en_cours / in_progress. */
export function repriseStatutEnCours(text) {
  const c = repriseCases(text)
  return (
    statutSeulEnCours(text) ||
    c.sections.n > c.sections.k ||
    c.attenteOuverts.length > 0
  )
}

/** Bloc REX CompAct (hors liste des reprises) — chaîne fixe, pas de LLM. */
export const COMPACTION_REX_OPEN =
  "Recopie tels quels, sans les reformuler, les points ouverts, les valeurs à confirmer et les lignes « En attente » ; ne les présente jamais comme conclus. " +
  "Recopie aussi la liste des résultats déjà acquis pour ne pas refaire le travail. "

export const COMPACTION_REX_PREUVES =
  "Termine le résumé par une section « Preuves consultées » listant, recopiées telles quelles, les références au format chemin#page:N déjà utilisées ; n'en ajoute aucune qui n'a pas été réellement consultée."

export const COMPACTION_REX_POST_CHECK =
  "Une fois la compaction terminée, avant tout outil ou écriture, demande à l'utilisateur s'il veut lister les consignes et décisions retenues avec leur source, ou continuer la tâche en cours. " +
  "S'il choisit de lister, relis NOTES.md (et la reprise si active) en distinguant fichiers et résumé."

function compactionRexClose() {
  return `${COMPACTION_REX_PREUVES} ${COMPACTION_REX_POST_CHECK}`
}

/** ~150 mots max pour le bloc REX seul (hors inventaire des reprises). */
export const COMPACTION_REX_MAX_CHARS = 900

export function compactionRepriseRelireHint(active) {
  if (active?.length === 1) {
    return (
      `Après une compaction, relis ${active[0].rel} avant d'écrire quoi que ce soit dans le livrable. `
    )
  }
  return (
    "Après une compaction, relis output/reprise/<livrable>.md avant d'écrire quoi que ce soit dans le livrable. "
  )
}

export function compactionRexGeneralBlock() {
  const block = `${COMPACTION_REX_OPEN}${compactionRexClose()}`
  if (block.length > COMPACTION_REX_MAX_CHARS) {
    throw new Error("compaction REX block trop long")
  }
  return block
}

export function compactionRexBlock(active) {
  const block = `${COMPACTION_REX_OPEN}${compactionRepriseRelireHint(active)}${compactionRexClose()}`
  if (block.length > COMPACTION_REX_MAX_CHARS) {
    throw new Error("compaction REX block trop long")
  }
  return block
}

/** Affaire agent-lab : NOTES.md + dossier sources/. */
export function isCaseDirectory(root) {
  try {
    const r = String(root ?? "")
    if (!fs.existsSync(path.join(r, "NOTES.md"))) return false
    const src = path.join(r, "sources")
    return fs.existsSync(src) && fs.statSync(src).isDirectory()
  } catch {
    return false
  }
}

function listActiveReprises(root) {
  const active = []
  const repDir = path.join(root, "output", "reprise")
  if (!fs.existsSync(repDir)) return active
  for (const name of fs.readdirSync(repDir).filter((n) => n.endsWith(".md"))) {
    const full = path.join(repDir, name)
    let text
    try {
      text = fs.readFileSync(full, "utf8")
    } catch {
      continue
    }
    if (!repriseStatutEnCours(text)) continue
    const c = repriseCases(text)
    const m = c.attenteOuverts.length
    const suffix = m ? `, ${m} en attente` : ""
    active.push({
      rel: `output/reprise/${name}`,
      k: c.sections.k,
      n: c.sections.n,
      suffix,
    })
  }
  active.sort((a, b) => a.rel.localeCompare(b.rel))
  return active
}

/** Contexte ajouté au résumé de compaction Kilo (reprises en cours). */
export function compactionContext(directory) {
  try {
    const root = String(directory ?? "")
    if (!isCaseDirectory(root)) return []
    const active = listActiveReprises(root)
    if (!active.length) {
      return [compactionRexGeneralBlock()]
    }
    const listing = active
      .map((x) => `${x.rel} (${x.k}/${x.n}${x.suffix})`)
      .join(", ")
    return [
      `Reprises en cours dans cette affaire : ${listing}. ` +
        "Après ce résumé, relis NOTES.md puis la reprise de la note en cours " +
        "(sinon demande laquelle à l'utilisateur) avant tout edit." +
        " Un point « En attente » ne se traite que sur choix de l'utilisateur. " +
        compactionRexBlock(active),
    ]
  } catch {
    return []
  }
}
