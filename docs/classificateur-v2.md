# Classificateur documentaire local V2

## Sources et périmètre

| Source | Révision | Licence | Usage |
| --- | --- | --- | --- |
| [Company Document Dataset v2](https://huggingface.co/datasets/AyoubChLin/Company-document-dataset-v2) | `0e9f5198e7e09f858834e544f96ec12436fdbb5e` | Apache-2.0 | Texte natif des factures, avoirs et commandes. Bons de réception comme cas distincts à vérifier. |
| [Sinabis](https://huggingface.co/datasets/sinabis-group/sinabis-1m-synthetic-pdf) | `92c46bb9a008cfb77cbfc9382fbf2ecfd434ded8` | CC BY 4.0 | Bons de livraison avec en-tête identifiable, lettres de voiture et connaissements. |
| [CloudRaker](https://github.com/CloudRaker/cloudraker-synthdocs) | `bf3f4a0b298c27561366a4136542699858b898de` | CC BY 4.0 | Réserve externe pour un essai OCR. |
| [Eurodocbench](https://huggingface.co/datasets/sinceaihq/eurodocbench) | `d4f23f5c9c73d779d218d85ec40d240862c1e9c0` | CC BY 4.0 pour les données | Réserve externe de factures. Le dépôt du générateur est sous Apache-2.0. |

Dans le dernier fichier Sinabis, les exemples `freight_bill` examinés incluent une lettre de voiture, un connaissement et un récépissé d’expédition. Le filtre retient les en-têtes explicites de lettre de voiture ou connaissement, et écarte les en-têtes de facture. Les documents restants de cette catégorie sont des cas à vérifier. Des entrées `delivery_note` portent l’en-tête `PACKING SLIP`. Le script exige un en-tête de livraison pour les retenir. Reçus, confirmations et listes de colisage conservent leur type source dans le manifeste.

Les sources d’entraînement sont synthétiques. Le manifeste local contient révision, licence, identifiant, type source, étiquette, langue, émetteur, gabarit si fourni, empreinte de texte et lot. Les fichiers Parquet sont lus par plages avec projection des colonnes. Les PDF, les noms de fichier et les champs annotés ne sont pas lus par le script. La déduplication porte sur le texte normalisé. Le découpage groupe les émetteurs au sein de chaque source. Les gabarits peuvent se retrouver dans plusieurs lots. Un enjeu de généralisation à des gabarits nouveaux subsiste.

```sh
python -m pip install -r requirements.txt -r scripts/document_classifier/requirements.txt
python scripts/document_classifier/corpus.py /tmp/frama-classifier-v2
```

Le dossier de sortie reste hors de Git. `audit.json` distingue les effectifs source avant filtrage, la sélection des pièces de transport et les effectifs du corpus après sélection.

## Résultats du pilote

Les 11 fichiers Parquet Sinabis contiennent 50 300 entrées `delivery_note`, dont 14 en français, avant filtrage. Dix fichiers ont été comptés par lecture projetée à distance. Le dernier fichier manquant a été téléchargé séparément et compté par lecture des mêmes colonnes. Le téléchargement du corpus élargi a échoué sur un délai de lecture par plages (`FSTimeoutError`). Les résultats ci-dessous utilisent le pilote reproductible `--pilot`.

| Type | Anglais | Français |
| --- | ---: | ---: |
| Facture | 211 | 131 |
| Avoir / correction de facture | 72 | 35 |
| Commande client | 0 | 800 |
| Bon de livraison | 104 | 0 |
| Document transport | 27 | 0 |
| Type à vérifier | 940 | 3 |

Le manifeste contient 2 323 pièces, avec une empreinte de texte distincte par pièce et un seul lot par groupe d’émetteur normalisé. Le benchmark conserve 171 pièces de calibration et 270 de test pour chaque palier. La calibration fixe les seuils à partir des alertes. Chaque pièce est évaluée dans les quatre sous-dossiers. Une destination erronée peut compter à la fois comme fausse alerte et reclassement manqué. Le nombre de types exacts inclut les abstentions correctes sur les cas hors périmètre.

| Méthode | Entraînement | Types exacts / 270 | Couverture | Alertes justifiées | Fausses | Manquées | Destinations erronées | Précision d’alerte |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Règles actuelles, nom neutre | — | 111 | 140 | 120 | 300 | 447 | 200 | 28,6 % |
| TF-IDF | 512 | 157 | 78 | 231 | 3 | 336 | 0 | 98,7 % |
| TF-IDF + gabarits français | 632 | 154 | 77 | 225 | 6 | 342 | 0 | 97,4 % |
| TF-IDF | 1 191 | 259 | 180 | 537 | 3 | 30 | 0 | 99,4 % |
| TF-IDF 1 191 + accord des règles | 1 191 | 159 | 80 | 237 | 3 | 330 | 0 | 98,8 % |
| E5-small | 512 | 82 | 5 | 9 | 6 | 558 | 0 | 60,0 % |
| E5-small | 1 191 | 127 | 55 | 153 | 12 | 414 | 4 | 92,7 % |

Au palier 1 191, TF-IDF obtient 130/140 en français et 129/130 en anglais. Les rappels sont de 62/62 pour les factures, 4/14 pour les avoirs, 100/100 pour les commandes, 9/9 pour la livraison et 4/4 pour le transport. Les deux derniers effectifs sont trop faibles pour conclure. Les [rapports JSON](classificateur-v2/) contiennent les précisions, rappels, confusions et effectifs par langue et méthode.

Sur CPU, TF-IDF au palier 1 191 a mesuré 3,87 ms par document en lot, hors extraction PDF. L’encodage E5 d’un exemple a pris 92 ms à chaud, hors chargement du modèle. Le pic RSS des processus complets, entraînement et évaluation compris, était de 436 Mio pour TF-IDF et 1 711 Mio pour E5 à ce palier. Ces pics ne mesurent pas la mémoire d’un service d’inférence isolé.

## Évaluation externe et décision

Sur 100 factures natives françaises EuroDocBench, les règles reconnaissent 100 pièces et les modèles appris s’abstiennent sur les 100. Sur un sous-ensemble apparié de 12 factures, les règles reconnaissent 12/12 avant et après OCR. TF-IDF aux deux paliers, TF-IDF augmenté et E5 au palier 512 s’abstiennent sur les 12 dans les deux formats. Les scans ont été reconstruits avec le générateur EuroDocBench, à 150 dpi et avec la graine du manifeste, puis lus par Tesseract via Framatex.

Sur 20 pages françaises CloudRaker, dont quatre connaissements et seize pièces voisines, Framatex a extrait du texte pour les 20. Les règles donnent 8/20 sorties attendues. Les trois variantes TF-IDF et E5 au palier 512 s’abstiennent sur les 20, ce qui évite les suggestions sur les seize pièces voisines mais manque les quatre connaissements. Ce sondage utilise les premières pièces complètes disponibles de l’archive partielle. L’empreinte de l’archive entière reste à vérifier. La commande `external.py --cloud` effectue cette vérification pour l’évaluation standard.

Sur le PDF `facture_du_lot.pdf`, TF-IDF augmenté prédit « Bon de livraison », dossier Rose. Les règles avec le vrai nom prédisent « Facture ». Les variantes sans augmentation s’abstiennent sur le texte de ce cas. Ce test unique mesure le comportement face au nom trompeur et ne valide pas les gabarits ajoutés.

Retenir TF-IDF au palier 1 191 comme candidat de laboratoire. Sa précision d’alerte et sa couverture progressent sur le lot interne, mais la couverture externe n’est pas suffisante pour l’intégration, même en observation. L’ancien résultat E5 de 9/30 a été obtenu sur d’autres pièces. Une comparaison directe exige de rejouer exactement ces 30 pièces. Aucun encodeur plus lourd n’a été évalué.

## Reproduction et prédiction locale

Depuis la racine du dépôt, avec les dépendances du projet, PyTorch CPU pour E5 et Tesseract `fra` et `eng` pour les scans.

```sh
python scripts/document_classifier/corpus.py /tmp/frama-classifier-pilot --pilot
PYTHONPATH=. python scripts/document_classifier/benchmark.py /tmp/frama-classifier-pilot --limit 100
PYTHONPATH=. python scripts/document_classifier/benchmark.py /tmp/frama-classifier-pilot --limit 100 --train-limit 400
PYTHONPATH=. python scripts/document_classifier/benchmark.py /tmp/frama-classifier-pilot --limit 100 --augment 20
PYTHONPATH=. python scripts/document_classifier/benchmark.py /tmp/frama-classifier-pilot --limit 100 --train-limit 400 --method e5
PYTHONPATH=. python scripts/document_classifier/benchmark.py "$HOME/.local/share/framatex-classifier-v2/pilot" --train-limit 400 --predict /chemin/piece.pdf
```

Les commandes E5 téléchargent la révision épinglée `614241f622f53c4eeff9890bdc4f31cfecc418b3`, ou réutilisent le snapshot local avec `--model-path`. Le modèle, le cache et le manifeste sont conservés hors de Git. Les artefacts de ce pilote se trouvent sous `~/.local/share/framatex-classifier-v2`. Pour rejouer les scans EuroDocBench, placer le dossier `src` du générateur `a8bec2e33da481e092fd065a6f129d38e6559b6b` sur `PYTHONPATH`, installer `pypdfium2` et lancer `external.py --euro-limit 12 --euro-scans 12`. Le benchmark accepte le JSONL externe via `--external`.
