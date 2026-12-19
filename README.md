# Métro du moment

Plugin TRMNL pour le TRMNL X : chaque heure, une des 16 lignes du métro parisien (1 à 14, 3bis, 7bis), avec la liste ordonnée de ses stations à gauche et son plan géographique à droite. Données : open data d'Île-de-France Mobilités.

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
| `docs/` | Racine de GitHub Pages : ce que TRMNL lit |
| `trmnl/` | Plugin TRMNL (`settings.yml`, gabarits Liquid), géré avec `trmnlp` |
| `.github/workflows/` | Régénération mensuelle de `docs/` |
| `previews/` | Aperçus plein écran sur TRMNL X (1872 × 1404, 16 gris) et planche contact |
| `LEARNING.md` | Journal d'apprentissage, étape par étape |

## Prérequis

| Outil | Version testée | Installation |
| --- | --- | --- |
| Python | 3.11 | déjà présent |
| Ruby | 4.0 | `brew install ruby` (voir le `PATH` dans le README de Vinyl of the day) |
| trmnlp | 0.34 | `gem install trmnl_preview` |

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
- [ ] Étape 6 — configuration TRMNL et bilan

Le parcours, les décisions et les pièges de chaque étape : [LEARNING.md](LEARNING.md).
