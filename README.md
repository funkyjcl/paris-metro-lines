# Métro du moment

Plugin TRMNL pour le TRMNL X : chaque heure, une des 16 lignes du métro parisien (1 à 14, 3bis, 7bis), avec la liste ordonnée de ses stations à gauche et son plan géographique à droite. Données : open data d'Île-de-France Mobilités.

![Les 16 écrans](previews/planche.png)

En production : site `https://funkyjcl.github.io/paris-metro-lines/`, plugin privé TRMNL `575713`, dépôt public `funkyjcl/paris-metro-lines`.

## Architecture

Tout le calcul est fait à l'avance par des scripts Python ; TRMNL ne lit que des fichiers statiques publiés sur GitHub Pages.

```mermaid
flowchart LR
  IDFM["Open data IDFM<br/>tracés, gares, GTFS"] -->|"scripts/ (Python)"| D[("docs/<br/>lines/N.json, maps/")]
  D -->|"GitHub Pages"| P["funkyjcl.github.io/paris-metro-lines"]
  P -->|"polling horaire"| T["Serveurs TRMNL<br/>gabarit Liquid"]
  T --> X["TRMNL X"]
```

**Le tirage se fait dans l'URL de polling**, pas dans le gabarit : TRMNL ne régénère pas l'écran si les données reçues sont identiques à la fois précédente. L'URL, qui est elle-même un gabarit Liquid, change donc de fichier à chaque heure :

```text
https://funkyjcl.github.io/paris-metro-lines/lines/{{ "now" | date: "%s" | divided_by: 3600 | modulo: 16 }}.json
```

## Organisation du dépôt

| Dossier | Contenu |
| --- | --- |
| `scripts/` | Téléchargement des données et génération des fichiers publiés |
| `data/raw/` | Données brutes téléchargées, ≈ 182 Mo (non versionnées) |
| `docs/` | Racine de GitHub Pages : ce que TRMNL lit |
| `fonts/` | Police Inter, intégrée aux plans |
| `trmnl/` | Plugin TRMNL (`settings.yml`, gabarits Liquid), géré avec `trmnlp` |
| `.github/workflows/` | Régénération mensuelle de `docs/` |
| `previews/` | Aperçus plein écran sur TRMNL X (1872 × 1404, 16 gris) et planche contact |
| `LEARNING.md` | Journal d'apprentissage, étape par étape |

## Prérequis

| Outil | Version testée | Installation |
| --- | --- | --- |
| Python | 3.11 | déjà présent |
| Google Chrome | — | déjà présent (rendu des plans et des aperçus) |
| Ruby | 4.0 | `brew install ruby` |
| trmnlp | 0.34 | `gem install trmnl_preview` |
| gh (CLI GitHub) | — | `brew install gh` (facultatif : lancer et suivre le workflow) |

Le Ruby de Homebrew est installé hors du `PATH`. Pour que `ruby`, `gem` et `trmnlp` le trouvent, ajouter à `~/.zshrc` :

```sh
export PATH="/opt/homebrew/opt/ruby/bin:/opt/homebrew/lib/ruby/gems/4.0.0/bin:$PATH"
```

