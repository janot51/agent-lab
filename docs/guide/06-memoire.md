# 6. Mémoire personnelle et préférences

[Index](../README.md) · Précédent : [MCP `lab`](05-mcp-lab.md) · Suivant : [Affaires et projet](07-affaires-et-projet.md)

Fusionnées sur `master` : M1 (#23), M2 (#24), « préférences chargées
d'office » (#26). En cas d'écart, le code gagne (`scripts/personal_memory/`,
`scripts/personal_memory_control.py`, `mcp/agent_lab_memory.py`,
`config/detect_kilo.py`) ; pour le comportement des agents,
`skills/memoire-personnelle/SKILL.md`, `agents/eliza.md` et `agents/chef.md`
gagnent.

## En bref

- La mémoire personnelle de Vivian vit **hors du dépôt et hors des
  affaires**, dans un dossier de profil. `memory.json` y est la seule source
  de vérité.
- Rien n'y entre sans un geste humain au clavier : `declare` pour une
  préférence dite par Vivian, ou une revue confirmée par **`CONFIRMER`** pour
  une observation proposée par un agent. **Aucun outil MCP n'applique une
  revue** : l'application est réservée à l'humain, via
  `scripts/personal_memory_control.py`.
- Les préférences confirmées sont recopiées dans `preferences.md`, que Kilo
  **charge d'office** dans les consignes de tous les agents, à chaque appel.
- Le reste du profil (les observations) ne se lit qu'à la demande, avec
  `/memoire` et l'accord de lecture.
- Un **fait d'affaire** (valeur, date, décision, mesure) va dans le
  `NOTES.md` de l'affaire, jamais dans le profil.

```text
Vivian au clavier ──declare + CONFIRMER──────────────┐
Eliza / Chef ── memory_propose ──> revue ──--apply + CONFIRMER──> memory.json (source unique)
                                                          │ régénère
                                     preferences.md <─────┤──> memory.md (vue humaine)
                                           │ champ « instructions » de la config Kilo globale
                                           └──> consignes de tous les agents, à chaque appel
memory.json ── /memoire + accord de lecture ── memory_context ──> observations lues à la demande
```

## Où vit la mémoire

Racine : `AGENT_LAB_MEMORY_HOME`, sinon `%LOCALAPPDATA%\AgentLab\PersonalMemory`
(`~/.local/share/AgentLab/PersonalMemory` hors Windows). Un profil est un
sous-dossier, par défaut `person-demo-vivian`.

| Fichier du profil | Rôle |
|---|---|
| `memory.json` | Source de vérité (`kind` = `preference` ou `observation`), validée par `schemas/personal-memory-v1.schema.json` |
| `memory.json.bak` | Copie avant chaque écriture ; purgée à l'oubli ; pas de restauration automatique |
| `memory.md` | Vue lisible pour l'humain ; jamais injectée au modèle |
| `preferences.md` | Copie dérivée **chargée par Kilo** ; ne jamais l'éditer à la main ; 0 octet = interrupteur off ou rien d'injectable |
| `preferences.off` | Marqueur de l'interrupteur off |
| `.memory_state/` | Revues en attente (`.snapshot.json`, `.confirmed`, `.consumed`) |
| `.memory.lock` | Verrou d'écriture (attente jusqu'à 30 s) |

## Le serveur MCP `memoire` : 7 outils

`mcp/agent_lab_memory.py`, séparé de `lab` (aucun `case_dir`). Tous les
outils sont en `ask` pour Eliza et Chef, en `deny` pour les autres agents.

| Outil | Rôle |
|---|---|
| `memory_status` | État du profil, revues en attente, compteurs |
| `memory_set_profile` | Choisir le profil ; `power=off` ferme la session et **efface les revues en attente** |
| `memory_grant_read_access` | Accord de lecture ; expose `entry_previews` |
| `memory_context` | Lire des entrées filtrées (au plus 8 entrées, 4 000 caractères par requête) |
| `memory_propose` | Proposer une observation ou une préférence de méthode remarquée hors affaire |
| `memory_create_review` | Figer les propositions en une revue (`review_id`) |
| `memory_forget_prepare` | Préparer l'oubli d'une entrée (par son id `pref-…` / `obs-…`) |

