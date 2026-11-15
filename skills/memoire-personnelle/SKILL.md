---
name: memoire-personnelle
description: >-
  Lire le profil complet ou proposer une entrée de mémoire personnelle.
  Les préférences confirmées sont déjà chargées d'office (preferences.md,
  champ instructions de Kilo) et s'appliquent partout, affaires comprises.
  À utiliser quand l'utilisateur dit "/memoire", "mémoire personnelle",
  "mémoire on", "mémoire off", "profil mémoire", "rappelle-toi que",
  "souviens-toi", ou veut un profil démo. Tools : memory_status,
  memory_set_profile, memory_grant_read_access, memory_context,
  memory_propose, memory_create_review, memory_forget_prepare. Jamais de
  fait d'affaire dans le profil. Jamais d'apply MCP : persistance
  seulement via personal_memory_control.py --apply après CONFIRMER. Pas
  de memory_apply_review.
---

# Mémoire personnelle (M2)

Charge ce skill avant `/memoire` ou tout outil `memoire_*`.

## Préférences chargées d'office

Les préférences confirmées de Vivian sont déjà dans tes consignes (fichier `preferences.md`, chargé par Kilo à chaque appel). Tu n'as besoin ni de `/memoire` ni de `memory_grant_read_access` pour les appliquer. Elles valent partout, affaires comprises. Les préférences de ton et de style cèdent devant les règles de livrable (zéro persona dans output/, AGENTS.md et tout livrable client). Les préférences de méthode, comme quand consulter Vivian, s'appliquent toujours, y compris face à une contradiction de chiffres : dans ce cas, signaler et demander avant de figer une valeur. `/memoire` et le grant servent seulement à lire le reste du profil (observations, détails). Vivian coupe ou rétablit ces préférences avec `python scripts/personal_memory_control.py preferences <racine_profil> off|on` : tu ne lances pas cette commande.

## On / off

1. Demander à Vivian : mémoire **on** ou **off**. Ça ouvre ou ferme la session de lecture du profil. Ça n'enlève pas les préférences déjà chargées.
2. **Off** : `memory_set_profile` avec `power=off`.
3. **On** : `memory_set_profile` avec un `profile_id` **démo** (ex. `person-demo-vivian`). Si la demande inclut la lecture, enchaîner la section Lecture dans le même tour.

Racine : variable `AGENT_LAB_MEMORY_HOME` ou défaut Windows `%LOCALAPPDATA%\AgentLab\PersonalMemory`.

## Lecture

Un seul accord. **On**, après une demande de lecture (`/memoire`, « protocole lecture », « lis ma mémoire »), est cet accord. Ne pas redemander un « ok ».

Même tour, dans cet ordre :

1. `memory_set_profile` (`power=on`, profil démo).
2. `memory_grant_read_access`. Sa réponse contient déjà le profil : `entry_previews` (id, kind, statement) et `profile_entries_total`.

Répondre d'abord avec ces statements. `pending_ignored` compte les revues expirées ou périmées par une révision plus récente : une ligne au plus, ce n'est pas la mémoire. `memory_status` seulement si `pending_actionable` > 0 (revue ni expirée ni stale, à appliquer par Vivian). Ne pas passer par `memory_create_review` pour lire.

`memory_context` seulement pour filtrer :

- `topic_code` est une **aiguille de texte** (sous-chaîne, casse ignorée) dans `statement`, `domain` et `context_summary`. Pas de codes `preferences`, `all`, `workflow`.
- Chaîne **vide** (`topic_code=""`) = tout le profil autorisé, le même contenu que `entry_previews`.
- `purpose_code` : `read`, `preference`, `observation`, `recall`.
- Réponse **objet** (`entries`, `profile_entries_total`, `matched`, éventuellement `hint`). `matched: 0` avec `profile_entries_total` > 0 : réessayer `topic_code=""`.

## Écriture (jamais directe)

