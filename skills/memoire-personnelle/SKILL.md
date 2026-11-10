---
name: memoire-personnelle
description: >-
  Activer, lire ou proposer une mémoire personnelle hors affaire. À
  utiliser quand l'utilisateur dit "/memoire", "mémoire personnelle",
  "mémoire on", "mémoire off", "profil mémoire", "rappelle-toi que",
  "souviens-toi", ou veut un profil démo. Tools : memory_status,
  memory_set_profile, memory_grant_read_access, memory_context,
  memory_propose, memory_create_review, memory_forget_prepare. Jamais
  dans une affaire. Jamais d'apply MCP : persistance seulement via
  personal_memory_control.py --apply après CONFIRMER. Pas de
  memory_apply_review.
---

# Mémoire personnelle (M2)

Charge ce skill avant `/memoire` ou tout outil `memoire_*`.

## On / off

1. Demander à Vivian : mémoire **on** ou **off**.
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

1. `memory_propose` (candidat volatil).
2. `memory_create_review` → noter `review_id` et digest.
3. **Humain local** : `python scripts/personal_memory_control.py <racine_profil> <review_id> --apply` avec saisie `CONFIRMER <8 car. digest>`.

Il n'existe **aucun** outil MCP `memory_apply_review`. L'invite Kilo `ask` ne remplace pas cette étape.

## Interdits

- Copier un extrait d'affaire ou NOTES.md dans le profil sans revue.
- Élargir `external_directory` ou lire `memory.json` via read_file.
- Confondre préférence de présentation et permission outil.
