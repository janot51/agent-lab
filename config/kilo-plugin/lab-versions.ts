// agent-lab :: versionnage des Markdown de l'affaire
//
// Copie par `config/detect_kilo.py --apply` dans `~/.config/kilo/plugin/`.
// Avant chaque ecriture d'agent sur NOTES.md ou output/**/*.md, l'etat
// courant de l'affaire est enregistre dans `.agentlab` (format git, sans
// git.exe), limite a ces fichiers par le .gitignore. S'il disparait, il
// est remis sans demander.
// Une reecriture complete (`write`)
// d'un fichier existant est refusee : l'agent doit passer par `edit`.
// Une erreur de versionnage ne bloque jamais l'agent.
import type { Plugin } from "@kilocode/plugin"
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs"
import path from "node:path"
import { GITIGNORE, MARKER, repairCaseGitignore } from "./case-gitignore.mjs"
import {
  commitFiles,
  ensureStore,
  migrateGitToAgentlab,
  readFileAt,
  readHead,
  worktreeFiles,
} from "./lab-store.mjs"
import {
  compactionContext,
  countAddedH2,
  countPatchH2Delta,
  draftUnverifiableBlocked,
  draftWriteBlocked,
  isPalierFile,
  legacyRepriseNames,
  palierAdvancesFromUserMessage,
  palierRelFor,
  palierToPersist,
  paceTurnAfterGap,
  PALIER_FILE_BLOCK_MESSAGE,
  parsePalier,
  projectMarkdownAfterTool,
  syncPaliersFromReprises,
} from "./lab-draft-guard.mjs"

const FILE_TOOLS = new Set(["write", "edit", "multiedit"])
const PATCH_TOOLS = new Set(["apply_patch", "patch"])
const OFFICE_TOOL = /doc_write_(docx|pdf)$/
const PATCH_FILE = /^\*\*\* (?:Add|Update|Delete) File: (.+)$/gm

type Target = { root: string; rel: string; abs: string }

function isDir(p: string): boolean {
  try {
    return statSync(p).isDirectory()
  } catch {
    return false
  }
}

function isCase(root: string): boolean {
  return existsSync(path.join(root, "NOTES.md")) && isDir(path.join(root, "sources"))
}

function target(abs: string): Target | null {
  const norm = abs.replace(/\\/g, "/")
  const lower = norm.toLowerCase()
  let root: string | null = null
  if (path.basename(norm) === "NOTES.md") {
    root = path.dirname(norm)
  } else if (lower.endsWith(".md") || lower.endsWith(".palier")) {
    const idx = lower.lastIndexOf("/output/")
    if (idx !== -1) root = norm.slice(0, idx)
  }
  if (!root || !isCase(root)) return null
  return { root, rel: path.relative(root, norm).replace(/\\/g, "/"), abs }
}

function targetsOf(tool: string, args: any, directory: string): Target[] {
  const paths: string[] = []
  if (FILE_TOOLS.has(tool) && typeof args?.filePath === "string") {
    paths.push(args.filePath)
  } else if (PATCH_TOOLS.has(tool) && typeof args?.patchText === "string") {
    for (const m of args.patchText.matchAll(PATCH_FILE)) paths.push(m[1].trim())
  }
  const out: Target[] = []
  for (const p of paths) {
    const t = target(path.resolve(directory, p))
    if (t) out.push(t)
  }
  return out
}

function ours(root: string): boolean {
  try {
    const ignore = path.join(root, ".gitignore")
    return existsSync(ignore) && readFileSync(ignore, "utf8").includes(MARKER)
  } catch {
    return false
  }
}

function writeNewGitignore(root: string): void {
  const ignore = path.join(root, ".gitignore")
  if (!existsSync(ignore)) {
    writeFileSync(ignore, GITIGNORE, "utf8")
  } else if (!ours(root)) {
    writeFileSync(ignore, readFileSync(ignore, "utf8") + "\n" + GITIGNORE, "utf8")
  }
}

async function ensureRepo(root: string): Promise<boolean> {
  migrateGitToAgentlab(root, {
    onWarn: (msg: string) => console.warn(msg),
  })
  const store = path.join(root, ".agentlab")
  if (!existsSync(store)) {
    if (existsSync(path.join(root, ".git"))) return false
    ensureStore(root)
    writeNewGitignore(root)
    return true
  }
  ensureStore(root)
  if (ours(root)) return true
  try {
    return await repairCaseGitignore(root, {
      readCommitted: () => {
        const head = readHead(root)
        if (!head) return null
        const buf = readFileAt(root, head, ".gitignore")
        return buf ? buf.toString("utf8") : null
      },
      hasMirror: () => existsSync(path.join(root, ".agentlab", "agentlab-valide", ".ok")),
    })
  } catch {
    return false
  }
}

function reprisePresent(root: string, rel: string): boolean {
  const norm = rel.replace(/\\/g, "/")
  const base = norm.split("/").pop() ?? ""
  const stem = base.endsWith(".md") ? base.slice(0, -3) : base
  const perNote = path.join(root, "output", "reprise", `${stem}.md`)
  if (existsSync(perNote)) return true
  const legacy = path.join(root, "output", "REPRISE.md")
  if (!existsSync(legacy)) return false
  try {
    const text = readFileSync(legacy, "utf8")
    return legacyRepriseNames(text).includes(stem)
  } catch {
    return false
  }
}

