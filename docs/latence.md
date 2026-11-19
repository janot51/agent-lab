# Latence : mesurer avant d'agir

Aucun chiffre de référence n'existe encore ; la première mesure sert de base.

## Protocole manuel (trois fois)

1. Chronomètre : « bonjour » sans outil.
2. Chronomètre : `/cherche` sur un identifiant connu.
3. Chronomètre : `/qa` sur un petit brouillon `output/*.md`.

Répéter avant et après chaque levier ci-dessous.

Journal MCP (opt-in) : `setx LAB_TRACE 1`, relancer Kilo, utiliser un tool,
puis lire `%LOCALAPPDATA%\agent-lab\logs\mcp-timing.log` (sous Linux,
`$LOCALAPPDATA` ou `~/.local/share/agent-lab/logs/mcp-timing.log`).

Sondes locales :

```powershell
.\.venv\Scripts\python.exe tools\agentlab_diag.py --case <affaire>
```

Les lignes `diag` dans `%LOCALAPPDATA%\agent-lab\logs\agentlab.log` reprennent
chaque sonde (colonne 2 = `diag`).

## Leviers

| Levier | Effet | Coût | Décision |
|--------|--------|------|----------|
| `LAB_SINGLE_AGENT=0` dans `.env` puis `install.ps1 -ApplyConfig` | Un tour de chef en moins ; agents visibles dans le menu | Perte du mode « un seul agent » | À trancher selon les mesures |
| Modèle du chef (`MODEL_QWEN_THINK`) | Latence de raisonnement | Hors lot | Décision utilisateur |
| Descriptions de tools trop longues | Contexte MCP plus lourd | `agentlab_diag.py --tools` | Raccourcir si la somme `description=` est anormale |
| Antivirus sur `.venv` et `%LOCALAPPDATA%\agent-lab` | Ralentissements I/O | Politique DSI | Hypothèse à valider avec la DSI |
| Plugin versions (`lab-versions.ts`) | Photo avant écriture dans `.agentlab`, sans `git.exe` | [Chronos 18 nov.](2026-11-18-ouverture-kilo-temps.md) | Au bureau : `GET /config` d'une affaire sans `.git` devrait coller au dossier vide (1,3–1,8 s le 10 nov.), plus aux 5–6,5 s |
| Réglages VS Code du profil Default | Git, Marketplace et Dev Containers hors du démarrage | [19 nov.](2026-11-19-demarrage-vscode.md) | Posés. Fenêtre 5,7 s → 5,0 s à froid. `kilo serve` vers 15 s au lieu de 23–26 s. Le reste est le PC |
