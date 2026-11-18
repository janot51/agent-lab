// Gabarit du .gitignore d'affaire. Même texte que
// editors/vscode-cite/case-ignore.js et même marqueur que GIT_MARKER
// dans editors/vscode-cite/diff-logic.js.
import { existsSync, readFileSync, writeFileSync } from "node:fs"
import path from "node:path"

export const MARKER = "# agent-lab : versionnage des Markdown de l'affaire"

export const GITIGNORE = [
  MARKER,
  "/*",
  "!/.gitignore",
  "!/NOTES.md",
  "!/output/",
  "/output/**",
  "!/output/**/",
  "!/output/**/*.md",
  "",
].join("\n")

export function hasMarker(text) {
  return String(text ?? "").includes(MARKER)
}

function readIgnore(root) {
  const file = path.join(root, ".gitignore")
  try {
    if (!existsSync(file)) return null
    return readFileSync(file, "utf8")
  } catch {
    return null
  }
}

function withNewline(text) {
  return String(text ?? "").replace(/^\uFEFF/, "").replace(/\s*$/, "") + "\n"
}

/**
 * Remet le .gitignore si l'affaire est déjà la nôtre : le marqueur est dans
 * le dernier commit, ou le miroir de validation est là. Un dépôt étranger
 * n'est pas modifié.
 *
 * @param {string} root
 * @param {{
 *   readCommitted: (root: string) => string | null | Promise<string | null>,
 *   hasMirror: (root: string) => boolean,
 * }} io
 * @returns {Promise<boolean>}
 */
export async function repairCaseGitignore(root, io) {
  const current = readIgnore(root)
  if (current !== null && hasMarker(current)) return true
  if (!existsSync(path.join(root, ".agentlab"))) return false
  let restored = null
  try {
    const committed = await io.readCommitted(root)
    if (committed && hasMarker(committed)) restored = committed
  } catch {
    restored = null
  }
  if (!restored && io.hasMirror(root)) restored = GITIGNORE
  if (!restored) return false
  const file = path.join(root, ".gitignore")
  try {
    if (current === null && !existsSync(file)) {
      writeFileSync(file, withNewline(restored), "utf8")
    } else {
      const cur = current ?? ""
      if (!hasMarker(cur)) {
        const rulesKept = cur.includes("!/NOTES.md") && cur.includes("!/output/**/*.md")
        const next = rulesKept
          ? `${MARKER}\n${cur.replace(/^\uFEFF/, "")}`
          : `${cur.replace(/\s*$/, "")}\n${withNewline(GITIGNORE)}`
        writeFileSync(file, next.endsWith("\n") ? next : `${next}\n`, "utf8")
      }
    }
  } catch {
    return false
  }
  const after = readIgnore(root)
  return after !== null && hasMarker(after)
}
