# Mémoire personnelle M1 (synthétique, hors Kilo)

> Lot **M1** uniquement : noyau Python, profils sous répertoire **temporaire ou local hors dépôt/affaire**, aucun agent ni MCP branché.

## Dépendances

- **`jsonschema`** : déjà présent dans `requirements.txt` (validation config Kilo) ; réutilisé pour valider `memory.json` contre `schemas/personal-memory-v1.schema.json`. Aucune nouvelle dépendance pip.
- Distinct des parseurs documentaires / citations.

## Plafonds techniques (défauts M1)

| Paramètre | Valeur |
|---|---|
| `statement` | 500 caractères |
| Entrées max | 200 |
| Fichier max | 2 Mo |
| Sélection | 8 entrées, 4000 car. par requête |
| Budget session (requêtes successives) | 4000 car. cumulés |
| Expiration snapshot revue | 3600 s |

## Empreinte revue (canon)

- Unicode **NFC** sur toutes les chaînes.
- Objet signé : `{profile_id, expected_revision, operations}`.
- JSON : clés triées, séparateurs `,` `:` sans espaces, UTF-8.
- SHA-256 hex sur les octets canoniques.

## Contrôleur humain

```text
python scripts/personal_memory_control.py <racine_profil> <review_id> [--apply]
```

Affiche les opérations exactes et l’empreinte ; exige la saisie **`CONFIRMER <8 premiers car. digest>`**. Aucun booléen `approved` accepté hors ce flux.

## Client hors Kilo

```text
PYTHONPATH=<agent-lab> python scripts/personal_memory_client.py export|validate|dry-run|import-prepare ...
```

## Fichiers gérés

| Fichier | Rôle |
|---|---|
| `memory.json` | Source de vérité |
| `memory.json.bak` | Copie gérée avant écriture ; purgée à l’oubli |
| `memory.md` | Vue régénérée **jamais importée** ; supprimée/regénérée à l’oubli |
| `.memory_state/` | Snapshots revue, drapeau purge incomplète |

Pas de restauration automatique depuis `.bak` au démarrage.

## Limites explicites

- Pas de protection contre un acteur OS ayant déjà accès aux fichiers.
- Pas de révocation du contexte déjà envoyé à une API (hors M1).
- Registre `deleted_ids` : ID + date seulement ; compromis documenté.

## Tests

```text
PYTHONPATH=. python -m pytest tests/test_personal_memory.py -q
```

59 cas matrice M1 (+ `test_matrix_count_recheck`). Cas **F01** (non-fuite affaire→profil) réservé M2.