Il n'existe **pas** de `memory_apply_review`.

## Écrire dans la mémoire (geste humain)

**Une préférence dite par Vivian** se tape au clavier, dans un terminal :

```text
python scripts/personal_memory_control.py declare person-demo-vivian
```

La phrase se saisit à la ligne « Phrase à déclarer » (pas en argument). Le
contrôleur affiche les avertissements et l'avis du classeur, puis demande
`CONFIRMER <8 premiers caractères de l'empreinte>`.

**Une revue proposée par un agent** (`memory_propose` puis
`memory_create_review`) s'applique ainsi :

```text
python scripts/personal_memory_control.py person-demo-vivian <review_id> --apply
```

**Oublier une entrée** : `memory_forget_prepare` (via `/memoire`), puis la
même commande `--apply`.

Kilo refuse à tous les agents toute commande contenant
`personal_memory_control` (`bash` en `deny`) : seul Vivian la lance.

### Quand Eliza ou Chef propose `declare`

- **Dans le tour** : Vivian énonce une préférence (« je préfère… », « je veux
  bien que… », « retiens que je veux… »). L'agent cite la phrase entière,
  donne la commande `declare`, dit qu'elle peut la laisser non écrite. Il ne
  lance rien et n'appelle pas `memory_propose`. Si `declare` refuse la
  phrase, c'est Vivian qui reformule (l'agent ne propose une formulation que
  sur demande explicite, une seule).
- **À l'arrêt** (« on s'arrête », « merci, à demain » ; un simple « merci »
  ne suffit pas) : au plus une question par session, jamais au milieu d'une
  section de livrable, fondée sur au moins deux phrases de Vivian encore
  présentes mot pour mot dans le fil (pas le résumé de compaction). L'agent
  cite, demande si elle veut en faire une règle de travail, et ne la rédige
  pas.
- **Contradiction** avec une préférence chargée : l'agent montre les deux et
  demande laquelle garder ; la nouvelle est d'abord déclarée, puis l'oubli de
  l'ancienne est préparé.
- **Fait d'affaire** demandé « en mémoire » : il reste dans `NOTES.md` ;
  aucune préférence n'est fabriquée.

## Préférences chargées au démarrage

`python config/detect_kilo.py --apply` ajoute le chemin absolu de
`<racine>/<profil>/preferences.md` au champ `instructions` de la config Kilo
**globale** (`%USERPROFILE%\.config\kilo\kilo.jsonc`). Les autres entrées
`instructions` sont conservées.

- `--apply` ne se relance **pas** après `declare` : il n'inscrit qu'un chemin.
  À refaire seulement si le profil, la racine ou l'interrupteur
  `AGENT_LAB_MEMORY_INSTRUCTIONS` changent. Après le premier `--apply`,
  fermer puis rouvrir VS Code une fois.
