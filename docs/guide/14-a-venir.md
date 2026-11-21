# 14. À venir et points à vérifier

[Index](../README.md) · Précédent : [Scripts et tests](13-scripts-et-tests.md)

## PR ouvertes en brouillon (non fusionnées)

Ces changements **ne sont pas sur `master`** : ne pas s'y fier au quotidien.
Contenu relevé le 21 novembre 2026 dans la description des PR.

### PR #19 — Carte et FTS : justesse et passage à l'échelle

Branche `cursor/pr19-carte-fts`, ouverte le 1er novembre 2026.

- **FTS (`carte_fts`, `/cherche`)** : portée par défaut = affaire courante +
  référence (`portee=toutes` sur demande) ; un résultat d'une autre affaire
  arrive sans crochets, « à confirmer, carte_stage pour citer » ; un
  identifiant à tiret ou à point (`REQ-042.`) est cherché tel quel ; sortie
  « N sur M résultats » avec `offset` ; erreur explicite sur une requête
  invalide.
- **Carte (`carte_search`)** : FTS5 insensible aux accents, recherche par
  début de mot (« therm » trouve « thermique », plus « exotherme »), résultats
  groupés par affaire, mode secours annoncé si aucun résultat ne contient
  tous les mots.
- **Index** : `doc_extract` met aussi à jour l'index FTS de l'affaire.
- **Tableau** : les 50 affaires gardées sont les plus récemment actives ;
  filtres `--sous-dossier` et `--annee`.
- **Migration** automatique vers une base unique `<projet>/.agent-lab/fts.sqlite`
  (`carte.json` renommé `carte.json.v1`).
- Aucun outil MCP ajouté. **À vérifier** : la PR annonce « 29 outils » alors
  que `master` en compte 30 ; elle date d'avant plusieurs fusions et devra
  probablement être remise à jour sur `master`.

### PR #21 — Lot 7 : visualiseur local des traces Kilo

Branche `cursor/lot7-traces-985b`, ouverte le 7 novembre 2026.

- Commande `.\lab.ps1 trace` (ou `python tools\agentlab_trace.py`) : lecture
  **seule** de `kilo.db`, page HTML autonome dans
  `%LOCALAPPDATA%\agent-lab\traces\`, sans nouvelle dépendance.
- Frise des sessions filtrable, secrets masqués.
- Alertes déterministes : `/noter` qui touche un livrable, « dit ≠ fait »,
  citation `[Wn]` sans appel web, outil en `deny` (via
  `detect_kilo.kilo_evaluate_action`).
- 18 tests (`tests/test_traces.py`). Section prévue dans `docs/usage.md`
  (« Relire une trace Kilo »).
- **À vérifier** : `lab.ps1` n'existe pas sur `master` ; la PR l'ajoute.

Quand l'une de ces PR sera fusionnée : mettre à jour
[Affaires et projet](07-affaires-et-projet.md) (carte, FTS, tableau) ou
[Scripts et tests](13-scripts-et-tests.md) (traces), puis retirer sa section ici.

## Points « à vérifier »

| # | Point | Où |
|---|---|---|
| 1 | La tête de `master` documentée est `cad0153` (19 novembre), pas `b7e4f4d` (15 novembre) mentionné dans le cadrage | [Index](../README.md) |
| 2 | Aucun « coach » (agent, mode, commande ou skill) sur `master` | [Agents](03-agents-et-modes.md#le-coach) |
| 3 | Rôle exact des plugins `case-gitignore.mjs` et `lab-versions.ts` | [Permissions](04-permissions.md#les-plugins-kilo-deuxième-ligne) |
| 4 | Prise en compte immédiate d'une préférence sur le poste Windows (vérifiée dans le code Kilo 7.8.28 seulement) | [Mémoire](06-memoire.md#préférences-chargées-au-démarrage) |
| 5 | Les appels internes de Kilo (titre, compaction) reçoivent-ils `preferences.md` ? | [Mémoire](06-memoire.md#confidentialité--ce-qui-part-vers-albert) |
| 6 | Installation du plugin Zotero `plugins/zotero-find-file/` | [Sources externes](10-sources-externes.md#zotero-désactivé-par-défaut) |
| 7 | Nombre exact de tests pytest (plus de 700 fonctions `test_` ; `maintainer.md` dit 542) | [Scripts et tests](13-scripts-et-tests.md#tests) |
| 8 | PR #19 à remettre à jour sur `master` (29 → 30 outils) | ci-dessus |
| 9 | `write_office.py pdf` échoue (`IndexError: no such group`) sur une citation de mail `[…msg.md#mail]` : constaté en générant l'export de cette doc le 21 novembre ; `export_docs.py` neutralise les exemples, le moteur des livrables n'est pas corrigé | [Scripts et tests](13-scripts-et-tests.md#exporter-la-documentation) |
