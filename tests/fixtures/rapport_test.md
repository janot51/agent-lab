---
source: sources/rapport_multipage.pdf
produced_by: agent-lab/extract.py 2.0.0
---

# Procès-verbal d'essai PD-2400

Essai réalisé le **12 septembre 2026** sur le banc *B2*, référence `SPEC-118 rev B`.
Voir la [fiche technique](https://intra.corp/specs/pd2400).

## Conditions de mesure

- Polarisation inverse : 5 V
- Température de boîtier : 25 °C
  avec régulation Peltier
- Charge : 50 Ω

## Résultats

<!-- page:2 method:layout -->

| Lambda (nm) | R (A/W) | Id (nA) | NEP (pW/rtHz) |
|---|---|---|---|
| 405 | 0,185 | 0,12 | 1,42 |
| 532 | 0,268 | 0,15 | 1,03 |
| 905 | 0,612 | 0,44 | 0,68 |
| 1064 | 0,487 | 1,85 | 1,97 |

La responsivité maximale est obtenue à 905 nm.

### Procédure appliquée

1. Étalonnage du wattmètre optique
2. Mesure du courant d'obscurité
3. Balayage spectral de 400 à 1100 nm

> La valeur à 1064 nm provient d'une page `method:vlm` : à confirmer avant
> diffusion externe.

```python
resp_max = 0.612  # A/W
lam_max = 905     # nm
```

---

## Conclusion

Conforme à la spécification, sous réserve de la valeur à 1064 nm.
