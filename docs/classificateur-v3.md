# Classificateur documentaire V3

## Diagnostic gelé de la V2

Le modèle V2 sauvegardé, entraîné sur 1 191 pièces et utilisé au seuil de 0,58, reproduit exactement les métriques du pilote de 270 documents, dont 259 types exacts et 537 alertes justifiées sur 540. Avant seuil, 266 types sont exacts. Les règles donnent 111 types exacts.

| Panel historique | Pièces | « Type à vérifier » premier | « Facture » première | « Facture » proposée | Médiane des termes mots / caractères reconnus |
| --- | ---: | ---: | ---: | ---: | ---: |
| EuroDocBench natif | 100 | 100 | 0 | 0 | 59 / 838 |
| EuroDocBench apparié natif | 12 | 12 | 0 | 0 | 62 / 833,5 |
| EuroDocBench apparié OCR | 12 | 12 | 0 | 0 | 55,5 / 852,5 |
| CloudRaker OCR | 20 | 20 | 0 | 0 | 63,5 / 1 359,5 |
| Pilote | 270 | 77 | 62 | 62 | 158 / 1 664,5 |

Les 100 abstentions proviennent du classement explicite en « Type à vérifier ». Diminuer le seuil ne modifierait aucune première proposition. Les règles reconnaissent les 100 factures natives et les 12 scans appariés. La présence de termes reconnus confirme que le modèle reçoit du texte exploitable. Les médianes de termes reconnus mesurent des nombres de caractéristiques distinctes, qui dépendent aussi de la longueur des documents. Elles ne suffisent pas à attribuer la cause à l’OCR ou au vocabulaire. Les scans appariés aboutissent au même premier type que les versions natives.

```sh
PYTHONPATH=. python scripts/document_classifier/diagnose_v2.py \
  ~/.local/share/framatex-classifier-v2 \
  ~/.local/share/framatex-classifier-v3/diagnostic
```

Le diagnostic conserve localement les scores et motifs par pièce. Le [résumé figé](classificateur-v3/diagnostic-v2.json) contient l’empreinte du modèle et les mesures avant et après seuil. Ces panels historiques servent au diagnostic.

## Corpus élargi

23 fichiers Parquet ont été validés et lus, dont les 11 fichiers Sinabis. 27 autres fichiers Company sont hors du budget choisi, donc le corpus est partiel. Le cache vérifie la taille, l’empreinte LFS lorsqu’elle est publiée et l’ouverture Parquet. Il conserve les fichiers validés et reprend les fichiers partiels. L’[audit détaillé](classificateur-v3/audit-corpus.json) distingue fichiers lus, omis, manquants et rejetés.

Le corpus contient 15 016 textes distincts après filtrage et plafonnement par émetteur. Les catégories logistiques positives sont retenues par en-tête. Les rapprochements incertains sont exclus. Pour Company, les familles de mise en page `classic` et `modern` restent à l’entraînement, `letterhead` à la calibration et `sidebar` au test. Un émetteur n’apparaît que dans un lot. Sinabis ne fournit pas d’identifiant de gabarit et son découpage interne est par émetteur. Aucun groupe ni texte normalisé ne traverse les lots. Les couples type–langue gardent des effectifs très inégaux. En particulier, les six bons de livraison français retenus sont au test. L’augmentation française est évaluée séparément.

```sh
v3="$HOME/.local/share/framatex-classifier-v3"
python scripts/document_classifier/cache_v3.py "$v3/cache" --company-shards 1
python scripts/document_classifier/corpus_v3.py "$v3/cache" "$v3/corpus"
```

## Expériences sur lots fixes

Les variantes utilisent 5 274 textes d’entraînement, 1 021 pièces de calibration et 975 pièces de test. L’augmentation ajoute 120 textes d’entraînement. Les règles et les modèles sont soumis au même test, et la calibration seule fixe les seuils. Le rééquilibrage pondère les couples type–langue présents par fréquence inverse, avec des poids entre 0,25 et 4. Le calcul de seuil par type exige au moins 30 vérités de terrain et 30 propositions pour le type. La combinaison s’abstient en cas de désaccord sur la destination et n’a trouvé aucun type éligible au repli vers les règles sur la calibration.

| Méthode | Types exacts / 975 | Couverture | Alertes justifiées | Fausses | Manquées | Destinations erronées |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Règles, nom neutre | 364 | 323 | 912 | 57 | 1 182 | 4 |
| V2 gelée, seuil 0,58 | 714 | 597 | 1 311 | 480 | 783 | 320 |
| Corpus élargi, seuil 0,58 | 957 | 680 | 2 040 | 0 | 54 | 0 |
| Corpus élargi, seuil calibré 0,37 | 975 | 698 | 2 094 | 0 | 0 | 0 |
| Équilibré, seuil 0,58 | 975 | 698 | 2 094 | 0 | 0 | 0 |
| Équilibré, seuil calibré 0,43 | 975 | 698 | 2 094 | 0 | 0 | 0 |
| Équilibré, seuils par type | 955 | 678 | 2 034 | 0 | 60 | 0 |
| Équilibré + règles | 973 | 696 | 2 088 | 0 | 6 | 0 |
| Équilibré + gabarits, seuil calibré 0,44 | 975 | 698 | 2 094 | 0 | 0 | 0 |