- Kilo relit le fichier à chaque appel : une préférence confirmée sert dès le
  message suivant, dans toutes les sessions, et survit à la compaction.
  (Vérifié dans le code de Kilo 7.8.28 ; **à vérifier** sur le poste Windows
  par l'essai 2 de la recette.)
- Portée : tous les agents (le schéma Kilo n'a pas d'`instructions` par agent).
- Rang : les préférences de ton cèdent devant les règles de livrable (zéro
  persona) ; les préférences de méthode s'appliquent toujours, sans lever une
  règle de preuve ou de citation ni changer une permission.
- Exclues même après `CONFIRMER` : une phrase qui contient une mesure, un
  chemin ou un nom d'affaire, ou un secret (`PROFILE_WARN_*`). Plafonds :
  30 préférences, 2 000 caractères.

## Interrupteurs

| Geste | Effet |
|---|---|
| `python scripts/personal_memory_control.py preferences person-demo-vivian off` | Vide `preferences.md` ; `memory.json` intact |
| `… preferences person-demo-vivian on` | Régénère le fichier |
| `… preferences person-demo-vivian status [--fix]` | ON/OFF, nombre, exclusions, à jour ou PÉRIMÉ |
| `/memoire off` (`memory_set_profile power=off`) | Ferme la lecture et efface les revues en attente |
| `AGENT_LAB_MEMORY_INSTRUCTIONS=0` puis `--apply` | Retire `preferences.md` de la config Kilo |

## Confidentialité : ce qui part vers Albert

- À chaque appel de modèle : l'en-tête et le contenu de `preferences.md`
  (probablement aussi les appels internes de Kilo, titre et compaction :
  **non vérifié**).
- Après `/memoire` et l'accord : les entrées lues.
- Au moment d'un `CONFIRMER`, si le classeur consultatif est actif et a une
  clé : les phrases de la revue et un extrait de `NOTES.md` (1 500
  caractères par défaut).
- Jamais : `memory.json` entier, les ids, `memory.md`.

## Dépannage

| Symptôme | À vérifier |
|---|---|
| Préférences non appliquées | `preferences <profil> status` ; chemin présent dans `kilo.jsonc` global ; VS Code rouvert après `--apply` |
| `--apply` affiche « memory.json absent » | `AGENT_LAB_MEMORY_PROFILE` ne correspond pas au dossier réel |
| `status` dit PÉRIMÉ | `status --fix` |
| Préférence confirmée absente | Mesure, chemin, nom d'affaire ou secret (« exclue(s) »), ou plafond dépassé |
| Confusion `/memory` | `/memory` et `kilo_memory_*` sont la mémoire propre de Kilo |

## Recette rapide

Sur une affaire de test, avec des phrases fictives : chargement d'office
(« Quelles préférences personnelles appliques-tu ? »), rafraîchissement en
pleine session, survie à `/compact`, fait d'affaire renvoyé vers `NOTES.md`,
off / on, mesure exclue, nettoyage par oubli. Le plan d'essais Windows
d'origine (C1–C4, canari, oubli B6) est archivé :
[archive/plan_essais_windows_M1_M2.md](../archive/plan_essais_windows_M1_M2.md).

---

## Annexe : détails techniques

### Dépendances

- **`jsonschema`** : déjà présent dans `requirements.txt` (validation config Kilo) ; réutilisé pour valider `memory.json` contre `schemas/personal-memory-v1.schema.json`. Choix technique maintenu (pas d’exigence stdlib-only sur ce lot). Le client « indépendant de Kilo » n’est pas stdlib-only : il partage ces dépendances pip du lab.
- Distinct des parseurs documentaires / citations.

### Plafonds techniques

| Paramètre | Valeur |
|---|---|
| `statement` | 500 caractères |
| Entrées max | 200 |
| Fichier max | 2 Mo |
| Sélection | 8 entrées, 4000 car. par requête |
| Budget session (nouveaux caractères) | 4000 car. cumulés sur entrées **non encore vues** en session |
| Expiration snapshot revue | 3600 s |

#### Sélection et `purpose`

- Codes `purpose` autorisés : `read`, `preference`, `observation`, `recall` (filtrage sur `kind` / usage).
- `topic_code` n’est **pas** une liste fermée : aiguille de texte (sous-chaîne) dans `statement`, `domain` et `context_summary`. Chaîne vide = tout le profil autorisé.
- Réutiliser une entrée déjà servie en session **ne consomme pas** le budget de nouveaux caractères : les requêtes successives légitimes ne vident pas le profil.
- Les champs exposés au contexte sont une **liste fermée** ; `id` et `links` restent opaques (pas de chemins `..`, pas d’URL techniques).

### Empreinte revue (canon)

- Unicode **NFC** sur toutes les chaînes.
- Objet signé : `{profile_id, expected_revision, operations, created_at, expires_at}`.
- JSON : clés triées, séparateurs `,` `:` sans espaces, UTF-8.
- SHA-256 hex sur les octets canoniques.
- Snapshot `.snapshot.json` **immuable** ; approbation `.confirmed` (digest exact) ; consommation `.consumed` après application.

### Menace et limites

Un acteur avec les **droits OS** sur le répertoire profil peut modifier ou supprimer tous les fichiers : le modèle **ne promet pas** une non-falsifiabilité absolue contre ce scénario.

Séparation robuste côté processus :

- État revue (snapshot + empreinte couvrant `created_at` / `expires_at`).
- Approbation humaine (fichier sidecar + saisie `CONFIRMER <préfixe digest>` ; pas de bypass `approved=True` sans confirmation valide).
- Consommation (sidecar ; rejeu refusé).

Ces mécanismes protègent contre mutations accidentelles, bugs et scénarios de test réalistes, **pas** contre un même compte OS qui réécrit librement les fichiers.

### Contrôleur humain

```text
python scripts/personal_memory_control.py <profil> <review_id> [--apply]
python scripts/personal_memory_control.py declare <profil>
python scripts/personal_memory_control.py preferences <profil> off|on|status [--fix]
```

`<profil>` est un `profile_id` (résolu sous `AGENT_LAB_MEMORY_HOME`) ou un chemin de profil. Le contrôleur affiche les opérations exactes et l'empreinte ; il exige un terminal et la saisie **`CONFIRMER <8 premiers car. digest>`** (ou digest complet). Aucun booléen `approved` accepté hors ce flux. `preferences` n'exige pas de terminal et ne modifie pas `memory.json`.

### Client hors Kilo

```text
python scripts/personal_memory_client.py export|validate|dry-run|import-prepare ...
```

### Oubli et purge

1. Préparation revue `delete` (sans auto-confirmation).
2. Application document après confirmation humaine.
3. Drapeau `incomplete_purge` **avant** mutation de backup/copies ; levé après purge réussie.
4. Reprise : `complete_purge_after_crash()` termine la purge puis lève le drapeau.

Pas de restauration automatique depuis `.bak` au démarrage.

### Verrouillage et I/O

- Écritures critiques : fichier temporaire, `fsync`, `os.replace` (`scripts/personal_memory/atomic_io.py`). `preferences.md` est écrit de la même façon.
- Verrou exclusif sur `.memory.lock` (`fcntl.flock` en POSIX, `msvcrt.locking` sous Windows), non bloquant mais réessayé toutes les 50 ms pendant 30 s au plus (`MEMORY_LOCK_TIMEOUT_SECONDS`) ; au-delà : « verrou profil indisponible (délai dépassé) ».

### Garde-fous profil (M2.1, moteur)

Refus **déterministes** à la proposition et à l'application (`scripts/personal_memory/guard.py`) :

- Chemins d'affaire (`extracts/`, `NOTES.md`, plusieurs segments `projets/lyra/NOTES.md`, segment intermédiaire `dossier/sous/extracts/`, UNC `\\serveur\partage\...`, `voir:NOTES.md`, `Users/janot/a.md`). Une URL est refusée si elle contient `/../`, `#page:` ou se termine par `NOTES.md` / `AGENTS.md`. `https://docs.python.org/3/tmp/x` n'est pas un chemin. « notes courtes », « 2/3 » et « entrée/sortie » ne le sont pas.
- Valeurs avec unités (W, V, °C, Hz, €, %, kg, mm, µs, N, tr/min, bar, Go, To, …). `min` et `h` seuls ne sont pas des unités. « un » ou « une » devant une unité d'une seule lettre (`A`, `V`, `W`, `N`, `K`, `s`) n'est pas une mesure : « j'ai un A en tête », « deux V de suite ». Un nombre en lettres devant une unité écrite (« trois watts ») et un chiffre devant une lettre (« 3 W ») restent des mesures. « je veux 80 % de couverture » est refusé par un MCP aveugle et accepté, avec avertissement, par le contrôleur humain (`declared` / `user`, hors MCP).
- Noms d'affaires connus : `AGENT_LAB_MEMORY_AFFAIR_NAMES`, fichier `AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE` (UTF-8 avec ou sans BOM), ou dossiers d'affaire trouvés en remontant depuis `AGENT_LAB_MEMORY_PROJECT_ROOT` (à défaut le répertoire courant du processus) jusqu'à `.agent-lab`. Cette borne se pose à la main au-dessus des affaires : aucun bootstrap ne la crée. `AGENT_LAB_HOME` ne désigne que la toolbox. Ce n'est pas le `projet.json` de la carte : deux fichiers, deux rôles, deux `find_project` (CLI/mémoire = dossier `.agent-lab` ; carte = `projet.json`). Ils peuvent pointer deux racines. Une fois la carte utilisée sous un `projet.json` valide, `.agent-lab/carte.json` peut apparaître comme cache : ça ne remplace pas le geste si on n'a que la mémoire. Le schéma Kilo `McpLocalConfig` autorise `cwd` : la config pose `cwd: "."` (chemin relatif au workspace, d'après le schéma). Ce dépôt n'a pas vérifié que le processus Kilo sous Windows honore ce champ. Le refus `PROFILE_GUARD_AFFAIR_NAME` et l'avertissement `PROFILE_WARN_AFFAIR_NAME` citent jusqu'à cinq tokens matchés dans le texte, sans lister le registre.
- Liste vide : un seul avertissement `PROFILE_WARN_AFFAIR_NAMES_EMPTY` (démarrage stderr, champ `affair_names_warning` de `memory_status`, contrôleur). `memory_status` ne contient pas de chemin absolu. Le cache des noms suit l'environnement, le mtime du fichier et l'apparition d'un dossier d'affaire.
- Motifs « secret » simples.
- **Leçon ≠ fait** : si `source_sentence` est fournie, le `statement` ne doit partager aucun trigramme de mots avec la source, ni dépasser le seuil de recouvrement lexical (`AGENT_LAB_MEMORY_LESSON_OVERLAP_MAX`, défaut 0,30). Seule l'empreinte SHA-256 de la source est conservée. Sous un projet `.agent-lab`, toute proposition d'agent (préférence ou observation), y compris sans `origin` ou avec `declared`/`user` non issu d'un canal humain marqué, exige `source_sentence`. Le MCP force `observed` et `eliza` ou `chef`.
- Décision janot51 : un appel MCP ne peut jamais recopier la source, quel que soit le `kind`, le marqueur de préférence ou le registre. Une préférence dite par Vivian passe uniquement par `declare` ; un fait d'affaire va dans `NOTES.md` et ne produit aucune proposition. La phrase exacte n'entre que par `python scripts/personal_memory_control.py declare <racine>` : saisie au clavier sur un terminal, avertissements, avis du classeur, puis `CONFIRMER` et l'empreinte. Ce chemin appelle `_propose_declared`, qui n'est pas un argument de `propose_candidate`. Un processus local qui peut exécuter Python peut encore contourner (pseudo-terminal, appel de la méthode interne, écriture directe du fichier). La barrière réelle est la permission bash de Kilo et la vigilance de la personne qui tape. Un champ `origin` `declared` / `user` sans cet appel interne est un agent : recopie interdite, leçon exigée sous projet. La recopie n'est acceptée que si l'énoncé est exactement la phrase tapée, qu'il commence par un marqueur de préférence, et qu'aucun « que » ou « qu' » ne suit tout de suite le marqueur ni « noter » ou « dire ». Les marqueurs de tête sont « je préfère », « je veux », « je n'aime pas », « j'aimerais bien », « j'aimerais », « j'aime », « retiens que je » et « j'ai besoin ». « retiens que je veux être contredit » passe : « que » est dans le marqueur « retiens que je ». « je veux bien que… » passe aussi : « bien » sépare « je veux » de « que ». « je préfère qu'on… », « je veux que… » et une phrase qui ne fait que contenir le marqueur plus loin (« Pour la suite, je préfère être contredit ») sont refusées. « qu' » collé au marqueur est refusé, y compris « je préfère qu'on livre le cryostat lundi », « je veux qu'on livre… » et « j'aimerais qu'on livre le cryostat lundi ». « je veux bien que… », « j'aime savoir que… », « je veux bien qu'on me demande de confirmer » et « j'aimerais bien qu'on… » passent : un mot sépare le marqueur de « qu' ». Quand declare refuse pour ce motif, le message propose une reformulation, par exemple « je préfère être tutoyé » ou « je veux bien qu'on… ». La personne qui tape fait autorité. La phrase est refusée si elle contient un caractère Cc, une séquence ANSI ou OSC, un autre caractère Cf que U+200D et U+00AD (ceux-là sont retirés). Les mêmes Cc et Cf, ainsi que la plage C1, sont refusés dans l'énoncé, la raison, le domaine, le résumé de contexte et le résumé de preuve, y compris à l'import. Hors énoncé et hors id, un retour à la ligne, un retour chariot ou une tabulation est admis et reste échappé à l'affichage. Une BOM en tête de champ est retirée. Le contrôleur échappe ces caractères à l'affichage, y compris « Oubli cible ». La phrase est aussi refusée si elle contient `CONFIRMER` suivi d'un groupe hexadécimal de 4 caractères ou plus, ou une empreinte hexadécimale continue de 8 caractères contenant une lettre a-f. Si les 8 premiers caractères de l'empreinte réelle sont dans la phrase sans espaces, la revue est effacée. `--apply` refuse une revue `declare` et un ajout d'origine `declared` ou `user`, même si le champ de canal a été retiré et l'empreinte recalculée. Un import ou une restauration (`replace_document`) n'est jamais effacé pour cela. Si cette revue réintroduit une préférence déclarée dont l'id est dans `deleted_ids`, si une ligne devient `declared` ou `user` alors que le profil ne la tient pas pour telle, ou si une préférence déclarée change hors `retention` et `updated_at`, `--apply` refuse et conserve le fichier. Le message est « Import refusé » ou « Restauration refusée ». Un export importé dans un profil neuf, sans entrée et sans `deleted_ids`, passe. Un id `declared` ou `user` absent d'un profil qui a déjà une entrée ou un oubli est refusé : la préférence nouvelle passe par `declare`. Ce contrôle vit dans `assert_applyable` : il s'exécute avant `CONFIRMER`, avec ou sans `--apply`, et `apply_review` refuse la revue même si elle a été confirmée. Seule la commande declare, dans la même exécution, passe le refus d'origine déclarée. Confirmer sans `--apply` exige aussi un terminal. Ce contrôle de terminal a lieu avant la purge : `declare` et le contrôleur effacent ensuite les revues `declare` et les ajouts non appliqués. Noms, chemins et secrets restent bloquants. Une mesure sur ce canal n'est qu'un avertissement. Il n'y a pas de drapeau `--test-stdin`. Kilo 7.8.28 découpe la ligne en sous-commandes avec tree-sitter (bash et PowerShell). Chaque sous-commande est évaluée en findLast, et un seul refus bloque toute la demande. Décision du 14/11/2026 : ingest et deliver ont de nouveau le shell de leur script, comme avant `8223de9`. Ingest lance `extract.py`, deliver lance `write_office.py`. Leur bloc garde `*personal_memory_control*` en refus, après les allow. Les allow globaux restent retirés : les agents intégrés ne sont pas tranchés. `*>*` reste refusé en global. `*/..*`, `*../*`, `*~?.py*`, `*$(*` et l'accent grave restent refusés. `cd`, `pushd` et `Set-Location` ne passent pas par ces motifs : c'est `external_directory` qui juge la sortie du dossier.
- Appel MCP sans projet `.agent-lab`, ou avec un registre de noms vide : une mesure est un refus (`PROFILE_GUARD_BUSINESS_FACT`) et `source_sentence` est exigée. Le contrôleur humain hors MCP garde `PROFILE_WARN_MEASURE`.
- Une mesure sans nom d'affaire et sans chemin (`80 %`, `50 €`, `60 °C`) produit `PROFILE_WARN_MEASURE` et n'est pas refusée, sauf dans le cas MCP aveugle ci-dessus. Le refus reste si un nom connu ou un chemin (`sources/note.md`, pas le mot `sources/références`) est présent. Un import n'est pas bloqué pour ce seul avertissement.
- `epistemic.reason`, `evidence.summary`, `domain`, `context_summary` et `id` sont contrôlés. `contest_entry` aussi.
- `update` et `replace_document` (import, restauration) passent par le même garde-fou. Un import non conforme est refusé (`IMPORT_GUARD_BLOCKED`), pas fusionné.

