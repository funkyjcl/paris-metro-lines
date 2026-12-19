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
| `LEARNING.md` | Journal d'apprentissage, étape par étape |

## Prérequis

| Outil | Version testée | Installation |
| --- | --- | --- |
| Python | 3.11 | déjà présent |
| Ruby | 4.0 | `brew install ruby` (voir le `PATH` dans le README de Vinyl of the day) |
| trmnlp | 0.34 | `gem install trmnl_preview` |

## Prévisualiser le plugin en local

```sh
python3 -m http.server 8000 -b 127.0.0.1 -d docs   # terminal 1 : docs/ comme le servirait GitHub Pages
cd trmnl && trmnlp serve                           # terminal 2 : aperçu sur http://localhost:4567
```

## État d'avancement

- [ ] Étape 0 — initialisation et test de l'URL tournante en production
- [ ] Étape 1 — données brutes et licences
- [ ] Étape 2 — `lines.json` et fichiers par ligne
- [ ] Étape 3 — plans SVG et PNG
- [ ] Étape 4 — gabarit Liquid et aperçus
- [ ] Étape 5 — publication et régénération mensuelle
- [ ] Étape 6 — configuration TRMNL et bilan

Le parcours, les décisions et les pièges de chaque étape : [LEARNING.md](LEARNING.md).
