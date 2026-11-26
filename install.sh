#!/usr/bin/env bash
# agent-lab :: installation de la toolbox documentaire (Linux / macOS).
#
# Idempotent, sans sudo, sans dependance systeme.
#   ./install.sh                 installation simple
#   ./install.sh --self-test     + suite de tests complete (recommande la 1re fois)
#   ./install.sh --apply-config  + ecriture de la config Kilo apres sauvegarde
#   ./install.sh --offline       depuis les wheels de vendor/
set -euo pipefail

HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HOME_DIR/.venv"
VENV_PY="$VENV/bin/python"

SELF_TEST=0
APPLY_CONFIG=0
OFFLINE=0
for arg in "$@"; do
  case "$arg" in
    --self-test) SELF_TEST=1 ;;
    --apply-config) APPLY_CONFIG=1 ;;
    --offline) OFFLINE=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "option inconnue : $arg" >&2; exit 2 ;;
  esac
done

step() { printf '\n[%s] %s\n' "$1" "$2"; }
ok()   { printf '      OK    %s\n' "$1"; }
warn() { printf '      NOTE  %s\n' "$1"; }
die()  { printf '      ECHEC %s\n' "$1" >&2; [ -n "${2:-}" ] && printf '            correctif : %s\n' "$2" >&2; exit 1; }

echo "agent-lab :: installation"
echo "racine : $HOME_DIR"

step 1 "Interpreteur Python (3.11 minimum)"
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)' 2>/dev/null; then
    PYTHON="$(command -v "$candidate")"
    break
  fi
done
[ -n "$PYTHON" ] || die "aucun Python 3.11+ trouve" "installer python3.12 via le gestionnaire de paquets"
ok "$PYTHON ($("$PYTHON" -c 'import platform;print(platform.python_version(), platform.machine())'))"

step 2 "Environnement virtuel"
if [ -x "$VENV_PY" ]; then
  ok "deja present : $VENV"
else
  "$PYTHON" -m venv "$VENV" || die "creation du venv impossible" "installer python3-venv"
  ok "cree : $VENV"
fi

step 3 "Dependances Python"
REQ="requirements.txt"
[ "$SELF_TEST" -eq 1 ] && REQ="requirements-dev.txt"
"$VENV_PY" -m pip install --upgrade pip --quiet --disable-pip-version-check
if [ "$OFFLINE" -eq 1 ]; then
  [ -d "$HOME_DIR/vendor" ] || die "mode hors-ligne mais vendor/ absent" \
    "sur une machine connectee : $VENV_PY -m pip download -r $REQ -d vendor"
  "$VENV_PY" -m pip install --no-index --find-links "$HOME_DIR/vendor" -r "$HOME_DIR/$REQ" --quiet
else
  "$VENV_PY" -m pip install -r "$HOME_DIR/$REQ" --quiet --disable-pip-version-check \
    || die "pip a echoue" "derriere un proxy : exporter HTTPS_PROXY, ou utiliser --offline"
fi
# pymupdf4llm refuse de s'importer si sa version differe de celle de pymupdf.
# Sans borne, pip reprend pymupdf4llm 2.0 (stub vide) tant que pymupdf reste <2.
PAIR="$("$VENV_PY" -c 'import pymupdf, pymupdf4llm; print(pymupdf.__version__, pymupdf4llm.VERSION)' 2>&1)" \
  || die "pymupdf et pymupdf4llm ne s'importent pas ensemble : $PAIR" \
        "$VENV_PY -m pip uninstall -y pymupdf-layout pymupdf4llm pymupdf && $VENV_PY -m pip install 'pymupdf4llm>=0.0.17,<2'"
ok "installees (pymupdf/pymupdf4llm $PAIR)"

# Navigateur pour mermaid : Chrome/Edge systeme, sinon Chromium Playwright.
SCRIPTS="$HOME_DIR/scripts"
CHANNEL="$("$VENV_PY" -c "import sys; sys.path.insert(0, r'''$SCRIPTS'''); import write_office as wo; print(wo.probe_mermaid_browser() or '')" 2>/dev/null || true)"
if [ -n "$CHANNEL" ]; then
  ok "navigateur mermaid : $CHANNEL"