## Télécharger les données

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # une fois
.venv/bin/python scripts/fetch_data.py                                # data/raw/, ≈ 182 Mo
```

| Données | Source | Licence |
| --- | --- | --- |
| Tracés du métro | [IDFM — Tracés du réseau ferré](https://data.iledefrance-mobilites.fr/explore/dataset/traces-du-reseau-ferre-idf/) | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/) |
| Stations | [IDFM — Gares et stations par ligne](https://data.iledefrance-mobilites.fr/explore/dataset/emplacement-des-gares-idf/) | Licence Ouverte 2.0 |
| Ordre des stations | [IDFM — Horaires GTFS](https://data.iledefrance-mobilites.fr/explore/dataset/offre-horaires-tc-gtfs-idfm/) | [Licence Mobilités](https://data.iledefrance-mobilites.fr/pages/licences/) |
| Seine | [IGN — BD TOPO](https://geoservices.ign.fr/bdtopo) | Licence Ouverte 2.0 |

`lines.json` et les fichiers `lines/N.json` contiennent des informations du GTFS IDFM, mises à disposition aux conditions de la Licence Mobilités ; ils sont publiés sous cette même licence.

## Générer les fichiers des lignes

```sh
.venv/bin/python scripts/build_lines.py    # docs/lines.json et docs/lines/0.json … 15.json, ≈ 10 s
```

`docs/lines/N.json` contient la ligne de rang N dans `LINES` (`scripts/common.py`) : 0 = ligne 1, 3 = 3bis, 8 = 7bis, 15 = ligne 14. Chaque ligne est une liste de `sections` : `common` (suite de stations), `fork` (deux branches, lignes 7 et 13) ou `loop` (stations desservies dans un seul sens, lignes 10 et 7bis). Les noms courts qui ne suivent pas les règles automatiques sont dans `scripts/short_names.toml`.

## Générer les plans

```sh
.venv/bin/python scripts/build_maps.py          # docs/maps/<ligne>.svg et .png, ≈ 20 s
.venv/bin/python scripts/build_maps.py 7 10     # quelques lignes seulement
.venv/bin/python scripts/build_maps.py --force  # recalcule tous les PNG (après une modification du rendu)
```

Il faut Google Chrome (variable `CHROME` pour un autre chemin). Le plan fait 1230 × 1300 px, avec la même emprise pour les 16 lignes. La police Inter est dans `fonts/` (licence [OFL](fonts/OFL-Inter.txt)).

Un PNG n'est recalculé que si son SVG a changé ou s'il manque. Chaque capture de Chrome est refaite jusqu'à obtenir deux images identiques de suite.

## Prévisualiser le plugin en local

```sh
python3 -m http.server 8000 -b 127.0.0.1 -d docs   # terminal 1 : docs/ comme le servirait GitHub Pages
cd trmnl && trmnlp serve                           # terminal 2 : aperçu sur http://localhost:4567
```

`METRO_LINE=7 trmnlp serve` force une ligne (indice 0 à 15) au lieu de suivre l'heure.

Pour régénérer les 16 aperçus de `previews/` (le script lance lui-même le serveur local) :

```sh
.venv/bin/python scripts/build_previews.py          # 16 PNG + previews/planche.png
.venv/bin/python scripts/build_previews.py 7 13     # quelques lignes seulement
```

Le HTML vient de `trmnlp build --width 1872 --height 1404` (classes d'écran du TRMNL X) ; la capture est faite par Chrome, puis ramenée à 16 gris.

### Le gabarit

- `trmnl/src/full.liquid` : à gauche (34 %) la pastille, le nom, le sous-titre et la liste ; à droite le plan, centré ; en bas la barre de titre avec la mention des sources.
- `trmnl/src/shared.liquid` : les styles. Le tracé de la liste (rail, points, embranchements ├ └) est dessiné en CSS.
- Une colonne jusqu'à 26 stations (nom complet jusqu'à 28 caractères, sinon nom court), deux colonnes au-delà (noms courts). Les terminus sont en gras.
- Seul appel réseau au rendu : l'image du plan. L'icône de la barre de titre est un SVG intégré.
- `trmnlp lint` signale les tailles de police en px : c'est voulu, le plugin vise le seul TRMNL X et la liste doit tenir exactement en hauteur.

## Publier et installer le plugin

### 1. Publier `docs/` sur GitHub Pages

Une fois pour toutes, dans le dépôt GitHub : **Settings → Pages → Build and deployment**, source *Deploy from a branch*, branche `main`, dossier `/docs`. Le fichier vide `docs/.nojekyll` évite le traitement Jekyll : les fichiers sont servis tels quels. Chaque commit qui touche `docs/` republie le site en une minute environ.

### 2. Configurer le plugin privé TRMNL

| Réglage TRMNL | Valeur |
| --- | --- |
| Stratégie | Polling |
| Verbe | GET, sans en-tête ni corps |
| URL de polling | `https://funkyjcl.github.io/paris-metro-lines/lines/{{ "now" \| date: "%s" \| divided_by: 3600 \| modulo: 16 }}.json` |
| Fréquence de rafraîchissement | 60 minutes (`refresh_interval: 60`) |
| Version du framework | la plus récente (`latest`) |
| Gabarits | `shared.liquid` (styles) et `full.liquid` (plein écran) |

Aucun secret : l'URL est publique et le plugin ne reçoit ni jeton ni clé.

**Avec `trmnlp` (méthode utilisée ici).** Tous ces réglages sont dans `trmnl/src/settings.yml`, et `trmnlp push` les envoie avec les gabarits :

```sh
trmnlp login               # une fois : clé d'API copiée depuis la page du compte sur trmnl.com
cd trmnl && trmnlp push    # envoie settings.yml et les gabarits au plugin 575713 (confirmation demandée)
```

La clé reste dans `~/.config/trmnlp/config.yml`, hors du dépôt. Pour repartir de zéro sur un autre compte, retirer la ligne `id:` de `settings.yml` : `trmnlp push` crée alors un nouveau plugin privé.

**À la main, dans l'interface web.** Créer un plugin *Private Plugin*, reporter les réglages du tableau, puis, dans l'éditeur de gabarit, coller dans la vue *Full* le contenu de `shared.liquid` suivi de celui de `full.liquid`. C'est ce que fait TRMNL avec les deux fichiers envoyés par `trmnlp`.

**Vérifier que TRMNL a la même version que le dépôt** : `trmnlp clone verif 575713` dans un dossier temporaire, puis `diff -r verif/src trmnl/src`.

### 3. Mettre le plugin dans la playlist du TRMNL X

Ajouter le plugin à la playlist de l'appareil. Les vues *Half* et *Quadrant* (mashups) ne sont pas réalisées : elles affichent seulement « Vue plein écran uniquement ».

### Le rythme de la rotation

