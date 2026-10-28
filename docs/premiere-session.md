# Contrat de première session

Pour qui : commandes `/` absentes, ou affaire neuve dont tu veux verrouiller
le rythme. Coller tel quel dans Kilo, dossier d'affaire ouvert. Le quotidien
est dans [usage.md](usage.md).

Les points d'arrêt sont le produit. Un agent non interrompu après l'inventaire
enchaîne extraction, réponse et improvisation.

```
Affaire : <NOM>. Ce dossier est un jeu de documents, pas un dépôt de code.

Question technique : <UNE PHRASE>

Contraintes :
- Toolbox globale : MCP lab. Lecture = doc_extract.
  Écriture = doc_write_docx / doc_write_xlsx / doc_write_pdf.
- Interdiction d'écrire ou d'exécuter du code d'I/O documentaire ici.
  Un parseur dans ce dossier est un échec de tâche, pas une solution.
- Toute valeur chiffrée porte son ancre (fichier + page) et une unité SI.
  Une valeur absente s'écrit « à confirmer », jamais une estimation.

Séquence, avec arrêts :
1. case_init. S'il nomme des fichiers à la racine, nomme-les et attends
   le mot « rangé ». Tu ne copies pas le fichier, tu ne le déplaces pas.
   Tu n'appelles pas doc_inventory dans ce tour. Après « rangé », ou si
   la racine est nette : doc_inventory.
   Tableau type / nombre / pages / fichiers NEEDS_OCR. Ce qui reste à la
   racine est nommé, hors inventaire. Tu t'arrêtes et tu attends mon feu vert.
2. Sur feu vert : doc_extract sur sources/, 3 à 8 lignes par document.
   Tu ne conclus pas encore.
3. Tu réponds à la question, avec ancres et une section Limites.
4. Livrable seulement si je le demande : Markdown d'abord, je relis,
   ensuite conversion dans output/.
5. Fin de session : case_lint, tu me montres la sortie.

Commence par l'étape 1. Rien d'autre.
```

Ensuite, le quotidien est dans [usage.md](usage.md). Si la question sort du
dossier, la carte du projet est dans la même page : un `projet.json` au-dessus
de l'affaire, une liste, ton choix, puis les pages ancrées.