1. `memory_propose` (candidat volatil). Paramètres utiles :
   - `origin_mode` : `observed` (inféré par l'agent, défaut). Une préférence dite par Vivian se tape avec `declare`, pas avec `memory_propose`.
   - `origin_actor` : `eliza`, `chef` ou `user` (défaut : variable `AGENT_LAB_MEMORY_AGENT` ou `eliza`).
   - `source_sentence` : la phrase de Vivian qui motive la proposition. Le moteur l'exige sous un projet `.agent-lab` (`PROFILE_GUARD_LESSON_REQUIRED`) et ne garde qu'une empreinte dans `evidence.source`. Jamais une phrase qui porte un fait d'affaire : dans ce cas, tu ne proposes rien.
2. `memory_create_review` → noter `review_id` et digest.
3. **Humain local** : `python scripts/personal_memory_control.py <racine_profil> <review_id> --apply` avec saisie `CONFIRMER <8 car. digest>`. Le contrôleur affiche des **avertissements déterministes** ; les relire ne remplace pas le jugement humain.
4. **Phrase exacte** : Vivian la tape elle-même avec `python scripts/personal_memory_control.py declare <racine_profil>` dans un terminal. Tu ne lances pas cette commande et tu ne recopies pas la phrase dans `memory_propose`.

Il n'existe **aucun** outil MCP `memory_apply_review`. L'invite Kilo `ask` ne remplace pas cette étape.

## Un fait n'est pas une préférence

Un **fait d'affaire** (valeur, mesure, nom, date, décision, par exemple « 1,08 W ») va dans `NOTES.md` via `agent_lab_doc`, **jamais** dans le profil. Tu ne fabriques pas de préférence à partir d'un fait : pas de « préférence générale » que Vivian n'a pas formulée. Si tu n'es pas sûr qu'il s'agisse d'une préférence, tu demandes à Vivian au lieu de proposer. Quand Vivian énonce elle-même une préférence (« je préfère… », « retiens que je veux… »), y compris pendant une affaire, tu lui donnes la commande pour la taper telle quelle : `python scripts/personal_memory_control.py declare <racine>`. Tu ne lances pas `declare` et tu ne recopies pas sa phrase dans `memory_propose`. `memory_propose` sert à une observation ou une préférence de méthode que tu as remarquée hors affaire. Le moteur refuse toute recopie venue du MCP ou d'un `origin` posé par toi.

Hors projet `.agent-lab` ou registre vide, un appel MCP qui porte une mesure est refusé et une proposition sans `source_sentence` aussi. Sur `declare`, une mesure isolée n'est qu'un avertissement : elle peut rester dans `memory.json`, mais elle n'est pas chargée dans `preferences.md`. Le filtre « que » est une aide : « je préfère noter que… », « je veux que… », « je préfère qu'on… », « je veux qu'on… » et « j'aimerais qu'on… » sont refusés. « je veux bien que… », « j'aime savoir que… », « je veux bien qu'on me demande de confirmer » et « j'aimerais bien qu'on… » passent. Si declare refuse pour ce motif, il propose une reformulation, par exemple « je préfère être tutoyé » ou « je veux bien qu'on… ». La personne qui tape fait autorité. Tu ne lances pas `declare`, ni `extract.py\..`, ni `extract.py --help & python …\PERSON~1.PY`. Kilo refuse ces chaînes. Ingest peut lancer une fois le repli `extract.py`. Le contrôleur `personal_memory_control.py` reste refusé.

## Codes d'erreur (moteur)

Le prompt seul **n'est pas** une garantie : le moteur refuse aussi certaines propositions.

| Code | Signification |
|---|---|
| `PROFILE_GUARD_AFFAIR_PATH` | Chemin ou artefact d'affaire |
| `PROFILE_GUARD_BUSINESS_FACT` | Mesure / valeur typique affaire |
| `PROFILE_GUARD_AFFAIR_NAME` | Nom d'affaire connu (configurable) |
| `PROFILE_GUARD_SECRET` | Motif sensible |
| `PROFILE_GUARD_LESSON_OVERLAP` | Leçon trop proche de la source |
| `PROFILE_GUARD_LESSON_ENTITY` | Leçon avec entité ou mesure |
| `PROFILE_GUARD_LESSON_REQUIRED` | Observation agent en affaire sans `source_sentence` |
| `PROFILE_GUARD_ORIGIN_FORGED` | `declared`/`user` via le MCP |
| `IMPORT_GUARD_BLOCKED` | Import ou restauration non conforme |
| `FORGET_ID_IS_REVIEW` | Oubli : id de revue au lieu d'une entrée |
| `FORGET_ENTRY_NOT_FOUND` | Entrée profil absente |

Noms d'affaires : `AGENT_LAB_MEMORY_AFFAIR_NAMES`, fichier `AGENT_LAB_MEMORY_AFFAIR_NAMES_FILE`, ou dossiers d'affaire du workspace ouvert (cwd, pas `AGENT_LAB_HOME`). Si la liste est vide, `memory_status` contient `affair_names_warning` : le dire à Vivian, ne pas prétendre que les noms sont filtrés.

`origin_mode=declared` et `origin_actor=user` envoyés au MCP sont ignorés. Sous un projet `.agent-lab`, une préférence ou une observation d'agent sans `source_sentence` est refusée (`PROFILE_GUARD_LESSON_REQUIRED`), y compris si `origin` est absent. Un identifiant d'entrée qui porte un fait (`pref-orion-marge-3W`) est refusé. Sans accord de lecture, les identifiants d'entrée ne sont pas montrés. Le classeur du contrôleur humain est invisible pour toi : tu ne le lis pas et tu ne t'en sers pas comme d'un accord.

`memory_forget_prepare` exige `memory_grant_read_access`. Le texte de l'entrée n'est pas renvoyé par le MCP : il apparaît dans `personal_memory_control.py`.

## Oubli

`memory_forget_prepare` exige l'**id d'entrée** persistée (`pref-…` / `obs-…`), jamais un `review-demo-…`. La réponse inclut le `statement` cible pour relecture.

## Interdits

- Copier un extrait d'affaire ou NOTES.md dans le profil sans revue.
- Élargir `external_directory` ou lire `memory.json` via read_file.
- Confondre préférence de présentation et permission outil.
- Proposer une préférence tirée d'un fait d'affaire, ou une « préférence générale » que Vivian n'a pas formulée.
