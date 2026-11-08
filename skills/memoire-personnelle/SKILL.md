# Mémoire personnelle (M2)

Charge ce skill avant `/memoire` ou tout outil `memoire_*`.

## On / off

1. Demander à Vivian : mémoire **on** ou **off**.
2. **Off** : `memory_set_profile` avec `power=off`.
3. **On** : `memory_set_profile` avec un `profile_id` **démo** (ex. `person-demo-vivian`).

Racine : variable `AGENT_LAB_MEMORY_HOME` ou défaut Windows `%LOCALAPPDATA%\AgentLab\PersonalMemory`.

## Lecture

1. `memory_grant_read_access` après accord explicite.
2. `memory_context` avec `topic_code`, `purpose_code` (`read`, `preference`, `observation`, `recall`), `max_chars`.

## Écriture (jamais directe)

1. `memory_propose` (candidat volatil).
2. `memory_create_review` → noter `review_id` et digest.
3. **Humain local** : `python scripts/personal_memory_control.py <racine_profil> <review_id> --apply` avec saisie `CONFIRMER <8 car. digest>`.

Il n'existe **aucun** outil MCP `memory_apply_review`. L'invite Kilo `ask` ne remplace pas cette étape.

## Interdits

- Copier un extrait d'affaire ou NOTES.md dans le profil sans revue.
- Élargir `external_directory` ou lire `memory.json` via read_file.
- Confondre préférence de présentation et permission outil.
