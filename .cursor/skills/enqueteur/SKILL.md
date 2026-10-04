---
name: enqueteur
description: Enquête un film Pellicule (events.jsonl), compare au harness, classe les écarts harness et Pellicule. Déclenché par « enquête le film », « events.jsonl », « écart harness », « écart Pellicule ».
---

# Enquêteur de film Pellicule

Ce skill vit dans `.cursor/skills/enqueteur/` — **pas** dans `skills/` du dépôt, qui est chargé par Kilo pendant une affaire.

## Consignes

1. **Comparer** — Lancer depuis la racine d'agent-lab :

   ```powershell
   .\.venv\Scripts\python.exe scripts\film_compare.py --session <chemin_dossier_session> --out films\<id_session>\BILAN.md
   ```

   Si le chemin de session manque, le demander explicitement ; ne pas deviner. Une session Pellicule = en pratique **un** prompt `FILM:<id>` (voir [docs/film.md](../../../docs/film.md)) ; n'enquête pas un film multi-prompts mélangés sans que l'utilisateur le demande.

2. **Lire le bilan** — Interpréter les codes Pellicule (`MODE`, `DESACCORD`, `ACCORD_INCONNU`) comme des signaux caméra, pas des trous harness. Un `ABSENT` sur `bash` / `task` peut refléter un autre nom d'outil dans le jsonl : proposer d'élargir le scénario seulement après citation d'une ligne réelle du film.

   Ouvrir `films/<id>/BILAN.md`, puis seulement les fichiers cités ou pertinents pour les écarts :
   - `agents/chef.md`
   - `skills/<nom>/SKILL.md` si le scénario JSON indique un `skill`
   - `config/kilo.base.jsonc` si l'écart est une permission

3. **Pellicule** — Si l'utilisateur donne le chemin du clone Pellicule, lire le module indiqué par l'hypothèse (`policy/engine.py`, `mode_detect.py`, `mcp_ingest.py`, etc.). Sinon, nommer le fichier et le changement proposé sans ouvrir le dépôt.

4. **Corrections proposées** — Ajouter au bilan une section `## Corrections proposées` avec un diff indicatif par dépôt (agent-lab vs Pellicule). **Ne pas** éditer le code des deux projets, **ne pas** lancer `detect_kilo.py --apply`, **ne pas** toucher à l'affaire ouverte dans VS Code.

L'utilisateur applique ensuite les diffs dans d'autres chats Cursor, rejoue le prompt `FILM:<id>` concerné, et relance le comparateur.