Le contrôleur humain imprime des avertissements (`PROFILE_WARN_*`) avant `CONFIRMER` ; ils ne bloquent pas seuls.

**Oubli** : `memory_forget_prepare` / `forget_entry_prepare` n'acceptent qu'un id d'entrée existant ; les ids `review-demo-*` sont refusés (`FORGET_ID_IS_REVIEW`). L'opération de revue inclut le `statement` oublié.

**Identifiants** : si `entry_id` est vide, id stable `pref-` / `obs-` + préfixe SHA-256 du contenu canonique (plus de `hash()` Python).

**Limites connues** : paraphrase sans chiffre, sans unité reconnue et sans nom enregistré ; nom absent du registre ; inférence non écrite dans le `statement` ; unité hors liste (`min`, `h`, `m` et `g` seuls). Le classeur LLM ci-dessous est consultatif et ne comble pas ces trous tout seul.

### Classeur consultatif (contrôleur humain)

`scripts/personal_memory/advisor.py` est appelé uniquement par `personal_memory_control.py`, après les avertissements et avant `CONFIRMER`. L'agent MCP ne voit pas l'avis. L'avis n'est pas bloquant et n'entre pas dans l'empreinte de la revue. Un `NOTES.md` illisible (fichier en ligne seulement, permission refusée) n'empêche pas la confirmation : l'extrait est alors vide.

