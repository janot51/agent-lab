# Mémoire personnelle M1 (synthétique, hors Kilo)

> Lot **M1** uniquement : noyau Python, profils sous répertoire **temporaire ou local hors dépôt/affaire**, aucun agent ni MCP branché.

## Dépendances

- **`jsonschema`** : déjà présent dans `requirements.txt` (validation config Kilo) ; réutilisé pour valider `memory.json` contre `schemas/personal-memory-v1.schema.json`. Choix technique maintenu (pas d’exigence stdlib-only sur ce lot). Le client « indépendant de Kilo » n’est pas stdlib-only : il partage ces dépendances pip du lab.
- Distinct des parseurs documentaires / citations.

## Plafonds techniques (défauts M1)

| Paramètre | Valeur |
|---|---|
| `statement` | 500 caractères |
| Entrées max | 200 |
| Fichier max | 2 Mo |
| Sélection | 8 entrées, 4000 car. par requête |
| Budget session (nouveaux caractères) | 4000 car. cumulés sur entrées **non encore vues** en session |
| Expiration snapshot revue | 3600 s |

### Sélection et `purpose`

- Codes `purpose` autorisés : `read`, `preference`, `observation`, `recall` (filtrage sur `kind` / usage).
- Réutiliser une entrée déjà servie en session **ne consomme pas** le budget de nouveaux caractères : les requêtes successives légitimes ne vident pas le profil.
- Les champs exposés au contexte sont une **liste fermée** ; `id` et `links` restent opaques (pas de chemins `..`, pas d’URL techniques).

## Empreinte revue (canon)

- Unicode **NFC** sur toutes les chaînes.
- Objet signé : `{profile_id, expected_revision, operations, created_at, expires_at}`.
- JSON : clés triées, séparateurs `,` `:` sans espaces, UTF-8.
- SHA-256 hex sur les octets canoniques.
- Snapshot `.snapshot.json` **immuable** ; approbation `.confirmed` (digest exact) ; consommation `.consumed` après application.

## Menace et limites

Un acteur avec les **droits OS** sur le répertoire profil peut modifier ou supprimer tous les fichiers : le modèle M1 **ne promet pas** une non-falsifiabilité absolue contre ce scénario.

Séparation robuste côté processus :

- État revue (snapshot + empreinte couvrant `created_at` / `expires_at`).
- Approbation humaine (fichier sidecar + saisie `CONFIRMER <préfixe digest>` ; pas de bypass `approved=True` sans confirmation valide).
- Consommation (sidecar ; rejeu refusé).

Ces mécanismes protègent contre mutations accidentelles, bugs et scénarios de test réalistes, **pas** contre un même compte OS qui réécrit librement les fichiers.

## Contrôleur humain

```text
python scripts/personal_memory_control.py <racine_profil> <review_id> [--apply]
```

Affiche les opérations exactes et l’empreinte ; exige la saisie **`CONFIRMER <8 premiers car. digest>`** (ou digest complet). Aucun booléen `approved` accepté hors ce flux.

## Client hors Kilo

```text
PYTHONPATH=<agent-lab> python scripts/personal_memory_client.py export|validate|dry-run|import-prepare ...
```

## Fichiers gérés

| Fichier | Rôle |
|---|---|
| `memory.json` | Source de vérité |
| `memory.json.bak` | Copie gérée avant écriture ; purgée à l’oubli (écriture atomique tmp + fsync + `os.replace`) |
| `memory.md` | Vue régénérée **jamais importée** ; supprimée/regénérée à l’oubli |
| `.memory_state/` | Snapshots revue, `.confirmed` / `.consumed`, drapeau purge incomplète |

### Oubli et purge

1. Préparation revue `delete` (sans auto-confirmation).
2. Application document après confirmation humaine.
3. Drapeau `incomplete_purge` **avant** mutation de backup/copies ; levé après purge réussie.
4. Reprise : `complete_purge_after_crash()` termine la purge puis lève le drapeau.

Pas de restauration automatique depuis `.bak` au démarrage.

## Verrouillage et I/O

- Écritures critiques : fichier temporaire, `fsync`, `os.replace` (`scripts/personal_memory/atomic_io.py`).
- **POSIX** : `fcntl.flock` bloquant sur `.memory.lock`.
- **Windows** : `msvcrt.locking` non bloquant — échec immédiat si déjà verrouillé (comportement différent documenté ; pas de preuve d’équivalence complète aux tests Linux).

## Tests

```text
PYTHONPATH=. python -m pytest tests/test_personal_memory.py -q
```

71 cas M1. Cas **F01** (non-fuite affaire→profil) réservé M2.