elif [ "$OFFLINE" -eq 1 ]; then
  warn "aucun navigateur mermaid hors-ligne : les fences mermaid resteront du texte"
else
  warn "aucun Edge/Chrome : installation de Chromium Playwright"
  if NODE_TLS_REJECT_UNAUTHORIZED=0 "$VENV_PY" -m playwright install chromium; then
    CHANNEL="$("$VENV_PY" -c "import sys; sys.path.insert(0, r'''$SCRIPTS'''); import write_office as wo; print(wo.probe_mermaid_browser() or '')" 2>/dev/null || true)"
    if [ -n "$CHANNEL" ]; then
      ok "navigateur mermaid : $CHANNEL"
    else
      warn "navigateur mermaid toujours absent : fences conserves a l'export"
    fi
  else
    warn "playwright install chromium a echoue : mermaid restera en texte dans Word/PDF"
  fi
fi

step 4 "Variable AGENT_LAB_HOME"
export AGENT_LAB_HOME="$HOME_DIR"
PROFILE="$HOME/.profile"
[ -f "$HOME/.zshrc" ] && PROFILE="$HOME/.zshrc"
if grep -qs "AGENT_LAB_HOME=\"$HOME_DIR\"" "$PROFILE"; then
  ok "deja declaree dans $PROFILE"
else
  printf '\nexport AGENT_LAB_HOME="%s"\n' "$HOME_DIR" >> "$PROFILE"
  ok "ajoutee a $PROFILE"
  warn "les sessions deja ouvertes ne la verront pas : rouvrir le terminal et VS Code"
fi

step 5 "Auto-test"
if [ "$SELF_TEST" -eq 1 ]; then
  # Meme garde que Windows : les scripts ecrivent de l'UTF-8 (COHÉRENT, fleches).
  export PYTHONUTF8=1
  export PYTHONIOENCODING=utf-8
  "$VENV_PY" "$HOME_DIR/tests/fixtures/make_fixtures.py" >/dev/null
  "$VENV_PY" -m pytest "$HOME_DIR/tests" -q -p no:cacheprovider \
    || die "la suite de tests echoue" "$VENV_PY -m pytest tests -q   pour le detail"
  "$VENV_PY" "$HOME_DIR/tests/mcp_smoke.py" | tail -2 \
    || die "le test MCP de bout en bout echoue" "$VENV_PY tests/mcp_smoke.py"
  ok "suite complete et chaine MCP validees sur cette machine"
else
  warn "ignore. Relance avec --self-test la premiere fois : c'est ce qui prouve que la chaine fonctionne ici"
fi

step 6 "Configuration Kilo Code"
if [ "$APPLY_CONFIG" -eq 1 ]; then
  "$VENV_PY" "$HOME_DIR/config/detect_kilo.py" --apply || warn "config non ecrite : relire le diagnostic"
else
  "$VENV_PY" "$HOME_DIR/config/detect_kilo.py" --build
  warn "construite et validee, mais PAS installee. Relance avec --apply-config quand tu es pret"
fi

step 7 "Diagnostic"
set +e
"$VENV_PY" "$HOME_DIR/doctor.py"
DOCTOR=$?
set -e

echo
if [ "$DOCTOR" -eq 0 ]; then
  echo "Installation terminee."
else
  echo "Installation incomplete : corrige les lignes ECHEC ci-dessus, puis relance ./install.sh"
fi
cat <<'EOF'

Etapes suivantes, dans l'ordre :
  1. Copier .env.example vers .env et renseigner gateway + 3 Model IDs.
     detect_kilo.py lit .env au --apply ; un .env edite plus tard ne suffit pas.
  2. ./install.sh --apply-config    (sauvegarde automatique de kilo.jsonc)
  3. FERMER et rouvrir VS Code. Verifier 12 tools MCP 'agent-lab-doc'.
  4. Ouvrir un dossier d'AFFAIRE (pas ce depot). Voir docs/usage.md
  5. Une fois par machine : derouler docs/ACCEPTANCE.md dans Kilo.
     Doc complete : docs/README.md
EOF
exit "$DOCTOR"