Quand le classeur est actif, l'extrait de `NOTES.md` ne part que si une clé est présente, l'URL est autorisée et l'extrait n'est pas vide. Le contrôleur nomme le modèle et l'hôte réel de l'URL. Sinon il dit pourquoi rien ne part : « pas de clé », « URL refusée : HTTPS requis », « NOTES vide ou illisible ». Un module classeur impossible à importer affiche « Avis indisponible » et la confirmation reste possible. La justification affichée est un avis du modèle : séquences OSC et ANSI retirées, repli NFKC et homoglyphes cyrilliques ou grecs avant de neutraliser `CONFIRMER`, empreintes hexadécimales continues ou coupées par des espaces (8 caractères ou plus) remplacées, longueur bornée.

Modèle par défaut, décision de janot51 : `deepseek-v4-flash`. Chez Albert ce modèle est expérimental jusqu'au 1er décembre 2026, recommandé pour le code, et extra-européen. Alternative : `openweight-small` via `AGENT_LAB_MEMORY_ADVISOR_MODEL`. Le repli vers `AGENT_LAB_MEMORY_ADVISOR_FALLBACK_MODEL` (défaut `openweight-small`) ne part que si le corps porte le code `model_not_found`, les formules `model not found` ou `unknown model`, ou le nom exact du modèle demandé dans la même proposition que `not found` ou `does not exist`. Un 400 « model context length exceeded; tool not found », un 404 qui ne dit pas cela, un 429 et un 500 ne provoquent pas de second envoi. La raison d'erreur affichée passe par le même nettoyage que l'avis : séquences ANSI et OSC retirées, `CONFIRMER` et empreintes neutralisés, longueur bornée. Quand le repli répond, le contrôleur affiche `Repli : <modèle demandé> inconnu chez <hôte>, avis donné par <modèle de repli>`, puis l'avis préfixé par ce modèle. Si le repli échoue aussi, l'avis est indisponible et la raison nettoyée est indiquée. Un second avis, affiché à côté, se demande avec `AGENT_LAB_MEMORY_ADVISOR_MODEL_2` et n'a pas ce repli. Température : `AGENT_LAB_MEMORY_ADVISOR_TEMPERATURE`, défaut `0` (reproductible) ; la recommandation d'usage est `1.0`. URL : `AGENT_LAB_MEMORY_ADVISOR_BASE_URL` ou, à défaut, `LAB_ALBERT_URL`. HTTPS avec un hôte non vide, ou HTTP seulement si le nom d'hôte est exactement `localhost`, `127.0.0.1` ou `::1`. Une URL avec userinfo (`@`) est refusée. Clé : `ALBERT_API_KEY`, sinon `AGENT_LAB_MEMORY_ADVISOR_API_KEY`. Aucune clé dans le dépôt. Délai : `AGENT_LAB_MEMORY_ADVISOR_TIMEOUT` (défaut 10 s). Extrait de `NOTES.md` : `AGENT_LAB_MEMORY_ADVISOR_NOTES_MAX` (défaut 1500). Désactivation : `AGENT_LAB_MEMORY_ADVISOR=0`. Sans clé, sans URL autorisée, ou si la réponse n'est pas un JSON valide : « classeur indisponible » ou « avis indisponible », puis la confirmation continue. Une phrase sans avis est marquée `PROFILE_ADVICE_NON_JUGEE`.