Les 975 documents indépendants donnent 3 900 simulations de sous-dossier. Un résultat d’abstention exact sur une pièce hors périmètre compte comme un type exact. Les [résultats détaillés](classificateur-v3/benchmark.json) donnent les effectifs, la précision et le rappel par type, les confusions et les strates langue–mode. Les scores internes restent représentatifs des seuls générateurs concernés, même avec des mises en page Company et des émetteurs séparés. Les variantes équilibrées et augmentées sont à égalité sur la calibration au seuil global. La variante équilibrée a été retenue pour le test externe, puisqu’elle obtient ce résultat sans données supplémentaires.

Sur le PDF réel de recette `facture_du_lot.pdf`, les variantes élargie et équilibrée s’abstiennent. La variante augmentée propose « Bon de livraison », dossier Rose. Ce succès ciblé ne justifie pas de modifier le modèle retenu.

```sh
v3="$HOME/.local/share/framatex-classifier-v3"
PYTHONPATH=. python scripts/document_classifier/benchmark_v3.py "$v3/corpus" "$v3/benchmark" \
  --external "$v3/external/panel-euro.jsonl"
PYTHONPATH=. python scripts/document_classifier/benchmark_v3.py "$v3/corpus" "$v3/benchmark" \
  --predict /chemin/piece.pdf
```

Les modèles et les décisions individuelles sont conservés sous `~/.local/share/framatex-classifier-v3`. Le cache distingue les artefacts V3 des artefacts V2.

## Test externe final

La V3 équilibrée a été comparée aux règles et à la V2 gelée sans recalibrage. Les documents ne figurent pas dans le diagnostic historique et les deux sources sont absentes du corpus d’entraînement. EuroDocBench apporte 12 factures du lot `dev`, chaque facture étant lue sous forme native et en scan apparié. CloudRaker apporte les 17 pièces logistiques françaises des catégories retenues dans `val`, dont cinq connaissements. Le SHA-256 de l’archive CloudRaker complète correspond à celui du manifeste public. Tesseract 5.5 avec `fra` et `eng` a produit du texte pour les 29 lectures OCR.

| Panel | Lectures | Types exacts règles | Types exacts V2 / V3 | Propositions V2 / V3 |
| --- | ---: | ---: | ---: | ---: |
| EuroDocBench, natif | 12 | 12 | 0 / 0 | 0 / 0 |
| EuroDocBench, OCR | 12 | 12 | 0 / 0 | 0 / 0 |
| CloudRaker, OCR | 17 | 5 | 12 / 12 | 0 / 0 |
| Total | 41 | 29 | 12 / 12 | 0 / 0 |

Il y a 29 pièces indépendantes, 41 lectures et 164 simulations de dépôt. Les règles émettent 72 alertes justifiées et 24 fausses alertes, dont deux mauvaises destinations. Elles manquent 15 changements requis. Les deux modèles rendent 41 abstentions, dont 12 attendues, et manquent chacun 87 changements requis. Une précision d’alerte ne peut pas être calculée sans alerte. Les [mesures complètes](classificateur-v3/test-externe.json) distinguent les sources et modes de lecture.

La variante équilibrée reste au laboratoire. Le gain sur les gabarits Company et émetteurs internes réservés ne se transfère pas aux deux sources externes. La cible de 95 % avec une couverture utile est donc non atteinte. Le pilote français logistique positif reste petit. Aucun encodeur plus lourd n’a été entraîné et aucune intégration dans le dépôt guidé n’a été effectuée.

Pour reproduire le test, mettre en cache `data/dev.parquet` depuis la révision EuroDocBench épinglée dans `external.py`. Télécharger `synthdocs-core-logistics.tar` depuis la release CloudRaker v1.0 à côté du manifeste du dépôt épinglé. Ajouter le dossier `src` du générateur EuroDocBench au chemin Python, avec `pypdfium2` et Tesseract installés.

```sh
v2="$HOME/.local/share/framatex-classifier-v2"
v3="$HOME/.local/share/framatex-classifier-v3"
PYTHONPATH=.:/chemin/eurodocbench/src python scripts/document_classifier/panel_v3.py \
  "$v3/external/euro-dev.parquet" "$v3/external/panel-complete.jsonl" \
  --cloud /chemin/cloudraker-synthdocs --exclude "$v2"/frama-*.jsonl
PYTHONPATH=. python scripts/document_classifier/benchmark_v3.py "$v3/corpus" "$v3/benchmark" \
  --evaluate-external --external "$v3/external/panel-complete.jsonl"
```