L'indice vaut (heures écoulées depuis le 1er janvier 1970, en UTC) modulo 16. La ligne change à la première interrogation de TRMNL après chaque changement d'heure, pas forcément à l'heure pile. Chaque ligne revient toutes les 16 heures, donc à trois heures différentes de la journée, sur un cycle de deux jours.

## Régénération mensuelle

Le workflow [`.github/workflows/rebuild.yml`](.github/workflows/rebuild.yml) refait toute la chaîne sur une machine Ubuntu de GitHub : `fetch_data.py`, `build_lines.py`, `build_maps.py`. Il commite `docs/` seulement si un fichier a changé ; GitHub Pages republie alors le site.

| Quand | Comment |
| --- | --- |
| Le 3 de chaque mois, 03:17 UTC | Automatique (tâche planifiée) |
| À la demande | Onglet **Actions** → *Régénération mensuelle* → **Run workflow**, ou `gh workflow run rebuild.yml` |
| Après une modification du rendu des plans | Même chose, en cochant *Recalculer tous les PNG* |

**Rien à commiter, le plus souvent.** IDFM republie le GTFS plusieurs fois par jour : si on comparait les fichiers tels quels, la date changerait à chaque passage. Les scripts n'écrivent donc un fichier que si son contenu change, dates mises à part (`generated_at`, `gtfs_published`). Un fichier inchangé garde sa date d'origine.

**Le créneau.** La nuit, parce que le fichier GTFS renvoie 404 pendant quelques minutes à chaque republication par IDFM (vu le 2026-12-19 vers 12 h 50 et 16 h 50, heure de Paris). En CI, il n'y a pas de copie locale de secours : si le téléchargement échoue, le workflow échoue, rien n'est publié, et GitHub envoie un courriel. Il suffit de le relancer.

**La règle des 60 jours.** GitHub désactive les tâches planifiées d'un dépôt public sans activité depuis 60 jours. La dernière étape du workflow réactive la tâche, ce qui remet ce compteur à zéro sans commit vide.

**Après une régénération, `git pull` avant de travailler en local** : le commit de `github-actions[bot]` est sur `main`.

Les deux avertissements `ÉCART` du journal (terminus des lignes 4 et 14) sont connus. Le jeu « gares » d'IDFM désigne encore les anciens terminus (Mairie de Montrouge, Olympiades), alors que le GTFS fait foi.

## État d'avancement

- [x] Étape 0 — initialisation et test de l'URL tournante en production
- [x] Étape 1 — données brutes et licences
- [x] Étape 2 — `lines.json` et fichiers par ligne
- [x] Étape 3 — plans SVG et PNG
- [x] Étape 4 — gabarit Liquid et aperçus
- [x] Étape 5 — publication et régénération mensuelle
- [x] Étape 6 — configuration TRMNL et bilan

Le parcours, les décisions et les pièges de chaque étape : [LEARNING.md](LEARNING.md).

## Bilan (2026-12-19)

| Critère du cahier des charges | Résultat | Vérification |
| --- | --- | --- |
| 16 lignes, ordre des stations correct | Oui | 16 fichiers publiés ; ordre déduit du GTFS, recoupé avec le jeu « gares » (mêmes stations pour les 16 lignes) |
| Prolongements récents | Oui | Ligne 14 : Saint-Denis Pleyel → Aéroport d'Orly, 21 stations ; ligne 11 : Châtelet → Rosny-Bois-Perrier, 19 stations |
| Fourches et boucles | Oui | Fourches des lignes 7 et 13, boucles des lignes 10 (Auteuil) et 7bis (Danube) |
| Plan lisible à 2 m | Oui | Ligne active de 8 px, étiquettes de 30 à 34 px ; validé sur l'écran réel |
| Aucun appel réseau au rendu hors JSON et image | Oui | Aucune adresse externe dans les gabarits ; polices fournies par TRMNL, icône intégrée |
| Régénération mensuelle, commit seulement si changement | Oui | Trois passages en CI ; le dernier : données téléchargées, aucun fichier modifié, rien commité |
| Configuration TRMNL documentée | Oui | Plugin 575713 identique au dépôt (`trmnlp clone` puis `diff`) |

**Limites connues**

- Le jeu « gares » d'IDFM désigne encore d'anciens terminus (lignes 4 et 14). Le GTFS fait foi ; l'écart est signalé à chaque génération.
- Les noms de stations sont ceux d'IDFM, non corrigés (« Charles De Gaulle-Étoile »).
- La liste en deux colonnes (lignes 4, 6, 7, 8, 9, 12 et 13) utilise les noms courts, en 14,5 px CSS.
- Pas de licence pour le code : le dépôt est public, mais tous droits réservés par défaut. Les données publiées restent sous Licence Mobilités.

## Pistes pour la suite

1. **Vues mashup** (*Half*, *Quadrant*) : pastille, nom et terminus seulement, sans liste ni plan.
2. **Lignes du Grand Paris Express** (15 à 18), écartées pour l'instant : à ajouter dans `LINES` quand elles ouvriront, avec un modulo à ajuster dans l'URL.
3. **Une licence pour le code** (MIT, par exemple) si le dépôt doit servir à d'autres.
