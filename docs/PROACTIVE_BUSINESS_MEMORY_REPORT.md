# FRAMATEX — Mémoire métier proactive

## Livraison

- Branche : `feat/proactive-business-memory`
- Base : `feat/unified-notifications-outlook` au SHA `2d1d74575658b4e7f25c8acc6cfbe412c82870d5`
- Moteur : PostgreSQL 17, sans repli SQLite dans l'application
- Migration additive : `0022_proactive_business_memory`
- Données utilisées pour la recette : données fictives dans des bases PostgreSQL jetables

Le SHA de livraison poussé est indiqué par `git rev-parse origin/feat/proactive-business-memory` et dans le compte rendu final. Le SHA ci-dessus est la base distante vérifiée avant développement.

## Audit de l'existant

Les modèles `BusinessPartner`, `PartnerAlias`, `ExperienceNote` et `LaunchPartner`, les routes de mémoire et les écrans existants ont été conservés. Les limites constatées étaient les suivantes :

- la recherche chargeait de nombreuses fiches en Python puis interrogeait leurs retours séparément ;
- la restitution contextuelle privilégiait seulement certaines vigilances et ne montrait pas systématiquement les expériences positives ou résolues ;
- les formulaires de commande ne partageaient pas un composant commun de reconnaissance pendant la saisie ;
- la création n'offrait qu'un raccordement partenaire limité et aucune dissociation sûre ;
- les demandes Client et les commentaires internes ne présentaient pas la mémoire au moment utile ;
- les réponses asynchrones successives n'étaient pas toutes protégées contre une arrivée dans le désordre.

## Architecture et corrections

### Reconnaissance déterministe

`app/business_memory_service.py` centralise désormais :

- la normalisation casse, accents, ponctuation, tirets et espaces ;
- les correspondances exactes, alias confirmés, références métier et numéros Client ;
- les noms partiels et les fautes raisonnables avec `pg_trgm` ;
- le classement par similarité et activité récente ;
- le chargement groupé des compteurs et derniers retours, sans requête par fiche ;
- le filtrage serveur préalable selon les commandes et sous-dossiers accessibles.

Une correspondance exacte unique, un alias confirmé, une référence exacte ou un compte Client explicitement lié peut être reconnu automatiquement. Une correspondance partielle ou approchée reste une proposition à confirmer. Aucune fusion automatique de sociétés n'est effectuée.

La migration 0022 ajoute des index GIN trigramme sur les noms normalisés et un index sur les références métier. Elle ne réécrit aucune donnée existante.

### Composant réutilisable

Le composant de `static/business-memory.js` applique une temporisation de 250 ms et un numéro de séquence pour ignorer les réponses obsolètes. Il affiche :

- le partenaire et le type reconnus ;
- le nombre de retours et de vigilances accessibles ;
- les descriptions originales, dates, commandes, importance et statut ;
- uniquement les recommandations réellement enregistrées ;
- un accès au retour original et à la fiche complète.

Le composant est utilisé dans la création et la modification de commande, l'association d'un fournisseur ou atelier, l'ajout d'un retour, la demande Client avant décision et les commentaires internes. Il n'émet aucune notification dans la cloche globale.

### Partenaires multiples

La relation plusieurs-à-plusieurs `LaunchPartner` reste la source d'association. Une commande accepte plusieurs fournisseurs et plusieurs ateliers, avec prévention des doublons. Une association erronée peut être retirée sans supprimer la fiche ni les retours historiques. La consultation du Dossier Jaune charge les cartes mémoire en une seule requête groupée.

### Enrichissement continu

Un retour enregistré est immédiatement visible lors d'une nouvelle reconnaissance. Les anciens retours dont le nom normalisé correspond exactement sont rattachés lors de la création contrôlée de la fiche. Les alias ne peuvent être confirmés que par un administrateur et un alias déjà attribué à une autre société du même type est refusé.

## Protection des données et habilitations

- Les clients ne peuvent appeler aucune route interne de mémoire métier.
- Les candidats, compteurs, aperçus et retours sont filtrés avant sérialisation.
- Une commande ou un retour d'un sous-dossier non autorisé n'est pas révélé, même par une recherche approchée ou une mention.
- Créer, associer ou retirer un partenaire d'une commande exige un droit d'écriture effectif sur cette commande ; la lecture seule ne suffit pas.
- Une mention dans un commentaire propose une fiche accessible, mais ne crée ni association, ni notification, ni nouvelle fiche.
- Aucun texte de retour ni recommandation n'est inventé.

## Résultats des tests

| Vérification | Résultat |
|---|---:|
| Suite Python PostgreSQL complète | **253 réussis**, 0 échec |
| Tests ciblés mémoire métier | **10 réussis**, 0 échec |
| Suites JavaScript `node --test tests/*.cjs` | **21 réussies**, 0 échec |
| Recette Chromium `validate_business_memory_ui.py` | **13/13 réussies** |
| Migration 0022 sur base vierge, rejouée deux fois | **Réussie** |
| Index trigramme PostgreSQL vérifiés | **2 présents** |

La recette Chromium emploie de véritables clics et saisies pour : créer les retours, reconnaître un nom normalisé pendant la saisie, consulter le texte original, associer deux fournisseurs et un atelier, ouvrir les cartes dans le Dossier Jaune, détecter une mention dans un commentaire, ouvrir une demande Client et afficher son historique avant traitement. Elle vérifie également les largeurs 1920, 1440, 1024, 820 et 390 px, l'absence d'erreur JavaScript ou réseau inattendue, puis la persistance après redémarrage réel du serveur.

Les API servent uniquement à préparer certaines données Client fictives et à vérifier la persistance. Les parcours fonctionnels ci-dessus sont déclenchés depuis l'interface. Les captures reproductibles sont générées dans le dossier donné à `--output`.

Commandes de reproduction :

```text
DATABASE_URL=<base_postgresql_isolee> python -m pytest -q
node --test tests/*.cjs
FRAMATEX_RECETTE_DATABASE_URL=<base_postgresql_de_maintenance> python scripts/validate_business_memory_ui.py --output <dossier>
```

## Limites restantes

- Le seuil trigramme est déterministe et testé sur des variantes fictives ; il pourra être calibré avec un corpus métier anonymisé sans changer la règle de confirmation humaine.
- Le test de volume couvre 600 partenaires avec une réponse bornée à 20 résultats et un plafond de trois secondes. Aucun benchmark de plusieurs millions de fiches n'a été réalisé.
- Les mentions de commentaires recherchent des noms ou alias complets accessibles ; elles ne tentent pas d'interpréter librement le texte et ne constituent pas une fonction d'IA.
- Aucune fusion automatique, notification globale ou décision bloquante n'a été ajoutée.

## Récupération sous Windows sans écraser des changements locaux

Vérifier d'abord l'état local :

```powershell
git status
git stash push -u -m "sauvegarde locale avant mémoire proactive"
git fetch origin
git switch feat/proactive-business-memory
git pull --ff-only origin feat/proactive-business-memory
git stash pop
```

En cas de conflit au `stash pop`, conserver le stash et résoudre les fichiers explicitement ; ne jamais utiliser une réinitialisation destructive. Le démarrage normal reste :

```powershell
.\scripts\start_windows.cmd
```

La configuration `.env`, les données PostgreSQL locales, les comptes, mots de passe et règles d'authentification ne sont ni modifiés ni migrés par cette livraison. Aucune restriction de longueur du mot de passe PostgreSQL n'a été réintroduite.
