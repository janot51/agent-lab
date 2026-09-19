# Dépannage

Pour qui : un symptôme, un premier geste. Lancer `doctor.py` **avant** de
laisser un agent « réparer ».

```powershell
& $env:AGENT_LAB_HOME\.venv\Scripts\python.exe $env:AGENT_LAB_HOME\doctor.py
```

Chaque `ECHEC` critique affiche la commande de correctif. Les `NOTE` ne
bloquent pas.

| Symptôme | Cause probable | Premier geste |
|---|---|---|
| L'agent écrit `parse_pdf.py` / `pip install pdfplumber` | MCP absent, skills non chargées, ou workspace = `agent-lab` | `doctor.py` ; vérifier 12 tools ; ouvrir le dossier **affaire** |
| `Permission denied` sur `sources/*.pdf` | Verrou lecture des binaires, **voulu** | Passer le chemin à `doc_extract`. Ne pas élargir `permission.read` |
| Inventaire vide | Fichiers hors `sources/` | `/intake`, accepter le déplacement, ou ranger à la main |
| L'agent « sauvegarde » une image du chat, le fichier n'existe pas | Pas de chemin disque : les octets sont dans `kilo.db`. `Copy-Item` invente un succès | `doc_stage_image(dest="schema.png")` ou `/stage-image nom.png` → `sources/images/`. Relancer Kilo si le MCP n'a pas encore les 12 tools |
| Image cassée dans `output/*.md` | Lien `sources/…` relatif au fichier, pas à l'affaire | Coller `../sources/images/…` (ligne `markdown_from_output` du tool) |
| Image absente du Word / PDF | Ancien `write_office` ignorait `![](…)` | Régénérer avec `doc_write_docx` / `doc_write_pdf` |
| L'agent rasterise tout un PDF « pour la vision » | `pages` omis ou `all` | `doc_render_pages(file=..., pages="4")` ou `figure="2"`. `/render-pages`. Jamais un dump |
| Wiki `WIKI FAILED` / 401 | Token absent, périmé, ou compte sans droit ATHENA-XIFU | `wiki.py diagnose`. Compte **personnel**. Fallback : export PDF dans `sources/` |
| L'agent cite le wiki comme une mesure | Skill wiki non chargée, ou `wiki_stage` sauté | Chiffre wiki = « à confirmer ». Ancrer, NOTES.md « mémoire » |
| L'agent télécharge des PJ Confluence | Hors contrat v1 | URL + noms seulement. Cherry-pick manuel |
| L'agent rend la page 2 pour « figure 2 » | Confusion figure / page | `figure="2"` (légende localisée). `pages` = index de feuille PDF seulement |
| Colonnes de datasheet entrelacées | Page routée en `layout` | `doc_extract(file=..., layout="off")` sur ce fichier |
| Tableau sans filets illisible | Page restée en `native` | `doc_extract(file=..., layout="on")` |
| Page blanche / `method:none` | Scan, pas de texte natif | `vlm="auto"` **si** le gateway accepte les images. Sinon : OCR hors bande, pas Tesseract « jour 1 » |
| Chiffre plausible mais faux dans un PV | Valeur `method:vlm` non marquée | Relire l'ancre ; écarter ou « à confirmer » |
| Word sans charte | Pas de `templates/reference.docx` | Y déposer le gabarit maison, régénérer |
| Word / PDF plein de `$\rightarrow$` / `\Omega` | LaTeX recopié par le modèle, non compilé | Régénérer : l'inline simple s'aplatit en Unicode. Dans le `.md`, écrire `→` et `Ω` |
| Formule display illisible / TeX brut dans Word | `$$` absent, ou `\begin{align}` | Une équation par `$$…$$`. Pas d'alignement AMS. Relancer `doc_write_*` |
| Mermaid en texte brut dans Word / PDF | Playwright ou navigateur absent, ou diagramme invalide | `doctor.py` (NOTE Navigateur Mermaid). Correctif : `"$env:AGENT_LAB_HOME\.venv\Scripts\python.exe" -m playwright install chromium`. Derriere un proxy TLS d'entreprise : `$env:NODE_TLS_REJECT_UNAUTHORIZED=0`. Relancer `doc_write_*`. Le `.md` garde le fence. |
| Modèle qui n'enchaîne pas / n'appelle pas les tools | Mauvais Model ID, thinking allumé sur Flash | Vérifier `MODEL_FLASH` vs `MODEL_QWEN_THINK` dans `kilo.jsonc` |
| `plan` ne raisonne pas | Un seul ID Qwen côté gateway | Demander `MODEL_QWEN_THINK` distinct à l'admin |
| `pymupdf4llm` refuse de s'importer | Versions désappariées | `pip install --force-reinstall pymupdf pymupdf4llm` |
| `install.ps1` meurt sur `py -3.13` | Ancien installeur | `git pull` : le stderr de `py.exe` n'est plus fatal |
| `case_lint` rouge **dans ce dépôt** | Le lint est fait pour une affaire | Normal. Ne pas « corriger » agent-lab |
| Dialecte hérité, test d'acceptation n°2 échoue | `fileRegex` ne contrôle pas la lecture | Accepté. Compenser par les tests 1 et 5 de [ACCEPTANCE.md](ACCEPTANCE.md) |
| Gateway timeout / 401 sur le VLM | Multimodal filtré, ou `.env` non exporté | Laisser `vlm=off`. Le reste de la chaîne n'en dépend pas |
| `/ingest` coincé sur Starting / Delegating work | Commande en `subtask` + agent `mode: subagent` : l'invite de permission du fils n'apparaît pas | `git pull` puis `detect_kilo.py --apply`, fermer VS Code |
| Config Kilo « perdue » | `--apply` sans sauvegarde visible | Chercher `kilo.jsonc.bak-AAAAMMJJ-HHMMSS` à côté du fichier |
| `--apply` refuse d'écrire : `additionalProperties` (`indexing`, `subagent_*`, flags `experimental`) | Schéma figé plus vieux que Kilo | `git pull` : `--apply` conserve ces clés. Ne pas les retirer à la main |

## Repli MCP down

Jamais un script dans l'affaire. Depuis la racine de l'affaire :

```powershell
$py = "$env:AGENT_LAB_HOME\.venv\Scripts\python.exe"
& $py "$env:AGENT_LAB_HOME\scripts\extract.py" --in sources --out extracts --root .
& $py "$env:AGENT_LAB_HOME\scripts\wiki.py" search --query "qualification"
& $py "$env:AGENT_LAB_HOME\scripts\case_lint.py"
& $py "$env:AGENT_LAB_HOME\scripts\write_office.py" docx --in extracts\pv.md --out output\pv.docx
```

Si ça échoue aussi : s'arrêter, coller le message. Ne pas compenser.

## Ce qu'il ne faut pas faire

- `pip install` dans l'affaire
- Élargir `permission.read` sur `sources/**/*.pdf` « pour déboguer »
- Pointer `skills.paths` vers une copie locale de skills dans l'affaire
- Restaurer un `.venv` copié d'un autre PC