function readPalier(root: string, rel: string): number | null {
  const p = path.join(root, palierRelFor(rel))
  if (!existsSync(p)) return null
  try {
    return parsePalier(readFileSync(p, "utf8"))
  } catch {
    return null
  }
}

function persistPalier(root: string, rel: string, value: number): void {
  const p = path.join(root, palierRelFor(rel))
  mkdirSync(path.dirname(p), { recursive: true })
  writeFileSync(p, `${value}\n`, "utf8")
}

function afterFromPatch(before: string, patchText: unknown): string | null {
  const delta = countPatchH2Delta(patchText)
  if (delta === 0) return before
  if (delta < 0) return before
  return before + "\n" + Array.from({ length: delta }, (_, i) => `## patch-${i}\n`).join("")
}

function resetPace(sessionID?: string): void {
  if (!sessionID) return
  paceBySession.set(sessionID, { added: false, lastToolAt: 0 })
}

function noteUserTurn(sessionID?: string): void {
  resetPace(sessionID)
  if (sessionID) skipPalierAdvance.delete(sessionID)
}

function enforceDraftGuard(
  tool: string,
  args: any,
  t: Target,
  sessionID?: string,
): void {
  if (isPalierFile(t.rel)) throw new Error(PALIER_FILE_BLOCK_MESSAGE)
  const before = existsSync(t.abs) ? readFileSync(t.abs, "utf8") : ""
  let after: string | null = null
  if (FILE_TOOLS.has(tool)) {
    after = projectMarkdownAfterTool(tool, args, before)
  } else if (PATCH_TOOLS.has(tool)) {
    after = afterFromPatch(before, args?.patchText)
  } else {
    return
  }
  const hasReprise = reprisePresent(t.root, t.rel)
  if (after === null) {
    const unverifiable = draftUnverifiableBlocked(t.rel, after, hasReprise)
    if (unverifiable) throw new Error(unverifiable)
    return
  }
  const palier = readPalier(t.root, t.rel)
  const now = Date.now()
  const key = sessionID || t.root
  const turn = paceTurnAfterGap(paceBySession.get(key), now)
  paceBySession.set(key, turn)
  const msg = draftWriteBlocked(t.rel, before, after, hasReprise, palier, {
    alreadyAddedThisTurn: turn.added,
  })
  if (msg) throw new Error(msg)
  const persist = palierToPersist(t.rel, before, after, hasReprise, palier)
  if (persist !== null) persistPalier(t.root, t.rel, persist)
  if (hasReprise && countAddedH2(before, after) === 1) {
    paceBySession.set(key, { added: true, lastToolAt: now })
  }
}

async function snapshot(root: string, label: string): Promise<void> {
  try {
    if (!(await ensureRepo(root))) return
    commitFiles(root, worktreeFiles(root), label, {
      onWarn: (msg: string) => console.warn(msg),
    })
  } catch {
    // Le versionnage ne doit jamais empecher le travail.
  }
}

const skipPalierAdvance = new Set<string>()
const paceBySession = new Map<string, { added: boolean; lastToolAt: number }>()

export const LabVersions: Plugin = async ({ directory }) => ({
  "experimental.session.compacting": async (_input, output) => {
    try {
      output.context.push(...compactionContext(directory))
    } catch {
      /* hook expérimental : ne jamais bloquer */
    }
  },
  "experimental.compaction.autocontinue": async (input) => {
    skipPalierAdvance.add(input.sessionID)
  },
  event: async (input) => {
    try {
      const ev = input.event as { type?: string; properties?: any }
      if (ev?.type === "session.idle") {
        resetPace(ev.properties?.sessionID)
        return
      }
      if (ev?.type === "message.updated") {
        const info = ev.properties?.info
        if (info?.role === "user") noteUserTurn(info.sessionID)
      }
    } catch {
      /* ne jamais bloquer */
    }
  },
  "chat.message": async (input) => {
    try {
      const autoContinue = skipPalierAdvance.delete(input.sessionID)
      if (!palierAdvancesFromUserMessage({ autoContinue })) return
      noteUserTurn(input.sessionID)
      syncPaliersFromReprises(directory)
    } catch {
      /* ne jamais bloquer le message */
    }
  },
  "tool.execute.before": async (input, output) => {
    const tool = input.tool
    if (OFFICE_TOOL.test(tool)) {
      if (isCase(directory)) await snapshot(directory, `avant ${tool}`)
      return
    }
    const targets = targetsOf(tool, output.args, directory)
    if (targets.length === 0) return
    for (const t of targets) await snapshot(t.root, `avant ${tool} ${t.rel}`)
    for (const t of targets) {
      if (tool === "write" && existsSync(t.abs)) {
        throw new Error(
          `${t.rel} existe deja : modifie-le avec edit, ne le reecris pas en entier. ` +
            "Si une reecriture complete est voulue, c'est l'utilisateur qui supprime le fichier.",
        )
      }
      enforceDraftGuard(tool, output.args, t, input.sessionID)
    }
  },
})
