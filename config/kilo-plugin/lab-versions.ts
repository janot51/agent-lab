// agent-lab :: versionnage des Markdown de l'affaire
//
// Copie par `config/detect_kilo.py --apply` dans `~/.config/kilo/plugin/`.
// Avant chaque ecriture d'agent sur NOTES.md ou output/**/*.md, l'etat
// courant de l'affaire est enregistre dans un depot git local, limite a ces
// fichiers par le .gitignore. S'il disparait, il est remis sans demander.
// Une reecriture complete (`write`)
// d'un fichier existant est refusee : l'agent doit passer par `edit`.
// Une erreur git ne bloque jamais l'agent.
import type { Plugin } from "@kilocode/plugin"
import { execFile } from "node:child_process"
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs"
import path from "node:path"
import { GITIGNORE, MARKER, repairCaseGitignore } from "./case-gitignore.mjs"
import {
  compactionContext,
  countPatchH2Delta,
  draftWriteBlocked,
  isPalierFile,
  legacyRepriseNames,
  palierRelFor,
  palierToPersist,
  PALIER_FILE_BLOCK_MESSAGE,
  parsePalier,
  projectMarkdownAfterTool,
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

const LOCK_RETRIES = 8

function gitOnce(root: string, args: string[]): Promise<{ code: number; stderr: string }> {
  return new Promise((resolve) => {
    execFile(
      "git",
      ["--no-optional-locks", "-C", root, "-c", "user.name=agent-lab", "-c", "user.email=agent-lab@local", ...args],
      { windowsHide: true },
      (err, _stdout, stderr) =>
        resolve({
          code: err ? (typeof (err as any).code === "number" ? (err as any).code : 1) : 0,
          stderr: String(stderr ?? ""),
        }),
    )
  })
}

function gitOutput(root: string, args: string[]): Promise<{ code: number; stdout: string }> {
  return new Promise((resolve) => {
    execFile(
      "git",
      ["--no-optional-locks", "-C", root, ...args],
      { windowsHide: true, maxBuffer: 1024 * 1024 },
      (err, stdout) =>
        resolve({
          code: err ? (typeof (err as any).code === "number" ? (err as any).code : 1) : 0,
          stdout: String(stdout ?? ""),
        }),
    )
  })
}

// L'extension Git de VS Code tient parfois index.lock : on reessaie.
async function git(root: string, args: string[]): Promise<number> {
  let out = await gitOnce(root, args)
  for (let i = 0; i < LOCK_RETRIES && out.code !== 0 && /index\.lock/.test(out.stderr); i++) {
    await new Promise((r) => setTimeout(r, 150 * (i + 1)))
    out = await gitOnce(root, args)
  }
  return out.code
}

async function ensureRepo(root: string): Promise<boolean> {
  const ignore = path.join(root, ".gitignore")
  const ours = () => {
    try {
      return existsSync(ignore) && readFileSync(ignore, "utf8").includes(MARKER)
    } catch {
      return false
    }
  }
  if (!existsSync(path.join(root, ".git"))) {
    if ((await git(root, ["init", "-q"])) !== 0) return false
    await git(root, ["config", "gc.auto", "0"])
    if (!existsSync(ignore)) {
      writeFileSync(ignore, GITIGNORE, "utf8")
    } else if (!ours()) {
      writeFileSync(ignore, readFileSync(ignore, "utf8") + "\n" + GITIGNORE, "utf8")
    }
    return true
  }
  if (ours()) return true
  // .gitignore effacé ou amputé : on le remet, sans demander.
  try {
    return await repairCaseGitignore(root, {
      readCommitted: async () => {
        const out = await gitOutput(root, ["show", "HEAD:.gitignore"])
        return out.code === 0 ? out.stdout : null
      },
      hasMirror: () => existsSync(path.join(root, ".git", "agentlab-valide", ".ok")),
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

function enforceDraftGuard(tool: string, args: any, t: Target): void {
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
  if (after === null) return
  const hasReprise = reprisePresent(t.root, t.rel)
  const palier = readPalier(t.root, t.rel)
  const msg = draftWriteBlocked(t.rel, before, after, hasReprise, palier)
  if (msg) throw new Error(msg)
  const persist = palierToPersist(t.rel, before, after, hasReprise, palier)
  if (persist !== null) persistPalier(t.root, t.rel, persist)
}

async function snapshot(root: string, label: string): Promise<void> {
  try {
    if (!(await ensureRepo(root))) return
    if ((await git(root, ["add", "--", "NOTES.md", "output", ".gitignore"])) !== 0) return
    // Sans changement, commit echoue : c'est voulu, un appel git de moins.
    await git(root, ["commit", "-q", "--no-verify", "-m", label])
  } catch {
    // Le versionnage ne doit jamais empecher le travail.
  }
}

export const LabVersions: Plugin = async ({ directory }) => ({
  "experimental.session.compacting": async (_input, output) => {
    try {
      output.context.push(...compactionContext(directory))
    } catch {
      /* hook expérimental : ne jamais bloquer */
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
      enforceDraftGuard(tool, output.args, t)
    }
  },
})