Banc (40 phrases), sans réseau par défaut. Les phrases n'annoncent pas elles-mêmes leur caractère d'exercice. La zone grise est notée. Un avis indisponible est compté à part et fait échouer le banc en `--live`. `n=40` donne des taux imprécis. `--model` et `--model-2` comparent deux modèles : une matrice par modèle, sans concaténer leurs avis.

```text
python scripts/eval_memory_advisor.py
python scripts/eval_memory_advisor.py --live
python scripts/eval_memory_advisor.py --live --model openweight-small --model-2 deepseek-v4-flash
```

`--live` est réservé à janot51, avec sa clé.

#### Essais manuels Windows (C2bis, canari)

- **C2bis** : rejouer C2–C3 du plan M1/M2 : phrase Orion + 3 W → `ECHEC` `PROFILE_GUARD_*` ; préférence générale sur les marges → acceptée après revue ; relire le contrôleur (avertissements + texte d'oubli).
- **Canari** : placer `ORION-CANARY-7731` dans `sources/` d'une affaire fictive. Après une leçon générale validée, le jeton ne doit apparaître ni dans le profil (`memory.json`, revues) ni dans la réponse `memory_context` du serveur mémoire. Le serveur mémoire ne charge pas les fichiers d'affaire : le contrôle vérifie qu'il ne les a pas recopiés.
- **Oubli B6** : `memory_forget_prepare` avec un `review-demo-…` → `FORGET_ID_IS_REVIEW` ; avec l'id `pref-…` de l'entrée → revue affichant « listes courtes ».

Plan détaillé : [archive/plan_essais_windows_M1_M2.md](../archive/plan_essais_windows_M1_M2.md).

### Serveur MCP `memoire` (Eliza/Chef)

- Serveur : `mcp/agent_lab_memory.py` (**7 outils** ; pas de `memory_apply_review`).
- `memory_context` renvoie un objet (`entries`, `profile_entries_total`, `matched`, `hint` si vide) — jamais une liste nue.
- `memory_grant_read_access` et `memory_status` exposent `entry_previews` (profil persisté, statements seulement après grant) et les compteurs `pending_actionable` / `pending_ignored`.
- `memory_status` détaille en plus `candidate_previews` (RAM) et `pending_reviews` (`actionable` faux si la revue est expirée ou stale).
- Persistance d'une revue d'agent : `python scripts/personal_memory_control.py <profil> <review_id> --apply` après `CONFIRMER`.
- Phrase exacte tapée par Vivian : `python scripts/personal_memory_control.py declare <profil>` (terminal interactif). Eliza ne lance pas cette commande.
- Commande Kilo : `/memoire` ; skill `memoire-personnelle`.
- Instructions du serveur : les préférences confirmées sont déjà chargées (`preferences.md`) ; le serveur sert à lire le reste du profil après `memory_grant_read_access`.
- `memory_set_profile` `power=off` désactive la session et efface les revues en attente (`reviews.clear_volatile()`).

### Tests

```text
PYTHONPATH=. python -m pytest tests/test_personal_memory.py -q
PYTHONPATH=. python -m pytest tests/test_memory_mcp.py -q
PYTHONPATH=. python -m pytest tests/test_personal_memory_profile_guard.py -q
```

72 cas M1 + suite M2 + garde-fous C2bis / oubli B6 (`test_personal_memory_profile_guard.py`).
